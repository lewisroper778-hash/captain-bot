import pytest

from captain.verify import check

WEATHER = {"S1": "METAR EGCC 280320Z 27014KT 9999 BKN017 10/08 Q1015\nWind 270 true at 14 kt. QNH 1015 hPa (29.97 inHg).\nRWY 23R: headwind 11 kt, crosswind 9 kt from the right\nRunways: 05R/23L 10007 ft"}


@pytest.mark.parametrize("answer", [
    "Wind's 270 at 14 kt, so 23R gives you 11 kt on the nose [S1].", "About 9 knots across.", "QNH 1015 hPa, that's 29.97 inHg.", "The runway is 10,007 ft, or 3,050 m.",
    "Give it 2 minutes.", "Runway 23R, no problem.", "Cloud at 1,700 ft... call it seventeen hundred.", "You said 38 kt was your limit.",
])
def test_right_answers_pass(answer):
    known = "our limit is 38 kt, cloud 1700 ft"
    assert check(answer, WEATHER, known) == []


@pytest.mark.parametrize("answer,figure", [
    ("The crosswind is 24 kt [S1].", "24 kt"), ("QNH is 1032 hPa.", "1032 hPa"), ("Max tyre speed is 195 knots.", "195 knots"), ("It's 12,500 ft long.", "12,500 ft"), ("It came out in 2019 [S1].", "2019"),
])
def test_figures_from_nowhere_are_caught(answer, figure):
    assert [d.figure for d in check(answer, WEATHER)] == [figure]


def test_nothing_looked_up_means_nothing_to_compare():
    assert check("Max tyre speed is 195 knots.", {}) == []


def test_sources_that_disagree_are_noticed():
    evidence = {"S1": "The maximum demonstrated crosswind for takeoff on the A320 is 35 kt.", "S2": "Airbus lists the maximum demonstrated crosswind for A320 takeoff as 38 kt gusting."}
    doubts = check("The A320's demonstrated crosswind for takeoff is 38 kt [S2].", evidence)
    assert len(doubts) == 1 and "S1 says 35 kt" in doubts[0].why
    assert check("The A320's demonstrated crosswind for takeoff is 38 kt [S2].", {"S2": evidence["S2"]}) == []
    apart = {"S1": "Gear extension limit is 250 kt.", "S2": "Tyre speed limit is 195 kt."}
    assert check("The gear extension limit is 250 kt [S1].", apart) == []
