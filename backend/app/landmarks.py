"""Уулзварын ойрын газрын нэр ("Их дэлгүүрийн уулзвараас баруун тийш эргэнэ үү")."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .geo import haversine_m


@dataclass(frozen=True)
class Landmark:
    name: str
    from_phrase: str
    lat: float
    lon: float
    radius_m: float


class Landmarks:
    def __init__(self, items: list[Landmark]):
        self.items = items

    @classmethod
    def load(cls, path: Path) -> "Landmarks":
        path = Path(path)
        if not path.exists():
            return cls([])
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls([
            Landmark(
                name=item["name"],
                from_phrase=item["from"],
                lat=item["lat"],
                lon=item["lon"],
                radius_m=item.get("radius_m", 60),
            )
            for item in data.get("landmarks", [])
            if item.get("verified")
        ])

    def nearest(self, lat: float, lon: float) -> Optional[Landmark]:
        best, best_d = None, float("inf")
        for item in self.items:
            d = haversine_m(lat, lon, item.lat, item.lon)
            if d <= item.radius_m and d < best_d:
                best, best_d = item, d
        return best
