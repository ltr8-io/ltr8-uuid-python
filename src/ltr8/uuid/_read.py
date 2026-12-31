"""
The three forms of a UUID's text, read from a ``str`` or from octets: the range, the 128 bits of a
text in a form, the text of 128 bits, and why a text is not of a form. Nothing here raises a
refusal or makes a ``uuid.UUID``: a read answers the bits, or None, so that a quiet read and a
check make no exception, and only a read that refuses asks why.
"""

import re
from collections.abc import Callable, Mapping
from operator import index
from typing import NamedTuple, TypeAlias, TypeGuard, cast, final

from ._errors import Reason

Octets: TypeAlias = bytes | bytearray | memoryview

_PATTERN = "-".join(f"[0-9A-Fa-f]{{{width}}}" for width in (8, 4, 4, 4, 12))
# The places of the hyphens, and the digits between them. A digit is written as a range of ASCII:
# \d, str.isdigit and int() take the digits of every script.
_FORM = re.compile(_PATTERN)
_FORM_OCTETS = re.compile(_PATTERN.encode("ascii"))
_COMPACT = re.compile("[0-9A-Fa-f]{32}")
_COMPACT_OCTETS = re.compile(b"[0-9A-Fa-f]{32}")
_BRACED = re.compile(f"\\{{{_PATTERN}\\}}")
_BRACED_OCTETS = re.compile(_BRACED.pattern.encode("ascii"))
# A character of a ``str`` and an octet of octets alike: a ``str`` is looked at by character, and
# octets by the ``int`` each is.
_DIGITS = frozenset("0123456789abcdefABCDEF") | frozenset(b"0123456789abcdefABCDEF")
_HYPHEN: frozenset[str | int] = frozenset({"-", 0x2D})
_OPEN: frozenset[str | int] = frozenset({"{", 0x7B})
_CLOSE: frozenset[str | int] = frozenset({"}", 0x7D})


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


def _hyphenated(text: str, start: int, end: int) -> int | None:
    # ``re`` reads a ``str`` subclass as the code points it is, and calls none of its methods.
    match = _FORM.fullmatch(text, start, end)
    if match is None:
        return None
    return int(str.replace(match[0], "-", ""), 16)


def _compact(text: str, start: int, end: int) -> int | None:
    match = _COMPACT.fullmatch(text, start, end)
    if match is None:
        return None
    return int(match[0], 16)


def _braced(text: str, start: int, end: int) -> int | None:
    if _BRACED.fullmatch(text, start, end) is None:
        return None
    # The 36 characters inside the braces, taken by ``str``'s own method, and no group of the
    # pattern: a match with a group is larger, and a braced read allocates no more than a
    # hyphenated one.
    return int(str.replace(str.__getitem__(text, slice(start + 1, end - 1)), "-", ""), 16)


def _octets_hyphenated(view: memoryview, start: int, end: int) -> int | None:
    if _FORM_OCTETS.fullmatch(view, start, end) is None:
        return None
    return int(bytes(view[start:end]).replace(b"-", b""), 16)


def _octets_compact(view: memoryview, start: int, end: int) -> int | None:
    if _COMPACT_OCTETS.fullmatch(view, start, end) is None:
        return None
    return int(bytes(view[start:end]), 16)


def _octets_braced(view: memoryview, start: int, end: int) -> int | None:
    if _BRACED_OCTETS.fullmatch(view, start, end) is None:
        return None
    return int(bytes(view[start + 1 : end - 1]).replace(b"-", b""), 16)


def _spelt_hyphenated(number: int) -> str:
    digits = f"{number:032x}"
    return f"{digits[:8]}-{digits[8:12]}-{digits[12:16]}-{digits[16:20]}-{digits[20:]}"


def _spelt_compact(number: int) -> str:
    return f"{number:032x}"


