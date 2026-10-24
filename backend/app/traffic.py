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
