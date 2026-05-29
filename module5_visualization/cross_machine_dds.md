# 跨机 ROS2 通信配置（PC 远程订阅 Jetson 话题）

> 目标：Jetson 跑推理与控制，PC 实时监控所有话题 + 离线回放。Jetson 不开图形界面。

## 1. 同一 ROS_DOMAIN_ID

两台机器（Jetson、PC）在 `~/.bashrc` 设相同 domain：

```bash
export ROS_DOMAIN_ID=42        # 两台一致即可，避开默认 0 减少串扰
```

## 2. 同一局域网 + DDS 发现

确保两台在同一子网、能互相 ping 通。默认 DDS（FastDDS）用多播自动发现；若实验室网络禁多播，改用单播发现：

```bash
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
# 或显式指定对端（FastDDS 简单单播）：写一个 fastdds_profile.xml 指向对方 IP，
# 然后 export FASTRTPS_DEFAULT_PROFILES_FILE=/path/fastdds_profile.xml
```

## 3. 验证

PC 上：
```bash
ros2 topic list                 # 应能看到 Jetson 发布的话题
ros2 topic echo /vla/intent     # 实时看意图
ros2 topic hz /camera/color/image_raw
```

## 4. 大带宽话题的处理

RGB 30Hz 跨网带宽大。建议：
- 监控时只订阅 `/vla/intent`、`/odom`、`/safety/status` 等轻量话题；
- 需看图像时用压缩传输（`image_transport` 的 `compressed`），或降频订阅；
- 录数据优先在 Jetson/机器人本机录，再拷回 PC。

## 5. 时间同步（回放/对齐用）

跨机做时序分析前，用 chrony/NTP 让两台时钟同步，避免时间戳错位影响对齐与评估。
