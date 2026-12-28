"""
The format as a caller meets it: a refusal of its own and what it is handed, the quiet reads that
make no exception, the write rule, the reads of octets, the value function, and a binding made by
shape alone.
"""

import inspect
import random
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import FrameType
from typing import Any, get_type_hints
from uuid import UUID, SafeUUID

import pytest

from ltr8.uuid import (
    UuidConstraintError,
    UuidFormat,
    UuidParserError,
    UuidSyntaxError,
    Variant,
    uuid_timestamp_field,
    uuid_unix_millis,
    uuid_unix_nanos,
    uuid_variant,
)
from tests import STANDARD

_LIBRARY = str(Path(UuidFormat.__init__.__code__.co_filename).parent)

V1 = "c232ab00-9414-11ec-b3c8-9f6bdeced846"
V7 = "017f22e2-79b0-7cc3-98c4-dc0c0c07398f"
NCS = "00000000-0000-0000-0000-000000000000"
NIL_TEXT = NCS
FUTURE = "ffffffff-ffff-ffff-ffff-ffffffffffff"
MICROSOFT = "00000000-0000-4000-c000-000000000046"
_HALF = (1 << 64) - 1


class Caught(Exception):
    """A caller's own refusal, which holds what it was handed."""

    def __init__(self, *handed: object) -> None:
        super().__init__(*handed)
        self.handed = handed


class Refusal:
    """A read or write refusal of the caller's, which answers its own exception with all it is
    handed."""

    def __init__(self) -> None:
        self.calls = 0

    def syntax(self, *handed: object) -> Exception:
        self.calls += 1
        return Caught("syntax", *handed)

    def constraint(self, *handed: object) -> Exception:
        self.calls += 1
        return Caught("constraint", *handed)


def _caught(call: Callable[[], object]) -> tuple[object, ...]:
    with pytest.raises(Caught) as caught:
        call()
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    return caught.value.handed


def _pair(most: int, least: int) -> tuple[int, int]:
    return most, least


def _reads(fmt: UuidFormat) -> list[Callable[..., object]]:
    return [
        fmt.read,
        fmt.read_str,
        lambda text, *rest: fmt.read_value(text, _pair, *rest),
    ]


def test_a_read_refusal_is_handed_the_very_text_the_range_the_format_and_why() -> None:
    refusal = Refusal()
    fmt = UuidFormat(variants=["IETF"], versions=[1], read_refusal=refusal)
    text = "\U0001f600" + V1[:9] + "x" + V1[10:]
    octets = bytearray(text.encode())
    for read in _reads(fmt):
        handed = _caught(lambda read=read: read(text, 1))  # type: ignore[misc]
        assert handed[0] == "syntax"
        assert handed[1] is text
        assert handed[2:] == (1, 37, fmt, "DIGIT", 10)
        handed = _caught(lambda read=read: read(octets, 4))  # type: ignore[misc]
        assert handed[1] is octets
        assert handed[2:] == (4, 40, fmt, "DIGIT", 13)
        view = memoryview(b"[" + V1.encode()[:20])
        handed = _caught(lambda read=read, view=view: read(view, 1, 99))  # type: ignore[misc]
        assert handed[1] is view
        assert handed[2:] == (1, 21, fmt, "LENGTH", 21)
    assert refusal.calls == 9


@pytest.mark.parametrize(
    ("options", "text", "constraint", "variant", "version"),
    [
        ({"variants": ["IETF"]}, NCS, "VARIANTS", "NCS_COMPATIBLE", 0),
        ({"variants": ["IETF"]}, FUTURE, "VARIANTS", "RESERVED_FUTURE", 15),
        ({"variants": ["IETF"]}, MICROSOFT, "VARIANTS", "MICROSOFT_COMPATIBLE", 4),
        ({"versions": [4]}, V1, "VERSIONS", "IETF", 1),
        ({"versions": [4]}, V7.upper(), "VERSIONS", "IETF", 7),
        ({"versions": [4]}, NCS, "VERSIONS", "NCS_COMPATIBLE", 0),
        ({"versions": [0, 15]}, FUTURE, "VERSIONS", "RESERVED_FUTURE", 15),
        ({"versions": [4]}, MICROSOFT, "VERSIONS", "MICROSOFT_COMPATIBLE", 4),
        ({"variants": ["IETF"], "versions": [4]}, MICROSOFT, "VARIANTS", "MICROSOFT_COMPATIBLE", 4),
    ],
)
def test_a_constraint_is_handed_the_variant_and_the_four_version_bits_found(
    options: dict[str, Any], text: str, constraint: str, variant: str, version: int
) -> None:
    # The four bits are handed whatever the variant, as written: a version only in the IETF one.
    reading, writing = Refusal(), Refusal()
    fmt = UuidFormat(**options, read_refusal=reading, write_refusal=writing)
    larger = "id=" + text + ";"
    for read in _reads(fmt):
        handed = _caught(lambda read=read: read(larger, 3, 39))  # type: ignore[misc]
        assert handed == ("constraint", larger, 3, 39, fmt, constraint, variant, version)
    value = UUID(text)
    assert uuid_variant(value) == variant
    assert int(text[14], 16) == version
    lower = text.lower()
    assert _caught(lambda: fmt.write(value)) == (
        "constraint",
        lower,
        fmt,
        constraint,
        variant,
        version,
    )
    assert _caught(lambda: fmt.write_value(value.int >> 64, value.int & _HALF)) == (
        "constraint",
        lower,
        fmt,
        constraint,
        variant,
        version,
    )
    # A write of a text is handed the caller's own, in its case.
    handed = _caught(lambda: fmt.write_str(text))
    assert handed == ("constraint", text, fmt, constraint, variant, version)
    assert handed[1] is text
    assert (reading.calls, writing.calls) == (3, 3)


