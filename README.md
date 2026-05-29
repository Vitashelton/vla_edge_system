# VLA 边缘机器人语义交互系统

基于 Jetson Orin Nano + TensorRT 的轻量 VLA 移动机器人语义交互系统。
架构：**VLA 轻量无地图模式**（视觉+语言→离散意图→复用安全层→Ranger Mini V2 底盘），
不启动 SLAM / Nav2，以兑现"无地图、低算力"的核心创新点。

完整设计见 `docs/master_plan.md`，接口/动作空间见 `docs/interface_contract_and_data_schema.md`。

## 目录结构

```
common/                 action_space.py(动作空间单一真相源) · bag_utils.py
module1_data_pipeline/  record_episode · clean_data · align_timestamps · convert_dataset
module2_training/       model · dataset · train · export_onnx
module3_tensorrt/       setup_env.sh · calibrator · build_engine · async_infer · scheduler · vla_node
module4_evaluation/     run_benchmark · plot_results
module5_visualization/  vla_realrobot.launch · vla_replay.launch · vla.rviz · cross_machine_dds.md
docs/                   master_plan.md · interface_contract_and_data_schema.md
```

## 就绪状态

| 部分 | 状态 |
|------|------|
| common/action_space.py | ✅ 自检通过，正反映射自洽 |
| 模块1（数据流水线，PC） | ✅ 接近即跑，按 `# TODO[adapt]` 微调（bag 存储格式等） |
| 模块4 / 模块5 | ✅ 接近即跑 |
| 模块2（训练，PC/服务器） | ⚙ 脚手架，需按 SmolVLM2 实际接口填 `# TODO[adapt]`（LoRA target_modules、子图切点） |
| 模块3（TensorRT，Jetson） | ⚙ 脚手架，需按你的 JetPack/TRT 版本与子图实际张量名适配 |

> 全局搜 `TODO[adapt]` 即可定位所有需要按你环境填写的点。

## 端到端流程

```bash
# ── PC：模块1 数据 ──
python3 module1_data_pipeline/record_episode.py --instruction "走到门口" --episode ep001 --output-dir ~/vla_dataset/raw
python3 module1_data_pipeline/clean_data.py --dataset-dir ~/vla_dataset/raw
python3 module1_data_pipeline/align_timestamps.py --dataset-dir ~/vla_dataset/raw --target-hz 10
python3 module1_data_pipeline/convert_dataset.py --dataset-dir ~/vla_dataset/raw --out-dir ~/vla_dataset/dataset

# ── PC/服务器：模块2 训练+导出 ──
python3 module2_training/train.py --data-dir ~/vla_dataset/dataset --out-dir ./runs/exp1
python3 module2_training/export_onnx.py --ckpt ./runs/exp1/best.pt --out-dir ./onnx

# ── Jetson：模块3 引擎+节点 ──
bash module3_tensorrt/setup_env.sh
python3 module3_tensorrt/build_engine.py --onnx onnx/action_head.onnx --fp16 --out action_head_fp16.plan
python3 module3_tensorrt/build_engine.py --onnx onnx/vision_encoder.onnx --int8 --calib-dir ~/vla_dataset/calib_real --out vision_int8_real.plan
# 真机：ros2 launch module5_visualization/vla_realrobot.launch.py engine:=<plan>

# ── Jetson：模块4 实验 ──（各方案换 --tag 跑一遍）
python3 module4_evaluation/run_benchmark.py --engine vision_int8_real.plan --tag int8_real --manifest ~/vla_dataset/dataset/manifest_test.jsonl
# PC：python3 module4_evaluation/plot_results.py --bench-dir ./bench --out ./figures
```

## 重要约定

- 采集数据时【关闭】安全层，录到的是操作员原始意图指令（动作标签来源）。
- VLA 节点输出 `/cmd_vel_raw`，由安全层裁决后出 `/cmd_vel` → "避障 > 语义"自动成立。
- 全程不开 slam_toolbox / fast_lio / nav2 / map_server。
