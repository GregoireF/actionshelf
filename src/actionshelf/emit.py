# SPDX-License-Identifier: Apache-2.0
"""A small, deterministic YAML writer for the files actionshelf generates.

Generated files are written whole, so their layout is fixed by this module and never by
a YAML library's defaults: block mappings, flow lists of scalars, quotes only where YAML
needs them. Existing hand-written files are never reserialized (see yamledit).
"""

from __future__ import annotations

import json
from typing import Any

_RESERVED = {"true", "false", "yes", "no", "on", "off", "null", "y", "n", "~"}
# First characters that are YAML indicators, digits (numbers, dates) or quotes.
_BAD_START = set("-?:,[]{}#&*!|>'\"%@`0123456789. ")
_FLOW_CHARS = set(",[]{}")


def _plain_ok(text: str, *, flow: bool, key: bool) -> bool:
    if not text or text[0] in _BAD_START or text[-1] in " :":
        return False
    if ": " in text or " #" in text or "\n" in text or "\t" in text:
        return False
    if flow and any(c in _FLOW_CHARS for c in text):
        return False
    # `on` is a key of every workflow: GitHub reads it as the string "on", so it stays bare there.
    return key or text.lower() not in _RESERVED


def scalar(value: Any, *, flow: bool = False, key: bool = False) -> str:
    """Return *value* as a YAML scalar, quoted only where YAML needs it.

    Args:
        value: A string, number, boolean or None.
        flow: Inside a flow collection, where `,[]{}` also need quotes.
        key: A mapping key; `on` stays bare there, as GitHub reads it.

    Returns:
        The scalar text.

    Example:
        >>> scalar("main"), scalar("13 5 * * 2"), scalar(True), scalar("a: b")
        ('main', "'13 5 * * 2'", 'true', "'a: b'")
    """
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    text = str(value)
    if _plain_ok(text, flow=flow, key=key):
        return text
    if "'" not in text and "\n" not in text:
        return f"'{text}'"
    return json.dumps(text, ensure_ascii=False)


def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, str | int | float | bool)


def lines(obj: dict[str, Any], indent: int = 0) -> list[str]:
    """Return the block-style lines of a mapping.

    Args:
        obj: Mapping of scalars, lists and nested mappings.
        indent: Indentation of this level, in spaces.

    Returns:
        The lines, without trailing newlines.

    Raises:
        TypeError: For a value type the writer does not support.
    """
    pad = " " * indent
    out: list[str] = []
    for key, value in obj.items():
        k = scalar(key, key=True)
        if value is None:
            out.append(f"{pad}{k}:")
        elif _is_scalar(value):
            out.append(f"{pad}{k}: {scalar(value)}")
        elif isinstance(value, dict) and not value:
            out.append(f"{pad}{k}: {{}}")
        elif isinstance(value, dict):
            out.append(f"{pad}{k}:")
            out.extend(lines(value, indent + 2))
        elif isinstance(value, list) and all(_is_scalar(v) for v in value):
            out.append(f"{pad}{k}: [{', '.join(scalar(v, flow=True) for v in value)}]")
        elif isinstance(value, list):
            out.append(f"{pad}{k}:")
            for item in value:
                if not isinstance(item, dict) or not item:
                    raise TypeError(f"unsupported list item under {key!r}: {item!r}")
                sub = lines(item, indent + 4)
                out.append(f"{pad}  - {sub[0].lstrip()}")
                out.extend(sub[1:])
        else:
            raise TypeError(f"unsupported value under {key!r}: {value!r}")
    return out


def flow(value: Any) -> str:
    """Return *value* as one line of YAML flow style.

    Used to insert a whole value into a hand-written file on a single line (a list of
    labels, a list of ignore rules) without touching the lines around it.

    Example:
        >>> flow([{"dependency-name": "x", "update-types": ["version-update:semver-major"]}])
        '[{dependency-name: x, update-types: [version-update:semver-major]}]'
    """
    if isinstance(value, dict):
        return "{" + ", ".join(f"{scalar(k, flow=True, key=True)}: {flow(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(flow(v) for v in value) + "]"
    return scalar(value, flow=True)


def dump(obj: dict[str, Any]) -> str:
    """Return a whole YAML document for *obj*, ending with a newline.

    Example:
        >>> print(dump({"on": {"push": {"branches": ["main"]}}}), end="")
        on:
          push:
            branches: [main]
    """
    return "\n".join(lines(obj)) + "\n"