def test_a_write_refusal_of_a_text_is_handed_the_text_and_why() -> None:
    writing = Refusal()
    fmt = UuidFormat(write_refusal=writing)
    text = V1[:8] + "_" + V1[9:]
    handed = _caught(lambda: fmt.write_str(text))
    assert handed == ("syntax", text, fmt, "SEPARATOR", 8)
    assert handed[1] is text
    assert _caught(lambda: fmt.write_str(V1 + "\U0001f600")) == (
        "syntax",
        V1 + "\U0001f600",
        fmt,
        "LENGTH",
        36,
    )
    assert _caught(lambda: fmt.write_str("")) == ("syntax", "", fmt, "LENGTH", 0)


def test_a_quiet_read_and_the_check_call_no_refusal_and_make_no_exception() -> None:
    reading, writing = Refusal(), Refusal()
    texts: list[str | bytes | bytearray] = [
        V1[:20],
        V1 + "0",
        "{" + V1 + "}",
        V1[:8] + "\ud800" + V1[9:],
        NCS,
        V1.encode()[:35] + b"\xff",
        bytearray(NCS.encode()),
        b"",
    ]
    fmt = UuidFormat(versions=[1], read_refusal=reading, write_refusal=writing)
    for text in texts:
        with _no_exception_raised():
            assert fmt.try_read(text) is None
            assert fmt.try_read_str(text) is None
            assert fmt.try_read_value(text, _pair) is None
            assert fmt.is_valid(text) is False
            if isinstance(text, str):
                assert fmt.is_writable_str(text) is False
    with _no_exception_raised():
        assert fmt.is_writable(UUID(NCS)) is False
        assert fmt.is_writable_value(0, 0) is False
        assert fmt.is_writable_value(1 << 64, 0) is False
        assert fmt.is_writable_value(0, -1) is False
        assert fmt.is_valid(V1) is True
    assert (reading.calls, writing.calls) == (0, 0)


@contextmanager
def _no_exception_raised() -> Iterator[None]:
    # Every exception raised in a frame of Python is an event of the tracer, caught or not. The
    # frames held are this library's, which calls no other library.
    raised: list[str] = []

    def trace(frame: FrameType, event: str, argument: Any) -> Any:
        if event == "exception" and _LIBRARY in frame.f_code.co_filename:
            raised.append(f"{argument[0].__name__} in {frame.f_code.co_name}")
        return trace

    before = sys.gettrace()
    sys.settrace(trace)
    try:
        yield
    finally:
        sys.settrace(before)
    assert raised == []


def test_a_wrong_type_still_raises_from_a_quiet_read_and_a_check() -> None:
    for read in (STANDARD.try_read, STANDARD.try_read_str, STANDARD.is_valid):
        with pytest.raises(TypeError):
            read([V1])  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            read(V1, 1.5)  # type: ignore[arg-type]
    wrong: Any = V1
    with pytest.raises(TypeError, match=r"^the value must be a uuid\.UUID, not str$"):
        STANDARD.is_writable(wrong)
    with pytest.raises(TypeError, match=r"^the value must be a uuid\.UUID, not str$"):
        STANDARD.write(wrong)
    with pytest.raises(TypeError, match="the text must be a str, not bytes"):
        STANDARD.is_writable_str(V1.encode())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="the text must be a str, not UUID"):
        STANDARD.write_str(UUID(V1))  # type: ignore[arg-type]
    for most, least in ((True, 0), (0, False), (1.0, 0), (0, "1"), (None, 0)):
        with pytest.raises(TypeError, match="must be an int"):
            STANDARD.write_value(most, least)  # type: ignore[arg-type]
        with pytest.raises(TypeError, match="must be an int"):
            STANDARD.is_writable_value(most, least)  # type: ignore[arg-type]


