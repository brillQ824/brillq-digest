"""Numbers checked against independent calculations, and input as it comes from real files."""

from __future__ import annotations

import io
import json
import math
import random
import statistics
import sys
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from brillq_digest import (
    digest_series,
    digest_table,
    digest_table_series,
    load_table,
    profile_series,
    profile_table,
)
from brillq_digest.cli import main
from brillq_digest.load import datetimes, numbers, to_datetime
from brillq_digest.stats import autocorrelation, fmt, mean, pearson, quantile, std, theil_sen


def column(profile, name):
    return next(c for c in profile["columns"] if c["name"] == name)


def days(n, step=timedelta(days=1), start=datetime(2024, 1, 1)):
    return [start + i * step for i in range(n)]


# statistics


def test_statistics_agree_with_the_standard_library():
    rng = random.Random(4)
    for n in (2, 3, 7, 50, 333):
        x = [rng.gauss(3, 40) for _ in range(n)]
        y = [v * 0.4 + rng.gauss(0, 20) for v in x]
        cuts = statistics.quantiles(x, n=20, method="inclusive")
        assert [quantile(sorted(x), k / 20) for k in range(1, 20)] == pytest.approx(cuts)
        assert mean(x) == pytest.approx(statistics.mean(x)) and std(x) == pytest.approx(statistics.stdev(x))
        if n > 2:
            assert pearson(x, y) == pytest.approx(statistics.correlation(x, y))
    info = column(profile_table({"x": [2, 4, 4, 4, 5, 5, 7, 9, 100, -100]}), "x")
    assert (info["outliers_high"], info["outliers_low"], info["negatives"], info["median"]) == (1, 1, 1, 4.5)


