# SPDX-License-Identifier: Apache-2.0
import difflib
from pathlib import Path

import pytest

from actionshelf import yamledit
from actionshelf.yamledit import Document, EditError

FIXTURES = sorted((Path(__file__).parent / "fixtures" / "workflows").glob("*.yml"))


def changed(a: str, b: str) -> list[str]:
    return [
        line
        for line in difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm="", n=0)
        if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
    ]


WORKFLOW = """\
name: CI # the name
on: [push]
permissions: {}
jobs:
  test:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v7.0.1 # keep me
        with:
          persist-credentials: false
      - name: Test
        run: "make test"
"""


def test_set_scalar_keeps_trailing_comment():
    doc = Document.parse(WORKFLOW)
    out = yamledit.set_scalar(doc, ["jobs", "test", "steps", 0, "uses"], "actions/checkout@v7.1.0")
    assert changed(WORKFLOW, out.text) == [
        "-      - uses: actions/checkout@v7.0.1 # keep me",
        "+      - uses: actions/checkout@v7.1.0 # keep me",
    ]


def test_set_scalar_keeps_quotes():
    doc = Document.parse(WORKFLOW)
    out = yamledit.set_scalar(doc, ["jobs", "test", "steps", 1, "run"], "make check")
    assert '        run: "make check"' in out.text
    assert len(changed(WORKFLOW, out.text)) == 2


def test_insert_key_in_job():
    doc = Document.parse(WORKFLOW)
    out = yamledit.insert_key(doc, ["jobs", "test"], "timeout-minutes", "10", before="steps")
    assert changed(WORKFLOW, out.text) == ["+    timeout-minutes: 10"]
    assert out.tree["jobs"]["test"]["timeout-minutes"] == 10


def test_insert_key_refuses_existing():
    doc = Document.parse(WORKFLOW)
    with pytest.raises(EditError):
        yamledit.insert_key(doc, ["jobs", "test"], "runs-on", "x")


DEPENDABOT = """\
version: 2
updates:
  - package-ecosystem: github-actions # actions
    directory: /
    schedule:
      interval: weekly

  # trailing comment block stays
"""


def test_append_block_item():
    doc = Document.parse(DEPENDABOT)
    out = yamledit.append_block_item(
        doc, ["updates"], ["package-ecosystem: uv", "directory: /", "schedule:", "  interval: weekly"]
    )
    assert changed(DEPENDABOT, out.text) == [
        "+  - package-ecosystem: uv",
        "+    directory: /",
        "+    schedule:",
        "+      interval: weekly",
    ]
    assert [u["package-ecosystem"] for u in out.tree["updates"]] == ["github-actions", "uv"]


MANIFEST = """\
catalog: GregoireF/actionshelf-catalog@v0.1.0
workflows:
  - zizmor   # security
  - scorecard
dependabot:
  profile: solo-safe
"""


def test_append_and_remove_scalar_item_roundtrip():
    doc = Document.parse(MANIFEST)
    added = yamledit.append_scalar_item(doc, ["workflows"], "codeql")
    assert changed(MANIFEST, added.text) == ["+  - codeql"]
    removed = yamledit.remove_item(added, ["workflows"], 2)
    assert removed.text == MANIFEST


def test_remove_first_item_keeps_others_and_comments():
    doc = Document.parse(MANIFEST)
    out = yamledit.remove_item(doc, ["workflows"], 0)
    assert changed(MANIFEST, out.text) == ["-  - zizmor   # security"]


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.name)
def test_real_workflows_bump_first_action_only_touches_its_line(path: Path):
    """P5 on real files: changing one `uses:` changes exactly one line."""
    text = path.read_text(encoding="utf-8")
    doc = Document.parse(text)
    target = _first_step_uses(doc.tree)
    if target is None:
        pytest.skip("no step `uses:`")
    out = yamledit.set_scalar(doc, target, "owner/action@v99.0.0")
    diff = changed(text, out.text)
    assert len(diff) == 2, diff
    assert "owner/action@v99.0.0" in diff[1]


def _first_step_uses(tree):
    jobs = tree.get("jobs", {}) if hasattr(tree, "get") else {}
    for name, job in jobs.items():
        for i, step in enumerate(job.get("steps", []) or []):
            uses = step.get("uses") if hasattr(step, "get") else None
            if isinstance(uses, str) and "@" in uses and not uses.startswith(("./", "$/")):
                return ["jobs", name, "steps", i, "uses"]
    return None
