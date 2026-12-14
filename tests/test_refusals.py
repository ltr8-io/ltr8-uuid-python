"""The refusals: their types, what they carry, and that none carries the text."""

import copy
import gc
import pickle
import weakref
from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest

from ltr8.uuid import (
    UuidConstraintError,
    UuidError,
    UuidParser,
    UuidSyntaxError,
    parse_uuid,
)

VALID = "c232ab00-9414-11ec-b3c8-9f6bdeced846"


def _errors() -> list[UuidError]:
    errors: list[UuidError] = []
    reads: list[Callable[[], object]] = [
        lambda: parse_uuid("1-2"),
        lambda: parse_uuid(VALID[:7]),
        lambda: UuidParser(variants=["RESERVED_FUTURE"]).parse(VALID),
    ]
    for read in reads:
        try:
            read()
        except UuidError as error:
            errors.append(error)
    assert [type(error) for error in errors] == [UuidSyntaxError] * 2 + [UuidConstraintError]
    return errors


def test_has_two_types_that_are_each_a_uuid_error_and_a_value_error() -> None:
    syntax, _, constraint = _errors()
    assert type(syntax) is UuidSyntaxError
    assert type(constraint) is UuidConstraintError
    for error in (syntax, constraint):
        assert isinstance(error, UuidError)
        assert isinstance(error, ValueError)
    assert not issubclass(UuidSyntaxError, UuidConstraintError)
    assert not issubclass(UuidConstraintError, UuidSyntaxError)
    assert not hasattr(constraint, "index")
    assert not hasattr(syntax, "constraint")
    # It answers for a text that was no UUID to begin with, as for any other.
    assert syntax.__cause__ is None
    assert syntax.__context__ is None


def test_carries_its_reason_and_its_index_or_its_constraint_and_the_uuid() -> None:
    syntax, short, constraint = _errors()
    assert isinstance(syntax, UuidSyntaxError)
    assert isinstance(short, UuidSyntaxError)
    assert isinstance(constraint, UuidConstraintError)
    assert (syntax.reason, syntax.index) == ("DIGIT", 1)
    assert (short.reason, short.index) == ("LENGTH", 7)
    assert constraint.constraint == "VARIANTS"
    assert constraint.uuid == UUID(VALID)
    assert type(constraint.uuid) is UUID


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


def test_a_message_shows_at_most_one_character_of_the_text_and_is_ascii() -> None:
    secret = "SECRETSECRETSECRET"
    for text in (
        VALID[:8] + "x" + secret,
        secret,
        VALID[:12] + "\U0001f600" + secret,
        VALID[:12] + chr(0xE9) + secret,
        VALID[:12] + "\ud800" + secret,
        VALID[:12] + "\x00" + secret,
        VALID[:8] + "\n" + secret,
        VALID + secret,
        VALID[:30] + secret[:3],
    ):
        with pytest.raises(UuidSyntaxError) as caught:
            parse_uuid(text)
        message = str(caught.value)
        assert "SECRET" not in message
        assert message.isascii()
        # No run of the text that it was read from, whole or in part, is quoted.
        assert not any(text[place : place + 6] in message for place in range(len(text) - 5))
    for text in (VALID[:20], VALID[:35], VALID + "0", VALID[:12]):
        with pytest.raises(UuidSyntaxError) as caught:
            parse_uuid(text)
        message = str(caught.value)
        assert not any(text[place : place + 6] in message for place in range(len(text) - 5))
    with pytest.raises(UuidSyntaxError) as caught:
        parse_uuid(VALID[:12] + "\U0001f600")
    assert str(caught.value) == r"no hexadecimal digit at index 12, found '\U0001f600'"
    with pytest.raises(UuidConstraintError) as other:
        UuidParser(versions=[4]).parse(VALID)
    assert VALID not in str(other.value)
    assert VALID.replace("-", "") not in str(other.value)


def test_keeps_nothing_of_the_text() -> None:
    document = "[" * 100_000
    with pytest.raises(UuidSyntaxError) as caught:
        parse_uuid(document, 10, 20)
    assert len(pickle.dumps(caught.value)) < 300
    assert vars(caught.value) == {"reason": "DIGIT", "index": 10}
    with pytest.raises(UuidConstraintError) as refused:
        UuidParser(versions=[4]).parse(VALID)
    assert vars(refused.value) == {"constraint": "VERSIONS", "uuid": UUID(VALID)}


class _Document(str):
    """A ``str`` that can be watched for when nothing holds it."""

    __slots__ = ("__weakref__",)


def test_holds_the_text_by_its_traceback_alone() -> None:
    def refusal() -> tuple[UuidError, weakref.ref[_Document]]:
        document = _Document("[" + VALID[:5] + "]")
        try:
            parse_uuid(document, 1, 6)
        except UuidError as error:
            return error, weakref.ref(document)
        raise AssertionError("the text was not refused")

    error, document = refusal()
    gc.collect()
    assert document() is not None
    error.with_traceback(None)
    gc.collect()
    assert document() is None
