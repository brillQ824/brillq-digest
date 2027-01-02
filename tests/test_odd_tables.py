"""Tables as devices, offices and people leave them: what the data do not settle is told, and nothing is left out without a word."""

import csv
import io
import json
import random
import re
import threading
from datetime import datetime, timedelta

import pytest

from brillq_digest import digest_table, digest_table_series, load_table, profile_table, render_table
from brillq_digest import load as loading
from brillq_digest.cli import main
from brillq_digest.load import datetimes, read_columns, to_datetime, written_days
from brillq_digest.notation import read_numbers
from brillq_digest.tokens import most_tokens

HOURS = [f"{datetime(2025, 6, 1) + timedelta(hours=hour):%Y-%m-%d %H:%M}" for hour in range(1000)]


def line(digest, name):
    return next(text for text in digest.split("\n") if text.startswith(f"- {name} "))


# a scale that is open ------------------------------------------------------------------------

FUEL = ["1,759 €", "1,819 €", "1,659 €"]


@pytest.mark.parametrize("values", [FUEL, [*FUEL, "2 €"], ["€ 1,759", "€ 1,819"], ["EUR 1,759", "EUR 1,819"], ["1,759", "1,819", "2", "1,659"]])
def test_three_decimals_beside_a_currency_are_told_or_settled_by_the_table(values):
    alone = read_numbers(values)
    assert alone.doubt and {round(number / first, 9) for number, first in [alone.doubt[1:]]} == {1000}
    beside = {"liter": ["41,07", "38,50", "52,31", "12,00"][:len(values)], "preis": values}
    assert max(read_columns(beside)["preis"].values) <= 2 and "unclear" not in digest_table(beside)
    assert max(read_numbers(values, ",").values) <= 2 and read_numbers(values, ",").doubt is None


def test_a_file_with_semicolons_has_rather_three_decimals():
    said = digest_table("datum;preis\n01.03.2025;1,759 €\n02.03.2025;1,819 €\n")
    assert 'Scale unclear in preis: "1,759 €" is read as 1.759, could be 1759.' in said
    assert 'Scale unclear in gas: "zł 4.187" is read as 4187, could be 4.187.' in digest_table("tag;gas\na;zł 4.187\nb;zł 4.158\n")
    assert 'Scale unclear in kg: "1,250" is read as 1.25, could be 1250.' in digest_table("x;kg\na;1,250\nb;2,500\nc;3\n")


@pytest.mark.parametrize("values", [["951", "776", "270", "1,205"], ["23", "782", "1,704", "3,393", "418", "97", "311"]])
def test_one_of_the_numbers_has_a_separator(values):
    assert max(read_numbers(values).values) > 1000 and read_numbers(values).doubt is None
    assert read_numbers([text.replace(",", ".") for text in values]).doubt


def test_far_larger_numbers_without_a_separator_settle_the_scale():
    for values in (["950", "1,200", "870"], ["950", "1.200", "870"]):
        read = read_numbers(values)
        assert read.values == [950, 1200, 870] and read.doubt is None and read.by_size
    assert read_numbers(["12", "1,250", "2,500"]).doubt == ("1,250", 1250, 1.25)


def test_the_table_and_the_size_of_the_numbers_contradict_each_other():
    said = digest_table({"menge": ["950", "1,250", "870", "2,500"], "preis": ["3,50", "12,25", "4,10", "7,99"]})
    assert 'Scale unclear in menge: "1,250" is read as 1.25, could be 1250.' in said


# numbers and words ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [71, 400])
def test_a_sensor_that_says_err_stays_a_column_of_numbers(bad, tmp_path, capsys):
    rng = random.Random(1)
    cells = ["ERR"] * bad + [f"{rng.gauss(21, 2):.1f}" for _ in range(1000 - bad)]
    rng.shuffle(cells)
    table = {"time": HOURS, "temperature": cells, "humidity": [f"{rng.gauss(50, 5):.1f}" for _ in HOURS], "state": ["ok"] * 1000}
    told = line(digest_table(table), "temperature")
    assert told.startswith("- temperature (numeric): min ") and told.endswith(f'; {bad} not numbers, e.g. "ERR"')
    series = digest_table_series(table, "time", budget=1500)
    assert f"Series temperature: {1000 - bad} points" in series and "Series humidity" in series and series.endswith("Not numeric: state.")
    assert digest_table_series({name: table[name] for name in ("time", "temperature")}, "time").startswith(f"Series temperature: {1000 - bad} points")
    path = tmp_path / "sensors.csv"
    path.write_text("".join(",".join(row) + "\n" for row in zip(*([name, *values] for name, values in table.items()))), encoding="utf-8")
    assert main(["series", str(path), "--time", "time", "--budget", "1500"]) == 0
    assert capsys.readouterr().out.rstrip("\n") == series


