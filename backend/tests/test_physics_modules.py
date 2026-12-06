"""Beyond Flat Orthomosaic modules on synthetic scenes with known answers."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.analysis import goniometry as gm
from app.analysis import vibrometry as vb
from app.analysis.cameras import Camera, Shot, load_opensfm, rodrigues
from app.analysis.solar import sun_position

PKT = timezone(timedelta(hours=5))


# ----------------------------------------------------------------------------- sun

def test_sun_at_islamabad_winter_noon():
    s = sun_position(33.67, 73.13, datetime(2026, 12, 21, 12, 5, tzinfo=PKT))
    assert s.zenith_deg == pytest.approx(57.1, abs=0.4)  # latitude + 23.44 deg declination
    assert 175 < s.azimuth_deg < 185  # due south at solar noon
    morning = sun_position(33.67, 73.13, datetime(2026, 12, 21, 9, 0, tzinfo=PKT))
    assert morning.azimuth_deg < 160 and morning.zenith_deg > s.zenith_deg


def test_sun_needs_a_timezone():
    with pytest.raises(ValueError):
        sun_position(33.67, 73.13, datetime(2026, 12, 21, 12, 0))


# ----------------------------------------------------------------------------- cameras

DOWN = np.array([[1.0, 0, 0], [0, -1.0, 0], [0, 0, -1.0]])  # x east, y south, looking down


def nadir_shot(name: str, e: float, n: float, alt: float, size: int = 400, focal: float = 0.8) -> Shot:
    C = np.array([e, n, alt])
    return Shot(name, Camera(size, size, focal), DOWN, -DOWN @ C)


def test_projection_puts_the_point_below_the_camera_at_the_centre():
    sh = nadir_shot("a", 3.0, 4.0, 12.0)
    u, v, inside = sh.project(np.array([[3.0, 4.0, 0.0], [3.0 + 1.0, 4.0, 0.0], [500.0, 0, 0]]))
    assert inside.tolist() == [True, True, False]
    assert u[0] == pytest.approx(200) and v[0] == pytest.approx(200)
    assert u[1] > 200 and v[1] == pytest.approx(200)  # east is image-right
    np.testing.assert_allclose(sh.center, [3, 4, 12])


def test_opensfm_reconstruction_round_trip(tmp_path):
    r = np.array([0.1, -0.2, 0.3])
    rec = [{
        "cameras": {"c": {"projection_type": "brown", "width": 4000, "height": 3000, "focal_x": 0.7, "k1": -0.01}},
        "shots": {"IMG_1.JPG": {"camera": "c", "rotation": r.tolist(), "translation": [1, 2, 3], "capture_time": 1.7e9}},
        "reference_lla": {"latitude": 33.6, "longitude": 73.1, "altitude": 500},
    }]
    p = tmp_path / "reconstruction.json"
    p.write_text(json.dumps(rec))
    out = load_opensfm(p)
    sh = out.shots["IMG_1.JPG"]
    np.testing.assert_allclose(sh.R, rodrigues(r))
    assert sh.camera.focal == 0.7 and out.reference_lla == (33.6, 73.1, 500)
    np.testing.assert_allclose(sh.R @ sh.center + sh.t, 0, atol=1e-12)


# ----------------------------------------------------------------------------- goniometry

SUN = np.array([0.0, -np.sin(np.radians(30)), np.cos(np.radians(30))])  # 30 deg zenith, sun in the south


def flight(alt: float = 12.0) -> list[Shot]:
    """A 5 x 5 grid of nadir frames: views up to ~35 deg off nadir over the patch."""
    return [nadir_shot(f"s{i}_{j}", i * 4.0, j * 4.0, alt) for i in range(-2, 3) for j in range(-2, 3)]


def brdf_loader(shots: list[Shot], kind: str):
    """Each frame is uniform with the reflectance its geometry gives the patch at the origin."""
    by = {s.name: s for s in shots}

    def load(name: str) -> np.ndarray:
        v = by[name].center / np.linalg.norm(by[name].center)
        gamma = np.arccos(np.clip(v @ SUN, -1, 1))
        h = (v + SUN) / np.linalg.norm(v + SUN)
        alpha = np.arccos(h[2])
        base = np.array([0.05, 0.12, 0.06])
        if kind == "wheat":  # glaucous: bluish backscatter hotspot, rough wax, no glare
            r = base * (1 + 1.2 * np.exp(-gamma ** 2 / 0.05)) + np.array([0, 0, 0.03]) * np.exp(-gamma ** 2 / 0.05)
        else:  # P. minor: smooth cuticle, achromatic forward glare
            r = base + 0.15 * np.exp(-alpha ** 2 / 0.01)
        return np.broadcast_to(r.astype(np.float32), (by[name].camera.height, by[name].camera.width, 3)).copy()

    return load


def flat_grid(res=0.25, half=1.0) -> gm.SurfaceGrid:
    n = int(round(2 * half / res)) + 1
    return gm.SurfaceGrid(x0=-half, y0=half, res=res, dsm=np.zeros((n, n)), dtm=np.zeros((n, n)))


@pytest.mark.parametrize("kind,sign", [("wheat", 1), ("phalaris", -1)])
def test_directional_anisotropy_separates_hotspot_from_glare(kind, sign):
    shots = flight()
    res = gm.goniometric_tensor(flat_grid(), shots, brdf_loader(shots, kind), SUN, sigma_hot_deg=12, sigma_spec_deg=12)
    G = res.tensor
    assert G.shape[-1] == len(gm.CHANNELS) == 13
    dai_g = G[..., gm.CHANNELS.index("dai_g")]
    assert np.isfinite(dai_g).all() and (res.views >= 9).all()
    assert np.sign(np.nanmean(dai_g)) == sign
    if kind == "wheat":
        assert np.nanmean(G[..., gm.CHANNELS.index("dai_bg")]) > 0  # bluish hotspot
    assert np.nanmean(G[..., gm.CHANNELS.index("dz")]) == 0


def test_nadir_channel_is_the_view_straight_down():
    shots = flight()
    res = gm.goniometric_tensor(flat_grid(), shots, brdf_loader(shots, "phalaris"), SUN)
    expected = brdf_loader(shots, "phalaris")("s0_0")[0, 0]
    centre = res.tensor[4, 4, :3]  # grid point (0, 0) is under shot s0_0
    np.testing.assert_allclose(centre, expected, rtol=1e-5)


def test_a_tall_wall_hides_the_point_from_cameras_behind_it():
    grid = flat_grid(res=0.1, half=2.0)
    grid.dsm[:, 25:27] = 8.0  # an 8 m wall just east of the centre column (x = 0.5..0.6 m)
    shots = [nadir_shot("west", -6.0, 0.0, 12.0), nadir_shot("east", 6.0, 0.0, 12.0)]
    P = np.array([[0.0, 0.0, 0.0]])
    assert gm.visible(grid, P, shots[0].center)[0]
    assert not gm.visible(grid, P, shots[1].center)[0]


def test_too_few_views_is_nan_not_a_guess():
    shots = flight()[:2]
    res = gm.goniometric_tensor(flat_grid(), shots, brdf_loader(shots, "wheat"), SUN, min_views=3)
    assert np.isnan(res.tensor).all()


def test_srgb_linearisation_and_panel():
    lin = gm.srgb_to_linear(np.array([0, 128, 255], dtype=np.uint8))
    assert lin[0] == 0 and lin[2] == pytest.approx(1.0) and lin[1] == pytest.approx(0.2158, abs=1e-3)
    refl = gm.to_reflectance(np.full((1, 1, 3), 0.36, np.float32), [0.36, 0.36, 0.36])
    assert refl[0, 0, 0] == pytest.approx(0.18)


# ----------------------------------------------------------------------------- vibrometry

def canopy_clip(seed=0, fps=60.0, seconds=5.0, n=40, patch=(16, 24)):
    """Honami-locked wheat at 2.85 Hz everywhere, a P. minor patch swaying at 1.55 Hz with
    larger amplitude and random phase per stem."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(fps * seconds)) / fps
    wave = np.sin(2 * np.pi * 2.85 * t)[:, None, None]
    u = np.zeros((len(t), n, n, 2))
    u[..., 0] = 3.0 * wave + 0.15 * rng.standard_normal((len(t), n, n))
    u[..., 1] = 0.6 * wave
    a, b = patch
    phase = rng.uniform(0, 2 * np.pi, (b - a, b - a))
    sway = 7.0 * np.sin(2 * np.pi * 1.55 * t[:, None, None] + phase[None])
    u[:, a:b, a:b, 0] = sway + 0.15 * rng.standard_normal(sway.shape)
    u[:, a:b, a:b, 1] = 0.5 * sway
    return u, fps


