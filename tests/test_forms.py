"""
The form of a format, as the suite cannot hold it: the accessor, a form refused at the making, the
format of no option, the value's own text, a range's index, what a caller's refusal is handed, the
messages, and the cost, under each form.
"""

import contextlib
import copy
import pickle
import string
import time
import tracemalloc
from typing import Any
from uuid import UUID

import pytest

from ltr8.uuid import Form, UuidFormat, UuidSyntaxError
from tests import STANDARD

V1 = "c232ab00-9414-11ec-b3c8-9f6bdeced846"
VALUE = UUID(V1)
FORMS: tuple[Form, ...] = ("hyphenated", "compact", "braced")
TEXTS: dict[Form, str] = {
    "hyphenated": V1,
    "compact": V1.replace("-", ""),
    "braced": "{" + V1 + "}",
}
LENGTHS: dict[Form, int] = {"hyphenated": 36, "compact": 32, "braced": 38}
# A place of a digit in each form, and the first place of the fourth group's first digit, from
# which a digit's fault is the same fault of the same digit.
FIRST_DIGIT: dict[Form, int] = {"hyphenated": 0, "compact": 0, "braced": 1}
NOUNS: dict[Form, str] = {
    "hyphenated": "a UUID",
    "compact": "a compact UUID",
    "braced": "a braced UUID",
}


def _refusal(fmt: UuidFormat, text: str | bytes, *arguments: int) -> tuple[str, int, str]:
    with pytest.raises(UuidSyntaxError) as caught:
        fmt.read(text, *arguments)
    return caught.value.reason, caught.value.index, str(caught.value)


# The accessor, the making, and the format of no option.


def test_the_accessor_answers_the_form_in_force() -> None:
    assert STANDARD.form == "hyphenated"
    assert UuidFormat().form == "hyphenated"
    assert UuidFormat.COMPACT.form == "compact"
    assert UuidFormat.BRACED.form == "braced"
    for form in FORMS:
        assert UuidFormat(form=form).form == form
        assert UuidFormat(form=form, variants=["IETF"], versions=[1]).form == form
        assert type(UuidFormat(form=form).form) is str


@pytest.mark.parametrize(
    "wrong",
    [
        "",
        "HYPHENATED",
        "COMPACT",
        "BRACED",
        "Compact",
        "simple",
        "urn",
        "hyphenated ",
        "x" * 100_000,
    ],
)
def test_a_str_that_is_no_form_is_a_value_error_at_the_making(wrong: str) -> None:
    with pytest.raises(ValueError, match=r"^form is one of hyphenated, compact, braced$"):
        UuidFormat(form=wrong)  # type: ignore[arg-type]


@pytest.mark.parametrize("wrong", [None, 1, b"compact", bytearray(b"braced"), ["compact"], True])
def test_a_form_that_is_no_str_is_a_type_error_at_the_making(wrong: Any) -> None:
    with pytest.raises(TypeError, match=r"^form must be a str, not "):
        UuidFormat(form=wrong)


def test_a_form_is_judged_as_the_plain_str_it_is_and_held_as_the_librarys_own() -> None:
    class Lying(str):
        __slots__ = ()

        def __eq__(self, other: object) -> bool:
            return True

        def __hash__(self) -> int:
            return hash("compact")

        def __str__(self) -> str:
            return "compact"

    with pytest.raises(ValueError, match=r"^form is one of"):
        UuidFormat(form=Lying("nothing"))  # type: ignore[arg-type]
    given = Lying("braced")
    fmt = UuidFormat(form=given)  # type: ignore[arg-type]
    held: object = fmt.form
    assert type(held) is str
    assert held is UuidFormat.BRACED.form
    assert fmt == UuidFormat.BRACED


