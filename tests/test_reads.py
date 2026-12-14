"""What the suite cannot hold of a text's form: every character, the cost, and what a read takes."""

import inspect
import string
import time
import tracemalloc
from typing import Any
from uuid import UUID

import pytest

from ltr8.uuid import UuidParser, UuidSyntaxError, is_valid_uuid, parse_uuid, try_parse_uuid

VALID = "c232ab00-9414-11ec-b3c8-9f6bdeced846"


def _refusal(text: str) -> tuple[str, int]:
    with pytest.raises(UuidSyntaxError) as caught:
        parse_uuid(text)
    return caught.value.reason, caught.value.index


def test_reads_the_one_form_in_either_case() -> None:
    for text in (VALID, VALID.upper(), "C232ab00-9414-11EC-b3c8-9F6bdeced846"):
        value = parse_uuid(text)
        assert type(value) is UUID
        assert str(value) == VALID
        assert value.bytes.hex() == VALID.replace("-", "")
    assert parse_uuid("00000000-0000-0000-0000-000000000000") == UUID(int=0)
    assert parse_uuid("ffffffff-ffff-ffff-ffff-ffffffffffff") == UUID(int=2**128 - 1)


def test_a_digit_is_one_of_ascii_in_every_script() -> None:
    # Every code point there is, in the first place of a digit and in the first of a hyphen. What
    # ``int(c, 16)``, ``str.isdigit`` and ``\d`` take beyond ASCII is none of them.
    digits = set(string.hexdigits)
    rest = VALID[1:]
    accepted = []
    for code_point in range(0x110000):
        character = chr(code_point)
        if is_valid_uuid(character + rest):
            accepted.append(character)
        assert is_valid_uuid(VALID[:8] + character + VALID[9:]) == (character == "-")
    assert set(accepted) == digits
    assert len(accepted) == 22


@pytest.mark.parametrize(
    ("text", "reason", "index"),
    [
        ("", "LENGTH", 0),
        ("1-2-3-4-5", "DIGIT", 1),
        ("{" + VALID + "}", "DIGIT", 0),
        ("urn:uuid:" + VALID, "DIGIT", 0),
        (VALID.replace("-", ""), "SEPARATOR", 8),
        (" " + VALID, "DIGIT", 0),
        (VALID + " ", "LENGTH", 36),
        (VALID + "\n", "LENGTH", 36),
        (VALID + "x", "LENGTH", 36),
        (VALID + "\U0001f600" * 5, "LENGTH", 36),
        (VALID[:35], "LENGTH", 35),
        (VALID[:20], "LENGTH", 20),
        ("00000000-0!", "DIGIT", 10),
        # The characters are judged first: a text too short, or too long, is refused for the first
        # character out of place.
        (VALID[:35] + "g", "DIGIT", 35),
        (VALID[:35] + "g" + "x" * 5, "DIGIT", 35),
        (VALID[:8] + "_" + VALID[9:35], "SEPARATOR", 8),
        ("0" * 8 + "-" + "0" * 4 + "x", "SEPARATOR", 13),
        (VALID[:35] + "\U0001f600", "DIGIT", 35),
        (VALID + "\U0001f600", "LENGTH", 36),
        ("\ud800", "DIGIT", 0),
        ("0" * 8 + "\U00002010", "SEPARATOR", 8),
        ("0" * 7 + "\U00000661", "DIGIT", 7),
    ],
)
def test_refuses_at_the_first_character_out_of_place(text: str, reason: str, index: int) -> None:
    assert _refusal(text) == (reason, index)
    assert try_parse_uuid(text) is None
    assert not is_valid_uuid(text)


def test_reads_no_more_than_36_characters_and_copies_none_of_the_rest() -> None:
    # A text of 10 million characters, refused where it goes on past the 36th.
    text = VALID + "\U000000e9" * 10_000_000
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        started = time.perf_counter()
        for _ in range(20):
            assert _refusal(text) == ("LENGTH", 36)
            assert not is_valid_uuid(text)
        elapsed = time.perf_counter() - started
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    # A read of the rest of it would take a second a time.
    assert elapsed < 0.5
    assert peak < 200_000


@pytest.mark.parametrize(
    "wrong", [VALID.encode("ascii"), bytearray(VALID, "ascii"), None, 1, ["a"]]
)
def test_a_text_is_a_str(wrong: Any) -> None:
    parser = UuidParser()
    for read in (parse_uuid, try_parse_uuid, is_valid_uuid, parser.parse, parser.try_parse):
        with pytest.raises(TypeError, match="the text must be a str"):
            read(wrong)
    with pytest.raises(TypeError):
        parser.is_valid(wrong)


def test_a_str_that_is_a_subclass_is_read_as_the_str_it_is() -> None:
    class Text(str):
        __slots__ = ()

    assert parse_uuid(Text(VALID)) == UUID(VALID)
    assert _refusal(Text(VALID[:3])) == ("LENGTH", 3)


def test_takes_its_text_by_place_alone() -> None:
    parser = UuidParser()
    for read in (parse_uuid, try_parse_uuid, is_valid_uuid, parser.parse, parser.try_parse):
        parameters = inspect.signature(read).parameters
        assert list(parameters) == ["text", "pos", "endpos"]
        assert parameters["text"].kind is inspect.Parameter.POSITIONAL_ONLY
        assert parameters["pos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        assert parameters["endpos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
