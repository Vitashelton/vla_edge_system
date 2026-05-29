# -*- coding: utf-8 -*-
"""
calibrator.py  —  模块3：INT8 熵校准器（支持"通用"与"机器人实景"两种校准集）
================================================================================
创新点4① 的核心：用机器人【实景】数据校准 INT8，比用通用数据集精度更高。
本类喂给 TensorRT 一批代表性输入，统计激活分布来定量化尺度。

calibration_dir 指向一个目录：
  - 视觉子图：放校准用的图像（jpg/png），脚本会按目标尺寸预处理。
  - "通用模式" vs "实景模式" 只是换不同的 calibration_dir：
      通用：ImageNet/COCO 等抽样；实景：模块1 采集的机器人现场图像。
"""
import os
import numpy as np
import tensorrt as trt
import pycuda.driver as cuda


class ImageCalibrator(trt.IInt8EntropyCalibrator2):
    def __init__(self, calibration_dir, cache_file, input_shape, batch_size=8,
                 max_samples=512):
        super().__init__()
        self.cache_file = cache_file
        self.batch_size = batch_size
        self.c, self.h, self.w = input_shape    # (C,H,W)
        files = [os.path.join(calibration_dir, f)
                 for f in os.listdir(calibration_dir)
                 if f.lower().endswith((".jpg", ".jpeg", ".png"))]
        self.files = files[:max_samples]
        self.idx = 0
        nbytes = batch_size * self.c * self.h * self.w * np.float32().nbytes
        self.device_input = cuda.mem_alloc(nbytes)
        print(f"[校准] 来源={calibration_dir} 样本={len(self.files)} "
              f"batch={batch_size} shape={input_shape}")

    def _load_batch(self):
        from PIL import Image
        batch = self.files[self.idx:self.idx + self.batch_size]
        if not batch:
            return None
        arr = np.zeros((len(batch), self.c, self.h, self.w), dtype=np.float32)
        for i, fp in enumerate(batch):
            img = Image.open(fp).convert("RGB").resize((self.w, self.h))
            x = np.asarray(img, dtype=np.float32) / 255.0      # TODO[adapt]: 改成与训练一致的归一化
            arr[i] = x.transpose(2, 0, 1)
        self.idx += len(batch)
        return np.ascontiguousarray(arr)

    def get_batch_size(self):
        return self.batch_size

    def get_batch(self, names):
        arr = self._load_batch()
        if arr is None:
            return None
        cuda.memcpy_htod(self.device_input, arr)
        return [int(self.device_input)]

    def read_calibration_cache(self):
        if os.path.exists(self.cache_file):
            with open(self.cache_file, "rb") as f:
                return f.read()
        return None

    def write_calibration_cache(self, cache):
        with open(self.cache_file, "wb") as f:
            f.write(cache)
