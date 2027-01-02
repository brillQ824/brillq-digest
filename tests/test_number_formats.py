"""Numbers as people write them: every table here says in which notation it is written, and is read as it was meant."""

import json
import math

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
from brillq_digest.load import open_date, read_columns
from brillq_digest.notation import read_numbers, unit_of

NO_BREAK, NARROW = "\u00a0", "\u202f"

# The notation, a table, and what its columns hold: the numbers, and the unit if there is one.
TABLES = [
    ("German account", "Datum;Betrag;Saldo\n02.01.2026;1.234,56;10.000,00\n03.01.2026;-12,00;9.988,00\n05.01.2026;2.500,5;12.488,50\n",
     {"Betrag": ([1234.56, -12, 2500.5], ""), "Saldo": ([10000, 9988, 12488.5], "")}),
    ("German, euro behind", "Monat,Umsatz\nJan,\"1.234,56 €\"\nFeb,12 €\nMrz,\"1.000.000,00 €\"\n", {"Umsatz": ([1234.56, 12, 1e6], "€")}),
    ("German populations", "Ort\tEinwohner\nA\t950\nB\t12.500\nC\t1.200.000\nD\t83.100\n", {"Einwohner": ([950, 12500, 1200000, 83100], "")}),
    ("German millions in words", "Jahr;Umsatz\n2024;12,5 Mio. €\n2025;13 Mio. €\n", {"Umsatz": ([12.5, 13], "Mio. €")}),
    ("German millions with hard spaces", f"Jahr;Umsatz\n2024;12,5{NO_BREAK}Mio.{NO_BREAK}€\n2025;13 Mio. €\n2026;1,5{NARROW}Mrd.{NO_BREAK}€\n", {"Umsatz": ([12.5, 13, 1500], "Mio. €")}),
    ("Polish millions, two spaces", f"rok;obrót\n2024;12,5 mln{NO_BREAK}zł\n2025;13 mln  zł\n2026;9 mln zł\n", {"obrót": ([12.5, 13, 9], "mln zł")}),
    ("Austrian, euro in front", "Posten;Betrag\na;€ 1.234,50\nb;-€ 99,90\n", {"Betrag": ([1234.5, -99.9], "€")}),
    ("Polish invoices", f"nr;netto;VAT\n1;1{NO_BREAK}234,56 zł;23%\n2;99,90 zł;8%\n3;12{NO_BREAK}000,00 zł;23%\n", {"netto": ([1234.56, 99.9, 12000], "zł"), "VAT": ([23, 8, 23], "%")}),
    ("Polish with plain spaces", "miasto;PKB\nA;1 234 567,8\nB;950,25\nC;12 345\n", {"PKB": ([1234567.8, 950.25, 12345], "")}),
    ("French narrow spaces", f"produit;prix;part\na;1{NARROW}234,56{NO_BREAK}€;12,5{NO_BREAK}%\nb;7,00{NO_BREAK}€;3{NO_BREAK}%\n", {"prix": ([1234.56, 7], "€"), "part": ([12.5, 3], "%")}),
    ("Spanish, four digits without a point", "a;b\n1;1234,5\n2;12.345,6\n3;7,25\n", {"b": ([1234.5, 12345.6, 7.25], "")}),
    ("Swiss apostrophes", "Konto,Stand\na,1'234.50\nb,12'000.00\nc,7.25\n", {"Stand": ([1234.5, 12000, 7.25], "")}),
    ("Swiss francs, curled apostrophes", "Konto;Stand\na;CHF 1’234.50\nb;CHF -7.25\n", {"Stand": ([1234.5, -7.25], "CHF")}),
    ("English", 'item,price\na,"1,234.50"\nb,12.25\nc,"1,000,000"\n', {"price": ([1234.5, 12.25, 1e6], "")}),
    ("dollars, losses in parentheses", 'quarter,result\nQ1,"$1,234.00"\nQ2,"($1,200.50)"\nQ3,-$5.00\n', {"result": ([1234, -1200.5, -5], "$")}),
    ("Indian groups", 'state,cost\na,"₹ 12,34,567.50"\nb,"₹ 1,00,000.00"\n', {"cost": ([1234567.5, 100000], "₹")}),
    ("Turkish percent in front", "ay;oran\nOcak;%12,5\nŞubat;%7\n", {"oran": ([12.5, 7], "%")}),
    ("Danish", "post;beløb\na;kr. 1.234,50\nb;kr. 12,00\n", {"beløb": ([1234.5, 12], "kr.")}),
    ("minus at the end", "Konto;Saldo\na;1.234,56-\nb;12,00\nc;5,10-\n", {"Saldo": ([-1234.56, 12, -5.1], "")}),
    ("typographic minus", "Ort;Temperatur\na;\u22123,5 °C\nb;12,0 °C\nc;– 1,5 °C\n", {"Temperatur": ([-3.5, 12, -1.5], "°C")}),
    ("scientific with a comma", "x;y\n1;1,5E+03\n2;2,5E-01\n", {"y": ([1500, 0.25], "")}),
    ("kilowatt-hours and megawatt-hours", "meter,load\na,120 kWh\nb,80.5 kWh\nc,1.2 MWh\n", {"load": ([120, 80.5, 1200], "kWh")}),
    ("prices per unit", "hour;price\n0;85,20 EUR/MWh\n1;-3,10 EUR/MWh\n", {"price": ([85.2, -3.1], "EUR/MWh")}),
    ("units below the header", "Zeit;P;T\nhh:mm;[kW];[°C]\n00:00;1,5;20,1\n00:15;1,7;20,0\n00:30;2,0;19,9\n", {"P": ([1.5, 1.7, 2], "kW"), "T": ([20.1, 20, 19.9], "°C")}),
    ("thousands and millions by letter", "firm,value\na,1.2M\nb,300K\nc,2.5M\n", {"value": ([1.2, 0.3, 2.5], "M")}),
    ("a comma decided by the column beside it", "a;b\n1,234;0,5\n5,678;0,25\n", {"a": ([1.234, 5.678], ""), "b": ([0.5, 0.25], "")}),
    ("texts in JSON", json.dumps([{"load": "1.234,5 kWh"}, {"load": "12,25 kWh"}, {"load": None}]), {"load": ([1234.5, 12.25, None], "kWh")}),
]


