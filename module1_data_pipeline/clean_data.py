# -*- coding: utf-8 -*-
"""
clean_data.py  —  模块1-2：离线智能清洗
================================================================================
扫描每个 episode 的 raw bag，自动检测脏数据并给出保留/剔除判定，写 clean_report.json。
检测项（对应《接口契约》第 6 节）：
  - 黑屏/过暗：RGB 平均亮度越界
  - 激光丢包：/livox/lidar 消息间隔过大（注意：需 source livox 包才能解析；
              否则该项跳过，报告里标 lidar_monitored=false）
  - 碰撞：里程计线速度突然骤停（命令未停但速度掉到 ~0）或加速度尖峰
  - 轨迹抖动：航向角高频振荡

用法：
  python3 clean_data.py --dataset-dir ~/vla_dataset/raw
  python3 clean_data.py --dataset-dir ~/vla_dataset/raw --episode ep001   # 只清一条
"""
import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "..", "common"))
from bag_utils import iter_messages, image_msg_to_numpy, stamp_to_ns  # noqa: E402

TOPIC_COLOR = "/camera/color/image_raw"
TOPIC_ODOM = "/odom"
TOPIC_LIDAR = "/livox/lidar"
TOPIC_CMD = "/cmd_vel"


def quaternion_to_yaw(q):
    return math.atan2(2.0 * (q.w * q.z + q.x * q.y),
                      1.0 - 2.0 * (q.y * q.y + q.z * q.z))


def analyze_episode(bag_path, args):
    brightness = []         # 每帧采样亮度
    lidar_ts = []           # 激光时间戳(ns)
    odom_ts, lin_speed, yaw = [], [], []
    cmd_ts, cmd_lin = [], []

    for topic, msg, t_ns in iter_messages(
            bag_path, topics={TOPIC_COLOR, TOPIC_ODOM, TOPIC_LIDAR, TOPIC_CMD}):
        if topic == TOPIC_COLOR:
            img = image_msg_to_numpy(msg)
            brightness.append(float(img.mean()))
        elif topic == TOPIC_LIDAR:
            lidar_ts.append(t_ns)
        elif topic == TOPIC_ODOM:
            odom_ts.append(t_ns)
            v = msg.twist.twist.linear
            lin_speed.append(math.hypot(v.x, v.y))
            yaw.append(quaternion_to_yaw(msg.pose.pose.orientation))
        elif topic == TOPIC_CMD:
            cmd_ts.append(t_ns)
            cmd_lin.append(abs(msg.linear.x) + abs(msg.linear.y))

    report = {"bag": bag_path, "checks": {}}

    # --- 黑屏 ---
    if brightness:
        b = np.array(brightness)
        dark_frac = float((b < args.dark_threshold).mean())
        report["checks"]["dark"] = {
            "mean_brightness": round(float(b.mean()), 2),
            "dark_fraction": round(dark_frac, 3),
            "fail": dark_frac > args.dark_fraction_max,
        }
    else:
        report["checks"]["dark"] = {"fail": True, "reason": "no_image"}

    # --- 激光丢包 ---
    if len(lidar_ts) >= 2:
        gaps = np.diff(np.array(lidar_ts)) / 1e9
        big = int((gaps > args.lidar_gap_threshold).sum())
        report["checks"]["lidar"] = {
            "monitored": True,
            "n_msgs": len(lidar_ts),
            "max_gap_s": round(float(gaps.max()), 3),
            "n_big_gaps": big,
            "fail": big > args.lidar_max_dropouts,
        }
    else:
        report["checks"]["lidar"] = {"monitored": False, "fail": False,
                                     "reason": "no_lidar_or_type_unavailable"}

    # --- 碰撞：命令在动但实测速度骤停 ---
    collision = False
    if len(lin_speed) > 5 and len(cmd_lin) > 5:
        sp = np.array(lin_speed)
        # 速度的一阶差分尖峰（骤停）
        dsp = np.abs(np.diff(sp))
        if dsp.size and dsp.max() > args.collision_decel:
            # 命令此时是否仍在要求运动
            collision = bool(np.mean(cmd_lin) > 0.05)
    report["checks"]["collision"] = {"fail": collision}

    # --- 轨迹抖动：航向高频振荡 ---
    shake = False
    if len(yaw) > 10:
        y = np.unwrap(np.array(yaw))
        dy = np.diff(y)
        sign_changes = int((np.diff(np.sign(dy)) != 0).sum())
        shake = sign_changes > args.shake_sign_changes
        report["checks"]["shake"] = {"sign_changes": sign_changes, "fail": shake}
    else:
        report["checks"]["shake"] = {"fail": False, "reason": "too_short"}

    # --- 总判定 ---
    fails = [c.get("fail", False) for c in report["checks"].values()]
    report["verdict"] = "DROP" if any(fails) else "KEEP"
    report["failed_checks"] = [k for k, c in report["checks"].items()
                               if c.get("fail", False)]
    return report


def find_bag_dir(episode_dir):
    """episode 目录下找到 rosbag2 目录（含 metadata.yaml）。"""
    if os.path.exists(os.path.join(episode_dir, "metadata.yaml")):
        return episode_dir
    for name in os.listdir(episode_dir):
        sub = os.path.join(episode_dir, name)
        if os.path.isdir(sub) and os.path.exists(os.path.join(sub, "metadata.yaml")):
            return sub
    return episode_dir   # 兜底


def main():
    p = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument("--dataset-dir", required=True, help="raw 数据集根目录")
    p.add_argument("--episode", default=None, help="只清指定 episode；缺省清全部")
    p.add_argument("--dark-threshold", type=float, default=15.0)
    p.add_argument("--dark-fraction-max", type=float, default=0.2,
                   help="黑屏帧占比超过此值判脏")
    p.add_argument("--lidar-gap-threshold", type=float, default=0.5)
    p.add_argument("--lidar-max-dropouts", type=int, default=3)
    p.add_argument("--collision-decel", type=float, default=0.8,
                   help="相邻帧速度突降超过此值(m/s)疑似碰撞")
    p.add_argument("--shake-sign-changes", type=int, default=15,
                   help="航向角速度变号次数超过此值判抖动")
    args = p.parse_args()

    episodes = ([args.episode] if args.episode
                else sorted(d for d in os.listdir(args.dataset_dir)
                            if os.path.isdir(os.path.join(args.dataset_dir, d))))
    summary = []
    for ep in episodes:
        ep_dir = os.path.join(args.dataset_dir, ep)
        bag_dir = find_bag_dir(ep_dir)
        try:
            rep = analyze_episode(bag_dir, args)
        except Exception as e:
            rep = {"bag": bag_dir, "verdict": "ERROR", "error": str(e)}
        out = os.path.join(ep_dir, "clean_report.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
        summary.append((ep, rep.get("verdict"), rep.get("failed_checks", [])))
        print(f"[{ep}] {rep.get('verdict')}  {rep.get('failed_checks', [])}")

    kept = sum(1 for _, v, _ in summary if v == "KEEP")
    print(f"\n清洗完成：共 {len(summary)} 条，KEEP {kept}，"
          f"DROP/ERROR {len(summary) - kept}。报告写在各 episode 的 clean_report.json。")


if __name__ == "__main__":
    main()
