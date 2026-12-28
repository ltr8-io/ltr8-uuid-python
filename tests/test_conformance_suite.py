"""
The project's conformance suite, the hub's ``conformance/cases/`` at the commit ``SUITE_PIN`` names,
which ``scripts/fetch-suite.sh`` brings into ``.suite/``.

There is a test for each file of the suite, which fails with every case of it that failed, and tests
of the suite as a whole. A suite that is not fetched, or is of another commit, fails them all.
``LTR8_HUB_UUID`` names a checkout of the hub to read in place of ``.suite/``, so that a change of
the suite is tried before the pin moves, and a copy with wrong answers planted in it is shown to
fail.

Each case is asked of the format, its public surface alone: every read, of the text and of its
UTF-8, whole and in a larger text, the quiet reads and the check, and every write of the value read,
of its halves and of the text as given, with the checks of a write.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import Any, TypeAlias
from uuid import UUID

import pytest

from ltr8.uuid import (
    UuidConstraintError,
    UuidFormat,
    UuidSyntaxError,
    uuid_timestamp_field,
    uuid_unix_millis,
    uuid_unix_nanos,
    uuid_variant,
)
from tests.suite_reader import (
    Accepted,
    Broken,
    Case,
    Family,
    Format,
    NoParser,
    Refused,
    Shape,
    Written,
    read_suite,
)

ROOT = Path(__file__).resolve().parent.parent

# The cases of each file at the commit pinned, from the hub's table of the families, so that a
# moved pin shows what it brings.
FAMILIES = {
    "beyond-ascii.json": 141,
    "choice-rfc-contradictions.json": 12,
    "choice-times.json": 12,
    "choice-versions.json": 38,
    "digit-case.json": 115,
    "first-fault.json": 31,
    "grammar.json": 452,
    "lengths.json": 47,
    "module-tables.json": 24,
    "octets.json": 165,
    "options.json": 114,
    "rfc-examples.json": 16,
    "sampled.json": 400,
    "times.json": 91,
    "variants.json": 75,
    "versions.json": 48,
    "writes.json": 32,
}
TOTAL = 1_813
# What the hub's README lists under The capabilities, by the number of cases that mark each.
CAPABILITIES = {"octets": 165, "lone_surrogates": 2}
# The format reads octets and a ``str`` holds a lone surrogate, so the port lacks no capability.
DECLARED: frozenset[str] = frozenset()

# What the hub's README says of the format.

_VARIANTS = ("NCS_COMPATIBLE", "IETF", "MICROSOFT_COMPATIBLE", "RESERVED_FUTURE")


def _is_int(value: Any) -> bool:
    return type(value) is int


def _list_of(item: Shape) -> Shape:
    return lambda value: isinstance(value, list) and all(map(item, value))


def _is_value(value: Any) -> bool:
    """The members of a value: ``octets`` alone, or those a UUID read has."""
    required = {"octets"}
    optional = {"variant", "version", "timestamp", "unix_millis", "instant"}
    return (
        isinstance(value, dict)
        and required <= value.keys() <= required | optional
        and re.fullmatch("[0-9a-f]{32}", value["octets"]) is not None
        and all(
            _is_int(item) if name in {"version", "unix_millis"} else isinstance(item, str)
            for name, item in value.items()
        )
    )


FORMATS = {
    "uuid": Format(
        _is_value,
        {
            "variants": _list_of(lambda item: item in _VARIANTS),
            "versions": _list_of(_is_int),
        },
        {"DIGIT": True, "SEPARATOR": True, "LENGTH": True},
        frozenset({"variants", "versions"}),
        writes=True,
    )
}


# What the library answers, as the suite states it.


def _stated(value: UUID) -> dict[str, Any]:
    assert type(value) is UUID
    variant = uuid_variant(value)
    stated: dict[str, Any] = {"octets": value.bytes.hex(), "variant": variant}
    if variant == "IETF":
        stated["version"] = value.version
    field = uuid_timestamp_field(value)
    if field is not None:
        stated["timestamp"] = str(field)
        stated["unix_millis"] = uuid_unix_millis(value)
        stated["instant"] = str(uuid_unix_nanos(value))
    return stated


Text: TypeAlias = str | bytes | bytearray
Read = Callable[[Text, int, int], Any]
"""A read of a text, from an index to an index."""


def _format(case: Case) -> UuidFormat:
    return UuidFormat(**case.options)


def _of_halves(most: int, least: int) -> UUID:
    """The UUID of the halves a value function is handed, each held to its type and range."""
    for half in (most, least):
        if type(half) is not int or not 0 <= half < 1 << 64:
            raise AssertionError(f"a half of {half!r}")
    return UUID(int=(most << 64) | least)


def _reads(case: Case) -> Iterator[tuple[str, Read, Read, Read]]:
    """
    Each read the library has for the case's format, made with its options: its name, the read that
    raises, the one that answers None, and the one that answers whether. A case that sets no option
    is asked of the format of no option and of one made with none. Each format is asked through
    every read it has: to a UUID, through a value function, and of the text as given, each of the
    last two made to answer a UUID so that one judgement holds them all.
    """
    made = [_format(case)]
    if not case.options:
        made.insert(0, UuidFormat.STANDARD)
    for number, fmt in enumerate(made):
        name = "format" if number == len(made) - 1 else "STANDARD"
        yield f"{name}.read", fmt.read, fmt.try_read, fmt.is_valid
        yield f"{name}.read_value", *_through_value(fmt)
        yield f"{name}.read_str", *_through_str(fmt)


def _through_value(fmt: UuidFormat) -> tuple[Read, Read, Read]:
    def read(text: Text, pos: int, endpos: int) -> UUID:
        return fmt.read_value(text, _of_halves, pos, endpos)

    def attempt(text: Text, pos: int, endpos: int) -> UUID | None:
        return fmt.try_read_value(text, _of_halves, pos, endpos)

    return read, attempt, fmt.is_valid


def _through_str(fmt: UuidFormat) -> tuple[Read, Read, Read]:
    """The read of the text as given, which answers the range read, as a ``str``."""

    def given(text: Text, pos: int, endpos: int, read: str | None) -> UUID | None:
        if read is None:
            return None
        part = text[max(pos, 0) : endpos]
        expected = part if isinstance(part, str) else part.decode("ascii")
        if read != expected or type(read) is not str:
            raise AssertionError(f"read_str answered {read!a}, and not the text as given")
        return fmt.read(text, pos, endpos)

    def read(text: Text, pos: int, endpos: int) -> UUID | None:
        return given(text, pos, endpos, fmt.read_str(text, pos, endpos))

    def attempt(text: Text, pos: int, endpos: int) -> UUID | None:
        return given(text, pos, endpos, fmt.try_read_str(text, pos, endpos))

    return read, attempt, fmt.is_valid


# A case is asked of its text alone, and of its text in a larger one that goes on as a UUID does on
# either side, and whose length in UTF-8 is not its length. Octets stand among octets of the same,
# and one that is no UTF-8 after them.
_BEFORE = "\N{GREEK SMALL LETTER PI} = "
_AFTER = "0-f\N{GRINNING FACE}"
_BEFORE_OCTETS = _BEFORE.encode()
_AFTER_OCTETS = _AFTER.encode() + b"\xff"

# How many cases each question was asked of, for the test that counts them.
ASKED: Counter[str] = Counter()


def judge(case: Case) -> list[str]:
    """What the library answers that the case does not state, a line for each entry point."""
    if isinstance(case.outcome, Written):
        return _judge_value(case)
    if isinstance(case.outcome, NoParser):
        ASKED["options"] += 1
        try:
            _format(case)
        except ValueError:
            return []
        except Exception as error:  # whatever else is raised fails the case, and not the run
            return [f"options: the options raise {error!r}, and not a ValueError"]
        return ["options: the options make a format"]
    text: Text
    if case.text is not None:
        text = case.text
    elif case.octets is not None:
        text = case.octets
    else:
        raise AssertionError(f"{case.id} has no text")
    failures = _judge_text(case, text)
    if isinstance(case.outcome, Accepted):
        failures += _judge_accepted(case, case.outcome)
    elif isinstance(case.outcome, Broken):
        failures += _judge_written_again(case, case.outcome)
    if case.text is not None:
        failures += _judge_given(case, case.text)
    return failures


def _judge_text(case: Case, text: Text) -> list[str]:
    """Every read of the text, whole, in a larger one, quiet, the check, and of its UTF-8."""
    ASKED["read"] += 1
    failures: list[str] = []
    wanted = _expected(case, 0)
    for name, read, attempt, valid in _reads(case):
        answer = _answer(read, text, 0, len(text))
        if answer != wanted:
            failures.append(f"read: {name}: {answer}, and not {wanted}")
        larger: Text
        if isinstance(text, str):
            larger, start = _BEFORE + text + _AFTER, len(_BEFORE)
        else:
            larger, start = _BEFORE_OCTETS + text + _AFTER_OCTETS, len(_BEFORE_OCTETS)
        expected = _expected(case, start)
        answer = _answer(read, larger, start, start + len(text))
        if answer != expected:
            failures.append(f"range: {name} in a larger text: {answer}, and not {expected}")
        tried = _answer(attempt, text, 0, len(text), raising=False)
        if tried != (wanted if wanted[0] == "read" else ("read", None)):
            failures.append(f"try: {name}, the read that answers None: {tried}")
        if valid(text, 0, len(text)) is not (wanted[0] == "read"):
            failures.append(f"valid: is_valid of {name}: {wanted[0] != 'read'}")
        if isinstance(text, str) and not _holds_a_lone_surrogate(text):
            # The text's UTF-8 is read as the text is, an index counting its octets.
            octets = bytearray(text.encode())
            answer = _answer(read, octets, 0, len(octets))
            converted = _in_octets(wanted, text)
            if answer != converted:
                failures.append(f"octets: {name} of the UTF-8: {answer}, and not {converted}")
    return failures


def _holds_a_lone_surrogate(text: str) -> bool:
    return any(0xD800 <= ord(c) < 0xE000 for c in text)


def _in_octets(answer: tuple[object, ...], text: str) -> tuple[object, ...]:
    """An answer whose index counts code points, with that index counting the text's octets."""
    if answer[0] == "refused" and isinstance(answer[2], int):
        return (*answer[:2], len(text[: answer[2]].encode()))
    return answer


