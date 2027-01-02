"""Numeric helpers, standard library only."""

from __future__ import annotations

import math
import random
from bisect import bisect_left, insort
from collections import Counter
from collections.abc import Collection, Sequence
from functools import cache
from itertools import combinations, pairwise
from operator import mul


def quantile(sorted_values: Sequence[float], q: float) -> float:
    """Linear interpolation between closest ranks (same as NumPy's default)."""
    n = len(sorted_values)
    if n == 0:
        return math.nan
    if n == 1:
        return sorted_values[0]
    pos = q * (n - 1)
    low = math.floor(pos)
    high = min(low + 1, n - 1)
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * (pos - low)


def mean(values: Sequence[float]) -> float:
    if not values:
        return math.nan
    try:
        result = math.fsum(values) / len(values)
    except OverflowError:
        result = math.fsum(v / len(values) for v in values)
    return min(max(result, min(values)), max(values))  # rounding must not move the mean of equal values


def _deviations(values: Sequence[float]) -> tuple[list[float], float]:
    """Distances from the mean divided by the largest magnitude, and that magnitude. Squares of the
    distances then neither overflow nor vanish."""
    largest = max(map(abs, values), default=0.0) or 1.0
    scaled = [v / largest for v in values]
    middle = mean(scaled)
    return [v - middle for v in scaled], largest