def test_halves_outside_their_range_are_a_value_error_and_not_writable() -> None:
    for most, least in ((1 << 64, 0), (0, 1 << 64), (-1, 0), (0, -1), (10**40, 10**40)):
        with pytest.raises(ValueError, match=r"^a half of a UUID is from 0 to 2\*\*64 - 1$") as e:
            STANDARD.write_value(most, least)
        assert not isinstance(e.value, UuidParserError)
        assert STANDARD.is_writable_value(most, least) is False
    assert STANDARD.write_value(_HALF, _HALF) == FUTURE
    assert STANDARD.write_value(0, 0) == NCS


def test_the_librarys_refusals_hold_nothing_of_what_they_are_handed() -> None:
    secret = V1[:20] + "SECRET" + "\U0001f600"
    for call in (
        lambda: STANDARD.read(secret),
        lambda: STANDARD.read(secret.encode()),
        lambda: STANDARD.read_str(bytearray(secret.encode())),
        lambda: UuidFormat(versions=[4]).read(V1),
        lambda: UuidFormat(versions=[4]).read_value(V1.encode(), _pair),
        lambda: STANDARD.write_str(secret),
        lambda: UuidFormat(versions=[4]).write_str(V1),
        lambda: UuidFormat(versions=[4]).write(UUID(V1)),
        lambda: UuidFormat(variants=["NCS_COMPATIBLE"]).write_value(
            0xC232AB00941411EC, 0xB3C89F6BDECED846
        ),
    ):
        with pytest.raises(UuidParserError) as caught:
            call()
        error = caught.value
        assert type(error) in {UuidSyntaxError, UuidConstraintError}
        for held in (str(error), repr(error.args), repr(vars(error))):
            assert "SECRET" not in held
            assert "c232ab00" not in held.lower()
            assert "9414" not in held
        assert all(type(arg) in {str, int} for arg in error.args)
        assert error.__context__ is None
        assert error.__cause__ is None
    # The library's refusal ignores what it is handed but the range's length: the same error for
    # any text.
    read = UuidFormat.DEFAULT_READ_REFUSAL
    one = read.syntax(V1[:5] + "x", 0, 6, STANDARD, "DIGIT", 5)
    two = read.syntax(b"other", 1, 3, UuidFormat(versions=[1]), "DIGIT", 5)
    assert one.args == two.args == ("no hexadecimal digit at index 5", "DIGIT", 5)
    assert read.syntax("abc", 1, 3, STANDARD, "LENGTH", 3).args == (
        "the text has 2 characters, and ends at index 3, before the 36 of a UUID",
        "LENGTH",
        3,
    )
    assert read.syntax(b"abc", 1, 3, STANDARD, "LENGTH", 3).args == (
        "the text has 2 octets, and ends at index 3, before the 36 of a UUID",
        "LENGTH",
        3,
    )
    one = read.constraint(V1, 0, 36, STANDARD, "VERSIONS", "IETF", 1)
    two = read.constraint(b"x", 1, 2, STANDARD, "VERSIONS", "NCS_COMPATIBLE", 9)
    assert one.args == two.args == ("the version is not one the format admits", "VERSIONS")
    write = UuidFormat.DEFAULT_WRITE_REFUSAL
    assert write.constraint(V1, STANDARD, "VARIANTS", "IETF", 1).args == (
        "the variant is not one the format admits",
        "VARIANTS",
    )
    assert write.syntax(V1 + "\U0001f600", STANDARD, "LENGTH", 36).args == (
        "the text has 37 characters, and goes on past the 36 of a UUID, at index 36",
        "LENGTH",
        36,
    )


def test_a_refusal_that_answers_no_exception_is_a_type_error_of_the_host() -> None:
    class Answers:
        def syntax(self, *handed: object) -> object:
            return "no exception"

        def constraint(self, *handed: object) -> object:
            return None

    answers: Any = Answers()
    fmt = UuidFormat(versions=[4], read_refusal=answers, write_refusal=answers)
    for call in (lambda: fmt.read("x"), lambda: fmt.read(V1), lambda: fmt.write(UUID(V1))):
        with pytest.raises(TypeError, match="exceptions must derive from BaseException"):
            call()


