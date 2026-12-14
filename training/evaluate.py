#!/usr/bin/env python3
"""Comprehensive Stage 2 evaluation against all baselines (Constant, TF-IDF Ridge, Naive Bayes, Lexical Rule).

Evaluates both FP32 ONNX and INT8 ONNX models on:
  - validation.jsonl (4,200 beats)
  - test.jsonl (4,200 beats) + kernel-masked content ablation
  - probe.jsonl (900 natural real-text beats + per-style breakdown + probe/test MAE ratios)
  - counterexamples.jsonl (38 contrast pairs directional accuracy)
  - Module retrieval hit rate via embeddings.f16 (pure cosine + director-constrained utility score)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np
import onnxruntime as ort
from transformers import AutoTokenizer

from data import DATA_DIR, KERNELS_PATH, REPO_ROOT, SCRIPTS_PATH, load_jsonl, load_split_beats
from metrics import compute_director_metrics
from model import SHOT_TO_ID

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

BASELINE_REPORT_PATH = REPO_ROOT / "corpus_v04" / "reports" / "probe_blind_report.json"


def infer_onnx(
    session: ort.InferenceSession,
    tokenizer,
    texts: list[str],
    max_length: int = 96,
    batch_size: int = 256,
) -> dict[str, np.ndarray]:
    embs, tensions, tempos, shot_logits, mood_logits = [], [], [], [], []
    for i in range(0, len(texts), batch_size):
        chunk = texts[i : i + batch_size]
        enc = tokenizer(chunk, padding=True, truncation=True, max_length=max_length, return_tensors="np")
        out = session.run(
            ["embedding", "tension", "tempo", "shot_scale_logits", "mood_logits"],
            {
                "input_ids": enc["input_ids"].astype(np.int64),
                "attention_mask": enc["attention_mask"].astype(np.int64),
            },
        )
        embs.append(out[0])
        tensions.append(out[1])
        tempos.append(out[2])
        shot_logits.append(out[3])
        mood_logits.append(out[4])

    emb_arr = np.concatenate(embs, axis=0)
    norms = np.linalg.norm(emb_arr, axis=-1, keepdims=True)
    emb_arr = emb_arr / np.clip(norms, 1e-12, None)
    return {
        "embedding": emb_arr,
        "tension": np.concatenate(tensions, axis=0),
        "tempo": np.concatenate(tempos, axis=0),
        "shot_scale_logits": np.concatenate(shot_logits, axis=0),
        "mood_logits": np.concatenate(mood_logits, axis=0),
    }


def evaluate_module_retrieval(
    preds: dict[str, np.ndarray],
    acceptable_lists: list[list[str]],
    emb_f16: np.ndarray,
    modules: list[dict],
) -> dict[str, float]:
    """Evaluate zero-shot module retrieval via embeddings.f16 alone and with 4D director range matching."""
    mod_ids = [m["id"] for m in modules]
    emb_mat = emb_f16.astype(np.float32)  # [42, 512]
    sim = preds["embedding"] @ emb_mat.T  # [N, 42]

    # Director constraint matching (matches §3.2 utility scoring logic without sequence FSM)
    t_lo = np.array([m["director_constraints"]["tension_range"][0] for m in modules], dtype=np.float32)
    t_hi = np.array([m["director_constraints"]["tension_range"][1] for m in modules], dtype=np.float32)
    v_lo = np.array([m["director_constraints"]["tempo_range"][0] for m in modules], dtype=np.float32)
    v_hi = np.array([m["director_constraints"]["tempo_range"][1] for m in modules], dtype=np.float32)
    m_shot = np.array([SHOT_TO_ID[m["director_constraints"]["shot_scale"]] for m in modules], dtype=np.int64)

    t_mid = 0.5 * (t_lo + t_hi)
    v_mid = 0.5 * (v_lo + v_hi)

    pt = preds["tension"][:, None]
    pv = preds["tempo"][:, None]
    t_dist = np.abs(pt - t_mid[None, :])
    v_dist = np.abs(pv - v_mid[None, :])
    in_t = (pt >= t_lo[None, :]) & (pt <= t_hi[None, :])
    in_v = (pv >= v_lo[None, :]) & (pv <= v_hi[None, :])
    ps = preds["shot_scale_logits"].argmax(axis=-1)[:, None]
    shot_match = (ps == m_shot[None, :]).astype(np.float32)

    utility = (
        1.0 * sim
        - 0.8 * t_dist
        - 0.4 * v_dist
        + 0.15 * in_t.astype(np.float32)
        + 0.08 * in_v.astype(np.float32)
        + 0.08 * shot_match
    )

    def hit_rates(score_mat: np.ndarray) -> tuple[float, float, float]:
        order = np.argsort(-score_mat, axis=1)
        h1, h3, h5 = 0, 0, 0
        for i, acc in enumerate(acceptable_lists):
            acc_set = set(acc)
            top5 = [mod_ids[j] for j in order[i, :5]]
            if top5[0] in acc_set:
                h1 += 1
            if any(x in acc_set for x in top5[:3]):
                h3 += 1
            if any(x in acc_set for x in top5):
                h5 += 1
        n = max(1, len(acceptable_lists))
        return round(h1 / n, 4), round(h3 / n, 4), round(h5 / n, 4)

    cos_h1, cos_h3, cos_h5 = hit_rates(sim)
    util_h1, util_h3, util_h5 = hit_rates(utility)
    return {
        "cosine_only_top1": cos_h1,
        "cosine_only_top3": cos_h3,
        "cosine_only_top5": cos_h5,
        "director_utility_top1": util_h1,
        "director_utility_top3": util_h3,
        "director_utility_top5": util_h5,
    }


def evaluate_session(
    session: ort.InferenceSession,
    tokenizer,
    max_length: int,
    emb_f16: np.ndarray,
    modules: list[dict],
) -> dict:
    val_beats = load_split_beats("validation", DATA_DIR)
    test_beats = load_split_beats("test", DATA_DIR)
    probe_beats = load_split_beats("probe", DATA_DIR)
    ce_docs = load_jsonl(DATA_DIR / "counterexamples.jsonl")
    kernels = load_jsonl(KERNELS_PATH)
    kernel_text_by_id = {k["event_core_id"]: k["text"] for k in kernels}

    def eval_split(beats):
        texts = [b.text for b in beats]
        preds = infer_onnx(session, tokenizer, texts, max_length=max_length)
        m = compute_director_metrics(
            np.array([b.tension for b in beats]),
            preds["tension"],
            np.array([b.tempo for b in beats]),
            preds["tempo"],
            np.array([b.shot_scale_id for b in beats]),
            preds["shot_scale_logits"].argmax(-1),
            np.array([b.mood_id for b in beats]),
            preds["mood_logits"].argmax(-1),
        )
        m["retrieval"] = evaluate_module_retrieval(
            preds, [b.acceptable_module_ids or [] for b in beats], emb_f16, modules
        )
        return m, preds

    val_m, _ = eval_split(val_beats)
    test_m, test_preds = eval_split(test_beats)
    probe_m, probe_preds = eval_split(probe_beats)

    # Kernel-masked content ablation on test.jsonl (same formula as probe_blind_test.py)
    te_masked_texts = []
    for b in test_beats:
        ktxt = kernel_text_by_id.get(b.event_core_id or "", "").rstrip("。")
        te_masked_texts.append(b.text.replace(ktxt, "<MASK>") if ktxt else b.text)
    masked_preds = infer_onnx(session, tokenizer, te_masked_texts, max_length=max_length)
    y_te_t = np.array([b.tension for b in test_beats])
    y_te_v = np.array([b.tempo for b in test_beats])
    masked_t_mae = float(np.mean(np.abs(masked_preds["tension"] - y_te_t)))
    masked_v_mae = float(np.mean(np.abs(masked_preds["tempo"] - y_te_v)))
    test_m["ablation_masked_tension_mae"] = round(masked_t_mae, 4)
    test_m["ablation_tension_delta_mae"] = round(masked_t_mae - test_m["tension_mae"], 4)
    test_m["ablation_masked_tempo_mae"] = round(masked_v_mae, 4)
    test_m["ablation_tempo_delta_mae"] = round(masked_v_mae - test_m["tempo_mae"], 4)

    # Probe per-style breakdown
    probe_by_style = {}
    y_pr_t = np.array([b.tension for b in probe_beats])
    y_pr_v = np.array([b.tempo for b in probe_beats])
    for style in sorted({b.style for b in probe_beats if b.style}):
        idx = [i for i, b in enumerate(probe_beats) if b.style == style]
        probe_by_style[style] = {
            "beats": len(idx),
            "tension_mae": round(float(np.mean(np.abs(probe_preds["tension"][idx] - y_pr_t[idx]))), 4),
            "tempo_mae": round(float(np.mean(np.abs(probe_preds["tempo"][idx] - y_pr_v[idx]))), 4),
        }

    # Counterexamples directional check (exact same 38 pairs as probe_blind_test.py)
    by_pair: dict[str, dict[str, dict]] = {}
    for d in ce_docs:
        pid = d["provenance"]["pair_id"]
        role = d["provenance"]["pair_role"]
        by_pair.setdefault(pid, {})[role] = d["beats"][1]

    pair_ctrl_texts, pair_cont_texts, pair_t_diffs, pair_v_diffs = [], [], [], []
    for pid, roles in sorted(by_pair.items()):
        if "control" not in roles or "contrast" not in roles:
            continue
        b_ctrl, b_cont = roles["control"], roles["contrast"]
        pair_ctrl_texts.append(b_ctrl["text"])
        pair_cont_texts.append(b_cont["text"])
        pair_t_diffs.append(float(b_cont["director"]["tension"] - b_ctrl["director"]["tension"]))
        pair_v_diffs.append(float(b_cont["director"]["tempo"] - b_ctrl["director"]["tempo"]))

    p_ctrl = infer_onnx(session, tokenizer, pair_ctrl_texts, max_length=max_length)
    p_cont = infer_onnx(session, tokenizer, pair_cont_texts, max_length=max_length)

    ce_t_ok, ce_t_tot = 0, 0
    ce_v_ok, ce_v_tot = 0, 0
    for i in range(len(pair_ctrl_texts)):
        td = pair_t_diffs[i]
        if abs(td) >= 0.05:
            ce_t_tot += 1
            pd = float(p_cont["tension"][i] - p_ctrl["tension"][i])
            if (td > 0 and pd > 0) or (td < 0 and pd < 0):
                ce_t_ok += 1
        vd = pair_v_diffs[i]
        if abs(vd) >= 0.05:
            ce_v_tot += 1
            pvd = float(p_cont["tempo"][i] - p_ctrl["tempo"][i])
            if (vd > 0 and pvd > 0) or (vd < 0 and pvd < 0):
                ce_v_ok += 1

    ratio_t = round(probe_m["tension_mae"] / max(1e-9, test_m["tension_mae"]), 4)
    ratio_v = round(probe_m["tempo_mae"] / max(1e-9, test_m["tempo_mae"]), 4)

    return {
        "validation": val_m,
        "test": test_m,
        "probe": probe_m,
        "probe_by_style": probe_by_style,
        "probe_vs_test_tension_mae_ratio": ratio_t,
        "probe_vs_test_tempo_mae_ratio": ratio_v,
        "v04_plan_risk_trigger_gt_1_50": ratio_t > 1.50,
        "counterexamples_tension_direction": {
            "correct": ce_t_ok,
            "evaluated_pairs": ce_t_tot,
            "accuracy": round(ce_t_ok / max(1, ce_t_tot), 4),
        },
        "counterexamples_tempo_direction": {
            "correct": ce_v_ok,
            "evaluated_pairs": ce_v_tot,
            "accuracy": round(ce_v_ok / max(1, ce_v_tot), 4),
        },
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--artifact-dir", type=Path, default=Path(__file__).resolve().parent.parent / "artifacts" / "bge_director_v1")
    args = p.parse_args()

    tok_dir = args.artifact_dir / "tokenizer"
    tokenizer = AutoTokenizer.from_pretrained(tok_dir)
    scripts = json.loads(SCRIPTS_PATH.read_text("utf-8"))
    modules = scripts["modules"]
    emb_meta = json.loads((args.artifact_dir / "embeddings_meta.json").read_text("utf-8"))
    emb_f16 = np.frombuffer((args.artifact_dir / "embeddings.f16").read_bytes(), dtype="<f2").reshape(tuple(emb_meta["shape"]))

    so = ort.SessionOptions()
    so.intra_op_num_threads = 4
    sess_fp32 = ort.InferenceSession(str(args.artifact_dir / "bge_director_fp32.onnx"), sess_options=so, providers=["CPUExecutionProvider"])
    sess_int8 = ort.InferenceSession(str(args.artifact_dir / "bge_director_int8.onnx"), sess_options=so, providers=["CPUExecutionProvider"])

    fp32_eval = evaluate_session(sess_fp32, tokenizer, 96, emb_f16, modules)
    int8_eval = evaluate_session(sess_int8, tokenizer, 96, emb_f16, modules)
    baselines = json.loads(BASELINE_REPORT_PATH.read_text("utf-8")) if BASELINE_REPORT_PATH.exists() else {}

    full = {
        "bge_small_fp32_onnx": fp32_eval,
        "bge_small_int8_onnx": int8_eval,
        "baselines_v07": baselines,
    }
    out_path = args.artifact_dir / "eval_report.json"
    out_path.write_text(json.dumps(full, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(full, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
