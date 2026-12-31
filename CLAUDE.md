# ltr8-uuid — UUIDs, RFC 9562

A Python library, `ltr8.uuid`. It depends on nothing, and needs no ltr8-unicode-units: a `str` is
code points, octets are counted as octets, and no message quotes. Every module but `__init__.py` is
private:

| File | What it holds |
|---|---|
| `_read.py` | The three forms of a text, each a `Shape`: its length, its places that hold no digit, a regular expression of it, of a `str` and of octets, the 128 bits of a text in the form, and the form's text of 128 bits; the range that `pos` and `endpos` give; the view of octets; and why a text is not of a form, found by a walk of at most the form's length of characters or octets, for a refusal alone |
| `_format.py` | `UuidFormat`: its options, the form among them, its reads and writes, the protocols of a caller's refusal, and the library's own refusals and their messages |
| `_inspect.py` | The 128 bits a `uuid.UUID` holds, read from the host's slot and made a plain `int`; the variant, and the timestamp field, the exact time and the milliseconds of versions 1, 6 and 7 |
| `_errors.py`, `_constants.py` | The refusals and the types of their values; `NIL` and `MAX` |

**The value is the standard library's `uuid.UUID`, and the port defines no type for one.** A format
reads the text itself, strictly, since `uuid.UUID(text)` takes braces, `urn:uuid:`, no hyphens,
hyphens anywhere, `0x` and `_`. It answers the variant and the time itself, since the host's
`variant` answers strings of its own, not the four names of the suite, and its `time` is a number in
every variant and version. A format reads and writes one of three forms, `'hyphenated'`, `'compact'`
and `'braced'`, which its option `form` names; the value and its own `str` are the host's under
each. Where the host answers rightly the port adds no name, and a test holds the answer: the text,
the 16 octets, the version, the order, equality. A format's write spells the text from the 128 bits
itself. Every write, check and function of the value reads the bits from the host's own slot,
`UUID.__dict__["int"]`, and makes them a plain `int` by `int.__index__`: `uuid.UUID(int=x)` keeps
the caller's `x` as it is, and a subclass of `uuid.UUID` may override `int`, so no `__format__`,
shift, mask or property of the caller's is called. Bits outside 0 to 2\*\*128 - 1 are refused as a
half out of range is. A type is told by `type()`, never by `isinstance`, which asks an object's
`__class__`. Octets of a subclass are read through `bytes.__buffer__` or `bytearray.__buffer__` from
Python 3.12, where `memoryview` would call the subclass's own. The hyphenated text written is the
one `str(value)` answers of a plain UUID, and the compact the one `value.hex` answers. `re` is the
engine of the read, with every digit written as `[0-9A-Fa-f]`. No `int(text, 16)` or `UUID(text)`
judges a text: `int` is called on one already judged, to make the value.

`README.md` is the account a consumer reads. Outstanding work is the hub's issues, and this
repository keeps no list of its own.

