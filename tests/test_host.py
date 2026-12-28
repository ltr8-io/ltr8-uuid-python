"""
What the standard library's ``uuid.UUID`` answers, which the library does not answer again. Each
is held, so that a Python that changes it is found, and the README and the hub's ``surface.md``
are not left saying what is no longer so.
"""

import itertools
import random
from typing import Any
from uuid import UUID

import pytest

from ltr8.uuid import UuidSyntaxError
from tests import STANDARD

ZERO = "00000000-0000-0000-0000-000000000000"
TEXTS_THE_HOST_TAKES = [
    "{" + ZERO + "}",
    "urn:uuid:" + ZERO,
    "00000000000000000000000000000000",
    "0000-0000000-00000-0000-000000000000",
    "0x000000000000000000000000000000",
    "00_00000000000000000000000000000",
    "00000000-0000-0000-0000-00000000000" + chr(0x661),
]


def _random(count: int) -> list[UUID]:
    rng = random.Random(9562)
    return [UUID(int=rng.getrandbits(128)) for _ in range(count)]


@pytest.mark.parametrize("text", TEXTS_THE_HOST_TAKES)
def test_the_host_reads_what_the_rfc_refuses_and_the_library_does_not(text: str) -> None:
    # This is why the library reads by itself.
    assert isinstance(UUID(text), UUID)
    assert not STANDARD.is_valid(text)
    with pytest.raises(UuidSyntaxError):
        STANDARD.read(text)


def test_the_text_is_36_characters_in_lower_case() -> None:
    for value in _random(1_000):
        text = str(value)
        assert (
            text
            == f"{value.int:032x}"[:8]
            + "-"
            + f"{value.int:032x}"[8:12]
            + "-"
            + (f"{value.int:032x}"[12:16] + "-" + f"{value.int:032x}"[16:20] + "-")
            + f"{value.int:032x}"[20:]
        )
        assert text == text.lower()
        assert len(text) == 36
        assert STANDARD.read(text) == value
        assert STANDARD.read(text.upper()) == value


def test_the_order_is_that_of_the_octets_as_unsigned_numbers() -> None:
    # The first octet is the most significant, and the high bit of it is no sign.
    ordered = [
        "00000000-0000-0000-0000-000000000000",
        "00000000-0000-0000-0000-000000000001",
        "00000000-0000-0000-8000-000000000000",
        "7fffffff-ffff-ffff-ffff-ffffffffffff",
        "80000000-0000-0000-0000-000000000000",
        "80000000-0000-0000-8000-000000000000",
        "ffffffff-ffff-ffff-7fff-ffffffffffff",
        "ffffffff-ffff-ffff-8000-000000000000",
        "ffffffff-ffff-ffff-ffff-ffffffffffff",
    ]
    values = [UUID(text) for text in ordered]
    assert sorted(random.Random(1).sample(values, len(values))) == values
    assert all(first < second for first, second in itertools.pairwise(values))
    assert sorted(values, key=lambda value: value.bytes) == values
    assert sorted(values, key=str) == values
    sample = _random(500)
    assert sorted(sample) == sorted(sample, key=lambda value: value.bytes)


def test_equality_and_hash_are_by_value_and_a_uuid_is_immutable() -> None:
    value = UUID("c232ab00-9414-11ec-b3c8-9f6bdeced846")
    assert value == STANDARD.read(str(value).upper())
    assert hash(value) == hash(STANDARD.read(str(value)))
    assert {value: 1}[STANDARD.read(str(value))] == 1
    assert value != UUID(int=value.int + 1)
    with pytest.raises(TypeError, match="immutable"):
        value.int = 0  # type: ignore[misc]


def test_the_octets_are_16_and_the_first_is_the_most_significant() -> None:
    value = UUID("01020304-0506-0708-090a-0b0c0d0e0f10")
    assert value.bytes == bytes(range(1, 17))
    assert UUID(bytes=bytes(range(1, 17))) == value
    assert UUID(bytes=bytes(16)) == UUID(int=0)
    assert UUID(bytes=b"\xff" * 16) == UUID(int=2**128 - 1)


@pytest.mark.parametrize("count", [0, 1, 15, 17, 32])
def test_octets_that_are_not_16_are_no_uuid_and_none_is_dropped(count: int) -> None:
    with pytest.raises(ValueError, match="bytes is not a 16-char string"):
        UUID(bytes=bytes(count))


def test_the_version_is_that_of_the_ietf_variant_alone_and_as_it_is() -> None:
    for digit in range(16):
        for version in range(16):
            value = UUID(f"00000000-0000-{version:x}000-{digit:x}000-000000000000")
            assert value.version == (version if 8 <= digit < 12 else None), (digit, version)


def test_the_host_time_is_a_number_in_every_variant_and_version() -> None:
    # This is why the library answers the time itself: the host's is no answer where there is none.
    value: Any = UUID("ffffffff-ffff-4fff-bfff-ffffffffffff")
    assert value.time == 0xFFFFFFFFFFFFFFF
    assert UUID(int=0).time == 0
