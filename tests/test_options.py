"""The options of a parser: what makes none, what it admits, and what Python asks of it."""

import copy
import enum
import pickle
from typing import Any
from uuid import UUID

import pytest

from ltr8.uuid import UuidConstraintError, UuidParser, UuidSyntaxError

ANY_PARSER: Any = UuidParser
NCS = "00000000-0000-0000-0000-000000000000"
V1 = "c232ab00-9414-11ec-b3c8-9f6bdeced846"
V4 = "919108f7-52d1-4320-9bac-f847db4148a8"
V7 = "017f22e2-79b0-7cc3-98c4-dc0c0c07398f"
MICROSOFT = "00000000-0000-4000-c000-000000000046"
FUTURE = "ffffffff-ffff-ffff-ffff-ffffffffffff"


def _constraint(parser: UuidParser, text: str) -> str:
    with pytest.raises(UuidConstraintError) as caught:
        parser.parse(text)
    assert parser.try_parse(text) is None
    assert not parser.is_valid(text)
    assert caught.value.uuid == UUID(text)
    return caught.value.constraint


def test_admits_every_uuid_where_no_option_is_set() -> None:
    parser = UuidParser()
    assert parser.variants is None
    assert parser.versions is None
    for text in (NCS, V1, V4, V7, MICROSOFT, FUTURE):
        assert parser.parse(text) == UUID(text)
        assert parser.is_valid(text)


def test_admits_what_a_list_holds_and_refuses_the_rest() -> None:
    parser = UuidParser(variants=["IETF", "RESERVED_FUTURE"])
    assert [parser.is_valid(text) for text in (NCS, V1, MICROSOFT, FUTURE)] == [
        False,
        True,
        False,
        True,
    ]
    assert _constraint(parser, NCS) == "VARIANTS"
    assert _constraint(parser, MICROSOFT) == "VARIANTS"
    parser = UuidParser(versions=[1, 7])
    assert [parser.is_valid(text) for text in (V1, V4, V7)] == [True, False, True]
    assert _constraint(parser, V4) == "VERSIONS"


def test_a_variant_that_has_no_version_is_refused_for_the_versions() -> None:
    # The Nil and the Max UUIDs are of no variant that has a version, though their four bits are 0
    # and 15, and whatever the host says of them.
    parser = UuidParser(versions=[0, 15])
    assert _constraint(parser, NCS) == "VERSIONS"
    assert _constraint(parser, FUTURE) == "VERSIONS"
    assert _constraint(parser, MICROSOFT) == "VERSIONS"
    assert parser.is_valid("00000000-0000-0000-8000-000000000000")
    assert parser.is_valid("00000000-0000-f000-8000-000000000000")


def test_judges_the_variants_first_and_the_text_before_either() -> None:
    parser = UuidParser(variants=["IETF"], versions=[4])
    assert _constraint(parser, NCS) == "VARIANTS"
    assert _constraint(parser, V1) == "VERSIONS"
    with pytest.raises(UuidSyntaxError):
        parser.parse(NCS[:-1])
    with pytest.raises(UuidSyntaxError):
        parser.parse(" ")


def test_names_a_thing_twice_as_once() -> None:
    once = UuidParser(variants=["IETF"], versions=[4])
    twice = UuidParser(variants=["IETF", "IETF"], versions=[4, 4, 4])
    assert once == twice
    assert hash(once) == hash(twice)
    assert twice.variants == frozenset({"IETF"})
    assert twice.versions == frozenset({4})
    assert [twice.is_valid(text) for text in (V1, V4, NCS)] == [False, True, False]


def test_takes_any_collection_once_and_holds_it_as_a_set() -> None:
    assert UuidParser(versions=(v for v in (1, 4))).versions == frozenset({1, 4})
    assert UuidParser(versions=range(3)).versions == frozenset({0, 1, 2})
    assert UuidParser(versions={7}).versions == frozenset({7})
    assert UuidParser(variants=("NCS_COMPATIBLE",)).variants == frozenset({"NCS_COMPATIBLE"})
    parser = UuidParser(versions=range(16))
    assert parser.versions == frozenset(range(16))
    assert parser.is_valid(V1)
    assert not parser.is_valid(NCS)


@pytest.mark.parametrize(
    "options",
    [
        {"variants": []},
        {"versions": []},
        {"variants": [], "versions": [4]},
        {"variants": ["IETF"], "versions": []},
        {"versions": [16]},
        {"versions": [-1]},
        {"versions": [4, 16]},
        {"versions": [2**53 - 1]},
        {"versions": [-(2**53 - 1)]},
        {"versions": [2**64]},
        {"variants": ["NCS_COMPATIBLE"], "versions": [4]},
        {"variants": ["MICROSOFT_COMPATIBLE", "RESERVED_FUTURE"], "versions": [0]},
        {"variants": ["ietf"]},
        {"variants": ["RFC_9562"]},
        {"variants": ["RFC_4122"]},
        {"variants": [""]},
    ],
)
def test_options_that_no_uuid_meets_make_no_parser(options: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"\w"):
        ANY_PARSER(**options)


