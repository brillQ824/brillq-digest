"""Loading tables from CSV, JSON, lists of rows, column dicts or data frames, and reading values."""

from __future__ import annotations

import codecs
import csv
import io
import itertools
import json
import re
import sys
import threading
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .notation import Numbers, is_missing, no_value, plain_number, read_numbers, unit_of

TRUE = {"true", "yes", "y", "t", "tak"}
_PAIRS = ({"yes", "no"}, {"y", "n"}, {"t", "f"}, {"tak", "nie"})
_CLOCK = r"(\d{1,2}):(\d\d)(?::(\d\d)(?:[.,](\d+))?)?\s*([ap]\.?m\.?)?\s*(z|utc|[+-]\d\d(?::?\d\d)?)?"
_DATE = re.compile(rf"(\d{{1,4}})([-./])(\d{{1,2}})\2(\d{{1,4}})(?:(?:t|,?\s+){_CLOCK})?", re.I)
_COMPACT = re.compile(r"(\d{4})(\d\d)(\d\d)(?:t?(\d\d):?(\d\d)(?::?(\d\d)(?:[.,](\d+))?)?(z|[+-]\d\d(?::?\d\d)?)?)?", re.I)
_MONTH = re.compile(r"((?:1[5-9]|2[0-2])\d\d)[-/](0[1-9]|1[0-2])")
_VISIBLE = re.compile(r"\S")
_WEEK = re.compile(r"(\d{4})-?W(\d\d)(?:-?(\d))?", re.I)
_JSON = re.compile(r"\s*(?:\[\s*[\[{]|\{\s*[\"}])")  # no header of a CSV file begins like this
_DAY_MONTH = re.compile(r"(\d{1,2})([-/])(\d{1,2})\2\d{4}\b")
_DAY = re.compile(r"\s*((?:19|20)\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?:(?:[01]\d|2[0-3])[0-5]\d(?:[0-5]\d)?)?)(?:\.0)?\s*")
_SEP = re.compile(r'"?sep=(.)"?[,;\t|]*\n', re.I)  # tells Excel how to split the file
_FIELDS = threading.Lock()  # how long a field may be is a setting of the whole process
MOST_CELLS = 5_000_000  # of a table that holds hardly anything
NUMBERED = "The first line holds values, not names: the columns are numbered."
COULD_BE_VALUES = "The first line is read as the names, and could be values."

Columns = dict[str, list[Any]]
Field = tuple[Any, ...]  # the keys that lead to a value: ("customer", "city")


class Table(Columns):
    """Columns by name, and what the data says outside of its rows: ``beside`` holds the fields that an answer in
    JSON has next to its one list of rows, ``comment`` the lines that stand above the header of a CSV file,
    ``units`` the line of units below it and ``remark`` what to say when the names are none or could be values."""

    def __init__(self, columns: Columns, *, beside: Mapping[str, Any] | None = None, comment: str = "",
                 units: Mapping[str, str] | None = None, delimiter: str = "", remark: str = "") -> None:
        super().__init__(columns)
        self.beside, self.comment, self.units, self.delimiter = dict(beside or {}), comment, dict(units or {}), delimiter
        self.remark = remark


def load_table(data: Any, *, delimiter: str | None = None) -> Columns:
    """Columns from a CSV or JSON path or text, rows (list of dicts or lists), a column dict, or a data frame.
    Every value is kept: columns whose names would be the same get distinct ones."""
    if isinstance(data, Table):
        return data
    if hasattr(data, "to_pydict") and hasattr(data, "column_names"):  # Arrow
        return _distinct((name, data.column(at).to_pylist()) for at, name in enumerate(data.column_names))
    if hasattr(data, "get_columns"):  # Polars
        return _distinct((column.name, column.to_list()) for column in data.get_columns())
    if hasattr(data, "to_dict") and hasattr(data, "columns"):
        if hasattr(data, "iloc"):  # pandas: to_dict would keep one of two columns with the same name
            return _distinct((name, data.iloc[:, at].tolist()) for at, name in enumerate(data.columns))
        return _distinct((name, list(values)) for name, values in data.to_dict("list").items())
    if isinstance(data, Mapping):
        if not any(_is_column(value) for value in data.values()):
            return _from_objects([data])
        return _distinct((name, list(value) if _is_column(value) else [_cell(value)]) for name, value in data.items())
    if isinstance(data, Path) or (isinstance(data, str) and _is_path(data)):
        return parse_text(decode(Path(data).read_bytes()), delimiter)
    if hasattr(data, "read"):  # an open file
        data = data.read()
    if isinstance(data, (str, bytes, bytearray)):
        return parse_text(data if isinstance(data, str) else decode(bytes(data)), delimiter)
    rows = list(data)
    if not rows:
        return {}
    if all(isinstance(row, Mapping) for row in rows):
        return _from_objects(rows)
    if all(isinstance(row, (list, tuple)) for row in rows):
        return _from_lists(rows)
    if any(isinstance(row, (Mapping, list, tuple)) for row in rows):
        raise ValueError("the rows are neither all objects nor all lists")
    return {"value": rows}


