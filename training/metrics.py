"""Shared metric calculations matching corpus_v04/probe_blind_test.py."""
from __future__ import annotations

import numpy as np
from scipy.stats import spearmanr

from model import MOOD_LABELS, SHOT_SCALE_LABELS


def pearson_r(a: np.ndarray, b: np.ndarray) -> float:
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if len(a) < 2:
        return 0.0
    sa, sb = float(np.std(a)), float(np.std(b))
    if sa < 1e-12 or sb < 1e-12:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def spearman_rho(a: np.ndarray, b: np.ndarray) -> float:
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if len(a) < 2 or float(np.std(a)) < 1e-12 or float(np.std(b)) < 1e-12:
        return 0.0
    res = spearmanr(a, b)
    val = float(res.statistic)
    return 0.0 if np.isnan(val) else val


def macro_f1_ids(y_true: np.ndarray, y_pred: np.ndarray, num_classes: int) -> float:
    f1s = []
    for c in range(num_classes):
        tp = int(np.sum((y_true == c) & (y_pred == c)))
        fp = int(np.sum((y_true != c) & (y_pred == c)))
        fn = int(np.sum((y_true == c) & (y_pred != c)))
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1s.append(2.0 * prec * rec / (prec + rec) if (prec + rec) else 0.0)
    return float(sum(f1s) / max(1, len(f1s)))


def compute_director_metrics(
    y_tension: np.ndarray,
    p_tension: np.ndarray,
    y_tempo: np.ndarray,
    p_tempo: np.ndarray,
    y_shot: np.ndarray,
    p_shot: np.ndarray,
    y_mood: np.ndarray,
    p_mood: np.ndarray,
) -> dict[str, float]:
    t_mae = float(np.mean(np.abs(p_tension - y_tension)))
    v_mae = float(np.mean(np.abs(p_tempo - y_tempo)))
    t_r = pearson_r(p_tension, y_tension)
    v_r = pearson_r(p_tempo, y_tempo)
    t_rho = spearman_rho(p_tension, y_tension)
    v_rho = spearman_rho(p_tempo, y_tempo)
    shot_f1 = macro_f1_ids(y_shot, p_shot, len(SHOT_SCALE_LABELS))
    shot_acc = float(np.mean(y_shot == p_shot))
    mood_f1 = macro_f1_ids(y_mood, p_mood, len(MOOD_LABELS))
    mood_acc = float(np.mean(y_mood == p_mood))
    composite = (1.0 - t_mae) + (1.0 - v_mae) + 0.5 * t_r + 0.5 * v_r + 0.35 * shot_f1 + 0.35 * mood_f1
    return {
        "tension_mae": round(t_mae, 4),
        "tension_pearson_r": round(t_r, 4),
        "tension_spearman_rho": round(t_rho, 4),
        "tempo_mae": round(v_mae, 4),
        "tempo_pearson_r": round(v_r, 4),
        "tempo_spearman_rho": round(v_rho, 4),
        "shot_scale_macro_f1": round(shot_f1, 4),
        "shot_scale_acc": round(shot_acc, 4),
        "mood_macro_f1": round(mood_f1, 4),
        "mood_acc": round(mood_acc, 4),
        "composite_score": round(composite, 4),
    }
