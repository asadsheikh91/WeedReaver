# Aligning WeedReaver with *Beyond Flat Orthomosaic* (F26-023)

What the paper commits us to, what the current code does instead, everything that has to change,
and the order to do it in.

---

## 1. The gap in one paragraph

Today a flight goes **upload → ODM `fast-orthophoto` → one flat GeoTIFF → (simulated) 3-class
segmentation → zones**. The paper's whole argument is that this flat orthomosaic *is the bug*: it
averages away the view-angle signal (Module 1, goniometry) and turns wind sway into blur
(Module 3, vibrometry). So the pipeline's centre of gravity moves from **"the orthomosaic"** to
**"the raw frames + camera poses + surface model + hover clips"**, and the orthomosaic becomes
just the backdrop the map is drawn on.

Worse, our ODM settings actively throw away what the paper needs:

| Current setting (`backend/app/pipeline/orthomosaic.py:146`) | Why it breaks the paper |
|---|---|
| `fast-orthophoto: True` | No dense cloud → no DSM `Z(x,y)`, no `ΔZ` channel, no Z-buffered ray casting |
| `sfm-algorithm: planar` | Assumes a flat scene; poses are fine but there is no surface |
| `optimize-disk-space: True` | Deletes the reconstruction (`opensfm/reconstruction.json`, undistorted images) after the run |
| Only the orthophoto is downloaded | Camera intrinsics/poses never reach our backend |

## 2. Timing — why the order matters

The pre-registered field season is **Dec 2026 – Mar 2027**, i.e. it starts now. Models can be
trained after the season; **raw data that was not captured correctly cannot be recovered**. So
the plan is front-loaded on *capture and storage*, and the neural network comes last.

---

## 3. Everything that has to change

### A. Flight / capture protocol (Android app + field SOP)

1. **Mapping-flight checklist** in the app before a survey is accepted:
   locked ISO, fixed 5500 K white balance, shutter ≥ 1/1600 s, 85/80 % overlap, altitude 10/15/25 m,
   18 % grey panel photographed, ArUco quadrats laid. Record these as survey metadata (and warn when
   EXIF contradicts them — `pipeline/exif.py` already parses EXIF).
2. **Hover-burst capture (Pass 2)**: 4–5 s 4K@60 fps video, stationary, at a given point. New
   upload type (video, not stills), tagged with GPS, altitude, timestamp.
3. **Pass-2 navigation**: reuse `ui/screens/RouteNavigate.kt` to walk/fly the operator to the
   *abstained cells* from Pass 1 instead of (or as well as) spray zones.
4. **Atmosphere log** per flight: wind bracket (calm / 1.5–3 / 3–5.5 m/s), cloud state (proxy for
   `k_d`). Manual entry first; `services/weather.py` can prefill.
5. **Ground-truth phenotyping forms** (for the validation protocol, §V-A): per plant —
   species, leaf angle θL, contact angle θc, stem diameter dₒ, EI, f₀ (240 fps video). The leaf-scan
   flow (`LeafScan`) is the natural place to bolt this on as an "experiment" mode.
6. **Quadrat annotation**: 60 ArUco quadrats with 1 mm ground labels — needs an ID per quadrat and a
   way to attach the annotated image.

### B. Backend data model (new Alembic migration `0003_…`)

| Change | Purpose |
|---|---|
| `Survey`: `kind` (`MAPPING` / `HOVER`), `parent_survey_id`, capture settings (iso, wb_k, shutter, overlap), `sun_zenith/azimuth`, `diffuse_fraction_kd`, `wind_bracket` | Two-pass flights + FiLM / gate inputs |
| `SurveyImage`: `captured_at`, `yaw/pitch/roll`, `media_type` (image/video), `duration_s`, `fps` | Solar geometry per frame, hover clips |
| New `Reconstruction` (survey_id, cameras key, reconstruction key, dsm key, dtm key, gsd) | Persist ODM outputs we now keep |
| New `FeatureTensor` (survey_id, kind `G`/`V`, storage key, grid res, channels, bbox) | The 12-ch G and 6-ch V rasters |
| `SurveySurface`: add `uncertainty` (vacuity *u*) channel and per-class evidence | Evidential output |
| `WeedClass`: keep CROP/GRASS/BROADLEAF, add `SOIL` (internal) — model is 4-class | Matches the Dirichlet head |
| `ZoneState`: add `ABSTAINED` (needs human / Pass-2) | Abstention routing |
| New `CalibrationPanel` / `Quadrat` / `PlantMeasurement` tables | Ground-truth protocol |

