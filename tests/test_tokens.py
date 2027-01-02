"""The budget in tokens: the estimate against counts of a real tokenizer, other ways to count, digests that keep to the
budget whatever the names in the data are, and a signal when even the shortest digest cannot."""

import json
import random
import sys
import warnings
from datetime import datetime, timedelta
from functools import partial
from types import ModuleType

import pytest

from brillq_digest import (
    BudgetWarning,
    TokenCounter,
    count_tokens,
    digest_series,
    digest_table,
    digest_table_series,
    profile_series,
    token_counter,
)
from brillq_digest.cli import main
from brillq_digest.demo import orders_csv, traffic_series
from brillq_digest.series import render_series, render_several
from brillq_digest.table import profile_table, render_table
from brillq_digest.tokens import NAME_LENGTH, NAME_TOKENS, call, most_tokens, name_some, shorten

VALUES, TIMES = traffic_series()
TEXTS = {  # and how many tokens they are for GPT-4o (o200k_base)
    "a table as CSV": (orders_csv(), 125272),
    "its digest": (digest_table(orders_csv(), budget=600, name="orders.csv"), 464),
    "a series as rows": ("\n".join(f"{t},{v}" for t, v in zip(TIMES, VALUES)), 28080),
    "a digest of a series": (digest_series(VALUES, TIMES, name="requests_per_hour"), 363),
    "rows as JSON": ('[{"city":"Oslo","price":12.5,"tags":["new","red"]},{"city":"Bergen","price":1400,"tags":[]}]' * 20, 660),
    "signs outside ASCII": ("\u2192 \u2022 \u2013 \u2014 \u2026 \u2265 \u2264 \u20ac \u00a3 \u00a5", 10),
    "English": ("The quick brown fox jumps over the lazy dog, and nobody in the village was surprised.", 18),
    "Polish": ("Przych\u00f3d wed\u0142ug region\u00f3w w ostatnim kwartale, \u0142\u0105cznie z kosztami dostawy", 21),
    "Russian": ("\u0412\u044b\u0440\u0443\u0447\u043a\u0430 \u043f\u043e \u0440\u0435\u0433\u0438\u043e\u043d\u0430\u043c \u0437\u0430 "
                "\u043f\u043e\u0441\u043b\u0435\u0434\u043d\u0438\u0439 \u043a\u0432\u0430\u0440\u0442\u0430\u043b, \u0438\u0442\u043e\u0433\u043e", 13),
    "Greek": ("\u0388\u03c3\u03bf\u03b4\u03b1 \u03b1\u03bd\u03ac \u03c0\u03b5\u03c1\u03b9\u03bf\u03c7\u03ae \u03c4\u03bf "
              "\u03c4\u03b5\u03bb\u03b5\u03c5\u03c4\u03b1\u03af\u03bf \u03c4\u03c1\u03af\u03bc\u03b7\u03bd\u03bf", 11),
    "Hindi": ("\u092a\u093f\u091b\u0932\u0940 \u0924\u093f\u092e\u093e\u0939\u0940 \u092e\u0947\u0902 \u0915\u094d\u0937\u0947\u0924\u094d\u0930 "
              "\u0915\u0947 \u0905\u0928\u0941\u0938\u093e\u0930 \u092c\u093f\u0915\u094d\u0930\u0940", 11),
    "Chinese": ("\u5404\u5730\u533a\u6700\u8fd1\u4e00\u4e2a\u5b63\u5ea6\u7684\u9500\u552e\u989d\u5408\u8ba1", 10),
}
NAMES = {  # the same for names as programs write them, which tokenizers cut in unexpected places
    "quarterly_revenue_by_region_and_product_line": 9, "__init__ a__b__c__d __all__": 13, "1_2_1_2_1_2_1_2": 15, "Volume_Volume_Volume": 7,
    "GDP_PPP_USD_2024": 8, "rownames_rownames": 5, "Sepal.Length_Sepal.Length": 7, "agvhd_agvhd_agvhd": 9, "bill_length_mm": 3,
}


@pytest.mark.parametrize("name", TEXTS)
def test_the_estimate_is_near_the_real_count(name):
    text, real = TEXTS[name]
    close = 0.05 if name in ("a table as CSV", "its digest", "a series as rows", "a digest of a series") else 0.3
    assert abs(count_tokens(text) - real) <= close * real


def test_a_digest_takes_no_more_than_the_estimate_allows_for():
    for name in ("its digest", "a digest of a series"):
        text, real = TEXTS[name]
        assert real <= most_tokens(text) <= 1.2 * real