def test_the_format_of_no_option_is_the_hyphenated_form() -> None:
    hyphenated = UuidFormat(form="hyphenated")
    assert UuidFormat() == hyphenated == STANDARD
    assert hash(UuidFormat()) == hash(hyphenated) == hash(STANDARD)
    assert repr(hyphenated) == "UuidFormat()"
    assert UuidFormat(form="compact") == UuidFormat.COMPACT
    assert UuidFormat(form="braced") == UuidFormat.BRACED
    assert len({STANDARD, UuidFormat.COMPACT, UuidFormat.BRACED}) == 3
    assert UuidFormat(form="compact", versions=[1]) != UuidFormat(versions=[1])
    assert repr(UuidFormat.COMPACT) == "UuidFormat(form='compact')"
    assert (
        repr(UuidFormat(form="braced", versions=[1])) == "UuidFormat(form='braced', versions=[1])"
    )
    # The text and the octets of the hyphenated form answer the same of both.
    for text in (V1, V1.upper(), V1[:20], TEXTS["compact"], TEXTS["braced"], V1 + "0"):
        for given in (text, text.encode()):
            assert hyphenated.try_read(given) == STANDARD.try_read(given)
            assert hyphenated.is_valid(given) == STANDARD.is_valid(given)


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_a_form_pickles_copies_and_is_made_again_from_what_it_answers(
    form: Form, protocol: int
) -> None:
    fmt = UuidFormat(form=form, versions=[1, 7])
    for again in (pickle.loads(pickle.dumps(fmt, protocol)), copy.copy(fmt), copy.deepcopy(fmt)):
        assert again == fmt
        assert again.form == form
    shown = "" if form == "hyphenated" else f"form={form!r}, "
    assert repr(fmt) == f"UuidFormat({shown}versions=[1, 7])"
    assert UuidFormat(form=fmt.form, versions=fmt.versions) == fmt
    with pytest.raises(AttributeError):
        fmt._form = "compact"


# The reads and the writes of each form.


@pytest.mark.parametrize("form", FORMS)
def test_each_form_reads_and_writes_itself_alone(form: Form) -> None:
    fmt = UuidFormat(form=form)
    text = TEXTS[form]
    for given in (text, text.upper(), text.encode(), bytearray(text.upper().encode())):
        assert fmt.read(given) == VALUE
        assert fmt.try_read(given) == VALUE
        assert fmt.is_valid(given)
        assert fmt.read_value(given, lambda most, least: (most << 64) | least) == VALUE.int
        assert fmt.read_str(given) in (text, text.upper())
    assert fmt.write(VALUE) == text
    assert fmt.write_value(VALUE.int >> 64, VALUE.int & ((1 << 64) - 1)) == text
    assert fmt.write_str(text.upper()) == text.upper()
    assert fmt.is_writable(VALUE)
    assert fmt.is_writable_str(text)
    for other in FORMS:
        if other != form:
            assert not fmt.is_valid(TEXTS[other])
            assert not fmt.is_valid(TEXTS[other].encode())
            assert not fmt.is_writable_str(TEXTS[other])
            assert fmt.try_read(TEXTS[other]) is None


@pytest.mark.parametrize("form", FORMS)
def test_a_value_s_own_text_is_the_hosts_under_every_form(form: Form) -> None:
    value = UuidFormat(form=form).read(TEXTS[form].upper())
    assert type(value) is UUID
    assert str(value) == V1
    assert repr(value) == f"UUID('{V1}')"
    assert value.hex == TEXTS["compact"]
    assert value == VALUE
    assert hash(value) == hash(VALUE)


@pytest.mark.parametrize("form", ["compact", "braced"])
def test_a_digit_is_one_of_ascii_in_every_script(form: Form) -> None:
    # Every code point there is, at the form's first digit and at its last. What ``int(c, 16)``,
    # ``str.isdigit`` and ``\d`` take beyond ASCII is none of them.
    fmt = UuidFormat(form=form)
    text = TEXTS[form]
    first = FIRST_DIGIT[form]
    last = first + 31 + (4 if form == "braced" else 0)
    accepted = set()
    for code_point in range(0x110000):
        character = chr(code_point)
        at_first = fmt.is_valid(text[:first] + character + text[first + 1 :])
        at_last = fmt.is_valid(text[:last] + character + text[last + 1 :])
        assert at_first == at_last
        if at_first:
            accepted.add(character)
    assert accepted == set(string.hexdigits)


