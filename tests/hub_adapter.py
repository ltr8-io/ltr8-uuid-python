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
    Form,
    UuidConstraintError,
    UuidFormat,
    UuidSyntaxError,
    uuid_timestamp_field,
    uuid_unix_millis,
    uuid_unix_nanos,
    uuid_variant,
)
from tests.hub.suite import (
    Adapter,
    Calls,
    Case,
    Counts,
    FormatAdapter,
    Handed,
    Json,
    Listing,
    Options,
    PortRefusal,
    Read,
    RefusalKind,
    Write,
    WriteText,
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


def _listing(reasons: tuple[str, ...]) -> Listing:
    return Listing(
        options={"variants": _variants, "versions": _versions},
        reasons=dict.fromkeys(reasons, True),
        constraints=frozenset({"variants", "versions"}),
        value=_value,
        writes=True,
        writes_value=True,
    )


# Each format's reasons (The reasons): under ``uuid-compact`` every place holds a digit, and
# ``SEPARATOR`` never occurs.
LISTINGS: dict[Form, Listing] = {
    "hyphenated": _listing(("DIGIT", "SEPARATOR", "LENGTH")),
    "compact": _listing(("DIGIT", "LENGTH")),
    "braced": _listing(("DIGIT", "SEPARATOR", "LENGTH")),
}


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
    # The value function is handed the value alone: its two halves.
    Read("read_value", "raising", _value_function, answer=_through_halves, handed=Handed(2)),
    Read("try_read_value", "quiet", _value_function, answer=_through_halves, handed=Handed(2)),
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


def _maker(form: Form | None) -> Callable[[Options | None, Any], UuidFormat]:
    """The format of a case: made with the case's options, and with the form of its format, or with
    no form for ``uuid``, whose format is the one of no option (The formats)."""

    def make(options: Options | None, callers: Any) -> UuidFormat:
        given: dict[str, Any] = dict(options or {})
        if callers is not None:
            given |= {"read_refusal": callers.read, "write_refusal": callers.write}
        if form is not None:
            given["form"] = form
        return UuidFormat(**given)

    return make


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


# The places of a form's text that the variant and the four version bits are read from: the first
# digit of the fourth group and of the third.
_FOUND_AT: dict[Form, tuple[int, int]] = {
    "hyphenated": (19, 14),
    "compact": (16, 12),
    "braced": (20, 15),
}


def _form_text(form: Form, value: UUID) -> str:
    """The form's lower-case text of a value, made of the host's own spellings and not the
    library's: the hyphenated text is its ``str``, and the compact its ``hex``."""
    if form == "compact":
        return value.hex
    if form == "braced":
        return "{" + str(value) + "}"
    return str(value)


def _spelling(form: Form) -> Callable[[Case, Json], str | None]:
    def spelling(case: Case, fields: Json) -> str | None:
        """The text a write of the value would write, the form's lower-case spelling."""
        return _form_text(form, _of_case(fields))

    return spelling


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
# the third, whatever the variant. ``case_figures`` states them, and the reader holds them on
# every read and write of each case and on what its caller refusals are handed.


def _found(form: Form, text: str) -> tuple[str, int]:
    variant_at, version_at = _FOUND_AT[form]
    digit = int(text[variant_at], 16)
    variant = _VARIANTS[0 if digit < 8 else 1 if digit < 12 else 2 if digit < 14 else 3]
    return variant, int(text[version_at], 16)


def _found_figures(form: Form) -> Callable[[Case, str, bool], dict[str, Any]]:
    def found_figures(case: Case, side: str, caller: bool) -> dict[str, Any]:
        """The figures a refusal for ``variants`` or ``versions`` carries, of what the text or the
        value holds: the caller's is handed the variant and the four version bits found, on a read
        and on a write alike (The options, What a write's refusal is handed); the library's
        carries none."""
        if not caller:
            return {}
        text = case.input if type(case.input) is str else _form_text(form, _of_case(case.value))
        variant, version = _found(form, text)
        return {"variant": variant, "version": version}

    return found_figures


def _more(case: Case) -> list[str]:
    accepted = case.accepted
    if isinstance(accepted, dict):
        value = _of_case(accepted)
        return _members(value, accepted) + _order(value)
    return []


def _times(timed: bool) -> list[str]:
    """The functions of the value its fields are made by: of the time, where it has one."""
    return ["uuid_variant", "uuid_timestamp_field"] + (
        ["uuid_unix_millis", "uuid_unix_nanos"] if timed else []
    )


def _more_required(case: Case) -> list[str]:
    accepted = case.accepted
    if isinstance(accepted, dict):
        return ["sorted", *_times("timestamp" in accepted)]
    return []


def _format(form: Form, standard: str) -> FormatAdapter:
    """The adapter of one format of the suite: the port's one format type, made with the form that
    format names, its format of no option the constant of that form."""
    return FormatAdapter(
        listing=LISTINGS[form],
        factory="UuidFormat",
        make=_maker(None if form == "hyphenated" else form),
        refusal_class=_CLASSES,
        reads=READS,
        writes=WRITES,
        write_text=WriteText("write_str", "is_writable_str"),
        standard=(standard, getattr(UuidFormat, standard)),
        protocols=(UuidFormat.ReadRefusal, UuidFormat.WriteRefusal),
        handed=_handed,
        options_refusal=(ValueError, TypeError),
        value=_of_case,
        fields=_fields,
        spelling=_spelling(form),
        more=_more,
        more_required=_more_required,
        case_figures={"variants": _found_figures(form), "versions": _found_figures(form)},
        hidden_parts=_hidden,
        unasked={
            "form": "an option, held through the format each format of the suite names",
            "variants": "an option, held through the format the case's options make",
            "versions": "an option, as variants",
            "STANDARD": "asked as the hyphenated form's format of no option, beside the one made of"
            " none",
            "COMPACT": "asked as the compact form's format of no option, as STANDARD",
            "BRACED": "asked as the braced form's format of no option, as STANDARD",
            "DEFAULT_READ_REFUSAL": "the refusal a format made of no refusal raises, which is"
            " asked",
            "DEFAULT_WRITE_REFUSAL": "the same, of a write",
            "ReadRefusal": "the protocol of the reader's caller refusal of a read",
            "WriteRefusal": "the protocol of the reader's caller refusal of a write",
        },
    )


ADAPTER = Adapter(
    hub="ltr8-uuid",
    pin=PIN,
    root=ROOT,
    formats={
        "uuid": _format("hyphenated", "STANDARD"),
        "uuid-compact": _format("compact", "COMPACT"),
        "uuid-braced": _format("braced", "BRACED"),
    },
    # The figures at the pin: the cases judged, and each entry point's questions over them.
    counts=Counts(
        run=5042,
        skipped={},
        asked={
            "by BRACED": 124_458,
            "by COMPACT": 113_287,
            "UuidFormat": 12,
            "UuidFormat with the reader's refusals": 12,
            "by STANDARD": 162_789,
            "by UuidFormat": 438_052,
            "by UuidFormat with the reader's refusals": 438_052,
            "is_valid(a bytes whose methods lie)": 13_059,
            "is_valid(a memoryview of a part)": 13_059,
            "is_valid(a range of a bytearray)": 13_059,
            "is_valid(a range of a memoryview)": 13_059,
            "is_valid(a range of a str in its own characters)": 11_604,
            "is_valid(a range of a str)": 11_619,
            "is_valid(a range of a str beside lone surrogates)": 11_619,
            "is_valid(a range of bytes in its own characters)": 13_044,
            "is_valid(a range of bytes)": 13_059,
            "is_valid(bytearray)": 13_059,
            "is_valid(bytes)": 13_059,
            "is_valid(memoryview)": 13_059,
            "is_valid(str)": 11_619,
            "is_valid(a str whose methods lie)": 11_619,
            "is_writable": 5_637,
            "is_writable again": 420,
            "is_writable_str": 11_619,
            "is_writable_value": 5_637,
            "is_writable_value again": 420,
            "read again": 210,
            "read back": 1_514,
            "read(a bytes whose methods lie)": 13_059,
            "read(a memoryview of a part)": 13_059,
            "read(a range of a bytearray)": 13_059,
            "read(a range of a memoryview)": 13_059,
            "read(a range of a str in its own characters)": 11_604,
            "read(a range of a str)": 11_619,
            "read(a range of a str beside lone surrogates)": 11_619,
            "read(a range of bytes in its own characters)": 13_044,
            "read(a range of bytes)": 13_059,
            "read(bytearray)": 13_059,
            "read(bytes)": 13_059,
            "read(memoryview)": 13_059,
            "read(str)": 11_619,
            "read(a str whose methods lie)": 11_619,
            "read_str(a bytes whose methods lie)": 13_059,
            "read_str(a memoryview of a part)": 13_059,
            "read_str(a range of a bytearray)": 13_059,
            "read_str(a range of a memoryview)": 13_059,
            "read_str(a range of a str in its own characters)": 11_604,
            "read_str(a range of a str)": 11_619,
            "read_str(a range of a str beside lone surrogates)": 11_619,
            "read_str(a range of bytes in its own characters)": 13_044,
            "read_str(a range of bytes)": 13_059,
            "read_str(bytearray)": 13_059,
            "read_str(bytes)": 13_059,
            "read_str(memoryview)": 13_059,
            "read_str(str)": 11_619,
            "read_str(a str whose methods lie)": 11_619,
            "read_value(a bytes whose methods lie)": 13_059,
            "read_value(a memoryview of a part)": 13_059,
            "read_value(a range of a bytearray)": 13_059,
            "read_value(a range of a memoryview)": 13_059,
            "read_value(a range of a str in its own characters)": 11_604,
            "read_value(a range of a str)": 11_619,
            "read_value(a range of a str beside lone surrogates)": 11_619,
            "read_value(a range of bytes in its own characters)": 13_044,
            "read_value(a range of bytes)": 13_059,
            "read_value(bytearray)": 13_059,
            "read_value(bytes)": 13_059,
            "read_value(memoryview)": 13_059,
            "read_value(str)": 11_619,
            "read_value(a str whose methods lie)": 11_619,
            "sorted": 1_514,
            "try_read(a bytes whose methods lie)": 13_059,
            "try_read(a memoryview of a part)": 13_059,
            "try_read(a range of a bytearray)": 13_059,
            "try_read(a range of a memoryview)": 13_059,
            "try_read(a range of a str in its own characters)": 11_604,
            "try_read(a range of a str)": 11_619,
            "try_read(a range of a str beside lone surrogates)": 11_619,
            "try_read(a range of bytes in its own characters)": 13_044,
            "try_read(a range of bytes)": 13_059,
            "try_read(bytearray)": 13_059,
            "try_read(bytes)": 13_059,
            "try_read(memoryview)": 13_059,
            "try_read(str)": 11_619,
            "try_read(a str whose methods lie)": 11_619,
            "try_read_str(a bytes whose methods lie)": 13_059,
            "try_read_str(a memoryview of a part)": 13_059,
            "try_read_str(a range of a bytearray)": 13_059,
            "try_read_str(a range of a memoryview)": 13_059,
            "try_read_str(a range of a str in its own characters)": 11_604,
            "try_read_str(a range of a str)": 11_619,
            "try_read_str(a range of a str beside lone surrogates)": 11_619,
            "try_read_str(a range of bytes in its own characters)": 13_044,
            "try_read_str(a range of bytes)": 13_059,
            "try_read_str(bytearray)": 13_059,
            "try_read_str(bytes)": 13_059,
            "try_read_str(memoryview)": 13_059,
            "try_read_str(str)": 11_619,
            "try_read_str(a str whose methods lie)": 11_619,
            "try_read_value(a bytes whose methods lie)": 13_059,
            "try_read_value(a memoryview of a part)": 13_059,
            "try_read_value(a range of a bytearray)": 13_059,
            "try_read_value(a range of a memoryview)": 13_059,
            "try_read_value(a range of a str in its own characters)": 11_604,
            "try_read_value(a range of a str)": 11_619,
            "try_read_value(a range of a str beside lone surrogates)": 11_619,
            "try_read_value(a range of bytes in its own characters)": 13_044,
            "try_read_value(a range of bytes)": 13_059,
            "try_read_value(bytearray)": 13_059,
            "try_read_value(bytes)": 13_059,
            "try_read_value(memoryview)": 13_059,
            "try_read_value(str)": 11_619,
            "try_read_value(a str whose methods lie)": 11_619,
            "uuid_timestamp_field": 1_514,
            "uuid_unix_millis": 502,
            "uuid_unix_nanos": 502,
            "uuid_variant": 1_514,
            "write": 5_637,
            "write again": 420,
            "write_str": 11_619,
            "write_value": 5_637,
            "write_value again": 420,
        },
    ),
    package=package,
    set_aside={
        "Constraint": "a type of the names a constraint refusal holds",
        "Reason": "a type of the names a syntax refusal holds",
        "Variant": "a type of the names uuid_variant answers",
        "Form": "a type of the names of a format's form",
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
        "The formats": "its rules, asked through every case of each format, of a str and its"
        " octets, each format of the port's one type made with the form it names",
        "The reasons": "the reasons, read and held to the listing",
        # Its members, made by the library's functions of the value, and the order of UUIDs. Octets
        # that are not 16, which no case holds, are held by test_host.py::
        # test_octets_that_are_not_16_are_no_uuid_and_none_is_dropped.
        "The value": {
            "sorted": 1514,
            "uuid_variant": 1514,
            "uuid_timestamp_field": 1514,
            "uuid_unix_millis": 502,
            "uuid_unix_nanos": 502,
        },
        "The options": "its rules, asked through every case that sets them, and the variant and"
        " the version a refusal for an option carries, held as case_figures states them; an option"
        " of the wrong type, which no case holds, is held by"
        " test_options.py::test_a_value_of_the_wrong_type_is_a_type_error",
        "Disputed cases": "no case is disputed, and the reader reads none",
        "The tools": "the hub's tools, of which the shared tests run the plants",
    },
)
