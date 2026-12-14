# SPDX-License-Identifier: Apache-2.0
"""The `.github/actionshelf.yml` manifest: the one file a repository edits."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

import msgspec
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap

from actionshelf import emit, yamledit
from actionshelf.detect import Detection

MANIFEST_PATH = Path(".github") / "actionshelf.yml"
SCHEMA_URL = "https://raw.githubusercontent.com/GregoireF/actionshelf/main/schema/actionshelf.schema.json"


class Ignore(msgspec.Struct, forbid_unknown_fields=True, kw_only=True, rename="kebab"):
    """One Dependabot `ignore` rule, optionally limited to one ecosystem.

    Attributes:
        dependency_name: Dependency name or glob, as Dependabot reads it.
        ecosystem: Only apply to this package ecosystem (default: every ecosystem).
        versions: Version ranges to skip, e.g. `[">=2.0.0"]`.
        update_types: Semver levels to skip, e.g. `["version-update:semver-major"]`.
    """

    dependency_name: str
    ecosystem: str | None = None
    versions: list[str] = msgspec.field(default_factory=list)
    update_types: list[str] = msgspec.field(default_factory=list)


class Dependabot(msgspec.Struct, forbid_unknown_fields=True, kw_only=True, rename="kebab"):
    """The `dependabot:` section of the manifest.

    Attributes:
        profile: `solo-safe` (sync writes dependabot.yml) or `manual` (left alone).
        ecosystems: `auto` (from detected stacks) or an explicit list.
        automerge: Semver levels merged without review; empty disables auto-merge.
        labels: Labels on every Dependabot pull request.
        assignees: Users assigned to every Dependabot pull request (reviews come from CODEOWNERS).
        open_pull_requests_limit: Open pull requests per ecosystem (Dependabot default: 5).
        ignore: Dependencies or versions Dependabot never proposes.
        timezone: IANA time zone of the weekly slot, e.g. `Europe/Paris` (default: UTC).
    """

    profile: Literal["solo-safe", "manual"] = "solo-safe"
    ecosystems: str | list[str] = "auto"
    automerge: list[str] = msgspec.field(default_factory=lambda: ["patch", "minor"])
    labels: list[str] = msgspec.field(default_factory=list)
    assignees: list[str] = msgspec.field(default_factory=list)
    open_pull_requests_limit: int | None = None
    ignore: list[Ignore] = msgspec.field(default_factory=list)
    timezone: str = "UTC"


class Manifest(msgspec.Struct, forbid_unknown_fields=True, kw_only=True):
    """The whole `.github/actionshelf.yml`.

    Attributes:
        version: Format version (1).
        catalog: `owner/repo@ref` of the catalog.
        workflows: Entry names, or `{name: {input: value}}` to pass inputs.
        dependabot: The Dependabot section.
    """

    version: int = 1
    catalog: str
    # An entry is a catalog name, or {name: {input: value}} to pass inputs.
    workflows: list[str | dict[str, dict[str, str | int | float | bool | list[str]]]] = msgspec.field(
        default_factory=list
    )
    dependabot: Dependabot = msgspec.field(default_factory=Dependabot)

    def workflow_names(self) -> list[str]:
        """Return the entry names, in manifest order."""
        names = []
        for item in self.workflows:
            names.append(item if isinstance(item, str) else next(iter(item)))
        return names


class ManifestError(ValueError):
    """The manifest does not match its schema."""


def load(text: str) -> Manifest:
    """Parse and validate a manifest text.

    Args:
        text: The YAML text.

    Returns:
        The manifest.

    Raises:
        ManifestError: On unknown fields or wrong types, with the path of the error.
    """
    data = YAML(typ="safe").load(text) or {}
    try:
        return msgspec.convert(data, Manifest)
    except msgspec.ValidationError as exc:
        raise ManifestError(str(exc)) from exc


WorkflowItem = str | dict[str, dict[str, object]]


def _item_text(item: WorkflowItem) -> str:
    if isinstance(item, str):
        return item
    ((name, inputs),) = item.items()
    return f"{name}: {emit.flow(inputs)}"


def add_workflow(doc: yamledit.Document, item: WorkflowItem) -> yamledit.Document:
    """Append one entry to `workflows:`, in the style the list is written in.

    A block list gets a new `- item` line; a one-line flow list (`[a, b]`, `[]`) is
    rewritten on its line; a missing or empty `workflows:` gets its first item.

    Raises:
        yamledit.EditError: When the list cannot be edited without touching other lines.
    """
    tree = doc.tree
    if not isinstance(tree, CommentedMap):
        raise yamledit.EditError("the manifest is not a mapping")
    if "workflows" not in tree:
        return yamledit.append_lines(doc, ["workflows:", f"  - {_item_text(item)}"])
    if tree["workflows"] is None:
        line = tree.lc.key("workflows")[0]
        lines = doc.lines()
        lines.insert(line + 1, f"  - {_item_text(item)}")
        return yamledit.Document.parse("\n".join(lines))
    if yamledit.flow_span(doc, ["workflows"]) is not None:
        items = [*load(doc.text).workflows, item]
        return yamledit.replace_flow(doc, ["workflows"], emit.flow(items))
    return yamledit.append_scalar_item(doc, ["workflows"], _item_text(item))


def remove_workflow(doc: yamledit.Document, index: int) -> yamledit.Document:
    """Remove the entry at *index* from `workflows:`, and only its lines (or its part of a flow list).

    Raises:
        yamledit.EditError: When the list cannot be edited without touching other lines.
    """
    if yamledit.flow_span(doc, ["workflows"]) is not None:
        items = load(doc.text).workflows
        return yamledit.replace_flow(doc, ["workflows"], emit.flow(items[:index] + items[index + 1 :]))
    return yamledit.remove_item(doc, ["workflows"], index)


def set_dependabot(doc: yamledit.Document, key: str, value: str, *, replace: bool = False) -> yamledit.Document:
    """Set `dependabot.<key>` to *value* (already YAML), creating the section when it is missing.

    An existing key keeps its value unless *replace* is set.

    Raises:
        yamledit.EditError: When the section is written in flow style or on several lines.
    """
    tree = doc.tree
    if not isinstance(tree, CommentedMap):
        raise yamledit.EditError("the manifest is not a mapping")
    if "dependabot" not in tree:
        return yamledit.append_lines(doc, ["dependabot:", f"  {key}: {value}"])
    section = tree["dependabot"]
    if section is None:
        line = tree.lc.key("dependabot")[0]
        lines = doc.lines()
        lines.insert(line + 1, f"  {key}: {value}")
        return yamledit.Document.parse("\n".join(lines))
    span = yamledit.flow_span(doc, ["dependabot"])
    if span is not None:
        if section:
            raise yamledit.EditError("`dependabot:` is written in flow style; write it one key per line")
        # `dependabot: {}`: drop the braces (a comment after them stays) and start a block.
        line, start, end = span
        lines = doc.lines()
        lines[line] = f"{lines[line][:start].rstrip()} {lines[line][end:].lstrip()}".rstrip()
        lines.insert(line + 1, f"  {key}: {value}")
        return yamledit.Document.parse("\n".join(lines))
    if key in section:
        return yamledit.set_scalar(doc, ["dependabot", key], value) if replace else doc
    return yamledit.insert_key(doc, ["dependabot"], key, value)


def json_schema() -> str:
    """Return the manifest JSON Schema, for editor completion."""
    schema = msgspec.json.schema(Manifest)
    schema["$id"] = SCHEMA_URL
    schema["title"] = "actionshelf manifest"
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


# Stack -> catalog entries proposed by `actionshelf init`.
_SUGGEST: dict[str, list[str]] = {
    # Names must exist in GregoireF/actionshelf-catalog (checked by tests/test_sync.py).
    "github-actions": [
        "zizmor",
        "actions-lock",
        "secrets",
        "dependency-review",
        "pr-title",
        "branch-name",
        "dco",
        "changelog",
        "license-headers",
        "pr-labels",
        "labels",
        "scorecard",
        "stale",
        "keepalive",
        "heal",
    ],
    "docker": ["container"],
    "go": ["codeql"],
    "rust": ["codeql"],
    "python": ["codeql"],
    "node": ["codeql"],
    "dotnet": ["codeql"],
    "ruby": ["codeql"],
}


def suggest(detection: Detection) -> list[str]:
    """Return the entries `init` proposes for the detected stacks.

    Args:
        detection: What `detect` found.

    Returns:
        Entry names, the GitHub Actions norms first, without duplicates.
    """
    out: list[str] = []
    # The GitHub Actions norms apply to every repository, even one without workflows yet.
    for stack in ["github-actions", *sorted(detection.stacks - {"github-actions"})]:
        for name in _SUGGEST.get(stack, []):
            if name not in out:
                out.append(name)
    return out


def render_initial(catalog: str, detection: Detection) -> str:
    """Text of a fresh manifest, with comments explaining each field."""
    workflows = suggest(detection)
    ecos = sorted(detection.ecosystems)
    lines = [
        f"# yaml-language-server: $schema={SCHEMA_URL}",
        "# actionshelf manifest: the only CI file you edit by hand.",
        "# `actionshelf sync` generates .github/workflows/* and .github/dependabot.yml from it.",
        "version: 1",
        f"catalog: {catalog}",
        "workflows:",
        *(f"  - {w}" for w in workflows),
        "dependabot:",
        "  profile: solo-safe  # cooldown 7 days, grouped updates, majors apart",
        f"  ecosystems: auto   # detected: {', '.join(ecos) if ecos else 'none'}",
        "  automerge: [patch, minor]",
    ]
    return "\n".join(lines) + "\n"
