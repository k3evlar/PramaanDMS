"""Narrative hash model (Phase 12, LEGAL_HASH_SPEC.md section 7).

Encoder (MuRIL base by default) -> mean pooling over real tokens -> centring and scaling (the
mean and spread of pooled vectors on training text, fixed before training: mean-pooled BERT
vectors all point roughly the same way, so without it every code starts out the same) -> linear
projection to 256 dimensions -> tanh during training, sign at inference: a 256-bit code per chunk.

Loss: triplet loss on the code distance d(x, y) = (1 - cos(x, y)) / 2, which equals the
normalized Hamming distance when every value is +1 or -1, plus a quantization loss
mean((|h| - 1)^2) that pushes tanh outputs towards +1 and -1 so the sign loses little.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import torch
from torch import nn

BITS = 256
MAX_LEN = 128


@dataclass
class Config:
    encoder: str = "muril"  # key in ENCODERS
    bits: int = BITS
    max_len: int = MAX_LEN
    frozen_layers: int = 6  # bottom encoder layers (and the embeddings) kept fixed
    margin: float = 0.15
    quant_weight: float = 0.1
    lr_encoder: float = 2e-5
    lr_head: float = 1e-3
    weight_decay: float = 0.01
    batch: int = 16
    steps: int = 1200
    warmup: int = 100
    eval_every: int = 200
    real_edit_share: float = 0.5
    seed: int = 20261112
    threads: int = 8

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class HashModel(nn.Module):
    def __init__(self, encoder: nn.Module, hidden: int, bits: int = BITS) -> None:
        super().__init__()
        self.encoder = encoder
        self.proj = nn.Linear(hidden, bits)
        self.register_buffer("center", torch.zeros(hidden))
        self.register_buffer("scale", torch.ones(()))

    def pooled(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        h = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        m = attention_mask.unsqueeze(-1).to(h.dtype)
        return (h * m).sum(1) / m.sum(1).clamp(min=1.0)

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        """tanh codes in (-1, 1), shape (batch, bits)."""
        x = (self.pooled(input_ids, attention_mask) - self.center) / self.scale
        return torch.tanh(self.proj(x))


def code_distance(a: torch.Tensor, b: torch.Tensor) -> torch.Tensor:
    """(1 - cosine) / 2 per row: the normalized Hamming distance for +1/-1 codes."""
    return (1.0 - nn.functional.cosine_similarity(a, b, dim=-1)) / 2.0


def losses(a: torch.Tensor, p: torch.Tensor, n: torch.Tensor, margin: float, quant_weight: float) -> dict[str, torch.Tensor]:
    d_ap, d_an = code_distance(a, p), code_distance(a, n)
    triplet = torch.relu(d_ap - d_an + margin).mean()
    quant = torch.cat([a, p, n]).abs().sub(1.0).pow(2).mean()
    return {"loss": triplet + quant_weight * quant, "triplet": triplet, "quant": quant,
            "d_ap": d_ap.mean(), "d_an": d_an.mean(), "satisfied": (d_an - d_ap >= margin).float().mean()}


def freeze_lower(encoder: nn.Module, n_layers: int) -> None:
    """Freeze the embeddings and the bottom `n_layers` transformer layers (BERT layout)."""
    for p in encoder.embeddings.parameters():
        p.requires_grad = False
    for layer in encoder.encoder.layer[:n_layers]:
        for p in layer.parameters():
            p.requires_grad = False
