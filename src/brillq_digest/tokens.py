"""How many tokens a text takes, estimated without a tokenizer or counted with one, and texts that keep to a number of them."""

from __future__ import annotations

import re
import sys
import warnings
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache, partial
from importlib import import_module
from itertools import accumulate
from pathlib import Path
from typing import Any

_LATIN = r"\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u024f\u1e00-\u1eff"
_SIGNS = r"\u0300-\u036f\u0591-\u065f\u0900-\u109f\u1780-\u17ff"  # accents and vowels that are written above and below letters
# Where o200k_base, the tokenizer of GPT-4o and GPT-5, cuts a text before it looks for its tokens: words with the
# character before them, groups of three digits, punctuation with the space before it and the line break after it.
_PIECE = re.compile(rf"(?:[^\r\n\w{_SIGNS}]|_)?(?:[A-Z]*[a-z{_LATIN}]+|[A-Z]+|(?:[^\W\d_A-Za-z{_LATIN}]|[{_SIGNS}])+)"
                    r"|[0-9]{1,3}| ?(?:[^\s\w]|_)+[\r\n/]*|\s*[\r\n]+|\s+(?!\S)|\s+|\w")
_SIGN = re.compile(f"[{_SIGNS}]")
# What the words cost is fitted to o200k_base, with digests of public tables and with texts in 27 languages. How far the
# estimate is off for other digests stands in https://github.com/brillQ-today/brillq-digest/tree/main/validation
_OTHER_LETTERS = (("\u3040", 0.79), ("\u0530", 0.37), ("\u0400", 0.28), ("\u0370", 0.42), ("\u0250", 1.0))  # from Chinese to Cyrillic and Greek
_LETTERS = {**dict.fromkeys("jkvwz", 1.12), **dict.fromkeys("afghilmpsuy", 0.55), **dict.fromkeys("bcdenoqrtx", 0.0)}
# Shorter pieces than tokenizers make of words: five letters, two capitals, two letters of other alphabets. Digests are
# laid out by their number, which stays above the real count unless the names in the data are very odd.
_SHORT = re.compile(r"[A-Z]?[a-z]{1,5}|[A-Z]{1,2}|[0-9]{1,3}|[\u0370-\u1dff]{1,2}|[^\W\d_]|\s(?=\d)|_{1,16}|[!-/:-@\[-^`{-~]{1,3}|[^\w\s]|\n")
_LONG = 500_000  # characters read at once; tiktoken breaks down on a million spaces
ROUNDS = 10  # how often a digest is laid out to fill a budget that a tokenizer counts; smaller ones follow when none has fitted
NAME_LENGTH, NAME_TOKENS = 60, 30  # what the name of a table, a column or a series may take


class BudgetWarning(UserWarning):
    """Even the shortest digest of the data takes more tokens than the budget."""


def _cost(piece: str) -> float:
    """What a piece costs: one token, unless it is a word with many letters that are rare in English, or odd punctuation."""
    last = piece[-1]
    if last > "\u024f" and not "\u1e00" <= last <= "\u1eff" and (last.isalpha() or _SIGN.match(last)):
        return max(1.0, len(piece.strip()) * next(cost for first, cost in _OTHER_LETTERS if last >= first))
    if not last.isalpha():
        return 2.0 if len(set(piece.strip())) > 2 and len(piece.strip()) > 3 else 1.0
    inside = 0.0 if piece[0] == " " else 0.55  # a word within a name, or after a quote, is less common than one after a space
    letters = piece if piece[0].isalpha() else piece[1:]
    if letters.isupper() and len(letters) > 1:
        return max(1.0, 0.37 * len(letters) + 0.18 + inside)
    return max(1.0, sum(_LETTERS.get(letter, 1.35) for letter in letters.lower()) - 1.31 + inside, len(letters) / 12)


def _add_up(pieces: re.Pattern[str], cost: Callable[[str], float], text: str) -> int:
    if len(text) > _LONG:  # its first part stands for the rest
        return round(_add_up(pieces, cost, text[:_LONG]) * len(text) / _LONG)
    return round(sum(number * cost(piece) for piece, number in Counter(pieces.findall(text)).items()))


