"""GonioVibroNet (Beyond Flat Orthomosaic, section 4.3).

    Stream A  nadir RGB (3)                         -> MiT-B0 stem
    Stream B  G without nadir (10), FiLM by sun      -> MiT-B0 stem, every stage modulated
    Stream C  V (6)                                  -> MiT-B0 stem
    F_fused = F_A + g_B(z_atm) F_B + g_C(z_atm) F_C   (per stage, Eq. 10)
    all-MLP decoder -> evidence e >= 0 (K = 4)  ->  alpha = e + 1,  u = K / sum(alpha)

Inputs are tiles of the field-grid tensors the backend writes (goniometry.npz, *-vibrometry.npz),
so the network sees exactly what the pipeline produces. Stream C is optional: a sample without V
(Pass 1, whole-field mapping) passes `v=None` or a `v_mask` of zeros, and the gate closes it.

The ablations of section 5.4 are configurations of the same class (see `ABLATIONS`):
    M0  stream A only, fed the orthomosaic RGB
    M1  A + B
    M2  A + C
    M3  A + B + C, gated, with modality dropout   (the full model)

The MiT-B0 encoder is written out here (about 3.3 M parameters per stream) so the package needs
only torch; its layout follows SegFormer: overlapping patch embeddings, efficient self-attention
with spatial reduction ratios 8/4/2/1, Mix-FFN with a 3x3 depth-wise conv.
"""

from __future__ import annotations

from dataclasses import dataclass

import torch
import torch.nn.functional as F
from torch import nn

#: Background/soil, wheat, grass weed (P. minor / Avena), broadleaf weed.
CLASSES = ("background", "wheat", "grass_weed", "broadleaf_weed")
#: Channels of G in the order app.analysis.goniometry.CHANNELS writes them.
G_CHANNELS = ("nadir_r", "nadir_g", "nadir_b", "hot_r", "hot_g", "hot_b", "spec_r", "spec_g", "spec_b",
              "dai_g", "dai_bg", "var_g", "dz")
V_CHANNELS = ("f_max", "f_c", "h_s", "compliance", "coherence", "eta_flow")
#: Solar conditioning for FiLM: sin(elevation), cos(elevation), diffuse fraction k_d.
SUN_DIM = 3
#: Flight-level SNR indicators for the gate: angular variance, median motion energy, sun elevation.
ATM_DIM = 3


@dataclass(frozen=True)
class Config:
    use_g: bool = True
    use_v: bool = True
    gated: bool = True
    v_dropout: float = 0.25
    dims: tuple[int, ...] = (32, 64, 160, 256)     # MiT-B0
    depths: tuple[int, ...] = (2, 2, 2, 2)
    heads: tuple[int, ...] = (1, 2, 5, 8)
    sr: tuple[int, ...] = (8, 4, 2, 1)
    decoder_dim: int = 256
    num_classes: int = len(CLASSES)


ABLATIONS = {
    "M0": Config(use_g=False, use_v=False, gated=False, v_dropout=0.0),
    "M1": Config(use_g=True, use_v=False, gated=False, v_dropout=0.0),
    "M2": Config(use_g=False, use_v=True, gated=False, v_dropout=0.0),
    "M3": Config(),
}


# ----------------------------------------------------------------------------- MiT-B0

