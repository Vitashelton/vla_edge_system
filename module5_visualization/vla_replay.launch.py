# -*- coding: utf-8 -*-
"""
vla_replay.launch.py  —  模块5：离线 bag 回放测试
================================================================================
回放采集/实验的 rosbag，配合 RViz 可视化（TF / 点云 / RGB / 轨迹 / 指令状态）。
PC 端运行，不接真机。可用于：复现实验、调可视化、给 VLA 节点喂离线数据测推理。

用法：
  ros2 launch vla_replay.launch.py bag:=~/vla_dataset/raw/ep001 rviz_config:=vla.rviz
"""
import os
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    bag = LaunchConfiguration("bag")
    rviz_config = LaunchConfiguration("rviz_config",
                                      default=os.path.join(os.path.dirname(__file__), "vla.rviz"))
    rate = LaunchConfiguration("rate", default="1.0")

    play = ExecuteProcess(
        cmd=["ros2", "bag", "play", bag, "--rate", rate, "--clock"],
        output="screen")

    rviz = Node(package="rviz2", executable="rviz2", name="rviz2",
                arguments=["-d", rviz_config], output="screen")

    return LaunchDescription([
        DeclareLaunchArgument("bag", description="要回放的 rosbag 目录"),
        DeclareLaunchArgument("rate", default_value="1.0"),
        DeclareLaunchArgument("rviz_config",
                              default_value=os.path.join(
                                  os.path.dirname(__file__), "vla.rviz")),
        play,
        rviz,
    ])
