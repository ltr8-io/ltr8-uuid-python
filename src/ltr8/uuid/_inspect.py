"""What the bits of a UUID mean: its variant, and the time of versions 1, 6 and 7."""

from typing import cast
from uuid import UUID

from ._errors import Variant

_NANOS_PER_MILLI = 1_000_000
# Versions 1 and 6 count 100-nanosecond intervals from 1582-10-15T00:00:00Z, which is this many
# nanoseconds before 1970-01-01T00:00:00Z.
_GREGORIAN_TO_UNIX_NANOS = 12_219_292_800 * 1_000_000_000


# The slot of the host's value, read by its own descriptor: a subclass of ``uuid.UUID`` may
# override ``int`` as a property, and its ``__str__``, and neither is called.
_BITS = UUID.__dict__["int"]
_UUID_END = 1 << 128
OUT_OF_RANGE = "the bits of a UUID are from 0 to 2**128 - 1"
_UNSET = object()


def value_bits(value: object) -> int | None:
    """
    The 128 bits a ``uuid.UUID`` holds, as a plain ``int``, or None where its slot holds a number
    outside 0 to 2**128 - 1, as one set past the constructor can. ``uuid.UUID(int=x)`` keeps the
    caller's ``x`` itself, of a subclass of ``int`` or not, so the slot is made plain by ``int``'s
    own method before any shift, mask or format: no method of the caller's is called.
    """
    if not issubclass(type(value), UUID):
        raise TypeError(f"the value must be a uuid.UUID, not {type(value).__name__}")
    try:
        held: object = _BITS.__get__(value, UUID)
    except AttributeError:
        # A UUID made past its constructor, with no bits set: it holds no ``int`` either.
        held = _UNSET
    if not issubclass(type(held), int):
        kind = "unset" if held is _UNSET else type(held).__name__
        raise TypeError(f"the bits of a UUID must be an int, not {kind}")
    number = int.__index__(cast(int, held))
    return number if 0 <= number < _UUID_END else None


def _plain(value: object) -> int:
    """The 128 bits of a ``uuid.UUID``, or a ``ValueError`` where its slot is out of range."""
    number = value_bits(value)
    if number is None:
        raise ValueError(OUT_OF_RANGE)
    return number


def uuid_variant(value: UUID, /) -> Variant:
    """
    The variant of a UUID, by the first digit of its fourth group, RFC 9562 section 4.1: ``'0'`` to
    ``'7'`` is ``'NCS_COMPATIBLE'``, ``'8'`` to ``'b'`` ``'IETF'``, ``'c'`` and ``'d'``
    ``'MICROSOFT_COMPATIBLE'`` and ``'e'`` and ``'f'`` ``'RESERVED_FUTURE'``. The Nil UUID is of the
    first and the Max UUID of the last.
    """
    return variant_of(_plain(value))


def variant_of(number: int) -> Variant:
    """The variant of the UUID of 128 bits, by the first digit of its fourth group."""
    digit = (number >> 60) & 0xF
    if digit < 0x8:
        return "NCS_COMPATIBLE"
    if digit < 0xC:
        return "IETF"
    if digit < 0xE:
        return "MICROSOFT_COMPATIBLE"
    return "RESERVED_FUTURE"


def _timestamp(value: UUID) -> tuple[int, int] | None:
    """The version of a UUID that has a time, and its timestamp field, or None."""
    number = _plain(value)
    if variant_of(number) != "IETF":
        return None
    version = (number >> 76) & 0xF
    time_low, time_mid, last_twelve = number >> 96, (number >> 80) & 0xFFFF, (number >> 64) & 0xFFF
    match version:
        case 1:
            # time_low first, then time_mid, then time_hi after the version.
            return 1, (last_twelve << 48) | (time_mid << 32) | time_low
        case 6:
            # time_high first, then time_mid, then time_low after the version: most significant
            # first, so that the UUIDs sort by time.
            return 6, (time_low << 28) | (time_mid << 12) | last_twelve
        case 7:
            return 7, number >> 80
        case _:
            return None


def uuid_timestamp_field(value: UUID, /) -> int | None:
    """
    The timestamp of a UUID of version 1, 6 or 7 of the IETF variant, as RFC 9562 lays it out, and
    None for any other. In versions 1 and 6 it is 60 bits, a count of 100-nanosecond intervals from
    1582-10-15T00:00:00Z, and in version 7 it is 48 bits, milliseconds from 1970-01-01T00:00:00Z.
    """
    found = _timestamp(value)
    return None if found is None else found[1]


def uuid_unix_nanos(value: UUID, /) -> int | None:
    """
    The time of a UUID of version 1, 6 or 7 of the IETF variant exactly, as a count of nanoseconds
    from 1970-01-01T00:00:00Z that is negative before it, and None for any other. Version 7 is read
    to the millisecond, whatever the bits after its version hold. The count is an ``int`` of any
    size: a version 7 goes past 64 bits.
    """
    found = _timestamp(value)
    if found is None:
        return None
    version, field = found
    if version == 7:
        return field * _NANOS_PER_MILLI
    return field * 100 - _GREGORIAN_TO_UNIX_NANOS


def uuid_unix_millis(value: UUID, /) -> int | None:
    """
    The time of a UUID of version 1, 6 or 7 of the IETF variant in whole milliseconds from
    1970-01-01T00:00:00Z, and None for any other. A version 1 or 6 counts finer than that, so the
    millisecond it falls in is the one rounded toward the past: a time before 1970 is rounded
    away from zero.
    """
    nanos = uuid_unix_nanos(value)
    return None if nanos is None else nanos // _NANOS_PER_MILLI