def test_a_refused_write_answers_nothing_and_a_written_text_reads_back() -> None:
    rng = random.Random(9562)
    variants = ["NCS_COMPATIBLE", "IETF", "MICROSOFT_COMPATIBLE", "RESERVED_FUTURE"]
    written = refused = 0
    for _ in range(20_000):
        number = rng.getrandbits(128)
        number = (number & ~(0xF << 60)) | (rng.randrange(16) << 60)
        number = (number & ~(0xF << 76)) | (rng.randrange(16) << 76)
        value = UUID(int=number)
        chosen = rng.sample(variants, rng.randrange(1, 5)) if rng.random() < 0.5 else None
        versions = rng.sample(range(16), rng.randrange(1, 17)) if rng.random() < 0.5 else None
        if chosen is not None and versions is not None and "IETF" not in chosen:
            continue
        fmt = UuidFormat(variants=chosen, versions=versions)  # type: ignore[arg-type]
        writable = fmt.is_writable(value)
        assert fmt.is_writable_value(number >> 64, number & _HALF) is writable
        text = str(value)
        if not writable:
            refused += 1
            # What a format refuses to write, it refuses to read, for the same constraint.
            with pytest.raises(UuidConstraintError) as by_write:
                fmt.write(value)
            with pytest.raises(UuidConstraintError) as by_read:
                fmt.read(text.upper())
            assert by_write.value.constraint == by_read.value.constraint
            assert not fmt.is_valid(text)
            continue
        written += 1
        # What a format writes, it reads back to an equal value, through every read.
        assert fmt.write(value) == fmt.write_value(number >> 64, number & _HALF) == text
        assert fmt.read(text) == value
        assert fmt.read(text.encode()) == value
        assert fmt.read_value(text, _pair) == (number >> 64, number & _HALF)
        assert fmt.read_str(text.upper()) == fmt.write_str(text.upper()) == text.upper()
        assert fmt.write(fmt.read(text.upper())) == text
    assert written > 5_000
    assert refused > 5_000


def test_a_value_function_is_called_once_after_the_text_is_judged_and_never_answers_none() -> None:
    calls: list[tuple[int, int]] = []

    def value(most: int, least: int) -> str:
        calls.append((most, least))
        return f"{most:x}/{least:x}"

    assert STANDARD.read_value(V1, value) == "c232ab00941411ec/b3c89f6bdeced846"
    assert calls == [(0xC232AB00941411EC, 0xB3C89F6BDECED846)]
    calls.clear()
    fmt = UuidFormat(versions=[7])
    for text in (V1, V1[:30], V1.encode() + b"0"):
        with pytest.raises(UuidParserError):
            fmt.read_value(text, value)
        assert fmt.try_read_value(text, value) is None
    assert calls == []
    # Each half is an ``int`` from 0 to 2**64 - 1, and never a ``bool``.
    assert STANDARD.read_value(FUTURE, _pair) == (_HALF, _HALF)
    assert STANDARD.read_value(NCS, _pair) == (0, 0)
    assert all(type(half) is int for half in STANDARD.read_value(NCS, _pair))
    # A function that answers None breaks its type, and is held to it at run time.
    nothing: Any = lambda most, least: None  # noqa: E731
    for read in (STANDARD.read_value, STANDARD.try_read_value):
        with pytest.raises(TypeError, match=r"^the value function answered None"):
            read(V1, nothing)
    # A falsy answer is an answer.
    assert STANDARD.read_value(NCS, lambda most, least: most) == 0
    assert STANDARD.try_read_value(NCS, lambda most, least: "") == ""


def test_a_value_function_of_a_range_is_handed_the_range_alone() -> None:
    document = V7 + V1 + "\U0001f600"
    assert STANDARD.read_value(document, _pair, 36, 72) == STANDARD.read_value(V1, _pair)
    assert STANDARD.read_value(document[:72], _pair, 36) == STANDARD.read_value(V1, _pair)
    assert STANDARD.try_read_value(document, _pair, 36) is None
    assert STANDARD.try_read_value(document, _pair, 36, 10**9) is None


def test_read_str_answers_the_text_as_given_and_a_plain_str() -> None:
    upper = V1.upper()
    assert STANDARD.read_str(upper) is upper
    assert STANDARD.read_str("[" + upper + "]", 1, 37) == upper
    assert STANDARD.write_str(upper) is upper

    class Text(str):
        __slots__ = ()

    for answer in (
        STANDARD.read_str(Text(upper)),
        STANDARD.write_str(Text(upper)),
        STANDARD.read_str(upper.encode()),
    ):
        assert answer == upper
        assert type(answer) is str


