# SPDX-License-Identifier: Apache-2.0
"""Surgical YAML edits that never touch the lines they do not have to.

ruamel.yaml only locates nodes by line and column, and the edit itself is a text patch.
Reserializing a whole workflow rewrote unrelated lines (ADR 0002).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq

Path = Sequence[str | int]


class EditError(ValueError):
    """The requested edit cannot be applied safely."""


@dataclass(frozen=True)
class Document:
    """A YAML text plus its located tree."""

    text: str
    tree: Any  # ruamel round-trip nodes (CommentedMap / CommentedSeq / scalars)

    @classmethod
    def parse(cls, text: str) -> Document:
        """Parse *text*, keeping line and column of every node."""
        yaml = YAML(typ="rt")
        return cls(text=text, tree=yaml.load(text))

    def lines(self) -> list[str]:
        """Return the text split on newlines (the last item may be empty)."""
        return self.text.split("\n")


def _walk(tree: Any, path: Path) -> Any:
    node = tree
    for part in path:
        if isinstance(node, CommentedMap) and isinstance(part, str):
            if part not in node:
                raise EditError(f"missing key {part!r} in path {list(path)!r}")
            node = node[part]
        elif isinstance(node, CommentedSeq) and isinstance(part, int):
            if part >= len(node):
                raise EditError(f"index {part} out of range in path {list(path)!r}")
            node = node[part]
        else:
            raise EditError(f"cannot follow {part!r} in path {list(path)!r}")
    return node


def get(doc: Document, path: Path) -> Any:
    """Return the value at *path*."""
    return _walk(doc.tree, path)


def set_scalar(doc: Document, path: Path, value: str) -> Document:
    """Replace a plain or quoted scalar in place, keeping quotes and trailing comment."""
    if not path:
        raise EditError("empty path")
    parent = _walk(doc.tree, path[:-1])
    key = path[-1]
    if isinstance(parent, CommentedMap):
        line, col = parent.lc.value(key)
    elif isinstance(parent, CommentedSeq):
        line, col = parent.lc.item(key)
    else:
        raise EditError("parent is not a collection")
    old = parent[key]
    if not isinstance(old, str | int | float | bool) or isinstance(old, CommentedMap | CommentedSeq):
        raise EditError("target is not a scalar")
    lines = doc.lines()
    current = lines[line]
    tail = current[col:]
    old_text = str(old)
    for quote in ("'", '"', ""):
        token = f"{quote}{old_text}{quote}"
        if tail.startswith(token):
            new_tail = f"{quote}{value}{quote}" + tail[len(token) :]
            lines[line] = current[:col] + new_tail
            return Document.parse("\n".join(lines))
    raise EditError(f"scalar at line {line + 1} is not written on one line")


def insert_key(doc: Document, mapping_path: Path, key: str, value: str, *, before: str | None = None) -> Document:
    """Insert ``key: value`` into a block mapping, at the mapping's own indentation.

    *value* is written verbatim (already formatted YAML scalar). If *before* names an
    existing key, the new key goes just above it; otherwise it goes above the first key.
    """
    mapping = _walk(doc.tree, mapping_path)
    if not isinstance(mapping, CommentedMap) or not mapping:
        raise EditError("target is not a non-empty mapping")
    if key in mapping:
        raise EditError(f"key {key!r} already present")
    anchor = before if before is not None and before in mapping else next(iter(mapping))
    line, col = mapping.lc.key(anchor)
    lines = doc.lines()
    if lines[line][:col].strip() not in ("", "-"):
        raise EditError("flow-style mapping, refusing to patch")
    if lines[line][:col].strip() == "-":
        # The anchor is the first key of a sequence item ("- name: x"). Insert after it
        # instead, so the dash keeps belonging to the same item.
        line_after = line + 1
        lines.insert(line_after, " " * col + f"{key}: {value}")
    else:
        lines.insert(line, " " * col + f"{key}: {value}")
    return Document.parse("\n".join(lines))


def insert_block_before(doc: Document, mapping_path: Path, before: str, block: Sequence[str]) -> Document:
    """Insert *block* lines just above the key *before* of a block mapping.

    The first line is aligned on *before*'s column, the others keep their relative
    indentation: `["concurrency:", "  group: x"]` above `jobs:` adds a sibling key.

    Raises:
        EditError: When *before* is missing or sits in a flow mapping.
    """
    mapping = _walk(doc.tree, mapping_path)
    if not isinstance(mapping, CommentedMap) or before not in mapping:
        raise EditError(f"no key {before!r} to insert before")
    line, col = mapping.lc.key(before)
    lines = doc.lines()
    if lines[line][:col].strip():
        raise EditError("flow-style or sequence-item mapping, refusing to patch")
    # Keep the comment lines that introduce `before` attached to it.
    while line > 0 and lines[line - 1].strip().startswith("#") and lines[line - 1].startswith(" " * col + "#"):
        line -= 1
    lines[line:line] = [" " * col + b for b in block]
    return Document.parse("\n".join(lines))


def insert_after_key(doc: Document, mapping_path: Path, after: str, block: Sequence[str]) -> Document:
    """Insert *block* lines (relative indentation kept) just after the one-line ``after: x``.

    The block is aligned on the column of ``after``, so it becomes a sibling key of the
    same mapping, e.g. ``with:`` + ``  persist-credentials: false`` after ``uses:``.
    """
    mapping = _walk(doc.tree, mapping_path)
    if not isinstance(mapping, CommentedMap) or after not in mapping:
        raise EditError(f"no key {after!r} to insert after")
    line, col = mapping.lc.key(after)
    value = mapping[after]
    if isinstance(value, CommentedMap | CommentedSeq):
        raise EditError(f"{after!r} is not a one-line scalar")
    lines = doc.lines()
    # A block scalar (`|`, `>`) or a continued plain scalar spans several lines: refuse.
    nxt = lines[line + 1] if line + 1 < len(lines) else ""
    if nxt.strip() and len(nxt) - len(nxt.lstrip(" ")) > col:
        raise EditError(f"{after!r} spans several lines")
    lines[line + 1 : line + 1] = [" " * col + b for b in block]
    return Document.parse("\n".join(lines))


def append_block_item(doc: Document, seq_path: Path, item_lines: Sequence[str]) -> Document:
    """Append an item to a block sequence of mappings, aligned on its existing items.

    *item_lines* is the item without indentation, first line without the dash, e.g.
    ``["package-ecosystem: pip", "directory: /"]``. Nested lines keep their own
    relative indentation.
    """
    _refuse_flow(doc, seq_path)
    seq = _walk(doc.tree, seq_path)
    if not isinstance(seq, CommentedSeq) or not seq:
        raise EditError("target is not a non-empty sequence")
    first = seq[0]
    if not isinstance(first, CommentedMap) or not first:
        raise EditError("sequence items are not mappings")
    _, col = first.lc.key(next(iter(first)))
    dash_col = col - 2
    lines = doc.lines()
    end = _end_of_node(doc, seq_path, len(seq) - 1)
    block = [" " * dash_col + "- " + item_lines[0]] + [" " * col + extra for extra in item_lines[1:]]
    lines[end:end] = block
    return Document.parse("\n".join(lines))


def append_scalar_item(doc: Document, seq_path: Path, value: str) -> Document:
    """Append ``- value`` to a block sequence, aligned on its last item."""
    _refuse_flow(doc, seq_path)
    seq = _walk(doc.tree, seq_path)
    if not isinstance(seq, CommentedSeq) or not seq:
        raise EditError("target is not a non-empty sequence")
    lines = doc.lines()
    last_line, col = seq.lc.item(len(seq) - 1)
    dash_col = lines[last_line].index("-", 0, col) if "-" in lines[last_line][:col] else col - 2
    end = _end_of_node(doc, seq_path, len(seq) - 1)
    lines.insert(end, " " * dash_col + f"- {value}")
    return Document.parse("\n".join(lines))


def remove_item(doc: Document, seq_path: Path, index: int) -> Document:
    """Remove one item (and only its lines) from a block sequence."""
    _refuse_flow(doc, seq_path)
    seq = _walk(doc.tree, seq_path)
    if not isinstance(seq, CommentedSeq) or index >= len(seq):
        raise EditError("no such item")
    start, _ = seq.lc.item(index)
    end = _end_of_node(doc, seq_path, index)
    lines = doc.lines()
    del lines[start:end]
    return Document.parse("\n".join(lines))


def _refuse_flow(doc: Document, seq_path: Path) -> None:
    if seq_path and flow_span(doc, seq_path) is not None:
        raise EditError("flow-style list: edit it with replace_flow")


def _flow_end(text: str, start: int) -> int | None:
    """Index just after the bracket that closes the one at *start*, or None past the line."""
    depth = 0
    quote = ""
    i = start
    while i < len(text):
        c = text[i]
        if quote:
            if c == "\\" and quote == '"':
                i += 1
            elif c == quote:
                if quote == "'" and text[i + 1 : i + 2] == "'":
                    i += 1  # '' is an escaped quote inside single quotes
                else:
                    quote = ""
        elif c in "'\"":
            quote = c
        elif c in "[{":
            depth += 1
        elif c in "]}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return None


def flow_span(doc: Document, path: Path) -> tuple[int, int, int] | None:
    """Return `(line, start, end)` of the flow collection at *path*, or None if it is block style.

    `[]` and `{}` count as flow collections, as written.

    Raises:
        EditError: When the flow collection spans several lines.
    """
    if not path:
        raise EditError("empty path")
    parent = _walk(doc.tree, path[:-1])
    key = path[-1]
    if isinstance(parent, CommentedMap) and isinstance(key, str) and key in parent:
        line, col = parent.lc.value(key)
    elif isinstance(parent, CommentedSeq) and isinstance(key, int) and key < len(parent):
        line, col = parent.lc.item(key)
    else:
        raise EditError(f"cannot follow {key!r} in path {list(path)!r}")
    if not isinstance(parent[key], CommentedMap | CommentedSeq):
        return None
    lines = doc.lines()
    if line >= len(lines) or col >= len(lines[line]) or lines[line][col] not in "[{":
        return None
    end = _flow_end(lines[line], col)
    if end is None:
        raise EditError(f"the flow collection at line {line + 1} spans several lines; write it one item per line")
    return line, col, end


def replace_flow(doc: Document, path: Path, text: str) -> Document:
    """Replace the one-line flow collection at *path* with *text* (a flow collection too).

    Raises:
        EditError: When the value at *path* is not a one-line flow collection.
    """
    span = flow_span(doc, path)
    if span is None:
        raise EditError(f"{list(path)!r} is not a flow collection")
    line, start, end = span
    lines = doc.lines()
    lines[line] = lines[line][:start] + text + lines[line][end:]
    return Document.parse("\n".join(lines))


def append_lines(doc: Document, block: Sequence[str]) -> Document:
    """Append *block* lines at the end of the document, after its last non-blank line."""
    lines = doc.lines()
    while lines and not lines[-1].strip():
        lines.pop()
    return Document.parse("\n".join([*lines, *block, ""]))


def _end_of_node(doc: Document, seq_path: Path, index: int) -> int:
    """Line index just after the last non-blank line belonging to seq[index]."""
    seq = _walk(doc.tree, seq_path)
    start_line, dash_col = seq.lc.item(index)
    item_col = dash_col  # column of the item content
    lines = doc.lines()
    last = start_line
    for i in range(start_line + 1, len(lines)):
        text = lines[i]
        if not text.strip():
            continue
        indent = len(text) - len(text.lstrip(" "))
        if indent < item_col or (indent == item_col - 2 and text.lstrip().startswith("- ")):
            break
        if indent <= item_col - 2:
            break
        last = i
    return last + 1
