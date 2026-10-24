"""Газар хайх — OpenStreetMap Nominatim.

Nominatim-ийн нийтийн серверийн дүрэм (https://operations.osmfoundation.org/policies/nominatim/):
- секундэд 1-ээс олон хүсэлт илгээхгүй, үр дүнг кэшлэнэ
- аппыг тодорхойлох User-Agent заавал
- бичих бүрт хайх (autocomplete) хориотой, тиймээс апп Enter дарахад л хайна
Хэрэглэгч олширвол өөрийн Nominatim эсвэл Photon сервер рүү NOMINATIM_URL-ээр шилжинэ.
"""
from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from typing import Optional

import httpx

from .geo import haversine_m

# Улаанбаатарыг хамарсан хүрээ: lon1, lat1, lon2, lat2. Эндэх үр дүнг эхэнд гаргана.
UB_VIEWBOX = "106.60,48.05,107.30,47.75"
USER_AGENT = "UBZam/0.1 (+https://github.com/lnn-hub/ub-zam)"


class GeocoderUnavailable(Exception):
    pass


class Geocoder:
    def __init__(
        self,
        base_url: str = "https://nominatim.openstreetmap.org",
        min_interval_s: float = 1.0,
        cache_size: int = 1000,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ):
        self.base_url = base_url
        self.min_interval_s = min_interval_s
        self.cache_size = cache_size
        self.transport = transport
        self._cache: "OrderedDict[str, list[dict]]" = OrderedDict()
        self._next_slot = 0.0

    async def search(self, query: str, near: Optional[tuple[float, float]] = None) -> list[dict]:
        key = " ".join(query.lower().split())
        places = self._cache.get(key)
        if places is None:
            places = await self._fetch(query)
            self._cache[key] = places
            if len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)
        else:
            self._cache.move_to_end(key)
        if near is None:
            return places
        return [
            {**p, "distance_m": round(haversine_m(near[0], near[1], p["lat"], p["lon"]))}
            for p in places
        ]

    async def _throttle(self) -> None:
        # Хүсэлт бүрт цаг "захиална": await-ын өмнө утгыг шинэчилдэг тул зэрэг ирсэн хүсэлтүүд ч дараалалд орно.
        now = time.monotonic()
        slot = max(now, self._next_slot)
        self._next_slot = slot + self.min_interval_s
        if slot > now:
            await asyncio.sleep(slot - now)

    async def _fetch(self, query: str) -> list[dict]:
        await self._throttle()
        params = {
            "q": query,
            "format": "jsonv2",
            "countrycodes": "mn",
            "accept-language": "mn",
            "viewbox": UB_VIEWBOX,
            "limit": "8",
        }
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=10,
                transport=self.transport,
                headers={"User-Agent": USER_AGENT},
            ) as client:
                response = await client.get("/search", params=params)
                response.raise_for_status()
                items = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise GeocoderUnavailable(str(exc)) from exc
        return [_place(item) for item in items]


def _place(item: dict) -> dict:
    parts = [p.strip() for p in item.get("display_name", "").split(",") if p.strip()]
    name = item.get("name") or (parts[0] if parts else "")
    rest = [p for p in parts if p != name and p != "Монгол Улс"]
    return {
        "name": name,
        "address": ", ".join(rest[:3]) or None,
        "lat": float(item["lat"]),
        "lon": float(item["lon"]),
    }
