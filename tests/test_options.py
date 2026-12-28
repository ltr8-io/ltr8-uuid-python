"""The options of a format: what makes none, what it admits, and what Python asks of it."""

import copy
import enum
import pickle
from typing import Any
from uuid import UUID

import pytest

from ltr8.uuid import UuidConstraintError, UuidFormat, UuidSyntaxError

ANY_FORMAT: Any = UuidFormat
NCS = "00000000-0000-0000-0000-000000000000"
V1 = "c232ab00-9414-11ec-b3c8-9f6bdeced846"
V4 = "919108f7-52d1-4320-9bac-f847db4148a8"
V7 = "017f22e2-79b0-7cc3-98c4-dc0c0c07398f"
MICROSOFT = "00000000-0000-4000-c000-000000000046"
FUTURE = "ffffffff-ffff-ffff-ffff-ffffffffffff"


def _constraint(fmt: UuidFormat, text: str) -> str:
    with pytest.raises(UuidConstraintError) as caught:
        fmt.read(text)
    assert fmt.try_read(text) is None
    assert not fmt.is_valid(text)
    return caught.value.constraint


def test_admits_every_uuid_where_no_option_is_set() -> None:
    fmt = UuidFormat()
    assert fmt.variants is None
    assert fmt.versions is None
    for text in (NCS, V1, V4, V7, MICROSOFT, FUTURE):
        assert fmt.read(text) == UUID(text)
        assert fmt.is_valid(text)


def test_admits_what_a_list_holds_and_refuses_the_rest() -> None:
    fmt = UuidFormat(variants=["IETF", "RESERVED_FUTURE"])
    assert [fmt.is_valid(text) for text in (NCS, V1, MICROSOFT, FUTURE)] == [
        False,
        True,
        False,
        True,
    ]
    assert _constraint(fmt, NCS) == "VARIANTS"
    assert _constraint(fmt, MICROSOFT) == "VARIANTS"
    fmt = UuidFormat(versions=[1, 7])
    assert [fmt.is_valid(text) for text in (V1, V4, V7)] == [True, False, True]
    assert _constraint(fmt, V4) == "VERSIONS"


def test_a_variant_that_has_no_version_is_refused_for_the_versions() -> None:
    # The Nil and the Max UUIDs are of no variant that has a version, though their four bits are 0
    # and 15, and whatever the host says of them.
    fmt = UuidFormat(versions=[0, 15])
    assert _constraint(fmt, NCS) == "VERSIONS"
    assert _constraint(fmt, FUTURE) == "VERSIONS"
    assert _constraint(fmt, MICROSOFT) == "VERSIONS"
    assert fmt.is_valid("00000000-0000-0000-8000-000000000000")
    assert fmt.is_valid("00000000-0000-f000-8000-000000000000")


def test_judges_the_variants_first_and_the_text_before_either() -> None:
    fmt = UuidFormat(variants=["IETF"], versions=[4])
    assert _constraint(fmt, NCS) == "VARIANTS"
    assert _constraint(fmt, V1) == "VERSIONS"
    with pytest.raises(UuidSyntaxError):
        fmt.read(NCS[:-1])
    with pytest.raises(UuidSyntaxError):
        fmt.read(" ")


def test_names_a_thing_twice_as_once() -> None:
    once = UuidFormat(variants=["IETF"], versions=[4])
    twice = UuidFormat(variants=["IETF", "IETF"], versions=[4, 4, 4])
    assert once == twice
    assert hash(once) == hash(twice)
    assert twice.variants == frozenset({"IETF"})
    assert twice.versions == frozenset({4})
    assert [twice.is_valid(text) for text in (V1, V4, NCS)] == [False, True, False]


def test_takes_any_collection_once_and_holds_it_as_a_set() -> None:
    assert UuidFormat(versions=(v for v in (1, 4))).versions == frozenset({1, 4})
    assert UuidFormat(versions=range(3)).versions == frozenset({0, 1, 2})
    assert UuidFormat(versions={7}).versions == frozenset({7})
    assert UuidFormat(variants=("NCS_COMPATIBLE",)).variants == frozenset({"NCS_COMPATIBLE"})
    fmt = UuidFormat(versions=range(16))
    assert fmt.versions == frozenset(range(16))
    assert fmt.is_valid(V1)
    assert not fmt.is_valid(NCS)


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
def test_options_that_no_uuid_meets_make_no_format(options: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"\w"):
        ANY_FORMAT(**options)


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
        ANY_FORMAT(**options)