def _spelt_braced(number: int) -> str:
    digits = f"{number:032x}"
    # Joined from a tuple: an f-string of eleven parts takes a buffer of its own on the heap, and a
    # braced write allocates no more than a hyphenated one but its two braces.
    return "".join(
        (
            "{",
            digits[:8],
            "-",
            digits[8:12],
            "-",
            digits[12:16],
            "-",
            digits[16:20],
            "-",
            digits[20:],
            "}",
        )
    )


@final
class Shape:
    """
    One form of the text: its length, the places that hold no digit and the one character each
    takes, the 128 bits of a range of a ``str`` and of octets, or None where the range is not of the
    form, and the text of 128 bits in lower case. Each digit is judged as ASCII's, and the bits are
    made by ``int`` of a run already judged, so that no sign, underscore, space, ``0x`` or digit of
    another script is read. ``named`` and ``noun`` word the library's messages.
    """

    # Slots, and not a named tuple: a read looks a function up here, and a slot is the quicker.
    __slots__ = ("bits", "length", "named", "noun", "octet_bits", "places", "spelt")

    def __init__(  # noqa: PLR0913, PLR0917 -- each part of a form
        self,
        length: int,
        places: Mapping[int, frozenset[str | int]],
        bits: Callable[[str, int, int], int | None],
        octet_bits: Callable[[memoryview, int, int], int | None],
        spelt: Callable[[int], str],
        named: Mapping[int, str],
        noun: str,
    ) -> None:
        self.length = length
        self.places = places
        self.bits = bits
        self.octet_bits = octet_bits
        self.spelt = spelt
        self.named = named
        self.noun = noun


def _hyphens(first: int) -> dict[int, str]:
    return {first + place: "hyphen" for place in (8, 13, 18, 23)}


HYPHENATED = Shape(
    36,
    dict.fromkeys(_hyphens(0), _HYPHEN),
    _hyphenated,
    _octets_hyphenated,
    _spelt_hyphenated,
    _hyphens(0),
    "a UUID",
)
_BRACES = {0: "opening brace"} | _hyphens(1) | {37: "closing brace"}
SHAPES: Mapping[str, Shape] = {
    "HYPHENATED": HYPHENATED,
    "COMPACT": Shape(32, {}, _compact, _octets_compact, _spelt_compact, {}, "a compact UUID"),
    "BRACED": Shape(
        38,
        dict.fromkeys(_hyphens(1), _HYPHEN) | {0: _OPEN, 37: _CLOSE},
        _braced,
        _octets_braced,
        _spelt_braced,
        _BRACES,
        "a braced UUID",
    ),
}


def fault(shape: Shape, text: str, start: int, end: int) -> SyntaxFault:
    """Why the range of a ``str``, which is not of the form, is not."""
    # An instance of a subclass is taken once, its part as a plain ``str`` by ``str``'s own method:
    # its ``__getitem__`` is its own. A ``str`` is looked at in place.
    if type(text) is str:
        return _walk(shape, text, start, start, end)
    part = str.__getitem__(text, slice(start, min(end, start + shape.length)))
    return _walk(shape, part, 0, start, end)


def octet_fault(shape: Shape, view: memoryview, start: int, end: int) -> SyntaxFault:
    """Why the range of the octets, which is not of the form, is not."""
    return _walk(shape, view, start, start, end)


def _walk(shape: Shape, seen: str | memoryview, first: int, start: int, end: int) -> SyntaxFault:
    """
    The first place out of the form, looked for in at most the form's length of characters or
    octets from ``first`` of ``seen``, whose ``first`` is ``start`` of the text, so that the cost of
    a refusal does not grow with a longer text.
    """
    length = shape.length
    places = shape.places
    for place in range(min(end - start, length)):
        found = seen[first + place]
        if place in places:
            if found not in places[place]:
                return SyntaxFault("SEPARATOR", start + place)
        elif found not in _DIGITS:
            return SyntaxFault("DIGIT", start + place)
    if end - start < length:
        return SyntaxFault("LENGTH", end)
    if end - start == length:
        raise AssertionError("a range of the form's length in the form was refused")
    return SyntaxFault("LENGTH", start + length)
