# -*- coding: utf-8 -*-
"""
export_onnx.py  —  模块2-4：子图拆分导出 ONNX（创新点4"子图拆分部署"的物质基础）
================================================================================
把模型拆成三个独立 ONNX，分别交给 TensorRT 做不同精度（视觉 FP16/INT8、编码层
FP16、动作头 INT8）：
  ① vision_encoder.onnx   图像 → 视觉特征
  ② vlm_encoder.onnx      视觉特征 + 文本 token → 多模态融合特征
  ③ action_head.onnx      融合特征 → 意图/档位 logits（最简单、最稳）

为什么拆：整模型含动态文本长度与主干内部结构，直接导出易失败；拆开后每段都是
静态/可控的计算图，且能逐段配精度——这正是混合精度分层的前提。

⚠ 重要：①② 的导出切点高度依赖 SmolVLM2 的具体实现，本文件给出"结构正确、切点
待填"的脚手架。动作头 ③ 是你自研的，可直接、可靠导出（先把 ③ 跑通建立信心）。

用法：
  python3 export_onnx.py --ckpt ./runs/exp1/best.pt --out-dir ./onnx
"""
import argparse
import os

import torch

from model import VLANavModel, DEFAULT_BACKBONE
import sys
sys.path.append(os.path.join(os.path.dirname(__file__), "..", "common"))
from action_space import NUM_INTENTS, NUM_SPEED_LEVELS  # noqa: E402


def export_action_head(model, out_dir, feat_dim, opset=17):
    """③ 动作头：融合特征 → logits。最可靠，先跑通它。"""
    head = model.head.eval().cpu()
    dummy = torch.randn(1, feat_dim)
    path = os.path.join(out_dir, "action_head.onnx")
    torch.onnx.export(
        head, (dummy,), path,
        input_names=["feat"], output_names=["intent_logits", "speed_logits"],
        dynamic_axes={"feat": {0: "batch"}},
        opset_version=opset)
    print(f"✅ 导出 ③ {path}")


def export_vision_encoder(model, out_dir, opset=17):
    """① 视觉编码器：图像 → 视觉特征。"""
    # TODO[adapt]: 从 model.backbone 取出视觉塔子模块。SmolVLM2 通常是
    #   model.backbone.base_model.model.model.vision_model （peft 包了一层）
    #   先 print 模块树确认路径，再用一个 nn.Module 包装其 forward。
    print("⚠ ① vision_encoder 待填切点（见本函数 TODO[adapt]）")


def export_vlm_encoder(model, out_dir, opset=17):
    """② VLM 编码：视觉特征 + 文本 → 融合特征（取最后隐状态池化）。"""
    # TODO[adapt]: 把 model.encode() 的"接收视觉特征+文本→池化特征"部分单独包装。
    #   注意文本长度设为动态轴 dynamic_axes={"input_ids":{1:"seq"}}。
    print("⚠ ② vlm_encoder 待填切点（见本函数 TODO[adapt]）")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--ckpt", required=True)
    p.add_argument("--backbone", default=DEFAULT_BACKBONE)
    p.add_argument("--out-dir", default="./onnx")
    p.add_argument("--opset", type=int, default=17)
    args = p.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    model = VLANavModel(args.backbone)
    state = torch.load(args.ckpt, map_location="cpu")
    model.load_state_dict(state["model"], strict=False)
    model.eval()

    feat_dim = model.head.trunk[0].in_features
    export_action_head(model, args.out_dir, feat_dim, args.opset)
    export_vision_encoder(model, args.out_dir, args.opset)
    export_vlm_encoder(model, args.out_dir, args.opset)

    print("\n说明：先确保 ③ action_head.onnx 能被 TRT 成功 build（模块3），"
          "再回来逐个填 ①② 的切点。这样风险可控、进度可量化。")


if __name__ == "__main__":
    main()
