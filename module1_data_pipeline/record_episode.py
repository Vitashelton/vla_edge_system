#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
record_episode.py  —  模块1-1：增强版单 episode 数据采集脚本
================================================================================

【这个脚本是干什么的】
采集 VLA 训练数据。一次遥操作演示（operator 用手柄/键盘开着机器人走一段，完成
一条自然语言指令，例如"走到门口"）= 一个 episode = 一个独立的 rosbag。

它在标准 `ros2 bag record` 之上做了四件"增强"的事：
  1. 指令注入：把本条 episode 的语言指令持续广播到 /vla/instruction，
     并被一起录进 bag —— 这样每条数据天然带着"指令"标签。
  2. 实时质量监测：一边录一边检查相机是否黑屏、激光是否丢包，坏 episode
     当场就提示你（不用等离线清洗才发现这条白录了）。
  3. 分段存储：一条演示存成一个独立 bag（目录），天然按 episode 切分；
     也支持按时长/大小自动切分超长 bag。
  4. 元数据：每个 episode 自动写一个 episode_meta.json，记录指令、起止时间、
     时长、录制的话题、以及质量告警次数，方便后续清洗/统计。

【它在整条流水线里的位置】
  record_episode.py(本脚本) → clean_data.py → align_timestamps.py → convert_dataset.py
        采集                    清洗            时序对齐            转训练格式+自动打标签

【采集前的关键约定（务必照做，否则标签会脏）】
  - 采集时【关闭】预测式安全层（predictive_safety_controller）。
    原因：我们要录的是你"遥操作时的原始意图指令"，作为动作标签的来源。
    如果安全层在回路里，它会因避障而改写指令，录到的就不是你的意图了，
    会把"避障行为"误教给 VLA（避障是安全层的活，不是 VLA 的活）。
  - 遥操作直接发布到 --cmd-topic（默认 /cmd_vel）。后续 convert_dataset.py
    会把这条 cmd_vel 序列反解成离散意图标签（STOP/FORWARD/SPIN_LEFT...）。

【运行环境】
  - 在能看到机器人话题的机器上跑即可（机器人本机，或通过跨机 ROS2 DDS 的 PC）。
    注意 RGB 30Hz 跨网络带宽较大，条件允许优先在机器人本机录、再拷回 PC。
  - 依赖：ROS2 Humble、rclpy；激光丢包监测需要 livox_ros_driver2 的消息定义
    （若环境没装，脚本会自动跳过激光监测，不影响录制）。

【典型用法】
  # 先 source 环境
  source /opt/ros/humble/setup.bash
  # 关闭安全层、开启遥操作后，录一条 episode：
  python3 record_episode.py \
      --instruction "走到门口" \
      --episode ep001 \
      --output-dir ~/vla_dataset/raw

  录制中按 Ctrl-C 结束本条 episode（会优雅地把 bag 收尾并写元数据）。

  # 录下一条就换 --episode 和 --instruction 再跑一次。

================================================================================
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, QoSReliabilityPolicy, QoSHistoryPolicy
from std_msgs.msg import String
from sensor_msgs.msg import Image

# --- Livox 自定义消息：仅用于"激光丢包"监测。环境没装就优雅降级，不报错。---
try:
    from livox_ros_driver2.msg import CustomMsg as LivoxCustomMsg
    _HAS_LIVOX = True
except Exception:
    LivoxCustomMsg = None
    _HAS_LIVOX = False


# ============================================================================
# 默认录制话题清单（来自《接口契约》；可用命令行覆盖）
# ============================================================================
DEFAULT_TOPICS = {
    "color":       "/camera/color/image_raw",        # RGB，VLA 唯一视觉输入
    "depth":       "/camera/depth/image_rect_raw",   # 深度，清洗用（可 --no-depth 关闭）
    "instruction": "/vla/instruction",               # 本脚本注入的语言指令
    "cmd":         "/cmd_vel",                        # 遥操作原始指令 → 动作标签来源
    "odom":        "/odom",                           # 轮式里程计 50Hz，位姿/清洗
    "lidar":       "/livox/lidar",                    # Mid360，清洗（丢包/碰撞）
    "tf":          "/tf",
    "tf_static":   "/tf_static",
}


