"""Evaluation for the ablation table: per-class F1, calibration (ECE) and the coverage-risk
curve of abstention on vacuity u, plus the paper's 1 m spray-cell abstention rule."""

from __future__ import annotations

import numpy as np

from .losses import IGNORE


def confusion(pred: np.ndarray, target: np.ndarray, k: int) -> np.ndarray:
    m = target != IGNORE
    return np.bincount(target[m] * k + pred[m], minlength=k * k).reshape(k, k)


def f1_per_class(cm: np.ndarray) -> np.ndarray:
    tp = np.diag(cm).astype(float)
    prec = tp / np.maximum(cm.sum(0), 1)
    rec = tp / np.maximum(cm.sum(1), 1)
    return np.where(prec + rec > 0, 2 * prec * rec / np.maximum(prec + rec, 1e-12), 0.0)


def ece(conf: np.ndarray, correct: np.ndarray, bins: int = 15) -> float:
    """Expected calibration error of max-probability confidence."""
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(conf, edges) - 1, 0, bins - 1)
    out = 0.0
    for b in range(bins):
        sel = idx == b
        if sel.any():
            out += sel.mean() * abs(conf[sel].mean() - correct[sel].mean())
    return float(out)


def coverage_risk(vacuity: np.ndarray, correct: np.ndarray, steps: int = 20) -> list[tuple[float, float, float]]:
    """(threshold, coverage, error rate on kept pixels), keeping pixels with u <= threshold."""
    out = []
    for t in np.quantile(vacuity, np.linspace(0.05, 1.0, steps)):
        keep = vacuity <= t
        out.append((float(t), float(keep.mean()), float(1 - correct[keep].mean()) if keep.any() else 0.0))
    return out


def aurc(curve: list[tuple[float, float, float]]) -> float:
    c = np.array([x[1] for x in curve]); r = np.array([x[2] for x in curve])
    o = np.argsort(c)
    return float(np.trapezoid(r[o], c[o])) if len(c) > 1 else float(r.mean())


def abstain_cells(prob: np.ndarray, vacuity: np.ndarray, px_per_cell: int, tau: float,
                  weed_classes=(2, 3), cover_min: float = 0.06) -> np.ndarray:
    """Section 4.3: a spray cell abstains when predicted weed cover > 6 % and mean u > tau.
    prob (K,H,W), vacuity (H,W) -> bool (H//n, W//n)."""
    k, h, w = prob.shape
    n = px_per_cell
    hh, ww = h // n, w // n
    cover = (prob.argmax(0)[: hh * n, : ww * n][..., None] == np.array(weed_classes)).any(-1)
    cover = cover.reshape(hh, n, ww, n).mean((1, 3))
    u = vacuity[: hh * n, : ww * n].reshape(hh, n, ww, n).mean((1, 3))
    return (cover > cover_min) & (u > tau)


def summarise(preds: list[np.ndarray], probs: list[np.ndarray], vacs: list[np.ndarray], targets: list[np.ndarray],
              classes: tuple[str, ...]) -> dict:
    k = len(classes)
    cm = sum(confusion(p.ravel(), t.ravel(), k) for p, t in zip(preds, targets))
    f1 = f1_per_class(cm)
    m = np.concatenate([(t != IGNORE).ravel() for t in targets])
    conf = np.concatenate([p.max(0).ravel() for p in probs])[m]
    vac = np.concatenate([v.ravel() for v in vacs])[m]
    correct = (np.concatenate([p.ravel() for p in preds]) == np.concatenate([t.ravel() for t in targets]))[m].astype(float)
    curve = coverage_risk(vac, correct) if vac.size else []
    return {
        "f1": {c: round(float(x), 4) for c, x in zip(classes, f1)},
        "macroF1": round(float(f1.mean()), 4),
        "accuracy": round(float(correct.mean()) if correct.size else 0.0, 4),
        "ece": round(ece(conf, correct), 4) if conf.size else None,
        "aurc": round(aurc(curve), 4) if curve else None,
        "coverageRisk": [[round(a, 4) for a in x] for x in curve],
        "confusion": cm.tolist(),
    }