def test_the_estimate_of_names_is_near_the_real_count_too():
    assert all(0.6 * real <= count_tokens(name) <= 1.4 * real for name, real in NAMES.items())
    assert sum(map(count_tokens, NAMES)) == pytest.approx(sum(NAMES.values()), rel=0.15)


def test_some_models_read_every_digit_as_a_token():
    assert count_tokens("1234567.89 EUR") == 6 and count_tokens("1234567.89 EUR", "digits") == 11  # as Gemma 4, Ministral 3 and Qwen 3.5 do
    assert count_tokens("no digits at all") == count_tokens("no digits at all", "digits") == 4
    short, long = (digest_table(wide(), budget=800, tokens=how) for how in ("digits", "estimate"))
    assert count_tokens(short) < 0.95 * count_tokens(long) and 700 < count_tokens(short, "digits") <= 800 < count_tokens(long, "digits") + 60


def test_the_estimate_of_a_very_long_text_comes_from_its_first_part():
    assert count_tokens("12.5, " * 1_000_000) == pytest.approx(5_000_000, rel=0.01)


# Counting with a tokenizer -------------------------------------------------------------------

def per_character(text):
    """A tokenizer that is as far from the estimate as can be."""
    return len(text)


@pytest.mark.parametrize("budget", [300, 900, 2000, 6000])
def test_a_digest_fills_the_budget_that_a_tokenizer_counts(budget):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        text = digest_table(wide(), budget=budget, tokens=per_character)
        assert 0.85 * budget < len(text) <= budget
        assert 0.5 * budget < len(digest_table_series(wide(), "day", budget=budget, tokens=per_character)) <= budget
        assert len(digest_series(VALUES, TIMES, budget=budget, tokens=per_character)) <= budget


