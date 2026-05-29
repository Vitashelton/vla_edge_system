# 接口契约 & 数据 Schema 文档（v0.1 草案）

> 本文件是整个项目的**设计地基**：动作空间、ROS2 接口、数据格式、坐标系约定。
> 所有模块（数据流水线 / 训练 / TensorRT / 实验 / 可视化）都以本文件为准。
> 标注 `【待确认】` 的项是基于当前信息的假设，需你确认后定稿。

---

## 0. 系统总览

- **架构路线**：路线 B —— 小 VLM 主干（SmolVLM2-500M 级，可替换）+ 自研轻量移动底盘动作头，定向 LoRA 微调。
- **载体**：AgileX Ranger Mini V2（4 轮独立转向，运动模式由 `cmd_vel` 内容自动切换）。
- **算力**：Jetson Orin Nano 8GB（Super Mode 已开，67 TOPS，JetPack 6.2 / CUDA 12.6 / TensorRT 10.x）。
- **感知分工**：
  - **VLA 输入**：仅 D435i RGB。
  - **局部避障层**：D435i Depth + Mid360 点云（无全局建图、不接 Fast-LIVO2）。
- **控制频率**：VLA 推理 5–10 Hz 出离散意图；底层控制器高频跟踪。
- **不可修改的边界**：底盘驱动、传感器驱动、TF、通信链路均已调通，本项目只在其上层开发。

---

## 1. 动作空间契约（核心）

### 1.1 离散意图集

动作头输出 = **意图分类 id** + **速度档位**。单次前向 + argmax，无迭代循环（对 TensorRT 量化与导出最友好）。

| id | 意图 | cmd_vel 输出 | 触发底盘模式 | 约束 |
|----|------|-------------|-------------|------|
| 0 | STOP | `vx=0, vy=0, ωz=0` | 全停 | |
| 1 | FORWARD | `vx=+V, ωz=0` | DUAL_ACKERMAN 直行 | |
| 2 | BACKWARD | `vx=−V, ωz=0` | DUAL_ACKERMAN 直行 | |
| 3 | FORWARD_LEFT | `vx=+V, ωz=+ω` | DUAL_ACKERMAN 弧线 | ω 需钳制（见 1.3） |
| 4 | FORWARD_RIGHT | `vx=+V, ωz=−ω` | DUAL_ACKERMAN 弧线 | ω 需钳制（见 1.3） |
| 5 | SPIN_LEFT | `vx=0, ωz=+ω` | SPINNING 原地自转 | |
| 6 | SPIN_RIGHT | `vx=0, ωz=−ω` | SPINNING 原地自转 | |
| 7 | STRAFE_LEFT（可选扩展） | `vy=+V, vx=0` | PARALLEL 斜行 | angular.z 被忽略 |
| 8 | STRAFE_RIGHT（可选扩展） | `vy=−V, vx=0` | PARALLEL 斜行 | angular.z 被忽略 |

**【待确认】** 一期是否只上 0–6 七类核心意图、暂不上平移（7/8）？这样可显著降低小样本数据需求，平移留作后期消融扩展。建议：**是**。

### 1.2 速度档位

| 档位 | 线速度 V | 角速度 ω（自转/弧线） |
|------|---------|----------------------|
| SLOW | 0.30 m/s | 0.60 rad/s |
| NORMAL | 0.60 m/s | 1.00 rad/s |

- 底盘硬上限：`max_linear=1.5 m/s`，`max_angular=4.8 rad/s`。出于室内安全，动作头档位**远低于硬上限**。
- **【待确认】** 是否需要 FAST 档位？默认只用 SLOW / NORMAL 两档。

### 1.3 阿克曼弧线的角速度钳制（防止静默切模式）

底盘逻辑：`vx≠0, ωz≠0` 且瞬时转弯半径 `R = |vx|/|ωz| < R_min(0.4764 m)` 时，会**自动从阿克曼切到原地自转**。为避免行为突变，映射层在生成 FORWARD_LEFT/RIGHT 时必须钳制：

```
omega_max_ackermann = |vx| / R_min       # R_min = 0.4764
omega_z = clamp(omega_z, -omega_max_ackermann, +omega_max_ackermann)
```

例：NORMAL 档 vx=0.60 → ωz 上限 ≈ 1.26 rad/s（取 1.00 安全）。

### 1.4 控制接口

