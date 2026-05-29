# -*- coding: utf-8 -*-
"""
train.py  —  模块2-3：定向 LoRA 微调训练
================================================================================
显存适配（兼容 6G/12G）：混合精度(bf16/fp16) + 梯度累积 + 小 batch。
记录：训练/验证损失、验证意图准确率、loss 曲线图、最佳权重。

用法：
  python3 train.py --data-dir ~/vla_dataset/dataset --out-dir ./runs/exp1 \
      --batch-size 2 --grad-accum 16 --epochs 30 --lr 1e-4
"""
import argparse
import json
import os

import torch
from torch.utils.data import DataLoader
from transformers import AutoProcessor

from model import VLANavModel, DEFAULT_BACKBONE, count_trainable
from dataset import VLANavDataset, make_collate


def evaluate(model, loader, device):
    model.eval()
    correct = total = 0
    with torch.no_grad():
        for batch in loader:
            labels_i = batch.pop("intent").to(device)
            batch.pop("speed_level")
            inputs = {k: v.to(device) for k, v in batch.items()
                      if isinstance(v, torch.Tensor)}
            intent_logits, _ = model(**inputs)
            correct += (intent_logits.argmax(-1) == labels_i).sum().item()
            total += labels_i.numel()
    return correct / max(1, total)


def main():
    p = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument("--data-dir", required=True)
    p.add_argument("--out-dir", default="./runs/exp1")
    p.add_argument("--backbone", default=DEFAULT_BACKBONE)
    p.add_argument("--batch-size", type=int, default=2)
    p.add_argument("--grad-accum", type=int, default=16, help="等效 batch = bs*accum")
    p.add_argument("--epochs", type=int, default=30)
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--lora-r", type=int, default=16)
    p.add_argument("--lora-alpha", type=int, default=32)
    p.add_argument("--speed-loss-weight", type=float, default=0.5)
    p.add_argument("--precision", choices=["bf16", "fp16", "fp32"], default="bf16")
    args = p.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = AutoProcessor.from_pretrained(args.backbone)
    model = VLANavModel(args.backbone, args.lora_r, args.lora_alpha).to(device)
    t, a = count_trainable(model)
    print(f"可训练 {t/1e6:.2f}M / 总 {a/1e6:.2f}M ({100*t/a:.2f}%)")

    collate = make_collate(processor)
    tr = DataLoader(VLANavDataset(os.path.join(args.data_dir, "manifest_train.jsonl"),
                                  processor),
                    batch_size=args.batch_size, shuffle=True, collate_fn=collate)
    va = DataLoader(VLANavDataset(os.path.join(args.data_dir, "manifest_val.jsonl"),
                                  processor),
                    batch_size=args.batch_size, shuffle=False, collate_fn=collate)

    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],
                            lr=args.lr, weight_decay=0.01)
    ce = torch.nn.CrossEntropyLoss()
    amp_dtype = {"bf16": torch.bfloat16, "fp16": torch.float16,
                 "fp32": torch.float32}[args.precision]
    use_amp = args.precision != "fp32" and device == "cuda"
    scaler = torch.cuda.amp.GradScaler(enabled=(args.precision == "fp16"))

    history = {"train_loss": [], "val_acc": []}
    best_acc = -1.0
    for epoch in range(args.epochs):
        model.train()
        running = 0.0
        opt.zero_grad()
        for step, batch in enumerate(tr):
            li = batch.pop("intent").to(device)
            ls = batch.pop("speed_level").to(device)
            inputs = {k: v.to(device) for k, v in batch.items()
                      if isinstance(v, torch.Tensor)}
            with torch.autocast(device_type="cuda", dtype=amp_dtype, enabled=use_amp):
                il, sl = model(**inputs)
                loss = ce(il, li) + args.speed_loss_weight * ce(sl, ls)
                loss = loss / args.grad_accum
            scaler.scale(loss).backward()
            running += loss.item() * args.grad_accum
            if (step + 1) % args.grad_accum == 0:
                scaler.step(opt)
                scaler.update()
                opt.zero_grad()

        train_loss = running / max(1, len(tr))
        val_acc = evaluate(model, va, device)
        history["train_loss"].append(train_loss)
        history["val_acc"].append(val_acc)
        print(f"epoch {epoch+1}/{args.epochs}  loss={train_loss:.4f}  val_acc={val_acc:.3f}")

        if val_acc > best_acc:
            best_acc = val_acc
            torch.save({"model": model.state_dict(), "args": vars(args)},
                       os.path.join(args.out_dir, "best.pt"))

    # 保存历史 + loss 曲线
    with open(os.path.join(args.out_dir, "history.json"), "w") as f:
        json.dump(history, f, indent=2)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax1 = plt.subplots(figsize=(7, 4))
        ax1.plot(history["train_loss"], "b-", label="train loss")
        ax1.set_xlabel("epoch"); ax1.set_ylabel("loss", color="b")
        ax2 = ax1.twinx()
        ax2.plot(history["val_acc"], "r-", label="val acc")
        ax2.set_ylabel("val intent acc", color="r")
        fig.tight_layout()
        fig.savefig(os.path.join(args.out_dir, "loss_curve.png"), dpi=150)
    except Exception as e:
        print("绘图跳过：", e)
    print(f"训练完成，最佳 val_acc={best_acc:.3f}，权重 {args.out_dir}/best.pt")


if __name__ == "__main__":
    main()
