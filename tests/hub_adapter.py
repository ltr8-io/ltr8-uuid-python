"""
ltr8-uuid's adapter to the reader of its hub's suite (``tests/hub/``): the one place the library's
names meet the suite's. ``tests/test_hub_suite.py`` runs the shared tests through it.
"""

import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any
from uuid import UUID

import ltr8.uuid as package
from ltr8.uuid import (
    UuidConstraintError,
    UuidFormat,
    UuidSyntaxError,
    uuid_timestamp_field,
    uuid_unix_millis,
    uuid_unix_nanos,
    uuid_variant,
)
from tests.hub.suite import (
    ABSENT,
    Adapter,
    Calls,
    Case,
    Counts,
    FormatAdapter,
    Json,
    Listing,
    Options,
    Outcome,
    PortRefusal,
    Read,
    RefusalKind,
    Write,
    WriteText,
    outcome_of,
    recorded,
)

ROOT = Path(__file__).resolve().parent.parent
PIN = (ROOT / "SUITE_PIN").read_text(encoding="ascii").strip()
_LARGEST = 2**53 - 1
_HALF = (1 << 64) - 1
_VARIANTS = ("NCS_COMPATIBLE", "IETF", "MICROSOFT_COMPATIBLE", "RESERVED_FUTURE")
_OCTETS = re.compile(r"[0-9a-f]{32}")
_COUNT = re.compile(r"-?(0|[1-9][0-9]*)")


# ── the shapes of the README ─────────────────────────────────────────────────────────────────


def _variants(value: Any) -> bool:
    """A list of variant names; one a case refuses, the empty list among them."""
    return type(value) is list and all(type(name) is str for name in value)


def _versions(value: Any) -> bool:
    """A list of integers, of any of the suite's: those a case refuses among them."""
    return type(value) is list and all(type(n) is int and abs(n) <= _LARGEST for n in value)


def _decimal(value: Any) -> bool:
    return type(value) is str and _COUNT.fullmatch(value) is not None


_MEMBERS: dict[str, Callable[[Any], bool]] = {
    "octets": lambda v: type(v) is str and _OCTETS.fullmatch(v) is not None,
    "variant": lambda v: v in _VARIANTS,
    "version": lambda v: type(v) is int,
    "timestamp": _decimal,
    "unix_millis": lambda v: type(v) is int,
    "instant": _decimal,
}


def _value(value: Any) -> bool:
    """A UUID's ``value`` to write, its octets alone; or an ``accepted``, its octets, its variant,
    its version in the IETF variant alone, and its time in versions 1, 6 and 7 alone (The value)."""
    if not isinstance(value, dict) or not all(
        name in _MEMBERS and _MEMBERS[name](held) for name, held in value.items()
    ):
        return False
    if value.keys() == {"octets"}:
        return True
    keys = {"octets", "variant"}
    if value.get("variant") == "IETF":
        keys.add("version")
        if value.get("version") in (1, 6, 7):
            keys |= {"timestamp", "unix_millis", "instant"}
    return value.keys() == keys


LISTING = Listing(
    options={"variants": _variants, "versions": _versions},
    reasons={"DIGIT": True, "SEPARATOR": True, "LENGTH": True},
    constraints=frozenset({"variants", "versions"}),
    value=_value,
    writes=True,
    writes_value=True,
)


# ── the values ───────────────────────────────────────────────────────────────────────────────


def _fields(value: Any) -> Json:
    """The value as a case states it, by the library's functions of the value and the host's
    version; an ``AssertionError`` of what is no ``uuid.UUID``."""
    if type(value) is not UUID:
        raise AssertionError(f"a {type(value).__name__}, and not a uuid.UUID")
    fields: dict[str, Json] = {"octets": value.hex, "variant": uuid_variant(value)}
    if value.version is not None:
        fields["version"] = value.version
    stamp = uuid_timestamp_field(value)
    if stamp is not None:
        fields["timestamp"] = str(stamp)
        fields["unix_millis"] = uuid_unix_millis(value)
        fields["instant"] = str(uuid_unix_nanos(value))
    return fields


def _of_case(fields: Json) -> UUID:
    """The host's UUID of a case's octets, its ``value`` or its ``accepted``."""
    return UUID(hex=fields["octets"])


