# SPDX-License-Identifier: Apache-2.0
"""Workflow rules checked by ``actionshelf doctor``.

Every rule cites the source that justifies it (docs/reference/rules.md). Rules only
read; they never change a file.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from ruamel.yaml.comments import CommentedMap, CommentedSeq

from actionshelf.yamledit import Document


@dataclass(frozen=True)
class Finding:
    """One rule violation.

    Attributes:
        rule: Rule id (R1 to R13).
        file: Repository-relative path.
        line: 1-based line.
        message: What is wrong, in one line.
        source: URL of the document that justifies the rule.
    """

    rule: str
    file: str
    line: int  # 1-based
    message: str
    source: str


@dataclass(frozen=True)
class Rule:
    """A rule: its id, title, source and check function."""

    id: str
    title: str
    source: str
    check: Callable[[str, Document], Iterator[Finding]]


# Runner labels with a published retirement date (actions/runner-images announcements).
# Only dates checked against the announcement are listed here.
DEPRECATED_RUNNERS: dict[str, tuple[dt.date, str]] = {
    "ubuntu-22.04": (dt.date(2027, 4, 17), "https://github.com/actions/runner-images/issues/14254"),
    "ubuntu-22.04-arm": (dt.date(2027, 4, 17), "https://github.com/actions/runner-images/issues/14254"),
    # "GitHub Actions will fully retire all macOS 14 images on November 2, 2026."
    "macos-14": (dt.date(2026, 11, 2), "https://github.com/actions/runner-images/issues/13518"),
    "macos-14-large": (dt.date(2026, 11, 2), "https://github.com/actions/runner-images/issues/13518"),
    "macos-14-xlarge": (dt.date(2026, 11, 2), "https://github.com/actions/runner-images/issues/13518"),
}
# Labels in deprecation without an announced retirement date: label -> (start, replacement, source).
DEPRECATING_RUNNERS: dict[str, tuple[dt.date, str, str]] = {
    "windows-2025-vs2026": (
        dt.date(2026, 12, 1),
        "windows-2025",
        "https://github.com/actions/runner-images/issues/15373",
    ),
    "windows-11-vs2026-arm": (
        dt.date(2026, 12, 1),
        "windows-11-arm",
        "https://github.com/actions/runner-images/issues/15373",
    ),
}
MOVING_RUNNERS = {"ubuntu-latest", "windows-latest", "macos-latest"}

SRC_OWASP = "https://cheatsheetseries.owasp.org/cheatsheets/GitHub_Actions_Security_Cheat_Sheet.html"
SRC_SECURE_USE = "https://docs.github.com/en/actions/reference/security/secure-use"
SRC_SELF_REPO = (
    "https://github.blog/changelog/2026-07-30-reference-same-repository-actions-with-self-repository-syntax/"
)
SRC_PRT = "https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target"
SRC_ARTIPACKED = "https://docs.zizmor.sh/audits/#artipacked"
SRC_LABELS = "https://github.com/actions/runner-images/issues/14254"


def _line(node: object, key: str | int) -> int:
    try:
        if isinstance(node, CommentedMap):
            return node.lc.key(key)[0] + 1
        if isinstance(node, CommentedSeq):
            return node.lc.item(key)[0] + 1
    except (KeyError, IndexError, TypeError):
        pass
    return 1


def _jobs(doc: Document) -> Iterator[tuple[str, CommentedMap]]:
    tree = doc.tree
    if isinstance(tree, CommentedMap) and isinstance(tree.get("jobs"), CommentedMap):
        for name, job in tree["jobs"].items():
            if isinstance(job, CommentedMap):
                yield name, job


def _steps(job: CommentedMap) -> Iterator[tuple[int, CommentedMap]]:
    steps = job.get("steps")
    if isinstance(steps, CommentedSeq):
        for i, step in enumerate(steps):
            if isinstance(step, CommentedMap):
                yield i, step


def _triggers(doc: Document) -> set[str]:
    tree = doc.tree
    if not isinstance(tree, CommentedMap):
        return set()
    # YAML 1.1 parsers read a bare `on` key as True.
    on = tree.get("on", tree.get(True))
    if isinstance(on, str):
        return {on}
    if isinstance(on, CommentedSeq):
        return {str(x) for x in on}
    if isinstance(on, CommentedMap):
        return {str(k) for k in on}
    return set()


def check_top_permissions(file: str, doc: Document) -> Iterator[Finding]:
    """R4: a workflow with jobs declares top-level `permissions:`."""
    tree = doc.tree
    if isinstance(tree, CommentedMap) and "jobs" in tree and "permissions" not in tree:
        yield Finding("R4", file, 1, "no top-level `permissions:`; set `permissions: {}` and grant per job", SRC_OWASP)


def check_persist_credentials(file: str, doc: Document) -> Iterator[Finding]:
    """R5: every checkout sets `persist-credentials: false`."""
    for _, job in _jobs(doc):
        for i, step in _steps(job):
            uses = str(step.get("uses", ""))
            if uses.startswith("actions/checkout@"):
                with_ = step.get("with")
                if not (isinstance(with_, CommentedMap) and str(with_.get("persist-credentials")).lower() == "false"):
                    yield Finding(
                        "R5",
                        file,
                        _line(job["steps"], i),
                        "checkout without `persist-credentials: false`",
                        SRC_ARTIPACKED,
                    )


def check_pull_request_target(file: str, doc: Document) -> Iterator[Finding]:
    """R6: no `pull_request_target` (blocked by default since 2026-12-02)."""
    if "pull_request_target" in _triggers(doc):
        yield Finding(
            "R6",
            file,
            1,
            "`pull_request_target` is blocked by default in public repositories since 2026-12-02 "
            "unless an event policy allows it; prefer `pull_request`",
            SRC_PRT,
        )


def check_timeouts(file: str, doc: Document) -> Iterator[Finding]:
    """R8: every job that runs steps has `timeout-minutes`."""
    for name, job in _jobs(doc):
        if "uses" not in job and "timeout-minutes" not in job:
            yield Finding(
                "R8", file, _line(doc.tree["jobs"], name), f"job `{name}` has no `timeout-minutes`", SRC_OWASP
            )


def check_concurrency(file: str, doc: Document) -> Iterator[Finding]:
    """R9: the workflow or one of its jobs has a `concurrency:` group.

    A workflow triggered only by `workflow_call` is exempt: its caller holds the group,
    and a second group with the same key inside the called workflow would make the
    called jobs wait on their own caller.
    """
    tree = doc.tree
    if _triggers(doc) == {"workflow_call"}:
        return
    if (
        isinstance(tree, CommentedMap)
        and "jobs" in tree
        and "concurrency" not in tree
        and not any("concurrency" in job for _, job in _jobs(doc))
    ):
        yield Finding("R9", file, 1, "no `concurrency:` group", SRC_OWASP)


def check_runner_labels(file: str, doc: Document, today: dt.date | None = None) -> Iterator[Finding]:
    """R12: runner labels are explicit and supported.

    Args:
        file: Repository-relative path.
        doc: The parsed workflow.
        today: Date to compare retirement dates with (default: today).

    Yields:
        One finding per moving label (`*-latest`) and per retired or retiring label.
    """
    today = today or dt.date.today()
    for name, job in _jobs(doc):
        runs_on = job.get("runs-on")
        labels = [runs_on] if isinstance(runs_on, str) else list(runs_on) if isinstance(runs_on, CommentedSeq) else []
        for label in labels:
            label = str(label)
            line = _line(job, "runs-on")
            if label in DEPRECATED_RUNNERS:
                retired, src = DEPRECATED_RUNNERS[label]
                state = "was retired" if retired <= today else "will be retired"
                yield Finding("R12", file, line, f"job `{name}`: `{label}` {state} on {retired.isoformat()}", src)
            elif label in DEPRECATING_RUNNERS:
                start, replacement, src = DEPRECATING_RUNNERS[label]
                state = "is deprecated since" if start <= today else "will be deprecated on"
                yield Finding(
                    "R12",
                    file,
                    line,
                    f"job `{name}`: `{label}` {state} {start.isoformat()}; use `{replacement}`",
                    src,
                )
            elif label in MOVING_RUNNERS:
                yield Finding(
                    "R12",
                    file,
                    line,
                    f"job `{name}`: `{label}` changes OS without a commit; use an explicit label",
                    SRC_LABELS,
                )


SRC_CACHE_MODE = "https://github.blog/changelog/2026-09-10-control-github-actions-cache-access-with-cache-mode"
_LOW_TRUST_DEFAULT_READ = {"pull_request_target", "issue_comment", "workflow_run"}


def _permissions(doc: Document, job: CommentedMap) -> Any:
    """The job's effective `permissions` (its own, else the workflow's, else None)."""
    if "permissions" in job:
        return job["permissions"]
    tree = doc.tree
    return tree.get("permissions") if isinstance(tree, CommentedMap) else None


def cache_mode(doc: Document, job: CommentedMap) -> str | None:
    """The job's `cache-mode` (its own, else the workflow's), or None when unset."""
    if "cache-mode" in job:
        return str(job["cache-mode"])
    tree = doc.tree
    return str(tree["cache-mode"]) if isinstance(tree, CommentedMap) and "cache-mode" in tree else None


def publishes(doc: Document, job: CommentedMap) -> bool:
    """A job that can sign or publish: an OIDC token, attestations or packages write."""
    perms = _permissions(doc, job)
    if perms == "write-all":
        return True
    if not isinstance(perms, CommentedMap):
        return False
    return any(str(perms.get(k)) == "write" for k in ("id-token", "attestations", "packages"))


def check_publish_cache(file: str, doc: Document) -> Iterator[Finding]:
    """R7: a workflow that signs or publishes runs every job with `cache-mode: none`.

    The whole workflow counts, because a build job that restores a poisoned cache hands
    its artifact to the job that signs it (ADR 0011).
    """
    jobs = list(_jobs(doc))
    signers = [name for name, job in jobs if publishes(doc, job)]
    if not signers:
        return
    for name, job in jobs:
        mode = cache_mode(doc, job)
        if mode == "none":
            continue
        shown = mode or "write, the default on trusted triggers"
        role = "can sign or publish" if name in signers else f"runs next to `{signers[0]}`, which signs or publishes,"
        yield Finding(
            "R7",
            file,
            _line(doc.tree["jobs"], name),
            f"job `{name}` {role} with cache-mode {shown}; set `cache-mode: none` on the workflow",
            SRC_CACHE_MODE,
        )


SRC_AGENT = "https://github.com/anthropics/claude-code-action/security/advisories/GHSA-xq4m-mc3c-vvg3"
#: Actions that run an AI coding agent on repository content.
AGENT_ACTIONS = (
    "anthropics/claude-code-action",
    "anthropics/claude-code-base-action",
    "google-github-actions/run-gemini-cli",
    "openai/codex-action",
)
#: Events whose content (titles, bodies, comments) anyone can write on a public repository.
UNTRUSTED_EVENTS = {
    "issues",
    "issue_comment",
    "pull_request_target",
    "pull_request_review",
    "pull_request_review_comment",
    "discussion",
    "discussion_comment",
}


def check_agents(file: str, doc: Document) -> Iterator[Finding]:
    """R11: an AI agent that reads untrusted content holds no write or OIDC token.

    The model output is the only thing such a job produces. Acting on it belongs to
    another job, behind an environment approval (ADR 0011).
    """
    triggers = _triggers(doc)
    untrusted = sorted(triggers & UNTRUSTED_EVENTS)
    if not untrusted:
        return
    for name, job in _jobs(doc):
        for i, step in _steps(job):
            uses = str(step.get("uses", ""))
            if not uses.startswith(AGENT_ACTIONS):
                continue
            reasons = []
            perms = _permissions(doc, job)
            if perms is None:
                reasons.append("no `permissions:` (the default token may write)")
            elif perms == "write-all":
                reasons.append("`write-all` token")
            elif isinstance(perms, CommentedMap):
                writes = sorted(str(k) for k, v in perms.items() if str(v) == "write")
                if writes:
                    reasons.append(f"write token ({', '.join(writes)})")
            with_ = step.get("with")
            if isinstance(with_, CommentedMap):
                for key in ("allowed_non_write_users", "allowed_bots"):
                    if str(with_.get(key, "")).strip() == "*":
                        reasons.append(f'`{key}: "*"` lets anyone drive the agent')
            if reasons:
                yield Finding(
                    "R11",
                    file,
                    _line(job["steps"], i),
                    f"job `{name}`: agent `{uses.split('@')[0]}` reads {', '.join(untrusted)} content with "
                    + "; ".join(reasons),
                    SRC_AGENT,
                )


SRC_REUSABLE_PIN = "https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles"
_REMOTE_REUSABLE = re.compile(r"^[\w.-]+/[\w.-]+/\.github/workflows/[\w.-]+@(.+)$")
_FULL_SHA = re.compile(r"^[0-9a-f]{40}$")


def check_reusable_pins(file: str, doc: Document) -> Iterator[Finding]:
    """R2: a reusable workflow of another repository is called by full commit SHA.

    The lockfile pins actions but not `jobs.<id>.uses` calls, and a tag can be moved to
    different code (ADR 0010).
    """
    for name, job in _jobs(doc):
        uses = job.get("uses")
        m = _REMOTE_REUSABLE.match(str(uses)) if isinstance(uses, str) else None
        if m and not _FULL_SHA.match(m.group(1)):
            yield Finding(
                "R2",
                file,
                _line(job, "uses"),
                f"job `{name}`: reusable workflow called by `{m.group(1)}`; "
                "the lockfile does not pin it, use a full SHA",
                SRC_REUSABLE_PIN,
            )


_LOCAL_USES = re.compile(r"^\./")


def check_self_repository(file: str, doc: Document) -> Iterator[Finding]:
    """R3: same-repository references use `$/`, not `./`."""
    for name, job in _jobs(doc):
        uses = job.get("uses")
        if isinstance(uses, str) and _LOCAL_USES.match(uses):
            yield Finding("R3", file, _line(job, "uses"), f"job `{name}`: use `$/` instead of `./`", SRC_SELF_REPO)
        for i, step in _steps(job):
            s = step.get("uses")
            if isinstance(s, str) and _LOCAL_USES.match(s):
                yield Finding("R3", file, _line(job["steps"], i), "step: use `$/` instead of `./`", SRC_SELF_REPO)


SRC_HARDEN = "https://github.com/advisories/GHSA-mrrh-fwg8-r2c3"
_HARDEN_RUNNER = "step-security/harden-runner@"


def check_harden_runner(file: str, doc: Document) -> Iterator[Finding]:
    """R13: a job that holds a write or OIDC token starts with harden-runner.

    harden-runner records the network calls of the job, and blocks them in block mode,
    so a compromised step cannot send the token out unnoticed (ADR 0012). A job with no
    `permissions:` at all is left to R4.
    """
    for name, job in _jobs(doc):
        if "uses" in job:
            continue
        perms = _permissions(doc, job)
        if perms == "write-all":
            writes = ["write-all"]
        elif isinstance(perms, CommentedMap):
            writes = sorted(str(k) for k, v in perms.items() if str(v) == "write")
        else:
            writes = []
        if not writes:
            continue
        first = next((step for _, step in _steps(job)), None)
        if first is not None and str(first.get("uses", "")).startswith(_HARDEN_RUNNER):
            continue
        yield Finding(
            "R13",
            file,
            _line(doc.tree["jobs"], name),
            f"job `{name}` holds a write token ({', '.join(writes)}); make harden-runner its first step",
            SRC_HARDEN,
        )


RULES: tuple[Rule, ...] = (
    Rule(
        "R2", "Reusable workflows of other repositories are called by full SHA", SRC_REUSABLE_PIN, check_reusable_pins
    ),
    Rule("R3", "Same-repository references use `$/`", SRC_SELF_REPO, check_self_repository),
    Rule("R4", "Top-level `permissions:`", SRC_OWASP, check_top_permissions),
    Rule("R5", "Checkout does not persist credentials", SRC_ARTIPACKED, check_persist_credentials),
    Rule("R6", "No `pull_request_target`", SRC_PRT, check_pull_request_target),
    Rule("R7", "Workflows that sign or publish use no cache", SRC_CACHE_MODE, check_publish_cache),
    Rule("R8", "Every job has a timeout", SRC_OWASP, check_timeouts),
    Rule("R9", "Concurrency group", SRC_OWASP, check_concurrency),
    Rule("R11", "AI agents on untrusted content hold no write token", SRC_AGENT, check_agents),
    Rule("R12", "Explicit, supported runner labels", SRC_LABELS, check_runner_labels),
    Rule("R13", "Jobs with a write token start with harden-runner", SRC_HARDEN, check_harden_runner),
)


_IGNORE = re.compile(r"#\s*actionshelf:\s*ignore\[([\w,\s]+)\]\s*(\S.*)?$")


def ignored_rules(text: str) -> dict[int, set[str]]:
    r"""Return line -> rules ignored on that line by a comment with its reason.

    Like zizmor's `# zizmor: ignore[...]`, a finding is silenced only on the line of the
    comment, and only with a reason after it: `# actionshelf: ignore[R3] actionlint
    v1.7.12 rejects $/`. A comment without a reason ignores nothing.

    Example:
        >>> ignored_rules("a: 1\nb: ./x # actionshelf: ignore[R3] actionlint rejects $/\n")
        {2: {'R3'}}
    """
    out: dict[int, set[str]] = {}
    for number, line in enumerate(text.split("\n"), start=1):
        m = _IGNORE.search(line)
        if m and m.group(2):
            out[number] = {r.strip() for r in m.group(1).split(",") if r.strip()}
    return out


def check_workflow(file: str, text: str) -> list[Finding]:
    """Run every workflow rule on one file.

    Findings silenced by an `# actionshelf: ignore[...]` comment with a reason, on
    their own line, are left out.

    Args:
        file: Repository-relative path, for the findings.
        text: File content.

    Returns:
        Findings sorted by line.
    """
    doc = Document.parse(text)
    ignored = ignored_rules(text)
    findings: list[Finding] = []
    for rule in RULES:
        findings.extend(f for f in rule.check(file, doc) if f.rule not in ignored.get(f.line, set()))
    return sorted(findings, key=lambda f: (f.file, f.line, int(f.rule[1:])))


SRC_LOCKFILE = "https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles"
SRC_COOLDOWN = "https://docs.zizmor.sh/audits/#dependabot-cooldown"


def _cooldown_days(update: CommentedMap) -> int | None:
    """The update's `cooldown.default-days` as a number, or None when unset or not a number."""
    cooldown = update.get("cooldown")
    days = cooldown.get("default-days") if isinstance(cooldown, CommentedMap) else None
    if isinstance(days, bool) or not isinstance(days, int | str):
        return None
    try:
        return int(days)
    except ValueError:
        return None


