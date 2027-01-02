"""Profiling a table: one summary per column, relationships between columns, example rows."""

from __future__ import annotations

import itertools
import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from hashlib import blake2b
from typing import Any

from .load import (
    TRUE,
    Columns,
    Table,
    booleans,
    check_size,
    datetimes,
    day_order,
    label,
    load_table,
    open_date,
    read_columns,
    spacing,
    timestamp,
    written_days,
    zone,
)
from .notation import Numbers, is_missing, read_numbers
from .stats import (
    correlation,
    counted,
    digits_for,
    explained,
    fmt,
    longer_tail,
    mad,
    mean,
    pearson,
    quantile,
    standardized,
    std,
)
from .tokens import (
    ESTIMATE,
    NAME_TOKENS,
    Tokens,
    call,
    fitted,
    most_tokens,
    name_some,
    outside,
    shorten,
)

CATEGORY_LIMIT = 50


def _step_label(seconds: float) -> str:
    units = [(31536000, "year"), (2592000, "month"), (604800, "week"), (86400, "day"), (3600, "hour"), (60, "minute"), (1, "second")]
    for size, name in units:
        if seconds >= size * 0.95:
            count = seconds / size
            nearest = round(count)
            if nearest and abs(count - nearest) < (0.06 if size >= 2592000 else 0.01) * nearest:
                return name if nearest == 1 else f"{nearest} {name}s"
            return f"{count:.3g} {name}s"
    return f"{seconds:.3g} seconds"


def _numeric_summary(values: list[float]) -> dict[str, Any]:
    ordered = sorted(values)
    q1, q3 = quantile(ordered, 0.25), quantile(ordered, 0.75)
    iqr = q3 - q1
    low_fence, high_fence = q1 - 3 * iqr, q3 + 3 * iqr
    m = mean(values)
    med = quantile(ordered, 0.5)
    s = std(values)
    skew = "symmetric"
    if s > 0 and abs(m - med) > 0.2 * s:  # said only when the mean and the longer tail are on the same side
        skew = "unclear" if (m > med) != (longer_tail(values) > 0) else "right-skewed" if m > med else "left-skewed"
    return {
        "count": len(values),
        "digits": digits_for(ordered), "min": ordered[0], "p5": quantile(ordered, 0.05), "p25": q1, "median": med, "mean": m,
        "p75": q3, "p95": quantile(ordered, 0.95), "max": ordered[-1], "std": s,
        "zeros": sum(1 for v in values if v == 0), "negatives": sum(1 for v in values if v < 0),
        "outliers_low": sum(1 for v in values if v < low_fence) if iqr else 0,
        "outliers_high": sum(1 for v in values if v > high_fence) if iqr else 0,
        "high_fence": high_fence, "low_fence": low_fence,
        "highest": [v for v in ordered[:-4:-1] if v > high_fence] if iqr else [], "lowest": [v for v in ordered[:3] if v < low_fence] if iqr else [],
        "integer": all(float(v).is_integer() for v in values),
        "skew": skew,
        "mad": mad(ordered),
    }


