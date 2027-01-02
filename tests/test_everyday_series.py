"""Series as shops, meters and solar roofs write them: hours in which nothing happens, rows that are missing, a meter
that stands still, a car that is charged every night from one day on, a week in a month of hours. What a person would
say about them has to come out."""

import math
import random
import re
from datetime import datetime, timedelta
from itertools import pairwise

import pytest

from brillq_digest import digest_series, profile_series
from brillq_digest.stats import rdp, running_sums
from brillq_digest.visual import draw_series


def hours(days, start=datetime(2026, 3, 1)):
    return [start + timedelta(hours=i) for i in range(24 * days)]


def shop(times, seed=5, sunday=0.0, level=lambda day: 1.0):
    """What a shop that is open from 9 to 20 takes in each hour, more at noon and on Saturdays."""
    rng = random.Random(seed)
    of_day = {5: 1.3, 6: sunday}
    return [round(level((t - times[0]).days) * of_day.get(t.weekday(), 1) * (60 + 40 * math.sin(math.pi * (t.hour - 9) / 11)) * rng.uniform(0.8, 1.2), 2)
            if 9 <= t.hour < 20 else 0.0 for t in times]


def load(times, seed=7):
    """The load of a town in MW: more at noon, less at the weekend."""
    rng = random.Random(seed)
    return [1000 + 150 * math.sin(2 * math.pi * (t.hour - 7) / 24) - (200 if t.weekday() >= 5 else 0) + rng.gauss(0, 15) for t in times]


def meter(times, seed=3, still=range(0), more_from=10**9):
    """What a house takes in each hour. The meter stands still in some of them, and from one on there is more to feed."""
    rng = random.Random(seed)
    return [0.0 if i in still else round(0.8 + 0.4 * math.sin(2 * math.pi * (t.hour - 12) / 24) + rng.uniform(0, 0.5) + (0.9 if i >= more_from else 0), 3)
            for i, t in enumerate(times)]


def house(times, seed=5, extra=1.8, at=range(4), from_day=10**9, until_day=10**9, share=1.0):
    """What a house takes in each hour: most in the evening, and on some days more at some hours, as when a car is charged."""
    rng = random.Random(seed)
    charged = [rng.random() < share for _ in range(len(times))]
    values = []
    for t in times:
        day = (t - times[0]).days
        usual = 0.35 + 0.5 * math.exp(-((t.hour - 19) ** 2) / 8) + 0.25 * math.exp(-((t.hour - 7) ** 2) / 3) + rng.uniform(0, 0.2)
        values.append(round(usual + (extra if from_day <= day < until_day and t.hour in at and charged[day] else 0), 2))
    return values


def roof(times, seed=11):
    """The power of a solar roof in kW: nothing at night, little in winter, and clouds."""
    rng = random.Random(seed)
    values = []
    sky = 1.0
    for t in times:
        if t.hour == 0:
            sky = rng.uniform(0.3, 1.0)
        year = math.cos(2 * math.pi * (t.timetuple().tm_yday - 172) / 365)
        half = 6 + 2.2 * year
        height = math.cos(math.pi * (t.hour - 12) / (2 * half)) if abs(t.hour - 12) < half else 0.0
        values.append(round(6 * (0.6 + 0.4 * year) * height * sky, 3))
    return values


def line(text, title):
    [found] = [one for one in text.split("\n") if one.startswith(title)]
    return found


def test_a_gap_hides_no_rhythm():
    times = hours(40)
    for seed in range(8):
        values = load(times, seed)
        rng, missing = random.Random(seed), set()
        for _ in range(4):
            first = rng.randrange(24, len(times) - 40)
            missing.update(range(first, first + rng.randint(1, 30)))
        left = [i for i in range(len(times)) if i not in missing]
        whole, rest = profile_series(values, times), profile_series([values[i] for i in left], [times[i] for i in left])
        assert whole["season"]["name"] == rest["season"]["name"] == "week" and rest["gaps"] >= 1
        assert rest["season"]["strength"] == pytest.approx(whole["season"]["strength"], abs=0.1)
        assert whole["changes"] == rest["changes"] == []  # and no weekend is a change of level


