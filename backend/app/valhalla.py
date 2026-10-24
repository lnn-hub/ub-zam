"""Valhalla маршрутын серверийн клиент."""
from __future__ import annotations

from typing import Optional

import httpx


class ValhallaUnavailable(Exception):
    """Valhalla асаагүй эсвэл хариу өгөхгүй байна."""


class ValhallaError(Exception):
    def __init__(self, status: int, message: str, code: Optional[int] = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code


class ValhallaClient:
    def __init__(
        self,
        base_url: str,
        timeout_s: float = 15.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ):
        self.base_url = base_url
        self.timeout_s = timeout_s
        self.transport = transport

    async def route(self, body: dict) -> dict:
        return await self._post("/route", body)

    async def trace_attributes(self, body: dict) -> dict:
        """GPS мөрийг замын сүлжээнд тааруулж, замын хэсгүүдийг буцаана (map matching)."""
        return await self._post("/trace_attributes", body)

    async def _post(self, path: str, body: dict) -> dict:
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url, timeout=self.timeout_s, transport=self.transport
            ) as client:
                response = await client.post(path, json=body)
        except httpx.HTTPError as exc:
            raise ValhallaUnavailable(str(exc)) from exc
        if response.status_code != 200:
            try:
                data = response.json()
            except ValueError:
                data = {}
            raise ValhallaError(
                response.status_code,
                data.get("error", response.text[:200]),
                data.get("error_code"),
            )
        return response.json()


def build_route_body(
    start: tuple[float, float],
    end: tuple[float, float],
    exclude_polygons: Optional[list] = None,
) -> dict:
    """Гарах цагийг (date_time) Valhalla руу илгээхгүй: тэр үед Valhalla өөр маршрут
    (alternates) тооцдоггүй. Цагаас хамаарсан хугацааг traffic.py өөрөө тооцно."""
    body: dict = {
        "locations": [
            {"lat": start[0], "lon": start[1]},
            {"lat": end[0], "lon": end[1]},
        ],
        "costing": "auto",
        "units": "kilometers",
        # Түгжрэлийн өгөгдлөөр харьцуулахын тулд өөр 2 маршрут хүртэл авна.
        "alternates": 2,
    }
    if exclude_polygons:
        body["exclude_polygons"] = exclude_polygons
    return body