### C. Processing pipeline (`backend/app/pipeline/`)

Current stages: `Preparing → Photogrammetry → Segmentation → Zoning`. New:

```
Preparing → Reconstruction → Goniometry (G) → [Vibrometry (V), per hover clip] → Inference → Zoning/Abstention
```

1. **Reconstruction engine** (replaces `fast-orthophoto` path): ODM with `dsm: true`, `dtm: true`,
   no `fast-orthophoto`, no `optimize-disk-space`, `sfm-algorithm: incremental`; download
   orthophoto **and** `opensfm/reconstruction.json` (poses + intrinsics), `odm_dem/dsm.tif`,
   `odm_dem/dtm.tif`. Keep the old engine selectable for the M0 baseline.
2. **Radiometry**: linearise RGB (or use DNG if the drone can shoot it), normalise by the grey
   panel. Fails loudly if the panel is missing.
3. **Solar ephemeris**: sun vector s(θs, φs) per frame from EXIF time + GPS (`pvlib` or a 30-line
   NOAA formula).
4. **Goniometry module** (new `app/analysis/goniometry.py`): for each grid point P=(x,y,Z) project
   into every camera, Z-buffer occlusion test, compute θv, γ, α; aggregate Inadir, Ihot (Gaussian
   σγ=8°), Ispec, DAI_G, DAI_BG, σ²_G, ΔZ → `G(x,y) ∈ R¹²`. **Vectorised NumPy/PyTorch on GPU**.
5. **Vibrometry module** (new `app/analysis/vibrometry.py`): ArUco + bare-soil (ExG<0.05) RANSAC
   homography → ECC refinement (OpenCV `findTransformECC`) → RAFT optical flow (torchvision ships
   `raft_large`) → velocity → Welch PSD 0.5–8 Hz → f_max, f_c, H_s, Ã (Eq. 8), Φ (Eq. 9), η_flow →
   `V(x,y) ∈ R⁶`, georeferenced into the field frame.
6. **Inference engine** (`ModelSegmentationEngine`, already stubbed in `segmentation.py`): loads
   GonioVibroNet; runs with V missing (Pass 1) or present (Pass 2). Outputs class evidence +
   vacuity. Simulated engine must emit the same shape so the apps keep working without a model.
7. **Abstention → zones** (`analysis/zones.py`): cells with weed cover > 6 % **and** u > τ_abs
   become `ABSTAINED` cells, not spray zones; they seed the Pass-2 hover plan.
8. **Pass-2 merge**: when a HOVER survey linked to a MAPPING survey finishes, re-run inference only
   over its footprint and re-zone.
9. New deps: `opencv-contrib-python` (ArUco, ECC), `torch`/`torchvision` (RAFT, model), `scipy`
   (Welch), `pvlib` (sun). Worker image needs a GPU variant; API image stays light.

### D. Model / ML (new `ml/` folder, separate from the API)

1. Dataset builder: G, V tensors + quadrat labels → tiles.
2. GonioVibroNet: 3 × SegFormer MiT-B0 stems (A: Inadir, B: G\nadir with solar FiLM, C: V),
   atmosphere reliability gate (Eq. 10), modality dropout p=0.25 on C, Dirichlet evidential head
   (Sensoy loss). Export to TorchScript/ONNX for the worker.
3. Ablations M0 (2D ortho RGB) / M1 (+G) / M2 (+V) / M3 (full) — this is the paper's central
   result, so the harness must be reproducible.
