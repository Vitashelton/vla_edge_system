# -*- coding: utf-8 -*-
"""
vla_realrobot.launch.py  —  模块5：VLA 轻量无地图模式（真机）
================================================================================
只启动 VLA 模式所需组件，【绝不】启动 slam_toolbox / fast_lio / nav2 / map_server。
组成：
  - 底盘 + 传感器驱动（复用你已有的 ranger_base / ranger_sensors，路径按需改）
  - Livox CustomMsg → PointCloud2 转换（供避障世界模型消费）
  - 复用的避障世界模型（detector/predictor）+ 预测式安全层（输入源改为原始 Mid360）
  - VLA 推理节点（输出 /cmd_vel_raw → 安全层 → /cmd_vel → 底盘）

⚠ 各 package/可执行名按你实际工作空间填。standsard 模式：先只启 VLA + 安全层验证，
   再逐步打开世界模型（渐进式启用）。
"""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    engine = LaunchConfiguration("engine")
    rate = LaunchConfiguration("rate_hz", default="8.0")

    # VLA 推理节点（本项目模块3）
    # TODO[adapt]: 若已把 vla_node.py 打成 ROS2 package，用 package/executable 启动；
    #   否则用 ExecuteProcess 直接 python3 调用脚本。
    vla_node = Node(
        package="vla_edge", executable="vla_node", name="vla_inference_node",
        output="screen",
        parameters=[{"engine": engine, "rate_hz": rate,
                     "cmd_topic": "/cmd_vel_raw"}],
    )

    # 复用的预测式安全层（你已有；输入 /cmd_vel_raw，输出 /cmd_vel）
    safety = Node(
        package="ranger_predictive_safety_controller",
        executable="predictive_safety_controller_node",
        name="predictive_safety_controller", output="screen",
        parameters=[{"cmd_in_topic": "/cmd_vel_raw", "cmd_out_topic": "/cmd_vel"}],
    )

    return LaunchDescription([
        DeclareLaunchArgument("engine", description="TRT .plan 引擎路径"),
        DeclareLaunchArgument("rate_hz", default_value="8.0"),
        # —— 以下按你的工作空间补：底盘/传感器/Livox转换/世界模型 ——
        # IncludeLaunchDescription(ranger_base.launch.py),
        # IncludeLaunchDescription(ranger_sensors.launch.py),
        # Node(livox CustomMsg -> PointCloud2 转换),
        # Node(dynamic_obstacle_detector, params: input_cloud_topic=<转换后PC2>, target_frame=odom),
        # Node(world_model_predictor),
        safety,
        vla_node,
    ])