def _is_column(value: Any) -> bool:
    return isinstance(value, Iterable) and not isinstance(value, (str, bytes, Mapping))


def _distinct(columns: Iterable[tuple[Any, list[Any]]]) -> Columns:
    """Columns under distinct names: of several with the same name, the second gets _2."""
    given = [(".".join(map(str, name)) if isinstance(name, tuple) else str(name), values) for name, values in columns]
    free = _free_names({name for name, _ in given})
    found: Columns = {}
    for name, values in given:
        found[free(name) if name in found else name] = values
    return found


def _free_names(taken: set[str]) -> Callable[[str], str]:
    """Gives a name that no column has yet, by a number at the end."""
    last: dict[str, int] = {}  # where the search for the next number goes on

    def free(name: str) -> str:
        number = last.get(name, 1) + 1
        while f"{name}_{number}" in taken:
            number += 1
        last[name] = number
        taken.add(f"{name}_{number}")
        return f"{name}_{number}"

    return free


def _from_objects(rows: Sequence[Mapping[Any, Any]]) -> Columns:
    """Columns of a list of objects. Fields of objects inside them get names such as ``customer.city``."""
    try:
        flat = [_fields(row) for row in rows]
    except RecursionError:
        raise ValueError("the objects are nested too deeply") from None
    fields = dict.fromkeys(field for row in flat for field in row)
    check_size(len(flat), len(fields), sum(map(len, flat)))
    inner = {field[:depth] for field in fields for depth in range(1, len(field))}
    for field in inner & fields.keys():  # {} in some rows and an object with fields in others holds no value
        if all(row.get(field) in (None, "{}") for row in flat):
            del fields[field]
    return {name: [row.get(field) for row in flat] for field, name in _field_names(fields).items()}


def check_size(rows: int, columns: int, cells: int) -> None:
    """Rows that each have columns of their own would fill the memory with empty cells."""
    if rows * columns > MOST_CELLS and cells < rows * columns / 200:
        raise ValueError(f"this is no table: {rows:,} rows x {columns:,} columns, and not even 1 cell in 200 holds a value")


def _from_lists(rows: Sequence[Sequence[Any]], **about: Any) -> Table:
    """Columns of rows whose first one holds their names, unless it holds values as the others do."""
    bare = _without_names(rows)
    columns = _columns((), rows) if bare else _columns(rows[0], rows[1:])
    return Table(columns, remark=NUMBERED if bare else COULD_BE_VALUES if bare is None else "", **about)