def check_repository_files(has_workflows: bool, has_lock: bool, dependabot_text: str | None) -> list[Finding]:
    """Repository-level rules (R1 lockfile, R10 Dependabot)."""
    dep = ".github/dependabot.yml"
    findings: list[Finding] = []
    if has_workflows and not has_lock:
        findings.append(
            Finding(
                "R1", ".github/workflows/actions.lock", 1, "no workflow lockfile; run `gh actions-lock`", SRC_LOCKFILE
            )
        )
    if dependabot_text is None:
        if has_workflows:
            findings.append(Finding("R10", dep, 1, "no Dependabot configuration", SRC_COOLDOWN))
        return findings
    try:
        tree = Document.parse(dependabot_text).tree
    except Exception as exc:  # a broken file is itself a finding
        return [*findings, Finding("R10", dep, 1, f"cannot parse: {exc}", SRC_COOLDOWN)]
    updates = tree.get("updates") if isinstance(tree, CommentedMap) else None
    ecosystems = set()
    if isinstance(updates, CommentedSeq):
        for i, u in enumerate(updates):
            if not isinstance(u, CommentedMap):
                continue
            ecosystems.add(str(u.get("package-ecosystem")))
            days = _cooldown_days(u)
            if days is None or days < 7:
                findings.append(
                    Finding(
                        "R10",
                        dep,
                        _line(updates, i),
                        f"`{u.get('package-ecosystem')}`: cooldown below 7 days",
                        SRC_COOLDOWN,
                    )
                )
    if not updates:
        findings.append(Finding("R10", dep, 1, "no `updates` entries", SRC_COOLDOWN))
    elif has_workflows and "github-actions" not in ecosystems:
        findings.append(Finding("R10", dep, 1, "`github-actions` ecosystem missing", SRC_COOLDOWN))
    return findings