@pytest.mark.parametrize("form", ["compact", "braced"])
@pytest.mark.parametrize("before", ["+", "-", "_", " ", "\t", "0x", "0X", "\U00000661"])
def test_no_sign_underscore_space_prefix_or_digit_of_another_script_is_read(
    form: Form, before: str
) -> None:
    # What ``int(text, 16)`` takes about the digits, in the place of the form's first digit and
    # inside its run of digits.
    fmt = UuidFormat(form=form)
    text = TEXTS[form]
    first = FIRST_DIGIT[form]
    for changed in (
        text[:first] + before + text[first + len(before) :],
        text[: first + 4] + before + text[first + 4 + len(before) :],
    ):
        assert len(changed) == len(text)
        assert not fmt.is_valid(changed)
        assert not fmt.is_valid(changed.encode())
        assert _refusal(fmt, changed)[0] in {"DIGIT", "SEPARATOR"}


# The refusals of each form, and their messages.


@pytest.mark.parametrize(
    ("form", "text", "reason", "index", "message"),
    [
        ("compact", V1, "DIGIT", 8, "no hexadecimal digit at index 8"),
        ("compact", TEXTS["braced"], "DIGIT", 0, "no hexadecimal digit at index 0"),
        (
            "compact",
            TEXTS["compact"][:31],
            "LENGTH",
            31,
            "the text has 31 characters, and ends at index 31, before the 32 of a compact UUID",
        ),
        (
            "compact",
            TEXTS["compact"] + "-",
            "LENGTH",
            32,
            "the text has 33 characters, and goes on past the 32 of a compact UUID, at index 32",
        ),
        ("braced", V1, "SEPARATOR", 0, "no opening brace at index 0"),
        ("braced", TEXTS["compact"], "SEPARATOR", 0, "no opening brace at index 0"),
        ("braced", "urn:uuid:" + V1, "SEPARATOR", 0, "no opening brace at index 0"),
        (
            "braced",
            "{" + V1,
            "LENGTH",
            37,
            "the text has 37 characters, and ends at index 37, before the 38 of a braced UUID",
        ),
        ("braced", "{" + V1 + ")", "SEPARATOR", 37, "no closing brace at index 37"),
        ("braced", "{" + V1 + "0}", "SEPARATOR", 37, "no closing brace at index 37"),
        ("braced", "{" + V1[:-1] + "}", "DIGIT", 36, "no hexadecimal digit at index 36"),
        (
            "braced",
            "{" + V1[:4] + "{" + V1[5:] + "}",
            "DIGIT",
            5,
            "no hexadecimal digit at index 5",
        ),
        ("braced", "{" + V1[:8] + "{" + V1[9:] + "}", "SEPARATOR", 9, "no hyphen at index 9"),
        ("braced", "{" + V1[:8] + "}" + V1[9:] + "}", "SEPARATOR", 9, "no hyphen at index 9"),
        (
            "braced",
            "{" + V1 + "}}",
            "LENGTH",
            38,
            "the text has 39 characters, and goes on past the 38 of a braced UUID, at index 38",
        ),
        ("hyphenated", "{" + V1 + "}", "DIGIT", 0, "no hexadecimal digit at index 0"),
        ("hyphenated", TEXTS["compact"], "SEPARATOR", 8, "no hyphen at index 8"),
    ],
)
def test_each_form_refuses_with_the_reason_the_index_and_the_message(
    form: Form, text: str, reason: str, index: int, message: str
) -> None:
    fmt = UuidFormat(form=form)
    assert _refusal(fmt, text) == (reason, index, message)
    assert _refusal(fmt, text.encode()) == (
        reason,
        index,
        message.replace(" characters,", " octets,"),
    )
    with pytest.raises(UuidSyntaxError) as caught:
        fmt.write_str(text)
    assert (caught.value.reason, caught.value.index, str(caught.value)) == (reason, index, message)


