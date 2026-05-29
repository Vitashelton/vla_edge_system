#!/usr/bin/env bash
# ============================================================================
# setup_env.sh  —  模块3-1：Jetson 环境校验（零基础）
# ----------------------------------------------------------------------------
# 作用：检查 JetPack / TensorRT / CUDA / PyCUDA 是否就位，提示 Super 模式与功耗。
# 用法： bash setup_env.sh
# 不修改任何系统文件，只读检查 + 打印建议。
# ============================================================================
set -u
echo "=================== Jetson 环境校验 ==================="

echo "[1] JetPack / L4T 版本："
if [ -f /etc/nv_tegra_release ]; then cat /etc/nv_tegra_release | head -1; else echo "  未找到 /etc/nv_tegra_release（不是 Jetson？）"; fi

echo "[2] CUDA："
if command -v nvcc >/dev/null 2>&1; then nvcc --version | grep release;
else echo "  nvcc 不在 PATH。建议加入 ~/.bashrc："; echo '    export PATH=/usr/local/cuda/bin:$PATH'; echo '    export LD_LIBRARY_PATH=/usr/local/cuda/lib64:$LD_LIBRARY_PATH'; fi

echo "[3] TensorRT（Python）："
python3 - <<'PY'
try:
    import tensorrt as trt
    print("  TensorRT", trt.__version__)
except Exception as e:
    print("  导入 tensorrt 失败：", e, "\n  Jetson 上 TRT 随 JetPack 预装，确认用系统 python3。")
PY

echo "[4] PyCUDA（异步推理需要）："
python3 - <<'PY'
try:
    import pycuda.driver as cuda
    print("  PyCUDA OK")
except Exception as e:
    print("  未装 PyCUDA：", e, "\n  安装： pip3 install pycuda  （或用 cuda-python 替代）")
PY

echo "[5] 算力模式（Super）与功耗："
if command -v nvpmodel >/dev/null 2>&1; then
  echo "  当前 nvpmodel： $(sudo nvpmodel -q 2>/dev/null | tail -1)"
  echo "  开 MAXN/Super： sudo nvpmodel -m 0 && sudo jetson_clocks"
else echo "  nvpmodel 不可用"; fi
echo "  实时功耗/占用可用： sudo tegrastats"

echo "======================================================="
echo "建议下一步： python3 build_engine.py --onnx action_head.onnx --fp16 --out action_head_fp16.plan"
