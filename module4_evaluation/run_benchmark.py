# -*- coding: utf-8 -*-
"""
run_benchmark.py  —  模块4-1/2：性能基准与指标统计
================================================================================
对一套引擎/模型测量论文所需指标，写出 <out>/<tag>.json：
  平均延迟、最大延迟、p99 延迟、延迟标准差(抖动)、帧率、
  GPU/CPU/内存占用(采样 tegrastats)、指令准确率(对测试集)。

对比组各跑一次、换不同 --tag 即可（PyTorch/ONNX/TRT-FP16/INT8通用/INT8实景/混合+异步）。

用法（Jetson 上）：
  python3 run_benchmark.py --engine vision_int8_real.plan --tag int8_real \
      --manifest ~/vla_dataset/dataset/manifest_test.jsonl --out ./bench
"""
import argparse
import json
import os
import re
import subprocess
import threading
import time

import numpy as np


class TegrastatsSampler(threading.Thread):
    """后台采样 tegrastats，解析 GPU/RAM 占用。"""
    def __init__(self, interval_ms=200):
        super().__init__(daemon=True)
        self.interval_ms = interval_ms
        self.gpu, self.ram = [], []
        self._stop = threading.Event()
        self.proc = None

    def run(self):
        try:
            self.proc = subprocess.Popen(
                ["tegrastats", "--interval", str(self.interval_ms)],
                stdout=subprocess.PIPE, text=True)
        except Exception:
            return
        for line in self.proc.stdout:
            if self._stop.is_set():
                break
            g = re.search(r"GR3D_FREQ (\d+)%", line)
            r = re.search(r"RAM (\d+)/(\d+)MB", line)
            if g:
                self.gpu.append(int(g.group(1)))
            if r:
                self.ram.append(int(r.group(1)))

    def stop(self):
        self._stop.set()
        if self.proc:
            self.proc.terminate()

    def summary(self):
        f = lambda a: {"mean": round(float(np.mean(a)), 1),
                       "max": int(np.max(a))} if a else None
        return {"gpu_util_pct": f(self.gpu), "ram_mb": f(self.ram)}


def bench_latency(runner, iters, warmup):
    feed = {inp["name"]: np.random.randn(*inp["shape"]).astype(np.float32)
            for inp in runner.inputs}
    for _ in range(warmup):
        runner.infer_async(feed)
    lat = []
    for _ in range(iters):
        t0 = time.perf_counter()
        runner.infer_async(feed)
        lat.append((time.perf_counter() - t0) * 1000)
    lat = np.array(lat)
    return {
        "mean_ms": round(float(lat.mean()), 3),
        "max_ms": round(float(lat.max()), 3),
        "p99_ms": round(float(np.percentile(lat, 99)), 3),
        "jitter_std_ms": round(float(lat.std()), 3),
        "fps": round(1000.0 / float(lat.mean()), 2),
    }


def eval_accuracy(runner, manifest, input_size):
    """对测试集算意图准确率。TODO[adapt]: 串接完整子图后替换为真实前处理/串接。"""
    if not manifest or not os.path.exists(manifest):
        return None
    from PIL import Image
    sys_path = os.path.join(os.path.dirname(__file__), "..", "common")
    import sys; sys.path.append(sys_path)
    correct = total = 0
    feed_name = runner.inputs[0]["name"]
    for line in open(manifest, encoding="utf-8"):
        r = json.loads(line)
        img = np.asarray(Image.open(r["image"]).convert("RGB").resize(
            (input_size, input_size)), dtype=np.float32) / 255.0
        x = img.transpose(2, 0, 1)[None]
        out = runner.infer_async({feed_name: x})
        pred = int(list(out.values())[0].reshape(-1).argmax())
        correct += int(pred == r["intent"]); total += 1
    return round(correct / max(1, total), 4)


def main():
    p = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument("--engine", required=True)
    p.add_argument("--tag", required=True, help="本次方案标签，作为输出文件名")
    p.add_argument("--manifest", default=None, help="测试集 manifest（算准确率）")
    p.add_argument("--out", default="./bench")
    p.add_argument("--iters", type=int, default=300)
    p.add_argument("--warmup", type=int, default=30)
    p.add_argument("--input-size", type=int, default=384)
    args = p.parse_args()
    os.makedirs(args.out, exist_ok=True)

    import sys
    sys.path.append(os.path.join(os.path.dirname(__file__), "..", "module3_tensorrt"))
    from async_infer import TRTRunner

    runner = TRTRunner(args.engine)
    sampler = TegrastatsSampler(); sampler.start(); time.sleep(0.5)
    metrics = bench_latency(runner, args.iters, args.warmup)
    sampler.stop(); time.sleep(0.3)
    metrics.update(sampler.summary())
    metrics["accuracy"] = eval_accuracy(runner, args.manifest, args.input_size)
    metrics["tag"] = args.tag

    out = os.path.join(args.out, f"{args.tag}.json")
    with open(out, "w") as f:
        json.dump(metrics, f, indent=2)
    print(json.dumps(metrics, indent=2, ensure_ascii=False))
    print(f"\n已写 {out}。所有方案跑完后用 plot_results.py 出图出表。")


if __name__ == "__main__":
    main()