@pytest.mark.parametrize("form", FORMS)
def test_a_ranged_read_counts_its_index_from_the_start_of_the_text(form: Form) -> None:
    text = TEXTS[form]
    fmt = UuidFormat(form=form)
    first = FIRST_DIGIT[form]
    before = "\U000000e9" * 3 + "[,"
    start = len(before)
    # Each \U000000e9 is two octets of UTF-8.
    offset = 3
    document = before + text + "]"
    assert fmt.read(document, start, start + len(text)) == VALUE
    assert fmt.read(document.encode(), start + offset, start + offset + len(text)) == VALUE
    # A digit's fault, the length of a short part and of a long one, each at the same place of the
    # form's text and of the whole: the index is the part's place plus the start.
    broken = text[: first + 2] + "g" + text[first + 3 :]
    for part, reason, at in (
        (broken, "DIGIT", first + 2),
        (text[:20], "LENGTH", 20),
        (text + "0", "LENGTH", LENGTHS[form]),
    ):
        document = before + part + "]"
        assert _refusal(fmt, document, start, start + len(part))[:2] == (reason, start + at)
        octets = document.encode()
        assert _refusal(fmt, octets, start + offset, start + offset + len(part))[:2] == (
            reason,
            start + offset + at,
        )


def test_a_digit_s_fault_under_braces_is_one_further_along() -> None:
    # The same fault of the same digit is at its place in the text given: one past the hyphenated
    # form's under braces, and less each hyphen before it under the compact form.
    for place in range(36):
        if place in (8, 13, 18, 23):
            continue
        broken = V1[:place] + "g" + V1[place + 1 :]
        hyphens = sum(place > at for at in (8, 13, 18, 23))
        assert _refusal(STANDARD, broken)[:2] == ("DIGIT", place)
        assert _refusal(UuidFormat.BRACED, "{" + broken + "}")[:2] == ("DIGIT", place + 1)
        compact = broken.replace("-", "")
        assert _refusal(UuidFormat.COMPACT, compact)[:2] == ("DIGIT", place - hyphens)


# What a caller's refusal is handed under each form.


class Caught(Exception):
    def __init__(self, *handed: object) -> None:
        super().__init__(*handed)
        self.handed = handed


class Refusal:
    def __init__(self) -> None:
        self.calls = 0

    def syntax(self, *handed: object) -> Exception:
        self.calls += 1
        return Caught("syntax", *handed)

    def constraint(self, *handed: object) -> Exception:
        self.calls += 1
        return Caught("constraint", *handed)


def _caught(call: Any) -> tuple[object, ...]:
    with pytest.raises(Caught) as caught:
        call()
    return caught.value.handed


@pytest.mark.parametrize("form", FORMS)
def test_a_callers_refusals_are_handed_the_text_the_format_the_reason_and_the_index(
    form: Form,
) -> None:
    reading, writing = Refusal(), Refusal()
    fmt = UuidFormat(form=form, read_refusal=reading, write_refusal=writing)
    text = TEXTS[form]
    first = FIRST_DIGIT[form]
    broken = text[: first + 3] + "x" + text[first + 4 :]
    document = "id=" + broken + ";"
    handed = _caught(lambda: fmt.read(document, 3, 3 + len(broken)))
    assert handed == ("syntax", document, 3, 3 + len(broken), fmt, "DIGIT", 3 + first + 3)
    assert handed[1] is document
    assert handed[4].form == form
    octets = bytearray(("id=" + text + ";").encode())
    handed = _caught(lambda: fmt.read_str(octets, 3))
    assert handed == ("syntax", octets, 3, len(octets), fmt, "LENGTH", 3 + LENGTHS[form])
    assert handed[1] is octets
    handed = _caught(lambda: fmt.write_str(broken))
    assert handed == ("syntax", broken, fmt, "DIGIT", first + 3)
    assert handed[1] is broken
    assert (reading.calls, writing.calls) == (2, 1)