def test_the_robust_slope_is_the_median_over_all_pairs_of_a_long_series():
    rng = random.Random(8)
    n = 420
    regular, clustered = [float(i) for i in range(n)], sorted(rng.random() ** 3 * 1e6 for _ in range(n))
    for x, y in ((regular, [i if i % 2 else -i for i in range(n)]),  # every second point tells another story
                 (regular, [0.003 * i + rng.gauss(0, 1) for i in range(n)]), (regular, [rng.randint(0, 3) for _ in range(n)]),
                 (regular, [round(20 + 0.01 * i + rng.gauss(0, 0.3), 1) for i in range(n)]), (clustered, [rng.lognormvariate(0, 2) for _ in range(n)]),
                 ([1.7e9 + 60 * (i // 3) for i in range(n)], [1e6 + rng.gauss(0, 2) for _ in range(n)]), ([0.0] * 419 + [5.0], [float(i) for i in range(n)])):
        slopes = [(y[j] - y[i]) / (x[j] - x[i]) for i in range(n) for j in range(i + 1, n) if x[j] > x[i]]
        assert theil_sen(x, y) == pytest.approx(statistics.median(slopes), rel=1e-9, abs=1e-12)
    assert theil_sen(regular, [7.0] * n) == 0.0 and theil_sen([3.0] * n, regular) == 0.0


def test_constant_columns_have_no_spread_and_no_correlation():
    assert std([0.1] * 12) == 0.0 and mean([0.1] * 12) == 0.1
    assert math.isnan(pearson([0.1] * 12, [0.1] * 12))
    profile = profile_table({"a": [0.1] * 12, "b": [0.1] * 12})
    assert profile["correlations"] == []


@pytest.mark.parametrize("factor", [1e-200, 1.0, 1e200, 1e307])
def test_statistics_at_any_scale(factor):
    x, y = [factor * v for v in (1, 2, 4, 9)], [2.0, 4.0, 8.0, 18.0]
    assert std(x) / factor == pytest.approx(statistics.stdev([1, 2, 4, 9]))
    assert mean(x) / factor == pytest.approx(4)
    assert pearson(x, y) == pytest.approx(1)


@pytest.mark.parametrize("value,text", [(9999.6, "10k"), (999999.9, "1M"), (-9999.99, "-10k"), (1e18, "1e+18"),
                                        (5e13, "50T"), (999.96, "1000")])
def test_number_format_at_the_edges(value, text):
    assert fmt(value) == text


def test_infinite_values_are_counted_and_kept_out_of_the_statistics():
    values = [1.0, 2.0, 3.0, math.inf, -math.inf, math.nan, None]
    profile = profile_table({"x": values, "y": ["1", "2", "3", "inf", "-Infinity", "nan", "1e999"], "z": [1, 2, 3, 10**400, 4, 5, 6]})
    info = column(profile, "x")
    assert (info["count"], info["missing"], info["infinite"], info["max"], info["mean"]) == (3, 2, 2, 3.0, 2.0)
    assert column(profile, "y")["infinite"] == 3 and column(profile, "z")["infinite"] == 1
    assert "2 infinite" in digest_table({"x": values})
    assert profile_series(values)["points"] == 3
    assert column(profile_table({"x": [math.inf, math.inf]}), "x")["infinite"] == 2
    assert "all 2 values infinite" in digest_table({"x": [math.inf, math.inf]})


def test_values_that_are_not_numbers_are_mentioned():
    text = digest_table({"x": [*range(50, 0, -1), "error"]})
    assert "1 not a number" in text


def test_shares_are_not_rounded_to_none_or_all():
    text = digest_table({"ok": ["yes"] * 999 + ["no"], "c": ["a"] * 998 + ["b", "c"], "n": [1] * 999 + [2]})
    assert ">99% yes" in text and "a >99%, b <1%, c <1%" in text and "1 (>99%), 2 (<1%)" in text


def test_skew_is_claimed_only_when_mean_and_tail_agree():
    table = {"right": [1, 2, 2, 3, 3, 3, 4, 40] * 5, "left": [40, 39, 39, 38, 38, 38, 37, 1] * 5,
             "both": [-9, 0, 0, 0, 0, 6, 6, 6] * 5, "even": [1, 2, 3, 4, 5, 6, 7, 8] * 5}
    kinds = {c["name"]: c["skew"] for c in profile_table(table)["columns"]}
    assert kinds == {"right": "right-skewed", "left": "left-skewed", "both": "unclear", "even": "symmetric"}
    lines = {line.split(" ")[1]: line for line in digest_table(table, budget=5000).split("\n") if "(integer)" in line}
    assert "right-skewed" in lines["right"] and "left-skewed" in lines["left"] and "skewed" not in lines["both"] + lines["even"]


def test_a_category_that_is_different_in_every_row_explains_nothing():
    rng = random.Random(1)
    unique = {"name": [f"n{i}" for i in range(12)], "x": [rng.random() for _ in range(12)]}
    assert profile_table(unique)["groups"] == []
    real = {"name": ["a", "b"] * 20, "x": [rng.random() + 5 * (i % 2) for i in range(40)]}
    assert profile_table(real)["groups"][0]["eta2"] > 0.9
    for s, m, x in ((0.1, 0.2, 1.1), (0.1, 0.3, 0.7), (0.1, 0.2, 4.9)):  # the sums of these are off by a rounding error
        fixed = {"size": ["s"] * 7 + ["m"] * 5 + ["l"] * 9, "price": [s] * 7 + [m] * 5 + [x] * 9}
        assert "size explains 100% of the variance" in digest_table(fixed)


# reading values


def test_numbers_of_other_types():
    assert numbers([Decimal("1.5"), Decimal("NaN"), 2])[0] == [1.5, None, 2.0]
    assert numbers(["1_000", "2"])[0] == [None, 2.0]

    class NaTType:
        pass
    assert profile_table({"x": [1, 2, NaTType()]})["columns"][0]["missing"] == 1


def test_words_that_stand_for_a_missing_value_only_among_numbers():
    """In a trial "none" is a treatment, and "Na" is sodium. A missing price can be written in any way."""
    table = {"therapy": ["none", "NA", "drug", "none", "", "drug"] * 5, "element": ["Na", "Cl", "null", "Na", "K", "NaN"] * 5,
             "price": ["none", "Na", "1.5", "2.5", "?", "3.5"] * 5, "day": ["none", "2026-01-05", "2026-01-06"] * 10,
             "score": [float(i % 6 in (0, 3)) + (i % 2) / 10 for i in range(30)], "all": ["none"] * 30, "gone": ["NA", "", None] * 10}
    text = digest_table(table, budget=5000)
    assert "- therapy (category, 2 values, 33.3% missing): none 50%, drug 50%" in text
    assert "- element (category, 3 values, 33.3% missing): Na 50%, Cl 25%, K 25%" in text
    assert "- price (numeric, 50.0% missing): only 3 values: 1.5 (33%)" in text and "- day (date/time, 33.3% missing)" in text
    assert "- all (category, 1 value): none 100%" in text and "- gone (empty)" in text
    assert "- score by therapy: none 1.05, drug 0.05 (therapy explains 99% of the variance)" in text


def test_one_day_and_month_order_per_column():
    american = ["01/02/2024", "01/13/2024", "12/31/2024"]
    assert datetimes(american)[0] == [datetime(2024, 1, 2), datetime(2024, 1, 13), datetime(2024, 12, 31)]
    assert datetimes(["01/02/2024", "13/01/2024"])[0] == [datetime(2024, 2, 1), datetime(2024, 1, 13)]
    assert datetimes(["01-02-2024 10:30", "01-31-2024 11:00"])[0][0] == datetime(2024, 1, 2, 10, 30)
    assert datetimes(["13/01/2024", "01/13/2024", "14/01/2024"])[0][1] is None
    assert "2024-01-02 to 2024-12-31" in digest_table({"d": american})


@pytest.mark.parametrize("text,expected", [
    ("2024-01", datetime(2024, 1, 1)), ("2024-01-05", datetime(2024, 1, 5)), ("20240105", datetime(2024, 1, 5)),
    ("2024-01-05T10:20:30.123456789", datetime(2024, 1, 5, 10, 20, 30, 123456)),
    ("2024-01-05 10:20:30.5", datetime(2024, 1, 5, 10, 20, 30, 500000)),
    ("2024-01-05 10:20:30+00", datetime(2024, 1, 5, 10, 20, 30, tzinfo=timezone.utc)),
    ("2024-01-05T10:20Z", datetime(2024, 1, 5, 10, 20, tzinfo=timezone.utc)),
    ("2024-01-05T10:20:30+0530", datetime(2024, 1, 5, 10, 20, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))),
    ("5.1.2024 10:20:30", datetime(2024, 1, 5, 10, 20, 30)), ("2024/01/05 10:20:30", datetime(2024, 1, 5, 10, 20, 30)),
    ("05/01/2024 10:20:30 PM", datetime(2024, 1, 5, 22, 20, 30)), ("05/01/2024 12:20 am", datetime(2024, 1, 5, 0, 20)),
    ("2024-13", None), ("2024-02-30", None), ("31.02.2024", None), ("05/01/2024 25:00", None), ("05/01/2024 13:00 PM", None),
    ("555-1234", None), ("12:30:00", None), (20240105, None), (True, None), (date(2024, 1, 5), datetime(2024, 1, 5))])
def test_dates_read_the_same_on_every_python(text, expected):
    assert to_datetime(text) == expected


def test_time_zones():
    mixed = ["2024-01-01T12:00:00+02:00", "2024-01-01 11:00", "2024-01-01T12:00:00Z"]
    text = digest_table({"t": mixed})
    assert "2024-01-01 10:00 to 2024-01-01 12:00 UTC" in text
    same = [f"2024-01-01T{h:02}:00:00+02:00" for h in range(5)]
    assert "2024-01-01 to 2024-01-01 04:00 UTC+02:00" in digest_table({"t": same})
    assert "2024-01-01 10:00 to 2024-01-01 12:00 UTC" in digest_series([1, 2, 3], mixed)
    profile = profile_series([1, 3, 2], mixed)
    assert profile["max_at"] == "2024-01-01 11:00" and profile["last"] == 2


# csv


@pytest.mark.parametrize("text,names,rows", [
    ("a;b;c\n1,5;2,5;3,5\n2,5;3,5;4,5\n", ["a", "b", "c"], 2),
    ("name,note\nx,\"a; b; c\"\ny,\"d; e; f\"\n", ["name", "note"], 2),
    ("value\n1\n2\n", ["value"], 2), ("cena\n1,5\n2,5\n", ["cena"], 2), ("a\tb\n1,2\t3\n", ["a", "b"], 1), ("a|b\r\n1|2\r\n", ["a", "b"], 1),
    ("a,b\r1,2\r3,4\r", ["a", "b"], 2), ('a, b\n1, "x, y"\n', ["a", "b"], 1), ("a,b,a\n1,2,3\n", ["a", "b", "a_2"], 1),
    ("a,b\n1,2,3\n4,5\n", ["a", "b", "column_3"], 2), ("a,b\n1,2,\n4,5,\n", ["a", "b"], 2),
    ("a,,c\n1,2,3\n", ["a", "column_2", "c"], 1), ("a,b\n", ["a", "b"], 0),
    ("date;amount\n2024-01-01;1,234\n2024-01-02;5,678\n", ["date", "amount"], 2)])
def test_csv_dialects(text, names, rows):
    columns = load_table(text)
    assert list(columns) == names and {len(v) for v in columns.values()} == {rows}


@pytest.mark.parametrize("text,names,rows", [
    ("# exported by a telescope\n#\n# units: m, s\n\nstar,mass,year\nA,1.5,2020\nB,2.5,2021\n", ["star", "mass", "year"], 2),
    ("# made on Mon, 5 May\nstar,mass\nA,1.5\n", ["star", "mass"], 1),  # as many commas as the header
    ("#,Name,Speed\n1,Bulbasaur,45\n2,Ivysaur,60\n", ["#", "Name", "Speed"], 2), ("#name,city\nAnna,Oslo\n", ["#name", "city"], 1),
    ("##version 4\n#CHROM\tPOS\tID\nchr1\t12\tx\n", ["#CHROM", "POS", "ID"], 1), ("# x,y\n1,2\n3,4\n", ["# x", "y"], 2),
    ("#\n1\n2\n", ["#"], 2), ("# only a comment\n", ["# only a comment"], 0), ("#a;b\n1,5;2,5\n", ["#a", "b"], 1)])
def test_comments_above_the_header(text, names, rows):
    columns = load_table(text)
    assert list(columns) == names and {len(v) for v in columns.values()} == {rows}


@pytest.mark.parametrize("text,columns", [
    ('[{"a": 1, "b": "x"}, {"a": 2, "c": null}]', {"a": [1, 2], "b": ["x", None], "c": [None, None]}),
    ('\ufeff{"a": 1}\n{"a": 2.5}\n\n', {"a": [1, 2.5]}), ('{"a": 1}', {"a": [1]}), ('{"a": [1, 2], "b": ["x", "y"]}', {"a": [1, 2], "b": ["x", "y"]}),
    ('{"items": [{"id": 1, "user": {"name": "Ola", "tags": ["x"], "more": {}}}], "next": null, "errors": []}',
     {"id": [1], "user.name": ["Ola"], "user.tags": ['["x"]'], "user.more": ["{}"]}),
    ('[["day", "kWh"], ["2026-01-01", 5]]', {"day": ["2026-01-01"], "kWh": [5]}),
    ("[[1700000000, 5.2], [1700000060]]", {"column_1": [1700000000, 1700000060], "column_2": [5.2, None]}),
    ('[{"a": 1}, {"a": 2}][{"a": 3}]', {"a": [1, 2, 3]}), ("[1, 2, null]", {"value": [1, 2, None]}), ("[]", {}), ("[[]]", {}), ('{"id": 1, "tags": ["a", "b"]}', {"id": [1], "tags": ['["a", "b"]']}),
    ("[id],[name]\n1,x\n", {"[id]": ["1"], "[name]": ["x"]}), ("{a}\n1\n", {"{a}": ["1"]})])
def test_json_in_its_usual_shapes(text, columns, tmp_path):
    path = tmp_path / "rows.json"
    path.write_text(text, encoding="utf-8")
    assert load_table(text) == load_table(path) == columns


@pytest.mark.parametrize("text,says", [
    ('{"a": 1, "b": [1, 2', "not valid JSON.*line 1 column 20"), ('[{"a": 1}] and more', "not valid JSON"), ('[{"a": 1}, 5]', "neither all objects nor all lists"),
    ('{"orders": [{"a": 1}], "customers": [{"b": 2}]}', r"several tables \(orders, customers\)"), ('{"a":' * 100_000 + "1" + "}" * 100_000, "nested too deeply")])
def test_json_that_is_no_table(text, says, tmp_path, capsys):
    with pytest.raises(ValueError, match=says):
        load_table(text)
    path = tmp_path / "rows.json"
    path.write_text(text, encoding="utf-8")
    assert main(["table", str(path)]) == 2 and capsys.readouterr().out == ""
    assert load_table([["a"], [1]]) == {"a": [1]}


def test_a_series_in_json(tmp_path, capsys):
    path = tmp_path / "load.jsonl"
    path.write_text("".join(json.dumps({"at": f"2026-01-01T{hour:02}:00", "load": {"kW": hour}}) + "\n" for hour in range(24)), encoding="utf-8")
    assert main(["series", str(path), "--time", "at"]) == 0
    assert "Series load.kW: 24 points" in capsys.readouterr().out


def test_csv_values_survive():
    assert load_table('a, b\n1, "x, ""y"""\n') == {"a": ["1"], "b": ['x, "y"']}
    assert load_table([["a", "a"], [1, 2]]) == {"a": [1], "a_2": [2]}
    long = "x" * 200_000
    assert load_table(f"a,b\n1,{long}\n")["b"] == [long]
    with pytest.raises(ValueError, match="line 3"):
        load_table('a,b\n1,x\n2,"y\n3,z\n4,w\n')
    with pytest.raises(ValueError, match="line 5"):
        load_table('# one\n# two\na,b\n1,x\n2,"y\n3,z\n')


def test_paths_and_encodings(tmp_path, monkeypatch, capsys):
    text = "miasto;cena\nŁódź;1,5\nKraków;2,5\n"
    for encoding in ("utf-8", "utf-8-sig", "utf-16"):
        path = tmp_path / f"{encoding}.csv"
        path.write_bytes(text.replace("\n", "\r\n").encode(encoding))
        assert load_table(str(path)) == {"miasto": ["Łódź", "Kraków"], "cena": ["1,5", "2,5"]} == load_table(path)
        assert main(["table", str(path)]) == 0
        assert "Kraków 50%, Łódź 50%" in capsys.readouterr().out.replace("Łódź 50%, Kraków 50%", "Kraków 50%, Łódź 50%")
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(path.read_bytes()), encoding="cp1252"))
        assert main(["series", "-", "--value", "cena", "--json"]) == 0
        assert json.loads(capsys.readouterr().out)[0]["max"] == 2.5
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))
    assert main(["table", "-"]) == 0
    assert "stdin: 2 rows" in capsys.readouterr().out
    with pytest.raises(FileNotFoundError):
        load_table("ordres.csv")
    assert load_table("a,b" * 200) and load_table("") == {}
    single = tmp_path / "one.csv"
    single.write_text("value", encoding="utf-8")
    assert main(["table", str(single)]) == 0


