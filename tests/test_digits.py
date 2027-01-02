"""Four significant digits say enough about most values. Where they lie close together, as air pressure, the frequency
of the grid, places on a map or what a meter has counted so far, four would show one number over and over."""

import math
import random
import re
from datetime import datetime, timedelta

import pytest

from brillq_digest import digest_series, digest_table, profile_series, profile_table
from brillq_digest.stats import digits_for, fmt, spread_of
from brillq_digest.table import render_table
from brillq_digest.visual import draw_series, draw_table

HOURS = [datetime(2026, 3, 1) + timedelta(hours=i) for i in range(960)]


def near(middle, spread, n=200, seed=1):
    rng = random.Random(seed)
    return [round(rng.gauss(middle, spread), 6) for _ in range(n)]


@pytest.mark.parametrize(("values", "digits"), [
    (near(500, 80), 4), (range(100), 4), ([7.0] * 20, 4), ([0.0] * 20, 4), ([3.0], 4),
    (near(1013.2, 0.5), 6), (near(50, 0.013), 5), (near(52.2297, 0.004), 6), (near(123_850, 260), 5), (near(4.3263, 0.005), 5),
    (near(-1013.2, 0.5), 6), ([*near(1013.2, 0.5), 0.0, 1e6], 6),  # two wrong readings change nothing
    (range(1990, 2021), 5),  # the mean of these years is 2005, of others 2004.5
    ([0.1 + 0.2, 0.3] * 10, 4),  # only rounding sets them apart
    ([-1e308, 1e308, 1.0], 4), ([5e-324, 0.0, 5e-324, 5e-324], 4),
])
def test_as_many_digits_as_the_differences_need(values, digits):
    assert digits_for(sorted(map(float, values))) == digits


def test_what_is_printed_is_within_a_twentieth_of_the_spread():
    rng, closer = random.Random(9), 0
    for _ in range(2000):
        middle, spread = rng.uniform(-1, 1) * 10 ** rng.uniform(-3, 9), 10 ** rng.uniform(-4, 4)
        ordered = sorted(rng.gauss(middle, spread) for _ in range(rng.randint(2, 30)))
        digits, usual = digits_for(ordered), spread_of(ordered)
        size = min(abs(ordered[(len(ordered) - 1) // 2]), abs(ordered[len(ordered) // 2]))
        for value in (v for v in ordered if abs(v) <= size and usual > 1e-8 * size):
            text = fmt(value, digits)
            printed = float(text.rstrip("kMB")) * {"k": 1e3, "M": 1e6, "B": 1e9}.get(text[-1], 1)
            assert abs(printed - value) <= 0.0501 * usual and digits >= 4
            closer += digits > 4
    assert closer > 1000


def test_the_frequency_of_the_grid():
    values = [round(50 + random.Random(i).gauss(0, 0.008) + (0.02 if i >= 480 else 0), 3) for i in range(960)]
    values[200] = 49.8
    text = digest_series(values, HOURS, name="Hz")
    assert re.search(r"Level shifts \(mean of whole weeks\): at 2026-03-2[01](?: \d\d:00)? (50\.00\d|49\.999|50) -> 50\.0(19|2|21)\.", text)
    assert "min 49.8 at 2026-03-09 08:00; max 50.0" in text and "Anomalies: 2026-03-09 08:00 49.8 (z " in text
    assert re.search(r"Recent: last 96 points mean 50\.0(1\d|2\d?) vs 50\.0(1\d|2\d?) before", text)
    picture = draw_series(profile_series(values, HOURS), values, HOURS, text).svg()
    assert "to 50.02" in picture and "49.8 on 2026-03-09 08:00" in picture


def test_what_a_meter_has_counted():
    total, counted = 123_456.7, []
    for hour in range(960):
        total += 0.4 + random.Random(hour).uniform(0, 0.4)
        counted.append(round(total, 1))
    text = digest_series(counted, HOURS, name="kWh")
    assert "min 123.46k at 2026-03-01; max 124.0" in text and "first 123.46k, last 124.0" in text
    points = re.findall(r" (\d+\.?\d*)k(?:,|\.$)", text.split("Shape")[1])
    assert len(set(points)) == len(points) > 1  # and not 123.5k at most of them


def test_places_and_pressure_in_a_table():
    rng, rows = random.Random(6), []
    for number in range(300):
        station = "ABC"[number % 3]
        rows.append({"station": station, "latitude": round(52.2297 + rng.gauss(0, 0.004), 5), "hPa": round(1013 + number % 3 * 0.4 + rng.gauss(0, 0.2), 1),
                     "sold": round(rng.uniform(100, 900), 2)})
    text = digest_table(rows, name="stations")
    told = {found[1]: found[0] for found in re.finditer(r"- (\w+) \(.*", text)}
    low, middle, high = (float(v) for v in re.findall(r"(?:p25|median|p75) ([\d.]+)", told["latitude"]))
    assert 52.22 < low < middle < high < 52.24 and "std 0.00" in told["latitude"]
    assert re.search(r"hPa by station: C 1013\.8\d?, B 1013\.4\d?, A 101[23](?:\.\d+)? \(station explains", text)
    first = re.search(r"Example \(first row\): .*latitude=(52\.\d+), hPa=(101[\d.]+), sold=([\d.]+)", text)
    assert abs(float(first[1]) - rows[0]["latitude"]) < 1e-4 and float(first[2]) == rows[0]["hPa"] and abs(float(first[3]) - rows[0]["sold"]) <= 0.05
    profile = profile_table(rows)
    assert {info["name"]: info.get("digits") for info in profile["columns"]} == {"station": None, "latitude": 6, "hPa": 6, "sold": 4}
    assert f">{fmt(profile['columns'][1]['median'], 6)}<" in draw_table(profile, render_table(profile), 5000, "stations").svg()


def test_what_is_no_level_keeps_four_digits():
    """The standard deviation, a slope, and a share say enough with four digits at any level."""
    values = [1013.24 + 0.01 * i + random.Random(i).gauss(0, 0.05) for i in range(200)]
    text = digest_series(values, budget=600)
    assert re.search(r"std 0\.\d{4}; ", text) and re.search(r"robust slope 0\.0\d{4,5} per point", text)
    assert digits_for(sorted(values)) == 6 and not math.isnan(profile_series(values)["std"])
