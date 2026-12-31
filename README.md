# ltr8-uuid

`ltr8-uuid` reads the text of a UUID strictly, in [RFC 9562](https://www.rfc-editor.org/rfc/rfc9562)'s
form or in the compact or the braced form, writes it back, and says what its bits mean: its
variant, its version, and the time that a version 1, 6 or 7 carries. It makes no UUID, of any
version.

A UUID is Python's own `uuid.UUID`. This library defines no type for one, and gives back the
standard library's, so what you read goes anywhere that takes a `uuid.UUID`.

Python's `uuid.UUID(text)` reads more than the RFC does: braces, a `urn:uuid:` prefix, 32 digits
with no hyphens, hyphens anywhere, a `0x` prefix and a `_` among the digits. It is no way to ask
whether a text is a UUID. This library reads the one form a format names, the 36 characters of the
RFC unless it names another, and nothing else, says why and where it refuses a text, and answers
the variant and the time as the RFC lays them out.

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
from ltr8.uuid import UuidFormat, uuid_unix_millis, uuid_variant

STANDARD = UuidFormat.STANDARD
value = STANDARD.read("017F22E2-79B0-7CC3-98C4-DC0C0C07398F")
STANDARD.write(value)  # '017f22e2-79b0-7cc3-98c4-dc0c0c07398f'
value.version  # 7
uuid_variant(value)  # 'IETF'
uuid_unix_millis(value)  # 1645557742000
```

A text that is refused raises a `ValueError` that says why and where:

```python
from ltr8.uuid import UuidSyntaxError

try:
    STANDARD.read("{017f22e2-79b0-7cc3-98c4-dc0c0c07398f}")
except UuidSyntaxError as error:
    error.reason  # 'DIGIT'
    error.index  # 0
    str(error)  # 'no hexadecimal digit at index 0'
```

Beside the read are one whose name begins `try_`, for a caller who wants no exception, and one that
answers whether:

```python
STANDARD.try_read("017f22e2-79b0")  # None
STANDARD.try_read("017f22e2-79b0-7cc3-98c4-dc0c0c07398f") == value  # True
STANDARD.is_valid("urn:uuid:017f22e2-79b0-7cc3-98c4-dc0c0c07398f")  # False
STANDARD.read(b"017f22e2-79b0-7cc3-98c4-dc0c0c07398f") == value  # True
```

A format of options admits the UUIDs of some variants and versions, reads and writes those alone,
and refuses the rest, naming the option:

```python
from ltr8.uuid import NIL, UuidConstraintError

fmt = UuidFormat(variants=["IETF"], versions=[4, 7])
fmt.read("017f22e2-79b0-7cc3-98c4-dc0c0c07398f") == value  # True
fmt.is_valid("c232ab00-9414-11ec-b3c8-9f6bdeced846")  # False
fmt.is_writable(NIL)  # False

try:
    fmt.write(NIL)
except UuidConstraintError as error:
    error.constraint  # 'VARIANTS'
```

## The forms

A format reads and writes one form of the text, which its option `form` names: `'hyphenated'`, the
36 characters of the RFC, where it is not given; `'compact'`, the 32 digits with no hyphen; or
`'braced'`, the 36 characters inside `{` and `}`. Each reads a digit in either case and writes
lower case. `UuidFormat.COMPACT` and `UuidFormat.BRACED` are the formats of each with no other
option, beside `STANDARD`, and `fmt.form` answers the form in force:

```python
COMPACT = UuidFormat.COMPACT
BRACED = UuidFormat.BRACED
COMPACT.read("017F22E279B07CC398C4DC0C0C07398F") == value  # True
COMPACT.write(value)  # '017f22e279b07cc398c4dc0c0c07398f'
BRACED.read("{017f22e2-79b0-7cc3-98c4-dc0c0c07398f}") == value  # True
BRACED.write(value)  # '{017f22e2-79b0-7cc3-98c4-dc0c0c07398f}'
UuidFormat(form="braced", versions=[7]).form  # 'braced'
str(BRACED.read(BRACED.write(value)))  # '017f22e2-79b0-7cc3-98c4-dc0c0c07398f'
```

A format reads its own form alone, and refuses each other as any text out of place is refused:

```python
def refusal(fmt, text):
    try:
        fmt.read(text)
    except UuidSyntaxError as error:
        return error.reason, error.index, str(error)


refusal(STANDARD, "017f22e279b07cc398c4dc0c0c07398f")  # ('SEPARATOR', 8, 'no hyphen at index 8')
refusal(COMPACT, "017f22e2-79b0-7cc3-98c4-dc0c0c07398f")[:2]  # ('DIGIT', 8)
refusal(BRACED, "017f22e2-79b0-7cc3-98c4-dc0c0c07398f")[2]  # 'no opening brace at index 0'
refusal(BRACED, "{017f22e2-79b0-7cc3-98c4-dc0c0c07398f")[:2]  # ('LENGTH', 37)
refusal(BRACED, "{017f22e2-79b0-7cc3-98c4-dc0c0c07398f0}")[:2]  # ('SEPARATOR', 37)
```

A brace missing at the end is refused for the length, at 37, as any shorter text whose every
character is in place is; another character in its place is refused for the separator.

A form that is none of the three, the names in upper case among them, is a `ValueError` when the
format is made, and one that is no `str` a `TypeError`. The value read is the same `uuid.UUID`
under every form, and its own `str` is the standard library's, the hyphenated text.

## The public surface

Everything is in `ltr8.uuid`. A UUID is a `uuid.UUID`, and a text is a `str` or its octets,
`Octets`: `bytes`, a `bytearray` or a `memoryview`.

| Task                                               | Name                                                           |
| -------------------------------------------------- | -------------------------------------------------------------- |
| The format of a form, some variants and versions   | `UuidFormat(form=…, variants=…, versions=…, read_refusal=…, write_refusal=…)`; `form`, `variants`, `versions` |
| The formats of no option but the form              | `UuidFormat.STANDARD`, equal to `UuidFormat()`; `UuidFormat.COMPACT`, `UuidFormat.BRACED` |
| The three forms                                    | `Form`: `'hyphenated'`, `'compact'`, `'braced'`                |
| Read a UUID, and raise a refusal                   | `fmt.read(text, /, pos=0, endpos=sys.maxsize)`                 |
| Read it, with `None` in place of a refusal         | `fmt.try_read`                                                 |
| Read its two halves into a value of your own       | `fmt.read_value(text, value, /, pos=0, endpos=sys.maxsize)`, `fmt.try_read_value` |
| Read the text as it was given, judged as a UUID    | `fmt.read_str`, `fmt.try_read_str`                             |
| Whether a text is a UUID the format reads          | `fmt.is_valid`                                                 |
| Write a UUID, in the form, in lower case           | `fmt.write(value)`, a `str`                                    |
| Write the UUID of two halves                       | `fmt.write_value(most, least)`, a `str`                        |
| Write a text as it is given, where it is read      | `fmt.write_str(text)`                                          |
| Whether a write would write                        | `fmt.is_writable(value)`, `fmt.is_writable_value(most, least)`, `fmt.is_writable_str(text)` |
| A refusal of your own                              | `UuidFormat.ReadRefusal`, `UuidFormat.WriteRefusal`; the library's are `UuidFormat.DEFAULT_READ_REFUSAL` and `UuidFormat.DEFAULT_WRITE_REFUSAL` |
| The variant                                        | `uuid_variant(value)`, a `Variant`                             |
| The timestamp field as the RFC lays it out         | `uuid_timestamp_field(value)`, an `int` or `None`              |
| The time, in whole milliseconds from 1970          | `uuid_unix_millis(value)`, an `int` or `None`                  |
| The time, exactly, in nanoseconds from 1970        | `uuid_unix_nanos(value)`, an `int` or `None`                   |
| The all-zero and the all-one UUIDs                 | `NIL`, `MAX`                                                   |
| A refusal of a text, and of a UUID                 | `UuidSyntaxError`: `reason`, `index`; `UuidConstraintError`: `constraint`; each a `UuidParserError` |
| The types of those names, to annotate with         | `Reason`, `Constraint`, `Variant`, `Form`, `Octets`            |

What the standard library answers rightly, and this library adds nothing to:

| Task                                          | Name                                                       |
| --------------------------------------------- | ---------------------------------------------------------- |
| The text, in lower case                       | `str(value)`, the hyphenated text, which `STANDARD.write` writes, under every form |
| The 16 octets, and a UUID from them           | `value.bytes`, `uuid.UUID(bytes=octets)`, which refuses 15 and 17 |
| The version, 0 to 15, in the IETF variant     | `value.version`, `None` in any other variant               |
| The order, by the octets as unsigned numbers  | `<` and `sorted`                                           |
| Equality                                      | `==`, `hash`                                               |

A format is immutable, hashable and equal to another of the same options and refusals, and it
pickles where its refusals do; the library's do. Make one, keep it, and share it between threads.
Every option is passed by keyword, and a format made again from its `form`, `variants` and
`versions` is equal to it.

### The calls of 1.0.0, and those that take their place

| 1.0.0                                      | Now                                                          |
| ------------------------------------------ | ------------------------------------------------------------ |
| `parse_uuid(text, pos, endpos)`            | `UuidFormat.STANDARD.read(text, pos, endpos)`                |
| `try_parse_uuid`, `is_valid_uuid`          | `STANDARD.try_read`, `STANDARD.is_valid`                     |
| `UuidParser(variants=..., versions=...)`   | `UuidFormat(variants=..., versions=...)`                     |
| `parser.parse`, `try_parse`, `is_valid`    | `fmt.read`, `try_read`, `is_valid`                           |
| `parser.variants`, `parser.versions`       | `fmt.variants`, `fmt.versions`, unchanged                    |
| `str(value)`                               | unchanged; `fmt.write(value)` refuses what the options refuse |
| a `bytes` or a `bytearray`, a `TypeError`  | read as the text's ASCII, an index counting octets           |
| `UuidConstraintError.args`, `("the variant is not one the parser admits", "VARIANTS")` | `("the variant is not one the format admits", "VARIANTS")`, and so for `versions`; `constraint` unchanged |

## A value of your own, and a refusal of your own

A read hands the two halves of a UUID to a function of yours, `most` the first 8 octets and
`least` the last 8, each an `int` from 0 to 2\*\*64 - 1, so that no `uuid.UUID` is made. It is
called once, after the text is judged, and never for a text refused. `write_value` takes the same
two halves back:

```python
text = "017f22e2-79b0-7cc3-98c4-dc0c0c07398f"
pair = STANDARD.read_value(text, lambda most, least: (most, least))
pair  # (107843272179743939, 11008165333499853199)
STANDARD.write_value(*pair)  # '017f22e2-79b0-7cc3-98c4-dc0c0c07398f'
```

A format made with a `read_refusal` or a `write_refusal` of yours raises what its methods answer, in
place of the library's errors. Each method answers an exception, and is called only where a read or
a write refuses, never by a quiet read or a check. A read refusal's are handed the very text it was
given, the range read and the format; a write refusal's the text it would have written, or the text
given to `write_str`. Each `constraint` is handed the variant and the four version bits found as
well, which the library's own refusal does not hold. Unlike the library's errors, yours may quote
the text:

```python
class Quoting:
    def syntax(self, text, pos, endpos, fmt, reason, index):
        return ValueError(f"{text[pos:endpos]!r} is no UUID: {reason} at {index}")

    def constraint(self, text, pos, endpos, fmt, constraint, variant, version):
        return ValueError(f"{text[pos:endpos]!r} is of {variant}, version bits {version}")


quoting = UuidFormat(versions=[4], read_refusal=Quoting())
try:
    quoting.read("c232ab00-9414-11ec-b3c8-9f6bdeced846")
except ValueError as error:
    str(error)  # "'c232ab00-9414-11ec-b3c8-9f6bdeced846' is of IETF, version bits 1"
```

## Rules a newcomer meets

- **The text is exactly of its form's length**: 36 characters of the hyphenated form, groups of 8,
  4, 4, 4 and 12 hexadecimal digits separated by single hyphens; 32 of the compact, the digits
  alone; and 38 of the braced, the 36 inside `{` and `}`. The digits are in either case. A digit is
  ASCII `0` to `9`, `a` to `f` or `A` to `F`: a digit of another script, which `int(text, 16)`
  takes, is refused, and so are the sign, the `_`, the space and the `0x` it takes. A space before
  or after, or a newline after, is refused.
- **The characters are judged before the length**, from the first, and a text is refused at the
  first one out of place. So under the hyphenated form `1-2-3-4-5` is refused for a digit at index
  1, and a text that begins with a brace or with `urn:uuid:` for a digit at index 0. A hyphen or a
  brace where a digit belongs is refused for the digit, `DIGIT`. Anything but the form's own
  character where a digit does not belong is refused for the separator, `SEPARATOR`: other than a
  hyphen at 8, 13, 18 or 23 of the hyphenated form, and other than `{` at 0, a hyphen at 9, 14, 19
  or 24, or `}` at 37 of the braced. Every place of the compact form holds a digit, and it never
  refuses for the separator. The length is the last reason, `LENGTH`, and its index is where a
  shorter text ends, or the form's length, 36, 32 or 38, of a longer one. So a braced text whose
  closing brace is missing is refused for `LENGTH` at 37. Every character before an index is
  ASCII.
- **The reasons are three**: `DIGIT`, `SEPARATOR` and `LENGTH`. A constraint is the name of its
  option in upper case: `VARIANTS` or `VERSIONS`. The reason, the index and the constraint are the
  same in every port, and a message is this port's own. A minor version may add a reason or a
  constraint; a caller that matches every one keeps a default arm.
- **A text is a `str` or its octets**: `bytes`, a `bytearray` or a `memoryview` of bytes, read in
  place as ASCII. An index counts the code points of a `str` and the octets of octets. Each octet is
  judged alone, and one beyond ASCII is never a digit, a hyphen nor a brace, whether it begins a
  character of UTF-8, continues one or does neither. A text that holds a lone surrogate is refused,
  as any other character that is no digit is. Another type is a `TypeError`. A released
  `memoryview` is the host's `ValueError`, from a quiet read and a check too: a caller's fault, as
  a wrong type is, and no refusal.
- **What a text is, is told by its own type**, and not by what its `__class__` claims. A subclass of
  `str`, `bytes` or `bytearray` is read as the built-in it is, through `str`'s own methods or the
  built-in's own buffer, and none of its methods is called: from Python 3.12 a class may give
  `memoryview` a buffer of its own by `__buffer__`, and a read takes `bytes.__buffer__` or
  `bytearray.__buffer__` in its place. The one exception is `__release_buffer__`, which the host
  itself calls on a subclass from Python 3.12 when a read lets its octets go. It cannot change the
  octets read, and what it raises the host passes to `sys.unraisablehook`, and the read answers as
  it would.
- **A read takes a part of a larger text**, by `pos` and `endpos`, as `re.Pattern.match` does, but
  that an index too large to hold is held to the text, where `re` raises an `OverflowError`. It
  copies none of the rest and looks at no more of it than the form's length. The whole part has to
  be a UUID, and an index counts from the start of the text, under every form:

  ```python
  document = "id=017f22e2-79b0-7cc3-98c4-dc0c0c07398f;"
  STANDARD.read(document, 3, 39) == value  # True
  STANDARD.try_read(document, 3)  # None
  STANDARD.read_str(document.encode(), 3, 39)  # '017f22e2-79b0-7cc3-98c4-dc0c0c07398f'
  ```

- **A list of options admits what it holds.** `None` is an option that is not set, and admits every
  UUID. An empty list admits none, so it is refused, as is `versions` beside `variants` that lack
  `'IETF'`, the one variant that has a version. A list that names a thing twice admits what it
  admits named once. A variant that is no variant, or a version that is not from 0 to 15, is a
  `ValueError`, and a value of another type, a `bool` among them, is a `TypeError`:

  ```python
  UuidFormat(variants=["IETF", "IETF"]) == UuidFormat(variants=["IETF"])  # True
  UuidFormat(versions=range(16)).versions == frozenset(range(16))  # True
  ```

- **The version is answered in the IETF variant alone**, as it is, 0 to 15, also where the RFC gives
  it no meaning. The Nil and the Max UUIDs have none. A format's `versions` refuses a UUID of
  another variant, since it has no version.
- **The time is answered for versions 1, 6 and 7 of the IETF variant**, and for no other version
  and no other variant. It is read as UTC. Version 7 is read to the millisecond, whatever the bits
  after its version hold. A version 1 or 6 counts in 100 nanoseconds from 1582-10-15, finer than a
  millisecond, so its milliseconds are rounded toward the past. The exact time is an `int` of
  nanoseconds, which is negative before 1970 and goes past 64 bits for a version 7. A `datetime`
  holds neither: it keeps six places of a second and ends in the year 9999.

  ```python
  from ltr8.uuid import uuid_timestamp_field, uuid_unix_nanos

  version_1 = STANDARD.read("c232ab00-9414-11ec-b3c8-9f6bdeced846")
  uuid_timestamp_field(version_1)  # 138648505420000000
  uuid_unix_nanos(version_1)  # 1645557742000000000
  uuid_unix_millis(NIL)  # None
  ```

- **`uuid_variant` stands beside the host's `value.variant`**, which answers the strings RFC 4122
  named, such as `'specified in RFC 4122'`, and not the four of RFC 9562 that the suite and every
  port state.
- **`uuid.UUID.time` is no answer for the time**: it is a number in every variant and version. Use
  `uuid_timestamp_field`.
- **A write gives the one text of a UUID in the format's form**, in lower case, under every option,
  and the same format reads it back to an equal UUID. It refuses a UUID its options refuse, naming
  the option as a read of that text would, `variants` first, and writes nothing. Every 128 bits have
  a text in every form, so nothing else is refused. `write_str` answers a text as it is given, its
  digits in their case, where `read_str` reads it, and refuses it as the read does. No form but the
  three is written or read: no `urn:uuid:`. `str(value)` is the standard library's, the hyphenated
  text, and judged by no option and no form.
- **A refusal holds nothing of the text.** The library's message states the reason, the index and,
  for `LENGTH`, the length, in code points of a `str` and octets of octets, and no character of the
  text or of the UUID: it is safe to log, and so is the error. `UuidSyntaxError` has `reason` and
  `index`, and `UuidConstraintError` has `constraint`; neither has a cause. A caller who shows its
  text quotes it itself. The traceback of an error that was caught holds the text, as any
  exception's does: a caller who keeps errors drops that with `error.with_traceback(None)`.
- **An argument of the wrong type is a `TypeError`**, also from a read whose name begins `try_`
  and from a check. A half of a UUID outside 0 to 2\*\*64 - 1 is a `ValueError` of `write_value`,
  and `is_writable_value` answers `False` of it.
- **A UUID is judged by the 128 bits it holds**, made a plain `int`. `uuid.UUID(int=x)` keeps the
  caller's `x` itself, and a subclass of `uuid.UUID` may override `int`, `hex` or `__str__`: no
  method of either is called by a write, a check or a function of the value. Bits set outside 0 to
  2\*\*128 - 1, which only a caller past the constructor can set, are a `ValueError` of `write` and
  of each function of the value, and `is_writable` answers `False` of them. Bits that are no `int`,
  or none at all, as of a UUID made past its constructor with none set, are a `TypeError` of each.
- **No option limits the length of a text.** The form bounds it at 36, 32 or 38 characters, and a
  longer text is refused for `LENGTH` at that index without the character there being read.

## Conformance

The tests read the project's conformance suite at the hub commit that `SUITE_PIN` names: 5,061
cases of 44 files, written to version 3 of the case format, of its three formats, `uuid`,
`uuid-compact` and `uuid-braced`. The port lacks no capability, and runs every case: the 494 of
octets, the 8 of a lone surrogate, which a `str` holds, and the 552 that write a value, 456 of them
under options and 288 refused. A case of `uuid` is asked of the format of no form, and one of
`uuid-compact` or `uuid-braced` of the format made with the form `'compact'` or `'braced'`. Each
case is asked of the format made of its options, or of none and of `STANDARD`, `COMPACT` or
`BRACED` where it has none, and of one made with the reader's own
refusals, through every read: to a UUID, through a value function of its halves, and of the text
as given; of the read that answers `None`, of the check, of a range of a larger text, of the text's
UTF-8 as octets, of the write of the text as given, and of every write and its check. A refusal is
compared exactly, its kind, its reason or constraint and its index, and holds nothing of the text.
The variant and the version a refusal for an option is handed are held to the value's digits. A
wrong answer planted in a copy of the cases, or in the library, is shown to fail the reader.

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

This port was written from the hub's documents, its conformance suite and RFC 9562. Like every
port of the project, it knows nothing of TSON and is useful without it.

## Licence

Copyright (c) 2026, [Litterat Pty Ltd](https://litterat.io).

Apache License 2.0; see [LICENSE](https://github.com/ltr8-io/ltr8-uuid-python/blob/main/LICENSE).
