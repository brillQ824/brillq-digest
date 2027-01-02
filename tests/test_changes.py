"""Lasting changes of level and of trend: found where they are, told in figures that can be checked, and not made up."""

import json
import math
import random
from datetime import datetime, timedelta

import pytest

from brillq_digest import digest_series, digest_table_series, profile_series, render_series
from brillq_digest.changes import SENSITIVITY, lasting_changes
from brillq_digest.cli import main
from brillq_digest.visual import draw_series

# Car drivers killed or seriously injured in Great Britain, each month from 1969 to 1984 (Harvey and Durbin, 1986), as in
# the Turing Change Point Dataset. Wearing a seat belt became compulsory on 31 January 1983.
DRIVERS = [
    1687, 1508, 1507, 1385, 1632, 1511, 1559, 1630, 1579, 1653, 2152, 2148, 1752, 1765, 1717, 1558, 1575, 1520, 1805, 1800, 1719, 2008, 2242, 2478,
    2030, 1655, 1693, 1623, 1805, 1746, 1795, 1926, 1619, 1992, 2233, 2192, 2080, 1768, 1835, 1569, 1976, 1853, 1965, 1689, 1778, 1976, 2397, 2654,
    2097, 1963, 1677, 1941, 2003, 1813, 2012, 1912, 2084, 2080, 2118, 2150, 1608, 1503, 1548, 1382, 1731, 1798, 1779, 1887, 2004, 2077, 2092, 2051,
    1577, 1356, 1652, 1382, 1519, 1421, 1442, 1543, 1656, 1561, 1905, 2199, 1473, 1655, 1407, 1395, 1530, 1309, 1526, 1327, 1627, 1748, 1958, 2274,
    1648, 1401, 1411, 1403, 1394, 1520, 1528, 1643, 1515, 1685, 2000, 2215, 1956, 1462, 1563, 1459, 1446, 1622, 1657, 1638, 1643, 1683, 2050, 2262,
    1813, 1445, 1762, 1461, 1556, 1431, 1427, 1554, 1645, 1653, 2016, 2207, 1665, 1361, 1506, 1360, 1453, 1522, 1460, 1552, 1548, 1827, 1737, 1941,
    1474, 1458, 1542, 1404, 1522, 1385, 1641, 1510, 1681, 1938, 1868, 1726, 1456, 1445, 1456, 1365, 1487, 1558, 1488, 1684, 1594, 1850, 1998, 2079,
    1494, 1057, 1218, 1168, 1236, 1076, 1174, 1139, 1427, 1487, 1483, 1513, 1357, 1165, 1282, 1110, 1297, 1185, 1222, 1284, 1444, 1575, 1737, 1763]
MONTHS = [f"{1969 + i // 12}-{i % 12 + 1:02}" for i in range(192)]


def noise(points, hanging, seed):
    """Noise of standard deviation 1 in which each value hangs on the one before it."""
    rng = random.Random(seed)
    value, values = rng.gauss(0, 1), []
    for _ in range(points):
        values.append(value)
        value = hanging * value + math.sqrt(1 - hanging * hanging) * rng.gauss(0, 1)
    return values


def told(values, sensitivity="normal"):
    return lasting_changes(range(len(values)), values, sensitivity)


def test_a_change_of_level_and_a_change_of_trend_are_told_apart():
    [step] = told([0.0] * 60 + [10.0] * 60)
    assert (step.at, step.kind) == (60, "level") and step.strength > 1
    [corner] = told([0.1 * i + 2 * max(0, i - 70) for i in range(120)])
    assert (corner.at, corner.kind) == (70, "trend")
    [jump_on_a_slope] = told([0.5 * i + (40 if i >= 33 else 0) for i in range(100)])
    assert (jump_on_a_slope.at, jump_on_a_slope.kind) == (33, "level")


def test_the_month_in_which_seat_belts_became_compulsory():
    text = digest_series(DRIVERS, MONTHS, name="drivers")
    assert "Level shifts (mean of whole years): at 1973-11-01 2053 -> 1799; at 1983-02-01 1625 -> 1278." in text and "Trend changes" not in text


