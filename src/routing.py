"""Authority routing: decide which agency must repair a pothole at a location.

Rules are read from config/authorities.json and applied in this order:
  1. corridors - highways drawn as lines with a buffer (e.g. NH -> NHAI, SH -> PWD).
     The nearest corridor within its buffer wins.
  2. zones     - areas drawn as polygons (e.g. BBMP city limits).
  3. default   - everything else (e.g. PWD for rural roads).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache

from . import config
from .geo import point_in_polygon, point_polyline_distance_m

RULES_PATH = config.ROOT / "config" / "authorities.json"


@dataclass
class Route:
    authority: str
    reason: str            # human-readable explanation, shown to staff
    distance_m: float = 0.0


@lru_cache(maxsize=4)
def load_rules(path: str = None) -> dict:
    with open(path or RULES_PATH) as f:
        return json.load(f)


def route(lat: float | None, lon: float | None, rules: dict = None) -> Route:
    rules = rules or load_rules(str(RULES_PATH))
    if lat is None or lon is None:
        return Route("Unassigned", "No GPS location for this pothole")

    best = None
    for c in rules.get("corridors", []):
        d = point_polyline_distance_m(lat, lon, c["polyline"])
        if d <= c.get("buffer_m", 30) and (best is None or d < best[0]):
            best = (d, c)
    if best:
        d, c = best
        return Route(c["authority"], f"Within {d:.0f} m of {c['name']}", round(d, 1))

    for z in rules.get("zones", []):
        if point_in_polygon(lat, lon, z["polygon"]):
            return Route(z["authority"], f"Inside {z['name']}")

    default = rules.get("default", "Unassigned")
    return Route(default, "Outside all listed corridors and zones (default authority)")


def reload_rules():
    load_rules.cache_clear()


__all__ = ["Route", "route", "load_rules", "reload_rules", "RULES_PATH"]


if __name__ == "__main__":  # quick manual check: python -m src.routing 12.97 77.59
    import sys
    r = route(float(sys.argv[1]), float(sys.argv[2]))
    print(r.authority, "-", r.reason)
