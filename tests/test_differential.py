"""
Random texts and UUIDs, read by the library and by a second reading that shares nothing with it:
the verdict and the octets by ``bytes.fromhex``, the reason and the index by a walk along the
form's template, and the variant, version and time by the digits of the text, in the layouts of
RFC 9562 sections 5.1, 5.6 and 5.7. The two never read a regular expression or a shift.
"""

import random
import string
from datetime import UTC, datetime
from fractions import Fraction
from itertools import zip_longest
from uuid import UUID

from ltr8.uuid import (
    UuidSyntaxError,
    parse_uuid,
    try_parse_uuid,
    uuid_timestamp_field,
    uuid_unix_millis,
    uuid_unix_nanos,
    uuid_variant,
)

TEMPLATE = "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
# What a text is made of: the digits, in both cases, the hyphen, and what nearly is one.
# Beyond ASCII, by code point: accented, digits of other scripts, a full-width digit and letter, a
# superscript, three dashes, two lone surrogates, a supplementary character, and two letters that
# change case into ASCII ones.
BEYOND = "".join(
    map(
        chr,
        [
            0xE9, 0x661, 0x663, 0x6F3, 0x967, 0xFF11, 0xFF41, 0xB2, 0x2013, 0x2212, 0x2010,
            0xD800, 0xDFFF, 0x1F600, 0x10000, 0x130, 0x212A,
        ],
    )
)  # fmt: skip
ALPHABET = string.hexdigits * 3 + "-" * 12 + "gGxX_ +{}:\n\t\x00\x7f" + BEYOND
COUNT = 60_000


def second_reading(text: str) -> tuple[object, ...]:
    """The text read the other way: what it is, and where and why it is not."""
    refusal: tuple[object, ...] | None = None
    for place, (found, wanted) in enumerate(zip_longest(text[:37], TEMPLATE)):
        if found is None or wanted is None:
            refusal = ("LENGTH", place)
        elif wanted == "-" and found != "-":
            refusal = ("SEPARATOR", place)
        elif wanted == "x" and not (found.isascii() and found in string.hexdigits):
            refusal = ("DIGIT", place)
        if refusal is not None:
            break
    # Whether it is a UUID is also told by the 16 octets it makes, with no walk.
    hyphens = [place for place, found in enumerate(text) if found == "-"]
    try:
        octets = bytes.fromhex(text.replace("-", "")) if text.isascii() else b""
    except ValueError:
        octets = b""
    is_uuid = len(text) == 36 and hyphens == [8, 13, 18, 23] and len(octets) == 16
    assert is_uuid == (refusal is None), repr(text)
    return ("read", octets.hex()) if refusal is None else ("refused", *refusal)


def library_reading(text: str) -> tuple[object, ...]:
    try:
        return ("read", parse_uuid(text).bytes.hex())
    except UuidSyntaxError as error:
        return ("refused", error.reason, error.index)


def _mutated(rng: random.Random, valid: str) -> str:
    text = valid
    for _ in range(rng.choice([1, 1, 1, 2, 3])):
        place = rng.randrange(len(text) + 1)
        match rng.randrange(4):
            case 0:
                text = text[:place] + rng.choice(ALPHABET) + text[place + 1 :]
            case 1:
                text = text[:place] + rng.choice(ALPHABET) + text[place:]
            case 2:
                text = text[:place] + text[place + 1 :]
            case _:
                text = text + rng.choice(ALPHABET) * rng.randrange(1, 4)
    return text


def _texts(rng: random.Random) -> list[str]:
    texts = []
    for _ in range(COUNT):
        valid = str(UUID(int=rng.getrandbits(128)))
        valid = valid.upper() if rng.random() < 0.3 else valid
        texts.append(valid)
        texts.append(_mutated(rng, valid))
        size = rng.randrange(0, 46)
        texts.append("".join(rng.choice(ALPHABET) for _ in range(size)))
    return texts


def test_reads_random_texts_as_a_second_reading_does() -> None:
    rng = random.Random(9562)
    texts = _texts(rng)
    read = sum(second_reading(text)[0] == "read" for text in texts)
    reasons = {second_reading(text)[1] for text in texts if second_reading(text)[0] == "refused"}
    # The texts are of every kind: many are UUIDs, and each reason is met.
    assert COUNT <= read < len(texts) // 2
    assert reasons == {"DIGIT", "SEPARATOR", "LENGTH"}
    for text in texts:
        assert library_reading(text) == second_reading(text), repr(text)
        assert (try_parse_uuid(text) is None) == (second_reading(text)[0] == "refused")


