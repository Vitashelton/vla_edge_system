# -*- coding: utf-8 -*-
"""
dataset.py  —  模块2-2：训练数据集
================================================================================
读 convert_dataset.py 产出的 manifest_*.jsonl，把 (图像, 指令) 经 SmolVLM2 的
AutoProcessor 编码，返回模型输入 + (intent, speed_level) 标签。
"""
import json
import torch
from PIL import Image
from torch.utils.data import Dataset


class VLANavDataset(Dataset):
    def __init__(self, manifest_path, processor, prompt_template=None):
        self.rows = [json.loads(l) for l in open(manifest_path, encoding="utf-8")]
        self.processor = processor
        # 把语言指令包成对话提示。TODO[adapt]: 模板依 processor.apply_chat_template 而定
        self.prompt_template = prompt_template or "指令：{instr}。下一步该怎么走？"

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        r = self.rows[i]
        img = Image.open(r["image"]).convert("RGB")
        text = self.prompt_template.format(instr=r["instruction"])
        enc = self.processor(images=img, text=text, return_tensors="pt")
        item = {k: v.squeeze(0) for k, v in enc.items()}
        item["intent"] = torch.tensor(r["intent"], dtype=torch.long)
        item["speed_level"] = torch.tensor(r["speed_level"], dtype=torch.long)
        return item


def make_collate(processor):
    """把变长样本 pad 成 batch。"""
    pad_id = getattr(processor.tokenizer, "pad_token_id", 0) or 0

    def collate(batch):
        intents = torch.stack([b.pop("intent") for b in batch])
        speeds = torch.stack([b.pop("speed_level") for b in batch])
        keys = batch[0].keys()
        out = {}
        for k in keys:
            vals = [b[k] for b in batch]
            if k == "input_ids" or k == "attention_mask":
                maxlen = max(v.size(0) for v in vals)
                fill = pad_id if k == "input_ids" else 0
                padded = torch.full((len(vals), maxlen), fill, dtype=vals[0].dtype)
                for j, v in enumerate(vals):
                    padded[j, :v.size(0)] = v
                out[k] = padded
            else:
                # 图像类张量：假设同尺寸（SmolVLM2 processor 会统一），直接 stack
                try:
                    out[k] = torch.stack(vals)
                except Exception:
                    out[k] = vals  # 退化为 list，模型侧自行处理
        out["intent"] = intents
        out["speed_level"] = speeds
        return out

    return collate
