"""УБ Зам backend.

Ажиллуулах:  uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
Турших:      http://localhost:8000/docs
"""
from datetime import datetime
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from . import config, polyline, probes, restrictions, traffic
from .instructions_mn import build_steps
from .landmarks import Landmarks
from .search import Geocoder, GeocoderUnavailable
from .valhalla import ValhallaClient, ValhallaError, ValhallaUnavailable, build_route_body
from .zones import Zones

app = FastAPI(title="УБ Зам API", version="0.1.0")

RULES = restrictions.load_rules(config.RESTRICTIONS_FILE)
ZONES = Zones.load(config.ZONES_FILE)
LANDMARKS = Landmarks.load(config.LANDMARKS_FILE)
STORE = probes.ProbeStore(config.PROBES_DB)
GEOCODER = Geocoder(config.NOMINATIM_URL)

MSG_VALHALLA_DOWN = "Маршрутын сервер ажиллахгүй байна. Түр хүлээгээд дахин оролдоно уу."
MSG_NO_ROUTE = "Энэ хоёр цэгийн хооронд машины зам олдсонгүй. Цэгээ зам руу ойртуулаад дахин оролдоно уу."
MSG_ROUTE_FAILED = "Маршрут тооцоход алдаа гарлаа."
WARN_NO_ZONE = "Хязгаарлалтын бүсийн хил тохируулагдаагүй тул бүсийг тойрох маршрут тооцоогүй."
WARN_ENDPOINT_IN_ZONE = (
    "Эхлэх эсвэл очих цэг хязгаарлалтын бүсэд байна. "
    "Хязгаарлалтын цагаар энэ бүсэд машинаар явах боломжгүй."
)
WARN_NO_DETOUR = "Хязгаарлалтын бүсийг тойрох зам олдсонгүй. Энгийн маршрутыг харуулж байна."
MSG_SEARCH_DOWN = "Хайлт түр ажиллахгүй байна. Газрын зураг дээр дарж сонгоно уу."


def get_valhalla() -> ValhallaClient:
    return ValhallaClient(config.VALHALLA_URL, config.VALHALLA_TIMEOUT_S)


def get_geocoder() -> Geocoder:
    return GEOCODER


class LatLon(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)


class RouteRequest(BaseModel):
    start: LatLon
    end: LatLon
    plate_digit: Optional[int] = Field(None, ge=0, le=9, description="Машины дугаарын сүүлийн цифр")
    avoid_zone: bool = Field(True, description="Хязгаарлалтын цагаар бүсийг тойрох эсэх")
    depart_at: Optional[datetime] = Field(None, description="Гарах цаг. Хоосон бол одоо.")

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "start": {"lat": 47.9188, "lon": 106.9176},
                "end": {"lat": 47.8870, "lon": 106.9120},
                "plate_digit": 3,
            }]
        }
    }


class Restriction(BaseModel):
    plate_digit: int
    date: str
    rule: str
    restricted_today: bool
    active_now: bool
    hours: Optional[str]
    message: str


class Step(BaseModel):
    index: int
    type: int
    action: str
    text: str
    list_text: str
    street: Optional[str]
    length_m: int
    shape_index: int
    lat: float
    lon: float
    quiet: bool
    landmark: Optional[str]


class RouteResponse(BaseModel):
    distance_km: float
    duration_min: float = Field(..., description="Түгжрэлгүй үеийн хугацаа")
    shape: List[List[float]] = Field(..., description="[[lat, lon], ...]")
    steps: List[Step]
    restriction: Optional[Restriction]
    avoided_zone: bool
    warnings: List[str]
    alternatives: int = Field(1, description="Харьцуулсан маршрутын тоо")
    traffic_duration_min: Optional[float] = Field(
        None, description="Цуглуулсан түгжрэлийн өгөгдлөөр тооцсон хугацаа. Өгөгдөлгүй бол null."
    )
    traffic_coverage: float = Field(0.0, description="Түгжрэлийн өгөгдөлтэй хэсгийн урт / нийт урт")


class Place(BaseModel):
    name: str
    address: Optional[str]
    lat: float
    lon: float
    distance_m: Optional[int] = None