def profile_column(name: str, raw: list[Any], numbers: Numbers | None = None, day_first: bool | None = None) -> dict[str, Any]:
    present = [v for v in raw if not is_missing(v)]
    distinct = len({str(v) for v in present})
    info: dict[str, Any] = {"name": name, "rows": len(raw), "missing": len(raw) - len(present), "distinct": distinct}
    numbers = numbers or read_numbers(raw)
    days = written_days(raw, numbers)
    if numbers.numeric and not days:
        read = [v for v in numbers.values if v is not None]
        values = [v for v in read if not math.isinf(v)]
        info["infinite"] = len(read) - len(values)
        info["bad"], info["bad_example"] = len(present) - len(read), _most_common(numbers.others)
        if not values:
            info["kind"] = "infinite"
            return info
        info |= {"kind": "numeric", "unit": numbers.unit, "converted": numbers.converted, "unclear": numbers.doubt, "two_ways": numbers.mixed,
                 "bracketed": numbers.bracketed}
        info.update(_numeric_summary(values))
        if distinct <= 6:
            info["values"] = [(value, count / len(values)) for value, count in sorted(Counter(values).items())]
        if info["integer"] and distinct == len(present) and len(present) > 20 and not numbers.unit:
            info["identifier"] = _may_be_names(values)
            if info["identifier"] == "surely":
                info["kind"] = "id"
        return info
    dates, share = datetimes(days or raw, day_first)
    if share >= 0.95:
        moments = sorted((d for d in dates if d is not None), key=timestamp)
        info["kind"] = "datetime"
        info["min"], info["max"] = moments[0], moments[-1]
        info["written_as"] = next(filter(None, days), "") if days else ""
        info["bad"], info["unclear"] = len(present) - len(moments), open_date(present) if day_first is None else None
        info["bad_example"] = _most_common(Counter(str(v) for v, d in zip(raw, dates) if d is None and not is_missing(v)))
        steps = spacing(moments) if len(moments) > 2 else None
        if steps:
            info["step_seconds"], info["regular"], info["gaps"] = steps.step, steps.regular, steps.gaps
        return info
    if booleans(present):
        yes = sum(1 for v in present if str(v).strip().lower() in TRUE)
        info["kind"] = "boolean"
        info["true_share"] = yes / len(present)
        return info
    texts = [str(v) for v in raw if not is_missing(v, among_words=True)]
    if not texts:
        return {"name": name, "rows": len(raw), "missing": len(raw), "kind": "empty"}
    counts = Counter(texts)
    distinct = len(counts)
    info["missing"], info["distinct"] = len(raw) - len(texts), distinct
    if distinct <= CATEGORY_LIMIT or distinct <= 0.05 * len(texts):
        info["kind"] = "categorical"
        info["top"] = [(value, n / len(texts)) for value, n in counts.most_common(8)]
        return info
    lengths = sorted(len(t) for t in texts)
    info["kind"] = "id" if distinct == len(texts) and lengths[-1] <= 64 and lengths[0] == lengths[-1] else "text"
    info["length_median"] = quantile(lengths, 0.5)
    info["length_max"] = lengths[-1]
    info["examples"] = [t[:60] for t, _ in counts.most_common(3)]
    info["number_share"] = numbers.share
    return info


def _most_common(texts: Mapping[str, int]) -> str:
    return max(texts, key=lambda text: texts[text], default="")


def _may_be_names(values: Sequence[float]) -> str:
    """Whether whole numbers that never repeat name the rows. Surely when they only go up, or when they stand in no
    order and so close to each other that some of as many measured ones would be equal. Perhaps when they are as close in
    some order, or all have the same number of digits, as customer numbers do."""
    up = sum(b > a for a, b in itertools.pairwise(values)) / (len(values) - 1)
    close = len(values) ** 2 >= 16 * (max(values) - min(values) + 1)
    if up == 1 or (close and 0.25 < up < 0.75):
        return "surely"
    return "perhaps" if close or (min(values) >= 1000 and len({len(f"{value:.0f}") for value in values}) == 1) else "no"


def _without_noise(numbers: Numbers) -> Numbers:
    """The numbers of a column, with 0.1 + 0.2 and 0.3 as one value: what differs after the thirteenth digit is rounding."""
    levels = {value for value in numbers.values if value is not None and not value.is_integer()}
    if len(levels) > 1000:
        return numbers
    plain = {value: float(f"{value:.13g}") for value in levels if not math.isinf(value)}
    if len(set(plain.values())) == len(plain):
        return numbers
    return replace(numbers, values=[value if value is None else plain.get(value, value) for value in numbers.values])


def _decimal_comma(numbers: Iterable[Numbers]) -> tuple[str, float] | None:
    """A number with a decimal comma as the table writes it, the one that shows most, and what it means."""
    written = [read.example for read in numbers if read.mark == "," and read.example and read.numeric and not read.doubt]
    example = max(written, key=len, default="")
    return (example, read_numbers([example], ",").values[0] or 0.0) if example else None