def _writes(fmt: UuidFormat, value: UUID) -> list[tuple[str, Callable[[], str]]]:
    most, least = value.int >> 64, value.int & ((1 << 64) - 1)
    return [
        ("write", lambda: fmt.write(value)),
        ("write_value", lambda: fmt.write_value(most, least)),
    ]


def _checks(fmt: UuidFormat, value: UUID) -> dict[str, bool]:
    most, least = value.int >> 64, value.int & ((1 << 64) - 1)
    return {
        "is_writable": fmt.is_writable(value),
        "is_writable_value": fmt.is_writable_value(most, least),
    }


def _judge_accepted(case: Case, accepted: Accepted) -> list[str]:
    """Each write of the value read, under the case's options, and the text written read again."""
    ASKED["written"] += 1
    value = UUID(accepted.value["octets"])
    fmt = _format(case)
    failures = []
    for name, write in _writes(fmt, value):
        try:
            written: object = write()
        except Exception as error:  # whatever else is raised fails the case, and not the run
            written = error
        if written != accepted.written or type(written) is not str:
            failures.append(f"written: {name}: {written!a}, and not {accepted.written!a}")
    failures += [
        f"written: {name} answers False" for name, ok in _checks(fmt, value).items() if not ok
    ]
    # The text written is read again, by the same format, to the same value.
    again = fmt.try_read(accepted.written or "")
    if again != value:
        failures.append(f"again: the written text is read as {again!r}")
    return failures


