from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main, probes
from app.geo import haversine_m
from app.valhalla import ValhallaClient

TZ = main.RULES.tz
# Даваа гараг 08:00 (Улаанбаатар)
START = datetime(2026, 10, 26, 8, 0, tzinfo=TZ).timestamp()
LAT, LON = 47.91, 106.90
M_PER_DEG_LON = haversine_m(LAT, LON, LAT, LON + 1)


def straight_line(meters: int = 1000, step: int = 50, seconds_per_step: int = 5):
    """Зүүн тийш шулуун зам, `step` метр тутамд цэгтэй."""
    return [
        probes.ProbePoint(LAT, LON + m / M_PER_DEG_LON, START + i * seconds_per_step, 5.0)
        for i, m in enumerate(range(0, meters + 1, step))
    ]


# Valhalla-гийн trace_attributes хариу: 4 хэсэг, эхний ба сүүлийнх нь бүтэн туулагдаагүй
TRACE = {
    "edges": [
        {"id": 10, "way_id": 100, "length": 0.1, "end_node": {"elapsed_time": 10}},
        {"id": 11, "way_id": 100, "length": 0.2, "end_node": {"elapsed_time": 40}},
        {"id": 12, "way_id": 101, "length": 0.3, "end_node": {"elapsed_time": 100}},
        {"id": 13, "way_id": 101, "length": 0.1, "end_node": {"elapsed_time": 110}},
    ]
}


def test_trim_ends_removes_first_and_last_200m():
    kept = probes.trim_ends(straight_line())
    distances = [round(haversine_m(LAT, LON, p.lat, p.lon)) for p in kept]
    assert distances[0] == 200
    assert distances[-1] == 800
    assert len(kept) == 13


def test_trim_ends_short_trip_keeps_nothing():
    assert probes.trim_ends(straight_line(meters=350)) == []


def test_clean_drops_inaccurate_and_out_of_order_points():
    a = probes.ProbePoint(LAT, LON, START, 5)
    b = probes.ProbePoint(LAT, LON, START + 5, 80)  # нарийвчлал муу
    c = probes.ProbePoint(LAT, LON, START + 10, None)
    dup = probes.ProbePoint(LAT, LON, START + 10, 5)  # ижил цаг
    assert probes.clean([c, dup, b, a]) == [a, c]


def test_edge_speeds_from_trace():
    samples = probes.edge_speeds(TRACE, straight_line(), TZ)
    assert [(s.edge_id, s.speed_kmh) for s in samples] == [(11, 24.0), (12, 18.0)]
    assert samples[0].weekday == 0
    assert samples[0].bucket == 96  # 08:00 → 480 / 5
    assert samples[0].way_id == 100


def test_edge_speeds_skips_impossible_speed():
    trace = {"edges": [dict(e) for e in TRACE["edges"]]}
    trace["edges"][1] = {"id": 11, "length": 0.2, "end_node": {"elapsed_time": 11}}  # 720 км/ц
    assert [s.edge_id for s in probes.edge_speeds(trace, straight_line(), TZ)] == [12]


def test_store_aggregates_without_keeping_trips(tmp_path):
    store = probes.ProbeStore(tmp_path / "p.sqlite3")
    sample = probes.SpeedSample(11, 100, 0, 96, 20.0, 200.0)
    store.add([sample, probes.SpeedSample(11, 100, 0, 96, 40.0, 200.0)])
    assert store.summary() == {"edges": 1, "observations": 2}
    [row] = store.edge_profile(11)
    assert row["n"] == 2
    assert row["mean_kmh"] == 30.0
    assert row["harmonic_kmh"] == 26.7  # 2 / (1/20 + 1/40)


@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "STORE", probes.ProbeStore(tmp_path / "p.sqlite3"))

    def install(handler):
        main.app.dependency_overrides[main.get_valhalla] = lambda: ValhallaClient(
            "http://valhalla", transport=httpx.MockTransport(handler))
    yield install
    main.app.dependency_overrides.clear()


client = TestClient(main.app)


def upload_body(points):
    return {"points": [{"lat": p.lat, "lon": p.lon, "time": p.time, "accuracy": p.accuracy_m} for p in points]}


def test_upload_probes(api):
    sent = []

    def handler(request):
        sent.append(request)
        return httpx.Response(200, json=TRACE)
    api(handler)

    r = client.post("/probes", json=upload_body(straight_line()))
    assert r.status_code == 200, r.text
    assert r.json() == {"accepted_points": 13, "samples": 2}
    assert sent[0].url.path == "/trace_attributes"
    assert client.get("/traffic/summary").json() == {"edges": 2, "observations": 2}
    assert client.get("/traffic/edges/11").json()[0]["mean_kmh"] == 24.0


def test_upload_too_short_does_not_call_valhalla(api):
    def handler(request):
        raise AssertionError("Valhalla-г дуудах ёсгүй")
    api(handler)
    r = client.post("/probes", json=upload_body(straight_line(meters=300)))
    assert r.json() == {"accepted_points": 0, "samples": 0}


def test_unmatched_trace_is_not_an_error(api):
    api(lambda request: httpx.Response(400, json={"error_code": 444, "error": "Map Match algorithm failed"}))
    r = client.post("/probes", json=upload_body(straight_line()))
    assert r.status_code == 200
    assert r.json()["samples"] == 0
