"""What the bits mean: the variant, and the time of versions 1, 6 and 7, at the ends of each."""

from typing import Any
from uuid import UUID

import pytest

from ltr8.uuid import (
    MAX,
    NIL,
    uuid_timestamp_field,
    uuid_unix_millis,
    uuid_unix_nanos,
    uuid_variant,
)

GREGORIAN_NANOS = 12_219_292_800 * 10**9


def _of(text: str) -> UUID:
    return UUID(text)


def test_names_the_nil_and_the_max_uuids() -> None:
    assert UUID(int=0) == NIL
    assert UUID(int=2**128 - 1) == MAX
    assert type(NIL) is UUID
    assert type(MAX) is UUID
    assert str(NIL) == "00000000-0000-0000-0000-000000000000"
    assert str(MAX) == "ffffffff-ffff-ffff-ffff-ffffffffffff"
    assert uuid_variant(NIL) == "NCS_COMPATIBLE"
    assert uuid_variant(MAX) == "RESERVED_FUTURE"
    for value in (NIL, MAX):
        assert value.version is None
        assert uuid_timestamp_field(value) is None
        assert uuid_unix_millis(value) is None
        assert uuid_unix_nanos(value) is None


def test_the_variant_is_the_first_digit_of_the_fourth_group() -> None:
    expected = (
        ["NCS_COMPATIBLE"] * 8
        + ["IETF"] * 4
        + ["MICROSOFT_COMPATIBLE"] * 2
        + ["RESERVED_FUTURE"] * 2
    )
    for digit, variant in enumerate(expected):
        # Every other digit is set, to show that none but the one is read.
        for fill in ("0", "f"):
            value = _of(f"{fill * 8}-{fill * 4}-{fill * 4}-{digit:x}{fill * 3}-{fill * 12}")
            assert uuid_variant(value) == variant, f"{digit:x}"


def test_the_ends_of_version_7s_time() -> None:
    first = _of("00000000-0000-7000-8000-000000000000")
    last = _of("ffffffff-ffff-7fff-bfff-ffffffffffff")
    assert uuid_timestamp_field(first) == 0
    assert uuid_unix_nanos(first) == 0
    assert uuid_unix_millis(first) == 0
    assert uuid_timestamp_field(last) == 2**48 - 1
    # The year 10889: past a signed integer of 64 bits.
    assert uuid_unix_nanos(last) == 281_474_976_710_655_000_000 > 2**63
    assert uuid_unix_millis(last) == 281_474_976_710_655


def test_version_7_is_read_to_the_millisecond_whatever_follows_its_version() -> None:
    low = _of("017f22e2-79b0-7000-8000-000000000000")
    high = _of("017f22e2-79b0-7fff-bfff-ffffffffffff")
    assert uuid_unix_nanos(low) == uuid_unix_nanos(high) == 1_645_557_742_000_000_000


def test_the_ends_of_the_times_of_versions_1_and_6() -> None:
    for text, field in (
        ("00000000-0000-1000-8000-000000000000", 0),
        ("00000000-0000-6000-8000-000000000000", 0),
        ("ffffffff-ffff-1fff-bfff-ffffffffffff", 2**60 - 1),
        ("ffffffff-ffff-6fff-bfff-ffffffffffff", 2**60 - 1),
    ):
        value = _of(text)
        assert uuid_timestamp_field(value) == field
        assert uuid_unix_nanos(value) == field * 100 - GREGORIAN_NANOS
    first = _of("00000000-0000-1000-8000-000000000000")
    # 1582-10-15T00:00:00Z is 12,219,292,800 seconds before the epoch, which is a whole number of
    # milliseconds, so the first millisecond is exact.
    assert uuid_unix_millis(first) == -12_219_292_800_000


