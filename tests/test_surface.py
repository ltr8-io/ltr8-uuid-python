"""What the library publishes, so that a name is added or removed only on purpose."""

import inspect
import pickle
from collections.abc import Iterable
from typing import Any, get_args, get_type_hints
from uuid import UUID

import ltr8
import ltr8.uuid as library
from ltr8.uuid import UuidParser

# These are types of types and values, and have no name of their own to be shown or pickled by.
ALIASES = {"Constraint", "MAX", "NIL", "Reason", "Variant"}
FUNCTIONS = [
    "is_valid_uuid",
    "parse_uuid",
    "try_parse_uuid",
    "uuid_timestamp_field",
    "uuid_unix_millis",
    "uuid_unix_nanos",
    "uuid_variant",
]


def _public(value: object) -> list[str]:
    return [name for name in dir(value) if not name.startswith("_")]


def test_publishes_these_names() -> None:
    assert library.__all__ == [
        "MAX",
        "NIL",
        "Constraint",
        "Reason",
        "UuidConstraintError",
        "UuidError",
        "UuidParser",
        "UuidSyntaxError",
        "Variant",
        *FUNCTIONS,
    ]
    # What a caller can reach in the package is these names and nothing else.
    assert sorted(_public(library)) == sorted(library.__all__)


def test_publishes_these_members() -> None:
    assert _public(UuidParser) == ["is_valid", "parse", "try_parse", "variants", "versions"]
    assert inspect.get_annotations(library.UuidSyntaxError) == {
        "reason": library.Reason,
        "index": int,
    }
    assert inspect.get_annotations(library.UuidConstraintError) == {
        "constraint": library.Constraint,
        "uuid": UUID,
    }
    assert _public(library.UuidError) == ["add_note", "args", "with_traceback"]


def test_every_read_takes_a_text_and_its_range() -> None:
    reads: list[Any] = [library.parse_uuid, library.try_parse_uuid, library.is_valid_uuid]
    reads += [UuidParser.parse, UuidParser.try_parse, UuidParser.is_valid]
    for read in reads:
        names = list(inspect.signature(read).parameters)
        assert names in (["text", "pos", "endpos"], ["self", "text", "pos", "endpos"])
        assert inspect.signature(read).parameters["text"].kind is inspect.Parameter.POSITIONAL_ONLY


def test_every_function_of_a_uuid_takes_it_by_place_alone() -> None:
    for name in [*FUNCTIONS[3:], "uuid_variant"]:
        (value,) = inspect.signature(getattr(library, name)).parameters.values()
        assert value.kind is inspect.Parameter.POSITIONAL_ONLY, name


def test_every_option_is_by_keyword() -> None:
    parameters = inspect.signature(UuidParser).parameters
    assert list(parameters) == ["variants", "versions"]
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in parameters.values())


def test_is_named_where_a_caller_imports_it() -> None:
    for name in library.__all__:
        value: Any = getattr(library, name)
        if name not in ALIASES:
            assert value.__module__ == "ltr8.uuid", name
            assert pickle.loads(pickle.dumps(value)) is value
            assert inspect.getdoc(value), name
    assert inspect.getdoc(UuidParser.parse)
    assert inspect.getdoc(UuidParser.try_parse)
    assert inspect.getdoc(UuidParser.is_valid)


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
    assert get_type_hints(library.UuidSyntaxError)["reason"] == library.Reason
    assert get_type_hints(library.UuidConstraintError)["constraint"] == library.Constraint
    assert get_type_hints(library.UuidConstraintError)["uuid"] is UUID
    assert get_type_hints(library.uuid_variant)["return"] == library.Variant
    assert get_type_hints(library.parse_uuid)["return"] is UUID
    assert get_type_hints(library.try_parse_uuid)["return"] == UUID | None
    assert get_type_hints(library.uuid_unix_nanos)["return"] == int | None
    assert get_type_hints(UuidParser.parse)["return"] is UUID
    assert get_type_hints(UuidParser.__init__)["variants"] == Iterable[library.Variant] | None
    assert get_type_hints(UuidParser.__init__)["versions"] == Iterable[int] | None


def test_names_the_values_a_caller_may_meet() -> None:
    assert get_args(library.Reason) == ("DIGIT", "SEPARATOR", "LENGTH")
    assert get_args(library.Constraint) == ("VARIANTS", "VERSIONS")
    assert get_args(library.Variant) == (
        "NCS_COMPATIBLE",
        "IETF",
        "MICROSOFT_COMPATIBLE",
        "RESERVED_FUTURE",
    )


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