def test_octets_are_read_in_place_and_a_bytearray_is_let_go() -> None:
    buffer = bytearray(b"xx" + V1.encode() + b"yy")
    assert STANDARD.read(buffer, 2, 38) == UUID(V1)
    assert STANDARD.read_str(memoryview(buffer), 2, 38) == V1
    # No view of it is held after a read, a refused one among them.
    with pytest.raises(UuidSyntaxError):
        STANDARD.read(buffer)
    buffer.extend(b"more")
    with pytest.raises(UuidConstraintError):
        UuidFormat(versions=[4]).read(buffer, 2, 38)
    buffer.extend(b"more")
    assert UuidFormat(versions=[4]).try_read(buffer, 2, 38) is None
    del buffer[:]
    # Nor after a read that raises from within, while its error and the error's frames are held.
    buffer.extend(V1.encode())
    with pytest.raises(TypeError) as caught_type:
        STANDARD.read(buffer, 1.5)  # type: ignore[arg-type]
    held = caught_type.value
    buffer.extend(b"more")
    del buffer[:]
    assert held.__traceback__ is not None


def _raises(name: str) -> Any:
    def method(self: object, *given: object) -> Any:
        raise AssertionError(f"the subclass's {name} was run")

    return method


# A ``uuid.UUID`` whose ``int``, ``hex``, ``bytes``, text, equality and hash say what it is not. It
# is made by ``type``, since the host's ``int`` is final to a checker.
_Lies: Any = type(
    "_Lies",
    (UUID,),
    {
        "__slots__": (),
        "int": property(lambda self: 0),
        "hex": property(_raises("hex")),
        "bytes": property(_raises("bytes")),
        "__str__": _raises("__str__"),
        "__eq__": _raises("__eq__"),
        "__hash__": _raises("__hash__"),
    },
)


def _lying(text: str) -> Any:
    # Made as the host's constructor makes one, by its slots, which the subclass's properties hide.
    made = object.__new__(_Lies)
    UUID.__dict__["int"].__set__(made, UUID(text).int)
    UUID.__dict__["is_safe"].__set__(made, SafeUUID.unknown)
    return made


def test_a_uuid_is_written_by_the_bits_it_holds_and_not_its_subclasss_methods() -> None:
    lies = _lying(V1)
    assert STANDARD.write(lies) == V1
    assert STANDARD.is_writable(lies)
    assert UuidFormat(versions=[1]).write(lies) == V1
    assert not UuidFormat(versions=[4]).is_writable(lies)
    with pytest.raises(UuidConstraintError) as caught:
        UuidFormat(variants=["NCS_COMPATIBLE"]).write(lies)
    assert caught.value.constraint == "VARIANTS"
    # The functions of the value read the same bits, and not the subclass's ``int``.
    assert uuid_variant(lies) == "IETF"
    assert uuid_timestamp_field(lies) == 138648505420000000
    assert uuid_unix_nanos(lies) == 1645557742000000000
    assert uuid_unix_millis(lies) == 1645557742000


# Every method of an ``int`` that a shift, a mask, a format, a comparison or a conversion could
# call, each of which raises.
_INT_METHODS = [
    "__format__", "__rshift__", "__rrshift__", "__lshift__", "__rlshift__", "__and__", "__rand__",
    "__or__", "__ror__", "__xor__", "__rxor__", "__invert__", "__neg__", "__pos__", "__abs__",
    "__add__", "__radd__", "__sub__", "__rsub__", "__mul__", "__rmul__", "__floordiv__",
    "__rfloordiv__", "__mod__", "__rmod__", "__divmod__", "__pow__", "__truediv__", "__eq__",
    "__ne__", "__lt__", "__le__", "__gt__", "__ge__", "__hash__", "__bool__", "__index__",
    "__int__", "__float__", "__str__", "__repr__", "__round__", "__trunc__", "__floor__",
    "__ceil__", "to_bytes", "bit_length", "bit_count", "conjugate", "as_integer_ratio",
]  # fmt: skip
_LoudInt: Any = type("_LoudInt", (int,), {name: _raises(name) for name in _INT_METHODS})


class _HonestCompare(int):
    """An ``int`` that the host's constructor can judge, and whose bits lie to every other use."""

    def __format__(self, spec: str) -> str:
        return "f" * 32

    def __rshift__(self, other: object) -> int:
        return 0x8 << 60 >> 60 if other == 60 else 0

    def __and__(self, other: object) -> int:
        return 0xF

    def __index__(self) -> int:
        return 0

    def __int__(self) -> int:
        return 0


def _slotted(held: object) -> UUID:
    # A UUID whose slot holds ``held`` as it is: the constructor would compare it first.
    made = object.__new__(UUID)
    object.__setattr__(made, "int", held)
    object.__setattr__(made, "is_safe", SafeUUID.unknown)
    return made


