"""Туршилтын (demo) түгжрэлийн өгөгдөл үүсгэнэ: аппын өнгөт давхаргыг шалгах, компаниудад үзүүлэхэд.

Хотын хэдэн чиглэлийн маршрутыг Valhalla-гаас аваад, ажлын өдрийн оргил цагт гол замууд
түгжирдэг гэсэн зохиомол загвараар хурд үүсгэнэ. Энэ нь ЖИНХЭНЭ өгөгдөл биш тул тусдаа
файлд л бичнэ:

    UBZAM_PROBES_DB=data/demo.sqlite3 .venv/bin/python -m tools.seed_demo_traffic
    UBZAM_PROBES_DB=data/demo.sqlite3 .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
"""
import os
import random
import sys
from pathlib import Path

import httpx

from app import config, probes, traffic

# (нэр, эхлэл, төгсгөл) — ойролцоо координат, Valhalla ойрын зам руу буулгана
ROUTES = [
    ("Сүхбаатарын талбай → Зайсан", (47.9188, 106.9176), (47.8870, 106.9120)),
    ("3, 4-р хороолол → Сансар", (47.9170, 106.8650), (47.9210, 106.9420)),
    ("10-р хороолол → Энхтайваны гүүр", (47.9100, 106.8400), (47.9050, 106.9300)),
    ("Яармаг → Төв шуудан", (47.8800, 106.8100), (47.9180, 106.9100)),
    ("Баянзүрх → Их тойруу", (47.9200, 106.9800), (47.9230, 106.8900)),
    ("Хайлааст → Хан-Уул", (47.9480, 106.9000), (47.8950, 106.8900)),
    ("Толгойт → Төв", (47.9050, 106.8150), (47.9135, 106.9220)),
    ("Амгалан → Сүхбаатарын талбай", (47.9150, 107.0200), (47.9188, 106.9176)),
]
PEAKS = [(7 * 60 + 30, 10 * 60), (17 * 60, 19 * 60 + 30)]
# Оргил цагт чөлөөт хурдны хэдэн хувьтай явах (замын ангиллаар)
PEAK_FACTOR = {"trunk": 0.25, "primary": 0.3, "secondary": 0.4, "tertiary": 0.55}
BUCKET_STEP = 3  # 15 минут тутам; газрын зураг ±5 минут хардаг тул завсрууд нь ч хамрагдана
OBSERVATIONS = 3  # маршрут тооцоход хамгийн багадаа 3 хэмжилт хэрэгтэй


def congestion(minute: int, weekday: int, road_class: str, edge_bias: float) -> float:
    if weekday >= 5:
        return 0.85
    if any(a <= minute < b for a, b in PEAKS):
        return min(1.0, PEAK_FACTOR.get(road_class, 0.75) * edge_bias)
    return 1.0 if minute < 6 * 60 or minute >= 22 * 60 else 0.85


def main() -> None:
    db = os.environ.get("UBZAM_PROBES_DB")
    real = (config.DATA_DIR / "probes.sqlite3").resolve()
    if not db or Path(db).resolve() == real:
        sys.exit("Жинхэнэ өгөгдөлтэй холихгүйн тулд UBZAM_PROBES_DB=data/demo.sqlite3 гэж тусдаа файл заана уу.")
    store = probes.ProbeStore(Path(db))
    rnd = random.Random(42)
    seen: set = set()

    with httpx.Client(base_url=config.VALHALLA_URL, timeout=30) as valhalla:
        for name, start, end in ROUTES:
            routed = valhalla.post("/route", json={
                "locations": [{"lat": start[0], "lon": start[1]}, {"lat": end[0], "lon": end[1]}],
                "costing": "auto", "alternates": 2,
            }).json()
            trips = [routed["trip"]] + [a["trip"] for a in routed.get("alternates", [])]
            new_edges = 0
            for trip in trips:
                walked = valhalla.post("/trace_attributes", json={
                    **traffic.edge_walk_request(trip["legs"][0]["shape"]),
                    "filters": {"attributes": [
                        "edge.id", "edge.length", "edge.road_class", "edge.names",
                        "edge.begin_shape_index", "edge.end_shape_index", "shape",
                    ], "action": "include"},
                }).json()
                geoms = [g for g in probes.edge_geometries(walked) if g.edge_id not in seen]
                store.add_geometries(geoms)
                samples = []
                for g in geoms:
                    seen.add(g.edge_id)
                    free_flow = traffic.FREE_FLOW_BY_CLASS.get(g.road_class or "", traffic.DEFAULT_FREE_FLOW)
                    bias = rnd.uniform(0.6, 1.4)  # зарим зам бусдаасаа их түгждэг
                    for weekday in range(7):
                        for bucket in range(0, traffic.BUCKETS_PER_DAY, BUCKET_STEP):
                            factor = congestion(bucket * probes.BUCKET_MIN, weekday, g.road_class or "", bias)
                            speed = max(3.0, free_flow * factor * rnd.uniform(0.9, 1.1))
                            samples += [probes.SpeedSample(g.edge_id, g.way_id, weekday, bucket,
                                                           round(speed, 1), 0.0)] * OBSERVATIONS
                store.add(samples)
                new_edges += len(geoms)
            print(f"{name}: {len(trips)} маршрут, {new_edges} шинэ хэсэг")
    print("Нийт:", store.summary())


if __name__ == "__main__":
    main()