This repository is the Python port of the ltr8-uuid project, one library in several languages,
managed from its hub, `../ltr8-uuid` ([ltr8-io/ltr8-uuid](https://github.com/ltr8-io/ltr8-uuid)),
whose `CLAUDE.md` describes the flow across repositories. The hub holds what every port shares:

- the issues, for every port: this repository takes none;
- `conformance/cases/`, the conformance suite, whose `README.md` is the contract of what every port
  answers. The tests here read it at the hub commit `SUITE_PIN` names, written to version 3 of the
  case format;
- `docs/surface.md`, each public name in each language, and `docs/answers.md`, the answers a port
  could give differently, which each rule below names;
- `docs/differences.md`, the differences between ports that are deliberate. This port lacks no
  capability of the suite, and has no difference that changes an answer;
- `docs/releasing.md`, the rules every release keeps.

Three of the project's rules bear on every change here:

- **No port is the reference.** RFC 9562 is, and the hub's contract. What another port answers
  settles nothing.
- **A change starts from an issue at the hub**, which a commit and a pull request name as
  `Refs ltr8-io/ltr8-uuid#N` and never close. Issues are off in this repository, and third parties
  cannot open pull requests here (`CONTRIBUTING.md`).
- **The ports agree on `MAJOR.MINOR`, and the patch is this port's own.** A minor or major
  version is released in every port together, on the owner's word, and this port with nothing to
  change still releases the number. A patch is this port's alone: a fix to a defect against the
  suite, to the cost or to the build, or packaging Python alone needs. It changes no surface and
  no answer the suite asks for, and moves no other port's number. A prerelease is this port's own
  and claims no alignment.

## Provenance

Written from the hub's documents, its conformance suite and RFC 9562. The format keeps the rules
every ltr8 library's format keeps, and the Java's and the TypeScript's formats were read as worked
readings of them; no answer was taken from either. Nothing was imported. The tests that are not the
suite's are this port's own, and so is the second reading that `tests/test_differential.py` holds
the library to.

## Build

**This list is the CI job, in order** (`.github/workflows/ci.yml`).

```bash
python -m pip install --upgrade pip  # a dependency group needs pip 25.1 or later
python -m pip install --group dev
ruff check
ruff format --check
mypy                                 # --strict, over src and tests
scripts/fetch-suite.sh               # the conformance suite, into .suite/, at SUITE_PIN
pytest
python -m build
twine check --strict dist/*
scripts/smoke.sh                     # installs the wheel into a fresh environment, imports it
```

CI runs the job on Python 3.11.0, the oldest `pyproject.toml` admits, on `ubuntu-24.04`, since
`actions/setup-python` has no 3.11 before 3.11.15 for `ubuntu-26.04`, and on the newest released
line, 3.15, on `ubuntu-26.04`. The job is named `Python 3.11`, as `main`'s protection asks. CPython
3.11.0 to 3.11.4 has a fault in `re` that a pattern may meet.

- The tests run against `src/`, with nothing installed. `scripts/smoke.sh` takes the one wheel in
  `dist/`, so `dist/` holds only what the build just left there.
- `scripts/fetch-suite.sh` takes the suite from the sibling checkout `../ltr8-uuid` where that holds
  the commit, and otherwise from GitHub, with no token. A suite that is not fetched, or is of
  another commit, fails the tests and is never skipped.
- `LTR8_HUB_UUID` names another directory of the hub's suite to read the cases of. A git checkout of
  the hub is held by its own commit: its `HEAD` must be `SUITE_PIN`, nothing under its
  `conformance/` may differ from that commit, each file compared with the commit's blob so that no
  index flag or ignore hides a change, and a `PIN` in it is not read. Any other directory is held by
  its `PIN`, as `.suite/` is. To try a change to the suite before the pin moves, commit it in a
  clone of the hub, set `SUITE_PIN` to that commit in the working tree alone, uncommitted, and name
  the clone. With it, the hub's `ltr8cases.py plant` shows that the reader finds a fault: give
  `--out` a directory `conformance/cases` within one that holds a `PIN` of the pin, and name that
  directory.

## Shipping a change

Every change reaches `main` through a pull request, prose included.

1. The change serves an issue at the hub, unless it is of prose alone. It is made on a branch from
   an up-to-date `main`.
2. A fix starts from its test, seen to fail without it.
3. The whole of Build passes on Python 3.11 and on 3.15, each in an environment of its own.
4. `README.md` and the Invariants below are true of the branch, and `CHANGELOG.md` has what a user
   sees, under `## Unreleased`.
5. Each commit and the pull request name the issue as `Refs ltr8-io/ltr8-uuid#N`, never with a
   closing keyword.
6. A CI result is believed only once its run is matched to the head commit by its SHA
   (`gh run list --commit <sha>`).
7. A pull request of code is read by someone who did not write it. The manager merges it, with a
   merge commit, and deletes its branch.

## Releasing

A version published on PyPI is permanent, and no version is set anywhere until the owner has
agreed it. `pyproject.toml` holds the next development version, `1.0.1.dev0`, and no
`Private :: Do Not Upload` classifier.

1. Before the first tag, the owner makes the environment `pypi` in this repository, with themselves
   as required reviewer and the tags `v*` alone admitted, and a pending trusted publisher on PyPI:
   owner `ltr8-io`, repository `ltr8-uuid-python`, workflow `release.yml`, environment `pypi`.
   Without the environment the workflow would wait for nobody.
2. A pull request sets `version`, in PEP 440's spelling, gives the changelog's section its version
   and day, `## <version> - <YYYY-MM-DD>`. On the owner's word, once CI is green for its merge
   commit on `main`, matched by SHA, that commit is tagged `v<version>`.
3. The tag runs `.github/workflows/release.yml`. It refuses a tag that is not the version or is not
   on `main`, runs the CI job on Python 3.11, and waits at the environment for the owner, whose
   approval publishes.
4. A pull request sets `version` to the next development version.

## Conventions

- Python 3.11, and no runtime dependency. The dev tools are the `dev` dependency group, each pinned
  exactly.
- `ltr8` is a namespace package, with no `src/ltr8/__init__.py`.
- **A comment says why, never what.** Present tense, current contract. The public surface is the one
  place a docstring says what.
- A behaviour is pinned by a test that asserts results exactly.
- No control character, bidirectional control or lone surrogate in source or tests, nor a character
  beyond ASCII: an escape, written `\U000000e9` and not `é`.
- An internal contradiction is an explicit `raise AssertionError(...)`, never an `assert` statement
  in `src/`, which `python -O` strips.
- 100 columns, prose and code, tables and URLs excepted. `ruff format` wraps no comment.

## Invariants

Each is easy to break silently; the test that holds it is named.

- **Every case of the suite is asked, and passes**: 5,061 at the pin, of version 3 of the case
  format and of its three formats, `uuid`, `uuid-compact` and `uuid-braced`, every one run and none
  skipped: the 494 of `octets`, the 8 of `lone_surrogates`, the 456 of `write_options` and the 288
  of `write_reasons`. A case of `uuid` is asked of the format of no form, and of `STANDARD`; one of
  `uuid-compact` or `uuid-braced` of the format made with the form `'compact'` or `'braced'`, and of
  `UuidFormat.COMPACT` or `UuidFormat.BRACED`. The suite's reader
  is `tests/hub/`, the same bytes in every Python port, kept at ltr8-datetime-python, and
  `tests/hub_adapter.py` is this port's adapter of it, the one file that names the library. The
  count of each file and each capability is asserted, and the capabilities, the README's tables
  and its own sections are held to the adapter's listing both ways
  (`test_hub_suite.py::test_the_suite_passes`). Each case is asked of every read of the format made
  of its options, or of none and of `STANDARD` where it has none, and of one made with the
  reader's caller refusals, in each form of a text and of octets, of every write and every check,
  and each figure of the run is the adapter's exactly, and held to a count of the case files
  (`::test_the_figures_are_counted_from_the_cases`). A case is never changed to fit the port. A
  refusal is compared exactly, its kind, its reason or constraint and its index, of a read and of a
  write, and holds nothing of the caller's text, its surroundings in a range, or its octets. The
  text is also read again with each digit and letter moved to the next of its kind, and a refusal
  that is the same holds the same words.
  The variant and the four version bits a refusal for an option carries are the adapter's
  `case_figures`, made of the value's digits, and the reader holds them on every read and write of
  each case and on what its caller refusals are handed. The adapter's own questions hold the host's
  order of UUIDs to their octets. The run's notes list first, under `NOT HELD:`, what the adapter
  claims and no reader can hold: the sections The format, The options, The reasons, Disputed cases
  and The tools, stated as asking a port nothing more than the cases do; and the whole text named
  as the part a refusal must not hold, and the reads in which moving it changes the refusal.
- **A suite that is not fetched, or is of another commit, fails** and never skips
  (`::test_a_checkout_at_another_commit_or_none_is_a_fault` and
  `::test_the_environment_names_a_checkout_held_to_the_pin`). Each plant the hub's tool makes, and
  each table of the README planted, fails the reader alone by the hold it names
  (`::test_each_plant_of_the_hub_fails_by_its_hold`,
  `::test_each_table_of_the_readme_is_held_both_ways`). So does an answer planted in the library:
  each entry point answered wrong, or left out, fails the first case that asks it
  (`::test_each_entry_planted_wrong_fails`, `::test_each_entry_left_out_fails`).
- **The suite's reader passes over nothing it does not know**: `tests/hub/test_reader.py` runs it
  over a made-up library and hub (`tests/hub/made_up.py`), each of whose plants fails by the hold
  that catches it. The reader knows nothing of UUIDs, so that another port can take it.
- **No test is skipped**: a skip would pass where the suite is not fetched (`tests/conftest.py`,
  `tests/hub/test_reader.py::test_no_test_is_skipped`).
- **The characters are judged before the length**, and a text is refused at the first one out of
  place (`test_reads.py::test_refuses_at_the_first_character_out_of_place`). `docs/answers.md`, A
  refusal.
- **A digit is one of ASCII's 22, and a hyphen is `-` alone**, in every place of every code point
  there is (`test_reads.py::test_a_digit_is_one_of_ascii_in_every_script`, and of the two other
  forms `test_forms.py::test_a_digit_is_one_of_ascii_in_every_script`). `\d`, `str.isdigit` and
  `int(text, 16)` take the digits of every script, and the suite would not show it; nor is a sign,
  an `_`, a space or `0x`, which `int(text, 16)` takes, read under any form
  (`test_forms.py::test_no_sign_underscore_space_prefix_or_digit_of_another_script_is_read`).
- **A read looks at the form's length at most, 36, 32 or 38 characters, and copies none of the
  rest** (`test_reads.py::test_looks_at_36_characters_and_no_more_of_a_text_it_refuses`,
  `::test_costs_the_same_in_a_very_large_text`, `test_ranges.py::test_copies_nothing_of_the_rest`,
  and for the two other forms
  `test_forms.py::test_looks_at_the_forms_length_and_no_more_of_a_text_it_refuses`,
  `::test_costs_the_same_in_a_very_large_text`, `::test_copies_nothing_of_the_rest`). A refusal
  costs the same for a text of ten million characters as for one of forty, and for a hundred
  thousand or a million octets that are no UTF-8 as for 37
  (`test_format.py::test_octets_cost_the_same_however_many_are_refused`,
  `test_forms.py::test_octets_cost_the_same_however_many_are_refused`).
- **A form is the format's, and not the value's.** A format reads its own form alone and writes it
  in lower case; the format of no option is the hyphenated form's, equal to one made with it; a form
  that is none of the three is a `ValueError` at the making, and one that is no `str` a
  `TypeError`, judged as the plain `str` it is and held as the library's own; the value read and its
  `str` are the host's under every form; a ranged read's index, and what a caller's refusal is
  handed, are as of the hyphenated form, under each (`test_forms.py`). A compact or a braced read,
  check or write allocates no more than the hyphenated form's, but the two braces a braced write
  writes (`test_forms.py::test_a_form_allocates_no_more_than_the_hyphenated_form`).
- **A quiet read and a check make no exception and call no refusal**, and the reason and the index
  of a refusal are found only where a read refuses
  (`test_format.py::test_a_quiet_read_and_the_check_call_no_refusal_and_make_no_exception`).
- **Octets are read in place through one view of bytes**, released before a read returns, and no
  method of a subclass of the caller's is called: of octets, of a `str`, of a `uuid.UUID` written,
  of a half, a variant or a version
  (`test_format.py::test_octets_are_read_in_place_and_a_bytearray_is_let_go`,
  `::test_octets_of_a_subclass_are_read_through_the_buffer`,
  `::test_a_uuid_is_written_by_the_bits_it_holds_and_not_its_subclasss_methods`,
  `::test_halves_are_made_plain_ints_before_they_are_judged`,
  `test_options.py::test_a_name_and_a_version_are_made_plain_before_they_are_judged`). From
  Python 3.12 octets of a subclass are read through the built-in's buffer and not the subclass's
  `__buffer__`, and its `__release_buffer__` is the one method the host calls
  (`test_pretenders.py::test_octets_of_a_subclass_are_read_through_the_buffer_of_the_built_in`,
  `::test_a_subclass_own_buffer_would_read_other_octets`,
  `::test_a_subclass_release_of_its_buffer_is_the_one_method_the_host_calls`).
- **The bits a UUID holds are made a plain `int`** before a write, a check or a function of the
  value uses them, and bits outside 128 are a `ValueError`, and not writable
  (`test_format.py::test_the_bits_a_uuid_keeps_are_made_a_plain_int_before_they_are_used`,
  `::test_bits_outside_128_are_refused_as_a_half_out_of_range_is`,
  `::test_bits_that_are_no_int_are_a_type_error`).
- **A type is told by `type()`, never by `isinstance`**, so that an object whose `__class__` claims
  another type is taken for what it is (`test_pretenders.py`, a test for each type test).
- **An octet beyond ASCII is never a hyphen, a brace nor a digit**, 0xAD, a hyphen with its high
  bit set, among them
  (`test_reads.py::test_a_hyphen_with_its_high_bit_set_is_no_hyphen`,
  `::test_a_digit_with_its_high_bit_set_is_no_digit`).
- **Every public class reports `ltr8.uuid`**, the nested protocols among them
  (`test_surface.py::test_every_public_class_names_the_package_and_is_found_by_its_name`).
- **What a format writes, it reads back to an equal UUID, and what it refuses to write it refuses to
  read**, for the same constraint
  (`test_format.py::test_a_refused_write_answers_nothing_and_a_written_text_reads_back`).
- **A caller's refusal is handed what the protocols say**: a read's the very object given and the
  range, a write's a text and never the value, each `constraint` the variant and the four version
  bits found
  (`test_format.py::test_a_read_refusal_is_handed_the_very_text_the_range_the_format_and_why`,
  `::test_a_constraint_is_handed_the_variant_and_the_four_version_bits_found`).
- **`pos` and `endpos` are held to the text as `re` holds them**, but that an index too large to
  hold is held too, where `re` raises. An index counts from the start of the text, and what stands
  around a part changes no answer (`test_ranges.py`).
- **The reads agree with a second reading** that shares no code with them: the verdict and the
  octets by `bytes.fromhex`, the reason and the index by a walk of the template, and the variant,
  the version and the time by the digits of the text (`test_differential.py`).
- **A text is a `str` or octets**, and another type is a `TypeError` that says so, also from a
  read whose name begins `try_` (`test_reads.py::test_a_text_is_a_str_or_octets`). Each octet is
  judged alone (`::test_every_octet_beyond_ascii_is_neither_a_digit_nor_a_hyphen`).
- **The value is the standard library's**, and the library defines no type of a UUID
  (`test_surface.py::test_defines_no_type_of_a_uuid`). What the host answers is held, so that a
  Python that changes it is found: the text in lower case, the order by the octets as unsigned
  numbers, equality, the 16 octets, the refusal of 15 and of 17, the version in the IETF variant
  alone, and what it reads that the RFC does not (`test_host.py`).
- **The version is answered in the IETF variant alone**, as it is, 0 to 15, and a format's
  `versions` refuses another variant
  (`test_options.py::test_a_variant_that_has_no_version_is_refused_for_the_versions`).
  `docs/answers.md`, What the version is.
- **The time is answered for versions 1, 6 and 7 of the IETF variant, and for no other**
  (`test_inspect.py::test_no_variant_but_the_ietf_has_a_time` and
  `::test_other_versions_have_no_time`). Version 7 is read to the millisecond
  (`::test_version_7_is_read_to_the_millisecond_whatever_follows_its_version`). The fields of
  version 1 and 6 are laid out as the test vectors of Appendix A.1 and A.6 do, and not as the text
  of section 5.1 says of `time_high`
  (`::test_the_fields_of_version_1_and_6_are_laid_out_as_the_rfc_does`).
  `docs/answers.md`, Where RFC 9562 contradicts itself.
- **A time is exact, in an `int`, and its milliseconds are rounded toward the past**, before 1970
  too (`test_inspect.py::test_a_time_before_1970_is_rounded_toward_the_past` and
  `::test_the_ends_of_version_7s_time`). A `datetime` or a `float` would lose it.
- **A variant is the first digit of the fourth group**, `0` to `7` the first
  (`test_inspect.py::test_the_variant_is_the_first_digit_of_the_fourth_group`).
- **A format holds the library's own strings and plain `int`s**, and not the caller's objects
  (`test_options.py::test_holds_its_own_strings_and_ints`).
- **A list of options admits what it holds**: `None` is unset, an empty list and a list no UUID
  meets make no format, a thing named twice is named once, and a `bool` is no version
  (`test_options.py`).
- **A refusal holds nothing of the input.** A message is exactly the one stated: the reason, the
  index and, for `LENGTH`, the length, in code points of a `str` and octets of octets, with no
  character of the text, no name of one and no UUID, and no value of any length given as an option
  (`test_refusals.py::test_every_message_is_as_stated_over_a_range`,
  `::test_a_message_of_a_constraint_is_as_stated_and_holds_nothing_of_the_uuid`,
  `::test_no_message_quotes_a_run_of_the_text` and
  `test_options.py::test_a_value_of_any_size_is_refused_without_being_quoted`). No attribute holds
  the text or the UUID, and there is no cause or context (`::test_keeps_nothing_of_the_text`); the
  traceback of a caught error holds the text, as any exception's does
  (`::test_holds_the_text_by_its_traceback_alone`). A refusal pickles and copies whole, with what a
  caller added (`::test_pickles_and_copies_whole`). The library's own read and write refusals make
  the same error of any text they are handed
  (`test_format.py::test_the_librarys_refusals_hold_nothing_of_what_they_are_handed`). An exception
  that does not pickle breaks the pool of the process that raises it.
- **Every type hint of a public class and function resolves**
  (`test_surface.py::test_every_type_hint_resolves`). `__init__.py` names each class as of
  `ltr8.uuid`, and what reads the hints of a class looks for their names there. So no module has
  `from __future__ import annotations`, which would leave a hint as a name.
- **The wheel holds nothing outside `ltr8/uuid/`** (`scripts/smoke.sh`). An `ltr8/__init__.py`
  would hide `ltr8.iregex`.
- **The public surface is exactly what `test_surface.py` lists.** The least is public: a name can be
  added after 1.0.0 and not removed.
- **The README's examples answer as they are written**, and every check written is one that ran
  (`test_readme.py`).
- **A caller binds one read and one write of each type by shape alone**, `read` and `write` of a
  `uuid.UUID`, `read_str` and `write_str` of a `str`
  (`test_format.py::test_a_caller_binds_each_type_by_shape`).

## Its design in Python

These are this port's own choices, in Python's idiom.

- The value is `uuid.UUID`. The library returns the host's type from every read, and it is the type
  of `NIL` and `MAX`. It holds any 128 bits, so a write is asked of every value and loses nothing.
- A text is a `str`, or octets: `bytes`, a `bytearray` or a C-contiguous `memoryview` of bytes. An
  index, `pos` and `endpos` count code points of a `str` and octets of octets. The port asks the
  cases of `octets`, and the two cases of a lone surrogate.
- The format is the shape every Python port of the family keeps: its constructor is the builder,
  every option by keyword; `UuidFormat.STANDARD` the format of no option, and `UuidFormat.COMPACT`
  and `UuidFormat.BRACED` those of each other form; the bare `read` and
  `write` of the format's own type, the `uuid.UUID`; `read_str`, `write_str` of the text as given;
  `read_value` of a value function, and `write_value` of the parts it is handed; a `try_` beside
  each read, `is_valid`, and an `is_writable` beside each write; a write answers a `str`, and takes
  no sink; the nested `ReadRefusal` and `WriteRefusal` protocols, called by position.
- The parts of `read_value` and `write_value` are the two halves, `most` and `least`, each an `int`
  from 0 to 2\*\*64 - 1, the first octet the most significant. A half outside that range is a
  `ValueError` of `write_value`, and `is_writable_value` answers `False` of it.
- The text of a read, and the one argument of every other function, is passed by its place alone,
  so its name is no promise. `pos` and `endpos` are passed by place or by name, and every option by
  keyword.
- The reasons are the suite's strings, and a constraint is its option's name in upper case. A form
  is one of three strings a caller chooses, in lower case, as the values of an option are, where
  what the library gives back as data is in upper case: `'hyphenated'`, `'compact'` and `'braced'`,
  whose type is `Form`; `fmt.form` answers it. A name in upper case is no form.
- A read whose name begins `try_` answers None for every refusal, and only for a refusal: a wrong
  type still raises, and so does a value function that answers None. `is_valid` is true exactly
  where `try_read` answers a UUID. Neither makes an exception: a read answers the 128 bits or None,
  and only the read that raises walks the text for the reason and the index.
- A list option is unset where it is `None`. The form is a `str` whose default is `'hyphenated'`,
  and `None` is no form. A list of options may be any iterable of `str` or of `int`
  that is no `str` or `bytes`, and a format holds it as a `frozenset`, which `variants` and
  `versions` answer. A variant is made a plain `str` and a version a plain `int` before either is
  judged.
- A list that is wrong in its values is a `ValueError`, and one wrong in its types, a `bool`
  among them, is a `TypeError`.
- No read of the octets is public: `uuid.UUID(bytes=octets)` and `value.bytes` are the host's, and
  the host refuses 15 octets and 17.
- The port has no read that answers why a text is refused without raising it, and no judgement of
  the options apart from making a format, for the surface asks neither of Python. Whether a value
  breaks an option is `is_writable`, and which option is the `constraint` of its refused write.
