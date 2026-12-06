"""Module 3 of Beyond Flat Orthomosaic: the wind-invariant vibrometric tensor V(x, y).

A 4-5 s hover clip is stabilised, turned into a dense displacement field u(x, y, t), and each
cell's sway is described in the frequency domain (paper Algorithm 1, stage 2, Eqs. 8-9):

    f_max   dominant frequency of the velocity PSD (0.5-8 Hz)
    f_c     spectral centroid
    H_s     normalised spectral entropy (0 = one pure tone, 1 = white)
    A~      RMS sway / median RMS sway of the surrounding ~2 x 2 m canopy  (Eq. 8)
    Phi     magnitude-squared coherence with the annular neighbourhood ring at the canopy's
            dominant frequency f_0,Omega                                    (Eq. 9)
    eta     flow directional anisotropy (lambda1 - lambda2) / (lambda1 + lambda2)

The spectral part is pure NumPy and works on any displacement field. Stabilisation and optical
flow need OpenCV (`pip install opencv-contrib-python-headless`); RAFT is used when torchvision is
installed and asked for, otherwise Farneback.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

CHANNELS = ("f_max", "f_c", "h_s", "compliance", "coherence", "eta_flow")


# ----------------------------------------------------------------------------- spectra

def _segments(n: int, nperseg: int, overlap: float) -> list[int]:
    step = max(1, int(nperseg * (1 - overlap)))
    starts = list(range(0, n - nperseg + 1, step))
    return starts or [0]


def welch_cross(x: np.ndarray, y: np.ndarray, fs: float, nperseg: int, overlap: float = 0.5):
    """Welch (cross-)spectral density along axis 0 with a Hann window.

    x, y: (T, ...). Returns frequencies and S_xy (F, ...) complex; S_xx when y is x."""
    t = x.shape[0]
    nperseg = min(nperseg, t)
    win = np.hanning(nperseg).reshape((-1,) + (1,) * (x.ndim - 1))
    scale = 1.0 / (fs * float((win ** 2).sum()))
    acc = None
    starts = _segments(t, nperseg, overlap)
    for s0 in starts:
        xs = x[s0:s0 + nperseg]
        xs = (xs - xs.mean(axis=0)) * win
        fx = np.fft.rfft(xs, axis=0)
        if y is x:
            fy = fx
        else:
            ys = y[s0:s0 + nperseg]
            fy = np.fft.rfft((ys - ys.mean(axis=0)) * win, axis=0)
        p = np.conj(fx) * fy * scale
        acc = p if acc is None else acc + p
    freqs = np.fft.rfftfreq(nperseg, 1.0 / fs)
    return freqs, acc / len(starts)


def dominant_axis_signal(u: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(T, H, W, 2) displacement -> (T, H, W) signal along each cell's main sway axis, plus
    the anisotropy (lambda1 - lambda2) / (lambda1 + lambda2) of that sway."""
    d = u - u.mean(axis=0, keepdims=True)
    cxx = (d[..., 0] ** 2).mean(0)
    cyy = (d[..., 1] ** 2).mean(0)
    cxy = (d[..., 0] * d[..., 1]).mean(0)
    tr = cxx + cyy
    disc = np.sqrt(np.maximum(((cxx - cyy) / 2) ** 2 + cxy ** 2, 0))
    l1, l2 = tr / 2 + disc, tr / 2 - disc
    ang = 0.5 * np.arctan2(2 * cxy, cxx - cyy)
    sig = d[..., 0] * np.cos(ang) + d[..., 1] * np.sin(ang)
    eta = np.where(tr > 0, (l1 - l2) / np.maximum(l1 + l2, 1e-12), 0.0)
    return sig, eta


def _box_median(a: np.ndarray, win: int) -> np.ndarray:
    """Median over win x win blocks, broadcast back to every cell (a coarse 2 x 2 m median)."""
    h, w = a.shape
    out = np.empty_like(a)
    for r in range(0, h, win):
        for c in range(0, w, win):
            blk = a[r:r + win, c:c + win]
            out[r:r + win, c:c + win] = np.nanmedian(blk) if np.isfinite(blk).any() else np.nan
    return out


def _ring_kernel(r_in: float, r_out: float) -> np.ndarray:
    R = int(np.ceil(r_out))
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1]
    rr = np.hypot(yy, xx)
    k = ((rr >= r_in) & (rr <= r_out)).astype(np.float64)
    return k / max(k.sum(), 1.0)


def _convolve_same(stack: np.ndarray, kernel: np.ndarray) -> np.ndarray:
    """2-D 'same' convolution of every frame of (T, H, W) via FFT (edges zero-padded)."""
    t, h, w = stack.shape
    kh, kw = kernel.shape
    fh, fw = h + kh - 1, w + kw - 1
    fk = np.fft.rfft2(kernel, s=(fh, fw))
    out = np.fft.irfft2(np.fft.rfft2(stack, s=(fh, fw)) * fk, s=(fh, fw))
    oy, ox = kh // 2, kw // 2
    return out[:, oy:oy + h, ox:ox + w]


