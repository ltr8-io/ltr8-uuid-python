"""
A type is told by the object's own type, and never by what its ``__class__`` claims; octets of a
subclass are read through the buffer of the built-in type; a released view is the host's error.
"""

import sys
from typing import Any
from uuid import UUID, SafeUUID

import pytest

from ltr8.uuid import UuidFormat, UuidSyntaxError, uuid_unix_millis, uuid_variant
from tests import STANDARD

V7 = "017f22e2-79b0-7cc3-98c4-dc0c0c07398f"
MAX = "ffffffff-ffff-ffff-ffff-ffffffffffff"


def _posing(base: type, claimed: type, *given: object) -> Any:
    """An instance of ``base`` whose ``__class__`` claims ``claimed``, as ``isinstance`` would
    believe."""
    kind = type(
        f"Posing{base.__name__.title()}", (base,), {"__class__": property(lambda _: claimed)}
    )
    made = kind(*given)
    assert isinstance(made, claimed)
    assert not issubclass(type(made), claimed)
    return made


class _Nothing:
    """An object that is nothing but what its ``__class__`` claims."""

    def __init__(self, claimed: type) -> None:
        self._claimed = claimed

    @property  # type: ignore[misc]
    def __class__(self) -> type:
        claimed: type = object.__getattribute__(self, "_claimed")
        return claimed

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"the pretender's {name} was asked")


def _pretender(claimed: type) -> Any:
    made = _Nothing(claimed)
    assert isinstance(made, claimed)
    return made


def test_a_list_that_poses_as_a_str_is_a_list_of_options() -> None:
    variants = _posing(list, str, ["IETF"])
    versions = _posing(list, bytes, [4, 7])
    fmt = UuidFormat(variants=variants, versions=versions)
    assert fmt == UuidFormat(variants=["IETF"], versions=[4, 7])


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"variants": [_pretender(str)]}, "a variant must be a str, not _Nothing"),
        ({"versions": [_pretender(int)]}, "a version must be an int, not _Nothing"),
        ({"variants": _pretender(list)}, "variants must be a list of values, not _Nothing"),
    ],
)
def test_an_option_that_poses_as_its_type_is_refused_for_its_type(
    options: dict[str, Any], message: str
) -> None:
    with pytest.raises(TypeError, match=f"^{message}$"):
        UuidFormat(**options)


def test_a_half_that_poses_as_an_int_is_refused_for_its_type() -> None:
    for most, least in ((_pretender(int), 0), (0, _pretender(int))):
        for call in (STANDARD.write_value, STANDARD.is_writable_value):
            with pytest.raises(TypeError, match=r"^(most|least) must be an int, not _Nothing$"):
                call(most, least)


def test_a_value_that_poses_as_a_uuid_is_refused_for_its_type() -> None:
    pretender = _pretender(UUID)
    for call in (STANDARD.write, STANDARD.is_writable, uuid_variant, uuid_unix_millis):
        with pytest.raises(TypeError, match=r"^the value must be a uuid\.UUID, not _Nothing$"):
            call(pretender)
    # And the bits a UUID holds, where they pose as an int.
    value = object.__new__(UUID)
    object.__setattr__(value, "int", _pretender(int))
    object.__setattr__(value, "is_safe", SafeUUID.unknown)
    with pytest.raises(TypeError, match=r"^the bits of a UUID must be an int, not _Nothing$"):
        STANDARD.write(value)


def test_a_text_to_write_that_poses_as_a_str_is_refused_for_its_type() -> None:
    for given in (_pretender(str), _posing(bytes, str, V7.encode())):
        for call in (STANDARD.write_str, STANDARD.is_writable_str):
            with pytest.raises(TypeError, match=r"^the text must be a str, not Posing|_Nothing"):
                call(given)


def test_octets_that_pose_as_a_str_are_read_as_the_octets_they_are() -> None:
    for kind in (bytes, bytearray):
        octets = _posing(kind, str, V7.encode())
        assert STANDARD.read(octets) == UUID(V7)
        assert STANDARD.read_str(octets) == V7
        assert STANDARD.is_valid(octets)
        short = _posing(kind, str, V7.encode()[:20])
        with pytest.raises(UuidSyntaxError) as caught:
            STANDARD.read(short)
        # The message counts octets, as of octets.
        assert str(caught.value) == (
            "the text has 20 octets, and ends at index 20, before the 36 of a UUID"
        )


