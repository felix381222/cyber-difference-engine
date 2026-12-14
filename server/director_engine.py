"""Deterministic Utility AI Director Engine + BGE INT8 ONNX Runtime inference.

Implements §3.1 & §3.2 of cyber_difference_engine_auto_animator_plan.md:
  1. Beat segmentation (punctuation / line-break / cadence splitting)
  2. Dual-path analysis:
     - Explicit lexicon trigger matching (trigger_lexicon.json)
     - Neural INT8 ONNX inference (bge_director_int8.onnx -> 512d embedding + 4D director controls)
  3. Deterministic Utility AI sequence planner:
     Score(s_t | s_{t-1}) = w1*Sim + w2*P_trans + w3*Match(Curve) + w4*Lexicon - w5*Fatigue
     with hard constraints: forbidden_prev_groups, cooldown_beats, max_pair_complexity budget.
  4. Dynamic param_bindings evaluation for frontend 4-layer animation rendering.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import time
from typing import Any

import numpy as np
import onnxruntime as ort
from transformers import AutoTokenizer

REPO_ROOT = Path(__file__).resolve().parent.parent
PACK_SRC = REPO_ROOT / "difference_engine" / "pack_src"
ARTIFACT_DIR = REPO_ROOT / "artifacts" / "bge_director_v2"
PREFABS_DIR = REPO_ROOT / "web" / "public" / "prefabs"

SHOT_SCALE_LABELS = ["EXTREME_CLOSE_UP", "CLOSE_UP", "MEDIUM", "WIDE"]
MOOD_LABELS = ["COOL", "NEUTRAL", "WARM"]


def softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - np.max(x, axis=-1, keepdims=True))
    return e / np.sum(e, axis=-1, keepdims=True)


def split_beats(raw_text: str) -> list[str]:
    """Split raw Chinese/mixed script text into playable director beats."""
    lines = [ln.strip() for ln in raw_text.replace("\r\n", "\n").split("\n") if ln.strip()]
    beats: list[str] = []
    for line in lines:
        if len(line) <= 44:
            beats.append(line)
            continue
        # Split long paragraphs on sentence-ending punctuation
        parts = re.split(r"(?<=[。！？!?；;…])", line)
        buf = ""
        for p in parts:
            p = p.strip()
            if not p:
                continue
            if buf and len(buf) + len(p) > 42:
                beats.append(buf)
                buf = p
            else:
                buf = f"{buf}{p}"
        if buf:
            beats.append(buf)
    return beats[:32] if beats else ["齿轮开始咬合，差分机进入自检序列。"]


def narrative_curve(progress: float, preset: str = "classic_arc") -> float:
    """Macro tension envelope Curve(t) over normalized progress t in [0, 1]."""
    t = max(0.0, min(1.0, progress))
    if preset == "flat_archival":
        return 0.30 + 0.12 * math.sin(math.pi * t)
    if preset == "escalating_overload":
        return 0.25 + 0.70 * (t ** 1.35)
    if preset == "pulse_wave":
        return 0.48 + 0.34 * math.sin(2.0 * math.pi * t - 0.4)
    # Default classic 起-承-转-合 arc peaking around 72%-82%
    if t < 0.25:
        return 0.28 + (t / 0.25) * 0.22
    if t < 0.78:
        return 0.50 + ((t - 0.25) / 0.53) * 0.40
    return 0.90 - ((t - 0.78) / 0.22) * 0.52


class CyberDirectorService:
    def __init__(self, artifact_dir: Path = ARTIFACT_DIR, pack_src: Path = PACK_SRC):
        self.artifact_dir = artifact_dir
        self.pack_src = pack_src

        scripts = json.loads((pack_src / "scripts.json").read_text("utf-8"))
        self.primitives = {p["id"]: p for p in scripts["primitives"]}
        self.modules = scripts["modules"]
        self.modules_by_id = {m["id"]: m for m in self.modules}
        self.themes = {t["id"]: t for t in scripts["themes"]}
        self.transition = json.loads((pack_src / "transition_matrix.json").read_text("utf-8"))
        self.lexicon = json.loads((pack_src / "trigger_lexicon.json").read_text("utf-8"))

        # Load INT8 ONNX model + tokenizer + embeddings.f16
        tok_dir = artifact_dir / "tokenizer"
        self.tokenizer = AutoTokenizer.from_pretrained(tok_dir)
        so = ort.SessionOptions()
        so.intra_op_num_threads = 4
        so.inter_op_num_threads = 1
        onnx_path = artifact_dir / "bge_director_int8.onnx"
        self.session = ort.InferenceSession(str(onnx_path), sess_options=so, providers=["CPUExecutionProvider"])
        self.model_size_mb = round(onnx_path.stat().st_size / (1024 * 1024), 2)

        emb_meta = json.loads((artifact_dir / "embeddings_meta.json").read_text("utf-8"))
        self.emb_meta = emb_meta
        self.module_ids_emb = emb_meta["module_ids"]
        emb_raw = (artifact_dir / "embeddings.f16").read_bytes()
        self.module_embeddings = np.frombuffer(emb_raw, dtype="<f2").reshape(tuple(emb_meta["shape"])).astype(np.float32)

        # Precompute lookup index from module_id -> embedding row
        self.mod_emb_index = {mid: idx for idx, mid in enumerate(self.module_ids_emb)}

        # Pre-index trigger terms for fast explicit cue detection
        self.lexicon_entries = self.lexicon.get("entries", [])

    def get_prefabs_manifest(self) -> dict[str, Any]:
        mf = PREFABS_DIR / "manifest.json"
        if mf.exists():
            return json.loads(mf.read_text("utf-8"))
        return {"generated_by": "none", "updated_at": None, "assets": []}

    def get_catalog(self) -> dict[str, Any]:
        return {
            "model": {
                "name": "BAAI/bge-small-zh-v1.5 (Stage-2 Fine-Tuned INT8 ONNX)",
                "artifact": self.artifact_dir.name,
                "int8_size_mb": self.model_size_mb,
                "embedding_dim": int(self.module_embeddings.shape[1]),
                "module_count": len(self.modules),
                "primitive_count": len(self.primitives),
                "theme_count": len(self.themes),
            },
            "themes": list(self.themes.values()),
            "groups": self.transition["groups"],
            "transition_matrix": self.transition,
            "primitives": list(self.primitives.values()),
            "modules": self.modules,
            "prefabs": self.get_prefabs_manifest(),
        }

    def match_lexicon(self, text: str) -> tuple[list[dict[str, Any]], dict[str, float]]:
        hits: list[dict[str, Any]] = []
        mod_boost: dict[str, float] = {}
        for entry in self.lexicon_entries:
            term = entry.get("term", "")
            if term and term in text:
                w = float(entry.get("weight", 0.15))
                hits.append(
                    {
                        "term": term,
                        "kind": entry.get("kind", "keyword"),
                        "weight": w,
                        "modules": entry.get("modules", []),
                    }
                )
                for mid in entry.get("modules", []):
                    mod_boost[mid] = mod_boost.get(mid, 0.0) + w
        # Also match module trigger_keywords directly
        for m in self.modules:
            for kw in m.get("trigger_keywords", []):
                if kw and kw in text:
                    mod_boost[m["id"]] = mod_boost.get(m["id"], 0.0) + 0.12
                    if not any(h["term"] == kw for h in hits):
                        hits.append({"term": kw, "kind": "module_trigger", "weight": 0.12, "modules": [m["id"]]})
        hits.sort(key=lambda x: -x["weight"])
        return hits[:8], mod_boost

    def infer_beats(self, texts: list[str]) -> tuple[dict[str, np.ndarray], float]:
        t0 = time.perf_counter()
        enc = self.tokenizer(texts, padding=True, truncation=True, max_length=96, return_tensors="np")
        outs = self.session.run(
            ["embedding", "tension", "tempo", "shot_scale_logits", "mood_logits"],
            {
                "input_ids": enc["input_ids"].astype(np.int64),
                "attention_mask": enc["attention_mask"].astype(np.int64),
            },
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        emb = outs[0]
        emb = emb / np.clip(np.linalg.norm(emb, axis=-1, keepdims=True), 1e-12, None)
        return (
            {
                "embedding": emb,
                "tension": outs[1],
                "tempo": outs[2],
                "shot_scale_logits": outs[3],
                "mood_logits": outs[4],
            },
            elapsed_ms,
        )

    def _eval_param_bindings(self, module: dict[str, Any], tension: float, tempo: float, beat_idx: int, top_verb: str) -> dict[str, Any]:
        resolved: dict[str, Any] = {}
        # Safe numeric evaluation for known binding keys
        rms_peak = min(1.0, 0.25 + 0.65 * tension + 0.1 * tempo)
        index_hex = f"{beat_idx + 1:02X}"
        for k, expr in module.get("param_bindings", {}).items():
            if "gear_rpm" in k:
                resolved[k] = round(15.0 + 95.0 * tension, 2)
            elif "shake_amp" in k:
                resolved[k] = round(0.02 + 0.06 * rms_peak, 4)
            elif "chroma_shift" in k:
                resolved[k] = round(0.004 + 0.015 * tension, 4)
            elif "reg_header" in k:
                resolved[k] = f"REG_0x{index_hex} // {top_verb or 'SYNC'}"
            else:
                # Generic linear fallback
                resolved[k] = round(0.1 + 0.8 * tension, 3) if isinstance(expr, str) else expr
        return resolved

    def direct(
        self,
        raw_text: str,
        theme_id: str = "THEME_BRASS_ARCHIVE",
        curve_preset: str = "classic_arc",
        weights: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        theme = self.themes.get(theme_id, next(iter(self.themes.values())))
        max_pair_complexity = int(theme.get("max_pair_complexity", 14))
        w = {
            "sim": 1.15,
            "trans": 0.45,
            "curve": 0.55,
            "director_match": 0.85,
            "lexicon": 0.35,
            "fatigue": 0.55,
            **(weights or {}),
        }

        beat_texts = split_beats(raw_text)
        preds, infer_ms = self.infer_beats(beat_texts)
        shot_probs = softmax(preds["shot_scale_logits"])
        mood_probs = softmax(preds["mood_logits"])
        sim_matrix = preds["embedding"] @ self.module_embeddings.T  # [N, 42]

        probs_table = self.transition["probabilities"]
        forbidden_pairs = {tuple(pair) for pair in self.transition.get("forbidden", [])}

        recent_modules: list[str] = []
        recent_groups: list[str] = []
        cooldown_map: dict[str, int] = {}
        prev_module: dict[str, Any] | None = None

        timeline: list[dict[str, Any]] = []
        t_cursor = 0.0
        illegal_transitions = 0
        budget_violations = 0

        n_beats = len(beat_texts)
        for i, text in enumerate(beat_texts):
            progress = i / max(1, n_beats - 1) if n_beats > 1 else 0.5
            target_tension = narrative_curve(progress, curve_preset)

            tension = float(np.clip(preds["tension"][i], 0.0, 1.0))
            tempo = float(np.clip(preds["tempo"][i], 0.0, 1.0))
            shot_idx = int(np.argmax(shot_probs[i]))
            mood_idx = int(np.argmax(mood_probs[i]))
            shot_scale = SHOT_SCALE_LABELS[shot_idx]
            mood = MOOD_LABELS[mood_idx]

            lex_hits, lex_boost = self.match_lexicon(text)

            # Duration: 2.0s - 5.2s scaled inversely with tempo and proportionally to length
            duration_s = round(max(2.0, min(5.2, 3.6 + 0.035 * len(text) - 1.55 * tempo)), 2)

            candidates = []
            for m in self.modules:
                mid = m["id"]
                grp = m["group"]
                dc = m["director_constraints"]
                t_lo, t_hi = dc["tension_range"]
                v_lo, v_hi = dc["tempo_range"]

                # Hard constraints check
                hard_blocked = False
                block_reasons = []
                if prev_module is not None:
                    prev_grp = prev_module["group"]
                    if prev_grp in dc.get("forbidden_prev_groups", []) or (prev_grp, grp) in forbidden_pairs:
                        hard_blocked = True
                        block_reasons.append("forbidden_prev_group")
                    if int(prev_module["complexity_cost"]) + int(m["complexity_cost"]) > max_pair_complexity:
                        hard_blocked = True
                        block_reasons.append("complexity_budget")
                if cooldown_map.get(mid, 0) > 0:
                    hard_blocked = True
                    block_reasons.append("cooldown")

                emb_row = self.mod_emb_index[mid]
                sim_score = float(sim_matrix[i, emb_row])

                # Transition probability
                if prev_module is None:
                    p_trans = 0.25
                else:
                    p_trans = float(probs_table.get(prev_module["group"], {}).get(grp, 0.10))
                    if grp in prev_module["director_constraints"].get("preferred_next_groups", []):
                        p_trans += 0.12

                # 4D Director parameter match
                t_mid = 0.5 * (t_lo + t_hi)
                v_mid = 0.5 * (v_lo + v_hi)
                in_t = 1.0 if (t_lo <= tension <= t_hi) else 0.0
                in_v = 1.0 if (v_lo <= tempo <= v_hi) else 0.0
                director_match = (
                    0.45 * (1.0 - abs(tension - t_mid))
                    + 0.35 * (1.0 - abs(tempo - v_mid))
                    + 0.12 * in_t
                    + 0.08 * in_v
                    + (0.10 if dc["shot_scale"] == shot_scale else 0.0)
                )

                # Macro curve match
                curve_match = 1.0 - abs(target_tension - t_mid)

                # Fatigue penalty over recent 3 beats
                fatigue = 0.0
                if mid in recent_modules[-3:]:
                    fatigue += 0.65
                fatigue += 0.18 * recent_groups[-3:].count(grp)

                lex_score = min(0.6, lex_boost.get(mid, 0.0))

                total = (
                    w["sim"] * sim_score
                    + w["trans"] * p_trans
                    + w["curve"] * curve_match
                    + w["director_match"] * director_match
                    + w["lexicon"] * lex_score
                    - w["fatigue"] * fatigue
                )
                candidates.append(
                    {
                        "module": m,
                        "total": total,
                        "hard_blocked": hard_blocked,
                        "block_reasons": block_reasons,
                        "breakdown": {
                            "sim": round(sim_score, 4),
                            "p_trans": round(p_trans, 4),
                            "curve_match": round(curve_match, 4),
                            "director_match": round(director_match, 4),
                            "lexicon": round(lex_score, 4),
                            "fatigue": round(fatigue, 4),
                        },
                    }
                )

            valid = [c for c in candidates if not c["hard_blocked"]]
            pool = valid if valid else candidates
            pool.sort(key=lambda c: -c["total"])
            chosen = pool[0]
            chosen_mod = chosen["module"]

            if prev_module is not None:
                if (prev_module["group"], chosen_mod["group"]) in forbidden_pairs:
                    illegal_transitions += 1
                if int(prev_module["complexity_cost"]) + int(chosen_mod["complexity_cost"]) > max_pair_complexity:
                    budget_violations += 1

            # Update cooldowns & history
            for k in list(cooldown_map.keys()):
                cooldown_map[k] -= 1
                if cooldown_map[k] <= 0:
                    del cooldown_map[k]
            cd = int(chosen_mod["director_constraints"].get("cooldown_beats", 2))
            if cd > 0:
                cooldown_map[chosen_mod["id"]] = cd
            recent_modules.append(chosen_mod["id"])
            recent_groups.append(chosen_mod["group"])

            top_verb = lex_hits[0]["term"] if lex_hits else chosen_mod.get("trigger_keywords", ["SYNC"])[0]
            bindings = self._eval_param_bindings(chosen_mod, tension, tempo, i, top_verb)

            top3 = [
                {
                    "module_id": c["module"]["id"],
                    "group": c["module"]["group"],
                    "score": round(c["total"], 4),
                    "sim": c["breakdown"]["sim"],
                }
                for c in pool[:3]
            ]

            timeline.append(
                {
                    "index": i,
                    "start_s": round(t_cursor, 2),
                    "duration_s": duration_s,
                    "end_s": round(t_cursor + duration_s, 2),
                    "text": text,
                    "target_curve_tension": round(target_tension, 4),
                    "director": {
                        "tension": round(tension, 4),
                        "tempo": round(tempo, 4),
                        "shot_scale": shot_scale,
                        "shot_scale_conf": round(float(shot_probs[i, shot_idx]), 4),
                        "mood": mood,
                        "mood_conf": round(float(mood_probs[i, mood_idx]), 4),
                    },
                    "lexicon_hits": lex_hits,
                    "module": {
                        "id": chosen_mod["id"],
                        "group": chosen_mod["group"],
                        "complexity_cost": chosen_mod["complexity_cost"],
                        "semantic_anchor": chosen_mod["semantic_anchor"],
                        "tracks": chosen_mod["tracks"],
                    },
                    "param_bindings": bindings,
                    "utility_score": round(chosen["total"], 4),
                    "score_breakdown": chosen["breakdown"],
                    "top3_candidates": top3,
                }
            )
            t_cursor += duration_s
            prev_module = chosen_mod

        # Summary telemetry
        unique_mods = len({b["module"]["id"] for b in timeline})
        rep3 = sum(
            1
            for i in range(len(timeline))
            if timeline[i]["module"]["id"] in [timeline[j]["module"]["id"] for j in range(max(0, i - 3), i)]
        )
        curve_mae = float(
            np.mean([abs(b["director"]["tension"] - b["target_curve_tension"]) for b in timeline])
        )

        return {
            "theme": theme,
            "curve_preset": curve_preset,
            "total_duration_s": round(t_cursor, 2),
            "beat_count": len(timeline),
            "inference_ms": round(infer_ms, 2),
            "per_beat_ms": round(infer_ms / max(1, len(timeline)), 2),
            "telemetry": {
                "illegal_transitions": illegal_transitions,
                "budget_violations": budget_violations,
                "max_pair_complexity": max_pair_complexity,
                "unique_modules": unique_mods,
                "recent3_repeat_rate": round(rep3 / max(1, len(timeline)), 4),
                "curve_fit_mae": round(curve_mae, 4),
            },
            "timeline": timeline,
        }
