"""Evidential loss (Sensoy et al. 2018) for per-pixel Dirichlet outputs.

    L = sum_k (y_k - p_k)^2 + p_k (1 - p_k) / (S + 1)            expected squared error
      + lambda_t * KL( Dir(alpha_tilde) || Dir(1) )               misleading evidence -> 0

alpha_tilde removes the evidence for the true class, so the KL term only punishes evidence put
on wrong classes. lambda_t ramps from 0 to 1 over `anneal_epochs` so the model learns to fit
before it learns to say "I don't know".
"""

from __future__ import annotations

import torch

IGNORE = 255


def kl_to_uniform(alpha: torch.Tensor) -> torch.Tensor:
    """KL(Dir(alpha) || Dir(1)) along dim 1."""
    k = alpha.shape[1]
    s = alpha.sum(1, keepdim=True)
    return (torch.lgamma(s).squeeze(1) - torch.lgamma(torch.tensor(float(k), device=alpha.device))
            - torch.lgamma(alpha).sum(1)
            + ((alpha - 1) * (torch.digamma(alpha) - torch.digamma(s))).sum(1))


def evidential_loss(alpha: torch.Tensor, target: torch.Tensor, epoch: int, anneal_epochs: int = 10,
                    class_weight: torch.Tensor | None = None) -> torch.Tensor:
    """alpha (B,K,H,W) > 1; target (B,H,W) long, IGNORE where unlabelled."""
    k = alpha.shape[1]
    valid = target != IGNORE
    if not valid.any():
        return alpha.sum() * 0
    y = torch.nn.functional.one_hot(target.clamp(max=k - 1), k).permute(0, 3, 1, 2).to(alpha.dtype)
    s = alpha.sum(1, keepdim=True)
    p = alpha / s
    mse = ((y - p) ** 2 + p * (1 - p) / (s + 1)).sum(1)
    lam = min(1.0, epoch / max(1, anneal_epochs))
    kl = kl_to_uniform(y + (1 - y) * alpha)
    per = mse + lam * kl
    if class_weight is not None:
        per = per * class_weight.to(per.device)[target.clamp(max=k - 1)]
    return per[valid].mean()
