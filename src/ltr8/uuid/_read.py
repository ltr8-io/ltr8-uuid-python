"""The one form of a UUID's text, RFC 9562 section 4, and its read."""

import re
import sys
from operator import index
from uuid import UUID

from ._errors import UuidSyntaxError

_LENGTH = 36
# The places of the hyphens, and the digits between them. A digit is written as a range of ASCII:
# \d, str.isdigit and int() take the digits of every script.
_FORM = re.compile("-".join(f"[0-9A-Fa-f]{{{width}}}" for width in (8, 4, 4, 4, 12)))
_HYPHENS = frozenset({8, 13, 18, 23})
_DIGITS = frozenset("0123456789abcdefABCDEF")


def span(text: str, pos: int, endpos: int) -> tuple[int, int]:
    """
    The range of ``text`` that ``pos`` and ``endpos`` give, each held to the text as ``re`` holds
    it. Where ``endpos`` is before ``pos`` the range is empty, at ``pos``.
    """
    # A ``str`` is asked its length as it is. An instance of a subclass is asked by ``str``'s own
    # method, since its ``__len__`` is its own.
    if type(text) is str:
        size = len(text)
    elif isinstance(text, str):
        size = str.__len__(text)
    else:
        raise TypeError(f"the text must be a str, not {type(text).__name__}")
    start = min(max(index(pos), 0), size)
    return start, max(min(index(endpos), size), start)


def read(text: str, pos: int = 0, endpos: int = sys.maxsize) -> UUID:
    """The UUID that the range of the text is, or the refusal of it."""
    start, end = span(text, pos, endpos)
    match = _FORM.fullmatch(text, start, end)
    if match is None:
        raise _refusal(text, start, end)
    return UUID(int=int(match[0].replace("-", ""), 16))


def _refusal(text: str, start: int, end: int) -> UuidSyntaxError:
    """
    Why the range is no UUID. It looks at 36 characters at most, so the cost of a refusal does not
    grow with a longer text. Its message states the reason, the index and the length, and nothing
    of the characters.
    """
    # An instance of a subclass is taken once, its part as a plain ``str`` by ``str``'s own method:
    # its ``__getitem__`` is its own. A ``str`` is read as it is.
    first = start
    if type(text) is not str:
        text, first = str.__getitem__(text, slice(start, min(end, start + _LENGTH))), 0
    for place in range(min(end - start, _LENGTH)):
        found = text[first + place]
        if place in _HYPHENS:
            if found != "-":
                return UuidSyntaxError(
                    f"no hyphen at index {start + place}", "SEPARATOR", start + place
                )
        elif found not in _DIGITS:
            return UuidSyntaxError(
                f"no hexadecimal digit at index {start + place}", "DIGIT", start + place
            )
    # A ``str`` is of code points, so the length of the range is its length in code points.
    length = end - start
    if length < _LENGTH:
        return UuidSyntaxError(
            f"the text has {length} characters, and ends at index {end}, before the 36 of a UUID",
            "LENGTH",
            end,
        )
    if length == _LENGTH:
        raise AssertionError("a range of 36 characters in the form was refused")
    return UuidSyntaxError(
        f"the text has {length} characters, and goes on past the 36 of a UUID, at index "
        f"{start + _LENGTH}",
        "LENGTH",
        start + _LENGTH,
    )