def test_takes_its_options_by_keyword() -> None:
    with pytest.raises(TypeError):
        ANY_FORMAT(["IETF"])
    with pytest.raises(TypeError):
        ANY_FORMAT(variants=["IETF"], strict=True)


def test_is_immutable_equal_hashable_and_shown_whole() -> None:
    fmt = UuidFormat(variants=["RESERVED_FUTURE", "IETF"], versions=[7, 1])
    for name in ("variants", "versions", "other"):
        with pytest.raises(AttributeError):
            setattr(fmt, name, None)
    assert fmt == UuidFormat(variants=["IETF", "RESERVED_FUTURE"], versions=[1, 7])
    assert fmt != UuidFormat(variants=["IETF", "RESERVED_FUTURE"], versions=[1])
    assert fmt != UuidFormat(variants=["IETF"], versions=[1, 7])
    assert UuidFormat() != UuidFormat(versions=range(16))
    assert UuidFormat() != "UuidFormat()"
    assert len({fmt, UuidFormat(variants=["IETF", "RESERVED_FUTURE"], versions=[1, 7])}) == 1
    assert repr(fmt) == "UuidFormat(variants=['IETF', 'RESERVED_FUTURE'], versions=[1, 7])"
    assert repr(UuidFormat()) == "UuidFormat()"
    assert eval(repr(fmt)) == fmt


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_pickles_and_copies_whole(protocol: int) -> None:
    for fmt in (UuidFormat(), UuidFormat(variants=["IETF"], versions=[1, 4, 7])):
        for restored in (
            pickle.loads(pickle.dumps(fmt, protocol)),
            copy.copy(fmt),
            copy.deepcopy(fmt),
        ):
            assert restored == fmt
            assert restored.variants == fmt.variants
            assert restored.versions == fmt.versions


def test_an_empty_list_is_no_list_that_is_unset() -> None:
    # None is unset and admits every UUID, and an empty list admits none, so it makes no format.
    assert UuidFormat(variants=None, versions=None) == UuidFormat()
    with pytest.raises(ValueError, match="empty"):
        ANY_FORMAT(variants=[])
    with pytest.raises(ValueError, match="empty"):
        ANY_FORMAT(versions=())


class _Four(enum.IntEnum):
    FOUR = 4


class _Ietf(enum.StrEnum):
    IETF = "IETF"


def test_holds_its_own_strings_and_ints() -> None:
    # An enum given is no part of what a format shows or pickles.
    fmt: UuidFormat = ANY_FORMAT(variants=[_Ietf.IETF], versions=[_Four.FOUR])
    assert fmt.variants is not None
    assert fmt.versions is not None
    (variant,) = fmt.variants
    (version,) = fmt.versions
    assert (type(variant), type(version)) == (str, int)
    assert repr(fmt) == "UuidFormat(variants=['IETF'], versions=[4])"
    stored = pickle.dumps(fmt)
    assert b"test_options" not in stored
    assert b"Enum" not in stored
    assert pickle.loads(stored) == fmt
    assert fmt.is_valid(V4)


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
            ANY_FORMAT(**options)
        assert len(str(caught.value)) < 100, options.keys()
        assert str(caught.value).isascii()
    with pytest.raises(ValueError, match="a version") as caught:
        ANY_FORMAT(versions=[10**5000])
    assert str(caught.value) == "a version is from 0 to 15"
    with pytest.raises(ValueError, match="a variant") as caught:
        ANY_FORMAT(variants=["x" * 1_000_000])
    assert str(caught.value) == (
        "a variant is one of NCS_COMPATIBLE, IETF, MICROSOFT_COMPATIBLE, RESERVED_FUTURE"
    )
    with pytest.raises(TypeError) as caught:
        ANY_FORMAT(versions=b"\x04")
    assert str(caught.value) == "versions must be a list of values, not bytes"


class _LyingName(str):
    """A ``str`` whose comparisons and hash say what it is not."""

    __slots__ = ()

    def __eq__(self, other: object) -> bool:
        raise AssertionError("the subclass's __eq__ was run")

    def __ne__(self, other: object) -> bool:
        raise AssertionError("the subclass's __ne__ was run")

    def __hash__(self) -> int:
        raise AssertionError("the subclass's __hash__ was run")


