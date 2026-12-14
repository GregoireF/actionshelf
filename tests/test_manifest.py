# SPDX-License-Identifier: Apache-2.0
"""Edits of the manifest keep every other line as it was."""

import pytest

from actionshelf import manifest, yamledit

HEAD = "version: 1\ncatalog: GregoireF/actionshelf-catalog@v0.1.0\nworkflows: [zizmor]\n"


def _set(text: str, key: str = "profile", value: str = "manual", **kw) -> str:
    out = manifest.set_dependabot(yamledit.Document.parse(text), key, value, **kw).text
    manifest.load(out)  # still a valid manifest
    return out


def test_creates_missing_section():
    assert _set(HEAD) == HEAD + "dependabot:\n  profile: manual\n"


def test_fills_null_section():
    assert _set(HEAD + "dependabot:\n") == HEAD + "dependabot:\n  profile: manual\n"


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("dependabot: {}\n", "dependabot:\n  profile: manual\n"),
        ("dependabot: {}  # filled by adopt\n", "dependabot: # filled by adopt\n  profile: manual\n"),
    ],
)
def test_turns_empty_flow_section_into_block(line, expected):
    out = _set(HEAD + line)
    assert out == HEAD + expected
    assert manifest.load(_set(out, "automerge", "[patch]")).dependabot.automerge == ["patch"]


def test_refuses_filled_flow_section():
    with pytest.raises(yamledit.EditError, match="flow style"):
        _set(HEAD + "dependabot: {profile: solo-safe}\n")


def test_keeps_existing_value_unless_replace():
    text = HEAD + "dependabot:\n  profile: solo-safe  # keep\n"
    assert _set(text) == text
    assert _set(text, replace=True) == HEAD + "dependabot:\n  profile: manual  # keep\n"


def test_adds_key_to_block_section():
    out = _set(HEAD + "dependabot:\n  profile: solo-safe\n", "timezone", "Europe/Paris")
    assert manifest.load(out).dependabot.timezone == "Europe/Paris"
    assert out == HEAD + "dependabot:\n  timezone: Europe/Paris\n  profile: solo-safe\n"