def test_vibrometry_isolates_the_out_of_phase_compliant_patch():
    u, fps = canopy_clip()
    res = vb.vibrometric_tensor(u, fps, cell_m=0.05)
    V = res.tensor
    ch = {c: V[..., i] for i, c in enumerate(vb.CHANNELS)}
    wheat = (slice(2, 10), slice(2, 10))
    weed = (slice(18, 22), slice(18, 22))
    assert res.canopy_f0 == pytest.approx(2.85, abs=0.3)
    assert np.median(ch["f_max"][wheat]) == pytest.approx(2.85, abs=0.3)
    assert np.median(ch["f_max"][weed]) == pytest.approx(1.55, abs=0.3)
    assert np.median(ch["compliance"][weed]) > 1.5 > np.median(ch["compliance"][wheat])
    assert np.median(ch["coherence"][wheat]) > 0.75
    assert np.median(ch["coherence"][weed]) < 0.4
    assert (ch["eta_flow"] > 0.8).mean() > 0.9  # sway is along one axis


def test_vibrometry_is_invariant_to_wind_strength():
    u, fps = canopy_clip()
    a = vb.vibrometric_tensor(u, fps, cell_m=0.05).tensor
    b = vb.vibrometric_tensor(u * 2.5, fps, cell_m=0.05).tensor  # stronger breeze, same canopy
    np.testing.assert_allclose(a, b, rtol=1e-4, atol=1e-5)


