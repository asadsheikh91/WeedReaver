"""Module 1 of Beyond Flat Orthomosaic: the multi-view goniometric tensor G(x, y).

Instead of blending the K overlapping frames that see a canopy point into one orthomosaic
pixel, every point P = (x, y, Z(x, y)) on a grid is projected into every camera that sees it
(Z-buffered against the surface model), and the directional samples are kept apart by geometry:

    theta_v  view zenith           acos(v . up)
    gamma    solar phase angle     acos(s . v)          -> hotspot as gamma -> 0
    alpha    specular half-angle   acos(h . up), h = (s + v) / |s + v|  -> mirror lobe as alpha -> 0

From them (paper Eq. 7 and Algorithm 1, stage 1):

    I_nadir   RGB of the view with the smallest theta_v                     3 channels
    I_hot     Gaussian(gamma; sigma_hot) weighted RGB                       3
    I_spec    Gaussian(alpha; sigma_spec) weighted RGB                      3
    DAI_G     (I_hot,G - I_spec,G) / (I_hot,G + I_spec,G + eps)             1
    DAI_BG    (B/G)_hot - (B/G)_spec                                        1
    var_G     inter-view variance of green                                  1
    dZ        DSM - DTM (canopy height)                                     1

That is 13 channels; the manuscript says "12" but lists these 13 (3+3+3+1+1+1+1). Two quality
channels are returned beside the tensor: the number of unoccluded views and the summed weights.

Everything works in the reconstruction's east-north-up frame (see app.analysis.cameras).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

import numpy as np

from app.analysis.cameras import Shot

CHANNELS = (
    "nadir_r", "nadir_g", "nadir_b",
    "hot_r", "hot_g", "hot_b",
    "spec_r", "spec_g", "spec_b",
    "dai_g", "dai_bg", "var_g", "dz",
)

#: name -> linear reflectance image (H, W, 3) float32. Called once per shot.
ImageLoader = Callable[[str], np.ndarray]


# ----------------------------------------------------------------------------- radiometry

def srgb_to_linear(rgb: np.ndarray) -> np.ndarray:
    """8-bit or 0..1 sRGB -> linear. JPEG frames are sRGB-encoded; reflectance is linear."""
    x = np.asarray(rgb, dtype=np.float32)
    if x.max(initial=0) > 1.0:
        x = x / 255.0
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4).astype(np.float32)


def to_reflectance(linear: np.ndarray, panel_linear_rgb: Iterable[float], panel_reflectance: float = 0.18) -> np.ndarray:
    """Normalise a linear frame by the field-side grey panel seen in the same light."""
    panel = np.asarray(list(panel_linear_rgb), dtype=np.float32)
    if np.any(panel <= 0):
        raise ValueError("grey panel reading must be positive in every channel")
    return linear * (panel_reflectance / panel)


def bilinear(img: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Samples img (H, W, C) at pixel coordinates (pixel centres at +0.5)."""
    h, w = img.shape[:2]
    x = np.clip(u - 0.5, 0, w - 1.000001)
    y = np.clip(v - 0.5, 0, h - 1.000001)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    top = img[y0, x0] * (1 - fx) + img[y0, x1] * fx
    bot = img[y1, x0] * (1 - fx) + img[y1, x1] * fx
    return top * (1 - fy) + bot * fy


# ----------------------------------------------------------------------------- surface grid

@dataclass
class SurfaceGrid:
    """A regular grid in ENU metres with the canopy surface Z (DSM) and, optionally, the ground (DTM)."""

    x0: float  # east of column 0's centre
    y0: float  # north of row 0's centre
    res: float  # metres per cell; rows go south (y decreases)
    dsm: np.ndarray  # (H, W) up, metres, NaN where unknown
    dtm: np.ndarray | None = None

    @property
    def shape(self) -> tuple[int, int]:
        return self.dsm.shape

    def points(self) -> np.ndarray:
        h, w = self.shape
        cols, rows = np.meshgrid(np.arange(w), np.arange(h))
        return np.stack([self.x0 + cols * self.res, self.y0 - rows * self.res, self.dsm], axis=-1).reshape(-1, 3)

    def height_at(self, e: np.ndarray, n: np.ndarray) -> np.ndarray:
        """Nearest-cell DSM height; -inf outside the grid (nothing occludes from there)."""
        h, w = self.shape
        c = np.rint((e - self.x0) / self.res).astype(int)
        r = np.rint((self.y0 - n) / self.res).astype(int)
        ok = (c >= 0) & (c < w) & (r >= 0) & (r < h)
        out = np.full(e.shape, -np.inf)
        z = self.dsm[r[ok], c[ok]]
        out[ok] = np.where(np.isnan(z), -np.inf, z)
        return out


