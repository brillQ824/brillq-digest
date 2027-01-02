"""Read every figure in the text of a digest and compute it again from the data with pandas, NumPy, SciPy and
statsmodels. Nothing here uses the library: only its printed text and the data it was given.

A line is read from left to right and must be used up, so that no part of it can be skipped unnoticed.
A number agrees when it is the computed one with the significant digits that the library prints: four, or where
values lie close together as many as show a tenth of their spread. A count agrees only when it is equal; a
percentage when it is within half a unit of its last digit. The examples of the values in a column of long texts
are no figures and are skipped.
"""

from __future__ import annotations

import itertools
import math
import re
import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import signal, stats
from statsmodels.tsa.stattools import acf

NUMBER = r"-?(?:\d+(?:\.\d+)?(?:e[+-]?\d+)?[kMBT]?|inf)"
SCALE = {"k": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}
SHARE = r"<1%|>99%|\d+%"
MOMENT = r"\d{4}-\d\d-\d\d(?: \d\d:\d\d(?::\d\d(?:\.\d+)?)?)?"
AT = rf"(?:#\d+|{MOMENT})"
SECONDS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800, "month": 2629746, "year": 31556952}


@dataclass
class Figure:
    kind: str
    printed: str
    expected: str
    agrees: bool
    where: str


class Reader:
    """Collects the figures of one digest while its lines are read from left to right."""

    def __init__(self, where: str) -> None:
        self.where, self.found = where, list[Figure]()
        self.line, self.at = "", 0

    def start(self, line: str) -> None:
        self.line, self.at = line, 0

    def take(self, pattern: str) -> re.Match[str] | None:
        match = re.compile(pattern).match(self.line, self.at)
        if match:
            self.at = match.end()
        return match

    def need(self, pattern: str) -> re.Match[str]:
        match = self.take(pattern)
        if match is None:
            raise ValueError(f"{self.where}: cannot read {self.line[self.at:self.at + 80]!r} as {pattern!r}")
        return match

    def end(self) -> None:
        if self.at != len(self.line):
            raise ValueError(f"{self.where}: left over {self.line[self.at:self.at + 80]!r}")

    def note(self, kind: str, printed: str, expected: object, agrees: bool) -> None:
        self.found.append(Figure(kind, printed, str(expected), bool(agrees), self.where))

    def number(self, kind: str, printed: str, expected: float, size: float = 0.0, digits: int = 4) -> None:
        """``size``: the largest value that went into it; differences of 1e-12 of that are rounding noise."""
        self.note(kind, printed, f"{expected:.{digits + 3}g}", same(printed, expected, size, digits))

    def count(self, kind: str, printed: str, expected: int) -> None:
        self.note(kind, printed, expected, int(printed.replace(",", "")) == expected)

    def share(self, kind: str, printed: str, expected: float) -> None:
        if printed == "<1%":
            agrees = 0 < expected < 0.01
        elif printed == ">99%":
            agrees = 0.99 < expected < 1
        else:
            agrees = abs(float(printed[:-1]) - 100 * expected) <= 0.5 + 1e-9
            agrees = agrees and (printed != "0%" or expected == 0) and (printed != "100%" or expected == 1)
        self.note(kind, printed, f"{expected:.3%}", agrees)


def read(text: str) -> float:
    if text.endswith("inf"):
        return -math.inf if text[0] == "-" else math.inf
    return float(text[:-1]) * SCALE[text[-1]] if text[-1] in SCALE else float(text)


def same(printed: str, expected: float, size: float = 0.0, digits: int = 4) -> bool:
    noise = 1e-12 * size
    if not math.isfinite(expected):
        return read(printed) == expected
    if expected == 0:
        return abs(read(printed)) <= noise
    unit = 10.0 ** (math.floor(math.log10(abs(expected))) + 1 - digits)
    return abs(read(printed) - expected) <= 0.5 * unit * (1 + 1e-6) + noise


def spread_of(x: np.ndarray[Any, Any]) -> float:
    """The standard deviation, or that of a normal distribution with the same quartiles when it is smaller."""
    q1, q3 = np.percentile(x, (25, 75))
    wide = float(x.std(ddof=1)) if len(x) > 1 else 0.0
    return min(wide, (q3 - q1) / 1.349) if q3 > q1 else wide


def digits_of(x: np.ndarray[Any, Any]) -> int:
    """As many as it takes until the last digit of the median is worth a tenth of the spread or less."""
    middle, tenth, digits = abs(float(np.median(x))), spread_of(x) / 10, 4
    if middle and math.isfinite(tenth) and tenth > 1e-10 * middle:  # smaller differences are rounding
        while 10.0 ** (math.floor(math.log10(middle)) + 1 - digits) > tenth * (1 + 1e-8):
            digits += 1
    return digits


def short(value: Any) -> str:
    """Texts in cells appear on one line and are cut after 60 characters."""
    text = " ".join(str(value).split())
    return text if len(text) <= 60 else text[:57] + "..."


def called(r: Reader, name: str) -> str:
    """Read what the text calls a column: its name, or the two ends of a long one with dots between them. Names
    that look the same when they are short have their number behind them."""
    whole = " ".join(name.split())
    if r.take(re.escape(whole) + r"(?= \()"):
        return whole
    match = r.need(r"(.+?)\.\.\.(.*?)(?: #\d+)?(?= \((?:empty|integer|numeric|category|date/time|yes/no|identifier|text)\b)")
    if not (whole.startswith(match[1]) and whole.endswith(match[2]) and len(whole) > len(match[1] + match[2])):
        raise ValueError(f"{r.where}: {match[0]!r} is not short for {whole!r}")
    return match[0]


# --- tables ----------------------------------------------------------------------------------------------

class Sheet:
    """A CSV file as pandas reads it: once as text, and once with the types and missing values pandas finds."""

    def __init__(self, path: Path) -> None:
        separator = "\t" if path.suffix == ".tsv" else ","
        options: dict[str, Any] = {"sep": separator, "skipinitialspace": True, "encoding": "utf-8", "low_memory": False}
        try:
            self.raw = pd.read_csv(path, dtype=str, keep_default_na=False, **options)
        except pd.errors.ParserError:  # pandas has to be told about lines of comment above the header
            with open(path, encoding="utf-8") as file:
                options["skiprows"] = sum(1 for _ in itertools.takewhile(lambda line: line.startswith("#"), file))
            self.raw = pd.read_csv(path, dtype=str, keep_default_na=False, **options)
        self.typed = pd.read_csv(path, **options)
        header = pd.read_csv(path, dtype=str, keep_default_na=False, header=None, nrows=1, **options).iloc[0]
        given = [str(h).strip() or f"column_{i + 1}" for i, h in enumerate(header)]
        self.names = [f"{name}_{given[:i].count(name) + 1}" if name in given[:i] else name for i, name in enumerate(given)]
        self.called: dict[int, str] = {}  # what the text calls each column, read from its lines about the columns
        self.units: dict[int, str] = {}  # and the unit that it names
        self.rows = len(self.raw)

    def missing(self, i: int) -> np.ndarray[Any, Any]:
        return np.asarray(self.typed.iloc[:, i].isna().to_numpy(bool))

    def texts(self, i: int) -> pd.Series[str]:
        return self.raw.iloc[:, i][~self.missing(i)]

    def aligned(self, i: int) -> np.ndarray[Any, Any]:
        """The column as numbers, NaN where there is none."""
        column = self.typed.iloc[:, i]
        if pd.api.types.is_bool_dtype(column) or not pd.api.types.is_numeric_dtype(column):
            text = column.astype("string").str.strip().str.replace(r"[\u2212\u2013]", "-", regex=True)
            if unit := self.units.get(i):
                text = text.str.replace(re.escape(unit.removesuffix("s")) + "s?", "", regex=True, n=1).str.strip()
            column = pd.to_numeric(text.str.replace(r"^([+-])\s+", r"\1", regex=True).str.replace(",", ""), errors="coerce")
        return np.asarray(column.astype("Float64").to_numpy(float, na_value=np.nan))