def test_vibrometry_rejects_too_short_clips():
    u, fps = canopy_clip(seconds=1.0)
    with pytest.raises(ValueError):
        vb.vibrometric_tensor(u, fps, cell_m=0.05)


# ----------------------------------------------------------------------------- pipeline step

def _write_tif(path, arr, transform=None, crs=None):
    import rasterio

    bands = arr if arr.ndim == 3 else arr[None]
    with rasterio.open(path, "w", driver="GTiff", width=bands.shape[2], height=bands.shape[1], count=bands.shape[0],
                       dtype=bands.dtype, transform=transform, crs=crs) as dst:
        dst.write(bands)


def test_goniometry_step_builds_and_stores_g_from_an_odm_reconstruction(tmp_path, monkeypatch):
    import warnings

    from rasterio.errors import NotGeoreferencedWarning
    from rasterio.transform import from_origin

    from app.core.config import get_settings
    from app.pipeline import goniometry_step
    from app.pipeline.base import FlightInputs, OrthomosaicResult

    warnings.simplefilter("ignore", NotGeoreferencedWarning)
    monkeypatch.setattr(get_settings(), "goniometry_res_m", 0.25)
    lat0, lon0, alt0 = 33.67, 73.13, 500.0
    shots = flight()
    loader = brdf_loader(shots, "wheat")
    odm = tmp_path / "odm"
    (odm / "opensfm").mkdir(parents=True)
    (odm / "odm_dem").mkdir()
    imgs = tmp_path / "images"
    imgs.mkdir()
    t0 = datetime(2026, 12, 21, 7, 0, tzinfo=timezone.utc).timestamp()  # 12:00 PKT
    rec_shots, paths = {}, []
    for i, sh in enumerate(shots):
        name = f"{sh.name}.tif"
        srgb = (np.clip(loader(sh.name)[:40, :40], 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)  # roughly sRGB
        big = np.repeat(np.repeat(srgb, 10, axis=0), 10, axis=1)  # 400 x 400
        _write_tif(imgs / name, np.moveaxis(big, -1, 0))
        paths.append(imgs / name)
        rec_shots[name] = {"camera": "c", "rotation": list(_axis_angle(sh.R)), "translation": sh.t.tolist(),
                           "capture_time": t0 + i}
    (odm / "opensfm" / "reconstruction.json").write_text(json.dumps([{
        "cameras": {"c": {"projection_type": "perspective", "width": 400, "height": 400, "focal": 0.8}},
        "shots": rec_shots, "reference_lla": {"latitude": lat0, "longitude": lon0, "altitude": alt0},
    }]))
    dem_tf = from_origin(lon0 - 0.001, lat0 + 0.001, 0.00002, 0.00002)
    _write_tif(odm / "odm_dem" / "dsm.tif", np.full((100, 100), alt0 + 0.3, np.float32), dem_tf, "EPSG:4326")
    _write_tif(odm / "odm_dem" / "dtm.tif", np.full((100, 100), alt0, np.float32), dem_tf, "EPSG:4326")

    inputs = FlightInputs(
        survey_id="S-X", field_id="F-X", role="PRE", image_paths=paths, image_count=len(paths), altitude_m=12,
        sensor="test", boundary=[(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)],
        anchor_lat=lat0, anchor_lon=lon0, workdir=tmp_path,
    )
    from app.pipeline.orthomosaic import reconstruction_assets
    ortho = OrthomosaicResult(path=None, gsd_cm=0.4, pipeline="test", meta={"reconstruction": reconstruction_assets(odm)})
    dest = tmp_path / "goniometry.npz"
    seen = []
    meta = goniometry_step.build(inputs, ortho, dest, seen.append)
    assert "error" not in meta and "skipped" not in meta, meta
    assert meta["shots"] == 25 and meta["coverage"] == 1.0 and seen[-1] == 1.0
    assert meta["sun"]["zenithDeg"] == pytest.approx(57.1, abs=0.5)
    data = np.load(dest)
    G = data["tensor"]
    assert G.shape == (9, 9, 13) and list(data["channels"]) == list(gm.CHANNELS)
    np.testing.assert_allclose(G[..., gm.CHANNELS.index("dz")], 0.3, atol=1e-4)


def test_goniometry_step_skips_without_a_reconstruction(tmp_path):
    from app.pipeline import goniometry_step
    from app.pipeline.base import FlightInputs, OrthomosaicResult

    inputs = FlightInputs("S", "F", "PRE", [], 0, 15, "t", [(0, 0)], 33.6, 73.1, tmp_path)
    meta = goniometry_step.build(inputs, OrthomosaicResult(None, 0.4, "sim"), tmp_path / "g.npz", lambda p: None)
    assert "skipped" in meta and not (tmp_path / "g.npz").exists()


def _axis_angle(R: np.ndarray) -> np.ndarray:
    angle = np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))
    if angle < 1e-9:
        return np.zeros(3)
    if abs(angle - np.pi) < 1e-6:  # 180 deg: axis from the symmetric part
        axis = np.sqrt(np.maximum((np.diag(R) + 1) / 2, 0))
        if R[0, 1] < 0:
            axis[1] = -axis[1]
        if R[0, 2] < 0:
            axis[2] = -axis[2]
        return axis * angle
    axis = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * np.sin(angle))
    return axis * angle