def std(values: Sequence[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    apart, largest = _deviations(values)
    return largest * math.sqrt(math.fsum(d * d for d in apart) / (n - 1))


def longer_tail(values: Sequence[float]) -> float:
    """The sum of the cubed distances from the mean: positive when the longer tail is on the right."""
    return math.fsum(d * d * d for d in _deviations(values)[0])


def mad(sorted_values: Sequence[float]) -> float:
    median = quantile(sorted_values, 0.5)
    return quantile(sorted(abs(v - median) for v in sorted_values), 0.5)


def usual_distance(distances: Sequence[float]) -> float:
    """A robust standard deviation from distances to a middle: what nine of ten stay within is usual, even when
    most of them are close to zero. When 95% are zero, it follows from the mean distance."""
    far = sorted(map(abs, distances))
    last = len(far) - 1
    return (max(1.4826 * quantile(far, 0.5), far[int(0.9 * last)] / 1.645)
            or far[int(0.95 * last)] / 1.96 or 1.2533 * mean(far))


def pulled_in(values: Sequence[float]) -> list[float]:
    """The values, those far from the median pulled in. Where most are the same, those that differ count when they are
    more than one in ten."""
    median = quantile(sorted(values), 0.5)
    far = sorted(abs(v - median) for v in values)
    same = quantile(far, 0.5) <= 1e-9 * max(abs(median), far[-1])
    reach = 4 * (far[int(0.9 * (len(far) - 1))] / 1.645 if same else 1.4826 * quantile(far, 0.5))
    return [min(max(v, median - reach), median + reach) for v in values]


def usual_level(values: Sequence[float]) -> float:
    """The mean, with values far from the median pulled in."""
    return mean(pulled_in(values))


def standardized(values: Sequence[float]) -> list[float] | None:
    """Deviations from the mean scaled to a sum of squares of 1; None when all values are equal."""
    apart, _ = _deviations(values)
    norm = math.sqrt(math.fsum(d * d for d in apart))
    return [d / norm for d in apart] if norm else None


def correlation(x: Sequence[float], y: Sequence[float]) -> float:
    """Pearson correlation of two columns that are already standardized."""
    return min(1.0, max(-1.0, math.fsum(map(mul, x, y))))


def pearson(x: Sequence[float], y: Sequence[float]) -> float:
    if len(x) < 3:
        return math.nan
    a, b = standardized(x), standardized(y)
    return math.nan if a is None or b is None else correlation(a, b)


def explained(groups: Sequence[Sequence[float]]) -> tuple[float, float]:
    """Share of the variance that lies between groups (eta squared), and the same share after
    allowing for the number of groups (epsilon squared), which is about zero for chance."""
    values = [v for group in groups for v in group]
    n, k = len(values), len(groups)
    apart, _ = _deviations(values)
    total = math.fsum(d * d for d in apart)
    if total == 0 or n <= k:
        return 0.0, 0.0
    between, start = 0.0, 0
    for group in groups:
        end = start + len(group)
        between += len(group) * mean(apart[start:end]) ** 2 if group else 0.0
        start = end
    eta2 = between / total
    eta2 = eta2 if eta2 < 1 - 1e-12 else 1.0  # all of it, apart from rounding
    return eta2, 1 - (1 - eta2) * (n - 1) / (n - k)


def ols_slope(x: Sequence[float], y: Sequence[float]) -> tuple[float, float]:
    """Slope and intercept of the least-squares line."""
    mx, my = mean(x), mean(y)
    sxx = math.fsum((a - mx) ** 2 for a in x)
    if sxx == 0:
        return 0.0, my
    slope = math.fsum((a - mx) * (b - my) for a, b in zip(x, y)) / sxx
    return slope, my - slope * mx


def theil_sen(x: Sequence[float], y: Sequence[float]) -> float:
    """Median of the slopes between all pairs of points, which outliers do not pull."""
    points = sorted(zip(x, y))
    if len(points) > 300:
        return _middle_slope(points)
    slopes = sorted((d - b) / (c - a) for (a, b), (c, d) in combinations(points, 2) if c > a)
    return quantile(slopes, 0.5) if slopes else 0.0


def _middle_slope(points: Sequence[tuple[float, float]]) -> float:
    """The median slope between more points than can be paired one by one.

    A slope is less than s when y - s * x puts its two points in the opposite order, and pairs in the opposite
    order can be counted without looking at each. That gives the rank of any s. A search through the slopes of
    a sample finds the two that the median lies between, and only the pairs between those two are listed.
    """
    n = len(points)
    level = sorted(b for _, b in points)[n // 2]
    xs, ys = [a - points[0][0] for a, _ in points], [b - level for _, b in points]
    pairs = n * (n - 1) // 2 - sum(c * (c - 1) // 2 for c in Counter(xs).values())
    steepest = 1.1 * (max(ys) - min(ys)) / min((b - a for a, b in pairwise(xs) if b > a), default=math.inf)
    if not steepest:
        return 0.0
    draw = random.Random(n).choices(range(n), k=2 * min(8 * n, 40_000))
    sample = sorted({-steepest, steepest, *((ys[j] - ys[i]) / (xs[j] - xs[i]) for i, j in zip(draw[::2], draw[1::2]) if xs[i] != xs[j])})
    grain = 1e-9 * (sample[len(sample) * 3 // 4] - sample[len(sample) // 4])  # slopes this close are the same one

    def order(s: float) -> list[int]:
        height = [b - s * a for a, b in zip(xs, ys)]
        return sorted(range(n), key=height.__getitem__)

    @cache
    def smaller(s: float) -> int:
        """How many slopes are less than s: pairs of which the later point comes first."""
        size = 8 * math.isqrt(n)
        blocks: list[list[int]] = [[] for _ in range(n // size + 1)]
        filled = [0] * len(blocks)
        count = 0
        for seen, i in enumerate(order(s)):
            block = blocks[i // size]
            place = bisect_left(block, i)
            count += seen - sum(filled[: i // size]) - place
            block.insert(place, i)
            filled[i // size] += 1
        return count

    @cache
    def listed(at: int) -> tuple[int, list[float]]:
        """The slopes between two neighbours in the sample, and how many are smaller than all of them."""
        floor = sample[at - 1] + 1e-9 * abs(sample[at - 1]) + grain
        by_top = order(sample[at] - 1e-9 * abs(sample[at]) - grain)
        places = {point: place for place, point in enumerate(by_top)}
        passed: list[int] = []
        between = []
        for i in order(floor):
            place = bisect_left(passed, places[i])
            between += [(ys[i] - ys[j]) / (xs[i] - xs[j]) for j in map(by_top.__getitem__, passed[place:]) if xs[i] != xs[j]]
            passed.insert(place, places[i])
        return smaller(floor), sorted(between)

    def ranked(rank: int) -> float:
        """The slope that has ``rank`` smaller ones."""
        low, at, under, over = 0, len(sample) - 1, 0, pairs
        for turn in range(len(sample)):
            if at - low < 2:
                break
            # the share of smaller slopes tells about where to look; halving is the way out when that leads nowhere
            guess = low + (at - low) * (rank - under) // (over - under) if turn < 12 else (low + at) // 2
            guess = min(max(guess, low + 1), at - 1)
            found = smaller(sample[guess] + 1e-9 * abs(sample[guess]) + grain)
            if found > rank:
                at, over = guess, found
            else:
                low, under = guess, found
        if smaller(sample[at] - 1e-9 * abs(sample[at]) - grain) <= rank:  # many pairs can share a slope, above all zero
            return sample[at]
        fewer, between = listed(at)
        return between[min(rank - fewer, len(between) - 1)]

    return (ranked((pairs - 1) // 2) + ranked(pairs // 2)) / 2 + 0.0


def autocorrelation(values: Sequence[float], lag: int, positions: Sequence[int] | None = None) -> float:
    """How alike the values are that stand ``lag`` steps apart. ``positions`` tells at which step each one stands, when
    some are missing between them: then it is as if the pairs that are left spoke for the lost ones, up to as many."""
    n = len(values)
    if lag <= 0 or lag >= n - 2:
        return math.nan
    m = mean(values)
    denom = math.fsum((v - m) ** 2 for v in values)
    if denom == 0:
        return math.nan
    if positions is None or positions[-1] - positions[0] == n - 1:
        return math.fsum((values[i] - m) * (values[i + lag] - m) for i in range(n - lag)) / denom
    at = dict(zip(positions, values))
    pairs = [(v - m) * (at[p + lag] - m) for p, v in at.items() if p + lag in at]
    return math.fsum(pairs) / denom * min(2.0, (n - lag) / max(len(pairs), 1))


def best_period(values: Sequence[float], candidates: Sequence[int] | None = None, minimum: float = 0.3,
                positions: Sequence[int] | None = None, known: bool = False) -> tuple[int, float] | None:
    """The lag with the highest autocorrelation, when that is a local peak which rises again after a dip:
    neighbours alike at short lags are not a rhythm. Extreme values are pulled in, so that spikes do not hide one.
    ``positions`` is that of :func:`autocorrelation`. With candidates that are ``known`` from the calendar, as a day and
    a week, a long lag is not held back by having fewer pairs."""
    n = len(values)
    if n < 8:
        return None
    largest = max(map(abs, values)) or 1.0
    detrended = _detrend([v / largest for v in values], positions)
    if max(map(abs, detrended)) < 1e-9:
        return None  # a straight line: what is left is rounding
    middle = quantile(sorted(detrended), 0.5)
    reach = 4 * usual_distance([v - middle for v in detrended])
    detrended = [min(max(v, middle - reach), middle + reach) for v in detrended]
    lags = [lag for lag in (candidates or range(2, n // 3 + 1)) if 2 <= lag < n // 2]
    if not lags:
        return None
    scores: dict[int, float] = {}

    def score(lag: int) -> float:
        if lag not in scores:
            scores[lag] = autocorrelation(detrended, lag, positions)
        return scores[lag]

    def alike(lag: int) -> float:
        return score(lag) * n / (n - lag) if known else score(lag)

    best: tuple[int, float] | None = None
    for lag in lags:
        if not score(lag) >= minimum or (best and alike(lag) < alike(best[0]) + 0.02):
            continue
        # next to the top of a smooth day in minutes the noise decides which lag is the highest: those an hour away may be a
        # little higher, those two hours away may not
        apart = max(1, lag // 24) if known else 1
        beside = ((apart, 0.04), (2 * apart, 0.0)) if apart > 1 else ((1, 0.0),)
        peak = not any(alike(lag + side * away) > alike(lag) + above for away, above in beside for side in (-1, 1))
        dip = min(score(max(1, lag * k // 12)) for k in (3, 4, 6, 8, 9))
        if peak and score(lag) >= dip + 0.05:
            best = lag, score(lag)
    return best


def _detrend(values: Sequence[float], positions: Sequence[int] | None) -> list[float]:
    xs = positions or range(len(values))
    slope, intercept = ols_slope(xs, values)
    return [v - (slope * x + intercept) for x, v in zip(xs, values)]


def rolling_median(values: Sequence[float], window: int) -> list[float]:
    """The median of the values around each one; at the ends, of those that there are."""
    half = window // 2
    inside = sorted(values[:half])
    out = []
    for i in range(len(values)):
        if i + half < len(values):
            insort(inside, values[i + half])
        if i > half:
            del inside[bisect_left(inside, values[i - half - 1])]
        out.append(quantile(inside, 0.5))
    return out


def running_sums(values: Sequence[float]) -> tuple[list[float], list[float]]:
    """The sums up to each value, and what rounding took from each of them, which is added when two are subtracted."""
    sums, lost = [0.0], [0.0]
    for v in values:
        total = sums[-1] + v
        lost.append(lost[-1] + ((sums[-1] - total) + v if abs(sums[-1]) >= abs(v) else (v - total) + sums[-1]))
        sums.append(total)
    return sums, lost


def rdp(points: list[tuple[float, float]], keep: int, slight: float = 0.0, always: Collection[int] = ()) -> list[int]:
    """Indices of at most ``keep`` points that best preserve the shape (Ramer-Douglas-Peucker), the first, the last and
    those in ``always`` among them. Those that are only ``slight`` away from the line between the others are left out."""
    n = len(points)
    if n <= keep:
        return list(range(n))
    ys = [p[1] for p in points]
    yspan = (max(ys) - min(ys)) or 1.0
    xspan = (points[-1][0] - points[0][0]) or 1.0
    norm = [((p[0] - points[0][0]) / xspan, (p[1] - min(ys)) / yspan) for p in points]

    def distance(i: int, a: int, b: int) -> float:
        (x0, y0), (x1, y1), (x2, y2) = norm[i], norm[a], norm[b]
        dx, dy = x2 - x1, y2 - y1
        if dx == dy == 0:
            return math.hypot(x0 - x1, y0 - y1)
        return abs(dy * x0 - dx * y0 + x2 * y1 - y2 * x1) / math.hypot(dx, dy)

    chosen = {0, n - 1, *always}
    candidates: list[tuple[float, int, int, int]] = []

    def split(a: int, b: int) -> None:
        if b - a < 2:
            return
        best_d, best_i = max((distance(i, a, b), -i) for i in range(a + 1, b))
        (x0, y0), (x1, y1), (x2, y2) = points[-best_i], points[a], points[b]
        if abs(y0 - y1 - (y2 - y1) * (x0 - x1) / ((x2 - x1) or 1.0)) > slight:
            candidates.append((best_d, -best_i, a, b))

    for a, b in pairwise(sorted(chosen)):
        split(a, b)
    while len(chosen) < keep and candidates:
        candidates.sort()
        _d, i, a, b = candidates.pop()
        chosen.add(i)
        split(a, i)
        split(i, b)
    return sorted(chosen)


def counted(number: object, word: str) -> str:
    """``1 row`` or ``2 rows``. The number may be written already, like ``1,234``."""
    return f"{number} {word}{'s' * (str(number) != '1')}"


def spread_of(ordered: Sequence[float]) -> float:
    """The standard deviation of sorted values, or the one that their quartiles stand for when it is smaller: a few
    values far from the others do not widen it."""
    low, high = quantile(ordered, 0.25), quantile(ordered, 0.75)
    return min(std(ordered), (high - low) / 1.349) if high > low else std(ordered)


def digits_for(ordered: Sequence[float]) -> int:
    """How many significant digits the sorted values are written with: four, or where they lie close together as many as
    it takes to show a tenth of their spread. Air pressure is 1013.24 then, and not 1013 on most days."""
    middle, spread = quantile(ordered, 0.5), spread_of(ordered)
    if not 1e-9 * abs(middle) < spread < math.inf or not middle:
        return 4
    return max(4, 2 + math.floor(math.log10(abs(middle))) - math.floor(math.log10(spread) + 1e-9))


def fmt(value: float | int | None, digits: int = 4) -> str:
    """Compact number: 4 significant digits if not told otherwise, thousands as k, M, B."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "n/a"
    if isinstance(value, float) and math.isinf(value):
        return "inf" if value > 0 else "-inf"
    if value == 0:
        return "0"
    magnitude = abs(float(f"{value:.{digits}g}"))
    if magnitude >= 1e15:
        return f"{value:.{digits}g}"
    for threshold, unit, suffix in ((1e12, 1e12, "T"), (1e9, 1e9, "B"), (1e6, 1e6, "M"), (1e4, 1e3, "k")):
        if magnitude >= threshold:
            return f"{value / unit:.{digits}g}{suffix}"
    if float(value).is_integer() and magnitude < 1e4:
        return str(int(value))
    return f"{value:.{digits}g}"