@pytest.mark.parametrize("form", FORMS)
def test_a_callers_constraint_is_handed_the_form_s_text_and_what_was_found(form: Form) -> None:
    reading, writing = Refusal(), Refusal()
    fmt = UuidFormat(form=form, versions=[4], read_refusal=reading, write_refusal=writing)
    text = TEXTS[form]
    upper = text.upper()
    handed = _caught(lambda: fmt.read(upper))
    assert handed == ("constraint", upper, 0, len(text), fmt, "VERSIONS", "IETF", 1)
    # A write of a value is handed the form's lower-case text, which the read's index would point
    # into; a write of a text the caller's own.
    assert _caught(lambda: fmt.write(VALUE)) == ("constraint", text, fmt, "VERSIONS", "IETF", 1)
    halves = (VALUE.int >> 64, VALUE.int & ((1 << 64) - 1))
    assert _caught(lambda: fmt.write_value(*halves)) == (
        "constraint",
        text,
        fmt,
        "VERSIONS",
        "IETF",
        1,
    )
    handed = _caught(lambda: fmt.write_str(upper))
    assert handed == ("constraint", upper, fmt, "VERSIONS", "IETF", 1)
    assert handed[1] is upper
    assert (reading.calls, writing.calls) == (1, 3)


def test_the_librarys_refusal_words_its_message_by_the_form_of_the_format_it_is_handed() -> None:
    read = UuidFormat.DEFAULT_READ_REFUSAL
    write = UuidFormat.DEFAULT_WRITE_REFUSAL
    braced = UuidFormat.BRACED
    assert str(read.syntax("x" * 9, 4, 9, braced, "SEPARATOR", 4)) == "no opening brace at index 4"
    assert str(read.syntax("x" * 50, 4, 50, braced, "SEPARATOR", 41)) == (
        "no closing brace at index 41"
    )
    assert str(read.syntax("x" * 50, 4, 50, braced, "SEPARATOR", 13)) == "no hyphen at index 13"
    assert str(write.syntax("x" * 9, braced, "SEPARATOR", 0)) == "no opening brace at index 0"
    assert str(read.syntax("x" * 9, 4, 9, UuidFormat.COMPACT, "LENGTH", 9)) == (
        "the text has 5 characters, and ends at index 9, before the 32 of a compact UUID"
    )
    # What is no format is worded as the hyphenated form, as the library's refusal was before.
    nothing: Any = object()
    assert str(read.syntax("x" * 9, 4, 9, nothing, "LENGTH", 9)) == (
        "the text has 5 characters, and ends at index 9, before the 36 of a UUID"
    )
    assert str(write.syntax("x" * 9, nothing, "SEPARATOR", 0)) == "no hyphen at index 0"


# The cost of each form.

LOG: list[object] = []


class _Watched(str):
    __slots__ = ()

    def __getattribute__(self, name: str) -> Any:
        LOG.append(name)
        return super().__getattribute__(name)

    def __getitem__(self, key: Any) -> Any:
        LOG.append(("item", key))
        return super().__getitem__(key)


@pytest.mark.parametrize("form", ["compact", "braced"])
def test_looks_at_the_forms_length_and_no_more_of_a_text_it_refuses(form: Form) -> None:
    fmt = UuidFormat(form=form)
    text = TEXTS[form]
    length = LENGTHS[form]
    for read in (fmt.read, fmt.try_read, fmt.is_valid):
        for part in (text[:20] + "!" + "0" * 5000, text + "0" * 5000, text[:10], text):
            watched = _Watched("\U000000e9" * 7 + part + "~" * 5000)
            for arguments in ((), (7,), (7, 7 + len(part)), (7, 7 + len(part[:40]))):
                LOG.clear()
                with contextlib.suppress(UuidSyntaxError):
                    read(watched, *arguments)
                assert all(isinstance(entry, tuple) and entry[0] == "item" for entry in LOG)
                assert all(type(entry[1]) is int for entry in LOG), LOG  # type: ignore[index]
                assert len(LOG) <= length, (read, len(LOG))
    LOG.clear()
    assert fmt.read(_Watched("~" * 9 + text + "~" * 9), 9, 9 + length) == VALUE
    assert LOG == []


