import asyncio
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.search import Geocoder

NOMINATIM_REPLY = [
    {
        "name": "Зайсан",
        "display_name": "Зайсан, Хан-Уул, Улаанбаатар, 17000, Монгол Улс",
        "lat": "47.8870",
        "lon": "106.9120",
    },
    {
        "name": "",
        "display_name": "Улсын их дэлгүүр, Энхтайваны өргөн чөлөө, Чингэлтэй, Улаанбаатар, Монгол Улс",
        "lat": "47.9155",
        "lon": "106.9050",
    },
]


def geocoder(requests, reply=NOMINATIM_REPLY, status=200, min_interval_s=0.0):
    def handler(request):
        requests.append(request)
        return httpx.Response(status, json=reply)
    return Geocoder("http://nominatim", min_interval_s=min_interval_s, transport=httpx.MockTransport(handler))


def test_parses_places_and_sends_policy_params():
    requests = []
    places = asyncio.run(geocoder(requests).search("Зайсан"))
    assert places[0] == {"name": "Зайсан", "address": "Хан-Уул, Улаанбаатар, 17000", "lat": 47.887, "lon": 106.912}
    assert places[1]["name"] == "Улсын их дэлгүүр"  # name хоосон бол display_name-ийн эхний хэсэг
    params = requests[0].url.params
    assert params["countrycodes"] == "mn"
    assert params["accept-language"] == "mn"
    assert requests[0].headers["user-agent"].startswith("UBZam/")


def test_results_are_cached():
    requests = []
    g = geocoder(requests)
    asyncio.run(g.search("Зайсан"))
    asyncio.run(g.search("  зайсан "))
    assert len(requests) == 1


def test_distance_from_user():
    places = asyncio.run(geocoder([]).search("Зайсан", near=(47.9188, 106.9176)))
    assert 3_000 < places[0]["distance_m"] < 4_000


def test_throttles_to_one_request_per_interval():
    g = geocoder([], min_interval_s=0.2)

    async def two_searches():
        await asyncio.gather(g.search("a1"), g.search("b2"))

    started = time.monotonic()
    asyncio.run(two_searches())
    assert time.monotonic() - started >= 0.2


@pytest.fixture
def client_with(monkeypatch):
    def install(g):
        main.app.dependency_overrides[main.get_geocoder] = lambda: g
        return TestClient(main.app)
    yield install
    main.app.dependency_overrides.clear()


def test_search_endpoint(client_with):
    client = client_with(geocoder([]))
    r = client.get("/search", params={"q": "Зайсан", "lat": 47.9188, "lon": 106.9176})
    assert r.status_code == 200
    assert r.json()[0]["name"] == "Зайсан"
    assert r.json()[0]["distance_m"] > 0


def test_search_upstream_down(client_with):
    client = client_with(geocoder([], status=503))
    r = client.get("/search", params={"q": "Зайсан"})
    assert r.status_code == 503
    assert r.json()["detail"] == main.MSG_SEARCH_DOWN


def test_search_query_too_short(client_with):
    client = client_with(geocoder([]))
    assert client.get("/search", params={"q": "З"}).status_code == 422