# ----------------------------------------------------------------------------- API + map layer

def _store_fake_g(survey_id: str) -> np.ndarray:
    from app.pipeline import goniometry_step
    from app.services.storage import get_storage

    rng = np.random.default_rng(1)
    t = rng.uniform(0.02, 0.3, (6, 8, len(gm.CHANNELS))).astype(np.float32)
    t[..., gm.CHANNELS.index("dai_g")] = np.linspace(-0.4, 0.2, 48).reshape(6, 8)
    t[0, 0] = np.nan  # a cell no camera saw
    views = np.full((6, 8), 12, np.int32)
    views[0, 0] = 0
    dest = get_storage().path(goniometry_step.storage_key(survey_id))
    dest.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(dest, tensor=t, views=views, hot_weight=np.ones((6, 8)), spec_weight=np.ones((6, 8)),
                        channels=np.array(gm.CHANNELS), grid=np.array([-10.0, 5.0, 0.5]),
                        reference_lla=np.array([33.67, 73.13, 500.0]))
    return t


def _png_size(data: bytes) -> tuple[int, int]:
    import struct

    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def test_goniometry_is_served_as_map_layers(client, analyst):
    from tests.conftest import API

    assert client.get(f"{API}/surveys/S-01/goniometry", headers=analyst).status_code == 404
    _store_fake_g("S-01")
    r = client.get(f"{API}/surveys/S-01/goniometry", headers=analyst)
    assert r.status_code == 200, r.text
    info = r.json()
    assert (info["width"], info["height"], info["resM"]) == (8, 6, 0.5)
    b = info["bounds"]
    m_lon = 111319.49 * np.cos(np.radians(33.67))
    assert (b["west"] - 73.13) * m_lon == pytest.approx(-10.25, abs=0.01)  # cell edges, not centres
    assert (b["north"] - 33.67) * 111319.49 == pytest.approx(5.25, abs=0.01)
    assert (b["south"] - 33.67) * 111319.49 == pytest.approx(2.25, abs=0.01)
    # 8 cells of 0.5 m east-west is 4 m of longitude at 33.67 N
    assert (b["east"] - b["west"]) * 111320 * np.cos(np.radians(33.67)) == pytest.approx(4.0, rel=1e-3)
    layers = {lay["name"]: lay for lay in info["layers"]}
    assert {"nadir", "hot", "spec", "dai_g", "dz", "views"} <= set(layers)
    assert layers["dai_g"]["diverging"] and layers["dai_g"]["lo"] == -layers["dai_g"]["hi"]
    assert layers["nadir"]["composite"]

    for name in ("nadir", "dai_g", "views"):
        png = client.get(f"{API}{layers[name]['imageUrl']}", headers=analyst)
        assert png.status_code == 200 and png.headers["content-type"] == "image/png"
        assert _png_size(png.content) == (8, 6)
    assert client.get(f"{API}/surveys/S-01/goniometry/nope.png", headers=analyst).status_code == 404
    dl = client.get(f"{API}{info['downloadUrl']}", headers=analyst)
    assert dl.status_code == 200 and dl.content[:2] == b"PK"


