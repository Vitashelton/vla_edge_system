# -*- coding: utf-8 -*-
"""
bag_utils.py  —  离线读取 rosbag2 的共用工具（模块1 clean/align 共用）
================================================================================
依赖（PC 端，需 source ROS2 Humble）：rosbag2_py, rclpy, rosidl_runtime_py
注意：rosbag2_py 的 API 在不同发行版略有差异，本文件按 Humble 写；若报错见底部 TODO。
"""
import numpy as np

try:
    import rosbag2_py
    from rclpy.serialization import deserialize_message
    from rosidl_runtime_py.utilities import get_message
    _HAS_ROSBAG = True
except Exception as _e:  # 本地静态检查环境可能没有 ROS，导入失败不阻断 import
    _HAS_ROSBAG = False
    _IMPORT_ERR = _e


def open_reader(bag_path: str):
    """打开一个 rosbag2 目录，返回 (reader, {topic: type_str})。"""
    if not _HAS_ROSBAG:
        raise RuntimeError(f"未找到 rosbag2_py，请先 source ROS2 环境。原始错误：{_IMPORT_ERR}")
    storage = rosbag2_py.StorageOptions(uri=bag_path, storage_id="sqlite3")
    conv = rosbag2_py.ConverterOptions(
        input_serialization_format="cdr", output_serialization_format="cdr")
    reader = rosbag2_py.SequentialReader()
    reader.open(storage, conv)
    type_map = {t.name: t.type for t in reader.get_all_topics_and_types()}
    return reader, type_map


def iter_messages(bag_path: str, topics=None):
    """
    顺序迭代 bag 中的消息。
    yields: (topic:str, msg:对象, t_ns:int)
    topics=None 表示全部话题；否则只迭代给定话题集合。
    """
    reader, type_map = open_reader(bag_path)
    msg_cls_cache = {}
    while reader.has_next():
        topic, raw, t_ns = reader.read_next()
        if topics is not None and topic not in topics:
            continue
        if topic not in msg_cls_cache:
            try:
                msg_cls_cache[topic] = get_message(type_map[topic])
            except Exception:
                msg_cls_cache[topic] = None
        cls = msg_cls_cache[topic]
        if cls is None:
            continue   # 无法解析的类型（如未 source 的 Livox）直接跳过
        try:
            msg = deserialize_message(raw, cls)
        except Exception:
            continue
        yield topic, msg, t_ns


def image_msg_to_numpy(msg) -> np.ndarray:
    """sensor_msgs/Image → HxWxC uint8 numpy（不依赖 cv_bridge）。"""
    h, w = msg.height, msg.width
    enc = msg.encoding.lower()
    buf = np.frombuffer(bytes(msg.data), dtype=np.uint8)
    if enc in ("rgb8", "bgr8"):
        img = buf.reshape(h, w, 3)
        if enc == "bgr8":
            img = img[:, :, ::-1]          # BGR→RGB
        return np.ascontiguousarray(img)
    if enc == "mono8":
        return buf.reshape(h, w)
    if enc in ("16uc1", "mono16"):         # 深度
        return np.frombuffer(bytes(msg.data), dtype=np.uint16).reshape(h, w)
    # 兜底：按字节长度推断通道数
    ch = max(1, len(buf) // (h * w)) if h * w else 1
    return buf.reshape(h, w, ch) if ch > 1 else buf.reshape(h, w)


def stamp_to_ns(stamp) -> int:
    """std_msgs Header.stamp → 纳秒整数。"""
    return int(stamp.sec) * 1_000_000_000 + int(stamp.nanosec)

# TODO[adapt]: 若你的 rosbag2 用 mcap 存储而非 sqlite3，把 open_reader 里的
#   storage_id 改为 "mcap"。可用 `ros2 bag info <bag>` 查看实际存储格式。