class EpisodeRecorder(Node):
    """单 episode 采集节点：注入指令 + 实时质量监测 + 调度 ros2 bag record。"""

    def __init__(self, args):
        super().__init__("vla_episode_recorder")
        self.args = args

        # ---- 解析最终要录制的话题列表 ----
        self.topics = dict(DEFAULT_TOPICS)
        self.topics["cmd"] = args.cmd_topic
        if args.no_depth:
            self.topics.pop("depth", None)
        self.record_topic_list = list(self.topics.values())

        # ---- 输出路径：<output-dir>/<episode> ----
        self.episode_dir = os.path.join(args.output_dir, args.episode)
        os.makedirs(args.output_dir, exist_ok=True)
        if os.path.exists(self.episode_dir):
            self.get_logger().error(
                f"目标已存在：{self.episode_dir}（换一个 --episode 名字，避免覆盖）")
            raise SystemExit(1)

        # ---- 质量监测状态量 ----
        self._dark_warn_count = 0          # 黑屏告警累计
        self._lidar_gap_warn_count = 0     # 激光丢包告警累计
        self._last_img_check_t = 0.0       # 上次检查图像亮度的时刻（节流用）
        self._last_lidar_msg_t = None      # 上次收到激光消息的时刻
        self._start_wall = None            # 录制起始墙钟时间

        # ---- 1) 指令发布器：2Hz 持续广播，确保被 bag 可靠录到，且贯穿整段 ----
        self._instr_pub = self.create_publisher(String, self.topics["instruction"], 10)
        self._instr_msg = String()
        self._instr_msg.data = args.instruction
        self.create_timer(0.5, self._publish_instruction)   # 2Hz

        # ---- 2) 质量监测订阅（best-effort，掉几帧无所谓，只为提示）----
        sensor_qos = QoSProfile(
            reliability=QoSReliabilityPolicy.BEST_EFFORT,
            history=QoSHistoryPolicy.KEEP_LAST,
            depth=5,
        )
        self.create_subscription(
            Image, self.topics["color"], self._on_image, sensor_qos)

        if _HAS_LIVOX:
            self.create_subscription(
                LivoxCustomMsg, self.topics["lidar"], self._on_lidar, sensor_qos)
            self.create_timer(0.5, self._check_lidar_gap)   # 每 0.5s 查一次丢包
        else:
            self.get_logger().warn(
                "未找到 livox_ros_driver2 消息定义，跳过激光丢包监测"
                "（不影响录制；如需监测请 source 含该包的工作空间）")

        # ---- 3) 启动 ros2 bag record 子进程 ----
        self._bag_proc = self._start_bag_recording()

        self._start_wall = time.time()
        self.get_logger().info("=" * 64)
        self.get_logger().info(f"开始录制 episode: {args.episode}")
        self.get_logger().info(f"指令: 「{args.instruction}」")
        self.get_logger().info(f"输出: {self.episode_dir}")
        self.get_logger().info(f"话题: {', '.join(self.record_topic_list)}")
        self.get_logger().info("遥操作开始走流程；完成后按 Ctrl-C 结束本条 episode。")
        self.get_logger().info("=" * 64)

    # ----------------------------------------------------------------------
    # ros2 bag record 子进程管理
    # ----------------------------------------------------------------------
    def _start_bag_recording(self):
        cmd = ["ros2", "bag", "record", "-o", self.episode_dir]
        # 分段存储：超过阈值自动切分（对短演示通常用不到，留作长 bag 的保险）
        if self.args.max_duration > 0:
            cmd += ["--max-bag-duration", str(self.args.max_duration)]
        if self.args.max_size_mb > 0:
            cmd += ["--max-bag-size", str(self.args.max_size_mb * 1024 * 1024)]
        cmd += self.record_topic_list

        self.get_logger().info("启动 bag 录制子进程: " + " ".join(cmd))
        # start_new_session=True：让子进程独立成组，便于之后整组发 SIGINT 优雅收尾
        return subprocess.Popen(cmd, start_new_session=True)

    def stop(self):
        """优雅停止：先让 bag 收尾，再写元数据。"""
        # 给 ros2 bag record 发 SIGINT，让 rosbag2 正常 flush/关闭文件
        if self._bag_proc and self._bag_proc.poll() is None:
            self.get_logger().info("正在收尾 bag（请稍候，别强杀）...")
            try:
                os.killpg(os.getpgid(self._bag_proc.pid), signal.SIGINT)
                self._bag_proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.get_logger().warn("bag 收尾超时，强制结束")
                self._bag_proc.kill()
            except ProcessLookupError:
                pass
        self._write_metadata()

    def _write_metadata(self):
        duration = (time.time() - self._start_wall) if self._start_wall else 0.0
        meta = {
            "episode": self.args.episode,
            "instruction": self.args.instruction,
            "operator_note": self.args.note,
            "start_time": datetime.fromtimestamp(self._start_wall).isoformat()
                          if self._start_wall else None,
            "duration_sec": round(duration, 2),
            "recorded_topics": self.record_topic_list,
            "cmd_topic": self.topics["cmd"],
            "quality_warnings": {
                "dark_frame": self._dark_warn_count,
                "lidar_gap": self._lidar_gap_warn_count,
            },
            "depth_recorded": not self.args.no_depth,
            "lidar_monitored": _HAS_LIVOX,
        }
        meta_path = os.path.join(self.episode_dir, "episode_meta.json")
        try:
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
            self.get_logger().info(f"已写元数据: {meta_path}")
        except Exception as e:
            self.get_logger().error(f"写元数据失败: {e}")

        # 给个简明小结，方便当场判断这条 episode 要不要重录
        self.get_logger().info("-" * 64)
        self.get_logger().info(f"episode {self.args.episode} 结束，时长 {duration:.1f}s")
        self.get_logger().info(
            f"质量告警：黑屏 {self._dark_warn_count} 次，激光丢包 "
            f"{self._lidar_gap_warn_count} 次")
        if self._dark_warn_count > 0 or self._lidar_gap_warn_count > 0:
            self.get_logger().warn("有质量告警，建议人工确认这条是否需要重录。")
        self.get_logger().info("-" * 64)

    # ----------------------------------------------------------------------
    # 指令注入
    # ----------------------------------------------------------------------
    def _publish_instruction(self):
        self._instr_pub.publish(self._instr_msg)

    # ----------------------------------------------------------------------
    # 质量监测：黑屏检测
    # ----------------------------------------------------------------------
    def _on_image(self, msg: Image):
        now = time.time()
        if now - self._last_img_check_t < 1.0:   # 节流到约 1Hz，省 CPU
            return
        self._last_img_check_t = now
        # 不依赖 cv_bridge：直接对原始字节做亮度近似（隔点采样，开销极小）。
        # 对 rgb8/bgr8/mono8 都是有效的"整体明暗"代理。
        data = msg.data
        if not data:
            return
        step = max(1, len(data) // 4096)         # 最多采样约 4096 个字节
        sample = data[::step]
        mean_brightness = sum(sample) / len(sample)
        if mean_brightness < self.args.dark_threshold:
            self._dark_warn_count += 1
            self.get_logger().warn(
                f"[质量] 疑似黑屏/过暗：平均亮度 {mean_brightness:.1f} "
                f"< 阈值 {self.args.dark_threshold}")

    # ----------------------------------------------------------------------
    # 质量监测：激光丢包检测
    # ----------------------------------------------------------------------
    def _on_lidar(self, msg):
        self._last_lidar_msg_t = time.time()

    def _check_lidar_gap(self):
        if self._last_lidar_msg_t is None:
            return   # 还没收到过激光，启动初期，不算丢包
        gap = time.time() - self._last_lidar_msg_t
        if gap > self.args.lidar_gap_threshold:
            self._lidar_gap_warn_count += 1
            self.get_logger().warn(
                f"[质量] 激光疑似丢包：已 {gap:.2f}s 未收到 "
                f"{self.topics['lidar']}（阈值 {self.args.lidar_gap_threshold}s）")
            # 重置计时基准，避免持续刷屏；下次超过阈值再报
            self._last_lidar_msg_t = time.time()


def parse_args(argv):
    p = argparse.ArgumentParser(
        description="VLA 增强版单 episode 采集器",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    # 必填
    p.add_argument("--instruction", required=True,
                   help="本条 episode 的自然语言指令，如「走到门口」")
    p.add_argument("--episode", required=True,
                   help="episode 名/编号，作为输出子目录名，如 ep001（不可重复）")
    # 路径
    p.add_argument("--output-dir", default=os.path.expanduser("~/vla_dataset/raw"),
                   help="数据集根目录，每条 episode 存为其下一个子目录")
    # 话题
    p.add_argument("--cmd-topic", default="/cmd_vel",
                   help="遥操作原始指令话题（动作标签来源；采集时安全层应关闭）")
    p.add_argument("--no-depth", action="store_true",
                   help="不录深度图（省空间；深度仅清洗用，可选）")
    # 分段（对短演示通常无需，留作长 bag 保险）
    p.add_argument("--max-duration", type=int, default=0,
                   help="单 bag 最大时长(秒)，0=不切分")
    p.add_argument("--max-size-mb", type=int, default=0,
                   help="单 bag 最大体积(MB)，0=不切分")
    # 质量阈值
    p.add_argument("--dark-threshold", type=float, default=15.0,
                   help="平均亮度低于此值判为黑屏告警(0~255)")
    p.add_argument("--lidar-gap-threshold", type=float, default=0.5,
                   help="激光超过此间隔(秒)未到判为丢包告警(Mid360约10Hz)")
    # 备注
    p.add_argument("--note", default="",
                   help="可选：本条 episode 的人工备注，写入元数据")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    rclpy.init()
    node = None
    try:
        node = EpisodeRecorder(args)
        rclpy.spin(node)            # 阻塞，直到 Ctrl-C
    except KeyboardInterrupt:
        pass
    except SystemExit:
        raise
    finally:
        if node is not None:
            node.stop()             # 优雅收尾 bag + 写元数据
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
