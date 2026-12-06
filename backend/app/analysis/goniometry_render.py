"""Shows a stored goniometric tensor on a web map: one channel (or an RGB view) as a PNG covering
a lat/lon rectangle, so the dashboard can lay it over the orthomosaic with an image overlay.

The grid is ENU metres around the reconstruction's reference, axis-aligned with east/north, so
over a field it is a lat/lon rectangle to well under a centimetre. PNGs are written with zlib
(no imaging library needed); cells with no value are transparent.
"""

from __future__ import annotations

import math
import struct
import zlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.analysis.goniometry import CHANNELS

#: RGB views built from three channels each, shown as photographs rather than heat maps.
COMPOSITES = {"nadir": (0, 1, 2), "hot": (3, 4, 5), "spec": (6, 7, 8)}
#: Signed indices drawn on a diverging scale centred on zero.
DIVERGING = {"dai_g", "dai_bg"}

LABELS = {
    "nadir": "Nadir RGB (what an orthomosaic shows)",
    "hot": "Hotspot RGB (looking with the sun)",
    "spec": "Specular RGB (looking against the sun)",
    "nadir_r": "Nadir red", "nadir_g": "Nadir green", "nadir_b": "Nadir blue",
    "hot_r": "Hotspot red", "hot_g": "Hotspot green", "hot_b": "Hotspot blue",
    "spec_r": "Specular red", "spec_g": "Specular green", "spec_b": "Specular blue",
    "dai_g": "DAI green: hotspot vs glare (+ wheat-like, − mimic-like)",
    "dai_bg": "DAI blue/green: glaucous bloom",
    "var_g": "Inter-view green variance",
    "dz": "Canopy height above ground (m)",
    "views": "Unoccluded views per point",
}


@dataclass
class StoredG:
    tensor: np.ndarray
    views: np.ndarray
    x0: float
    y0: float
    res: float
    reference_lla: tuple[float, float, float]

    @property
    def shape(self) -> tuple[int, int]:
        return self.tensor.shape[:2]

    def bounds(self) -> tuple[float, float, float, float]:
        """(west, south, east, north) of the cell edges, WGS84."""
        lat0, lon0, _ = self.reference_lla
        h, w = self.shape
        r = 6378137.0
        e_w, e_e = self.x0 - self.res / 2, self.x0 + (w - 0.5) * self.res
        n_n, n_s = self.y0 + self.res / 2, self.y0 - (h - 0.5) * self.res
        k = math.degrees(1 / r)
        kc = math.degrees(1 / (r * math.cos(math.radians(lat0))))
        return lon0 + e_w * kc, lat0 + n_s * k, lon0 + e_e * kc, lat0 + n_n * k


@lru_cache(maxsize=8)
def _load(path: str, mtime: float) -> StoredG:  # mtime keys the cache to the file version
    d = np.load(path)
    x0, y0, res = (float(v) for v in d["grid"])
    lla = tuple(float(v) for v in d["reference_lla"])
    return StoredG(tensor=d["tensor"], views=d["views"], x0=x0, y0=y0, res=res, reference_lla=lla)  # type: ignore[arg-type]


def load(path: Path) -> StoredG:
    return _load(str(path), path.stat().st_mtime)


def layer_names() -> list[str]:
    return [*COMPOSITES, *CHANNELS, "views"]


def channel_stats(g: StoredG) -> dict[str, dict]:
    out = {}
    for name in layer_names():
        a = _values(g, name)
        a = a[np.isfinite(a)]
        if a.size == 0:
            out[name] = {"min": None, "max": None, "lo": None, "hi": None}
            continue
        lo, hi = _range(name, a)
        out[name] = {"min": float(a.min()), "max": float(a.max()), "lo": lo, "hi": hi}
    return out


def _values(g: StoredG, name: str) -> np.ndarray:
    if name in COMPOSITES:
        return g.tensor[..., list(COMPOSITES[name])]
    if name == "views":
        return np.where(g.views > 0, g.views, np.nan).astype(np.float32)
    if name not in CHANNELS:
        raise KeyError(name)
    return g.tensor[..., CHANNELS.index(name)]


def _range(name: str, finite: np.ndarray) -> tuple[float, float]:
    if name in DIVERGING:
        m = float(np.percentile(np.abs(finite), 98)) or 1e-6
        return -m, m
    lo, hi = (float(v) for v in np.percentile(finite, [2, 98]))
    return (lo, hi) if hi > lo else (lo, lo + 1e-6)


# Compact perceptual ramps, interpolated: viridis for magnitudes, blue-white-red for signed.
_VIRIDIS = np.array([[68, 1, 84], [59, 82, 139], [33, 145, 140], [94, 201, 98], [253, 231, 37]], float)
_DIVERGE = np.array([[33, 102, 172], [146, 197, 222], [247, 247, 247], [244, 165, 130], [178, 24, 43]], float)


def _ramp(t: np.ndarray, stops: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0, 1) * (len(stops) - 1)
    i = np.minimum(np.floor(t).astype(int), len(stops) - 2)
    f = (t - i)[..., None]
    return stops[i] * (1 - f) + stops[i + 1] * f


def render_rgba(g: StoredG, name: str, lo: float | None = None, hi: float | None = None) -> np.ndarray:
    a = _values(g, name)
    if name in COMPOSITES:
        finite = np.isfinite(a).all(axis=-1)
        vals = a[finite]
        top = float(np.percentile(vals, 99)) if vals.size else 1.0
        rgb = np.clip(a / (top or 1.0), 0, 1) ** (1 / 2.2) * 255  # linear -> display
        alpha = finite
    else:
        finite = np.isfinite(a)
        if lo is None or hi is None:
            dlo, dhi = _range(name, a[finite]) if finite.any() else (0.0, 1.0)
            lo, hi = (dlo if lo is None else lo), (dhi if hi is None else hi)
        t = (np.nan_to_num(a) - lo) / ((hi - lo) or 1e-6)
        rgb = _ramp(t, _DIVERGE if name in DIVERGING else _VIRIDIS)
        alpha = finite
    out = np.zeros(a.shape[:2] + (4,), np.uint8)
    out[..., :3] = np.nan_to_num(rgb).astype(np.uint8)
    out[..., 3] = np.where(alpha, 255, 0)
    return out


def png(rgba: np.ndarray) -> bytes:
    h, w, _ = rgba.shape
    raw = b"".join(b"\x00" + rgba[r].tobytes() for r in range(h))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