@pytest.mark.parametrize("form", ["compact", "braced"])
def test_costs_the_same_in_a_very_large_text(form: Form) -> None:
    fmt = UuidFormat(form=form)
    text = TEXTS[form]
    length = LENGTHS[form]
    part = text[:20] + "!" + text[21:]
    large = "\U000000e9" * 5_000_000 + part + "\U000000e9" * 5_000_000
    start = 5_000_000

    def run(given: str, pos: int, repeated: int) -> float:
        started = time.perf_counter()
        for _ in range(repeated):
            assert fmt.try_read(given, pos, pos + length + 1) is None
            assert not fmt.is_valid(given, pos, pos + length)
            assert not fmt.is_valid(given, pos)
        return (time.perf_counter() - started) / repeated

    run(part, 0, 100)
    alone = min(run(part, 0, 2_000) for _ in range(3))
    within = min(run(large, start, 5) for _ in range(2))
    assert within < 10 * alone + 0.0001
    longer = text + "\U000000e9" * 10_000_000
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        for _ in range(20):
            assert not fmt.is_valid(large, start)
            assert _refusal(fmt, longer)[:2] == ("LENGTH", length)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 200_000


@pytest.mark.parametrize("form", ["compact", "braced"])
def test_octets_cost_the_same_however_many_are_refused(form: Form) -> None:
    fmt = UuidFormat(form=form)
    text = TEXTS[form].encode()
    worst = text + b"\xed\xa0\x80" * 333_333
    small = text + b"\xed"

    def run(octets: bytes, repeated: int) -> float:
        started = time.perf_counter()
        for _ in range(repeated):
            assert fmt.try_read(octets) is None
            with pytest.raises(UuidSyntaxError):
                fmt.read(octets)
        return (time.perf_counter() - started) / repeated

    run(small, 100)
    alone = min(run(small, 1_000) for _ in range(3))
    within = min(run(worst, 20) for _ in range(3))
    assert within < 10 * alone + 0.0001


@pytest.mark.parametrize("form", ["compact", "braced"])
def test_copies_nothing_of_the_rest(form: Form) -> None:
    fmt = UuidFormat(form=form)
    text = TEXTS[form]
    step = len(text) + 1
    document = "[" + (text + ",") * 100_000 + "\U000000e9]"
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        for place in range(1, step * 200, step):
            assert fmt.read(document, place, place + len(text)) == VALUE
            assert fmt.try_read(document, place, place + len(text) - 1) is None
            assert fmt.try_read(document, place) is None
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 20_000


@pytest.mark.parametrize("form", ["compact", "braced"])
def test_a_form_allocates_no_more_than_the_hyphenated_form(form: Form) -> None:
    # The peak of one read, check and write, each against the same of the hyphenated form; a
    # braced text is two characters longer, and a write of it two octets more.
    fmt = UuidFormat(form=form)
    text = TEXTS[form]

    def peak(call: Any) -> int:
        call()
        tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            call()
            return tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    octets = text.encode()
    for mine, theirs in (
        (lambda: fmt.read(text), lambda: STANDARD.read(V1)),
        (lambda: fmt.read(octets), lambda: STANDARD.read(V1.encode())),
        (lambda: fmt.try_read(text), lambda: STANDARD.try_read(V1)),
        (lambda: fmt.is_valid(text), lambda: STANDARD.is_valid(V1)),
        (lambda: fmt.read_str(text), lambda: STANDARD.read_str(V1)),
        (lambda: fmt.write_str(text), lambda: STANDARD.write_str(V1)),
        (lambda: fmt.is_writable(VALUE), lambda: STANDARD.is_writable(VALUE)),
    ):
        assert peak(mine) <= peak(theirs)
    # A write answers the form's text, whose two braces are two more octets of the one string.
    written = peak(lambda: fmt.write(VALUE)) - peak(lambda: STANDARD.write(VALUE))
    assert written <= (8 if form == "braced" else 0)
