"""A rhythm that grows and shrinks with the level: everything a building uses falls by a third from one day on."""
import random
from datetime import datetime, timedelta

import pytest

from brillq_digest import profile_series
from brillq_digest.changes import Change
from brillq_digest.series import _rhythm, _to_the_day, _without_season

MONDAY = datetime(2026, 1, 5)
HOURS = [MONDAY + timedelta(hours=hour) for hour in range(24 * 7 * 20)]


def office(seed, day, share=1.0, less=0.0, growth=0.0):
    """Twenty weeks of an office that is busy from 7 to 18 on working days. From ``day`` on, what it uses is a ``share`` of
    that and ``less`` by the same amount at every hour."""
    r, values = random.Random(seed), []
    for hour, at in enumerate(HOURS):
        value = 60.0 if at.weekday() < 5 and 7 <= at.hour < 18 else 18.0
        value *= 1 + growth * hour / len(HOURS)
        if hour >= 24 * day:
            value = value * share - less
        values.append(value * r.uniform(0.95, 1.05))
    return values


def moments(values):
    return [(change["kind"], str(HOURS[change["index"]])) for change in profile_series(values, HOURS)["changes"]]


@pytest.mark.parametrize("day", [48, 54, 55, 56, 69, 90, 96])  # each day of the week once
@pytest.mark.parametrize(("share", "less"), [(0.67, 0), (1.5, 0), (1, 8)])
def test_the_day_is_right_when_everything_changes_by_a_share_or_by_an_amount(day, share, less):
    profile = profile_series(office(day, day, share, less), HOURS)
    assert [(change["kind"], change["index"]) for change in profile["changes"]] == [("level", 24 * day)]
    assert profile["anomaly_count"] <= 1


def test_a_wrong_reading_stays_the_only_anomaly():
    values = office(5, 84, 0.67)
    values[1000] = 400
    profile = profile_series(values, HOURS)
    assert [event["value"] for event in profile["anomalies"]] == [400] and profile["anomaly_count"] == 1
    assert [change["index"] for change in profile["changes"]] == [24 * 84]


def test_a_third_shift_is_told_in_a_factory_that_grows():
    values = office(3, 200, growth=0.5)
    for hour, at in enumerate(HOURS):
        if hour >= 24 * 84 and at.weekday() < 5 and at.hour < 6:
            values[hour] += 30
    (change,) = [change for change in profile_series(values, HOURS)["changes"] if change["kind"] == "level"]
    assert change["index"] == 24 * 84 and change["hours"]


def test_the_rhythm_is_a_share_of_the_level_where_that_leaves_less():
    places = range(40)
    swings = [level * (1.5 if place % 4 == 0 else 1.0) for place, level in zip(places, [10.0] * 20 + [40.0] * 20)]
    usual, shares = _rhythm(swings, places, 4)
    assert shares and usual[0] == pytest.approx(4 / 3) and usual[1] == pytest.approx(8 / 9)
    assert _without_season(swings, places, 4) == pytest.approx([11.25] * 20 + [45.0] * 20)
    steady = [level + (5.0 if place % 4 == 0 else 0.0) for place, level in zip(places, [10.0] * 20 + [40.0] * 20)]
    assert _rhythm(steady, places, 4) == ({0: 3.75, 1: -1.25, 2: -1.25, 3: -1.25}, False)
    assert _without_season(steady, places, 4) == pytest.approx([11.25] * 20 + [41.25] * 20)


@pytest.mark.parametrize("low", [0.0, 0.02, -3.0])
def test_a_place_that_brings_nothing_says_nothing_about_the_level(low):
    values = [level * (1.0 if place % 4 == 0 else low) for place, level in enumerate([10.0] * 20 + [40.0] * 20)]
    assert not _rhythm(values, range(40), 4)[1]


@pytest.mark.parametrize("day", [122, 150, 166, 191, 206, 222])  # the sixth, fourth, sixth, third, fourth and sixth of a week
@pytest.mark.parametrize("share", [0.67, 1.4])
def test_the_day_is_told_and_not_the_monday_of_its_week(day, share):
    """What a shop sells each day of a year: more or less from one day on, in the middle of a week."""
    r, days = random.Random(day), [MONDAY + timedelta(days=k) for k in range(364)]
    values = [[100, 95, 98, 104, 130, 180, 40][at.weekday()] * (share if k >= day else 1) * r.lognormvariate(0, 0.05) for k, at in enumerate(days)]
    (change,) = profile_series(values, days)["changes"]
    assert (change["kind"], change["index"]) == ("level", day)
    assert change["before"] == pytest.approx(107, rel=0.03) and change["after"] == pytest.approx(107 * share, rel=0.03)


def test_changes_in_whole_weeks_stay_in_their_order():
    """Two changes that are close to each other take one day each, and never the same."""
    change = Change(0, "level", 2.0, 1.0)
    figures = [(change._replace(at=at), 1.0, 2.0) for at in (1, 2)]
    places = range(40)
    for single, begun in (([10], [0, 10, 14, 21]), ([8, 15], [0, 8, 14, 21]), ([16], [0, 7, 16, 21]), ([30], [0, 7, 14, 21])):
        spots = [0, 7, 14, 21]
        _to_the_day(figures, spots, single, places, 7)
        assert spots == begun, single
