"""API-г жинхэнэ Valhalla-гүйгээр, хуурамч хариугаар турших."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main, polyline, probes
from app.valhalla import ValhallaClient
from app.zones import Zones

SHAPE = [(47.9188, 106.9176), (47.9150, 106.9176), (47.8870, 106.9120)]
TRIP = {
    "trip": {
        "summary": {"length": 3.65, "time": 540.0},
        "legs": [{
            "shape": polyline.encode(SHAPE),
            "maneuvers": [
                {"type": 1, "begin_cardinal_direction": "south", "length": 0.42, "begin_shape_index": 0},
                {"type": 10, "street_names": ["Энхтайваны өргөн чөлөө"], "length": 3.23, "begin_shape_index": 1},
                {"type": 4, "length": 0.0, "begin_shape_index": 2},
            ],
        }],
    }
}

# Даваа гараг 09:00 — 1, 6 дугаар хязгаарлалттай
BODY = {
    "start": {"lat": 47.9188, "lon": 106.9176},
    "end": {"lat": 47.8870, "lon": 106.9120},
    "plate_digit": 1,
    "depart_at": "2026-10-26T09:00:00",
}

# Эхлэл, төгсгөлийн аль алинаас нь зүүн тийш орших бүс
ZONE = Zones([[[106.92, 47.90], [106.95, 47.90], [106.95, 47.93], [106.92, 47.93], [106.92, 47.90]]])


class FakeValhalla:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        status, payload = self.responses.pop(0)
        return httpx.Response(status, json=payload)

    def client(self):
        return ValhallaClient("http://valhalla", transport=httpx.MockTransport(self.handler))


@pytest.fixture
def fake(monkeypatch, tmp_path):
    # Түгжрэлийн өгөгдөлгүй сан: маршрутыг харьцуулах нэмэлт дуудлага хийгдэхгүй.
    monkeypatch.setattr(main, "STORE", probes.ProbeStore(tmp_path / "empty.sqlite3"))

    def install(responses, zones=Zones([])):
        valhalla = FakeValhalla(responses)
        main.app.dependency_overrides[main.get_valhalla] = valhalla.client
        monkeypatch.setattr(main, "ZONES", zones)
        return valhalla
    yield install
    main.app.dependency_overrides.clear()


client = TestClient(main.app)


def test_route_returns_mongolian_steps(fake):
    fake([(200, TRIP)])
    r = client.post("/route", json=BODY)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["distance_km"] == 3.65
    assert data["duration_min"] == 9.0
    assert data["shape"][0] == [47.9188, 106.9176]
    assert data["steps"][1]["list_text"] == "400 метр яваад баруун тийш эргэнэ үү: Энхтайваны өргөн чөлөө"
    assert data["restriction"]["active_now"] is True
    assert data["warnings"] == [main.WARN_NO_ZONE]
    assert data["avoided_zone"] is False


def test_zone_is_excluded_when_restricted(fake):
    valhalla = fake([(200, TRIP)], zones=ZONE)
    r = client.post("/route", json=BODY)
    assert r.status_code == 200, r.text
    assert r.json()["avoided_zone"] is True
    sent = valhalla.requests[0]
    assert sent["exclude_polygons"] == ZONE.exclude_polygons()
    assert sent["alternates"] == 2
    assert "date_time" not in sent  # date_time-тай үед Valhalla alternates өгдөггүй


def test_zone_not_excluded_for_free_plate(fake):
    valhalla = fake([(200, TRIP)], zones=ZONE)
    r = client.post("/route", json={**BODY, "plate_digit": 2})
    assert r.json()["avoided_zone"] is False
    assert "exclude_polygons" not in valhalla.requests[0]


def test_endpoint_inside_zone_warns_instead_of_excluding(fake):
    valhalla = fake([(200, TRIP)], zones=ZONE)
    r = client.post("/route", json={**BODY, "end": {"lat": 47.915, "lon": 106.93}})
    assert main.WARN_ENDPOINT_IN_ZONE in r.json()["warnings"]
    assert "exclude_polygons" not in valhalla.requests[0]


def test_falls_back_when_no_detour_exists(fake):
    no_path = (400, {"error_code": 442, "error": "No path could be found for input"})
    valhalla = fake([no_path, (200, TRIP)], zones=ZONE)
    r = client.post("/route", json=BODY)
    assert r.status_code == 200
    assert main.WARN_NO_DETOUR in r.json()["warnings"]
    assert r.json()["avoided_zone"] is False
    assert "exclude_polygons" not in valhalla.requests[1]


def test_no_route_message(fake):
    fake([(400, {"error_code": 171, "error": "No suitable edges near location"})])
    r = client.post("/route", json={**BODY, "plate_digit": None})
    assert r.status_code == 404
    assert r.json()["detail"] == main.MSG_NO_ROUTE


def test_valhalla_down(monkeypatch):
    def refuse(request):
        raise httpx.ConnectError("connection refused")
    main.app.dependency_overrides[main.get_valhalla] = lambda: ValhallaClient(
        "http://valhalla", transport=httpx.MockTransport(refuse))
    try:
        r = client.post("/route", json=BODY)
    finally:
        main.app.dependency_overrides.clear()
    assert r.status_code == 503
    assert r.json()["detail"] == main.MSG_VALHALLA_DOWN


def test_restriction_endpoint():
    r = client.get("/restriction", params={"digit": 6, "at": "2026-10-26T12:00:00"})
    assert r.status_code == 200
    assert r.json()["active_now"] is True


def test_invalid_digit_rejected():
    assert client.get("/restriction", params={"digit": 12}).status_code == 422