def table_figures(path: Path, text: str, where: str) -> list[Figure]:
    """Every figure in the digest of a file that was made with a budget large enough for all columns."""
    sheet, reader = Sheet(path), Reader(where)
    lines = text.split("\n")
    reader.start(lines[0])
    head = reader.need(r".*?: ([\d,]+) rows? x (\d+) columns?(?: \(([\d,]+) duplicate rows?\))?\.")
    reader.end()
    reader.count("rows", head[1], sheet.rows)
    reader.count("columns", head[2], len(sheet.names))
    if int(head[2]) != len(sheet.names):  # read as another table: nothing else can be compared
        return reader.found
    reader.count("duplicate rows", head[3] or "0", int(sheet.raw.duplicated().sum()))
    place = 1
    if lines[place].startswith("Above the header: "):
        with open(path, encoding="utf-8") as file:
            above = re.findall(r"\w+", " ".join(itertools.takewhile(lambda line: line.startswith("#"), file)))
        told = re.findall(r"\w+", lines[place].partition(": ")[2])
        reader.note("comment above the header", lines[place], " ".join(above)[:200], told == above[:len(told)] and bool(told))
        place += 1
    while not lines[place].startswith("Columns:"):  # every one of these files has a point before its decimals
        reader.note("decimal mark", lines[place], "a point", False)
        place += 1
    place += 1
    for i in range(len(sheet.names)):
        reader.start(lines[place])
        _column(sheet, i, reader)
        reader.end()
        place += 1
    if place < len(lines) and lines[place] == "Relationships:":
        place += 1
        while place < len(lines) and lines[place].startswith("- "):
            reader.start(lines[place])
            _relationship(sheet, reader)
            reader.end()
            place += 1
    for line in lines[place:]:
        _example(sheet, line, reader)
    return reader.found


def _column(sheet: Sheet, i: int, r: Reader) -> None:
    r.need("- ")
    sheet.called[i] = called(r, sheet.names[i])
    r.need(" ")
    if r.take(r"\(empty\)"):
        r.note("type", "empty", f"{len(sheet.texts(i))} values", len(sheet.texts(i)) == 0)
        return
    kind = r.need(r"\((integer|numeric|category|date/time|yes/no|identifier|text)")[1]
    texts = sheet.texts(i)
    if kind in ("integer", "numeric") and (unit := r.take(r", ([^\d,()][^,()]*?)(?=, [\d.]+%? missing|\))")):
        sheet.units[i] = unit[1]
        r.note("unit", unit[1], f"in {texts.str.contains(unit[1].removesuffix('s'), regex=False).mean():.1%} of the values",
               texts.str.contains(unit[1].removesuffix("s"), regex=False).mean() >= 0.95)
    if counted := r.take(r", (\d+) (?:values?|unique|distinct)"):
        r.count("distinct values", counted[1], texts.nunique())
    absent = int(sheet.missing(i).sum())
    if exact := r.take(r", (\d+) missing \((\d+\.\d\d)%\)"):
        r.count("missing values", exact[1], absent)
        r.note("missing share", exact[2] + "%", f"{absent / sheet.rows:.3%}",
               abs(float(exact[2]) - 100 * absent / sheet.rows) <= 0.005 + 1e-9)
    elif rough := r.take(r", (\d+\.\d)% missing"):
        r.note("missing share", rough[1] + "%", f"{absent / sheet.rows:.3%}",
               abs(float(rough[1]) - 100 * absent / sheet.rows) <= 0.05 + 1e-9)
    else:
        r.note("missing values", "none", absent, absent == 0)
    if kind == "text":
        length = r.need(rf", median length ({NUMBER})\): e\.g\. ")[1]
        r.number("median length", length, float(np.median(texts.str.len())))
        share = re.search(rf"; ({SHARE}) are numbers$", r.need(r".*")[0])
        numbers = float((~np.isnan(sheet.aligned(i)[~sheet.missing(i)])).mean())
        if share:
            r.share("share of numbers in a text column", share[1], numbers)
        else:
            r.note("share of numbers in a text column", "none", f"{numbers:.1%}", numbers < 0.8 or texts.str.fullmatch(r"0\d+").any())
    elif kind == "identifier":
        r.need(r"\)")
        if ends := r.take(r": (-?\d+ to -?\d+)"):
            numbers = sheet.aligned(i)
            expected = f"{np.nanmin(numbers):.0f} to {np.nanmax(numbers):.0f}"
            r.note("ends of an identifier", ends[1], expected, ends[1] == expected)
    elif kind == "yes/no":
        yes = r.need(rf"\): ({SHARE}) yes")[1]
        r.share("share of yes", yes, float(texts.str.strip().str.lower().isin(["true", "yes", "y", "t"]).mean()))
    elif kind == "category":
        _category(texts, r)
    elif kind == "date/time":
        _dates(texts, r)
    else:
        _numeric(sheet, i, kind, r)


def _category(texts: pd.Series[str], r: Reader) -> None:
    r.need(r"\): ")
    shares: dict[str, set[float]] = {}
    for value, share in texts.value_counts(normalize=True).items():
        shares.setdefault(short(value), set()).add(float(share))
    listed = 0
    while listed < 5:
        name = max((v for v in shares if r.line.startswith(v + " ", r.at)), key=len, default=None)
        if name is None:
            break
        r.at += len(name) + 1
        printed = r.need(SHARE)[0]
        r.share("share of a category", printed, min(shares[name], key=lambda s: abs(s - float(printed.strip("<>%")) / 100)))
        listed += 1
        if not r.take(r", (?!\+\d+ more$)"):
            break
    more = r.take(r", \+(\d+) more")
    r.count("further categories", more[1] if more else "0", max(0, texts.nunique() - listed))


def _numeric(sheet: Sheet, i: int, kind: str, r: Reader) -> None:
    numbers = sheet.aligned(i)
    present = numbers[~np.isnan(numbers)]
    x = present[np.isfinite(present)]
    if everything := r.take(r"\): all (\d+) values infinite"):
        r.count("infinite values", everything[1], len(present))
        return
    size, digits = float(np.abs(x).max()), digits_of(x)
    r.need(r"\): ")
    r.note("type", kind, "integer" if (x == np.round(x)).all() else "numeric", (kind == "integer") == bool((x == np.round(x)).all()))
    q1, q3 = np.percentile(x, 25), np.percentile(x, 75)
    if few := r.take(r"only (\d+) values?: "):
        values, counts = np.unique(x, return_counts=True)
        r.count("distinct values", few[1], len(values))
        for value, count in zip(values, counts):
            shown = r.need(rf"({NUMBER}) \(({SHARE})\), ")
            r.number("value", shown[1], float(value), 0.0, digits)
            r.share("share of a value", shown[2], count / len(x))
    else:
        for name, expected in (("min", x.min()), ("p25", q1), ("median", np.median(x)), ("p75", q3), ("max", x.max())):
            r.number(name, r.need(rf"{name} ({NUMBER}), ")[1], float(expected), size, digits)
    r.number("mean", r.need(rf"mean ({NUMBER}), ")[1], float(x.mean()), size, digits)
    r.number("standard deviation", r.need(rf"std ({NUMBER})")[1], float(x.std(ddof=1)) if len(x) > 1 else 0.0, size)
    r.take("; ")
    fences = {"above": q3 + 3 * (q3 - q1), "below": q1 - 3 * (q3 - q1)}
    beyond = {"above": int((x > fences["above"]).sum()), "below": int((x < fences["below"]).sum())}
    for side in ("above", "below"):
        if far := r.take(rf"(\d+) far {side} ({NUMBER})"):
            r.count("outliers", far[1], beyond[side])
            r.number("outlier fence", far[2], float(fences[side]), size, digits)
            farthest = np.sort(x)[::-1][:3] if side == "above" else np.sort(x)[:3]
            if listed := r.take(rf" \(({NUMBER}(?:, {NUMBER})*)(, \.\.\.)?\)"):
                shown = listed[1].split(", ")
                r.note("number of extreme values", listed[0], beyond[side], len(shown) == min(3, beyond[side]) and bool(listed[2]) == (beyond[side] > 3))
                for value, expected in zip(shown, farthest):
                    r.number("extreme value", value, float(expected), size, digits)
            else:
                r.note("number of extreme values", "none", beyond[side], beyond[side] == 1)
            r.take(", ")
        elif q3 > q1:
            r.note("outliers", "none", beyond[side], beyond[side] == 0)
    negative = r.take(r"(\d+) negative(?:, )?")
    r.count("negative values", negative[1] if negative else "0", int((x < 0).sum()))
    if zeros := r.take(rf"({SHARE}) zeros(?:, )?"):
        r.share("share of zeros", zeros[1], float((x == 0).mean()))
    if skewed := r.take(r"(right|left)-skewed(?:, )?"):
        skewness = float(stats.skew(x))
        r.note("direction of skew", skewed[1], f"skewness {skewness:.2f}", skewness > 0 if skewed[1] == "right" else skewness < 0)
    infinite = r.take(r"(\d+) infinite(?:, )?")
    r.count("infinite values", infinite[1] if infinite else "0", len(present) - len(x))
    texts = sheet.texts(i)
    _odd(r, "number", texts[np.isnan(numbers[~sheet.missing(i)])])
    if r.take("(?:, )?all different"):
        r.note("all different", "all different", f"{texts.nunique()} of {len(texts)}", texts.nunique() == len(texts) > 20)


