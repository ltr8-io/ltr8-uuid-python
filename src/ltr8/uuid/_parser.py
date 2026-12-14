"""A parser of the UUIDs of some variants and versions, and the reads of any."""

import sys
from collections.abc import Callable, Iterable
from functools import partial
from typing import Any, final, get_args
from uuid import UUID

from ._errors import UuidConstraintError, UuidError, Variant
from ._inspect import uuid_variant
from ._read import read

_VARIANTS: tuple[Variant, ...] = get_args(Variant)
# Each name by its own string, so that what a parser holds is the library's and not the caller's.
_OWN: dict[str, Variant] = {name: name for name in _VARIANTS}
_VERSIONS = range(16)


def parse_uuid(text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> UUID:
    """
    Reads the 36 characters of RFC 9562 section 4: groups of 8, 4, 4, 4 and 12 hexadecimal digits,
    in either case, separated by single hyphens. Nothing else is read: no braces, no ``urn:uuid:``,
    no 32 digits without hyphens, no space around it, and no digit of another script.

    ``pos`` and ``endpos`` read a part of a larger text with no copy of the rest, as
    ``re.Pattern.match`` takes them: a negative one is 0, and one past the text is its end. Where
    ``re`` raises an ``OverflowError`` for an index too large to hold, this holds it to the text.
    The whole part has to be a UUID, and an index counts from the start of the text.

    Raises:
        UuidSyntaxError: if the text is no UUID.
        TypeError: if the text is not a ``str``, which bytes are not, or an index is no ``int``.
    """
    return read(text, pos, endpos)


def try_parse_uuid(text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> UUID | None:
    """As ``parse_uuid``, with None in place of its refusal. A wrong type still raises."""
    try:
        return read(text, pos, endpos)
    except UuidError:
        return None


def is_valid_uuid(text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
    """Whether the text, or the part of it, is a UUID. A wrong type still raises."""
    return try_parse_uuid(text, pos, endpos) is not None


def _names(name: str, given: Iterable[Any]) -> list[Any]:
    if isinstance(given, str | bytes) or not isinstance(given, Iterable):
        raise TypeError(f"{name} must be a list of values, not {type(given).__name__}")
    listed = list(given)
    if not listed:
        raise ValueError(f"{name} is empty, and would admit no UUID")
    return listed


def _variants(given: Iterable[str] | None) -> frozenset[Variant] | None:
    if given is None:
        return None
    listed = _names("variants", given)
    for name in listed:
        if not isinstance(name, str):
            raise TypeError(f"a variant must be a str, not {type(name).__name__}")
        if name not in _VARIANTS:
            # What is wrong is not quoted, since it may be of any length.
            raise ValueError(f"a variant is one of {', '.join(_VARIANTS)}")
    return frozenset(_OWN[name] for name in listed)


def _versions(given: Iterable[int] | None) -> frozenset[int] | None:
    if given is None:
        return None
    listed = _names("versions", given)
    for number in listed:
        # A bool is an int in Python, and no version.
        if not isinstance(number, int) or isinstance(number, bool):
            raise TypeError(f"a version must be an int, not {type(number).__name__}")
        if number not in _VERSIONS:
            raise ValueError("a version is from 0 to 15")
    # Plain ints: an IntEnum given would otherwise be shown and pickled as itself.
    return frozenset(int.__index__(number) for number in listed)


@final
class UuidParser:
    """
    Reads a UUID as ``parse_uuid`` does, and admits only those of some variants or versions. With no
    option it admits every UUID. It is immutable, so it may be shared between threads, and two of
    the same options are equal.

    A list admits what it holds. The variants are those that ``uuid_variant`` answers, and a
    version is the one that ``uuid.UUID.version`` answers, which only the IETF variant has.
    Naming a thing twice admits what naming it once does. A list that is empty admits nothing, and
    so does ``versions`` beside ``variants`` that lack ``'IETF'``: neither makes a parser.

    Every read takes ``pos`` and ``endpos``, as ``parse_uuid`` does.

    Args:
        variants: The variants admitted, of ``'NCS_COMPATIBLE'``, ``'IETF'``,
            ``'MICROSOFT_COMPATIBLE'`` and ``'RESERVED_FUTURE'``, or None for any.
        versions: The versions admitted, each from 0 to 15, of the IETF variant, or None for any.

    Raises:
        TypeError: if a list is not a list, or one of its values is not a ``str`` or an ``int``.
        ValueError: if a list is empty, names a variant that there is none of or a version that is
            not from 0 to 15, or if ``versions`` is set where ``variants`` has no ``'IETF'``.
    """

    __slots__ = ("_variants", "_versions")

    _variants: frozenset[Variant] | None
    _versions: frozenset[int] | None

    def __init__(
        self, *, variants: Iterable[Variant] | None = None, versions: Iterable[int] | None = None
    ) -> None:
        chosen_variants = _variants(variants)
        chosen_versions = _versions(versions)
        if (
            chosen_variants is not None
            and chosen_versions is not None
            and "IETF" not in chosen_variants
        ):
            raise ValueError("versions are of the IETF variant, which variants does not admit")
        self._variants = chosen_variants
        self._versions = chosen_versions

    @property
    def variants(self) -> frozenset[Variant] | None:
        """The variants admitted, or None where any is."""
        return self._variants

    @property
    def versions(self) -> frozenset[int] | None:
        """The versions admitted, or None where any is."""
        return self._versions

    def parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> UUID:
        """
        As ``parse_uuid``, and refuses a UUID that the options do not admit.

        Raises:
            UuidSyntaxError: if the text is no UUID.
            UuidConstraintError: if it is one, and of a variant or a version not admitted.
        """
        value = read(text, pos, endpos)
        variant = uuid_variant(value)
        if self._variants is not None and variant not in self._variants:
            raise UuidConstraintError(
                f"the variant is {variant}, which the parser does not admit",
                "VARIANTS",
                value,
            )
        if self._versions is not None and value.version not in self._versions:
            raise UuidConstraintError(
                f"the version is {_say(value.version)}, which the parser does not admit",
                "VERSIONS",
                value,
            )
        return value

    def try_parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> UUID | None:
        """As ``parse``, with None in place of either refusal. A wrong type still raises."""
        try:
            return self.parse(text, pos, endpos)
        except UuidError:
            return None

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return self.try_parse(text, pos, endpos) is not None

    def _options(self) -> dict[str, list[Any]]:
        options: dict[str, list[Any]] = {}
        if self._variants is not None:
            options["variants"] = sorted(self._variants)
        if self._versions is not None:
            options["versions"] = sorted(self._versions)
        return options

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, UuidParser):
            return NotImplemented
        return (self._variants, self._versions) == (other._variants, other._versions)

    def __hash__(self) -> int:
        return hash((self._variants, self._versions))

    def __repr__(self) -> str:
        return f"UuidParser({', '.join(f'{k}={v}' for k, v in self._options().items())})"

    def __reduce__(self) -> tuple[Callable[[], "UuidParser"], tuple[()]]:
        return partial(UuidParser, **self._options()), ()


def _say(version: int | None) -> str:
    return "none, as the variant has no version" if version is None else str(version)