def _halves(fields: Json, value: Any) -> tuple[int, int]:
    number = int(fields["octets"], 16)
    return number >> 64, number & _HALF


# ── the reads ────────────────────────────────────────────────────────────────────────────────

_ANSWERED = object()


def _value_function(calls: Calls) -> tuple[Any, ...]:
    def value(*parts: Any) -> object:
        calls.append(parts)
        return _ANSWERED

    return (value,)


def _through_halves(result: Any, calls: Calls) -> Json:
    """The value of the two halves ``read_value`` handed the value function, once, each an
    ``int`` from 0 to 2**64 - 1."""
    if result is not _ANSWERED or len(calls) != 1:
        raise AssertionError(f"the value function was called {len(calls)} times")
    parts = calls[0]
    if len(parts) != 2 or any(type(p) is not int or not 0 <= p <= _HALF for p in parts):
        raise AssertionError(f"the value function was handed {parts!a}")
    most, least = parts
    return _fields(UUID(int=(most << 64) | least))


def _through_str(result: Any, calls: Calls) -> Json:
    if type(result) is not str:
        raise AssertionError(f"read_str answered a {type(result).__name__}")
    return result


def _as_given(accepted: Json, text: str) -> Json:
    return text


READS = (
    Read("read", "raising", answer=lambda v, c: _fields(v)),
    Read("try_read", "quiet", answer=lambda v, c: _fields(v)),
    Read("is_valid", "whether"),
    Read("read_value", "raising", _value_function, answer=_through_halves),
    Read("try_read_value", "quiet", _value_function, answer=_through_halves),
    Read("read_str", "raising", answer=_through_str, expected=_as_given),
    Read("try_read_str", "quiet", answer=_through_str, expected=_as_given),
)


# ── the writes ───────────────────────────────────────────────────────────────────────────────

WRITES = (
    Write("write", lambda fields, value: (value,), "is_writable"),
    Write("write_value", _halves, "is_writable_value"),
)


# ── the format ───────────────────────────────────────────────────────────────────────────────

_CLASSES: dict[RefusalKind, type[BaseException]] = {
    "syntax": UuidSyntaxError,
    "constraint": UuidConstraintError,
}


def _make(options: Options | None, callers: Any) -> UuidFormat:
    given: dict[str, Any] = dict(options or {})
    if callers is not None:
        given |= {"read_refusal": callers.read, "write_refusal": callers.write}
    return UuidFormat(**given)


def _handed(side: str, method: str, handed: Mapping[str, Any]) -> PortRefusal:
    """What the library handed the reader's caller refusal, as the reader holds a refusal: a
    constraint's variant and four version bits found among its figures (The options, What a
    write's refusal is handed)."""
    if method == "syntax":
        return PortRefusal("syntax", handed["reason"], index=handed["index"])
    if method == "constraint":
        return PortRefusal(
            "constraint",
            handed["constraint"],
            figures={"variant": handed["variant"], "version": handed["version"]},
        )
    raise AssertionError(f"no refusal of the library is handed to {method}")


def _refusal(thrown: BaseException) -> PortRefusal | None:
    """The library's refusal as the reader holds it."""
    if type(thrown) is UuidSyntaxError:
        return PortRefusal("syntax", thrown.reason, index=thrown.index)
    if type(thrown) is UuidConstraintError:
        return PortRefusal("constraint", thrown.constraint)
    return None


def _hidden(case: Case) -> list[str]:
    """A refusal holds nothing of the text (The format): every part of it, named as the whole
    text, which the reader moves at once."""
    return [case.input] if case.input else []


def _spelling(case: Case, fields: Json) -> str | None:
    """The text a write of the value would write, the host's lower-case spelling."""
    return str(_of_case(fields))


# The members the library's functions make of a value read (The value), each asked once of the
# case's value and held to the case: the fields of every read's answer are made by them too. And
# the order of UUIDs, by their octets as unsigned numbers: the value and the 16 that differ from it
# in the low bit of one octet, sorted, are in the order of their octets.


