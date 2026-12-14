# SPDX-License-Identifier: Apache-2.0
"""`actionshelf adopt`: map a repository's hand-written workflows onto catalog entries.

A hand-written workflow is matched by what it does, meaning the actions and commands
that define each catalog entry, and not by its file name.

A file whose jobs are all covered by entries is replaced by the generated caller of the
same name, or deleted when the caller has another name. A file with a job the catalog
does not cover is reported and left alone, so no feature is lost. A file that matches
nothing stays as it is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ruamel.yaml.comments import CommentedMap, CommentedSeq

from actionshelf import emit, sync
from actionshelf import manifest as manifest_mod
from actionshelf.catalog import Catalog
from actionshelf.yamledit import Document

_LEVEL = {"none": 0, "read": 1, "write": 2}


def _within(job: CommentedMap, granted: dict[str, str]) -> bool:
    """The job asks for no more than the catalog entry grants."""
    perms = job.get("permissions")
    if perms is None or perms == {}:
        return True
    if not isinstance(perms, CommentedMap):
        return False  # read-all / write-all
    return all(_LEVEL.get(str(v), 2) <= _LEVEL.get(granted.get(str(k), "none"), 0) for k, v in perms.items())


# Entry -> patterns; a job belongs to the entry when one pattern matches a step
# (`uses:` or `run:`). ADR 0006 gives the workflows they were measured on.
SIGNATURES: dict[str, tuple[str, ...]] = {
    "zizmor": (r"^zizmorcore/zizmor-action@", r"rhysd/actionlint", r"\bactionlint\b"),
    "actions-lock": (r"\bgh actions-lock\b",),
    "codeql": (r"^github/codeql-action/(init|analyze)@",),
    "scorecard": (r"^ossf/scorecard-action@",),
    "dependency-review": (r"^actions/dependency-review-action@",),
    "dependabot-automerge": (r"^dependabot/fetch-metadata@", r"gh pr merge --auto"),
    "stale": (r"^actions/stale@", r"^dessant/lock-threads@"),
    "pr-title": (r"/actions/check-title(@|$)", r"^amannn/action-semantic-pull-request@"),
    "dco": (r"\bship check signoff\b", r"^tim-actions/dco@", r"Signed-off-by"),
    "links": (r"^lycheeverse/lychee-action@",),
    "keepalive": (r"actions/workflows/\S+/enable",),
    "changelog": (r"tools/releasenotes\S* -check",),
    "license-headers": (r"^GregoireF/addlicense-action@", r"\baddlicense\b.*--check"),
    "secrets": (r"^gitleaks/gitleaks-action@", r"\bgitleaks (git|detect)\b"),
    "labels": (r"\bship sync\b", r"^EndBug/label-sync@", r"^crazy-max/ghaction-github-labeler@"),
    "pr-labels": (r"\bship label\b",),
    "branch-name": (r"\bship check branch\b",),
    "heal": (r"\bgh run rerun\b",),
}
# Entry input <- (action prefix, `with:` key) of the hand-written step it comes from, so
# adopting a workflow keeps its settings, such as a license template passed to addlicense.
INPUT_SOURCES: dict[str, dict[str, tuple[str, str]]] = {
    "license-headers": {"args": ("GregoireF/addlicense-action@", "args")},
    "dependency-review": {"fail-on-severity": ("actions/dependency-review-action@", "fail-on-severity")},
    "stale": {
        "days-before-stale": ("actions/stale@", "days-before-stale"),
        "days-before-issue-close": ("actions/stale@", "days-before-issue-close"),
    },
}

# Steps that never decide what a job is.
_NEUTRAL = (
    r"^actions/checkout@",
    r"^step-security/harden-runner@",
    r"^actions/setup-go@",
    r"^github/codeql-action/upload-sarif@",
    r"\bgo install github\.com/GregoireF/ship-it/",
    r"^\./actions/check-title$",
)


@dataclass
class FileMatch:
    """What one hand-written workflow is, in catalog terms.

    Attributes:
        path: Repository-relative path of the workflow.
        entries: Catalog entries its jobs are.
        unmatched_jobs: Jobs no entry explains; any of them makes the file `partial`.
        inputs: Per entry, settings read from the file that differ from the defaults.
    """

    path: str
    entries: set[str] = field(default_factory=set)
    unmatched_jobs: list[str] = field(default_factory=list)
    inputs: dict[str, dict[str, object]] = field(default_factory=dict)  # entry -> carried inputs
    notes: list[str] = field(default_factory=list)  # behavior the catalog entry changes

    @property
    def status(self) -> str:
        """`replace`, `partial` or `keep` (no entry matched)."""
        if not self.entries:
            return "keep"
        return "partial" if self.unmatched_jobs else "replace"


def _step_texts(job: CommentedMap) -> list[str]:
    steps = job.get("steps")
    out: list[str] = []
    if isinstance(steps, CommentedSeq):
        for step in steps:
            if isinstance(step, CommentedMap):
                for key in ("uses", "run"):
                    if key in step:
                        out.append(str(step[key]).strip())
    return out


def classify_job(job: CommentedMap) -> str | None:
    """The catalog entry this job is, or None when it does something else too."""
    found: set[str] = set()
    for text in _step_texts(job):
        hits = {e for e, pats in SIGNATURES.items() if any(re.search(p, text) for p in pats)}
        if hits:
            found |= hits
        elif not any(re.search(p, text) for p in _NEUTRAL):
            return None  # a step no entry explains: the job does more than the entry
    if len(found) != 1:
        return None
    entry = found.pop()
    if entry == "scorecard" and _publishes_scorecard(job):
        return "scorecard-publish"  # publishing needs the entry that holds an OIDC token
    return entry


def _scorecard_publish_value(job: CommentedMap) -> str:
    """The `publish_results` of the job's Scorecard step, as written (`false` when absent)."""
    for step in job.get("steps") or []:
        if isinstance(step, CommentedMap) and str(step.get("uses", "")).startswith("ossf/scorecard-action@"):
            with_ = step.get("with")
            return str(with_.get("publish_results", "false")) if isinstance(with_, CommentedMap) else "false"
    return "false"


