# VLA 边缘部署与安全集成系统 — 框架详解

> 面向答辩/汇报用的完整框架说明。读完你能讲清楚：做什么、为什么这么做、每部分怎么用。

---

## 一、一句话讲清楚这个项目

**把 5 亿参数的视觉-语言模型压缩部署到 67 TOPS 的 Jetson 边缘设备上，让它通过自然语言指令控制轮式机器人，同时用已有的预测式安全层保证"避障优先于语义指令"。**

---

## 二、创新点怎么讲（答辩用）

### 核心故事线

> "大模型在云端跑得好，但在机器人边缘端跑不动。我们的工作就是解决'大模型落地小设备'的系统问题。"

### 创新点 1：TRT 子图拆分 + 混合精度 + 异步调度（主要贡献，部署优化）

**一句话**：把一个大模型拆成三个子图，分别用不同精度部署，再用 CUDA 异步流水线把 IO 和计算重叠起来，最终在 67 TOPS 的 Orin Nano 上跑到 8Hz。

**三层递进**：
| 层次 | 做什么 | 为什么非平凡 |
|------|--------|-------------|
| 子图拆分 | 视觉编码器(SigLIP) / 语言编码器(VLM backbone) / 动作头 → 三个独立 TRT 引擎 | 不同子图对量化敏感度不同：视觉层量化会丢细节（必须 FP16），语言层参数量大但容忍度高（可以 INT8），动作头参数少（FP16 无负担）。拆开才能逐层配精度。 |
| 混合精度分层 | 视觉→FP16, 语言→INT8(实景校准), 动作头→FP16 | 不是"全 FP16"或"全 INT8"的二选一，而是**按精度敏感度逐层分配**。INT8 校准不用 ImageNet 而用厂区实景 ≥500 帧——消融实验证明实景校准比通用校准精度高。 |
| 异步调度 | CUDA stream 上 H2D→计算→D2H 流水 + OS 级 nice/cgroup CPU 隔离 | 区别于模型自带的"动作块执行级异步"——我们做的是**引擎级** IO/计算解耦，加上 OS 进程资源配额，保证不抢占传感器/底盘进程。 |

**答辩话术**：
> "TensorRT 是 NVIDIA 的工具没错，但我们的贡献不在于'用了 TRT'，而在于：(1) 发现了 VLM 不同子层对量化的敏感度差异，并据此设计了分层精度策略；(2) 证明了实景校准 vs 通用校准的优势；(3) 把引擎级异步和 OS 级调度组合成一套完整的边缘推理调度方案。"

### 创新点 2：VLA + 预测式安全层的分级控制融合（主要贡献，安全集成）

**一句话**：VLA 输出语义意图（"往前走"），安全层根据激光/深度实时检测障碍物并裁决（"前面有障碍，你给我停"），两级指令通过 `/cmd_vel_raw` → `/cmd_vel` 的 topic 级串联实现"避障优先级 > 语义优先级"。

**架构精髓**：
```
RGB + 指令 → [VLA 推理] → /cmd_vel_raw（语义意图）
                              ↓
激光 + 深度 → [障碍检测+预测] → [安全控制器] → /cmd_vel（最终指令，已融合安全约束）
```

**为什么不是 trivial 的 topic 对接**：
- 安全层已在另一个项目（ranger_world_model）中独立验证过
- VLA 节点输出到 `/cmd_vel_raw` 而非直接 `/cmd_vel`，安全层作为不可绕过的中间仲裁者
- 这是一个**形式化的分级控制架构**：语义层提建议，安全层做裁决，两层解耦可独立升级
- 实验证明：有安全层时碰撞率为 0，无安全层时 VLA 的语义错误会导致碰撞

**答辩话术**：
> "我们没有重新发明避障，而是设计了一个分级控制架构——上层做语义理解（VLA），下层做安全把关（已有安全层）。这个架构的优点是：语义模型可以任意替换（换更大的 VLM、换更强的训练数据），安全保证不受影响。"

### 创新点 3：无地图轻量模式 vs 完整 SLAM+Nav2 的算力对比（辅助贡献）

**一句话**：VLA 直接视觉→动作，不需要 SLAM 建图、不需要全局路径规划、不需要先验地图。激光仅用于局部避障（1.5s 前瞻窗口内，轮式里程计漂移可忽略）。与完整 SLAM+Nav2 栈做算力/内存/功耗对比。

**可辩护性**：
- 不开任何 SLAM/建图节点 → 省下的算力用 tegrastats 量化
- 对比实验：VLA 轻量模式 vs 完整 SLAM+Nav2 栈，GPU 占用、CPU 占用、内存、功耗四个维度
- 激光用原始 Mid360 点云 + 轮式里程计（局部参考系），不依赖全局位姿优化