def profile_table(data: Any, *, max_correlations: int = 5, max_groups: int = 3, decimal: str | None = None,
                  day_first: bool | None = None) -> dict[str, Any]:
    """Machine-readable profile of a table. For columns that can be read either way, ``decimal`` is the mark before
    the decimals, "." or ",", and ``day_first`` the order in dates such as 01/02/2026."""
    columns: Columns = load_table(data)
    about = columns if isinstance(columns, Table) else Table({})
    said = {"beside": about.beside, "comment": about.comment, "remark": about.remark}
    if not columns:
        return {"rows": 0, "columns": [], **said}
    rows = max(len(v) for v in columns.values())
    check_size(rows, len(columns), sum(len(v) for v in columns.values()))
    numbers, order = read_columns(columns, decimal), day_order(columns) if day_first is None else day_first
    numbers = {name: _without_noise(read) for name, read in numbers.items()}
    infos = [profile_column(name, values + [None] * (rows - len(values)), numbers[name], order) for name, values in columns.items()]
    numeric = {i["name"]: numbers[i["name"]].finite for i in infos if i["kind"] == "numeric"}
    correlations = []
    names = list(numeric)[:30]
    ready = {name: standardized([v for v in numeric[name] if v is not None])
             for name in names if len(numeric[name]) >= 10 and None not in numeric[name]}
    for a_index, a in enumerate(names):
        for b in names[a_index + 1 :]:
            if a in ready and b in ready and len(numeric[a]) == len(numeric[b]):
                za, zb = ready[a], ready[b]
                r = math.nan if za is None or zb is None else correlation(za, zb)
            else:
                pairs = [(x, y) for x, y in zip(numeric[a], numeric[b]) if x is not None and y is not None]
                if len(pairs) < 10:
                    continue
                r = pearson([p[0] for p in pairs], [p[1] for p in pairs])
            if not math.isnan(r):
                correlations.append((a, b, r))
    correlations.sort(key=lambda item: -abs(item[2]))
    clear = min(max_correlations, sum(abs(r) >= 0.5 for _, _, r in correlations))
    groups = []
    categorical = {i["name"]: i["kind"] == "categorical" for i in infos
                   if i["kind"] in ("categorical", "boolean") and 2 <= i["distinct"] <= 12}
    for cat, words in categorical.items():
        members = [(at, str(group)) for at, group in enumerate(columns[cat]) if not is_missing(group, among_words=words)]
        for num, values in numeric.items():
            buckets: dict[str, list[float]] = {}
            for at, group in members:
                value = values[at] if at < len(values) else None
                if value is not None:
                    buckets.setdefault(group, []).append(value)
            if len(buckets) < 2 or sum(map(len, buckets.values())) < 10:
                continue
            eta2, beyond_chance = explained(list(buckets.values()))
            if beyond_chance >= 0.1:
                means = sorted(((group, mean(b), len(b)) for group, b in buckets.items()), key=lambda x: -x[1])
                groups.append({"by": cat, "value": num, "eta2": eta2, "means": means})
    groups.sort(key=lambda g: -g["eta2"])
    alike = Counter(_fingerprint(values[at] if at < len(values) else "" for values in columns.values()) for at in range(rows))
    duplicates = sum(count - 1 for count in alike.values())
    examples = _examples(columns, infos, numeric, rows)
    return {
        "rows": rows,
        "columns": infos,
        **said,
        "decimal_comma": _decimal_comma(numbers.values()),
        "duplicates": duplicates,
        "correlations": correlations[:clear],
        "other_correlations": correlations[clear:],
        "groups": groups[:max_groups],
        "examples": examples,
    }


def _fingerprint(row: Iterable[Any]) -> bytes:
    """Stands for a row, and takes less memory than its texts."""
    return blake2b(repr([str(value) for value in row]).encode(), digest_size=16).digest()


def _examples(columns: Columns, infos: list[dict[str, Any]], numbers: dict[str, list[float | None]],
              rows: int) -> list[tuple[str, dict[str, Any]]]:
    if rows == 0:
        return []
    picks: list[tuple[str, int]] = [("first row", 0)]
    numeric = [i for i in infos if i["kind"] == "numeric" and i.get("std")]
    if numeric:
        key = max(numeric, key=lambda i: i["std"] / (abs(i["mean"]) + 1e-9))["name"]
        indexed = [(v, i) for i, v in enumerate(numbers[key]) if v is not None]
        if indexed:
            picks.append((f"highest {key}", max(indexed)[1]))
            picks.append((f"lowest {key}", min(indexed)[1]))
    if rows > 1:
        picks.append(("last row", rows - 1))
    seen = set()
    out = []
    for which, index in picks:
        if index in seen:
            continue
        seen.add(index)
        out.append((which, {name: columns[name][index] if index < len(columns[name]) else None for name in columns}))
    return out


