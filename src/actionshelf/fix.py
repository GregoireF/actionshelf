# SPDX-License-Identifier: Apache-2.0
"""`actionshelf doctor --fix`: safe, surgical fixes for a few rules.

Each fix is one text patch through yamledit (no reserialization), applied one at a time
and re-parsed, so a file only changes on the lines a fix targets.

R12 replaces a `*-latest` label with the explicit label of the image it points to today
(see RUNNER_PINS), so the job no longer moves to another OS without a commit. R8 adds
`timeout-minutes` to jobs that run steps and have none. R9 adds a concurrency group per
workflow and ref, where only pull request runs cancel each other. R7 sets
`cache-mode: none` on a workflow that signs or publishes. R5 sets
`persist-credentials: false` on checkout, except in jobs that push with git afterwards,
which stay findings. R3 is not fixed, because actionlint v1.7.12 still rejects `$/`.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from ruamel.yaml.comments import CommentedMap, CommentedSeq

from actionshelf import rules as _rules
from actionshelf import yamledit
from actionshelf.yamledit import Document, EditError

#: Moving label -> explicit label of the same image (actions/runner-images README, 2026-11-29).
RUNNER_PINS = {"ubuntu-latest": "ubuntu-26.04", "macos-latest": "macos-26", "windows-latest": "windows-2025"}
CONCURRENCY_BLOCK = (
    "concurrency:",
    "  group: ${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}",
    "  cancel-in-progress: ${{ github.event_name == 'pull_request' }}",
)
FIXABLE = ("R5", "R7", "R8", "R9", "R12")
# Steps after which the checkout credentials are needed.
_PUSHES = re.compile(r"\bgit\s+(push|commit|tag)\b|\bgh\s+pr\s+create\b")
_PUSH_ACTIONS = (
    "stefanzweifel/git-auto-commit-action",
    "peter-evans/create-pull-request",
    "ad-m/github-push-action",
    "EndBug/add-and-commit",
)


@dataclass(frozen=True)
class Fix:
    """One applied fix.

    Attributes:
        rule: Rule id (R5, R7, R8, R9 or R12).
        line: 1-based line before the fix.
        message: What changed.
    """

    rule: str
    line: int  # 1-based, before the fix
    message: str


def _jobs(doc: Document) -> Iterator[tuple[str, CommentedMap]]:
    jobs = doc.tree.get("jobs") if isinstance(doc.tree, CommentedMap) else None
    if isinstance(jobs, CommentedMap):
        for name, job in jobs.items():
            if isinstance(job, CommentedMap):
                yield str(name), job


def _job_pushes(job: CommentedMap) -> bool:
    steps = job.get("steps")
    if not isinstance(steps, CommentedSeq):
        return False
    for step in steps:
        if not isinstance(step, CommentedMap):
            continue
        if _PUSHES.search(str(step.get("run", ""))):
            return True
        if str(step.get("uses", "")).startswith(_PUSH_ACTIONS):
            return True
    return False


def _needs_concurrency(doc: Document) -> bool:
    tree = doc.tree
    if not (isinstance(tree, CommentedMap) and "jobs" in tree) or "concurrency" in tree:
        return False
    if any("concurrency" in job for _, job in _jobs(doc)):
        return False
    on = tree.get("on", tree.get(True))
    triggers = set(on) if isinstance(on, CommentedMap) else {on} if isinstance(on, str) else set(on or [])
    return triggers != {"workflow_call"}  # a reusable workflow leaves the group to its caller


def _next_fix(doc: Document, rules: set[str], timeout: int) -> tuple[Document, Fix] | None:
    if "R9" in rules and _needs_concurrency(doc):
        line = doc.tree.lc.key("jobs")[0] + 1
        new = yamledit.insert_block_before(doc, [], "jobs", [*CONCURRENCY_BLOCK, ""])
        return new, Fix("R9", line, "concurrency group per workflow and ref; only pull request runs cancel")
    if "R7" in rules:
        tree = doc.tree
        pending = list(_rules.check_publish_cache("", doc))
        if pending and isinstance(tree, CommentedMap):
            if "cache-mode" not in tree:
                line = tree.lc.key("jobs")[0] + 1
                block = ["# The workflow signs or publishes: no job restores or saves a cache.", "cache-mode: none", ""]
                new = yamledit.insert_block_before(doc, [], "jobs", block)
                return new, Fix("R7", line, "the workflow signs or publishes: cache-mode: none")
            if str(tree["cache-mode"]) != "none":
                line = tree.lc.value("cache-mode")[0] + 1
                new = yamledit.set_scalar(doc, ["cache-mode"], "none")
                return new, Fix("R7", line, "the workflow signs or publishes: cache-mode none")
            # A job overrides the workflow's none: align it.
            for name, job in _jobs(doc):
                if "cache-mode" in job and str(job["cache-mode"]) != "none":
                    line = job.lc.value("cache-mode")[0] + 1
                    new = yamledit.set_scalar(doc, ["jobs", name, "cache-mode"], "none")
                    return new, Fix("R7", line, f"job `{name}`: cache-mode none")
    for name, job in _jobs(doc):
        jp = ["jobs", name]
        if "R12" in rules:
            runs_on = job.get("runs-on")
            if isinstance(runs_on, str) and runs_on in RUNNER_PINS:
                line = job.lc.value("runs-on")[0] + 1
                new = yamledit.set_scalar(doc, [*jp, "runs-on"], RUNNER_PINS[runs_on])
                return new, Fix("R12", line, f"job `{name}`: {runs_on} -> {RUNNER_PINS[runs_on]}")
            if isinstance(runs_on, CommentedSeq):
                for i, label in enumerate(runs_on):
                    if isinstance(label, str) and label in RUNNER_PINS:
                        line = runs_on.lc.item(i)[0] + 1
                        new = yamledit.set_scalar(doc, [*jp, "runs-on", i], RUNNER_PINS[label])
                        return new, Fix("R12", line, f"job `{name}`: {label} -> {RUNNER_PINS[label]}")
        if "R8" in rules and "uses" not in job and "timeout-minutes" not in job and "steps" in job:
            line = job.lc.key("steps")[0] + 1
            new = yamledit.insert_key(doc, jp, "timeout-minutes", str(timeout), before="steps")
            return new, Fix("R8", line, f"job `{name}`: timeout-minutes: {timeout}")
        if "R5" in rules and not _job_pushes(job):
            steps = job.get("steps")
            if isinstance(steps, CommentedSeq):
                for i, step in enumerate(steps):
                    if not (
                        isinstance(step, CommentedMap) and str(step.get("uses", "")).startswith("actions/checkout@")
                    ):
                        continue
                    with_ = step.get("with")
                    sp = [*jp, "steps", i]
                    line = steps.lc.item(i)[0] + 1
                    if isinstance(with_, CommentedMap):
                        if "persist-credentials" in with_:
                            continue  # explicitly set (maybe true on purpose)
                        new = yamledit.insert_key(doc, [*sp, "with"], "persist-credentials", "false")
                    elif with_ is None and "with" not in step:
                        new = yamledit.insert_after_key(doc, sp, "uses", ["with:", "  persist-credentials: false"])
                    else:
                        continue
                    return new, Fix("R5", line, f"job `{name}`: checkout persist-credentials: false")
    return None


def fix_text(text: str, rules: set[str] | None = None, timeout: int = 30) -> tuple[str, list[Fix], list[str]]:
    """Fix one workflow file, one patch at a time.

    Args:
        text: The workflow, with LF line endings.
        rules: Rule ids to fix (default: every fixable rule).
        timeout: `timeout-minutes` written by R8.

    Returns:
        `(new text, fixes applied, fixes refused)`.
    """
    rules = set(FIXABLE) if rules is None else rules & set(FIXABLE)
    doc = Document.parse(text)
    applied: list[Fix] = []
    refused: list[str] = []
    for _ in range(500):  # each loop fixes one thing; a file never needs this many
        try:
            step = _next_fix(doc, rules, timeout)
        except EditError as exc:
            refused.append(str(exc))
            break
        if step is None:
            break
        doc, fix = step
        applied.append(fix)
    return doc.text, applied, refused
