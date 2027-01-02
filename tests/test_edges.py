"""Tables and series at the edge: nothing in them, one value, numbers too large to add up, rows that do not fit."""

import json
import math
from datetime import datetime, timedelta

import pytest
from test_report import check

from brillq_digest import (
    digest_series,
    digest_table,
    digest_table_series,
    load_table,
    profile_series,
    profile_table,
    visual,
)
from brillq_digest.cli import main
from brillq_digest.load import booleans, datetimes, is_missing, numbers, spacing, to_datetime
from brillq_digest.series import render_series
from brillq_digest.stats import (
    autocorrelation,
    best_period,
    mean,
    ols_slope,
    pearson,
    quantile,
    rdp,
    theil_sen,
)

START = datetime(2026, 1, 5)


def days(n):
    return [START + timedelta(days=i) for i in range(n)]


def column(profile, name):
    return next(c for c in profile["columns"] if c["name"] == name)


# input ---------------------------------------------------------------------------------------

def test_rows_of_every_shape():
    assert load_table([]) == {}
    assert load_table([3, 1, 2]) == {"value": [3, 1, 2]}
    assert load_table([["a", "b"], [1, 2]]) == {"a": [1], "b": [2]}


def test_a_value_that_cannot_be_compared_is_not_missing():
    class Vector:
        def __ne__(self, other):
            raise ValueError("the truth value of an array is ambiguous")

        __hash__ = None

    assert not is_missing(Vector())


def test_words_in_a_column_of_polish_numbers():
    values, share = numbers(["1 234,50", "2 000,00", "brak danych", "7"])
    assert values == [1234.5, 2000.0, None, 7.0] and share == 0.75


@pytest.mark.parametrize(("text", "expected"), [
    ("2026-W03", datetime(2026, 1, 12)),
    ("2026-W03-5", datetime(2026, 1, 16)),
    ("2026-W60", None),
    ("123/4/5", None),
    ("1/2/345", None),
])
def test_weeks_and_things_that_only_look_like_dates(text, expected):
    assert to_datetime(text) == expected


def test_columns_without_any_value():
    assert datetimes([None, ""]) == ([None, None], 0.0)
    assert booleans([None, ""]) is False
    assert spacing([START]) is None and spacing([START, START]) is None


def test_the_separator_is_the_one_that_splits_every_row():
    assert load_table("a;b\n1,5;2\n2,5;3\n") == {"a": ["1,5", "2,5"], "b": ["2", "3"]}
    assert list(load_table("one column\nand, a comma\n")) == ["one column"]


# statistics ----------------------------------------------------------------------------------

def test_statistics_of_too_little():
    assert math.isnan(mean([])) and math.isnan(quantile([], 0.5)) and math.isnan(pearson([1, 2], [2, 1]))
    assert ols_slope([1, 1], [2, 4]) == (0.0, 3) and theil_sen([1], [1]) == 0.0
    assert math.isnan(autocorrelation([1, 2, 3], 0)) and math.isnan(autocorrelation([1, 2, 3], 5))
    assert best_period([1, 2, 1, 2]) is None and best_period([1, 2] * 6, [50]) is None


def test_numbers_too_large_to_add_up():
    huge = [1.7e308, 1.7e308, 1.6e308]
    assert 1.6e308 <= mean(huge) <= 1.7e308


def test_the_points_that_describe_a_line():
    line = [(float(i), 5.0) for i in range(30)]
    kept = rdp(line, 4)
    assert kept[0] == 0 and kept[-1] == 29 and len(kept) <= 4
    assert rdp([(1.0, 2.0)] * 5, 4) == sorted(set(rdp([(1.0, 2.0)] * 5, 4)))
    peak = rdp([(float(i), 9.0 if i == 7 else 0.0) for i in range(20)], 5)
    assert 7 in peak


# tables --------------------------------------------------------------------------------------

def test_a_table_with_everything_worth_a_remark():
    n = 60
    table = {
        "id": list(range(1, n + 1)),
        "day": [d.strftime("%Y-%m-%d") for d in days(n // 2) + [t + timedelta(days=9) for t in days(n)[n // 2:]]],
        "amount": [100.0 + i % 7 for i in range(n - 2)] + [-500.0, 0.0],
        "note": ["x" * 400 + str(i) for i in range(n)],
    }
    table["day"][5], table["day"][6] = "soon", "later"
    profile = profile_table(table)
    assert column(profile, "id")["kind"] == "id" and column(profile, "amount")["outliers_low"]
    text = digest_table(table, budget=4000)
    assert "far below" in text and "negative" in text and "2 not dates" in text and "gap" in text
    assert "..." in text


def test_a_date_of_one_object_in_the_examples():
    text = digest_table([{"when": START + timedelta(hours=i), "value": i * 1.5} for i in range(4)])
    assert "2026-01-05" in text


def test_a_table_of_one_row_and_of_numbers_that_are_missing():
    assert "last row" not in digest_table([{"a": 1.5}])
    profile = profile_table({"a": [1.0, None, None], "b": ["x", "y", "z"]})
    assert profile["rows"] == 3


# series --------------------------------------------------------------------------------------

def test_series_of_several_columns_and_of_none():
    table = {"day": days(30), "up": [float(i) for i in range(30)], "down": [float(-i) for i in range(30)], "word": ["a"] * 30}
    text = digest_table_series(table, "day", budget=2000)
    assert "Series up" in text and "Series down" in text and text.endswith("\n\nNot numeric: word.")
    assert digest_table_series({"day": days(3), "word": ["a"] * 3}, "day") == "No numeric columns to describe. Not numeric: word."
    with pytest.raises(KeyError, match="no column"):
        digest_table_series(table, "nothing")


def test_a_digest_never_exceeds_its_budget():
    profile = profile_series([math.sin(i / 3) * 10 + i for i in range(200)], days(200), name="wave")
    for budget in (150, 200, 300, 600, 2000):
        assert len(render_series(profile, budget)) <= 4 * budget
    for size in (1, 2, 5, 9, 12, 40):
        assert digest_series([float(i % 5) for i in range(size)], name="short")


# pictures ------------------------------------------------------------------------------------

def test_pictures_of_unusual_columns():
    table = {"when": days(12), "text": [f"a longer remark number {i}" for i in range(12)], "none": [None] * 12, "flat": [1] * 12}
    profile = profile_table(table)
    digest = digest_table(table)
    check(visual.draw_table(profile, digest, 900, "plan.csv"), visual.report_table(profile, digest, 900, "plan.csv"))


def test_a_report_of_several_series(tmp_path, capsys):
    path = tmp_path / "t.csv"
    path.write_text("day,a,b\n" + "".join(f"2026-01-{i:02d},{i},{40 - i}\n" for i in range(1, 29)), encoding="utf-8")
    out = tmp_path / "r.html"
    assert main(["series", str(path), "--time", "day", "--report", str(out)]) == 0
    assert out.read_text(encoding="utf-8").count("What the model reads") == 2
    words = tmp_path / "w.csv"
    words.write_text("day,word\n2026-01-01,a\n2026-01-02,b\n", encoding="utf-8")
    capsys.readouterr()
    assert main(["series", str(words), "--time", "day", "--report", str(out)]) == 2
    assert "no numeric column" in capsys.readouterr().err


def test_the_same_result_as_json(tmp_path, capsys):
    path = tmp_path / "t.csv"
    path.write_text("a,b\n1,x\n2,y\n", encoding="utf-8")
    assert main(["table", str(path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["rows"] == 2
