"""Scenes -> normalised tiles, and leak-free spatial block cross-validation (section 5.4).

A scene is one mapping flight: the G tensor the backend wrote (flights/<id>/goniometry.npz), any
hover-clip V tensors over it (flights/<id>/hover/*-vibrometry.npz), a label raster on the G grid
and the flight's sun / atmosphere numbers. A manifest (JSON list) describes them:

    {"id": "S-21", "g": "S-21/goniometry.npz", "v": ["S-21/hover/ab12-vibrometry.npz"],
     "labels": "S-21/labels.npy",                 # uint8 on the G grid, 255 = unlabelled
     "ortho": "S-21/ortho_on_g.npy",              # optional (H,W,3) 0..1, for the M0 baseline
     "sunElevationDeg": 38.5, "kd": 0.22,         # diffuse fraction, from the atmosphere log
     "windMs": 2.4}

Paths are relative to the manifest. V is resampled onto the G grid (nearest cell); cells no clip
covers have no V, and the tile carries a mask so the network runs them in Pass-1 mode.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .losses import IGNORE

R_EARTH = 6378137.0


@dataclass
class Scene:
    id: str
    g: np.ndarray                    # (H,W,13) float32, NaN where unseen
    labels: np.ndarray               # (H,W) uint8
    res: float                       # metres per cell
    origin_en: tuple[float, float]   # global east/north metres of cell (0,0) centre (equirectangular)
    v: np.ndarray | None = None      # (H,W,6) NaN where no clip
    ortho: np.ndarray | None = None  # (H,W,3)
    sun: np.ndarray = field(default_factory=lambda: np.zeros(3, np.float32))
    atm: np.ndarray = field(default_factory=lambda: np.zeros(3, np.float32))


def _global_en(lat: float, lon: float, e: float, n: float) -> tuple[float, float]:
    """Field-local ENU offset -> rough global metres; only distances between nearby tiles matter."""
    return (math.radians(lon) * R_EARTH * math.cos(math.radians(lat)) + e, math.radians(lat) * R_EARTH + n)


def v_on_grid(vpath: Path, ref_lla, x0: float, y0: float, res: float, shape: tuple[int, int]) -> np.ndarray:
    """A clip's V resampled onto a G grid (nearest), NaN outside the clip."""
    d = np.load(vpath)
    vx0, vy0, vres = (float(a) for a in d["grid"])
    vlat, vlon = float(d["reference_lla"][0]), float(d["reference_lla"][1])
    t = d["tensor"]
    # offset of the clip's reference from G's, in G's ENU metres
    de = math.radians(vlon - ref_lla[1]) * R_EARTH * math.cos(math.radians(ref_lla[0]))
    dn = math.radians(vlat - ref_lla[0]) * R_EARTH
    h, w = shape
    e = x0 + np.arange(w) * res - de
    n = y0 - np.arange(h) * res - dn
    ci = np.round((e - vx0) / vres).astype(int)
    ri = np.round((vy0 - n) / vres).astype(int)
    out = np.full((h, w, t.shape[-1]), np.nan, np.float32)
    rok = (ri >= 0) & (ri < t.shape[0]); cok = (ci >= 0) & (ci < t.shape[1])
    out[np.ix_(rok, cok)] = t[np.ix_(ri[rok], ci[cok])]
    return out


