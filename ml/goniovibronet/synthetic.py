"""Synthetic scenes for tests and for a dry run of the training harness before field data exists.

Wheat, P. minor patches, broadleaf patches and soil are drawn on a G grid. The nadir RGB of
grass weed and wheat is made deliberately the same (the mimicry problem), so only G (DAI_G,
DAI_BG) and V (coherence, compliance, f_c) can tell them apart. Broadleaf differs in colour.
Nothing here says anything about real fields: it checks that the code can learn what it is fed.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np


def scene_arrays(h: int = 192, w: int = 192, seed: int = 0, res: float = 0.05):
    rng = np.random.default_rng(seed)
    lab = np.ones((h, w), np.uint8)  # wheat
    yy, xx = np.mgrid[0:h, 0:w]
    for _ in range(4):  # soil gaps
        cy, cx, r = rng.integers(0, h), rng.integers(0, w), rng.integers(6, 14)
        lab[(yy - cy) ** 2 + (xx - cx) ** 2 < r * r] = 0
    for cls, n in ((2, 5), (3, 3)):
        for _ in range(n):
            cy, cx, r = rng.integers(0, h), rng.integers(0, w), rng.integers(8, 18)
            lab[(yy - cy) ** 2 + (xx - cx) ** 2 < r * r] = cls
    noise = lambda s: rng.normal(0, s, (h, w)).astype(np.float32)
    nadir = {0: (0.20, 0.16, 0.12), 1: (0.06, 0.14, 0.05), 2: (0.06, 0.14, 0.05), 3: (0.09, 0.18, 0.06)}
    dai = {0: 0.0, 1: 0.15, 2: -0.10, 3: 0.02}
    daibg = {0: 0.0, 1: 0.08, 2: -0.02, 3: 0.0}
    g = np.zeros((h, w, 13), np.float32)
    for k in range(4):
        m = lab == k
        for c in range(3):
            g[..., c][m] = nadir[k][c]
        g[..., 9][m] = dai[k]
        g[..., 10][m] = daibg[k]
    for c in range(3):
        g[..., c] += noise(0.012)
        g[..., 3 + c] = g[..., c] * (1 + g[..., 9]) + noise(0.01)
        g[..., 6 + c] = g[..., c] * (1 - g[..., 9]) + noise(0.01)
    g[..., 9] += noise(0.05)
    g[..., 10] += noise(0.04)
    g[..., 11] = np.abs(noise(0.003))
    g[..., 12] = np.where(lab == 0, 0.0, 0.12) + noise(0.02)
    v = np.zeros((h, w, 6), np.float32)
    v[..., 0] = np.where(lab == 2, 1.6, 2.9) + noise(0.3)
    v[..., 1] = np.where(lab == 2, 1.9, 3.0) + noise(0.3)
    v[..., 2] = np.where(lab == 2, 0.75, 0.45) + noise(0.08)
    v[..., 3] = np.where(lab == 2, 1.8, 1.0) + noise(0.2)
    v[..., 4] = np.where(lab == 2, 0.3, 0.8) + noise(0.1)
    v[..., 5] = np.clip(0.6 + noise(0.1), 0, 1)
    v[lab == 0] = np.nan
    return g, v, lab, res


def write_scenes(root: Path, n: int = 4, size: int = 192, with_v: bool = True, spacing_m: float = 60.0) -> Path:
    """Writes n scenes in the backend's file formats plus a manifest; returns the manifest path."""
    root.mkdir(parents=True, exist_ok=True)
    items = []
    for i in range(n):
        g, v, lab, res = scene_arrays(size, size, seed=i, res=0.05)
        lat, lon = 31.89, 73.27 + i * spacing_m / 94_000  # scenes spaced spacing_m apart, east-west
        x0, y0 = -size * res / 2 + res / 2, size * res / 2 - res / 2
        d = root / f"S-{i}"
        d.mkdir(exist_ok=True)
        np.savez_compressed(d / "goniometry.npz", tensor=g, views=np.full(lab.shape, 8, np.int32),
                            grid=np.array([x0, y0, res]), reference_lla=np.array([lat, lon, 200.0]))
        np.save(d / "labels.npy", lab)
        item = {"id": f"S-{i}", "g": f"S-{i}/goniometry.npz", "labels": f"S-{i}/labels.npy",
                "sunElevationDeg": 30 + 5 * i, "kd": 0.2}
        if with_v:
            (d / "hover").mkdir(exist_ok=True)
            np.savez_compressed(d / "hover" / "c-vibrometry.npz", tensor=v, grid=np.array([x0, y0, res]),
                                reference_lla=np.array([lat, lon, 0.0]), views=np.isfinite(v[..., 0]).astype(np.int32))
            item["v"] = [f"S-{i}/hover/c-vibrometry.npz"]
        items.append(item)
    m = root / "manifest.json"
    m.write_text(json.dumps(items, indent=1))
    return m