def _members(value: UUID, accepted: Json) -> list[str]:
    out = []
    variant = recorded(uuid_variant, value)
    if variant != accepted["variant"]:
        out.append(f"uuid_variant answers {variant!a}")
    stamp = recorded(uuid_timestamp_field, value)
    if (None if stamp is None else str(stamp)) != accepted.get("timestamp"):
        out.append(f"uuid_timestamp_field answers {stamp!a}")
    if "timestamp" in accepted:
        millis = recorded(uuid_unix_millis, value)
        if millis != accepted["unix_millis"] or type(millis) is not int:
            out.append(f"uuid_unix_millis answers {millis!a}")
        nanos = recorded(uuid_unix_nanos, value)
        if type(nanos) is not int or str(nanos) != accepted["instant"]:
            out.append(f"uuid_unix_nanos answers {nanos!a}")
    return out


def _order(value: UUID) -> list[str]:
    near = [value, *(UUID(int=value.int ^ (1 << (8 * octet))) for octet in range(16))]
    ordered = recorded(sorted, near)
    if ordered != sorted(near, key=lambda u: u.hex):
        return [f"the UUIDs about {value} sort as {[str(u) for u in ordered]}"]
    return []


# What a refusal for an option is handed (The options, What a write's refusal is handed): the
# variant by the first digit of the fourth group, and the four version bits by the first digit of
# the third, whatever the variant. The reader's caller refusals are handed them, and no statement
# of the adapter's holds a figure made of the value: these questions hold them.


class _Found(Exception):
    def __init__(self, handed: tuple[Any, ...]) -> None:
        super().__init__(handed)
        self.handed = handed


class _Finder:
    """A caller's refusal of a read and of a write, which answers what it was handed after the
    text, the range and the format."""

    __slots__ = ()

    def syntax(self, *handed: Any) -> Exception:
        return _Found(("syntax", *handed[-2:]))

    def constraint(self, *handed: Any) -> Exception:
        return _Found(handed[-3:])


_FINDER = _Finder()


def _found(text: str) -> tuple[str, int]:
    digit = int(text[19], 16)
    variant = _VARIANTS[0 if digit < 8 else 1 if digit < 12 else 2 if digit < 14 else 3]
    return variant, int(text[14], 16)


def _handed_found(name: str, call: Callable[[], Any], constraint: str, text: str) -> list[str]:
    outcome = outcome_of(call)
    want = (constraint.upper(), *_found(text))
    if type(outcome.raised) is not _Found:
        return [f"{name} under the case's options answered {outcome!a}, and not the refusal {want}"]
    if outcome.raised.handed != want:
        return [f"{name}'s refusal was handed {outcome.raised.handed!a}, and not {want!a}"]
    return []


def _finding(options: Options | None) -> UuidFormat:
    return UuidFormat(**dict(options or {}), read_refusal=_FINDER, write_refusal=_FINDER)


def _writes_found(fmt: UuidFormat, value: UUID, constraint: str) -> list[str]:
    text = str(value)
    most, least = value.int >> 64, value.int & _HALF
    return _handed_found(
        "write", lambda: recorded(fmt.write, value), constraint, text
    ) + _handed_found(
        "write_value", lambda: recorded(fmt.write_value, most, least), constraint, text
    )


_READ_FOUND = ["UuidFormat.read", "UuidFormat.write_str"]
_WRITE_FOUND = ["UuidFormat.write", "UuidFormat.write_value"]


def _constraint_of(case: Case) -> str | None:
    refused = case.refused or {}
    constraint = refused.get("constraint")
    return constraint if type(constraint) is str else None


def _more(case: Case) -> list[str]:
    accepted = case.accepted
    if isinstance(accepted, dict):
        value = _of_case(accepted)
        return _members(value, accepted) + _order(value)
    constraint = _constraint_of(case)
    if constraint is None or type(case.input) is not str:
        return []
    text = case.input
    fmt = _finding(case.options)
    return (
        _handed_found("read", lambda: recorded(fmt.read, text), constraint, text)
        + _handed_found("write_str", lambda: recorded(fmt.write_str, text), constraint, text)
        + _writes_found(fmt, UUID(text), constraint)
    )


def _more_value(case: Case, value: Any, answered: Mapping[str, Outcome]) -> list[str]:
    constraint = _constraint_of(case)
    if constraint is None or type(value) is not UUID:
        return []
    return _writes_found(_finding(case.options), value, constraint)


def _times(timed: bool) -> list[str]:
    """The functions of the value its fields are made by: of the time, where it has one."""
    return ["uuid_variant", "uuid_timestamp_field"] + (
        ["uuid_unix_millis", "uuid_unix_nanos"] if timed else []
    )