def test_slopes_before_and_after_are_told_in_a_unit_that_fits_the_length():
    start = datetime(2024, 1, 1)
    for step, count, unit, size in ((timedelta(days=30), 120, "year", 365.2425), (timedelta(days=1), 120, "day", 1), (timedelta(hours=1), 60, "hour", 1 / 24),
                                    (timedelta(minutes=1), 60, "minute", 1 / 1440), (timedelta(seconds=1), 60, "second", 1 / 86400), (None, 60, "point", 1)):
        corner = count // 2
        values = [100 + 3.0 * max(0, i - corner) for i in range(count)]
        times = None if step is None else [start + i * step for i in range(count)]
        text = digest_series(values, times)
        each = 3.0 if step is None else 3.0 * size / (step / timedelta(days=1))
        where = f"#{corner}" if step is None else f"{times[corner]:%Y-%m-%d %H:%M:%S}".removesuffix(":00").removesuffix(" 00:00")
        [line] = [x for x in text.split("\n") if x.startswith("Trend changes")]
        place, before, arrow, after = line.removeprefix(f"Trend changes (per {unit}): at ").removesuffix(".").rsplit(" ", 3)
        assert (place, before, arrow) == (where, "0", "->") and float(after) == pytest.approx(each, rel=1e-3)
        assert f" per {unit}, last tenth" in text.split("\n")[2]


def test_noise_alone_is_rarely_told_as_a_change():
    """Also where neighbours are alike and the values wander, as they do in most real series."""
    for hanging, limits in ((0.0, (0, 2, 8)), (0.5, (1, 4, 15)), (0.8, (3, 12, 35))):
        series = [noise(150, hanging, seed) for seed in range(60)]
        found = [100 * sum(bool(told(values, level)) for values in series) / len(series) for level in SENSITIVITY]
        assert found == sorted(found) and all(a <= b for a, b in zip(found, limits)), (hanging, found)


def test_a_jump_of_two_standard_deviations_is_found():
    hits = 0
    for seed in range(40):
        at = random.Random(seed).randint(75, 225)
        values = [v + (2 if i >= at else 0) for i, v in enumerate(noise(300, 0.3, 100 + seed))]
        hits += any(abs(change.at - at) <= 10 and change.kind == "level" for change in told(values))
    assert hits >= 36


