"""Numbers as people write them: with a decimal point or comma, with groups of thousands and with units."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

MISSING = {"", "na", "n/a", "nan", "null", "none", "-", "--", "?", "#n/a", "nat"}  # in any spelling
AS_WRITTEN = {"", "NA", "N/A", "n/a", "#N/A", "NaN", "nan", "NULL", "null", "None", "NaT", "-", "--", "?"}
ENOUGH = 0.95  # of the values have to be numbers, if the others may be names, and to have the same unit

_SPACES = " \u00a0\u2009\u202f"
_MINUS = "\u2212\u2013-"  # the minus sign, the dash that stands for it and the hyphen
_SIGN = "[€$£¥₹₩₽₺₴₫฿]"
_MONEY = (rf"(?:(?:US|A|C|R|HK|NZ|S)?{_SIGN}|zł|kr\.?|Rs\.?|EUR|USD|GBP|CHF|PLN|CZK|HUF|RON|BGN|SEK|NOK|DKK|ISK|UAH|TRY|JPY|CNY|INR|KRW"
          "|AUD|NZD|CAD|BRL|MXN|ZAR|SGD|HKD|THB|AED|ILS|SAR)")
_LETTER = r"[^\W\d_]"  # ² and ³ among them
_UNIT = rf"(?:{_LETTER}|{_SIGN}|[%‰°])(?:{_LETTER}|{_SIGN}|[{_SPACES}/.%‰°^*·]|(?<=[mO])[23](?!\d))*"
_WRITTEN = re.compile(  # every row of blanks can be read in one way only
    rf"(?P<open>\()?(?P<sign>[+{_MINUS}]?)\s*(?:(?P<before>{_MONEY}|%)\s*)?(?P<inner>[+{_MINUS}]?)"
    rf"(?P<digits>[.,]?\d(?:[\d.,'’{_SPACES}]*\d)?\.?)(?P<power>[eE][+-]?\d+)?"
    rf"\s*(?:(?P<after>{_UNIT})(?:(?<![{_SPACES}])\s+)?)?(?P<close>\))?(?P<last>[{_MINUS}]?)")
_FIRST = r"(?:[1-9]\d{0,2}|0\d{1,2})"  # the first group of thousands, 09,380 included but not 0,380
_MARKS = {
    ".": re.compile(rf"(?:\d+|{_FIRST}([,'’{_SPACES}])\d{{3}}(?:\1\d{{3}})*|[1-9]\d?(?:,\d\d)+,\d{{3}})?(?:\.\d*)?"),
    ",": re.compile(rf"(?:\d+|{_FIRST}([.'’{_SPACES}])\d{{3}}(?:\1\d{{3}})*)?(?:,\d+)?")}
_OPEN = re.compile(rf"[+-]?{_FIRST}\.\d{{3}}")  # a decimal point to a program, thousands to much of Europe

_TIMES = {"µ": 1e-6, "m": 1e-3, "c": 1e-2, "": 1.0, "h": 1e2, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12}
_POWER = re.compile(r"([µmkKMGT]?)((?i:Wh|W|VAh|VA|varh|var))(/.*)?")  # and energy
_SCALED = re.compile(r"([µmchkKMGT]?)(V|A|Hz|J|eV|Pa|B|g|m|l|L)(/.*)?")
_ALSO = {"t": (1e6, "g"), "ms": (1e-3, "s"), "s": (1.0, "s"), "min": (60.0, "s"), "h": (3600.0, "s")}
_WORDS = {"": 1.0, "k": 1e3, "tys": 1e3, "tsd": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "mio": 1e6, "mln": 1e6, "million": 1e6,
          "b": 1e9, "bn": 1e9, "mrd": 1e9, "mld": 1e9, "billion": 1e9}
_AMOUNT = re.compile(rf"({_MONEY})?\s*({'|'.join(sorted(_WORDS, key=len, reverse=True))})\.?\s*({_MONEY})?", re.IGNORECASE)
_UNITS = {"%", "‰", "°", "°C", "°F", "K", "h", "min", "s", "ms", "d", "a", "kg", "t", "cm", "mm", "km", "m2", "m3", "hPa", "mbar", "bar", "ppm", "ppb",
          "mm/h", "m/s", "km/h", "W/m2", "ug/m3", "µg/m3", "€", "$", "£", "zł", "EUR", "USD", "GBP", "CHF", "PLN", "pcs", "szt", "UTC", "deg", "rpm"}
_NO_UNIT = frozenset(  # July 4 is no 4, in English, German, French and Polish
    ["jan", "january", "januar", "janvier", "feb", "february", "februar", "février", "mar", "march", "märz", "mars", "apr", "april", "avril", "may", "mai", "jun", "june", "juni", "juin", "jul", "july", "juli", "juillet", "aug", "august", "août", "sep", "sept", "september", "septembre", "oct", "october", "okt", "oktober", "octobre", "nov", "november", "novembre", "dec", "december", "dez", "dezember", "décembre", "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października", "listopada", "grudnia"])
_DECADE = re.compile(r"1\d\d0s|20\d0s")
_LAYOUT = re.compile(r"[YyMmDdHhSsTt:/., -]{2,20}")  # of a date: YYYY-MM-DD hh:mm
_CODE = re.compile(r"\s*\d{2,}E\d+\s*")  # 12E4 names a seat or a part; programs write 1.2E5, 1.2e+05 or 12e4
_WORD = re.compile(r"\D*|[<>≤≥~#].*", re.DOTALL)  # stands among numbers for one that is not there: ERR, <0.5, #DIV/0!


def is_missing(value: Any, among_words: bool = False) -> bool:
    """Whether a value stands for a missing one. ``among_words``, only the spellings that programs write count,
    because "none" can be a treatment there and "Na" sodium; among numbers or dates neither can be a value."""
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() in AS_WRITTEN if among_words else value.strip().lower() in MISSING
    if type(value).__name__ in ("NaTType", "NAType"):  # pandas
        return True
    try:
        return bool(value != value)
    except Exception:
        return False


@dataclass(frozen=True)
class Numbers:
    """The numbers of a column, and how they are written."""

    values: list[float | None]  # None for a missing value and for one that is no number
    share: float  # how many of the values that are there are numbers
    unit: str = ""  # what stands with them: "kWh", "€", "%"
    mark: str = ""  # the decimal mark, when the values tell it
    example: str = ""  # a value with this mark, as it is written
    doubt: tuple[str, float, float] | None = None  # a value, what it was read as, and what else it can mean
    converted: dict[str, int] = field(default_factory=dict)  # from which other units, and how many values
    mixed: tuple[str, ...] = ()  # one value in each of two notations, when the column has both
    bracketed: int = 0  # how many stand in parentheses, as negative numbers do in an account
    by_size: bool = False  # only the size of the numbers tells the mark: 950 next to 1.200 is no 950.000
    names: bool = False  # whole numbers that surely count nothing, such as the post code 01056
    others: Mapping[str, int] = field(default_factory=dict)  # what is there and no number, and how often

    @property
    def finite(self) -> list[float | None]:
        return [None if v is None or math.isinf(v) else v for v in self.values]

    @property
    def numeric(self) -> bool:
        """Whether this is a column of numbers: nearly all of its values are, or most of them, and the others are a few
        words such as ERR, no names such as 85123A and no values of a scale that ends in J, Q, K and A."""
        if self.names or self.share <= 0.5 or self.share >= ENOUGH:
            return not self.names and self.share >= ENOUGH
        return all(map(_WORD.fullmatch, self.others)) and len(self.others) <= max(3, len(set(self.values)) / 10)


@dataclass(frozen=True)
class _Text:
    """A text that holds one number and nothing else but its unit."""

    text: str
    cells: int  # that hold it
    digits: str  # with what stands between them
    unit: str
    minus: str  # how a negative number is written: "-5", "5-" or "(5)"
    point: float | None  # the number when the point stands before its decimals
    comma: float | None  # and when the comma does

    @property
    def open(self) -> bool:
        return self.point is not None and self.comma is not None and self.point != self.comma


def plain_number(value: Any) -> float | None:
    """A number as a program writes it."""
    if isinstance(value, bool) or (isinstance(value, str) and _CODE.fullmatch(value)):
        return None
    try:
        return float(value if isinstance(value, (int, float)) else str(value).replace("_", "no number"))
    except OverflowError:
        return math.inf if value > 0 else -math.inf
    except ValueError:
        return None


def _taken_apart(text: str, cells: int) -> _Text | None:
    match = _WRITTEN.fullmatch(text.strip()) if len(text) < 60 and not (_DECADE.fullmatch(text.strip()) or _CODE.fullmatch(text)) else None
    after = " ".join((match["after"] or "").split()) if match else ""  # a hard space or two of them say no more than one
    if not match or bool(match["open"]) != bool(match["close"]) or after.rstrip(". ").lower() in _NO_UNIT:
        return None
    signs = [sign for sign in (match["sign"], match["inner"], match["last"]) if sign]
    unit = ((match["before"] or "") + " " * (len(after) > 1) + after).strip()  # $M, $ million
    if len(signs) + bool(match["open"]) > 1 or len(unit) > 16 or (match["before"] and match["after"] and not _AMOUNT.fullmatch(unit)):
        return None
    minus = "()" if match["open"] else "last" if match["last"] else "first" if signs and signs[0] != "+" else ""

    def read(mark: str) -> float | None:
        if not _MARKS[mark].fullmatch(match["digits"]):
            return None
        whole, _, decimals = match["digits"].partition(mark)
        return (-1 if minus else 1) * float(re.sub(r"[^\d]", "", whole) + "." + decimals + (match["power"] or ""))

    point, comma = read("."), read(",")
    return None if point is None and comma is None else _Text(text, cells, match["digits"], unit, minus, point, comma)


def _same(unit: str) -> str:
    """The unit in one spelling: m² and m^2 are m2."""
    return unit.replace("²", "2").replace("³", "3").replace("^", "").replace(" ", "")  # has no other blanks


def _is_money(unit: str) -> bool:
    return bool(re.fullmatch(_MONEY, unit))


def _scale(unit: str, words: bool = False) -> tuple[float, str] | None:
    """How many of its base unit a unit is: kWh is 1000 Wh, and $ million is 1,000,000 $. ``words``, this also
    holds for K and M alone."""
    if unit in _ALSO:
        return _ALSO[unit]
    if found := _POWER.fullmatch(unit):
        mega = found[1] == "m" and unit.islower()  # nobody writes of milliwatts as "mw", or of thousandths of a Wh
        return 1e6 if mega else _TIMES[found[1]], found[2].lower() + (found[3] or "").lower()
    if words and (unit == "" or unit.rstrip(".") in _ALONE):
        return _WORDS[unit.rstrip(".").lower()], ""
    if found := _SCALED.fullmatch(unit):
        return _TIMES[found[1]], found[2].lower() + (found[3] or "").lower()
    amount = _AMOUNT.fullmatch(unit)
    if amount and bool(amount[1]) != bool(amount[3]):
        return _WORDS[amount[2].lower()], amount[1] or amount[3]
    return None


_ALONE = {word.capitalize() for word in _WORDS if word} | {word for word in _WORDS if word not in ("", "m", "b")}


def unit_of(text: Any) -> str:
    """The unit when a cell holds nothing else, as in the line below the header of some files: "[kW]" is kW."""
    bare = " ".join(text.strip().strip("[]()").split()) if isinstance(text, str) else ""
    known = _same(bare) in _UNITS or (bare and all(part in _UNITS or _POWER.fullmatch(part) or _SCALED.fullmatch(part) for part in _same(bare).split("/")))
    return bare if known else ""


def no_value(text: Any) -> bool:
    """Whether a cell in a line of units says nothing about a column: empty, a dash, or how its dates are written."""
    return is_missing(text) or (isinstance(text, str) and bool(_LAYOUT.fullmatch(text.strip().strip("[]()"))))


def _unit(texts: Sequence[_Text], bare: int) -> tuple[str, dict[str, float]]:
    """The unit of a column, and by what to multiply the numbers that are given in each of its units. ``bare`` is
    how many numbers stand in the column that are no texts."""
    counts = Counter({"": bare} if bare else {})
    for part in texts:
        if part.point or part.comma:  # zero needs no unit
            counts[part.unit] += part.cells
    unit, often = counts.most_common(1)[0] if counts else ("", 0)
    words = len({unit.rstrip(".").lower() for unit in counts if unit.rstrip(".") in _ALONE}) > 1  # K and M: no kelvin, no metres
    times, scale = {unit: 1.0}, _scale(unit, words)
    for other, count in counts.items():
        found = _scale(other, words)
        if scale and found and found[1] == scale[1]:
            times[other] = found[0] / scale[0]  # kWh and MWh
        elif _same(other) in (_same(unit), _same(unit) + "s") or _same(unit) == _same(other) + "s" or (
                not other and count <= (1 - ENOUGH) * (often + count)):
            times[other] = 1.0  # m² and m2, day and days, or a few without the unit
    return unit, times


def _signed(texts: list[_Text]) -> list[_Text]:
    """Without the texts whose sign is none: 1935- is a year and what follows, and (3) the number of a note. Only in
    an account, where numbers have a currency, decimals or groups of thousands, they are -1935 and -3."""
    account = any(_is_money(part.unit) or not part.digits.isdigit() for part in texts)
    return texts if account else [part for part in texts if part.minus not in ("last", "()")]


def _name_things(numbers: Iterable[float | None], written: Iterable[str]) -> bool:
    """Whether whole numbers surely only name things: some of them are filled up with zeros in front, as post codes are,
    or each ends in the check digit of an article number."""
    texts = {text.strip() for text in written} - {"0"}
    zeros = [text for text in texts if text[:1] == "0"]
    if zeros and all(text.isdigit() for text in texts):  # "05" next to "7" is a habit of one who types
        return min(map(len, texts)) >= min(map(len, zeros)) or 2 * len(zeros) > len(texts)
    there = (number for number in numbers if number is not None)
    first = next(there, 0.0)
    return _has_check_digit(first) and len(rest := {first, *there}) >= 5 and all(map(_has_check_digit, rest))


def _has_check_digit(number: float) -> bool:
    """Whether the last digit is the one that an article number (EAN, UPC, GTIN, ISBN-13) has after the others."""
    digits = f"{number:.0f}" if 1e7 <= number < 1e14 and number.is_integer() else ""
    return len(digits) in (8, 12, 13, 14) and sum(int(digit) * (3 if at % 2 else 1) for at, digit in enumerate(reversed(digits))) % 10 == 0


def read_numbers(values: Sequence[Any], mark: str = "", likely: str = "") -> Numbers:
    """The numbers of a column. All of its values together tell whether the point or the comma stands before the
    decimals. Where they leave it open, ``mark`` decides. Without it the number is read as ``likely`` says, or as
    a program would write it, with a ``doubt``."""
    gone = [is_missing(value) for value in values]
    present = len(values) - sum(gone)
    plain = [None if missing else plain_number(value) for value, missing in zip(values, gone)]
    read = sum(number is not None for number in plain)
    written = Counter(value for value, missing in zip(values, gone) if not missing and isinstance(value, str))
    pointed = [text for text in written if "." in text]
    if read == present and not (pointed and all(_OPEN.fullmatch(text.strip()) for text in pointed)):
        return Numbers(plain, 1.0 if present else 0.0, mark="." if pointed else "", names=_name_things(plain, written))
    texts = _signed([part for text, cells in written.items() if (part := _taken_apart(text, cells))])
    if not texts:
        return Numbers(plain, read / present, others=_others(values, plain, gone))
    bare = sum(number is not None and not isinstance(value, str) for value, number in zip(values, plain))
    unit, times = _unit(texts, bare)
    texts = [part for part in texts if part.unit in times or not (part.point or part.comma)]
    chosen, doubt, by_size = _mark(texts, mark, likely, _is_money(unit))
    known = {part.text: part.comma if chosen == "," else part.point for part in texts}
    mixed: tuple[str, ...] = ()
    enough = ENOUGH * present - bare
    if sum(part.cells for part in texts if known[part.text] is not None) < enough:
        clear = [part for part in texts if not part.open]  # with two notations in one column, each value for itself
        ways = (next((part.text.strip() for part in clear if part.comma is None), ""),
                next((part.text.strip() for part in clear if part.point is None), ""))
        if all(ways) and sum(part.cells for part in clear) >= enough:
            known, mixed = {part.text: part.comma if part.point is None else part.point for part in clear}, ways
            chosen, doubt, by_size = "", None, False
    used = [part for part in texts if known.get(part.text) is not None]
    converted = Counter[str]()
    for part in used:
        if times.get(part.unit, 1.0) != 1.0:
            converted[part.unit] += part.cells
            known[part.text] = (known[part.text] or 0.0) * times[part.unit]
    found = [number if value is None or not isinstance(value, str) else known.get(value, number if number is not None and math.isinf(number) else None)
             for value, number in zip(values, plain)]
    example = max((part.text.strip() for part in used[:50] if chosen and chosen in part.digits), key=len, default="")
    bracketed = _cells([part for part in used if part.minus == "()"])
    return Numbers(found, sum(number is not None for number in found) / present, unit, chosen, example, doubt, dict(converted), mixed, bracketed,
                   by_size, _name_things(found, [part.text for part in used]), _others(values, found, gone))


def _others(values: Sequence[Any], found: Sequence[float | None], gone: Sequence[bool]) -> dict[str, int]:
    """What is there and no number, and how often."""
    return Counter(" ".join(str(value).split()) for value, number, missing in zip(values, found, gone) if number is None and not missing)


def _mark(texts: Sequence[_Text], given: str, likely: str, money: bool) -> tuple[str, tuple[str, float, float] | None, bool]:
    """The decimal mark of a column, a value that could mean something else when nothing in it decides, and whether only
    the size of the numbers does."""
    points = [part for part in texts if part.comma is None]  # which can only be read with a point before the decimals
    commas = [part for part in texts if part.point is None]
    unsure = [part for part in texts if part.open]
    chosen, clear = (".", points) if _cells(points) > _cells(commas) else (",", commas)
    usual = [part for part in clear if chosen == "." or not re.search(r",\d{4}", part.digits)]  # 13,5000 may be 13,500 with a slip
    share = _cells(usual) / max(1, _cells([*clear, *unsure]))
    decided = _cells(points) != _cells(commas) and (bool(usual) or _cells(clear) >= _cells(unsure))
    if decided and (share > 1 - ENOUGH or not usual or any(part.digits[0] == "0" for part in clear)):
        return chosen, None, False
    separators = {re.sub(r"\d", "", part.digits) for part in unsure}
    comma = separators == {","}
    thousands = "." if comma else ","  # what stands before the decimals when the separator does not
    by_size = len(separators) == 1 and given in ("", thousands) and _groups(texts, unsure, comma)
    if by_size and likely in ("", thousands):
        return thousands, None, True  # and what seemed to decide was a slip: 1,1024 among 9,739 and 703
    if not by_size and (decided or not unsure or given):
        return chosen if decided else given if unsure else "", None, False
    amounts = money and len(separators) == 1  # which mostly have two decimals, or none; but 1,759 € is the price of a litre
    chosen = thousands if by_size or (amounts and not likely) else likely or "."
    first = unsure[0]
    readings = (first.comma or 0.0, first.point or 0.0)
    return chosen, (first.text.strip(), *(readings if chosen == "," else readings[::-1])), by_size


def _cells(texts: Sequence[_Text]) -> int:
    return sum(part.cells for part in texts)


def _groups(texts: Sequence[_Text], unsure: Sequence[_Text], comma: bool) -> bool:
    """Whether the separator surely stands between thousands, because of the numbers without one: 950 next to 1.200 is
    no 950.000. They have to be far larger than the others would be with decimals: 2 next to 1,819 can be both."""
    decimal = max(abs((part.comma if comma else part.point) or 0.0) for part in unsure)
    far = [number for part in texts if part.digits.isdigit() and (number := abs(part.point or 0.0)) >= max(100, 20 * decimal)]
    rounded = any(part.digits.endswith("0") for part in unsure)
    return bool(far) and ((rounded and (comma or max(far) < 1000)) or (comma and max(len(unsure), len(far)) > 2))
