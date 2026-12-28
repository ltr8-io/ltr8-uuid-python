"""
The one form of a UUID's text, RFC 9562 section 4, read from a ``str`` or from octets: the range,
the 128 bits of a text in the form, and why a text is not. Nothing here raises a refusal or makes a
``uuid.UUID``: a read answers the bits, or None, so that a quiet read and a check make no exception,
and only a read that refuses asks why.
"""

import re
from collections.abc import Callable
from operator import index
from typing import NamedTuple, TypeAlias, TypeGuard, cast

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


def is_str(text: object) -> TypeGuard[str]:
    """
    Whether ``text`` is a ``str``, of a subclass or not, by its type: ``isinstance`` asks an
    object's ``__class__`` where its type fails, which an object may answer itself.
    """
    return issubclass(type(text), str)


def octets_of(text: object) -> Octets:
    """
    The text as octets, or a ``TypeError`` where ``text``, which is no ``str``, is no octets either:
    by its type, as ``is_str`` says.
    """
    if not issubclass(type(text), bytes | bytearray | memoryview):
        raise TypeError(
            f"the text must be a str, bytes, a bytearray or a memoryview, not {type(text).__name__}"
        )
    return cast(Octets, text)


# What ``memoryview`` asks of a buffer, ``inspect.BufferFlags.FULL_RO``: its format, its shape and
# its strides, read only.
_FULL_RO = 0x11C
# The buffers of the built-in types, from Python 3.12, where a class may give one of its own by
# ``__buffer__``, which ``memoryview`` and every reader of a buffer would then call. Before it no
# class of Python's can, and ``memoryview`` reads the built-in's.
_BYTES_BUFFER: Callable[[bytes, int], memoryview] | None = getattr(bytes, "__buffer__", None)
_BYTEARRAY_BUFFER: Callable[[bytearray, int], memoryview] | None = getattr(
    bytearray, "__buffer__", None
)


def _buffer(octets: Octets) -> memoryview:
    """
    A view of the octets, taken by the buffer of the built-in type they are and never through a
    subclass's methods. A ``memoryview`` has no subclass.
    """
    kind = type(octets)
    if kind is bytes or kind is bytearray or kind is memoryview or _BYTES_BUFFER is None:
        return memoryview(octets)
    if issubclass(kind, bytes):
        return _BYTES_BUFFER(octets, _FULL_RO)  # type: ignore[arg-type]
    if _BYTEARRAY_BUFFER is None:
        raise AssertionError("bytearray has a buffer where bytes has one")
    return _BYTEARRAY_BUFFER(octets, _FULL_RO)  # type: ignore[arg-type]


def byte_view(octets: Octets) -> memoryview:
    """
    The octets as one view of bytes, which the caller releases, so that a ``bytearray`` can be
    resized after a read, a refused one among them. Made with no ``with``, so that a quiet read
    raises nothing, not even a generator's end. The octets are taken through the buffer of
    ``bytes`` or ``bytearray`` itself: from Python 3.12 a class may give ``memoryview`` a buffer of
    its own by ``__buffer__``, which would read other octets.
    """
    whole = _buffer(octets)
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
