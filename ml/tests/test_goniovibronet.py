from __future__ import annotations

import json

import numpy as np
import pytest
import torch

from goniovibronet import data as D
from goniovibronet.losses import IGNORE, evidential_loss, kl_to_uniform
from goniovibronet.metrics import abstain_cells, ece, summarise
from goniovibronet.model import ABLATIONS, CLASSES, GonioVibroNet, count_parameters
from goniovibronet.synthetic import write_scenes
from goniovibronet import train as T


def inputs(b=2, s=64, v=True):
    return dict(rgb=torch.randn(b, 3, s, s), g=torch.randn(b, 10, s, s), v=torch.randn(b, 6, s, s) if v else None,
                sun=torch.rand(b, 3), atm=torch.rand(b, 3))


@pytest.mark.parametrize("name", list(ABLATIONS))
def test_every_ablation_runs_and_outputs_a_dirichlet(name):
    m = GonioVibroNet(ABLATIONS[name]).eval()
    o = m(**inputs())
    assert o.prob.shape == (2, len(CLASSES), 64, 64) and o.vacuity.shape == (2, 64, 64)
    assert torch.allclose(o.prob.sum(1), torch.ones(2, 64, 64), atol=1e-5)
    assert (o.alpha >= 1).all() and (o.vacuity > 0).all() and (o.vacuity <= 1).all()


def test_streams_are_mit_b0_sized():
    n = count_parameters(GonioVibroNet(ABLATIONS["M3"]).enc_a)
    assert 3.0e6 < n < 3.8e6  # MiT-B0 encoder is ~3.3 M


def test_pass1_without_v_closes_stream_c():
    torch.manual_seed(0)
    m = GonioVibroNet(ABLATIONS["M3"]).eval()
    x = inputs(v=False)
    a = m(**x)
    b = m(**{**x, "v": torch.randn(2, 6, 64, 64)}, v_mask=torch.zeros(2))
    assert torch.allclose(a.prob, b.prob, atol=1e-5)  # V present but masked out = V absent
    assert (a.gates[1] == 0).all()
    c = m(**{**x, "v": torch.randn(2, 6, 64, 64)})
    assert not torch.allclose(a.prob, c.prob)


def test_film_sees_the_sun():
    torch.manual_seed(0)
    m = GonioVibroNet(ABLATIONS["M1"]).eval()
    for f in m.enc_b.films:
        torch.nn.init.normal_(f.mlp[-1].weight, std=0.1)
    x = inputs()
    assert not torch.allclose(m(**x).prob, m(**{**x, "sun": x["sun"] + 0.5}).prob)


def test_modality_dropout_only_in_training():
    m = GonioVibroNet(ABLATIONS["M3"])
    m.eval()
    x = inputs(b=8)
    assert torch.equal(m(**x).prob, m(**x).prob)


def test_evidential_loss_rewards_right_evidence_and_ignores_unlabelled():
    y = torch.tensor([[[1, IGNORE]]])
    good = torch.ones(1, 4, 1, 2); good[0, 1] = 30
    bad = torch.ones(1, 4, 1, 2); bad[0, 2] = 30
    assert evidential_loss(good, y, 5) < evidential_loss(bad, y, 5)
    assert torch.isclose(kl_to_uniform(torch.ones(1, 4, 1, 1)), torch.zeros(1, 1, 1), atol=1e-5).all()
    assert float(evidential_loss(torch.ones(1, 4, 1, 1), torch.full((1, 1, 1), IGNORE), 0)) == 0.0


def test_metrics():
    assert ece(np.array([0.9, 0.9]), np.array([1.0, 1.0])) == pytest.approx(0.1)
    t = np.array([[0, 1], [2, IGNORE]])
    p = np.eye(4)[[0, 1, 2, 0]].T.reshape(4, 2, 2)
    s = summarise([t.clip(0, 3)], [p], [np.full((2, 2), 0.1)], [t], CLASSES)
    assert s["accuracy"] == 1.0 and s["f1"]["wheat"] == 1.0
    prob = np.zeros((4, 4, 4)); prob[2] = 1
    assert abstain_cells(prob, np.full((4, 4), 0.9), 2, 0.5).all()
    assert not abstain_cells(prob, np.full((4, 4), 0.1), 2, 0.5).any()