def _without_names(rows: Sequence[Sequence[Any]]) -> bool | None:
    """Whether the first row holds values: numbers above numbers and dates above dates, where names would be words.
    None when it can be both, as 1, 2, 5 or 0.25, 0.5, 0.75. Words above words tell nothing, and are names."""
    first, below = rows[0], rows[1:51]
    if not any(isinstance(cell, str) for cell in first):
        return True
    found: list[float] = []
    for at, cell in enumerate(first[:200]):
        column = [row[at] for row in below if at < len(row) and not is_missing(row[at])]
        if is_missing(cell):
            if column:
                return False
            continue
        number, dated = read_numbers([cell]).values[0], datetimes([cell])[1] == 1
        others, like = [value for value in read_numbers(column).values if value is not None], datetimes(column or [cell])[1] >= 0.5
        if like != dated or (column and (2 * len(others) >= len(column)) != (number is not None)):
            return False
        if dated:
            return True
        if number is not None:
            if 1900 <= number <= 2100 and number.is_integer() and others and not 1900 <= sorted(others)[len(others) // 2] <= 2100:
                return False  # a year above numbers that are none
            found.append(number)
    if not found:
        return False
    steps = {round(after - before, 9) for before, after in itertools.pairwise(found)}
    could = min(steps, default=1) > 0 and (all(number.is_integer() for number in found) or (len(found) > 2 and len(steps) == 1))
    return None if could and all(isinstance(cell, str) for cell in first) else True


def _fields(row: Mapping[Any, Any], above: Field = ()) -> dict[Field, Any]:
    fields: dict[Field, Any] = {}
    for key, value in row.items():
        if isinstance(value, Mapping) and value:
            fields |= _fields(value, (*above, key))
        else:
            fields[(*above, key)] = _cell(value)
    return fields


def _field_names(fields: Iterable[Field]) -> dict[Field, str]:
    """A distinct name for every field, in the order of the data. The city inside a customer is ``customer.city``.
    When there is also a field that is itself called ``customer.city``, that one is written with quotation marks,
    ``"customer.city"``, whichever comes first."""
    sharing: dict[str, list[Field]] = {}
    for field in fields:
        sharing.setdefault(".".join(map(str, field)), []).append(field)
    free, given = _free_names(set(sharing)), set[str]()
    names: dict[Field, str] = {}
    for plain, same in sharing.items():
        same.sort(key=lambda field: (-len(field), [(type(key).__name__, str(key)) for key in field]))
        for at, field in enumerate(same):
            marked = ".".join(json.dumps(str(key), ensure_ascii=False) if "." in str(key) else str(key) for key in field)
            name = marked if len(same) > 1 else plain
            names[field] = free(name) if name in given or (at and name in sharing) else name
            given.add(names[field])
    return names


def _is_path(text: str) -> bool:
    """Whether a string names a file. One line without a delimiter can be nothing else."""
    if "\n" in text or "\r" in text or not text.strip():
        return False
    try:
        if Path(text).is_file():
            return True
    except (OSError, ValueError):  # too long, or characters no file name can have
        return False
    if text.lstrip().startswith(("[", "{")):
        return False
    return not re.search(r"[,;\t|]", text) or text.lower().endswith((".csv", ".tsv", ".txt", ".json", ".jsonl"))


def decode(data: bytes) -> str:
    """UTF-8 text, or UTF-16 when the byte order mark says so (the "Unicode text" of spreadsheets)."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16")
    return data.decode("utf-8-sig")


def parse_text(text: str, delimiter: str | None = None) -> Columns:
    """Columns of a text in CSV, JSON or JSON Lines. A delimiter says that it is CSV."""
    text = text.lstrip("\ufeff")
    if delimiter is None and text.lstrip().startswith(("[", "{")):
        try:
            return _json_columns(_json_values(text))
        except json.JSONDecodeError as error:
            if _JSON.match(text):
                raise ValueError(f"the text begins like JSON but is not valid JSON: {error}") from None
        except RecursionError:
            raise ValueError("the JSON text is nested too deeply") from None
    return parse_csv(text, delimiter)


def _json_values(text: str) -> list[Any]:
    """The JSON values of a text one after the other: a single document, or JSON Lines."""
    decoder, values, begin = json.JSONDecoder(object_pairs_hook=_object), [], _VISIBLE.search(text)
    while begin:
        value, end = decoder.raw_decode(text, begin.start())
        values.append(value)
        begin = _VISIBLE.search(text, end)
    return values


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """An object of a JSON text. A name that it gives to several fields gets a number from the second on."""
    fields = dict(pairs)
    return fields if len(fields) == len(pairs) else _distinct(pairs)


def _json_columns(values: list[Any]) -> Columns:
    """Columns of a list of objects, lists or values, of an object of columns, or of the one list of objects in an object."""
    rows: Any = values if len(values) > 1 else values[0]
    if isinstance(rows, dict):
        lists = {name: value for name, value in rows.items() if isinstance(value, list)}
        filled = {name: value for name, value in lists.items() if value}
        tables = [name for name, value in filled.items() if all(isinstance(row, dict) for row in value)]
        if len(tables) > 1:
            raise ValueError(f"the JSON object holds several tables ({', '.join(tables)}); give one of them")
        if lists and not tables and len(lists) == len(rows) and len({len(value) for value in filled.values()}) < 2:
            return {name: [_cell(value) for value in column] for name, column in lists.items()}  # some can be empty
        if tables:
            around = _from_objects([{name: value for name, value in rows.items() if name != tables[0]}])
            said = {name: value for name, (value,) in around.items() if not is_missing(value) and value not in ("[]", "{}")}
            return Table(_from_objects(lists[tables[0]]), beside=said)
        rows = [rows]
    if len(values) > 1 and all(isinstance(page, list) and all(isinstance(row, dict) for row in page) for page in rows):
        rows = [row for page in rows for row in page]  # answers of an API, page after page
    if all(isinstance(row, dict) for row in rows):
        return _from_objects(rows)
    if all(isinstance(row, list) for row in rows):
        return _from_lists([[_cell(value) for value in row] for row in rows])
    if any(isinstance(row, (dict, list)) for row in rows):
        raise ValueError("the JSON text is no table: its rows are neither all objects nor all lists")
    return {"value": rows}


def _cell(value: Any) -> Any:
    return json.dumps(value, ensure_ascii=False, default=str) if isinstance(value, (dict, list)) else value


def _above_header(text: str, delimiter: str | None) -> int:
    """Where the header begins below its comments, which are lines that start with #. The last of them is the
    header itself when it has as many fields as the line below."""
    start = above = 0
    while text.startswith(("#", "\n"), start):
        above, start = start if text[start] == "#" else above, text.find("\n", start) + 1 or len(text)
    comment, below = text[above:start].partition("\n")[0], text[start:].partition("\n")[0]
    marks = [mark for mark in delimiter or ",;\t|" if mark in below]
    if not comment or not marks:
        return 0
    if comment[1:2] in marks and comment.strip("# " + "".join(marks)):  # the first column is called #
        return above
    if any(comment.count(mark) == below.count(mark) for mark in marks) and (
            comment[1:2] != " " or any(plain_number(field) is not None for field in re.split(r"[,;\t|]", below))):
        return above
    return start


def _delimiter(text: str) -> str:
    """The delimiter that splits the header and splits the rows after it into as many fields. A header
    that none of them splits means one column, whose values may hold a comma. Where commas do it no better than another
    one, they stand in the numbers."""
    sample = text[:20000]
    best = (0.0, 0, "\x1f")
    for candidate in ";\t|,":
        rows = [row for row in csv.reader(io.StringIO(sample), delimiter=candidate, skipinitialspace=True) if row]
        if len(sample) < len(text) and len(rows) > 1:
            rows.pop()  # cut in the middle
        fields = len(rows[0]) if rows else 0
        if fields > 1:
            share = sum(1 for row in rows if len(row) == fields) / len(rows)
            if share > best[0] or ((share, fields) > best[:2] and candidate != ","):
                best = (share, fields, candidate)
    return best[2]


def _below_titles(text: str, delimiter: str | None) -> tuple[int, str | None]:
    """Where the header begins below the title of an exported table, and the delimiter. Lines are a title when they hold
    fewer cells than those below, which begin with names above columns of numbers or dates, or after an empty line."""
    lines = text[:20000].split("\n")[:None if len(text) <= 20000 else -1]
    best: tuple[int, bool, int, str | None] = (0, True, 0, delimiter)  # how many such columns, whether they begin in the first line
    for mark in delimiter or ",;\t|":
        reader, rows, starts = csv.reader([line + "\n" for line in lines], delimiter=mark, skipinitialspace=True), [], [0]
        for row in itertools.islice(reader, 100):
            rows.append(["" if is_missing(cell) else cell.strip() for cell in row])
            starts.append(reader.line_num)
        filled = [max((at for at, cell in enumerate(row, 1) if cell), default=0) for row in rows]
        usual = max(Counter(filled).items(), key=lambda item: (item[1], item[0]), default=(0, 0))[0]
        head = next((at for at, cells in enumerate(filled) if cells >= usual), 0)
        body = [row for row, cells in zip(rows[head + 1:], filled[head + 1:]) if cells]
        if usual < 2 or len(body) < 2 or sum(len(row) >= usual for row in body) < 0.9 * len(body):
            continue
        names = rows[head][:filled[head]]
        if all(names) and _without_names([names, *body]) is False:
            columns = [[row[at] for row in body if at < len(row)] for at in range(len(names))]
            typed = sum(read_numbers(column).numeric or datetimes(column)[1] >= 0.95 for column in columns)
            typed = typed or int(not all(line.strip(f" {mark}") for line in lines[:starts[head] + 1]))
            best = max(best, (typed, not head, sum(len(line) + 1 for line in lines[:starts[head]]), mark), key=lambda found: found[:2])
    return (0, delimiter) if best[1] else best[2:]


@contextmanager
def _long_fields(text: str) -> Iterator[None]:
    """Long texts are data, not an error."""
    with _FIELDS:
        limit = csv.field_size_limit()
        csv.field_size_limit(max(limit, min(len(text) + 1, sys.maxsize, 2**31 - 1)))
        try:
            yield
        finally:
            csv.field_size_limit(limit)


def parse_csv(text: str, delimiter: str | None = None) -> Columns:
    """Columns of a CSV text; the delimiter is found when it is not given."""
    whole = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    told = _SEP.match(whole)
    top, delimiter = (told.end(), delimiter or told[1]) if told else (0, delimiter)
    begin = top + _above_header(whole[top:], delimiter)
    with _long_fields(whole):
        below, delimiter = _below_titles(whole[begin:], delimiter)
        begin += below
        text = whole[begin:]
        delimiter = delimiter or _delimiter(text)
        rows = [row for row in csv.reader(io.StringIO(text), delimiter=delimiter, skipinitialspace=True) if row]
        if rows and len(rows[0]) > 1:  # a line of spaces is an empty line too
            rows = [row for row in rows if len(row) > 1 or row[0].strip()]
        if rows and "\n" in rows[-1][-1]:
            _check_quotes(text, delimiter, rows[-1][-1], whole.count("\n", 0, begin))
    comment = "; ".join(filter(None, (line.strip("# \t" + delimiter).rstrip(".") for line in whole[top:begin].split("\n"))))
    columns = _from_lists(rows) if rows else Table({})
    units = _units(columns)
    return Table({name: values[1:] for name, values in columns.items()} if units else columns, comment=comment, units=units,
                 delimiter=delimiter, remark=columns.remark)


def _units(columns: Columns) -> dict[str, str]:
    """The units in the first row, as the files of measuring devices have them below the header: every cell of it
    holds a unit, or nothing, and below the units stand numbers. One letter alone, as A below "grade", is a value."""
    first = {name: values[0] for name, values in columns.items() if len(values) > 2}
    units = {name: unit for name, cell in first.items() if (unit := unit_of(cell))}
    fine = (len(columns) > 1 or len("".join(units.values())) > 1) and all(name in units or no_value(cell) for name, cell in first.items())
    numeric = [name for name in units if units[name] != "UTC"] if fine else []
    return units if numeric and all(read_numbers(columns[name][1:]).numeric for name in numeric) else {}


def _check_quotes(text: str, delimiter: str, last: str, above: int) -> None:
    """A quotation mark that is never closed would swallow the rest of the file."""
    try:
        for _ in csv.reader(io.StringIO(text), delimiter=delimiter, skipinitialspace=True, strict=True):
            pass
    except csv.Error as error:
        if "unexpected end of data" in str(error):
            line = above + text.count("\n") - last.count("\n") + 1
            raise ValueError(f"the quotation mark opened in line {line} is never closed") from None


def _columns(header: Sequence[Any], body: Iterable[Sequence[Any]]) -> Columns:
    """Columns under distinct names; values beyond the header get columns of their own. An empty list is no row."""
    rows = [row for row in body if len(row)]
    width = len(header)
    for row in rows:
        if len(row) > width and any(not is_missing(v) for v in row[width:]):
            width = len(row)
    check_size(len(rows), width, sum(map(len, rows)))
    names = ["" if name is None else str(name).strip() for name in header] + [""] * (width - len(header))
    return _distinct((name or f"column_{i + 1}", [row[i] if i < len(row) else None for row in rows])
                     for i, name in enumerate(names))


def numbers(values: Sequence[Any]) -> tuple[list[float | None], float]:
    """Values as finite floats (None when missing, infinite or not a number) and the share that parsed."""
    read = read_numbers(values)
    return read.finite, read.share


def read_columns(columns: Columns, decimal: str | None = None) -> dict[str, Numbers]:
    """The numbers of every column. ``decimal`` is the mark before the decimals ("." or ",") where a column leaves
    it open. Without it, such a column is read like the others of its table."""
    if decimal not in (None, ".", ","):
        raise ValueError(f"the decimal mark is '.' or ',', not {decimal!r}")
    likely = "," if getattr(columns, "delimiter", "") == ";" else ""  # which files have where the comma is the decimal mark
    found = {name: read_numbers(values, decimal or "", likely) for name, values in columns.items()}
    clear = [read for read in found.values() if read.mark and read.numeric and not read.doubt]
    marks = {read.mark for read in clear if not read.by_size} or {read.mark for read in clear}
    if len(marks) == 1:
        usual = marks.pop()
        for name, read in found.items():
            if read.doubt or (read.by_size and read.mark != usual):
                found[name] = read_numbers(columns[name], usual)
                if read.by_size and read.mark != usual:  # the table says one thing, and the size of the numbers another
                    found[name] = replace(found[name], doubt=next(
                        ((str(text).strip(), now, before) for text, now, before in zip(columns[name], found[name].values, read.values)
                         if now is not None and before is not None and now != before), None))
    if isinstance(columns, Table):
        found |= {name: replace(found[name], unit=unit) for name, unit in columns.units.items() if not found[name].unit}
    return found


def _moment(year: int, month: int, day: int, clock: Sequence[str | None]) -> datetime | None:
    hour, minute, second, fraction, half, zone = clock
    try:
        moment = datetime(year, month, day, int(hour or 0), int(minute or 0), int(second or 0),
                          int((fraction or "0")[:6].ljust(6, "0")))
        if half:
            if not 1 <= moment.hour <= 12:
                return None
            moment = moment.replace(hour=moment.hour % 12 + (12 if half.lower().startswith("p") else 0))
        if zone:
            digits = zone[1:].replace(":", "").ljust(4, "0") if zone[0] in "+-" else "0000"
            offset = timedelta(hours=int(digits[:2]), minutes=int(digits[2:]))
            moment = moment.replace(tzinfo=timezone(-offset if zone[0] == "-" else offset))
    except ValueError:
        return None
    return moment


def to_datetime(value: Any, day_first: bool = True) -> datetime | None:
    """A date or time in ISO or a common day and month order; ``day_first`` decides what 01/02/2024 is."""
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if is_missing(value) or isinstance(value, (int, float)):
        return None
    text = str(value).strip()
    if len(text) < 6 or not text[0].isdigit():
        return None
    if match := _DATE.fullmatch(text):
        first, separator, second, third, *clock = match.groups()
        if len(first) == 4 and len(third) <= 2:
            return _moment(int(first), int(second), int(third), clock)
        if len(first) > 2 or len(third) != 4:
            return None
        day, month = (first, second) if day_first or separator == "." else (second, first)
        return _moment(int(third), int(month), int(day), clock)
    if match := _MONTH.fullmatch(text):
        return datetime(int(match[1]), int(match[2]), 1)
    if match := _COMPACT.fullmatch(text):
        year, month, day, hour, minute, seconds, fraction, zone = match.groups()
        return _moment(int(year), int(month), int(day), (hour, minute, seconds, fraction, None, zone))
    if match := _WEEK.fullmatch(text):
        try:
            return datetime.fromisocalendar(int(match[1]), int(match[2]), int(match[3] or 1))
        except ValueError:
            return None
    return None


def _day_first(values: Iterable[Any]) -> bool | None:
    """The order of day and month in a column: what most of the values that leave no doubt say, None without any."""
    day = month = 0
    for value in values:
        match = _DAY_MONTH.match(value.strip()) if isinstance(value, str) else None
        if match:
            day += int(match[1]) > 12
            month += int(match[3]) > 12
    return day >= month if day or month else None


def day_order(columns: Columns) -> bool | None:
    """The order of day and month that the columns of a table agree on. True is the day first."""
    first = {name: next((value for value in values if not is_missing(value)), None) for name, values in columns.items()}
    found = {_day_first(columns[name]) for name, value in first.items() if isinstance(value, str) and _DAY_MONTH.match(value.strip())} - {None}
    return found.pop() if len(found) == 1 else None


def open_date(values: Iterable[Any]) -> tuple[str, str, str] | None:
    """A date of a column in which nothing tells the order of day and month: as it is written, as it is read, and
    what it can be too."""
    values = list(values)
    for value in values if _day_first(values) is None else ():
        if isinstance(value, str) and (match := _DAY_MONTH.match(value.strip())) and int(match[1]) != int(match[3]):
            read, other = to_datetime(value), to_datetime(value, day_first=False)
            return (value.strip(), label(read), label(other)) if read and other else None
    return None


def datetimes(values: Sequence[Any], day_first: bool | None = None) -> tuple[list[datetime | None], float]:
    """Values as datetimes, read with one order of day and month, and the share that parsed. ``day_first`` is the
    order when the values leave it open. Times with different offsets are given in UTC (a time without an offset
    counts as UTC)."""
    present = [v for v in values if not is_missing(v)]
    if not present:
        return [None] * len(values), 0.0
    order = next((found for found in (_day_first(present), day_first) if found is not None), True)
    known: dict[str, datetime | None] = {}
    parsed: list[datetime | None] = []
    for value in values:
        if isinstance(value, str):
            if value not in known:
                known[value] = to_datetime(value, order)
            parsed.append(known[value])
        else:
            parsed.append(None if is_missing(value) else to_datetime(value))
    share = sum(1 for m in parsed if m is not None) / len(present)
    if len({zone(m) for m in parsed if m is not None}) > 1:  # pytz has an object for each offset of a zone
        parsed = [None if m is None else (m.replace(tzinfo=timezone.utc) if m.tzinfo is None
                                          else m.astimezone(timezone.utc)) for m in parsed]
    return parsed, share


def timestamp(value: datetime) -> float:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.timestamp()


def label(moment: datetime) -> str:
    """The date, with as much of the time as is not zero."""
    text = moment.replace(tzinfo=None).isoformat(" ")
    if not (moment.hour or moment.minute or moment.second or moment.microsecond):
        return text[:10]
    return text.rstrip("0") if moment.microsecond else text if moment.second else text[:16]


def zone(moment: datetime) -> str:
    """" UTC+02:00", " Europe/Warsaw", or nothing for a time without a zone."""
    if moment.tzinfo is None:
        return ""
    return " " + str(getattr(moment.tzinfo, "key", None) or moment.tzinfo)


@dataclass
class Spacing:
    """How the times of sorted rows follow each other."""

    step: float  # seconds; the most common one, or the median when there is no regular step
    regular: bool
    positions: list[int]  # number of steps since the first time
    gaps: int
    gap_points: int
    repeated: int


def spacing(moments: Sequence[datetime]) -> Spacing | None:
    stamps = [timestamp(m) for m in moments]
    apart = [round(b - a, 6) for a, b in itertools.pairwise(stamps) if b > a]
    if not apart or not any(apart):
        return None
    step, count = Counter(d for d in apart if d).most_common(1)[0]
    middle = sorted(apart)[len(apart) // 2]
    if middle >= 28 * 86400 and (len({m.day for m in moments}) == 1
                                 or all((m + timedelta(days=1)).day == 1 for m in moments)):
        # months, quarters and years differ in length, so they are counted in the calendar
        months = [m.year * 12 + m.month for m in moments]
        unit, count = Counter(b - a for a, b in itertools.pairwise(months) if b > a).most_common(1)[0]
        positions = [round((m - months[0]) / unit) for m in months]
        regular = count >= 0.8 * len(apart)
    else:
        regular = count >= 0.8 * len(apart)
        step = step if regular else middle or step
        positions = [round((s - stamps[0]) / step) for s in stamps]
    holes = [b - a for a, b in itertools.pairwise(positions) if b - a > 1] if regular else []
    return Spacing(step, regular, positions, len(holes), sum(holes) - len(holes), len(stamps) - 1 - len(apart))


def booleans(values: Iterable[Any]) -> bool:
    """True when every present value says yes or no: true and false, or both words of a pair such as yes and no or Y
    and N. T and N may be day and night, and NO alone is Norway."""
    texts = set[str]()
    for value in values:
        if not is_missing(value):
            texts.add(str(value).strip().lower())
            if len(texts) > 2:
                return False
    return bool(texts) and (texts <= {"true", "false"} or texts in _PAIRS)


def written_days(values: Sequence[Any], numbers: Numbers) -> list[str | None] | None:
    """The values of a column in which every number is a day, written as 20250304 or with its time as 202503041530, for
    :func:`datetimes`. A population of 20,011,115 is none."""
    if not numbers.numeric or numbers.unit:
        return None
    days: list[str | None] = []
    for value, number in zip(values, numbers.values):
        day = None if number is None else _DAY.fullmatch(str(value))
        if number is not None and not day:
            return None
        days.append(day and day[1])
    return days if all(map(to_datetime, {day for day in days if day})) else None