def _more_required(case: Case) -> list[str]:
    accepted = case.accepted
    if isinstance(accepted, dict):
        return ["sorted", *_times("timestamp" in accepted)]
    if _constraint_of(case) is None:
        return []
    if case.value is not ABSENT:
        return _WRITE_FOUND
    if type(case.input) is not str:
        return []
    return _READ_FOUND + _WRITE_FOUND


FORMAT = FormatAdapter(
    listing=LISTING,
    factory="UuidFormat",
    make=_make,
    refusal_class=_CLASSES,
    reads=READS,
    writes=WRITES,
    write_text=WriteText("write_str", "is_writable_str"),
    standard=("STANDARD", UuidFormat.STANDARD),
    protocols=(UuidFormat.ReadRefusal, UuidFormat.WriteRefusal),
    handed=_handed,
    options_refusal=(ValueError, TypeError),
    value=_of_case,
    fields=_fields,
    spelling=_spelling,
    more=_more,
    more_value=_more_value,
    more_required=_more_required,
    hidden_parts=_hidden,
    unasked={
        "variants": "an option, held through the format the case's options make",
        "versions": "an option, as variants",
        "STANDARD": "asked as the format of no option, beside the one made of none",
        "DEFAULT_READ_REFUSAL": "the refusal a format made of no refusal raises, which is asked",
        "DEFAULT_WRITE_REFUSAL": "the same, of a write",
        "ReadRefusal": "the protocol of the reader's caller refusal of a read",
        "WriteRefusal": "the protocol of the reader's caller refusal of a write",
    },
)


