"""Multi-task BGE-small-zh-v1.5 director parameter & embedding model.

Predicts from a single Chinese beat sentence:
  - embedding:         L2-normalized 512-dim sentence vector (for .diffpack embeddings.f16 retrieval)
  - tension:           scalar in [0.0, 1.0]
  - tempo:             scalar in [0.0, 1.0]
  - shot_scale_logits: 4 classes ["EXTREME_CLOSE_UP", "CLOSE_UP", "MEDIUM", "WIDE"]
  - mood_logits:       3 classes ["COOL", "NEUTRAL", "WARM"]
"""
from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F
from transformers import AutoConfig, AutoModel

BASE_MODEL_NAME = "BAAI/bge-small-zh-v1.5"

SHOT_SCALE_LABELS = ["EXTREME_CLOSE_UP", "CLOSE_UP", "MEDIUM", "WIDE"]
SHOT_TO_ID = {lbl: idx for idx, lbl in enumerate(SHOT_SCALE_LABELS)}

MOOD_LABELS = ["COOL", "NEUTRAL", "WARM"]
MOOD_TO_ID = {lbl: idx for idx, lbl in enumerate(MOOD_LABELS)}


class DirectorHead(nn.Module):
    """Lightweight residual-free bottleneck head suitable for INT8 ONNX export."""

    def __init__(self, in_dim: int, hidden_dim: int, out_dim: int, dropout: float = 0.2):
        super().__init__()
        self.net = nn.Sequential(
            nn.LayerNorm(in_dim),
            nn.Dropout(dropout),
            nn.Linear(in_dim, hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, out_dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


class BgeDirectorModel(nn.Module):
    def __init__(
        self,
        model_name: str = BASE_MODEL_NAME,
        head_hidden_dim: int = 256,
        dropout: float = 0.25,
        from_pretrained: bool = True,
    ):
        super().__init__()
        self.model_name = model_name
        self.head_hidden_dim = head_hidden_dim
        self.dropout = dropout

        if from_pretrained:
            self.encoder = AutoModel.from_pretrained(model_name, use_kernels=False)
        else:
            config = AutoConfig.from_pretrained(model_name)
            self.encoder = AutoModel.from_config(config)
            if hasattr(self.encoder, "set_use_kernels"):
                self.encoder.set_use_kernels(False)

        hidden_size = int(self.encoder.config.hidden_size)
        self.hidden_size = hidden_size
        feat_dim = hidden_size * 2  # CLS + attention-masked mean pooling

        self.tension_head = DirectorHead(feat_dim, head_hidden_dim, 1, dropout=dropout)
        self.tempo_head = DirectorHead(feat_dim, head_hidden_dim, 1, dropout=dropout)
        self.shot_scale_head = DirectorHead(feat_dim, head_hidden_dim, len(SHOT_SCALE_LABELS), dropout=dropout)
        self.mood_head = DirectorHead(feat_dim, head_hidden_dim, len(MOOD_LABELS), dropout=dropout)

    def _pool(self, last_hidden_state: torch.Tensor, attention_mask: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        cls_emb = last_hidden_state[:, 0, :]
        mask = attention_mask.unsqueeze(-1).to(last_hidden_state.dtype)
        summed = (last_hidden_state * mask).sum(dim=1)
        denom = mask.sum(dim=1).clamp(min=1e-6)
        mean_emb = summed / denom
        return cls_emb, mean_emb

    def forward(
        self,
        input_ids: torch.Tensor,
        attention_mask: torch.Tensor,
    ) -> dict[str, torch.Tensor]:
        outputs = self.encoder(input_ids=input_ids, attention_mask=attention_mask)
        last_hidden = outputs.last_hidden_state
        cls_emb, mean_emb = self._pool(last_hidden, attention_mask)

        embedding = F.normalize(cls_emb, p=2, dim=-1)
        feat = torch.cat([cls_emb, mean_emb], dim=-1)

        tension = torch.sigmoid(self.tension_head(feat).squeeze(-1))
        tempo = torch.sigmoid(self.tempo_head(feat).squeeze(-1))
        shot_scale_logits = self.shot_scale_head(feat)
        mood_logits = self.mood_head(feat)

        return {
            "embedding": embedding,
            "tension": tension,
            "tempo": tempo,
            "shot_scale_logits": shot_scale_logits,
            "mood_logits": mood_logits,
        }


class BgeDirectorOnnxWrapper(nn.Module):
    """Tuple-output wrapper for clean static-signature ONNX export."""

    def __init__(self, model: BgeDirectorModel):
        super().__init__()
        self.model = model

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor):
        out = self.model(input_ids=input_ids, attention_mask=attention_mask)
        return (
            out["embedding"],
            out["tension"],
            out["tempo"],
            out["shot_scale_logits"],
            out["mood_logits"],
        )
