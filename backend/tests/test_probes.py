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


# ---------- Хэсгийн хэлбэр, өнгөт давхарга ----------

from app import polyline, traffic  # noqa: E402

SHAPE = [(LAT, round(LON + i * 0.001, 6)) for i in range(6)]
TRACE_WITH_SHAPE = {
    "shape": polyline.encode(SHAPE),
    "edges": [
        {"id": 10, "length": 0.07, "begin_shape_index": 0, "end_shape_index": 1, "end_node": {"elapsed_time": 5}},
        {"id": 11, "length": 0.15, "road_class": "primary", "names": ["A0501", "Энхтайваны өргөн чөлөө"],
         "begin_shape_index": 1, "end_shape_index": 3,
         "end_node": {"elapsed_time": 50}},
        {"id": 12, "length": 0.15, "road_class": "residential", "begin_shape_index": 3, "end_shape_index": 5,
         "end_node": {"elapsed_time": 80}},
        {"id": 13, "length": 0.07, "begin_shape_index": 5, "end_shape_index": 5, "end_node": {"elapsed_time": 85}},
    ],
}


def test_edge_geometries_take_interior_edges_only():
    geoms = probes.edge_geometries(TRACE_WITH_SHAPE)
    assert [g.edge_id for g in geoms] == [11, 12]
    assert polyline.decode(geoms[0].shape) == SHAPE[1:4]
    assert geoms[0].road_class == "primary"
    assert geoms[0].name == "Энхтайваны өргөн чөлөө"
    assert geoms[1].name is None
    assert geoms[0].min_lon == SHAPE[1][1] and geoms[0].max_lon == SHAPE[3][1]


def test_level_thresholds():
    assert [traffic.level_for(r) for r in (1.0, 0.75, 0.6, 0.3, 0.1)] == ["free", "free", "slow", "jam", "stopped"]


MONDAY_0830 = datetime(2026, 10, 26, 8, 30, tzinfo=TZ)
BBOX = (47.90, 106.89, 47.92, 106.92)


def test_traffic_map_colors_by_free_flow(tmp_path):
    store = probes.ProbeStore(tmp_path / "m.sqlite3")
    store.add_geometries(probes.edge_geometries(TRACE_WITH_SHAPE))
    store.add([
        probes.SpeedSample(11, None, 0, 102, 12.0, 150),  # гол зам, 12 / 50 = 0.24 → stopped
        probes.SpeedSample(12, None, 0, 102, 20.0, 150),  # гудамж, 20 / 25 = 0.8 → free
    ])
    segs = {s["edge_id"]: s for s in traffic.traffic_map(store, MONDAY_0830, BBOX)}
    assert segs[11]["level"] == "stopped" and segs[11]["free_flow_kmh"] == 50
    assert segs[12]["level"] == "free"
    assert segs[11]["shape"][0] == [SHAPE[1][0], SHAPE[1][1]]
    assert segs[11]["name"] == "Энхтайваны өргөн чөлөө"

    # Шөнийн хэмжилт хангалттай бол чөлөөт хурдыг түүгээр тооцно: 12 / 16 = 0.75 → free
    store.add([probes.SpeedSample(11, None, 3, 1, 16.0, 150)] * 5)
    segs = {s["edge_id"]: s for s in traffic.traffic_map(store, MONDAY_0830, BBOX)}
    assert segs[11]["free_flow_kmh"] == 16.0
    assert segs[11]["level"] == "free"


def test_traffic_map_respects_bbox_and_time(tmp_path):
    store = probes.ProbeStore(tmp_path / "m.sqlite3")
    store.add_geometries(probes.edge_geometries(TRACE_WITH_SHAPE))
    store.add([probes.SpeedSample(11, None, 0, 102, 12.0, 150)])
    assert traffic.traffic_map(store, MONDAY_0830, (48.0, 107.0, 48.1, 107.1)) == []
    assert traffic.traffic_map(store, datetime(2026, 10, 26, 14, 0, tzinfo=TZ), BBOX) == []


def test_upload_stores_geometry_and_map_endpoint(api):
    api(lambda request: httpx.Response(200, json=TRACE_WITH_SHAPE))
    points = straight_line()
    r = client.post("/probes", json=upload_body(points))
    assert r.json()["samples"] == 2
    m = client.get("/traffic/map", params={
        "south": 47.90, "west": 106.89, "north": 47.92, "east": 106.92, "at": "2026-10-26T08:00:00"})
    assert m.status_code == 200, m.text
    assert {s["edge_id"] for s in m.json()} == {11, 12}


def test_map_rejects_huge_bbox():
    r = client.get("/traffic/map", params={"south": 40, "west": 90, "north": 50, "east": 120})
    assert r.status_code == 422


def test_old_database_gets_name_column(tmp_path):
    import sqlite3
    path = tmp_path / "old.sqlite3"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE edge_geom (edge_id INTEGER PRIMARY KEY, way_id INTEGER, road_class TEXT, "
               "shape TEXT NOT NULL, min_lat REAL NOT NULL, min_lon REAL NOT NULL, max_lat REAL NOT NULL, "
               "max_lon REAL NOT NULL)")
    db.commit()
    db.close()
    store = probes.ProbeStore(path)
    store.add_geometries(probes.edge_geometries(TRACE_WITH_SHAPE))
    store.add([probes.SpeedSample(11, None, 0, 102, 12.0, 150)])
    assert traffic.traffic_map(store, MONDAY_0830, BBOX)[0]["name"] == "Энхтайваны өргөн чөлөө"
