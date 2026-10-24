"""Хязгаарлалтын бүс (GeoJSON) — бүсэд байгаа эсэхийг шалгах, Valhalla-д дамжуулах."""
from __future__ import annotations

import json
from pathlib import Path

from .geo import point_in_ring

Ring = list[list[float]]  # [[lon, lat], ...]


class Zones:
    def __init__(self, rings: list[Ring]):
        self.rings = rings

    @classmethod
    def load(cls, path: Path) -> "Zones":
        path = Path(path)
        if not path.exists():
            return cls([])
        data = json.loads(path.read_text(encoding="utf-8"))
        features = data.get("features", []) if data.get("type") == "FeatureCollection" else [data]
        rings: list[Ring] = []
        for feature in features:
            geom = feature.get("geometry", feature)
            if geom.get("type") == "Polygon":
                rings.append(geom["coordinates"][0])
            elif geom.get("type") == "MultiPolygon":
                rings.extend(polygon[0] for polygon in geom["coordinates"])
        return cls(rings)

    @property
    def empty(self) -> bool:
        return not self.rings

    def contains(self, lat: float, lon: float) -> bool:
        return any(point_in_ring(lat, lon, ring) for ring in self.rings)

    def exclude_polygons(self) -> list[Ring]:
        """Valhalla-гийн exclude_polygons: гадна хүрээ бүр [[lon, lat], ...]."""
        return [[[pt[0], pt[1]] for pt in ring] for ring in self.rings]
