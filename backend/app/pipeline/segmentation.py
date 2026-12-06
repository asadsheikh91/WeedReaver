"""Segmentation: orthomosaic -> weed surface (crop canopy / grass weed / broadleaf weed).

`SimulatedSegmentationEngine` produces deterministic synthetic surfaces so the system works
end-to-end without a trained model. `ModelSegmentationEngine` is where the trained model goes.
"""

from __future__ import annotations

import math
import random
import time
from pathlib import Path

import numpy as np

from app.analysis.surface import Patch, PatchSurface, RasterSurface, WeedSurface
from app.core.config import get_settings
from app.domain import geo
from app.domain.enums import WeedClass, ZoneState
from app.pipeline.base import PipelineError, ProgressFn, SegmentationInputs, SegmentationResult

SIMULATED_MODEL = "simulated-patches v1"


def _sleep_progress(progress: ProgressFn, share: float, start: float) -> None:
    total = max(0.0, get_settings().simulated_pipeline_seconds) * share
    steps = 10
    remaining = int(round(steps * (1.0 - start)))
    for i in range(1, remaining + 1):
        if total:
            time.sleep(total / steps)
        progress(start + (1.0 - start) * i / max(1, remaining))


def synthetic_patches(boundary: list[geo.Pt], seed: int) -> list[Patch]:
    """A plausible infestation for a parcel that has no model output yet: two to five lobed
    patches inside the boundary, aggregated as Phalaris minor is behind a seed drill."""
    rng = random.Random(seed * 7919 + 17)
    min_x, min_y, max_x, max_y = geo.bounds(boundary)
    area = geo.area(boundary)
    n = 2 + int(min(3, area // 9000))
    patches: list[Patch] = []
    attempts = 0
    while len(patches) < n and attempts < 400:
        attempts += 1
        cx = rng.uniform(min_x + 8, max_x - 8) if max_x - min_x > 16 else (min_x + max_x) / 2
        cy = rng.uniform(min_y + 8, max_y - 8) if max_y - min_y > 16 else (min_y + max_y) / 2
        if not geo.contains(boundary, cx, cy):
            continue
        if any(math.hypot(cx - p.cx, cy - p.cy) < p.radius_m * 1.6 for p in patches):
            continue
        radius = rng.uniform(8, min(20, max(9, math.sqrt(area) / 6)))
        patches.append(
            Patch(
                cx=round(cx, 1),
                cy=round(cy, 1),
                radius_m=round(radius, 1),
                peak=round(rng.uniform(0.32, 0.82) if len(patches) < 2 else rng.uniform(0.18, 0.6), 2),
                weed_class=WeedClass.GRASS if rng.random() < 0.65 else WeedClass.BROADLEAF,
                label=chr(65 + len(patches)),
                stretch=round(rng.uniform(1.1, 1.6), 2),
            )
        )
    return patches


class SimulatedSegmentationEngine:
    """Deterministic stand-in for the aerial model.

    * Pre-treatment flight: reuses the surface already on record for this survey (seed data),
      otherwise synthesises patches from the field's seed.
    * Follow-up flight: the pre-treatment surface with each zone's weed cover reduced according
      to what the phone reported. Zones marked treated mostly respond; untreated zones barely
      move. A +28 d flight continues the +14 d trend.
    """

    name = "Simulated segmentation"

    def segment(self, inputs: SegmentationInputs, progress: ProgressFn) -> SegmentationResult:
        _sleep_progress(progress, 0.30, inputs.resume_from)
        if isinstance(inputs.existing_surface, PatchSurface):
            return SegmentationResult(inputs.existing_surface, SIMULATED_MODEL)

        if inputs.role == "PRE":
            if isinstance(inputs.pre_surface, PatchSurface):
                return SegmentationResult(inputs.pre_surface, SIMULATED_MODEL)
            surface = PatchSurface(boundary=list(inputs.boundary), patches=synthetic_patches(inputs.boundary, inputs.seed), seed=inputs.seed)
            return SegmentationResult(surface, SIMULATED_MODEL)

        pre = inputs.pre_surface
        if not isinstance(pre, PatchSurface):
            raise PipelineError("The simulated model needs a simulated pre-treatment surface to derive a follow-up")
        rng = random.Random(f"{inputs.survey_id}:{inputs.seed}")
        factors: dict[str, float] = {}
        plus14 = inputs.plus14_surface if isinstance(inputs.plus14_surface, PatchSurface) else None
        for p in pre.patches:
            if inputs.role == "PLUS_28D" and plus14 is not None:
                q = next((x for x in plus14.patches if x.label == p.label), None)
                base = (q.peak / p.peak) if q and p.peak > 0 else 0.5
                factors[p.label] = round(base * 0.85, 4)
                continue
            state = inputs.zone_states.get(p.label)
            treated = state in (ZoneState.TREATED, ZoneState.RESURVEYED)
            factors[p.label] = round(rng.uniform(0.12, 0.38) if treated else rng.uniform(0.8, 1.0), 4)
        return SegmentationResult(pre.scaled(factors, 0.5), SIMULATED_MODEL)


class ModelSegmentationEngine:
    """GonioVibroNet (ml/goniovibronet), run from its TorchScript export.

    Reads the flight's G tensor (flights/<id>/goniometry.npz, written by the goniometry step,
    so it needs WR_ODM_MODE=multiview) and any processed hover clips' V, runs the model tile by
    tile and returns a RasterSurface on the G grid in the field's local frame:

        cover = P(grass weed) + P(broadleaf weed)
        classes = crop / grass / broadleaf, whichever of the three is most probable
        conf = 1 - vacuity (the Dirichlet head's "I don't know"), so zones the model has no
               evidence for abstain downstream instead of being sprayed or cleared.

    Select with WR_SEGMENTATION_ENGINE=app.pipeline.segmentation:ModelSegmentationEngine and
    WR_SEGMENTATION_MODEL_PATH=<run>/model.ts (model.pt must sit beside it: normalisation, tile).
    """

    name = "GonioVibroNet"

    def __init__(self) -> None:
        self._loaded: tuple | None = None

    def _load(self):
        if self._loaded is None:
            path = get_settings().segmentation_model_path
            if not path or not Path(path).exists():
                raise PipelineError("WR_SEGMENTATION_MODEL_PATH is not set or the model file is missing")
            try:
                import torch
            except ImportError as exc:
                raise PipelineError("ModelSegmentationEngine needs torch installed in the backend environment") from exc
            path = Path(path)
            meta = torch.load(path.with_name("model.pt"), map_location="cpu", weights_only=False)
            model = torch.jit.load(str(path), map_location="cpu").eval()
            self._loaded = (torch, model, meta)
        return self._loaded

    def segment(self, inputs: SegmentationInputs, progress: ProgressFn) -> SegmentationResult:
        from app.pipeline import goniometry_step, hover
        from app.services.storage import get_storage

        torch, model, meta = self._load()
        storage = get_storage()
        gkey = goniometry_step.storage_key(inputs.survey_id)
        if not storage.exists(gkey):
            why = inputs.goniometry.get("skipped") or inputs.goniometry.get("error") or "not computed"
            raise PipelineError(f"GonioVibroNet needs this flight's G tensor, which is missing ({why})")
        with np.load(storage.path(gkey)) as d:
            g = d["tensor"].astype(np.float32)
            x0, y0, res = (float(a) for a in d["grid"])
            lla = tuple(float(a) for a in d["reference_lla"])
        h, w = g.shape[:2]
        v = _v_on_g(storage, inputs.survey_id, hover, lla, x0, y0, res, (h, w))

        norm = {k: np.asarray(meta["norm"][k], np.float32) for k in ("g_mean", "g_std", "v_mean", "v_std")}
        tile = int(meta.get("tile", 128))
        zen = inputs.goniometry.get("sun", {}).get("zenithDeg")
        el = math.radians(90.0 - float(zen)) if zen is not None else math.radians(45.0)
        kd = inputs.kd if inputs.kd is not None else get_settings().segmentation_default_kd
        motion = float(np.nanmedian(v[..., 3])) if v is not None and np.isfinite(v[..., 3]).any() else 0.0
        ang_var = float(np.nanmedian(g[..., 11])) if np.isfinite(g[..., 11]).any() else 0.0
        sun = torch.tensor([[math.sin(el), math.cos(el), kd]], dtype=torch.float32)
        atm = torch.tensor([[ang_var * 100, motion, math.degrees(el) / 90]], dtype=torch.float32)

        seen = np.isfinite(g[..., 0])
        gn = np.nan_to_num((g - norm["g_mean"]) / norm["g_std"])
        if v is not None:
            has = np.isfinite(v).all(-1)
            vn = np.where(has[..., None], np.nan_to_num((v - norm["v_mean"]) / norm["v_std"]), 0.0).astype(np.float32)
        else:
            has, vn = np.zeros((h, w), bool), np.zeros((h, w, 6), np.float32)

        prob = np.zeros((4, h, w), np.float32)
        vac = np.ones((h, w), np.float32)
        cells = [(r, c) for r in range(0, h, tile) for c in range(0, w, tile)]
        start = inputs.resume_from
        for i, (r, c) in enumerate(cells):
            sl = np.s_[r:r + tile, c:c + tile]
            th, tw = seen[sl].shape
            if seen[sl].any():
                pad = lambda a: np.pad(a, [(0, tile - th), (0, tile - tw), (0, 0)])
                chw = lambda a: torch.from_numpy(np.ascontiguousarray(pad(a).transpose(2, 0, 1))[None])
                with torch.no_grad():
                    p, u = model(chw(gn[sl][..., :3]), chw(gn[sl][..., 3:]), chw(vn[sl]), sun, atm,
                                 torch.tensor([float(has[sl].mean() > 0.5)]))
                prob[:, r:r + th, c:c + tw] = p[0, :, :th, :tw].numpy()
                vac[r:r + th, c:c + tw] = u[0, :th, :tw].numpy()
            progress(start + (1.0 - start) * (i + 1) / len(cells))

        # model classes: background, wheat, grass_weed, broadleaf_weed -> crop / grass / broadleaf
        three = np.stack([prob[0] + prob[1], prob[2], prob[3]])
        cover = np.where(seen, prob[2] + prob[3], 0.0).astype(np.float32)
        classes = np.where(seen, three.argmax(0), 0).astype(np.uint8)
        conf = np.where(seen, 1.0 - vac, 0.0).astype(np.float32)

        # G cell (r, c) centre is ENU (x0 + c res, y0 - r res) about lla; local frame is x east, y south
        ox, oy = geo.from_latlon(inputs.anchor_lat, inputs.anchor_lon, lla[0], lla[1])
        surface = RasterSurface(boundary=list(inputs.boundary), cover=cover, class_map=classes,
                                origin_x=ox + x0 - res / 2, origin_y=oy - y0 - res / 2, pixel_m=res,
                                conf=conf, seed=inputs.seed)
        return SegmentationResult(surface, f"goniovibronet {meta.get('ablation', '?')}")


def _v_on_g(storage, survey_id, hover, lla, x0, y0, res, shape) -> np.ndarray | None:
    """Every processed hover clip of this survey, resampled onto the G grid (nearest cell)."""
    folder = storage.path(hover.storage_key(survey_id, "x")).parent
    out = None
    for f in sorted(folder.glob("*-vibrometry.npz")) if folder.exists() else []:
        with np.load(f) as d:
            t = d["tensor"].astype(np.float32)
            vx0, vy0, vres = (float(a) for a in d["grid"])
            vlat, vlon = float(d["reference_lla"][0]), float(d["reference_lla"][1])
        de, ds = geo.from_latlon(lla[0], lla[1], vlat, vlon)
        h, w = shape
        ci = np.round((x0 + np.arange(w) * res - de - vx0) / vres).astype(int)
        ri = np.round((vy0 - (y0 - np.arange(h) * res + ds)) / vres).astype(int)
        vi = np.full((h, w, t.shape[-1]), np.nan, np.float32)
        rok, cok = (ri >= 0) & (ri < t.shape[0]), (ci >= 0) & (ci < t.shape[1])
        vi[np.ix_(rok, cok)] = t[np.ix_(ri[rok], ci[cok])]
        out = vi if out is None else np.where(np.isfinite(vi), vi, out)
    return out


def surface_kind(surface: WeedSurface) -> str:
    return "patches" if isinstance(surface, PatchSurface) else "raster" if isinstance(surface, RasterSurface) else "custom"
