"""Command line interface: ``brillq-digest table`` and ``brillq-digest series``."""

from __future__ import annotations

import argparse
import json
import math
import sys
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any

from . import __version__
from ._console import echo, report_option, run_cli, save_report
from .changes import SENSITIVITY
from .load import datetimes, day_order, decode, parse_text, read_columns
from .notation import Numbers
from .series import LEAST, numeric_columns, profile_series, render_series, render_several
from .table import profile_table, render_table
from .tokens import BudgetWarning, TokenCounter, overrun, token_counter


def _plain(value: Any) -> Any:
    """The value as JSON can hold it: no datetimes, and null for what is not a number."""
    if isinstance(value, dict):
        return {key: _plain(v) for key, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _read(file: str) -> str:
    if file != "-":
        return decode(Path(file).read_bytes())
    stream = getattr(sys.stdin, "buffer", None)
    return decode(stream.read()) if stream is not None else sys.stdin.read()


def _common_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--tokens", default="estimate", metavar="HOW",
                        help="how to count tokens: estimate (default); digits, an estimate for models that read every digit as a token, such as "
                             "Gemma, Qwen and Mistral; an encoding or a model that tiktoken knows (o200k_base, gpt-4o); or the path of a tokenizer.json")
    group = parser.add_argument_group("for columns that can be read either way")
    group.add_argument("--decimal", choices=(".", ","), help="the mark before the decimals in numbers such as 1.234")
    order = group.add_mutually_exclusive_group()
    order.add_argument("--day-first", action="store_true", default=None, help="in dates such as 01/02/2026")
    order.add_argument("--month-first", action="store_false", dest="day_first", help="the same, the other way round")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="brillq-digest",
        description="Describe a table or time series compactly and exactly, for a language model.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    report_option(sub.add_parser("demo", help="a short tour on built-in sample data, no setup needed"))
    table = sub.add_parser("table", help="describe a table in CSV or JSON")
    table.add_argument("file", help="CSV, JSON or JSON Lines file, or - for stdin")
    table.add_argument("--budget", type=int, default=800, help="tokens at most, names included (default 800)")
    table.add_argument("--json", action="store_true", help="print the full profile as JSON")
    _common_options(table)
    report_option(table)
    series = sub.add_parser("series", help="describe columns of a table as time series")
    series.add_argument("file", help="CSV, JSON or JSON Lines file, or - for stdin")
    series.add_argument("--time", dest="time_column", help="time column (default: none, use row order)")
    series.add_argument("--value", action="append", dest="values", help="value column (repeat; default: all numeric)")
    series.add_argument("--budget", type=int, default=800, help="tokens at most for all of them together, names included (default 800)")
    series.add_argument("--sensitivity", choices=tuple(SENSITIVITY), default="normal",
                        help="how small a lasting change of level or trend may be to be told (default normal)")
    series.add_argument("--json", action="store_true", help="print the full profiles as JSON")
    _common_options(series)
    report_option(series)
    return parser


def _series_report(args: argparse.Namespace, counter: TokenCounter, numbers: dict[str, Numbers], times: list[Any] | None,
                   profiles: list[dict[str, Any]]) -> None:
    from . import visual

    share = max(LEAST, args.budget // max(1, len(profiles)))
    items = [(profile, numbers[profile["name"]].finite, times, render_series(profile, share, tokens=counter))
             for profile in profiles if profile.get("points")]
    if not items:
        raise ValueError("no numeric column to draw")
    save_report(args.report, visual.draw_series(*items[0], counter), visual.report_series(items, counter))


def _print(digest: str, budget: int, counter: TokenCounter) -> int:
    """The digest on the output. Exit code 1 and a message say that not even the shortest one fits the budget."""
    echo(digest)
    problem = overrun(digest, budget, counter)
    if problem:
        echo(f"brillq-digest: {problem}", file=sys.stderr)
    return 1 if problem else 0


def _main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", BudgetWarning)  # said in one line instead
        return _digest(args)


def _digest(args: argparse.Namespace) -> int:
    counter, text = token_counter(args.tokens), _read(args.file)
    columns = parse_text(text)
    name = "stdin" if args.file == "-" else Path(args.file).name
    if args.command == "table":
        profile = profile_table(columns, decimal=args.decimal, day_first=args.day_first)
        digest = render_table(profile, args.budget, name, tokens=counter)
        if args.report:
            from . import visual

            shown = (profile, digest, counter.count(text), name, counter)
            save_report(args.report, visual.draw_table(*shown), visual.report_table(*shown))
        if not args.json:
            return _print(digest, args.budget, counter)
        echo(json.dumps(_plain(profile), indent=2))
        return 0
    for wanted in (*([args.time_column] if args.time_column else []), *(args.values or [])):
        if wanted not in columns:
            raise ValueError(f"no column {wanted!r}; the columns are {', '.join(columns)}")
    numbers, order = read_columns(columns, args.decimal), day_order(columns) if args.day_first is None else args.day_first
    numeric, rest = numeric_columns(columns, numbers, args.time_column)
    values, others = (args.values, []) if args.values else (numeric, rest)
    times = columns[args.time_column] if args.time_column else None
    profiles = [profile_series(numbers[v], times, name=v, sensitivity=args.sensitivity, day_first=order) for v in values]
    if args.report:
        _series_report(args, counter, numbers, None if times is None else datetimes(times, order)[0], profiles)
    code = 0
    if not args.json:
        code = _print(render_several(profiles, args.budget, columns, others=others, tokens=counter), args.budget, counter)
    else:
        echo(json.dumps(_plain(profiles), indent=2))
        if others:
            echo(f"brillq-digest: not numeric: {', '.join(others)}", file=sys.stderr)
    dated = next((name for name in rest if len(name) < 200 and datetimes(columns[name][:50], order)[1] > 0.9), None)
    if times is None and dated is not None:
        echo(f'brillq-digest: "{dated}" holds dates; add --time "{dated}" and the digest says when things happened', file=sys.stderr)
    return code


def main(argv: list[str] | None = None) -> int:
    """Entry point: welcome screen without arguments, the demo, and messages instead of tracebacks."""
    from . import demo

    return run_cli(_main, "brillq-digest", argv, intro=demo.intro, demo=demo.run)
