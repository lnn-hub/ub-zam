import pytest

from app.instructions_mn import (
    build_steps,
    distance_ahead,
    distance_label,
    distance_travel,
    maneuver_action,
    ordinal,
    round_distance_m,
)
from app.landmarks import Landmark, Landmarks


@pytest.mark.parametrize("meters, expected", [
    (3, 10), (44, 40), (45, 50), (163, 150), (176, 200), (480, 500),
    (1240, 1200), (1250, 1300), (12_400, 12_000),
])
def test_round_distance(meters, expected):
    assert round_distance_m(meters) == expected


def test_distance_phrases():
    assert distance_ahead(300) == "300 метрийн дараа"
    assert distance_ahead(1200) == "1 километр 200 метрийн дараа"
    assert distance_ahead(2000) == "2 километрийн дараа"
    assert distance_travel(310) == "300 метр яваад"
    assert distance_travel(2040) == "2 километр яваад"
    assert distance_label(260) == "250 м"
    assert distance_label(1240) == "1.2 км"


def test_ordinal_vowel_harmony():
    assert ordinal(1) == "1 дэх"
    assert ordinal(2) == "2 дахь"
    assert ordinal(4) == "4 дэх"
    assert ordinal(3) == "3 дахь"


def test_actions():
    assert maneuver_action({"type": 10}) == "баруун тийш эргэнэ үү"
    assert maneuver_action({"type": 15}) == "зүүн тийш эргэнэ үү"
    assert maneuver_action({"type": 13}) == "зүүн талаар эргэж буцна уу"
    assert maneuver_action({"type": 26, "roundabout_exit_count": 2}) == "тойрогт орж, 2 дахь гарцаар гарна уу"
    assert maneuver_action({"type": 1, "begin_cardinal_direction": "north"}) == "хойд зүг рүү хөдөлнө үү"
    assert maneuver_action({"type": 999}) == "үргэлжлүүлэн явна уу"


def test_landmark_only_for_turns():
    lm = "Их дэлгүүрийн уулзвараас"
    assert maneuver_action({"type": 10}, lm) == "Их дэлгүүрийн уулзвараас баруун тийш эргэнэ үү"
    assert maneuver_action({"type": 8}, lm) == "шулуун явна уу"


SHAPE = [(47.9188, 106.9176), (47.9150, 106.9176), (47.9150, 106.9100), (47.8870, 106.9120)]
MANEUVERS = [
    {"type": 1, "begin_cardinal_direction": "south", "street_names": ["Чингисийн өргөн чөлөө"],
     "length": 0.42, "begin_shape_index": 0},
    {"type": 10, "street_names": ["Энхтайваны өргөн чөлөө"], "length": 0.57, "begin_shape_index": 1},
    {"type": 15, "length": 3.1, "begin_shape_index": 2},
    {"type": 5, "length": 0.0, "begin_shape_index": 3},
]


def test_build_steps():
    steps = build_steps(MANEUVERS, SHAPE)
    assert [s["text"] for s in steps] == [
        "Өмнөд зүг рүү хөдөлнө үү: Чингисийн өргөн чөлөө",
        "Баруун тийш эргэнэ үү: Энхтайваны өргөн чөлөө",
        "Зүүн тийш эргэнэ үү",
        "Та зорьсон газартаа ирлээ. Баруун талд тань байна",
    ]
    assert [s["list_text"] for s in steps] == [
        "Өмнөд зүг рүү хөдөлнө үү: Чингисийн өргөн чөлөө",
        "400 метр яваад баруун тийш эргэнэ үү: Энхтайваны өргөн чөлөө",
        "600 метр яваад зүүн тийш эргэнэ үү",
        "3 километр 100 метр яваад зорьсон газартаа хүрнэ",
    ]
    assert steps[1]["length_m"] == 570
    assert steps[1]["lat"] == 47.9150 and steps[1]["shape_index"] == 1
    assert steps[3]["action"] == "зорьсон газартаа хүрнэ"


def test_build_steps_with_landmark():
    landmarks = Landmarks([Landmark("Их дэлгүүрийн уулзвар", "Их дэлгүүрийн уулзвараас",
                                    47.91502, 106.91758, 60)])
    steps = build_steps(MANEUVERS, SHAPE, landmarks)
    assert steps[1]["action"] == "Их дэлгүүрийн уулзвараас баруун тийш эргэнэ үү"
    assert steps[1]["landmark"] == "Их дэлгүүрийн уулзвар"
    assert steps[2]["landmark"] is None