def _publishes_scorecard(job: CommentedMap) -> bool:
    """Whether the job's Scorecard step publishes (or may publish) to the public API."""
    return _scorecard_publish_value(job).strip().lower() != "false"  # true, or an expression


def _carried_inputs(entry: str, job: CommentedMap, catalog: Catalog) -> dict[str, object]:
    """Inputs of *entry* read from the hand-written job, when they differ from the defaults.

    An expression (`${{ ... }}`) cannot be carried: it is skipped, and the default applies.
    """
    out: dict[str, object] = {}
    steps = job.get("steps")
    if not isinstance(steps, CommentedSeq):
        return out
    for key, (prefix, with_key) in INPUT_SOURCES.get(entry, {}).items():
        spec = catalog.entries[entry].inputs.get(key)
        if spec is None:
            continue
        for step in steps:
            with_ = step.get("with") if isinstance(step, CommentedMap) else None
            if not (str(step.get("uses", "")).startswith(prefix) and isinstance(with_, CommentedMap)):
                continue
            if with_key not in with_:
                continue
            value = _plain(with_[with_key])
            if isinstance(value, str) and "${{" in value:
                continue
            if spec.type == "number" and isinstance(value, str) and value.lstrip("-").isdigit():
                value = int(value)
            if spec.type == "boolean" and isinstance(value, str) and value.lower() in ("true", "false"):
                value = value.lower() == "true"
            if value != spec.default:
                out[key] = value
    return out


def match_file(rel: str, text: str, catalog: Catalog) -> FileMatch:
    """Match one workflow file job by job.

    A job counts for an entry only if it asks for no more permissions than the entry
    grants; otherwise the catalog version could not do the same thing.

    Args:
        rel: Repository-relative path, for the report.
        text: File content.
        catalog: The catalog index.

    Returns:
        The match, with the settings to carry as inputs.
    """
    m = FileMatch(rel)
    tree = Document.parse(text).tree
    jobs = tree.get("jobs") if isinstance(tree, CommentedMap) else None
    if not isinstance(jobs, CommentedMap):
        return m
    for name, job in jobs.items():
        entry = classify_job(job) if isinstance(job, CommentedMap) else None
        if entry and entry in catalog.entries and _within(job, catalog.entries[entry].permissions):
            m.entries.add(entry)
            if entry == "scorecard-publish" and "${{" in str(_scorecard_publish_value(job)):
                m.notes.append(
                    f"job `{name}` published only when {_scorecard_publish_value(job)}; "
                    "scorecard-publish always publishes (use `scorecard` to keep results private)"
                )
            carried = _carried_inputs(entry, job, catalog)
            if carried:
                m.inputs.setdefault(entry, {}).update(carried)
        else:
            m.unmatched_jobs.append(str(name))
    return m


# Keys the solo-safe profile rewrites itself (its own values replace the hand-written ones).
_DEPENDABOT_KEYS = {"package-ecosystem", "directory", "directories", "schedule", "cooldown", "groups", "commit-message"}
# Keys carried over into the manifest (`dependabot.labels`, `.open-pull-requests-limit`, `.ignore`).
_CARRIED = {"labels", "open-pull-requests-limit", "ignore"}