def _judge_written_again(case: Case, broken: Broken) -> list[str]:
    """
    The value of a text refused for an option, read with none, is written again by the format of
    the case's options, and refused for that option: no other refusal comes before it.
    """
    ASKED["again"] += 1
    text = case.text if case.text is not None else case.octets
    assert text is not None
    value = UuidFormat.STANDARD.read(text)
    fmt = _format(case)
    failures = []
    for name, write in _writes(fmt, value):
        answer = _refusal_of(write)
        if answer != ("broken", broken.constraint.upper()):
            failures.append(f"again: {name}: {answer}")
    failures += [f"again: {name} answers True" for name, ok in _checks(fmt, value).items() if ok]
    return failures


def _judge_given(case: Case, text: str) -> list[str]:
    """The write of the text as given: the text itself, or the read's refusal of it."""
    ASKED["given"] += 1
    fmt = _format(case)
    answer = _refusal_of(lambda: fmt.write_str(text))
    wanted = _expected(case, 0)
    if wanted[0] == "read":
        wanted = ("written", text)
    failures = [f"given: write_str: {answer}, and not {wanted}"] if answer != wanted else []
    if fmt.is_writable_str(text) is not (wanted[0] == "written"):
        failures.append(f"given: is_writable_str: {wanted[0] != 'written'}")
    return failures


