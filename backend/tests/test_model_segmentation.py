"""ModelSegmentationEngine: G (and V) from storage -> TorchScript model -> RasterSurface in the field frame."""

from __future__ import annotations

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from app.core.config import get_settings  # noqa: E402
from app.domain import geo  # noqa: E402
from app.pipeline import goniometry_step, hover  # noqa: E402
from app.pipeline.base import PipelineError, SegmentationInputs  # noqa: E402
from app.pipeline.segmentation import ModelSegmentationEngine  # noqa: E402
from app.services.storage import get_storage  # noqa: E402


class Fake(torch.nn.Module):
    """Grass where normalised nadir red > 0, broadleaf where V channel 0 > 0; vacuity 0.2,
    0.9 on the wheat/soil side so abstention shows up in conf."""

    def forward(self, rgb, g, v, sun, atm, v_mask):
        grass = (rgb[:, 0] > 0).float()
        broad = (v[:, 0] > 0).float() * (1 - grass)
        wheat = 1 - grass - broad
        prob = torch.stack([wheat * 0, wheat, grass, broad], 1)
        return prob, 0.2 + 0.7 * wheat


def write_model(tmp_path):
    path = tmp_path / "model.ts"
    ex = (torch.zeros(1, 3, 16, 16), torch.zeros(1, 10, 16, 16), torch.zeros(1, 6, 16, 16), torch.zeros(1, 3), torch.zeros(1, 3), torch.ones(1))
    torch.jit.trace(Fake(), ex).save(str(path))
    zeros13, ones13 = [0.0] * 13, [1.0] * 13
    torch.save({"norm": {"g_mean": zeros13, "g_std": ones13, "v_mean": [0.0] * 6, "v_std": [1.0] * 6},
                "tile": 16, "ablation": "M3"}, tmp_path / "model.pt")
    return path


def inputs(survey="S-TEST", lat=31.89, lon=73.27):
    return SegmentationInputs(survey_id=survey, field_id="F", role="PRE", boundary=[(0, 0), (10, 0), (10, 10), (0, 10)],
                              gate=(0, 0), anchor_lat=lat, anchor_lon=lon, seed=0, orthomosaic=None, workdir=None,
                              goniometry={"sun": {"zenithDeg": 50.0}})


def test_model_engine_places_g_and_v_predictions_in_the_field_frame(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "segmentation_model_path", write_model(tmp_path))
    st = get_storage()
    # G reference 5 m east / 3 m south of the field anchor; 0.1 m cells, NW cell centre at ENU (0.05, -0.05)
    lat0, lon0 = geo.to_latlon(31.89, 73.27, (5.0, 3.0))
    g = np.full((40, 30, 13), -1.0, np.float32)
    g[10, 20, 0] = 1.0                      # grass at ENU (2.05, -1.05)
    g[0, 0] = np.nan                        # unseen cell
    gp = st.path(goniometry_step.storage_key("S-TEST")); gp.parent.mkdir(parents=True, exist_ok=True)
    np.savez(gp, tensor=g, grid=np.array([0.05, -0.05, 0.1]),
             reference_lla=np.array([lat0, lon0, 0.0]))
    v = np.full((5, 5, 6), -1.0, np.float32); v[2, 2, 0] = 1.0   # broadleaf at the clip's (0, 0) = G ENU (1.05, -2.05)
    vp = st.path(hover.storage_key("S-TEST", "c1")); vp.parent.mkdir(parents=True, exist_ok=True)
    np.savez(vp, tensor=v, grid=np.array([-0.2, 0.2, 0.1]), reference_lla=np.array(geo.to_latlon(31.89, 73.27, (6.05, 5.05)) + (0.0,)))

    seen = []
    res = ModelSegmentationEngine().segment(inputs(), seen.append)
    s = res.surface
    assert res.model_version == "goniovibronet M3" and seen[-1] == pytest.approx(1.0)
    pt = lambda x, y: (np.array([x]), np.array([y]))
    assert s.values(*pt(5 + 2.05, 3 + 1.05))[0] == 1.0 and s.classes(*pt(5 + 2.05, 3 + 1.05))[0] == 1   # grass
    assert s.classes(*pt(5 + 1.05, 3 + 2.05))[0] == 2                                                  # broadleaf from V
    assert s.values(*pt(5 + 0.55, 3 + 0.55))[0] == 0.0 and s.confidence(*pt(5 + 0.55, 3 + 0.55))[0] == pytest.approx(0.1)
    assert s.confidence(*pt(5 + 2.05, 3 + 1.05))[0] == pytest.approx(0.8)
    assert s.confidence(*pt(5.05, 3.05))[0] == 0.0                                                     # unseen: no evidence


def test_model_engine_explains_a_missing_g(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "segmentation_model_path", write_model(tmp_path))
    i = inputs("S-NONE"); i.goniometry = {"skipped": "no reconstruction"}
    with pytest.raises(PipelineError, match="no reconstruction"):
        ModelSegmentationEngine().segment(i, lambda p: None)