def test_a_row_without_a_number_keeps_its_place_in_the_list():
    values = [10 + 3 * math.sin(2 * math.pi * i / 24) + random.Random(i).gauss(0, 0.2) for i in range(480)]
    values[300], values[17] = 99.0, -50.0
    for first in (100, 205, 350):
        values[first : first + 7] = [None] * 7
    profile = profile_series(values)
    assert (profile["max_at"], profile["min_at"], profile["missing"]) == ("#300", "#17", 21)
    assert profile["season"]["period"] == 24 and [a["at"] for a in profile["anomalies"]] == ["#300", "#17"]
    assert profile["shape"][-1][0] == "#479"
    assert "99 at #300" in draw_series(profile, values, None, "text").svg()
    shifted = [None] * 10 + [1.0, 1.2, 0.9, 1.1, 1.0, 1.1, 0.8] * 5 + [5.0, 5.2, 4.9, 5.1, 5.0, 5.1, 4.8] * 5
    assert [(c["at"], c["kind"]) for c in profile_series(shifted)["changes"]] == [("#45", "level")]


def test_the_two_ends_that_are_compared_are_whole_cycles():
    """Thirty months of a shop that sells half as much again in December, and nothing else: the level stays."""
    months = [f"{2024 + i // 12}-{i % 12 + 1:02}" for i in range(30)]
    profile = profile_series([150.0 if i % 12 == 11 else 100.0 + i % 3 for i in range(30)], months)
    assert profile["season"]["name"] == "year" and profile["trend"]["points"] == profile["recent"]["points"] == 12
    assert profile["trend"]["change"] == pytest.approx(0, abs=1e-9) and profile["recent"]["change"] == pytest.approx(0, abs=1e-9)
    text = digest_series([150.0 if i % 12 == 11 else 100.0 + i % 3 for i in range(30)], months)
    assert "last 12 points vs first 12 +0.0%" in line(text, "Trend") and "Shape of the mean over one year" in text
    assert "last tenth vs first tenth" in line(digest_series(list(range(50))), "Trend")


@pytest.mark.parametrize("sunday", [0.0, 0.9])
def test_a_shop_that_is_closed_at_night(sunday):
    """More than half of the hours are zero, so a median says nothing. Whole days do."""
    times, told = hours(90), []
    for seed in range(10):
        assert profile_series(shop(times, seed, sunday), times)["changes"] == []
        profile = profile_series(shop(times, seed, sunday, lambda day: 1.5 if day >= 60 else 1.0), times)
        told += [(c["at"], c["kind"], c["after"] / c["before"]) for c in profile["changes"]]
    assert [(at, kind) for at, kind, _ in told] == [("2026-04-30", "level")] * 10
    assert all(size == pytest.approx(1.5, abs=0.07) for _, _, size in told)
    growing = profile_series(shop(times, 1, sunday, lambda day: 1.01**day), times)
    assert growing["trend"]["direction"] == "rising" and growing["median"] < 30
    assert growing["trend"]["per_day"] == pytest.approx(0.01 * growing["mean"], rel=0.15)


def test_what_is_done_at_some_hours_from_one_day_on_is_one_change():
    """A car that is charged every night is no row of anomalies: the house takes more from that day on."""
    times = hours(90)
    for seed in range(5):
        text = digest_series(house(times, seed, from_day=55), times)
        assert line(text, "Level shifts").startswith("Level shifts (mean of whole weeks): at 2026-04-25 0.5")
        assert line(text, "Level shifts").endswith(" (most of it at 00:00 to 03:00).") and "; " not in line(text, "Level shifts")
        assert "Anomalies: none" in text and "Trend changes" not in text
        before, after = (profile_series(house(times, seed, from_day=55), times)["changes"][0][side] for side in ("before", "after"))
        assert after - before == pytest.approx(4 / 24 * 1.8, abs=0.03)
        assert profile_series(house(times, seed), times)["changes"] == []