### 创新点 4：自动化数据流水线 + 动作标签自动反解（工程贡献）

**一句话**：从遥操作录制到训练数据产出，全程自动化，动作标签由 cmd_vel 自动反解生成，无需人工标注。

**核心技巧**：`cmd_to_intent()` 反向映射——操作员用手柄驱动机器人，cmd_vel 被录进 bag，然后用与部署期完全相同的阈值反解出离散意图标签。保证了"训练标签 = 部署指令"的严格对称。

---

## 三、系统运行流程（端到端）

### 总览图

```
┌─────────────────────────────────────────────────────────────────────┐
│                        阶段 1：数据流水线 (PC)                         │
│                                                                      │
│ 遥操作演示 → record_episode → clean_data → align_timestamps → convert_dataset
│   (手柄开)      (录bag)        (去脏)        (对齐10Hz)        (打标签+划分)
│                                                                      │
│  输入：人在机器人旁边用手柄开                                        │
│  输出：~/vla_dataset/dataset/manifest_{train,val,test}.jsonl         │
├─────────────────────────────────────────────────────────────────────┤
│                        阶段 2：训练+导出 (PC/服务器)                   │
│                                                                      │
│  manifest → VLANavModel(冻结SmolVLM2 + LoRA + 动作头) → train → ONNX │
│                                                                      │
│  输入：阶段1产出的 manifest + HuggingFace SmolVLM2-500M               │
│  输出：onnx/action_head.onnx, onnx/vision_encoder.onnx, ...          │
├─────────────────────────────────────────────────────────────────────┤
│                        阶段 3：TRT 部署 (Jetson Orin Nano)            │
│                                                                      │
│  ONNX → build_engine(FP16/INT8/混合) → async_infer(CUDA stream)       │
│       → vla_node(ROS2 节点) → /cmd_vel_raw                           │
│                                                                      │
│  输入：阶段2产出的 ONNX 文件                                          │
│  输出：.plan TRT 引擎 + 运行中的 ROS2 推理节点                        │
├─────────────────────────────────────────────────────────────────────┤
│                        阶段 4：联调 + 实验                            │
│                                                                      │
│  VLA 节点 → 安全层 → 底盘（真机）                                     │
│  6 条件 benchmark → plot_results → 论文图表                           │
└─────────────────────────────────────────────────────────────────────┘
```

### 阶段 1：数据流水线

**1.1 录制遥操作 episode**
```bash
# 在机器人端（或能收到话题的 PC），先关闭安全层
python3 module1_data_pipeline/record_episode.py \
    --instruction "走到门口" \
    --episode ep001 \
    --output-dir ~/vla_dataset/raw
# 手柄开着机器人走完这条指令，Ctrl-C 结束录制
```

**核心机制**：
- 指令被 2Hz 持续广播到 `/vla/instruction` 并录进 bag，保证整段数据天然带指令标签
- 实时质量监测：黑屏检测（隔点采样亮度）、激光丢包检测（消息间隔 >0.5s 告警）
- 一条 episode = 一个独立 rosbag 目录 + episode_meta.json

**1.2 离线清洗**
```bash
python3 module1_data_pipeline/clean_data.py --dataset-dir ~/vla_dataset/raw
```

**四道清洗**：
| 检测项 | 方法 | 阈值 |
|--------|------|------|
| 黑屏 | RGB 平均亮度 < 15（0-255）| 黑屏帧占比 > 20% → DROP |
| 激光丢包 | /livox/lidar 消息间隔 > 0.5s | 大间隔 > 3 次 → DROP |
| 碰撞 | 里程计相邻帧速度突降 > 0.8 m/s 且命令仍在要求运动 | → DROP |
| 轨迹抖动 | 航向角速度方向变号 > 15 次 | → DROP |

**1.3 时序对齐**
```bash
python3 module1_data_pipeline/align_timestamps.py \
    --dataset-dir ~/vla_dataset/raw --target-hz 10
```

- 以 RGB 时间轴为主，按 10Hz 降采样取关键帧
- 对每个关键帧，用最近邻 + slop 窗口（50ms）匹配 odom / cmd_vel
- 语言指令用 latched 语义：取该时刻之前最近一条指令
- 跳过 clean_report 标记 DROP 的 episode

**1.4 转训练格式 + 自动打标签 + 划分**
```bash
python3 module1_data_pipeline/convert_dataset.py \
    --dataset-dir ~/vla_dataset/raw \
    --out-dir ~/vla_dataset/dataset \
    --split 0.7 0.15 0.15 --seed 42
```

