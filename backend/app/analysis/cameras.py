"""Camera poses and intrinsics from an OpenDroneMap / OpenSfM reconstruction.

OpenSfM conventions (what ODM writes to opensfm/reconstruction.json):
- World frame: topocentric east-north-up metres around `reference_lla`.
- A shot's `rotation` is an axis-angle vector R and `translation` t, with X_cam = R @ X_world + t;
  the camera centre is -R^T t. The camera looks along +z, x right, y down.
- Normalised image coordinates are centred and divided by max(width, height); `focal` is in
  those units. "perspective" and "brown" cameras carry radial k1, k2 (brown also p1, p2, k3).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


def rodrigues(r: np.ndarray) -> np.ndarray:
    r = np.asarray(r, dtype=float)
    theta = float(np.linalg.norm(r))
    if theta < 1e-12:
        return np.eye(3)
    k = r / theta
    kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(theta) * kx + (1 - np.cos(theta)) * kx @ kx


@dataclass
class Camera:
    width: int
    height: int
    focal: float  # normalised by max(width, height)
    k1: float = 0.0
    k2: float = 0.0
    p1: float = 0.0
    p2: float = 0.0
    k3: float = 0.0
    cx: float = 0.0  # principal point offset, normalised
    cy: float = 0.0

    @classmethod
    def from_opensfm(cls, d: dict) -> "Camera":
        ptype = d.get("projection_type", "perspective")
        if ptype not in ("perspective", "brown", "simple_radial", "radial"):
            raise ValueError(f"camera projection {ptype!r} is not supported (nadir mapping cameras are perspective/brown)")
        focal = d.get("focal", d.get("focal_x"))
        return cls(
            width=int(d["width"]), height=int(d["height"]), focal=float(focal),
            k1=float(d.get("k1", 0)), k2=float(d.get("k2", 0)), p1=float(d.get("p1", 0)),
            p2=float(d.get("p2", 0)), k3=float(d.get("k3", 0)),
            cx=float(d.get("c_x", 0)), cy=float(d.get("c_y", 0)),
        )


@dataclass
class Shot:
    name: str
    camera: Camera
    R: np.ndarray  # world -> camera rotation
    t: np.ndarray
    capture_time: float | None = None  # unix seconds, if ODM recorded it

    @property
    def center(self) -> np.ndarray:
        return -self.R.T @ self.t

    def project(self, X: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """World points (N,3) -> pixel (u, v) and a mask of points in front of the camera
        and inside the frame. Pixel centres are at integer + 0.5 (GDAL/raster convention)."""
        c = self.camera
        Xc = X @ self.R.T + self.t
        z = Xc[:, 2]
        front = z > 1e-6
        zs = np.where(front, z, 1.0)
        x, y = Xc[:, 0] / zs, Xc[:, 1] / zs
        r2 = x * x + y * y
        radial = 1 + c.k1 * r2 + c.k2 * r2 * r2 + c.k3 * r2 ** 3
        xd = x * radial + 2 * c.p1 * x * y + c.p2 * (r2 + 2 * x * x)
        yd = y * radial + c.p1 * (r2 + 2 * y * y) + 2 * c.p2 * x * y
        size = max(c.width, c.height)
        u = (c.focal * xd + c.cx) * size + c.width / 2.0
        v = (c.focal * yd + c.cy) * size + c.height / 2.0
        inside = front & (u >= 0) & (u < c.width) & (v >= 0) & (v < c.height)
        return u, v, inside


@dataclass
class Reconstruction:
    shots: dict[str, Shot]
    reference_lla: tuple[float, float, float] | None = None
    meta: dict = field(default_factory=dict)


def load_opensfm(path: Path) -> Reconstruction:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, list):  # reconstruction.json is a list of partial reconstructions
        if not data:
            raise ValueError("reconstruction.json holds no reconstruction")
        data = max(data, key=lambda r: len(r.get("shots", {})))
    cams = {k: Camera.from_opensfm(v) for k, v in data.get("cameras", {}).items()}
    shots = {
        name: Shot(
            name=name, camera=cams[s["camera"]], R=rodrigues(s["rotation"]),
            t=np.asarray(s["translation"], dtype=float), capture_time=s.get("capture_time"),
        )
        for name, s in data.get("shots", {}).items()
    }
    ref = data.get("reference_lla")
    lla = (ref["latitude"], ref["longitude"], ref.get("altitude", 0.0)) if ref else None
    return Reconstruction(shots=shots, reference_lla=lla)
