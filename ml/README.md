# ml/: GonioVibroNet

The segmentation network from *Beyond Flat Orthomosaic*, section 4.3, and the M0–M3 ablation harness from section 5.4. It lives apart from the API: the backend only loads the exported `model.ts`.

```
python -m venv .venv
.venv\Scripts\pip install --index-url https://download.pytorch.org/whl/cpu torch   # or the CUDA build
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m pytest
```

- `goniovibronet/model.py`: three MiT-B0 streams (nadir RGB; the other 10 G channels with solar FiLM; V), the atmosphere gate, V dropout (p = 0.25), the SegFormer decoder and the Dirichlet evidential head (K = 4, vacuity u).
- `goniovibronet/data.py`: reads the backend's `goniometry.npz` / `*-vibrometry.npz` and a label raster on the G grid. It puts V onto the G grid and does spatial block cross-validation with a ≥ 20 m buffer.
- `goniovibronet/losses.py`: the Sensoy evidential loss, with the KL term ramped up over training.
- `goniovibronet/metrics.py`: per-class F1, ECE, coverage–risk / AURC, and the abstention rule (weed cover > 6 % and u > τ).
- `goniovibronet/train.py`: the CLI. `--ablation all` writes `ablation.json`, the paper's table averaged over folds.

```
python -m goniovibronet.train --synthetic --ablation all --epochs 3 --out runs/dry      # checks the harness
python -m goniovibronet.train --manifest data/manifest.json --ablation all --out runs/  # real data
```

The manifest format is described at the top of `data.py`. The synthetic scenes only check that the code learns what it is fed. They say nothing about real wheat.
