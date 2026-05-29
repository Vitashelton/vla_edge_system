# -*- coding: utf-8 -*-
"""
plot_results.py  —  模块4-4：学术格式表格与图表
================================================================================
读 bench/*.json（各方案各一个），生成：
  - comparison_table.csv / .md   对比表（论文可直接用）
  - latency_bar.png              平均/最大延迟柱状图
  - fps_acc.png                  帧率 vs 准确率（双轴）
  - gpu_bar.png                  GPU 占用柱状图
适配期刊排版：无衬线字体、矢量友好、300dpi。

用法： python3 plot_results.py --bench-dir ./bench --out ./figures
"""
import argparse
import csv
import glob
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update({
    "font.size": 11, "font.family": "DejaVu Sans",
    "axes.grid": True, "grid.alpha": 0.3, "figure.dpi": 150,
})

# 推荐展示顺序（缺失自动跳过）
ORDER = ["pytorch", "onnx", "fp16", "int8_general", "int8_real", "mixed_async"]
LABELS = {"pytorch": "PyTorch", "onnx": "ONNX", "fp16": "TRT-FP16",
          "int8_general": "INT8-通用", "int8_real": "INT8-实景",
          "mixed_async": "混合+异步"}


def load(bench_dir):
    data = {}
    for fp in glob.glob(os.path.join(bench_dir, "*.json")):
        d = json.load(open(fp))
        data[d.get("tag", os.path.basename(fp)[:-5])] = d
    tags = [t for t in ORDER if t in data] + [t for t in data if t not in ORDER]
    return data, tags


def write_table(data, tags, out):
    cols = ["tag", "mean_ms", "max_ms", "p99_ms", "jitter_std_ms", "fps",
            "accuracy"]
    rows = []
    for t in tags:
        d = data[t]
        rows.append([LABELS.get(t, t)] + [d.get(c) for c in cols[1:]] +
                    [(d.get("gpu_util_pct") or {}).get("mean"),
                     (d.get("ram_mb") or {}).get("max")])
    header = ["方案", "平均延迟(ms)", "最大延迟(ms)", "p99(ms)", "抖动σ(ms)",
              "FPS", "准确率", "GPU均值(%)", "RAM峰值(MB)"]
    with open(os.path.join(out, "comparison_table.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)
    with open(os.path.join(out, "comparison_table.md"), "w", encoding="utf-8") as f:
        f.write("| " + " | ".join(header) + " |\n")
        f.write("|" + "---|" * len(header) + "\n")
        for r in rows:
            f.write("| " + " | ".join("" if v is None else str(v) for v in r) + " |\n")


def bar(ax, tags, data, key, label, color):
    xs = [LABELS.get(t, t) for t in tags]
    ys = [data[t].get(key) or 0 for t in tags]
    ax.bar(xs, ys, color=color)
    ax.set_ylabel(label)
    ax.tick_params(axis="x", rotation=20)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bench-dir", default="./bench")
    p.add_argument("--out", default="./figures")
    args = p.parse_args()
    os.makedirs(args.out, exist_ok=True)
    data, tags = load(args.bench_dir)
    if not tags:
        print("未找到 bench/*.json"); return

    write_table(data, tags, args.out)

    # 延迟柱状（均值+最大）
    fig, ax = plt.subplots(figsize=(7, 4))
    import numpy as np
    x = np.arange(len(tags)); wbar = 0.38
    ax.bar(x - wbar/2, [data[t].get("mean_ms") or 0 for t in tags], wbar,
           label="平均", color="#4C72B0")
    ax.bar(x + wbar/2, [data[t].get("max_ms") or 0 for t in tags], wbar,
           label="最大", color="#DD8452")
    ax.set_xticks(x); ax.set_xticklabels([LABELS.get(t, t) for t in tags], rotation=20)
    ax.set_ylabel("延迟 (ms)"); ax.legend()
    fig.tight_layout(); fig.savefig(os.path.join(args.out, "latency_bar.png"))

    # FPS vs 准确率 双轴
    fig, ax1 = plt.subplots(figsize=(7, 4))
    bar(ax1, tags, data, "fps", "FPS", "#55A868")
    ax2 = ax1.twinx()
    ax2.plot([LABELS.get(t, t) for t in tags],
             [(data[t].get("accuracy") or 0) for t in tags], "r-o", label="准确率")
    ax2.set_ylabel("指令准确率", color="r")
    fig.tight_layout(); fig.savefig(os.path.join(args.out, "fps_acc.png"))

    # GPU 占用
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar([LABELS.get(t, t) for t in tags],
           [(data[t].get("gpu_util_pct") or {}).get("mean") or 0 for t in tags],
           color="#C44E52")
    ax.set_ylabel("GPU 占用均值 (%)"); ax.tick_params(axis="x", rotation=20)
    fig.tight_layout(); fig.savefig(os.path.join(args.out, "gpu_bar.png"))

    print(f"表与图已写入 {args.out}")


if __name__ == "__main__":
    main()