ADAPTER = Adapter(
    hub="ltr8-uuid",
    pin=PIN,
    root=ROOT,
    formats={"uuid": FORMAT},
    # The figures at the pin: the cases judged, and each entry point's questions over them.
    counts=Counts(
        run=1974,
        skipped={},
        asked={
            "UuidFormat": 12,
            "UuidFormat with the reader's refusals": 12,
            "UuidFormat.read": 70,
            "UuidFormat.write": 166,
            "UuidFormat.write_str": 70,
            "UuidFormat.write_value": 166,
            "by STANDARD": 141761,
            "by UuidFormat": 152713,
            "by UuidFormat with the reader's refusals": 152713,
            "is_valid(a bytes whose methods lie)": 5211,
            "is_valid(a memoryview of a part)": 5211,
            "is_valid(a range of a bytearray)": 5211,
            "is_valid(a range of a memoryview)": 5211,
            "is_valid(a range of a str in its own characters)": 4719,
            "is_valid(a range of a str)": 4728,
            "is_valid(a range of bytes in its own characters)": 5202,
            "is_valid(a range of bytes)": 5211,
            "is_valid(bytearray)": 5211,
            "is_valid(bytes)": 5211,
            "is_valid(memoryview)": 5211,
            "is_valid(str)": 4728,
            "is_writable": 2429,
            "is_writable again": 140,
            "is_writable_str": 4728,
            "is_writable_value": 2429,
            "is_writable_value again": 140,
            "read again": 70,
            "read back": 688,
            "read(a bytes whose methods lie)": 5211,
            "read(a memoryview of a part)": 5211,
            "read(a range of a bytearray)": 5211,
            "read(a range of a memoryview)": 5211,
            "read(a range of a str in its own characters)": 4719,
            "read(a range of a str)": 4728,
            "read(a range of bytes in its own characters)": 5202,
            "read(a range of bytes)": 5211,
            "read(bytearray)": 5211,
            "read(bytes)": 5211,
            "read(memoryview)": 5211,
            "read(str)": 4728,
            "read_str(a bytes whose methods lie)": 5211,
            "read_str(a memoryview of a part)": 5211,
            "read_str(a range of a bytearray)": 5211,
            "read_str(a range of a memoryview)": 5211,
            "read_str(a range of a str in its own characters)": 4719,
            "read_str(a range of a str)": 4728,
            "read_str(a range of bytes in its own characters)": 5202,
            "read_str(a range of bytes)": 5211,
            "read_str(bytearray)": 5211,
            "read_str(bytes)": 5211,
            "read_str(memoryview)": 5211,
            "read_str(str)": 4728,
            "read_value(a bytes whose methods lie)": 5211,
            "read_value(a memoryview of a part)": 5211,
            "read_value(a range of a bytearray)": 5211,
            "read_value(a range of a memoryview)": 5211,
            "read_value(a range of a str in its own characters)": 4719,
            "read_value(a range of a str)": 4728,
            "read_value(a range of bytes in its own characters)": 5202,
            "read_value(a range of bytes)": 5211,
            "read_value(bytearray)": 5211,
            "read_value(bytes)": 5211,
            "read_value(memoryview)": 5211,
            "read_value(str)": 4728,
            "sorted": 688,
            "try_read(a bytes whose methods lie)": 5211,
            "try_read(a memoryview of a part)": 5211,
            "try_read(a range of a bytearray)": 5211,
            "try_read(a range of a memoryview)": 5211,
            "try_read(a range of a str in its own characters)": 4719,
            "try_read(a range of a str)": 4728,
            "try_read(a range of bytes in its own characters)": 5202,
            "try_read(a range of bytes)": 5211,
            "try_read(bytearray)": 5211,
            "try_read(bytes)": 5211,
            "try_read(memoryview)": 5211,
            "try_read(str)": 4728,
            "try_read_str(a bytes whose methods lie)": 5211,
            "try_read_str(a memoryview of a part)": 5211,
            "try_read_str(a range of a bytearray)": 5211,
            "try_read_str(a range of a memoryview)": 5211,
            "try_read_str(a range of a str in its own characters)": 4719,
            "try_read_str(a range of a str)": 4728,
            "try_read_str(a range of bytes in its own characters)": 5202,
            "try_read_str(a range of bytes)": 5211,
            "try_read_str(bytearray)": 5211,
            "try_read_str(bytes)": 5211,
            "try_read_str(memoryview)": 5211,
            "try_read_str(str)": 4728,
            "try_read_value(a bytes whose methods lie)": 5211,
            "try_read_value(a memoryview of a part)": 5211,
            "try_read_value(a range of a bytearray)": 5211,
            "try_read_value(a range of a memoryview)": 5211,
            "try_read_value(a range of a str in its own characters)": 4719,
            "try_read_value(a range of a str)": 4728,
            "try_read_value(a range of bytes in its own characters)": 5202,
            "try_read_value(a range of bytes)": 5211,
            "try_read_value(bytearray)": 5211,
            "try_read_value(bytes)": 5211,
            "try_read_value(memoryview)": 5211,
            "try_read_value(str)": 4728,
            "uuid_timestamp_field": 688,
            "uuid_unix_millis": 241,
            "uuid_unix_nanos": 241,
            "uuid_variant": 688,
            "write": 2429,
            "write again": 140,
            "write_str": 4728,
            "write_value": 2429,
            "write_value again": 140,
        },
    ),
    package=package,
    set_aside={
        "Constraint": "a type of the names a constraint refusal holds",
        "Reason": "a type of the names a syntax refusal holds",
        "Variant": "a type of the names uuid_variant answers",
        "Octets": "a type of the octets a read takes, each of which the reader gives",
        "UuidParserError": "the base of the library's refusals",
        "NIL": "the Nil UUID, a value of the host's type, which the cases read and write",
        "MAX": "the Max UUID, a value of the host's type, which the cases read and write",
    },
    refusal_classes={
        "syntax": (UuidSyntaxError,),
        "constraint": (UuidConstraintError,),
    },
    refusal=_refusal,
    refusal_fields={"reason": "name", "constraint": "name", "index": "figure"},
    # The README's sections the reader does not read by their headings: what each asks.
    sections={
        "The format": "its rules, asked through every case of the format, of a str and its octets",
        "The reasons": "the reasons, read and held to the listing",
        # Its members, made by the library's functions of the value, and the order of UUIDs.
        "The value": {
            "sorted": 688,
            "uuid_variant": 688,
            "uuid_timestamp_field": 688,
            "uuid_unix_millis": 241,
            "uuid_unix_nanos": 241,
        },
        # Its rules, asked through every case that sets them; and the variant and the version a
        # refusal for an option is handed, by the reads and writes the adapter asks of it.
        "The options": {
            "UuidFormat.read": 70,
            "UuidFormat.write_str": 70,
            "UuidFormat.write": 166,
            "UuidFormat.write_value": 166,
        },
        "Disputed cases": "no case is disputed, and the reader reads none",
        "The tools": "the hub's tools, of which the shared tests run the plants",
    },
)
