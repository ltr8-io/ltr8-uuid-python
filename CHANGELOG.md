# Changelog

What each version of `ltr8-uuid` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## Unreleased

- Changed: the base of every refusal is `UuidParserError`, a `ValueError`, named after the parser
  that raises it, and no longer `UuidError`. It is a `UuidSyntaxError` or a `UuidConstraintError`,
  and no other, so a later version may add a kind, and a caller keeps a default arm
  ([ltr8-io/ltr8-uuid#45](https://github.com/ltr8-io/ltr8-uuid/issues/45)).
- Changed: the conformance suite is pinned to the hub commit `6927b64`.
- Changed: a refusal holds nothing of the input
  ([ltr8-io/ltr8-uuid#35](https://github.com/ltr8-io/ltr8-uuid/issues/35)). A `UuidSyntaxError`
  message no longer shows a character of the text: it states the reason, the index and, for
  `LENGTH`, the length in code points (`the text has 37 characters, and goes on past the 36 of a
  UUID, at index 36`). `UuidConstraintError` no longer has `uuid`, and its message no longer names
  the variant or the version. A caller who wants the UUID reads the text with `parse_uuid`.
- Changed: the length is counted in code points, as a `str` has them. The library needs no
  `ltr8-unicode-units`: a `str`'s length is `len(text)`, and nothing is quoted.

- Added: the library. `parse_uuid` reads the 36 characters of RFC 9562's text of a UUID to a
  `uuid.UUID`, and refuses any other text with a `UuidSyntaxError` that gives its reason and its
  index. `try_parse_uuid` and `is_valid_uuid` answer without an exception. `UuidParser` admits the
  UUIDs of some variants and versions. `uuid_variant`, `uuid_timestamp_field`, `uuid_unix_millis`
  and `uuid_unix_nanos` say what the bits of a UUID mean, and the time that a version 1, 6 or 7
  carries ([ltr8-io/ltr8-uuid#24](https://github.com/ltr8-io/ltr8-uuid/issues/24)).
