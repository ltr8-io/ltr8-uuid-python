"""
The project's conformance suite, the hub's ``conformance/cases/`` at the commit ``SUITE_PIN`` names,
which ``scripts/fetch-suite.sh`` brings into ``.suite/``.

There is a test for each file of the suite, which fails with every case of it that failed, and tests
of the suite as a whole. A suite that is not fetched, or is of another commit, fails them all.
``LTR8_HUB_UUID`` names a checkout of the hub to read in place of ``.suite/``, so that a change of
the suite is tried before the pin moves, and a copy with wrong answers planted in it is shown to
fail.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from ltr8.uuid import (
    UuidConstraintError,
    UuidParser,
    UuidSyntaxError,
    is_valid_uuid,
    parse_uuid,
    try_parse_uuid,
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
# The port reads a ``str``, and a ``bytes`` is a ``TypeError``, so it lacks the one capability.
# ``docs/differences.md`` of the hub states it.
DECLARED = frozenset({"octets"})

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


Read = Callable[[str, int, int], Any]
"""A read of a text, from an index to an index."""


def _reads(case: Case) -> Iterator[tuple[str, Read, Read, Callable[[str, int, int], bool]]]:
    """
    Each read the library has for the case's format, made with its options: its name, the read that
    raises, the one that answers None, and the one that answers whether. A case that sets no option
    is asked of the plain reads and of a parser made with none.
    """
    if not case.options:
        yield "parse_uuid", parse_uuid, try_parse_uuid, is_valid_uuid
    parser = UuidParser(**case.options)
    yield "parser.parse", parser.parse, parser.try_parse, parser.is_valid


# A case is asked of its text alone, and of its text in a larger one that goes on as a UUID does on
# either side, and whose length in UTF-8 is not its length.
_BEFORE = "\N{GREEK SMALL LETTER PI} = "
_AFTER = "0-f\N{GRINNING FACE}"


def judge(case: Case) -> list[str]:
    """What the library answers that the case does not state, a line for each entry point."""
    if isinstance(case.outcome, Written):
        octets = bytes.fromhex(case.value["octets"])
        text = str(UUID(bytes=octets))
        return [] if text == case.outcome.text else [f"str(UUID(bytes=...)): {text!a}"]
    if isinstance(case.outcome, NoParser):
        try:
            UuidParser(**case.options)
        except ValueError:
            return []
        except Exception as error:  # whatever else is raised fails the case, and not the run
            return [f"the options raise {error!r}, and not a ValueError"]
        return ["the options make a parser"]
    if case.text is None:
        raise AssertionError(f"{case.id} has no text")
    text = case.text
    failures: list[str] = []
    wanted = _expected(case, 0)
    for name, read, attempt, valid in _reads(case):
        answer = _answer(read, text, 0, len(text))
        if answer != wanted:
            failures.append(f"{name}: {answer}, and not {wanted}")
        larger, start = _BEFORE + text + _AFTER, len(_BEFORE)
        expected = _expected(case, start)
        answer = _answer(read, larger, start, start + len(text))
        if answer != expected:
            failures.append(f"{name} in a larger text: {answer}, and not {expected}")
        tried = _answer(attempt, text, 0, len(text), raising=False)
        if tried != (wanted if wanted[0] == "read" else ("read", None)):
            failures.append(f"{name}, the read that answers None: {tried}")
        if valid(text, 0, len(text)) is not (wanted[0] == "read"):
            failures.append(f"is_valid of {name}: {wanted[0] != 'read'}")
        if wanted[0] == "read":
            written = str(read(text, 0, len(text)))
            if written != case.outcome.written:  # type: ignore[union-attr]
                failures.append(f"{name} written: {written!a}")
    return failures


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
    read: Read, text: str, pos: int, endpos: int, *, raising: bool = True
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


def _is_run(case: Case) -> bool:
    return not case.capabilities & DECLARED


@pytest.mark.parametrize("file", _suite(), ids=lambda file: file or "suite")
def test_answers_every_case(file: str) -> None:
    family = _suite()[file]
    failures = [f"fault: {fault}" for fault in family.faults]
    for case in family.cases:
        if _is_run(case):
            failures += [f"{case.id}: {failure}" for failure in judge(case)]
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
    # A declaration marks a case, and the cases skipped are exactly those it marks.
    assert marked.keys() >= DECLARED
    skipped = [case for case in cases if not _is_run(case)]
    assert len(skipped) == CAPABILITIES["octets"] == 165
    assert all(case.octets is not None for case in skipped)
    assert len(cases) - len(skipped) == 1_648
    # The three cases whose version no whole number of this port's type refuses are run: an ``int``
    # holds each, and the port refuses each.
    refused = {"options.refused.2", "options.refused.4", "options.refused.5"}
    assert refused <= {case.id for case in cases if _is_run(case)}
    # Both cases of a lone surrogate are run.
    assert sum("lone_surrogates" in case.capabilities and _is_run(case) for case in cases) == 2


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


def test_finds_a_wrong_answer() -> None:
    """Each kind of statement, made wrong in a case of each, fails that case."""
    asked = set()
    for family in _suite().values():
        for case in family.cases:
            if not _is_run(case):
                continue
            kind = (type(case.outcome), getattr(case.outcome, "reason", None), bool(case.options))
            if kind not in asked:
                asked.add(kind)
                assert judge(case) == []
                assert judge(_made_wrong(case))
    assert {(kind.__name__, reason, options) for kind, reason, options in asked} == {
        ("Accepted", None, False),
        ("Accepted", None, True),
        ("Written", None, False),
        ("Refused", "DIGIT", False),
        ("Refused", "DIGIT", True),
        ("Refused", "SEPARATOR", False),
        ("Refused", "LENGTH", False),
        ("Refused", "LENGTH", True),
        ("Broken", None, True),
        ("NoParser", None, True),
    }


def _made_wrong(case: Case) -> Case:
    match case.outcome:
        case Refused(reason, index):
            assert index is not None
            return replace(case, outcome=Refused(reason, index + 1))
        case Broken(constraint):
            return replace(case, outcome=Broken("versions" if constraint == "variants" else "x"))
        case NoParser():
            return replace(case, options={})
        case Accepted(value, written):
            return replace(case, outcome=Accepted(value | {"variant": "no answer"}, written))
        case Written(text):
            return replace(case, outcome=Written(text + "0"))
    raise AssertionError("an outcome")
