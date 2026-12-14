# Changelog

What each version of `ltr8-uuid` changed. The versions are the project's, the same in every port.

## Unreleased

- Added: the library. `parse_uuid` reads the 36 characters of RFC 9562's text of a UUID to a
  `uuid.UUID`, and refuses any other text with a `UuidSyntaxError` that gives its reason and its
  index. `try_parse_uuid` and `is_valid_uuid` answer without an exception. `UuidParser` admits the
  UUIDs of some variants and versions. `uuid_variant`, `uuid_timestamp_field`, `uuid_unix_millis`
  and `uuid_unix_nanos` say what the bits of a UUID mean, and the time that a version 1, 6 or 7
  carries ([ltr8-io/ltr8-uuid#24](https://github.com/ltr8-io/ltr8-uuid/issues/24)).