@pytest.mark.parametrize(("what", "told"), [
    ({"at": [2], "from_day": 20}, " (most of it at 02:00)."),
    ({"at": [23, 0, 1], "from_day": 45}, " (most of it at 23:00 to 01:00)."),
    ({"at": [0, 1, 2, 3], "from_day": 0, "until_day": 60}, " (most of it at 00:00 to 03:00)."),  # gone from then on
    ({"at": [3, 11, 19], "from_day": 50}, "."),  # no hours that lie together
    ({"at": range(5, 20), "from_day": 50}, "."),  # most of the day
])
def test_the_hours_of_a_change_are_named_when_they_say_something(what, told):
    times = hours(90)
    for seed in range(3):
        profile, text = profile_series(house(times, seed, **what), times), digest_series(house(times, seed, **what), times)
        [change] = profile["changes"]
        assert change["kind"] == "level" and abs(change["index"] / 24 - what.get("until_day", what["from_day"])) <= 1
        assert (change["after"] > change["before"]) == ("until_day" not in what)
        assert "Level shifts (mean of whole weeks): " in text and line(text, "Level shifts").endswith(told)
        assert ("most of it" in text) == (told != ".")
        assert profile["anomaly_count"] <= 1


def test_habits_without_times_and_by_the_week():
    times = hours(90)
    text = digest_series(house(times, from_day=55))
    assert line(text, "Level shifts").startswith("Level shifts (mean of whole cycles): at #1320 ") and "most of it" not in text
    rng, days = random.Random(3), [datetime(2026, 1, 5) + timedelta(days=i) for i in range(560)]
    sold = [0 if t.weekday() == 6 and i < 280 else 300 + rng.randint(-40, 40) for i, t in enumerate(days)]  # closed on Sundays at first
    text = digest_series(sold, days)
    assert line(text, "Level shifts").startswith("Level shifts (mean of whole weeks): at 2026-10-12 2") and "Anomalies: none" in text


def test_what_is_done_now_and_then_stays_a_list_of_anomalies():
    """A washing machine on every third evening, all the time, and for one week in the middle: no change that lasts."""
    times = hours(90)
    for what in ({"share": 0.3, "from_day": 0}, {"from_day": 40, "until_day": 47}):
        profile = profile_series(house(times, 2, at=[20], **what), times)
        assert profile["changes"] == [] and profile["anomaly_count"] >= 7


def test_a_shop_that_stays_open_longer():
    times = hours(90)
    values = [v or (round(random.Random(i).uniform(35, 45), 2) if i >= 60 * 24 and times[i].hour in (20, 21) else 0.0) for i, v in enumerate(shop(times, sunday=1.0))]
    text = digest_series(values, times)
    assert line(text, "Level shifts").startswith("Level shifts (mean of whole weeks): at 2026-04-30 ")
    assert line(text, "Level shifts").endswith(" (most of it at 20:00 to 21:00).") and " 20:00 " not in line(text, "Anomalies")


def test_the_levels_of_a_shop_on_the_picture_are_those_of_whole_weeks():
    times = hours(90)
    values = shop(times, level=lambda day: 1.5 if day >= 60 else 1.0)
    profile = profile_series(values, times)
    picture = draw_series(profile, values, times, "text").svg()
    [change] = profile["changes"]
    assert change["before_of"] == change["after_of"] == "1 week" and f"from {change['before']:.4g} to {change['after']:.4g}" in picture


def test_a_meter_that_stands_still_is_neither_a_trend_nor_a_level():
    times = hours(90)
    text = digest_series(meter(times, still=range(40 * 24, 43 * 24)), times, name="kwh")
    assert line(text, "Unchanging") == "Unchanging: 0 from 2026-04-10 to 2026-04-12 23:00 (72 points)."
    assert "Level shifts" not in text and "Trend changes" not in text
    both = digest_series(meter(times, still=range(40 * 24, 43 * 24), more_from=60 * 24), times)
    assert "Unchanging: 0 from 2026-04-10" in both and "Level shifts (mean of whole weeks): at 2026-04-30 " in both and "Trend changes" not in both


