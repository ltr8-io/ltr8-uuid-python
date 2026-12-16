"""The refusals: their types, what they carry, and that none carries the text."""

import copy
import gc
import pickle
import weakref
from collections.abc import Callable
from typing import Any

import pytest

from ltr8.uuid import (
    UuidConstraintError,
    UuidParser,
    UuidParserError,
    UuidSyntaxError,
    is_valid_uuid,
    parse_uuid,
    try_parse_uuid,
)

VALID = "c232ab00-9414-11ec-b3c8-9f6bdeced846"


def _errors() -> list[UuidParserError]:
    errors: list[UuidParserError] = []
    reads: list[Callable[[], object]] = [
        lambda: parse_uuid("1-2"),
        lambda: parse_uuid(VALID[:7]),
        lambda: UuidParser(variants=["RESERVED_FUTURE"]).parse(VALID),
    ]
    for read in reads:
        try:
            read()
        except UuidParserError as error:
            errors.append(error)
    assert [type(error) for error in errors] == [UuidSyntaxError] * 2 + [UuidConstraintError]
    return errors


def test_has_two_types_that_are_each_a_uuid_error_and_a_value_error() -> None:
    syntax, _, constraint = _errors()
    assert type(syntax) is UuidSyntaxError
    assert type(constraint) is UuidConstraintError
    for error in (syntax, constraint):
        assert isinstance(error, UuidParserError)
        assert isinstance(error, ValueError)
    assert not issubclass(UuidSyntaxError, UuidConstraintError)
    assert not issubclass(UuidConstraintError, UuidSyntaxError)
    assert not hasattr(constraint, "index")
    assert not hasattr(syntax, "constraint")
    # It answers for a text that was no UUID to begin with, as for any other.
    assert syntax.__cause__ is None
    assert syntax.__context__ is None


def test_carries_its_reason_and_its_index_or_its_constraint() -> None:
    syntax, short, constraint = _errors()
    assert isinstance(syntax, UuidSyntaxError)
    assert isinstance(short, UuidSyntaxError)
    assert isinstance(constraint, UuidConstraintError)
    assert (syntax.reason, syntax.index) == ("DIGIT", 1)
    assert (short.reason, short.index) == ("LENGTH", 7)
    assert constraint.constraint == "VARIANTS"


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_pickles_and_copies_whole(protocol: int) -> None:
    for error in _errors():
        error.add_note("in the third row")
        marked: Any = error
        marked.row = 3
        for restored in (
            pickle.loads(pickle.dumps(error, protocol)),
            copy.copy(error),
            copy.deepcopy(error),
        ):
            assert type(restored) is type(error)
            assert vars(restored) == vars(error)
            assert str(restored) == str(error)
            assert restored.args == error.args


# A document of characters beyond ASCII round the part that is read, so that a message that quotes
# or counts from the wrong place shows it.
_BEFORE = "\U000000e9\U0001f600 "
_AFTER = "\U0001f600\U000000e9-0"
_START = len(_BEFORE)


def _message(read: Callable[..., object], part: str, *, rest: str = _AFTER) -> tuple[str, str, int]:
    """The error a read of ``part``, in a document that goes on after it, raises."""
    with pytest.raises(UuidParserError) as caught:
        read(_BEFORE + part + rest, _START, _START + len(part))
    error = caught.value
    return type(error).__name__, str(error), getattr(error, "index", -1)


