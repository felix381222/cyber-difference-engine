#!/usr/bin/env python3
"""Step 3b (v0.4): Blind test on probe.jsonl (900 real-text beats) vs test.jsonl (4,200 beats).

Trains strictly on corpus_v04/data_v04/train.jsonl (zero leakage from val/test/probe/counterexamples)
using pure stdlib + numpy/scipy:
  1. Constant Mean / Majority baseline
  2. Char 1-3gram TF-IDF Ridge Regressor (tension MAE, tempo MAE, Pearson r, content-ablation)
  3. Char 1-3gram Multinomial Naive Bayes (shot_scale macro-F1, mood macro-F1, module hit rate)
  4. Zero-shot lexical rule baseline
  5. Counterexamples directional check (40 minimal contrast pairs)

Saves full metrics to corpus_v04/reports/probe_blind_report.json.
"""
from __future__ import annotations

from collections import Counter
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import lsqr

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data_v04"
SPLIT_KERNELS = HERE / ("ds_v06/kernels_split_v06d.jsonl" if (HERE / "ds_v06/kernels_split_v06d.jsonl").exists() else "kernels_split_v04.jsonl")
OUT_REPORT = HERE / "reports" / "probe_blind_report.json"

PUNCT = set(" \t\r\n“”‘’（）()《》—-。！？，、；：／")


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def char_ngrams(text: str, n_min: int = 1, n_max: int = 3) -> list[str]:
    clean = "".join(ch for ch in text if ch not in PUNCT)
    L = len(clean)
    out = []
    for n in range(n_min, n_max + 1):
        for i in range(max(0, L - n + 1)):
            out.append(clean[i:i + n])
    return out


def macro_f1(y_true: list[str], y_pred: list[str], labels: list[str]) -> float:
    f1s = []
    for lbl in labels:
        tp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == lbl and yp == lbl)
        fp = sum(1 for yt, yp in zip(y_true, y_pred) if yt != lbl and yp == lbl)
        fn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == lbl and yp != lbl)
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1s.append(2 * prec * rec / (prec + rec) if (prec + rec) else 0.0)
    return sum(f1s) / max(1, len(f1s))


