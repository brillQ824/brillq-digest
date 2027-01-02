"""Lasting changes in a series: the places where one straight line is not enough.

The series is cut into straight pieces, at the places where they fit it best. Then the weakest cut is taken out, again
and again, until every cut that is left holds: two lines next to it fit much better than one line through both sides,
and the values move by a good part of their standard deviation. How much better depends on the noise. Where a value
hangs on the one before it, as in a share price, two lines fit better than one by chance, so more is asked there.
A jump can lie between two cuts that are so close that no third fits in. Where one cut does as well as they do and
all the others hold beside it, it takes their place. And a jump has to be seen in the levels on both sides of it: where
they are alike, the cut is a corner or nothing. Only a turn of the trend that the other cuts lean on stays as one.
What goes up or down smoothly, as sales do before winter, is no jump either: a smooth curve has to miss it.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from functools import cache
from itertools import accumulate, pairwise
from typing import NamedTuple

from .stats import quantile, rolling_median, usual_distance, usual_level

CUTS = 8  # at most
PLACES = 100  # tried first; then every place next to the best of them
FEWEST = 12  # points in which a change can be seen
JUMP = 5.5  # how much better a smooth curve has to fit with a jump than without one: about the square of a t-value
CURVE = 60  # points at least, on each side of a jump, through which this curve is laid


class Rule(NamedTuple):
    """What a cut has to show. The gain is the logarithm of what one line leaves over what two lines leave. It is
    asked of a cut through the whole series; between short pieces, for which there are more places, it is more."""

    many: float  # the gain, times the number of points, when they do not hang together
    few: float  # the gain when they hang together so closely that they count as one
    move: float  # the distance between the one line and the two, in standard deviations of the series; the plainer
    # a change is, the smaller it may be: one that shows 16 times the gain that is asked, half as large


SENSITIVITY = {"low": Rule(22.0, 2.6, 0.3), "normal": Rule(16.0, 1.7, 0.2), "high": Rule(11.5, 1.3, 0.1)}


class Change(NamedTuple):
    at: int  # the first point after it
    kind: str  # "level" when the values jump, "trend" when they go on at another pace
    strength: float  # how many times over it shows what is asked; 1 is just enough
    least: float  # how far apart the levels have to be to show it


class _Lines:
    """The sums from which the best line through any part of the series follows at once."""

    def __init__(self, xs: Sequence[float], ys: Sequence[float]) -> None:
        self.n = n = len(ys)
        middle, level = math.fsum(xs) / n, math.fsum(ys) / n
        width, height = max(abs(x - middle) for x in xs) or 1.0, max(abs(y - level) for y in ys) or 1.0
        self.height = height
        self.px, self.py = [(x - middle) / width for x in xs], [(y - level) / height for y in ys]
        self.x, self.y = [0.0, *accumulate(self.px)], [0.0, *accumulate(self.py)]
        self.xx = [0.0, *accumulate(x * x for x in self.px)]
        self.xy = [0.0, *accumulate(x * y for x, y in zip(self.px, self.py))]
        self.yy = [0.0, *accumulate(y * y for y in self.py)]
        self.variance = self.spread(0, n)[2] / n
        # what rounding can leave: no line fits better than this
        self.rounding = 1e-9 * self.left(0, n) + n * (1e-9 * max(map(abs, ys)) / height) ** 2

    def spread(self, a: int, b: int) -> tuple[float, float, float]:
        """The sums of squares and products around the mean, of the points from a to b."""
        n, x, y = b - a, self.x[b] - self.x[a], self.y[b] - self.y[a]
        return self.xx[b] - self.xx[a] - x * x / n, self.xy[b] - self.xy[a] - x * y / n, self.yy[b] - self.yy[a] - y * y / n

    def left(self, a: int, b: int) -> float:
        """The squares that the best line through the points from a to b leaves."""
        xx, xy, yy = self.spread(a, b)
        return max(yy - (xy * xy / xx if xx > 1e-12 else 0.0), 0.0)

    def split(self, a: int, cut: int, b: int) -> float:
        """The squares that two lines leave."""
        return self.left(a, cut) + self.left(cut, b)

    def pieces(self, ends: Sequence[int]) -> float:
        """The squares that a line for each piece leaves."""
        return sum(self.left(a, b) for a, b in pairwise(ends))

    def jump(self, a: int, cut: int, b: int) -> float:
        """The squares that two parallel lines leave."""
        (xx, xy, yy), (xx2, xy2, yy2) = self.spread(a, cut), self.spread(cut, b)
        return yy + yy2 - ((xy + xy2) ** 2 / (xx + xx2) if xx + xx2 > 1e-12 else 0.0)

    def bend(self, a: int, cut: int, b: int) -> float:
        """The squares that one line with a corner leaves."""
        n, m, corner = b - a, b - cut, self.px[cut]
        x, y = self.x[b] - self.x[cut], self.y[b] - self.y[cut]
        past = x - m * corner  # how far the points after the corner are past it, added up
        squares = self.xx[b] - self.xx[cut]
        own = squares - 2 * corner * x + m * corner * corner - past * past / n
        with_x = squares - corner * x - past * (self.x[b] - self.x[a]) / n
        with_y = self.xy[b] - self.xy[cut] - corner * y - past * (self.y[b] - self.y[a]) / n
        xx, xy, _ = self.spread(a, b)
        if xx > 1e-12:
            own, with_y = own - with_x * with_x / xx, with_y - with_x * xy / xx
        return max(self.left(a, b) - (with_y * with_y / own if own > 1e-12 else 0.0), 0.0)

    def apart(self, a: int, b: int) -> list[float]:
        """How far each point from a to b is from the best line."""
        xx, xy, _ = self.spread(a, b)
        slope = xy / xx if xx > 1e-12 else 0.0
        base = (self.y[b] - self.y[a] - slope * (self.x[b] - self.x[a])) / (b - a)
        return [y - base - slope * x for x, y in zip(self.px[a:b], self.py[a:b])]


def _best(leaves: Callable[[int, int, int], float], a: int, b: int, least: int) -> int:
    """The cut between a and b that leaves the fewest squares: first in steps, then next to the best of them."""
    first, last = a + least, b - least
    step = max(1, (last - first) // 60)
    near = min(range(first, last + 1, step), key=lambda cut: leaves(a, cut, b))
    return min(range(max(first, near - step), min(last, near + step) + 1), key=lambda cut: leaves(a, cut, b))


def _settle(lines: _Lines, cuts: list[int], least: int) -> list[int]:
    """Every cut at its best place between its neighbours."""
    for _ in range(2):
        for i in range(len(cuts)):
            cuts[i] = _best(lines.split, [0, *cuts][i], [*cuts, lines.n][i + 1], least)
    return cuts


def _first_cuts(lines: _Lines, most: int, least: int) -> list[int]:
    """The ``most`` cuts that leave the fewest squares, at least ``least`` points apart, on a grid of places."""
    step = math.ceil(lines.n / PLACES)
    places = [*range(0, lines.n - step + 1, step), lines.n]
    cost = [[lines.left(a, b) if b - a >= least else math.inf for a in places[:j]] for j, b in enumerate(places)]
    best = [0.0, *(costs[0] for costs in cost[1:])]
    before: list[list[int]] = []
    for _ in range(most):
        row, back = [math.inf] * len(places), [0] * len(places)
        for j in range(2, len(places)):
            sums = [a + b for a, b in zip(best[1:j], cost[j][1:])]
            row[j] = min(sums)
            back[j] = sums.index(row[j]) + 1
        before.append(back)
        best = row
    cuts, j = [], len(places) - 1
    for back in reversed(before):
        j = back[j]
        cuts.append(places[j])
    return _settle(lines, cuts[::-1], least)


def _strength(lines: _Lines, without: Sequence[int], ends: Sequence[int], rule: Rule) -> float:
    """How many times over a cut shows what is asked of it. ``ends`` are those of the pieces around it, ``without`` those
    of the pieces that are there when it is not."""
    n, one, two = ends[-1] - ends[0], lines.pieces(without), lines.pieces(ends)
    gain = math.log((one + lines.rounding) / (two + lines.rounding))
    move = math.sqrt(max(one - two, 0.0) / n / lines.variance)
    hanging = _hanging(sum(p * q for a, b in pairwise(ends) for p, q in pairwise(lines.apart(a, b))), two, n) if two > lines.rounding else 0.0
    alone = max(n - 6, 0) * (1 - hanging) / (1 + hanging)  # as many points that do not hang together tell as much
    places = math.log(lines.n / n)
    many, few = rule.many + 2.1 * places, rule.few + 0.33 * places
    plain = gain * (alone + many / few) / many
    return min(plain, move / rule.move * max(plain, 1.0) ** 0.25)


def _strengths(lines: _Lines, cuts: Sequence[int], rule: Rule) -> list[float]:
    return [_strength(lines, [a, b], [a, cut, b], rule) for a, cut, b in zip([0, *cuts], cuts, [*cuts[1:], lines.n])]


def _joined(lines: _Lines, cuts: list[int], least: int, rule: Rule) -> list[int] | None:
    """The cuts with one in the place of two, when two are so close that no third fits between them, one does as well
    and all the others hold beside it."""
    for i, (a, cut, other, b) in enumerate(zip([0, *cuts], cuts, cuts[1:], [*cuts[2:], lines.n])):
        if other - cut < 2 * least:
            one = _best(lines.split, a, b, least)
            if _strength(lines, [a, one, b], [a, cut, other, b], rule) < 1:
                fewer = _settle(lines, [*cuts[:i], one, *cuts[i + 2 :]], least)
                if min(_strengths(lines, fewer, rule)) >= 1:
                    return fewer
    return None


def _told(lines: _Lines, cuts: Sequence[int], least: int, alike: set[int], turns: set[int], jumps: bool) -> list[tuple[str, int]]:
    """What each cut is, and its place: a jump, or a corner when one line that bends there leaves less than two parallel
    ones, or when the levels are ``alike`` on both sides. A corner shows its place better than two lines that need not
    meet, so it is looked for anew. One of the ``turns`` is a turn of the trend at its own place."""
    told: list[tuple[str, int]] = []
    for cut, b in zip(cuts, [*cuts[1:], lines.n]):
        a = told[-1][1] if told else 0
        corner = _best(lines.bend, a, b, least)
        if cut in alike:
            told.append(("trend", corner))
        elif cut in turns:
            told.append(("trend", cut))
        elif jumps or lines.bend(a, cut, b) >= lines.jump(a, cut, b):
            told.append(("level", cut))
        else:
            close = lines.bend(a, corner, b) <= 1.25 * lines.split(a, cut, b) + lines.rounding
            told.append(("trend", corner if close else cut))
    return told


def _bends(lines: _Lines, a: int, cut: int, b: int, least: int) -> bool:
    """Whether one line with a corner gains nearly as much as two lines do."""
    one, two, bent = lines.left(a, b), lines.split(a, cut, b), lines.bend(a, _best(lines.bend, a, b, least), b)
    gain, asked = (math.log((one + lines.rounding) / (rest + lines.rounding)) for rest in (bent, two))
    return gain >= 0.8 * asked


def _turns(lines: _Lines, a: int, cut: int, b: int, apart: float) -> bool:
    """Whether the lines on both sides of a cut run ``apart`` over the shorter of them."""
    (xx, xy, _), (xx2, xy2, _) = lines.spread(a, cut), lines.spread(cut, b)
    shorter = min(lines.px[cut - 1] - lines.px[a], lines.px[b - 1] - lines.px[cut])
    return min(xx, xx2) > 1e-12 and abs(xy2 / xx2 - xy / xx) * shorter >= apart


def _hanging(alike: float, left: float, n: int) -> float:
    """How closely a value hangs on the one before it: the correlation of what ``n`` points leave, from the sum ``alike`` of
    the products of neighbours and the sum ``left`` of the squares. What was fitted takes a part of it away, and it is an
    estimate."""
    hanging = min(max((alike / left + 4 / n) / max(1 - 8 / n, 0.25), 0.0), 1.0)
    return min(hanging + 1.3 * math.sqrt((1 - hanging * hanging) / n) + 1.3 / n, 1.0)


def _jumps(lines: _Lines, a: int, cut: int, b: int, size: float, around: int) -> bool:
    """Whether the values between two other cuts a and b jump at this one by half of ``size`` or more, or go up and down
    smoothly. They jump when they do so from one point to the next, five times as far as they usually move, or when a curve
    of the third degree through the points around it leaves clearly more without a jump than with one. ``around`` are the
    points on each side that told the levels."""
    a, b = max(a, cut - max(CURVE, 2 * around)), min(b, cut + max(CURVE, 2 * around))
    moves = [(q - p) / size for p, q in pairwise(lines.py[a:b])]
    if moves[cut - a - 1] >= max(0.5, 5 * quantile(sorted(map(abs, moves)), 0.5)):
        return True
    middle, half = lines.px[cut], max(lines.px[b - 1] - lines.px[cut], lines.px[cut] - lines.px[a]) or 1.0
    at, rest, jump = [(x - middle) / half for x in lines.px[a:b]], lines.py[a:b], [0.0] * (cut - a) + [1.0] * (b - cut)

    def without(row: list[float], curves: Sequence[Sequence[float]]) -> list[float]:
        """What is left of a row when its share of each curve is taken out."""
        for curve in curves:
            shared = math.fsum(p * q for p, q in zip(row, curve))
            row = [p - shared * q for p, q in zip(row, curve)]
        return row

    curves: list[list[float]] = []
    for power in range(4):
        curve = without([x**power for x in at], curves)
        long = math.sqrt(math.fsum(p * p for p in curve))
        if long > 1e-6:  # a few times that repeat do not make a curve of this degree
            curves.append([p / long for p in curve])
    rest, jump = without(rest, curves), without(jump, curves)
    squares = math.fsum(p * p for p in jump)
    if squares < 1e-9:  # the curve can jump there itself
        return True
    height = math.fsum(p * q for p, q in zip(rest, jump)) / squares
    left = [p - height * q for p, q in zip(rest, jump)]
    one, two = (math.fsum(p * p for p in row) for row in (rest, left))
    if two <= lines.rounding:
        return one > lines.rounding
    hanging = _hanging(math.fsum(p * q for p, q in pairwise(left)), two, b - a)
    return 2 * height / size >= 1 and math.log(one / two) * max(b - a - 8, 0) * (1 - hanging) / (1 + hanging) >= JUMP


def _calm(values: Sequence[float]) -> list[float]:
    """The values, those far from the ones around them put back among them: a spike is no lasting change. Where most
    values are the same as the ones around them, as in a list of prices, what is far follows from the others."""
    window = 2 * max(2, min(len(values) // 20, 50)) + 1
    middles = rolling_median(values, window)
    apart = [abs(v - m) for v, m in zip(values, middles)]
    usual, around, others = quantile(sorted(apart), 0.5), rolling_median(apart, window), usual_distance(apart)
    return [m if d > 5 * (1.4826 * max(usual, near) or others) else v for v, m, d, near in zip(values, middles, apart, around)]


def from_pieces(xs: Sequence[float], ys: Sequence[float], changes: Sequence[Change]) -> list[float]:
    """How far each value is from the straight piece between the changes on which it lies."""
    lines = _Lines(xs, ys)
    return [d * lines.height for a, b in pairwise([0, *(change.at for change in changes), lines.n]) for d in lines.apart(a, b)]


def jumps_at(xs: Sequence[float], ys: Sequence[float], a: int, at: int, b: int, near: int) -> bool:
    """Whether the values between two other changes a and b jump at this one, and do not go up or down smoothly. ``near``
    points tell the levels on each side."""
    lines = _Lines(xs[a:b], _calm(ys[a:b]))
    size = usual_level(ys[at : min(b, at + near)]) - usual_level(ys[max(a, at - near) : at])
    return size != 0 and _jumps(lines, 0, at - a, b - a, size / lines.height, near)


def least_jump(ys: Sequence[float], sensitivity: str = "normal") -> float:
    """How far apart the levels on both sides of a jump have to be to show it."""
    calm = _calm(ys)
    middle = math.fsum(calm) / len(calm)
    return 1.5 * SENSITIVITY[sensitivity].move * math.sqrt(math.fsum((y - middle) ** 2 for y in calm) / len(calm))


def lasting_changes(xs: Sequence[float], ys: Sequence[float], sensitivity: str = "normal", near: int = 0, held: int = 0,
                    year: bool = False, jumps: bool = False) -> list[Change]:
    """The lasting changes of level and of trend, in their order. ``xs`` are the places of the values in time. Levels are
    those of ``near`` points, or of a twentieth of them. The slopes on both sides of a change of trend hold for ``held``
    points at least. A change of level is a jump and no smooth course. In doubt, one that stands alone is told all the
    same, unless a ``year`` may hide in the values. With ``jumps``, every change is one of level."""
    if sensitivity not in SENSITIVITY:
        raise ValueError(f"the sensitivity is one of {', '.join(SENSITIVITY)}, not {sensitivity!r}")
    rule, n = SENSITIVITY[sensitivity], len(ys)
    if n < FEWEST:
        return []
    step = math.ceil(n / 2000) if n > 4000 else 1  # in a long series, points are taken together
    if step > 1:
        parts = range(0, n - step + 1, step)
        lines = _Lines([math.fsum(xs[i : i + step]) / step for i in parts], _calm([quantile(sorted(ys[i : i + step]), 0.5) for i in parts]))
    else:
        lines = _Lines(xs, _calm(ys))
    if lines.left(0, lines.n) <= 2 * lines.rounding:
        return []
    least, around = max(4, lines.n // 25), near or max(10, n // 20)
    moved = 1.5 * rule.move * math.sqrt(lines.variance) * lines.height  # what a jump has to show in the levels

    @cache
    def place(a: int, cut: int, b: int) -> int:
        """The first point after a jump, looked for among all points when they were taken together."""
        if step == 1:
            return cut
        first, last = max(a, cut - 20) * step, min(b, cut + 20) * step
        return first + _best(_Lines(xs[first:last], _calm(ys[first:last])).split, 0, last - first, 2)

    cuts, alike, turns = _first_cuts(lines, min(CUTS, lines.n // least - 1), least), set[int](), set[int]()
    found: list[Change] = []
    while cuts:
        strengths, found = _strengths(lines, cuts, rule), []
        if min(strengths) < 1:
            del cuts[strengths.index(min(strengths))]
            _settle(lines, cuts, least)
            continue
        if (fewer := _joined(lines, cuts, least, rule)) is not None:
            cuts = fewer
            continue
        told = _told(lines, cuts, least, alike, turns, jumps)
        for (_, a), (kind, cut), b, strength in zip([("", 0), *told], told, [*cuts[1:], lines.n], strengths):
            found.append(Change(place(a, cut, b) if kind == "level" else cut * step, kind, strength, moved))
        ends = [0, *(change.at for change in found), n]
        brief = [k for k, (a, at, b) in enumerate(zip(ends, ends[1:], ends[2:])) if found[k].kind == "trend" and min(at - a, b - at) < held]
        if brief:
            del cuts[min(brief, key=lambda k: strengths[k])]
            _settle(lines, cuts, least)
            continue
        levels = [(usual_level(ys[max(a, at - around) : at]), usual_level(ys[at : min(b, at + around)])) for a, at, b in zip(ends, ends[1:], ends[2:])]
        k = next((k for k, (a, cut, b, (old, new)) in enumerate(zip([0, *cuts], cuts, [*cuts[1:], lines.n], levels)) if found[k].kind == "level"
                  and (abs(new - old) < moved or not _jumps(lines, a, cut, b, (new - old) / lines.height, around // step))), None)
        if k is None:
            break
        a, b = [0, *cuts][k], [*cuts, lines.n][k + 1]
        if not jumps and _bends(lines, a, cuts[k], b, least):
            alike.add(cuts[k])
            continue
        if len(cuts) == 1 and not year and abs(levels[k][1] - levels[k][0]) >= moved:
            break  # without it, nothing would tell that the levels differ
        fewer = _settle(lines, [*cuts[:k], *cuts[k + 1 :]], least)
        # a turn of the trend that the other cuts lean on stays: without it they would go as well
        if not jumps and fewer and _turns(lines, a, cuts[k], b, moved / lines.height) and min(_strengths(lines, fewer, rule)) < 1:
            turns.add(cuts[k])
        else:
            cuts = fewer
    return found if cuts else []  # when the last one was dropped, it is still in the list
