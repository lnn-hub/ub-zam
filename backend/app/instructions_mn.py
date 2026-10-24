"""Valhalla-гийн маневрыг монгол заавар болгох.

Маневр бүрт:
  action    — "баруун тийш эргэнэ үү" (дуут зааварт "300 метрийн дараа" гэдгийн ард залгана)
  text      — дэлгэцэнд харуулах бүтэн өгүүлбэр, гудамжны нэртэй
  list_text — маршрутын жагсаалтад: "300 метр яваад баруун тийш эргэнэ үү"

Маневрын төрлүүд:
https://valhalla.github.io/valhalla/api/turn-by-turn/api-reference/#maneuver-types
"""
from __future__ import annotations

from typing import Optional, Sequence

from .landmarks import Landmarks

START = {1, 2, 3}
DESTINATION = {4, 5, 6}
ROUNDABOUT_ENTER = 26
# "Шулуун яв" төрлийн маневрыг урьдчилж хэлэхгүй, зөвхөн тухайн цэг дээр нь хэлнэ.
QUIET = {7, 8, 22, 27}
# Эдгээр эргэлтэд уулзварын нэрийг нэмнэ.
LANDMARK_TYPES = {9, 10, 11, 12, 13, 14, 15, 16}

ACTIONS = {
    7: "шулуун үргэлжлүүлнэ үү",
    8: "шулуун явна уу",
    9: "баруун тийш бага зэрэг эргэнэ үү",
    10: "баруун тийш эргэнэ үү",
    11: "баруун тийш огцом эргэнэ үү",
    12: "баруун талаар эргэж буцна уу",
    13: "зүүн талаар эргэж буцна уу",
    14: "зүүн тийш огцом эргэнэ үү",
    15: "зүүн тийш эргэнэ үү",
    16: "зүүн тийш бага зэрэг эргэнэ үү",
    17: "шулуун явж салаа зам руу орно уу",
    18: "баруун талын салаа зам руу орно уу",
    19: "зүүн талын салаа зам руу орно уу",
    20: "баруун талын гарцаар гарна уу",
    21: "зүүн талын гарцаар гарна уу",
    22: "салаа зам дээр шулуун явна уу",
    23: "салаа зам дээр баруун тийш барина уу",
    24: "салаа зам дээр зүүн тийш барина уу",
    25: "урсгалд нийлнэ үү",
    27: "тойргоос гарна уу",
    28: "гатлага онгоцонд сууна уу",
    29: "гатлага онгоцноос буух",
    37: "баруун талын урсгалд нийлнэ үү",
    38: "зүүн талын урсгалд нийлнэ үү",
}
FALLBACK_ACTION = "үргэлжлүүлэн явна уу"

DIRECTIONS = {
    "north": "хойд",
    "northeast": "зүүн хойд",
    "east": "зүүн",
    "southeast": "зүүн өмнөд",
    "south": "өмнөд",
    "southwest": "баруун өмнөд",
    "west": "баруун",
    "northwest": "баруун хойд",
}

ARRIVED = "Та зорьсон газартаа ирлээ"
DESTINATION_SIDE = {5: "Баруун талд тань байна", 6: "Зүүн талд тань байна"}

# Тооны сүүлийн цифрээр эгшиг зохицох: 1 дэх, 2 дахь, 4 дэх, 9 дэх ...
_ORDINAL_SUFFIX = {1: "дэх", 4: "дэх", 9: "дэх"}


# ---------- Зай ----------

def round_distance_m(meters: float) -> int:
    """Хэлэхэд эвтэйхэн болгож тоймлох: 10, 50, 100 эсвэл 1000 м-ээр."""
    meters = max(0.0, meters)
    if meters < 100:
        step = 10
    elif meters < 500:
        step = 50
    elif meters < 10_000:
        step = 100
    else:
        step = 1000
    return max(int(meters / step + 0.5) * step, 10)


def _spoken(meters: float, km_word: str, m_word: str) -> str:
    km, rest = divmod(round_distance_m(meters), 1000)
    if km == 0:
        return f"{rest} {m_word}"
    if rest == 0:
        return f"{km} {km_word}"
    return f"{km} километр {rest} {m_word}"


