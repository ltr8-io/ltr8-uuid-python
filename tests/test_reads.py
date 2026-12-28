"""What the suite cannot hold of a text's form: every character, the cost, and what a read takes."""

import array
import contextlib
import inspect
import string
import time
import tracemalloc
from typing import Any
from uuid import UUID

import pytest

from ltr8.uuid import UuidFormat, UuidSyntaxError
from tests import STANDARD

VALID = "c232ab00-9414-11ec-b3c8-9f6bdeced846"


def _refusal(text: str) -> tuple[str, int]:
    with pytest.raises(UuidSyntaxError) as caught:
        STANDARD.read(text)
    return caught.value.reason, caught.value.index


def test_reads_the_one_form_in_either_case() -> None:
    for text in (VALID, VALID.upper(), "C232ab00-9414-11EC-b3c8-9F6bdeced846"):
        value = STANDARD.read(text)
        assert type(value) is UUID
        assert str(value) == VALID
        assert value.bytes.hex() == VALID.replace("-", "")
    assert STANDARD.read("00000000-0000-0000-0000-000000000000") == UUID(int=0)
    assert STANDARD.read("ffffffff-ffff-ffff-ffff-ffffffffffff") == UUID(int=2**128 - 1)


def test_a_digit_is_one_of_ascii_in_every_script() -> None:
    # Every code point there is, in the first place of a digit and in the first of a hyphen. What
    # ``int(c, 16)``, ``str.isdigit`` and ``\d`` take beyond ASCII is none of them.
    digits = set(string.hexdigits)
    rest = VALID[1:]
    accepted = []
    for code_point in range(0x110000):
        character = chr(code_point)
        if STANDARD.is_valid(character + rest):
            accepted.append(character)
        assert STANDARD.is_valid(VALID[:8] + character + VALID[9:]) == (character == "-")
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
    assert STANDARD.try_read(text) is None
    assert not STANDARD.is_valid(text)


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
    fmt = UuidFormat()
    reads = (STANDARD.read, STANDARD.try_read, STANDARD.is_valid, fmt.read, fmt.try_read)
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
    assert _asked(STANDARD.read, _Watched("~" * 9 + VALID + "~" * 9), 9, 45) == []


def test_costs_the_same_in_a_very_large_text() -> None:
    # The same reads of a small part, in a text of 10 million characters and by themselves.
    part = VALID[:20] + "!" + VALID[21:]
    large = "\U000000e9" * 5_000_000 + part + "\U000000e9" * 5_000_000
    start = 5_000_000
    fmt = UuidFormat()

    def run(text: str, pos: int, repeated: int) -> float:
        """The time of one round of three reads."""
        started = time.perf_counter()
        for _ in range(repeated):
            assert STANDARD.try_read(text, pos, pos + 37) is None
            assert not fmt.is_valid(text, pos, pos + 36)
            assert not STANDARD.is_valid(text, pos)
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
            assert not STANDARD.is_valid(large, start)
            assert _refusal(longer) == ("LENGTH", 36)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 200_000


@pytest.mark.parametrize(
    "wrong",
    [None, 1, ["a"], list(VALID.encode()), array.array("I", VALID.encode()), VALID.encode()[::2]],
)
def test_a_text_is_a_str_or_octets(wrong: Any) -> None:
    fmt = UuidFormat()
    reads = (fmt.read, fmt.try_read, fmt.read_str, fmt.try_read_str, fmt.is_valid)
    if isinstance(wrong, bytes):
        # Octets of the wrong length are octets, and are refused as the text they are.
        assert not fmt.is_valid(wrong)
        return
    for read in reads:
        with pytest.raises(TypeError, match=r"^the text must be a str, bytes|^the octets must be"):
            read(wrong)
    with pytest.raises(TypeError):
        fmt.try_read_value(wrong, lambda most, least: most)


def test_octets_are_a_text_of_ascii_in_bytes_a_bytearray_or_a_memoryview() -> None:
    octets = VALID.upper().encode("ascii")
    for given in (octets, bytearray(octets), memoryview(octets), memoryview(bytearray(octets))):
        assert STANDARD.read(given) == UUID(VALID)
        assert STANDARD.read_str(given) == VALID.upper()
        assert STANDARD.is_valid(given)
    # A view of another format of one octet an item, and one of a shape, is read as its octets.
    assert STANDARD.read(memoryview(octets).cast("b")) == UUID(VALID)
    assert STANDARD.read(memoryview(octets).cast("B", (6, 6))) == UUID(VALID)
    characters: Any = memoryview(octets).cast("c")
    assert STANDARD.read(characters) == UUID(VALID)
    # One whose octets are not one run, and one of wider items, is no text.
    with pytest.raises(TypeError, match="one run of bytes"):
        STANDARD.read(memoryview(octets + octets)[::2])
    with pytest.raises(TypeError, match="wider items"):
        STANDARD.read(memoryview(array.array("H", [0x3030] * 18)))
    with pytest.raises(TypeError, match="wider items"):
        STANDARD.is_valid(memoryview(array.array("H", [0x3030] * 18)))


