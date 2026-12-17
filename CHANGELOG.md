# Changelog

What each version of `ltr8-uuid` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## Unreleased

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
