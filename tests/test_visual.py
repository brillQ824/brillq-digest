"""The picture and the report of this library, drawn from ordinary, empty, large and hostile data."""

import json
import random
from itertools import accumulate

import pytest
from test_report import EVIL, check

from brillq_digest import profile_series, profile_table, visual
from brillq_digest.cli import main
from brillq_digest.demo import orders_csv, traffic_series
from brillq_digest.series import render_series
from brillq_digest.table import render_table


def series(values, times=None, name="s"):
    profile = profile_series(values, times, name=name)
    text = render_series(profile, 200)
    stage, html = visual.draw_series(profile, values, times, text), visual.report_series([(profile, values, times, text)])
    check(stage, html)
    return stage.svg("light"), html


def table(raw, name="t"):
    profile = profile_table(raw)
    text = render_table(profile, 300, name)
    stage, html = visual.draw_table(profile, text, len(str(raw)), name), visual.report_table(profile, text, len(str(raw)), name)
    check(stage, html)
    return stage.svg("light"), html


def test_the_findings_are_written_on_the_series():
    picture, html = series(*traffic_series())
    assert "2,160 points told in" in picture
    assert "1290 on 2025-01-26 11:00" in picture and "from 481.1 to 544.3" in picture and "the same rhythm every day" in picture
    assert "Seasonality: repeats every 24 points" in html


def test_a_series_that_only_rises():
    rng = random.Random(1)
    picture, _ = series([i + rng.gauss(0, 3) for i in range(1200)])
    assert "from start to end" in picture or "from " in picture


@pytest.mark.parametrize("values", [[], [3], [5] * 50, list(accumulate(random.Random(2).gauss(0, 5) for _ in range(3000)))], ids=["empty", "one", "flat", "walk"])
def test_other_series(values):
    series(values, name=EVIL)


def test_every_column_of_a_table_has_a_card():
    picture, html = table(orders_csv(500), "orders.csv")
    for word in ("order_id", "region", "revenue", "units moves with revenue"):
        assert word in picture
    assert "orders.csv: 500 rows" in html


def test_odd_tables():
    picture, _ = table({"a": [None] * 5, "b": [True, False, True, None, True], "c" + EVIL: [EVIL] * 5, "d": [1] * 5,
                        **{f"n{i}": [i, 2, 3, 4, 99] for i in range(9)}}, EVIL)
    assert "5 more columns" in picture and "nothing in it" in picture
    table({})


def test_both_commands_save_the_report(tmp_path, capsys):
    (tmp_path / "o.csv").write_text(orders_csv(200), encoding="utf-8")
    values, times = traffic_series(400)
    (tmp_path / "t.csv").write_text("time,requests,label\n" + "\n".join(f"{t},{v},x" for t, v in zip(times, values)), encoding="utf-8")
    assert main(["table", str(tmp_path / "o.csv"), "--json", "--report", str(tmp_path / "o.html")]) == 0
    json.loads(capsys.readouterr().out)
    assert "200 rows told in" in (tmp_path / "o.html").read_text(encoding="utf-8")
    assert main(["series", str(tmp_path / "t.csv"), "--time", "time", "--report", str(tmp_path / "t.html")]) == 0
    assert "400 points told in" in (tmp_path / "t.html").read_text(encoding="utf-8")