- **指令话题**：`/cmd_vel`，类型 `geometry_msgs/msg/Twist`（已确认）。
- **运动模式无独立切换接口**：底盘在 `TwistCmdCallback` 内根据 `cmd_vel` 内容自动调用 `SetMotionMode()`。**我们不主动切模式，只构造正确的 cmd_vel**。
- 模式枚举（`MotionState.msg`）：DUAL_ACKERMAN(0) / PARALLEL(1) / SPINNING(2) / SIDE_SLIP(3)。SIDE_SLIP 不在指令路径中使用。

---

## 2. ROS2 话题契约

### 2.1 VLA 推理节点订阅

| 用途 | 话题 | 类型 | 频率 | 备注 |
|------|------|------|------|------|
| 视觉输入 | `/camera/color/image_raw` | `sensor_msgs/Image` | 30 Hz | 640×480，VLA 唯一视觉输入 |
| 文本指令 | `/vla/instruction` | `std_msgs/String` | 稀疏 | **本项目新建**，latched 语义（保持最近一条直到更新） |

### 2.2 VLA 推理节点发布

| 用途 | 话题 | 类型 | 频率 | 备注 |
|------|------|------|------|------|
| 底盘指令 | `/cmd_vel` | `geometry_msgs/Twist` | 5–10 Hz | 经避障仲裁后输出 |
| 意图状态（可视化/调试） | `/vla/intent` | 自定义/`std_msgs/String` | 5–10 Hz | 当前意图 id + 档位 + 置信度 |

### 2.3 局部避障层（不进 VLA）

| 用途 | 话题 | 类型 | 频率 | 备注 |
|------|------|------|------|------|
| 激光点云 | `/livox/lidar` | **Livox CustomMsg** | 10 Hz | 非 PointCloud2，需 `livox_ros_driver2` 消息定义反序列化 |
| 深度 | `/camera/depth/image_rect_raw` | `sensor_msgs/Image` | 30 Hz | 640×480 |
| 深度点云 | `/camera/depth/color/points` | `sensor_msgs/PointCloud2` | — | 已启用 |

### 2.4 状态/里程

| 用途 | 话题 | 类型 | 频率 | 备注 |
|------|------|------|------|------|
| 里程计 | `/odom` | `nav_msgs/Odometry` | 50 Hz | **始终发布**；位姿记录以此为准 |
| TF | `/tf`, `/tf_static` | — | — | `odom→base_link` 默认**不发**（`publish_odom_tf=false`） |

---

## 3. 避障优先级仲裁（模块3.6）

VLA 语义意图与局部避障之间的仲裁逻辑（避障优先级 > 语义指令）：

```
intent_cmd  = VLA 推理输出（5–10 Hz）
safety_cmd  = 局部避障层基于 Mid360 + Depth 的安全约束

if 避障层检测到前向障碍距离 < d_safe:
    封锁/降速对应方向的 intent_cmd（前向类意图）
    必要时强制 STOP 或允许 SPIN/BACKWARD 脱困
final_cmd = 安全约束后的 cmd_vel
```

- **【待确认】** 局部避障层是「你已有的现成模块」还是「需要我新建一个轻量避障节点」？
  这决定我推理节点的结构：是只做仲裁，还是连避障判定一起实现。

---

## 4. 坐标系（TF）约定

```
odom ──→ base_link ──┬──→ livox_frame  (0.30, 0, 0.70), pitch=30°
                     └──→ camera_link  (0.35, 0, 0.60)
```

- 里程计 50 Hz（`ranger_base_node` 发布）。
- 可视化/回放（模块5）若需完整 TF 链：开启 `publish_odom_tf` 或追加 odom→base_link 发布器。

---

## 5. 数据 Schema（模块1 / 模块2 共用）

### 5.1 单帧同步样本（对齐后）

| 字段 | 来源 | 说明 |
|------|------|------|
| `timestamp` | 对齐主时钟 | 统一到目标帧率 |
| `image` | `/camera/color/image_raw` | RGB 640×480，VLA 输入 |
| `instruction` | `/vla/instruction` | latched 文本（保持最近一条） |
| `pose` | `/odom` | 位置 + 朝向 + twist，用于清洗与轨迹 |
| `action_label` | 由实际下发的 `/cmd_vel` **反向映射** | 意图 id + 速度档位（见 5.2） |
| `depth`（可选） | `/camera/depth/image_rect_raw` | 仅用于清洗/避障上下文 |
| `lidar`（可选） | `/livox/lidar` | 仅用于清洗（丢包/碰撞检测） |

### 5.2 动作标签自动生成（关键技巧）

