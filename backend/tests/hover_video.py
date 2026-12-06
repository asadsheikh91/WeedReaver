"""A synthetic nadir hover clip: wheat leaves swaying together (honami at 2.85 Hz) with a patch of
compliant, out-of-phase grass mimics (1.55 Hz, random phase, larger sway), over soil, with a
slow hover drift the stabiliser must remove."""

from __future__ import annotations

from pathlib import Path

import numpy as np


def write_clip(path: Path, w=640, h=360, fps=30, seconds=5.0, patch=(260, 140, 380, 220), drift_px=3.0, seed=0) -> dict:
    import cv2

    rng = np.random.default_rng(seed)
    soil = (rng.uniform(70, 110, (h, w, 1)) * np.array([1.0, 0.85, 0.65])).astype(np.uint8)
    clods = rng.uniform(0, 1, (h, w)) > 0.985
    soil[clods] = (150, 130, 100)  # bright clods: texture for the stabiliser
    soil = cv2.GaussianBlur(soil, (3, 3), 0)
    leaves = []
    for _ in range(1400):
        x, y = rng.uniform(5, w - 5), rng.uniform(5, h - 5)
        px0, py0, px1, py1 = patch
        weed = px0 <= x <= px1 and py0 <= y <= py1
        leaves.append((x, y, weed, rng.uniform(0, 2 * np.pi), rng.uniform(0.85, 1.15)))
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    n = int(fps * seconds)
    for k in range(n):
        t = k / fps
        frame = soil.copy()
        for x, y, weed, ph, amp in leaves:
            dx = (5.0 * amp * np.sin(2 * np.pi * 1.55 * t + ph)) if weed else (2.0 * amp * np.sin(2 * np.pi * 2.85 * t))
            g = (40, 170, 60) if not weed else (70, 180, 70)
            cv2.line(frame, (int(x + dx), int(y - 6)), (int(x + dx / 2), int(y + 6)), g[::-1], 2, cv2.LINE_AA)
        M = np.float32([[1, 0, drift_px * np.sin(2 * np.pi * 0.2 * t)], [0, 1, drift_px * np.cos(2 * np.pi * 0.15 * t)]])
        frame = cv2.warpAffine(frame, M, (w, h), borderMode=cv2.BORDER_REFLECT)
        out.write(frame)
    out.release()
    return {"w": w, "h": h, "fps": fps, "patch": patch}
