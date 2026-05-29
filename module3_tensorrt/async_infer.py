# -*- coding: utf-8 -*-
"""
async_infer.py  —  模块3-4：TensorRT 异步推理（CUDA stream 解耦 IO 与计算）
================================================================================
封装一个 TRTRunner：加载 .plan 引擎，用独立 CUDA stream 做 H2D拷贝→推理→D2H拷贝
的异步流水，使数据搬运与计算重叠。对应创新点4③（引擎级异步，区别于模型自带的
动作块执行级异步）。

依赖：tensorrt, pycuda
"""
import numpy as np
import tensorrt as trt
import pycuda.driver as cuda
import pycuda.autoinit  # noqa: F401  初始化 CUDA 上下文

TRT_LOGGER = trt.Logger(trt.Logger.WARNING)


class TRTRunner:
    def __init__(self, engine_path):
        with open(engine_path, "rb") as f, trt.Runtime(TRT_LOGGER) as rt:
            self.engine = rt.deserialize_cuda_engine(f.read())
        self.context = self.engine.create_execution_context()
        self.stream = cuda.Stream()
        self._bind()

    def _bind(self):
        """为每个 I/O 张量分配主机(pinned)与设备内存。"""
        self.inputs, self.outputs, self.bindings = [], [], []
        for i in range(self.engine.num_io_tensors):
            name = self.engine.get_tensor_name(i)
            shape = self.context.get_tensor_shape(name)
            dtype = trt.nptype(self.engine.get_tensor_dtype(name))
            size = trt.volume(shape)
            host = cuda.pagelocked_empty(size, dtype)        # pinned，利于异步拷贝
            dev = cuda.mem_alloc(host.nbytes)
            self.bindings.append(int(dev))
            rec = {"name": name, "host": host, "dev": dev, "shape": shape}
            if self.engine.get_tensor_mode(name) == trt.TensorIOMode.INPUT:
                self.inputs.append(rec)
            else:
                self.outputs.append(rec)
            self.context.set_tensor_address(name, int(dev))

    def infer_async(self, feed: dict):
        """
        feed: {输入张量名: np.ndarray}
        返回: {输出张量名: np.ndarray}
        全程在一条 stream 上异步，最后 synchronize 一次。
        """
        for inp in self.inputs:
            arr = np.ascontiguousarray(feed[inp["name"]].ravel().astype(inp["host"].dtype))
            inp["host"][:arr.size] = arr
            cuda.memcpy_htod_async(inp["dev"], inp["host"], self.stream)  # H2D 异步

        self.context.execute_async_v3(stream_handle=self.stream.handle)   # 计算异步

        results = {}
        for out in self.outputs:
            cuda.memcpy_dtoh_async(out["host"], out["dev"], self.stream)   # D2H 异步
        self.stream.synchronize()                                         # 等流水完成
        for out in self.outputs:
            results[out["name"]] = np.array(out["host"]).reshape(out["shape"])
        return results


if __name__ == "__main__":
    import argparse, time
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True)
    ap.add_argument("--iters", type=int, default=200)
    args = ap.parse_args()
    r = TRTRunner(args.engine)
    feed = {inp["name"]: np.random.randn(*inp["shape"]).astype(np.float32)
            for inp in r.inputs}
    for _ in range(20):
        r.infer_async(feed)        # 预热
    t0 = time.time()
    for _ in range(args.iters):
        r.infer_async(feed)
    dt = (time.time() - t0) / args.iters * 1000
    print(f"平均延迟 {dt:.2f} ms，约 {1000/dt:.1f} FPS")