def test_manifest_loads_backend_formats_and_puts_v_on_the_g_grid(tmp_path):
    m = write_scenes(tmp_path, n=2, size=96)
    scenes = D.load_manifest(m)
    assert scenes[0].g.shape == (96, 96, 13) and scenes[0].v.shape == (96, 96, 6)
    soil = scenes[0].labels == 0
    assert np.isnan(scenes[0].v[soil]).all() and np.isfinite(scenes[0].v[~soil]).all()  # same grid: exact
    assert scenes[1].origin_en[0] - scenes[0].origin_en[0] == pytest.approx(60, abs=1)


def test_v_from_a_clip_elsewhere_lands_in_the_right_cells(tmp_path):
    t = np.zeros((10, 10, 6), np.float32); t[2, 3] = 7.0
    np.savez(tmp_path / "v.npz", tensor=t, grid=np.array([0.0, 0.0, 0.1]), reference_lla=np.array([31.89, 73.27, 0.0]))
    # G grid starts 1 m west and 1 m north of the clip's reference, same 0.1 m cells
    lat_n = 31.89 + np.degrees(1.0 / D.R_EARTH)
    lon_w = 73.27 - np.degrees(1.0 / (D.R_EARTH * np.cos(np.radians(31.89))))
    out = D.v_on_grid(tmp_path / "v.npz", (lat_n, lon_w, 0.0), 0.0, 0.0, 0.1, (40, 40))
    r, c = np.argwhere(out[..., 0] == 7.0)[0]
    assert (r, c) == (12, 13)


def test_block_split_keeps_the_buffer(tmp_path):
    scenes = D.load_manifest(write_scenes(tmp_path, n=6, size=128, spacing_m=30))
    tiles = D.make_tiles(scenes, 32)
    train, val, test = D.block_split(scenes, tiles, folds=3, test_fold=0, block_m=10, buffer_m=20)
    assert test and train
    box = lambda t: t.box(scenes[t.scene])
    assert min(D._gap(box(a), box(b)) for a in train for b in test) >= 20
    assert min(D._gap(box(a), box(b)) for a in train for b in val) >= 20 if val else True
    assert not ({(t.scene, t.r, t.c) for t in train} & {(t.scene, t.r, t.c) for t in test})


def test_harness_trains_every_ablation_and_exports(tmp_path):
    T.main(["--synthetic", "--ablation", "all", "--folds", "3", "--fold", "0", "--epochs", "2", "--tile", "64",
            "--batch-size", "4", "--out", str(tmp_path)])
    table = json.loads((tmp_path / "ablation.json").read_text())
    assert set(table) == {"M0", "M1", "M2", "M3"}
    ts = torch.jit.load(str(tmp_path / "M3" / "fold0" / "model.ts"))
    prob, u = ts(torch.zeros(1, 3, 64, 64), torch.zeros(1, 10, 64, 64), torch.zeros(1, 6, 64, 64),
                 torch.zeros(1, 3), torch.zeros(1, 3), torch.zeros(1))
    assert prob.shape == (1, 4, 64, 64) and u.shape == (1, 64, 64)