数据采集时用遥操作（手柄/键盘）驱动 → `cmd_vel` 被记录 → 用**第 1 节映射逻辑的逆运算**把每条 `cmd_vel` 反解成离散意图 id + 档位。这样标签**自动生成、无需人工标注**，且与部署期的正向映射严格对称。

```
反向映射规则：
  vx≈0, vy≈0, ωz≈0           → STOP(0)
  vx>0, ωz≈0                  → FORWARD(1)
  vx<0, ωz≈0                  → BACKWARD(2)
  vx>0, ωz>0                  → FORWARD_LEFT(3)
  vx>0, ωz<0                  → FORWARD_RIGHT(4)
  vx≈0, ωz>0                  → SPIN_LEFT(5)
  vx≈0, ωz<0                  → SPIN_RIGHT(6)
  vy>0 (vx≈0)                 → STRAFE_LEFT(7)   # 若启用
  vy<0 (vx≈0)                 → STRAFE_RIGHT(8)  # 若启用
档位：按 |v| 阈值分到 SLOW / NORMAL
```

### 5.3 动作预测时域（chunk）

- 一期：预测**下一个意图**（chunk=1），简单稳健。
- 扩展：预测 K 步意图序列（借鉴 action chunking）。`chunk_size` 设为超参。
- **【待确认】** 一期定 chunk=1？建议：**是**。

### 5.4 录制话题清单（模块1 bag）

```
/camera/color/image_raw        # RGB（VLA 输入 + 可视化）
/camera/depth/image_rect_raw   # 深度（清洗，可选）
/vla/instruction               # 文本指令
/cmd_vel                       # 反解动作标签
/odom                          # 位姿
/livox/lidar                   # 激光（清洗：丢包/碰撞，需 livox 消息定义）
/tf  /tf_static                # 回放/可视化（可选）
```

- RGB 640×480@30Hz 体积大：建议录制时 throttle 到 ~10Hz（匹配 VLA 频率与激光频率），或全速录制、在对齐阶段降采样。
- 支持**分段存储**（按时间/大小切分 bag）。

---

## 6. 数据清洗规则（模块1.2）

| 脏数据类型 | 检测依据 |
|-----------|---------|
| 黑屏/过曝 | 图像平均亮度越界 或 方差过低 |
| 激光丢包 | `/livox/lidar` 点数骤降 或 消息间隔 > 阈值 |
| 碰撞 | `/odom` 或 IMU 加速度尖峰；指令非零但速度骤停 |
| 轨迹抖动 | `/odom` 朝向高频振荡 |

---

## 7. 时序对齐规则（模块1.3）

- **统一目标帧率**：~10 Hz（匹配 VLA 推理率与激光率）。
- **对齐方式**：以 RGB 为主时间轴，用近似时间同步（`message_filters` ApproximateTimeSynchronizer + slop 窗口）对齐其余话题。
- **指令处理**：latched 语义——每帧绑定"当前生效"的最近一条指令，直到指令更新。

---

## 8. 数据集划分（模块1.4）

- 训练 / 验证 / 测试，建议 **70 / 15 / 15**，**按 episode（连续轨迹段）划分**，避免同一轨迹的相邻帧泄漏到不同集合。
- 输出数据统计报告：各意图类别样本数、指令分布、各 split 时长/帧数、脏数据剔除比例。
- **【待确认】** 划分比例与"按 episode 划分"是否认可？

---

## 9. 训练环境契约（模块2）

- 硬件：PC 6G + 服务器 12G。
- 框架：PyTorch + HuggingFace transformers（SmolVLM2 主干）。
- 显存适配：混合精度 + 梯度累积 + 小 batch。
- 定向 LoRA：**冻结 VLM 主干**，LoRA 微调连接层 + 训练自研动作头。
- 导出：标准 ONNX（**按子图拆分导出**：视觉编码器 / VLM 编码层 / 动作头分别导出，详见后续 TRT 文档）。

---

## 待确认项汇总

1. 一期只上 0–6 七类核心意图、暂不上平移（7/8）？
2. 速度档位是否只用 SLOW / NORMAL 两档？
3. 局部避障层是现成模块，还是需要我新建轻量避障节点？
4. chunk_size 一期定 1？
5. 数据集 70/15/15、按 episode 划分认可？
6. 确认 Mid360 仅用于局部避障，不进任何 SLAM/建图（Fast-LIVO2 不运行）？

---

*版本：v0.1 草案 · 待上述确认后升为 v1.0 定稿*
