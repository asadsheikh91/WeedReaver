"""Training and the M0-M3 ablation harness.

    python -m goniovibronet.train --manifest data/manifest.json --ablation M3 --fold 0 --out runs/
    python -m goniovibronet.train --manifest data/manifest.json --ablation all --folds 5 --out runs/
    python -m goniovibronet.train --synthetic --ablation all --epochs 3 --out runs/dry   # harness check

Every run writes runs/<ablation>/fold<k>/: model.pt (weights + config + normalisation),
metrics.json (test fold: per-class F1, ECE, AURC, coverage-risk), and model.ts (TorchScript the
backend worker can load without this package). `--ablation all` also writes ablation.json, the
table of section 5.4 averaged over folds.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import time
from pathlib import Path

import numpy as np
import torch

from . import data as D
from .losses import evidential_loss
from .metrics import summarise
from .model import ABLATIONS, CLASSES, GonioVibroNet


def to_torch(b: dict, device) -> dict:
    return {k: torch.from_numpy(v).to(device) for k, v in b.items()}


def forward(model: GonioVibroNet, b: dict):
    cfg = model.cfg
    return model(b["rgb"], g=b["g"] if cfg.use_g else None, v=b["v"] if cfg.use_v else None,
                 sun=b["sun"], atm=b["atm"], v_mask=b["v_mask"] if cfg.use_v else None)


@torch.no_grad()
def evaluate(model, scenes, tiles, norm, device, batch_size, ortho_for_rgb) -> dict:
    model.eval()
    preds, probs, vacs, ys = [], [], [], []
    for b in D.batches(scenes, tiles, norm, batch_size, ortho_for_rgb=ortho_for_rgb):
        t = to_torch(b, device)
        out = forward(model, t)
        p = out.prob.cpu().numpy()
        preds += list(p.argmax(1)); probs += list(p); vacs += list(out.vacuity.cpu().numpy()); ys += list(b["y"])
    return summarise(preds, probs, vacs, ys, CLASSES) if ys else {}


class Traced(torch.nn.Module):
    """Fixed-signature wrapper for TorchScript: always takes every input, returns (prob, vacuity)."""

    def __init__(self, m: GonioVibroNet):
        super().__init__()
        self.m = m

    def forward(self, rgb, g, v, sun, atm, v_mask):
        cfg = self.m.cfg
        o = self.m(rgb, g=g if cfg.use_g else None, v=v if cfg.use_v else None, sun=sun, atm=atm,
                   v_mask=v_mask if cfg.use_v else None)
        return o.prob, o.vacuity


def run(scenes, ablation: str, folds: int, fold: int, out: Path, epochs: int, batch_size: int, tile: int,
        lr: float, buffer_m: float, block_m: float, seed: int, device: str) -> dict:
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    cfg = ABLATIONS[ablation]
    ortho_for_rgb = ablation == "M0"
    tiles = D.make_tiles(scenes, tile)
    train, val, test = D.block_split(scenes, tiles, folds, fold, block_m=block_m, buffer_m=buffer_m, seed=seed)
    if not train or not test:
        raise SystemExit(f"fold {fold}: {len(train)} train / {len(test)} test tiles after the {buffer_m} m buffer; "
                         "use fewer folds, smaller blocks or more data")
    norm = D.Norm.fit(scenes, train)
    model = GonioVibroNet(cfg).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=max(1, epochs * -(-len(train) // batch_size)))
    counts = np.bincount(np.concatenate([scenes[t.scene].labels[t.r:t.r + t.size, t.c:t.c + t.size].ravel() for t in train]),
                         minlength=256)[: len(CLASSES)].astype(float)
    weight = torch.tensor(np.where(counts > 0, (counts.sum() / np.maximum(counts, 1)) ** 0.5, 0.0), dtype=torch.float32)
    weight = weight / weight[weight > 0].mean()
    best, best_state, history = -1.0, None, []
    for ep in range(epochs):
        model.train()
        t0, tot, n = time.time(), 0.0, 0
        for b in D.batches(scenes, train, norm, batch_size, rng=rng, augment=True, ortho_for_rgb=ortho_for_rgb):
            t = to_torch(b, device)
            loss = evidential_loss(forward(model, t).alpha, t["y"], ep, anneal_epochs=max(1, epochs // 2), class_weight=weight)
            opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step(); sched.step()
            tot += float(loss) * len(b["y"]); n += len(b["y"])
        vm = evaluate(model, scenes, val or train, norm, device, batch_size, ortho_for_rgb)
        history.append({"epoch": ep, "loss": round(tot / max(n, 1), 4), "valMacroF1": vm.get("macroF1"), "s": round(time.time() - t0, 1)})
        print(f"[{ablation} f{fold}] epoch {ep}: loss {history[-1]['loss']}  val macroF1 {vm.get('macroF1')}", flush=True)
        if vm.get("macroF1", 0) >= best:
            best, best_state = vm.get("macroF1", 0), {k: v.detach().clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    metrics = evaluate(model, scenes, test, norm, device, batch_size, ortho_for_rgb)
    metrics.update(ablation=ablation, fold=fold, tiles={"train": len(train), "val": len(val), "test": len(test)},
                   bufferM=buffer_m, history=history)
    d = out / ablation / f"fold{fold}"
    d.mkdir(parents=True, exist_ok=True)
    torch.save({"state": model.state_dict(), "config": dataclasses.asdict(cfg), "ablation": ablation,
                "norm": norm.to_json(), "classes": CLASSES, "tile": tile}, d / "model.pt")
    (d / "metrics.json").write_text(json.dumps(metrics, indent=1))
    export(model.cpu(), d / "model.ts", tile)
    return metrics


def export(model: GonioVibroNet, path: Path, tile: int) -> None:
    model.eval()
    ex = (torch.zeros(1, 3, tile, tile), torch.zeros(1, 10, tile, tile), torch.zeros(1, 6, tile, tile),
          torch.zeros(1, 3), torch.zeros(1, 3), torch.ones(1))
    with torch.no_grad():
        torch.jit.trace(Traced(model), ex, check_trace=False).save(str(path))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", type=Path)
    ap.add_argument("--synthetic", action="store_true", help="generate synthetic scenes (harness check only)")
    ap.add_argument("--ablation", default="M3", choices=[*ABLATIONS, "all"])
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--fold", type=int, default=None, help="one fold; default all")
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--tile", type=int, default=128)
    ap.add_argument("--lr", type=float, default=6e-4)
    ap.add_argument("--buffer-m", type=float, default=20.0)
    ap.add_argument("--block-m", type=float, default=40.0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.synthetic:
        from .synthetic import write_scenes
        a.manifest = write_scenes(a.out / "synthetic", n=2 * a.folds + 2, spacing_m=a.block_m + a.buffer_m + 10)
    if not a.manifest:
        ap.error("--manifest or --synthetic")
    scenes = D.load_manifest(a.manifest)
    ablations = list(ABLATIONS) if a.ablation == "all" else [a.ablation]
    folds = range(a.folds) if a.fold is None else [a.fold]
    table = {}
    for ab in ablations:
        ms = [run(scenes, ab, a.folds, k, a.out, a.epochs, a.batch_size, a.tile, a.lr, a.buffer_m, a.block_m, a.seed, a.device)
              for k in folds]
        keys = ("macroF1", "accuracy", "ece", "aurc")
        table[ab] = {k: round(float(np.mean([m[k] for m in ms if m.get(k) is not None])), 4) for k in keys}
        table[ab]["f1"] = {c: round(float(np.mean([m["f1"][c] for m in ms])), 4) for c in CLASSES}
        table[ab]["folds"] = len(ms)
    (a.out / "ablation.json").write_text(json.dumps(table, indent=1))
    print(json.dumps(table, indent=1))


if __name__ == "__main__":
    main()