@dataclass
class DependabotSettings:
    """What a hand-written dependabot.yml holds that the manifest can carry.

    Attributes:
        labels: Labels shared by every update entry (None when there are none).
        limit: `open-pull-requests-limit` shared by every entry (None when unset).
        ignore: Ignore rules, each tagged with its ecosystem unless all entries share it.
        losses: What a replacement would still lose; empty means safe to replace.
    """

    labels: list[str] | None = None
    limit: int | None = None
    ignore: list[dict[str, object]] = field(default_factory=list)
    losses: list[str] = field(default_factory=list)


def _plain(value: object) -> object:
    """Convert ruamel containers to plain lists and dicts."""
    if isinstance(value, CommentedMap):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, CommentedSeq):
        return [_plain(v) for v in value]
    return value


def read_dependabot(text: str, generated_ecosystems: set[str]) -> DependabotSettings:
    """Read a hand-written dependabot.yml into manifest settings.

    Labels and limits are carried only when every update entry agrees on them (the
    manifest holds one value); ignore rules keep their ecosystem. Anything else outside
    the profile (registries, `allow`, per-ecosystem labels...) is a loss.

    Args:
        text: The hand-written dependabot.yml.
        generated_ecosystems: Ecosystems the profile would configure.

    Returns:
        The settings and the losses.
    """
    out = DependabotSettings()
    tree = Document.parse(text).tree
    if not isinstance(tree, CommentedMap):
        out.losses.append("not a mapping")
        return out
    out.losses += [f"top-level `{k}`" for k in tree if k not in ("version", "updates")]
    updates = tree.get("updates")
    if not isinstance(updates, CommentedSeq):
        out.losses.append("no `updates` list")
        return out
    labels: set[tuple[str, ...]] = set()
    limits: set[int | None] = set()
    rules: list[tuple[str, dict[str, object]]] = []
    ecos: list[str] = []
    for u in updates:
        if not isinstance(u, CommentedMap):
            continue
        eco = str(u.get("package-ecosystem"))
        ecos.append(eco)
        out.losses += [f"`{eco}`: `{k}`" for k in u if k not in _DEPENDABOT_KEYS | _CARRIED]
        if eco not in generated_ecosystems:
            out.losses.append(f"`{eco}` is not detected")
        labels.add(tuple(str(x) for x in u.get("labels") or []))
        limit = u.get("open-pull-requests-limit")
        limits.add(int(limit) if limit is not None else None)
        for rule in u.get("ignore") or []:
            plain = _plain(rule)
            if isinstance(plain, dict):
                rules.append((eco, plain))
    if len(labels) > 1:
        out.losses.append("labels differ between ecosystems")
    elif labels and (only := next(iter(labels))):
        out.labels = list(only)
    if len(limits) > 1:
        out.losses.append("open-pull-requests-limit differs between ecosystems")
    elif limits and (lim := next(iter(limits))) is not None:
        out.limit = lim
    seen: list[dict[str, object]] = []
    for eco, rule in rules:
        shared = all((e, rule) in rules for e in ecos)
        tagged = dict(rule) if shared else {**rule, "ecosystem": eco}
        if tagged not in seen:
            seen.append(tagged)
    out.ignore = seen
    return out


def dependabot_losses(text: str, generated_ecosystems: set[str]) -> list[str]:
    """Return what replacing this dependabot.yml would lose (empty: safe to replace)."""
    return read_dependabot(text, generated_ecosystems).losses


@dataclass
class Adoption:
    """What `adopt` would do: a new manifest, files to replace or delete, and why.

    Attributes:
        manifest_text: The manifest with adopted entries and Dependabot settings.
        replace: Hand-written paths sync may overwrite (same path as a generated file).
        delete: Hand-written paths fully covered by a generated file elsewhere.
        messages: One line per decision, printed by the CLI.
    """

    manifest_text: str
    replace: set[str] = field(default_factory=set)
    delete: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)