@pytest.mark.parametrize(
    "options",
    [
        {"variants": "IETF"},
        {"variants": b"IETF"},
        {"variants": 1},
        {"variants": [1]},
        {"variants": [None]},
        {"variants": [b"IETF"]},
        {"variants": [["IETF"]]},
        {"versions": "4"},
        {"versions": 4},
        {"versions": ["4"]},
        {"versions": [4.0]},
        {"versions": [True]},
        {"versions": [False]},
        {"versions": [None]},
        {"versions": [1, 2.5]},
    ],
)
def test_a_value_of_the_wrong_type_is_a_type_error(options: dict[str, Any]) -> None:
    with pytest.raises(TypeError):
        ANY_PARSER(**options)


def test_takes_its_options_by_keyword() -> None:
    with pytest.raises(TypeError):
        ANY_PARSER(["IETF"])
    with pytest.raises(TypeError):
        ANY_PARSER(variants=["IETF"], strict=True)


def test_is_immutable_equal_hashable_and_shown_whole() -> None:
    parser = UuidParser(variants=["RESERVED_FUTURE", "IETF"], versions=[7, 1])
    for name in ("variants", "versions", "other"):
        with pytest.raises(AttributeError):
            setattr(parser, name, None)
    assert parser == UuidParser(variants=["IETF", "RESERVED_FUTURE"], versions=[1, 7])
    assert parser != UuidParser(variants=["IETF", "RESERVED_FUTURE"], versions=[1])
    assert parser != UuidParser(variants=["IETF"], versions=[1, 7])
    assert UuidParser() != UuidParser(versions=range(16))
    assert UuidParser() != "UuidParser()"
    assert len({parser, UuidParser(variants=["IETF", "RESERVED_FUTURE"], versions=[1, 7])}) == 1
    assert repr(parser) == "UuidParser(variants=['IETF', 'RESERVED_FUTURE'], versions=[1, 7])"
    assert repr(UuidParser()) == "UuidParser()"
    assert eval(repr(parser)) == parser


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_pickles_and_copies_whole(protocol: int) -> None:
    for parser in (UuidParser(), UuidParser(variants=["IETF"], versions=[1, 4, 7])):
        for restored in (
            pickle.loads(pickle.dumps(parser, protocol)),
            copy.copy(parser),
            copy.deepcopy(parser),
        ):
            assert restored == parser
            assert restored.variants == parser.variants
            assert restored.versions == parser.versions


def test_an_empty_list_is_no_list_that_is_unset() -> None:
    # None is unset and admits every UUID, and an empty list admits none, so it makes no parser.
    assert UuidParser(variants=None, versions=None) == UuidParser()
    with pytest.raises(ValueError, match="empty"):
        ANY_PARSER(variants=[])
    with pytest.raises(ValueError, match="empty"):
        ANY_PARSER(versions=())


class _Four(enum.IntEnum):
    FOUR = 4


class _Ietf(enum.StrEnum):
    IETF = "IETF"


def test_holds_its_own_strings_and_ints() -> None:
    # An enum given is no part of what a parser shows or pickles.
    parser: UuidParser = ANY_PARSER(variants=[_Ietf.IETF], versions=[_Four.FOUR])
    assert parser.variants is not None
    assert parser.versions is not None
    (variant,) = parser.variants
    (version,) = parser.versions
    assert (type(variant), type(version)) == (str, int)
    assert repr(parser) == "UuidParser(variants=['IETF'], versions=[4])"
    stored = pickle.dumps(parser)
    assert b"test_options" not in stored
    assert b"Enum" not in stored
    assert pickle.loads(stored) == parser
    assert parser.is_valid(V4)


def test_a_value_of_any_size_is_refused_without_being_quoted() -> None:
    wrongs: list[dict[str, Any]] = [
        {"versions": [10**5000]},
        {"versions": [-(10**5000)]},
        {"variants": ["x" * 1_000_000]},
        {"variants": [""]},
        {"variants": [b"x" * 1_000_000]},
        {"variants": "x" * 1_000_000},
        {"versions": b"\x04"},
        {"versions": b"\x04" * 1_000_000},
        {"versions": ["4" * 1_000_000]},
        {"versions": [4.5e300]},
        {"versions": 10**5000},
        {"variants": [], "versions": []},
    ]
    for options in wrongs:
        with pytest.raises((TypeError, ValueError)) as caught:
            ANY_PARSER(**options)
        assert len(str(caught.value)) < 100, options.keys()
        assert str(caught.value).isascii()
    with pytest.raises(ValueError, match="a version") as caught:
        ANY_PARSER(versions=[10**5000])
    assert str(caught.value) == "a version is from 0 to 15"
    with pytest.raises(ValueError, match="a variant") as caught:
        ANY_PARSER(variants=["x" * 1_000_000])
    assert str(caught.value) == (
        "a variant is one of NCS_COMPATIBLE, IETF, MICROSOFT_COMPATIBLE, RESERVED_FUTURE"
    )
    with pytest.raises(TypeError) as caught:
        ANY_PARSER(versions=b"\x04")
    assert str(caught.value) == "versions must be a list of values, not bytes"