def test_every_message_is_as_stated_over_a_range() -> None:
    parser = UuidParser()
    for read in (parse_uuid, parser.parse):
        assert _message(read, VALID[:12] + "\U0001f600" + VALID[13:]) == (
            "UuidSyntaxError",
            "no hexadecimal digit at index 15",
            _START + 12,
        )
        assert _message(read, VALID[:8] + "\U000000e9" + VALID[9:]) == (
            "UuidSyntaxError",
            "no hyphen at index 11",
            _START + 8,
        )
        assert _message(read, VALID[:30]) == (
            "UuidSyntaxError",
            "the text has 30 characters, and ends at index 33, before the 36 of a UUID",
            _START + 30,
        )
        assert _message(read, VALID[:30] + "\U0001f600") == (
            "UuidSyntaxError",
            "no hexadecimal digit at index 33",
            _START + 30,
        )
        # The part is cut off by ``endpos``, so what follows it is not read: the 37th character.
        with pytest.raises(UuidSyntaxError) as caught:
            read(_BEFORE + VALID + _AFTER, _START, _START + 37)
        assert str(caught.value) == (
            "the text has 37 characters, and goes on past the 36 of a UUID, at index 39"
        )
        assert caught.value.index == _START + 36
        # Every character of the part is looked at before its length, and the index is the first.
        assert _message(read, VALID[:4] + "\U000000e9" + VALID[5:] + "0") == (
            "UuidSyntaxError",
            "no hexadecimal digit at index 7",
            _START + 4,
        )
    # A control character, a lone surrogate and a newline are no more shown than any other.
    for character in ("\x00", "\n", "\ud800", "\U0001f600"):
        assert _message(parse_uuid, character + "SECRETSECRET")[1] == (
            f"no hexadecimal digit at index {_START}"
        )


def test_the_length_is_counted_in_code_points() -> None:
    # A character of 1, 2, 3 and 4 octets of UTF-8 each counts one, and so does a lone surrogate.
    for character in ("0", "\U000000e9", "\U000020ac", "\U0001f600", "\ud800"):
        for count in (35, 37, 100):
            text = VALID[:30] + "0" * (count - 30)
            if character != "0":
                # Past the 36th the characters are not judged, so any of them is counted.
                text = VALID + character * (count - 36) if count > 36 else VALID[:count]
            with pytest.raises(UuidSyntaxError) as caught:
                parse_uuid(text)
            assert caught.value.reason == "LENGTH"
            assert f"the text has {count} characters," in str(caught.value)
    # Two surrogates are two code points, as Python reads them.
    with pytest.raises(UuidSyntaxError) as caught:
        parse_uuid(VALID + "\ud83d\ude00")
    assert "the text has 38 characters," in str(caught.value)


def test_a_message_of_a_constraint_is_as_stated_and_holds_nothing_of_the_uuid() -> None:
    for options, text, message, constraint in (
        (
            {"variants": ["IETF"]},
            "00000000-0000-0000-0000-000000000000",
            "the variant is not one the parser admits",
            "VARIANTS",
        ),
        (
            {"variants": ["IETF"]},
            "00000000-0000-0000-e000-000000000000",
            "the variant is not one the parser admits",
            "VARIANTS",
        ),
        ({"versions": [4]}, VALID, "the version is not one the parser admits", "VERSIONS"),
        (
            {"versions": [4]},
            "00000000-0000-0000-0000-000000000000",
            "the version is not one the parser admits",
            "VERSIONS",
        ),
    ):
        parser = UuidParser(**options)
        with pytest.raises(UuidConstraintError) as caught:
            parser.parse(_BEFORE + text + _AFTER, _START, _START + 36)
        assert str(caught.value) == message
        assert caught.value.constraint == constraint
        # The error is its message and its constraint, and no more: not the UUID, in ``args``, in
        # its ``repr`` or in its attributes, and no cause.
        assert caught.value.args == (message, constraint)
        assert vars(caught.value) == {"constraint": constraint}
        assert text.replace("-", "") not in repr(caught.value).replace("-", "")
        assert caught.value.__cause__ is None
        assert caught.value.__context__ is None


def test_no_message_quotes_a_run_of_the_text() -> None:
    secret = "SECRETSECRETSECRET"
    for text in (
        VALID[:8] + "x" + secret,
        secret,
        VALID[:12] + "\U0001f600" + secret,
        VALID + secret,
        VALID[:30] + secret[:3],
        VALID[:20],
        VALID[:35],
        VALID + "0",
    ):
        with pytest.raises(UuidSyntaxError) as caught:
            parse_uuid(text)
        message = str(caught.value)
        assert "SECRET" not in message
        assert message.isascii()
        assert not any(text[place : place + 6] in message for place in range(len(text) - 5))


def test_keeps_nothing_of_the_text() -> None:
    document = "[" * 100_000
    with pytest.raises(UuidSyntaxError) as caught:
        parse_uuid(document, 10, 20)
    assert len(pickle.dumps(caught.value)) < 300
    assert vars(caught.value) == {"reason": "DIGIT", "index": 10}
    with pytest.raises(UuidConstraintError) as refused:
        UuidParser(versions=[4]).parse(VALID)
    assert vars(refused.value) == {"constraint": "VERSIONS"}


