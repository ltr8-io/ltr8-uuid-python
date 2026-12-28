"""
The one form of a UUID's text, RFC 9562 section 4, read from a ``str`` or from octets: the range,
the 128 bits of a text in the form, and why a text is not. Nothing here raises a refusal or makes a
``uuid.UUID``: a read answers the bits, or None, so that a quiet read and a check make no exception,
and only a read that refuses asks why.
"""

import re
from operator import index
from typing import NamedTuple, TypeAlias

from ._errors import Reason

Octets: TypeAlias = bytes | bytearray | memoryview

LENGTH = 36
_PATTERN = "-".join(f"[0-9A-Fa-f]{{{width}}}" for width in (8, 4, 4, 4, 12))
# The places of the hyphens, and the digits between them. A digit is written as a range of ASCII:
# \d, str.isdigit and int() take the digits of every script.
_FORM = re.compile(_PATTERN)
_FORM_OCTETS = re.compile(_PATTERN.encode("ascii"))
_HYPHENS = frozenset({8, 13, 18, 23})
# A character of a ``str`` and an octet of octets alike: a ``str`` is looked at by character, and
# octets by the ``int`` each is.
_DIGITS = frozenset("0123456789abcdefABCDEF") | frozenset(b"0123456789abcdefABCDEF")
_HYPHEN = frozenset({"-", 0x2D})


class SyntaxFault(NamedTuple):
    """Why a range is no UUID: the reason, and its index into the whole text."""

    reason: Reason
    at: int


def clamp(size: int, pos: int, endpos: int) -> tuple[int, int]:
    """
    The range that ``pos`` and ``endpos`` give of a text of ``size``, each held to it as ``re``
    holds them. Where ``endpos`` is before ``pos`` the range is empty, at ``pos``.
    """
    start = min(max(index(pos), 0), size)
    return start, max(min(index(endpos), size), start)


def check_octets(text: object) -> None:
    """A ``TypeError`` where ``text``, which is no ``str``, is no octets either."""
    if not isinstance(text, bytes | bytearray | memoryview):
        raise TypeError(
            f"the text must be a str, bytes, a bytearray or a memoryview, not {type(text).__name__}"
        )


def byte_view(octets: Octets) -> memoryview:
    """
    The octets as one view of bytes, which the caller releases, so that a ``bytearray`` can be
    resized after a read, a refused one among them. Made with no ``with``, so that a quiet read
    raises nothing, not even a generator's end. The view is the buffer's, so no method of a
    subclass of ``bytes`` or ``bytearray`` is called.
    """
    whole = memoryview(octets)
    if not whole.c_contiguous:
        whole.release()
        raise TypeError("the octets must be one run of bytes")
    if whole.format == "B" and whole.ndim == 1:
        return whole
    if whole.itemsize != 1:
        whole.release()
        raise TypeError("the octets must be a run of bytes, not of wider items")
    view = whole.cast("B")
    whole.release()
    return view


def bits(text: str, start: int, end: int) -> int | None:
    """The 128 bits that the range of a ``str`` is, or None where it is not of the form."""
    # ``re`` reads a ``str`` subclass as the code points it is, and calls none of its methods.
    match = _FORM.fullmatch(text, start, end)
    if match is None:
        return None
    return int(str.replace(match[0], "-", ""), 16)


def octet_bits(view: memoryview, start: int, end: int) -> int | None:
    """The 128 bits that the range of the octets is, or None. An octet beyond ASCII is none."""
    if _FORM_OCTETS.fullmatch(view, start, end) is None:
        return None
    return int(bytes(view[start:end]).replace(b"-", b""), 16)


def fault(text: str, start: int, end: int) -> SyntaxFault:
    """Why the range of a ``str``, which is not of the form, is not."""
    # An instance of a subclass is taken once, its part as a plain ``str`` by ``str``'s own method:
    # its ``__getitem__`` is its own. A ``str`` is looked at in place.
    if type(text) is str:
        return _walk(text, start, start, end)
    return _walk(str.__getitem__(text, slice(start, min(end, start + LENGTH))), 0, start, end)


def octet_fault(view: memoryview, start: int, end: int) -> SyntaxFault:
    """Why the range of the octets, which is not of the form, is not."""
    return _walk(view, start, start, end)


def _walk(seen: str | memoryview, first: int, start: int, end: int) -> SyntaxFault:
    """
    The first place out of the form, looked for in at most 36 characters or octets from ``first``
    of ``seen``, whose ``first`` is ``start`` of the text, so that the cost of a refusal does not
    grow with a longer text.
    """
    for place in range(min(end - start, LENGTH)):
        found = seen[first + place]
        if place in _HYPHENS:
            if found not in _HYPHEN:
                return SyntaxFault("SEPARATOR", start + place)
        elif found not in _DIGITS:
            return SyntaxFault("DIGIT", start + place)
    if end - start < LENGTH:
        return SyntaxFault("LENGTH", end)
    if end - start == LENGTH:
        raise AssertionError("a range of 36 in the form was refused")
    return SyntaxFault("LENGTH", start + LENGTH)
