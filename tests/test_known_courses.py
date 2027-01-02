"""Offices, factories, shops and roofs of which it is known what happened in them. The digest has to tell that, with the
levels that a person would compute from the same rows, and nothing that did not happen."""

import math
import random
import re
from datetime import datetime, timedelta

import pytest

from brillq_digest import digest_series, profile_series
from brillq_digest.changes import lasting_changes

MONDAY = datetime(2025, 3, 3)


def every(hours, points, start=MONDAY):
    return [start + timedelta(hours=hours * i) for i in range(points)]


def office(weeks, seed, shut=()):
    """What an office takes in each hour in kWh: most from 7 to 18 on working days that are not ``shut``."""
    rng, times = random.Random(seed), every(1, 168 * weeks)
    busy = [t.weekday() < 5 and 7 <= t.hour < 18 and (t - MONDAY).days not in shut for t in times]
    return [round((230 if b else 40) * rng.lognormvariate(0, 0.06), 1) for b in busy], times


def factory(weeks, night_from, seed, clock=False):
    """Two shifts from 6 to 22 on working days, and a third one in the nights that follow them from one week on. By the
    ``clock``, the nights before it are not quite the same either."""
    rng, times = random.Random(seed), every(1, 168 * weeks)
    values = []
    for t in times:
        since = t - MONDAY - timedelta(hours=6)  # a working day begins at 6
        works = since.days % 7 < 5 and (since.seconds < 16 * 3600 or since.days >= 7 * night_from)
        values.append(round((420 if works else 120) * rng.lognormvariate(0, 0.05 + 0.03 * clock), 1))
    return values, times


def sales(years, seed, season=0.35, more=1.0, more_from=10**9):
    """What a shop sells each day: most on Saturdays, little on Sundays, and up to a third more in winter than in between."""
    rng, times = random.Random(seed), every(24, round(365 * years), datetime(2022, 1, 1))
    of_day = (1, 0.95, 1, 1.05, 1.3, 1.6, 0.4)
    return [round(1000 * of_day[t.weekday()] * (1 + season * math.cos(2 * math.pi * (i + 15) / 365.25)) * (1 + 0.0004 * i)
                  * rng.lognormvariate(0, 0.08) * (more if i >= more_from else 1), 2) for i, t in enumerate(times)], times


def evening(days, seed, at=None):
    """What a house takes in each hour: most at 19 or 20, and every hour varies by a quarter of what is usual for it.
    Three times as much as usual in the hour ``at``."""
    rng, times = random.Random(seed), every(1, 24 * days)
    usual = [0.25 + 0.55 * math.exp(-((t.hour - 19.5) ** 2) / 6) + 0.3 * math.exp(-((t.hour - 7.5) ** 2) / 2) for t in times]
    return [round(u * (3 if i == at else rng.lognormvariate(0, 0.25)), 3) for i, u in enumerate(usual)], times


def growing(days, seed, more, from_day=None):
    """A shop that is open from 8 to 20 on six days and takes in ``more`` at the end than at first, or from one day on."""
    rng, times = random.Random(seed), every(1, 24 * days)
    part = [(t - MONDAY).days / days if from_day is None else float((t - MONDAY).days >= from_day) for t in times]
    return [round(100 * (1 + more * p) * (1 + 0.5 * math.sin(math.pi * (t.hour - 8) / 12)) * rng.lognormvariate(0, 0.2), 2)
            if 8 <= t.hour < 20 and t.weekday() < 6 else 0.0 for p, t in zip(part, times)], times


def mean(values):
    return sum(values) / len(values)


def line(text, title):
    return next((x for x in text.split("\n") if x.startswith(title)), "")


@pytest.mark.parametrize("seed", range(4))
def test_an_office_that_is_shut_for_two_weeks_has_one_level_while_it_is(seed):
    values, times = office(12, seed, shut=range(42, 56))
    first, second = profile_series(values, times)["changes"]
    assert (first["at"], second["at"]) == ("2025-04-14", "2025-04-28") and first["kind"] == second["kind"] == "level"
    shut, week = mean(values[42 * 24:56 * 24]), 168
    assert first["after"] == pytest.approx(shut) == second["before"] and shut < 41
    assert first["before"] == pytest.approx(mean(values[42 * 24 - week:42 * 24])) and second["after"] == pytest.approx(mean(values[56 * 24:56 * 24 + week]))
    text = digest_series(values, times)
    levels = rf"at 2025-04-14 {first['before']:.4g} -> ([\d.]+); at 2025-04-28 \1 -> {second['after']:.4g}"
    assert re.fullmatch(rf"Level shifts \(mean of whole weeks\): {levels}\.", re.sub(r" \(most of it at [^)]*\)", "", line(text, "Level shifts")))