def _judge_value(case: Case) -> list[str]:
    """A value written by every write, of the format of no option and of one made with none."""
    assert isinstance(case.outcome, Written)
    ASKED["value"] += 1
    value = UUID(bytes=bytes.fromhex(case.value["octets"]))
    failures = []
    for fmt in (UuidFormat.STANDARD, _format(case)):
        for name, write in _writes(fmt, value):
            answer = _refusal_of(write)
            if answer != ("written", case.outcome.text):
                failures.append(f"value: {name}: {answer}")
        failures += [
            f"value: {name} answers False" for name, ok in _checks(fmt, value).items() if not ok
        ]
    return failures


def _refusal_of(write: Callable[[], str]) -> tuple[object, ...]:
    try:
        written = write()
    except UuidSyntaxError as error:
        return ("refused", error.reason, error.index)
    except UuidConstraintError as error:
        return ("broken", error.constraint)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        return ("raised", repr(error))
    if type(written) is not str:
        return ("raised", f"{type(written).__name__} is no str")
    return ("written", written)


def _expected(case: Case, start: int) -> tuple[object, ...]:
    match case.outcome:
        case Refused(reason, index):
            assert index is not None
            return ("refused", reason, index + start)
        case Broken(constraint):
            # The suite names the option as the port takes it, and the port names it as a reason is.
            return ("broken", constraint.upper())
        case Accepted(value):
            return ("read", value)
    raise AssertionError(f"{case.id} states no answer to a read")


def _answer(
    read: Read, text: Text, pos: int, endpos: int, *, raising: bool = True
) -> tuple[object, ...]:
    try:
        answer = read(text, pos, endpos)
    except UuidSyntaxError as error:
        return ("refused", error.reason, error.index)
    except UuidConstraintError as error:
        return ("broken", error.constraint)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        return ("raised", repr(error))
    if answer is None and not raising:
        return ("read", None)
    if type(answer) is not UUID:
        return ("raised", f"{type(answer).__name__} is no UUID")
    return ("read", _stated(answer))


# The suite, read once.