def most_tokens(text: str) -> int:
    """How many tokens a text may take. :func:`count_tokens` is nearer to the real count, but as often below it as above."""
    return _add_up(_SHORT, lambda piece: 1, text)


@dataclass(frozen=True)
class TokenCounter:
    """A way to count tokens: its name and its function. ``most`` tells for an estimate how many tokens there may be."""

    name: str
    count: Callable[[str], int]
    most: Callable[[str], int] | None = None

    @property
    def how(self) -> str:
        return "estimated" if self.most else f"counted by {self.name}"

    def told(self, number: int) -> str:
        """``about 412 tokens`` for an estimate, and ``412 tokens`` for a count."""
        return f"{'about ' if self.most else ''}{number:,} tokens"


Tokens = str | Callable[[str], int] | TokenCounter
ESTIMATE = TokenCounter("estimate", partial(_add_up, _PIECE, _cost), most_tokens)
DIGITS = TokenCounter("digits", partial(_add_up, _PIECE, lambda piece: len(piece) if piece.isdigit() else _cost(piece)),
                      partial(_add_up, _SHORT, lambda piece: len(piece) if piece.isdigit() else 1))


def token_counter(method: Tokens = ESTIMATE) -> TokenCounter:
    """The way to count that ``method`` names:

    - ``"estimate"``: about as many tokens as GPT-4o and GPT-5 read, and other models that read numbers in groups of
      three digits;
    - ``"digits"``: the same for models that read every digit as a token, such as Gemma, Qwen and Mistral;
    - an encoding or a model that the package tiktoken knows, such as ``"o200k_base"`` or ``"gpt-4o"``;
    - the path of a ``tokenizer.json``, which the package tokenizers reads;
    - a function from a text to a number, for example one that asks the API of a provider. It is asked a few times for
      each digest."""
    if isinstance(method, TokenCounter):
        return method
    if not isinstance(method, str):
        return TokenCounter(getattr(method, "__name__", type(method).__name__), lru_cache(None)(method))
    for known in (ESTIMATE, DIGITS):
        if method == known.name:
            return known
    if method.endswith(".json"):
        reader = _package("tokenizers", method).Tokenizer
        source = Path(method).read_text(encoding="utf-8")
        try:
            tokenizer = reader.from_str(source)
        except Exception as error:  # the package raises nothing more precise
            raise ValueError(f"{method} is no tokenizer.json: {error}") from None
        return _in_parts(Path(method).name, lambda text: len(tokenizer.encode(text, add_special_tokens=False).ids))
    tiktoken = _package("tiktoken", method)
    encodings = tiktoken.list_encoding_names()
    try:
        name = method if method in encodings else tiktoken.encoding_name_for_model(method)
    except KeyError:
        raise ValueError(f"tiktoken knows no encoding and no model called {method}; its encodings are {', '.join(encodings)}") from None
    try:
        encoding = tiktoken.get_encoding(name)
    except Exception as error:  # of the package that fetches the table
        raise ValueError(f"tiktoken could not download its table for {name}, which it keeps in TIKTOKEN_CACHE_DIR: {str(error)[:200]}") from None
    return _in_parts(name, lambda text: len(encoding.encode_ordinary(text)))


def _package(name: str, method: str) -> Any:
    try:
        return import_module(name)
    except ImportError:
        raise ValueError(f"to count with {method}, install the package {name}: pip install {name}; {ESTIMATE.name} needs no package") from None


def _in_parts(name: str, count: Callable[[str], int]) -> TokenCounter:
    """A counter that hands a very long text on in parts, and half of a surrogate pair as a question mark."""
    def whole(text: str) -> int:
        text = text.encode("utf-8", "replace").decode("utf-8")
        return sum(count(text[at : at + _LONG]) for at in range(0, len(text), _LONG))

    return TokenCounter(name, lru_cache(None)(whole))


def count_tokens(text: str, tokens: Tokens = ESTIMATE) -> int:
    """How many tokens a language model reads in ``text``. ``tokens`` says how to count: see :func:`token_counter`.

    The estimate cuts a text as the tokenizer of GPT-4o and GPT-5 does, which gives the numbers, spaces and punctuation
    exactly, and guesses only how many tokens a long or rare word takes. A digest has about two characters per token,
    prose about four, so a fixed number of characters per token cannot serve both."""
    return token_counter(tokens).count(text)


