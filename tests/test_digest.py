import json
import math
import random
from datetime import datetime, timedelta

import pytest

from brillq_digest import digest_series, digest_table, load_table, profile_series, profile_table
from brillq_digest.cli import main
from brillq_digest.load import numbers
from brillq_digest.stats import fmt, quantile, rdp, theil_sen


@pytest.mark.parametrize(
    "value, text",
    [(266590, "266.6k"), (932200, "932.2k"), (9999, "9999"), (12345, "12.35k"), (1234567, "1.235M"),
     (-45000, "-45k"), (2.5e9, "2.5B"), (3.14159, "3.142"), (0, "0"), (0.000123, "0.000123"), (None, "n/a")],
)
def test_number_format(value, text):
    assert fmt(value) == text


def test_number_parsing_modes():
    assert numbers(["1,234.5", "12", "", "NA"])[0] == [1234.5, 12.0, None, None]
    assert numbers(["1 234,5", "12,25", "3"])[0] == [1234.5, 12.25, 3.0]
    assert numbers([1, 2.5, None])[0] == [1.0, 2.5, None]
    _values, share = numbers(["a", "b", "1"])
    assert share < 0.5


def test_stats_helpers():
    assert quantile([1, 2, 3, 4], 0.5) == 2.5
    assert theil_sen(list(range(20)), [2 * x + 1 for x in range(20)]) == pytest.approx(2)
    assert rdp([(x, 0.0) for x in range(100)], 5)[:1] == [0]


def listings(n=2000, seed=1):
    rng = random.Random(seed)
    base = {"Warsaw": 16000, "Krakow": 14000, "Gdansk": 13000, "Poznan": 11000}
    rows = []
    for i in range(n):
        city = rng.choice(list(base))
        size = rng.uniform(25, 120)
        rows.append({"id": i + 1, "city": city, "size_m2": round(size, 1),
                     "price_pln": round(size * base[city] * rng.uniform(0.95, 1.05)),
                     "listed": (datetime(2024, 1, 1) + timedelta(days=i)).date().isoformat(),
                     "balcony": rng.choice(["yes", "no"]),
                     "note": f"flat {i} with {rng.randint(1, 5)} rooms and a long description"})
    rows[3]["price_pln"] = ""
    rows.append(dict(rows[10]))
    return rows


def test_table_profile_kinds_and_relationships():
    profile = profile_table(listings())
    kinds = {c["name"]: c["kind"] for c in profile["columns"]}
    assert kinds == {"id": "numeric", "city": "categorical", "size_m2": "numeric", "price_pln": "numeric",
                     "listed": "datetime", "balcony": "boolean", "note": "text"}
    assert profile["duplicates"] == 1
    price = next(c for c in profile["columns"] if c["name"] == "price_pln")
    assert price["missing"] == 1 and price["integer"]
    listed = next(c for c in profile["columns"] if c["name"] == "listed")
    assert listed["step_seconds"] == 86400
    assert profile["correlations"][0][:2] == ("size_m2", "price_pln")
    group = profile["groups"][0]
    assert (group["by"], group["value"]) == ("city", "price_pln")
    assert group["means"][0][0] == "Warsaw"


def test_table_digest_fits_budget_and_is_exact():
    rows = listings()
    text = digest_table(rows, budget=500, name="listings.csv")
    assert len(text) <= 500 * 4
    assert text.startswith("listings.csv: 2,001 rows x 7 columns (1 duplicate row).")
    prices = sorted(r["price_pln"] for r in rows if r["price_pln"] != "")
    assert f"max {fmt(float(prices[-1]))}" in text
    assert "1 missing (0.05%)" in text
    small = digest_table(rows, budget=120)
    assert len(small) <= 480 and "more columns" in small


def test_inputs_csv_semicolon_polish_numbers_and_frames():
    csv_text = "miasto;cena;data\nWarszawa;1 234,50;2024-01-01\nKrak\u00f3w;999,99;2024-01-02\nGda\u0144sk;1 500,00;2024-01-03\n"
    profile = profile_table(csv_text)
    cena = next(c for c in profile["columns"] if c["name"] == "cena")
    assert cena["kind"] == "numeric" and cena["max"] == 1500.0
    assert load_table([["a", "b"], [1, 2], [3, 4]]) == {"a": [1, 3], "b": [2, 4]}

    class Frame:
        columns = ("x",)

        def to_dict(self, orient):
            return {"x": [1, 2, 3]}

    assert load_table(Frame()) == {"x": [1, 2, 3]}