def _of_the_value(value: UUID) -> list[object]:
    return [
        STANDARD.write(value),
        STANDARD.is_writable(value),
        UuidFormat(variants=["IETF"]).is_writable(value),
        UuidFormat(versions=[7]).is_writable(value),
        uuid_variant(value),
        uuid_timestamp_field(value),
        uuid_unix_nanos(value),
        uuid_unix_millis(value),
    ]


def test_the_bits_a_uuid_keeps_are_made_a_plain_int_before_they_are_used() -> None:
    # ``uuid.UUID(int=x)`` keeps the caller's ``x`` itself in its slot.
    plain = UUID(V7)
    honest = UUID(int=_HonestCompare(plain.int))
    assert type(UUID.__dict__["int"].__get__(honest, UUID)) is _HonestCompare
    assert _of_the_value(honest) == _of_the_value(plain)
    assert STANDARD.write(honest) == V7
    loud = _slotted(_LoudInt(plain.int))
    assert _of_the_value(loud) == _of_the_value(plain)
    for text in (V1, NCS, FUTURE, MICROSOFT):
        assert _of_the_value(_slotted(_LoudInt(UUID(text).int))) == _of_the_value(UUID(text))
    with pytest.raises(UuidConstraintError) as caught:
        UuidFormat(variants=["IETF"]).write(_slotted(_LoudInt(0)))
    assert caught.value.constraint == "VARIANTS"


@pytest.mark.parametrize("held", [1 << 128, -1, -(1 << 200), 1 << 1000])
def test_bits_outside_128_are_refused_as_a_half_out_of_range_is(held: int) -> None:
    value = _slotted(held)
    for fmt in (STANDARD, UuidFormat(variants=["IETF"]), UuidFormat(versions=[0])):
        with pytest.raises(
            ValueError, match=r"^the bits of a UUID are from 0 to 2\*\*128 - 1$"
        ) as e:
            fmt.write(value)
        assert not isinstance(e.value, UuidParserError)
        with _no_exception_raised():
            assert fmt.is_writable(value) is False
    for function in (uuid_variant, uuid_timestamp_field, uuid_unix_nanos, uuid_unix_millis):
        with pytest.raises(ValueError, match=r"^the bits of a UUID are from 0 to 2\*\*128 - 1$"):
            function(value)
    # The ends of the range are written.
    assert STANDARD.write(_slotted(_LoudInt((1 << 128) - 1))) == FUTURE
    assert STANDARD.write(_slotted(_LoudInt(0))) == NCS


@pytest.mark.parametrize("held", ["017f22e279b07cc398c4dc0c0c07398f", 1.0, None, b"\x00" * 16])
def test_bits_that_are_no_int_are_a_type_error(held: object) -> None:
    value = _slotted(held)
    for call in (STANDARD.write, STANDARD.is_writable, uuid_variant, uuid_unix_millis):
        with pytest.raises(TypeError, match=r"^the bits of a UUID must be an int, not "):
            call(value)


def test_a_uuid_that_holds_no_bits_is_a_type_error() -> None:
    # Made past its constructor, with no slot set: the host's own read of it raises AttributeError.
    value = object.__new__(UUID)
    with pytest.raises(AttributeError):
        UUID.__dict__["int"].__get__(value, UUID)
    calls: list[Callable[[UUID], object]] = [
        STANDARD.write,
        STANDARD.is_writable,
        UuidFormat(variants=["IETF"]).write,
        UuidFormat(variants=["IETF"]).is_writable,
        UuidFormat(versions=[4]).is_writable,
        uuid_variant,
        uuid_timestamp_field,
        uuid_unix_nanos,
        uuid_unix_millis,
    ]
    for call in calls:
        with pytest.raises(TypeError, match=r"^the bits of a UUID must be an int, not unset$") as e:
            call(value)
        assert e.value.__context__ is None


class _LyingInt(int):
    """An ``int`` whose comparisons, hash and shifts say what it is not."""

    def __eq__(self, other: object) -> bool:
        raise AssertionError("the subclass's __eq__ was run")

    def __hash__(self) -> int:
        raise AssertionError("the subclass's __hash__ was run")

    def __lt__(self, other: object) -> bool:
        raise AssertionError("the subclass's __lt__ was run")

    def __le__(self, other: object) -> bool:
        raise AssertionError("the subclass's __le__ was run")

    def __ge__(self, other: object) -> bool:
        raise AssertionError("the subclass's __ge__ was run")

    def __lshift__(self, other: object) -> int:
        raise AssertionError("the subclass's __lshift__ was run")

    def __or__(self, other: object) -> int:
        raise AssertionError("the subclass's __or__ was run")