def _value(value: Any, digits: int) -> str:
    if isinstance(value, datetime):
        return label(value)
    if isinstance(value, float):
        return fmt(value, digits)
    return _short(value)


def _short(value: Any, limit: int = 60) -> str:
    """One line of text, cut when it is long."""
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _percent(share: float) -> str:
    """A whole percentage that says 0% only for none and 100% only for all."""
    text = f"{share:.0%}"
    return ">99%" if text == "100%" and share < 1 else "<1%" if text == "0%" and share > 0 else text


def unclear(doubt: tuple[str, float, float] | tuple[str, str, str]) -> str:
    """What to say about a number that could be a thousand times larger or smaller, or about a date whose day could
    be its month."""
    text, *read = (f"{part:.15g}" if isinstance(part, float) else part for part in doubt)
    return f'"{text}" is read as {read[0]}, could be {read[1]}'


def _notation(profile: dict[str, Any], names: dict[str, str], room: float) -> list[str]:
    """How the numbers of the table are written, where a program would read them in another way."""
    lines = []
    if profile.get("decimal_comma"):
        written, value = profile["decimal_comma"]
        lines.append(f'Decimal comma: "{written}" is {value:.15g}.')
    alike: dict[tuple[str, bool], list[dict[str, Any]]] = {}
    for info in profile["columns"]:
        if info.get("unclear"):
            what = "Scale" if info["kind"] == "numeric" else "Order of day and month"
            alike.setdefault((what, "," in info["unclear"][0]), []).append(info)
    for (what, _), some in alike.items():
        said = unclear(some[0]["unclear"])
        where = name_some([names[str(info["name"])] for info in some], room - most_tokens(said) - 6)
        lines.append(f"{what} unclear{' in ' * bool(where)}{where}: {said}.")
    return lines


def _bad(info: dict[str, Any], what: str) -> str:
    """How many cells of a column are not what the others are, and the most common of them."""
    return (f"1 not a {what}" if info["bad"] == 1 else f"{info['bad']} not {what}s") + f', e.g. "{_short(info["bad_example"], 30)}"'


