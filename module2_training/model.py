# -*- coding: utf-8 -*-
"""
model.py  —  模块2-1：轻量 VLA 导航模型（B-精简）
================================================================================
结构 = 冻结的 SmolVLM2 主干（视觉-语言理解）+ LoRA(连接层) + 自研轻量动作头。
动作头是【单次前向分类】：输出意图 logits(7类) 与档位 logits(2类)，无迭代去噪，
对后续 TensorRT 量化/导出最友好（对应创新点4"子图拆分部署"）。

依赖：torch, transformers, peft
"""
import torch
import torch.nn as nn

from transformers import AutoModelForImageTextToText  # SmolVLM2 属此类
from peft import LoraConfig, get_peft_model

import sys, os
sys.path.append(os.path.join(os.path.dirname(__file__), "..", "common"))
from action_space import NUM_INTENTS, NUM_SPEED_LEVELS  # noqa: E402

# 主干默认 checkpoint（可替换；500M 级在 8GB Jetson 上留有余量）
DEFAULT_BACKBONE = "HuggingFaceTB/SmolVLM2-500M-Video-Instruct"


class ActionHead(nn.Module):
    """把主干的多模态特征映射到 意图 + 档位 两个分类头。"""
    def __init__(self, in_dim, hidden=512):
        super().__init__()
        self.trunk = nn.Sequential(
            nn.Linear(in_dim, hidden), nn.GELU(), nn.Dropout(0.1),
            nn.Linear(hidden, hidden), nn.GELU(),
        )
        self.intent = nn.Linear(hidden, NUM_INTENTS)
        self.speed = nn.Linear(hidden, NUM_SPEED_LEVELS)

    def forward(self, feat):
        h = self.trunk(feat)
        return self.intent(h), self.speed(h)


class VLANavModel(nn.Module):
    def __init__(self, backbone_name=DEFAULT_BACKBONE, lora_r=16, lora_alpha=32,
                 freeze_backbone=True):
        super().__init__()
        self.backbone = AutoModelForImageTextToText.from_pretrained(
            backbone_name, torch_dtype=torch.float32)

        # 1) 冻结主干（定向 LoRA 的前提）
        if freeze_backbone:
            for prm in self.backbone.parameters():
                prm.requires_grad = False

        # 2) 只在"连接层/投影层"上加 LoRA。
        # TODO[adapt]: target_modules 名称依 SmolVLM2 实现而定，先用常见线性层名，
        #   跑前用 `print([n for n,_ in self.backbone.named_modules()])` 确认。
        lora_cfg = LoraConfig(
            r=lora_r, lora_alpha=lora_alpha, lora_dropout=0.05,
            target_modules=["q_proj", "v_proj", "fc1", "fc2"],  # TODO[adapt]
            bias="none",
        )
        self.backbone = get_peft_model(self.backbone, lora_cfg)

        # 3) 推断主干输出特征维度
        # TODO[adapt]: 不同 checkpoint 的 hidden_size 字段位置可能不同
        hidden = getattr(self.backbone.config, "text_config", self.backbone.config)
        in_dim = getattr(hidden, "hidden_size", 960)
        self.head = ActionHead(in_dim)

    def encode(self, **inputs):
        """跑主干，取最后一层隐状态做 mask 平均池化，得到多模态特征向量。"""
        out = self.backbone(**inputs, output_hidden_states=True, return_dict=True)
        hs = out.hidden_states[-1]                       # (B, T, H)
        mask = inputs.get("attention_mask")
        if mask is not None:
            m = mask.unsqueeze(-1).to(hs.dtype)
            feat = (hs * m).sum(1) / m.sum(1).clamp(min=1.0)
        else:
            feat = hs.mean(1)
        return feat                                      # (B, H)

    def forward(self, **inputs):
        feat = self.encode(**inputs)
        intent_logits, speed_logits = self.head(feat)
        return intent_logits, speed_logits


def count_trainable(model):
    t = sum(p.numel() for p in model.parameters() if p.requires_grad)
    a = sum(p.numel() for p in model.parameters())
    return t, a


if __name__ == "__main__":
    # 仅打印可训练参数占比，验证"只训 LoRA + 动作头"
    m = VLANavModel()
    t, a = count_trainable(m)
    print(f"可训练参数 {t/1e6:.2f}M / 总 {a/1e6:.2f}M  ({100*t/a:.2f}%)")
