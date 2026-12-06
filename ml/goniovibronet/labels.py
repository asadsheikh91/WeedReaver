"""Field labels -> label rasters on a flight's G grid, and the training manifest.

Labels come as GeoJSON in lon/lat (WGS 84), drawn in QGIS over the orthomosaic or exported from a
GPS: every feature has a "class" property (background|soil, wheat, grass_weed, broadleaf_weed, or
0-3). Polygons are filled; a Point is a quadrat, a circle of "radius_m" or a square of "side_m"
(default 0.5 m square) around it. Features are painted in file order, so put the crop canopy
first and the weed patches inside it after. Cells no feature covers stay 255 (unlabelled) and
are ignored by the loss.

    python -m goniovibronet.labels rasterize --g ../backend/storage/flights/S-21/goniometry.npz \
        --geojson labels/S-21.geojson --out data/S-21.labels.npy

    python -m goniovibronet.labels manifest --storage ../backend/storage --labels-dir labels \
        --surveys S-21 S-22 --atmosphere atmosphere.csv --out data/manifest.json

`manifest` rasterises labels/<survey>.geojson for each survey (next to it, as .labels.npy) and
writes the manifest train.py reads. atmosphere.csv (optional) has the columns
survey,kd,windMs[,sunElevationDeg]; the WeedReaver API shows kd and windMs per flight. The sun
elevation otherwise comes from the G file (stored by the goniometry step).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
from pathlib import Path

import numpy as np

from .data import R_EARTH
from .losses import IGNORE
from .model import CLASSES

ALIASES = {"soil": 0, "background": 0, "crop": 1, "wheat": 1, "grass": 2, "grass_weed": 2, "phalaris": 2,
           "broadleaf": 3, "broadleaf_weed": 3}


def class_index(v) -> int:
    if isinstance(v, (int, float)) and int(v) in range(len(CLASSES)):
        return int(v)
    k = str(v).strip().lower().replace(" ", "_")
    if k.isdigit() and int(k) < len(CLASSES):
        return int(k)
    if k not in ALIASES:
        raise ValueError(f"unknown class {v!r}; use one of {sorted(ALIASES)} or 0-3")
    return ALIASES[k]


def _enu(ref_lat: float, ref_lon: float, lon: np.ndarray, lat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    e = np.radians(np.asarray(lon) - ref_lon) * R_EARTH * math.cos(math.radians(ref_lat))
    n = np.radians(np.asarray(lat) - ref_lat) * R_EARTH
    return e, n


def _inside(ex: np.ndarray, ny: np.ndarray, ring: np.ndarray) -> np.ndarray:
    """Even-odd point-in-polygon for grids of points against one ring (N, 2)."""
    out = np.zeros(ex.shape, bool)
    x, y = ring[:, 0], ring[:, 1]
    for i in range(len(ring)):
        x1, y1, x2, y2 = x[i - 1], y[i - 1], x[i], y[i]
        if y1 == y2:
            continue
        cross = (y1 > ny) != (y2 > ny)
        xs = x1 + (ny - y1) * (x2 - x1) / (y2 - y1)
        out ^= cross & (ex < xs)
    return out


def _polygons(geom: dict) -> list[list[list]]:
    t = geom["type"]
    if t == "Polygon":
        return [geom["coordinates"]]
    if t == "MultiPolygon":
        return list(geom["coordinates"])
    raise ValueError(t)


def rasterize(g_npz: Path, geojson: dict) -> np.ndarray:
    """uint8 (H, W) on the G grid of g_npz; 255 where no feature lies."""
    with np.load(g_npz) as d:
        x0, y0, res = (float(a) for a in d["grid"])
        lat0, lon0 = float(d["reference_lla"][0]), float(d["reference_lla"][1])
        h, w = d["tensor"].shape[:2]
    E, N = np.meshgrid(x0 + np.arange(w) * res, y0 - np.arange(h) * res)
    out = np.full((h, w), IGNORE, np.uint8)
    feats = geojson["features"] if geojson.get("type") == "FeatureCollection" else [geojson]
    for i, f in enumerate(feats):
        props = f.get("properties") or {}
        if "class" not in props:
            raise ValueError(f"feature {i} has no 'class' property")
        k = class_index(props["class"])
        geom = f["geometry"]
        if geom["type"] == "Point":
            e, n = _enu(lat0, lon0, geom["coordinates"][0], geom["coordinates"][1])
            if "radius_m" in props:
                m = (E - e) ** 2 + (N - n) ** 2 <= float(props["radius_m"]) ** 2
            else:
                half = float(props.get("side_m", 0.5)) / 2
                m = (np.abs(E - e) <= half) & (np.abs(N - n) <= half)
        else:
            m = np.zeros((h, w), bool)
            for poly in _polygons(geom):
                rings = [np.stack(_enu(lat0, lon0, *np.asarray(r, float)[:, :2].T), 1) for r in poly]
                inside = _inside(E, N, rings[0])
                for hole in rings[1:]:
                    inside &= ~_inside(E, N, hole)
                m |= inside
        out[m] = k
    return out


def counts(labels: np.ndarray) -> dict:
    c = {name: int((labels == i).sum()) for i, name in enumerate(CLASSES)}
    c["unlabelled"] = int((labels == IGNORE).sum())
    return c


def _atmosphere(path: Path | None) -> dict[str, dict]:
    if not path:
        return {}
    out = {}
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            sid = (row.get("survey") or row.get("id") or "").strip()
            out[sid] = {k: float(v) for k, v in row.items() if k in ("kd", "windMs", "sunElevationDeg") and v not in (None, "")}
    return out


def build_manifest(storage: Path, labels_dir: Path, surveys: list[str], out: Path, atmosphere: Path | None = None) -> list[dict]:
    atm = _atmosphere(atmosphere)
    out.parent.mkdir(parents=True, exist_ok=True)
    rel = lambda p: Path(os.path.relpath(p, out.parent)).as_posix()
    items = []
    for sid in surveys:
        g = storage / "flights" / sid / "goniometry.npz"
        if not g.exists():
            raise SystemExit(f"{sid}: no G at {g} (process the flight with WR_ODM_MODE=multiview)")
        src = labels_dir / f"{sid}.geojson"
        if not src.exists():
            raise SystemExit(f"{sid}: no labels at {src}")
        lab = rasterize(g, json.loads(src.read_text()))
        lpath = labels_dir / f"{sid}.labels.npy"
        np.save(lpath, lab)
        item = {"id": sid, "g": rel(g), "labels": rel(lpath),
                "v": [rel(p) for p in sorted((g.parent / "hover").glob("*-vibrometry.npz"))]}
        with np.load(g) as d:
            if "sun_zenith_deg" in d:
                item["sunElevationDeg"] = round(90.0 - float(d["sun_zenith_deg"]), 2)
        item.update(atm.get(sid, {}))
        missing = [k for k in ("sunElevationDeg", "kd") if k not in item]
        print(f"{sid}: {counts(lab)}  clips={len(item['v'])}" + (f"  (defaults for {', '.join(missing)})" if missing else ""))
        items.append(item)
    out.write_text(json.dumps(items, indent=1))
    return items


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rasterize", help="one GeoJSON -> labels .npy on one flight's G grid")
    r.add_argument("--g", type=Path, required=True)
    r.add_argument("--geojson", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    m = sub.add_parser("manifest", help="rasterize every survey's labels and write manifest.json")
    m.add_argument("--storage", type=Path, required=True, help="the backend's WR_STORAGE_DIR")
    m.add_argument("--labels-dir", type=Path, required=True, help="holds <survey>.geojson")
    m.add_argument("--surveys", nargs="+", required=True)
    m.add_argument("--atmosphere", type=Path, help="CSV: survey,kd,windMs[,sunElevationDeg]")
    m.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "rasterize":
        lab = rasterize(a.g, json.loads(a.geojson.read_text()))
        a.out.parent.mkdir(parents=True, exist_ok=True)
        np.save(a.out, lab)
        print(counts(lab))
    else:
        build_manifest(a.storage, a.labels_dir, a.surveys, a.out, a.atmosphere)


if __name__ == "__main__":
    main()
