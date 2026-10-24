"""Түгжрэлийн өгөгдөл: GPS мөрийг замын хэсэг бүрийн хурд болгох.

Нууцлал:
- Аяллын эхлэл, төгсгөлийн 200 м-ийг хасна (апп ч мөн хасаж илгээдэг), гэр, ажлын байршил үлдэхгүй.
- Түүхий GPS цэг, аяллын мөр, хэрэглэгчийн мэдээллийг хадгалахгүй. Зөвхөн
  "энэ замын хэсэг, энэ гарагийн энэ 5 минутад" гэсэн нэгтгэсэн тоолуур (n, хурдны нийлбэр) үлдэнэ,
  тиймээс өгөгдлөөс нэг хүний аяллыг сэргээх боломжгүй.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional, Sequence

from zoneinfo import ZoneInfo

from . import polyline
from .geo import haversine_m

TRIM_M = 200
MAX_ACCURACY_M = 30
MIN_POINTS = 10
MIN_EDGE_M = 20
MAX_SPEED_KMH = 140
BUCKET_MIN = 5


@dataclass(frozen=True)
class ProbePoint:
    lat: float
    lon: float
    time: float  # unix секунд
    accuracy_m: Optional[float] = None


@dataclass(frozen=True)
class EdgeGeometry:
    edge_id: int
    way_id: Optional[int]
    road_class: Optional[str]
    shape: str  # encoded polyline, precision 6
    name: Optional[str]
    min_lat: float
    min_lon: float
    max_lat: float
    max_lon: float


@dataclass(frozen=True)
class SpeedSample:
    edge_id: int
    way_id: Optional[int]
    weekday: int  # 0 = Даваа
    bucket: int  # өдрийн 5 минутын дугаар, 0..287
    speed_kmh: float
    length_m: float


def clean(points: Sequence[ProbePoint], max_accuracy_m: float = MAX_ACCURACY_M) -> list[ProbePoint]:
    """Цагаар эрэмбэлж, нарийвчлал муу болон давхардсан цагтай цэгийг хасна."""
    out: list[ProbePoint] = []
    for p in sorted(points, key=lambda p: p.time):
        if p.accuracy_m is not None and p.accuracy_m > max_accuracy_m:
            continue
        if out and p.time <= out[-1].time:
            continue
        out.append(p)
    return out


def trim_ends(points: Sequence[ProbePoint], meters: float = TRIM_M) -> list[ProbePoint]:
    """Эхлэл, төгсгөлийн `meters` зайд орших цэгүүдийг хасна."""
    if len(points) < 2:
        return []
    cum = [0.0]
    for a, b in zip(points, points[1:]):
        cum.append(cum[-1] + haversine_m(a.lat, a.lon, b.lat, b.lon))
    total = cum[-1]
    return [p for p, d in zip(points, cum) if meters <= d <= total - meters]


def trace_request(points: Sequence[ProbePoint]) -> dict:
    return {
        "shape": [{"lat": p.lat, "lon": p.lon, "time": int(p.time)} for p in points],
        "costing": "auto",
        "shape_match": "map_snap",
        "use_timestamps": True,
        "units": "kilometers",
        "filters": {
            "attributes": [
                "edge.id", "edge.way_id", "edge.length", "edge.road_class", "edge.names",
                "edge.begin_shape_index", "edge.end_shape_index", "node.elapsed_time", "shape",
            ],
            "action": "include",
        },
    }


def _interior_edges(response: dict) -> list[dict]:
    """Бүтэн туулсан (эхний, сүүлийнхээс бусад), хангалттай урт хэсгүүд."""
    edges = response.get("edges", [])
    return [
        e for e in edges[1:-1]
        if "id" in e and e.get("length", 0.0) * 1000 >= MIN_EDGE_M
    ]


def _display_name(names: Sequence[str]) -> Optional[str]:
    """Valhalla нэр, дугаарыг хамт өгдөг ("A0501", "Энхтайваны өргөн чөлөө"). Кирилл нэрийг түрүүлнэ."""
    cyrillic = [n for n in names if any("\u0400" <= ch <= "\u04ff" for ch in n)]
    return (cyrillic or list(names) or [None])[0]


def edge_geometries(response: dict) -> list[EdgeGeometry]:
    """Газрын зураг дээр түгжрэлийг зурахад хэрэгтэй хэсэг бүрийн хэлбэр."""
    encoded = response.get("shape")
    if not encoded:
        return []
    points = polyline.decode(encoded, precision=6)
    out = []
    for e in _interior_edges(response):
        b, end = e.get("begin_shape_index"), e.get("end_shape_index")
        if b is None or end is None or end <= b or end >= len(points):
            continue
        pts = points[b:end + 1]
        lats, lons = [p[0] for p in pts], [p[1] for p in pts]
        out.append(EdgeGeometry(
            edge_id=int(e["id"]),
            way_id=e.get("way_id"),
            road_class=e.get("road_class"),
            shape=polyline.encode(pts),
            name=_display_name(e.get("names") or []),
            min_lat=min(lats), min_lon=min(lons), max_lat=max(lats), max_lon=max(lons),
        ))
    return out


def edge_speeds(response: dict, points: Sequence[ProbePoint], tz: ZoneInfo) -> list[SpeedSample]:
    """Valhalla-гийн trace_attributes хариунаас замын хэсэг бүрийн хурдыг гаргана.

    Хэсгийг дайрах хугацаа = энэ хэсгийн төгсгөлийн зангилааны elapsed_time − өмнөх хэсгийнх.
    Эхний, сүүлийн хэсгийг бүтэн туулаагүй тул тооцохгүй. Уулзвар дээрх хүлээлт
    тухайн хэсгийн хугацаанд орно, энэ нь хугацаа тооцоход хэрэгтэй.
    """
    edges = response.get("edges", [])
    if not points or len(edges) < 3:
        return []
    wanted = {id(e) for e in _interior_edges(response)}
    start = points[0].time
    samples: list[SpeedSample] = []
    # (өмнөх, одоогийн) хос: одоогийнх нь эхний, сүүлийнхээс бусад хэсэг
    for prev, edge in zip(edges, edges[1:-1]):
        if id(edge) not in wanted:
            continue
        t0 = prev.get("end_node", {}).get("elapsed_time")
        t1 = edge.get("end_node", {}).get("elapsed_time")
        length_m = edge["length"] * 1000
        if t0 is None or t1 is None:
            continue
        dt = t1 - t0
        if dt <= 0:
            continue
        speed = length_m / dt * 3.6
        if speed > MAX_SPEED_KMH:
            continue
        entered = datetime.fromtimestamp(start + t0, tz)
        samples.append(SpeedSample(
            edge_id=int(edge["id"]),
            way_id=edge.get("way_id"),
            weekday=entered.weekday(),
            bucket=(entered.hour * 60 + entered.minute) // BUCKET_MIN,
            speed_kmh=round(speed, 1),
            length_m=round(length_m, 1),
        ))
    return samples


SCHEMA = """
CREATE TABLE IF NOT EXISTS edge_speed (
    edge_id     INTEGER NOT NULL,
    weekday     INTEGER NOT NULL,
    bucket      INTEGER NOT NULL,
    n           INTEGER NOT NULL,
    sum_kmh     REAL    NOT NULL,
    sum_inv_kmh REAL    NOT NULL,
    way_id      INTEGER,
    length_m    REAL,
    PRIMARY KEY (edge_id, weekday, bucket)
);
CREATE TABLE IF NOT EXISTS edge_geom (
    edge_id    INTEGER PRIMARY KEY,
    way_id     INTEGER,
    road_class TEXT,
    shape      TEXT NOT NULL,
    min_lat    REAL NOT NULL,
    min_lon    REAL NOT NULL,
    max_lat    REAL NOT NULL,
    max_lon    REAL NOT NULL,
    name       TEXT
);
CREATE INDEX IF NOT EXISTS edge_geom_bbox ON edge_geom (min_lat, max_lat, min_lon, max_lon);
"""

UPSERT = """
INSERT INTO edge_speed (edge_id, weekday, bucket, n, sum_kmh, sum_inv_kmh, way_id, length_m)
VALUES (?, ?, ?, 1, ?, ?, ?, ?)
ON CONFLICT (edge_id, weekday, bucket) DO UPDATE SET
    n = n + 1,
    sum_kmh = sum_kmh + excluded.sum_kmh,
    sum_inv_kmh = sum_inv_kmh + excluded.sum_inv_kmh
