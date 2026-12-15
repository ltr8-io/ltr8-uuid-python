"""The refusals of a text, and of a UUID."""

from typing import Literal, TypeAlias
from uuid import UUID

# A minor version may add a reason; a caller that matches every reason keeps a default arm.
Reason: TypeAlias = Literal["DIGIT", "SEPARATOR", "LENGTH"]
# A minor version may add a constraint; a caller that matches every constraint keeps a default arm.
Constraint: TypeAlias = Literal["VARIANTS", "VERSIONS"]
Variant: TypeAlias = Literal["NCS_COMPATIBLE", "IETF", "MICROSOFT_COMPATIBLE", "RESERVED_FUTURE"]


class UuidError(ValueError):
    """
    Raised by every read when it refuses. It is always a ``UuidSyntaxError`` or a
    ``UuidConstraintError``.
    """


class UuidSyntaxError(UuidError):
    """
    Raised when a text is no UUID.

    ``str(error)``, the message, is for reading and may be logged whatever the text. It shows at
    most one character of it, as an escape where that is a control character or beyond ASCII. No
    attribute holds the text. The traceback of an error that was caught does, as any exception's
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
            ``endpos`` gave. For ``'LENGTH'`` it is the end of a text that is too short, and the
            place of the 37th character of one that is too long. Every character before it is
            ASCII.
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


class UuidConstraintError(UuidError):
    """
    Raised when a text is a UUID that the options of a ``UuidParser`` do not admit. It has no index.

    ``str(error)``, the message, is for reading and may be logged: it shows the variant or the
    version that was refused, and nothing of the text. The error itself is not as safe to log, since
    it carries the UUID that was read, in ``uuid``, in ``args`` and in its ``repr``.

    Attributes:
        constraint: The option that refused it. ``'VARIANTS'`` is judged first. ``'VERSIONS'``
            refuses a UUID of the IETF variant whose version is not listed, and one of any other
            variant, which has no version.
        uuid: The UUID that was refused.
    """

    constraint: Constraint
    uuid: UUID

    def __init__(self, message: str, constraint: Constraint, uuid: UUID) -> None:
        super().__init__(message, constraint, uuid)
        self.constraint = constraint
        self.uuid = uuid

    def __str__(self) -> str:
        return str(self.args[0])
