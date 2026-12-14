"""Strictly zero-leakage dataset loaders for Cyber Difference Engine Stage 2.

Data layout:
  - corpus_v04/data_v04/{train,validation,test,probe,counterexamples}.jsonl
  - corpus_v04/ds_v06/kernels_split_v06d.jsonl  (1,008 unique kernels: 504 train / 252 val / 252 test)

Anti-overfitting & domain-generalization design:
  `train.jsonl` has 33,600 beats built from 504 unique train kernels wrapped in neutral scenes/frames.
  Naive full-dataset epochs expose each kernel ~67 times per epoch, causing rapid memorization of the
  504 train kernels and synthetic frame wrappers.
  Instead, `KernelBalancedTrainDataset` resamples per epoch:
    - For every one of the 504 train kernels: `framed_per_kernel` randomly drawn framed beats from
      `train.jsonl` PLUS `raw_per_kernel` bare kernel sentence(s) from `kernels_split_v06d.jsonl`
      (strictly `holdout == "train"`).
  This guarantees zero leakage from val/test/probe/counterexamples while teaching invariance to
  frame wrappers so natural unframed text (`probe.jsonl` & real user input) generalizes strongly.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import random
from typing import Any

import torch
from torch.utils.data import Dataset

from model import MOOD_TO_ID, SHOT_TO_ID

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "corpus_v04" / "data_v04"
KERNELS_PATH = REPO_ROOT / "corpus_v04" / "ds_v06" / "kernels_split_v06d.jsonl"
SCRIPTS_PATH = REPO_ROOT / "difference_engine" / "pack_src" / "scripts.json"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


@dataclass
class BeatSample:
    text: str
    tension: float
    tempo: float
    shot_scale_id: int
    mood_id: int
    event_core_id: str | None = None
    style: str | None = None
    acceptable_module_ids: list[str] | None = None
    is_raw_kernel: bool = False


def load_split_beats(split: str, data_dir: Path = DATA_DIR) -> list[BeatSample]:
    docs = load_jsonl(data_dir / f"{split}.jsonl")
    samples: list[BeatSample] = []
    for doc in docs:
        style = doc.get("style")
        for beat in doc["beats"]:
            d = beat["director"]
            prov = beat.get("provenance", {})
            samples.append(
                BeatSample(
                    text=beat["text"],
                    tension=float(d["tension"]),
                    tempo=float(d["tempo"]),
                    shot_scale_id=SHOT_TO_ID[d["shot_scale"]],
                    mood_id=MOOD_TO_ID[d["mood"]],
                    event_core_id=prov.get("event_core_id"),
                    style=style,
                    acceptable_module_ids=beat.get("acceptable_module_ids", []),
                    is_raw_kernel=False,
                )
            )
    return samples


def load_kernels_by_holdout(holdout: str, kernels_path: Path = KERNELS_PATH) -> list[BeatSample]:
    rows = load_jsonl(kernels_path)
    samples: list[BeatSample] = []
    for row in rows:
        if row.get("holdout") != holdout:
            continue
        d = row["director"]
        samples.append(
            BeatSample(
                text=row["text"],
                tension=float(d["tension"]),
                tempo=float(d["tempo"]),
                shot_scale_id=SHOT_TO_ID[d["shot_scale"]],
                mood_id=MOOD_TO_ID[d["mood"]],
                event_core_id=row["event_core_id"],
                style=None,
                acceptable_module_ids=row.get("acceptable_module_ids", [row["module_id"]]),
                is_raw_kernel=True,
            )
        )
    return samples


def verify_zero_leakage(
    train_beats: list[BeatSample],
    train_kernels: list[BeatSample],
    val_beats: list[BeatSample],
    test_beats: list[BeatSample],
) -> None:
    tr_ids = {s.event_core_id for s in train_beats if s.event_core_id}
    tr_k_ids = {s.event_core_id for s in train_kernels if s.event_core_id}
    va_ids = {s.event_core_id for s in val_beats if s.event_core_id}
    te_ids = {s.event_core_id for s in test_beats if s.event_core_id}

    assert tr_k_ids == tr_ids, f"train kernel mismatch: {len(tr_k_ids)} vs {len(tr_ids)}"
    assert len(tr_ids & va_ids) == 0, "LEAKAGE: train & val event_core_id overlap!"
    assert len(tr_ids & te_ids) == 0, "LEAKAGE: train & test event_core_id overlap!"
    assert len(va_ids & te_ids) == 0, "LEAKAGE: val & test event_core_id overlap!"


class KernelBalancedTrainDataset(Dataset):
    """Per-epoch balanced sampler over the 504 train kernels (framed + raw views)."""

    def __init__(
        self,
        framed_beats: list[BeatSample],
        raw_kernels: list[BeatSample],
        framed_per_kernel: int = 4,
        raw_per_kernel: int = 2,
        seed: int = 42,
    ):
        self.by_core: dict[str, list[BeatSample]] = defaultdict(list)
        for s in framed_beats:
            assert s.event_core_id is not None
            self.by_core[s.event_core_id].append(s)

        self.raw_by_core: dict[str, BeatSample] = {}
        for k in raw_kernels:
            assert k.event_core_id is not None
            self.raw_by_core[k.event_core_id] = k

        self.core_ids = sorted(self.raw_by_core.keys())
        self.framed_per_kernel = framed_per_kernel
        self.raw_per_kernel = raw_per_kernel
        self.seed = seed
        self.epoch_samples: list[BeatSample] = []
        self.set_epoch(0)

    def set_epoch(self, epoch: int) -> None:
        rng = random.Random(self.seed + epoch * 1009)
        items: list[BeatSample] = []
        for cid in self.core_ids:
            pool = self.by_core[cid]
            if self.framed_per_kernel > 0 and pool:
                if len(pool) >= self.framed_per_kernel:
                    items.extend(rng.sample(pool, self.framed_per_kernel))
                else:
                    items.extend(rng.choices(pool, k=self.framed_per_kernel))
            raw_sample = self.raw_by_core[cid]
            for _ in range(self.raw_per_kernel):
                items.append(raw_sample)
        rng.shuffle(items)
        self.epoch_samples = items

    def __len__(self) -> int:
        return len(self.epoch_samples)

    def __getitem__(self, idx: int) -> BeatSample:
        return self.epoch_samples[idx]


class SimpleBeatDataset(Dataset):
    def __init__(self, samples: list[BeatSample]):
        self.samples = samples

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> BeatSample:
        return self.samples[idx]


def make_collate_fn(tokenizer, max_length: int = 96):
    def collate(batch: list[BeatSample]) -> dict[str, torch.Tensor]:
        texts = [s.text for s in batch]
        enc = tokenizer(
            texts,
            padding=True,
            truncation=True,
            max_length=max_length,
            return_tensors="pt",
        )
        return {
            "input_ids": enc["input_ids"],
            "attention_mask": enc["attention_mask"],
            "tension": torch.tensor([s.tension for s in batch], dtype=torch.float32),
            "tempo": torch.tensor([s.tempo for s in batch], dtype=torch.float32),
            "shot_scale": torch.tensor([s.shot_scale_id for s in batch], dtype=torch.long),
            "mood": torch.tensor([s.mood_id for s in batch], dtype=torch.long),
        }

    return collate
