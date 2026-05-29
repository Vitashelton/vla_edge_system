# -*- coding: utf-8 -*-
"""
build_engine.py  —  模块3-2/3：ONNX → TensorRT 引擎（三套精度方案）
================================================================================
方案1：纯 FP16          --fp16
方案2：INT8             --int8 --calib-dir <通用 或 实景图像目录>
方案3：FP16/INT8 混合分层 --mixed   （视觉层 FP16、编码层 INT8，逐层设精度）
支持动态输入尺寸（用于 token 缩减/多分辨率消融）。

用法举例：
  python3 build_engine.py --onnx action_head.onnx --fp16 --out action_head_fp16.plan
  python3 build_engine.py --onnx vision_encoder.onnx --int8 \
      --calib-dir ~/vla_dataset/calib_real --out vision_int8_real.plan
"""
import argparse
import tensorrt as trt

TRT_LOGGER = trt.Logger(trt.Logger.WARNING)


def build(args):
    builder = trt.Builder(TRT_LOGGER)
    network = builder.create_network(
        1 << int(trt.NetworkDefinitionCreationFlag.EXPLICIT_BATCH))
    parser = trt.OnnxParser(network, TRT_LOGGER)
    with open(args.onnx, "rb") as f:
        if not parser.parse(f.read()):
            for i in range(parser.num_errors):
                print(parser.get_error(i))
            raise RuntimeError("ONNX 解析失败")

    config = builder.create_builder_config()
    config.set_memory_pool_limit(trt.MemoryPoolType.WORKSPACE,
                                 args.workspace_mb * (1 << 20))

    # ---- 动态输入尺寸：optimization profile ----
    if args.dynamic:
        profile = builder.create_optimization_profile()
        inp = network.get_input(0)
        # TODO[adapt]: 按实际输入张量名与维度设 min/opt/max
        name = inp.name
        profile.set_shape(name, args.min_shape, args.opt_shape, args.max_shape)
        config.add_optimization_profile(profile)

    # ---- 精度方案 ----
    if args.fp16 or args.mixed:
        config.set_flag(trt.BuilderFlag.FP16)
    if args.int8 or args.mixed:
        config.set_flag(trt.BuilderFlag.INT8)
        if args.calib_dir:
            from calibrator import ImageCalibrator
            config.int8_calibrator = ImageCalibrator(
                args.calib_dir, args.onnx + ".calib.cache",
                input_shape=tuple(args.calib_input_chw), batch_size=8)

    # ---- 方案3：混合精度分层（逐层指定精度）----
    if args.mixed:
        config.set_flag(trt.BuilderFlag.OBEY_PRECISION_CONSTRAINTS)
        for i in range(network.num_layers):
            layer = network.get_layer(i)
            nm = layer.name.lower()
            # 视觉特征相关层走 FP16（保精度），其余编码层走 INT8（提速）。
            # TODO[adapt]: 按你网络层名关键字调整匹配规则。
            if any(k in nm for k in ("vision", "patch", "conv", "embed")):
                layer.precision = trt.float16
            else:
                layer.precision = trt.int8
        print("已逐层设定混合精度（视觉→FP16，编码→INT8）")

    # ---- 构建并序列化 ----
    print("开始构建引擎（可能数分钟）...")
    serialized = builder.build_serialized_network(network, config)
    if serialized is None:
        raise RuntimeError("引擎构建失败")
    with open(args.out, "wb") as f:
        f.write(serialized)
    print(f"✅ 引擎已保存：{args.out}")


def main():
    p = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument("--onnx", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--fp16", action="store_true")
    p.add_argument("--int8", action="store_true")
    p.add_argument("--mixed", action="store_true", help="FP16/INT8 混合分层")
    p.add_argument("--calib-dir", default=None, help="INT8 校准图像目录(通用或实景)")
    p.add_argument("--calib-input-chw", type=int, nargs=3, default=[3, 384, 384],
                   help="校准输入 C H W（按视觉子图实际尺寸）")
    p.add_argument("--workspace-mb", type=int, default=2048)
    p.add_argument("--dynamic", action="store_true")
    p.add_argument("--min-shape", type=int, nargs="+", default=[1, 3, 384, 384])
    p.add_argument("--opt-shape", type=int, nargs="+", default=[1, 3, 384, 384])
    p.add_argument("--max-shape", type=int, nargs="+", default=[1, 3, 512, 512])
    args = p.parse_args()
    build(args)


if __name__ == "__main__":
    main()