def _odd(r: Reader, what: str, others: pd.Series[str]) -> None:
    """The values of a column that are not what the others are, and the most common of them."""
    odd = r.take(rf'(\d+) not (?:a {what}|{what}s), e\.g\. "(.*?)"(?=, |$)')
    r.count(f"values that are not {what}s", odd[1] if odd else "0", len(others))
    if odd:
        counts = others.str.split().str.join(" ").value_counts()
        r.note(f"a value that is not a {what}", odd[2], counts.index[0], counts.get(odd[2], 0) == counts.iloc[0])


def _dates(texts: pd.Series[str], r: Reader) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        moments = pd.to_datetime(texts.str.strip(), errors="coerce", format="mixed").dropna().sort_values()
    span = r.need(rf"\): ({MOMENT}) to ({MOMENT})(?: UTC(?:[+-]\d\d:\d\d)?)?")
    r.note("first date", span[1], moments.iloc[0], pd.Timestamp(span[1]) == moments.iloc[0].tz_localize(None))
    r.note("last date", span[2], moments.iloc[-1], pd.Timestamp(span[2]) == moments.iloc[-1].tz_localize(None))
    if repeated := r.take(r", (\d+) distinct values, about (\d+) rows each"):
        r.count("distinct dates", repeated[1], texts.nunique())
        r.note("rows per date", repeated[2], f"{len(texts) / texts.nunique():.2f}",
               abs(int(repeated[2]) - len(texts) / texts.nunique()) <= 0.5)
    elif step := r.take(r", every (?:(\d+(?:\.\d+)?) )?(second|minute|hour|day|week|month|year)s?( \(irregular\))?(?:, (\d+) gaps?)?"):
        _step(moments.to_numpy("datetime64[us]"), step, r)
    r.take("; ")
    _odd(r, "date", texts.drop(moments.index))