def test_days_are_told_where_no_whole_week_fits():
    values, times = office(12, 1, shut=range(79, 84))
    text = digest_series(values, times)
    days = mean(values[79 * 24:])
    assert re.match(rf"Level shifts \(mean of whole weeks\): at 2025-05-2[01](?: \d\d:00)? [\d.]+ -> {days:.4g} \(of 5 days\)", line(text, "Level shifts")), text


def test_the_levels_of_a_rise_are_those_right_beside_the_step():
    """Eight more each week, and 55 more from one day on: four weeks on each side would tell 32 more than that."""
    rng, times = random.Random(2), every(1, 168 * 9)
    values = [500 + 8 * i / 168 + 120 * math.sin(2 * math.pi * (t.hour - 8) / 24) + (55 if i >= 35 * 24 else 0) + rng.gauss(0, 8) for i, t in enumerate(times)]
    [change] = [c for c in profile_series(values, times)["changes"] if c["kind"] == "level"]
    assert change["before_of"] == change["after_of"] == "1 week" and 55 < change["after"] - change["before"] < 55 + 2 * 8


def test_a_week_in_which_the_meter_stood_still_is_no_whole_week():
    rng, times = random.Random(4), every(1, 24 * 90)
    values = [round(0.8 + 0.4 * math.sin(2 * math.pi * (t.hour - 12) / 24) + rng.uniform(0, 0.5) + 0.9 * (i >= 60 * 24), 3) for i, t in enumerate(times)]
    values[55 * 24:58 * 24] = [0.0] * 72
    [change] = profile_series(values, times)["changes"]
    assert change["at"] == "2025-05-02" and 1.0 < change["before"] < 1.1 and 1.9 < change["after"] < 2.0


def test_a_wrong_reading_beside_a_change_is_left_out_and_the_line_says_so():
    days = every(24, 200)
    prices = [9.99] * 120 + [12.99] * 80
    prices[118] = 9990.0
    assert line(digest_series(prices, days), "Level shifts") == "Level shifts (mean of whole weeks without outliers): at 2025-07-01 9.99 -> 12.99."
    values, times = office(8, 3)
    values[10 * 24 + 12] = 400.0  # much, but as far away as an evening is from a noon
    assert "without outliers" not in line(digest_series(values, times), "Level shifts")


def test_what_the_values_do_not_show_is_no_level_shift():
    """Mostly ten, and now and then a hundred times as much: the levels without these differ, the means do not."""
    for seed in range(4):
        rng = random.Random(seed)
        values = [round((10 if i < 400 else 8) + 2 * rng.random() + (rng.random() < (0.04 if i < 400 else 0.046)) * 50, 2) for i in range(800)]
        for change in profile_series(values, every(1, 800))["changes"]:
            assert change["kind"] == "trend" or abs(change["after"] - change["before"]) >= 0.9, (seed, change)


def test_points_are_counted_where_there_are_no_days():
    values = [10.0 + i % 3 / 10 for i in range(90)] + [14.0 + i % 3 / 10 for i in range(8)]
    assert line(digest_series(values), "Level shifts") == "Level shifts (mean of up to 10 points): at #90 10.11 -> 14.09."


@pytest.mark.parametrize("seed", range(3))
def test_a_smooth_year_is_no_row_of_steps(seed):
    """Two and three years of daily sales, which do not show what is usual in a month: they turn, and do not jump."""
    for years in (1.5, 2, 3):
        profile = profile_series(*sales(years, seed))
        assert profile["changes"] and {c["kind"] for c in profile["changes"]} == {"trend"}, (years, profile["changes"])
    [change] = [c for c in profile_series(*sales(2, seed, 0, 1.3, 400))["changes"] if c["kind"] == "level"]
    assert abs(change["index"] - 400) <= 2


def test_growth_that_gets_faster_is_a_trend_and_a_fall_within_one_year_is_a_level_shift():
    years = [datetime(1950 + i, 1, 1) for i in range(40)]
    smooth = [round(1000 * 1.08**i * (1 + 0.02 * math.sin(7 * i)), 1) for i in range(40)]
    assert {c["kind"] for c in profile_series(smooth, years)["changes"]} == {"trend"}
    fell = [y if i < 25 else y / 8 for i, y in enumerate(smooth)]
    assert [c["at"] for c in profile_series(fell, years)["changes"] if c["kind"] == "level"] == ["1975-01-01"]