def load_manifest(path: Path) -> list[Scene]:
    root = path.parent
    scenes = []
    for item in json.loads(path.read_text()):
        d = np.load(root / item["g"])
        x0, y0, res = (float(a) for a in d["grid"])
        lla = tuple(float(a) for a in d["reference_lla"])
        g = d["tensor"].astype(np.float32)
        labels = np.load(root / item["labels"]).astype(np.uint8)
        if labels.shape != g.shape[:2]:
            raise ValueError(f"{item['id']}: labels {labels.shape} do not match G {g.shape[:2]}")
        v = None
        for vp in item.get("v", []):
            vi = v_on_grid(root / vp, lla, x0, y0, res, g.shape[:2])
            v = vi if v is None else np.where(np.isfinite(vi), vi, v)
        el = math.radians(float(item.get("sunElevationDeg", 45.0)))
        kd = float(item.get("kd", 0.3))
        motion = float(np.nanmedian(v[..., 3])) if v is not None and np.isfinite(v[..., 3]).any() else 0.0
        ang_var = float(np.nanmedian(g[..., 11])) if np.isfinite(g[..., 11]).any() else 0.0
        scenes.append(Scene(
            id=item["id"], g=g, labels=labels, res=res, origin_en=_global_en(lla[0], lla[1], x0, y0), v=v,
            ortho=np.load(root / item["ortho"]).astype(np.float32) if item.get("ortho") else None,
            sun=np.array([math.sin(el), math.cos(el), kd], np.float32),
            atm=np.array([ang_var * 100, motion, math.degrees(el) / 90], np.float32),
        ))
    return scenes


# ----------------------------------------------------------------------------- tiles

@dataclass(frozen=True)
class Tile:
    scene: int
    r: int
    c: int
    size: int

    def box(self, s: Scene) -> tuple[float, float, float, float]:
        """(e_min, n_min, e_max, n_max) in global metres."""
        e0 = s.origin_en[0] + self.c * s.res
        n0 = s.origin_en[1] - self.r * s.res
        span = self.size * s.res
        return e0, n0 - span, e0 + span, n0


def make_tiles(scenes: list[Scene], size: int, stride: int | None = None, min_labelled: float = 0.05) -> list[Tile]:
    stride = stride or size
    out = []
    for i, s in enumerate(scenes):
        h, w = s.labels.shape
        for r in range(0, max(1, h - size + 1), stride):
            for c in range(0, max(1, w - size + 1), stride):
                if (s.labels[r:r + size, c:c + size] != IGNORE).mean() >= min_labelled:
                    out.append(Tile(i, r, c, size))
    return out


def _gap(a, b) -> float:
    dx = max(0.0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0.0, max(a[1], b[1]) - min(a[3], b[3]))
    return math.hypot(dx, dy)


def block_split(scenes: list[Scene], tiles: list[Tile], folds: int, test_fold: int, block_m: float = 40.0,
                buffer_m: float = 20.0, seed: int = 0) -> tuple[list[Tile], list[Tile], list[Tile]]:
    """Tiles are grouped into block_m squares (global metres); blocks are shuffled into `folds`.
    Fold `test_fold` is test, the next one validation, the rest train. Any train/val tile closer
    than buffer_m to a test tile (and any train tile that close to a val tile) is dropped."""
    rng = np.random.default_rng(seed)
    key = lambda t: tuple(int(math.floor(v / block_m)) for v in t.box(scenes[t.scene])[:2])
    blocks = sorted({key(t) for t in tiles})
    order = rng.permutation(len(blocks))
    fold_of = {blocks[j]: int(i % folds) for i, j in enumerate(order)}
    val_fold = (test_fold + 1) % folds
    test = [t for t in tiles if fold_of[key(t)] == test_fold]
    val = [t for t in tiles if fold_of[key(t)] == val_fold]
    rest = [t for t in tiles if fold_of[key(t)] not in (test_fold, val_fold)]
    tb = [t.box(scenes[t.scene]) for t in test]
    vb = [t.box(scenes[t.scene]) for t in val]
    far = lambda t, boxes: all(_gap(t.box(scenes[t.scene]), b) >= buffer_m for b in boxes)
    val = [t for t in val if far(t, tb)]
    vb = [t.box(scenes[t.scene]) for t in val]
    train = [t for t in rest if far(t, tb) and far(t, vb)]
    return train, val, test


# ----------------------------------------------------------------------------- normalisation and batches

