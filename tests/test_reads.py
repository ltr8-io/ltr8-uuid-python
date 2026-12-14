"""What the suite cannot hold of a text's form: every character, the cost, and what a read takes."""

import contextlib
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


LOG: list[object] = []


class _Watched(str):
    """A ``str`` that says what is asked of it: each method called, and each index looked at."""

    __slots__ = ()

    def __getattribute__(self, name: str) -> Any:
        LOG.append(name)
        return super().__getattribute__(name)

    def __getitem__(self, key: Any) -> Any:
        LOG.append(("item", key))
        return super().__getitem__(key)


def _asked(read: Any, text: str, *arguments: int) -> list[object]:
    LOG.clear()
    with contextlib.suppress(UuidSyntaxError):
        read(text, *arguments)
    return list(LOG)


def test_looks_at_36_characters_and_no_more_of_a_text_it_refuses() -> None:
    parser = UuidParser()
    reads = (parse_uuid, try_parse_uuid, is_valid_uuid, parser.parse, parser.try_parse)
    for read in reads:
        for part in (VALID[:20] + "!" + "0" * 5000, VALID + "0" * 5000, VALID[:10], VALID):
            before = "\U000000e9" * 7
            text = _Watched(before + part + "~" * 5000)
            for arguments in ((), (7,), (7, 7 + len(part)), (7, 7 + len(part[:40]))):
                asked = _asked(read, text, *arguments)
                # No method of the text, no slice, and no more than its 36 characters, by index.
                assert all(isinstance(entry, tuple) and entry[0] == "item" for entry in asked)
                assert all(type(entry[1]) is int for entry in asked), asked  # type: ignore[index]
                assert len(asked) <= 36, (read, len(asked))


def test_looks_at_nothing_of_a_text_it_reads() -> None:
    assert _asked(parse_uuid, _Watched("~" * 9 + VALID + "~" * 9), 9, 45) == []


def test_costs_the_same_in_a_very_large_text() -> None:
    # The same reads of a small part, in a text of 10 million characters and by themselves.
    part = VALID[:20] + "!" + VALID[21:]
    large = "\U000000e9" * 5_000_000 + part + "\U000000e9" * 5_000_000
    start = 5_000_000
    parser = UuidParser()

    def run(text: str, pos: int, repeated: int) -> float:
        """The time of one round of three reads."""
        started = time.perf_counter()
        for _ in range(repeated):
            assert try_parse_uuid(text, pos, pos + 37) is None
            assert not parser.is_valid(text, pos, pos + 36)
            assert not is_valid_uuid(text, pos)
        return (time.perf_counter() - started) / repeated

    run(part, 0, 100)
    alone = min(run(part, 0, 2_000) for _ in range(3))
    # Few reads of the large text, so that a scan at each of them fails this at once and not in an
    # hour.
    within = min(run(large, start, 5) for _ in range(2))
    # A scan of the text at each read would take a thousand times as long.
    assert within < 10 * alone + 0.0001
    longer = VALID + "\U000000e9" * 10_000_000
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        for _ in range(20):
            assert not is_valid_uuid(large, start)
            assert _refusal(longer) == ("LENGTH", 36)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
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