def pearson_r(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 2:
        return 0.0
    sa, sb = np.std(a), np.std(b)
    if sa < 1e-12 or sb < 1e-12:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def build_tfidf_matrix(texts: list[str], vocab: dict[str, int] | None = None, idf: np.ndarray | None = None):
    if vocab is None:
        df: Counter = Counter()
        for t in texts:
            df.update(set(char_ngrams(t, 1, 3)))
        # Keep n-grams appearing in >= 5 train beats
        kept = sorted(g for g, c in df.items() if c >= 5)
        vocab = {g: i for i, g in enumerate(kept)}
        N = len(texts)
        idf = np.array([math.log((N + 1) / (df[g] + 1)) + 1.0 for g in kept], dtype=np.float64)

    rows, cols, vals = [], [], []
    for r, t in enumerate(texts):
        cnt = Counter(g for g in char_ngrams(t, 1, 3) if g in vocab)
        if not cnt:
            continue
        norm2 = 0.0
        items = []
        for g, c in cnt.items():
            idx = vocab[g]
            w = (1.0 + math.log(c)) * idf[idx]
            items.append((idx, w))
            norm2 += w * w
        inv_norm = 1.0 / math.sqrt(norm2) if norm2 > 0 else 1.0
        for idx, w in items:
            rows.append(r)
            cols.append(idx)
            vals.append(w * inv_norm)

    X = sparse.csr_matrix((vals, (rows, cols)), shape=(len(texts), len(vocab)), dtype=np.float64)
    return X, vocab, idf


def fit_ridge(X: sparse.csr_matrix, y: np.ndarray, alpha: float = 15.0) -> tuple[np.ndarray, float]:
    y_mean = float(np.mean(y))
    y_centered = y - y_mean
    sol = lsqr(X, y_centered, damp=math.sqrt(alpha), iter_lim=200, atol=1e-6, btol=1e-6)
    return sol[0], y_mean


def predict_ridge(X: sparse.csr_matrix, w: np.ndarray, b: float) -> np.ndarray:
    return np.clip(X @ w + b, 0.0, 1.0)


def fit_nb_classifier(texts: list[str], labels: list[str], n_min: int = 1, n_max: int = 3):
    class_counts = Counter(labels)
    class_gram_counts: dict[str, Counter] = {c: Counter() for c in class_counts}
    class_totals = Counter()
    vocab: set[str] = set()
    for t, y in zip(texts, labels):
        gs = char_ngrams(t, n_min, n_max)
        class_gram_counts[y].update(gs)
        class_totals[y] += len(gs)
        vocab.update(gs)
    V = len(vocab)
    total = sum(class_counts.values())
    classes = sorted(class_counts.keys())
    log_priors = {c: math.log(class_counts[c] / total) for c in classes}
    denoms = {c: math.log(class_totals[c] + V) for c in classes}
    return classes, vocab, log_priors, denoms, class_gram_counts


def predict_nb(texts: list[str], model, n_min: int = 1, n_max: int = 3) -> list[str]:
    classes, vocab, log_priors, denoms, class_gram_counts = model
    preds = []
    for t in texts:
        gs = [g for g in char_ngrams(t, n_min, n_max) if g in vocab]
        best_c, best_ll = classes[0], -1e18
        for c in classes:
            ll = log_priors[c]
            gc = class_gram_counts[c]
            dn = denoms[c]
            for g in gs:
                ll += math.log(gc.get(g, 0) + 1) - dn
            if ll > best_ll:
                best_ll = ll
                best_c = c
        preds.append(best_c)
    return preds


def rule_tension_tempo(text: str) -> tuple[float, float]:
    strong_cues = ("猛", "狠", "死", "骤", "剧", "炸", "崩", "断", "裂", "击", "撞", "锁死", "卡死", "刺", "吼", "冲", "坠", "爆", "撕", "烧", "震", "警报", "失控")
    weak_cues = ("轻", "微", "缓", "慢", "静", "淡", "悄", "浅", "渐", "浮", "垂", "停", "歇", "空", "柔", "薄", "摘下", "揉了揉", "安全")
    fast_cues = ("骤", "猛", "瞬", "急", "疾", "连", "快", "闪", "跳", "滚", "弹", "冲", "飞", "刷", "拍", "抖")
    slow_cues = ("缓", "慢", "静", "稳", "沉", "长", "久", "停", "垂", "滞", "凝", "伏")
    t = 0.48 + 0.14 * sum(1 for w in strong_cues if w in text) - 0.14 * sum(1 for w in weak_cues if w in text)
    v = 0.50 + 0.12 * sum(1 for w in fast_cues if w in text) - 0.12 * sum(1 for w in slow_cues if w in text)
    return max(0.05, min(0.98, t)), max(0.05, min(0.98, v))


def main() -> None:
    train_docs = load_jsonl(DATA_DIR / "train.jsonl")
    test_docs = load_jsonl(DATA_DIR / "test.jsonl")
    probe_docs = load_jsonl(DATA_DIR / "probe.jsonl")
    ce_docs = load_jsonl(DATA_DIR / "counterexamples.jsonl")
    kernels = load_jsonl(SPLIT_KERNELS)
    kernel_text_by_id = {k["event_core_id"]: k["text"] for k in kernels}

    train_beats = [b for d in train_docs for b in d["beats"]]
    test_beats = [b for d in test_docs for b in d["beats"]]
    probe_beats = [b for d in probe_docs for b in d["beats"]]

    tr_texts = [b["text"] for b in train_beats]
    te_texts = [b["text"] for b in test_beats]
    pr_texts = [b["text"] for b in probe_beats]

    # Kernel-masked test texts for Ridge C11 diagnostic
    te_masked_texts = []
    for b in test_beats:
        ktxt = kernel_text_by_id.get(b["provenance"]["event_core_id"], "").rstrip("。")
        te_masked_texts.append(b["text"].replace(ktxt, "<MASK>") if ktxt else b["text"])

    y_tr_t = np.array([b["director"]["tension"] for b in train_beats])
    y_tr_v = np.array([b["director"]["tempo"] for b in train_beats])
    y_te_t = np.array([b["director"]["tension"] for b in test_beats])
    y_te_v = np.array([b["director"]["tempo"] for b in test_beats])
    y_pr_t = np.array([b["director"]["tension"] for b in probe_beats])
    y_pr_v = np.array([b["director"]["tempo"] for b in probe_beats])

    # 1. Constant baseline
    mean_t, mean_v = float(np.mean(y_tr_t)), float(np.mean(y_tr_v))
    const_metrics = {
        "test": {
            "tension_mae": round(float(np.mean(np.abs(y_te_t - mean_t))), 4),
            "tempo_mae": round(float(np.mean(np.abs(y_te_v - mean_v))), 4),
        },
        "probe": {
            "tension_mae": round(float(np.mean(np.abs(y_pr_t - mean_t))), 4),
            "tempo_mae": round(float(np.mean(np.abs(y_pr_v - mean_v))), 4),
        },
    }

    # 2. Char 1-3gram TF-IDF Ridge Regression
    X_tr, vocab, idf = build_tfidf_matrix(tr_texts)
    X_te, _, _ = build_tfidf_matrix(te_texts, vocab, idf)
    X_te_masked, _, _ = build_tfidf_matrix(te_masked_texts, vocab, idf)
    X_pr, _, _ = build_tfidf_matrix(pr_texts, vocab, idf)

    w_t, b_t = fit_ridge(X_tr, y_tr_t, alpha=15.0)
    w_v, b_v = fit_ridge(X_tr, y_tr_v, alpha=15.0)

    pred_te_t = predict_ridge(X_te, w_t, b_t)
    pred_te_t_masked = predict_ridge(X_te_masked, w_t, b_t)
    pred_te_v = predict_ridge(X_te, w_v, b_v)
    pred_pr_t = predict_ridge(X_pr, w_t, b_t)
    pred_pr_v = predict_ridge(X_pr, w_v, b_v)

    te_t_mae = float(np.mean(np.abs(pred_te_t - y_te_t)))
    te_t_masked_mae = float(np.mean(np.abs(pred_te_t_masked - y_te_t)))
    te_v_mae = float(np.mean(np.abs(pred_te_v - y_te_v)))
    pr_t_mae = float(np.mean(np.abs(pred_pr_t - y_pr_t)))
    pr_v_mae = float(np.mean(np.abs(pred_pr_v - y_pr_v)))

    ridge_metrics = {
        "vocab_size": len(vocab),
        "test": {
            "tension_mae": round(te_t_mae, 4),
            "tension_pearson_r": round(pearson_r(pred_te_t, y_te_t), 4),
            "tempo_mae": round(te_v_mae, 4),
            "tempo_pearson_r": round(pearson_r(pred_te_v, y_te_v), 4),
            "ablation_masked_tension_mae": round(te_t_masked_mae, 4),
            "ablation_delta_mae": round(te_t_masked_mae - te_t_mae, 4),
        },
        "probe": {
            "tension_mae": round(pr_t_mae, 4),
            "tension_pearson_r": round(pearson_r(pred_pr_t, y_pr_t), 4),
            "tempo_mae": round(pr_v_mae, 4),
            "tempo_pearson_r": round(pearson_r(pred_pr_v, y_pr_v), 4),
        },
        "probe_vs_test_tension_mae_ratio": round(pr_t_mae / max(1e-9, te_t_mae), 4),
        "probe_vs_test_tempo_mae_ratio": round(pr_v_mae / max(1e-9, te_v_mae), 4),
        "v04_plan_risk_trigger_gt_1_50": (pr_t_mae / max(1e-9, te_t_mae)) > 1.50,
    }

    # 3. Char 1-3gram Naive Bayes for shot_scale, mood, and module hit rate
    shot_labels = ["EXTREME_CLOSE_UP", "CLOSE_UP", "MEDIUM", "WIDE"]
    mood_labels = ["COOL", "NEUTRAL", "WARM"]

    nb_shot = fit_nb_classifier(tr_texts, [b["director"]["shot_scale"] for b in train_beats], 1, 3)
    nb_mood = fit_nb_classifier(tr_texts, [b["director"]["mood"] for b in train_beats], 1, 3)
    nb_mod = fit_nb_classifier(tr_texts, [b["acceptable_module_ids"][0] for b in train_beats], 2, 4)

    te_shot_pred = predict_nb(te_texts, nb_shot, 1, 3)
    pr_shot_pred = predict_nb(pr_texts, nb_shot, 1, 3)
    te_mood_pred = predict_nb(te_texts, nb_mood, 1, 3)
    pr_mood_pred = predict_nb(pr_texts, nb_mood, 1, 3)
    te_mod_pred = predict_nb(te_texts, nb_mod, 2, 4)
    pr_mod_pred = predict_nb(pr_texts, nb_mod, 2, 4)

    nb_metrics = {
        "test": {
            "shot_scale_macro_f1": round(macro_f1([b["director"]["shot_scale"] for b in test_beats], te_shot_pred, shot_labels), 4),
            "mood_macro_f1": round(macro_f1([b["director"]["mood"] for b in test_beats], te_mood_pred, mood_labels), 4),
            "module_acceptable_hit_rate": round(sum(1 for p, b in zip(te_mod_pred, test_beats) if p in b["acceptable_module_ids"]) / len(test_beats), 4),
        },
        "probe": {
            "shot_scale_macro_f1": round(macro_f1([b["director"]["shot_scale"] for b in probe_beats], pr_shot_pred, shot_labels), 4),
            "mood_macro_f1": round(macro_f1([b["director"]["mood"] for b in probe_beats], pr_mood_pred, mood_labels), 4),
            "module_acceptable_hit_rate": round(sum(1 for p, b in zip(pr_mod_pred, probe_beats) if p in b["acceptable_module_ids"]) / len(probe_beats), 4),
        },
    }

    # 4. Zero-shot lexical rule baseline
    rule_te = [rule_tension_tempo(t) for t in te_texts]
    rule_pr = [rule_tension_tempo(t) for t in pr_texts]
    rule_metrics = {
        "test": {
            "tension_mae": round(float(np.mean(np.abs(np.array([x[0] for x in rule_te]) - y_te_t))), 4),
            "tempo_mae": round(float(np.mean(np.abs(np.array([x[1] for x in rule_te]) - y_te_v))), 4),
        },
        "probe": {
            "tension_mae": round(float(np.mean(np.abs(np.array([x[0] for x in rule_pr]) - y_pr_t))), 4),
            "tempo_mae": round(float(np.mean(np.abs(np.array([x[1] for x in rule_pr]) - y_pr_v))), 4),
        },
    }

    # 5. Counterexamples directional check (40 contrast pairs, changed beat index = 1)
    by_pair: dict[str, dict[str, dict]] = {}
    for d in ce_docs:
        pid = d["provenance"]["pair_id"]
        role = d["provenance"]["pair_role"]
        by_pair.setdefault(pid, {})[role] = d["beats"][1]

    ce_correct = 0
    ce_total = 0
    for pid, roles in sorted(by_pair.items()):
        if "control" not in roles or "contrast" not in roles:
            continue
        b_ctrl, b_cont = roles["control"], roles["contrast"]
        X_pair, _, _ = build_tfidf_matrix([b_ctrl["text"], b_cont["text"]], vocab, idf)
        p_pair = predict_ridge(X_pair, w_t, b_t)
        true_diff = b_cont["director"]["tension"] - b_ctrl["director"]["tension"]
        if abs(true_diff) < 0.05:
            continue
        ce_total += 1
        pred_diff = float(p_pair[1] - p_pair[0])
        if (true_diff > 0 and pred_diff > 0) or (true_diff < 0 and pred_diff < 0):
            ce_correct += 1

    # Per-style breakdown on probe
    probe_by_style = {}
    for style in sorted({d["style"] for d in probe_docs}):
        idx = [i for i, d in enumerate(probe_docs) for _ in d["beats"] if d["style"] == style]
        # Map beat indices
        beat_idx = []
        pos = 0
        for d in probe_docs:
            for _ in d["beats"]:
                if d["style"] == style:
                    beat_idx.append(pos)
                pos += 1
        probe_by_style[style] = {
            "beats": len(beat_idx),
            "ridge_tension_mae": round(float(np.mean(np.abs(pred_pr_t[beat_idx] - y_pr_t[beat_idx]))), 4),
            "ridge_tempo_mae": round(float(np.mean(np.abs(pred_pr_v[beat_idx] - y_pr_v[beat_idx]))), 4),
            "const_tension_mae": round(float(np.mean(np.abs(y_pr_t[beat_idx] - mean_t))), 4),
        }

    report = {
        "train_beats": len(train_beats),
        "test_beats": len(test_beats),
        "probe_beats": len(probe_beats),
        "constant_baseline": const_metrics,
        "tfidf_ridge_char_1_3gram": ridge_metrics,
        "naive_bayes_char_1_3gram": nb_metrics,
        "lexical_rule_baseline": rule_metrics,
        "counterexamples_tension_direction": {
            "correct": ce_correct,
            "evaluated_pairs": ce_total,
            "accuracy": round(ce_correct / max(1, ce_total), 4),
        },
        "probe_by_style": probe_by_style,
    }
    OUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    OUT_REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