def column_line(info: dict[str, Any], name: str | None = None) -> str:
    """One column in one line. ``name`` is what the digest calls it, if not by its own name."""
    name, kind = shorten(info["name"]) if name is None else name, info["kind"]
    missing = ""
    if info.get("missing"):
        share = info["missing"] / info["rows"]
        missing = f", {info['missing']} missing ({share:.2%})" if share < 0.01 else f", {min(share, 0.999):.1%} missing"
    if kind == "numeric":
        digits = info["digits"]
        parts = [f"{what} {fmt(info[what], digits)}" for what in ("min", "p25", "median", "p75", "max", "mean")] + [f"std {fmt(info['std'])}"]
        if info.get("values"):
            listed = ", ".join(f"{fmt(v, digits)} ({_percent(share)})" for v, share in info["values"])
            parts = [f"only {counted(len(info['values']), 'value')}: {listed}", *parts[-2:]]
        extra = []
        for side, fence, count, farthest in (("above", "high_fence", "outliers_high", "highest"), ("below", "low_fence", "outliers_low", "lowest")):
            if info[count]:
                which = f" ({', '.join(fmt(v, digits) for v in info[farthest])}{', ...' * (info[count] > 3)})" if info[count] > 1 else ""
                extra.append(f"{info[count]} far {side} {fmt(info[fence], digits)}{which}")
        if info["negatives"]:
            extra.append(f"{info['negatives']} negative")
        if info["zeros"] > 0.05 * info["count"]:
            extra.append(f"{_percent(info['zeros'] / info['count'])} zeros")
        if info["skew"].endswith("skewed"):
            extra.append(info["skew"])
        if info["infinite"]:
            extra.append(f"{info['infinite']} infinite")
        if info["bad"]:
            extra.append(_bad(info, "number"))
        extra += [f"{count} converted from {unit or 'plain numbers'}" for unit, count in info["converted"].items()]
        if info["bracketed"]:
            extra.append(f"{info['bracketed']} in parentheses, read as negative")
        if info["two_ways"]:
            extra.append(f"written in two ways, as {' and '.join(info['two_ways'])}")
        if info.get("identifier") == "perhaps":
            extra.append("all different")
        unit = ("integer" if info["integer"] else "numeric") + f", {info['unit']}" * bool(info["unit"])
        return f"- {name} ({unit}{missing}): {', '.join(parts)}" + (f"; {', '.join(extra)}" if extra else "")
    if kind == "categorical":
        top = ", ".join(f"{_short(value)} {_percent(share)}" for value, share in info["top"][:5])
        more = f", +{info['distinct'] - 5} more" if info["distinct"] > 5 else ""
        return f"- {name} (category, {counted(info['distinct'], 'value')}{missing}): {top}{more}"
    if kind == "datetime":
        span = f"{label(info['min'])} to {label(info['max'])}{zone(info['min'])}"
        step = ""
        present = info["rows"] - info["missing"]
        if info["distinct"] < present / 2:
            step = f", {info['distinct']} distinct values, about {present / info['distinct']:.0f} rows each"
        elif "step_seconds" in info:
            step = f", every {_step_label(info['step_seconds'])}" + ("" if info.get("regular") else " (irregular)")
            if info.get("gaps"):
                step += f", {counted(info['gaps'], 'gap')}"
        if info["bad"]:
            step += f"; {_bad(info, 'date')}"
        written = f", written as {info['written_as']}" * bool(info["written_as"])
        return f"- {name} (date/time{written}{missing}): {span}{step}"
    if kind == "boolean":
        return f"- {name} (yes/no{missing}): {_percent(info['true_share'])} yes"
    if kind == "infinite":
        return f"- {name} (numeric{missing}): all {info['infinite']} values infinite"
    if kind == "id":
        span = f": {info['min']:.0f} to {info['max']:.0f}" if "min" in info else ""  # a meter that only counts up looks the same
        return f"- {name} (identifier, {info['distinct']} unique{missing}){span}"
    if kind == "text":
        examples = "; ".join(f'"{_short(e)}"' for e in info["examples"][:2])
        some = f"; {_percent(info['number_share'])} are numbers" * (0.8 <= info["number_share"] < 0.95)
        return f"- {name} (text, {info['distinct']} distinct{missing}, median length {fmt(info['length_median'])}): e.g. {examples}{some}"
    return f"- {name} (empty)"


def _heading(profile: dict[str, Any], budget: float, name: str) -> str:
    """The first line. In a small budget the name gets shorter, and the duplicate rows go."""
    said = [": empty."]
    if profile["columns"]:
        rows, twice = (format(profile[key], ",") for key in ("rows", "duplicates"))
        size = f": {counted(rows, 'row')} x {counted(len(profile['columns']), 'column')}"
        said = [f"{size} ({counted(twice, 'duplicate row')})."] * bool(profile["duplicates"]) + [f"{size}."]
    for rest in said:
        line = shorten(name, min(NAME_TOKENS, budget / 4, budget - most_tokens(rest))) + rest
        if most_tokens(line) <= budget:
            break
    return line


def _others(title: str, pairs: Sequence[tuple[str, str, float]], names: dict[str, str], room: float) -> str:
    """The correlations that got no line of their own, the strongest first, as many as ``room`` tokens can hold."""
    def line(listed: int) -> str:
        partners: dict[str, list[str]] = {}
        for a, b, r in pairs[:listed]:
            partners.setdefault(names[str(a)], []).append(f"{names[str(b)]} {round(r, 2) + 0.0:.2f}")
        told = [f"{a} with {', '.join(rest)}" for a, rest in partners.items()]
        return f"{title}: {'; '.join([*told, *['all others weaker'] * (listed < len(pairs))])}"

    fits, beyond = 0, len(pairs) + 1
    while beyond - fits > 1:
        middle = (fits + beyond) // 2
        if most_tokens(line(middle)) <= room:
            fits = middle
        else:
            beyond = middle
    return line(fits) if fits else ""


