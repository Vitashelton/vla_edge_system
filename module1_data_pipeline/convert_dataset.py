# -*- coding: utf-8 -*-
"""
convert_dataset.py  —  模块1-4：转训练格式 + 自动打标签 + 数据集划分 + 统计报告
================================================================================
这是数据流水线的【闭环关键】：把对齐后的 cmd_vel 用 common/action_space.py 的
cmd_to_intent() 反解成离散意图标签，组装成统一训练清单，按 episode 划分，出报告。

输入：各 episode 的 aligned/aligned.jsonl（由 align_timestamps.py 产生）
输出（默认写到 <dataset-dir>/../dataset/）：
  manifest_train.jsonl / manifest_val.jsonl / manifest_test.jsonl
    每行：{"image": 绝对路径, "instruction": "...", "intent": 0~6,
           "speed_level": 0/1, "episode": "ep001"}
  stats_report.json / stats_report.md   —— 类别分布、各 split 规模、丢弃率等

用法：
  python3 convert_dataset.py --dataset-dir ~/vla_dataset/raw \
      --out-dir ~/vla_dataset/dataset --split 0.7 0.15 0.15 --seed 42
"""
import argparse
import json
import os
import random
import sys
from collections import Counter, defaultdict

sys.path.append(os.path.join(os.path.dirname(__file__), "..", "common"))
from action_space import cmd_to_intent, INTENT_NAMES, NUM_INTENTS, SPEED_LEVELS  # noqa: E402


def load_episode_samples(ep_dir):
    """读 aligned.jsonl，反解标签，返回该 episode 的样本列表。"""
    aligned = os.path.join(ep_dir, "aligned", "aligned.jsonl")
    if not os.path.exists(aligned):
        return [], 0
    out, dropped = [], 0
    with open(aligned, encoding="utf-8") as f:
        for line in f:
            s = json.loads(line)
            intent, speed = cmd_to_intent(s["vx"], s["vy"], s["wz"])
            if intent < 0:        # 无法归类（如平移），丢弃
                dropped += 1
                continue
            out.append({
                "image": os.path.abspath(os.path.join(ep_dir, "aligned", s["image"])),
                "instruction": s.get("instruction", ""),
                "intent": int(intent),
                "speed_level": int(speed),
                "episode": os.path.basename(ep_dir),
            })
    return out, dropped


def main():
    p = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument("--dataset-dir", required=True, help="raw 数据集根目录")
    p.add_argument("--out-dir", required=True, help="输出数据集目录")
    p.add_argument("--split", type=float, nargs=3, default=[0.7, 0.15, 0.15],
                   help="train/val/test 比例（按 episode 划分，防止帧泄漏）")
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    assert abs(sum(args.split) - 1.0) < 1e-6, "split 三个比例之和必须为 1"

    os.makedirs(args.out_dir, exist_ok=True)
    episodes = sorted(d for d in os.listdir(args.dataset_dir)
                      if os.path.isdir(os.path.join(args.dataset_dir, d)))

    # 1) 逐 episode 载入 + 反解标签
    ep_samples, total_dropped = {}, 0
    for ep in episodes:
        samples, dropped = load_episode_samples(os.path.join(args.dataset_dir, ep))
        total_dropped += dropped
        if samples:
            ep_samples[ep] = samples
    usable_eps = list(ep_samples.keys())
    if not usable_eps:
        print("没有可用样本，请先跑 align_timestamps.py")
        return

    # 2) 按 episode 划分（关键：同一条轨迹不跨集合，避免相邻帧泄漏）
    random.Random(args.seed).shuffle(usable_eps)
    n = len(usable_eps)
    n_tr = max(1, int(n * args.split[0]))
    n_va = max(0, int(n * args.split[1]))
    split_map = {
        "train": usable_eps[:n_tr],
        "val":   usable_eps[n_tr:n_tr + n_va],
        "test":  usable_eps[n_tr + n_va:],
    }

    # 3) 写 manifest + 统计
    stats = {"per_split": {}, "dropped_unclassifiable": total_dropped,
             "n_episodes": n, "split_episodes": {k: v for k, v in split_map.items()}}
    for split, eps in split_map.items():
        rows = [r for ep in eps for r in ep_samples[ep]]
        with open(os.path.join(args.out_dir, f"manifest_{split}.jsonl"),
                  "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        intent_cnt = Counter(r["intent"] for r in rows)
        speed_cnt = Counter(r["speed_level"] for r in rows)
        stats["per_split"][split] = {
            "n_episodes": len(eps),
            "n_frames": len(rows),
            "intent_distribution": {INTENT_NAMES[i]: intent_cnt.get(i, 0)
                                    for i in range(NUM_INTENTS)},
            "speed_distribution": {SPEED_LEVELS[s]["name"]: speed_cnt.get(s, 0)
                                   for s in SPEED_LEVELS},
        }

    with open(os.path.join(args.out_dir, "stats_report.json"),
              "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    # 4) 人类可读报告
    lines = ["# 数据集统计报告\n",
             f"- 可用 episode 数：{n}（不可归类帧已丢弃：{total_dropped}）\n"]
    for split in ("train", "val", "test"):
        s = stats["per_split"][split]
        lines.append(f"\n## {split}：{s['n_episodes']} episodes / {s['n_frames']} frames\n")
        lines.append("| 意图 | 帧数 |\n|---|---|\n")
        for name, c in s["intent_distribution"].items():
            lines.append(f"| {name} | {c} |\n")
    with open(os.path.join(args.out_dir, "stats_report.md"),
              "w", encoding="utf-8") as f:
        f.writelines(lines)

    print(f"完成。manifest 与 stats_report 写入 {args.out_dir}")
    for split in ("train", "val", "test"):
        s = stats["per_split"][split]
        print(f"  {split}: {s['n_episodes']} eps / {s['n_frames']} frames")
    print(f"  丢弃不可归类帧：{total_dropped}")
    # 类别不均衡提醒
    tr = stats["per_split"]["train"]["intent_distribution"]
    if tr and max(tr.values()) > 0:
        zeros = [k for k, v in tr.items() if v == 0]
        if zeros:
            print(f"  ⚠ 训练集中以下意图样本为 0：{zeros}（采集时需补这些动作）")


if __name__ == "__main__":
    main()
