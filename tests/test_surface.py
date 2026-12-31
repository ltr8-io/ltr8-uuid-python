"""What the library publishes, so that a name is added or removed only on purpose."""

import copy
import inspect
import pickle
from collections.abc import Callable, Iterable
from typing import Any, TypeVar, get_args, get_type_hints
from uuid import UUID

import ltr8
import ltr8.uuid as library
from ltr8.uuid import UuidFormat

# These are types of types and values, and have no name of their own to be shown or pickled by.
ALIASES = {"Constraint", "Form", "MAX", "NIL", "Octets", "Reason", "Variant"}
FUNCTIONS = ["uuid_timestamp_field", "uuid_unix_millis", "uuid_unix_nanos", "uuid_variant"]
READS = ["is_valid", "read", "read_str", "read_value", "try_read", "try_read_str", "try_read_value"]
WRITES = [
    "is_writable",
    "is_writable_str",
    "is_writable_value",
    "write",
    "write_str",
    "write_value",
]


def _public(value: object) -> list[str]:
    return [name for name in dir(value) if not name.startswith("_")]


def test_publishes_these_names() -> None:
    assert library.__all__ == [
        "MAX",
        "NIL",
        "Constraint",
        "Form",
        "Octets",
        "Reason",
        "UuidConstraintError",
        "UuidFormat",
        "UuidParserError",
        "UuidSyntaxError",
        "Variant",
        *FUNCTIONS,
    ]
    # What a caller can reach in the package is these names and nothing else.
    assert sorted(_public(library)) == sorted(library.__all__)
    # The parsers of 1.0.0 are gone, with no alias kept.
    for gone in ("UuidParser", "parse_uuid", "try_parse_uuid", "is_valid_uuid"):
        assert not hasattr(library, gone)


def test_publishes_these_members() -> None:
    assert _public(UuidFormat) == sorted(
        [
            "BRACED",
            "COMPACT",
            "DEFAULT_READ_REFUSAL",
            "DEFAULT_WRITE_REFUSAL",
            "ReadRefusal",
            "STANDARD",
            "WriteRefusal",
            "form",
            "variants",
            "versions",
            *READS,
            *WRITES,
        ]
    )
    assert _public(UuidFormat.ReadRefusal) == ["constraint", "syntax"]
    assert _public(UuidFormat.WriteRefusal) == ["constraint", "syntax"]
    assert inspect.get_annotations(library.UuidSyntaxError) == {
        "reason": library.Reason,
        "index": int,
    }
    assert inspect.get_annotations(library.UuidConstraintError) == {
        "constraint": library.Constraint,
    }
    assert _public(library.UuidParserError) == ["add_note", "args", "with_traceback"]


def test_every_read_takes_a_text_and_its_range() -> None:
    for name in READS:
        parameters = inspect.signature(getattr(UuidFormat, name)).parameters
        names = list(parameters)
        assert names in (
            ["self", "text", "pos", "endpos"],
            ["self", "text", "value", "pos", "endpos"],
        ), name
        assert parameters["text"].kind is inspect.Parameter.POSITIONAL_ONLY
        if "value" in parameters:
            assert parameters["value"].kind is inspect.Parameter.POSITIONAL_ONLY
        assert parameters["pos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        assert parameters["endpos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD


def test_every_write_takes_its_value_by_place_alone() -> None:
    for name in WRITES:
        parameters = list(inspect.signature(getattr(UuidFormat, name)).parameters.values())[1:]
        assert [p.name for p in parameters] in (["value"], ["text"], ["most", "least"]), name
        assert all(p.kind is inspect.Parameter.POSITIONAL_ONLY for p in parameters), name


def test_every_function_of_a_uuid_takes_it_by_place_alone() -> None:
    for name in FUNCTIONS:
        (value,) = inspect.signature(getattr(library, name)).parameters.values()
        assert value.kind is inspect.Parameter.POSITIONAL_ONLY, name


def test_every_option_is_by_keyword() -> None:
    parameters = inspect.signature(UuidFormat).parameters
    assert list(parameters) == ["form", "variants", "versions", "read_refusal", "write_refusal"]
    assert parameters["form"].default == "HYPHENATED"
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in parameters.values())


def test_every_method_of_a_refusal_is_by_place() -> None:
    for protocol in (UuidFormat.ReadRefusal, UuidFormat.WriteRefusal):
        for name in ("syntax", "constraint"):
            parameters = list(inspect.signature(getattr(protocol, name)).parameters.values())[1:]
            assert all(p.kind is inspect.Parameter.POSITIONAL_ONLY for p in parameters)
    names = {
        (protocol.__name__, name): list(inspect.signature(getattr(protocol, name)).parameters)[1:]
        for protocol in (UuidFormat.ReadRefusal, UuidFormat.WriteRefusal)
        for name in ("syntax", "constraint")
    }
    assert names == {
        ("ReadRefusal", "syntax"): ["text", "pos", "endpos", "fmt", "reason", "index"],
        ("ReadRefusal", "constraint"): [
            *["text", "pos", "endpos", "fmt", "constraint", "variant", "version"],
        ],
        ("WriteRefusal", "syntax"): ["text", "fmt", "reason", "index"],
        ("WriteRefusal", "constraint"): ["text", "fmt", "constraint", "variant", "version"],
    }


def test_is_named_where_a_caller_imports_it() -> None:
    for name in library.__all__:
        value: Any = getattr(library, name)
        if name not in ALIASES:
            assert value.__module__ == "ltr8.uuid", name
            assert pickle.loads(pickle.dumps(value)) is value
            assert inspect.getdoc(value), name
    for name in [*READS, *WRITES, "form", "variants", "versions"]:
        assert inspect.getdoc(getattr(UuidFormat, name)), name
    for protocol in (UuidFormat.ReadRefusal, UuidFormat.WriteRefusal):
        assert inspect.getdoc(protocol)
        assert inspect.getdoc(protocol.syntax)
        assert inspect.getdoc(protocol.constraint)