def test_a_mark_below_a_single_name_is_no_unit():
    assert line(digest_table("grade\nA\n1\n2\n1\n2\n"), "grade").endswith('1 not a number, e.g. "A"')
    assert "power (integer, kW): " in digest_table("power\nkW\n1\n2\n") and "i (integer, A): " in digest_table("t,i\n,A\n1,1\n2,2\n")


def test_a_scale_that_ends_in_words_is_a_category():
    cards = [*map(str, range(2, 11)), *"JQKA"] * 4
    assert line(digest_table({"value": cards}), "value").startswith("- value (category, 13 values): 2 8%, ")


@pytest.mark.parametrize("words", [["<0.5"], ["#DIV/0!"], ["offline", "no data"], ["> 1000", "<LOD"]])
def test_what_stands_for_a_number_that_is_not_there(words):
    values = [*(f"{20 + k / 10:.1f}" for k in range(40)), *words * 5]
    info = profile_table({"a": values})["columns"][0]
    assert (info["kind"], info["bad"], info["bad_example"]) == ("numeric", 5 * len(words), words[0])


def test_names_that_are_mostly_digits_stay_texts_and_their_share_is_told():
    codes = [f"{n}A" if n % 7 == 0 else str(n) for n in range(10000, 10400, 3)]
    random.Random(2).shuffle(codes)
    table = {"time": HOURS[:len(codes)], "code": codes, "load": [str(n % 24) for n in range(len(codes))]}
    assert re.fullmatch(r'- code \(text, 134 distinct, median length 5\): e\.g\. "\d+A?"; "\d+A?"; 86% are numbers', line(digest_table(table), "code"))
    assert digest_table_series(table, "time").endswith("\n\nNot numeric: code.")


def test_columns_that_are_no_series_are_named_within_the_budget():
    table = {"time": HOURS[:30], "load": list(range(30)), **{f"a remark of the operator number {n}": ["x"] * 30 for n in range(40)}}
    for budget in (120, 300, 800):
        told = digest_table_series(table, "time", budget=budget)
        assert most_tokens(told) <= budget and "Not numeric: " in told
    assert "a remark of the operator number 0" in told and told.endswith(", ....") and "Not numeric: 40 columns." in digest_table_series(table, "time", budget=120)
    assert "Not numeric" not in digest_table_series(table, "time", ["load"])
    assert digest_table_series({"time": HOURS[:3], "word": ["a"] * 3}, "time", budget=10) == "No numeric columns to describe."


def test_what_is_no_date_is_told():
    days = [f"{day:02}.03.2025" for day in range(1, 31)]
    assert line(digest_table({"day": [*days, "Summe"]}), "day").endswith('every day; 1 not a date, e.g. "Summe"')


# a table that is none ------------------------------------------------------------------------

def test_rows_that_each_have_fields_of_their_own_are_refused_in_one_line(tmp_path, capsys):
    path = tmp_path / "fields.json"
    path.write_text(json.dumps([{f"id_{n}": n} for n in range(4000)]), encoding="utf-8")
    assert main(["table", str(path)]) == 2
    assert capsys.readouterr().err == "brillq-digest: this is no table: 4,000 rows x 4,000 columns, and not even 1 cell in 200 holds a value\n"


@pytest.mark.parametrize("data", [
    "a,b\n" + "1,2\n" * 5000 + "1," * 5000 + "1\n", [["a"], *[[1]] * 5000, [1] * 5000], {"long": [1] * 50000, **{f"c{n}": [1] for n in range(500)}}])
def test_one_long_row_or_column_does_not_fill_the_memory(data):
    with pytest.raises(ValueError, match="this is no table"):
        profile_table(data)


def test_a_table_with_few_values_in_each_row_is_read(monkeypatch):
    monkeypatch.setattr(loading, "MOST_CELLS", 1000)
    rows = [{"id": n, f"field_{n % 50}": n} for n in range(100)]
    assert len(load_table(rows)) == 51 and profile_table(rows)["rows"] == 100


def test_rows_that_are_the_same_are_counted_by_their_texts():
    rows = [["1", "a"], ["1", "a"], [1, "a"], ["1,a", ""], ["1", "a,"], [None, "a"], ["", "a"]]
    assert profile_table([["x", "y"], *rows])["duplicates"] == 2


# the first line ------------------------------------------------------------------------------