@pytest.mark.parametrize("weeks", [3, 4, 5, 6])
def test_a_holiday_in_a_few_weeks_changes_nothing_that_lasts(weeks):
    """A Monday on which nobody works is an anomaly, and the slope of a day and a half is no trend."""
    for seed in range(4):
        for shut in ((), (7 * (weeks // 2),), (7 * (weeks // 2) + 2,)):
            profile = profile_series(*office(weeks, seed, shut))
            assert profile["changes"] == [] and profile["trend"]["direction"] == "flat", (seed, shut, profile["changes"])


def test_days_that_lack_an_hour_are_no_level_of_their_own():
    """Without an hour of the night, the plain mean of a day is higher, and nothing has changed."""
    for seed in range(4):
        rows = [(t, v) for t, v in zip(*reversed(office(8, seed))) if (t - MONDAY).days < 48 or t.hour != 3]
        assert profile_series([v for _, v in rows], [t for t, _ in rows])["changes"] == [], seed


@pytest.mark.parametrize(("weeks", "night_from"), [(12, 4), (12, 6), (12, 8), (16, 8), (20, 10)])
def test_a_third_shift_is_told_whenever_it_begins(weeks, night_from):
    for seed in range(2):
        for clock in (False, True):
            values, times = factory(weeks, night_from, seed, clock)
            [change] = profile_series(values, times)["changes"]
            assert change["kind"] == "level" and abs(change["index"] - 168 * night_from) <= 48, (seed, clock, change)
            at, near = change["index"], 168 * int(change["before_of"][0])
            assert change["before"] == pytest.approx(mean(values[at - near:at]), rel=0.02) and change["hours"] == ["22:00", "05:00"]
            assert 65 < change["after"] - change["before"] < 78  # eight hours of five nights bring 300 more


def test_an_evening_that_varies_more_than_the_night_is_no_row_of_anomalies():
    told = [profile_series(*evening(90, seed))["anomaly_count"] for seed in range(6)]
    assert sum(told) <= 6, told
    for seed in range(4):
        at = 60 * 24 + 19
        values, times = evening(90, seed, at)
        assert digest_series(values, times).count(f"{times[at]:%Y-%m-%d %H:%M} {values[at]:g} (z +") == 1


def test_a_shop_that_takes_in_half_more_is_rising():
    """Day and night lie farther apart than the beginning and the end: the trend is that of the days."""
    for seed in range(3):
        for more, from_day, direction in ((0.6, None, "rising"), (0.5, 70, "rising"), (-0.4, None, "falling"), (0, None, "flat")):
            profile = profile_series(*growing(120, seed, more, from_day))
            assert profile["trend"]["direction"] == direction, (seed, more, profile["trend"])
            assert (abs(profile["trend"]["change"]) > 0.2) == (direction != "flat")


@pytest.mark.parametrize("minutes", [1, 5])
def test_a_smooth_day_is_found_in_minutes(minutes):
    """Next to its top the noise decides which lag is the highest."""
    for seed in range(3):
        rng, times = random.Random(seed), every(minutes / 60, 7 * 1440 // minutes)
        values = [round(20 + 4 * math.sin(2 * math.pi * (minutes * i / 1440 + seed / 8)) + rng.gauss(0, 0.6), 2) for i in range(len(times))]
        assert profile_series(values, times)["season"]["name"] == "day", seed


def test_a_smooth_year_is_found_in_days_and_none_where_there_is_none():
    for seed in range(4):
        rng, days, weather, price = random.Random(seed), every(24, 5 * 365, datetime(2021, 1, 1)), 0.0, 100.0
        warm, wandering = [], []
        for i in range(len(days)):
            weather, price = 0.75 * weather + rng.gauss(0, 2), price * (1 + rng.gauss(0, 0.01))
            warm.append(round(10 - 9 * math.cos(2 * math.pi * (i - 20) / 365.25) + weather, 1))
            wandering.append(round(price, 2))
        profile = profile_series(warm, days)
        assert profile["season"]["name"] == "year" and not [c for c in profile["changes"] if c["kind"] == "level"], (seed, profile["changes"])
        assert "season" not in profile_series(wandering, days), seed


@pytest.mark.parametrize("seed", range(3, 7))
def test_a_year_is_found_under_weather_that_hangs_together(seed):
    """Warm and cold weeks move the top of the likeness by days: the lag of exactly one year is seldom the highest."""
    rng, weather, warm = random.Random(seed), 0.0, []
    for i in range(10 * 365):
        weather = 0.6 * weather + rng.gauss(0, 2.4)
        warm.append(round(11 - 4 * math.cos(2 * math.pi * (i - 15) / 365.25) + weather, 1))
    profile = profile_series(warm, every(24, len(warm), datetime(2015, 1, 1)))
    assert profile["season"]["name"] == "year" and not profile["changes"]


def test_a_row_that_was_sent_twice_changes_only_the_count():
    """It stands at the same place as the row that it repeats: the hours and days after it stay where they are."""
    values, times = factory(12, 6, 1)
    once = profile_series(values, times)
    for i in (500, 168 * 8 + 24 + 3):  # in an hour of the day, and in one of the nights of the third shift
        twice = profile_series([*values[:i], values[i], *values[i:]], [*times[:i], times[i], *times[i:]])
        assert twice["repeated_times"] == 1 and twice["season"]["name"] == once["season"]["name"] == "week"
        assert [(c["at"], c["kind"], c["hours"]) for c in twice["changes"]] == [(c["at"], c["kind"], c["hours"]) for c in once["changes"]]
        assert twice["anomaly_count"] == once["anomaly_count"]


def test_values_of_any_size_have_levels():
    for size in (1e-300, 1.0, 1e300):
        values = [size * (1 + i % 7 / 50 + (i >= 60)) for i in range(120)]
        [change] = profile_series(values)["changes"]
        assert change["at"] == "#60" and change["before"] == pytest.approx(1.06 * size, rel=0.02) and change["after"] == pytest.approx(2.06 * size, rel=0.02)


def test_rows_that_share_a_few_times_are_read():
    """A smooth curve cannot be laid through points at two or three times, and a jump between them stays one."""
    for times in (2, 3, 5):
        values = [(0.0 if i < 60 else 5.0) + i * 7 % 11 / 20 for i in range(120)]
        profile = profile_series(values, [MONDAY + timedelta(days=i * times // 120) for i in range(120)])
        assert profile["repeated_times"] == 120 - times and all(math.isfinite(c["after"]) for c in profile["changes"])


@pytest.mark.parametrize(("every_minutes", "count", "pause"), [(5, 14, 24), (5, 14, 30), (15, 21, 14), (15, 21, 30), (60, 28, 24), (60, 28, 40)])
def test_a_pause_of_a_day_or_two_is_two_steps_and_no_change_of_trend(every_minutes, count, pause):
    """It begins and ends where it does, or is left to the anomalies. Nothing is told at an hour at which nothing happened."""
    begins = 24 * (count // 2) + 7
    for seed in range(3):
        rng, values = random.Random(seed), []
        for i in range(count * 1440 // every_minutes):
            hour = i * every_minutes / 60
            values.append(round(50 + 20 * math.sin(math.pi * hour / 12) + rng.gauss(0, 2) - (30 if begins <= hour < begins + pause else 0), 2))
        changes = profile_series(values, [MONDAY + timedelta(minutes=every_minutes * i) for i in range(len(values))])["changes"]
        assert {c["kind"] for c in changes} <= {"level"}, changes
        assert [c["index"] * every_minutes / 60 - begins for c in changes] in ([], [0, pause])


def test_growth_that_ends_is_told_where_whole_days_are_compared():
    rng, times, values = random.Random(1), every(1, 24 * 7 * 12), []
    for i, t in enumerate(times):
        grown = 1 + min(i / 24, 42) / 42
        values.append(round((grown * 40 if t.weekday() < 5 and 8 <= t.hour < 18 else 6) * rng.uniform(0.95, 1.05), 2))
    profile = profile_series(values, times)
    [change] = profile["changes"]
    assert change["kind"] == "trend" and abs(change["index"] - 42 * 24) < 7 * 24 and abs(change["after"]) < 0.2 * change["before"]


def test_a_change_that_was_dropped_is_not_told_when_it_was_the_only_one():
    places, turned = [float(i) for i in range(84)], [min(i, 42) + i * 7 % 5 / 5 for i in range(84)]
    assert [change.kind for change in lasting_changes(places, turned)] == ["trend"]
    assert lasting_changes(places, turned, held=48) == []


def test_in_doubt_a_single_change_of_level_is_told_unless_a_year_may_hide_in_the_values():
    rng, value, wandering = random.Random(54), 0.0, []
    for _ in range(120):
        value = 0.95 * value + rng.gauss(0, 1)
        wandering.append(round(value, 2))
    places = [float(i) for i in range(120)]
    assert [change.kind for change in lasting_changes(places, wandering)] == ["level"]
    assert lasting_changes(places, wandering, year=True) == []