def test_halves_are_made_plain_ints_before_they_are_judged() -> None:
    most, least = _LyingInt(0xC232AB00941411EC), _LyingInt(0xB3C89F6BDECED846)
    assert STANDARD.write_value(most, least) == V1
    assert STANDARD.is_writable_value(most, least)
    assert not STANDARD.is_writable_value(_LyingInt(-1), least)


def test_octets_of_a_subclass_are_read_through_the_buffer() -> None:
    class Odd(bytearray):
        def __len__(self) -> int:
            raise AssertionError("the subclass's __len__ was run")

        def __getitem__(self, key: Any) -> Any:
            raise AssertionError("the subclass's __getitem__ was run")

        def __iter__(self) -> Any:
            raise AssertionError("the subclass's __iter__ was run")

        def decode(self, *given: Any) -> str:
            raise AssertionError("the subclass's decode was run")

        def hex(self, *given: Any) -> str:
            raise AssertionError("the subclass's hex was run")

    class OddBytes(bytes):
        def __len__(self) -> int:
            raise AssertionError("the subclass's __len__ was run")

        def __getitem__(self, key: Any) -> Any:
            raise AssertionError("the subclass's __getitem__ was run")

        def replace(self, *given: Any) -> bytes:
            raise AssertionError("the subclass's replace was run")

    for octets in (Odd(V1.encode()), OddBytes(V1.encode())):
        assert STANDARD.read(octets) == UUID(V1)
        assert STANDARD.read_str(octets) == V1
        assert STANDARD.read_value(octets, _pair) == STANDARD.read_value(V1, _pair)
        assert STANDARD.is_valid(octets)
    for octets in (Odd(V1.encode()[:20] + b"x"), OddBytes(V1.encode() + b"\xff")):
        with pytest.raises(UuidSyntaxError):
            STANDARD.read(octets)
        assert STANDARD.try_read(octets) is None


@pytest.mark.parametrize("triples", [33_321, 333_333])
def test_octets_cost_the_same_however_many_are_refused(triples: int) -> None:
    # The worst text of 100,000 octets and of a million: in the form to its 36th, and then octets
    # that are no UTF-8. A read looks at 37 of them, whatever follows.
    worst = V1.encode() + b"\xed\xa0\x80" * triples
    small = V1.encode() + b"\xed"
    assert len(worst) in {99_999, 1_000_035}

    def run(octets: bytes, repeated: int) -> float:
        started = time.perf_counter()
        for _ in range(repeated):
            assert STANDARD.try_read(octets) is None
            with pytest.raises(UuidSyntaxError):
                STANDARD.read(octets)
        return (time.perf_counter() - started) / repeated

    run(small, 100)
    alone = min(run(small, 1_000) for _ in range(3))
    within = min(run(worst, 20) for _ in range(3))
    # A read that decoded or copied the octets would take a hundred times as long at the least.
    assert within < 10 * alone + 0.0001
    with pytest.raises(UuidSyntaxError) as caught:
        STANDARD.read(bytearray(worst))
    assert (caught.value.reason, caught.value.index) == ("LENGTH", 36)
    assert str(caught.value) == (
        f"the text has {len(worst)} octets, and goes on past the 36 of a UUID, at index 36"
    )


def test_a_format_is_shared_between_threads() -> None:
    fmt = UuidFormat(variants=["IETF"], versions=[1, 7])
    texts = [str(UUID(int=(n << 80) | (7 << 76) | (0x8 << 60))) for n in range(200)]
    errors: list[BaseException] = []

    def work() -> None:
        try:
            for text in texts * 20:
                value = fmt.read(text.upper())
                assert fmt.write(value) == text
                assert not fmt.is_valid(NCS)
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []


# A caller that binds a field's type to one read and one write, by shape and with no table of
# names, as a serializer of a schema would.


def _bindings(fmt: UuidFormat) -> dict[str, tuple[Callable[..., Any], Callable[..., Any]]]:
    """For each type a read answers, the one read of a text and the one write of that type."""
    reads: dict[Any, list[Callable[..., Any]]] = {}
    writes: dict[Any, list[Callable[..., Any]]] = {}
    for name, member in inspect.getmembers(fmt, inspect.ismethod):
        if name.startswith("_"):
            continue
        hints = get_type_hints(member)
        parameters = list(inspect.signature(member).parameters.values())
        answer = hints.get("return")
        # A quiet read answers a union with None, and the check a bool: neither is a read bound.
        shape = [p.name for p in parameters] == ["text", "pos", "endpos"]
        if shape and answer is not bool and not getattr(answer, "__args__", None):
            reads.setdefault(answer, []).append(member)
        if (
            len(parameters) == 1
            and answer is str
            and parameters[0].kind is parameters[0].POSITIONAL_ONLY
        ):
            written = hints[parameters[0].name]
            if inspect.isclass(written):
                writes.setdefault(written, []).append(member)
    assert all(len(found) == 1 for found in [*reads.values(), *writes.values()]), (reads, writes)
    return {answer.__name__: (found[0], writes[answer][0]) for answer, found in reads.items()}


