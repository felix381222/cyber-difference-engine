"""Offline rule replay and frozen action-span retrieval diagnostics."""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile


ARTIFACTS = Path(__file__).resolve().parents[2] / "artifacts"
REPORT = ARTIFACTS / "cde-p2-20261217-2008"
BGE = ARTIFACTS / "bge_director_v2"
MODEL = BGE / "bge_director_int8.onnx"
TOKENIZER = BGE / "tokenizer" / "tokenizer.json"
SHA256 = {
    REPORT / "folds.jsonl": "a6d261648adef31813c14a056eab876aaee8f64905e9689e4896549c24977e4b",
    REPORT / "reference_phrases.jsonl": "86cf7f066626765736b8b1d9840908a1884558f8d8d8044bf26f350d67e181fc",
    REPORT / "action_probe.jsonl": "0ca69a60b3ba7301609d85786ea12b08a762e217e144562f2d6d1efce064c896",
    MODEL: "8d9e137df914d4df3e9e32c2197f56dd7667651f2e1934ec00792a12d4796ce4",
    TOKENIZER: "dd3e429468ed1a3abd8a6e2b078e075a3b95d55f4cea2cc43c7264fbffc984db",
}


def checked_bytes(path):
    expected = SHA256[path]
    data = path.read_bytes()
    if path.suffix in (".json", ".jsonl"):
        data = data.replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Frozen input SHA-256 mismatch: {path}")
    return data


def records(name):
    return [json.loads(line) for line in checked_bytes(REPORT / name).splitlines()]


def exact_predictions(folds, rows):
    # Use the saved dictionary for the item's held-out fold, not the full bank.
    by_id = {key: fold["alias"] for fold in folds for key in fold["ids"]}
    return [by_id[row["id"]].get(row["phrase"]) for row in rows]


def grams(text):
    return Counter(text[i:i+n] for n in (2, 3, 4) for i in range(len(text) - n + 1))


def character_scores(refs, queries):
    df = Counter(k for text, _ in refs for k in grams(text))

    def sparse(text):
        weights = {k: tf * (1 + math.log((len(refs) + 1) / (df[k] + 1)))
                   for k, tf in grams(text).items() if k in df}
        norm = math.sqrt(sum(v*v for v in weights.values())) or 1
        return {k: v / norm for k, v in weights.items()}

    matrix = [sparse(text) for text, _ in refs]
    for text in queries:
        query = sparse(text)
        yield [sum(x * doc.get(k, 0) for k, x in query.items()) for doc in matrix]


def embedding_scores(refs, queries, np, ort, tokenizers):
    tokenizer = tokenizers.Tokenizer.from_str(checked_bytes(TOKENIZER).decode("utf-8"))
    tokenizer.enable_truncation(max_length=96)
    tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    session = ort.InferenceSession(checked_bytes(MODEL), sess_options=options,
                                   providers=["CPUExecutionProvider"])
    texts = list(dict.fromkeys([s for s, _ in refs] + queries))
    vectors = {}
    for start in range(0, len(texts), 40):
        batch = texts[start:start+40]
        encoded = tokenizer.encode_batch(batch)
        values, = session.run(["embedding"], {
            "input_ids": np.array([x.ids for x in encoded], dtype=np.int64),
            "attention_mask": np.array([x.attention_mask for x in encoded], dtype=np.int64),
        })
        values = values / np.maximum(1e-12, np.linalg.norm(values, axis=1, keepdims=True))
        vectors.update(zip(batch, values))
    matrix = np.stack([vectors[text] for text, _ in refs])
    return (matrix @ vectors[text] for text in queries), session.get_providers()


def rank(refs, scores, *, positive):
    best = {}
    for (_, control), score in zip(refs, scores, strict=True):
        if not math.isfinite(score):
            raise ValueError("Non-finite similarity")
        if positive and score <= 0:
            continue
        best[control] = max(float(score), best.get(control, -math.inf))
    return sorted(best, key=lambda key: (-best[key], key))[:3]


