"""The refusals of a text, and of a UUID."""

from typing import Literal, TypeAlias

# A minor version may add a reason; a caller that matches every reason keeps a default arm.
Reason: TypeAlias = Literal["DIGIT", "SEPARATOR", "LENGTH"]
# A minor version may add a constraint; a caller that matches every constraint keeps a default arm.
Constraint: TypeAlias = Literal["VARIANTS", "VERSIONS"]
Variant: TypeAlias = Literal["NCS_COMPATIBLE", "IETF", "MICROSOFT_COMPATIBLE", "RESERVED_FUTURE"]


class UuidParserError(ValueError):
    """
    What a ``UuidFormat`` raises by default when a read or a write refuses. It is always a
    ``UuidSyntaxError`` or a ``UuidConstraintError``. Its name is the one 1.0.0 released, when a
    parser raised it.
    """


class UuidSyntaxError(UuidParserError):
    """
    Raised when a text read, or given to ``UuidFormat.write_str``, is no UUID.

    The error holds nothing of the text: ``str(error)``, the message, states the reason, the index
    and, for ``'LENGTH'``, the length, in code points of a ``str`` and in octets of octets, and is
    safe to log whatever the text. It has no cause and no context. A caller who shows its text
    quotes it itself. The traceback of an error that was caught holds the text, as any exception's
    does: ``error.with_traceback(None)`` lets go of it.

    Attributes:
        reason: Why the text was refused. The characters are judged first, from the first, and the
            length last.

            - ``'DIGIT'``: the character at ``index`` is no hexadecimal digit, where one belongs.
              A hyphen there is refused so.
            - ``'SEPARATOR'``: the character at ``index`` is no hyphen, where the 9th, 14th, 19th
              or 24th character belongs.
            - ``'LENGTH'``: every character up to the 36th is as it should be, and the text has
              fewer than 36, or more.
        index: Where, as an index into the text passed, and not into the part that ``pos`` and
            ``endpos`` gave: of code points of a ``str``, and of octets of octets. For ``'LENGTH'``
            it is the end of a text that is too short, and the place of the 37th character of one
            that is too long. Every character before it is ASCII.
    """

    reason: Reason
    index: int

    def __init__(self, message: str, reason: Reason, index: int) -> None:
        # All three are the exception's args, so that it pickles and copies as any exception does.
        super().__init__(message, reason, index)
        self.reason = reason
        self.index = index

    def __str__(self) -> str:
        return str(self.args[0])


class UuidConstraintError(UuidParserError):
    """
    Raised when a text is a UUID that the options of a ``UuidFormat`` do not admit, read or
    written, or a UUID written is one they do not admit. It has no index.

    The error holds nothing of the text or of the UUID: ``str(error)`` names the option that refused
    it, and is safe to log, and so is the error. A caller who wants the UUID reads the text with
    ``UuidFormat.STANDARD``, which refuses no UUID for an option.

    Attributes:
        constraint: The option that refused it. ``'VARIANTS'`` is judged first. ``'VERSIONS'``
            refuses a UUID of the IETF variant whose version is not listed, and one of any other
            variant, which has no version.
    """

    constraint: Constraint

    def __init__(self, message: str, constraint: Constraint) -> None:
        super().__init__(message, constraint)
        self.constraint = constraint

    def __str__(self) -> str:
        return str(self.args[0])