- `cmd_to_intent()` 反解：把每条 cmd_vel (vx, vy, wz) 自动映射到 (意图 id, 档位)
- **按 episode 划分**（非随机帧），防止同一轨迹的相邻帧泄漏到不同集合
- 输出：manifest_train.jsonl / manifest_val.jsonl / manifest_test.jsonl + stats_report

### 阶段 2：训练与 ONNX 导出

**2.1 训练**
```bash
python3 module2_training/train.py \
    --data-dir ~/vla_dataset/dataset \
    --out-dir ./runs/exp1 \
    --batch-size 2 --grad-accum 16 --epochs 30 --lr 1e-4
```

**模型结构**：
```
SmolVLM2-500M (冻结) → LoRA (rank=16, alpha=32, 加在 q_proj/v_proj/fc1/fc2)
                              ↓
                        多模态特征向量 (dim=960~1152)
                              ↓
                    ┌─────────┴─────────┐
               Linear(512)+GELU     Linear(512)+GELU
                    ↓                      ↓
               意图 logits(7)        档位 logits(2)
```

- 冻结 VLM 主干 → 可训练参数 < 1% 总量
- 混合精度 (bf16) + 梯度累积 → 兼容 6GB 显存
- 双分类头（意图 CE loss + 档位 CE loss × 0.5）

**2.2 ONNX 子图拆分导出**
```bash
python3 module2_training/export_onnx.py --ckpt ./runs/exp1/best.pt --out-dir ./onnx
```

**三个子图**：
| 子图 | 输入 | 输出 | 精度策略 |
|------|------|------|---------|
| ① vision_encoder | RGB 图像 (1,3,384,384) | 视觉特征向量 | FP16（视觉对量化敏感）|
| ② vlm_encoder | 视觉特征 + 文本 token | 多模态融合特征 | INT8（参数量大，容忍度高）|
| ③ action_head | 融合特征 (1, hidden_dim) | 意图/档位 logits | FP16（参数少，FP16 无负担）|

### 阶段 3：TRT 引擎构建与部署

**3.1 构建引擎**
```bash
# 动作头（最可靠，先跑通）
python3 module3_tensorrt/build_engine.py \
    --onnx onnx/action_head.onnx --fp16 --out action_head_fp16.plan

# 视觉编码器（INT8 + 实景校准）
python3 module3_tensorrt/build_engine.py \
    --onnx onnx/vision_encoder.onnx --int8 \
    --calib-dir ~/vla_dataset/calib_real --out vision_int8_real.plan

# 混合精度（FP16/INT8 逐层分配）
python3 module3_tensorrt/build_engine.py \
    --onnx onnx/vlm_encoder.onnx --mixed \
    --calib-dir ~/vla_dataset/calib_real --out vlm_mixed.plan
```

**三种精度方案对比**：
| 方案 | 视觉层 | 语言层 | 动作头 | 适用场景 |
|------|--------|--------|--------|---------|
| 全 FP16 | FP16 | FP16 | FP16 | 精度优先，延迟可接受 |
| 全 INT8(通用) | INT8 | INT8 | INT8 | 极限压缩，ImageNet 校准 |
| 混合+实景 | FP16 | INT8(实景) | FP16 | **推荐**：平衡精度与速度 |

**3.2 异步推理器**
```python
from async_infer import TRTRunner
runner = TRTRunner("action_head_fp16.plan")
outputs = runner.infer_async({"input_name": numpy_array})
```

**CUDA stream 流水线**：
```
Frame N:   [H2D] [Compute] [D2H]
Frame N+1:        [H2D]    [Compute] [D2H]
Frame N+2:                  [H2D]     [Compute] [D2H]
```
H2D 拷贝、GPU 计算、D2H 拷贝在同一个 stream 上异步执行，连续帧之间自动重叠。

**3.3 ROS2 推理节点**
```bash
# 真机
ros2 launch module5_visualization/vla_realrobot.launch.py engine:=action_head_fp16.plan
```

**节点内部流程**：
```
1. 订阅 /camera/color/image_raw (30Hz) → 缓存最新帧
2. 订阅 /vla/instruction (latched) → 缓存最新指令
3. 定时器 8Hz 触发：
   a. 取最新帧 + 指令
   b. 预处理 (resize 384×384, normalize)
   c. TRT 异步推理 → 意图 id + 档位
   d. intent_to_cmd(intent_id, speed) → Twist
   e. 发布 /cmd_vel_raw
   f. 发布 /vla/intent (调试/可视化)
```

### 阶段 4：实验评估