def test_what_usually_stays_the_same_is_not_told_as_unchanging():
    times = hours(60)
    assert profile_series(shop(times), times)["unchanging"] == []  # nights and Sundays
    rng = random.Random(2)
    rain = [0.0 if rng.random() < 0.7 else round(rng.expovariate(0.2), 1) for _ in range(400)]
    dice = [rng.randint(1, 3) for _ in range(400)]
    price = [1.0 + number // 30 * 0.1 for number in range(400)]  # a new price every month
    for values in (rain, dice, price, [5.0] * 50, [float(i) for i in range(50)]):
        assert profile_series(values)["unchanging"] == []


def test_a_series_that_begins_to_move_has_a_change_there():
    """Nothing is sold until July. That is one value for half a year, and the day on which it ends is a change."""
    rng = random.Random(4)
    days = [datetime(2026, 1, 1) + timedelta(days=i) for i in range(365)]
    text = digest_series([0 if t < datetime(2026, 7, 1) else 40 + round(rng.gauss(0, 4)) for t in days], days, name="sold")
    assert "Unchanging: 0 from 2026-01-01 to 2026-06-30 (181 points)." in text
    assert "Level shifts (mean of whole weeks): at 2026-07-01 0 -> 4" in text


def test_many_stretches_are_shortened_when_there_is_no_room():
    rng = random.Random(8)
    values = [rng.gauss(50, 5) for _ in range(600)]
    for number in range(5):
        values[50 + 110 * number : 80 + 110 * number] = [float(number)] * (30 + number)
    values = values[:600]
    text = digest_series(values, budget=2000)
    assert line(text, "Unchanging").count("points)") == 5 and "more" not in line(text, "Unchanging")
    for budget, told in ((180, 3), (140, 1)):  # the longest ones, in the order of time
        short = line(digest_series(values, budget=budget), "Unchanging")
        assert short.endswith(f"4 from #490 to #523 (34 points); {5 - told} more.") and short.count("points)") == told


def test_a_week_is_found_in_a_month_of_hours():
    for days in (21, 30, 45):
        times = hours(days)
        profile = profile_series(load(times), times)
        assert profile["season"]["name"] == "week" and profile["changes"] == []
        assert len(profile["shape"]) <= 3  # the level stays, which takes no dozen points to say


def test_the_shape_of_a_year_is_that_of_the_year():
    times = hours(365, datetime(2026, 1, 1))
    profile = profile_series(roof(times), times)
    assert profile["season"]["name"] == "day" and profile["shape_of"] == "the mean over 15 days"
    low, high = (pick(profile["shape"], key=lambda point: point[1]) for pick in (min, max))
    assert high[0][5:7] in ("05", "06", "07") and low[0][5:7] in ("01", "12") and high[1] > 4 * low[1]
    turn = profile["changes"][0]  # from the days that grow longer to those that grow shorter
    assert turn["kind"] == "trend" and turn["before"] > 0 > turn["after"] and turn["at"][:7] in ("2026-06", "2026-07")
    assert all(change["kind"] == "trend" for change in profile["changes"])  # the nights of summer begin nothing
    assert profile["anomaly_count"] == 0


def test_the_shape_of_whole_days_is_told_by_the_day():
    """The mean of some days has no hour, except at the last point."""
    times = hours(60)
    values = [value + (150 if i > 800 else 0) for i, value in enumerate(load(times))]
    shape = profile_series(values, times)["shape"]
    assert shape[-1][0] == "2026-04-29 23:00" and len(shape) > 3 and all(len(at) == 10 for at, _ in shape[:-1])


def test_the_shape_is_that_of_the_course_and_not_of_the_noise():
    """A line through the key points is nearer to the course of the series than the values are."""
    for seed in range(5):
        rng = random.Random(seed)
        course = [3 * math.sin(2 * math.pi * i / 4000 + seed) for i in range(4000)]
        profile = profile_series([v + rng.gauss(0, 2) for v in course])
        points = [(int(at[1:]), value) for at, value in profile["shape"]]
        off = [value + (i - a) * (after - value) / (b - a) - course[i] for (a, value), (b, after) in pairwise(points) for i in range(a, b)]
        assert math.sqrt(sum(d * d for d in off) / len(off)) < 0.7


def test_key_points_that_tell_nothing_are_left_out():
    bent = [(float(i), 0.0 if i < 50 else float(i - 50)) for i in range(100)]
    assert rdp(bent, 12, slight=0.5) == [0, 50, 99] and len(rdp([(float(i), i % 2 * 0.1) for i in range(40)], 12, slight=0.2)) == 2
    assert len(profile_series([7.0] * 30)["shape"]) == 2


def test_sums_keep_what_rounding_takes():
    """A large value does not spoil the means of the cycles behind it."""
    values = [1e16, 1.0, 2.0, 3.0, -1e16, 4.0]
    sums, lost = running_sums(values)
    assert [sums[b] - sums[a] + lost[b] - lost[a] for a, b in ((1, 4), (5, 6), (1, 2))] == [6.0, 4.0, 1.0]


def prices(steps, wrong=()):
    """A price, or a setting, for each day: it stays as it is until it changes. Some days hold a wrong reading."""
    values = [price for price, days in steps for _ in range(days)]
    for day, value in wrong:
        values[day] = value
    return values, [datetime(2026, 1, 1) + timedelta(days=i) for i in range(len(values))]


@pytest.mark.parametrize("wrong", [[(50, 0.01)], [(3, 0.01)], [(118, 0.01)], [(197, 999.0)], [(50, 99.9), (90, 99.9), (150, 99.9)]])
def test_a_wrong_reading_in_a_price_hides_no_change_and_makes_none(wrong):
    text = digest_series(*prices([(9.99, 120), (12.99, 80)], wrong))
    assert line(text, "Level shifts") == f"Level shifts (mean of whole weeks{' without outliers' * (wrong == [(118, 0.01)])}): at 2026-05-01 9.99 -> 12.99." and "Trend changes" not in text
    assert line(text, "Anomalies").count(" (z ") == len(wrong) and "Unchanging" not in text
    text = digest_series(*prices([(9.99, 200)], wrong))
    assert "Level shifts" not in text and "Trend changes" not in text and "Unchanging" not in text


def test_a_setting_that_is_changed_twice():
    text = digest_series(*prices([(20.0, 60), (21.5, 70), (19.0, 70)], [(10, 95.0)]))
    assert line(text, "Level shifts") == "Level shifts (mean of whole weeks): at 2026-03-02 20 -> 21.5; at 2026-05-11 21.5 -> 19."


def test_rare_events_that_become_common():
    """Most hours have no error, before and after. What changes is how many have one."""
    for seed in range(6):
        rng = random.Random(seed)
        [change] = profile_series([int(rng.random() < (0.02 if i < 600 else 0.4)) for i in range(1200)])["changes"]
        assert change["kind"] == "level" and abs(change["index"] - 600) < 25 and change["before"] < 0.15 < 0.25 < change["after"]


@pytest.mark.parametrize("start", [datetime(2026, 3, 1, 0, 17), datetime(2026, 3, 1, 0, 0, 30), datetime(2026, 3, 1, 23, 5)])
def test_a_series_that_begins_at_any_minute(start):
    """Sundays differ from other days, whenever the first of the values was written."""
    times, whole = hours(90, start), hours(90)
    if start.hour:  # one hour of the first day
        whole = hours(90, start.replace(minute=0))
    for values in (shop(whole, 2, 0.4, lambda day: 1.5 if day >= 60 else 1.0), house(whole, 2, from_day=55), house(whole, 2)):
        as_read, as_whole = (profile_series(values, some) for some in (times, whole))
        assert [(c["index"], c["before"], c["after"]) for c in as_read["changes"]] == [(c["index"], c["before"], c["after"]) for c in as_whole["changes"]]
        assert as_read["anomaly_count"] == as_whole["anomaly_count"]


def test_more_at_most_hours_of_the_day_is_no_row_of_anomalies():
    times = hours(90)
    for at in (range(8), range(6, 20), range(2, 22)):
        profile = profile_series(house(times, 4, 5, at, from_day=50), times)
        [change] = profile["changes"]
        assert (change["at"], change["kind"], profile["anomaly_count"]) == ("2026-04-20", "level", 0)
        assert change["after"] - change["before"] == pytest.approx(5 * len(at) / 24, rel=0.05)


def test_a_change_shows_in_the_figures_that_are_told_about_it():
    """Straight pieces can fit much better than one line although nothing moves for a reader: the turn of a saw, a burst
    in the noise. What is told is seen in the levels, or in where the slopes lead."""
    told = 0
    for seed in range(40):
        rng, values, state = random.Random(seed), [], 0.0
        for i in range(500):
            state = 0.9 * state + rng.gauss(0, 1) + (rng.random() < 0.01) * rng.gauss(0, 12)
            values.append(100 + state + (i % 125) * 0.03 * (seed % 3))
        profile = profile_series(values, sensitivity="high")
        for change in profile["changes"]:
            told += 1
            ends = [0, *(c["index"] for c in profile["changes"]), 500]
            k = ends.index(change["index"])
            apart = abs(change["after"] - change["before"]) * (1 if change["kind"] == "level" else min(ends[k] - ends[k - 1], ends[k + 1] - ends[k]))
            assert apart > 0.05 * profile["std"]
        text = digest_series(values, budget=3000, sensitivity="high")
        assert all(before != after for before, after in re.findall(r" at #\d+ (\S+) -> ([^ ;]+?)(?=;|\.?$|\.\n)", text))
    assert told >= 30


def test_next_to_a_strong_rhythm_a_trifle_is_no_change():
    """The same day again and again, and from one day on a thousandth more."""
    times = hours(60)
    values = [100 + 50 * math.sin(2 * math.pi * t.hour / 24) + (0.1 if i >= 800 else 0) for i, t in enumerate(times)]
    assert profile_series(values, times)["changes"] == []
    more = [value + (5 if i >= 800 else 0) for i, value in enumerate(values)]
    assert [(c["index"], c["kind"]) for c in profile_series(more, times)["changes"]] == [(800, "level")]


@pytest.mark.parametrize("at", [[2], [0, 1, 2, 3]])
def test_what_begins_in_the_very_middle_is_one_change(at):
    """Half of the days with it and half without: neither half is the usual one, and the first one counts as that."""
    times = hours(90)
    for seed in range(3):
        profile = profile_series(house(times, seed, at=at, from_day=45), times)
        [change] = profile["changes"]
        assert (change["at"], change["kind"], profile["anomaly_count"]) == ("2026-04-15", "level", 0)
        assert change["after"] - change["before"] == pytest.approx(len(at) / 24 * 1.8, abs=0.03)


@pytest.mark.parametrize("steps", [[5] * 11, [-2, 9, -5, -5, 6, 3, 1, -4, 6, 6, 2]])
def test_a_tariff_that_moves_every_month_holds_no_wrong_reading(steps):
    days = [datetime(2026, 1, 1) + timedelta(days=i) for i in range(365)]
    text = digest_series([100.0 + sum(steps[: day.month - 1]) for day in days], days, name="tariff")
    assert "Anomalies: none" in text and "Unchanging" not in text
    assert f"first 100, last {100 + sum(steps)}." in line(text, "Level: ")


@pytest.mark.parametrize(("before", "last"), [(200, 12), (200, 16), (500, 30)])
def test_a_level_of_its_own_at_the_end_is_a_change_and_no_wrong_reading(before, last):
    for seed in range(3):
        rng = random.Random(seed)
        values = [10 + rng.gauss(0, 0.3) for _ in range(before)] + [14 + rng.gauss(0, 0.3) for _ in range(last)]
        text = digest_series(values)
        most = max(10, (before + last) // 20)
        assert line(text, "Level shifts").startswith(f"Level shifts (mean of {'up to ' * (last < most)}{most} points): at #{before} ")
        assert "Anomalies: none" in text and "Trend changes" not in text


def test_what_only_rounding_sets_apart_is_no_slope_and_no_change():
    for values in ([0.3] * 400 + [0.1 + 0.2] * 600, [1e8 + i * 1e-9 for i in range(1000)]):
        text = digest_series(values)
        assert "Trend: flat (robust slope 0 per point, " in text and "Level shifts" not in text and "Trend changes" not in text