@pytest.mark.parametrize("tokens", ["digits", TokenCounter("two characters a token", lambda text: -(-len(text) // 2))], ids=["digits", "own"])
def test_no_budget_leaves_a_digest_almost_empty(tokens):
    """A count that is higher than the estimate lets the first layouts pass the budget. The search goes on until one fits
    that says more than the first line."""
    table, series = profile_table(orders_csv()), profile_series(VALUES, TIMES)
    for render in (partial(render_table, table, name="orders.csv"), partial(render_series, series)):
        whole = count_tokens(render(10**6, tokens=tokens), tokens)
        for budget in range(75, 700, 4):
            used = count_tokens(render(budget, tokens=tokens), tokens)
            assert min(budget, whole) / 2 < used <= budget


def test_a_digest_that_takes_the_last_token_is_done():
    asked = []
    exact = TokenCounter("all of it", lambda text: asked.append(text) or 500)
    table = {"time": TIMES, "a": VALUES, "b": VALUES}
    assert digest_table_series(table, "time", budget=500, tokens=exact) == asked[0] and len(set(asked)) == 1


def test_a_digest_that_tells_everything_is_not_laid_out_again():
    asked = []

    def words(text):
        asked.append(text)
        return len(text.split())

    everything = digest_table(orders_csv(300), budget=100_000)
    assert digest_table(orders_csv(300), budget=100_000, tokens=words) == everything and asked == [everything]
    asked.clear()
    assert len(digest_table(wide(), budget=150, tokens=words).split()) <= 150 and 1 < len(asked) <= 9
    with pytest.warns(BudgetWarning, match="^the shortest digest takes 6 tokens, more than the budget of 2$"):
        assert digest_table(wide(), budget=2, tokens=words) == "T...: 60 rows x 42 columns."


class Encoding:
    """Stands in for an encoding of tiktoken: a token is a character. It notes how long the texts were."""

    def __init__(self, name):
        self.name, self.seen = name, []

    def encode_ordinary(self, text):
        text.encode("utf-8")
        self.seen.append(len(text))
        return list(text)


@pytest.fixture
def tiktoken(monkeypatch):
    package, made = ModuleType("tiktoken"), {}
    package.list_encoding_names = lambda: ["cl100k_base", "o200k_base", "offline"]
    package.encoding_name_for_model = {"gpt-4o": "o200k_base", "gpt-4": "cl100k_base"}.__getitem__

    def get_encoding(name):
        if name == "offline":
            raise OSError("no route to host")
        return made.setdefault(name, Encoding(name))

    package.get_encoding, package.made = get_encoding, made
    monkeypatch.setitem(sys.modules, "tiktoken", package)
    return package


def test_an_encoding_or_a_model_names_the_way_to_count(tiktoken):
    counter = token_counter("gpt-4o")
    assert (counter.name, counter.count("abc"), counter.told(1200), counter.how) == ("o200k_base", 3, "1,200 tokens", "counted by o200k_base")
    assert token_counter(counter) is counter and isinstance(counter, TokenCounter) and count_tokens("abcd", "cl100k_base") == 4
    assert token_counter().told(1200) == "about 1,200 tokens" and token_counter("digits").how == "estimated"
    with pytest.raises(ValueError, match="no encoding and no model called another-model; its encodings are cl100k_base, o200k_base, offline"):
        token_counter("another-model")
    with pytest.raises(ValueError, match="could not download its table for offline, which it keeps in TIKTOKEN_CACHE_DIR: no route to host"):
        token_counter("offline")


def test_a_long_text_goes_to_the_tokenizer_in_parts_and_once(tiktoken):
    counter = token_counter("o200k_base")
    assert [counter.count(" " * 1_200_000) for _ in range(2)] == [1_200_000] * 2
    assert tiktoken.made["o200k_base"].seen == [500_000, 500_000, 200_000]
    assert counter.count("a\ud800") == 2


def test_the_command_line_counts_as_it_is_told(tiktoken, tmp_path, capsys):
    path, report = tmp_path / "orders.csv", tmp_path / "orders.html"
    path.write_text(orders_csv(200), encoding="utf-8")
    assert main(["table", str(path), "--budget", "900", "--tokens", "gpt-4o", "--report", str(report)]) == 0
    shown, page = capsys.readouterr().out.strip(), report.read_text(encoding="utf-8")
    assert 800 < len(shown.split("\nReport")[0]) <= 900 and "Tokens in the digest, counted by o200k_base" in page and "told in about" not in page
    assert main(["series", str(path), "--time", "date", "--value", "units", "--budget", "500", "--tokens", "digits", "--report", str(report)]) == 0
    page = report.read_text(encoding="utf-8")
    assert "Tokens in the digest, estimated" in page and "told in about" in page
    assert main(["table", str(path), "--budget", "3", "--tokens", "o200k_base"]) == 1
    assert "the shortest digest takes 27 tokens, more than the budget of 3" in capsys.readouterr().err


def test_a_missing_package_is_named(monkeypatch, tmp_path, capsys):
    for package in ("tiktoken", "tokenizers"):
        monkeypatch.setitem(sys.modules, package, None)
    with pytest.raises(ValueError, match=r"to count with o200k_base, install the package tiktoken: pip install tiktoken; estimate needs no package"):
        digest_table(wide(), tokens="o200k_base")
    with pytest.raises(ValueError, match="install the package tokenizers: pip install tokenizers"):
        token_counter("tokenizer.json")
    path = tmp_path / "orders.csv"
    path.write_text(orders_csv(20), encoding="utf-8")
    assert main(["table", str(path), "--tokens", "gpt-4o"]) == 2
    assert "pip install tiktoken" in capsys.readouterr().err


def test_a_tokenizer_file(monkeypatch, tmp_path):
    class Tokenizer:
        @classmethod
        def from_str(cls, text):
            if not json.loads(text):
                raise Exception("expected a model")
            return cls()

        def encode(self, text, add_special_tokens):
            assert not add_special_tokens
            return type("Encoded", (), {"ids": text.split()})

    package = ModuleType("tokenizers")
    package.Tokenizer = Tokenizer
    monkeypatch.setitem(sys.modules, "tokenizers", package)
    path = tmp_path / "tokenizer.json"
    path.write_text('{"model": {}}', encoding="utf-8")
    assert token_counter(str(path)).name == "tokenizer.json" and count_tokens("one two three", str(path)) == 3
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match=r"is no tokenizer\.json: expected a model"):
        token_counter(str(path))


def test_the_real_packages_have_what_is_used(tmp_path):
    """Everything but the tables, which tiktoken downloads."""
    tiktoken, tokenizers = pytest.importorskip("tiktoken"), pytest.importorskip("tokenizers")
    assert "o200k_base" in tiktoken.list_encoding_names() and tiktoken.encoding_name_for_model("gpt-4o-mini") == "o200k_base"
    words = tokenizers.Tokenizer(tokenizers.models.WordLevel({"[UNK]": 0, "one": 1}, unk_token="[UNK]"))
    words.pre_tokenizer = tokenizers.pre_tokenizers.WhitespaceSplit()
    words.save(str(tmp_path / "tokenizer.json"))
    assert count_tokens("one two\ud800 one", str(tmp_path / "tokenizer.json")) == 3


# Budgets -------------------------------------------------------------------------------------


def wide(columns=40, rows=60):
    rng = random.Random(4)
    table = {f"measurement_{c}_mm": [round(rng.gauss(50, 9), 3) for _ in range(rows)] for c in range(columns)}
    return {"day": [datetime(2026, 1, 1) + timedelta(days=i) for i in range(rows)], "site": ["Oslo", "Bergen"] * (rows // 2), **table}


@pytest.mark.parametrize("budget", [100, 200, 400, 800, 3000, 9000])
def test_a_table_keeps_its_budget(budget):
    text = digest_table(wide(), budget=budget)
    assert 0.6 * budget < most_tokens(text) <= budget
    assert ("more columns: " in text) == (budget <= 3000)


def test_a_heading_is_not_left_without_its_first_line():
    table = {"a": [float(i) for i in range(30)], "b": [2.0 * i for i in range(30)]}
    for budget in range(40, 260, 3):
        assert not digest_table(table, budget=budget).endswith("Relationships:")


def busy():
    """The traffic of the demo, with nine spikes in it."""
    values = list(VALUES)
    for number in range(9):
        values[100 + 240 * number] = 1000 + number
    return values, TIMES


def test_a_smaller_budget_shortens_lists_before_it_drops_a_finding():
    seen = []
    for budget in (1000, 460, 420, 350, 300, 220):
        text = digest_series(*busy(), name="load", budget=budget)
        assert most_tokens(text) <= budget
        assert "Seasonality: " in text and "Level shifts (mean of whole weeks): " in text and "Anomalies: " in text
        points = [int(line.split("(")[1].split(" ")[0]) for line in text.split("\n") if line.startswith("Shape")]
        [usual] = [line.count(":00 ") for line in text.split("\n") if line.startswith("Usual day")]
        seen.append((usual, sum(points), text.count("(z "), "Recent: " in text, "median" in text))
    assert seen == [(6, 5, 6, True, True), (6, 3, 6, True, True), (6, 0, 6, True, True), (4, 0, 3, True, True), (2, 0, 3, False, True), (2, 0, 1, False, False)]
    with pytest.warns(BudgetWarning, match="more than the budget of 1$"):
        assert digest_series(*busy(), budget=1) == "Series: 2,160 points."


def test_several_series_share_one_budget(tmp_path, capsys):
    for budget in (150, 800, 2000):
        text = digest_table_series(wide(), "day", budget=budget)
        told = text.count("Series measurement_")
        assert most_tokens(text) <= budget and told == max(1, budget // 200) and f"{40 - told} more columns: " in text
    assert "more columns" not in render_several([profile_series([1, 2, 3])])
    path = tmp_path / "wide.csv"
    path.write_text("\n".join(",".join(f"c{i}" if r == 0 else str(r * i % 7) for i in range(12)) for r in range(30)), encoding="utf-8")
    assert main(["series", str(path)]) == 0
    assert most_tokens(capsys.readouterr().out) <= 800


def test_names_that_do_not_fit_become_dots():
    assert name_some(["alpha", "beta", "gamma"], 100) == "alpha, beta, gamma"
    assert name_some(["alpha", "beta", "gamma"], 5) == "alpha, beta, ..."
    assert name_some(["alpha", "beta", "gamma"], 4) == "alpha, ..."
    assert name_some(["alpha", "beta"], 2) == name_some([], 9) == ""
    for room in range(3, 40):
        assert most_tokens(name_some([f"column_{n}" for n in range(30)], room)) <= room


LONG = {  # names as programs write them, hundreds of characters long
    "words": "quarterly_revenue_by_region_and_product_line_" * 12,
    "a path": "/srv/exports/2026/12/31/warehouse/finance/quarterly/" * 9 + "orders.csv",
    "a hash": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08" * 8,
    "signs": "\u2192\u2605\U0001f600" * 150,
    "line breaks": "revenue\nby\r\nregion\tand line " * 20,
    "another alphabet": "\u0432\u044b\u0440\u0443\u0447\u043a\u0430 \u043f\u043e \u0440\u0435\u0433\u0438\u043e\u043d\u0430\u043c " * 30,
}
BUDGETS = [40, 60, 100, 200, 400, 800]


def kept(text, budget):
    """The text, when it is within its budget and no name broke a line of it."""
    assert most_tokens(text) <= budget
    assert all(line.startswith(("- ", "Columns:", "Relationships:", "Example (")) for line in text.split("\n")[1:])
    return text


@pytest.mark.parametrize("budget", BUDGETS)
@pytest.mark.parametrize("kind", LONG)
def test_the_name_of_a_table_is_part_of_its_budget(kind, budget):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        text = kept(digest_table(wide(), budget=budget, name=LONG[kind]), budget)
        assert ": 60 rows x 42 columns." in text.split("\n")[0] and "..." in text.split(": 60 rows")[0]
        assert most_tokens(digest_series(VALUES, TIMES, name=LONG[kind], budget=budget)) <= budget
        assert ": empty." in kept(digest_table([], budget=budget, name=LONG[kind]), budget)
        assert most_tokens(digest_series([None], name=LONG[kind], budget=budget)) <= budget


@pytest.mark.parametrize("budget", BUDGETS)
@pytest.mark.parametrize("kind", LONG)
def test_the_names_of_columns_are_part_of_the_budget(kind, budget):
    table = {f"{LONG[kind]} {c}": values for c, values in enumerate(wide().values())}
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert "42 columns" in kept(digest_table(table, budget=budget), budget)
        assert "39 more columns" in digest_table_series(table, f"{LONG[kind]} 0", budget=min(budget, 399))
        assert most_tokens(digest_table_series(table, f"{LONG[kind]} 0", budget=budget)) <= budget
        few = {f"{LONG[kind]} day": wide()["day"], f"{LONG[kind]} site": wide()["site"],
               f"{LONG[kind]} height": [30 * (i % 2) + i % 7 + 0.5 for i in range(60)]}
        text = kept(digest_table(few, budget=budget), budget)
    if budget == 800:
        assert "Example (first row): " in text and text.count("\n- ") == 4 and " explains " in text


def test_a_long_name_keeps_its_two_ends():
    assert shorten("orders.csv") == "orders.csv" and shorten(" two\nlines ") == "two lines"
    short = shorten("customer_lifetime_value_in_euros_before_tax_of_the_region_north")
    assert short.startswith("customer_lifetime_value_in_euros") and "..." in short and short.endswith("region_north")
    for name in LONG.values():
        assert len(shorten(name)) <= NAME_LENGTH and most_tokens(shorten(name)) <= NAME_TOKENS
        assert most_tokens(shorten(name, 5)) <= 5
    assert shorten("abcdef", 0) == "a..."


def test_names_that_look_the_same_when_they_are_short_get_their_number():
    middle = [f"{'sensor reading ' * 5}{n}{' of the northern station' * 3}" for n in range(3)]
    told = call(["plain", *middle])
    assert told["plain"] == "plain" and [told[name].rpartition(" ")[2] for name in middle] == ["#2", "#3", "#4"]
    text = digest_table({name: [i * (n + 1.5) for i in range(20)] for n, name in enumerate(middle)})
    assert all(f"{told_} #{n} (numeric)" in text for n, told_ in enumerate([shorten(m) for m in middle], 1))
    assert " #1 and sensor reading" in text and "(highest sensor reading" in text


def test_a_budget_that_cannot_be_kept_is_signalled(tmp_path, capsys):
    def warned(ask, budget):
        with pytest.warns(BudgetWarning) as told:
            text = ask()
        assert len(told) == 1 and told[0].filename == __file__  # the line of the caller
        assert str(told[0].message) == (
            f"the shortest digest may take {most_tokens(text)} tokens, more than the budget of {budget}")
        return text

    assert warned(lambda: digest_table(wide(), budget=5, name=LONG["words"]), 5) == "q...: 60 rows x 42 columns."
    assert warned(lambda: digest_table(wide(), budget=0), 0) == "T...: 60 rows x 42 columns."
    assert warned(lambda: digest_table([], budget=2), 2) == "T...: empty."
    assert warned(lambda: digest_series([None], budget=3), 3) == "Series: no numeric values."
    assert warned(lambda: render_several([], 1), 1) == "No numeric columns to describe."
    assert "39 more columns" in warned(lambda: digest_table_series(wide(), "day", budget=9), 9)

    path = tmp_path / "orders.csv"
    path.write_text(orders_csv(200), encoding="utf-8")
    assert main(["table", str(path), "--budget", "60"]) == 0
    assert capsys.readouterr().err == ""
    for command in ("table", "series"):
        assert main([command, str(path), "--budget", "4"]) == 1
        said = capsys.readouterr()
        assert said.out.count(":") and "the shortest digest may take" in said.err and "the budget of 4" in said.err
        assert main([command, str(path), "--budget", "4", "--json"]) == 0
        assert "budget" not in capsys.readouterr().err
