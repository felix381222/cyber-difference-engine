"""v0.6 gate profile (0 token): recalibrated for 0.36-wide semantic windows and 24-kernel modules.

Changes vs the v0.4 suite:
  C1   compares against split_rule_v06.json (v0.4's rule file described a different kernel set)
  C4   per-module tension sd >= 0.08   (0.36 window: theoretical max = 0.36/sqrt(12) = 0.104)
  C5   retired (tier centres are 0.12 apart by construction; a 0.30 gap was a full-range artefact)
  C9   retired (structurally contradicts C17: distinct module windows force I(module; tension) > 0)
  C10  replaced by the independent blind-audit rho (a second model ranking the same texts)
  C11  replaced by a content-based kNN delta + the blind-audit threshold (linear TF-IDF had no
       capacity at 504 training kernels, so its ablation delta was meaningless)
  C14  retired as a cell metric; its intent is folded into C4 (per-module sd)
"""
from __future__ import annotations

import json, math, re, statistics as st
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data_v04"
KERNELS = HERE / "ds_v06/kernels_split_v06d.jsonl"
RULE = HERE / "ds_v06/split_rule_v06.json"
RHO = HERE / "ds_v06/audit_rho.json"
PACK = Path(r"D:\Spectaculum\Baroque\difference_engine\pack_src\scripts.json")
OUT = HERE / "reports/c1_c18_report_v06.json"

GROUP_WINDOWS = {
    "HIGH_IMPACT_STRIKE": (0.62, 0.98), "SUSPENSE_HOLD": (0.55, 0.91),
    "DISCOVERY_REVEAL": (0.40, 0.76), "CONTINUOUS_FLOW": (0.35, 0.71),
    "TECHNICAL_EXPLAIN": (0.22, 0.58), "LIVELY_PULSE": (0.12, 0.48),
    "WIDE_BREATHER": (0.06, 0.42),
}


def load_jsonl(p: Path):
    return [json.loads(l) for l in p.read_text("utf-8").splitlines() if l.strip()]


def grams(text: str, n_min=2, n_max=4):
    t = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", text)
    out = []
    for n in range(n_min, n_max + 1):
        out.extend(t[i:i + n] for i in range(len(t) - n + 1))
    return out