def load_suite(root: Path) -> dict[str, Family]:
    """The suite of the checkout at ``root``: fetched, and fetched at the commit it pins."""
    other = os.environ.get("LTR8_HUB_UUID")
    if other is not None:
        return read_suite(Path(other) / "conformance" / "cases", FORMATS)
    fetched = root / ".suite" / "PIN"
    pin = (root / "SUITE_PIN").read_text(encoding="ascii")
    if not fetched.is_file() or fetched.read_text(encoding="ascii") != pin:
        missing = "the suite is not fetched at the commit of SUITE_PIN: run scripts/fetch-suite.sh"
        return {"": Family(faults=[missing])}
    return read_suite(root / ".suite" / "cases", FORMATS)


@cache
def _suite() -> dict[str, Family]:
    return load_suite(ROOT)


def _is_run(case: Case, declared: frozenset[str] = DECLARED) -> bool:
    return not case.capabilities & declared


def _judge_case(case: Case) -> list[str]:
    try:
        return judge(case)
    except Exception as error:  # a case that raises fails, and the others are asked
        return [f"raised {error!r}"]


def _run(suite: Mapping[str, Family]) -> Counter[str]:
    ASKED.clear()
    for family in suite.values():
        for case in family.cases:
            if _is_run(case):
                _judge_case(case)
    return Counter(ASKED)


@pytest.mark.parametrize("file", _suite(), ids=lambda file: file or "suite")
def test_answers_every_case(file: str) -> None:
    family = _suite()[file]
    failures = [f"fault: {fault}" for fault in family.faults]
    for case in family.cases:
        if _is_run(case):
            failures += [f"{case.id}: {failure}" for failure in _judge_case(case)]
    if failures:
        pytest.fail(f"{file}\n" + "\n".join(failures), pytrace=False)


def test_asks_every_case_there_is() -> None:
    suite = _suite()
    assert [fault for family in suite.values() for fault in family.faults] == []
    assert {name: len(family.cases) for name, family in suite.items() if name} == FAMILIES
    cases = [case for family in suite.values() for case in family.cases]
    assert len(cases) == TOTAL == sum(FAMILIES.values())
    assert {case.format for case in cases} == {"uuid"}
    marked = Counter(mark for case in cases for mark in case.capabilities)
    assert marked == CAPABILITIES
    # No case is skipped: the cases of octets and of a lone surrogate are run.
    assert all(_is_run(case) for case in cases)
    assert sum(case.octets is not None for case in cases) == CAPABILITIES["octets"] == 165
    assert sum("lone_surrogates" in case.capabilities for case in cases) == 2
    # The three cases whose version no whole number of this port's type refuses are run: an ``int``
    # holds each, and the port refuses each.
    refused = {"options.refused.2", "options.refused.4", "options.refused.5"}
    assert refused <= {case.id for case in cases}


def test_asks_each_case_every_question_its_shape_asks() -> None:
    # Each case of a text is read, a case accepted is written, a case refused for an option is
    # written again, and each case of a ``str`` is written as given; each value is written.
    cases = [case for family in _suite().values() for case in family.cases]
    shapes = Counter(type(case.outcome).__name__ for case in cases)
    assert shapes == {
        "Accepted": 682,
        "Refused": 1_020,
        "Broken": 67,
        "Written": 32,
        "NoParser": 12,
    }
    texts = sum(case.text is not None for case in cases)
    assert _run(_suite()) == {
        "read": TOTAL - shapes["Written"] - shapes["NoParser"],
        "written": shapes["Accepted"],
        "again": shapes["Broken"],
        "given": texts,
        "value": shapes["Written"],
        "options": shapes["NoParser"],
    }
    assert texts == TOTAL - 32 - 12 - 165


def test_the_pin_is_one_commit_and_the_suite_is_that_commit() -> None:
    pin = (ROOT / "SUITE_PIN").read_text(encoding="ascii")
    assert re.fullmatch("[0-9a-f]{40}\n", pin)
    if "LTR8_HUB_UUID" not in os.environ:
        assert (ROOT / ".suite" / "PIN").read_text(encoding="ascii") == pin