@pytest.mark.parametrize("text,wanted", [pytest.param(text, wanted, id=name) for name, text, wanted in TABLES])
def test_a_table_in_a_given_notation(text, wanted):
    read, infos = read_columns(load_table(text)), {info["name"]: info for info in profile_table(text)["columns"]}
    for name, (numbers, unit) in wanted.items():
        assert read[name].values == pytest.approx(numbers), name
        there = [number for number in numbers if number is not None]
        info = infos[name]
        assert (info["kind"], info["unit"], info["min"], info["max"]) == ("numeric", unit, pytest.approx(min(there)), pytest.approx(max(there)))
        assert info["unclear"] is None and info["two_ways"] == ()
        assert f"- {name} ({'integer' if info['integer'] else 'numeric'}{', ' * bool(unit)}{unit}" in digest_table(text)
    assert "unclear" not in digest_table(text)


ALONE = [  # one column, and its numbers; None for what is no number
    (["12.345", "1.234.567"], [12345, 1234567]), (["12345", "1,200"], [12345, 1200]),
    (["76", "175", "3,749", "2,064", "1,553"], [76, 175, 3749, 2064, 1553]), (["1,330", "1200", "630"], [1330, 1200, 630]),
    (["4,3215", "4,321", "4,3301"], [4.3215, 4.321, 4.3301]),
    (["$12", "($5)", "$30"], [12, -5, 30]), (["1,250", "(300)", "900"], [1250, -300, 900]),
    (["$1.2M", "$300K", "$2.5M"], [1.2, 0.3, 2.5]), (["€ 1.5 million", "€ 2 million"], [1.5, 2]), (["12 kwh", "2 mwh"], [12, 2000]),
    (["5 mW", "1 W", "7 mW"], [5, 1000, 7]), (["30 min", "45 min", "1.5 h"], [30, 45, 90]), (["300 kg", "1,2 t", "15,5 kg"], [300, 1200, 15.5]),
    (["300 K", "295 K"], [300, 295]), (["12 m²", "15 m2"], [12, 15]), (["1 day", "2 days", "3 days"], [1, 2, 3]), (["0", "12 %", "15 %"], [0, 12, 15]),
    (["+ 29,4", "- 1,0"], [29.4, -1]), ([1, "2,5", None, 3.5], [1, 2.5, None, 3.5]), (["1.5", "2", "1e3"], [1.5, 2, 1000]), ([10**400, 1], [math.inf, 1]),
    (["1,5", "inf", "2"], [1.5, math.inf, 2]),
]
NO_NUMBERS = [
    ["1.2.3", "1.2.4"], ["192.168.1.1", "10.0.0.1"], ["01.02.2024", "03.02.2024"], ["12:30", "13:45"], ["10-20", "20-30"], ["00-950", "02-134"],
    ["2024Q1", "2024Q2"], ["1935-", "1940-"], ["4 July", "12 July"], ["5 maja", "7 maja"], ["1930s", "1940s"], ["1891, Baldwin", "1901, Baldwin"],
    ["1_000", "2_000"], ["EUR 5 m2", "EUR 7 m2"], ["5 (five)", "6 (six)"], ["-5-", "-6-"], ["(5", "(6"], [True, False],
]