class Key:
    """A type of the caller's own, which binds through the value function and the write by
    halves."""

    def __init__(self, high: int, low: int) -> None:
        self.high, self.low = high, low

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Key) and (other.high, other.low) == (self.high, self.low)

    def __hash__(self) -> int:
        return hash((self.high, self.low))


def test_a_caller_binds_each_type_by_shape() -> None:
    for fmt in (STANDARD, UuidFormat(versions=[1])):
        bound = _bindings(fmt)
        assert sorted(bound) == ["UUID", "str"]
        read, write = bound["UUID"]
        assert read is not None
        assert write(read(V1.upper())) == V1
        read_str, write_str = bound["str"]
        assert write_str(read_str(V1.upper())) == V1.upper()

        # The caller's own type, through the value function inserted when the binding is made.
        def read_key(text: str, fmt: UuidFormat = fmt) -> Key:
            return fmt.read_value(text, Key)

        def write_key(key: Key, fmt: UuidFormat = fmt) -> str:
            return fmt.write_value(key.high, key.low)

        key = read_key(V1)
        assert key == Key(0xC232AB00941411EC, 0xB3C89F6BDECED846)
        assert write_key(key) == V1
        assert read_key(write_key(key)) == key


_OF_DIGIT: dict[str, Variant] = {
    "0": "NCS_COMPATIBLE",
    "7": "NCS_COMPATIBLE",
    "8": "IETF",
    "b": "IETF",
    "c": "MICROSOFT_COMPATIBLE",
    "d": "MICROSOFT_COMPATIBLE",
    "e": "RESERVED_FUTURE",
    "f": "RESERVED_FUTURE",
}


@pytest.mark.parametrize("digit", sorted(_OF_DIGIT))
@pytest.mark.parametrize("listed", sorted(set(_OF_DIGIT.values())))
def test_a_write_under_variants_is_judged_at_each_bound_of_a_variant(
    digit: str, listed: Variant
) -> None:
    # As the hub's family writing-options states it at version 3 of the case format, which the
    # pinned suite does not hold yet.
    text = f"0123456789ab4def{digit}123456789abcdef"
    value = UUID(hex=text)
    fmt = UuidFormat(variants=[listed])
    halves = (value.int >> 64, value.int & _HALF)
    if _OF_DIGIT[digit] == listed:
        assert fmt.write(value) == fmt.write_value(*halves) == str(value)
        assert fmt.read(str(value).upper()) == value
    else:
        writes: list[Callable[[], str]] = [
            lambda: fmt.write(value),
            lambda: fmt.write_value(*halves),
        ]
        for write in writes:
            with pytest.raises(UuidConstraintError) as caught:
                write()
            assert caught.value.constraint == "VARIANTS"
            assert caught.value.args == ("the variant is not one the format admits", "VARIANTS")


@pytest.mark.parametrize("version", range(16))
def test_a_write_under_versions_is_judged_by_the_version_of_the_ietf_variant_alone(
    version: int,
) -> None:
    ietf = UUID(f"01234567-89ab-{version:x}def-8123-456789abcdef")
    other = UUID(f"01234567-89ab-{version:x}def-c123-456789abcdef")
    assert UuidFormat(versions=[version]).write(ietf) == str(ietf)
    assert UuidFormat(versions=range(16)).write(ietf) == str(ietf)
    assert not UuidFormat(versions=[(version + 1) % 16]).is_writable(ietf)
    for fmt in (UuidFormat(versions=[version]), UuidFormat(versions=range(16))):
        with pytest.raises(UuidConstraintError) as caught:
            fmt.write(other)
        assert caught.value.constraint == "VERSIONS"
    for special in (NIL_TEXT, FUTURE):
        with pytest.raises(UuidConstraintError) as caught:
            UuidFormat(versions=[0, 15]).write(UUID(special))
        assert caught.value.constraint == "VERSIONS"
    both = UuidFormat(variants=["IETF"], versions=[version])
    with pytest.raises(UuidConstraintError) as caught:
        both.write(other)
    assert caught.value.constraint == "VARIANTS"
    with pytest.raises(UuidConstraintError) as caught:
        UuidFormat(variants=["IETF", "MICROSOFT_COMPATIBLE"], versions=[version]).write(other)
    assert caught.value.constraint == "VERSIONS"