4. **Spatial block cross-validation with ≥ 20 m buffers** between train/val/test.
5. Metrics: per-class F1 (esp. P. minor in chatta), calibration (ECE), coverage-vs-risk curve for
   abstention, FFT f₀ vs. 240 fps ground truth R².

### E. Web dashboard (`web/`)

1. Flight page: capture-protocol compliance, sun geometry, kd/wind, reconstruction artifacts.
2. Map layers: G channels (DAI_G, DAI_BG, ΔZ), V channels (Φ, Ã, f_c), uncertainty *u*,
   abstained cells — toggleable over the ortho.
3. Pass-2 planner: list of abstained cells → export hover waypoints (KML / DJI waypoint) → send to
   the phone.
4. Review queue: abstained cells join the existing leaf-scan review flow.
5. Research view: ablation results table, ground-truth vs. UAV f₀ scatter.

### F. Android app (`app/`)

Capture checklist (A1), hover clip capture/upload (A2), Pass-2 navigation (A3), atmosphere log
(A4), phenotyping/quadrat forms (A5–6), `ABSTAINED` zone rendering in `ui/map/Overlays.kt`,
Room schema bump + sync contract (`SyncContractTest` must be updated).

### G. Docs / ops

README pipeline section, `.env.example` (new engines, GPU, τ_abs), storage budget (raw frames +
reconstruction + 4K clips ≈ 5–10× today per flight), retention policy.

---

## 4. Recommended approach

**Extend, don't rewrite.** The engine contracts in `pipeline/base.py` were designed for exactly
this kind of swap. Keep the API, sync, zones, treatments, apps; insert new stages behind them.

Phases:

| Phase | When | Deliverable | Why first |
|---|---|---|---|
| **0. Capture-ready** | Now, before W1 (15–22 DAS) | ODM keeps reconstruction + DSM/DTM; raw frames retained; capture-settings + atmosphere fields; app checklist; hover-video upload; quadrat/plant forms | Data from this season is irreplaceable |
| **1. Goniometry** | Dec–Jan | Sun ephemeris, radiometric norm, back-projection → G tensor stored + visible on web as layers | Zero extra flight time, works on every mapping flight |
| **2. Vibrometry** | Jan | Hover pipeline → V tensor; Pass-2 planner + phone navigation | Needs Phase 1's abstention list to target hovers (until the model exists, use a heuristic: high σ²_G / ambiguous DAI) |
| **3. GonioVibroNet** | Feb–Mar (as labels arrive) | `ml/` training, ablations M0–M3, block CV, evidential head; plug into `ModelSegmentationEngine` | Needs labelled data from 0–2 |
| **4. Abstention in product** | Mar | `ABSTAINED` state end-to-end in API, web, phone, sync | Small once 3 exists; simulator can fake it earlier for UI work |

Key design choices:

- **Grid resolution**: the paper says 5 mm. 4 ha at 5 mm is 1.6 × 10⁹ points per flight — too much.
  Compute G on a **2–5 cm grid** field-wide and at 5 mm only inside quadrats/abstained cells. Say so
  in the paper's methods or the "~4 min/4 ha" claim won't hold.
- **Keep M0 runnable forever**: the old flat-ortho engine is the baseline the paper beats.
- **Simulator parity**: every new tensor/output gets a simulated version so the demo, tests (70
  today) and apps keep working without a GPU or trained model.
- **GPU only in the worker**: API container stays CPU; a `worker-gpu` compose service runs
  reconstruction/G/V/inference.

## 5. Risks to raise with the supervisor

- Camera must allow **manual exposure + fixed WB**; DJI auto modes break Module 1. Verify the actual
  drone (survey default says Mavic 3M) and whether DNG is available.
- 4K@60 fps hover needs a drone that records it; check sensor/storage.
- ODM full reconstruction is ~3–5× slower than `fast-orthophoto` — size the processing node.
- Weather may not give all three regimes in the season; log it so results are honestly stratified.
- Several claims (e.g. Eq. 3 "proves strictly", wind-speed invariance) are theoretical until the
  pre-registered tests run — keep the app's language ("abstained", "low confidence") conservative.