class _Document(str):
    """A ``str`` that can be watched for when nothing holds it."""

    __slots__ = ("__weakref__",)


def test_holds_the_text_by_its_traceback_alone() -> None:
    def refusal() -> tuple[UuidParserError, weakref.ref[_Document]]:
        document = _Document("[" + VALID[:5] + "]")
        try:
            parse_uuid(document, 1, 6)
        except UuidParserError as error:
            return error, weakref.ref(document)
        raise AssertionError("the text was not refused")

    error, document = refusal()
    gc.collect()
    assert document() is not None
    error.with_traceback(None)
    gc.collect()
    assert document() is None


def _overridden() -> type[str]:
    """
    A ``str`` subclass that overrides every method of ``str`` that it can. Each says what is not so
    or raises, so that a library that runs one of them is seen: ``Markup`` overrides several.
    """

    def raises(name: str) -> Any:
        def method(self: str, *given: Any, **keywords: Any) -> Any:
            raise AssertionError(f"the subclass's {name} was run")

        return method

    kept = {
        "__new__", "__init__", "__class__", "__getattribute__", "__init_subclass__",
        "__subclasshook__", "__dir__", "__sizeof__", "__reduce__", "__reduce_ex__",
        "__getnewargs__", "__setattr__", "__delattr__", "__doc__", "__str__", "__eq__",
        "__ne__", "__hash__", "__repr__", "__len__", "__getitem__", "__format__",
    }  # fmt: skip
    members = {
        name: raises(name) for name in dir(str) if name not in kept and callable(getattr(str, name))
    }
    members["__len__"] = lambda self: 0
    members["__getitem__"] = lambda self, key: (
        "X" if isinstance(key, int) else "X" * len(range(*key.indices(10)))
    )
    members["__repr__"] = lambda self: "<Odd>"
    members["__str__"] = lambda self: "<Odd>"
    members["__format__"] = lambda self, spec: "<Odd>"
    members["__eq__"] = lambda self, other: True
    members["__hash__"] = lambda self: 0
    return type("Odd", (str,), members)


_Odd = _overridden()


@pytest.mark.parametrize(
    ("text", "kind", "place"),
    [
        (VALID[:8] + "$" + VALID[9:], "no hyphen", 8),
        (VALID[:3] + "$" + VALID[4:], "no hexadecimal digit", 3),
        ("$" + VALID[1:], "no hexadecimal digit", 0),
    ],
)
def test_a_str_subclass_is_judged_by_the_characters_it_is_and_not_its_own(
    text: str, kind: str, place: int
) -> None:
    with pytest.raises(UuidSyntaxError) as caught:
        parse_uuid(_Odd(text))
    assert str(caught.value) == f"{kind} at index {place}"
    # In a part of a larger text, whose index counts from the start of the text.
    with pytest.raises(UuidSyntaxError) as ranged:
        parse_uuid(_Odd("[" + text + "]"), 1, 37)
    assert str(ranged.value) == f"{kind} at index {place + 1}"


@pytest.mark.parametrize("text", [VALID, VALID[:30], VALID + "0", VALID[:8] + "$" + VALID[9:], ""])
def test_a_str_subclass_is_read_as_the_str_it_is_by_every_read(text: str) -> None:
    odd = _Odd(text)
    parser = UuidParser()
    try:
        expected: object = parse_uuid(text)
    except UuidSyntaxError as error:
        expected = (error.reason, error.index)
    valid = expected == parse_uuid(VALID) if not isinstance(expected, tuple) else False
    for read in (parse_uuid, parser.parse):
        try:
            answer: object = read(odd)
        except UuidSyntaxError as error:
            answer = (error.reason, error.index)
        assert answer == expected
    assert is_valid_uuid(odd) is valid
    assert parser.is_valid(odd) is valid
    assert (try_parse_uuid(odd) is not None) is valid
    assert (parser.try_parse(odd) is not None) is valid
    assert is_valid_uuid(_Odd("[" + text + "]"), 1, 1 + len(text)) is valid
