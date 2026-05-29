# CLAUDE.md — VLA 边缘部署与安全集成项目

> 硕论题目：「面向边缘设备的 VLA 模型部署优化与安全集成系统」
> 路线：B-精简 — 冻结 SmolVLM2-500M + 50-100 条遥操作训动作头 + 轻 LoRA
> 硬件：Ranger Mini 2.0 + Livox MID360S + RealSense D435i + Jetson Orin Nano 8GB

---

## 项目目标

把开源 VLM 的视觉-语言理解能力适配到轮式底盘导航，在 Jetson Orin Nano 上完成 TRT 混合精度部署，并与已有的世界模型安全层融合，实现"语义出主意、安全做把关"的分级控制。

**核心贡献**（硕论定位）：
1. TRT 子图拆分 + 混合精度 + 异步调度（部署优化，**主**）
2. VLA + 预测式安全层的分级控制融合（安全集成，**主**）
3. 无地图轻量模式 vs 完整 SLAM+Nav2 的算力对比（系统验证，辅）

**微调定位**：仅作为使能步骤，论文一两段带过，不 claim ML 创新。

---

## 目录结构

```
common/                          动作空间单一真相源 + bag 工具
  action_space.py                Intent 枚举 + intent_to_cmd() / cmd_to_intent() 正反映射
  bag_utils.py                   rosbag 读写辅助

module1_data_pipeline/           数据流水线 (PC)
  record_episode.py              遥操作录制 + 分段存储
  clean_data.py                  黑屏/丢包/碰撞/抖动过滤
  align_timestamps.py            RGB 主轴对齐到 10Hz
  convert_dataset.py             标签反解 + 70/15/15 划分 + 统计

module2_training/                训练 + ONNX 导出 (PC/服务器)
  model.py                       SmolVLM2-500M 主干(冻结) + LoRA + 动作头
  dataset.py                     PyTorch Dataset 加载器
  train.py                       混合精度 + 梯度累积 + 小 batch
  export_onnx.py                 拆分为 3 个独立 ONNX (视觉/语言/动作)

module3_tensorrt/                TRT 引擎 + 异步推理 + ROS2 (Jetson)
  setup_env.sh                   JetPack 6.2 / TRT 环境校验
  calibrator.py                  INT8 实景校准 (≥500 帧厂区 RGB)
  build_engine.py                ONNX → TRT (FP16 / INT8 / 混合)
  async_infer.py                 CUDA stream 异步 IO/计算解耦
  scheduler.py                   nice + cgroup + CPU 亲和
  vla_node.py                    ROS2 节点: RGB+指令 → TRT → /cmd_vel_raw

module4_evaluation/              实验评估 (PC)
  run_benchmark.py               6 条件对比基准
  plot_results.py                学术格式出图

module5_visualization/           launch + RViz + 跨机
  vla_realrobot.launch.py        真机轻量模式
  vla_replay.launch.py           bag 回放模式
  vla.rviz                       RViz 配置
  cross_machine_dds.md           DDS 跨机通信

docs/
  master_plan.md                 项目总纲 (v1.0)
  interface_contract_and_data_schema.md  接口契约与数据格式
  decisions.md                   技术决策日志
  stage1_data_pipeline_plan.md   阶段 1 详细设计
```

---

## 与世界模型安全底座的关系

已有的 `ranger_world_model` 代码包（在 `/home/zbx/Downloads/factory_vla/ranger_world_model/`）：
- 包括了 5 个 ROS2 包：检测/预测/安全层/任务调度/评估
- **本项目不改它**，只通过 ROS2 topic 对接
- VLA 发布 `/cmd_vel_raw` → 安全层消费 → 安全层发布 `/cmd_vel`
- 安全层保证「避障 > 语义」（硬保证）

---

## 已定技术参数

| 项目 | 值 |
|------|-----|
| VLA 输入 | RGB 640×480 + 自然语言指令 |
| VLA 输出 | 7 类离散意图 + 2 档速度 |
| 意图集 | STOP(0)/FORWARD(1)/BACKWARD(2)/F_LEFT(3)/F_RIGHT(4)/SPIN_L(5)/SPIN_R(6) |
| 速度档位 | SLOW(v=0.30,w=0.60) / NORMAL(v=0.60,w=1.00) |
| 模型主干 | SmolVLM2-500M（冻结），LoRA rank=16, alpha=32 |
| 动作头 | 单次前向分类 (7 意图 + 2 档位)，chunk=1，无迭代 |
| 部署 | TRT 三引擎：视觉 FP16 / 语言 INT8(实景校准) / 动作 FP16 |
| INT8 校准集 | 真机厂区 ≥500 帧 RGB，非通用数据集 |
| 安全层 | 复用已有 `predictive_safety_controller` |
| 系统模式 | 无地图 — 不开 Fast-LIO / SLAM / Nav2 / map_server |
| 激光用途 | 原始 Mid360 PointCloud2 + 轮式里程计 → 仅局部避障 |
| ROS2 | Humble, Python 3.10 |
| 硬件 | Jetson Orin Nano 8GB, JetPack 6.2 |

---

## 7 类意图 cmd_vel 映射

| id | 意图 | vx | vy | wz |
|----|------|-----|-----|------|
| 0 | STOP | 0 | 0 | 0 |
| 1 | FORWARD | +V | 0 | 0 |
| 2 | BACKWARD | −V | 0 | 0 |
| 3 | FORWARD_LEFT | +V | 0 | +ω(钳制) |
| 4 | FORWARD_RIGHT | +V | 0 | −ω(钳制) |
| 5 | SPIN_LEFT | 0 | 0 | +ω |
| 6 | SPIN_RIGHT | 0 | 0 | −ω |

- 弧线 ω 必须钳制：`|ωz| ≤ |vx| / 0.4764`（防止底盘静默切成原地自转）
- 动作空间实现：`common/action_space.py`（单一真相源，被模块 1 和模块 3 共用）

---

## 话题契约

| 方向 | 话题 | 类型 |
|------|------|------|
| VLA 订阅 | `/camera/color/image_raw` | `sensor_msgs/Image` |
| VLA 订阅 | `/vla/instruction` | `std_msgs/String` (latched) |
| VLA 发布 | `/cmd_vel_raw` | `geometry_msgs/Twist` |
| VLA 发布 | `/vla/intent` | `std_msgs/String` |
| 安全层输出 | `/cmd_vel` | `geometry_msgs/Twist` |

---

## 开发阶段

| 阶段 | 内容 | 状态 |
|------|------|------|
| 阶段 1 | 数据流水线 (record/clean/align/convert) | **← 当前** |
| 阶段 2 | LoRA 微调 + 动作头训练 + ONNX 导出 | 待开始 |
| 阶段 3 | TRT 三引擎 + 异步推理 + ROS2 节点 | 待开始 |
| 阶段 4 | 接入安全层 + 真机联调 | 待开始 |
| 阶段 5 | 4 组实验 + 出图出表 | 待开始 |
| 阶段 6 | 论文撰写 | 待开始 |

---

## 工作原则

- **每个阶段独立可交付**：任何阶段停下都有可 demo 的东西
- **先跑通再优化**：别在第一步追求完美
- **不改已有世界模型代码**：VLA 全部新文件，通过 topic 解耦
- **写完一个脚本立刻单独验证**：不等全写完再调试
- **决策就记录**：写入 `docs/decisions.md`
- **Git commit 粒度**：每个脚本验证通过后 commit
- **单一真相源**：动作空间只有 `common/action_space.py` 一份，正反映射必须自洽
