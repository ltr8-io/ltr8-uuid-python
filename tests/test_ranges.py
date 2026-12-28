"""A read of a part of a larger text, whose ``pos`` and ``endpos`` are as ``re`` takes them."""

import re
import tracemalloc
from typing import Any

import pytest

from ltr8.uuid import UuidFormat, UuidSyntaxError
from tests import STANDARD

VALID = "c232ab00-9414-11ec-b3c8-9f6bdeced846"
FORMAT = UuidFormat()


def test_reads_a_part_by_place_or_by_name() -> None:
    document = "id: " + VALID + ";"
    assert str(STANDARD.read(document, 4, 40)) == VALID
    assert str(STANDARD.read(document, pos=4, endpos=40)) == VALID
    assert str(STANDARD.read("= " + VALID, 2)) == VALID
    assert str(STANDARD.read(VALID + ";", endpos=36)) == VALID
    assert str(FORMAT.read(document, 4, 40)) == VALID
    assert STANDARD.is_valid(document, 4, 40)
    assert not STANDARD.is_valid(document, 4)
    assert not STANDARD.is_valid(document)
    assert STANDARD.try_read(document, 4) is None
    assert FORMAT.try_read(document, 4) is None
    assert not FORMAT.is_valid(document, 4)


def test_an_index_counts_from_the_start_of_the_text() -> None:
    before = "\U000000e9" * 3 + "\U0001f600" + " "
    document = before + VALID[:20] + "!" + VALID[21:] + "\U000000e9"
    start = len(before)
    for read in (STANDARD.read, FORMAT.read):
        with pytest.raises(UuidSyntaxError) as caught:
            read(document, start, start + 36)
        assert (caught.value.reason, caught.value.index) == ("DIGIT", start + 20)
        # Too short: the end of the part, and not the end of the text.
        with pytest.raises(UuidSyntaxError) as caught:
            read(document, start, start + 30)
        assert (caught.value.reason, caught.value.index) == ("DIGIT", start + 20)
        with pytest.raises(UuidSyntaxError) as caught:
            read(document, start, start + 10)
        assert (caught.value.reason, caught.value.index) == ("LENGTH", start + 10)
        # A hyphen where another character stands.
        with pytest.raises(UuidSyntaxError) as caught:
            read(before + VALID[:8] + "_" + VALID[9:], start)
        assert (caught.value.reason, caught.value.index) == ("SEPARATOR", start + 8)
        # Too long: the 37th character of the part.
        with pytest.raises(UuidSyntaxError) as caught:
            read(before + VALID + "0", start)
        assert (caught.value.reason, caught.value.index) == ("LENGTH", start + 36)


def test_what_stands_around_a_part_changes_no_answer() -> None:
    for before in ("", "0", "-", "0" * 40, "\ud800", "\U0001f600"):
        for after in ("", "0", "-", "0" * 40, "\ud800", "\U0001f600"):
            document = before + VALID + after
            start = len(before)
            assert str(STANDARD.read(document, start, start + 36)) == VALID
            assert str(FORMAT.read(document, start, start + 36)) == VALID
            document = before + VALID[:30] + "x" + VALID[31:] + after
            with pytest.raises(UuidSyntaxError) as caught:
                STANDARD.read(document, start, start + 36)
            assert (caught.value.reason, caught.value.index) == ("DIGIT", start + 30)


def test_holds_both_to_the_text_as_re_does() -> None:
    text = VALID[:3]
    for pos in range(-3, 6):
        for endpos in range(-3, 6):
            with pytest.raises(UuidSyntaxError) as caught:
                STANDARD.read(text, pos, endpos)
            assert (caught.value.reason, caught.value.index) == (
                "LENGTH",
                max(min(endpos, 3), min(max(pos, 0), 3)),
            )
    full = re.compile("[0-9a-f-]{36}")
    for pos in range(-3, 5):
        for endpos in (-1, 0, 35, 36, 37, 38, 100):
            expected = full.fullmatch(VALID, pos, endpos) is not None
            assert STANDARD.is_valid(VALID, pos, endpos) == expected, (pos, endpos)


def test_holds_an_index_too_large_to_hold_to_the_text_where_re_raises() -> None:
    large = 10**30
    with pytest.raises(OverflowError):
        re.compile("a").match("a", large)
    assert str(STANDARD.read(VALID, -large, large)) == VALID
    assert str(FORMAT.read(VALID, -large)) == VALID
    for read in (STANDARD.read, FORMAT.read):
        for pos, endpos in ((large, large), (large, 0), (0, -large), (36, -large)):
            with pytest.raises(UuidSyntaxError) as caught:
                read(VALID, pos, endpos)
            expected = 36 if pos in (large, 36) else 0
            assert (caught.value.reason, caught.value.index) == ("LENGTH", expected)
    assert STANDARD.try_read(VALID, large) is None
    assert not STANDARD.is_valid(VALID, large)


@pytest.mark.parametrize("wrong", ["1", 0.0, 3.0, None])
def test_takes_an_index_alone(wrong: Any) -> None:
    for read in (
        STANDARD.read,
        STANDARD.try_read,
        STANDARD.is_valid,
        FORMAT.read,
        FORMAT.is_valid,
    ):
        with pytest.raises(TypeError):
            read(VALID, wrong)
        with pytest.raises(TypeError):
            read(VALID, 0, wrong)


def test_copies_nothing_of_the_rest() -> None:
    # A read that sliced would copy the document each time, and take the square of its length.
    document = "[" + (VALID + ",") * 100_000 + "\U000000e9]"
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        for place in range(1, 38 * 200, 37):
            assert str(STANDARD.read(document, place, place + 36)) == VALID
            assert STANDARD.try_read(document, place, place + 35) is None
            assert FORMAT.try_read(document, place) is None
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 20_000
