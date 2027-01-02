"""Measure brillQ Digest on public tables and series, against reference tools and marks made by other people.

    python validation/run.py            download, measure, print the tables, write results.json
    python validation/run.py --check    measure again and exit 1 when a figure differs from results.json

Six questions:

1. Figures. Every figure in the printed text is read and computed again from the file with pandas, NumPy, SciPy
   and statsmodels (``figures.py``). Also: how near the estimate of the tokens comes to a real tokenizer (o200k_base),
   and how many tokens a digest takes when it is asked for 200, 400 or 800: with the estimate, with the tokenizer
   itself, and when every name in the data is at least 300 characters long.
2. Notations. The numbers of the same tables, written by the rules of the Unicode CLDR for nineteen places in Europe
   (``notations.py``). Are they read as the same numbers, and where a column could mean two things, does Digest say so?
3. Lasting changes against people. The Turing Change Point Dataset: five people marked every change they saw in each
   series. F1 and covering as its authors define them, with their margin of 5 points, next to their own results on
   the same series: for 13 algorithms with default settings, and for naming no change at all. Each of the three levels
   of sensitivity is measured.
   Made series, with and without a jump, tell how often chance alone is taken for a change.
4. Anomalies against labels. The Numenta Anomaly Benchmark: how many labelled windows hold a reported anomaly, and
   how many reported anomalies lie outside all windows. Digest lists at most six per series, so the simple rules
   (3 standard deviations; robust z-score of 3.5) are measured with the six strongest points and without a limit.
   Digest tells neighbouring points as one event, so the rules are also measured with points at most six places
   apart joined (added after the first run).
5. Seasonality. Series with a known calendar rhythm: M4 hourly (day or week), monthly and quarterly R series whose
   seasonal strength is at least 0.64 (the limit used by the R package forecast). Yearly M4 series have no calendar
   rhythm, so any claim there is false. Baseline: the highest peak of the autocorrelation without the linear trend.
6. Answers of models. Five open models have answered public questions about data, each with several views of it
   (``answers.py``, which takes hours). Their answers are stored and scored here: how many are right with a digest, with
   the rows themselves in as many tokens, and with other views.

Files and series are split in half by a hash of their name, so that rules can be corrected on one half and measured
on the other. Findings are read from the printed text, and settings are the default ones where nothing else is said.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import math
import random
import re
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

import answers
import notations
import numpy as np
from figures import AT, NUMBER, Figure, series_figures, table_figures
from open_models import ENGINE, MODELS
from rs_bpe.bpe import openai
from scipy import signal, stats
from statsmodels.tsa.seasonal import STL
from statsmodels.tsa.stattools import acf

from brillq_digest import (
    digest_series,
    profile_series,
    profile_table,
    render_series,
    render_table,
)
from brillq_digest.changes import SENSITIVITY
from brillq_digest.tokens import TokenCounter, count_tokens

HERE = Path(__file__).resolve().parent
SOURCES: dict[str, dict[str, Any]] = {
    "seaborn": {
        "name": "seaborn-data (Michael Waskom)", "url": "https://github.com/mwaskom/seaborn-data",
        "commit": "71e2436a092d714350de0fc409ca8a8714e7e78f", "licence": "none stated", "paths": ["*.csv"]},
    "vega": {
        "name": "vega-datasets (Vega project)", "url": "https://github.com/vega/vega-datasets",
        "commit": "a735a05fc80c88d30a3deed8496cd4e18025103c", "licence": "BSD-3-Clause", "paths": ["/data/*.csv", "/data/*.tsv"]},
    "rdatasets": {
        "name": "Rdatasets (Vincent Arel-Bundock)", "url": "https://github.com/vincentarelbundock/Rdatasets",
        "commit": "1dcc2bf5f955cc1224a3e1307256e1fe86b68dae", "licence": "GPL-3", "paths": ["/datasets.csv"]},
    "tcpd": {
        "name": "Turing Change Point Dataset (van den Burg and Williams, arXiv 2003.06222)",
        "url": "https://github.com/alan-turing-institute/TCPD", "commit": "86aa8ebb8bd459f16a86205cdd6ea49d3c24c7ab",
        "licence": "MIT", "paths": ["/annotations.json", "/datasets/*/*.json"]},
    "tcpdbench": {
        "name": "TCPDBench, results of the same authors", "url": "https://github.com/alan-turing-institute/TCPDBench",
        "commit": "167210005c09d2c44f9b2083b95f989a64be4b6b", "licence": "MIT",
        "files": ["analysis/output/scores/default_f1_scores.json", "analysis/output/scores/default_cover_scores.json"]},
    "nab": {
        "name": "Numenta Anomaly Benchmark (Lavin and Ahmad, arXiv 1510.03336)", "url": "https://github.com/numenta/NAB",
        "commit": "ea702d75cc2258d9d7dd35ca8e5e2539d71f3140", "licence": "MIT", "paths": ["/data/", "/labels/combined_windows.json"]},
    "m4": {
        "name": "M4 competition (Makridakis, Spiliotis and Assimakopoulos)", "url": "https://github.com/Mcompetitions/M4-methods",
        "commit": "6c1067e5a57161249b17289a565178dc7a3fb3ca", "licence": "none stated",
        "paths": ["/Dataset/Train/Hourly-train.csv", "/Dataset/Train/Yearly-train.csv", "/Dataset/M4-info.csv"]},
} | answers.SOURCES
Series = tuple[list[float], list[datetime] | None]
PARTS = ("all", "development", "held_out")


# --- data ------------------------------------------------------------------------------------------------

def fetch(key: str, cache: Path) -> Path:
    """The files of a source at its pinned commit, and nothing else of the repository."""
    source = SOURCES[key]
    folder = cache / f"{key}-{source['commit'][:12]}"
    if (folder / ".complete").is_file():
        return folder
    folder.mkdir(parents=True, exist_ok=True)

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(folder), *args], check=True, stdout=subprocess.DEVNULL)

    if "files" in source:  # two small files of a very large repository
        raw = source["url"].replace("github.com", "raw.githubusercontent.com")
        for name in source["files"]:
            with urllib.request.urlopen(f"{raw}/{source['commit']}/{name}", timeout=60) as answer:
                (folder / Path(name).name).write_bytes(answer.read())
    else:
        git("init", "--quiet")
        for name, value in (("remote.origin.url", source["url"]), ("remote.origin.promisor", "true"),
                            ("remote.origin.partialclonefilter", "blob:none"), ("core.autocrlf", "false")):
            git("config", name, value)
        git("fetch", "--quiet", "--depth", "1", "--filter=blob:none", "origin", source["commit"])
        git("sparse-checkout", "set", "--no-cone", *source["paths"])
        git("checkout", "--quiet", "--force", "FETCH_HEAD")
        if key == "rdatasets":
            chosen = sorted({"/" + r["path"] for r in r_index(folder) if in_sample(r) or two_columns(r)})
            patterns = folder / ".git" / "info" / "sparse-checkout"
            patterns.write_text("\n".join([*source["paths"], *chosen]) + "\n", encoding="utf-8")
            git("checkout", "--quiet", "--force", "FETCH_HEAD")
    (folder / ".complete").touch()
    return folder


def hashed(name: str) -> int:
    return int(hashlib.sha256(name.encode()).hexdigest(), 16)


def half(name: str) -> str:
    return "development" if hashed(f"half of {name}") % 2 == 0 else "held_out"  # apart from the hash that samples


def r_index(folder: Path) -> list[dict[str, str]]:
    with open(folder / "datasets.csv", encoding="utf-8", newline="") as file:
        return [row | {"path": row["CSV"].split("/Rdatasets/")[1]} for row in csv.DictReader(file)]


def in_sample(row: dict[str, str]) -> bool:
    """Every eighth table of Rdatasets by a hash of its name, up to 100,000 cells."""
    return hashed(f"{row['Package']}/{row['Item']}") % 8 == 0 and int(row["Rows"]) * int(row["Cols"]) <= 100_000


def two_columns(row: dict[str, str]) -> bool:
    return row["Cols"] == "2" and row["n_numeric"] == "2"  # time and value


def tables(folders: dict[str, Path]) -> list[Path]:
    found = [p for key in ("seaborn", "vega") for p in sorted(folders[key].rglob("*")) if p.suffix in (".csv", ".tsv")]
    sample = [folders["rdatasets"] / r["path"] for r in r_index(folders["rdatasets"]) if in_sample(r)]
    return found + [p for p in sample if p.is_file()]  # the index names a few files that the repository lacks


def change_point_series(folder: Path) -> dict[str, Series]:
    out: dict[str, Series] = {}
    for path in sorted((folder / "datasets").glob("*/*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if "n_obs" not in data or data["n_dim"] != 1 or None in data["series"][0]["raw"]:
            continue
        moments = data["time"].get("raw")
        form = data["time"].get("format")
        times = [datetime.strptime(str(m), form) for m in moments] if form and moments and moments[0] is not None else None
        out[data["name"]] = ([float(v) for v in data["series"][0]["raw"]], times)
    return out


def monitored_series(folder: Path) -> dict[str, tuple[list[float], list[datetime]]]:
    out = {}
    for path in sorted((folder / "data").rglob("*.csv")):
        with open(path, encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file))
        out[path.relative_to(folder / "data").as_posix()] = (
            [float(r["value"]) for r in rows], [datetime.fromisoformat(r["timestamp"]) for r in rows])
    return out


def competition_series(folder: Path, file: str, keep: Callable[[str], bool]) -> dict[str, list[float]]:
    with open(folder / "Dataset" / "Train" / file, encoding="utf-8", newline="") as lines:
        rows = csv.reader(lines)
        next(rows)
        return {row[0]: [float(v) for v in row[1:] if v] for row in rows if keep(row[0])}


def r_series(folder: Path) -> dict[str, tuple[list[float], list[datetime], int]]:
    """Monthly and quarterly time series of R packages with their number of steps in a year, each once."""
    out: dict[str, tuple[list[float], list[datetime], int]] = {}
    seen = set()
    for row in filter(two_columns, r_index(folder)):
        if not (folder / row["path"]).is_file():
            continue
        with open(folder / row["path"], encoding="utf-8", newline="") as file:
            lines = list(csv.reader(file))
        if [c.lower() for c in lines[0]] != ["rownames", "time", "value"] or any(not v or v == "NA" for line in lines for v in line):
            continue
        years, values = [float(line[1]) for line in lines[1:]], [float(line[2]) for line in lines[1:]]
        in_year = next((p for p in (12, 4) if len(years) >= 3 * p and abs(float(np.median(np.diff(years))) - 1 / p) < 1e-3), None)
        if in_year is None or len(values) < 16 or tuple(values) in seen:
            continue
        seen.add(tuple(values))
        months = [round(12 * y) for y in years]
        out[f"{row['Package']}/{row['Item']}"] = (values, [datetime(m // 12, m % 12 + 1, 1) for m in months], in_year)
    return out


# --- measures --------------------------------------------------------------------------------------------

def wilson(hits: int, n: int, z: float = 1.959964) -> list[float]:
    if n == 0:
        return [0.0, 1.0]
    p = hits / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    reach = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(max(0.0, centre - reach), 4), round(min(1.0, centre + reach), 4)]


def share(flags: Iterable[bool]) -> dict[str, Any]:
    values = [bool(f) for f in flags]
    n = len(values)
    return {"hits": sum(values), "n": n, "share": round(sum(values) / n, 4) if n else None, "ci95": wilson(sum(values), n)}


def printed_changes(text: str, times: Sequence[datetime] | None) -> list[int]:
    lines = [x for x in text.split("\n") if x.startswith(("Level shifts", "Trend changes"))]
    marks = re.findall(rf"at ({AT}) {NUMBER}(?: \(of \d+ \w+\))? -> ", " ".join(lines))
    return sorted(int(m[1:]) if times is None else list(times).index(datetime.fromisoformat(m)) for m in marks)


def printed_anomalies(text: str) -> tuple[list[datetime], int]:
    """The listed anomalies, and how many more the text mentions."""
    line = next((x for x in text.split("\n") if x.startswith("Anomalies: ")), "")
    more = re.search(r"; (\d+) more\.$", line)
    return [datetime.fromisoformat(m) for m in re.findall(rf"({AT}) {NUMBER} \(z ", line)], int(more[1]) if more else 0


def printed_period(text: str) -> int | None:
    match = re.search(r"^Seasonality: repeats every (\d+) points", text, re.M)
    return int(match[1]) if match else None


def matched(marks: set[int], found: Iterable[int], margin: int = 5) -> int:
    """How many marks have a found point within the margin, each found point used once. When two marks compete
    for one point, the order of the set decides, as in the code of the authors."""
    left, hits = set(found), 0
    for mark in marks:
        near = [(abs(mark - f), f) for f in left if abs(mark - f) <= margin]
        if near:
            left.remove(min(near)[1])
            hits += 1
    return hits


def f1_score(people: Sequence[Sequence[int]], found: Sequence[int]) -> float:
    """The F-measure of van den Burg and Williams: precision against the marks of all people together, recall
    averaged over them. The start of the series counts as a change point for everybody."""
    predicted = set(found) | {0}
    marks = [set(person) for person in people]
    together: set[int] = set()
    for person in marks:
        person.add(0)
        for mark in person:
            together.add(mark)
    precision = matched(together, predicted) / len(predicted)
    recall = sum(matched(m, predicted) / len(m) for m in marks) / len(marks)
    return 2 * precision * recall / (precision + recall)


def covering(people: Sequence[Sequence[int]], found: Sequence[int], n: int) -> float:
    """How well the segments between found points cover the segments of each person, averaged over them."""
    def segments(points: Iterable[int]) -> list[tuple[int, int]]:
        cuts = [0, *sorted({p for p in points if 0 < p < n}), n]
        return list(itertools.pairwise(cuts))

    def overlap(a: tuple[int, int], b: tuple[int, int]) -> float:
        common = max(0, min(a[1], b[1]) - max(a[0], b[0]))
        return common / (a[1] - a[0] + b[1] - b[0] - common)

    ours = segments(found)
    return sum(sum((s[1] - s[0]) * max(overlap(s, o) for o in ours) for s in segments(p)) / n for p in people) / len(people)


# --- the four parts --------------------------------------------------------------------------------------

def summary(found: Sequence[Figure]) -> dict[str, Any]:
    kinds: dict[str, list[Figure]] = {}
    texts: dict[str, bool] = {}
    for figure in found:
        kinds.setdefault(figure.kind, []).append(figure)
        texts[figure.where] = texts.get(figure.where, True) and figure.agrees
    return {"figures": len(found), "agree": sum(f.agrees for f in found), "texts_in_which_every_figure_agrees": share(texts.values()),
            "by_kind": {k: {"n": len(v), "agree": sum(f.agrees for f in v)} for k, v in sorted(kinds.items(), key=lambda i: (-len(i[1]), i[0]))},
            "disagreements": [{"where": f.where, "kind": f.kind, "printed": f.printed, "computed": f.expected}
                              for f in found if not f.agrees]}


Text = tuple[str, Callable[..., str], Callable[..., str], Callable[[str], list[Figure]]]


def lengthen(name: str) -> str:
    """A name of at least 300 characters: the name itself, again and again."""
    return "_".join([name] * (300 // (len(name) + 1) + 1))


def with_long_names(profile: dict[str, Any]) -> dict[str, Any]:
    """The profile of a table in which the name of every column is at least 300 characters long."""
    def which(example: str) -> str:
        side, _, name = example.partition(" ")
        return f"{side} {lengthen(name)}" if side in ("highest", "lowest") else example

    pairs = {key: [(lengthen(a), lengthen(b), r) for a, b, r in profile[key]] for key in ("correlations", "other_correlations")}
    return profile | pairs | {
        "columns": [c | {"name": lengthen(c["name"])} for c in profile["columns"]],
        "groups": [g | {"value": lengthen(g["value"]), "by": lengthen(g["by"])} for g in profile["groups"]],
        "examples": [(which(e), {lengthen(k): v for k, v in row.items()}) for e, row in profile["examples"]]}


def spread(values: Sequence[float]) -> dict[str, Any]:
    return {"median": round(float(np.median(values)), 3), "p5": round(float(np.percentile(values, 5)), 3),
            "p95": round(float(np.percentile(values, 95)), 3), "max": round(max(values), 3)}


def figures_and_tokens(kind: str, texts: Iterable[Text], budgets: Sequence[int]) -> dict[str, Any]:
    """Check every figure of the whole digest, then count the real tokens of the digests made for each budget: with the
    estimate, with the tokenizer itself, and with names of at least 300 characters."""
    encoder = openai.o200k_base()
    tokenizer = TokenCounter("o200k_base", encoder.count)
    found: list[Figure] = []
    spent: dict[tuple[str, int], list[tuple[str, float, bool]]] = {}
    long_ones: dict[int, list[bool]] = {budget: [] for budget in budgets}
    guessed: list[tuple[str, float]] = []
    length = real = 0
    for name, render, render_long, check in texts:
        whole = render(10**7)
        found += check(whole)
        length, real = length + len(whole), real + encoder.count(whole)
        for budget in budgets:
            for how, text in (("estimate", render(budget)), ("tokenizer", render(budget, tokens=tokenizer))):
                spent.setdefault((how, budget), []).append((name, encoder.count(text) / budget, text != whole))
                if how == "estimate":
                    guessed.append((name, encoder.count(text) / count_tokens(text)))
            long_ones[budget].append(encoder.count(render_long(budget)) <= budget)
    halves = {part: [ratio for name, ratio in guessed if part in ("all", half(name))] for part in PARTS}
    counted: dict[str, Any] = {
        "characters_per_token": round(length / real, 2),
        "real_tokens_per_estimated_token": {
            part: {"digests": len(ratios), "mean_error": round(float(np.mean([abs(1 / ratio - 1) for ratio in ratios])), 4)} | spread(ratios)
            for part, ratios in halves.items()},
        "within_budget_with_long_names": {f"budget_{budget}": share(kept) for budget, kept in long_ones.items()}}
    for (how, budget), rows in spent.items():
        for part in PARTS:
            some = [r for r in rows if part in ("all", half(r[0]))]
            cut = [used for _, used, shortened in some if shortened]
            counted.setdefault(how, {}).setdefault(f"budget_{budget}", {})[part] = {
                "within_budget": share(used <= 1 for _, used, _ in some), "shortened_ones_within_budget": share(used <= 1 for used in cut),
                "spent_by_shortened_ones": spread(cut) if cut else None}
    return {f"figures_in_{kind}": summary(found), f"tokens_of_{kind}": counted}


def part_tables(folders: dict[str, Path]) -> dict[str, Any]:
    refused: dict[str, str] = {}

    def digests() -> Iterator[Text]:
        for path in tables(folders):
            name = path.relative_to(folders["seaborn"].parent).as_posix()
            try:
                profile = profile_table(path)
            except (ValueError, OSError) as error:
                refused[name] = f"{type(error).__name__}: {error}"[:120]
                continue
            yield (name, partial(render_table, profile, name=path.name), partial(render_table, with_long_names(profile), name=lengthen(path.name)),
                   partial(table_figures, path, where=name))

    results = figures_and_tokens("tables", digests(), (200, 400, 800))
    results["figures_in_tables"] = {"tables": len(tables(folders)), "not_read_by_digest": refused} | results["figures_in_tables"]
    return results


def part_notations(folders: dict[str, Path]) -> dict[str, Any]:
    names = {path.relative_to(folders["seaborn"].parent).as_posix(): path for path in tables(folders)}
    rows = [reading for name, path in names.items() for reading in notations.readings(name, path)]

    def count(some: list[notations.Reading]) -> dict[str, Any]:
        silent = {name: False for name in {r.table for r in some}} | {r.table: True for r in some if not r.right and not r.told}
        each = np.array([[sum(r.right and not r.told for r in of), len(of)] for of in
                         ([r for r in some if r.table == name] for name in sorted(silent))])
        drawn = each[np.random.default_rng(0).integers(len(each), size=(4000, len(each)))].sum(axis=1)  # the tables, drawn anew
        return {"tables": len(silent), "columns": len({(r.table, r.column) for r in some}), "readings": len(some),
                "right": sum(r.right and not r.told for r in some),
                "right_ci95": [round(float(x), 4) for x in np.quantile(drawn[:, 0] / drawn[:, 1], (0.025, 0.975))],
                "told_as_unclear": sum(r.told for r in some), "told_as_unclear_but_read_right": sum(r.told and r.right for r in some),
                "wrong_without_a_word": sum(not r.right and not r.told for r in some),
                "tables_without_a_mistake_in_silence": share(not wrong for wrong in silent.values()),
                "right_when_the_mark_is_given": sum(r.right_with_the_mark for r in some)}

    return {"numbers_in_other_notations": {"places": list(notations.PLACES)} | {
        part: count([r for r in rows if part in ("all", half(r.table))]) for part in PARTS}}


def part_series(folders: dict[str, Path]) -> dict[str, Any]:
    series: dict[str, Series] = {f"tcpd/{n}": s for n, s in change_point_series(folders["tcpd"]).items()}
    series |= {f"nab/{n}": s for n, s in monitored_series(folders["nab"]).items()}

    def digests() -> Iterator[Text]:
        for name, (values, times) in series.items():
            profile = profile_series(values, times, name=name)
            yield (name, partial(render_series, profile), partial(render_series, profile | {"name": lengthen(name)}),
                   partial(series_figures, values, times, where=name))

    results = figures_and_tokens("series", digests(), (200, 400))
    results["figures_in_series"] = {"series": len(series)} | results["figures_in_series"]
    return results


def part_changes(folders: dict[str, Path]) -> dict[str, Any]:
    series = change_point_series(folders["tcpd"])
    people = json.loads((folders["tcpd"] / "annotations.json").read_text(encoding="utf-8"))
    f1, cover = (json.loads((folders["tcpdbench"] / f"default_{m}_scores.json").read_text(encoding="utf-8")) for m in ("f1", "cover"))
    rows: list[dict[str, Any]] = []
    for name in (n for n in series if n in f1 and not n.startswith("quality_control")):
        values, times = series[name]
        marks, n = list(people[name].values()), len(values)
        for score, reference in ((f1_score(marks, []), f1), (covering(marks, [], n), cover)):
            if abs(score - reference[name]["zero"]) > 1e-9:  # the authors publish what finding nothing scores
                raise AssertionError(f"{name}: the measure is not that of the authors")
        # a method that failed on a series scores 0 there, as in the paper
        methods = {{"zero": "no change points at all"}.get(m, m): (f1[name][m] or 0, cover[name][m] or 0) for m in f1[name]}
        told = {level: printed_changes(digest_series(values, times, name=name, budget=1000, sensitivity=level), times) for level in SENSITIVITY}
        methods |= {ours(level): (f1_score(marks, found), covering(marks, found, n)) for level, found in told.items()}
        rows.append({"name": name, "methods": methods, "told": told, "most": sum(map(bool, marks)) > len(marks) / 2,
                     "near": {level: matched({m for p in marks for m in p}, found) for level, found in told.items()}})

    def score(chosen: list[dict[str, Any]]) -> dict[str, Any]:
        drawn = np.random.default_rng(0).integers(len(chosen), size=(4000, len(chosen)))  # the series drawn anew, for the intervals
        scores = {}
        for method in chosen[0]["methods"]:
            scores[method] = {}
            for i, measure in enumerate(("f1", "covering")):
                each = np.array([float(r["methods"][method][i]) for r in chosen])
                scores[method] |= {measure: round(float(each.mean()), 3),
                                   f"{measure}_ci95": [round(float(edge), 3) for edge in np.quantile(each[drawn].mean(axis=1), (0.025, 0.975))]}
        return {"series": len(chosen), "scores": dict(sorted(scores.items(), key=lambda s: -s[1]["f1"])),
                "told": {level: {"changes": sum(len(r["told"][level]) for r in chosen), "of_them_within_5_points_of_a_mark": sum(r["near"][level] for r in chosen),
                                 "a_change_where_most_people_see_one": share(bool(r["told"][level]) for r in chosen if r["most"]),
                                 "a_change_where_most_people_see_none": share(bool(r["told"][level]) for r in chosen if not r["most"])} for level in SENSITIVITY}}

    return {"changes_marked_by_people": {part: score([r for r in rows if part in ("all", half(r["name"]))]) for part in PARTS}
            | {"by_series": {r["name"]: {"half": half(r["name"]), "told": r["told"]} for r in rows}}}


def ours(level: str) -> str:
    return "brillQ Digest" + ("" if level == "normal" else f", {level} sensitivity")


def part_made(_: dict[str, Path]) -> dict[str, Any]:
    """Series made for the purpose, 200 of each kind: noise in which each value hangs on the one before it more or less
    closely, with and without one jump."""
    def made(points: int, hanging: float, jump: float, number: int) -> tuple[list[float], int]:
        rng = random.Random(f"{points} {hanging} {jump} {number}")
        value, values = rng.gauss(0, 1), []
        for _ in range(points):
            values.append(value)
            value = hanging * value + math.sqrt(1 - hanging * hanging) * rng.gauss(0, 1)
        at = rng.randint(points // 4, 3 * points // 4)
        return [v + (jump if i >= at else 0) for i, v in enumerate(values)], at

    kinds: dict[str, Any] = {}
    for points, hanging, jump in [(n, h, 0) for n in (50, 300) for h in (0, 0.3, 0.6, 0.9)] + [(n, 0.3, j) for n in (100, 300) for j in (1, 2, 3)]:
        cases = [made(points, hanging, jump, number) for number in range(200)]
        texts = {level: [digest_series(values, budget=1000, sensitivity=level) for values, _ in cases] for level in SENSITIVITY}
        told = {level: [(printed_changes(text, None), "Trend changes" in text) for text in of_level] for level, of_level in texts.items()}
        kind = f"{points} points, correlation of neighbours {hanging}, "
        kinds[kind + (f"a jump of {jump} standard deviations" if jump else "no change")] = {
            level: share(any(abs(f - at) <= points / 20 for f in found) if jump else found for (_, at), (found, _) in zip(cases, all_found))
            for level, all_found in told.items()}
        if jump:
            kinds[kind + f"a jump of {jump} standard deviations, told as one level shift and nothing else"] = {
                level: share(len(found) == 1 and not bent and abs(found[0] - at) <= points / 20 for (_, at), (found, bent) in zip(cases, all_found))
                for level, all_found in told.items()}
    return {"changes_in_made_series": kinds}


def part_everyday(_: dict[str, Path]) -> dict[str, Any]:
    """Hourly series of 90 days as shops and meters write them, made for the purpose, 100 of each kind: with and without one
    change that comes on one day."""
    hours = [datetime(2026, 3, 2) + timedelta(hours=i) for i in range(24 * 90)]

    def shop(more: float, number: int) -> tuple[list[float], int]:
        """What a shop takes in that is closed at night. The days of a week differ, each day by a tenth and each hour by a
        fifth; half of the shops are closed on Sundays. The change comes on a weekday."""
        rng = random.Random(f"shop {more} {number}")
        week = [rng.uniform(0.8, 1.3) for _ in range(6)] + [rng.choice((0, 0.9))]
        at = rng.choice([day for day in range(22, 68) if day % 7 != 6])
        days = [week[day % 7] * rng.gauss(1, 0.1) * (1 + more if day >= at else 1) for day in range(90)]
        return [round(100 * days[i // 24] * math.sin(math.pi * (i % 24 - 8) / 13) * rng.gauss(1, 0.2), 2) if 9 <= i % 24 <= 20 else 0.0
                for i in range(len(hours))], at

    def house(car: bool, number: int) -> tuple[list[float], int]:
        """What a house takes from the grid: most in the evening, and more on three evenings of ten, when a washing machine
        runs. A car is charged from midnight to four on nine nights of ten, from one day on."""
        rng = random.Random(f"house {car} {number}")
        at = rng.randint(22, 67)
        washed, charged = ([rng.random() < part for _ in range(90)] for part in (0.3, 0.9))
        charged[at] = True
        usual = [0.35 + 0.5 * math.exp(-((hour - 19) ** 2) / 8) + 0.25 * math.exp(-((hour - 7) ** 2) / 3) for hour in range(24)]
        return [round(usual[i % 24] + rng.uniform(0, 0.2) + (1.2 if i % 24 == 20 and washed[i // 24] else 0)
                      + (1.8 if car and i // 24 >= at and i % 24 < 4 and charged[i // 24] else 0), 2) for i in range(len(hours))], at

    kinds: dict[str, Any] = {}
    shops, houses = "a shop that is closed at night, ", "a house with a washing machine, "
    makes: dict[str, Callable[[int], tuple[list[float], int]]] = {
        shops + "no change": lambda k: shop(0, k), shops + "25% more from one day on": lambda k: shop(0.25, k), shops + "50% more from one day on": lambda k: shop(0.5, k),
        houses + "no change": lambda k: house(False, k), houses + "a car charged at night from one day on": lambda k: house(True, k)}
    for kind, make in makes.items():
        cases = [make(number) for number in range(100)]
        texts = {level: [digest_series(values, hours, budget=1000, sensitivity=level) for values, _ in cases] for level in SENSITIVITY}
        told = {level: [[f // 24 for f in printed_changes(text, hours)] for text in of_level] for level, of_level in texts.items()}
        if "no change" in kind:
            kinds[kind] = {level: share(map(bool, found)) for level, found in told.items()}
            continue
        kinds[kind] = {level: share(any(abs(day - at) <= 1 for day in days) for (_, at), days in zip(cases, found)) for level, found in told.items()}
        kinds[kind + ", told as one level shift and nothing else"] = {
            level: share(len(days) == 1 and abs(days[0] - at) <= 1 and "Trend changes" not in text for (_, at), days, text in zip(cases, found, texts[level]))
            for level, found in told.items()}
        if "car" in kind:
            kinds[kind + ", with its hours"] = {level: share("(most of it at 00:00 to 03:00)" in text for text in of_level) for level, of_level in texts.items()}
    return {"changes_in_everyday_series": kinds}


def part_anomalies(folders: dict[str, Path]) -> dict[str, Any]:
    windows = json.loads((folders["nab"] / "labels" / "combined_windows.json").read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    for name, (values, times) in monitored_series(folders["nab"]).items():
        spans = [(datetime.fromisoformat(a), datetime.fromisoformat(b)) for a, b in windows[name]]
        x = np.asarray(values)
        spread = 1.4826 * float(stats.median_abs_deviation(x)) or 1.2533 * float(np.abs(x - np.median(x)).mean()) or 1.0
        far = {"3 standard deviations": np.abs(x - x.mean()) / (x.std() or 1.0) / 3, "robust z-score of 3.5": np.abs(x - np.median(x)) / spread / 3.5}
        listed, more = printed_anomalies(digest_series(values, times, name=name))
        alarms = {"brillQ Digest": listed}
        for rule, strength in far.items():
            order = [int(i) for i in np.argsort(-strength, kind="stable") if strength[i] > 1]
            joined = np.split(np.sort(order), np.flatnonzero(np.diff(np.sort(order)) > 6) + 1) if order else []
            events = sorted((int(e[strength[e].argmax()]) for e in joined), key=lambda i: -strength[i])
            alarms[f"{rule}, six strongest"] = [times[i] for i in order[:6]]
            alarms[f"{rule}, six strongest events"] = [times[i] for i in events[:6]]
            alarms[rule] = [times[i] for i in order]
        inside = [sum(a <= t <= b for t in times) / len(times) for a, b in spans]
        rows.append({"name": name, "windows": len(spans), "more": more, "inside": sum(inside), "chance": [1 - (1 - w) ** 6 for w in inside],
                     "methods": {m: ([any(a <= t <= b for t in found) for a, b in spans], [any(a <= t <= b for a, b in spans) for t in found])
                                 for m, found in alarms.items()}})

    def score(chosen: list[dict[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {"series": len(chosen), "windows": sum(r["windows"] for r in chosen), "methods": {}}
        for method in chosen[0]["methods"]:
            hits = [h for r in chosen for h in r["methods"][method][0]]
            alarms = [a for r in chosen for a in r["methods"][method][1]]
            out["methods"][method] = {"windows_found": share(hits), "alarms": len(alarms), "alarms_inside_a_window": share(alarms),
                                      "false_alarms_per_series": round((len(alarms) - sum(alarms)) / len(chosen), 2),
                                      "series_without_a_false_alarm": share(all(r["methods"][method][1]) for r in chosen)}
        out["methods"]["six random points"] = {
            "windows_found": {"n": out["windows"], "share": round(sum(c for r in chosen for c in r["chance"]) / out["windows"], 4)},
            "alarms_inside_a_window": {"n": 6 * len(chosen), "share": round(sum(r["inside"] for r in chosen) / len(chosen), 4)}}
        out["further_points_mentioned_per_series"] = round(sum(r["more"] for r in chosen) / len(chosen), 1)
        return out

    return {"anomalies": {part: score([r for r in rows if part in ("all", half(r["name"]))]) for part in PARTS}}


def strongest_peak(values: Sequence[float]) -> int | None:
    """The baseline: the highest peak of the autocorrelation of the series without its linear trend."""
    y = signal.detrend(np.asarray(values, float))
    if not np.abs(y).max() > 1e-9 * max(1.0, np.abs(values).max()):
        return None
    r = acf(y, nlags=len(y) // 3, fft=True)
    peaks = [int(p) for p in signal.find_peaks(r)[0] if p >= 2]
    return max(peaks, key=lambda p: r[p], default=None)


def seasonal_strength(values: Sequence[float], period: int) -> float:
    """Wang, Smith and Hyndman (2006): the share of the variance without the trend that the season explains."""
    parts = STL(np.asarray(values, float), period=period).fit()
    return max(0.0, 1 - float(np.var(parts.resid) / np.var(parts.seasonal + parts.resid)))


def named_periods(rhythm: str, cases: Iterable[tuple[str, list[float], list[datetime], set[int]]]) -> dict[str, Any]:
    rows = [(name, right, {"brillQ Digest": printed_period(digest_series(values, times, name=name)),
                           "brillQ Digest, no dates given": printed_period(digest_series(values, name=name)),
                           "highest autocorrelation peak": strongest_peak(values)}) for name, values, times, right in cases]
    out: dict[str, Any] = {}
    for part in PARTS:
        some = [r for r in rows if part in ("all", half(r[0]))]
        out[part] = {method: {"names_a_period": share(r[2][method] is not None for r in some)}
                     | ({"right_period": share(r[2][method] in r[1] for r in some)} if rhythm != "yearly" else {})
                     | ({"day": share(r[2][method] == 24 for r in some)} if "hourly" in rhythm else {}) for method in rows[0][2]}
    return {f"seasonality_{rhythm}": out}


def part_hourly(folders: dict[str, Path]) -> dict[str, Any]:
    with open(folders["m4"] / "Dataset" / "M4-info.csv", encoding="utf-8", newline="") as file:
        start = {r["M4id"]: datetime.strptime(r["StartingDate"], "%d-%m-%y %H:%M") for r in csv.DictReader(file) if r["M4id"].startswith("H")}
    series = competition_series(folders["m4"], "Hourly-train.csv", lambda _: True)
    cases = [(n, v, [start[n] + timedelta(hours=i) for i in range(len(v))], {24, 168}) for n, v in series.items()]

    def with_gaps(name: str, values: list[float], times: list[datetime], right: set[int]) -> tuple[str, list[float], list[datetime], set[int]]:
        """The same series without four stretches of 1 to 30 hours."""
        rng, missing = random.Random(name), set[int]()
        for _ in range(4):
            first = rng.randrange(24, len(values) - 54)
            missing.update(range(first, first + rng.randint(1, 30)))
        left = [i for i in range(len(values)) if i not in missing]
        return name, [values[i] for i in left], [times[i] for i in left], right

    return named_periods("hourly", cases) | named_periods("hourly_with_gaps", (with_gaps(*case) for case in cases))


def part_calendar(folders: dict[str, Path]) -> dict[str, Any]:
    series = r_series(folders["rdatasets"])
    clear = {n: s for n, s in series.items() if seasonal_strength(s[0], s[2]) >= 0.64}
    results: dict[str, Any] = {"seasonality_r_series": {"all": len(series), "with_a_clear_season": len(clear)}}
    for rhythm, steps in (("monthly", 12), ("quarterly", 4)):
        results |= named_periods(rhythm, ((n, v, t, {steps}) for n, (v, t, in_year) in clear.items() if in_year == steps))
    yearly = competition_series(folders["m4"], "Yearly-train.csv", lambda n: hashed(n) % 40 == 0)
    return results | named_periods("yearly", ((n, v, [datetime(1900 + i, 1, 1) for i in range(len(v))], set())
                                              for n, v in yearly.items() if len(v) >= 16))


def views_compared(right: np.ndarray, sources: Sequence[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """For every view (a column) the share of right answers, and how far the first view is ahead of each of the others.
    The intervals come from drawing the tables 10,000 times anew, because questions about one table are alike."""
    names = sorted(set(sources))
    drawn = np.random.default_rng(1).multinomial(len(names), [1 / len(names)] * len(names), size=10000)
    weight = drawn @ np.array([[float(source == name) for source in sources] for name in names])
    shares = weight @ right / weight.sum(axis=1, keepdims=True)

    def told(key: str, value: float, draws: np.ndarray) -> dict[str, Any]:
        return {key: round(float(value), 4), "ci95": [round(float(v), 4) for v in np.quantile(draws, [0.025, 0.975])]}

    own = right.mean(axis=0)
    return ([told("share", own[at], shares[:, at]) for at in range(len(own))],
            [told("ahead", own[0] - own[at], shares[:, 0] - shares[:, at]) for at in range(1, len(own))])


def part_answers(folders: dict[str, Path]) -> dict[str, Any]:
    """The stored answers of open models to the questions about the held-out half of the tables. Every model counts as
    much as every other, and a reply without an answer is wrong."""
    asked = {(q.set, q.id): q for q in answers.questions(lambda key: folders[key]) if half(q.source) == "held_out"}
    rows = answers.stored()
    models = [model for model in MODELS if model in next(iter(rows.values()))]
    found: dict[str, Any] = {"answering_models": {"engine": f"{ENGINE['name']} {ENGINE['version']}"} | {
        model: {key: MODELS[model][key] for key in ("name", "maker", "licence", "repository", "sha256")} for model in models}}
    for kind, views in answers.VIEWS.items():
        chosen = [q for q in asked.values() if q.set == kind]
        given = [[rows[kind, q.id, view] for view in views] for q in chosen]
        if any(row[model] == answers.NOT_ASKED for of_question in given for row in of_question for model in models):
            raise ValueError("answers.csv is not complete")
        sources = [q.source for q in chosen]
        part: dict[str, Any] = {"questions": len(chosen), "tables" if kind != "series" else "templates": len(set(sources)), "views": {}, "the_digest_is_ahead_of": {}}
        rules = {"": answers.same} | ({"by_the_rule_of_the_authors": answers.same_to_the_authors} if kind == "tables" else {})
        for name, rule in rules.items():
            right = np.array([[[answers.is_right(q, row[model], rule) for model in models] for row in of_question]
                              for q, of_question in zip(chosen, given, strict=True)], dtype=float)
            shares, ahead = views_compared(right.mean(axis=2), sources)
            single = [views_compared(right[:, :, at], sources) for at in range(len(models))]
            told = {"views": {view: shares[at] | {"models": {model: single[m][0][at]["share"] for m, model in enumerate(models)}} for at, view in enumerate(views)},
                    "the_digest_is_ahead_of": {view: ahead[at] | {"models": {model: single[m][1][at] for m, model in enumerate(models)}} for at, view in enumerate(views[1:])}}
            part |= {name: told} if name else told
        for at, view in enumerate(views):
            part["views"][view]["tokens_shown"] = round(sum(int(of_question[at]["tokens"]) for of_question in given) / len(given))
        read = [(q, view, of_question[at]["fingerprint"]) for q, of_question in zip(chosen, given, strict=True) for at, view in enumerate(views) if view.startswith("digest")]
        part["digests_read"] = len(read)
        part["of_these_this_version_writes_otherwise"] = sum(answers.fingerprint(answers.shown(view, q)) != of_it for q, view, of_it in sorted(read, key=lambda one: (one[0].source, one[1])))
        if kind == "series":  # every question comes with its options, one on a line
            part["right_by_guessing"] = round(sum(1 / q.text.count("\n") for q in chosen) / len(chosen), 4)
        if kind == "tables":
            right = np.array([[sum(answers.is_right(q, row[model]) for model in models) / len(models) for row in of_question]
                              for q, of_question in zip(chosen, given, strict=True)])
            part["by_difficulty"] = {level: {"questions": int(those.sum()), "share": {view: round(float(right[those, at].mean()), 4) for at, view in enumerate(views)}}
                                     for level in ("easy", "medium", "hard") for those in [np.array([q.level == level for q in chosen])]}
            part["questions_about_a_table_that_fits_into_8000_tokens"] = sum("more rows are not shown" not in answers.shown("rows 8000", q) for q in chosen)
        found[f"answers_about_{kind}"] = part
    return found


# --- output ----------------------------------------------------------------------------------------------

TASKS: dict[str, Callable[[dict[str, Path]], dict[str, Any]]] = {
    "hourly": part_hourly, "series": part_series, "tables": part_tables, "anomalies": part_anomalies, "calendar": part_calendar,
    "notations": part_notations, "changes": part_changes, "made": part_made, "everyday": part_everyday, "answers": part_answers}
ORDER = ("figures_in_tables", "figures_in_series", "tokens_of_tables", "tokens_of_series", "numbers_in_other_notations", "changes_marked_by_people",
         "changes_in_made_series", "changes_in_everyday_series", "anomalies",
         "seasonality_hourly", "seasonality_hourly_with_gaps", "seasonality_monthly", "seasonality_quarterly", "seasonality_yearly", "seasonality_r_series",
         "answering_models", "answers_about_tables", "answers_about_series", "answers_about_cells")


def measure(cache: Path, parts: Sequence[str], jobs: int) -> dict[str, Any]:
    folders = {key: fetch(key, cache) for key in SOURCES}
    found: dict[str, Any] = {}
    if jobs == 1 or len(parts) == 1:
        for part in parts:
            found |= TASKS[part](folders)
    else:
        with ProcessPoolExecutor(jobs) as pool:
            for result in [pool.submit(TASKS[part], folders) for part in parts]:
                found |= result.result()
    return {"sources": {k: {f: s[f] for f in ("name", "url", "commit", "licence")} for k, s in SOURCES.items()}} | {k: found[k] for k in ORDER if k in found}


def cell(result: dict[str, Any] | None) -> str:
    if result is None:
        return "-"
    value = result["hits"] / result["n"] if result.get("hits") is not None and result["n"] else result["share"] or 0.0
    return f"{value:6.1%}" + (f" [{result['ci95'][0]:.0%}, {result['ci95'][1]:.0%}]" if "ci95" in result else "")


def show(results: dict[str, Any]) -> Iterator[str]:
    for kind in ("tables", "series"):
        if part := results.get(f"figures_in_{kind}"):
            yield (f"\nFigures in {part[kind]} {kind}: {part['agree']:,} of {part['figures']:,} agree ({part['agree'] / part['figures']:.2%}); "
                   f"texts in which every figure agrees {cell(part['texts_in_which_every_figure_agrees'])}")
            for name, n in part["by_kind"].items():
                if n["agree"] < n["n"]:
                    yield f"  {name}: {n['n'] - n['agree']} of {n['n']} differ"
    for kind in ("tables", "series"):
        if part := results.get(f"tokens_of_{kind}"):
            yield f"\nTokens of {kind} (o200k_base; {part['characters_per_token']} characters per token)"
            for half_name, r in part["real_tokens_per_estimated_token"].items():
                yield f"  estimate, {half_name:<12} {r['digests']:>5} digests, off by {r['mean_error']:.2%} on average; real tokens per estimated one {r}"
            yield "  with names of at least 300 characters: " + ", ".join(
                f"{r['hits']} of {r['n']} within {name.rpartition('_')[2]}" for name, r in part["within_budget_with_long_names"].items())
            for how in ("estimate", "tokenizer"):
                for name, halves in part[how].items():
                    for half_name, r in halves.items():
                        yield (f"  {how:<10} {name.replace('_', ' '):<12} {half_name:<12} within the budget {cell(r['within_budget']):<20} "
                               f"{r['shortened_ones_within_budget']['n']:>4} shortened ones {cell(r['shortened_ones_within_budget']):<20} spent {r['spent_by_shortened_ones']}")
    for half_name, part in results.get("numbers_in_other_notations", {}).items():
        if half_name != "places":
            yield (f"\nNumbers in the notations of {len(results['numbers_in_other_notations']['places'])} places, {half_name}: {part['readings']:,} readings of "
                   f"{part['columns']:,} columns in {part['tables']} tables\n  right {part['right']:,}, told as unclear {part['told_as_unclear']}, wrong without "
                   f"a word {part['wrong_without_a_word']}; right when the mark is given {part['right_when_the_mark_is_given']:,}")
    for half_name, part in results.get("changes_marked_by_people", {}).items():
        if half_name == "by_series":
            continue
        yield f"\nLasting changes, {half_name}: {part['series']} series marked by people"
        for name, s in part["scores"].items():
            yield f"  {name:<32} " + "   ".join(f"{words} {s[m]:.3f} [{s[f'{m}_ci95'][0]:.2f}, {s[f'{m}_ci95'][1]:.2f}]" for m, words in (("f1", "F1"), ("covering", "covering")))
        for level, told in part["told"].items():
            yield (f"  {level:<7} tells {told['changes']} changes, {told['of_them_within_5_points_of_a_mark']} within 5 points of a mark; a change where most people "
                   f"see one {cell(told['a_change_where_most_people_see_one'])}, where most see none {cell(told['a_change_where_most_people_see_none'])}")
    for which, title in (("made", "Made series in which a change is told (with a jump: near it)"),
                         ("everyday", "Made hourly series of 90 days in which a change is told (after one: within a day of it)")):
        if kinds := results.get(f"changes_in_{which}_series"):
            yield f"\n{title}"
            for kind, levels in kinds.items():
                yield f"  {kind:<112}  " + "  ".join(f"{level} {cell(found):<19}" for level, found in levels.items())
    for half_name, part in results.get("anomalies", {}).items():
        yield f"\nAnomalies, {half_name}: {part['series']} series, {part['windows']} labelled windows"
        for name, m in part["methods"].items():
            yield (f"  {name:<40} windows found {cell(m['windows_found']):<22} alarms inside {cell(m['alarms_inside_a_window']):<22} "
                   f"false alarms per series {m.get('false_alarms_per_series', '-')}")
        yield f"  further points mentioned by Digest per series: {part['further_points_mentioned_per_series']}"
    for rhythm in ("hourly", "hourly_with_gaps", "monthly", "quarterly", "yearly"):
        for half_name, methods in results.get(f"seasonality_{rhythm}", {}).items():
            yield f"\nSeasonality, {rhythm.replace('_', ' ')}, {half_name}: {methods['brillQ Digest']['names_a_period']['n']}"
            for name, m in methods.items():
                yield (f"  {name:<30} names a period {cell(m['names_a_period']):<22}"
                       + (f" right {cell(m['right_period']):<22}" if "right_period" in m else "") + (f" day {cell(m['day'])}" if "day" in m else ""))


def show_answers(results: dict[str, Any]) -> Iterator[str]:
    for kind in answers.VIEWS:
        if part := results.get(f"answers_about_{kind}"):
            models = list(next(iter(part["views"].values()))["models"])
            yield f"\nAnswers about {kind}: {part['questions']} questions; right answers in percent, and how far the digest is ahead\n  {'':<14}{'all models':<20}" + "".join(f"{model:<17}" for model in models)
            for title, told in (("", part), ("by the rule of the authors", part.get("by_the_rule_of_the_authors"))):
                if title and told:
                    yield f"  {title}"
                for view, own in told["views"].items() if told else ():
                    yield f"  {view:<14}{_percent(own, 'share'):<20}" + "".join(f"{100 * own['models'][model]:<17.1f}" for model in models)
                for view, own in told["the_digest_is_ahead_of"].items() if told else ():
                    yield f"    ahead of {view:<14}{_percent(own, 'ahead'):<20}" + "".join(f"{_percent(own['models'][model], 'ahead'):<17}" for model in models)
            yield f"  {part['digests_read']} digests read by the models, {part['of_these_this_version_writes_otherwise']} of them written otherwise by this version"
            for level, own in part.get("by_difficulty", {}).items():
                yield f"  {own['questions']} {level} ones: " + ", ".join(f"{view} {value:.1%}" for view, value in own["share"].items())


def _percent(own: dict[str, Any], key: str) -> str:
    return f"{100 * own[key]:.1f} [{100 * own['ci95'][0]:.0f}, {100 * own['ci95'][1]:.0f}]"


def differences(stored: Any, measured: Any, path: str = "") -> list[str]:
    if isinstance(stored, dict) and isinstance(measured, dict):
        return [line for key in sorted({*stored, *measured}, key=str)
                for line in differences(stored.get(key), measured.get(key), f"{path}/{key}")]
    return [] if stored == measured else [f"{path}: stored {str(stored)[:200]}, measured {str(measured)[:200]}"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure brillQ Digest on public tables and series.")
    parser.add_argument("--check", action="store_true", help="compare with results.json instead of writing it")
    parser.add_argument("--cache", type=Path, default=HERE / ".cache", help="folder for the downloaded data")
    parser.add_argument("--only", choices=list(TASKS), help="measure and print one part, write nothing")
    parser.add_argument("--jobs", type=int, default=2, help="parts measured at the same time (default 2)")
    args = parser.parse_args()
    started = time.monotonic()
    results = json.loads(json.dumps(measure(args.cache, [args.only] if args.only else list(TASKS), args.jobs)))
    print("\n".join([*show(results), *show_answers(results)]))
    print(f"\n{time.monotonic() - started:.0f} seconds")
    target = HERE / "results.json"
    if args.only:
        return 0
    if not args.check:
        target.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        return 0
    found = differences(json.loads(target.read_text(encoding="utf-8")), results)
    print("\n".join(found) if found else "The figures are those in results.json.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
