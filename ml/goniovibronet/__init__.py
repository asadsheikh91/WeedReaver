"""GonioVibroNet: atmosphere-gated fusion of nadir RGB, the goniometric tensor G and the
vibrometric tensor V, with a Dirichlet evidential head (Beyond Flat Orthomosaic, section 4.3)."""

from .model import ABLATIONS, CLASSES, Config, GonioVibroNet

__all__ = ["ABLATIONS", "CLASSES", "Config", "GonioVibroNet"]