def test_m3_learns_the_mimic_that_rgb_cannot_see(tmp_path):
    """Grass weed has wheat's nadir RGB in the synthetic scenes: M3 must separate them, M0 cannot."""
    scenes = D.load_manifest(write_scenes(tmp_path, n=3, size=128))
    tiles = D.make_tiles(scenes, 64, stride=32)
    norm = D.Norm.fit(scenes, tiles)
    res = {}
    for name in ("M0", "M3"):
        torch.manual_seed(0)
        m = GonioVibroNet(ABLATIONS[name])
        opt = torch.optim.AdamW(m.parameters(), lr=1e-3)
        rng = np.random.default_rng(0)
        for ep in range(6):
            m.train()
            for b in D.batches(scenes, tiles, norm, 6, rng=rng):
                t = T.to_torch(b, "cpu")
                loss = evidential_loss(T.forward(m, t).alpha, t["y"], ep, 3)
                opt.zero_grad(); loss.backward(); opt.step()
        res[name] = T.evaluate(m, scenes, tiles, norm, "cpu", 6, False)["f1"]["grass_weed"]
    assert res["M3"] > 0.6 and res["M3"] > res["M0"] + 0.2, res


def _g(path, lat=31.89, lon=73.27, zen=None):
    extra = {"sun_zenith_deg": np.array(zen)} if zen is not None else {}
    np.savez(path, tensor=np.zeros((100, 100, 13), np.float32), grid=np.array([0.05, -0.05, 0.1]),
             reference_lla=np.array([lat, lon, 0.0]), **extra)


def _ll(e, n, lat=31.89, lon=73.27):
    return [lon + np.degrees(e / (D.R_EARTH * np.cos(np.radians(lat)))), lat + np.degrees(n / D.R_EARTH)]


def test_labels_paint_polygons_holes_and_quadrats_in_order(tmp_path):
    from goniovibronet.labels import rasterize
    _g(tmp_path / "g.npz")
    sq = lambda a, b: [_ll(a, -a), _ll(b, -a), _ll(b, -b), _ll(a, -b), _ll(a, -a)]
    fc = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"class": "wheat"}, "geometry": {"type": "Polygon", "coordinates": [sq(1, 9), sq(4, 6)]}},
        {"type": "Feature", "properties": {"class": "grass_weed", "side_m": 1.0}, "geometry": {"type": "Point", "coordinates": _ll(2.0, -2.0)}},
        {"type": "Feature", "properties": {"class": 3, "radius_m": 0.3}, "geometry": {"type": "Point", "coordinates": _ll(8.0, -8.0)}},
    ]}
    lab = rasterize(tmp_path / "g.npz", fc)
    at = lambda e, n: lab[int(round((-0.05 - n) / 0.1)), int(round((e - 0.05) / 0.1))]
    assert at(0.45, -0.45) == IGNORE                  # outside everything
    assert at(3.05, -3.05) == 1 and at(5.05, -5.05) == IGNORE   # wheat, and the hole
    assert at(2.05, -2.05) == 2 and at(8.05, -8.05) == 3        # quadrats painted over the wheat


def test_manifest_from_backend_storage_trains(tmp_path):
    from goniovibronet.labels import build_manifest
    fl = tmp_path / "storage" / "flights" / "S-9"; (fl / "hover").mkdir(parents=True)
    _g(fl / "goniometry.npz", zen=40.0)
    np.savez(fl / "hover" / "c-vibrometry.npz", tensor=np.zeros((5, 5, 6), np.float32), grid=np.array([0.0, 0.0, 0.1]),
             reference_lla=np.array([31.89, 73.27, 0.0]))
    (tmp_path / "labels").mkdir()
    poly = [_ll(0, 0), _ll(10, 0), _ll(10, -10), _ll(0, -10), _ll(0, 0)]
    (tmp_path / "labels" / "S-9.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"class": "wheat"}, "geometry": {"type": "Polygon", "coordinates": [poly]}}]}))
    (tmp_path / "atm.csv").write_text("survey,kd,windMs\nS-9,0.25,3.1\n")
    out = tmp_path / "data" / "manifest.json"
    items = build_manifest(tmp_path / "storage", tmp_path / "labels", ["S-9"], out, tmp_path / "atm.csv")
    assert items[0]["sunElevationDeg"] == 50.0 and items[0]["kd"] == 0.25 and len(items[0]["v"]) == 1
    s = D.load_manifest(out)[0]
    assert (s.labels == 1).mean() > 0.9 and s.v is not None and s.sun[2] == pytest.approx(0.25)