class ProbePointIn(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)
    time: float = Field(..., description="Unix секунд")
    accuracy: Optional[float] = Field(None, ge=0, description="GPS-ийн нарийвчлал, метр")


class ProbeUpload(BaseModel):
    points: List[ProbePointIn] = Field(..., max_length=5000)


class ProbeResult(BaseModel):
    accepted_points: int
    samples: int


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/restriction", response_model=Restriction)
async def get_restriction(
    digit: int = Query(..., ge=0, le=9, description="Дугаарын сүүлийн цифр"),
    at: Optional[datetime] = Query(None, description="Шалгах цаг. Хоосон бол одоо."),
):
    return restrictions.check(RULES, digit, at)


@app.get("/search", response_model=List[Place])
async def search(
    q: str = Query(..., min_length=2, max_length=100, description="Газрын нэр, хаяг"),
    lat: Optional[float] = Query(None, ge=-90, le=90, description="Хэрэглэгчийн байршил (зай тооцоход)"),
    lon: Optional[float] = Query(None, ge=-180, le=180),
    geocoder: Geocoder = Depends(get_geocoder),
):
    near = (lat, lon) if lat is not None and lon is not None else None
    try:
        return await geocoder.search(q, near)
    except GeocoderUnavailable:
        raise HTTPException(status_code=503, detail=MSG_SEARCH_DOWN)


async def _call_valhalla(valhalla: ValhallaClient, body: dict) -> dict:
    try:
        return await valhalla.route(body)
    except ValhallaUnavailable:
        raise HTTPException(status_code=503, detail=MSG_VALHALLA_DOWN)
    except ValhallaError as exc:
        # Valhalla 400 = цэг замаас хол, эсвэл зам олдсонгүй
        if exc.status == 400:
            raise HTTPException(status_code=404, detail=MSG_NO_ROUTE)
        raise HTTPException(status_code=502, detail=MSG_ROUTE_FAILED)


@app.post("/route", response_model=RouteResponse)
async def route(req: RouteRequest, valhalla: ValhallaClient = Depends(get_valhalla)):
    when = restrictions.to_local(RULES, req.depart_at)
    restriction = None
    warnings: List[str] = []
    exclude = None

    if req.plate_digit is not None:
        restriction = restrictions.check(RULES, req.plate_digit, when)
        if restriction["active_now"] and req.avoid_zone:
            if ZONES.empty:
                warnings.append(WARN_NO_ZONE)
            elif ZONES.contains(req.start.lat, req.start.lon) or ZONES.contains(req.end.lat, req.end.lon):
                warnings.append(WARN_ENDPOINT_IN_ZONE)
            else:
                exclude = ZONES.exclude_polygons()

    start, end = (req.start.lat, req.start.lon), (req.end.lat, req.end.lon)
    body = build_route_body(start, end, exclude)

    try:
        data = await _call_valhalla(valhalla, body)
    except HTTPException as exc:
        if exclude is None or exc.status_code != 404:
            raise
        # Бүсийг тойрох боломжгүй үед энгийн маршрутыг санал болгоно.
        warnings.append(WARN_NO_DETOUR)
        exclude = None
        data = await _call_valhalla(valhalla, build_route_body(start, end, None))

    trips = [data["trip"]] + [alt["trip"] for alt in data.get("alternates", [])]
    trip, estimate = await _fastest_with_traffic(valhalla, trips, when)
    response = _route_response(trip, restriction, exclude is not None, warnings)
    response["alternatives"] = len(trips)
    if estimate is not None and estimate.coverage > 0:
        response["traffic_duration_min"] = round(estimate.duration_s / 60, 1)
        response["traffic_coverage"] = round(estimate.coverage, 2)
    return response


async def _fastest_with_traffic(valhalla: ValhallaClient, trips: List[dict], when: datetime):
    """Маршрут бүрийн түгжрэлтэй хугацааг бидний өгөгдлөөр тооцож, хамгийн хурданыг сонгоно.

    Өгөгдөл огт байхгүй, эсвэл Valhalla хариу өгөхгүй бол Valhalla-гийн эхний маршрутыг буцаана.
    """
    if not STORE.has_data():
        return trips[0], None
    best = None
    for trip in trips:
        try:
            walked = await valhalla.trace_attributes(traffic.edge_walk_request(trip["legs"][0]["shape"]))
        except (ValhallaError, ValhallaUnavailable):
            continue
        est = traffic.estimate(walked.get("edges", []), STORE, when, trip["summary"]["time"])
        if best is None or est.duration_s < best[1].duration_s:
            best = (trip, est)
    return best if best is not None else (trips[0], None)


