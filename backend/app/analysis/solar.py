"""Sun position for a place and time (NOAA solar calculator equations, ~0.01 deg accuracy).

Goniometry needs the sun vector s(theta_s, phi_s) of every frame: the hotspot is where the camera
looks along it, the specular lobe is where it looks against it. No dependency beyond math.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class SunPosition:
    zenith_deg: float  # 0 = overhead, 90 = horizon
    azimuth_deg: float  # clockwise from north

    @property
    def elevation_deg(self) -> float:
        return 90.0 - self.zenith_deg

    def vector_enu(self) -> tuple[float, float, float]:
        """Unit vector from the ground towards the sun, in (east, north, up)."""
        z, a = math.radians(self.zenith_deg), math.radians(self.azimuth_deg)
        return (math.sin(z) * math.sin(a), math.sin(z) * math.cos(a), math.cos(z))


def _julian_day(t: datetime) -> float:
    if t.tzinfo is None:
        raise ValueError("sun_position needs a timezone-aware time (EXIF times are local: attach the zone)")
    t = t.astimezone(timezone.utc)
    return t.timestamp() / 86400.0 + 2440587.5


def sun_position(lat: float, lon: float, t: datetime) -> SunPosition:
    jc = (_julian_day(t) - 2451545.0) / 36525.0
    l0 = (280.46646 + jc * (36000.76983 + jc * 0.0003032)) % 360
    m = 357.52911 + jc * (35999.05029 - 0.0001537 * jc)
    e = 0.016708634 - jc * (0.000042037 + 0.0000001267 * jc)
    mr = math.radians(m)
    c = (math.sin(mr) * (1.914602 - jc * (0.004817 + 0.000014 * jc))
         + math.sin(2 * mr) * (0.019993 - 0.000101 * jc) + math.sin(3 * mr) * 0.000289)
    true_long = l0 + c
    omega = 125.04 - 1934.136 * jc
    app_long = true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))
    obliq0 = 23 + (26 + (21.448 - jc * (46.815 + jc * (0.00059 - jc * 0.001813))) / 60) / 60
    obliq = obliq0 + 0.00256 * math.cos(math.radians(omega))
    decl = math.degrees(math.asin(math.sin(math.radians(obliq)) * math.sin(math.radians(app_long))))
    y = math.tan(math.radians(obliq / 2)) ** 2
    l0r = math.radians(l0)
    eq_time = 4 * math.degrees(
        y * math.sin(2 * l0r) - 2 * e * math.sin(mr) + 4 * e * y * math.sin(mr) * math.cos(2 * l0r)
        - 0.5 * y * y * math.sin(4 * l0r) - 1.25 * e * e * math.sin(2 * mr)
    )
    tu = t.astimezone(timezone.utc)
    minutes = tu.hour * 60 + tu.minute + tu.second / 60 + tu.microsecond / 6e7
    true_solar = (minutes + eq_time + 4 * lon) % 1440
    hour_angle = true_solar / 4 - 180 if true_solar >= 0 else true_solar / 4 + 180
    latr, declr, har = math.radians(lat), math.radians(decl), math.radians(hour_angle)
    cos_z = math.sin(latr) * math.sin(declr) + math.cos(latr) * math.cos(declr) * math.cos(har)
    zenith = math.degrees(math.acos(max(-1.0, min(1.0, cos_z))))
    sz = math.sin(math.radians(zenith))
    if abs(sz) < 1e-9:
        azimuth = 180.0
    else:
        cos_a = (math.sin(latr) * math.cos(math.radians(zenith)) - math.sin(declr)) / (math.cos(latr) * sz)
        a = math.degrees(math.acos(max(-1.0, min(1.0, cos_a))))
        azimuth = (a + 180) % 360 if hour_angle > 0 else (540 - a) % 360
    return SunPosition(zenith_deg=zenith, azimuth_deg=azimuth)