def shorten(name: object, room: float = NAME_TOKENS) -> str:
    """A name on one line, in at most ``room`` tokens. A long one keeps its beginning and its end, because the
    names in one table often differ only at the end."""
    text = " ".join(str(name).split())
    if not text or (len(text) <= NAME_LENGTH and most_tokens(text) <= room):
        return text
    for kept in range(min(len(text), NAME_LENGTH) - 3, 2, -1):
        end = kept // 3
        short = f"{text[: kept - end]}...{text[len(text) - end :]}"
        if most_tokens(short) <= room:
            return short
    return text[:1] + "..."


def call(names: Iterable[object]) -> dict[str, str]:
    """What the digest calls each of these: its name, shortened when it is long. Names that then look the same get
    their number in the table."""
    short = {str(name): shorten(name) for name in names}
    often = Counter(short.values())
    return {name: f"{text} #{number}" if often[text] > 1 else text for number, (name, text) in enumerate(short.items(), 1)}


def name_some(names: Sequence[str], room: float) -> str:
    """As many of the names as ``room`` tokens can hold, with dots for the others. Nothing when not even the first
    one fits."""
    spent = list(accumulate(most_tokens(name) + 1 for name in names))
    shown = sum(cost + 1 <= room for cost in spent)  # every name with its comma, and one more for the dots
    return ", ".join([*names[:shown], *["..."] * (shown < len(names))]) if shown else ""


def outside(beside: Mapping[str, object], comment: str, room: float) -> list[str]:
    """What the data says next to its rows and above its header, in lines of at most ``room`` tokens each."""
    lines = []
    given = [f"{shorten(name)}={shorten(value)}" for name, value in beside.items()]
    if said := name_some(given, room - 6):
        lines.append(f"Next to the rows: {said}.")
    words, dots = comment.split(), "."
    while words and most_tokens(" ".join(words)) > room - 6:
        words, dots = words[: len(words) * 3 // 4], "..."
    return [*lines, f"Above the header: {' '.join(words)}{dots}"] if words else lines


def overrun(text: str, budget: float, tokens: Tokens = ESTIMATE) -> str:
    """What to say when the shortest digest may take more than the budget, and nothing when it fits."""
    counter = token_counter(tokens)
    needed = (counter.most or counter.count)(text)
    return f"the shortest digest {'may take' if counter.most else 'takes'} {needed} tokens, more than the budget of {budget:g}" if needed > budget else ""


def fitted(render: Callable[[float], str], budget: float, tokens: Tokens) -> str:
    """The longest text of ``render`` that keeps to the budget. ``render`` lays a text out with :func:`most_tokens`. For any
    other way to count, the text is laid out anew until it fills the budget. When not even the shortest text fits, it is
    returned with a ``BudgetWarning`` for the caller."""
    counter = token_counter(tokens)
    text = render(budget) if counter is ESTIMATE else _filled(render, budget, counter.most or counter.count)
    if problem := overrun(text, budget, counter):
        level, frame = 1, sys._getframe(0)
        while frame.f_back is not None and frame.f_globals.get("__package__") == __package__:
            level, frame = level + 1, frame.f_back  # the line to name is the one that called the library
        warnings.warn(problem, BudgetWarning, level)
    return text


def _filled(render: Callable[[float], str], budget: float, count: Callable[[str], int]) -> str:
    """The longest text within the budget that a few attempts find, or the shortest text that there is."""
    best, last, room, low, high = "", "", float(budget), 0.0, float("inf")
    for _ in range(ROUNDS):
        text = render(room)
        needed = max(count(text), 1)
        if needed > budget:
            high = room
        elif text == best and high == float("inf"):  # there is nothing more to tell
            break
        else:
            best, low = text, room
        if needed == budget:  # not one token is left
            break
        room *= budget / needed
        if text == last or not low < room < high:  # a little less room can lay out the same text: then a longer step
            room = (low + high) / 2
        if best and high - low < 0.01 * budget:
            break
        last = text
    while not best and high > 1:  # nothing has fitted yet, and there may be more to tell than the first line
        high /= 2
        text = render(high)
        best = text if count(text) <= budget else ""
    return best or render(0)