def test_a_time_before_1970_is_rounded_toward_the_past() -> None:
    # One interval of 100 nanoseconds after the first, and 99,999 after it: both are within the
    # same millisecond, which began at the first.
    for ticks in (1, 9_999, 10_000 - 1):
        value = _of(f"{ticks:08x}-0000-1000-8000-000000000000")
        assert uuid_unix_nanos(value) == ticks * 100 - GREGORIAN_NANOS
        assert uuid_unix_millis(value) == -12_219_292_800_000
    # The last interval before 1970 is in the millisecond before it, which is -1.
    ticks = GREGORIAN_NANOS // 100 - 1
    field = f"{ticks:015x}"
    before = _of(f"{field[7:]}-{field[3:7]}-1{field[:3]}-8000-000000000000")
    assert uuid_timestamp_field(before) == ticks
    assert uuid_unix_nanos(before) == -100
    assert uuid_unix_millis(before) == -1
    after = _of(f"{(ticks + 1) & 0xFFFFFFFF:08x}-{field[3:7]}-1{field[:3]}-8000-000000000000")
    # That interval is the epoch itself.
    assert uuid_unix_nanos(after) == 0
    assert uuid_unix_millis(after) == 0


def test_the_fields_of_version_1_and_6_are_laid_out_as_the_rfc_does() -> None:
    # Appendix A.1 and A.6 of RFC 9562: the same time, the one by the field order of version 1 and
    # the other by that of version 6.
    version_1 = _of("c232ab00-9414-11ec-b3c8-9f6bdeced846")
    version_6 = _of("1ec9414c-232a-6b00-b3c8-9f6bdeced846")
    assert uuid_timestamp_field(version_1) == 0x1EC9414C232AB00
    assert uuid_timestamp_field(version_6) == 0x1EC9414C232AB00
    assert uuid_unix_nanos(version_1) == uuid_unix_nanos(version_6) == 1_645_557_742_000_000_000
    assert uuid_unix_millis(version_1) == 1_645_557_742_000


@pytest.mark.parametrize("version", [0, 2, 3, 4, 5, 8, 9, 10, 11, 12, 13, 14, 15])
def test_other_versions_have_no_time(version: int) -> None:
    value = _of(f"ffffffff-ffff-{version:x}fff-bfff-ffffffffffff")
    assert value.version == version
    assert uuid_variant(value) == "IETF"
    assert uuid_timestamp_field(value) is None
    assert uuid_unix_millis(value) is None
    assert uuid_unix_nanos(value) is None


@pytest.mark.parametrize("digit", "0123456789abcdef"[:8] + "cdef")
def test_no_variant_but_the_ietf_has_a_time(digit: str) -> None:
    for version in (1, 6, 7):
        value = _of(f"12345678-1234-{version}234-{digit}234-123456789abc")
        assert uuid_timestamp_field(value) is None
        assert uuid_unix_millis(value) is None
        assert uuid_unix_nanos(value) is None
    assert uuid_timestamp_field(_of("12345678-1234-7234-9234-123456789abc")) == 0x123456781234


@pytest.mark.parametrize("wrong", ["c232ab00-9414-11ec-b3c8-9f6bdeced846", 1, None, b"\0" * 16])
def test_takes_a_uuid_alone(wrong: Any) -> None:
    for function in (uuid_variant, uuid_timestamp_field, uuid_unix_millis, uuid_unix_nanos):
        with pytest.raises(TypeError, match=r"uuid\.UUID"):
            function(wrong)


def test_takes_a_subclass_of_uuid_as_the_uuid_it_is() -> None:
    class Mine(UUID):
        __slots__ = ()

    for text, variant, field in (
        ("c232ab00-9414-11ec-b3c8-9f6bdeced846", "IETF", 0x1EC9414C232AB00),
        ("1ec9414c-232a-6b00-b3c8-9f6bdeced846", "IETF", 0x1EC9414C232AB00),
        ("017f22e2-79b0-7cc3-98c4-dc0c0c07398f", "IETF", 0x017F22E279B0),
        ("00000000-0000-0000-0000-000000000000", "NCS_COMPATIBLE", None),
        ("ffffffff-ffff-ffff-ffff-ffffffffffff", "RESERVED_FUTURE", None),
    ):
        mine, plain = Mine(text), UUID(text)
        assert uuid_variant(mine) == uuid_variant(plain) == variant
        assert uuid_timestamp_field(mine) == uuid_timestamp_field(plain) == field
        assert uuid_unix_nanos(mine) == uuid_unix_nanos(plain)
        assert uuid_unix_millis(mine) == uuid_unix_millis(plain)
