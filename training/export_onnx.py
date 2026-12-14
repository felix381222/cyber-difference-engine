#!/usr/bin/env python3
"""Export trained BgeDirectorModel to FP32 ONNX, INT8 dynamic quantized ONNX, and .diffpack embeddings.f16.

Verifies numerical parity (PyTorch vs FP32 ONNX vs INT8 ONNX) and benchmarks CPU single-sentence latency.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np
import onnx
import onnxruntime as ort
from onnxruntime.quantization import QuantType, quantize_dynamic
from onnxruntime.quantization.shape_inference import quant_pre_process
import torch
from transformers import AutoTokenizer

from data import SCRIPTS_PATH
from model import BgeDirectorModel, BgeDirectorOnnxWrapper

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def load_trained_model(checkpoint_path: Path) -> tuple[BgeDirectorModel, dict]:
    ckpt = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
    cfg = ckpt["config"]
    model = BgeDirectorModel(
        model_name=cfg["model_name"],
        head_hidden_dim=cfg["head_hidden_dim"],
        dropout=cfg["dropout"],
        from_pretrained=False,
    )
    model.load_state_dict(ckpt["model_state_dict"], strict=True)
    model.eval()
    return model, cfg


def export_onnx_models(
    model: BgeDirectorModel,
    tokenizer,
    out_dir: Path,
    max_length: int,
) -> tuple[Path, Path]:
    wrapper = BgeDirectorOnnxWrapper(model)
    wrapper.eval()

    dummy = tokenizer(
        ["工作台上的摆轮突然卡死，发条啪地弹开半圈。", "屋里重新只剩下窗外电车驶过的余音。"],
        padding="max_length",
        truncation=True,
        max_length=min(max_length, 32),
        return_tensors="pt",
    )

    fp32_path = out_dir / "bge_director_fp32.onnx"
    int8_path = out_dir / "bge_director_int8.onnx"

    # Use legacy TorchScript exporter (dynamo=False) for maximum compatibility with ORT INT8 quantization & mobile
    with torch.no_grad():
        torch.onnx.export(
            wrapper,
            (dummy["input_ids"], dummy["attention_mask"]),
            str(fp32_path),
            input_names=["input_ids", "attention_mask"],
            output_names=["embedding", "tension", "tempo", "shot_scale_logits", "mood_logits"],
            dynamic_axes={
                "input_ids": {0: "batch", 1: "seq_len"},
                "attention_mask": {0: "batch", 1: "seq_len"},
                "embedding": {0: "batch"},
                "tension": {0: "batch"},
                "tempo": {0: "batch"},
                "shot_scale_logits": {0: "batch"},
                "mood_logits": {0: "batch"},
            },
            opset_version=17,
            do_constant_folding=True,
            dynamo=False,
        )

    onnx.checker.check_model(str(fp32_path))

    prep_path = out_dir / "_bge_director_prep.onnx"
    quant_pre_process(
        input_model_path=str(fp32_path),
        output_model_path=str(prep_path),
        skip_symbolic_shape=False,
        auto_merge=True,
    )

    # Exclude the tiny 4D director heads (~1MB) from quantization to preserve calibration accuracy,
    # while quantizing Transformer MatMul/Gemm + Word Embedding Gather to reach ~25MB target size.
    prep_model = onnx.load(str(prep_path))
    head_nodes = [
        n.name
        for n in prep_model.graph.node
        if any(h in n.name for h in ("tension_head", "tempo_head", "shot_scale_head", "mood_head"))
    ]

    quantize_dynamic(
        model_input=str(prep_path),
        model_output=str(int8_path),
        weight_type=QuantType.QInt8,
        per_channel=True,
        op_types_to_quantize=["MatMul", "Gemm", "Gather"],
        nodes_to_exclude=head_nodes,
        extra_options={"MatMulConstBOnly": True},
    )
    prep_path.unlink(missing_ok=True)
    onnx.checker.check_model(str(int8_path))
    return fp32_path, int8_path


def run_ort_batch(session: ort.InferenceSession, enc: dict[str, np.ndarray]):
    outs = session.run(
        ["embedding", "tension", "tempo", "shot_scale_logits", "mood_logits"],
        {
            "input_ids": enc["input_ids"].astype(np.int64),
            "attention_mask": enc["attention_mask"].astype(np.int64),
        },
    )
    return {
        "embedding": outs[0],
        "tension": outs[1],
        "tempo": outs[2],
        "shot_scale_logits": outs[3],
        "mood_logits": outs[4],
    }


def export_module_embeddings(
    ort_session: ort.InferenceSession,
    tokenizer,
    scripts_path: Path,
    out_dir: Path,
    max_length: int,
) -> dict:
    scripts = json.loads(scripts_path.read_text("utf-8"))
    modules = scripts["modules"]
    module_ids = [m["id"] for m in modules]
    anchors = [
        f"{m['semantic_anchor']}；关键词：{'、'.join(m.get('trigger_keywords', []))}"
        for m in modules
    ]
    anchors_plain = [m["semantic_anchor"] for m in modules]

    enc = tokenizer(anchors_plain, padding=True, truncation=True, max_length=max_length, return_tensors="np")
    emb_fp32 = run_ort_batch(ort_session, enc)["embedding"]
    # Re-normalize defensively after INT8 quantization
    norms = np.linalg.norm(emb_fp32, axis=-1, keepdims=True)
    emb_fp32 = emb_fp32 / np.clip(norms, 1e-12, None)
    emb_f16 = emb_fp32.astype("<f2")  # little-endian float16 binary matching Android/Kotlin ByteBuffer

    emb_path = out_dir / "embeddings.f16"
    emb_bytes = emb_f16.tobytes(order="C")
    emb_path.write_bytes(emb_bytes)

    meta = {
        "dtype": "float16_le",
        "shape": list(emb_f16.shape),
        "module_ids": module_ids,
        "anchor_texts": anchors_plain,
        "anchor_texts_with_keywords": anchors,
        "sha256": hashlib.sha256(emb_bytes).hexdigest(),
        "size_bytes": len(emb_bytes),
    }
    (out_dir / "embeddings_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta


def verify_and_benchmark(
    model: BgeDirectorModel,
    tokenizer,
    fp32_path: Path,
    int8_path: Path,
    max_length: int,
) -> dict:
    sample_texts = [
        "老钟表匠摘下目镜，揉了揉发酸的鼻梁。",
        "工作台上的摆轮突然卡死，发条啪地弹开半圈。",
        "手术灯下，监护仪的波形一格一格逼近红线。",
        "走廊里没有人走动，连鞋底摩擦声都消失了。",
        "放学铃一连串响起，教学楼瞬间活了过来。",
        "末班车没有停稳，反而在积水里猛地急刹甩尾。",
        "警报没有响，他听见的只是楼上放回桌面的水杯。",
        "警报真的响了，门缝的光跟着一格一格熄灭。",
    ]
    enc_pt = tokenizer(sample_texts, padding=True, truncation=True, max_length=max_length, return_tensors="pt")
    enc_np = {k: v.numpy() for k, v in enc_pt.items()}

    with torch.no_grad():
        pt_out = model(enc_pt["input_ids"], enc_pt["attention_mask"])
    pt_np = {k: v.numpy() for k, v in pt_out.items()}

    so = ort.SessionOptions()
    so.intra_op_num_threads = 4
    so.inter_op_num_threads = 1
    sess_fp32 = ort.InferenceSession(str(fp32_path), sess_options=so, providers=["CPUExecutionProvider"])
    sess_int8 = ort.InferenceSession(str(int8_path), sess_options=so, providers=["CPUExecutionProvider"])

    fp32_out = run_ort_batch(sess_fp32, enc_np)
    int8_out = run_ort_batch(sess_int8, enc_np)

    def diff_stats(a: dict[str, np.ndarray], b: dict[str, np.ndarray]) -> dict:
        cos = float(np.mean(np.sum(a["embedding"] * b["embedding"], axis=-1)))
        return {
            "embedding_mean_cosine": round(cos, 6),
            "tension_max_abs_diff": round(float(np.max(np.abs(a["tension"] - b["tension"]))), 6),
            "tension_mean_abs_diff": round(float(np.mean(np.abs(a["tension"] - b["tension"]))), 6),
            "tempo_max_abs_diff": round(float(np.max(np.abs(a["tempo"] - b["tempo"]))), 6),
            "tempo_mean_abs_diff": round(float(np.mean(np.abs(a["tempo"] - b["tempo"]))), 6),
            "shot_argmax_agreement": round(float(np.mean(a["shot_scale_logits"].argmax(-1) == b["shot_scale_logits"].argmax(-1))), 4),
            "mood_argmax_agreement": round(float(np.mean(a["mood_logits"].argmax(-1) == b["mood_logits"].argmax(-1))), 4),
        }

    # Single-sentence CPU latency benchmark (target: 10-40ms on mobile CPU)
    one_enc = tokenizer([sample_texts[1]], padding=False, truncation=True, max_length=max_length, return_tensors="np")

    def bench_latency(sess: ort.InferenceSession, runs: int = 100) -> dict:
        for _ in range(10):
            run_ort_batch(sess, one_enc)
        times = []
        for _ in range(runs):
            t0 = time.perf_counter()
            run_ort_batch(sess, one_enc)
            times.append((time.perf_counter() - t0) * 1000.0)
        return {
            "p50_ms": round(float(np.percentile(times, 50)), 2),
            "p95_ms": round(float(np.percentile(times, 95)), 2),
            "mean_ms": round(float(np.mean(times)), 2),
        }

    return {
        "fp32_size_mb": round(fp32_path.stat().st_size / (1024 * 1024), 2),
        "int8_size_mb": round(int8_path.stat().st_size / (1024 * 1024), 2),
        "parity_pt_vs_fp32": diff_stats(pt_np, fp32_out),
        "parity_fp32_vs_int8": diff_stats(fp32_out, int8_out),
        "cpu_single_beat_latency_fp32": bench_latency(sess_fp32),
        "cpu_single_beat_latency_int8": bench_latency(sess_int8),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--artifact-dir", type=Path, default=Path(__file__).resolve().parent.parent / "artifacts" / "bge_director_v1")
    args = p.parse_args()

    ckpt_path = args.artifact_dir / "best_model.pt"
    tok_dir = args.artifact_dir / "tokenizer"
    model, cfg = load_trained_model(ckpt_path)
    tokenizer = AutoTokenizer.from_pretrained(tok_dir if tok_dir.exists() else cfg["model_name"])
    max_length = int(cfg.get("max_length", 96))

    print(f"[export] Loading {ckpt_path} -> exporting FP32 & INT8 ONNX...")
    fp32_path, int8_path = export_onnx_models(model, tokenizer, args.artifact_dir, max_length=max_length)
    print(f"[export] FP32: {fp32_path.name} ({fp32_path.stat().st_size / 1e6:.2f} MB) | INT8: {int8_path.name} ({int8_path.stat().st_size / 1e6:.2f} MB)")

    so = ort.SessionOptions()
    so.intra_op_num_threads = 4
    sess_int8 = ort.InferenceSession(str(int8_path), sess_options=so, providers=["CPUExecutionProvider"])
    emb_meta = export_module_embeddings(sess_int8, tokenizer, SCRIPTS_PATH, args.artifact_dir, max_length=max_length)
    print(f"[export] embeddings.f16 exported: shape={emb_meta['shape']}, bytes={emb_meta['size_bytes']}")

    report = verify_and_benchmark(model, tokenizer, fp32_path, int8_path, max_length=max_length)
    report["embeddings"] = {k: v for k, v in emb_meta.items() if k not in ("anchor_texts", "anchor_texts_with_keywords")}
    (args.artifact_dir / "export_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