def plan_adoption(repo: Path, manifest_text: str, catalog: Catalog, generated_ecosystems: set[str]) -> Adoption:
    """Decide, file by file, what the catalog takes over.

    Args:
        repo: Repository root.
        manifest_text: Current manifest text (comments are kept).
        catalog: The catalog index.
        generated_ecosystems: Ecosystems the Dependabot profile would configure.

    Returns:
        The adoption; pass `replace` and `delete` to `sync.plan`.
    """
    m = manifest_mod.load(manifest_text)
    doc = Document.parse(manifest_text)
    out = Adoption(manifest_text)
    present = m.workflow_names()

    def drop(entry: str, why: str) -> None:
        nonlocal doc
        names = manifest_mod.load(doc.text).workflow_names()
        if entry in names:
            doc = manifest_mod.remove_workflow(doc, names.index(entry))
            present.remove(entry)
            out.messages.append(f"skip     {entry}: {why}; entry left out of the manifest")

    partial_entries: set[str] = set()
    for fm in scan(repo, catalog):
        if fm.status == "keep":
            continue
        if fm.status == "partial":
            out.messages.append(
                f"partial  {fm.path}: {', '.join(sorted(fm.entries))}; jobs left alone: {', '.join(fm.unmatched_jobs)}"
            )
            partial_entries |= fm.entries
            continue
        out.messages.append(f"adopt    {fm.path} -> {', '.join(sorted(fm.entries))}")
        generated_paths = set()
        for entry in sorted(fm.entries):
            managed = catalog.entries[entry].managed_by == "dependabot.automerge" and m.dependabot.automerge
            if entry not in present and not managed:
                inputs = fm.inputs.get(entry)
                doc = manifest_mod.add_workflow(doc, {entry: inputs} if inputs else entry)
                present.append(entry)
                if inputs:
                    out.messages.append(f"         {entry}: settings carried: {emit.flow(inputs)}")
            elif fm.inputs.get(entry):
                current = manifest_mod.load(doc.text)
                index = current.workflow_names().index(entry)
                if isinstance(current.workflows[index], str):  # bare name: take the settings
                    doc = manifest_mod.remove_workflow(doc, index)
                    doc = manifest_mod.add_workflow(doc, {entry: fm.inputs[entry]})
                    out.messages.append(f"         {entry}: settings carried: {emit.flow(fm.inputs[entry])}")
                else:
                    out.messages.append(f"         {entry}: the manifest already sets inputs; they win")
            generated_paths.add(sync.path_for(entry, catalog.entries[entry]))
        if fm.path in generated_paths:
            out.replace.add(fm.path)  # same path: the generated file takes its place
        else:
            out.delete.append(fm.path)  # covered by a generated file elsewhere
        # An adopted entry replaces the ones that do the same job another way.
        for entry in sorted(fm.entries):
            for other in catalog.entries[entry].excludes:
                if other in present:
                    names = manifest_mod.load(doc.text).workflow_names()
                    doc = manifest_mod.remove_workflow(doc, names.index(other))
                    present.remove(other)
                    out.messages.append(f"         {other}: replaced by {entry} (they do the same job)")
        out.messages.extend(f"         note: {n}" for n in fm.notes)

    # A kept file already does these entries: running both would duplicate the work.
    for entry in sorted(partial_entries):
        drop(entry, "a hand-written workflow already does it and more")
    # A non-grouped entry whose file name is taken by a kept hand-written workflow.
    for entry in list(present):
        if entry not in catalog.entries:
            continue
        rel = sync.path_for(entry, catalog.entries[entry])
        target = repo / rel
        if rel in out.replace or rel in out.delete or not target.exists():
            continue
        if sync.HASH_MARK not in target.read_text(encoding="utf-8-sig"):
            drop(entry, f"{rel} is hand-written and kept")

    dep = repo / sync.DEPENDABOT
    if dep.exists() and sync.HASH_MARK not in (dep_text := dep.read_text(encoding="utf-8-sig")):
        settings = read_dependabot(dep_text, generated_ecosystems)
        rel = sync.DEPENDABOT.as_posix()
        if settings.losses:
            out.messages.append(f"partial  {rel}: kept, replacing it would lose {', '.join(settings.losses)}")
            if m.dependabot.profile != "manual":
                doc = manifest_mod.set_dependabot(doc, "profile", "manual", replace=True)
                out.messages.append("         dependabot.profile set to `manual`: sync leaves dependabot.yml alone")
        else:
            carried = []
            for key, value in (
                ("labels", settings.labels),
                ("open-pull-requests-limit", settings.limit),
                ("ignore", settings.ignore or None),
            ):
                section = doc.tree.get("dependabot") if isinstance(doc.tree, CommentedMap) else None
                if value is not None and not (isinstance(section, CommentedMap) and key in section):
                    doc = manifest_mod.set_dependabot(doc, key, emit.flow(value))
                    carried.append(key)
            out.replace.add(rel)
            extra = f" (carried into the manifest: {', '.join(carried)})" if carried else ""
            out.messages.append(f"adopt    {rel} -> solo-safe profile{extra}")
    out.manifest_text = doc.text
    return out


def scan(repo: Path, catalog: Catalog) -> list[FileMatch]:
    """Match every hand-written workflow of a repository.

    Generated files (with an ownership header) and unparsable files are skipped.

    Args:
        repo: Repository root.
        catalog: The catalog index.

    Returns:
        One match per hand-written workflow, sorted by path.
    """
    wf = repo / ".github" / "workflows"
    out: list[FileMatch] = []
    if not wf.is_dir():
        return out
    for path in sorted([*wf.glob("*.yml"), *wf.glob("*.yaml")]):
        text = path.read_text(encoding="utf-8-sig")
        if "# actionshelf-hash: " in text:
            continue  # already generated
        try:
            out.append(match_file(path.relative_to(repo).as_posix(), text, catalog))
        except Exception:  # noqa: S112 - an unparsable file is left alone
            continue
    return out
