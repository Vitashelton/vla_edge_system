# 阶段 1：多模态数据流水线 — 详细设计

> **目标**：采集 50-100 条遥操作演示，自动生成 VLA 训练/验证/测试集。
> **工期**：1-1.5 周
> **前置条件**：底盘驱动 + 相机驱动 + 激光驱动（已有）正常运行。
> **当前状态**：4 个脚本骨架已写好，需按 `# TODO[adapt]` 适配环境后验证。

---

## 1. 输入输出

### 输入（ROS2 话题，均在真机上运行）

| 话题 | 类型 | 频率 | 用途 |
|------|------|------|------|
| `/camera/color/image_raw` | `sensor_msgs/Image` | ~30Hz | VLA 唯一视觉输入，640×480 |
| `/vla/instruction` | `std_msgs/String` | latched | 当前语义指令文本 |
| `/odom` | `nav_msgs/Odometry` | 50Hz | 机器人位姿，清洗/质量检测 |
| `/cmd_vel` | `geometry_msgs/Twist` | ~20Hz | 实际速度指令，标签反解来源 |
| `/livox/lidar` | `sensor_msgs/PointCloud2` | ~10Hz | 仅录制（清洗用），不用于训练 |

### 输出（数据集文件）

```
~/vla_dataset/
├── raw/                    # 原始 rosbag (mcap)
│   ├── ep001/
│   ├── ep002/
│   └── ...
├── dataset/                # 清洗+对齐+划分后的训练集
│   ├── train/
│   ├── val/
│   ├── test/
│   ├── metadata.json       # 每个 episode 的元信息
│   └── stats.json          # 统计报告
└── calib_real/             # INT8 实景校准帧 (≥500 帧 RGB，供模块3使用)
```

---

## 2. 遥操作数据采集协议

### 单次 episode 流程

```
1. 发布指令:
   ros2 topic pub /vla/instruction std_msgs/String "data: '去 A 点取货'"
2. 操作机器人执行指令对应的动作（键盘/手柄发 /cmd_vel）
3. 到达目标后清空指令:
   ros2 topic pub /vla/instruction std_msgs/String "data: ''"
4. 停止录制
```

### 指令覆盖目标（采集中均匀分布）

| 类别 | 示例指令 | 预期动作 |
|------|---------|---------|
| 直线前进 | "直行", "往前走", "去 A 点" | FORWARD |
| 转弯前进 | "左转", "右转去 B 区" | FORWARD → F_LEFT/F_RIGHT → FORWARD |
| 倒车 | "后退", "倒车到门口" | BACKWARD |
| 原地转向 | "掉头", "转一圈" | SPIN_L / SPIN_R |
| 停车 | "停下", "到了" | STOP |
| 复合指令 | "先去 A 再去 B" | 多种序列 |

### 数据量目标

- **50-100 个有效 episode**（清洗后保留）
- 每个 episode 5-15 秒
- 指令类别覆盖 ≥ 5 种
- 至少 2-3 个不同场景（走廊/车间/仓库）

---

## 3. 四个脚本详细规格

### 3.1 `record_episode.py` — 数据录制

**文件位置**：`module1_data_pipeline/record_episode.py`

**功能**：订阅所有目标话题，以 episode 为单位分段存储为 rosbag（mcap 格式）。

**核心逻辑**：

```python
class EpisodeRecorder:
    def __init__(self):
        # 1. 订阅 /camera/color/image_raw, /vla/instruction, /odom,
        #    /cmd_vel, /livox/lidar
        # 2. 维护 recording 状态和 episode 计数器
        # 3. 监听 /vla/instruction:
        #    - 消息由空变非空 → start_episode()
        #    - 消息由非空变空 → finish_episode()

    def start_episode(self):
        # 创建 mcap writer，开始写入所有订阅的消息

    def finish_episode(self):
        # 关闭 writer，写入 metadata（指令文本、时长、帧数）
        # 递增 episode 计数器
```

**参数**：
- `--output-dir`: rosbag 存储目录（默认 `~/vla_dataset/raw`）
- `--max-duration`: 单个 episode 最长录制时间（默认 30s，超时自动切断）
- `--format`: mcap（默认）

**验证标准**：
```bash
ros2 bag info ~/vla_dataset/raw/ep001/
# 应看到 /camera/color/image_raw, /vla/instruction, /odom, /cmd_vel, /livox/lidar
```

---

### 3.2 `clean_data.py` — 数据清洗

**文件位置**：`module1_data_pipeline/clean_data.py`

**功能**：回放 rosbag，逐帧检查质量，剔除不合格的 episode。

**清洗规则**：

