# SPDX-License-Identifier: Apache-2.0
"""`actionshelf baseline`: a repository against the OpenSSF OSPS Baseline.

The Open Source Project Security Baseline (OpenSSF) lists 64 controls in three maturity
levels. This module reads them from the official checklist, vendored unchanged in
`actionshelf/data/` (version 2026.08.28), so it can never cite a control the Baseline
does not have.

A control is `pass` or `fail` when the repository's files and workflows decide it, or,
given a repository slug, read-only calls to the GitHub API. It is `manual` when only a
person can judge it, and the control's text is shown for that person.

Example:
    >>> controls = load_controls()
    >>> len(controls), controls["OSPS-AC-04.01"].level
    (64, 2)
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

from actionshelf import rules
from actionshelf.detect import detect

VERSION = "2026.08.28"
CHECKLIST = f"osps-baseline-{VERSION}-checklist.md"
SOURCE = "https://baseline.openssf.org/versions/2026-08-28-checklist.md"


class BaselineError(ValueError):
    """`baseline` was given something it cannot read (a malformed repository slug)."""


_CONTROL = re.compile(r"^- \[ \] \*\*(OSPS-[A-Z]{2}-\d{2}\.\d{2})\*\*: (.+)$")


@dataclass(frozen=True)
class Control:
    """One Baseline control, as the official checklist states it."""

    id: str
    level: int
    text: str


@dataclass
class Result:
    """The outcome of one control for one repository.

    Attributes:
        control: The control.
        status: `pass`, `fail` or `manual`.
        evidence: What was checked, or what a person has to check.
    """

    control: Control
    status: str
    evidence: str


def load_controls() -> dict[str, Control]:
    """Return every control of the vendored checklist, by ID, in checklist order."""
    text = resources.files("actionshelf").joinpath("data", CHECKLIST).read_text(encoding="utf-8")
    level = 0
    out: dict[str, Control] = {}
    for line in text.splitlines():
        if line.startswith("## Level "):
            level = int(line.removeprefix("## Level ").strip())
        elif m := _CONTROL.match(line.strip()):
            out[m.group(1)] = Control(m.group(1), level, m.group(2).replace("&#39;", "'"))
    return out


# --- what a check can look at -----------------------------------------------------------


@dataclass
class Repo:
    """The facts checks read, gathered once."""

    root: Path
    workflows: dict[str, str] = field(default_factory=dict)  # relative path -> text
    files: list[str] = field(default_factory=list)  # tracked (or walked) files, POSIX
    api: dict[str, Any] = field(default_factory=dict)  # name -> JSON from the GitHub API

    def find(self, *patterns: str) -> list[str]:
        """Files matching any regex (case-insensitive) on their relative path."""
        regs = [re.compile(p, re.IGNORECASE) for p in patterns]
        return [f for f in self.files if any(r.search(f) for r in regs)]

    def read(self, rel: str) -> str:
        """Return a file's text (empty when unreadable)."""
        try:
            return (self.root / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def _parsed(self) -> list[dict[str, Any]]:
        safe = YAML(typ="safe")
        out = []
        for text in self.workflows.values():
            try:
                data = safe.load(text)
            except Exception:  # noqa: S112 - an unparsable workflow is doctor's business
                continue
            if isinstance(data, dict):
                out.append(data)
        return out

    def workflow_text(self) -> str:
        """Return what the workflows run: every `uses:` and `run:` value, never comments.

        Matching the raw files would count `# SPDX-License-Identifier` as an SBOM step.
        """
        parts: list[str] = []
        for data in self._parsed():
            for job in (data.get("jobs") or {}).values():
                job = job or {}
                parts.append(str(job.get("uses", "")))
                for step in job.get("steps") or []:
                    parts += [str((step or {}).get("uses", "")), str((step or {}).get("run", ""))]
        return "\n".join(p for p in parts if p)

    def releases(self) -> bool:
        """Whether a workflow runs on a `release` event or on pushed tags."""
        for data in self._parsed():
            on = data.get("on", data.get(True))
            if isinstance(on, dict):
                push = on.get("push")
                if "release" in on or (isinstance(push, dict) and "tags" in push):
                    return True
            elif on == "release" or (isinstance(on, list) and "release" in on):
                return True
        return False


def _list_files(root: Path) -> list[str]:
    try:
        out = subprocess.run(  # noqa: S603 - fixed argv
            ["git", "-C", str(root), "ls-files", "-z"],  # noqa: S607 - git from PATH
            capture_output=True,
            check=True,
            timeout=30,
        ).stdout
        return [p for p in out.decode("utf-8", "replace").split("\0") if p]
    except (OSError, subprocess.SubprocessError):
        # No git: skip what a .gitignore would almost always exclude (caches, builds, envs).
        skip = {".git", ".venv", "node_modules", "target", "dist", "build", "site", ".terraform", "__pycache__"}
        skip |= {".pytest_cache", ".ruff_cache", ".mypy_cache", ".cache", ".tox", ".nox"}
        return [
            p.relative_to(root).as_posix()
            for p in root.rglob("*")
            if p.is_file() and not skip & set(p.relative_to(root).parts)
        ]


def _gh(path: str) -> Any:
    """Read one GitHub API resource with `gh api` (read-only); None when unavailable."""
    try:
        out = subprocess.run(  # noqa: S603 - fixed argv, path built from a validated slug
            ["gh", "api", "-H", "X-GitHub-Api-Version: 2022-11-28", path],  # noqa: S607
            capture_output=True,
            check=True,
            timeout=30,
        ).stdout
        return json.loads(out)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None


def gather(root: Path, slug: str | None = None) -> Repo:
    """Collect the files, the workflows and, with *slug*, the GitHub settings.

    Args:
        root: Repository root.
        slug: `owner/repo` to read settings from the GitHub API; None stays offline.

    Raises:
        BaselineError: For a malformed slug.
    """
    repo = Repo(root, files=_list_files(root))
    wf = root / ".github" / "workflows"
    for path in sorted([*wf.glob("*.yml"), *wf.glob("*.yaml")]) if wf.is_dir() else []:
        repo.workflows[path.relative_to(root).as_posix()] = path.read_text(encoding="utf-8-sig")
    if slug:
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", slug):
            raise BaselineError(f"not an owner/repo slug: {slug!r}")
        info = _gh(f"repos/{slug}")
        repo.api["repo"] = info
        if isinstance(info, dict):
            branch = info.get("default_branch", "main")
            repo.api["rules"] = _gh(f"repos/{slug}/rules/branches/{branch}")
            repo.api["pvr"] = _gh(f"repos/{slug}/private-vulnerability-reporting")
    return repo


# --- checks: (status, evidence), or None when the facts are not there ------------------

Check = Callable[[Repo], tuple[str, str] | None]
_OSI = re.compile(
    r"Apache License|MIT License|Permission is hereby granted, free of charge|BSD \d-Clause|"
    r"Redistribution and use in source and binary forms|GNU (Affero |Lesser )?General Public License|"
    r"Mozilla Public License|ISC License|Eclipse Public License|The Unlicense",
    re.IGNORECASE,
)
_UNTRUSTED_EXPR = re.compile(
    r"\$\{\{\s*github\.(event\.(issue\.(title|body)|pull_request\.(title|body|head\.ref|head\.label)|"
    r"comment\.body|review\.body|review_comment\.body|discussion\.(title|body)|head_commit\.(message|author)|"
    r"commits\.[^}]*\.(message|author))|head_ref)\s*\}\}"
)
_BINARY_EXT = re.compile(r"\.(exe|dll|so|dylib|a|o|obj|lib|jar|class|pyc|wasm|bin|msi)$", re.IGNORECASE)


def _workflow_findings(repo: Repo, rule_ids: set[str]) -> list[str]:
    out = []
    for rel, text in repo.workflows.items():
        try:
            out += [f"{f.file}:{f.line} {f.rule}" for f in rules.check_workflow(rel, text) if f.rule in rule_ids]
        except Exception:  # noqa: S112 - an unparsable workflow is doctor's business
            continue
    return out


def _least_privilege(repo: Repo) -> tuple[str, str] | None:
    if not repo.workflows:
        return None
    bad = _workflow_findings(repo, {"R4"})
    return (
        ("fail", "no top-level permissions: " + ", ".join(bad))
        if bad
        else ("pass", "every workflow sets `permissions:`")
    )


def _untrusted_metadata(repo: Repo) -> tuple[str, str] | None:
    if not repo.workflows:
        return None
    hits = []
    safe = YAML(typ="safe")
    for rel, text in repo.workflows.items():
        try:
            data = safe.load(text) or {}
        except Exception:  # noqa: S112 - an unparsable workflow is doctor's business
            continue
        for job in (data.get("jobs") or {}).values():
            for step in (job or {}).get("steps") or []:
                if _UNTRUSTED_EXPR.search(str((step or {}).get("run", ""))):
                    hits.append(rel)
    if hits:
        return "fail", "untrusted event text expanded inside `run:` in " + ", ".join(sorted(set(hits)))
    return "pass", "no title, body, branch name or commit message is expanded inside `run:` (they go through env)"


def _untrusted_code(repo: Repo) -> tuple[str, str] | None:
    if not repo.workflows:
        return None
    bad = _workflow_findings(repo, {"R6", "R11"})
    if bad:
        return "fail", "untrusted input reaches privileged jobs: " + ", ".join(bad)
    return "pass", "no pull_request_target, no agent with a write token on untrusted events"


def _secrets_in_vcs(repo: Repo) -> tuple[str, str] | None:
    scanner = re.search(
        r"gitleaks|trufflehog|actionshelf-catalog/\.github/workflows/secrets\.yml", repo.workflow_text()
    )
    info = repo.api.get("repo") or {}
    pp = ((info.get("security_and_analysis") or {}).get("secret_scanning_push_protection") or {}).get("status")
    if scanner or pp == "enabled":
        found = [
            x for x in ("a secret scanner in CI" if scanner else "", "push protection" if pp == "enabled" else "") if x
        ]
        return "pass", " and ".join(found)
    return "fail", "no secret scanner in the workflows" + ("" if info else " (push protection not checked: offline)")


def _changelog(repo: Repo) -> tuple[str, str] | None:
    hits = repo.find(r"^CHANGELOG(\.md)?$", r"^changelog\.d/", r"^CHANGES(\.md)?$", r"^NEWS(\.md)?$")
    return ("pass", ", ".join(hits[:3])) if hits else ("fail", "no CHANGELOG.md or changelog.d/")


def _signed_release(repo: Repo) -> tuple[str, str] | None:
    if not repo.releases():
        return None
    # gh-action-pypi-publish signs: it produces PEP 740 attestations through trusted publishing.
    # `gh release verify` checks the attestation GitHub signs for an immutable release.
    if re.search(
        r"actions/attest|attest-build-provenance|release-provenance\.yml|cosign sign|"
        r"slsa-github-generator|gh-action-pypi-publish|gh release verify",
        repo.workflow_text(),
    ):
        return "pass", "a release workflow signs or attests its assets"
    return "fail", "release workflows found, none signs or attests the assets"


_BUILDS = re.compile(
    r"\buv build\b|\bgo build\b|goreleaser|cargo (build|dist)|\bdist build\b|dotnet (publish|pack)|"
    r"npm (pack|publish)|docker/build-push-action|\bdocker build\b|python -m build|gradle|mvn |\bmake\b"
)


def _sbom(repo: Repo) -> tuple[str, str] | None:
    # "Each released compiled asset": a release that builds nothing (a composite action,
    # a tag of source only) has no compiled asset; a person judges that case.
    if not repo.releases() or not _BUILDS.search(repo.workflow_text()):
        return None
    if re.search(r"anchore/sbom-action|\bsyft\b|cyclonedx|release-provenance\.yml", repo.workflow_text()):
        return "pass", "a release workflow produces an SBOM"
    return "fail", "no SBOM step in the release workflows"


def _contributing(repo: Repo) -> tuple[str, str] | None:
    hits = repo.find(r"^(\.github/|docs/)?CONTRIBUTING(\.md|\.rst|\.txt)?$")
    return ("pass", hits[0]) if hits else ("fail", "no CONTRIBUTING file (root, .github/ or docs/)")


def _defect_guide(repo: Repo) -> tuple[str, str] | None:
    hits = repo.find(r"^\.github/ISSUE_TEMPLATE/", r"^\.github/ISSUE_TEMPLATE\.md$")
    return ("pass", "issue templates in .github/ISSUE_TEMPLATE") if hits else None


def _dco(repo: Repo) -> tuple[str, str] | None:
    if re.search(
        r"ship check signoff|actionshelf-catalog/\.github/workflows/dco\.yml|tim-actions/dco|Signed-off-by",
        repo.workflow_text(),
    ):
        return "pass", "every commit's sign-off is checked in CI"
    return "fail", "no DCO / sign-off check in the workflows"


def _license_file(repo: Repo) -> tuple[str, str] | None:
    hits = repo.find(r"^(LICENSE|COPYING)(\.[a-z]+|-[A-Z0-9.-]+)?$", r"^LICENSES?/")
    return ("pass", ", ".join(hits[:3])) if hits else ("fail", "no LICENSE, COPYING or LICENSES/ at the root")


def _license_osi(repo: Repo) -> tuple[str, str] | None:
    files = repo.find(r"^(LICENSE|COPYING)(\.[a-z]+|-[A-Z0-9.-]+)?$", r"^LICENSES?/")
    if not files:
        return None
    named = [f for f in files if _OSI.search(repo.read(f))]
    return (
        ("pass", f"OSI-approved text in {', '.join(named[:3])}")
        if named
        else ("fail", "license text not recognized as OSI-approved")
    )


def _dependency_list(repo: Repo) -> tuple[str, str] | None:
    found = detect(repo.root)
    ecos = sorted(set(found.ecosystems) - {"github-actions"})
    return ("pass", "dependency manifests: " + ", ".join(ecos)) if ecos else None


def _no_binaries(repo: Repo) -> tuple[str, str] | None:
    hits = [f for f in repo.files if _BINARY_EXT.search(f) and "fixtures" not in f and "testdata" not in f]
    return (
        ("fail", "binaries in version control: " + ", ".join(hits[:5]))
        if hits
        else ("pass", "no executable or binary artifact tracked")
    )


def _tests_in_ci(repo: Repo) -> tuple[str, str] | None:
    if re.search(
        r"\b(pytest|go test|cargo (nextest|test)|npm (run )?test|pnpm test|bun test|dotnet test|"
        r"just test|make test|tofu test|bundle exec rake|rake|brew test-bot)\b"
        # A project script that runs the tests, such as ./build/coverage.ps1.
        r"|\S*(test|coverage)\S*\.(ps1|sh|py|rb)\b",
        repo.workflow_text(),
    ):
        return "pass", "a workflow runs an automated test suite"
    return "fail", "no test command found in the workflows"


def _security_md(repo: Repo) -> str:
    hits = repo.find(r"^(\.github/|docs/)?SECURITY\.md$")
    return repo.read(hits[0]) if hits else ""


def _security_contacts(repo: Repo) -> tuple[str, str] | None:
    text = _security_md(repo)
    if not text:
        return "fail", "no SECURITY.md (root, .github/ or docs/)"
    if re.search(r"@|security/advisories|vulnerability reporting", text):
        return "pass", "SECURITY.md names where to report"
    return "fail", "SECURITY.md has no contact or reporting link"


def _cvd_policy(repo: Repo) -> tuple[str, str] | None:
    text = _security_md(repo)
    if text and re.search(r"\b\d+\s*(business\s+)?(days?|hours?|weeks?)\b", text, re.IGNORECASE):
        return "pass", "SECURITY.md states a response time"
    return "fail", "no response timeframe in SECURITY.md"


def _private_reporting(repo: Repo) -> tuple[str, str] | None:
    pvr = repo.api.get("pvr")
    if isinstance(pvr, dict):
        return (
            ("pass", "private vulnerability reporting is enabled")
            if pvr.get("enabled")
            else ("fail", "private vulnerability reporting is off")
        )
    if re.search(r"security/advisories/new|private vulnerability reporting", _security_md(repo), re.IGNORECASE):
        return "pass", "SECURITY.md points to private vulnerability reporting (setting not checked: offline)"
    return None


def _sca_gate(repo: Repo) -> tuple[str, str] | None:
    if re.search(r"dependency-review", repo.workflow_text()):
        return "pass", "dependency review runs on pull requests"
    return "fail", "no dependency review on pull requests"


def _sast_gate(repo: Repo) -> tuple[str, str] | None:
    if re.search(r"codeql|semgrep", repo.workflow_text(), re.IGNORECASE):
        return "pass", "a SAST tool runs in CI"
    return "fail", "no SAST (CodeQL, Semgrep) in the workflows"


def _threat_model(repo: Repo) -> tuple[str, str] | None:
    hits = repo.find(r"threat[-_ ]?model")
    return ("pass", hits[0]) if hits else None


def _verify_docs(repo: Repo) -> tuple[str, str] | None:
    # Only where users look for it; a decision record mentioning a command does not count.
    for f in repo.find(r"^README\.md$", r"^(\.github/|docs/)?SECURITY\.md$", r"^docs/how-to/.*verif.*\.md$"):
        if re.search(
            r"gh attestation verify|cosign verify|slsa-verifier|pypi.*attestation", repo.read(f), re.IGNORECASE
        ):
            return "pass", f"{f} explains how to verify release assets"
    return None


def _public(repo: Repo) -> tuple[str, str] | None:
    info = repo.api.get("repo")
    if not isinstance(info, dict):
        return None
    return (
        ("pass", info.get("html_url", "public")) if not info.get("private") else ("fail", "the repository is private")
    )


def _rule_types(repo: Repo) -> list[dict[str, Any]] | None:
    rules_ = repo.api.get("rules")
    return rules_ if isinstance(rules_, list) else None


def _no_direct_commits(repo: Repo) -> tuple[str, str] | None:
    r = _rule_types(repo)
    if r is None:
        return None
    return (
        ("pass", "a ruleset requires pull requests")
        if any(x.get("type") == "pull_request" for x in r)
        else ("fail", "no rule requires pull requests on the default branch")
    )


def _no_deletion(repo: Repo) -> tuple[str, str] | None:
    r = _rule_types(repo)
    if r is None:
        return None
    return (
        ("pass", "a ruleset blocks deletion")
        if any(x.get("type") == "deletion" for x in r)
        else ("fail", "no rule blocks deleting the default branch")
    )


def _status_checks(repo: Repo) -> tuple[str, str] | None:
    r = _rule_types(repo)
    if r is None:
        return None
    return (
        ("pass", "required status checks")
        if any(x.get("type") == "required_status_checks" for x in r)
        else ("fail", "no required status checks")
    )


def _approvals(repo: Repo) -> tuple[str, str] | None:
    r = _rule_types(repo)
    if r is None:
        return None
    for x in r:
        if (
            x.get("type") == "pull_request"
            and int((x.get("parameters") or {}).get("required_approving_review_count", 0)) >= 1
        ):
            return "pass", "pull requests need an approval"
    return "fail", "no required approval (a single maintainer cannot meet this control)"


CHECKS: dict[str, Check] = {
    "OSPS-AC-03.01": _no_direct_commits,
    "OSPS-AC-03.02": _no_deletion,
    "OSPS-AC-04.01": _least_privilege,
    "OSPS-AC-04.02": _least_privilege,
    "OSPS-BR-01.01": _untrusted_metadata,
    "OSPS-BR-01.03": _untrusted_code,
    "OSPS-BR-04.01": _changelog,
    "OSPS-BR-06.01": _signed_release,
    "OSPS-BR-07.01": _secrets_in_vcs,
    "OSPS-DO-02.01": _defect_guide,
    "OSPS-DO-03.01": _verify_docs,
    "OSPS-GV-03.01": _contributing,
    "OSPS-LE-01.01": _dco,
    "OSPS-LE-02.01": _license_osi,
    "OSPS-LE-03.01": _license_file,
    "OSPS-QA-01.01": _public,
    "OSPS-QA-02.01": _dependency_list,
    "OSPS-QA-02.02": _sbom,
    "OSPS-QA-03.01": _status_checks,
    "OSPS-QA-05.01": _no_binaries,
    "OSPS-QA-05.02": _no_binaries,
    "OSPS-QA-06.01": _tests_in_ci,
    "OSPS-QA-07.01": _approvals,
    "OSPS-SA-03.02": _threat_model,
    "OSPS-VM-01.01": _cvd_policy,
    "OSPS-VM-02.01": _security_contacts,
    "OSPS-VM-03.01": _private_reporting,
    "OSPS-VM-05.03": _sca_gate,
    "OSPS-VM-06.02": _sast_gate,
}


def evaluate(repo: Repo, level: int = 3) -> list[Result]:
    """Return one result per control up to *level*, in checklist order.

    A check that has no facts to judge from (offline, no release workflow...) leaves
    the control `manual`, with the control's text as what a person must check.
    """
    out = []
    for control in load_controls().values():
        if control.level > level:
            continue
        check = CHECKS.get(control.id)
        verdict = check(repo) if check else None
        if verdict is None:
            out.append(Result(control, "manual", control.text))
        else:
            out.append(Result(control, *verdict))
    return out