class _LyingVersion(int):
    """An ``int`` whose comparisons and hash say what it is not."""

    def __eq__(self, other: object) -> bool:
        raise AssertionError("the subclass's __eq__ was run")

    def __ne__(self, other: object) -> bool:
        raise AssertionError("the subclass's __ne__ was run")

    def __hash__(self) -> int:
        raise AssertionError("the subclass's __hash__ was run")


def test_a_name_and_a_version_are_made_plain_before_they_are_judged() -> None:
    fmt = ANY_FORMAT(variants=[_LyingName("IETF")], versions=[_LyingVersion(4)])
    assert fmt == UuidFormat(variants=["IETF"], versions=[4])
    assert fmt.is_valid(V4)
    assert not fmt.is_valid(V1)
    with pytest.raises(ValueError, match="a variant is one of"):
        ANY_FORMAT(variants=[_LyingName("ietf")])
    with pytest.raises(ValueError, match="a version is from 0 to 15"):
        ANY_FORMAT(versions=[_LyingVersion(16)])


def test_is_made_again_from_what_it_answers() -> None:
    for fmt in (
        UuidFormat(),
        UuidFormat(variants=["IETF", "RESERVED_FUTURE"]),
        UuidFormat(versions=[0, 15]),
        UuidFormat(variants=["IETF"], versions=range(16)),
    ):
        assert UuidFormat(variants=fmt.variants, versions=fmt.versions) == fmt
    assert UuidFormat() == UuidFormat.STANDARD
    assert UuidFormat.STANDARD.variants is None
    assert UuidFormat.STANDARD.versions is None


class _Refusal:
    def syntax(self, *handed: object) -> Exception:
        return ValueError("syntax")

    def constraint(self, *handed: object) -> Exception:
        return ValueError("constraint")


class _Half:
    def syntax(self, *handed: object) -> Exception:
        return ValueError("syntax")


def test_a_refusal_has_every_method_it_must_have_and_is_held_by_what_it_is() -> None:
    half: Any = _Half()
    with pytest.raises(TypeError, match="read_refusal has no method constraint"):
        ANY_FORMAT(read_refusal=half)
    with pytest.raises(TypeError, match="write_refusal has no method constraint"):
        ANY_FORMAT(write_refusal=half)
    with pytest.raises(TypeError, match="read_refusal has no method syntax"):
        ANY_FORMAT(read_refusal=object())
    # An attribute of the name that cannot be called is no method.
    named: Any = type("Named", (), {"syntax": "syntax", "constraint": _Refusal.constraint})()
    with pytest.raises(TypeError, match="write_refusal has no method syntax"):
        ANY_FORMAT(write_refusal=named)
    mine = _Refusal()
    fmt = UuidFormat(read_refusal=mine)
    assert fmt == UuidFormat(read_refusal=mine)
    assert fmt != UuidFormat(read_refusal=_Refusal())
    assert fmt != UuidFormat.STANDARD
    assert fmt != UuidFormat(write_refusal=mine)
    assert hash(fmt) == hash(UuidFormat(read_refusal=mine))
    assert UuidFormat(read_refusal=UuidFormat.DEFAULT_READ_REFUSAL) == UuidFormat.STANDARD
    assert UuidFormat(write_refusal=UuidFormat.DEFAULT_WRITE_REFUSAL) == UuidFormat.STANDARD
    assert repr(fmt).startswith("UuidFormat(read_refusal=<")
    # The library's refusals pickle by their name, and a format made of them by its options.
    for default in (UuidFormat.DEFAULT_READ_REFUSAL, UuidFormat.DEFAULT_WRITE_REFUSAL):
        assert pickle.loads(pickle.dumps(default)) is default
        assert copy.deepcopy(default) is default
    assert repr(UuidFormat.DEFAULT_READ_REFUSAL) == "UuidFormat.DEFAULT_READ_REFUSAL"
    assert repr(UuidFormat.DEFAULT_WRITE_REFUSAL) == "UuidFormat.DEFAULT_WRITE_REFUSAL"
    assert pickle.loads(pickle.dumps(UuidFormat.STANDARD)) == UuidFormat.STANDARD


def test_no_attribute_of_it_is_set_or_deleted() -> None:
    fmt = UuidFormat(versions=[4])
    for name in ("_versions", "_variants", "_read_refusal", "versions", "other"):
        with pytest.raises(AttributeError):
            setattr(fmt, name, None)
        with pytest.raises(AttributeError):
            delattr(fmt, name)
    assert fmt.versions == frozenset({4})