def test_reads_random_ranges_of_a_larger_text_as_the_text_alone() -> None:
    rng = random.Random(4122)
    for _ in range(COUNT):
        inner = _mutated(rng, str(UUID(int=rng.getrandbits(128))))
        before = "".join(rng.choice(ALPHABET) for _ in range(rng.randrange(0, 5)))
        after = "".join(rng.choice(ALPHABET) for _ in range(rng.randrange(0, 5)))
        start = len(before)
        alone = second_reading(inner)
        found = library_range(before + inner + after, start, start + len(inner))
        if alone[0] == "refused":
            alone = (*alone[:2], alone[2] + start)  # type: ignore[operator]
        assert found == alone, (before, inner, after)


def library_range(text: str, pos: int, endpos: int) -> tuple[object, ...]:
    try:
        return ("read", parse_uuid(text, pos, endpos).bytes.hex())
    except UuidSyntaxError as error:
        return ("refused", error.reason, error.index)


GREGORIAN = datetime(1582, 10, 15, tzinfo=UTC)
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
# Whole days, from the calendar and not from a constant of the library.
NANOS_FROM_GREGORIAN_TO_EPOCH = -(EPOCH - GREGORIAN).days * 86_400 * 10**9


def second_meaning(digits: str) -> tuple[str, int | None, int | None, int | None, int | None]:
    """The variant, the version, and the timestamp field and instant, read from 32 digits."""
    first = int(digits[16], 16)
    variant = (
        "NCS_COMPATIBLE"
        if first < 8
        else "IETF"
        if first < 12
        else "MICROSOFT_COMPATIBLE"
        if first < 14
        else "RESERVED_FUTURE"
    )
    if variant != "IETF":
        return variant, None, None, None, None
    version = int(digits[12], 16)
    match version:
        case 1:
            field = int(digits[13:16] + digits[8:12] + digits[0:8], 16)
        case 6:
            field = int(digits[0:12] + digits[13:16], 16)
        case 7:
            field = int(digits[0:12], 16)
        case _:
            return variant, version, None, None, None
    instant = field * 10**6 if version == 7 else field * 100 + NANOS_FROM_GREGORIAN_TO_EPOCH
    # Toward the past, as a fraction is, and not as an integer division is made to.
    millis = int(Fraction(instant, 10**6) // 1)
    return variant, version, field, instant, millis


def test_answers_the_meaning_of_random_bits_as_a_second_reading_does() -> None:
    rng = random.Random(7)
    seen: set[object] = set()
    for _ in range(COUNT * 3):
        bits = rng.getrandbits(128)
        # Each variant and version is met often, and the extremes of a field are met too.
        bits = _shaped(rng, bits)
        value = UUID(int=bits)
        digits = value.hex
        variant, version, field, instant, millis = second_meaning(digits)
        assert uuid_variant(value) == variant, digits
        assert (value.version if variant == "IETF" else None) == version
        assert uuid_timestamp_field(value) == field, digits
        assert uuid_unix_nanos(value) == instant, digits
        assert uuid_unix_millis(value) == millis, digits
        seen.add((variant, version, field is not None))
        if version == 1:
            # The standard library's own time, which is a number in every version.
            assert value.time == field
    # Each of the 16 versions of the IETF variant, and each of the other three variants.
    assert len(seen) == 16 + 3


def _shaped(rng: random.Random, bits: int) -> int:
    """Random bits with the variant and the version set, and now and then all of a field set."""
    variant_digit = rng.choice([0, 7, 8, 0xB, 0xC, 0xD, 0xE, 0xF, rng.randrange(16)])
    version = rng.choice([1, 6, 7, rng.randrange(16)])
    bits = (bits & ~(0xF << 60)) | (variant_digit << 60)
    bits = (bits & ~(0xF << 76)) | (version << 76)
    match rng.randrange(6):
        case 0:
            bits |= 0xFFFFFFFFFFFF << 80
        case 1:
            bits &= ~(0xFFFFFFFFFFFF << 80)
    return bits
