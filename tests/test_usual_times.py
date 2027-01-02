"""At which hours, on which days and in which months a series is high and low: made-up series of which that is known."""

import math
import random
from datetime import datetime, timedelta, timezone, tzinfo

import pytest

from brillq_digest import digest_series, profile_series
from brillq_digest.series import _lines

DAYS, MONTHS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def every(minutes, days, start=datetime(2026, 3, 2)):
    return [start + timedelta(minutes=i) for i in range(0, 1440 * days, minutes)]


def shop(times, seed=5, closed=()):
    """What a shop takes in from 9 to 20, a fifth more on Saturdays, nothing on Sundays and on the days that are ``closed``."""
    rng = random.Random(seed)
    return [round((1.2 if t.weekday() == 5 else 1) * (60 + 40 * math.sin(math.pi * (t.hour - 9) / 11)) * rng.uniform(0.9, 1.1), 2)
            if 9 <= t.hour < 20 and t.weekday() < 6 and str(t.date()) not in closed else 0.0 for t in times]


def plain(values, times, part):
    """The mean of the values in each part of the calendar."""
    groups = {}
    for t, v in zip(times, values):
        groups.setdefault(part(t), []).append(v)
    return {name: math.fsum(some) / len(some) for name, some in groups.items()}


def ends(means):
    return max(means, key=means.get), min(means, key=means.get)


def line(text, title):
    [found] = [one for one in text.split("\n") if one.startswith(title)]
    return found


@pytest.mark.parametrize("minutes", [60, 30, 15, 5])
def test_the_usual_day_is_the_mean_of_each_hour(minutes):
    """The points need not lie on the full hour, and many of them can share one."""
    for seed in range(4 if minutes > 15 else 1):
        rng = random.Random(seed)
        high = rng.randrange(24)
        times = every(minutes, 12, datetime(2026, 3, 2, 13, 17))
        values = [50 + 30 * math.cos(2 * math.pi * (t.hour - high) / 24) + rng.gauss(0, 3) for t in times]
        profile = profile_series(values, times)
        usual = profile["usual"]["day"]
        assert list(profile["usual"]) == ["day"] and usual["without"] == [] and usual["mean_of"] == "each hour"
        assert usual["means"] == pytest.approx(plain(values, times, lambda t: f"{t:%H}:00")) and list(usual["means"]) == [f"{h:02}:00" for h in range(24)]
        top, low = ends(usual["means"])
        assert min((int(top[:2]) - high) % 24, (high - int(top[:2])) % 24) <= 1 and min((int(low[:2]) - high) % 24, (high - int(low[:2])) % 24) >= 11
        told = line(digest_series(values, times), "Usual day (mean of each hour, ")
        assert f"{top} " in told and f"{low} " in told and told.count(":00 ") == int(told.split(", ")[1].split()[0]) <= 8


def test_the_usual_week_of_a_shop():
    times = every(60, 60, datetime(2026, 3, 4, 15))  # from a Wednesday afternoon on
    values = shop(times)
    text, usual = digest_series(values, times), profile_series(values, times)["usual"]
    assert list(usual) == ["day", "week"] and list(usual["week"]["means"]) == DAYS and ends(usual["week"]["means"]) == ("Sat", "Sun")
    whole = [(t, v) for t, v in zip(times, values) if datetime(2026, 3, 5) <= t < datetime(2026, 5, 3)]
    assert usual["week"]["means"] == pytest.approx(plain([v for _, v in whole], [t for t, _ in whole], lambda t: DAYS[t.weekday()]))
    told = line(text, "Usual week (mean of whole days): ")
    assert [part.split()[0] for part in told.split(": ")[1].split(", ")] == DAYS and told.endswith("Sun 0.")
    assert text.index("Seasonality") < text.index("Usual day") < text.index("Usual week") < text.index("Anomalies")
    daily = [t for t in times if t.hour == 0][:56]
    sold = [sum(v for t, v in zip(times, values) if t.date() == day.date()) for day in daily]
    usual = profile_series(sold, daily)["usual"]
    assert list(usual) == ["week"] and usual["week"]["mean_of"] == "each day"
    assert usual["week"]["means"] == pytest.approx(plain(sold, daily, lambda t: DAYS[t.weekday()]))


