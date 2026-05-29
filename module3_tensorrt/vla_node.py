# -*- coding: utf-8 -*-
"""
vla_node.py  —  模块3-6：ROS2 推理节点
================================================================================
订阅 /camera/color/image_raw + /vla/instruction → TRT 异步推理 → 离散意图
→ 用 common/action_space.intent_to_cmd() 映射成 Twist → 发布到 /cmd_vel_raw。

⚠ 注意输出是 /cmd_vel_raw（不是 /cmd_vel）：交给你已有的预测式安全层，
   安全层负责避障急停/降速 → "避障优先级 > VLA 语义指令" 自动满足。

⚠ 本节点串接了三段子图引擎（视觉→编码→动作头）；若你暂时只跑通了 action_head，
   可用 --single-engine 模式直接喂特征调试。生产模式见 _infer() 的 TODO[adapt]。

依赖：rclpy, tensorrt, pycuda, numpy；与 async_infer.TRTRunner、scheduler 配合。
"""
import argparse
import os
import sys

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, QoSReliabilityPolicy, QoSHistoryPolicy
from sensor_msgs.msg import Image
from std_msgs.msg import String
from geometry_msgs.msg import Twist

sys.path.append(os.path.join(os.path.dirname(__file__), "..", "common"))
from action_space import intent_to_cmd, INTENT_NAMES  # noqa: E402


class VLANode(Node):
    def __init__(self, args):
        super().__init__("vla_inference_node")
        self.args = args
        self.latest_instruction = ""
        self.latest_image = None

        # 进程调度：降低自身优先级，给底盘/传感器让路
        try:
            sys.path.append(os.path.dirname(__file__))
            from scheduler import apply_self_limits
            apply_self_limits(nice=args.nice, cpus=args.cpus)
        except Exception as e:
            self.get_logger().warn(f"调度设置跳过：{e}")

        # 加载 TRT 引擎
        from async_infer import TRTRunner
        self.runner = TRTRunner(args.engine)   # TODO[adapt]: 多子图则加载多个 runner

        qos = QoSProfile(reliability=QoSReliabilityPolicy.BEST_EFFORT,
                         history=QoSHistoryPolicy.KEEP_LAST, depth=2)
        self.create_subscription(Image, args.image_topic, self._on_image, qos)
        self.create_subscription(String, args.instr_topic, self._on_instr, 10)
        self.cmd_pub = self.create_publisher(Twist, args.cmd_topic, 10)
        self.intent_pub = self.create_publisher(String, "/vla/intent", 10)

        # 固定频率推理（解耦于图像回调，稳定控制率）
        self.create_timer(1.0 / args.rate_hz, self._tick)
        self.get_logger().info(
            f"VLA 节点就绪：{args.rate_hz}Hz 推理 → {args.cmd_topic}")

    def _on_instr(self, msg):
        self.latest_instruction = msg.data

    def _on_image(self, msg):
        h, w = msg.height, msg.width
        buf = np.frombuffer(bytes(msg.data), dtype=np.uint8)
        enc = msg.encoding.lower()
        if enc in ("rgb8", "bgr8"):
            img = buf.reshape(h, w, 3)
            if enc == "bgr8":
                img = img[:, :, ::-1]
            self.latest_image = np.ascontiguousarray(img)

    def _preprocess(self, img):
        from PIL import Image as PILImage
        size = self.args.input_size
        x = np.asarray(PILImage.fromarray(img).resize((size, size)),
                       dtype=np.float32) / 255.0          # TODO[adapt]: 与训练归一化一致
        return x.transpose(2, 0, 1)[None]                 # (1,C,H,W)

    def _infer(self):
        """返回 (intent_id, speed_level)。"""
        # TODO[adapt]: 完整流水 = 视觉引擎(图像)→编码引擎(视觉特征+文本token)→动作头。
        #   下面给出"已跑通动作头"的占位：实际生产请串接三段引擎。
        x = self._preprocess(self.latest_image)
        feed_name = self.runner.inputs[0]["name"]
        out = self.runner.infer_async({feed_name: x})
        names = list(out.keys())
        intent_logits = out[names[0]].reshape(-1)
        speed_logits = out[names[1]].reshape(-1) if len(names) > 1 else np.zeros(2)
        return int(intent_logits.argmax()), int(speed_logits.argmax())

    def _tick(self):
        if self.latest_image is None:
            return
        try:
            intent_id, speed = self._infer()
        except Exception as e:
            self.get_logger().error(f"推理异常，发 STOP：{e}")
            intent_id, speed = 0, 0
        cmd = intent_to_cmd(intent_id, speed)
        msg = Twist()
        msg.linear.x = cmd["vx"]; msg.linear.y = cmd["vy"]; msg.angular.z = cmd["wz"]
        self.cmd_pub.publish(msg)
        s = String(); s.data = f"{INTENT_NAMES[intent_id]}|lvl{speed}"
        self.intent_pub.publish(s)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--engine", required=True, help="TRT .plan 引擎路径")
    p.add_argument("--image-topic", default="/camera/color/image_raw")
    p.add_argument("--instr-topic", default="/vla/instruction")
    p.add_argument("--cmd-topic", default="/cmd_vel_raw")   # 关键：交给安全层
    p.add_argument("--rate-hz", type=float, default=8.0)
    p.add_argument("--input-size", type=int, default=384)
    p.add_argument("--nice", type=int, default=10)
    p.add_argument("--cpus", type=int, nargs="+", default=None)
    args = p.parse_args()

    rclpy.init()
    node = VLANode(args)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