@pytest.mark.parametrize("given,wanted", ALONE)
def test_a_column_of_numbers(given, wanted):
    read = read_numbers(given)
    assert read.values == pytest.approx(wanted) and read.share == 1 and read.doubt is None


@pytest.mark.parametrize("given", NO_NUMBERS)
def test_what_is_no_number(given):
    assert read_numbers(given).share == 0


def test_a_slip_does_not_decide_a_column():
    many = ["9,739"] * 30 + ["16,416", "703", "3197"]
    assert read_numbers([*many, "1,1024"]).values == [9739] * 30 + [16416, 703, 3197, None]
    assert read_numbers(["17,189", "6,902", "3,943", "10,000", "13,5000"]).values == [17189, 6902, 3943, 10000, None]
    assert read_numbers(["1.23,5", "1,5"]).values == [None, 1.5] and read_numbers(["2002,", "1950"]).values == [None, 1950]


def test_a_number_below_one_decides_a_column_of_three_decimals():
    assert read_numbers(["3,456"] * 40 + ["0,532"]).values == [3.456] * 40 + [0.532]


@pytest.mark.parametrize("values,read,other", [
    (["1.234", "5.678"], [1.234, 5.678], ("1.234", 1.234, 1234)), (["1,234", "5,678"], [1234, 5678], ("1,234", 1234, 1.234)),
    (["3.400 €", "1.250 €"], [3400, 1250], ("3.400 €", 3400, 3.4)), (["$1,234", "$5,678"], [1234, 5678], ("$1,234", 1234, 1.234)),
    (["12345", "1.200"], [12345, 1.2], ("1.200", 1.2, 1200)),
    (["17,204", "09,380", "08,073"], [17204, 9380, 8073], ("17,204", 17204, 17.204)), (["1.234", "5,678"], [1.234, 5678], ("1.234", 1.234, 1234))])
def test_a_scale_that_nothing_decides_is_told(values, read, other):
    found = read_numbers(values)
    assert found.values == read and found.doubt == other
    text, number, else_ = other
    assert f'Scale unclear in load: "{text}" is read as {number:.15g}, could be {else_:.15g}.' in digest_table({"load": values})


def test_the_user_says_which_mark_stands_before_the_decimals(tmp_path, capsys):
    text = "day,load\n" + "".join(f'2026-01-{day:02},"{day},{day * 7:03}"\n' for day in range(28, 0, -1))
    path = tmp_path / "load.csv"
    path.write_text(text, encoding="utf-8")
    for decimal, low, high in ((",", 1.007, 28.196), (".", 1007, 28196)):
        info = profile_table(text, decimal=decimal)["columns"][1]
        assert (info["min"], info["max"], info["unclear"]) == (low, high, None)
        assert f"max {'28.2k' if high > 100 else '28.2'}, " in digest_table(text, decimal=decimal) and "unclear" not in digest_table(text, decimal=decimal)
        assert "unclear" not in digest_table_series(text, "day", decimal=decimal)
        assert main(["table", str(path), "--decimal", decimal]) == 0 and "unclear" not in capsys.readouterr().out
        assert main(["series", str(path), "--time", "day", "--decimal", decimal]) == 0 and "unclear" not in capsys.readouterr().out
        assert profile_series(["1,234", "1,250"], decimal=decimal)["unclear"] is None and "unclear" not in digest_series(["1,234", "1,250"], decimal=decimal)
    assert main(["table", str(path)]) == 0 and 'Scale unclear in load: "28,196" is read as 28196, could be 28.196.' in capsys.readouterr().out
    assert main(["series", str(path), "--time", "day"]) == 0 and 'scale unclear, "28,196" is read as 28196, could be 28.196' in capsys.readouterr().out
    with pytest.raises(ValueError, match="the decimal mark is"):
        profile_table(text, decimal=";")


