"""The picture and the report of a digest: the data as it is, with what the digest says about it written on top."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import pairwise
from typing import Any

from ._stage import Stage, cell, grid, listing, page, section, text_width, wrap
from .load import datetimes, numbers, timestamp
from .notation import is_missing
from .series import _label, pace_of
from .stats import fmt, mean, quantile
from .tokens import ESTIMATE, TokenCounter


def _times(raw: int, digest: int) -> str:
    ratio = raw / max(1, digest)
    return f"{ratio:,.0f} times" if ratio >= 1.95 else "not"


def _ordered(values: Sequence[Any], times: Sequence[Any] | None) -> list[tuple[str, float]]:
    """The points of the series in time order, with the labels the digest uses."""
    parsed, _ = numbers(list(values))
    if times is None:
        return [(_label(None, i), v) for i, v in enumerate(parsed) if v is not None]
    pairs = [(m, v) for m, v in zip(datetimes(list(times))[0], parsed) if m is not None and v is not None]
    pairs.sort(key=lambda p: timestamp(p[0]))
    return [(_label(m, i), v) for i, (m, v) in enumerate(pairs)]


def _thin(points: Sequence[float], limit: int = 640) -> list[tuple[int, float]]:
    """Few enough points to draw, keeping the lowest and highest of every stretch."""
    if len(points) <= limit:
        return list(enumerate(points))
    size = len(points) / (limit / 2)
    out: list[tuple[int, float]] = []
    for part in range(limit // 2):
        first, last = int(part * size), max(int(part * size) + 1, int((part + 1) * size))
        stretch = range(first, min(last, len(points)))
        picks = {min(stretch, key=lambda i: points[i]), max(stretch, key=lambda i: points[i])}
        out += [(i, points[i]) for i in sorted(picks)]
    return out


def _sizes(stage: Stage, y: float, raw: int, digest: int, counter: TokenCounter) -> None:
    """How many tokens the model has to read, before and after, at the same scale."""
    whole = 740.0
    part = max(3.0, whole * digest / max(raw, digest))
    for number, (name, length, colour, tokens) in enumerate((("the raw data", whole, "faint", raw), ("the digest", part, "gold", digest))):
        line = y + number * 32
        stage.text(60, line + 5, name, 16, at=2)
        stage.area([(200, line - 9), (200 + length, line - 9), (200 + length, line + 9), (200, line + 9)], colour, 2.1 + number * 0.2)
        stage.text(212 + length, line + 5, counter.told(tokens), 15, "mono", "soft", at=2.2)


def draw_series(profile: Mapping[str, Any], values: Sequence[Any], times: Sequence[Any] | None, digest: str,
                counter: TokenCounter = ESTIMATE) -> Stage:
    """Draw the series and mark on it the lasting changes, anomalies, trend and rhythm that the digest reports."""
    points = _ordered(values, times)
    given = map(str, values) if times is None else (f"{time},{value}" for time, value in zip(times, values))
    raw, size = counter.count("\n".join(given)), counter.count(digest)
    marked = counter.told(size)
    verdict = f"{len(points):,} points told in {marked}."
    stage = Stage(1200, 690, f"brillQ Digest: {verdict}", "The series, with the findings of the digest written on it.")
    top = stage.heading("Digest", verdict, marked, str(profile.get("name", ""))) + 46
    left, right, floor = 60.0, 1140.0, 548.0
    if not points:
        stage.note(60, top + 40, "no numbers to draw", 30)
        return stage
    ys = [v for _, v in points]
    low, high = min(ys), max(ys)
    spread = (high - low) or 1.0

    def at(index: float, value: float) -> tuple[float, float]:
        return left + (right - left) * index / max(1, len(ys) - 1), floor - (floor - top - 26) * (value - low) / spread

    stage.line((left, floor + 10), (right, floor + 10), "ink", 2, 0.2, twice=True)
    stage.text(left, floor + 32, points[0][0], 14, "mono", "soft", at=0.3)
    stage.text(right, floor + 32, points[-1][0], 14, "mono", "soft", "end", at=0.3)
    stage.curve([at(i, v) for i, v in _thin(ys)], "soft", 1.3, 0.4, 1.8)
    where = {label: i for i, (label, _) in enumerate(points)}
    busy: list[tuple[float, float]] = []

    def place(x: float, y: float, words: str, size: float, moment: float, colour: str = "ink") -> None:
        """Write a note near a spot, moved away from the edges and from other notes."""
        half = text_width(words, size, "hand") / 2
        x = max(left + half, min(right - half, x))
        while any(abs(x - bx) < half + 150 and abs(y - by) < 26 for bx, by in busy):
            y += 27
        busy.append((x, y))
        stage.note(x, y, words, size, colour, moment, -2, "middle")

    changes = profile.get("changes", [])
    if changes:
        level_of = mean if profile.get("season") else (lambda some: quantile(sorted(some), 0.5))
        bends = {c["index"] for c in changes if c["kind"] == "trend"}
        for first, last in pairwise([0, *(c["index"] for c in changes), len(ys)]):
            third = max(1, (last - first) // 3) if bends & {first, last} else last - first
            (a, left_level), (b, right_level) = ((middle, level_of(ys[i:j])) for i, j, middle in (
                (first, first + third, first + third / 2), (last - third, last, last - third / 2)))
            slope = (right_level - left_level) / (b - a) if b > a else 0.0  # through the middles of its first and last third
            ends = [at(i, min(max(left_level + slope * (i - a), low), high)) for i in (first, last - 1)]
            stage.line(ends[0], ends[1], "gold", 4.5, 1.6, 0.6)
        pace, days = pace_of(profile)
        for found in sorted(changes, key=lambda c: -c["strength"])[:3]:
            x, y = at(found["index"], max(ys[max(0, found["index"] - 1)], ys[found["index"]]))
            words = f"from {fmt(found['before'], profile['digits'])} to {fmt(found['after'], profile['digits'])}"
            if found["kind"] == "trend":
                words = f"from {fmt(found['before'] * days)} to {fmt(found['after'] * days)} per {pace}"
            else:
                _, y = at(0, min(max(found["before"], found["after"]), high))
            stage.line((x, floor + 6), (x, y - 40), "gold", 2.2, 1.9, dashed="5 6")
            place(x, y - 54, words, 27, 2.2, "goldtext")
    elif profile.get("trend") and profile["trend"]["direction"] != "flat":
        trend = profile["trend"]
        stage.line(at(0, trend["head_mean"]), at(len(ys) - 1, trend["tail_mean"]), "gold", 4.5, 1.6, 0.8)
        x, y = at(len(ys) * 0.5, max(trend["head_mean"], trend["tail_mean"]))
        place(x, y - 40, f"{trend['direction']}, {trend['change']:+.0%} from start to end", 27, 2.2, "goldtext")
    for found in profile.get("anomalies", [])[:3]:
        if found["at"] not in where:
            continue
        x, y = at(where[found["at"]], found["value"])
        stage.loop(x - 14, y - 14, 28, 28, "red", 2.4)
        words = f"{fmt(found['value'], profile['digits'])} {'at' if times is None else 'on'} {found['at']}"
        half = text_width(words, 27, "hand") / 2
        place(x + (half + 34 if x < 700 else -half - 34), y + 8, words, 27, 2.6, "red")
    season = profile.get("season")
    if season:
        name = f"every {season['name']}" if season.get("name") else f"every {season['period']} points"
        stage.note((left + right) / 2, floor + 38, f"the same rhythm {name}", 26, "ink", 2.8, -1, "middle")
    _sizes(stage, 620, raw, size, counter)
    return stage


def _with_unit(text: object, info: Mapping[str, Any]) -> str:
    return f"{text}, {info['unit']}" if info.get("unit") else str(text)


def draw_table(profile: Mapping[str, Any], digest: str, raw: int, name: str, counter: TokenCounter = ESTIMATE) -> Stage:
    """Draw every column as a small card with its distribution, as the digest describes it. ``raw`` is the
    number of tokens in the data itself."""
    columns, size = list(profile["columns"]), counter.count(digest)
    marked = counter.told(size)
    verdict = f"{profile['rows']:,} rows told in {marked}."
    shown = columns[:8]
    rows = max(1, (len(shown) + 3) // 4)
    notes = [f"{a} moves with {b}, r = {r:.2f}" if r > 0 else f"{a} falls as {b} rises, r = {r:.2f}" for a, b, r in profile.get("correlations", [])[:2]]
    stage = Stage(1200, 298 + 166 * rows + (44 if notes else 0), f"brillQ Digest: {verdict}", "Every column of the table with its distribution.")
    top = stage.heading("Digest", verdict, marked, name) + 28
    wide, tall, step = 246.0, 134.0, 278.0
    for number, info in enumerate(shown):
        x, y = 60 + step * (number % 4), top + 166 * (number // 4)
        at = 0.4 + number * 0.14
        stage.box(x, y, wide, tall, at=at)
        stage.text(x + 14, y + 25, _with_unit(info["name"], info), 16, at=at + 0.1, limit=wide - 28)
        _column(stage, info, x + 14, y + 36, wide - 28, tall - 46, at + 0.3)
    if len(columns) > len(shown):
        stage.text(1140, top - 12, f"and {len(columns) - len(shown)} more columns", 15, colour="soft", anchor="end", at=1.5)
    y = top + 166 * rows + 4
    if notes:
        for number, note in enumerate(notes):
            stage.note(60 + number * 540, y + 6, note, 27, "goldtext", 1.9 + number * 0.2, -1)
        y += 44
    _sizes(stage, y + 14, raw, size, counter)
    return stage


def _column(stage: Stage, info: Mapping[str, Any], x: float, y: float, wide: float, tall: float, at: float) -> None:
    kind = info["kind"]
    shares: list[tuple[str, float]] = []
    if kind == "categorical":
        shares = [(str(v), s) for v, s in info["top"][:4]]
    elif kind == "numeric" and info.get("values"):
        shares = [(fmt(v, info["digits"]), s) for v, s in info["values"][:4]]
    elif kind == "boolean":
        shares = [("yes", info["true_share"]), ("no", 1 - info["true_share"])]
    if shares:
        pitch = min(22.0, tall / len(shares))
        biggest = max(s for _, s in shares) or 1.0
        for number, (value, share) in enumerate(shares):
            line = y + pitch * (number + 0.5)
            stage.text(x, line + 4, value, 12.5, "mono", at=at, limit=78)
            length = max(2.0, (wide - 128) * share / biggest)
            stage.area([(x + 84, line - 6), (x + 84 + length, line - 6), (x + 84 + length, line + 6), (x + 84, line + 6)], "gold", at + 0.1)
            stage.text(x + wide, line + 4, f"{share:.0%}", 12.5, "mono", "soft", "end", at + 0.1)
        return
    if kind == "numeric":
        low, high = info["min"], info["max"]
        scale = (wide - 4) / ((high - low) or 1.0)
        middle = y + 34
        p25, p50, p75 = (x + 2 + (info[k] - low) * scale for k in ("p25", "median", "p75"))
        stage.line((x + 2, middle), (x + wide - 2, middle), "ink", 1.8, at)
        stage.box(p25, middle - 15, max(3.0, p75 - p25), 30, "ink", "gold", 1.6, at + 0.2)
        stage.line((p50, middle - 20), (p50, middle + 20), "ink", 3, at + 0.4)
        stage.text(x, middle + 42, fmt(low, info["digits"]), 12.5, "mono", "soft", at=at)
        stage.text(p50, middle + 42, fmt(info["median"], info["digits"]), 12.5, "mono", "ink", "middle", at)
        stage.text(x + wide, middle + 42, fmt(high, info["digits"]), 12.5, "mono", "soft", "end", at)
        return
    words = {"id": f"{info.get('distinct', 0):,} different ids", "empty": "nothing in it"}.get(kind, "")
    if kind == "datetime":
        stage.text(x, y + 28, f"{info['min']:%Y-%m-%d}", 14, "mono", at=at)
        stage.arrow((x + 88, y + 36), (x + 116, y + 46), "gold", at + 0.2, -0.3)
        stage.text(x + wide, y + 56, f"{info['max']:%Y-%m-%d}", 14, "mono", anchor="end", at=at)
        return
    if not words:
        words = f"{info.get('distinct', 0):,} different texts"
    for number, part in enumerate(wrap(words, wide, 25, "hand", 2)):
        stage.text(x, y + 34 + 24 * number, part, 25, "hand", "goldtext", at=at)


def report_series(items: Sequence[tuple[Mapping[str, Any], Sequence[Any], Sequence[Any] | None, str]], counter: TokenCounter = ESTIMATE) -> str:
    """The HTML report for one or more series: a picture each, then the text the model reads."""
    profile, values, times, digest = items[0]
    sections = []
    for number, (each, its_values, its_times, text) in enumerate(items):
        if number:
            sections.append(f'<div class="stage">{draw_series(each, its_values, its_times, text, counter).svg()}</div>')
        sections.append(section(f"What the model reads: {each['name']}", listing(text)))
    facts: list[tuple[str, object]] = [("Points", f"{profile['points']:,}"), (f"Tokens in the digest, {counter.how}", f"{counter.count(digest):,}")]
    if profile.get("points"):
        facts += [(what, fmt(profile[key], profile["digits"])) for what, key in (("Median", "median"), ("Lowest", "min"), ("Highest", "max"))]
    return page(draw_series(profile, values, times, digest, counter), facts, sections, "brillq-digest")


def report_table(profile: Mapping[str, Any], digest: str, raw: int, name: str, counter: TokenCounter = ESTIMATE) -> str:
    """The HTML report for a table: the picture, the text the model reads and every column in figures."""
    size = counter.count(digest)
    facts = [("Rows", f"{profile['rows']:,}"), ("Columns", len(profile["columns"])), (f"Tokens in the raw data, {counter.how}", f"{raw:,}"),
             (f"Tokens in the digest, {counter.how}", f"{size:,}"), ("Smaller", _times(raw, size))]
    rows = []
    for info in profile["columns"]:
        numeric = info["kind"] == "numeric"
        rows.append([cell(info["name"], "code"), cell(_with_unit(info["kind"], info)), cell(f"{info['missing']:,}"), cell(f"{info.get('distinct', 0):,}"),
                     *(cell(fmt(info[k], info["digits"])) if numeric and not is_missing(info[k]) else "" for k in ("min", "median", "mean", "max"))])
    return page(draw_table(profile, digest, raw, name, counter), facts, [
        section("What the model reads", listing(digest)),
        section("Every column", grid(["Column", "Kind", "Missing", "Different values", "Lowest", "Median", "Mean", "Highest"], rows))], "brillq-digest")
