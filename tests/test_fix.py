# SPDX-License-Identifier: Apache-2.0
"""`doctor --fix` on the 92 real workflows: only the targeted lines may change."""

import copy
import difflib
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from actionshelf import fix, rules
from actionshelf.cli import main

FIXTURES = sorted((Path(__file__).parent / "fixtures" / "workflows").glob("*.yml"))


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8-sig").replace("\r\n", "\n")


def _undo(tree):
    """The fixed tree with the three fixes taken back out."""
    tree = copy.deepcopy(tree)
    back = {v: k for k, v in fix.RUNNER_PINS.items()}
    if tree.get("cache-mode") == "none":
        del tree["cache-mode"]
    if tree.get("concurrency") == {
        "group": "${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}",
        "cancel-in-progress": "${{ github.event_name == 'pull_request' }}",
    }:
        del tree["concurrency"]
    for job in (tree.get("jobs") or {}).values():
        if not isinstance(job, dict):
            continue
        job.pop("timeout-minutes", None)
        ro = job.get("runs-on")
        if isinstance(ro, str) and ro in back:
            job["runs-on"] = back[ro]
        elif isinstance(ro, list):
            job["runs-on"] = [back.get(x, x) for x in ro]
        for step in job.get("steps") or []:
            if isinstance(step, dict) and str(step.get("uses", "")).startswith("actions/checkout@"):
                w = step.get("with")
                if isinstance(w, dict) and w.get("persist-credentials") is False:
                    del w["persist-credentials"]
                    if not w:
                        del step["with"]
    return tree


def _normalise_original(tree):
    """Original tree with the values that legitimately pre-exist removed the same way."""
    return _undo(tree)


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.name)
def test_fix_changes_only_targeted_lines(path):
    text = _read(path)
    new, applied, refused = fix.fix_text(text)
    assert not refused, refused
    safe = YAML(typ="safe")
    # 1. Same document once the fixes are taken out.
    assert _undo(safe.load(new)) == _normalise_original(safe.load(text))
    # 2. Every diff hunk is a pure insertion or a one-line replacement.
    sm = difflib.SequenceMatcher(a=text.split("\n"), b=new.split("\n"), autojunk=False)
    old_lines = text.split("\n")
    removed = added = 0
    for op, a1, a2, b1, b2 in sm.get_opcodes():
        if op == "equal":
            continue
        assert op in ("insert", "replace"), (op, old_lines[a1:a2])
        # The only line ever taken out is a runner label being pinned.
        assert all(any(k in line for k in fix.RUNNER_PINS) for line in old_lines[a1:a2]), old_lines[a1:a2]
        removed += a2 - a1
        added += b2 - b1
    assert removed == sum(1 for a in applied if a.rule == "R12")
    assert added - removed <= 4 * len(applied)  # the concurrency block is 3 lines and a blank one
    # 3. What is left for these rules is only what fix refuses on purpose.
    left = []
    left += [f for f in rules.check_workflow(path.name, new) if f.rule in ("R8", "R9")]
    left += [f for f in rules.check_workflow(path.name, new) if f.rule == "R12" and "-latest" in f.message]
    assert left == []


def test_fix_is_idempotent():
    for path in FIXTURES:
        once, _, _ = fix.fix_text(_read(path))
        twice, applied, _ = fix.fix_text(once)
        assert twice == once, path.name
        assert not applied, path.name


def test_pushing_job_keeps_credentials():
    text = (
        "on: push\npermissions: {}\nconcurrency: bump\n"
        "jobs:\n  bump:\n    runs-on: ubuntu-26.04\n    timeout-minutes: 5\n"
        "    steps:\n      - uses: actions/checkout@v7.0.1\n      - run: git push origin HEAD\n"
    )
    new, applied, _ = fix.fix_text(text)
    assert new == text
    assert not applied


def test_checkout_without_with():
    text = (
        "jobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v7.0.1\n        name: co\n"
    )
    new, applied, _ = fix.fix_text(text)
    assert [a.rule for a in applied] == ["R9", "R12", "R8", "R5"]  # concurrency, label, timeout, checkout
    assert YAML(typ="safe").load(new)["jobs"]["a"]["steps"][0] == {
        "uses": "actions/checkout@v7.0.1",
        "with": {"persist-credentials": False},
        "name": "co",
    }


def test_cli_fix_keeps_crlf_and_skips_generated(tmp_path):
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    hand = wf / "ci.yml"
    hand.write_bytes(b"on: push\r\njobs:\r\n  a:\r\n    runs-on: ubuntu-latest\r\n    steps:\r\n      - run: true\r\n")
    gen = wf / "zizmor.yml"
    gen_text = "# actionshelf-hash: 0123456789abcdef\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps: []\n"
    gen.write_text(gen_text, encoding="utf-8")
    main(["-C", str(tmp_path), "doctor", "--fix"])
    data = hand.read_bytes()
    assert b"ubuntu-26.04" in data
    assert b"timeout-minutes: 30\r\n" in data
    assert b"\n" not in data.replace(b"\r\n", b"")
    assert gen.read_text(encoding="utf-8") == gen_text


def test_concurrency_fix_never_cancels_pushes_and_skips_reusable_workflows():
    new, applied, _ = fix.fix_text("on: push\njobs:\n  a:\n    runs-on: x\n    timeout-minutes: 1\n    steps: []\n")
    assert [a.rule for a in applied] == ["R9"]
    data = YAML(typ="safe").load(new)
    assert data["concurrency"]["cancel-in-progress"] == "${{ github.event_name == 'pull_request' }}"
    reusable = "on:\n  workflow_call:\njobs:\n  a:\n    runs-on: x\n    timeout-minutes: 1\n    steps: []\n"
    assert fix.fix_text(reusable)[1] == []


def test_every_moving_label_is_pinned_to_its_current_image():
    text = (
        "concurrency: x\njobs:\n"
        "  w:\n    runs-on: windows-latest\n    timeout-minutes: 1\n    steps: []\n"
        "  m:\n    runs-on: macos-latest\n    timeout-minutes: 1\n    steps: []\n"
    )
    new, _, _ = fix.fix_text(text)
    jobs = YAML(typ="safe").load(new)["jobs"]
    assert (jobs["w"]["runs-on"], jobs["m"]["runs-on"]) == ("windows-2025", "macos-26")


def test_r7_fix_sets_the_whole_workflow_to_no_cache():
    text = (
        "on: {push: {tags: [v*]}}\npermissions: {}\nconcurrency: r\njobs:\n"
        "  build:\n    runs-on: x\n    timeout-minutes: 5\n    steps: []\n"
        "  publish:\n    runs-on: x\n    timeout-minutes: 5\n    permissions: {id-token: write}\n    steps: []\n"
    )
    new, applied, _ = fix.fix_text(text, {"R7"})
    assert [a.rule for a in applied] == ["R7"]
    assert YAML(typ="safe").load(new)["cache-mode"] == "none"
    assert [f for f in rules.check_workflow("r.yml", new) if f.rule == "R7"] == []