@dataclass
class VibrometryResult:
    tensor: np.ndarray  # (H, W, 6) float32
    canopy_f0: float  # f_0,Omega: the canopy's dominant frequency, Hz
    channels: tuple[str, ...] = CHANNELS
    meta: dict = field(default_factory=dict)


def vibrometric_tensor(
    u: np.ndarray,
    fps: float,
    cell_m: float,
    band: tuple[float, float] = (0.5, 8.0),
    median_window_m: float = 2.0,
    ring_m: tuple[float, float] = (0.30, 0.50),
    nperseg_s: float = 2.0,
    psd_smooth_cells: int = 3,
) -> VibrometryResult:
    """V(x, y) from a stabilised displacement field u (T, H, W, 2) in pixels or metres, sampled
    on cells of `cell_m` metres. Units of u cancel out: every output is a ratio or a frequency."""
    if u.ndim != 4 or u.shape[-1] != 2:
        raise ValueError("u must be (T, H, W, 2)")
    t, h, w, _ = u.shape
    if t / fps < 2.0:
        raise ValueError(f"clip too short for 0.5 Hz: {t / fps:.1f} s (need >= 2 s, paper uses 4-5 s)")

    sig, eta = dominant_axis_signal(u)
    vel = np.diff(sig, axis=0) * fps  # paper: PSD of velocity, not displacement
    nper = int(round(nperseg_s * fps))
    freqs, pxx = welch_cross(vel, vel, fps, nper)
    pxx = pxx.real
    inb = (freqs >= band[0]) & (freqs <= band[1])
    fb, pb = freqs[inb], pxx[inb]
    if psd_smooth_cells > 1:
        # Per-cell velocity spectra from a few Welch segments are noisy (velocity weights noise by f);
        # averaging the PSD over a small neighbourhood steadies the peak without mixing plants.
        k = np.ones((psd_smooth_cells, psd_smooth_cells)) / psd_smooth_cells ** 2
        pb = np.maximum(_convolve_same(pb, k), 0.0)
    total = pb.sum(axis=0)
    pn = pb / np.maximum(total, 1e-20)

    f_max = fb[np.argmax(pb, axis=0)]
    f_c = (fb[:, None, None] * pn).sum(axis=0)
    h_s = -(pn * np.log(np.maximum(pn, 1e-20))).sum(axis=0) / np.log(len(fb))

    # Eq. 8: compliance relative to the surrounding canopy.
    rms = np.sqrt((np.linalg.norm(u - u.mean(0, keepdims=True), axis=-1) ** 2).mean(axis=0))
    win = max(1, int(round(median_window_m / cell_m)))
    comp = rms / (_box_median(rms, win) + 1e-9)

    # Eq. 9: coherence with the ring neighbourhood at the canopy's dominant frequency.
    canopy_psd = np.median(pb.reshape(len(fb), -1), axis=1)
    f0 = float(fb[int(np.argmax(canopy_psd))])
    ring = _ring_kernel(ring_m[0] / cell_m, ring_m[1] / cell_m)
    ring_sig = _convolve_same(vel, ring)
    _, sxy = welch_cross(vel, ring_sig, fps, nper)
    _, syy = welch_cross(ring_sig, ring_sig, fps, nper)
    k0 = int(np.argmin(np.abs(freqs - f0)))
    coh = np.abs(sxy[k0]) ** 2 / np.maximum(pxx[k0] * syy[k0].real, 1e-20)
    coh = np.clip(coh, 0.0, 1.0)

    V = np.stack([f_max, f_c, h_s, comp, coh, eta], axis=-1).astype(np.float32)
    return VibrometryResult(
        tensor=V, canopy_f0=f0,
        meta={"frames": t, "fps": fps, "cellM": cell_m, "segments": len(_segments(t - 1, min(nper, t - 1), 0.5)),
              "band": list(band)},
    )


# ----------------------------------------------------------------------------- video -> u

def _plausible(H: np.ndarray, w: int, h: int, max_shift: float = 0.1, max_scale: float = 0.08) -> bool:
    """A hovering drone drifts a little: a homography far from identity is a bad fit, not motion."""
    if H is None or not np.all(np.isfinite(H)):
        return False
    A = H[:2, :2] / H[2, 2]
    s = np.sqrt(abs(np.linalg.det(A)))
    return abs(s - 1) < max_scale and abs(H[0, 2]) < max_shift * w and abs(H[1, 2]) < max_shift * h         and abs(H[2, 0]) < 1e-3 and abs(H[2, 1]) < 1e-3