"""


class ProbeStore:
    """Замын хэсэг × гараг × 5 минут бүрийн хурдны тоолуур (SQLite).

    edge_id нь Valhalla-гийн дотоод дугаар бөгөөд tile дахин бэлтгэхэд өөрчлөгдөж болно.
    Удаан хугацаанд хадгалахдаа way_id + чиглэлээр холбох хэрэгтэй болно.
    """

    def __init__(self, path: Path):
        self.path = str(path)
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(SCHEMA)
            # Хуучин санд гудамжны нэрийн багана байхгүй байж болно.
            columns = {row[1] for row in db.execute("PRAGMA table_info(edge_geom)")}
            if "name" not in columns:
                db.execute("ALTER TABLE edge_geom ADD COLUMN name TEXT")
                db.commit()

    def add(self, samples: Sequence[SpeedSample]) -> None:
        rows = [
            (s.edge_id, s.weekday, s.bucket, s.speed_kmh, 1 / max(s.speed_kmh, 0.5), s.way_id, s.length_m)
            for s in samples
        ]
        with closing(sqlite3.connect(self.path)) as db:
            db.executemany(UPSERT, rows)
            db.commit()

    def add_geometries(self, geoms: Sequence[EdgeGeometry]) -> None:
        rows = [
            (g.edge_id, g.way_id, g.road_class, g.shape, g.min_lat, g.min_lon, g.max_lat, g.max_lon, g.name)
            for g in geoms
        ]
        with closing(sqlite3.connect(self.path)) as db:
            db.executemany(
                "INSERT OR IGNORE INTO edge_geom "
                "(edge_id, way_id, road_class, shape, min_lat, min_lon, max_lat, max_lon, name) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
            db.commit()

    def observed_in_bbox(
        self,
        weekday: int,
        buckets: Sequence[int],
        bbox: tuple[float, float, float, float],
        limit: int = 5000,
    ) -> list[tuple[int, Optional[str], str, Optional[str], int, float]]:
        """Хүрээнд орох, өгөгдсөн цагт хэмжилттэй хэсгүүд: (edge_id, road_class, shape, name, n, sum_inv_kmh)."""
        south, west, north, east = bbox
        bks = sorted(set(buckets))
        sql = (
            "SELECT g.edge_id, g.road_class, g.shape, g.name, SUM(s.n), SUM(s.sum_inv_kmh) "
            "FROM edge_geom g JOIN edge_speed s ON s.edge_id = g.edge_id "
            f"WHERE s.weekday = ? AND s.bucket IN ({','.join('?' * len(bks))}) "
            "AND g.max_lat >= ? AND g.min_lat <= ? AND g.max_lon >= ? AND g.min_lon <= ? "
            "GROUP BY g.edge_id LIMIT ?"
        )
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(sql, (weekday, *bks, south, north, west, east, limit)).fetchall()

    def harmonic_speeds(self, edge_ids: Sequence[int], buckets: Sequence[int]) -> dict[int, tuple[int, float]]:
        """Бүх гарагийн өгөгдсөн 5 минутуудаар: edge_id → (n, harmonic_kmh). Шөнийн чөлөөт хурдад."""
        if not edge_ids:
            return {}
        ids, bks = sorted(set(edge_ids)), sorted(set(buckets))
        sql = (
            "SELECT edge_id, SUM(n), SUM(n) / SUM(sum_inv_kmh) FROM edge_speed "
            f"WHERE edge_id IN ({','.join('?' * len(ids))}) AND bucket IN ({','.join('?' * len(bks))}) "
            "GROUP BY edge_id"
        )
        with closing(sqlite3.connect(self.path)) as db:
            return {e: (n, kmh) for e, n, kmh in db.execute(sql, (*ids, *bks)).fetchall()}

    def has_data(self) -> bool:
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT 1 FROM edge_speed LIMIT 1").fetchone() is not None

    def bucket_speeds(
        self, edge_ids: Sequence[int], weekday: int, buckets: Sequence[int]
    ) -> dict[tuple[int, int], tuple[int, float]]:
        """(edge_id, bucket) → (n, sum_inv_kmh) — өгөгдсөн гараг, 5 минутуудаар."""
        if not edge_ids or not buckets:
            return {}
        ids, bks = sorted(set(edge_ids)), sorted(set(buckets))
        sql = (
            "SELECT edge_id, bucket, n, sum_inv_kmh FROM edge_speed WHERE weekday = ? "
            f"AND edge_id IN ({','.join('?' * len(ids))}) AND bucket IN ({','.join('?' * len(bks))})"
        )
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(sql, (weekday, *ids, *bks)).fetchall()
        return {(e, b): (n, inv) for e, b, n, inv in rows}

    def summary(self) -> dict:
        with closing(sqlite3.connect(self.path)) as db:
            edges, observations = db.execute(
                "SELECT COUNT(DISTINCT edge_id), COALESCE(SUM(n), 0) FROM edge_speed"
            ).fetchone()
        return {"edges": edges, "observations": observations}

    def edge_profile(self, edge_id: int) -> list[dict]:
        """Гараг, 5 минут бүрийн дундаж хурд. ETA-д harmonic_kmh-ийг ашиглана."""
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(
                "SELECT weekday, bucket, n, sum_kmh / n, n / sum_inv_kmh FROM edge_speed "
                "WHERE edge_id = ? ORDER BY weekday, bucket",
                (edge_id,),
            ).fetchall()
        return [
            {"weekday": w, "bucket": b, "n": n, "mean_kmh": round(mean, 1), "harmonic_kmh": round(harm, 1)}
            for w, b, n, mean, harm in rows
        ]