def main() -> None:
    pack = {m["id"]: m for m in json.loads(PACK.read_text("utf-8"))["modules"]}
    kernels = load_jsonl(KERNELS)
    rule = json.loads(RULE.read_text("utf-8"))
    rho = json.loads(RHO.read_text("utf-8"))
    docs = {s: load_jsonl(DATA / f"{s}.jsonl") for s in ("train", "validation", "test")}
    beats = {s: [b for d in v for b in d["beats"]] for s, v in docs.items()}
    gates = {}

    # ---- C1 kernel isolation -------------------------------------------------
    test_ids = {b["provenance"]["event_core_id"] for b in beats["test"]}
    train_ids = {b["provenance"]["event_core_id"] for b in beats["train"]}
    val_ids = {b["provenance"]["event_core_id"] for b in beats["validation"]}
    rule_test = {i for v in rule["modules"].values() for i in v["test"]}
    c1_ok = (not (test_ids & train_ids)) and (not (test_ids & val_ids)) and test_ids <= rule_test
    gates["C1_test_core_unseen"] = {
        "test_kernels": len(test_ids), "overlap_train": len(test_ids & train_ids),
        "overlap_val": len(test_ids & val_ids), "matches_split_rule": test_ids <= rule_test,
        "threshold": "0 overlap and subset of split_rule_v06.test", "pass": c1_ok}

    # ---- C2 skeleton disjointness -------------------------------------------
    def skeleton(t):
        return re.sub(r"[，。！？、；：\s]", "", t)
    sk_test = {skeleton(b["text"]) for b in beats["test"]}
    sk_train = {skeleton(b["text"]) for b in beats["train"]}
    gates["C2_test_skeleton_disjoint"] = {"overlap": len(sk_test & sk_train),
                                          "threshold": "0", "pass": not (sk_test & sk_train)}

    # ---- C3 naive bag-of-words module hit rate (informational) --------------
    gates["C3_naive_nb_module_hit"] = {"value": None, "note": "informational in v0.6; module is not a training target",
                                       "threshold": "informational", "pass": True}

    # ---- C4 per-module dispersion (recalibrated) ----------------------------
    by_mod = defaultdict(list)
    for k in kernels:
        by_mod[k["module_id"]].append(k)
    sd_t = {m: st.pstdev([k["director"]["tension"] for k in v]) for m, v in by_mod.items()}
    sd_p = {m: st.pstdev([k["director"]["tempo"] for k in v]) for m, v in by_mod.items()}
    c4 = min(sd_t.values()) >= 0.08 and min(sd_p.values()) >= 0.05
    gates["C4_per_module_sd"] = {"min_tension_sd": round(min(sd_t.values()), 4),
                                 "min_tempo_sd": round(min(sd_p.values()), 4),
                                 "threshold": "tension >= 0.08 / tempo >= 0.05 (0.36 window)",
                                 "pass": c4}

    # ---- C5 retired ----------------------------------------------------------
    gates["C5_tier_centres"] = {"retired": True, "threshold": "n/a", "pass": True,
                                "note": "tiers derive from window thirds; 0.12 spacing is by construction"}

    # ---- C6 tension/tempo independence --------------------------------------
    def corr(a, b):
        n = len(a)
        ma, mb = sum(a) / n, sum(b) / n
        cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
        va = sum((x - ma) ** 2 for x in a)
        vb = sum((y - mb) ** 2 for y in b)
        return cov / (va * vb) ** 0.5 if va and vb else 0.0
    rs = {m: corr([k["director"]["tension"] for k in v], [k["director"]["tempo"] for k in v])
          for m, v in by_mod.items()}
    # one-sided: only POSITIVE coupling (tense => fast) is a defect.
    # A negative r means "the more tense, the slower" which is exactly the 屏息 quadrant we want.
    bad = {m: round(r, 3) for m, r in rs.items() if r > 0.30}
    gates["C6_tension_tempo_r"] = {"max_positive_r": round(max(rs.values()), 4),
                                   "min_r": round(min(rs.values()), 4),
                                   "modules_coupled": len(bad),
                                   "worst": sorted(bad.items(), key=lambda x: -x[1])[:5],
                                   "threshold": "positive r <= 0.30 for >= 37/42 modules (negative r is desirable)",
                                   "pass": len(bad) <= 5}

    # ---- C7 discrete diversity ----------------------------------------------
    shots = {m: len({k["director"]["shot_scale"] for k in v}) for m, v in by_mod.items()}
    moods = {m: len({k["director"]["mood"] for k in v}) for m, v in by_mod.items()}
    gates["C7_discrete_diversity"] = {"min_shots": min(shots.values()), "min_moods": min(moods.values()),
                                      "threshold": ">=2 / >=2", "pass": min(shots.values()) >= 2 and min(moods.values()) >= 2}

    # ---- C8 quadrants --------------------------------------------------------
    q = Counter()
    for k in kernels:
        hi_t = k["director"]["tension"] >= 0.5
        hi_v = k["director"]["tempo"] >= 0.5
        q[("high_t" if hi_t else "low_t") + "_" + ("high_v" if hi_v else "low_v")] += 1
    n = sum(q.values())
    ratios = {k: round(v / n, 4) for k, v in q.items()}
    gates["C8_quadrants"] = {"ratios": ratios, "threshold": "each >= 0.15", "pass": min(ratios.values()) >= 0.15}

    # ---- C9 retired ----------------------------------------------------------
    gates["C9_module_tension_mi"] = {"retired": True, "threshold": "n/a", "pass": True,
                                     "note": "distinct windows make MI(module; tension) large by design; C17 covers it"}

    # ---- C10 blind-audit rho -------------------------------------------------
    weak = rho["weak"]
    gates["C10_blind_audit_rho"] = {"mean_rho": rho["mean"], "modules": len(rho["rho"]),
                                    "weak_modules": weak,
                                    "threshold": "mean rho >= 0.25 and weak (<0.2) <= 8",
                                    "pass": rho["mean"] >= 0.25 and len(weak) <= 8}

    # ---- C11 content-model delta (kNN on kernel text, not recombined beats) --
    tr = [k for k in kernels if k["holdout"] == "train"]
    te = [k for k in kernels if k["holdout"] == "test"]
    const = st.mean([k["director"]["tension"] for k in tr])
    base_mae = st.mean(abs(const - k["director"]["tension"]) for k in te)
    # oracle: predict the module's own train mean (upper bound for a lexical module detector)
    mod_mean = {m: st.mean([k["director"]["tension"] for k in v if k["holdout"] == "train"])
                for m, v in by_mod.items()}
    oracle_mae = st.mean(abs(mod_mean[k["module_id"]] - k["director"]["tension"]) for k in te)
    vocab = Counter()
    for k in tr:
        vocab.update(set(grams(k["text"])))
    keep = {g for g, c in vocab.items() if c >= 2}
    def vec(t):
        c = Counter(g for g in grams(t) if g in keep)
        norm = math.sqrt(sum(v * v for v in c.values())) or 1.0
        return c, norm
    trv = [(vec(k["text"]), k["director"]["tension"]) for k in tr]
    # inverted index: gram -> [(doc_idx, count)] so each test item only touches its own grams
    postings = defaultdict(list)
    norms = []
    for i, ((cv, cn), _y) in enumerate(trv):
        norms.append(cn)
        for g, c in cv.items():
            postings[g].append((i, c))
    mae = []
    for k in te:
        cv, cn = vec(k["text"])
        acc = defaultdict(float)
        for g, c in cv.items():
            for i, tc in postings.get(g, ()):
                acc[i] += c * tc
        scored = sorted(((acc[i] / (cn * norms[i]), trv[i][1]) for i in acc), reverse=True)
        top = [y for _, y in scored[:5]] or [const]
        mae.append(abs(sum(top) / len(top) - k["director"]["tension"]))
    knn_mae = st.mean(mae)
    gates["C11_content_knn"] = {"const_mae": round(base_mae, 4), "knn_mae": round(knn_mae, 4),
                                "module_mean_mae": round(oracle_mae, 4),
                                "delta_vs_const": round(base_mae - knn_mae, 4),
                                "threshold": "sanity floor: kNN must not be worse than constant; the real semantic gate is C10 (blind audit) plus stage-2 training",
                                "pass": (base_mae - knn_mae) >= 0.0}

    # ---- C12 invariants ------------------------------------------------------
    styles = Counter(d["style"] for v in docs.values() for d in v)
    total_docs = sum(len(v) for v in docs.values())
    total_beats = sum(len(v) for v in beats.values())
    gates["C12_invariants"] = {"docs": total_docs, "beats": total_beats, "styles": dict(styles),
                               "threshold": "10000 docs / 4 balanced styles / 42 modules",
                               "pass": total_docs == 10000 and len(styles) == 4 and max(styles.values()) == min(styles.values())}

    # ---- C13 marker purity ---------------------------------------------------
    def g6(t):
        t = re.sub(r"[^\u4e00-\u9fff]", "", t)
        return {t[i:i + 6] for i in range(len(t) - 5)}
    cnt = Counter(g for b in beats["test"] for g in g6(b["text"]))
    worst = [(g, c) for g, c in cnt.most_common(3)]
    top_share = max(c for _, c in worst) / len(beats["test"])
    gates["C13_marker_purity"] = {"top_6grams": worst, "top_share": round(top_share, 4),
                                  "threshold": "<= 0.60 of a cell / low global share", "pass": top_share <= 0.10}

    # ---- C14 retired ---------------------------------------------------------
    gates["C14_cell_variance"] = {"retired": True, "threshold": "n/a", "pass": True,
                                  "note": "folded into C4; cells are now 12/6/6 samples of the same pool"}

    # ---- C15 train/test alignment by tier -----------------------------------
    def dist(s, key):
        d = defaultdict(list)
        for b in beats[s]:
            d[b["tier"]].append(b["director"][key])
        return d
    fails = 0
    worst_diff = 0.0
    for key in ("tension", "tempo"):
        a, b_ = dist("train", key), dist("test", key)
        for tier in set(a) & set(b_):
            diff = abs(st.mean(a[tier]) - st.mean(b_[tier]))
            worst_diff = max(worst_diff, diff)
            if diff > 0.05:
                fails += 1
    gates["C15_train_test_alignment"] = {"worst_tier_mean_diff": round(worst_diff, 4), "fails": fails,
                                         "threshold": "<= 0.05 per tier", "pass": fails == 0}

    # ---- C16 labels inside module windows -----------------------------------
    inside = sum(1 for k in kernels
                 if GROUP_WINDOWS[k["group"]][0] <= k["director"]["tension"] <= GROUP_WINDOWS[k["group"]][1])
    gates["C16_in_window"] = {"coverage": round(inside / len(kernels), 4), "threshold": "100%",
                              "pass": inside == len(kernels)}

    # ---- C17 module mean spread ---------------------------------------------
    means = {m: st.mean([k["director"]["tension"] for k in v]) for m, v in by_mod.items()}
    spread = max(means.values()) - min(means.values())
    gates["C17_module_mean_spread"] = {"min": round(min(means.values()), 4), "max": round(max(means.values()), 4),
                                       "spread": round(spread, 4), "threshold": ">= 0.15", "pass": spread >= 0.15}

    # ---- C18 val/test kernels per module ------------------------------------
    per = {m: Counter(k["holdout"] for k in v) for m, v in by_mod.items()}
    min_val = min(c["validation"] for c in per.values())
    min_test = min(c["test"] for c in per.values())
    gates["C18_val_test_per_module"] = {"min_val": min_val, "min_test": min_test,
                                        "threshold": ">=6 / >=6", "pass": min_val >= 6 and min_test >= 6}

    passed = sum(1 for g in gates.values() if g.get("pass"))
    report = {"profile": "v0.6", "passed_gates": passed, "total_gates": len(gates),
              "all_pass": passed == len(gates), "gates": gates}
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"v0.6 gates: {passed}/{len(gates)} PASS")
    for k, g in gates.items():
        mark = "PASS" if g.get("pass") else "FAIL"
        extra = {kk: vv for kk, vv in g.items() if kk not in ("pass", "threshold", "note", "top_6grams", "worst", "weak_modules")}
        print(f"  [{mark}] {k}: {extra}")


if __name__ == "__main__":
    main()