def test_goniometry_png_is_transparent_where_no_camera_saw():
    import zlib

    from app.analysis import goniometry_render as gr

    t = np.full((2, 3, len(gm.CHANNELS)), 0.1, np.float32)
    t[0, 0] = np.nan
    g = gr.StoredG(tensor=t, views=np.ones((2, 3), np.int32), x0=0, y0=0, res=1, reference_lla=(0, 0, 0))
    rgba = gr.render_rgba(g, "dz")
    assert rgba[0, 0, 3] == 0 and (rgba[..., 3].ravel()[1:] == 255).all()
    data = gr.png(rgba)
    idat = data[data.index(b"IDAT") + 4:data.index(b"IEND") - 8]
    raw = zlib.decompress(idat)
    assert len(raw) == 2 * (1 + 3 * 4)


# ----------------------------------------------------------------------------- hover clips (V)

def test_hover_clip_becomes_v_and_finds_the_mimic_patch(tmp_path):
    from app.pipeline import hover
    from tests.hover_video import write_clip

    info = write_clip(tmp_path / "hover.mp4")
    place = hover.Placement(lat=33.67, lon=73.13, altitude_m=10.0, heading_deg=0.0, hfov_deg=70.0)
    meta = hover.process(tmp_path / "hover.mp4", place, tmp_path / "v.npz")
    assert meta["frames"] == 150 and meta["fps"] == pytest.approx(30)
    assert meta["canopyF0Hz"] == pytest.approx(2.85, abs=0.35)
    d = np.load(tmp_path / "v.npz")
    V, (x0, y0, cell) = d["tensor"], d["grid"]
    ch = {c: V[..., i] for i, c in enumerate(vb.CHANNELS)}
    # The patch's centre in ground metres from the hover point (heading 0: frame-up is north).
    gsd = place.ground_width_m() / info["w"]
    px0, py0, px1, py1 = info["patch"]
    pe, pn = ((px0 + px1) / 2 - info["w"] / 2) * gsd, (info["h"] / 2 - (py0 + py1) / 2) * gsd
    c = int(round((pe - x0) / cell)); r = int(round((y0 - pn) / cell))
    k = max(2, int(0.4 / cell))
    weed = (slice(r - k, r + k), slice(c - k, c + k))
    wheat = (slice(4, 4 + 2 * k), slice(4, 4 + 2 * k))  # a corner, far from the patch
    assert np.nanmedian(ch["f_max"][weed]) == pytest.approx(1.55, abs=0.4)
    assert np.nanmedian(ch["f_max"][wheat]) == pytest.approx(2.85, abs=0.4)
    assert np.nanmedian(ch["compliance"][weed]) > 1.3 * np.nanmedian(ch["compliance"][wheat])
    assert np.nanmedian(ch["coherence"][weed]) < np.nanmedian(ch["coherence"][wheat]) - 0.2


