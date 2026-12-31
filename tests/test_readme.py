"""
The README's examples, run as they are written. In one, an expression with a comment after it has
the value whose ``repr`` the comment is.
"""

import ast
import re
from pathlib import Path
from typing import Any

import ltr8.uuid as library

README = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
# A block within a list is indented, and so is its fence.
_BLOCK = re.compile(r"^( *)```python\n(.*?)^\1```$", re.MULTILINE | re.DOTALL)
_STATED = re.compile(r"  # (.*)$")


class _Stated(ast.NodeTransformer):
    """Passes each expression that has a comment to ``check``, with the comment."""

    def __init__(self, lines: list[str]) -> None:
        self._lines = lines
        self.count = 0

    def visit_Expr(self, node: ast.Expr) -> ast.AST:
        assert node.end_lineno is not None
        comment = _STATED.search(self._lines[node.end_lineno - 1])
        if comment is None:
            return node
        self.count += 1
        arguments = [node.value, ast.Constant(comment[1])]
        return ast.Expr(ast.Call(ast.Name("check", ast.Load()), arguments, []))


def test_the_examples_answer_as_written() -> None:
    ran: list[str] = []

    def check(value: object, stated: str) -> None:
        assert repr(value) == stated
        ran.append(stated)

    # One after another, as a reader meets them, so a later one uses the names of an earlier.
    names: dict[str, Any] = {"check": check}
    blocks = _BLOCK.findall(README)
    assert len(blocks) == README.count("```python") == 11
    written = 0
    for indent, block in blocks:
        source = "".join(line.removeprefix(indent) for line in block.splitlines(keepends=True))
        transformer = _Stated(source.splitlines())
        tree = ast.fix_missing_locations(transformer.visit(ast.parse(source)))
        exec(compile(tree, "README.md", "exec"), names)
        # A comment after anything but an expression would not be checked.
        assert transformer.count == len(re.findall(_STATED.pattern, source, re.MULTILINE))
        written += transformer.count
    # Every check written ran: one in an ``except`` that is never entered would not.
    assert len(ran) == written == 37


def test_names_every_public_name_and_the_conformance_counts() -> None:
    for name in library.__all__:
        assert f"`{name}" in README, name
    for name in ("read", "try_read", "read_value", "read_str", "is_valid", "write", "write_value"):
        assert f"`fmt.{name}" in README, name
    prose = " ".join(README.split())
    assert "5,061 cases of 44 files, written to version 3 of the case format" in prose
    assert "the 494 of octets, the 8 of a lone surrogate" in prose
    assert "the 552 that write a value, 456 of them under options and 288 refused" in prose