def test_the_mark_given_does_not_change_what_the_column_says():
    assert read_numbers(["1.234,5", "2,25"], ".").values == [1234.5, 2.25] and read_numbers(["12", "13"], ",").values == [12, 13]


def test_two_columns_that_say_the_opposite_leave_a_third_open():
    table = {"a": ["1,5", "2,5"], "b": ["1.5", "2.5"], "c": ["1,234", "2,345"]}
    assert 'Scale unclear in c: "1,234" is read as 1234, could be 1.234.' in digest_table(table)
    assert "unclear" not in digest_table({"a": table["a"], "c": table["c"]})


def test_a_file_with_semicolons_is_likely_to_have_decimal_commas():
    digest = digest_table("id;load\nx;1,234\ny;2,345\n")
    assert 'Scale unclear in load: "1,234" is read as 1.234, could be 1234.' in digest
    assert 'Scale unclear in load: "1.234" is read as 1234, could be 1.234.' in digest_table("id;load\nx;1.234\ny;2.345\n")
    assert read_columns(load_table("id;price\nx;€ 1.234\ny;€ 2.345\n"))["price"].values == [1234, 2345]


def test_the_digest_says_how_numbers_with_a_comma_are_to_be_read():
    assert 'Decimal comma: "1.234,56" is 1234.56.' in digest_table("a;b\n1.234,56;x\n7,5;y\n")
    assert "Decimal comma" not in digest_table('a\n"1,234.5"\n"2,000.5"\n') and "Decimal comma" not in digest_table({"a": [1.5, 2.5]})


def test_two_notations_in_one_column():
    found = read_numbers(["1.234,50", "1,234.50", "2.000,10", "3,000.10", "7"])
    assert found.values == [1234.5, 1234.5, 2000.1, 3000.1, 7] and found.mixed == ("1,234.50", "1.234,50")
    assert "written in two ways, as 1,234.50 and 1.234,50" in digest_table({"a": ["1.234,50", "1,234.50", "2.000,10", "3,000.10"]})


def test_what_is_converted_or_taken_as_negative_is_told():
    digest = digest_table({"load": ["12 kWh", "15 kWh", "1.2 MWh", "0.5 MWh"], "result": ["1,250.50", "(300.00)", "(20.00)", "900.00"]})
    assert "- load (integer, kWh):" in digest and "2 converted from MWh" in digest and "1200" in digest
    assert "2 in parentheses, read as negative" in digest and "-300" in digest
    assert "1 converted from plain numbers" in digest_table({"a": ["1.2M", "300K", "2.5M", "950", "3M", "4M"]})
    assert read_numbers(["12 kg", "15 kg", "3 m"]).values == [12, 15, None]
    assert read_numbers([5.0] * 40 + ["5 kWh"]).unit == "" and read_numbers(["5 kWh"] * 40 + [5.0]).unit == "kWh"


def test_the_notes_of_a_table_are_no_negative_numbers():
    assert read_numbers(["(33)", "34", "35"]).values == [None, 34, 35] and read_numbers(["2013–", "2005–", "2009", "2012"]).values == [None, None, 2009, 2012]


def test_far_values_are_kept_and_not_only_counted():
    values = [*range(40, 60)] * 3 + [500, 900, 400, 450, -800]
    line = next(line for line in digest_table({"load": [f"{value} kW" for value in values]}).split("\n") if line.startswith("- load"))
    assert line.startswith("- load (integer, kW): ") and "4 far above 85 (900, 500, 450, ...)" in line and "1 far below 15" in line and "min -800" in line
    assert "2 far above 85 (900, 500)" in digest_table({"load": [*range(40, 60)] * 3 + [500, 900]})