def test_north_up_rotation_keeps_cells_in_place():
    from app.pipeline import hover

    V = np.zeros((4, 6, 1), np.float32)
    V[0, 5, 0] = 1.0  # top-right of the frame
    g, x0, y0 = hover.to_north_up(V, 1.0, heading_deg=90.0)  # frame-up points east
    r, c = np.argwhere(g[..., 0] == 1.0)[0]
    # top-right with frame-up = east is south-east of the centre
    assert x0 + c > 0 and y0 - r < 0
    assert g.shape[:2] == (6, 4)


def test_hover_clip_upload_queue_and_map_layers(client, analyst, operator, tmp_path):
    from app.pipeline.runner import run_pending_clips
    from tests.conftest import API
    from tests.hover_video import write_clip

    write_clip(tmp_path / "c.mp4", seconds=3.0)
    s01 = client.get(f"{API}/surveys/S-01", headers=analyst).json()
    f = client.get(f"{API}/fields/{s01['fieldId']}", headers=analyst).json()
    form = {"lat": str(f["lat"]), "lon": str(f["lon"]), "altitudeM": "12", "headingDeg": "30", "wind": "LIGHT"}
    files = {"file": ("DJI_0042.MP4", (tmp_path / "c.mp4").read_bytes(), "video/mp4")}
    assert client.post(f"{API}/surveys/S-01/hover-clips", data=form, files=files, headers=operator).status_code == 403
    bad = client.post(f"{API}/surveys/S-01/hover-clips", data={**form, "wind": "GALE"}, files=files, headers=analyst)
    assert bad.status_code == 422
    r = client.post(f"{API}/surveys/S-01/hover-clips", data=form, files=files, headers=analyst)
    assert r.status_code == 202, r.text
    clip = r.json()
    assert clip["status"] == "QUEUED" and clip["hfovDeg"] == 70.0 and clip["vibrometryUrl"] is None
    assert run_pending_clips() == 1
    clip = client.get(f"{API}/hover-clips/{clip['id']}", headers=analyst).json()
    assert clip["status"] == "SUCCEEDED", clip["error"]
    assert [c["id"] for c in client.get(f"{API}/surveys/S-01/hover-clips", headers=analyst).json()] == [clip["id"]]
    v = client.get(f"{API}{clip['vibrometryUrl']}", headers=analyst).json()
    b = v["bounds"]
    assert b["west"] < f["lon"] < b["east"] and b["south"] < f["lat"] < b["north"]
    layers = {lay["name"]: lay for lay in v["layers"]}
    assert set(layers) == set(vb.CHANNELS) and layers["coherence"]["lo"] == 0.0
    png = client.get(f"{API}{layers['coherence']['imageUrl']}", headers=analyst)
    assert png.status_code == 200 and _png_size(png.content) == (v["width"], v["height"])
    assert client.get(f"{API}{v['downloadUrl']}", headers=analyst).content[:2] == b"PK"
    assert client.delete(f"{API}/hover-clips/{clip['id']}", headers=analyst).status_code == 200
    assert client.get(f"{API}/hover-clips/{clip['id']}", headers=analyst).status_code == 404


def test_a_clip_that_is_not_a_video_fails_with_a_reason(client, analyst):
    from app.pipeline.runner import run_pending_clips
    from tests.conftest import API

    s01 = client.get(f"{API}/surveys/S-01", headers=analyst).json()
    f = client.get(f"{API}/fields/{s01['fieldId']}", headers=analyst).json()
    r = client.post(f"{API}/surveys/S-01/hover-clips", headers=analyst,
                    data={"lat": str(f["lat"]), "lon": str(f["lon"]), "altitudeM": "12"},
                    files={"file": ("broken.mp4", b"not a video at all", "video/mp4")})
    assert r.status_code == 202
    run_pending_clips()
    clip = client.get(f"{API}/hover-clips/{r.json()['id']}", headers=analyst).json()
    assert clip["status"] == "FAILED" and "could not be opened" in clip["error"]