def _route_response(trip: dict, restriction: Optional[dict], avoided_zone: bool, warnings: List[str]) -> dict:
    leg = trip["legs"][0]
    shape = polyline.decode(leg["shape"], precision=6)
    summary = trip["summary"]

    return {
        "distance_km": round(summary["length"], 2),
        "duration_min": round(summary["time"] / 60, 1),
        "shape": [[round(lat, 6), round(lon, 6)] for lat, lon in shape],
        "steps": build_steps(leg["maneuvers"], shape, LANDMARKS),
        "restriction": restriction,
        "avoided_zone": avoided_zone,
        "warnings": warnings,
    }


@app.post("/probes", response_model=ProbeResult)
async def upload_probes(body: ProbeUpload, valhalla: ValhallaClient = Depends(get_valhalla)):
    """Навигацийн үеийн GPS мөрийг хүлээн авч, замын хэсэг бүрийн хурдыг нэгтгэнэ.

    Түүхий цэгүүдийг хадгалахгүй. Тааруулж чадаагүй мөрийг алдаа биш, 0 хэмжилт гэж үзнэ.
    """
    points = probes.trim_ends(probes.clean([
        probes.ProbePoint(p.lat, p.lon, p.time, p.accuracy) for p in body.points
    ]))
    if len(points) < probes.MIN_POINTS:
        return {"accepted_points": len(points), "samples": 0}
    try:
        data = await valhalla.trace_attributes(probes.trace_request(points))
    except ValhallaUnavailable:
        # Апп дараа дахин илгээж болно.
        raise HTTPException(status_code=503, detail=MSG_VALHALLA_DOWN)
    except ValhallaError:
        return {"accepted_points": len(points), "samples": 0}
    samples = probes.edge_speeds(data, points, RULES.tz)
    STORE.add(samples)
    STORE.add_geometries(probes.edge_geometries(data))
    return {"accepted_points": len(points), "samples": len(samples)}


class TrafficSegment(BaseModel):
    edge_id: int
    name: Optional[str] = Field(None, description="Гудамжны нэр")
    shape: List[List[float]] = Field(..., description="[[lat, lon], ...]")
    speed_kmh: float
    free_flow_kmh: float
    level: str = Field(..., description="free (ногоон) | slow (улбар шар) | jam (улаан) | stopped (хар улаан)")
    n: int = Field(..., description="Хэмжилтийн тоо")


MAX_BBOX_DEG = 0.6  # Улаанбаатарыг бүхэлд нь хамрахуйц


@app.get("/traffic/map", response_model=List[TrafficSegment])
async def traffic_map(
    south: float = Query(..., ge=-90, le=90),
    west: float = Query(..., ge=-180, le=180),
    north: float = Query(..., ge=-90, le=90),
    east: float = Query(..., ge=-180, le=180),
    at: Optional[datetime] = Query(None, description="Цаг. Хоосон бол одоо."),
):
    """Газрын зураг дээр түгжрэлийг өнгөөр харуулах замын хэсгүүд."""
    if north <= south or east <= west or north - south > MAX_BBOX_DEG or east - west > MAX_BBOX_DEG:
        raise HTTPException(status_code=422, detail="Газрын зургийн хүрээ буруу эсвэл хэт том байна.")
    when = restrictions.to_local(RULES, at)
    return traffic.traffic_map(STORE, when, (south, west, north, east))


@app.get("/traffic/summary")
async def traffic_summary():
    """Хэдэн замын хэсэгт, нийт хэдэн хэмжилт цугласан."""
    return STORE.summary()


@app.get("/traffic/edges/{edge_id}")
async def traffic_edge(edge_id: int):
    """Нэг замын хэсгийн гараг, 5 минут бүрийн дундаж хурд."""
    return STORE.edge_profile(edge_id)
