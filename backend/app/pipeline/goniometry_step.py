"""Pipeline step: ODM reconstruction -> goniometric tensor G, stored beside the orthomosaic.

Runs between photogrammetry and segmentation when ODM kept the reconstruction (WR_ODM_MODE=
multiview). It never fails a flight: G is research data the current segmentation does not read
yet, so a problem is logged and recorded in the job result, and the flight still goes READY.

Stored as flights/<survey>/goniometry.npz:
    tensor (H, W, 13) float32, views, hot_weight, spec_weight, channels,
    grid = [x0, y0, res] in ENU metres around reference_lla, reference_lla, sun (per shot).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from app.analysis import goniometry as gm
from app.analysis.cameras import load_opensfm
from app.analysis.solar import sun_position
from app.core.config import get_settings
from app.domain import geo
from app.pipeline.base import FlightInputs, OrthomosaicResult, ProgressFn

log = logging.getLogger("weedreaver.pipeline.goniometry")


def storage_key(survey_id: str) -> str:
    return f"flights/{survey_id}/goniometry.npz"


def field_grid_bounds(inputs: FlightInputs, reference_lla: tuple[float, float, float], res: float):
    """The field boundary's bounding box in the reconstruction's ENU frame, snapped to `res`.
    Returns (x0, y0, width, height): x0/y0 is the centre of the north-west cell."""
    lat0, lon0, _ = reference_lla
    es, ns = [], []
    for p in inputs.boundary:
        lat, lon = geo.to_latlon(inputs.anchor_lat, inputs.anchor_lon, p)
        east, south = geo.from_latlon(lat0, lon0, lat, lon)
        es.append(east)
        ns.append(-south)
    tol = 1e-6  # lat/lon round trips leave nanometre noise; don't let it add a row
    x0 = np.floor(min(es) / res + tol) * res
    y0 = np.ceil(max(ns) / res - tol) * res
    w = int(np.ceil((max(es) - x0) / res - tol)) + 1
    h = int(np.ceil((y0 - min(ns)) / res - tol)) + 1
    return float(x0), float(y0), w, h


def sun_vectors(shots, reference_lla) -> tuple[dict[str, np.ndarray], dict]:
    """Sun direction per shot from its capture time. Shots without one take the flight's median
    time (a mapping flight lasts minutes; the sun moves ~0.25 deg a minute)."""
    lat, lon, _ = reference_lla
    times = {s.name: s.capture_time for s in shots if s.capture_time}
    if not times:
        raise ValueError("no shot carries a capture time, so the sun position is unknown")
    median_t = float(np.median(list(times.values())))
    out, zeniths = {}, []
    for s in shots:
        t = datetime.fromtimestamp(times.get(s.name, median_t), tz=timezone.utc)
        sp = sun_position(lat, lon, t)
        out[s.name] = np.array(sp.vector_enu())
        zeniths.append(sp.zenith_deg)
    mid = sun_position(lat, lon, datetime.fromtimestamp(median_t, tz=timezone.utc))
    return out, {"zenithDeg": round(mid.zenith_deg, 2), "azimuthDeg": round(mid.azimuth_deg, 2),
                 "zenithRangeDeg": [round(min(zeniths), 2), round(max(zeniths), 2)],
                 "shotsWithTime": len(times)}


def build(inputs: FlightInputs, ortho: OrthomosaicResult, dest: Path, progress: ProgressFn) -> dict:
    """Computes and writes G. Returns a summary for the job result; {"skipped": reason} when it
    could not run. Never raises."""
    s = get_settings()
    if not s.goniometry_enabled:
        return {"skipped": "disabled (WR_GONIOMETRY_ENABLED=false)"}
    assets = (ortho.meta or {}).get("reconstruction") or {}
    if "reconstruction" not in assets or "dsm" not in assets:
        return {"skipped": "no reconstruction from photogrammetry (simulated, or WR_ODM_MODE=flat)"}
    try:
        recon = load_opensfm(Path(assets["reconstruction"]))
        if recon.reference_lla is None:
            return {"skipped": "reconstruction has no geographic reference"}
        by_name = {p.name: p for p in inputs.image_paths}
        shots = [sh for name, sh in recon.shots.items() if name in by_name]
        if len(shots) < 3:
            return {"skipped": f"only {len(shots)} reconstructed shots match the uploaded images"}
        sun, sun_meta = sun_vectors(shots, recon.reference_lla)

        res = s.goniometry_res_m
        x0, y0, w, h = field_grid_bounds(inputs, recon.reference_lla, res)
        if w * h > s.goniometry_max_cells:
            return {"skipped": f"grid of {w}x{h} cells at {res} m exceeds WR_GONIOMETRY_MAX_CELLS"}
        dsm = gm.sample_dem_on_enu(assets["dsm"], recon.reference_lla, x0, y0, res, (h, w))
        dtm = gm.sample_dem_on_enu(assets["dtm"], recon.reference_lla, x0, y0, res, (h, w)) if "dtm" in assets else None
        grid = gm.SurfaceGrid(x0=x0, y0=y0, res=res, dsm=dsm, dtm=dtm)

        # Without a grey panel reading the values are linear camera RGB, not reflectance:
        # comparable within a flight, not across flights. Recorded so nobody mistakes them.
        def load(name: str) -> np.ndarray:
            return gm.read_frame(str(by_name[name]))

        result = gm.goniometric_tensor(
            grid, shots, load, sun, sigma_hot_deg=s.goniometry_sigma_hot_deg,
            sigma_spec_deg=s.goniometry_sigma_spec_deg, min_views=s.goniometry_min_views, progress=progress,
        )
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".tmp.npz")
        np.savez_compressed(
            tmp, tensor=result.tensor, views=result.views, hot_weight=result.hot_weight,
            spec_weight=result.spec_weight, channels=np.array(result.channels),
            grid=np.array([x0, y0, res]), reference_lla=np.array(recon.reference_lla),
            sun_zenith_deg=np.array(sun_meta["zenithDeg"]),
        )
        tmp.replace(dest)
        progress(1.0)
        covered = float(np.isfinite(result.tensor[..., 0]).mean())
        return {
            "cells": [h, w], "resM": res, "shots": len(shots), "coverage": round(covered, 3),
            "medianViews": float(np.median(result.views[result.views > 0])) if (result.views > 0).any() else 0.0,
            "sun": sun_meta, "radiometry": "linear camera RGB (no grey panel)", "channels": list(result.channels),
        }
    except Exception as exc:  # noqa: BLE001 - research output must never fail a flight
        log.exception("Goniometry failed for %s", inputs.survey_id)
        return {"error": f"{type(exc).__name__}: {exc}"[:500]}