class OverlapPatchEmbed(nn.Module):
    def __init__(self, cin: int, cout: int, k: int, s: int):
        super().__init__()
        self.proj = nn.Conv2d(cin, cout, k, s, k // 2)
        self.norm = nn.LayerNorm(cout)

    def forward(self, x):
        x = self.proj(x)
        h, w = x.shape[-2:]
        return self.norm(x.flatten(2).transpose(1, 2)), h, w


class EfficientAttention(nn.Module):
    def __init__(self, dim: int, heads: int, sr: int):
        super().__init__()
        self.heads, self.sr = heads, sr
        self.q = nn.Linear(dim, dim)
        self.kv = nn.Linear(dim, dim * 2)
        self.proj = nn.Linear(dim, dim)
        if sr > 1:
            self.reduce = nn.Conv2d(dim, dim, sr, sr)
            self.norm = nn.LayerNorm(dim)

    def forward(self, x, h, w):
        b, n, c = x.shape
        q = self.q(x).reshape(b, n, self.heads, c // self.heads).transpose(1, 2)
        if self.sr > 1:
            r = x.transpose(1, 2).reshape(b, c, h, w)
            r = self.reduce(r).flatten(2).transpose(1, 2)
            r = self.norm(r)
        else:
            r = x
        k, v = self.kv(r).reshape(b, -1, 2, self.heads, c // self.heads).permute(2, 0, 3, 1, 4)
        out = F.scaled_dot_product_attention(q, k, v)
        return self.proj(out.transpose(1, 2).reshape(b, n, c))


class MixFFN(nn.Module):
    def __init__(self, dim: int, ratio: int = 4):
        super().__init__()
        hid = dim * ratio
        self.fc1 = nn.Linear(dim, hid)
        self.dw = nn.Conv2d(hid, hid, 3, 1, 1, groups=hid)
        self.fc2 = nn.Linear(hid, dim)

    def forward(self, x, h, w):
        x = self.fc1(x)
        b, n, c = x.shape
        x = self.dw(x.transpose(1, 2).reshape(b, c, h, w)).flatten(2).transpose(1, 2)
        return self.fc2(F.gelu(x))


class Block(nn.Module):
    def __init__(self, dim: int, heads: int, sr: int):
        super().__init__()
        self.n1, self.n2 = nn.LayerNorm(dim), nn.LayerNorm(dim)
        self.attn = EfficientAttention(dim, heads, sr)
        self.ffn = MixFFN(dim)

    def forward(self, x, h, w):
        x = x + self.attn(self.n1(x), h, w)
        return x + self.ffn(self.n2(x), h, w)


class FiLM(nn.Module):
    """(gamma, beta) = MLP(sin th_s, cos th_s, k_d); starts as the identity."""

    def __init__(self, dim: int):
        super().__init__()
        self.mlp = nn.Sequential(nn.Linear(SUN_DIM, 64), nn.GELU(), nn.Linear(64, 2 * dim))
        nn.init.zeros_(self.mlp[-1].weight)
        nn.init.zeros_(self.mlp[-1].bias)

    def forward(self, f, sun):
        g, b = self.mlp(sun).chunk(2, dim=-1)
        return f * (1 + g[:, :, None, None]) + b[:, :, None, None]


class MiT(nn.Module):
    """Four-stage Mix Transformer; returns feature maps at strides 4, 8, 16, 32."""

    def __init__(self, cin: int, cfg: Config, film: bool = False):
        super().__init__()
        self.embeds = nn.ModuleList()
        self.stages = nn.ModuleList()
        self.norms = nn.ModuleList()
        prev = cin
        for i, d in enumerate(cfg.dims):
            self.embeds.append(OverlapPatchEmbed(prev, d, 7 if i == 0 else 3, 4 if i == 0 else 2))
            self.stages.append(nn.ModuleList(Block(d, cfg.heads[i], cfg.sr[i]) for _ in range(cfg.depths[i])))
            self.norms.append(nn.LayerNorm(d))
            prev = d
        self.films = nn.ModuleList(FiLM(d) for d in cfg.dims) if film else None

    def forward(self, x, sun=None):
        feats = []
        for i, (emb, blocks, norm) in enumerate(zip(self.embeds, self.stages, self.norms)):
            t, h, w = emb(x)
            for blk in blocks:
                t = blk(t, h, w)
            x = norm(t).transpose(1, 2).reshape(t.shape[0], -1, h, w)
            if self.films is not None:
                x = self.films[i](x, sun)
            feats.append(x)
        return feats


# ----------------------------------------------------------------------------- fusion and heads

class Gate(nn.Module):
    """g_B, g_C in (0, 1) per stage from z_atm. A missing V closes g_C exactly."""

    def __init__(self, stages: int):
        super().__init__()
        self.stages = stages
        self.mlp = nn.Sequential(nn.Linear(ATM_DIM, 32), nn.GELU(), nn.Linear(32, 2 * stages))
        nn.init.zeros_(self.mlp[-1].weight)
        nn.init.constant_(self.mlp[-1].bias, 2.0)  # start mostly open (sigmoid(2) = 0.88)

    def forward(self, atm):
        g = torch.sigmoid(self.mlp(atm)).view(-1, 2, self.stages)
        return g[:, 0], g[:, 1]


class Decoder(nn.Module):
    """SegFormer all-MLP decoder to evidence at stride 4."""

    def __init__(self, dims, dd: int, k: int):
        super().__init__()
        self.lin = nn.ModuleList(nn.Conv2d(d, dd, 1) for d in dims)
        self.fuse = nn.Sequential(nn.Conv2d(dd * len(dims), dd, 1, bias=False), nn.BatchNorm2d(dd), nn.ReLU(inplace=True))
        self.drop = nn.Dropout2d(0.1)
        self.head = nn.Conv2d(dd, k, 1)

    def forward(self, feats):
        size = feats[0].shape[-2:]
        x = torch.cat([F.interpolate(l(f), size=size, mode="bilinear", align_corners=False)
                       for l, f in zip(self.lin, feats)], dim=1)
        return self.head(self.drop(self.fuse(x)))


@dataclass
class Output:
    evidence: torch.Tensor     # (B, K, H, W) >= 0
    alpha: torch.Tensor        # evidence + 1
    prob: torch.Tensor         # expected class probability alpha / S
    vacuity: torch.Tensor      # (B, H, W)  u = K / S, in (0, 1]
    gates: tuple[torch.Tensor, torch.Tensor] | None = None


class GonioVibroNet(nn.Module):
    def __init__(self, cfg: Config = Config()):
        super().__init__()
        self.cfg = cfg
        self.enc_a = MiT(3, cfg)
        self.enc_b = MiT(len(G_CHANNELS) - 3, cfg, film=True) if cfg.use_g else None
        self.enc_c = MiT(len(V_CHANNELS), cfg) if cfg.use_v else None
        self.gate = Gate(len(cfg.dims)) if cfg.gated and (cfg.use_g or cfg.use_v) else None
        self.decoder = Decoder(cfg.dims, cfg.decoder_dim, cfg.num_classes)

    def forward(self, rgb, g=None, v=None, sun=None, atm=None, v_mask=None) -> Output:
        """rgb (B,3,H,W): nadir RGB (or the orthomosaic for M0). g (B,10,H,W): G without nadir.
        v (B,6,H,W) or None. sun (B,3), atm (B,3). v_mask (B,) 1 where the sample has V."""
        b, _, h, w = rgb.shape
        feats = self.enc_a(rgb)
        gb = gc = None
        if self.gate is not None:
            if atm is None:
                atm = rgb.new_zeros(b, ATM_DIM)
            gb, gc = self.gate(atm)
        if self.enc_b is not None:
            if sun is None:
                sun = rgb.new_zeros(b, SUN_DIM)
            fb = self.enc_b(g, sun)
            feats = [fa + (gb[:, i, None, None, None] if gb is not None else 1) * x for i, (fa, x) in enumerate(zip(feats, fb))]
        if self.enc_c is not None:
            present = rgb.new_ones(b) if v_mask is None else v_mask.to(rgb.dtype)
            if v is None:
                v, present = rgb.new_zeros(b, len(V_CHANNELS), h, w), rgb.new_zeros(b)
            if self.training and self.cfg.v_dropout > 0:
                present = present * (torch.rand(b, device=rgb.device) >= self.cfg.v_dropout).to(rgb.dtype)
            fc = self.enc_c(v)
            for i in range(len(feats)):
                k = present if gc is None else gc[:, i] * present
                feats[i] = feats[i] + k[:, None, None, None] * fc[i]
            if gc is not None:
                gc = gc * present[:, None]
        logits = F.interpolate(self.decoder(feats), size=(h, w), mode="bilinear", align_corners=False)
        evidence = F.softplus(logits)
        alpha = evidence + 1
        s = alpha.sum(1, keepdim=True)
        return Output(evidence, alpha, alpha / s, (self.cfg.num_classes / s).squeeze(1),
                      None if gb is None and gc is None else (gb, gc))


def split_g(g13: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    """The 13-channel G tensor -> (nadir RGB for stream A, the other 10 for stream B)."""
    return g13[:, :3], g13[:, 3:]


def count_parameters(m: nn.Module) -> int:
    return sum(p.numel() for p in m.parameters() if p.requires_grad)
