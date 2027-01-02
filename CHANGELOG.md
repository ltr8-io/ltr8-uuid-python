# Changelog

What each version of `ltr8-uuid` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## 1.1.0 - YYYY-MM-DD

The parsers become one format, which reads a UUID and writes it under one set of options
(ltr8-io/ltr8-io-standards#99). Against 1.0.0 it removes released names.

What a caller of 1.0.0 loses:

- Breaking: `parse_uuid`, `try_parse_uuid` and `is_valid_uuid` are removed, with no alias. A
  caller calls `UuidFormat.STANDARD`'s `read`, `try_read` and `is_valid`.
- Breaking: `UuidParser`, with its `parse`, `try_parse` and `is_valid`, is removed, with no alias. A
  caller makes a `UuidFormat` with the same keywords `variants` and `versions`, and calls its
  `read`, `try_read` and `is_valid`. Its `variants` and `versions` answer as a parser's did.
- Breaking: the `args` of a `UuidConstraintError` change in their message.
  `("the variant is not one the parser admits", "VARIANTS")` becomes
  `("the variant is not one the format admits", "VARIANTS")`, and
  `("the version is not one the parser admits", "VERSIONS")` becomes
  `("the version is not one the format admits", "VERSIONS")`. A caller that compares `args` or the
  message compares the new; one that reads `constraint` changes nothing.
- Breaking, a fix: the functions of the value, `uuid_variant`, `uuid_timestamp_field`,
  `uuid_unix_nanos` and `uuid_unix_millis`, read the 128 bits a `uuid.UUID` holds, made a plain
  `int`. 1.0.0 read `value.int`, so a subclass of `uuid.UUID` that overrides `int`, or a subclass of
  `int` given to `uuid.UUID(int=...)`, which the host keeps as it is, changed their answers by its
  own methods. A UUID whose bits were set outside 0 to 2\*\*128 - 1, past its constructor, is a
  `ValueError`, where 1.0.0 answered from the bits as set: of a UUID whose `int` is 2\*\*130,
  `uuid_variant` answered `'NCS_COMPATIBLE'` and `uuid_unix_millis` `None`.
- Breaking, a fix: a type is told by the object's own type, and not by its `__class__`: an object
  that claims to be a `uuid.UUID`, a `str`, an `int` or octets and is not one is a `TypeError`,
  where 1.0.0 took it for what it claims: `uuid_variant` of an object that claims to be a
  `uuid.UUID` raised the host's `AttributeError` for its missing `int`.

What changed:

- A `bytes` or a `bytearray` given to a read is read, where every read of 1.0.0, `try_parse_uuid`
  and `is_valid_uuid` among them, raised a `TypeError`. A `memoryview` is read too. Another type is
  a `TypeError` still, with a message that names the octets a read takes.
- A variant given to the constructor is made a plain `str`, and a version a plain `int`, before it
  is judged, so that no `__eq__` or `__hash__` of a subclass of the caller's is called; 1.0.0
  called them when it judged the value.

What it gains:

- `UuidFormat`: one immutable object that reads a UUID and writes it, made by its constructor with
  the keywords `form`, `variants`, `versions`, `read_refusal` and `write_refusal`.
  `UuidFormat.STANDARD` is the format of no option. Its reads are `read`, `read_str`, the text as
  given, and `read_value`, which hands the UUID's two halves, each an `int` from 0 to 2\*\*64 - 1,
  to a function of the caller's and answers what it makes; each has a `try_` beside it, and
  `is_valid`. Its writes are `write` of a `uuid.UUID`, `write_value` of the two halves and
  `write_str` of a text as given, each answering a `str`, with `is_writable`, `is_writable_value`
  and `is_writable_str`, true exactly where the write would write. A write gives RFC 9562's form in
  lower case and refuses a UUID the options refuse, for the constraint its read would give.
- A read takes octets as well as a `str`: the ASCII of a text in `bytes`, a `bytearray` or a
  `memoryview` of bytes, read in place, its index counting octets. Each octet is judged alone, so
  one beyond ASCII is never a digit nor a hyphen. The message of a `LENGTH` refusal of octets
  states their number in octets.
- `UuidFormat.ReadRefusal` and `UuidFormat.WriteRefusal`, the methods a refusal of the caller's has,
  `syntax` and `constraint`, which answer the exception a refused read or write raises, and never a
  value. Each is handed what was read or written, the format that refused, and why: a read's the
  very object it was given and the range read; a write's the caller's text, or the text the write
  would have written. Each `constraint` is handed the variant and the four version bits found too.
  `DEFAULT_READ_REFUSAL` and `DEFAULT_WRITE_REFUSAL` are the library's own, which hold nothing of
  the input.
- The type `Octets`.
- The option `form` of `UuidFormat`, which names the one text a format reads and writes:
  `'hyphenated'`, RFC 9562's 36 characters, where it is not given; `'compact'`, the 32 digits with
  no hyphen; or `'braced'`, the 36 characters inside `{` and `}`. A format reads its own form alone,
  a digit in either case, and writes it in lower case, of a value, of the two halves and of a text
  as given; each check answers of it. `fmt.form` answers the form in force, `UuidFormat.COMPACT`
  and `UuidFormat.BRACED` are the formats of each other form with no other option, and `Form` is
  the type of the three names. A form that is none of them is a `ValueError` when the format is
  made, and one that is no `str` a `TypeError`. No reason is added: under `'braced'` a character
  other than `{` at index 0 or `}` at 37 is refused for `SEPARATOR`, as one other than a hyphen is,
  and its closing brace missing for `LENGTH` at 37; under `'compact'` every place holds a digit.
  The value is the same `uuid.UUID` under every form, and its `str` is the host's, the hyphenated
  text. The variants and versions are judged as before, once the text is of the form. A caller's
  refusal is handed the format, whose form it can read back, and a refused write of a value the
  form's text in lower case
  ([ltr8-io/ltr8-uuid#62](https://github.com/ltr8-io/ltr8-uuid/issues/62)).
- `UuidFormat.ReadRefusal` and `UuidFormat.WriteRefusal` report `ltr8.uuid` as their module, as
  every public class does, so that they are shown, pickled and found by the name a caller imports
  them by.

`UuidParserError`, `UuidSyntaxError` and `UuidConstraintError`, their reasons and constraints, the
`args` of a `UuidSyntaxError`, `NIL`, `MAX`, and every answer of a read of a `str` but the message
of a constraint are unchanged. A format made with no `form` reads and writes the 36 characters, as
1.0.0's parsers read them.

## 1.0.0 - 2026-12-17

The first release. It reads the text of a UUID strictly, RFC 9562's one form, and says what its
bits mean. It makes no UUID
([ltr8-io/ltr8-uuid#24](https://github.com/ltr8-io/ltr8-uuid/issues/24)).

- A UUID is the standard library's `uuid.UUID`. `parse_uuid` reads the 36 characters of RFC 9562's
  text, whole or the part `pos` and `endpos` give, and refuses any other text.
  `try_parse_uuid` answers `None` in place of a refusal, and `is_valid_uuid` whether the text is a
  UUID's.
- `UuidParser` admits the UUIDs of some variants and versions alone, and refuses the rest with a
  `UuidConstraintError` that names the option.
- The inspections: `uuid_variant` answers the variant, and `uuid_timestamp_field`,
  `uuid_unix_millis` and `uuid_unix_nanos` the time that a version 1, 6 or 7 carries. `NIL` and
  `MAX` are the two UUIDs the RFC sets aside.
- Every refusal is a `UuidParserError`, a `ValueError`: a `UuidSyntaxError`, whose `reason`,
  `LENGTH`, `SEPARATOR` or `DIGIT`, and `index` are the same in every port of the project, or a
  `UuidConstraintError`, and no other. A later version may add a kind, so a caller keeps a default
  arm ([ltr8-io/ltr8-uuid#45](https://github.com/ltr8-io/ltr8-uuid/issues/45)).
- A refusal holds nothing of the input, and is safe to log: its message states the reason, the
  index and, for `LENGTH`, the length in code points, and no character of the text or of the UUID
  ([ltr8-io/ltr8-uuid#35](https://github.com/ltr8-io/ltr8-uuid/issues/35)).

It needs Python 3.11 or later and depends on nothing. A `str` is code points, so it needs no
ltr8-unicode-units to count one.