def test_a_text_that_poses_as_octets_is_refused_for_its_type() -> None:
    for claimed in (bytes, bytearray, memoryview):
        for call in (STANDARD.read, STANDARD.try_read, STANDARD.is_valid):
            with pytest.raises(
                TypeError,
                match=r"^the text must be a str, bytes, a bytearray or a memoryview, not _Nothing$",
            ):
                call(_pretender(claimed))


def test_a_format_is_equal_to_no_object_that_poses_as_one() -> None:
    pretender = _pretender(UuidFormat)
    assert UuidFormat.STANDARD.__eq__(pretender) is NotImplemented
    assert (UuidFormat.STANDARD == pretender) is False  # noqa: SIM300 -- the format's own __eq__
    assert (UuidFormat.STANDARD != pretender) is True  # noqa: SIM300


class _OwnBuffer(bytes):
    """Octets that give ``memoryview`` other octets of their own, from Python 3.12."""

    def __buffer__(self, flags: int, /) -> memoryview:
        raise AssertionError("the subclass's __buffer__ was called")


class _OwnBufferArray(bytearray):
    def __buffer__(self, flags: int, /) -> memoryview:
        raise AssertionError("the subclass's __buffer__ was called")


class _Other(bytes):
    def __buffer__(self, flags: int, /) -> memoryview:
        return memoryview(MAX.encode())


def test_octets_of_a_subclass_are_read_through_the_buffer_of_the_built_in() -> None:
    for kind in (_OwnBuffer, _OwnBufferArray):
        for whole in (V7.encode(), b"[" + V7.encode() + b"]"):
            octets = kind(whole)
            start = whole.index(b"0")
            assert STANDARD.read(octets, start, start + 36) == UUID(V7)
            assert STANDARD.read_str(octets, start, start + 36) == V7
            assert STANDARD.is_valid(octets, start, start + 36)
            with pytest.raises(UuidSyntaxError):
                STANDARD.read(octets, start, start + 35)
            assert STANDARD.try_read(octets) == (None if start else UUID(V7))


def test_a_subclass_own_buffer_would_read_other_octets() -> None:
    # The subclass is a fair test: from Python 3.12 a read through its own buffer, as
    # ``memoryview`` takes one, would read the Max UUID. Before it no class of Python's gives one.
    seen = bytes(memoryview(_Other(V7.encode())))
    assert seen == (MAX.encode() if sys.version_info >= (3, 12) else V7.encode())
    assert STANDARD.read(_Other(V7.encode())) == UUID(V7)


def test_a_subclass_release_of_its_buffer_is_the_one_method_the_host_calls() -> None:
    # A view taken through ``bytes.__buffer__`` is released through the type of the object it
    # views, so from Python 3.12 a subclass's ``__release_buffer__`` is called when a read lets its
    # octets go. It cannot change the octets read, and what it raises the host reports as
    # unraisable, and the read answers.
    released: list[str] = []

    class Releasing(bytes):
        def __release_buffer__(self, view: memoryview, /) -> None:
            released.append("__release_buffer__")
            raise RuntimeError("released")

    unraisable: list[type[BaseException] | None] = []
    before = sys.unraisablehook
    sys.unraisablehook = lambda raised: unraisable.append(raised.exc_type)
    try:
        assert STANDARD.read(Releasing(V7.encode())) == UUID(V7)
        assert STANDARD.try_read(Releasing(V7.encode()[:3])) is None
    finally:
        sys.unraisablehook = before
    if sys.version_info >= (3, 12):
        assert released == ["__release_buffer__"] * 2
        assert unraisable == [RuntimeError] * 2
    else:
        assert released == []
        assert unraisable == []


def test_a_released_view_is_the_hosts_value_error_and_no_refusal() -> None:
    view = memoryview(V7.encode())
    view.release()
    for call in (STANDARD.read, STANDARD.try_read, STANDARD.is_valid, STANDARD.read_str):
        with pytest.raises(ValueError, match="released memoryview") as caught:
            call(view)
        assert type(caught.value) is ValueError
