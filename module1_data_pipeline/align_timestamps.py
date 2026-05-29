# -*- coding: utf-8 -*-
"""
align_timestamps.py  —  模块1-3：多源时序对齐
================================================================================
把一个 episode 的 raw bag 对齐成统一 10Hz 的逐帧样本：
  - 以 RGB 时间轴为主，按 target_hz 降采样取关键帧
  - 对每个关键帧，用"最近邻 + slop 窗口"匹配 odom / cmd_vel
  - 语言指令用 latched 语义：取该时刻之前最近一次 /vla/instruction
  - 跳过 clean_report.json 标记 DROP 的 episode
输出：<episode>/aligned/  下保存 images/*.jpg + aligned.jsonl
aligned.jsonl 每行一帧：
  {"t": ns, "image": "images/000123.jpg", "instruction": "...",
   "vx":.., "vy":.., "wz":.., "px":.., "py":.., "yaw":..}

用法：
  python3 align_timestamps.py --dataset-dir ~/vla_dataset/raw --target-hz 10
"""
import argparse
import json
import math
import os
import sys
import bisect

import numpy as np
from PIL import Image as PILImage

sys.path.append(os.path.join(os.path.dirname(__file__), "..", "common"))
from bag_utils import iter_messages, image_msg_to_numpy, stamp_to_ns  # noqa: E402

TOPIC_COLOR = "/camera/color/image_raw"
TOPIC_ODOM = "/odom"
TOPIC_CMD = "/cmd_vel"
TOPIC_INSTR = "/vla/instruction"


def quaternion_to_yaw(q):
    return math.atan2(2.0 * (q.w * q.z + q.x * q.y),
                      1.0 - 2.0 * (q.y * q.y + q.z * q.z))


def nearest(sorted_ts, sorted_vals, t, slop_ns):
    """在排序时间序列里找距 t 最近且在 slop 内的值；找不到返回 None。"""
    if not sorted_ts:
        return None
    i = bisect.bisect_left(sorted_ts, t)
    cands = []
    if i < len(sorted_ts):
        cands.append(i)
    if i > 0:
        cands.append(i - 1)
    best, best_dt = None, None
    for j in cands:
        dt = abs(sorted_ts[j] - t)
        if dt <= slop_ns and (best_dt is None or dt < best_dt):
            best, best_dt = sorted_vals[j], dt
    return best


def latched(sorted_ts, sorted_vals, t):
    """latched 语义：取 t 之前最近一次的值。"""
    if not sorted_ts:
        return None
    i = bisect.bisect_right(sorted_ts, t) - 1
    return sorted_vals[i] if i >= 0 else sorted_vals[0]


def align_episode(bag_dir, out_dir, target_hz, slop_s):
    # 1) 一次性读出各话题（演示通常几十秒，内存可容纳）
    color_frames = []   # (t_ns, np.img)
    odom_ts, odom_vals = [], []   # vals: (vx,vy,wz,px,py,yaw)
    cmd_ts, cmd_vals = [], []     # vals: (vx,vy,wz)
    instr_ts, instr_vals = [], []

    for topic, msg, t_ns in iter_messages(
            bag_dir, topics={TOPIC_COLOR, TOPIC_ODOM, TOPIC_CMD, TOPIC_INSTR}):
        if topic == TOPIC_COLOR:
            color_frames.append((t_ns, image_msg_to_numpy(msg)))
        elif topic == TOPIC_ODOM:
            tw, ps = msg.twist.twist, msg.pose.pose
            odom_ts.append(t_ns)
            odom_vals.append((tw.linear.x, tw.linear.y, tw.angular.z,
                              ps.position.x, ps.position.y,
                              quaternion_to_yaw(ps.orientation)))
        elif topic == TOPIC_CMD:
            cmd_ts.append(t_ns)
            cmd_vals.append((msg.linear.x, msg.linear.y, msg.angular.z))
        elif topic == TOPIC_INSTR:
            instr_ts.append(t_ns)
            instr_vals.append(msg.data)

    if not color_frames:
        print(f"  跳过：{bag_dir} 无 RGB 帧")
        return 0
    color_frames.sort(key=lambda x: x[0])

    # 2) 按 target_hz 在 RGB 时间轴上选关键帧
    period_ns = int(1e9 / target_hz)
    slop_ns = int(slop_s * 1e9)
    img_dir = os.path.join(out_dir, "images")
    os.makedirs(img_dir, exist_ok=True)

    samples = []
    last_t = None
    idx = 0
    for t_ns, img in color_frames:
        if last_t is not None and (t_ns - last_t) < period_ns:
            continue
        last_t = t_ns

        cmd = nearest(cmd_ts, cmd_vals, t_ns, slop_ns)
        odom = nearest(odom_ts, odom_vals, t_ns, slop_ns)
        instr = latched(instr_ts, instr_vals, t_ns)
        if cmd is None:
            continue   # 没有对应控制指令的帧无法打标签，丢弃

        rel = f"images/{idx:06d}.jpg"
        PILImage.fromarray(img if img.ndim == 3 else img).convert("RGB").save(
            os.path.join(out_dir, rel), quality=92)

        vx, vy, wz = cmd
        px = py = yaw = 0.0
        if odom is not None:
            px, py, yaw = odom[3], odom[4], odom[5]
        samples.append({
            "t": int(t_ns), "image": rel,
            "instruction": instr if instr is not None else "",
            "vx": float(vx), "vy": float(vy), "wz": float(wz),
            "px": float(px), "py": float(py), "yaw": float(yaw),
        })
        idx += 1

    with open(os.path.join(out_dir, "aligned.jsonl"), "w", encoding="utf-8") as f:
        for s in samples:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    return len(samples)


def find_bag_dir(episode_dir):
    if os.path.exists(os.path.join(episode_dir, "metadata.yaml")):
        return episode_dir
    for name in os.listdir(episode_dir):
        sub = os.path.join(episode_dir, name)
        if os.path.isdir(sub) and os.path.exists(os.path.join(sub, "metadata.yaml")):
            return sub
    return episode_dir


def main():
    p = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument("--dataset-dir", required=True)
    p.add_argument("--episode", default=None)
    p.add_argument("--target-hz", type=float, default=10.0)
    p.add_argument("--slop-s", type=float, default=0.05, help="最近邻匹配容忍窗口(秒)")
    p.add_argument("--ignore-clean", action="store_true",
                   help="忽略 clean_report 的 DROP 判定，强制对齐全部")
    args = p.parse_args()

    episodes = ([args.episode] if args.episode
                else sorted(d for d in os.listdir(args.dataset_dir)
                            if os.path.isdir(os.path.join(args.dataset_dir, d))))
    total = 0
    for ep in episodes:
        ep_dir = os.path.join(args.dataset_dir, ep)
        # 尊重清洗结论
        cr = os.path.join(ep_dir, "clean_report.json")
        if not args.ignore_clean and os.path.exists(cr):
            with open(cr, encoding="utf-8") as f:
                if json.load(f).get("verdict") != "KEEP":
                    print(f"[{ep}] 按 clean_report 跳过(非 KEEP)")
                    continue
        out_dir = os.path.join(ep_dir, "aligned")
        n = align_episode(find_bag_dir(ep_dir), out_dir, args.target_hz, args.slop_s)
        total += n
        print(f"[{ep}] 对齐 {n} 帧 -> {out_dir}/aligned.jsonl")
    print(f"\n对齐完成：共 {total} 帧。下一步运行 convert_dataset.py 打标签并划分。")


if __name__ == "__main__":
    main()