def _step(moments: np.ndarray[Any, Any], step: re.Match[str], r: Reader) -> None:
    """The usual distance between neighbouring times, and the places where it is larger."""
    apart = np.diff(moments).astype("timedelta64[us]").astype(float) / 1e6
    apart = apart[apart > 0]
    size, unit, irregular, gaps = step.groups()
    printed = float(size or 1) * SECONDS[unit]
    slack = 0.06 if unit in ("month", "year") else 0.01
    if irregular:  # of an even number of steps, any value from one of the two in the middle to the other is a median
        middle = np.sort(apart)[[(len(apart) - 1) // 2, len(apart) // 2]]
        r.note("time step", f"{size or 1} {unit}", f"a median of {middle[0]:.6g} to {middle[1]:.6g} seconds",
               middle[0] * (1 - slack) <= printed <= middle[1] * (1 + slack))
        return
    steps, counts = np.unique(apart, return_counts=True)
    usual = float(steps[counts.argmax()])
    r.note("time step", f"{size or 1} {unit}", f"{usual:.6g} seconds", abs(printed - usual) <= slack * usual)
    r.count("gaps", gaps or "0", int((apart > 1.5 * usual).sum()))


def _relationship(sheet: Sheet, r: Reader) -> None:
    names = {name: i for i, name in sheet.called.items()}
    r.need("- ")
    if r.take("(?:other )?correlations: "):
        _correlations(sheet, r)
        return
    for first in sorted((n for n in names if r.line.startswith(n, r.at)), key=len, reverse=True):
        start = r.at
        r.at += len(first)
        for second in sorted(names, key=len, reverse=True):
            if r.take(re.escape(f" and {second}: r = ")):
                _correlation(sheet, names[first], names[second], r)
                return
            if r.take(re.escape(f" by {second}: ")):
                _groups(sheet, names[first], names[second], second, r)
                return
        r.at = start
    raise ValueError(f"{r.where}: cannot read {r.line!r}")


def _correlations(sheet: Sheet, r: Reader) -> None:
    """One column after the other, each with its partners: "a with b 0.41, c -0.12; d with e 0.03"."""
    names = sorted(((name, i) for i, name in sheet.called.items()), key=lambda item: -len(item[0]))

    def column(behind: str) -> int:
        """The column with the longest name that stands here and has this behind it."""
        for name, i in names:
            if r.take(re.escape(name) + behind):
                return i
        raise ValueError(f"{r.where}: no column at {r.line[r.at:r.at + 80]!r}")

    while not r.take("all others weaker"):
        first = column(" with ")
        while True:
            _correlation(sheet, first, column(r" (?=-?\d\.\d\d(?:[,;]|$))"), r, r"(-?\d\.\d\d)")
            if not r.take(", "):
                break
        if not r.take("; "):
            return


def _correlation(sheet: Sheet, a: int, b: int, r: Reader,
                 pattern: str = r"(-?\d\.\d\d) \((?:strong|moderate) (?:positive|negative)\)") -> None:
    shown = r.need(pattern)
    x, y = sheet.aligned(a), sheet.aligned(b)
    both = np.isfinite(x) & np.isfinite(y)
    expected = float(stats.pearsonr(x[both], y[both]).statistic)
    r.note("correlation", shown[1], f"{expected:.4f}", abs(float(shown[1]) - expected) <= 0.005 + 1e-9)


def _groups(sheet: Sheet, value: int, by: int, name: str, r: Reader) -> None:
    numbers, labels = sheet.aligned(value), sheet.raw.iloc[:, by]
    keep = np.isfinite(numbers) & ~sheet.missing(by)
    grouped = pd.Series(numbers[keep]).groupby(labels[keep].to_numpy())
    size, digits = float(np.abs(numbers[keep]).max()), digits_of(numbers[np.isfinite(numbers)])
    means: dict[str, list[float]] = {}
    for label, mean in grouped.mean().items():
        means.setdefault(short(label), []).append(float(mean))
    listed = r.line[r.at:r.line.rindex(f" ({name} explains ")]
    for _ in range(min(6, len(grouped))):
        group = max((m for m in means if r.line.startswith(m + " ", r.at)), key=len, default=None)
        if group is None:  # a group of the file is not in the text, so the share of the variance is another one too
            r.note("mean of a group", listed, f"{len(grouped)} groups: {', '.join(means)}", False)
            r.at = len(r.line)
            return
        r.at += len(group) + 1
        printed = r.need(NUMBER)[0]
        r.number("mean of a group", printed, min(means[group], key=lambda m: abs(m - read(printed))), size, digits)
        r.take(", ")
    printed = r.need(re.escape(f" ({name} explains ") + rf"({SHARE}) of the variance\)")[1]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        f = float(stats.f_oneway(*(g.to_numpy() for _, g in grouped)).statistic)
    between, within = len(grouped) - 1, int(keep.sum()) - len(grouped)
    r.share("share of variance", printed, 1.0 if math.isinf(f) else f * between / (f * between + within))


def _example(sheet: Sheet, line: str, r: Reader) -> None:
    """An example row must be a row of the file, and the one that its label promises."""
    r.start(line)
    which = r.need(r"Example \((first row|last row|highest .*?|lowest .*?)\): (?=" + re.escape(sheet.called[0]) + "=)")[1]
    rows = np.arange(sheet.rows)
    if which == "first row":
        rows = rows[:1]
    elif which == "last row":
        rows = rows[-1:]
    else:
        side, name = which.split(" ", 1)
        x = sheet.aligned(next(i for i, n in sheet.called.items() if n == name))
        x = np.where(np.isfinite(x), x, np.nan)
        rows = np.flatnonzero(x == (np.nanmax(x) if side == "highest" else np.nanmin(x)))
    printed, agrees = r.line[r.at:], False
    for row in rows:
        expected = ", ".join(f"{sheet.called[i]}={short(v)}" for i, v in enumerate(sheet.raw.iloc[row]))
        full = r.line[:r.at] + expected
        agrees = agrees or r.line == (full if len(full) <= 300 else full[:297] + "...")
    r.note("example row", printed[:60], "a row of the file", agrees)


# --- series ----------------------------------------------------------------------------------------------

def series_figures(values: Sequence[float], times: Sequence[datetime] | None, text: str, where: str) -> list[Figure]:
    """Every figure in the digest of a series without missing values."""
    y, r = np.asarray(values, float), Reader(where)
    n, size, digits = len(y), float(np.abs(values).max()), digits_of(y)
    stamps = None
    if times is not None:
        order = np.argsort(np.asarray(times, "datetime64[us]"), kind="stable")
        y, stamps = y[order], pd.DatetimeIndex(np.asarray(times, "datetime64[us]")[order])
    x = np.arange(n, dtype=float) if stamps is None else (stamps - stamps[0]).total_seconds().to_numpy() / 86400

    def places(at: str) -> list[int]:
        return [int(at[1:])] if stamps is None else [int(i) for i in np.flatnonzero(stamps == pd.Timestamp(at))]

    place, equal = np.arange(n), False  # on a grid of equal steps, when the times have one
    lengths, counts = np.unique(np.diff(x)[np.diff(x) > 0], return_counts=True)
    usual_step = float(lengths[counts.argmax()])  # in days, or in points without times
    lines = {line.split(":", 1)[0].split(" of the ")[0].split(" (")[0]: line for line in text.split("\n")[1:]}
    r.start(text.split("\n")[0])
    head = r.need(rf"Series .*?: ([\d,]+) points?(?:, ({MOMENT}) to ({MOMENT}))?")
    r.count("points", head[1], n)
    if stamps is not None:
        r.note("first date", head[2], stamps[0], pd.Timestamp(head[2]) == stamps[0])
        r.note("last date", head[3], stamps[-1], pd.Timestamp(head[3]) == stamps[-1])
        step = r.take(r", every (?:(\d+(?:\.\d+)?) )?(second|minute|hour|day|week|month|year)s?( \(irregular\))?(?:, (\d+) gaps?(?= \())?")
        if step:
            _step(stamps.to_numpy("datetime64[us]"), step, r)
        grid = _grid(stamps, float(step[1] or 1), step[2]) if step and not step[3] else place
        if absent := r.take(r" \((\d+) points? missing\)"):
            r.count("points missing", absent[1], grid[-1] + 1 - len(np.unique(grid)))
        repeated = r.take(r", (\d+) repeated times?")
        if not repeated or 10 * int(repeated[1]) <= n:  # an hour that the clock shows twice in autumn
            place, equal = grid, bool(step) and not step[3]
        r.count("repeated times", repeated[1] if repeated else "0", int((np.diff(x) == 0).sum()))
    r.need(r"\.")
    r.end()

    r.start(lines.pop("Level"))
    level = r.need(rf"Level: mean ({NUMBER}), median ({NUMBER}), std ({NUMBER}); min ({NUMBER}) at ({AT}); max ({NUMBER}) at ({AT}); first ({NUMBER}), last ({NUMBER})\.")
    r.end()
    for kind, printed, expected in (("mean", level[1], y.mean()), ("median", level[2], np.median(y)), ("standard deviation", level[3], y.std(ddof=1)),
                                    ("min", level[4], y.min()), ("max", level[6], y.max()), ("first value", level[8], y[0]), ("last value", level[9], y[-1])):
        r.number(kind, printed, float(expected), size, 4 if kind == "standard deviation" else digits)
    r.note("place of the minimum", level[5], int(y.argmin()), any(y[i] == y.min() for i in places(level[5])))
    r.note("place of the maximum", level[7], int(y.argmax()), any(y[i] == y.max() for i in places(level[7])))

    period, name, plain = None, None, y
    if line := lines.pop("Seasonality", None):
        r.start(line)
        season = r.need(rf"Seasonality: repeats every (\d+) points(?: \((?:one (\w+)|({NUMBER}) hours)\))?, autocorrelation (-?\d\.\d\d)\.")
        r.end()
        period, name = int(season[1]), season[2]
        if name:  # a month or a year has no fixed length
            r.note("name of the period", name, f"{period * usual_step:.6g} days", abs(period * usual_step * 86400 / SECONDS[name] - 1) < 0.09)
        elif season[3]:
            r.number("hours of the period", season[3], period * usual_step * 24)
        plain = _without_season(y, place, period)
        expected = _autocorrelation(y, place, period)
        r.note("autocorrelation", season[4], f"{expected:.4f}", abs(float(season[4]) - expected) <= 0.005 + 1e-9)

    # slopes are told in the longest unit of which the series has at least three
    pace = "point" if stamps is None else next((u for u in ("year", "day", "hour", "minute") if 86400 * x[-1] >= 3 * SECONDS[u]), "second")
    unit = 1.0 if stamps is None else SECONDS[pace] / 86400

    def robust_slope(kind: str, printed: str, at: np.ndarray[Any, Any], some: np.ndarray[Any, Any]) -> None:
        slope, long = _median_slope(at, some), at[-1] - at[0]
        r.number(kind, printed, slope * unit if abs(slope) * long > 1e-9 * size else 0.0, size * unit / max(long, 1e-9))

    changes: list[tuple[int, str, str, str, str, str, str]] = []
    said = ""  # what the levels are of
    for kind, title in (("level", "Level shifts"), ("trend", f"Trend changes (per {pace})")):
        if line := lines.pop(title.split(" (")[0], None):
            r.start(line)
            r.need(re.escape(title))
            if kind == "level":
                said = r.need(r" \(mean of (.+?)\)")[1]
            r.need(": ")
            while change := r.need(rf"at ({AT}) ({NUMBER})(?: \(of (\d+ \w+)\))? -> ({NUMBER})(?: \(of (\d+ \w+)\))?(?: \(most of it at (\d\d:\d\d(?: to \d\d:\d\d)?)\))?"):
                changes.append((places(change[1])[0], kind, change[2], change[4], change[6] or "", change[3] or "", change[5] or ""))
                if not r.take("; "):
                    break
            r.need(r"\.")
            r.end()
    changes.sort()

    # Lasting changes are those without the unchanging stretches in the middle. They are those of whole days where the
    # rhythm is a week, where most hours are at rest, and where only some hours change: then many more days have such
    # hours on one side of a change, and they are no anomalies.
    still, moving = _standing_still(y), np.ones(n, bool)
    for a, b in still:
        moving[a : b + 1] = a == 0 or b == n - 1
    rounds = bool(period) and place[-1] >= 3 * (period or 0) - 1
    spots, heights = np.flatnonzero(moving), plain[moving]
    habits, odd, dates, day = np.zeros(n), np.zeros(n, bool), None, 1
    if period:
        day, week, dates = _calendar(period, stamps if name else None, usual_step, n)
        days = _days(place, day, dates, moving)
        rest = pd.Series(y).mode()[0]
        at_rest = 3 * (y == rest).sum() >= n and min((y > rest).sum(), (y < rest).sum()) <= 0.05 * n
        resting = pd.Series(y == rest).groupby(place % period).transform("mean").to_numpy()
        asleep = (y == rest) & (resting > 0.5) & at_rest  # nothing is done on a solar roof at night
        found = _habits(y, place, period, day, asleep) if rounds and days["first"].nunique() >= 12 else habits
        if days["first"][found[days.index] != 0].nunique() < max(10, days["first"].nunique() / 10):
            found = habits

        def tells(of_days: pd.Series[float]) -> bool:
            """Whether habits bring much more on one side of a change of level between whole days than on the other."""
            brought = pd.Series(found)[days.index].groupby(days["first"]).mean()[of_days.index].to_numpy()
            some, near = np.abs(brought[brought != 0]), max(10, len(of_days) // 20)
            at = [0, *(int(np.searchsorted(of_days.index, i)) for i, *_ in changes), len(of_days)]
            weeks = (0,) if dates is not None else (0, -1, 1, -2)  # a change told on one day of a week is one of whole weeks nearby
            return len(some) > 0 and any(
                kind == "level" and abs(brought[i:min(after, i + near)].mean() - brought[max(before, i - near):i].mean()) >= (0.5 - 1e-9) * some.mean()
                for before, place_of, after, (_, kind, *_) in zip(at, at[1:], at[2:], changes)
                for i in (place_of + k for k in weeks) if before < i < after)

        # something that begins to run is told by the means of whole days; more of the same at the usual hours, when the
        # others are at rest, by what these hours usually bring
        more_of_it = at_rest and 2 * (resting[found != 0] < 0.2).sum() > (found != 0).sum()
        of_days = pd.Series(dtype=float)
        if found.any() and not more_of_it and said and (dates is None or all((days["first"] == i).any() for i, *_ in changes)):  # each at the start of a day
            for event in _events(_scores(x, _without_season(y - found, place, period), found != 0, place % day), period):
                odd[event] = True
            of_days = _means_of_days(_without_season(y - found, place, day, period != day) + found, day, week, days, odd)
            if tells(of_days):
                habits, plain = found, _without_season(y - found, place, period) + found
            else:
                of_days = pd.Series(dtype=float)
        if not habits.any() and (at_rest or day < week == period):
            of_days = _levels_of_days(y, place, week, days) if at_rest else _means_of_days(_without_season(y, place, day, True), day, week, days, np.zeros(n, bool))
            if len(of_days) >= 12 and tells(of_days):
                habits = found
        if len(of_days) >= 12:
            spots, heights = of_days.index.to_numpy(), of_days.to_numpy()

    # the curve of the series leaves anomalies out
    z = _scores(x, _without_season(y - habits, place, period or 1) if habits.any() else plain if rounds else y, habits != 0, place % day if rounds else 0 * place)
    events, odd = _events(z, period), np.zeros(n, bool)
    for event in events:
        odd[event] = True
    part, inner = max(1, n // 10), np.ones(n, bool)
    if period:  # whole cycles
        part = period * min(max(1, round(part / period)), n // (2 * period))
        cycles = max(1, round(n / 25 / period))
        window = cycles * period
        usual = plain.copy()
        for event in events:
            if 2 * len(event) < window:
                usual[event] = np.nan
        curve = pd.Series(_whole_cycles(usual, place, window)).ffill().to_numpy()
        inner = (place >= window // 2) & (place <= place[-1] + 1 - window + window // 2) & (np.arange(n) % math.ceil(n / 5000) == 0)
        curve_of = f"the mean over {f'{window} points' if not name else f'one {name}' if cycles == 1 else f'{cycles} {name}s'}"
    else:
        window = 2 * max(6, min(n // 50, 5000)) + 1
        curve, curve_of = pd.Series(y).rolling(window, center=True, min_periods=1).median().to_numpy(), f"the rolling median over {window} points"
    if stamps is not None and period and name:
        slope = _median_slope(x[inner], curve[inner])
        flat = pd.IntervalIndex.from_arrays(*still.T, closed="both").get_indexer(np.arange(n)) >= 0 if len(still) else np.zeros(n, bool)
        _usual_times(r, lines, name, pd.DataFrame({"x": x, "y": y, "odd": odd & rounds, "flat": flat}, index=stamps), usual_step, slope, size, digits)

    if line := lines.pop("Trend", None):
        r.start(line)
        trend = r.need(rf"Trend: (rising|falling|flat) \(robust slope ({NUMBER}) per {pace}(?:, last (tenth|\d+ points) vs first (tenth|\d+) ([+-]\d+\.\d)%)?\)\.")
        r.end()
        robust_slope("robust slope", trend[2], x[inner], (curve if period else y)[inner])
        moved, wide = _median_slope(x[inner], (curve if period else y)[inner]) * (x[-1] - x[0]), float(plain.std(ddof=1)) or 1.0
        apart = abs(moved) / wide  # a move of half a standard deviation, that of the values without their rhythm
        r.note("direction of the trend", trend[1], f"a move of {moved / wide:.3f} standard deviations",
               abs(apart - 0.5) < 1e-6 or trend[1] == ("flat" if apart < 0.5 else "rising" if moved > 0 else "falling"))
        if trend[5]:
            r.note("points at the ends", trend[3], part, (trend[3], trend[4]) == ((f"{part} points", str(part)) if period else ("tenth", "tenth")))
            _change(r, "last tenth vs first tenth", trend[5], y[-part:].mean(), y[:part].mean())
    if line := lines.pop("Unchanging", None):
        r.start(line)
        r.need("Unchanging: ")
        told = 0
        while run := r.need(rf"({NUMBER}) from ({AT}) to ({AT}) \(([\d,]+) points\)"):
            first = next((i for i in places(run[2]) if (still[:, 0] == i).any()), -1)
            r.note("start of an unchanging stretch", run[2], still.tolist(), first >= 0)
            last = int(still[still[:, 0] == first, 1].max(initial=-1))
            r.note("end of an unchanging stretch", run[3], last, last in places(run[3]))
            r.number("unchanging value", run[1], float(y[first]), size, digits)
            r.count("length of an unchanging stretch", run[4], last + 1 - first)
            told += 1
            if more := r.take(r"; (\d+) more"):
                told += int(more[1])
            if not r.take("; "):
                break
        r.need(r"\.")
        r.end()
        r.count("number of unchanging stretches", str(told), len(still))
    else:
        r.count("number of unchanging stretches", "0", len(still))

    at = [0, *(int(np.searchsorted(spots, i)) for i, *_ in changes), len(spots)]
    for before, i, after, (_, kind, *printed) in zip(at, at[1:], at[2:], changes):
        if kind == "trend":  # the median slope of all points up to the next change
            robust_slope("slope before a change of trend", printed[0], x[spots[before:i]], heights[before:i])
            robust_slope("slope after a change of trend", printed[1], x[spots[i:after]], heights[i:after])
    if said:
        apart = np.sort(np.diff(x)[np.diff(x) > 0])
        days = None if stamps is None else (place * usual_step, usual_step) if equal else (x, float(apart[len(apart) // 2]))
        cycle = (name or "cycle", place.astype(float), 1.0, float(period), max(1, max(10, n // 20) // period)) if period else None
        first = equal and period is not None and period * usual_step > 7
        _beside_the_shifts(r, said, changes, y, days, cycle, first, moving, odd, size, digits, place, (stamps, day) if habits.any() and dates is not None else None)

    if line := lines.pop("Anomalies", None):
        strongest = {int(i) for e in events for i in e[np.isclose(np.abs(z[e]), np.abs(z[e]).max(), rtol=1e-9, atol=0)]}
        r.start(line)
        if r.take(r"Anomalies: none \(robust z-score 5 or more\)\."):
            total = 0
        else:
            r.need("Anomalies: ")
            total = 0
            while point := r.take(rf"({AT}) ({NUMBER}) \(z ([+-]\d+\.\d)\)(?:; )?"):
                total += 1
                i = max(places(point[1]), key=lambda i: abs(z[i]))
                r.note("strongest point of its event", point[1], sorted(strongest)[:20], i in strongest)
                r.number("value of an anomaly", point[2], float(y[i]), size, digits)
                r.note("z of an anomaly", point[3], f"{z[i]:.3f}", abs(float(point[3]) - z[i]) <= 0.05 + 1e-5 * abs(z[i]))
            more = r.take(r"(\d+) more")
            total += int(more[1]) if more else 0
            r.need(r"\.")
        r.end()
        r.count("number of anomalies", str(total), len(events))
    if line := lines.pop("Recent", None):
        r.start(line)
        recent = r.need(rf"Recent: last (\d+) points mean ({NUMBER}) vs ({NUMBER}) before(?: \(([+-]\d+\.\d)%\))?\.")
        r.end()
        k = part if period else max(5, part)
        r.count("recent points", recent[1], k)
        now, before_it = float(y[-k:].mean()), float(y[-2 * k:-k].mean())
        r.number("recent mean", recent[2], now, size, digits)
        r.number("mean before", recent[3], before_it, size, digits)
        if recent[4]:
            _change(r, "recent change", recent[4], now, before_it)
    if line := lines.pop("Shape", None):
        r.start(line)
        shape = r.need(r"Shape(?: of (.+?))? \((\d+) key points\): ")
        if n < 20:
            curve, curve_of = y, None
        r.note("what the shape is of", shape[1] or "", curve_of, shape[1] == curve_of)
        r.count("number of key points", shape[2], line.count(", ") + 1)
        while point := r.take(rf"({AT}) ({NUMBER})(?:, |\.$)"):
            i = min(places(point[1]), key=lambda i: abs(curve[i] - read(point[2])))
            r.number("point of the shape", point[2], float(curve[i]), size, digits)
        r.end()
    if lines:
        raise ValueError(f"{where}: unread lines {sorted(lines)}")
    return r.found


def _beside_the_shifts(r: Reader, said: str, changes: list[tuple[int, str, str, str, str, str, str]], y: np.ndarray[Any, Any],
                       days: tuple[np.ndarray[Any, Any], float] | None, cycle: tuple[str, np.ndarray[Any, Any], float, float, int] | None, first: bool,
                       moving: np.ndarray[Any, Any], odd: np.ndarray[Any, Any], size: float, digits: int, place: np.ndarray[Any, Any],
                       clock: tuple[pd.DatetimeIndex, int] | None) -> None:
    """The levels before and after each shift are plain means of the values next to it, up to the next change: of whole weeks,
    as many as make a twentieth of the series, one to four; where none fits, of whole days; then of whole cycles of the
    rhythm, which come ``first`` when they are longer than a week; and at last of a twentieth of the points. ``days`` holds
    the days since the start and the usual step, ``cycle`` what belongs to the rhythm. A stretch between two changes that
    holds four of these or fewer has one level. A unit is whole with nine tenths of its usual number of points, those of a
    standing meter not counted. Wrong readings are left out: anomalies farther from all other values than these are from
    each other."""
    n, most, units = len(y), max(10, len(y) // 20), []
    if days and days[1] < 6.95:
        units.append(("week", *days, 7.0, min(4, max(1, int(days[0][-1] / 140)))))
    if days and days[1] < 1.005:
        units.append(("day", *days, 1.0, 6))
    if cycle and cycle[0] not in ("day", "week"):
        units.insert(0 if first else len(units), cycle)

    def next_to(a: int, b: int, ahead: bool) -> tuple[np.ndarray[Any, Any], str, int, bool]:
        inner = a > 0 and b < n
        for unit, axis, step, length, count in units:
            start, stop = axis[a], axis[b] if b < n else axis[-1] + step
            fits = int((stop - start) / length + 1e-6)
            far = (axis[a:b] - start) / length if ahead else (stop - axis[a:b]) / length
            number = (np.floor(far + 1e-6) if ahead else np.ceil(far - 1e-6) - 1).astype(int)  # in which of the units a point is
            usual = pd.Series(np.floor((axis - axis[0]) / length + 1e-9)).value_counts().median()
            held = np.bincount(number[moving[a:b]], minlength=fits + 1)[: fits if inner and fits <= max(count, 4) else min(fits, count)]
            taken = len(held) if (held >= 0.9 * usual).all() else int((held < 0.9 * usual).argmax())
            if taken:
                return np.arange(a, b)[number < taken], unit, taken, inner and fits <= max(count, 4)
        return np.arange(a, b)[:most] if ahead else np.arange(a, b)[-most:], "point", min(b - a, most), inner and b - a <= most

    usual_ones = y[~odd]
    wide = np.ptp(usual_ones)
    wrong = odd & ((y < usual_ones.min() - wide) | (y > usual_ones.max() + wide))
    ends = [0, *(i for i, *_ in changes), n]
    shifts = []
    for k, (before, i, after, change) in enumerate(zip(ends, ends[1:], ends[2:], changes)):
        if change[1] == "level":
            level_before, level_after = next_to(before, i, False), next_to(i, after, True)
            if k and (one := next_to(before, i, True))[3]:
                level_before = one
            shifts.append((change, level_before, level_after))
    sides = [side for _, *both in shifts for side in both]
    counts = pd.Series([unit for _, unit, *_ in sides]).value_counts()
    order = ["year", "month", "week", "day", "hour", "cycle", "point"]
    main = min(counts[counts == counts.max()].index, key=order.index)
    numbers = [count for _, unit, count, _ in sides if unit == "point"]
    called = f"whole {main}s" if main != "point" else f"{'up to ' if len(set(numbers)) > 1 else ''}{max(numbers)} points"
    called += " without outliers" if any(wrong[at].any() for at, *_ in sides) else ""
    r.note("what the levels are of", said, called, said == called)
    for (_, _, *printed), *both in shifts:
        kept = [at[~wrong[at]] if (~wrong[at]).any() else at for at, *_ in both]
        means = [float(y[at].mean()) for at in kept]
        for side, text_of, of, mean, (_, unit, count, _) in zip(("before", "after"), printed[:2], printed[3:], means, both):
            r.number(f"level {side} a shift", text_of, mean, size, digits)
            expected = "" if unit == main else f"{count} {unit}{'s' * (count != 1)}"
            r.note("what a level is of", of, expected, of == expected)
        r.note("a shift that shows in its levels", f"{printed[0]} -> {printed[1]}", f"{abs(means[1] - means[0]):.4g}",
               printed[0] != printed[1] and abs(means[1] - means[0]) >= (1 - 1e-6) * 0.01 * spread_of(y))
        hours = _hours_of_a_change(y, place, *clock, *kept) if clock and {unit for _, unit, *_ in both} <= {"week", "day"} else ""
        r.note("hours of a shift", printed[2], hours, printed[2] == hours)


def _usual_times(r: Reader, lines: dict[str, str], rhythm: str, rows: pd.DataFrame, step: float, slope: float, size: float, digits: int) -> None:
    """The usual day, week and year: plain means of the values at each hour, on each day of the week, in each month. Anomalies
    and unchanging stretches are left out, for the week also the days that hold less than nine tenths of the usual number
    of points. The trend is taken out when it moves one of the means by more than a twentieth of the range of all."""
    left, dates = rows[~rows["odd"] & ~rows["flat"]], rows.index.normalize()
    sizes = left.groupby(left.index.normalize())["y"].transform("size")
    whole = left[sizes > 0.9 * rows.groupby(dates).size().median()]
    days, hourly = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], rhythm in ("day", "week") and step < 0.8
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    for title, due, of, some, called in (("Usual day", hourly, "each hour", left, left.index.strftime("%H:00")),
                                         ("Usual week", rhythm == "week", "whole days" if hourly else "each day", whole, whole.index.day_of_week.map(days.__getitem__)),
                                         ("Usual year", rhythm == "year", "each month", left, left.index.month.map(lambda month: months[month - 1]))):
        if not (line := lines.pop(title, None)):
            continue
        means = some[["x", "y"]].groupby(called).mean()
        usual, risen = means["y"], slope * (means["x"] - rows["x"].mean())
        without = [what for what, some in (("anomalies", rows["odd"]), ("unchanging values", rows["flat"])) if some.any()]
        if 20 * risen.abs().max() > usual.max() - usual.min() > 0:
            usual, without = usual - risen, [*without, "the trend"]
        r.start(line)
        said = r.need(rf"{title} \(mean of (.+?)(?:, (\d+) key points)?\): ")
        expected = of + (f" without {', '.join(without[:-1])}{' and ' * (len(without) > 1)}{without[-1]}" if without else "")
        r.note("what the usual times are of", said[1], expected if due else "nothing", due and said[1] == expected)
        told = {}
        if ends := r.take(rf"highest (\S+) ({NUMBER}), lowest (\S+) ({NUMBER})\."):
            told = {ends[1]: ends[2], ends[3]: ends[4]}
            r.note("highest and lowest usual time", f"{ends[1]}, {ends[3]}", f"{usual.idxmax()}, {usual.idxmin()}",
                   max(usual.max() - usual[ends[1]], usual[ends[3]] - usual.min()) <= 1e-12 * size)
        else:
            while point := r.take(rf"(\S+) ({NUMBER})(?:, |\.$)"):
                told[point[1]] = point[2]
            r.count("number of usual times", said[2] or str(len(usual)), len(told))
            at = usual[list(told)]
            r.note("highest and lowest among the usual times", ", ".join(told), f"{usual.idxmax()}, {usual.idxmin()}",
                   max(usual.max() - at.max(), at.min() - usual.min()) <= 1e-12 * size)
        r.end()
        for at_time, printed in told.items():
            r.number(title.lower(), printed, float(usual[at_time]), size, digits)


def _grid(stamps: pd.DatetimeIndex, size: float, unit: str) -> np.ndarray[Any, Any]:
    """The place of every time on a grid of equal steps, so that gaps keep their length. Months and years are
    counted in the calendar."""
    if unit in ("month", "year"):
        months = (stamps.year * 12 + stamps.month).to_numpy()
        return np.rint((months - months[0]) / (size * (12 if unit == "year" else 1))).astype(int)
    seconds = (stamps - stamps[0]).total_seconds().to_numpy()
    steps, counts = np.unique(np.diff(seconds), return_counts=True)
    return np.rint(seconds / steps[counts.argmax()]).astype(int)


def _usual(distances: np.ndarray[Any, Any]) -> float:
    """A robust standard deviation: from the median distance or, if that gives more, from what nine of ten stay
    within. When these are zero, from what 95% stay within, and when that is zero, from the mean distance."""
    far = np.abs(distances)
    nine, most = np.quantile(far, (0.9, 0.95), method="lower")
    return float(max(1.4826 * np.median(far), nine / 1.645) or most / 1.96 or 1.2533 * far.mean())


def _pulled_in(values: np.ndarray[Any, Any], reach: float) -> np.ndarray[Any, Any]:
    return np.clip(values, np.median(values) - reach, np.median(values) + reach)


def _whole_cycles(y: np.ndarray[Any, Any], place: np.ndarray[Any, Any], window: int) -> np.ndarray[Any, Any]:
    """The mean of the window around each point. At the ends that is the first or the last whole one of the values that
    are there."""
    there = place[~np.isnan(y)]
    whole = pd.Series(y).groupby(place).agg(["sum", "count"]).reindex(range(place[-1] + 1), fill_value=0).rolling(window, min_periods=1).sum()
    return np.asarray((whole["sum"] / whole["count"]).to_numpy()[np.maximum(there[0], np.minimum(place - window // 2, there[-1] + 1 - window)) + window - 1])


def _shares(y: np.ndarray[Any, Any], place: np.ndarray[Any, Any], period: int) -> pd.Series[float] | None:
    """What is usual at a place in the cycle as a share of the mean of the whole cycle around the point. Only in eight
    cycles or more of values that are not below zero, when every place has more than a tenth of the usual share, and when
    four of five points stay within less than six tenths of what distances from that mean leave."""
    around, phase = _whole_cycles(y, place, period), place % period
    if len(y) < 8 * period or y.min() < 0 or around.min() <= 0:
        return None
    shares, usual = (pd.Series(some).groupby(phase).median() for some in (y / around, y - around))
    if shares.min() <= 0.1 * shares.mean():
        return None
    left, apart = np.abs(y - around * shares.loc[phase].to_numpy()), np.abs(y - around - usual.loc[phase].to_numpy())
    return shares if np.quantile(left, 0.8) < 0.6 * np.quantile(apart, 0.8) else None


def _without_season(y: np.ndarray[Any, Any], place: np.ndarray[Any, Any], period: int, whole: bool = False) -> np.ndarray[Any, Any]:
    """What is usual at a place in the cycle: the median over all cycles of the distance from the mean of the whole
    cycle around the point, or of its share of that mean, unless ``whole`` cycles have to keep their mean."""
    shares = None if whole else _shares(y, place, period)
    if shares is not None:
        return np.asarray(y / shares.loc[place % period].to_numpy() * shares.mean())
    usual = pd.Series(y - _whole_cycles(y, place, period)).groupby(place % period).median()
    return y - usual.loc[place % period].to_numpy() + usual.mean()


def _autocorrelation(y: np.ndarray[Any, Any], place: np.ndarray[Any, Any], lag: int) -> float:
    """That of the values without their trend, extreme ones pulled in. Where points are missing, the pairs that are left
    stand for all, up to as many again."""
    level = y - np.polyval(np.polyfit(place, y, 1), place) if place[-1] >= len(y) else signal.detrend(y)
    level = _pulled_in(level, 4 * _usual(level - np.median(level)))
    row = pd.Series(level).groupby(place).last().reindex(range(place[-1] + 1))
    pairs = int((row.notna() & row.shift(lag).notna()).sum())
    return float(acf(row.to_numpy(), nlags=lag, fft=True, missing="conservative")[lag]) * min(2.0, (len(y) - lag) / max(pairs, 1))


def _standing_still(y: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """The first and the last point of each stretch in which one value stays far longer than it usually does: as many
    stretches as possible, up to six, each three times as long as any other, of six points or more, and so long that
    chance would bring it to one such series in a hundred. What is usual is known from twelve other points or more, and
    when they are less than half of the series, only if most of them differ from the one before."""
    first = np.r_[0, np.flatnonzero(np.diff(y)) + 1]
    last = np.r_[first[1:] - 1, len(y) - 1]
    long = last + 1 - first
    order = np.argsort(-long, kind="stable")
    for k in range(min(6, len(long) - 1), 0, -1):
        others = long[order[k:]]
        stays = ((others - 1).sum() + 1) / (others.sum() + 2)
        shortest = long[order[k - 1]]
        known = others.sum() >= 12 and (others.sum() >= len(y) / 2 or stays <= 0.5)
        if known and shortest >= 6 and shortest >= 3 * others[0] and len(y) * stays ** (shortest - 1) < 0.01:
            return np.column_stack([first, last])[np.sort(order[:k])]
    return np.empty((0, 2), int)


def _calendar(period: int, stamps: pd.DatetimeIndex | None, step: float, n: int) -> tuple[int, int, pd.DatetimeIndex | None]:
    """How many points a day and a week have, and the dates, where the calendar knows a day of these steps. Otherwise
    one period stands for both."""
    if stamps is not None:
        steps = {60: 1440, 300: 288, 900: 96, 1800: 48, 3600: 24}
        near = min(steps, key=lambda s: abs(math.log(s / (step * 86400))))
        if abs(math.log(near / (step * 86400))) < 0.2 and period % steps[near] == 0:
            day = steps[near]
            return day, 7 * day if near > 60 and 7 * day <= n // 4 else period, stamps.normalize()
    return period, period, None


def _days(place: np.ndarray[Any, Any], day: int, dates: pd.DatetimeIndex | None, moving: np.ndarray[Any, Any]) -> pd.DataFrame:
    """For each point its day and the first point of this day. Days with less than nine tenths of their points are left out."""
    frame = pd.DataFrame({"day": place // day if dates is None else dates})[moving]
    frame["first"] = pd.Series(frame.index, index=frame.index).groupby(frame["day"]).transform("min")
    return frame[frame.groupby("day")["first"].transform("size") > 0.9 * day]


def _levels_of_days(y: np.ndarray[Any, Any], place: np.ndarray[Any, Any], week: int, days: pd.DataFrame) -> pd.Series[float]:
    """The level of each day by its first point, when most hours are at rest: what the day brought, by what its hours
    usually bring in the week. A day counts when its hours usually bring a tenth."""
    rest = float(pd.Series(y).mode()[0])
    around = _whole_cycles(y - rest, place, week)
    with np.errstate(divide="ignore", invalid="ignore"):
        usual = pd.Series((y - rest) / around).where(np.abs(around) > 1e-9 * np.abs(y).max()).groupby(place % week).median()
    due = pd.Series(usual.reindex(place % week).fillna(0).to_numpy())[days.index].groupby(days["first"])
    brought = pd.Series(y - rest)[days.index].groupby(days["first"]).sum()
    counts = due.sum() > 0.1 * usual.mean() * due.size()
    return (rest + usual.mean() * brought / due.sum())[counts].sort_index()


def _means_of_days(plain: np.ndarray[Any, Any], day: int, week: int, days: pd.DataFrame, odd: np.ndarray[Any, Any]) -> pd.Series[float]:
    """The mean of each day by its first point, without anomalies, and without what is usual on its day of the week."""
    points = pd.Series(plain)[days.index]
    means = points.where(~odd[days.index]).groupby(days["first"]).mean().fillna(points.groupby(days["first"]).mean()).sort_index()
    if week == day:
        return means
    numbers = days.groupby("first")["day"].first().sort_index()
    numbers = numbers if numbers.dtype.kind == "i" else (numbers - numbers.iloc[0]).dt.days
    return pd.Series(_without_season(means.to_numpy(), numbers.to_numpy(), week // day), index=means.index)


def _habits(y: np.ndarray[Any, Any], place: np.ndarray[Any, Any], period: int, day: int, resting: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """How far each point lies from what is usual at its hour, where that is far and as far to the same side on five of
    the seven days before or after it; 0 for all others. Far is five times what the hour usually moves from one cycle to
    the next, and half of what the values usually lie apart. The usual is the median of the first nine tenths, and of two
    values in the middle, it is the one that is there first. The distances of a day are those from their (lower) median.
    ``resting`` marks the points that rest at an hour at which most points rest: these are never far."""
    shares = _shares(y, place, period)
    due = _whole_cycles(y, place, period) * (1 if shares is None else shares.loc[place % period].to_numpy())
    apart, slight = pd.Series(y - due), 1e-9 * float(np.abs(y).max())
    hours = apart.groupby(place % period)

    def usual(some: pd.Series[float]) -> float:
        first = some.to_numpy()[: max(1, int(0.9 * len(some)))]
        two = np.quantile(first, 0.5, method="lower"), np.quantile(first, 0.5, method="higher")
        return float(first[np.argmax(np.isclose(first, two[0], rtol=0, atol=slight) | np.isclose(first, two[1], rtol=0, atol=slight))])

    off = (apart - hours.transform(usual)).to_numpy()
    moves = hours.transform(lambda some: some.diff().abs().median()).fillna(0).to_numpy()
    limit = np.maximum(1.4826 * np.maximum(5 * moves / math.sqrt(2), float(stats.median_abs_deviation(apart)) / 2), slight)
    off = off - pd.Series(off).groupby(place // day).transform(lambda some: some.quantile(0.5, interpolation="lower")).to_numpy()
    side = np.where((np.abs(off) > limit) & ~resting, np.sign(off), 0)
    grid = np.zeros(place[-1] + 1 + 14 * day)
    grid[place + 7 * day] = side
    before, after = (sum((grid[place + (7 + way * k) * day] == side).astype(int) for k in range(1, 8)) for way in (-1, 1))
    return np.where((side != 0) & (np.maximum(before, after) >= 5), off, 0.0)


def _hours_of_a_change(y: np.ndarray[Any, Any], place: np.ndarray[Any, Any], stamps: pd.DatetimeIndex, day: int, before: np.ndarray[Any, Any],
                       after: np.ndarray[Any, Any]) -> str:
    """The hours next to each other around the one that changed most which changed at least half as much, when they are
    no more than half of the day and hold half of the change."""
    of_side = [pd.Series(y[some]).groupby(place[some] % day).mean() for some in (before, after)]
    moved = (of_side[1] - of_side[0]).dropna()
    moved = moved.where(moved.abs() > 1e-9 * np.abs(y).max(), 0.0)  # what is tiny next to the values is rounding
    if not moved.any():
        return ""
    top = int(moved.abs().idxmax())
    row = np.tile(moved.reindex(range(day), fill_value=0).to_numpy() / moved[top], 3)  # the one that changed most, with a day on each side
    less = np.flatnonzero(row < 0.5)
    first, last = less[less < day + top].max(initial=-1) + 1, less[less > day + top].min(initial=3 * day) - 1
    if 2 * (last - first + 1) > day or 2 * np.abs(row[first : last + 1]).sum() < np.abs(row[:day]).sum():
        return ""
    clock = {int(place[i]) % day: f"{stamps[i]:%H:%M}" for some in (before, after) for i in some}
    return " to ".join(dict.fromkeys(clock[at % day] for at in (first, last)))


def _events(z: np.ndarray[Any, Any], period: int | None) -> list[np.ndarray[Any, Any]]:
    """The points at five or more, those near each other together."""
    far = np.flatnonzero(np.abs(z) >= 5)
    near = min(max((period or 12) + 1, 5), 51) // 2
    return [event for event in np.split(far, np.flatnonzero(np.diff(far) > near) + 1) if len(event)]


def _scores(x: np.ndarray[Any, Any], heights: np.ndarray[Any, Any], usual: np.ndarray[Any, Any], hour: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """Robust z-scores of the distance from the median of the tenth of the series around each point (at least 13
    and at most 10,001 points), without the slope that the series has in most places. The first and last points have the
    window on one side only and are measured by how far all points are from the window on that side, and by the points
    right around them, when those are nearer. An hour with at least 12 points whose median distance is larger than
    that has a standard deviation of its own. Points that are ``usual`` at their hour are none."""
    n, lag = len(heights), max(2, len(heights) // 50)
    wide = x[lag:] - x[:-lag]
    y = heights - (float(np.median((heights[lag:] - heights[:-lag])[wide > 0] / wide[wide > 0])) if (wide > 0).any() else 0.0) * x
    half = max(6, min(n // 20, 5000))
    middle = pd.Series(y).rolling(2 * half + 1, center=True).median().to_numpy()
    right_around = y - pd.Series(y).rolling(2 * half + 1, center=True, min_periods=1).median().to_numpy()
    move = 1.4826 / math.sqrt(2) * float(np.median(np.abs(np.diff(y))))
    rounding = 1e-9 * float(np.abs(y).max())
    at, z = np.arange(n), np.zeros(n)
    for shift, judged in ((0, (at >= half) & (at < n - half)), (half, at < half), (-half, at >= n - half)):
        apart = y - pd.Series(middle).shift(-shift).to_numpy()
        apart -= np.nanmedian(apart)
        apart[np.abs(apart) <= rounding] = 0
        spread = max(_usual(apart[~np.isnan(apart)]), move)
        at_hour = 1.4826 * pd.Series(np.abs(apart)).groupby(hour).transform(lambda some: some.median() if some.count() >= 12 else 0.0).to_numpy()
        if shift:
            apart = np.where(np.abs(right_around) < np.abs(apart), right_around, apart)
        if spread > rounding:
            z[judged] = (apart / np.maximum(at_hour, spread))[judged]
    z[usual] = 0
    return z


def _median_slope(x: np.ndarray[Any, Any], y: np.ndarray[Any, Any]) -> float:
    """The median of the slopes between all pairs of points. A long series has too many to keep them all: those near
    the median of a sample are kept and the smaller ones counted, which tells where the median lies."""
    n = len(x)
    if n <= 3000:
        return float(stats.theilslopes(y, x)[0]) if n > 1 else 0.0
    i, j = np.random.default_rng(n).integers(0, n, (2, 2_000_000))
    some = np.sort((y[j] - y[i])[x[i] != x[j]] / (x[j] - x[i])[x[i] != x[j]])
    low, high = some[int(0.497 * len(some))], some[int(0.503 * len(some))]
    pairs = smaller = 0
    kept = []
    for lag in range(1, n):
        apart = x[lag:] - x[:-lag]
        slopes = (y[lag:] - y[:-lag])[apart > 0] / apart[apart > 0]
        pairs += len(slopes)
        smaller += int((slopes < low).sum())
        kept.append(slopes[(slopes >= low) & (slopes <= high)])
    close = np.sort(np.concatenate(kept))
    first, second = (pairs - 1) // 2 - smaller, pairs // 2 - smaller
    return float(close[first] + close[second]) / 2 if first >= 0 and second < len(close) else math.nan  # nan: it lies elsewhere


def _change(r: Reader, kind: str, printed: str, after: float, before: float) -> None:
    expected = 100 * (after - before) / abs(before)
    r.note(kind, printed + "%", f"{expected:.3f}%", abs(float(printed) - expected) <= 0.05 + 1e-9 * abs(expected))