@pytest.mark.parametrize(
    ("octets", "reason", "index"),
    [
        (b"", "LENGTH", 0),
        (b"\xc3\xa9" + VALID.encode()[1:], "DIGIT", 0),
        (VALID.encode()[:8] + b"\xe2\x80\x90" + VALID.encode()[9:], "SEPARATOR", 8),
        (VALID.encode()[:35] + b"\xff", "DIGIT", 35),
        (VALID.encode() + b"\xff", "LENGTH", 36),
        (VALID.encode() + b"\xed\xa0\x80", "LENGTH", 36),
        (b"\xed\xa0\x80" + VALID.encode(), "DIGIT", 0),
        (VALID.encode()[:20] + b"\xf0\x9f\x98\x80" + VALID.encode()[21:], "DIGIT", 20),
        (VALID.encode()[:30], "LENGTH", 30),
    ],
)
def test_refuses_octets_at_the_first_octet_out_of_place(
    octets: bytes, reason: str, index: int
) -> None:
    # Each octet is judged alone, whether it begins a character, continues one or does neither.
    with pytest.raises(UuidSyntaxError) as caught:
        STANDARD.read(octets)
    assert (caught.value.reason, caught.value.index) == (reason, index)
    assert STANDARD.try_read(octets) is None
    assert not STANDARD.is_valid(bytearray(octets))


def test_every_octet_beyond_ascii_is_neither_a_digit_nor_a_hyphen() -> None:
    rest = VALID.encode()[1:]
    accepted = [octet for octet in range(256) if STANDARD.is_valid(bytes([octet]) + rest)]
    assert bytes(accepted) == b"0123456789ABCDEFabcdef"
    hyphens = [
        octet
        for octet in range(256)
        if STANDARD.is_valid(VALID.encode()[:8] + bytes([octet]) + VALID.encode()[9:])
    ]
    assert hyphens == [0x2D]


@pytest.mark.parametrize("place", [8, 13, 18, 23])
@pytest.mark.parametrize("octet", [0xAD, 0xAF, 0xED, 0x80, 0xFF])
def test_a_hyphen_with_its_high_bit_set_is_no_hyphen(place: int, octet: int) -> None:
    # 0xAD is 0x2D, a hyphen, with its high bit set: an octet judged by its low seven bits would be
    # taken for one.
    for whole in (VALID.encode(), VALID.encode()[: place + 3]):
        octets = whole[:place] + bytes([octet]) + whole[place + 1 :]
        for given in (octets, bytearray(octets), memoryview(octets)):
            with pytest.raises(UuidSyntaxError) as caught:
                STANDARD.read(given)
            assert (caught.value.reason, caught.value.index) == ("SEPARATOR", place)
            assert STANDARD.try_read(given) is None
            assert not STANDARD.is_valid(given)


_DIGIT_PLACES = [place for place in range(36) if place not in {8, 13, 18, 23}]


@pytest.mark.parametrize("octet", [*range(0xB0, 0xBA), *range(0xC1, 0xC7), *range(0xE1, 0xE7)])
def test_a_digit_with_its_high_bit_set_is_no_digit(
    octet: int,
) -> None:
    # 0xB0 to 0xB9 are the digits 0 to 9 with the high bit set, and 0xC1 to 0xC6 and 0xE1 to 0xE6
    # the letters A to F and a to f.
    for place in _DIGIT_PLACES:
        for whole in (VALID.encode(), VALID.encode()[: place + 1]):
            octets = whole[:place] + bytes([octet]) + whole[place + 1 :]
            with pytest.raises(UuidSyntaxError) as caught:
                STANDARD.read(bytearray(octets))
            assert (caught.value.reason, caught.value.index) == ("DIGIT", place)
            assert STANDARD.try_read(octets) is None


def test_a_str_that_is_a_subclass_is_read_as_the_str_it_is() -> None:
    class Text(str):
        __slots__ = ()

    assert STANDARD.read(Text(VALID)) == UUID(VALID)
    assert _refusal(Text(VALID[:3])) == ("LENGTH", 3)


def test_takes_its_text_by_place_alone() -> None:
    fmt = UuidFormat()
    for read in (STANDARD.read, STANDARD.try_read, STANDARD.is_valid, fmt.read, fmt.try_read):
        parameters = inspect.signature(read).parameters
        assert list(parameters) == ["text", "pos", "endpos"]
        assert parameters["text"].kind is inspect.Parameter.POSITIONAL_ONLY
        assert parameters["pos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        assert parameters["endpos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
