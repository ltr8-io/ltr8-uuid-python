# ltr8-uuid

`ltr8-uuid` reads the text of a UUID, [RFC 9562](https://www.rfc-editor.org/rfc/rfc9562)'s one form,
strictly, and says what its bits mean: its variant, its version, and the time that a version 1, 6
or 7 carries. It makes no UUID, of any version.

A UUID is Python's own `uuid.UUID`. This library defines no type for one, and gives back the
standard library's, so what you read goes anywhere that takes a `uuid.UUID`.

Python's `uuid.UUID(text)` reads more than the RFC does: braces, a `urn:uuid:` prefix, 32 digits
with no hyphens, hyphens anywhere, a `0x` prefix and a `_` among the digits. It is no way to ask
whether a text is a UUID. This library reads the 36 characters of the RFC and nothing else, says
why and where it refuses a text, and answers the variant and the time as the RFC lays them out.

It is the Python port of the ltr8-uuid project, whose hub is
[ltr8-io/ltr8-uuid](https://github.com/ltr8-io/ltr8-uuid). Every port reads and refuses alike, by
the project's conformance suite.

## Requirements

- Python 3.11 or later.
- No dependencies: the library imports nothing outside the standard library.
- Typed: the package carries `py.typed`, and its own types pass `mypy --strict`.

The package is `ltr8-uuid` and the module is `ltr8.uuid`:

```
pip install ltr8-uuid
```

## A first look

Import the names, as these examples do. `from ltr8 import uuid` binds the name `uuid`, which hides
the standard library's module of that name.

```python
from ltr8.uuid import parse_uuid, uuid_unix_millis, uuid_variant

value = parse_uuid("017f22e2-79b0-7cc3-98c4-dc0c0c07398f")
str(value)  # '017f22e2-79b0-7cc3-98c4-dc0c0c07398f'
value.version  # 7
uuid_variant(value)  # 'IETF'
uuid_unix_millis(value)  # 1645557742000
```

A text that is refused raises a `ValueError` that says why and where:

```python
from ltr8.uuid import UuidSyntaxError

try:
    parse_uuid("{017f22e2-79b0-7cc3-98c4-dc0c0c07398f}")
except UuidSyntaxError as error:
    error.reason  # 'DIGIT'
    error.index  # 0
    str(error)  # 'no hexadecimal digit at index 0'
```

Beside the read are one whose name begins `try_`, for a caller who wants no exception, and one that
answers whether:

```python
from ltr8.uuid import is_valid_uuid, try_parse_uuid

try_parse_uuid("017f22e2-79b0")  # None
try_parse_uuid("017f22e2-79b0-7cc3-98c4-dc0c0c07398f") == value  # True
is_valid_uuid("urn:uuid:017f22e2-79b0-7cc3-98c4-dc0c0c07398f")  # False
```

A parser admits the UUIDs of some variants and versions, and refuses the rest, naming the option:

```python
from ltr8.uuid import NIL, UuidConstraintError, UuidParser

parser = UuidParser(variants=["IETF"], versions=[4, 7])
parser.parse("017f22e2-79b0-7cc3-98c4-dc0c0c07398f") == value  # True
parser.is_valid("c232ab00-9414-11ec-b3c8-9f6bdeced846")  # False

try:
    parser.parse(str(NIL))
except UuidConstraintError as error:
    error.constraint  # 'VARIANTS'
```

## The public surface

Everything is in `ltr8.uuid`. A UUID is a `uuid.UUID`.

| Task                                               | Name                                                           |
| -------------------------------------------------- | -------------------------------------------------------------- |
| Read a UUID, and raise a refusal                   | `parse_uuid(text, /, pos=0, endpos=sys.maxsize)`               |
| Read it, with `None` in place of a refusal         | `try_parse_uuid`                                               |
| Whether a text is a UUID                           | `is_valid_uuid`                                                |
| Admit some variants and versions                   | `UuidParser(variants=…, versions=…)`; `parse`, `try_parse`, `is_valid`, `variants`, `versions` |
| The variant                                        | `uuid_variant(value)`, a `Variant`                             |
| The timestamp field as the RFC lays it out         | `uuid_timestamp_field(value)`, an `int` or `None`              |
| The time, in whole milliseconds from 1970          | `uuid_unix_millis(value)`, an `int` or `None`                  |
| The time, exactly, in nanoseconds from 1970        | `uuid_unix_nanos(value)`, an `int` or `None`                   |
| The all-zero and the all-one UUIDs                 | `NIL`, `MAX`                                                   |
| A refusal of a text, and of a UUID                 | `UuidSyntaxError`: `reason`, `index`; `UuidConstraintError`: `constraint`; each a `UuidParserError` |
| The types of those names, to annotate with         | `Reason`, `Constraint`, `Variant`                              |

What the standard library answers rightly, and this library adds nothing to:

| Task                                          | Name                                                       |
| --------------------------------------------- | ---------------------------------------------------------- |
| The text, in lower case                       | `str(value)`                                               |
| The 16 octets, and a UUID from them           | `value.bytes`, `uuid.UUID(bytes=octets)`, which refuses 15 and 17 |
| The version, 0 to 15, in the IETF variant     | `value.version`, `None` in any other variant               |
| The order, by the octets as unsigned numbers  | `<` and `sorted`                                           |
| Equality                                      | `==`, `hash`                                               |

A parser is immutable, hashable and equal to another of the same options, and it pickles. Make one,
keep it, and share it between threads. Every option is passed by keyword.

## Rules a newcomer meets

- **The text is exactly 36 characters**: groups of 8, 4, 4, 4 and 12 hexadecimal digits separated by
  single hyphens, the digits in either case. A digit is ASCII `0` to `9`, `a` to `f` or `A` to `F`:
  a digit of another script, which `int(text, 16)` takes, is refused. A space before or after, or a
  newline after, is refused.
- **The characters are judged before the length**, from the first, and a text is refused at the
  first one out of place. So `1-2-3-4-5` is refused for a digit at index 1, and a text that begins
  with a brace or with `urn:uuid:` for a digit at index 0. A hyphen where a digit belongs is refused
  for the digit, and anything but a hyphen at index 8, 13, 18 or 23 for the separator. The length is
  the last reason, `LENGTH`, and its index is where a shorter text ends, or 36, the 37th character,
  of a longer one. Every character before an index is ASCII.
- **The reasons are three**: `DIGIT`, `SEPARATOR` and `LENGTH`. A constraint is the name of its
  option in upper case: `VARIANTS` or `VERSIONS`. The reason, the index and the constraint are the
  same in every port, and a message is this port's own. A minor version may add a reason or a
  constraint; a caller that matches every one keeps a default arm.
- **A text is a `str`**, and an index counts its code points. Bytes are a `TypeError`: decode them
  first. A text that holds a lone surrogate is refused, as any other character that is no digit is.
- **A read takes a part of a larger text**, by `pos` and `endpos`, as `re.Pattern.match` does, but
  that an index too large to hold is held to the text, where `re` raises an `OverflowError`. It
  copies none of the rest and looks at no more than 36 characters of it. The whole part has to be a
  UUID, and an index counts from the start of the text:

  ```python
  document = "id=017f22e2-79b0-7cc3-98c4-dc0c0c07398f;"
  parse_uuid(document, 3, 39) == value  # True
  try_parse_uuid(document, 3)  # None
  ```

- **A list of options admits what it holds.** `None` is an option that is not set, and admits every
  UUID. An empty list admits none, so it is refused, as is `versions` beside `variants` that lack
  `'IETF'`, the one variant that has a version. A list that names a thing twice admits what it
  admits named once. A variant that is no variant, or a version that is not from 0 to 15, is a
  `ValueError`, and a value of another type, a `bool` among them, is a `TypeError`:

  ```python
  UuidParser(variants=["IETF", "IETF"]) == UuidParser(variants=["IETF"])  # True
  UuidParser(versions=range(16)).versions == frozenset(range(16))  # True
  ```

- **The version is answered in the IETF variant alone**, as it is, 0 to 15, also where the RFC gives
  it no meaning. The Nil and the Max UUIDs have none. A parser's `versions` refuses a UUID of
  another variant, since it has no version.
- **The time is answered for versions 1, 6 and 7 of the IETF variant**, and for no other version
  and no other variant. It is read as UTC. Version 7 is read to the millisecond, whatever the bits
  after its version hold. A version 1 or 6 counts in 100 nanoseconds from 1582-10-15, finer than a
  millisecond, so its milliseconds are rounded toward the past. The exact time is an `int` of
  nanoseconds, which is negative before 1970 and goes past 64 bits for a version 7. A `datetime`
  holds neither: it keeps six places of a second and ends in the year 9999.

  ```python
  from ltr8.uuid import uuid_timestamp_field, uuid_unix_nanos

  version_1 = parse_uuid("c232ab00-9414-11ec-b3c8-9f6bdeced846")
  uuid_timestamp_field(version_1)  # 138648505420000000
  uuid_unix_nanos(version_1)  # 1645557742000000000
  uuid_unix_millis(NIL)  # None
  ```

- **`uuid_variant` stands beside the host's `value.variant`**, which answers the strings RFC 4122
  named, such as `'specified in RFC 4122'`, and not the four of RFC 9562 that the suite and every
  port state.
- **`uuid.UUID.time` is no answer for the time**: it is a number in every variant and version. Use
  `uuid_timestamp_field`.
- **The text of a UUID is the standard library's**: `str(value)` is 36 characters, in lower case.
  There is no other form written, and none read.
- **A refusal holds nothing of the text.** Its message states the reason, the index and, for
  `LENGTH`, the length in code points, and no character of the text or of the UUID: it is safe to
  log, and so is the error. `UuidSyntaxError` has `reason` and `index`, and `UuidConstraintError`
  has `constraint`; neither has a cause. A caller who shows its text quotes it itself. The
  traceback of an error that was caught holds the text, as any exception's does: a caller who keeps
  errors drops that with `error.with_traceback(None)`.
- **An argument of the wrong type is a `TypeError`**, also from a read whose name begins `try_`.
- **No option limits the length of a text.** The form bounds it at 36 characters, and a longer text
  is refused for `LENGTH` at index 36 without its 37th character being read.

## Conformance

The library passes every case of the project's conformance suite that it asks, kept at the hub, at
the commit its file `SUITE_PIN` names. It skips the 165 cases of the capability `octets`, which a
port that reads no octets lacks, and runs the other 1,648. A `bytes` is a `TypeError` here.

## Building

```
python -m pip install --group dev    # pip 25.1 or later
ruff check
ruff format --check
mypy
scripts/fetch-suite.sh               # fetches the project's conformance suite into .suite/
pytest
python -m build
twine check --strict dist/*
scripts/smoke.sh                     # installs the wheel into a fresh environment and imports it
```

The tests include the conformance suite, and fail where it is not fetched. They also run the
examples of this page.

## Issues and contributions

This library is the Python port of the ltr8-uuid project, whose hub is
[ltr8-io/ltr8-uuid](https://github.com/ltr8-io/ltr8-uuid). Every port at the same `MAJOR.MINOR` has
the same surface and gives the same answers; the patch is each port's own. The project's
documentation is published at https://ltr8.io.

A problem with this library is reported at the hub's
[issues](https://github.com/ltr8-io/ltr8-uuid/issues). Pull requests are not accepted here: the
ports must stay in conformance, so a change is made by the project across every port at once, from
an issue at the hub, which a pull request to one port cannot do. The hub's
[CONTRIBUTING.md](https://github.com/ltr8-io/ltr8-uuid/blob/main/CONTRIBUTING.md) gives the policy
in full.

## Origin

This port was written from the hub's documents, its conformance suite and RFC 9562, and from no
other port's code. Like every port of the project, it knows nothing of TSON and is useful without
it.

## Licence

Copyright (c) 2026, [Litterat Pty Ltd](https://litterat.io).

Apache License 2.0; see [LICENSE](https://github.com/ltr8-io/ltr8-uuid-python/blob/main/LICENSE).