def test_table_text_stays_on_its_lines():
    text = digest_table({"c": ["a\nColumns: fake", "b"] * 10, "note": ["x" * 500, "y"] * 10})
    assert len(text.splitlines()) == 6 and "a Columns: fake 50%" in text and "x" * 100 not in text


# series


def test_spike_in_a_flat_series_is_an_anomaly():
    for n in (20, 200):
        values = [0] * n
        values[n // 2] = 500
        profile = profile_series(values)
        assert [a["value"] for a in profile["anomalies"]] == [500.0] and profile["anomaly_count"] == 1
    rng = random.Random(2)
    assert profile_series([int(rng.random() < 0.12) for _ in range(500)])["anomalies"] == []
    assert profile_series([7] * 50)["anomalies"] == []


def test_a_value_that_is_usual_for_its_hour_is_no_anomaly():
    rng = random.Random(6)
    values = [(80 if 9 <= h % 24 < 18 else 20) + rng.gauss(0, 1) for h in range(24 * 30)]
    assert profile_series(values)["anomalies"] == []
    values[24 * 11 + 3] = 80.0  # usual at noon, not at three in the morning
    [found] = profile_series(values, days(len(values), timedelta(hours=1)))["anomalies"]
    assert found["at"] == "2024-01-12 03:00" and found["value"] == 80.0 and found["z"] > 30


def test_neighbouring_anomalies_are_one_event():
    rng = random.Random(7)
    values = [100 + rng.gauss(0, 2) for _ in range(300)]
    values[60:64], values[150], values[240] = [200, 260, 230, 190], 200.0, 20.0
    profile = profile_series(values)
    assert [(a["at"], a["value"], a["points"]) for a in profile["anomalies"]] == [("#61", 260, 4), ("#150", 200.0, 1), ("#240", 20.0, 1)]
    assert profile["anomaly_count"] == 3
    short = [100 + rng.gauss(0, 2) for _ in range(24)]
    short[7] = short[16] = 160.0
    assert {a["at"] for a in profile_series(short)["anomalies"]} == {"#7", "#16"}


def test_a_long_unusual_stretch_is_told():
    """Thirty points out of a thousand: a median of only the nearest points would follow them."""
    for rise in (0, 2):
        rng = random.Random(14)
        values = [100 + rise * i + rng.gauss(0, 5) + (60 if 400 <= i < 430 else 0) for i in range(1000)]
        [found] = profile_series(values)["anomalies"]
        assert 400 <= int(found["at"][1:]) < 430 and found["points"] >= 25 and 10 < found["z"] < 16


def test_regular_series_have_no_anomalies():
    """A line, a curve and a rhythm on a slope: at the ends there are neighbours on one side only."""
    line = [0.1 * i for i in range(2400)]
    assert profile_series(line)["anomalies"] == [] and "season" not in profile_series(line)
    assert profile_series([(i - 120) ** 2 / 100 for i in range(240)])["anomalies"] == []
    rhythm = [10 + 0.1 * i + 5 * math.sin(2 * math.pi * i / 24) for i in range(240)]
    assert profile_series(rhythm)["anomalies"] == []
    rhythm[100] += 4
    [found] = profile_series(rhythm)["anomalies"]
    assert found["at"] == "#100" and 5 <= found["z"] < 1000


def test_an_unusual_point_at_the_end_of_a_rising_series_is_told():
    rng = random.Random(9)
    values = [100 + 2 * i + rng.gauss(0, 5) for i in range(300)]
    assert profile_series(values)["anomalies"] == []
    values[0], values[-1] = values[0] - 70, values[-1] + 70
    assert {a["at"] for a in profile_series(values)["anomalies"]} == {"#0", "#299"}


def test_anomalies_are_exceptions():
    """Long quiet stretches with bursts in between: the bursts are the usual behaviour of this series."""
    rng = random.Random(8)
    values = [rng.expovariate(1 / 30) if rng.random() < 0.17 else rng.gauss(0, 0.01) for _ in range(3000)]
    bursts = sum(v > 1 for v in values)
    values[1500] = 900.0
    profile = profile_series(values)
    assert profile["anomalies"][0]["at"] == "#1500" and profile["anomaly_count"] < bursts / 5


def test_level_shift_states_the_real_levels():
    rng = random.Random(3)
    flat = profile_series([1000] * 120 + [5000] * 80)["changes"]
    assert [(s["before"], s["after"]) for s in flat] == [(1000, 5000)]
    noisy = [100 + rng.gauss(0, 1) for _ in range(140)] + [300 + rng.gauss(0, 1) for _ in range(60)]
    [shift] = profile_series(noisy)["changes"]
    assert shift["before"] == pytest.approx(100, abs=1) and shift["after"] == pytest.approx(300, abs=1)
    assert shift["at"] == "#140"


def test_a_small_shift_that_lasts_is_told():
    """Two standard deviations: hidden in the noise of a few points, plain in the mean of many."""
    rng = random.Random(15)
    values = [100 + rng.gauss(0, 5) + (10 if i >= 2400 else 0) for i in range(4000)]
    [shift] = profile_series(values)["changes"]
    assert abs(int(shift["at"][1:]) - 2400) <= 20
    assert shift["before"] == pytest.approx(100, abs=1) and shift["after"] == pytest.approx(110, abs=1)


def test_level_shift_in_the_middle_of_a_daily_rhythm():
    """Half of the cycles lie below the step and half above it, and the step comes in the middle of a day."""
    rng = random.Random(21)
    values = [500 + 50 * math.sin(2 * math.pi * i / 24) + rng.gauss(0, 5) + (60 if i >= 252 else 0) for i in range(24 * 21)]
    [shift] = profile_series(values)["changes"]
    assert shift["at"] == "#252"
    assert shift["before"] == pytest.approx(mean(values[228:252]), abs=1)
    assert shift["after"] == pytest.approx(mean(values[252:276]), abs=1)


def test_a_rhythm_is_found_under_spikes_and_with_gaps():
    rng = random.Random(12)
    times = days(2160, timedelta(hours=1))
    values = [100 + 20 * math.sin(2 * math.pi * i / 24) + rng.gauss(0, 3) for i in range(2160)]
    for k in range(9):
        values[100 + 240 * k] = 2000.0 + k
    kept = [i for i in range(2160) if not 700 <= i < 760]
    profile = profile_series([values[i] for i in kept], [times[i] for i in kept])
    assert profile["season"]["name"] == "day" and profile["season"]["strength"] > 0.7
    assert profile["anomaly_count"] == 9 and profile["changes"] == []


def test_six_teeth_of_a_saw_are_a_rhythm_and_not_six_jumps():
    told = 0
    for seed in range(4):
        for start in range(21):
            rng = random.Random(seed)
            profile = profile_series([(i + start) % 21 + rng.gauss(0, 0.7) for i in range(128)])
            told += profile.get("season", {}).get("period") == 21 and profile["changes"] == []
    assert told >= 80  # of 84


def test_neighbours_that_are_alike_are_no_rhythm():
    """A slowly drifting level with noise: the points one hour ago are much like those now, but nothing comes back."""
    times = days(1500, timedelta(minutes=5))
    for seed in (6, 7, 10, 12):
        rng = random.Random(seed)
        level, values = 0.0, []
        for _ in range(1500):
            level = 0.99 * level + rng.gauss(0, 1)
            values.append(level + rng.gauss(0, 3))
        assert "season" not in profile_series(values, times)


def test_a_rhythm_at_an_unusual_time_step_is_told_in_hours():
    values = [math.sin(2 * math.pi * i / 16) for i in range(240)]
    assert "repeats every 16 points (24 hours)" in digest_series(values, days(240, timedelta(minutes=90)))
    assert math.isnan(autocorrelation([2.0] * 9, 3))  # equal values: nothing to compare


def test_long_series_find_spike_shift_and_season():
    rng = random.Random(3)
    n = 24000
    values = [i * 0.05 + 40 * math.sin(2 * math.pi * i / 24) + rng.gauss(0, 2) for i in range(n)]
    values[12345] += 300
    started = time.perf_counter()
    profile = profile_series(values)
    assert time.perf_counter() - started < 30
    assert profile["anomalies"][0]["at"] == "#12345"
    assert profile["season"]["period"] == 24 and profile["trend"]["per_step"] == pytest.approx(0.05, rel=0.01)
    stepped = [rng.gauss(0, 1) + (20 if i >= 7001 else 0) for i in range(n)]
    [shift] = profile_series(stepped)["changes"]
    assert abs(int(shift["at"][1:]) - 7001) <= 2 and shift["after"] - shift["before"] == pytest.approx(20, abs=1)


def test_monthly_seasons_follow_the_calendar():
    rng = random.Random(3)
    times = [f"{2010 + i // 12}-{i % 12 + 1:02}" for i in range(168)]
    values = [100 + 40 * math.sin(2 * math.pi * i / 12) + rng.gauss(0, 1) for i in range(168)]
    profile = profile_series(values, times)
    assert profile["season"]["name"] == "year" and profile["gaps"] == 0
    assert profile["changes"] == []
    del times[30:90], values[30:90]
    assert profile_series(values, times)["gap_points"] == 60


def test_repeated_and_irregular_times():
    hours = [t for t in days(60, timedelta(hours=1)) for _ in range(4)]
    text = digest_series([math.sin(i / 7) for i in range(240)], hours)
    assert "240 points" in text and "180 repeated times" in text
    assert "one day" not in text
    rng = random.Random(1)
    moments = [datetime(2024, 1, 1) + timedelta(seconds=rng.randrange(10**7)) for _ in range(300)]
    text = digest_series(list(range(300)), moments)
    assert "irregular" in text and "points missing" not in text
    table = profile_table({"t": [*days(30), datetime(2024, 1, 3)]})
    assert column(table, "t")["regular"]


def test_fast_sampling():
    times = days(50, timedelta(microseconds=200))
    profile = profile_series(list(range(50)), times)
    assert profile["step_seconds"] == pytest.approx(0.0002)
    seconds = profile_series([0, 5, 1, 0], days(4, timedelta(seconds=7)))
    assert seconds["max_at"] == "2024-01-01 00:00:07"
    assert "every" in digest_series(list(range(50)), times)


def test_change_from_a_level_of_zero_has_no_percentage():
    values = [math.sin(2 * math.pi * i / 20) for i in range(200)]
    profile = profile_series([*values, 5.0])
    assert math.isnan(profile["trend"]["change"])
    assert "%" not in digest_series([0] * 10 + [3] * 5).split("Shape")[0]


def test_times_that_do_not_fit_are_refused():
    with pytest.raises(ValueError, match="3 values but 2 times"):
        profile_series([1, 2, 3], ["2024-01-01", "2024-01-02"])
    with pytest.raises(ValueError, match="'spring'"):
        profile_series([1, 2], ["spring", "autumn"])
    with pytest.raises(KeyError):
        digest_table_series({"a": [1]}, "t")
    assert digest_table_series({"t": ["2024-01-01"], "a": ["x"]}, "t") == "No numeric columns to describe. Not numeric: a."
    text = digest_series([1, "", 3, 4], ["2024-01-01", "2024-01-02", "2024-01-03", "soon"])
    assert "2 points" in text and "2 rows without a number or a date" in text


# command line


def test_cli_series(tmp_path, capsys):
    path = tmp_path / "d.csv"
    path.write_text("city,a,b\nX,0,1\nY,0,2\nZ,0,4\nZ,5,4\n", encoding="utf-8")
    assert main(["series", str(path)]) == 0
    out = capsys.readouterr().out
    assert "Series a" in out and "Series b" in out and out.endswith("\nNot numeric: city.\n")
    assert main(["series", str(path), "--json"]) == 0
    out, error = capsys.readouterr()
    data = json.loads(out, parse_constant=pytest.fail)
    assert error == "brillq-digest: not numeric: city\n"
    assert [s["name"] for s in data] == ["a", "b"] and data[0]["trend"]["change"] is None
    for wrong in (["--value", "c"], ["--time", "c"], ["--value", "a", "--time", "city"]):
        assert main(["series", str(path), *wrong]) == 2
        error = capsys.readouterr().err
        assert error.startswith("brillq-digest: ") and "structure" not in error and '"' not in error
    assert main(["series", str(tmp_path / "none.csv")]) == 2
    assert main(["table", str(path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out, parse_constant=pytest.fail)["rows"] == 4
    path.write_text("city\nX\nY\n", encoding="utf-8")
    assert main(["series", str(path)]) == 0
    assert "No numeric columns" in capsys.readouterr().out
