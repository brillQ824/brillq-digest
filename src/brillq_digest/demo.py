"""The built-in tour: 5,000 rows of orders and three months of hourly traffic, each as a short digest."""

from __future__ import annotations

import datetime
import math
import random

from . import __version__
from ._console import (
    bar,
    heading,
    paint,
    quote,
    save_report,
    say,
    table,
    title,
    try_it,
    verdict,
    welcome,
)
from .series import digest_series, profile_series
from .table import digest_table
from .tokens import count_tokens

NAME = "brillQ Digest"
TAGLINE = "A 120,000-token table in under 500 tokens, with every number computed, not guessed."
COMMANDS = [
    ("brillq-digest demo", "a short tour on built-in sample data, no setup needed"),
    ("brillq-digest table orders.csv --budget 600", "a table as a digest of at most 600 tokens"),
    ("brillq-digest series traffic.csv --time time --value requests", "a time series as a digest"),
    ("brillq-digest --help", "every command and option"),
]


def orders_csv(rows: int = 5000, seed: int = 7) -> str:
    """Made-up orders: three prices, four regions, discounts on 40% of the rows."""
    rng = random.Random(seed)
    start = datetime.date(2025, 1, 1)
    lines = ["order_id,date,region,units,unit_price,discount_pct,revenue"]
    for number in range(rows):
        day = start + datetime.timedelta(days=number * 84 // rows)
        units = rng.randint(1, 40)
        price = rng.choice([19.9, 24.9, 29.9])
        discount = rng.choice([0, 0, 0, 5, 10])
        revenue = round(units * price * (1 - discount / 100), 2)
        lines.append(f"A{100000 + number},{day},{rng.choice(['North', 'South', 'East', 'West'])},{units},{price},{discount},{revenue}")
    return "\n".join(lines) + "\n"


def traffic_series(points: int = 2160, seed: int = 3) -> tuple[list[int], list[str]]:
    """Made-up hourly requests to a web service: a daily rhythm, a slow rise, one step up and one spike."""
    rng = random.Random(seed)
    start = datetime.datetime(2025, 1, 1)
    values, times = [], []
    for hour in range(points):
        value = 420 + 80 * math.sin(2 * math.pi * ((hour % 24) - 6) / 24) + hour * 0.05 + rng.gauss(0, 12)
        value += 55 if hour >= 1300 else 0
        values.append(1290 if hour == 611 else round(value))
        times.append((start + datetime.timedelta(hours=hour)).strftime("%Y-%m-%d %H:%M"))
    return values, times


def meter_series(days: int = 90, seed: int = 5) -> tuple[list[float], list[str]]:
    """Made-up hourly readings of a house in kWh: a daily rhythm, two days on which the meter stood still, eleven hours
    that were never sent, and an electric car that is charged in the first four hours of the night from day 55 on."""
    rng = random.Random(seed)
    start = datetime.datetime(2026, 1, 1)
    values, times = [], []
    for hour in range(24 * days):
        day, clock = divmod(hour, 24)
        if 700 <= hour < 711:
            continue
        value = 0.35 + 0.5 * math.exp(-((clock - 19) ** 2) / 8) + 0.25 * math.exp(-((clock - 7) ** 2) / 3) + rng.uniform(0, 0.2)
        value += 1.8 if day >= 55 and clock < 4 else 0
        values.append(0.0 if 32 * 24 <= hour < 34 * 24 else round(value, 2))
        times.append((start + datetime.timedelta(hours=hour)).strftime("%Y-%m-%d %H:%M"))
    return values, times


def intro() -> int:
    return welcome(NAME, __version__, TAGLINE, COMMANDS)


def run(report: str | None = None) -> int:
    title(NAME, TAGLINE, "demo")
    say("Pasting data into a prompt fails twice: it does not fit, and what fits is read badly.")
    say("Models skip rows, average in their head and miss the one outlier.")

    raw = orders_csv()
    digest = digest_table(raw, budget=500, name="orders.csv")
    heading(f"A table: orders.csv, 5,000 rows, {len(raw) / 1024:.0f} KB")
    quote(digest, "cyan", limit=92)
    values, times = traffic_series()
    series_raw = "\n".join(f"{t},{v}" for t, v in zip(times, values))
    series = digest_series(values, times, name="requests_per_hour", budget=300)
    heading(f"A time series: requests per hour to a web service, {len(values):,} points")
    quote(series, "cyan", limit=92)

    heading("What the model has to read")
    sizes = [(name, count_tokens(text)) for name, text in (("orders.csv, raw", raw), ("orders.csv, digest", digest),
                                                           ("traffic, raw", series_raw), ("traffic, digest", series))]
    table([(name, bar(size, sizes[0][1], good_high=False), f"about {size:,} tokens") for name, size in sizes])
    verdict(f"{sizes[0][1] / sizes[1][1]:.0f} times smaller, and the spike, the step up and the daily rhythm are stated, not left to luck.")
    say(paint("Both data sets are made up and generated on the spot; every number above was computed from them.", "dim"))
    if report:
        from . import visual

        profile = profile_series(values, times, name="requests_per_hour")
        save_report(report, visual.draw_series(profile, values, times, series),
                    visual.report_series([(profile, values, times, series)]))
    try_it("brillq-digest table your-data.csv --budget 600",
           "brillq-digest series your-metrics.csv --time time --value value --budget 300")
    return 0