def test_a_suite_that_is_not_fetched_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LTR8_HUB_UUID", raising=False)
    pin = "0" * 40 + "\n"
    (tmp_path / "SUITE_PIN").write_text(pin, encoding="ascii")
    nothing = load_suite(tmp_path)
    assert [fault for family in nothing.values() for fault in family.faults] == [
        "the suite is not fetched at the commit of SUITE_PIN: run scripts/fetch-suite.sh"
    ]
    assert sum(len(family.cases) for family in nothing.values()) == 0
    # A suite of another commit is no better than none, though its files are there.
    (tmp_path / ".suite").mkdir()
    (tmp_path / ".suite" / "PIN").write_text("1" * 40 + "\n", encoding="ascii")
    assert load_suite(tmp_path).keys() == {""}


def test_holds_the_order_to_the_octets_over_every_value_read() -> None:
    values = [
        UUID(case.outcome.value["octets"])
        for family in _suite().values()
        for case in family.cases
        if isinstance(case.outcome, Accepted)
    ]
    assert len(values) == 682
    assert sorted(values) == sorted(values, key=lambda value: value.bytes)
    assert sorted(values) == sorted(values, key=str)
    for first in values[::5]:
        for second in values[::7]:
            assert (first < second) == (first.bytes < second.bytes)
            assert (first == second) == (first.bytes == second.bytes)
            assert hash(first) == hash(second) or first != second


def _kind(case: Case) -> tuple[str, object, bool, bool]:
    return (
        type(case.outcome).__name__,
        getattr(case.outcome, "reason", None),
        bool(case.options),
        case.octets is not None,
    )


def test_finds_a_wrong_answer() -> None:
    """Each kind of statement, made wrong in a case of each, fails that case."""
    asked = set()
    for family in _suite().values():
        for case in family.cases:
            kind = _kind(case)
            if kind not in asked:
                asked.add(kind)
                assert judge(case) == []
                wrongs = [wrong for wrong in _made_wrong(case) if wrong != case]
                assert wrongs
                for wrong in wrongs:
                    assert judge(wrong), (case.id, wrong.outcome)
    assert asked == {
        ("Accepted", None, False, False),
        ("Accepted", None, True, False),
        ("Written", None, False, False),
        ("Refused", "DIGIT", False, False),
        ("Refused", "DIGIT", True, False),
        ("Refused", "DIGIT", False, True),
        ("Refused", "DIGIT", True, True),
        ("Refused", "SEPARATOR", False, False),
        ("Refused", "SEPARATOR", False, True),
        ("Refused", "LENGTH", False, False),
        ("Refused", "LENGTH", True, False),
        ("Refused", "LENGTH", False, True),
        ("Refused", "LENGTH", True, True),
        ("Broken", None, True, False),
        ("NoParser", None, True, False),
    }


def _made_wrong(case: Case) -> list[Case]:
    match case.outcome:
        case Refused(reason, index):
            assert index is not None
            other = "DIGIT" if reason != "DIGIT" else "SEPARATOR"
            return [
                replace(case, outcome=Refused(reason, index + 1)),
                replace(case, outcome=Refused(other, index)),
            ]
        case Broken(constraint):
            other = "versions" if constraint == "variants" else "variants"
            return [replace(case, outcome=Broken(other)), replace(case, outcome=Broken("x"))]
        case NoParser():
            return [replace(case, options={})]
        case Accepted(value, written):
            assert written is not None
            return [
                replace(case, outcome=Accepted(value | {"variant": "no answer"}, written)),
                replace(case, outcome=Accepted(value, written.upper())),
                replace(case, outcome=Accepted(value, written[:-1] + _other(written[-1]))),
            ]
        case Written(text):
            return [
                replace(case, outcome=Written(text + "0")),
                replace(case, outcome=Written(text[:-1] + _other(text[-1]))),
            ]
    raise AssertionError("an outcome")


def _other(digit: str) -> str:
    return "1" if digit == "0" else "0"