def retrieval_metrics(refs, rows, scores, *, positive):
    ranks = [rank(refs, values, positive=positive) for values in scores]
    return {f"top{k}": sum(row["gold"] in controls[:k]
                           for row, controls in zip(rows, ranks, strict=True))
            for k in (1, 3)}


def diagnose():
    refs = records("reference_phrases.jsonl")
    rows = records("action_probe.jsonl")
    queries = [row["phrase"] for row in rows]
    exact = exact_predictions(records("folds.jsonl"), rows)
    result = {
        "scope": "frozen annotated action spans only, not end-to-end",
        "refs": len(refs), "samples": len(rows),
        "R1": {"method": "reconstructed fold dictionary lookup",
               "hits": sum(pred == row["gold"] for pred, row in zip(exact, rows, strict=True)),
               "agreements_with_record": sum(pred == row["R1"] for pred, row in zip(exact, rows, strict=True))},
        "C1": retrieval_metrics(refs, rows, character_scores(refs, queries), positive=True),
    }
    try:
        import numpy as np
        import onnxruntime as ort
        import tokenizers
    except (ImportError, OSError) as exc:
        result["C2"] = {"status": "skipped", "reason": str(exc)}
    else:
        scores, providers = embedding_scores(refs, queries, np, ort, tokenizers)
        result["C2"] = {"status": "ran", "providers": providers,
                        "versions": {"numpy": np.__version__, "onnxruntime": ort.__version__,
                                     "tokenizers": tokenizers.__version__},
                        **retrieval_metrics(refs, rows, scores, positive=False)}
    return result


# Trusted immutable revisions: export only runtime files (never the corpus).
BASELINES = {"R0": "745fe7f5967a2223a003abf6c1035ae6b810e78d",
             "Gemini-P0": "b56a555dbe1cda1afffd5985dced4edb6d48bfe7"}


def frozen_runtime(revision, destination):
    repo = ARTIFACTS.parent
    paths = ("server", "difference_engine/pack_src", "web/public/prefabs")
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args])
    entries = git("ls-tree", "-r", "-z", revision, "--", *paths).split(b"\0")
    for entry in filter(None, entries):
        meta, raw = entry.split(b"\t", 1)
        mode, kind, sha = meta.split()
        path = Path(raw.decode("utf-8"))
        if kind != b"blob" or mode not in (b"100644", b"100755") or path.is_absolute() or ".." in path.parts:
            raise ValueError(f"Not a regular runtime file: {path}")
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git("cat-file", "blob", sha.decode("ascii")))
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="append", default=[], type=Path,
                        help="Trusted local checkout for report-only rule replay (repeatable)")
    parser.add_argument("--deps", type=Path, help="External Python packages for optional C2")
    parser.add_argument("--candidates-only", action="store_true", help="Skip all rule replays")
    args = parser.parse_args()
    if args.candidates_only and args.baseline:
        parser.error("--baseline requires rule replay")
    rule_status = 0
    if not args.candidates_only:
        command = [sys.executable, "-B", "-I", "-S", str(Path(__file__).with_name("replay_rules.py"))]
        if not args.baseline:
            with tempfile.TemporaryDirectory(prefix="cde-frozen-rules-") as tmp:
                for label, revision in BASELINES.items():
                    root = frozen_runtime(revision, Path(tmp) / revision)
                    print(label, revision, flush=True)
                    subprocess.run([*command, "--baseline", str(root)], check=True)
        for root in args.baseline:
            subprocess.run([*command, "--baseline", str(root.resolve())], check=True)
        rule_status = subprocess.run(command).returncode
    if args.deps:
        sys.path.insert(0, str(args.deps.resolve()))
    print(json.dumps(diagnose(), indent=2))
    return rule_status


if __name__ == "__main__":
    sys.exit(main())