def hourly(days=90, shift_at=None, seed=2):
    rng = random.Random(seed)
    start = datetime(2024, 1, 1)
    times, values = [], []
    for h in range(24 * days):
        moment = start + timedelta(hours=h)
        value = 100 + 0.02 * h + 30 * math.sin(2 * math.pi * moment.hour / 24) + rng.gauss(0, 3)
        if shift_at is not None and h >= shift_at:
            value += 40
        times.append(moment.isoformat())
        values.append(value)
    return times, values


def test_series_trend_season_shift_anomaly_and_gaps():
    times, values = hourly(shift_at=1200)
    values[300] = 900.0
    del times[500:510]
    del values[500:510]
    profile = profile_series(values, times, name="load")
    assert profile["trend"]["direction"] == "rising"
    assert profile["season"]["period"] == 24 and profile["season"]["name"] == "day"
    [change] = profile["changes"]
    shift_at = datetime.fromisoformat(change["at"])
    a_week_of_the_rise = 0.02 * 168
    assert change["kind"] == "level" and change["after"] - change["before"] == pytest.approx(40 + a_week_of_the_rise, abs=1)
    assert abs((shift_at - datetime(2024, 1, 1)).total_seconds() / 3600 - 1200) <= 30
    assert profile["anomalies"][0]["value"] == 900.0
    assert profile["gaps"] == 1 and profile["gap_points"] == 10
    text = digest_series(values, times, name="load", budget=300)
    assert len(text) <= 1200 and "every 24 points (one day)" in text and "900" in text


def test_series_without_time_and_noise_only():
    rng = random.Random(5)
    noise = [50 + rng.gauss(0, 2) for _ in range(800)]
    profile = profile_series(noise, name="noise")
    assert profile["trend"]["direction"] == "flat"
    assert profile["changes"] == [] and profile["anomalies"] == []
    assert profile_series([], name="empty")["points"] == 0
    assert "no numeric values" in digest_series(["a", "b"])


def test_cli(tmp_path, capsys):
    times, values = hourly(days=20)
    path = tmp_path / "load.csv"
    path.write_text("time,load,temp\n" + "\n".join(f"{t},{v:.2f},{20 + i % 7}" for i, (t, v) in enumerate(zip(times, values))), encoding="utf-8")
    assert main(["table", str(path), "--budget", "300"]) == 0
    assert capsys.readouterr().out.startswith("load.csv: 480 rows x 3 columns.")
    assert main(["series", str(path), "--time", "time", "--value", "load"]) == 0
    assert "Series load: 480 points" in capsys.readouterr().out
    assert main(["series", str(path), "--time", "time", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert [s["name"] for s in data] == ["load", "temp"]
    assert main(["series", str(path), "--time", "missing"]) == 2


def test_readme_examples_are_real_output():
    from pathlib import Path

    import pytest

    from brillq_digest.demo import meter_series, orders_csv, traffic_series

    readme = Path(__file__).resolve().parent.parent / "README.md"
    if not readme.exists():
        pytest.skip("no README next to the tests")
    text = readme.read_text(encoding="utf-8")
    values, times = traffic_series()
    assert digest_table(orders_csv(), budget=500, name="orders.csv") in text
    assert digest_series(values, times, name="requests_per_hour", budget=410) in text
    assert digest_series(*meter_series(), name="house_kwh") in text


def test_one_thing_is_told_as_one():
    assert digest_table("a\n5\n").startswith("Table: 1 row x 1 column.\nColumns:\n- a (integer): only 1 value: 5 (100%)")
    assert "(1 duplicate row)" in digest_table("a,b\n1,x\n1,x\n2,y\n") and "- b (category, 1 value): x 100%" in digest_table({"a": [1, 2, 3], "b": ["x"] * 3})
    assert digest_series([4.0]).startswith("Series: 1 point.")
    hours = [datetime(2026, 1, 1) + timedelta(hours=h) for h in range(40)]
    lost, twice = [*hours[:20], *hours[21:]], [*hours[:20], hours[19], *hours[20:]]
    assert "every 1 hour" not in digest_series(range(39), lost) and ", 1 gap (1 point missing)" in digest_series(range(39), lost)
    assert ", 1 repeated time" in (told := digest_series(range(41), twice)) and "repeated times" not in told
    assert ", 1 row without a number" in (told := digest_series([*range(20), None, *range(20)])) and "1 rows" not in told