def distance_ahead(meters: float) -> str:
    """"300 метрийн дараа", "1 километр 200 метрийн дараа"."""
    return _spoken(meters, "километрийн дараа", "метрийн дараа")


def distance_travel(meters: float) -> str:
    """"300 метр яваад", "2 километр яваад"."""
    return _spoken(meters, "километр яваад", "метр яваад")


def distance_label(meters: float) -> str:
    """Дэлгэцэнд: "300 м", "1.2 км"."""
    if meters < 1000:
        return f"{round_distance_m(meters)} м"
    return f"{meters / 1000:.1f} км"


def ordinal(n: int) -> str:
    return f"{n} {_ORDINAL_SUFFIX.get(n % 10, 'дахь')}"


def capitalize_first(s: str) -> str:
    return s[:1].upper() + s[1:]


# ---------- Маневр ----------

def maneuver_action(maneuver: dict, landmark_from: Optional[str] = None) -> str:
    mtype = maneuver.get("type", 0)
    if mtype in START:
        direction = DIRECTIONS.get(maneuver.get("begin_cardinal_direction", ""))
        return f"{direction} зүг рүү хөдөлнө үү" if direction else "хөдөлнө үү"
    if mtype in DESTINATION:
        return "зорьсон газартаа хүрнэ"
    if mtype == ROUNDABOUT_ENTER:
        exit_count = maneuver.get("roundabout_exit_count")
        if exit_count:
            return f"тойрогт орж, {ordinal(exit_count)} гарцаар гарна уу"
        return "тойрогт орно уу"
    action = ACTIONS.get(mtype, FALLBACK_ACTION)
    if landmark_from and mtype in LANDMARK_TYPES:
        return f"{landmark_from} {action}"
    return action


def _street(maneuver: dict) -> Optional[str]:
    names = maneuver.get("street_names") or maneuver.get("begin_street_names") or []
    return names[0] if names else None


def maneuver_text(maneuver: dict, action: str) -> str:
    mtype = maneuver.get("type", 0)
    if mtype in DESTINATION:
        side = DESTINATION_SIDE.get(mtype)
        return f"{ARRIVED}. {side}" if side else ARRIVED
    street = _street(maneuver)
    text = capitalize_first(action)
    return f"{text}: {street}" if street else text


def build_steps(
    maneuvers: Sequence[dict],
    shape: Sequence[tuple[float, float]],
    landmarks: Optional[Landmarks] = None,
) -> list[dict]:
    """Valhalla-гийн маневрын жагсаалтыг аппад өгөх алхмууд болгоно.

    `length` нь Valhalla-д км-ээр (units=kilometers) бөгөөд энэ маневраас дараагийнх хүртэлх зай.
    """
    steps: list[dict] = []
    last_index = len(shape) - 1
    for i, m in enumerate(maneuvers):
        shape_index = min(max(m.get("begin_shape_index", 0), 0), last_index)
        lat, lon = shape[shape_index]
        uses_landmark = landmarks is not None and m.get("type") in LANDMARK_TYPES
        landmark = landmarks.nearest(lat, lon) if uses_landmark else None
        action = maneuver_action(m, landmark.from_phrase if landmark else None)
        text = maneuver_text(m, action)
        if i == 0:
            list_text = text
        else:
            travel = distance_travel(steps[-1]["length_m"])
            if m.get("type") in DESTINATION:
                list_text = f"{travel} зорьсон газартаа хүрнэ"
            else:
                street = _street(m)
                list_text = f"{travel} {action}" + (f": {street}" if street else "")
        steps.append({
            "index": i,
            "type": m.get("type", 0),
            "action": action,
            "text": text,
            "list_text": list_text,
            "street": _street(m),
            "length_m": int(round(m.get("length", 0.0) * 1000)),
            "shape_index": shape_index,
            "lat": lat,
            "lon": lon,
            "quiet": m.get("type") in QUIET,
            "landmark": landmark.name if landmark else None,
        })
    return steps