def render_table(profile: dict[str, Any], budget: int = 800, name: str = "Table", *, tokens: Tokens = ESTIMATE) -> str:
    """Text digest in at most ``budget`` tokens, the name and the first line included. ``tokens`` says how to count
    them: see :func:`token_counter`. When not even the first line fits, it is returned with a ``BudgetWarning``."""
    return fitted(lambda room: _laid_out(profile, room, name), budget, tokens)


def _laid_out(profile: dict[str, Any], budget: float, name: str) -> str:
    """As many lines as a number of estimated tokens can hold."""
    head = _heading(profile, budget, name)
    lines = [head]
    used = most_tokens(head)

    def add(line: str, limit: float, place: int | None = None) -> bool:
        nonlocal used
        cost = most_tokens(line) + 1  # the line break before it
        if used + cost > limit:
            return False
        lines.insert(len(lines) if place is None else place, line)
        used += cost
        return True

    names = call(info["name"] for info in profile["columns"])
    digits = {info["name"]: info.get("digits", 4) for info in profile["columns"]}
    remark = [profile["remark"]] if profile.get("remark") else []
    for line in (*remark, *outside(profile.get("beside", {}), profile.get("comment", ""), 0.12 * budget), *_notation(profile, names, 0.12 * budget)):
        add(line, budget)
    above = len(lines)
    skipped = []
    for info in profile["columns"]:
        line = column_line(info, names[str(info["name"])])
        if not add(line if len(lines) > above else f"Columns:\n{line}", 0.75 * budget):
            skipped.append(names[str(info["name"])])
    if skipped:
        line = f"- {len(skipped)} more column{'s' * (len(skipped) > 1)}" if len(lines) > above else "Columns"
        listed = name_some(skipped, 0.9 * budget - used - most_tokens(line) - 2)
        if listed:
            add(f"{line}: {listed}", budget)
        elif len(lines) > above:
            add(f"{line}.", budget)
    extra: list[str] = []
    for a, b, r in profile.get("correlations", ()):
        strength = "strong" if abs(r) >= 0.8 else "moderate"
        extra.append(f"- {names[str(a)]} and {names[str(b)]}: r = {r:.2f} ({strength} {'positive' if r > 0 else 'negative'})")
    for group in profile.get("groups", ()):
        means = ", ".join(f"{_short(member)} {fmt(m, digits[group['value']])}" for member, m, _ in group["means"][:6])
        value, by = names[str(group["value"])], names[str(group["by"])]
        extra.append(f"- {value} by {by}: {means} ({by} explains {_percent(group['eta2'])} of the variance)")
    if extra and add(f"Relationships:\n{extra[0]}", budget):
        for line in extra[1:]:
            if not add(line, budget):
                break
    place = len(lines)
    for which, row in profile.get("examples", ()):
        side, _, column = which.partition(" ")
        what = f"{side} {names[column]}" if side in ("highest", "lowest") else which
        line = f"Example ({what}): " + ", ".join(f"{names[str(k)]}={_value(v, digits[k])}" for k, v in row.items())
        if not add(line if len(line) <= 300 else line[:297] + "...", budget):
            break
        if which == "first row":
            title = "- other correlations" if extra else "Relationships:\n- correlations"
            others = _others(title, profile.get("other_correlations", ()), names, budget - used - 1)
            if others:
                add(others, budget, place)
    return "\n".join(lines)


def digest_table(data: Any, budget: int = 800, name: str = "Table", *, tokens: Tokens = ESTIMATE, decimal: str | None = None,
                 day_first: bool | None = None) -> str:
    """Profile a table and describe it in at most ``budget`` tokens, its name included.

    ``tokens`` says how to count them: see :func:`token_counter`. ``decimal`` is the mark before the decimals, "." or
    ",", for columns that can be read either way, such as one that only holds numbers like 1.234. In the same way
    ``day_first`` is for dates like 01/02/2026."""
    return render_table(profile_table(data, decimal=decimal, day_first=day_first), budget, name, tokens=tokens)