LOST = [
    ("a meter", "2025-01-01 00:00,9.99\n2025-01-01 01:00,0.52\n2025-01-01 02:00,0.41\n", 3),
    ("a German meter", "01.01.2025 00:00;9,99\n01.01.2025 01:00;0,52\n01.01.2025 02:00;0,41\n", 3),
    ("a German logger without times", "9,99;20,5\n0,52;20,7\n0,41;20,9\n", 3),
    ("the time of day", "08:30,5.1\n08:45,5.3\n", 2), ("one reading a line", "9.99\n0.52\n0.41\n", 3), ("a single line", "2025-01-01,5.1\n", 1),
    ("the same value twice", "0,0,0\n1,0,1\n", 2), ("names, ages and heights", "Anna,23,1.71\nTom,25,1.80\n", 2),
    ("below a comment", "# logger 7\n2025-01-01,9.5\n2025-01-02,0.4\n", 2), ("an empty column", ",2025-01-01,5\n,2025-01-02,6\n", 2), ("rows of a database", [(1, "Anna", 23.5), (2, "Tom", 25.1)], 2),
    ("texts in JSON", '[["2025-01-01", "5.1"], ["2025-01-02", "5.3"]]', 2),
]


@pytest.mark.parametrize("data,rows", [pytest.param(data, rows, id=name) for name, data, rows in LOST])
def test_a_first_line_of_values_is_a_row(data, rows):
    profile, told = profile_table(data), digest_table(data)
    assert profile["rows"] == rows and profile["columns"][0]["name"] == "column_1"
    assert told.split("\n")[1] == "The first line holds values, not names: the columns are numbered."


OPEN = ["1,2,3\n4,5,6\n7,8,9\n", "0.25,0.5,0.75\n5.1,5.3,6.1\n7.1,7.3,6.2\n", "Anna,23\nTom,25\nEva,31\n", "5cm,10cm,20cm\n5.1,5.3,6.1\n7.1,7.3,6.2\n"]


@pytest.mark.parametrize("text", OPEN)
def test_a_first_line_that_can_be_names_or_values_is_told(text, tmp_path, capsys):
    assert list(load_table(text)) == text.split("\n")[0].split(",")
    assert digest_table(text).split("\n")[1] == "The first line is read as the names, and could be values."
    path = tmp_path / "a.csv"
    path.write_text(text, encoding="utf-8")
    assert main(["series", str(path)]) == 0 and capsys.readouterr().out.startswith("The first line is read as the names, and could be values.\n\n")


@pytest.mark.parametrize("text", [
    "name,city\nAnna,Berlin\nTom,Paris\n", "country,2019,2020\nPL,5.1,5.3\nDE,7.1,7.3\n", "region,2024-01,2024-02\nA,5.1,5.3\nB,7.1,7.3\n", "2019,2020\n5.1,5.3\n7.1,7.3\n",
    ",0,1\n0,5.1,5.3\n1,7.1,7.3\n", '#,day,note\n1,2025-01-01,"a, b"\n2,2025-01-02,c\n', "day,0,1,2\n2025-01-01,5,6,7\n2025-01-02,5,6,7\n", "a,b\n", "a,b\n1,2,3\n4,5\n", 'mpg,cyl\nMazda,21,6\nDatsun,22.8,4\n'])
def test_names_are_taken_for_names(text):
    table = load_table(text)
    assert table.remark == table.comment == "" and list(table)[1] == text.split("\n")[0].split(",")[1]


BODY = "Datum;Wert\n" + "".join(f"{day:02}.01.2025;{100 + day % 7},{day % 10}\n" for day in range(1, 29))
TITLES = [
    ("sep=;\n" + BODY, ""), ('"sep=;"\n' + BODY, ""), ("Zählerstände 2025\n\n" + BODY, "Zählerstände 2025"), ("Zählerstände 2025;\n;\n" + BODY, "Zählerstände 2025"),
    ("Report, January 2025\n" + BODY, "Report, January 2025"), ("sep=;\nReport\nall meters\n" + BODY, "Report; all meters"),
    ("Station;Nord\n\nDatum;Wert;Ort\n" + "".join(f"{day:02}.01.2025;{100 + day},5;a\n" for day in range(1, 29)), "Station;Nord"),
]


@pytest.mark.parametrize("text,title", TITLES)
def test_what_stands_above_the_header_is_told_and_no_column(text, title):
    table = load_table(text)
    assert list(table)[:2] == ["Datum", "Wert"] and len(table["Wert"]) == 28 and table.comment == title
    told = digest_table(text)
    assert ("Above the header: " in told) == bool(title) and "- Datum (date/time): 2025-01-01 to 2025-01-28, every day" in told
    assert "Series Wert: 28 points, 2025-01-01 to 2025-01-28, every day" in digest_table_series(text, "Datum")


