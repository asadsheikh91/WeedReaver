"""Hover clips -> vibrometric tensor V (Beyond Flat Orthomosaic, Module 3, Algorithm 1 stage 2).

    video  ->  first T seconds, downscaled  ->  stabilised (bare-soil RANSAC + ECC)
           ->  dense flow pooled into ~cell_m cells  ->  V(x, y)  ->  north-up ENU grid  ->  .npz

Where the clip lies on the ground comes from the hover position (lat, lon), the altitude above
ground, the heading (where the top of the frame points) and the camera's horizontal field of view.
The camera is assumed to point straight down, as the hover protocol requires.

Clips are queued in the hover_clips table and picked up by the same worker as flights.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.analysis import vibrometry as vb
from app.core.config import get_settings

log = logging.getLogger("weedreaver.pipeline.hover")


class HoverError(Exception):
    """A clip that cannot be turned into V, with a reason the operator can act on."""


def storage_key(survey_id: str, clip_id: str) -> str:
    return f"flights/{survey_id}/hover/{clip_id}-vibrometry.npz"


@dataclass
class Placement:
    lat: float
    lon: float
    altitude_m: float
    heading_deg: float
    hfov_deg: float

    def ground_width_m(self) -> float:
        return 2 * self.altitude_m * math.tan(math.radians(self.hfov_deg) / 2)


def read_clip(path: Path, max_seconds: float, max_width: int) -> tuple[list[np.ndarray], float]:
    """The first `max_seconds` of a video as RGB frames no wider than `max_width`."""
    import cv2

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise HoverError("the video could not be opened (an MP4 or MOV straight from the drone is expected)")
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    if not 10 <= fps <= 480:
        cap.release()
        raise HoverError(f"the video reports {fps:g} frames per second; record at 30-60 fps")
    frames: list[np.ndarray] = []
    limit = int(round(max_seconds * fps))
    while len(frames) < limit:
        ok, f = cap.read()
        if not ok:
            break
        h, w = f.shape[:2]
        if w > max_width:
            f = cv2.resize(f, (max_width, int(round(h * max_width / w))), interpolation=cv2.INTER_AREA)
        frames.append(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
    cap.release()
    if len(frames) / fps < 2.0:
        raise HoverError(f"the clip is {len(frames) / fps:.1f} s long; hover for 4-5 s")
    return frames, float(fps)


def bare_soil_mask(rgb: np.ndarray, threshold: float = 0.05) -> np.ndarray | None:
    """Excess green ExG = 2g - r - b on chromatic coordinates: soil and clods are below 0.05.
    None when too little soil shows for a homography (closed canopy): stabilise on everything."""
    x = rgb.astype(np.float32)
    s = x.sum(axis=-1) + 1e-6
    r, g, b = x[..., 0] / s, x[..., 1] / s, x[..., 2] / s
    mask = (2 * g - r - b) < threshold
    return mask if mask.mean() > 0.03 else None


def to_north_up(V: np.ndarray, cell_m: float, heading_deg: float) -> tuple[np.ndarray, float, float]:
    """Resamples V (rows down the frame, columns right) onto a north-up grid of the same cell
    size centred on the hover point. Returns the grid and (x0, y0), the ENU metres of the centre
    of its north-west cell."""
    h, w, c = V.shape
    hr = math.radians(heading_deg)
    fwd = np.array([math.sin(hr), math.cos(hr)])  # top of the frame, in (east, north)
    right = np.array([math.cos(hr), -math.sin(hr)])
    half_w, half_h = w * cell_m / 2, h * cell_m / 2
    corners = [right * sx * half_w + fwd * sy * half_h for sx in (-1, 1) for sy in (-1, 1)]
    ext_e = max(abs(p[0]) for p in corners)
    ext_n = max(abs(p[1]) for p in corners)
    nw = int(math.ceil(2 * ext_e / cell_m))
    nh = int(math.ceil(2 * ext_n / cell_m))
    x0 = -nw * cell_m / 2 + cell_m / 2
    y0 = nh * cell_m / 2 - cell_m / 2
    cols, rows = np.meshgrid(np.arange(nw), np.arange(nh))
    e = x0 + cols * cell_m
    n = y0 - rows * cell_m
    # ground (e, n) -> frame metres: along right, and up the frame
    xr = e * right[0] + n * right[1]
    yf = e * fwd[0] + n * fwd[1]
    c_idx = np.floor((xr + half_w) / cell_m).astype(int)
    r_idx = np.floor((half_h - yf) / cell_m).astype(int)
    ok = (c_idx >= 0) & (c_idx < w) & (r_idx >= 0) & (r_idx < h)
    out = np.full((nh, nw, c), np.nan, np.float32)
    out[ok] = V[r_idx[ok], c_idx[ok]]
    return out, x0, y0


def process(path: Path, place: Placement, dest: Path, fps_override: float | None = None) -> dict:
    """Turns one clip into V and writes it to `dest`. Raises HoverError for a clip that cannot work."""
    s = get_settings()
    frames, fps = read_clip(path, s.hover_max_seconds, s.hover_max_width)
    fps = fps_override or fps
    width_px = frames[0].shape[1]
    gsd = place.ground_width_m() / width_px  # metres per (downscaled) pixel
    block = max(1, int(round(s.hover_cell_m / gsd)))
    cell_m = block * gsd

    stable = vb.stabilise(frames, bare_soil_mask(frames[0]))
    u = vb.displacement_field(stable, block=block, method=s.hover_flow)
    res = vb.vibrometric_tensor(u, fps, cell_m=cell_m)
    grid, x0, y0 = to_north_up(res.tensor, cell_m, place.heading_deg)

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp.npz")
    np.savez_compressed(
        tmp, tensor=grid, channels=np.array(vb.CHANNELS), grid=np.array([x0, y0, cell_m]),
        reference_lla=np.array([place.lat, place.lon, 0.0]), views=np.isfinite(grid[..., 0]).astype(np.int32),
    )
    tmp.replace(dest)
    return {
        "frames": len(frames), "fps": round(fps, 3), "seconds": round(len(frames) / fps, 2),
        "frameWidthPx": width_px, "gsdCm": round(gsd * 100, 3), "cellM": round(cell_m, 4),
        "cells": list(grid.shape[:2]), "canopyF0Hz": round(res.canopy_f0, 3), "flow": s.hover_flow,
        "groundWidthM": round(place.ground_width_m(), 2),
    }


# ----------------------------------------------------------------------------- map rendering

LABELS = {
    "f_max": "Dominant sway frequency (Hz)",
    "f_c": "Spectral centroid (Hz)",
    "h_s": "Spectral entropy (0 tone, 1 noise)",
    "compliance": "Relative compliance Ã (sway ÷ 2 m canopy median)",
    "coherence": "Phase coherence Φ with neighbours (low = mimic-like)",
    "eta_flow": "Sway directionality",
}
#: Fixed scales where the quantity has a natural one, so clips can be compared by eye.
FIXED = {"coherence": (0.0, 1.0), "h_s": (0.0, 1.0), "eta_flow": (0.0, 1.0), "f_max": (0.5, 4.0), "f_c": (0.5, 4.0)}


@lru_cache(maxsize=16)
def _load(path: str, mtime: float):
    from app.analysis.goniometry_render import StoredG

    d = np.load(path)
    x0, y0, res = (float(v) for v in d["grid"])
    lla = tuple(float(v) for v in d["reference_lla"])
    return StoredG(tensor=d["tensor"], views=d["views"], x0=x0, y0=y0, res=res, reference_lla=lla)  # type: ignore[arg-type]


def load(path: Path):
    return _load(str(path), path.stat().st_mtime)


def layer_range(stored, name: str) -> tuple[float | None, float | None]:
    if name in FIXED:
        return FIXED[name]
    a = stored.tensor[..., vb.CHANNELS.index(name)]
    a = a[np.isfinite(a)]
    if not a.size:
        return None, None
    lo, hi = (float(v) for v in np.percentile(a, [2, 98]))
    return lo, (hi if hi > lo else lo + 1e-6)


def render_png(stored, name: str, lo: float | None = None, hi: float | None = None) -> bytes:
    from app.analysis import goniometry_render as gr

    a = stored.tensor[..., vb.CHANNELS.index(name)]
    dlo, dhi = layer_range(stored, name)
    lo = dlo if lo is None else lo
    hi = dhi if hi is None else hi
    lo, hi = (0.0, 1.0) if lo is None or hi is None else (lo, hi)
    finite = np.isfinite(a)
    rgb = gr._ramp((np.nan_to_num(a) - lo) / ((hi - lo) or 1e-6), gr._VIRIDIS)
    out = np.zeros(a.shape + (4,), np.uint8)
    out[..., :3] = rgb.astype(np.uint8)
    out[..., 3] = np.where(finite, 255, 0)
    return gr.png(out)