| 检测项 | 判定条件 | 动作 |
|--------|---------|------|
| 黑屏 | RGB 平均亮度 < 20 或像素方差 < 50 | 剔除该帧 |
| 激光丢包 | 点云点数 < 正常中位数的 50% | 标记（不剔除，仅记录到报告） |
| 碰撞/急刹 | odom 推算加速度绝对值 > 3 m/s² | 剔除该 episode |
| 轨迹抖动 | 航向角变化率 > 30 deg/s 且持续 > 0.3s | 剔除该 episode |
| 过短 episode | 有效帧 < 2 秒（20 帧 @ 10Hz） | 删除该 episode |
| 无指令 episode | 整个 episode 内 /vla/instruction 始终为空 | 删除该 episode |

**输出**：
- `~/vla_dataset/raw/cleaning_report.json`：每个 episode 的清洗结果

**验证标准**：人工抽查 3 个被拒绝的 episode，确认不是误杀。

---

### 3.3 `align_timestamps.py` — 时间对齐

**文件位置**：`module1_data_pipeline/align_timestamps.py`

**功能**：以 RGB 帧的时间戳为主轴，将对齐到统一 10Hz。

**核心逻辑**：

```python
def align_episode(bag_path, target_hz=10.0):
    """
    1. 读取 RGB 帧时间戳序列
    2. 以 1/target_hz 为间隔重采样
    3. 对每个采样时刻:
       - 取最近邻的 RGB 帧
       - 取最近邻的 odom 位姿
       - 取最近邻的 cmd_vel
       - 指令: 取该时刻的 latched 值
    4. 输出对齐后的样本序列
    """
```

**参数**：
- `--target-hz`: 目标帧率，默认 10.0
- `--max-dt`: 最大允许的时间偏差（默认 0.1s），超出则丢弃该帧
- `--dataset-dir`: rosbag 目录

**验证标准**：检查输出帧的帧间间隔，均值应接近 0.1s，标准差 < 0.02s。

---

### 3.4 `convert_dataset.py` — 格式转换 + 标签反解 + 数据集划分

**文件位置**：`module1_data_pipeline/convert_dataset.py`

**功能**：将对齐后的数据转为训练格式，从 cmd_vel 反解动作标签，按 episode 划分数据集。

**标签反解**：调用 `common/action_space.py` 的 `cmd_to_intent()`，不重复实现。

```python
from common.action_space import cmd_to_intent

# 对每个对齐后的帧:
intent_id, speed_level = cmd_to_intent(vx, vy, wz)
# 返回 (-1, -1) 表示无法归类 → 丢弃该帧
```

**数据集划分**：

```python
def split_dataset(episodes, train_ratio=0.70, val_ratio=0.15):
    """
    1. 打乱 episode 顺序（固定随机种子 seed=42）
    2. 按 episode 划分（不是按帧！）
    3. 输出 train/val/test 三个目录
    """
```

**每个样本的格式**（manifest.jsonl）：

```json
{"image": "ep001/000042.jpg", "instruction": "去 A 点取货", "intent": 1, "speed": 1, "vx": 0.58, "wz": 0.02}
```

**同时产出 INT8 校准集**：从训练集中均匀采样 ≥500 帧 RGB 存入 `~/vla_dataset/calib_real/`。

**输出**：
- `~/vla_dataset/dataset/train/`, `val/`, `test/`
- `~/vla_dataset/dataset/manifest_train.jsonl`, `manifest_val.jsonl`, `manifest_test.jsonl`
- `~/vla_dataset/dataset/metadata.json`
- `~/vla_dataset/dataset/stats.json`（总帧数、每类意图分布、每类指令分布、速度分布）
- `~/vla_dataset/calib_real/`（≥500 帧 RGB）

**验证标准**：
- `stats.json` 中各意图分布大致均衡（没有任何意图 < 5% 或 > 40%）
- 人工抽查 20 个样本，确认标签与 RGB 帧中的机器人行为一致
- 运行 `python3 common/action_space.py` 确认正反映射自洽

---

## 4. 开发 & 验证顺序

```
1. 阅读现有 4 个脚本，搜索 # TODO[adapt] 标注的适配点
2. 在真机上 python3 record_episode.py --instruction "直行" → 录 5 条测试
3. python3 clean_data.py → 验证清洗规则不误杀
4. python3 align_timestamps.py → 验证帧间间隔均匀
5. python3 convert_dataset.py → 验证标签反解正确
6. 正式采集 50-100 条 → 跑完整流水线 → 产出第一个可用数据集
```

## 5. 依赖

```bash
pip install rosbag2_py mcap numpy opencv-python tqdm
```

ROS2 Humble 环境（用于 rosbag2_py API 和 rclpy 消息反序列化）。

## 6. 注意事项

- 采集数据时**关闭安全层**，录到的 cmd_vel 是操作员原始意图（标签来源）
- `/vla/instruction` 是 latched 语义：每帧绑定"当前生效"的最近一条指令
- 动作标签反解只依赖 `common/action_space.py`，不要在 convert 脚本里重复实现映射逻辑
- INT8 校准帧从训练集均匀采样，保证场景/光照分布有代表性
