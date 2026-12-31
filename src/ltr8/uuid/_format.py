"""The format: the reads and the writes of a UUID's text, under one set of options."""

import sys
from collections.abc import Callable, Iterable
from functools import partial
from typing import Any, ClassVar, Literal, Protocol, TypeAlias, TypeVar, cast, final, get_args
from uuid import UUID

from ._errors import Constraint, Reason, UuidConstraintError, UuidSyntaxError, Variant
from ._inspect import OUT_OF_RANGE, value_bits, variant_of
from ._read import (
    HYPHENATED,
    SHAPES,
    Octets,
    Shape,
    SyntaxFault,
    byte_view,
    clamp,
    fault,
    is_str,
    octet_fault,
    octets_of,
)

T = TypeVar("T")

# A minor version may add a form; a caller that matches every form keeps a default arm.
Form: TypeAlias = Literal["hyphenated", "compact", "braced"]

_END = sys.maxsize
_VARIANTS: tuple[Variant, ...] = get_args(Variant)
# Each name by its own string, so that what a format holds is the library's and not the caller's.
_OWN: dict[str, Variant] = {name: name for name in _VARIANTS}
_VERSIONS = range(16)
_FORMS: tuple[Form, ...] = get_args(Form)
# Each form by its own string, as each variant is.
_OWN_FORMS: dict[str, Form] = {name: name for name in _FORMS}
_HALF = 1 << 64


def _listed(name: str, given: object) -> list[object]:
    if issubclass(type(given), str | bytes) or not issubclass(type(given), Iterable):
        raise TypeError(f"{name} must be a list of values, not {type(given).__name__}")
    listed = list(cast(Iterable[object], given))
    if not listed:
        raise ValueError(f"{name} is empty, and would admit no UUID")
    return listed


def _variants(given: object) -> frozenset[Variant] | None:
    if given is None:
        return None
    held = set()
    for name in _listed("variants", given):
        if not issubclass(type(name), str):
            raise TypeError(f"a variant must be a str, not {type(name).__name__}")
        # A plain ``str``, made before it is compared: a subclass's ``__eq__`` and ``__hash__`` are
        # its own, and are never called.
        plain = str.__str__(cast(str, name))
        if plain not in _OWN:
            # What is wrong is not quoted, since it may be of any length.
            raise ValueError(f"a variant is one of {', '.join(_VARIANTS)}")
        held.add(_OWN[plain])
    return frozenset(held)


def _versions(given: object) -> frozenset[int] | None:
    if given is None:
        return None
    held = set()
    for number in _listed("versions", given):
        # A bool is an int in Python, and no version.
        if not issubclass(type(number), int) or issubclass(type(number), bool):
            raise TypeError(f"a version must be an int, not {type(number).__name__}")
        # A plain ``int``, made before it is compared, as a variant is made a plain ``str``.
        plain = int.__index__(cast(int, number))
        if plain not in _VERSIONS:
            raise ValueError("a version is from 0 to 15")
        held.add(plain)
    return frozenset(held)


def _refusal(name: str, given: object, methods: tuple[str, ...]) -> None:
    for method in methods:
        if not callable(getattr(given, method, None)):
            raise TypeError(f"{name} has no method {method}, which a refusal answers")


def _half(name: str, given: object) -> int | None:
    """A half as a plain ``int``, or None where it is outside 0 to 2**64 - 1."""
    if not issubclass(type(given), int) or issubclass(type(given), bool):
        raise TypeError(f"{name} must be an int, not {type(given).__name__}")
    plain = int.__index__(cast(int, given))
    return plain if 0 <= plain < _HALF else None


def _halves(most: object, least: object) -> int | None:
    """The 128 bits of two halves, or None where either is outside its range."""
    high, low = _half("most", most), _half("least", least)
    return None if high is None or low is None else (high << 64) | low