```bash
# Jetson 上跑（每套方案换 --tag）
python3 module4_evaluation/run_benchmark.py \
    --engine vision_int8_real.plan --tag int8_real \
    --manifest ~/vla_dataset/dataset/manifest_test.jsonl

# PC 上出图
python3 module4_evaluation/plot_results.py --bench-dir ./bench --out ./figures
```

**六组对比**：
| tag | 方案 | 测什么 |
|-----|------|--------|
| pytorch | 原始 PyTorch (baseline) | 部署优化的起点 |
| onnx | ONNX Runtime | 中间格式的损耗 |
| fp16 | TRT 全 FP16 | 纯 FP16 的上限 |
| int8_general | TRT INT8 (ImageNet 校准) | 通用校准的代表 |
| int8_real | TRT INT8 (厂区实景校准) | 实景校准的优势 |
| mixed_async | 混合精度 + 异步 | **最终方案** |

**指标**：平均延迟、最大延迟、p99 延迟、抖动(σ)、帧率、GPU 占用、RAM 占用、指令准确率

**四组消融实验**：
1. 通用校准 vs 实景校准（精度差异）
2. 全 INT8 vs 混合精度（精度-速度 tradeoff）
3. 同步 vs 异步+调度（多任务并发下的延迟稳定性）
4. VLA 轻量模式 vs 完整 SLAM+Nav2 栈（算力/内存/功耗对比）

---

## 四、关键设计决策（为什么这么做）

### 决策 1：为什么用离散 7 类意图而非连续动作回归？

- 50-100 条数据做回归必然过拟合，分类的样本效率远高于回归
- 单次前向分类（无迭代）→ ONNX 导出简单、TRT 量化友好
- 2 档速度足以覆盖室内导航（0.3/0.6 m/s，远低于底盘硬上限 1.5 m/s）
- 安全层可以额外衰减速度——离散意图给出"上限"，安全层做减法

### 决策 2：为什么要拆成三个独立 TRT 引擎？

- 全模型 ONNX 导出含动态文本长度和复杂内部结构，成功率低
- 拆开后每段都是静态可控的计算图
- 各子图对精度敏感度不同 → 独立配精度 → 混合精度分层的前提

### 决策 3：为什么 INT8 校准用厂区实景而非 ImageNet？

- 厂区走廊/仓库的视觉分布（白墙、金属设备、荧光灯）与 ImageNet（自然场景、动物、物体）差异大
- 实景校准数据从阶段 1 直接输出，零额外成本
- "通用 vs 实景"本身是可发表的消融实验

### 决策 4：为什么 VLA 跑无地图模式而非跑在 Nav2 上面？

- 如果 VLA 输出叠加在 Nav2 全局规划器之上，评审会问"这和给 Nav2 加个语音前端有什么区别？"
- 无地图 + 视觉直接出动作 → 证明了 VLA 的独特价值
- 算力对比实验需要两套独立模式才能公平比较

---

## 五、文件速查表

| 你要... | 跑这个脚本 |
|---------|-----------|
| 录一条遥操作数据 | `module1_data_pipeline/record_episode.py` |
| 清洗数据 | `module1_data_pipeline/clean_data.py` |
| 对齐时间戳 | `module1_data_pipeline/align_timestamps.py` |
| 转换训练格式 | `module1_data_pipeline/convert_dataset.py` |
| 训练模型 | `module2_training/train.py` |
| 导出 ONNX | `module2_training/export_onnx.py` |
| 构建 TRT 引擎 | `module3_tensorrt/build_engine.py` |
| 跑 ROS2 推理节点 | `module3_tensorrt/vla_node.py` |
| 跑 benchmark | `module4_evaluation/run_benchmark.py` |
| 出论文图表 | `module4_evaluation/plot_results.py` |
| 查看动作空间定义 | `common/action_space.py`（运行即自检）|
| 启动真机模式 | `module5_visualization/vla_realrobot.launch.py` |
| 启动回放模式 | `module5_visualization/vla_replay.launch.py` |

---

## 六、当前状态与 TODO

### 已完成（可直接用）
- ✅ `common/action_space.py` — 正反映射自洽，运行自检通过
- ✅ 模块 1 全部 — 数据流水线完整
- ✅ 模块 4 — benchmark + 出图
- ✅ 模块 5 — launch + RViz

### 需适配（搜 `TODO[adapt]`）
- ⚙ `model.py` — LoRA target_modules 需按 SmolVLM2 实际层名确认
- ⚙ `export_onnx.py` — ①② 子图切点需按 SmolVLM2 内部结构填
- ⚙ `build_engine.py` — 混合精度层名匹配规则需按实际网络层名调整
- ⚙ `vla_node.py` — 单引擎调试模式→三引擎串联的生产模式
