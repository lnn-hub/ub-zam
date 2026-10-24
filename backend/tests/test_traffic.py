import json
from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main, polyline, probes, traffic
from app.valhalla import ValhallaClient

TZ = main.RULES.tz
MONDAY_0830 = datetime(2026, 10, 26, 8, 30, tzinfo=TZ)
BUCKET_0830 = 102  # 8*12 + 6

# Хоёр хэсэгтэй маршрут: тус бүр 1 км, Valhalla 60 км/ц гэж үзнэ → нийт 120 с
EDGES = [
    {"id": 1, "length": 1.0, "speed": 60},
    {"id": 2, "length": 1.0, "speed": 60},
]


@pytest.fixture
def store(tmp_path):
    return probes.ProbeStore(tmp_path / "t.sqlite3")


def observe(store, edge_id, kmh, times=3, bucket=BUCKET_0830, weekday=0):
    store.add([probes.SpeedSample(edge_id, None, weekday, bucket, kmh, 1000.0)] * times)


def test_no_data_falls_back_to_valhalla_time(store):
    est = traffic.estimate(EDGES, store, MONDAY_0830, valhalla_time_s=150)
    assert est.duration_s == pytest.approx(150)
    assert est.coverage == 0


def test_observed_speed_replaces_valhalla_on_covered_edges(store):
    observe(store, 1, 12)  # 12 км/ц түгжрэл → 1 км = 300 с
    est = traffic.estimate(EDGES, store, MONDAY_0830, valhalla_time_s=120)
    assert est.duration_s == pytest.approx(300 + 60)
    assert est.coverage == pytest.approx(0.5)


def test_needs_minimum_observations(store):
    observe(store, 1, 12, times=2)
    assert traffic.estimate(EDGES, store, MONDAY_0830, 120).coverage == 0


def test_neighbouring_five_minutes_count(store):
    observe(store, 1, 12, times=1, bucket=BUCKET_0830 - 1)
    observe(store, 1, 12, times=2, bucket=BUCKET_0830 + 1)
    assert traffic.estimate(EDGES, store, MONDAY_0830, 120).coverage == pytest.approx(0.5)


def test_other_weekday_is_ignored(store):
    observe(store, 1, 12, weekday=2)
    assert traffic.estimate(EDGES, store, MONDAY_0830, 120).coverage == 0


def test_turn_delays_are_kept_for_uncovered_edges(store):
    # Valhalla 180 с гэж тооцсон (эргэлтийн саатал орсон) → өгөгдөлгүй хэсгийг 1.5 дахин уртасгана
    observe(store, 1, 60)
    est = traffic.estimate(EDGES, store, MONDAY_0830, valhalla_time_s=180)
    assert est.duration_s == pytest.approx(60 + 90)


# ---------- /route: хамгийн хурдан маршрутыг сонгох ----------

def trip(points, minutes, maneuvers):
    return {
        "summary": {"length": 2.0, "time": minutes * 60},
        "legs": [{"shape": polyline.encode(points), "maneuvers": maneuvers}],
    }


FAST_ON_PAPER = trip([(47.91, 106.90), (47.91, 106.93)], 4,
                     [{"type": 1, "length": 2.0, "begin_shape_index": 0},
                      {"type": 4, "length": 0.0, "begin_shape_index": 1}])
DETOUR = trip([(47.91, 106.90), (47.92, 106.915), (47.91, 106.93)], 5,
              [{"type": 1, "length": 1.0, "begin_shape_index": 0},
               {"type": 10, "length": 1.0, "begin_shape_index": 1},
               {"type": 4, "length": 0.0, "begin_shape_index": 2}])


def test_route_picks_alternative_that_is_faster_in_traffic(monkeypatch, store):
    # Valhalla-гийн хамгийн хурдан (4 мин) маршрутын хэсэг 101 өглөө 8 км/ц-тай түгждэг
    observe(store, 101, 8)
    monkeypatch.setattr(main, "STORE", store)

    def handler(request):
        body = json.loads(request.content)
        if request.url.path == "/route":
            return httpx.Response(200, json={"trip": FAST_ON_PAPER, "alternates": [{"trip": DETOUR}]})
        edge = 101 if body["encoded_polyline"] == FAST_ON_PAPER["legs"][0]["shape"] else 202
        return httpx.Response(200, json={"edges": [{"id": edge, "length": 2.0, "speed": 30}]})

    main.app.dependency_overrides[main.get_valhalla] = lambda: ValhallaClient(
        "http://valhalla", transport=httpx.MockTransport(handler))
    try:
        r = TestClient(main.app).post("/route", json={
            "start": {"lat": 47.91, "lon": 106.90},
            "end": {"lat": 47.91, "lon": 106.93},
            "depart_at": "2026-10-26T08:30:00",
        })
    finally:
        main.app.dependency_overrides.clear()

    assert r.status_code == 200, r.text
    data = r.json()
    assert data["alternatives"] == 2
    assert data["duration_min"] == 5.0  # тойруу зам сонгогдсон
    assert data["steps"][1]["type"] == 10
    assert data["traffic_duration_min"] is None  # сонгосон маршрутад өгөгдөл байхгүй
    assert data["traffic_coverage"] == 0