def _form(given: object) -> Form:
    if not is_str(given):
        raise TypeError(f"form must be a str, not {type(given).__name__}")
    # A plain ``str``, made before it is judged: by ``str``'s own equality and hash, so that no
    # ``__eq__`` or ``__hash__`` of a subclass is called.
    named = str.__str__(given)
    if named not in _OWN_FORMS:
        # What is wrong is not quoted, since it may be of any length.
        raise ValueError(f"form is one of {', '.join(_FORMS)}")
    return _OWN_FORMS[named]


def _version_bits(number: int) -> int:
    """The four version bits, as written: the first digit of the third group."""
    return (number >> 76) & 0xF


def _part(text: str, start: int, end: int) -> str:
    """The range as a plain ``str``: the text itself where it is one and is all of it."""
    if start == 0 and end == str.__len__(text) and type(text) is str:
        return text
    return str.__getitem__(text, slice(start, end))


@final
class UuidFormat:
    """
    Reads a UUID from its text and writes it back, in one form and under one set of options. It is
    immutable, holds nothing of a read, and may be shared between threads as freely as the refusals
    it is made with; the library's may.

    The form is one of three texts of the one value, each of one length:

    ================ ====== ==========================================
    Form             Length Example
    ================ ====== ==========================================
    ``'hyphenated'`` 36     ``f81d4fae-7dec-11d0-a765-00a0c91e6bf6``
    ``'compact'``    32     ``f81d4fae7dec11d0a76500a0c91e6bf6``
    ``'braced'``     38     ``{f81d4fae-7dec-11d0-a765-00a0c91e6bf6}``
    ================ ====== ==========================================

    ``'hyphenated'``, the default, is RFC 9562's text: groups of 8, 4, 4, 4 and 12 hexadecimal
    digits, separated by single hyphens. ``'compact'`` is its 32 digits with no hyphen, and
    ``'braced'`` its 36 characters inside ``{`` and ``}``. A format reads its own form alone and
    writes its own form alone. A digit is read in either case. Nothing else is read: no text of
    another form, no ``urn:uuid:``, no space around it, and no digit of another script. Each
    character is judged from the first, before the length, and a refusal names the first out of
    place, or the length where every character up to the form's last is in place. Then the UUID is
    judged by the options: ``variants`` first, then ``versions``.

    A read takes a ``str``, or octets (``bytes``, ``bytearray``, ``memoryview``) of the text's
    ASCII, and ``pos`` and ``endpos``, as ``re.Pattern.match`` takes them, to read a part of a
    larger one: below 0 is 0, past the end is the end, and an index too large for ``re`` is held to
    the text too. The whole part has to be a UUID. An index counts code points of a ``str`` and
    octets of octets, from the start of what was given, and every character before it is ASCII. An
    octet beyond ASCII is never a digit, a hyphen nor a brace. A refused read raises what the
    format's ``read_refusal`` answers. A read whose name begins ``try_`` answers None in place of
    refusing, and ``is_valid`` a ``bool``; neither calls a refusal or makes an exception.

    A write answers the format's form in lower case, the one spelling under every option, which a
    read of this format reads back to an equal UUID. It refuses a UUID the options refuse, for the
    constraint its read would give, and raises what the format's ``write_refusal`` answers. Every
    128 bits have a text in every form, so no UUID is refused for want of one. ``write_str``
    answers a text as it is given, where ``read_str`` reads it, and the two go both ways. The value
    is the same under every form, and its own ``str`` is the host's hyphenated text whatever the
    format.

    A list of options admits what it holds, and is held as a ``frozenset``. A variant is one of
    those ``uuid_variant`` answers, and a version is the one that ``uuid.UUID.version`` answers,
    which only the IETF variant has. Naming a thing twice admits what naming it once does. A list
    that is empty admits nothing, and so does ``versions`` beside ``variants`` that lack
    ``'IETF'``: neither makes a format.

    Args:
        form: ``'hyphenated'``, ``'compact'`` or ``'braced'``: ``'hyphenated'`` where it is not
            given.
        variants: The variants admitted, of ``'NCS_COMPATIBLE'``, ``'IETF'``,
            ``'MICROSOFT_COMPATIBLE'`` and ``'RESERVED_FUTURE'``, or None for any.
        versions: The versions admitted, each from 0 to 15, of the IETF variant, or None for any.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: if the form is not a ``str``, a list is not a list, one of its values is not a
            ``str`` or an ``int``, a ``bool`` among them, or a refusal lacks a method it must have.
        ValueError: if the form is none of the three, a list is empty, names a variant that there
            is none of or a version that is not from 0 to 15, or if ``versions`` is set where
            ``variants`` has no ``'IETF'``.
    """

    class ReadRefusal(Protocol):
        """
        What a read of a ``UuidFormat`` raises in place of a UUID for a text it refuses: each
        method answers the exception, and the format raises it. It is called only where a read
        refuses, never by a quiet read or ``is_valid``, and by position. Each method is handed the
        very object the read was given, the same reference, a ``str`` or the caller's octets, and
        the range read, then the format that refused, whose options it may read back, then why.
        Nothing handed is to be kept past the call.
        """

        def syntax(  # noqa: PLR0913, PLR0917 -- what was read, the format, and why
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "UuidFormat",
            reason: Reason,
            index: int,
            /,
        ) -> Exception:
            """The exception for a range that is no UUID's form: the reason and its index into
            ``text``, not into the range."""
            ...

        def constraint(  # noqa: PLR0913, PLR0917 -- what was read, the format, and why
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "UuidFormat",
            constraint: Constraint,
            variant: Variant,
            version: int,
            /,
        ) -> Exception:
            """The exception for a range in the form whose UUID breaks ``constraint``, the first
            option it breaks, ``'VARIANTS'`` judged first. ``variant`` is the UUID's, as
            ``uuid_variant`` answers it, and ``version`` its four version bits as written, 0 to
            15, the first digit of the third group, at ``pos + 14`` of the hyphenated form,
            ``pos + 12`` of the compact and ``pos + 15`` of the braced, handed whatever the
            variant: they are a version only where ``variant`` is ``'IETF'``."""
            ...

    class WriteRefusal(Protocol):
        """
        What a write of a ``UuidFormat`` raises in place of a text it refuses: each method answers
        the exception, and the format raises it, called by position and only where a write
        refuses, never by a check. Each is handed a text, then the format that refused, whose form
        it may read back, then why: of ``write_str`` the caller's own ``str``, and of a UUID or its
        halves the text the write would have answered, the format's form in lower case, made only
        for the refusal. Nothing handed is to be kept past the call.
        """

        def syntax(self, text: str, fmt: "UuidFormat", reason: Reason, index: int, /) -> Exception:
            """The exception for a text given to ``write_str`` that the format's read refuses for
            its form, at an index into ``text``. Only ``write_str`` reaches it: the text of a UUID
            the format writes is always of its form."""
            ...

        def constraint(
            self,
            text: str,
            fmt: "UuidFormat",
            constraint: Constraint,
            variant: Variant,
            version: int,
            /,
        ) -> Exception:
            """The exception for a UUID the options refuse, given as a text, a ``uuid.UUID`` or
            its halves, which breaks ``constraint``, the first option it breaks. ``variant`` and
            ``version`` are handed as a read's refusal is handed them, of the first digits of the
            fourth and the third group of ``text``."""
            ...

    STANDARD: ClassVar["UuidFormat"]
    """The format of no option: the hyphenated form, every UUID, and the library's refusals."""
    COMPACT: ClassVar["UuidFormat"]
    """The compact form, and no other option."""
    BRACED: ClassVar["UuidFormat"]
    """The braced form, and no other option."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read: a ``UuidSyntaxError`` or a ``UuidConstraintError``, holding
    nothing of the text, the UUID, its variant or its version."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write: a ``UuidSyntaxError`` or a ``UuidConstraintError``,
    holding nothing of the text or the UUID."""

    __slots__ = ("_form", "_read_refusal", "_shape", "_variants", "_versions", "_write_refusal")

    _form: Form
    _shape: Shape
    _read_refusal: ReadRefusal
    _variants: frozenset[Variant] | None
    _versions: frozenset[int] | None
    _write_refusal: WriteRefusal

    def __init__(
        self,
        *,
        form: Form = "hyphenated",
        variants: Iterable[Variant] | None = None,
        versions: Iterable[int] | None = None,
        read_refusal: ReadRefusal | None = None,
        write_refusal: WriteRefusal | None = None,
    ) -> None:
        chosen_form = _form(form)
        chosen_variants = _variants(variants)
        chosen_versions = _versions(versions)
        if (
            chosen_variants is not None
            and chosen_versions is not None
            and "IETF" not in chosen_variants
        ):
            raise ValueError("versions are of the IETF variant, which variants does not admit")
        reading = _READ if read_refusal is None else read_refusal
        writing = _WRITE if write_refusal is None else write_refusal
        _refusal("read_refusal", reading, ("syntax", "constraint"))
        _refusal("write_refusal", writing, ("syntax", "constraint"))
        setting = object.__setattr__
        setting(self, "_form", chosen_form)
        setting(self, "_shape", SHAPES[chosen_form])
        setting(self, "_variants", chosen_variants)
        setting(self, "_versions", chosen_versions)
        setting(self, "_read_refusal", reading)
        setting(self, "_write_refusal", writing)

    @property
    def form(self) -> Form:
        """The form read and written, ``'hyphenated'``, ``'compact'`` or ``'braced'``."""
        return self._form

    @property
    def variants(self) -> frozenset[Variant] | None:
        """The variants admitted, or None where any is."""
        return self._variants

    @property
    def versions(self) -> frozenset[int] | None:
        """The versions admitted, or None where any is."""
        return self._versions

    # The reads.

    def read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> UUID:
        """
        The UUID that the text, or the range of it, is.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``UuidSyntaxError`` or a ``UuidConstraintError``.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        return UUID(int=self._read(text, pos, endpos)[0])

    def try_read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> UUID | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        found = self._admitted(text, pos, endpos)[0]
        return None if found is None else UUID(int=found)

    def read_value(
        self,
        text: str | Octets,
        value: Callable[[int, int], T],
        /,
        pos: int = 0,
        endpos: int = _END,
    ) -> T:
        """
        What ``value`` makes of the two halves of the UUID that the text, or the range of it, is:
        ``most``, its first 8 octets, and ``least``, its last 8, each an ``int`` from 0 to
        2**64 - 1, the first octet the most significant. It is called once, by position, after the
        whole text is judged by the form and the options, and never for a text refused.

        Raises:
            Exception: what the format's ``read_refusal`` answers, as ``read`` does.
            TypeError: if ``value`` answers None, which no read answers, the text is neither a
                ``str`` nor octets, or an index is no ``int``.
        """
        return _made(value, self._read(text, pos, endpos)[0])

    def try_read_value(
        self,
        text: str | Octets,
        value: Callable[[int, int], T],
        /,
        pos: int = 0,
        endpos: int = _END,
    ) -> T | None:
        """As ``read_value``, with None in place of a refusal. An answer of None raises."""
        found = self._admitted(text, pos, endpos)[0]
        return None if found is None else _made(value, found)

    def read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str:
        """
        The text, or the range of it, as it was given, its digits in their case, judged as
        ``read`` judges it: a plain ``str``, the text itself where it is one and is all of it, and
        of octets the ASCII text they are.

        Raises:
            Exception: what the format's ``read_refusal`` answers, as ``read`` does.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        _, start, end = self._read(text, pos, endpos)
        return _as_given(text, start, end)

    def try_read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str | None:
        """As ``read_str``, with None in place of a refusal. A wrong type raises."""
        found, start, end = self._admitted(text, pos, endpos)
        return None if found is None else _as_given(text, start, end)

    def is_valid(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> bool:
        """Whether a read of the text, or the range of it, would answer, and not refuse it."""
        return self._admitted(text, pos, endpos)[0] is not None

    # The writes.

    def write(self, value: UUID, /) -> str:
        """
        The text of the UUID in the format's form, in lower case, which a read of this format reads
        back to an equal UUID.

        Raises:
            Exception: what the format's ``write_refusal`` answers, by default a
                ``UuidConstraintError``, where an option refuses the UUID.
            TypeError: if ``value`` is no ``uuid.UUID``, or its bits are no ``int``.
            ValueError: if the bits it holds are outside 0 to 2**128 - 1, as no UUID made by its
                constructor holds.
        """
        number = value_bits(value)
        if number is None:
            raise ValueError(OUT_OF_RANGE)
        return self._write(number)

    def is_writable(self, value: UUID, /) -> bool:
        """
        Whether ``write`` writes the UUID, and does not refuse it: False where its bits are out of
        range. A wrong type raises.
        """
        number = value_bits(value)
        return number is not None and self._broken(number) is None

    def write_value(self, most: int, least: int, /) -> str:
        """
        The text of the UUID of the two halves, as ``write`` writes it: the halves that
        ``read_value`` hands ``value``, so that a caller's own type is written as it is read.

        Raises:
            Exception: what the format's ``write_refusal`` answers, as ``write`` does.
            TypeError: if a half is no ``int``, which a ``bool`` is not.
            ValueError: if a half is outside 0 to 2**64 - 1.
        """
        number = _halves(most, least)
        if number is None:
            raise ValueError("a half of a UUID is from 0 to 2**64 - 1")
        return self._write(number)

    def is_writable_value(self, most: int, least: int, /) -> bool:
        """
        Whether ``write_value`` writes the halves: false too where a half is outside its range, for
        which it raises a ``ValueError`` of its own. A wrong type raises.
        """
        number = _halves(most, least)
        return number is not None and self._broken(number) is None

    def write_str(self, text: str, /) -> str:
        """
        The text as it is given, a plain ``str``, its digits in their case, where ``read_str``
        reads it.

        Raises:
            Exception: what the format's ``write_refusal`` answers where the read would refuse the
                text: its ``syntax``, handed the text, the reason and the index, or its
                ``constraint``, handed the text, the constraint, the variant and the version bits.
            TypeError: if the text is no ``str``.
        """
        if not is_str(text):
            raise TypeError(f"the text must be a str, not {type(text).__name__}")
        size = str.__len__(text)
        number = self._shape.bits(text, 0, size)
        if number is None:
            found = fault(self._shape, text, 0, size)
            raise self._write_refusal.syntax(text, self, found.reason, found.at)
        broken = self._broken(number)
        if broken is not None:
            raise self._write_refusal.constraint(
                text, self, broken, variant_of(number), _version_bits(number)
            )
        return _part(text, 0, size)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of a ``str``."""
        if not is_str(text):
            raise TypeError(f"the text must be a str, not {type(text).__name__}")
        return self.is_valid(text)

    # What the reads and the writes share.

    def _broken(self, number: int) -> Constraint | None:
        """The first option the UUID of 128 bits breaks, ``variants`` first, or None."""
        variant = variant_of(number)
        if self._variants is not None and variant not in self._variants:
            return "VARIANTS"
        if self._versions is not None and (
            variant != "IETF" or _version_bits(number) not in self._versions
        ):
            return "VERSIONS"
        return None

    def _admitted(self, text: str | Octets, pos: int, endpos: int) -> tuple[int | None, int, int]:
        """The 128 bits of the range, or None where the form or an option refuses it."""
        number, start, end = _judged(self._shape, text, pos, endpos)
        if number is None or self._broken(number) is not None:
            return None, start, end
        return number, start, end

    def _read(self, text: str | Octets, pos: int, endpos: int) -> tuple[int, int, int]:
        """The 128 bits of the range, or the read refusal raised."""
        number, start, end = _judged(self._shape, text, pos, endpos)
        if number is None:
            found = _fault(self._shape, text, start, end)
            raise self._read_refusal.syntax(text, start, end, self, found.reason, found.at)
        broken = self._broken(number)
        if broken is not None:
            raise self._read_refusal.constraint(
                text, start, end, self, broken, variant_of(number), _version_bits(number)
            )
        return number, start, end

    def _write(self, number: int) -> str:
        broken = self._broken(number)
        if broken is not None:
            raise self._write_refusal.constraint(
                self._shape.spelt(number), self, broken, variant_of(number), _version_bits(number)
            )
        return self._shape.spelt(number)

    def _given(self) -> dict[str, Any]:
        given: dict[str, Any] = {}
        if self._form != "hyphenated":
            given["form"] = self._form
        if self._variants is not None:
            given["variants"] = sorted(self._variants)
        if self._versions is not None:
            given["versions"] = sorted(self._versions)
        if self._read_refusal is not _READ:
            given["read_refusal"] = self._read_refusal
        if self._write_refusal is not _WRITE:
            given["write_refusal"] = self._write_refusal
        return given

    def _key(self) -> tuple[object, ...]:
        return (self._form, self._variants, self._versions, self._read_refusal, self._write_refusal)

    def __eq__(self, other: object) -> bool:
        if type(other) is not UuidFormat:
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((UuidFormat, *self._key()))

    def __repr__(self) -> str:
        options = ", ".join(f"{name}={value!r}" for name, value in self._given().items())
        return f"UuidFormat({options})"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a UuidFormat does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a UuidFormat does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return partial(UuidFormat, **self._given()), ()


def _judged(shape: Shape, text: str | Octets, pos: int, endpos: int) -> tuple[int | None, int, int]:
    """The range of the text, and its 128 bits, or None where it is not of the form."""
    if is_str(text):
        start, end = clamp(str.__len__(text), pos, endpos)
        return shape.bits(text, start, end), start, end
    view = byte_view(octets_of(text))
    try:
        start, end = clamp(view.nbytes, pos, endpos)
        number = shape.octet_bits(view, start, end)
    finally:
        view.release()
    return number, start, end


def _fault(shape: Shape, text: str | Octets, start: int, end: int) -> SyntaxFault:
    """Why the range, already judged to be no UUID's form, is not: for a refusal alone."""
    if is_str(text):
        return fault(shape, text, start, end)
    view = byte_view(octets_of(text))
    try:
        return octet_fault(shape, view, start, end)
    finally:
        view.release()


def _as_given(text: str | Octets, start: int, end: int) -> str:
    if is_str(text):
        return _part(text, start, end)
    view = byte_view(octets_of(text))
    try:
        # Judged as the form already: octets of ASCII.
        return str(view[start:end], "ascii")
    finally:
        view.release()


def _made(value: Callable[[int, int], T], number: int) -> T:
    made = value(number >> 64, number & (_HALF - 1))
    if made is None:
        raise TypeError("the value function answered None, which no read answers")
    return made


def _length(shape: Shape, found: object, start: int, end: int) -> str:
    unit = "characters" if issubclass(type(found), str) else "octets"
    size = end - start
    length, noun = shape.length, shape.noun
    if size < length:
        return f"the text has {size} {unit}, and ends at index {end}, before the {length} of {noun}"
    return (
        f"the text has {size} {unit}, and goes on past the {length} of {noun},"
        f" at index {start + length}"
    )


def _shape_of(fmt: object) -> Shape:
    """The form of the format a library's refusal is handed, which words its message."""
    # Read by the format's own slot, so that no method of an object handed in its place is called;
    # what is no format is worded as the hyphenated form, as before there were forms.
    return fmt._shape if type(fmt) is UuidFormat else HYPHENATED


def syntax_error(reason: Reason, index: int, length: str, separator: str) -> UuidSyntaxError:
    """The library's refusal of a text, holding its reason, its index and nothing of it."""
    if reason == "LENGTH":
        message = length
    elif reason == "SEPARATOR":
        message = f"no {separator} at index {index}"
    else:
        message = f"no hexadecimal digit at index {index}"
    return UuidSyntaxError(message, reason, index)


def _syntax(  # noqa: PLR0913, PLR0917 -- the form, the range, and why
    shape: Shape, text: object, start: int, end: int, reason: Reason, index: int
) -> Exception:
    if reason == "LENGTH":
        return syntax_error(reason, index, _length(shape, text, start, end), "")
    if reason == "SEPARATOR":
        return syntax_error(reason, index, "", shape.named.get(index - start, "hyphen"))
    return syntax_error(reason, index, "", "")


def constraint_error(constraint: Constraint) -> UuidConstraintError:
    """The library's refusal of a UUID, holding the option it breaks and nothing of it."""
    if constraint == "VARIANTS":
        return UuidConstraintError("the variant is not one the format admits", constraint)
    return UuidConstraintError("the version is not one the format admits", constraint)


class _LibraryReadRefusal:
    """
    The library's refusal of a read, which holds nothing of what it is handed: of the range, it
    takes its length alone, for the message of ``LENGTH``.
    """

    __slots__ = ()

    def syntax(  # noqa: PLR0913, PLR0917 -- as the protocol takes them
        self,
        text: str | Octets,
        pos: int,
        endpos: int,
        fmt: UuidFormat,
        reason: Reason,
        index: int,
        /,
    ) -> Exception:
        return _syntax(_shape_of(fmt), text, pos, endpos, reason, index)

    def constraint(  # noqa: PLR0913, PLR0917 -- as the protocol takes them
        self,
        text: str | Octets,
        pos: int,
        endpos: int,
        fmt: UuidFormat,
        constraint: Constraint,
        variant: Variant,
        version: int,
        /,
    ) -> Exception:
        return constraint_error(constraint)

    def __repr__(self) -> str:
        return "UuidFormat.DEFAULT_READ_REFUSAL"

    def __reduce__(self) -> tuple[Any, ...]:
        return getattr, (UuidFormat, "DEFAULT_READ_REFUSAL")


class _LibraryWriteRefusal:
    """The library's refusal of a write, which holds nothing of what it is handed."""

    __slots__ = ()

    def syntax(self, text: str, fmt: UuidFormat, reason: Reason, index: int, /) -> Exception:
        return _syntax(_shape_of(fmt), text, 0, str.__len__(text), reason, index)

    def constraint(
        self,
        text: str,
        fmt: UuidFormat,
        constraint: Constraint,
        variant: Variant,
        version: int,
        /,
    ) -> Exception:
        return constraint_error(constraint)

    def __repr__(self) -> str:
        return "UuidFormat.DEFAULT_WRITE_REFUSAL"

    def __reduce__(self) -> tuple[Any, ...]:
        return getattr, (UuidFormat, "DEFAULT_WRITE_REFUSAL")


_READ = _LibraryReadRefusal()
_WRITE = _LibraryWriteRefusal()
UuidFormat.DEFAULT_READ_REFUSAL = _READ
UuidFormat.DEFAULT_WRITE_REFUSAL = _WRITE
UuidFormat.STANDARD = UuidFormat()
UuidFormat.COMPACT = UuidFormat(form="compact")
UuidFormat.BRACED = UuidFormat(form="braced")