def test_a_column_with_a_unit_is_no_identifier_and_one_that_counts_up_keeps_its_ends():
    assert profile_table({"a": [f"{i} km" for i in range(1, 40)]})["columns"][0]["kind"] == "numeric"
    assert "- meter (identifier, 39 unique): 1000123 to 1001491" in digest_table({"meter": list(range(1000123, 1001500, 36))})
    assert digest_table({"code": [f"K-{i}" for i in range(100, 160)]}).split("\n")[2] == "- code (identifier, 60 unique)"


def test_the_unit_stands_in_the_digest_of_a_series():
    assert digest_series(["1,5 MW", "1,7 MW", "2,0 MW"], name="P").startswith("Series P (MW): 3 points")
    text = "time;P\n[UTC];[kW]\n2026-01-01 00:00;1,5\n2026-01-01 00:15;1,7\n2026-01-01 00:30;2,0\n"
    assert digest_table_series(text, "time").startswith("Series P (kW): 3 points, 2026-01-01")


@pytest.mark.parametrize("cell,unit", [("[kW]", "kW"), ("(°C)", "°C"), ("EUR/MWh", "EUR/MWh"), ("W/m²", "W/m²"), ("%", "%"), ("W/", ""), ("Berlin", ""), ("", ""), (None, ""), (5, "")])
def test_a_cell_that_holds_only_a_unit(cell, unit):
    assert unit_of(cell) == unit


def test_a_first_row_of_units_only_when_numbers_follow():
    assert load_table("size\nm\nl\ns\n") == {"size": ["m", "l", "s"]}
    assert load_table("a,b\nkW,x\n1,2\n3,4\n")["a"] == ["kW", "1", "3"]


@pytest.mark.parametrize("dates,doubt", [
    (["01/01/2026", "01/02/2026", "01/03/2026"], ("01/02/2026", "2026-02-01", "2026-01-02")), (["01/02/2026", "13/02/2026"], None), (["01/02/2026", "02/13/2026"], None),
    (["01.02.2026", "01.03.2026"], None), (["2026-01-02", "2026-01-03"], None), (["01/01/2026"], None), (["99/02/2026", "01/02/2026"], None)])
def test_dates_whose_day_could_be_the_month(dates, doubt):
    numbers = list(range(len(dates)))
    assert open_date(dates) == doubt
    for digest in (digest_series(numbers, dates), digest_table({"day": dates, "n": numbers})):
        assert ('"01/02/2026" is read as 2026-02-01, could be 2026-01-02' in digest) == ("unclear" in digest) == bool(doubt)


def test_the_order_of_day_and_month_comes_from_the_table_or_from_the_user(tmp_path, capsys):
    begins, ends = ["10/1/2025", "11/1/2025", "12/1/2025"], ["10/31/2025", "11/30/2025", "12/31/2025"]
    table = {"begin": begins, "end": ends, "load": [1, 2, 3]}
    alone = {"begin": begins, "load": [1, 2, 3]}
    assert "- begin (date/time): 2025-10-01 to 2025-12-01, every month" in digest_table(table) and "unclear" not in digest_table(table)
    assert "3 points, 2025-10-01 to 2025-12-01, every month" in digest_table_series(table, "begin", ["load"])
    assert "2025-01-10 to 2025-01-12" in digest_table(alone) and "Order of day and month unclear in begin" in digest_table(alone)
    both = {**table, "other": ["31/10/2025", "30/11/2025", "31/12/2025"]}
    assert "Order of day and month unclear in begin" in digest_table(both)
    path = tmp_path / "load.csv"
    path.write_text("begin,load\n" + "".join(f"{day},{n}\n" for n, day in enumerate(begins)), encoding="utf-8")
    for day_first, option, first in ((True, "--day-first", "2025-01-10"), (False, "--month-first", "2025-10-01")):
        for digest in (digest_table(alone, day_first=day_first), digest_table_series(alone, "begin", day_first=day_first), digest_series([1, 2, 3], begins, day_first=day_first)):
            assert first in digest and "unclear" not in digest
        for command in (["table", str(path)], ["series", str(path), "--time", "begin", "--report", str(tmp_path / "report.html")]):
            assert main([*command, option]) == 0
            out = capsys.readouterr().out
            assert first in out and "unclear" not in out
        assert first in (tmp_path / "report.html").read_text(encoding="utf-8")
    with pytest.raises(SystemExit):
        main(["table", str(path), "--day-first", "--month-first"])