def test_a_title_above_a_table_of_words_needs_an_empty_line_below_it():
    assert list(load_table("Staff\n\nname;city\nAnna;Berlin\nTom;Paris\n")) == ["name", "city"]
    assert load_table("remark\nwell, good\nno, bad\nall, fine\n") == {"remark": ["well, good", "no, bad", "all, fine"]}
    assert list(load_table("id;place\n1;Berlin, Mitte\n2;Hamburg, 20095\n3;Köln, 50667\n")) == ["id", "place"]


# numbers that name things --------------------------------------------------------------------

def test_numbers_with_a_zero_in_front_are_names():
    rng = random.Random(3)
    table = {"time": HOURS, "post_code": [rng.choice(["01067", "04109", "10115", "80331"]) for _ in HOURS], "phone": [f"0{rng.randrange(10**9, 10**10)}" for _ in HOURS],
             "load": [f"{rng.random():.3f}" for _ in HOURS]}
    told = digest_table(table)
    assert line(told, "post_code").startswith("- post_code (category, 4 values): ") and line(told, "phone") == "- phone (identifier, 1000 unique)"
    assert digest_table_series(table, "time").endswith("Not numeric: post_code, phone.")
    assert digest_table_series(table, "time", ["phone"]).startswith("Series phone: 1,000 points")


@pytest.mark.parametrize("values", [["5", "12", "05", "7", "30"], ["0", "1", "0", "2"], ["0.5", "0.25", "1"], ["09,380", "17,204"], ["0012.5", "0007.0"]])
def test_a_zero_in_front_of_a_quantity(values):
    assert read_numbers(values).numeric and not read_numbers(values).names


def test_codes_with_an_e_are_no_powers_of_ten():
    assert read_numbers(["12E4", "10E1", "33E2"]).share == 0 and "- seat (category, 3 values): 12E4" in digest_table({"seat": ["12E4", "10E1", "33E2"]})
    assert read_numbers(["1e5", "1.2e+05", "12E+4", "12e-3", "1.5E3", "1E3"]).values == [100000, 120000, 120000, 0.012, 1500, 1000]
    assert read_numbers(["1,5E3", "242988330004358e18"]).values == [1500, 242988330004358e18]


def test_article_numbers_are_names_by_their_check_digit():
    def article(digits):
        return digits + str(-sum(int(digit) * (1 if at % 2 else 3) for at, digit in enumerate(reversed(digits))) % 10)

    rng = random.Random(4)
    numbers = [article(f"{rng.randrange(4 * 10**11, 5 * 10**11)}") for _ in range(30)]
    assert article("400638133393") == "4006381333931"
    for values in (numbers, [int(number) for number in numbers], [float(number) for number in numbers]):
        assert read_numbers(values * 3).names and "identifier" not in digest_table({"sales": [int(number) + 1 for number in numbers]})
    assert digest_table({"ean": numbers * 3}).split("\n")[2].startswith("- ean (category, 30 values): ")


def test_whole_numbers_in_no_order_that_never_repeat():
    rng = random.Random(5)
    orders, customers = list(range(100001, 101001)), rng.sample(range(100000, 999999), 200)
    rng.shuffle(orders)
    assert line(digest_table({"order": orders}), "order") == "- order (identifier, 1000 unique): 100001 to 101000"
    assert line(digest_table({"customer": customers}), "customer").endswith("; all different")
    assert "all different" not in digest_table({"customer": [*customers, customers[0]]}) and "identifier" in digest_table({"meter": sorted(customers)})
    assert line(digest_table({"rest": list(range(500, 0, -1))}), "rest").endswith(", std 144.5; all different")
    assert "different" not in digest_table({"people": [round(10 ** rng.uniform(2, 6)) for _ in range(30)]})


def test_few_measured_numbers_that_never_repeat_are_no_names():
    rng, told = random.Random(7), 0
    for _ in range(2000):
        weights = [round(rng.gauss(240, 27)) for _ in range(25)]
        told += "identifier" in digest_table({"weight": weights})
    assert told == 0


# letters -------------------------------------------------------------------------------------

@pytest.mark.parametrize("values,told", [
    (["F"] * 5, "- a (category, 1 value): F 100%"), (["NO"] * 5, "- a (category, 1 value): NO 100%"), (["T", "N", "T", "N"], "- a (category, 2 values): T 50%, N 50%"),
    (["yes", "n"], "- a (category, 2 values): yes 50%, n 50%"), (["Y", "N", "Y", "N"], "- a (yes/no): 50% yes"), (["T", "F"], "- a (yes/no): 50% yes"),
    (["tak", "nie", "nie", "NIE"], "- a (yes/no): 25% yes"), (["TRUE"] * 3, "- a (yes/no): 100% yes"), ([True, False, False, None], "- a (yes/no, 25.0% missing): 33% yes"),
    ([False, False], "- a (yes/no): 0% yes")])