def _residual(ref: np.ndarray, g: np.ndarray, W: np.ndarray, mask8: np.ndarray | None) -> float:
    import cv2

    warped = cv2.warpPerspective(g, W, ref.shape[::-1], flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                 borderMode=cv2.BORDER_REFLECT)
    d = np.abs(warped.astype(np.float32) - ref.astype(np.float32))
    return float(d[mask8 > 0].mean() if mask8 is not None and (mask8 > 0).any() else d.mean())


def stabilise(frames: list[np.ndarray], static_mask: np.ndarray | None = None, ecc: bool = True) -> list[np.ndarray]:
    """Removes hover drift, warping every frame onto frame 0.

    Corners on the static mask (ArUco corners, bare soil with ExG < 0.05) are tracked with
    pyramidal Lucas-Kanade and fitted with a RANSAC homography; ECC then refines it on the same
    mask. A fit that is implausible for a hover (or has too few inliers) is not trusted: the
    frame keeps the last good homography. Swaying leaves must not be used, or the canopy's own
    motion would be "stabilised" away."""
    import cv2

    def gray(f: np.ndarray) -> np.ndarray:
        return cv2.cvtColor(f, cv2.COLOR_RGB2GRAY) if f.ndim == 3 else f

    ref = gray(frames[0])
    h, w = ref.shape
    mask8 = None if static_mask is None else static_mask.astype(np.uint8) * 255
    pts0 = cv2.goodFeaturesToTrack(ref, maxCorners=1500, qualityLevel=0.005, minDistance=6, mask=mask8, blockSize=5)
    out = [frames[0]]
    last = np.eye(3, dtype=np.float32)  # maps the current frame onto the reference
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-5)
    for f in frames[1:]:
        g = gray(f)
        H = None
        if pts0 is not None and len(pts0) >= 12:
            pts1, st, _ = cv2.calcOpticalFlowPyrLK(ref, g, pts0, None, winSize=(21, 21), maxLevel=3)
            ok = st.ravel() == 1
            if ok.sum() >= 12:
                Hm, inl = cv2.findHomography(pts1[ok], pts0[ok], cv2.RANSAC, 1.5)
                if Hm is not None and inl is not None and inl.sum() >= max(12, 0.3 * ok.sum()) and _plausible(Hm, w, h):
                    H = Hm.astype(np.float32)
        H = last if H is None else H
        W = np.linalg.inv(H).astype(np.float32)  # ECC estimates reference -> frame
        if ecc:
            try:
                _, We = cv2.findTransformECC(ref, g, W.copy(), cv2.MOTION_HOMOGRAPHY, crit, mask8, 5)
                # Keep ECC only where it fits the static area better than the tracked fit did.
                if _plausible(np.linalg.inv(We), w, h) and _residual(ref, g, We, mask8) < _residual(ref, g, W, mask8):
                    W = We
            except cv2.error:
                pass  # keep the tracked homography
        last = np.linalg.inv(W).astype(np.float32)
        out.append(cv2.warpPerspective(f, W, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                       borderMode=cv2.BORDER_REFLECT))
    return out


def displacement_field(frames: list[np.ndarray], block: int = 8, method: str = "farneback") -> np.ndarray:
    """Dense displacement of every frame relative to frame 0, pooled into block x block cells.
    Returns (T, H/block, W/block, 2) in pixels."""
    import cv2

    gray = [cv2.cvtColor(f, cv2.COLOR_RGB2GRAY) if f.ndim == 3 else f for f in frames]
    flows = []
    if method == "raft":
        flows = _raft(frames)
    else:
        for g in gray:
            # A small window (9 px): a large one averages neighbouring plants swaying out of phase,
            # which erases exactly the decoherence V is looking for.
            flows.append(cv2.calcOpticalFlowFarneback(gray[0], g, None, 0.5, 3, 9, 5, 5, 1.1, 0))
    u = np.stack(flows)
    t, h, w, _ = u.shape
    hb, wb = h // block, w // block
    return u[:, :hb * block, :wb * block].reshape(t, hb, block, wb, block, 2).mean(axis=(2, 4))


def _raft(frames: list[np.ndarray]) -> list[np.ndarray]:
    import torch
    from torchvision.models.optical_flow import Raft_Large_Weights, raft_large

    weights = Raft_Large_Weights.DEFAULT
    model = raft_large(weights=weights).eval()
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(dev)
    tf = weights.transforms()
    ref = torch.from_numpy(frames[0]).permute(2, 0, 1)[None]
    out = []
    with torch.no_grad():
        for f in frames:
            cur = torch.from_numpy(f).permute(2, 0, 1)[None]
            a, b = tf(ref, cur)
            flow = model(a.to(dev), b.to(dev))[-1][0].permute(1, 2, 0).cpu().numpy()
            out.append(flow)
    return out