def visible(grid: SurfaceGrid, P: np.ndarray, C: np.ndarray, steps: int = 24, tol: float = 0.02) -> np.ndarray:
    """Z-buffer test by ray marching over the DSM from each point towards camera centre C.

    A point is occluded when the surface rises above the ray (by more than `tol`) anywhere
    between the point and the height of the tallest surface in the grid."""
    zmax = np.nanmax(grid.dsm)
    d = C[None, :] - P
    dist = np.linalg.norm(d, axis=1)
    v = d / dist[:, None]
    vz = np.maximum(v[:, 2], 1e-3)
    # Parameter along the ray until it clears the tallest surface (at most the camera itself).
    t_end = np.minimum((zmax - P[:, 2]) / vz, dist)
    t_end = np.maximum(t_end, 0.0)
    occluded = np.zeros(len(P), dtype=bool)
    start = 1.5 * grid.res  # skip the point's own cell
    for k in range(1, steps + 1):
        t = start + (t_end - start) * k / steps
        live = t_end > start
        if not live.any():
            break
        q = P + v * t[:, None]
        surf = grid.height_at(q[:, 0], q[:, 1])
        occluded |= live & (surf > q[:, 2] + tol)
    return ~occluded


# ----------------------------------------------------------------------------- the tensor

@dataclass
class GoniometryResult:
    tensor: np.ndarray  # (H, W, 13) float32, NaN where too few views
    views: np.ndarray  # (H, W) unoccluded views per point
    hot_weight: np.ndarray  # (H, W) summed hotspot weights (low: no view near the hotspot)
    spec_weight: np.ndarray
    channels: tuple[str, ...] = CHANNELS
    meta: dict = field(default_factory=dict)


