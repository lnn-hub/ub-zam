"""Цуглуулсан хурдаар маршрутын түгжрэлтэй хугацааг тооцох.

Замын хэсэг бүрийг дараалан "явж", тухайн хэсэгт орох мөчийн гараг, 5 минутад (±5 минут)
хангалттай хэмжилт байвал бидний хурдыг, үгүй бол Valhalla-гийн тооцоог хэрэглэнэ.
Valhalla-гийн хугацаанд эргэлт, уулзварын саатал орсон байдаг тул өгөгдөлгүй хэсгийн
хугацааг маршрутын нийт хугацаатай тааруулж масштаблана.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Sequence

from . import polyline
from .probes import BUCKET_MIN, ProbeStore

MIN_OBSERVATIONS = 3
BUCKETS_PER_DAY = 24 * 60 // BUCKET_MIN
LOOKAHEAD_BUCKETS = 36  # 3 цаг хүртэлх аялал
FALLBACK_KMH = 30.0


@dataclass(frozen=True)
class TrafficEstimate:
    duration_s: float
    coverage: float  # бидний өгөгдөлтэй хэсгийн урт / нийт урт


def edge_walk_request(encoded_shape: str) -> dict:
    """Маршрутын шугамыг яг дагаж замын хэсгүүдийг нь гаргах (map matching биш)."""
    return {
        "encoded_polyline": encoded_shape,
        "shape_match": "edge_walk",
        "costing": "auto",
        "units": "kilometers",
        "filters": {"attributes": ["edge.id", "edge.length", "edge.speed"], "action": "include"},
    }


def _bucket(t: datetime) -> int:
    return (t.hour * 60 + t.minute) // BUCKET_MIN


def estimate(
    edges: Sequence[dict],
    store: ProbeStore,
    depart: datetime,
    valhalla_time_s: float,
    min_observations: int = MIN_OBSERVATIONS,
) -> TrafficEstimate:
    usable = [e for e in edges if "id" in e and e.get("length", 0) > 0]
    if not usable:
        return TrafficEstimate(valhalla_time_s, 0.0)

    base = [e["length"] * 1000 / (max(e.get("speed") or FALLBACK_KMH, 1) / 3.6) for e in usable]
    scale = valhalla_time_s / sum(base) if sum(base) > 0 else 1.0

    start_bucket = _bucket(depart)
    window = [(start_bucket + i) % BUCKETS_PER_DAY for i in range(-1, LOOKAHEAD_BUCKETS + 2)]
    data = store.bucket_speeds([int(e["id"]) for e in usable], depart.weekday(), window)

    elapsed = 0.0
    covered_m = total_m = 0.0
    for edge, base_s in zip(usable, base):
        length_m = edge["length"] * 1000
        total_m += length_m
        b = _bucket(depart + timedelta(seconds=elapsed))
        n = 0
        inv = 0.0
        for nb in ((b - 1) % BUCKETS_PER_DAY, b, (b + 1) % BUCKETS_PER_DAY):
            cnt, s_inv = data.get((int(edge["id"]), nb), (0, 0.0))
            n += cnt
            inv += s_inv
        if n >= min_observations and inv > 0:
            harmonic_kmh = n / inv
            elapsed += length_m / (harmonic_kmh / 3.6)
            covered_m += length_m
        else:
            elapsed += base_s * scale
    return TrafficEstimate(elapsed, covered_m / total_m if total_m else 0.0)


# ---------- Түгжрэлийн өнгөт давхарга ----------

# Шөнийн хэмжилт байхгүй үед замын ангиллын чөлөөт хурд (км/ц). Valhalla-гийн хотын хурд
# хэт бага (хоёрдогч замд ~16) тул түүнийг ашиглавал бүх зам ногоон харагдана.
FREE_FLOW_BY_CLASS = {
    "motorway": 80, "trunk": 60, "primary": 50, "secondary": 40,
    "tertiary": 35, "unclassified": 30, "residential": 25,
    "service_other": 15,
}
DEFAULT_FREE_FLOW = 30
NIGHT_BUCKETS = [b for b in range(BUCKETS_PER_DAY) if b >= 23 * 12 or b < 5 * 12]
MIN_NIGHT_OBSERVATIONS = 5

# (харьцааны доод хязгаар, түвшин): одоогийн хурд / чөлөөт хурд
LEVELS = [(0.75, "free"), (0.5, "slow"), (0.25, "jam"), (0.0, "stopped")]


def level_for(ratio: float) -> str:
    return next(name for limit, name in LEVELS if ratio >= limit)


def traffic_map(
    store: ProbeStore,
    when: datetime,
    bbox: tuple[float, float, float, float],
    min_observations: int = 1,
) -> list[dict]:
    """Хүрээнд орох, тухайн гараг, цагт (±5 мин) хэмжилттэй замын хэсгүүд өнгөний түвшинтэй."""
    b = _bucket(when)
    window = [(b + d) % BUCKETS_PER_DAY for d in (-1, 0, 1)]
    rows = [r for r in store.observed_in_bbox(when.weekday(), window, bbox) if r[4] >= min_observations]
    night = store.harmonic_speeds([r[0] for r in rows], NIGHT_BUCKETS)

    segments = []
    for edge_id, road_class, shape, name, n, sum_inv in rows:
        speed = n / sum_inv
        night_n, night_kmh = night.get(edge_id, (0, 0.0))
        if night_n >= MIN_NIGHT_OBSERVATIONS:
            free_flow = night_kmh
        else:
            free_flow = FREE_FLOW_BY_CLASS.get(road_class or "", DEFAULT_FREE_FLOW)
        ratio = min(speed / free_flow, 1.0) if free_flow > 0 else 1.0
        segments.append({
            "edge_id": edge_id,
            "name": name,
            "shape": [[round(lat, 6), round(lon, 6)] for lat, lon in polyline.decode(shape)],
            "speed_kmh": round(speed, 1),
            "free_flow_kmh": round(free_flow, 1),
            "level": level_for(ratio),
            "n": n,
        })
    return segments
