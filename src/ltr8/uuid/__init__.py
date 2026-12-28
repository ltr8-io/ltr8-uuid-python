"""
Reads and writes the text of a UUID strictly, RFC 9562's one form, and says what its bits mean.

A UUID is the standard library's ``uuid.UUID``, which this library does not wrap. A
``UuidFormat`` reads 36 characters, groups of 8, 4, 4, 4 and 12 hexadecimal digits separated by
hyphens, and nothing else: ``uuid.UUID`` takes braces, ``urn:uuid:``, no hyphens and hyphens
anywhere. It writes a UUID back as that text in lower case, under the same options: the variants
and versions it admits. ``UuidFormat.STANDARD`` is the format of no option. The variant of a UUID
and the time of versions 1, 6 and 7 are answered here, for the standard library's ``variant``
answers strings of its own, and its ``time`` is a number in every variant and version. Its
``version`` is right, and is its own.

A refusal is a ``UuidParserError``, which is a ``ValueError``: a ``UuidSyntaxError`` with a reason
and an index, or a ``UuidConstraintError`` that names the option broken. A format made with
refusals of the caller's own raises what they answer. Beside each read is one whose name begins
``try_``, which answers None in place of a refusal, and ``is_valid``.

No UUID is made, of any version, and no other text form is read or written. What the standard
library answers rightly is its own: ``value.bytes`` and ``uuid.UUID(bytes=...)`` the 16 octets,
``value.version`` the version, and ``<`` the order of the octets.
"""

from ._constants import MAX, NIL
from ._errors import (
    Constraint,
    Reason,
    UuidConstraintError,
    UuidParserError,
    UuidSyntaxError,
    Variant,
)
from ._format import UuidFormat
from ._inspect import uuid_timestamp_field, uuid_unix_millis, uuid_unix_nanos, uuid_variant
from ._read import Octets

__all__ = [
    "MAX",
    "NIL",
    "Constraint",
    "Octets",
    "Reason",
    "UuidConstraintError",
    "UuidFormat",
    "UuidParserError",
    "UuidSyntaxError",
    "Variant",
    "uuid_timestamp_field",
    "uuid_unix_millis",
    "uuid_unix_nanos",
    "uuid_variant",
]

# Shown, and pickled, by the name a caller imports it by: the nested protocols among them, which
# ``ltr8.uuid`` and their ``__qualname__`` find.
for _public in (
    UuidConstraintError,
    UuidFormat,
    UuidFormat.ReadRefusal,
    UuidFormat.WriteRefusal,
    UuidParserError,
    UuidSyntaxError,
    uuid_timestamp_field,
    uuid_unix_millis,
    uuid_unix_nanos,
    uuid_variant,
):
    _public.__module__ = __name__
del _public