def goniometric_tensor(
    grid: SurfaceGrid,
    shots: list[Shot],
    load_image: ImageLoader,
    sun_enu: dict[str, np.ndarray] | np.ndarray,
    sigma_hot_deg: float = 8.0,
    sigma_spec_deg: float = 8.0,
    min_views: int = 3,
    occlusion: bool = True,
    max_view_zenith_deg: float = 45.0,
    chunk: int = 200_000,
    eps: float = 1e-6,
    progress: Callable[[float], None] | None = None,
) -> GoniometryResult:
    """Builds G(x, y) on `grid` from every shot. `sun_enu` is one unit vector (from the ground
    towards the sun) for the whole flight, or one per shot name (a long flight moves the sun)."""
    h, w = grid.shape
    P_all = grid.points()
    n = len(P_all)
    valid_pt = ~np.isnan(P_all[:, 2])

    acc_hot = np.zeros((n, 3), np.float64); w_hot = np.zeros(n)
    acc_spec = np.zeros((n, 3), np.float64); w_spec = np.zeros(n)
    nadir = np.full((n, 3), np.nan); best_tv = np.full(n, np.inf)
    sum_g = np.zeros(n); sum_g2 = np.zeros(n); views = np.zeros(n, np.int32)

    zmin = float(np.nanmin(grid.dsm)) if valid_pt.any() else 0.0
    tan_max = np.tan(np.radians(max_view_zenith_deg))

    def footprint(C: np.ndarray) -> np.ndarray:
        """Flat indices of the grid cells within max_view_zenith of the camera: projecting the
        whole field into every frame is what makes a naive implementation slow."""
        r = max(C[2] - zmin, 0.0) * tan_max
        c0 = max(0, int(np.floor((C[0] - r - grid.x0) / grid.res)))
        c1 = min(w - 1, int(np.ceil((C[0] + r - grid.x0) / grid.res)))
        r0 = max(0, int(np.floor((grid.y0 - (C[1] + r)) / grid.res)))
        r1 = min(h - 1, int(np.ceil((grid.y0 - (C[1] - r)) / grid.res)))
        if c0 > c1 or r0 > r1:
            return np.empty(0, dtype=int)
        rows, cols = np.mgrid[r0:r1 + 1, c0:c1 + 1]
        return (rows * w + cols).ravel()

    k_hot = 1.0 / (2 * np.radians(sigma_hot_deg) ** 2)
    k_spec = 1.0 / (2 * np.radians(sigma_spec_deg) ** 2)

    for i_shot, shot in enumerate(shots):
        if progress is not None:
            progress(i_shot / max(1, len(shots)))
        s = np.asarray(sun_enu[shot.name] if isinstance(sun_enu, dict) else sun_enu, dtype=float)
        s = s / np.linalg.norm(s)
        img = None
        C = shot.center
        cand = footprint(C)
        for a in range(0, len(cand), chunk):
            idx = cand[a:a + chunk]
            idx = idx[valid_pt[idx]]
            if not len(idx):
                continue
            P = P_all[idx]
            u, v, inside = shot.project(P)
            if not inside.any():
                continue
            idx, P, u, v = idx[inside], P[inside], u[inside], v[inside]
            if occlusion:
                vis = visible(grid, P, C)
                idx, P, u, v = idx[vis], P[vis], u[vis], v[vis]
                if not len(idx):
                    continue
            if img is None:
                img = load_image(shot.name)
            rgb = bilinear(img, u, v)

            view = C[None, :] - P
            view /= np.linalg.norm(view, axis=1, keepdims=True)
            theta_v = np.arccos(np.clip(view[:, 2], -1, 1))
            gamma = np.arccos(np.clip(view @ s, -1, 1))
            half = view + s[None, :]
            half /= np.maximum(np.linalg.norm(half, axis=1, keepdims=True), 1e-9)
            alpha = np.arccos(np.clip(half[:, 2], -1, 1))

            wh = np.exp(-gamma ** 2 * k_hot)
            ws = np.exp(-alpha ** 2 * k_spec)
            acc_hot[idx] += wh[:, None] * rgb; w_hot[idx] += wh
            acc_spec[idx] += ws[:, None] * rgb; w_spec[idx] += ws
            better = theta_v < best_tv[idx]
            best_tv[idx[better]] = theta_v[better]
            nadir[idx[better]] = rgb[better]
            g = rgb[:, 1]
            sum_g[idx] += g; sum_g2[idx] += g * g; views[idx] += 1

    with np.errstate(invalid="ignore", divide="ignore"):
        hot = acc_hot / w_hot[:, None]
        spec = acc_spec / w_spec[:, None]
        mean_g = sum_g / views
        var_g = sum_g2 / views - mean_g ** 2
        dai_g = (hot[:, 1] - spec[:, 1]) / (hot[:, 1] + spec[:, 1] + eps)
        dai_bg = hot[:, 2] / (hot[:, 1] + eps) - spec[:, 2] / (spec[:, 1] + eps)
    dz = (grid.dsm - grid.dtm).reshape(-1) if grid.dtm is not None else np.full(n, np.nan)

    G = np.concatenate([nadir, hot, spec, dai_g[:, None], dai_bg[:, None], var_g[:, None], dz[:, None]], axis=1)
    G[views < min_views] = np.nan
    return GoniometryResult(
        tensor=G.reshape(h, w, len(CHANNELS)).astype(np.float32),
        views=views.reshape(h, w),
        hot_weight=w_hot.reshape(h, w).astype(np.float32),
        spec_weight=w_spec.reshape(h, w).astype(np.float32),
        meta={"shots": len(shots), "sigmaHotDeg": sigma_hot_deg, "sigmaSpecDeg": sigma_spec_deg,
              "minViews": min_views, "res": grid.res, "maxViewZenithDeg": max_view_zenith_deg},
    )


# ----------------------------------------------------------------------------- I/O helpers

def read_frame(path: str) -> np.ndarray:
    """A JPEG/TIFF frame as (H, W, 3) linear float32, via GDAL (rasterio), no Pillow needed."""
    import rasterio

    with rasterio.open(path) as src:
        arr = src.read([1, 2, 3])
    return srgb_to_linear(np.moveaxis(arr, 0, -1))


def sample_dem_on_enu(dem_path: str, reference_lla: tuple[float, float, float],
                      x0: float, y0: float, res: float, shape: tuple[int, int]) -> np.ndarray:
    """Resamples an ODM DSM/DTM GeoTIFF onto an ENU grid (heights relative to the reference).

    Uses a local tangent-plane approximation for ENU -> WGS84, which is well under a
    centimetre over a few hectares."""
    import rasterio
    from rasterio.warp import transform

    lat0, lon0, alt0 = reference_lla
    h, w = shape
    cols, rows = np.meshgrid(np.arange(w), np.arange(h))
    e = (x0 + cols * res).ravel()
    nn = (y0 - rows * res).ravel()
    r_earth = 6378137.0
    lat = lat0 + np.degrees(nn / r_earth)
    lon = lon0 + np.degrees(e / (r_earth * np.cos(np.radians(lat0))))
    with rasterio.open(dem_path) as src:
        xs, ys = transform("EPSG:4326", src.crs, lon.tolist(), lat.tolist())
        vals = np.array([v[0] for v in src.sample(zip(xs, ys))], dtype=np.float64)
        nodata = src.nodata
    if nodata is not None:
        vals[vals == nodata] = np.nan
    return (vals - alt0).reshape(h, w)