def _public_classes() -> list[type]:
    """Every class of the surface, and every class nested in one as a public attribute."""
    found: list[type] = []
    waiting = [getattr(library, name) for name in sorted(library.__all__)]
    while waiting:
        member = waiting.pop()
        if not inspect.isclass(member) or member in found:
            continue
        found.append(member)
        waiting += [
            value
            for attribute, value in vars(member).items()
            if not attribute.startswith("_") and inspect.isclass(value)
        ]
    return found


def test_every_public_class_names_the_package_and_is_found_by_its_name() -> None:
    classes = _public_classes()
    nested = [cls for cls in classes if "." in cls.__qualname__]
    assert {cls.__qualname__ for cls in nested} == {
        "UuidFormat.ReadRefusal",
        "UuidFormat.WriteRefusal",
    }
    for cls in classes:
        assert cls.__module__ == "ltr8.uuid", cls.__qualname__
        # The pair finds the class, so that a pickle by reference and a copy give it back.
        found: object = library
        for part in cls.__qualname__.split("."):
            found = getattr(found, part)
        assert found is cls, cls.__qualname__
        assert pickle.loads(pickle.dumps(cls)) is cls
        assert copy.copy(cls) is cls
        assert copy.deepcopy(cls) is cls
    signature = str(inspect.signature(UuidFormat))
    assert "_format" not in signature
    assert "read_refusal: ltr8.uuid.UuidFormat.ReadRefusal | None" in signature
    assert "write_refusal: ltr8.uuid.UuidFormat.WriteRefusal | None" in signature
    for protocol in (UuidFormat.ReadRefusal, UuidFormat.WriteRefusal):
        get_type_hints(protocol)
        for method in ("syntax", "constraint"):
            assert "return" in get_type_hints(getattr(protocol, method))
    # The library's own refusals are of private classes, and are found by their names on the format.
    for default in (UuidFormat.DEFAULT_READ_REFUSAL, UuidFormat.DEFAULT_WRITE_REFUSAL):
        assert type(default).__name__.startswith("_")
        assert pickle.loads(pickle.dumps(default)) is default


def test_every_type_hint_resolves() -> None:
    # What reads hints, to make a converter or a schema of a class, fails on one it cannot find.
    for name in library.__all__:
        value: Any = getattr(library, name)
        if inspect.isclass(value):
            get_type_hints(value, include_extras=True)
            for member in vars(value).values():
                if isinstance(member, property):
                    assert member.fget is not None
                    get_type_hints(member.fget)
                elif inspect.isfunction(member):
                    get_type_hints(member)
        elif name not in ALIASES:
            get_type_hints(value)
    for protocol in (UuidFormat.ReadRefusal, UuidFormat.WriteRefusal):
        for method in (protocol.syntax, protocol.constraint):
            assert get_type_hints(method)["fmt"] is UuidFormat
    hints = get_type_hints(UuidFormat.read_value)
    (answer,) = {hints["return"]}
    assert isinstance(answer, TypeVar)
    assert hints["value"] == Callable[[int, int], answer]
    assert get_type_hints(library.UuidSyntaxError)["reason"] == library.Reason
    assert get_type_hints(library.UuidConstraintError)["constraint"] == library.Constraint
    assert get_type_hints(library.uuid_variant)["return"] == library.Variant
    assert get_type_hints(library.uuid_unix_nanos)["return"] == int | None
    assert get_type_hints(UuidFormat.read)["return"] is UUID
    assert get_type_hints(UuidFormat.read)["text"] == str | bytes | bytearray | memoryview
    assert get_type_hints(UuidFormat.try_read)["return"] == UUID | None
    assert get_type_hints(UuidFormat.write)["return"] is str
    assert get_type_hints(UuidFormat.write)["value"] is UUID
    assert get_type_hints(UuidFormat.__init__)["form"] == library.Form
    assert get_type_hints(UuidFormat.__init__)["variants"] == Iterable[library.Variant] | None
    assert get_type_hints(UuidFormat.__init__)["versions"] == Iterable[int] | None
    assert get_type_hints(UuidFormat.__init__)["read_refusal"] == UuidFormat.ReadRefusal | None


def test_names_the_values_a_caller_may_meet() -> None:
    assert get_args(library.Reason) == ("DIGIT", "SEPARATOR", "LENGTH")
    assert get_args(library.Constraint) == ("VARIANTS", "VERSIONS")
    assert get_args(library.Form) == ("HYPHENATED", "COMPACT", "BRACED")
    assert get_args(library.Variant) == (
        "NCS_COMPATIBLE",
        "IETF",
        "MICROSOFT_COMPATIBLE",
        "RESERVED_FUTURE",
    )
    assert get_args(library.Octets) == (bytes, bytearray, memoryview)


def test_defines_no_type_of_a_uuid() -> None:
    # The value is the standard library's, and the library defines none beside it.
    for name in library.__all__:
        value: Any = getattr(library, name)
        assert not (inspect.isclass(value) and issubclass(value, UUID)), name
    assert type(library.NIL) is UUID
    assert type(library.MAX) is UUID
    assert not hasattr(library, "UUID")


def test_is_published_in_a_namespace_package() -> None:
    # Another distribution publishes its own module under ltr8, which a regular package would
    # shadow.
    assert getattr(ltr8, "__file__", None) is None
    assert ltr8.__spec__ is not None
    assert ltr8.__spec__.submodule_search_locations is not None