def test_a_rise_does_not_make_the_last_months_look_high():
    """Four and a half years that rise by more in a year than the months differ. March is the highest month of a year
    without the rise, and October the lowest. The plain means often say something else."""
    of_month, misled = [2, 5, 8, 6, 3, 2, 0, -1, -3, -8, -6, -3], 0
    for first in range(12):
        rng = random.Random(first)
        times = [datetime(2020 + (first + i) // 12, (first + i) % 12 + 1, 1) for i in range(54)]
        values = [300 + 2.5 * i + of_month[t.month - 1] * 1.5 + rng.gauss(0, 0.5) for i, t in enumerate(times)]
        usual = profile_series(values, times)["usual"]["year"]
        assert ends(usual["means"]) == ("Mar", "Oct")
        misled += ends(plain(values, times, lambda t: MONTHS[t.month - 1])) != ("Mar", "Oct")
        assert list(usual["means"]) == MONTHS and usual["without"] == ["the trend"]
        assert usual["means"] == pytest.approx({m: 300 + 2.5 * 26.5 + 1.5 * of for m, of in zip(MONTHS, of_month)}, abs=2.5)
        assert "Usual year (mean of each month without the trend): Jan " in digest_series(values, times)
    assert misled >= 6


def test_what_is_unusual_does_not_count():
    """A Saturday on which the shop stays closed, and a week in which the meter stands still."""
    times = every(60, 35)
    values = shop(times, closed=["2026-03-14"])
    assert ends(plain(values, times, lambda t: DAYS[t.weekday()]))[0] != "Sat"
    usual = profile_series(values, times)["usual"]["week"]
    assert usual["without"] == ["anomalies"] and ends(usual["means"]) == ("Sat", "Sun") and "(mean of whole days without anomalies): " in digest_series(values, times)
    rng = random.Random(3)
    times = every(60, 40)
    values = [10 + 5 * math.sin(2 * math.pi * (t.hour - 6) / 24) + rng.uniform(0, 1) for t in times]
    values[300:468] = [0.0] * 168
    usual = profile_series(values, times)["usual"]["day"]
    left = [i for i in range(960) if not 300 <= i < 468]
    assert usual["without"][-1] == "unchanging values" and "unchanging values" in line(digest_series(values, times), "Usual day")
    assert usual["means"] == pytest.approx(plain([values[i] for i in left], [times[i] for i in left], lambda t: f"{t:%H}:00"), rel=0.02)


def test_december_is_no_anomaly_in_two_years_and_a_half():
    """Two rounds do not show what is usual in a month, so the peaks of both Decembers could be taken for anomalies."""
    times = [datetime(2024 + i // 12, i % 12 + 1, 1) for i in range(30)]
    values = [150.0 if t.month == 12 else 100.0 + i % 3 for i, t in enumerate(times)]
    profile = profile_series(values, times)
    assert profile["anomaly_count"] == 2 and profile["usual"]["year"]["means"]["Dec"] == 150 and profile["usual"]["year"]["without"] == []


class Warsaw(tzinfo):
    """Central European time in 2025, with the hour that is missing in March and the one that October has twice."""

    def utcoffset(self, moment):
        local = moment.replace(tzinfo=None, fold=0)
        summer = datetime(2025, 3, 30, 2) <= local < datetime(2025, 10, 26, 3 - moment.fold)
        return timedelta(hours=1 + summer)

    def dst(self, moment):
        return self.utcoffset(moment) - timedelta(hours=1)

    def tzname(self, moment):
        return "CET"

    def fromutc(self, utc):
        plain = utc.replace(tzinfo=None)
        summer = datetime(2025, 3, 30, 1) <= plain < datetime(2025, 10, 26, 1)
        again = datetime(2025, 10, 26, 1) <= plain < datetime(2025, 10, 26, 2)
        return (utc + timedelta(hours=1 + summer)).replace(fold=again)


@pytest.mark.parametrize("zone", [True, False], ids=["with its zone", "as the clock shows it"])
@pytest.mark.parametrize("minutes, start, days", [(60, datetime(2024, 12, 31, 23), 365), (15, datetime(2025, 9, 30, 22), 56)], ids=["a year", "an autumn"])
def test_hours_are_those_of_the_clock_on_the_wall(zone, minutes, start, days):
    """A shop opens at 8 in winter and in summer, and the year has a day of 23 hours and one of 25."""
    rng, here = random.Random(3), Warsaw()
    times = [(start.replace(tzinfo=timezone.utc) + timedelta(minutes=i)).astimezone(here) for i in range(0, 1440 * days, minutes)]
    values = [round(0.3 + (2 if 8 <= t.hour < 20 and t.weekday() < 6 else 0) + rng.uniform(0, 0.2), 2) for t in times]
    profile = profile_series(values, times if zone else [t.replace(tzinfo=None, fold=0) for t in times])
    assert profile["season"]["name"] == "week" and profile["anomalies"] == [] and profile["changes"] == []
    assert (profile["gaps"], profile["repeated_times"]) == ((0, 0) if zone else (int(days == 365), 60 // minutes))
    means = profile["usual"]["day"]["means"]
    assert all(2 < means[f"{h:02}:00"] < 2.2 if 8 <= h < 20 else 0.39 < means[f"{h:02}:00"] < 0.41 for h in range(24))
    assert ends(profile["usual"]["week"]["means"])[1] == "Sun"


def test_only_hours_and_days_that_there_are():
    """A market that is open from 10 to 16 on weekdays."""
    rng = random.Random(8)
    times = [t for t in every(60, 120) if t.weekday() < 5 and 10 <= t.hour < 16]
    volume = {10: 90, 11: 60, 12: 40, 13: 45, 14: 70, 15: 120}
    values = [volume[t.hour] * (1.3 if t.weekday() == 4 else 1) * rng.uniform(0.95, 1.05) for t in times]
    usual = profile_series(values, times).get("usual", {})
    if usual:  # the rhythm of a market has no fixed length
        assert set(usual["day"]["means"]) == {f"{h}:00" for h in volume}
    hours = every(60, 30)
    text = digest_series([volume.get(t.hour, 50) * rng.uniform(0.95, 1.05) for t in hours if t.hour >= 6], [t for t in hours if t.hour >= 6])
    assert "06:00" in line(text, "Usual day") and "05:00" not in text


def test_what_rounding_leaves_is_zero():
    times = every(60, 20)
    usual = profile_series([math.sin(2 * math.pi * t.hour / 24) for t in times], times)["usual"]["day"]["means"]
    assert usual["00:00"] == usual["12:00"] == 0 and ends(usual) == ("06:00", "18:00")


def test_nothing_is_said_about_other_rhythms():
    wave = [10 + math.sin(2 * math.pi * i / 24) for i in range(480)]
    assert "usual" not in profile_series(wave) and "Usual" not in digest_series(wave)  # a list has no hours
    assert "usual" not in profile_series([10 + math.sin(2 * math.pi * i / 10) for i in range(480)], every(60, 20))
    assert "usual" not in profile_series([10 + math.sin(2 * math.pi * i / 60) for i in range(480)], every(1, 1)[:480])  # an hour
    noise = random.Random(2)
    assert "usual" not in profile_series([noise.gauss(0, 1) for _ in range(480)], every(60, 20))


def test_the_usual_times_get_shorter_before_they_go():
    times = every(60, 90)
    values = shop(times, 2)
    profile = profile_series(values, times)
    told = [[one for one in _lines(profile, "s", brevity) if one.startswith("Usual")] for brevity in range(8)]
    points = [one[0].count(":00 ") for one in told]
    assert points == sorted(points, reverse=True) and points[0] > points[-1] == 2
    assert all(one[1].count("Sat ") == one[1].count("Sun 0") == 1 and one[0].count("20:00 0") + one[0].count("00:00 0") >= 1 for one in told)
    assert told[-1][1].startswith("Usual week (mean of whole days): highest Sat ") and told[-1][1].endswith(", lowest Sun 0.")
    for budget in (600, 450, 350, 280, 220):
        assert digest_series(values, times, budget=budget).count("Usual ") == 2


def test_days_that_are_alike_are_told_in_short():
    """A roof knows no weekend, whatever the rhythm is called."""
    rng = random.Random(1)
    times = every(60, 70)
    values = [max(0.0, math.cos(math.pi * (t.hour - 12) / 12)) * 5 + (0.1 * rng.random() if 6 < t.hour < 18 else 0) for t in times]
    profile = profile_series(values, times)
    assert profile["usual"]["day"]["means"]["00:00"] == 0 and ends(profile["usual"]["day"]["means"])[0] == "12:00"
    profile["usual"]["week"] = {"mean_of": "whole days", "without": [], "means": {day: 1.6 + i / 100 for i, day in enumerate(DAYS)}}
    assert "Usual week (mean of whole days): highest Sun 1.66, lowest Mon 1.6." in _lines(profile, "roof")


def test_a_zone_with_a_tzinfo_for_each_offset_is_one_zone():
    """As pytz has them, and with it the data frames of pandas 2."""
    class Part(Warsaw):
        key = "Europe/Warsaw"

    utc = [datetime(2025, 10, 19, tzinfo=timezone.utc) + timedelta(hours=i) for i in range(24 * 21)]
    times = [t.astimezone(here) for t, here in zip(utc, [Part()] * 169 + [Part()] * 335)]
    profile = profile_series([5.0 * (t.hour == 9) + t.hour / 100 for t in times], times)
    assert ends(profile["usual"]["day"]["means"]) == ("09:00", "00:00") and profile["anomalies"] == []
    assert "2025-10-19 02:00 to 2025-11-09 Europe/Warsaw, every hour." in digest_series([1.0] * 504, times)