def test_letters_are_yes_and_no_only_as_a_pair(values, told):
    assert line(digest_table({"a": values}), "a") == told


# days, rounding, bytes -----------------------------------------------------------------------

def test_days_that_are_written_as_numbers():
    days = [f"{datetime(2024, 11, 15) + timedelta(days=day):%Y%m%d}" for day in range(120)]
    for values in (days, [int(day) for day in days], [float(day) for day in days]):
        table = {"day": [*values, None], "sum": [str(7 * n % 13) for n in range(121)]}
        told = digest_table(table)
        assert line(told, "day") == "- day (date/time, written as 20241115, 1 missing (0.83%)): 2024-11-15 to 2025-03-14, every day" and "Relationships" not in told
        assert digest_table_series(table, "sum").startswith("No numeric") or "Not numeric: day." in digest_table_series({"time": HOURS[:121], **table}, "time")
    for values in (["20250304", "20251304"], ["20250231"], ["20,011,115"], ["20 011 115"], [20011115.5], ["20250304 kg"]):
        assert written_days(values, read_numbers(values)) is None
    assert written_days(["20250304.0", "", 20250305.0], read_numbers(["20250304.0", "", 20250305.0])) == ["20250304", None, "20250305"]
    assert to_datetime("202503041530") == to_datetime("20250304T153000") == datetime(2025, 3, 4, 15, 30) and datetimes(days)[1] == 1
    times = [f"{datetime(2025, 3, 4, 15, 30) + timedelta(hours=7 * n):%Y%m%d%H%M%S}" for n in range(40)]
    assert line(digest_table({"at": times}), "at") == "- at (date/time, written as 20250304153000): 2025-03-04 15:30 to 2025-03-16 00:30, every 7 hours"


def test_what_differs_by_rounding_is_one_value():
    rng = random.Random(6)
    prices = [0.1 + 0.2 if rng.random() < 0.5 else 0.3 for _ in range(200)]
    told = digest_table({"channel": ["web" if price > 0.3 else "shop" for price in prices], "price": prices, "units": [rng.randrange(9) for _ in prices]})
    assert line(told, "price") == "- price (numeric): only 1 value: 0.3 (100%), mean 0.3, std 0" and "price by channel" not in told
    assert profile_table({"a": [1e15 + 1, 1e15 + 2, 0.5]})["columns"][0]["max"] == 1e15 + 2
    assert profile_table({"a": [n / 1009 for n in range(1, 1100)]})["columns"][0]["max"] == 1099 / 1009


def test_long_fields_leave_the_setting_of_the_process_as_it_is(monkeypatch):
    before = csv.field_size_limit()
    begun, seen = threading.Event(), []
    text = "a,b\n1," + "x" * 200_000 + "\n"
    original = loading._delimiter

    def slow(sample):  # the other thread comes to its end while this one is in the middle
        if threading.current_thread() is not threading.main_thread():
            begun.set()
        return original(sample)

    monkeypatch.setattr(loading, "_delimiter", slow)
    threads = [threading.Thread(target=lambda: seen.append(len(load_table(text)["b"][0]))) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert begun.is_set() and seen == [200_000] * 8 and csv.field_size_limit() == before


def test_bytes_and_open_files_are_read_as_texts(tmp_path):
    for data in (b"a,b\n1,2\n", "a,b\n1,2\n".encode("utf-16"), io.BytesIO(b"a,b\n1,2\n"), io.StringIO("a,b\n1,2\n")):
        assert load_table(data) == {"a": ["1"], "b": ["2"]}


def test_rows_that_cannot_be_read_are_refused_in_one_line():
    endless = {"a": 1}
    endless["b"] = endless
    with pytest.raises(ValueError, match="nested too deeply"):
        digest_table([endless])
    for rows in ([{"a": 1}, [1, 2]], [[1, 2], {"a": 1}], [{"a": 1}, None]):
        with pytest.raises(ValueError, match="neither all objects nor all lists"):
            digest_table(rows)


def test_a_remark_keeps_to_the_budget():
    profile = profile_table("2025-01-01,9.5\n2025-01-02,0.4\n")
    for budget in (30, 60, 200):
        assert most_tokens(render_table(profile, budget)) <= budget