@dataclass
class Norm:
    g_mean: np.ndarray
    g_std: np.ndarray
    v_mean: np.ndarray
    v_std: np.ndarray

    @staticmethod
    def fit(scenes: list[Scene], tiles: list[Tile]) -> "Norm":
        gs, vs = [], []
        for t in tiles:
            s = scenes[t.scene]
            gs.append(s.g[t.r:t.r + t.size, t.c:t.c + t.size].reshape(-1, s.g.shape[-1])[::7])
            if s.v is not None:
                vs.append(s.v[t.r:t.r + t.size, t.c:t.c + t.size].reshape(-1, 6)[::7])
        g = np.concatenate(gs) if gs else np.zeros((1, 13))
        v = np.concatenate(vs) if vs else np.full((1, 6), np.nan)
        std = lambda a: np.where(np.nanstd(a, 0) > 1e-6, np.nanstd(a, 0), 1.0)
        mean = lambda a: np.nan_to_num(np.nanmean(a, 0)) if np.isfinite(a).any() else np.zeros(a.shape[1])
        return Norm(mean(g).astype(np.float32), std(g).astype(np.float32), mean(v).astype(np.float32),
                    np.nan_to_num(std(v), nan=1.0).astype(np.float32))

    def to_json(self) -> dict:
        return {k: getattr(self, k).tolist() for k in ("g_mean", "g_std", "v_mean", "v_std")}

    @staticmethod
    def from_json(d: dict) -> "Norm":
        return Norm(*(np.array(d[k], np.float32) for k in ("g_mean", "g_std", "v_mean", "v_std")))


def sample(s: Scene, t: Tile, norm: Norm, ortho_for_rgb: bool = False, flip: int = 0) -> dict[str, np.ndarray]:
    """One tile as channel-first arrays. flip: 0 none, 1 horizontal, 2 vertical, 3 both (augmentation;
    only flips: G depends on the sun direction, so free rotations would change what a cell means)."""
    sl = np.s_[t.r:t.r + t.size, t.c:t.c + t.size]
    g = np.nan_to_num((s.g[sl] - norm.g_mean) / norm.g_std)
    rgb = g[..., :3]
    if ortho_for_rgb and s.ortho is not None:
        rgb = np.nan_to_num((s.ortho[sl] - norm.g_mean[:3]) / norm.g_std[:3])
    if s.v is not None:
        vraw = s.v[sl]
        has = np.isfinite(vraw).all(-1)
        v = np.where(has[..., None], np.nan_to_num((vraw - norm.v_mean) / norm.v_std), 0.0)
        v_present = float(has.mean() > 0.5)
    else:
        v = np.zeros(g.shape[:2] + (6,), np.float32)
        v_present = 0.0
    y = s.labels[sl].astype(np.int64)
    pad = lambda a, fill: np.pad(a, [(0, t.size - a.shape[0]), (0, t.size - a.shape[1])] + [(0, 0)] * (a.ndim - 2), constant_values=fill)
    rgb, g, v, y = pad(rgb, 0), pad(g, 0), pad(v, 0), pad(y, IGNORE)
    if flip & 1:
        rgb, g, v, y = rgb[:, ::-1], g[:, ::-1], v[:, ::-1], y[:, ::-1]
    if flip & 2:
        rgb, g, v, y = rgb[::-1], g[::-1], v[::-1], y[::-1]
    chw = lambda a: np.ascontiguousarray(a.transpose(2, 0, 1), dtype=np.float32)
    return {"rgb": chw(rgb), "g": chw(g[..., 3:]), "v": chw(v), "y": np.ascontiguousarray(y),
            "sun": s.sun, "atm": s.atm, "v_mask": np.float32(v_present)}


def batches(scenes, tiles, norm, batch_size, rng=None, augment=False, ortho_for_rgb=False):
    order = rng.permutation(len(tiles)) if rng is not None else np.arange(len(tiles))
    for i in range(0, len(order), batch_size):
        items = [sample(scenes[tiles[j].scene], tiles[j], norm, ortho_for_rgb,
                        int(rng.integers(4)) if augment and rng is not None else 0) for j in order[i:i + batch_size]]
        yield {k: np.stack([it[k] for it in items]) for k in items[0]}
