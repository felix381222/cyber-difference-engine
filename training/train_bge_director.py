#!/usr/bin/env python3
"""Formal Stage 2 GPU training for Cyber Difference Engine (BAAI/bge-small-zh-v1.5).

Strictly zero-leakage protocol:
  - Trains ONLY on corpus_v04/data_v04/train.jsonl + train holdout raw kernels.
  - Selects best checkpoint ONLY on corpus_v04/data_v04/validation.jsonl.
  - Never touches test.jsonl, probe.jsonl, or counterexamples.jsonl during training.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import random
import sys
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader
from transformers import AutoModel, AutoTokenizer, get_cosine_schedule_with_warmup

from data import (
    DATA_DIR,
    KERNELS_PATH,
    KernelBalancedTrainDataset,
    SimpleBeatDataset,
    load_kernels_by_holdout,
    load_split_beats,
    make_collate_fn,
    verify_zero_leakage,
)
from metrics import compute_director_metrics
from model import BASE_MODEL_NAME, BgeDirectorModel, MOOD_LABELS, SHOT_SCALE_LABELS

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def batch_pearson_loss(pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    px = pred - pred.mean()
    tx = target - target.mean()
    denom = torch.sqrt((px * px).sum().clamp(min=1e-8) * (tx * tx).sum().clamp(min=1e-8))
    r = (px * tx).sum() / denom
    return 1.0 - r


def compute_inv_sqrt_weights(labels: list[int], num_classes: int) -> torch.Tensor:
    counts = Counter(labels)
    total = sum(counts.values())
    w = []
    for c in range(num_classes):
        cnt = max(1, counts.get(c, 1))
        w.append(math.sqrt(total / (num_classes * cnt)))
    tensor = torch.tensor(w, dtype=torch.float32)
    return tensor / tensor.mean()


@torch.no_grad()
def evaluate_loader(model: BgeDirectorModel, loader: DataLoader, device: torch.device, amp_dtype) -> dict[str, float]:
    model.eval()
    yt_all, pt_all = [], []
    yv_all, pv_all = [], []
    ys_all, ps_all = [], []
    ym_all, pm_all = [], []

    for batch in loader:
        input_ids = batch["input_ids"].to(device, non_blocking=True)
        attention_mask = batch["attention_mask"].to(device, non_blocking=True)
        with torch.amp.autocast(device_type=device.type, dtype=amp_dtype, enabled=(device.type == "cuda")):
            out = model(input_ids=input_ids, attention_mask=attention_mask)
        yt_all.append(batch["tension"].numpy())
        pt_all.append(out["tension"].float().cpu().numpy())
        yv_all.append(batch["tempo"].numpy())
        pv_all.append(out["tempo"].float().cpu().numpy())
        ys_all.append(batch["shot_scale"].numpy())
        ps_all.append(out["shot_scale_logits"].float().argmax(dim=-1).cpu().numpy())
        ym_all.append(batch["mood"].numpy())
        pm_all.append(out["mood_logits"].float().argmax(dim=-1).cpu().numpy())

    return compute_director_metrics(
        np.concatenate(yt_all),
        np.concatenate(pt_all),
        np.concatenate(yv_all),
        np.concatenate(pv_all),
        np.concatenate(ys_all),
        np.concatenate(ps_all),
        np.concatenate(ym_all),
        np.concatenate(pm_all),
    )


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model-name", default=BASE_MODEL_NAME)
    p.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent.parent / "artifacts" / "bge_director_v1")
    p.add_argument("--seed", type=int, default=20261212)
    p.add_argument("--epochs", type=int, default=24)
    p.add_argument("--patience", type=int, default=6)
    p.add_argument("--batch-size", type=int, default=64)
    p.add_argument("--eval-batch-size", type=int, default=256)
    p.add_argument("--max-length", type=int, default=96)
    p.add_argument("--framed-per-kernel", type=int, default=4)
    p.add_argument("--raw-per-kernel", type=int, default=2)
    p.add_argument("--lr-encoder", type=float, default=2.5e-5)
    p.add_argument("--lr-head", type=float, default=4e-4)
    p.add_argument("--weight-decay", type=float, default=0.02)
    p.add_argument("--dropout", type=float, default=0.25)
    p.add_argument("--head-hidden-dim", type=int, default=256)
    p.add_argument("--label-smoothing", type=float, default=0.05)
    p.add_argument("--w-tension", type=float, default=3.0)
    p.add_argument("--w-tempo", type=float, default=3.0)
    p.add_argument("--w-pearson", type=float, default=0.25)
    p.add_argument("--w-shot", type=float, default=0.65)
    p.add_argument("--w-mood", type=float, default=0.65)
    p.add_argument("--w-distill", type=float, default=0.35)
    p.add_argument("--warmup-ratio", type=float, default=0.10)
    p.add_argument("--grad-clip", type=float, default=1.0)
    return p.parse_args()


def main() -> None:
    args = parse_args()
    set_seed(args.seed)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    amp_dtype = torch.bfloat16 if (device.type == "cuda" and torch.cuda.is_bf16_supported()) else torch.float16
    print(f"[env] device={device}, gpu={torch.cuda.get_device_name(0) if device.type == 'cuda' else 'cpu'}, amp_dtype={amp_dtype}")

    # Load splits and verify strict zero leakage
    train_beats = load_split_beats("train", DATA_DIR)
    val_beats = load_split_beats("validation", DATA_DIR)
    test_beats = load_split_beats("test", DATA_DIR)  # Loaded ONLY to verify zero leakage!
    train_kernels = load_kernels_by_holdout("train", KERNELS_PATH)
    val_kernels = load_kernels_by_holdout("validation", KERNELS_PATH)
    verify_zero_leakage(train_beats, train_kernels, val_beats, test_beats)
    del test_beats  # Ensure test split cannot be touched during training
    print(
        f"[data] zero-leakage verified | train_beats={len(train_beats)} ({len(train_kernels)} cores), "
        f"val_beats={len(val_beats)} ({len(val_kernels)} cores)"
    )

    tokenizer = AutoTokenizer.from_pretrained(args.model_name)
    collate_fn = make_collate_fn(tokenizer, max_length=args.max_length)

    train_ds = KernelBalancedTrainDataset(
        framed_beats=train_beats,
        raw_kernels=train_kernels,
        framed_per_kernel=args.framed_per_kernel,
        raw_per_kernel=args.raw_per_kernel,
        seed=args.seed,
    )
    val_loader = DataLoader(
        SimpleBeatDataset(val_beats),
        batch_size=args.eval_batch_size,
        shuffle=False,
        collate_fn=collate_fn,
        pin_memory=(device.type == "cuda"),
    )
    val_raw_loader = DataLoader(
        SimpleBeatDataset(val_kernels),
        batch_size=args.eval_batch_size,
        shuffle=False,
        collate_fn=collate_fn,
        pin_memory=(device.type == "cuda"),
    )

    shot_weights = compute_inv_sqrt_weights([s.shot_scale_id for s in train_kernels], len(SHOT_SCALE_LABELS)).to(device)
    mood_weights = compute_inv_sqrt_weights([s.mood_id for s in train_kernels], len(MOOD_LABELS)).to(device)
    print(f"[weights] shot={shot_weights.cpu().tolist()} | mood={mood_weights.cpu().tolist()}")

    model = BgeDirectorModel(
        model_name=args.model_name,
        head_hidden_dim=args.head_hidden_dim,
        dropout=args.dropout,
        from_pretrained=True,
    ).to(device)

    # Frozen pretrained BGE reference encoder to preserve general Chinese semantic space for embeddings.f16
    ref_encoder = None
    if args.w_distill > 0.0:
        ref_encoder = AutoModel.from_pretrained(args.model_name, use_kernels=False).to(device)
        ref_encoder.eval()
        for p in ref_encoder.parameters():
            p.requires_grad_(False)

    no_decay = ("bias", "LayerNorm.weight", "LayerNorm.bias")
    encoder_decay, encoder_no_decay, head_decay, head_no_decay = [], [], [], []
    for name, param in model.named_parameters():
        if not param.requires_grad:
            continue
        is_enc = name.startswith("encoder.")
        is_nd = any(nd in name for nd in no_decay)
        if is_enc and not is_nd:
            encoder_decay.append(param)
        elif is_enc and is_nd:
            encoder_no_decay.append(param)
        elif not is_enc and not is_nd:
            head_decay.append(param)
        else:
            head_no_decay.append(param)

    optimizer = torch.optim.AdamW(
        [
            {"params": encoder_decay, "lr": args.lr_encoder, "weight_decay": args.weight_decay},
            {"params": encoder_no_decay, "lr": args.lr_encoder, "weight_decay": 0.0},
            {"params": head_decay, "lr": args.lr_head, "weight_decay": args.weight_decay * 0.5},
            {"params": head_no_decay, "lr": args.lr_head, "weight_decay": 0.0},
        ]
    )

    steps_per_epoch = math.ceil(len(train_ds) / args.batch_size)
    total_steps = steps_per_epoch * args.epochs
    warmup_steps = int(total_steps * args.warmup_ratio)
    scheduler = get_cosine_schedule_with_warmup(optimizer, num_warmup_steps=warmup_steps, num_training_steps=total_steps)
    scaler = torch.amp.GradScaler(device.type, enabled=(device.type == "cuda" and amp_dtype == torch.float16))

    history = []
    best_score = -1e9
    best_epoch = -1
    no_improve = 0
    t0 = time.time()

    print(f"[train] samples/epoch={len(train_ds)}, steps/epoch={steps_per_epoch}, total_steps={total_steps}, warmup={warmup_steps}")

    for epoch in range(1, args.epochs + 1):
        ep_t0 = time.time()
        train_ds.set_epoch(epoch)
        train_loader = DataLoader(
            train_ds,
            batch_size=args.batch_size,
            shuffle=True,
            collate_fn=collate_fn,
            pin_memory=(device.type == "cuda"),
            drop_last=False,
        )

        model.train()
        loss_sums = {"total": 0.0, "tension": 0.0, "tempo": 0.0, "shot": 0.0, "mood": 0.0, "distill": 0.0}
        n_steps = 0

        for batch in train_loader:
            input_ids = batch["input_ids"].to(device, non_blocking=True)
            attention_mask = batch["attention_mask"].to(device, non_blocking=True)
            y_t = batch["tension"].to(device, non_blocking=True)
            y_v = batch["tempo"].to(device, non_blocking=True)
            y_shot = batch["shot_scale"].to(device, non_blocking=True)
            y_mood = batch["mood"].to(device, non_blocking=True)

            optimizer.zero_grad(set_to_none=True)

            with torch.amp.autocast(device_type=device.type, dtype=amp_dtype, enabled=(device.type == "cuda")):
                out = model(input_ids=input_ids, attention_mask=attention_mask)
                l_t = F.smooth_l1_loss(out["tension"], y_t, beta=0.08) + args.w_pearson * batch_pearson_loss(out["tension"], y_t)
                l_v = F.smooth_l1_loss(out["tempo"], y_v, beta=0.08) + args.w_pearson * batch_pearson_loss(out["tempo"], y_v)
                l_shot = F.cross_entropy(out["shot_scale_logits"], y_shot, weight=shot_weights, label_smoothing=args.label_smoothing)
                l_mood = F.cross_entropy(out["mood_logits"], y_mood, weight=mood_weights, label_smoothing=args.label_smoothing)

                if ref_encoder is not None:
                    with torch.no_grad():
                        ref_cls = ref_encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state[:, 0, :]
                        ref_emb = F.normalize(ref_cls, p=2, dim=-1)
                    l_distill = (1.0 - (out["embedding"] * ref_emb).sum(dim=-1)).mean()
                else:
                    l_distill = torch.zeros((), device=device)

                loss = (
                    args.w_tension * l_t
                    + args.w_tempo * l_v
                    + args.w_shot * l_shot
                    + args.w_mood * l_mood
                    + args.w_distill * l_distill
                )

            if scaler.is_enabled():
                scaler.scale(loss).backward()
                scaler.unscale_(optimizer)
                nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)
                scaler.step(optimizer)
                scaler.update()
            else:
                loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)
                optimizer.step()

            scheduler.step()

            loss_sums["total"] += float(loss.item())
            loss_sums["tension"] += float(l_t.item())
            loss_sums["tempo"] += float(l_v.item())
            loss_sums["shot"] += float(l_shot.item())
            loss_sums["mood"] += float(l_mood.item())
            loss_sums["distill"] += float(l_distill.item())
            n_steps += 1

        train_losses = {k: round(v / max(1, n_steps), 4) for k, v in loss_sums.items()}
        val_metrics = evaluate_loader(model, val_loader, device, amp_dtype)
        val_raw_metrics = evaluate_loader(model, val_raw_loader, device, amp_dtype)

        # Selection strictly on validation split (mean of framed validation + raw validation kernels)
        sel_score = round(0.6 * val_metrics["composite_score"] + 0.4 * val_raw_metrics["composite_score"], 4)
        ep_sec = round(time.time() - ep_t0, 2)

        record = {
            "epoch": epoch,
            "elapsed_s": ep_sec,
            "train_loss": train_losses,
            "val_framed": val_metrics,
            "val_raw_kernels": val_raw_metrics,
            "selection_score": sel_score,
        }
        history.append(record)

        improved = sel_score > best_score
        marker = " *BEST*" if improved else ""
        print(
            f"Epoch {epoch:02d}/{args.epochs} ({ep_sec:4.1f}s) | loss={train_losses['total']:.4f} | "
            f"val_t_mae={val_metrics['tension_mae']:.4f} (r={val_metrics['tension_pearson_r']:.3f}) | "
            f"val_v_mae={val_metrics['tempo_mae']:.4f} (r={val_metrics['tempo_pearson_r']:.3f}) | "
            f"shot_f1={val_metrics['shot_scale_macro_f1']:.3f} mood_f1={val_metrics['mood_macro_f1']:.3f} | "
            f"raw_t_mae={val_raw_metrics['tension_mae']:.4f} raw_v_mae={val_raw_metrics['tempo_mae']:.4f} | "
            f"sel={sel_score:.4f}{marker}"
        )

        if improved:
            best_score = sel_score
            best_epoch = epoch
            no_improve = 0
            ckpt = {
                "model_state_dict": model.state_dict(),
                "config": {
                    "model_name": args.model_name,
                    "head_hidden_dim": args.head_hidden_dim,
                    "dropout": args.dropout,
                    "max_length": args.max_length,
                    "shot_scale_labels": SHOT_SCALE_LABELS,
                    "mood_labels": MOOD_LABELS,
                },
                "best_epoch": best_epoch,
                "best_selection_score": best_score,
                "val_framed": val_metrics,
                "val_raw_kernels": val_raw_metrics,
                "train_args": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
            }
            torch.save(ckpt, args.output_dir / "best_model.pt")
            tokenizer.save_pretrained(args.output_dir / "tokenizer")
        else:
            no_improve += 1
            if no_improve >= args.patience:
                print(f"[early-stop] No improvement for {args.patience} epochs. Best epoch={best_epoch} (sel={best_score:.4f}).")
                break

    total_sec = round(time.time() - t0, 2)
    summary = {
        "best_epoch": best_epoch,
        "best_selection_score": best_score,
        "total_training_seconds": total_sec,
        "device": str(device),
        "gpu_name": torch.cuda.get_device_name(0) if device.type == "cuda" else "cpu",
        "train_args": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
        "history": history,
    }
    (args.output_dir / "train_history.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[done] Training finished in {total_sec:.1f}s. Best checkpoint saved to {args.output_dir / 'best_model.pt'}")


if __name__ == "__main__":
    main()