def test_one_jump_is_told_as_one():
    """Not as two changes of trend, one on each side of it and a steep line between them."""
    for points, size in ((300, 3), (300, 10), (1000, 3)):
        right = 0
        for seed in range(25):
            at = random.Random(seed).randint(points // 4, 3 * points // 4)
            found = told([v + (size if i >= at else 0) for i, v in enumerate(noise(points, 0.3, 500 + seed))])
            right += [change.kind for change in found] == ["level"] and abs(found[0].at - at) <= points / 50
        assert right >= 23, (points, size, right)


def test_a_rise_that_takes_its_time_is_told_by_its_start_and_its_end():
    found = told([v + min(max(i - 120, 0), 60) / 4 for i, v in enumerate(noise(300, 0.3, 3))])
    assert [change.kind for change in found] == ["trend", "trend"]
    assert abs(found[0].at - 120) <= 5 and abs(found[1].at - 180) <= 5


def test_two_changes_close_to_each_other_stay_two():
    """A stretch of 16 points, less than two of the shortest pieces, in which the values are higher."""
    found = told([v + (6 if 140 <= i < 156 else 0) for i, v in enumerate(noise(300, 0.3, 8))])
    assert [(change.at, change.kind) for change in found] == [(140, "level"), (156, "level")]


def test_the_sensitivity_decides_about_small_changes():
    values = [v + (1.1 if i >= 90 else 0) for i, v in enumerate(noise(150, 0.2, 4))]
    counts = [len(told(values, level)) for level in ("low", "normal", "high")]
    assert counts[0] == 0 and counts[2] >= 1 and counts == sorted(counts)
    assert "Level shifts" in digest_series(values, sensitivity="high") and "Level shifts" not in digest_series(values, sensitivity="low")
    with pytest.raises(ValueError, match="one of low, normal, high, not 'extreme'"):
        digest_series(values, sensitivity="extreme")


def test_spikes_and_straight_lines_are_no_lasting_changes():
    rng = random.Random(2)
    values = noise(300, 0.2, 9)
    for _ in range(9):
        values[rng.randrange(300)] += rng.choice((-40, 40))
    assert told(values) == []
    for steady in ([7.0] * 200, [1e9] * 50, [3 - 0.7 * i for i in range(300)], [1e6 + 1e-3 * i for i in range(90)], [1.0] * 5 + [9.0] * 6):
        assert told(steady) == []


def test_nothing_changes_with_the_units():
    values = [v + (3 if i >= 120 else 0) + 0.1 * max(0, i - 170) for i, v in enumerate(noise(240, 0.4, 5))]
    known = [(c.at, c.kind) for c in told(values)]
    assert len(known) >= 1
    for scale, shift in ((1e-9, 0), (1e9, -3e10), (-2.5, 40)):
        assert [(c.at, c.kind) for c in told([scale * v + shift for v in values])] == known
    assert [(c.at, c.kind) for c in lasting_changes([1e9 + 3600 * i for i in range(240)], values)] == known


def many():
    """Nine levels in a row."""
    return [level + v for k, level in enumerate((0, 60, 20, 100, 40, 160, 90, 130, 10)) for v in noise(40, 0, k)]


def test_with_less_room_the_plainest_changes_are_told_and_the_others_counted():
    profile = profile_series(many(), name="steps")
    assert [c["index"] for c in profile["changes"]] == [40 * k for k in range(1, 9)]
    seen = []
    for budget in (1000, 330, 250, 130):
        text = render_series(profile, budget)
        [line] = [x for x in text.split("\n") if x.startswith("Level shifts")]
        more = int(line.rpartition("; ")[2].split(" ")[0]) if line.endswith(" more.") else 0
        seen.append(line.count(" -> "))
        assert line.count(" -> ") + more == 8
    assert seen[0] == 8 and seen == sorted(seen, reverse=True) and seen[-1] in (1, 3)


def test_the_command_line_and_the_table_take_the_sensitivity(tmp_path, capsys):
    values = [v + (1.1 if i >= 90 else 0) for i, v in enumerate(noise(150, 0.2, 4))]
    path = tmp_path / "load.csv"
    path.write_text("load\n" + "\n".join(map(repr, values)), encoding="utf-8")
    assert main(["series", str(path), "--sensitivity", "high", "--json"]) == 0
    [profile] = json.loads(capsys.readouterr().out)
    assert profile["changes"] and profile["changes"][0]["kind"] == "level"
    assert main(["series", str(path), "--sensitivity", "low"]) == 0 and "Level shifts" not in capsys.readouterr().out
    rows = [{"day": f"2026-01-01 {i // 60:02}:{i % 60:02}", "load": v} for i, v in enumerate(values)]
    assert "Level shifts" in digest_table_series(rows, "day", sensitivity="high") and "Level shifts" not in digest_table_series(rows, "day", sensitivity="low")


def test_changes_are_written_on_the_picture():
    bent = [100 + 2.0 * max(0, i - 60) - 5.0 * max(0, i - 90) for i in range(120)]
    times = [datetime(2026, 1, 1) + timedelta(days=i) for i in range(120)]
    profile = profile_series(bent, times)
    picture = draw_series(profile, bent, times, "text").svg()
    assert "from 0 to 2 per day" in picture and "from 2 to -3 per day" in picture
    assert "from 1625 to 1278" in draw_series(profile_series(DRIVERS, MONTHS), DRIVERS, MONTHS, "text").svg()


@pytest.mark.parametrize("seed", [4, 7, 19, 22, 32])
def test_a_fall_inside_a_rise_does_not_take_the_other_changes_with_it(seed):
    """A price rises, falls back at once and rises faster, crashes and recovers, with noise that wanders. The means on both
    sides of the fall are alike, so it is no level shift, but the turns around it lean on that cut: without it they
    are too weak to stay, and nothing would be told of the whole course."""
    rng, wander, prices = random.Random(seed), 0.0, []
    for i in range(300):
        course = 20 + 0.5 * max(0, i - 60) + 0.4 * max(0, i - 150) - 3.9 * max(0, i - 210) + 3.4 * max(0, i - 230) - 14 * (i >= 150)
        wander = 0.8 * wander + rng.gauss(0, 2.0)
        prices.append(round(course + wander, 2))
    told = profile_series(prices)["changes"]
    assert [change["kind"] for change in told] == ["trend"] * 4
    assert all(abs(int(change["at"][1:]) - at) <= near for change, (at, near) in zip(told, ((60, 15), (150, 2), (210, 3), (230, 3))))
