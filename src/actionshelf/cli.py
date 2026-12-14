# SPDX-License-Identifier: Apache-2.0
"""Command line interface (stdlib argparse: no dependency, see docs/adr/0003-toolchain.md)."""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ruamel.yaml import YAML

from actionshelf import __version__, adopt, baseline, catalog, fix, manifest, policy, rules, sync, yamledit
from actionshelf.detect import detect

DEFAULT_CATALOG = "GregoireF/actionshelf-catalog@v0.1.0"
DOCS_URL = "https://gregoiref.github.io/actionshelf/"


class UsageError(Exception):
    """A command cannot run with what it was given; `main` prints it and exits 2."""


def _repo(args: argparse.Namespace) -> Path:
    return Path(args.repo).resolve()


def cmd_detect(args: argparse.Namespace) -> int:
    """Print the detected stacks and Dependabot ecosystems as JSON."""
    found = detect(_repo(args))
    out = {"stacks": sorted(found.stacks), "ecosystems": {k: sorted(v) for k, v in sorted(found.ecosystems.items())}}
    print(json.dumps(out, indent=2))
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    """Write a first manifest from what the repository contains."""
    repo = _repo(args)
    target = repo / manifest.MANIFEST_PATH
    if target.exists() and not args.force:
        print(f"{target} already exists (use --force to overwrite)", file=sys.stderr)
        return 1
    text = manifest.render_initial(args.catalog, detect(repo))
    if args.dry_run:
        sys.stdout.write(text)
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {target.relative_to(repo).as_posix()}")
    return 0


def _read_manifest(repo: Path) -> tuple[Path, str]:
    path = repo / manifest.MANIFEST_PATH
    if not path.exists():
        raise UsageError(f"{manifest.MANIFEST_PATH.as_posix()} not found; run `actionshelf init` first")
    return path, path.read_text(encoding="utf-8")


def cmd_add(args: argparse.Namespace) -> int:
    """Append catalog entries to the manifest, keeping its comments."""
    path, text = _read_manifest(_repo(args))
    current = manifest.load(text).workflow_names()
    doc = yamledit.Document.parse(text)
    for name in args.names:
        if name in current:
            print(f"{name}: already present")
            continue
        doc = manifest.add_workflow(doc, name)
        current.append(name)
        print(f"{name}: added")
    manifest.load(doc.text)  # still valid
    path.write_text(doc.text, encoding="utf-8", newline="\n")
    return 0


def cmd_remove(args: argparse.Namespace) -> int:
    """Remove catalog entries from the manifest, and only their lines."""
    path, text = _read_manifest(_repo(args))
    doc = yamledit.Document.parse(text)
    for name in args.names:
        names = manifest.load(doc.text).workflow_names()
        if name not in names:
            print(f"{name}: not in the manifest")
            continue
        doc = manifest.remove_workflow(doc, names.index(name))
        print(f"{name}: removed")
    manifest.load(doc.text)  # still valid
    path.write_text(doc.text, encoding="utf-8", newline="\n")
    return 0


def _wanted_fixes(args: argparse.Namespace) -> set[str] | None:
    if not args.rules:
        return None
    if not args.fix:
        raise UsageError("--rules only applies with --fix")
    wanted = {r.strip().upper() for r in args.rules.split(",") if r.strip()}
    unknown = wanted - set(fix.FIXABLE)
    if unknown:
        raise UsageError(f"--rules: cannot fix {', '.join(sorted(unknown))} (fixable: {', '.join(fix.FIXABLE)})")
    return wanted


def _apply_fixes(repo: Path, files: list[Path], wanted: set[str] | None, timeout: int) -> None:
    total = 0
    for f in files:
        raw = f.read_bytes()
        bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig")
        if "# actionshelf-hash: " in text:
            continue  # owned by `actionshelf sync`: fix the catalog instead
        crlf = "\r\n" in text
        new, applied, refused = fix.fix_text(text.replace("\r\n", "\n"), wanted, timeout)
        rel = f.relative_to(repo).as_posix()
        for r in refused:
            print(f"{rel}: not fixed: {r}", file=sys.stderr)
        if not applied:
            continue
        if crlf:
            new = new.replace("\n", "\r\n")
        f.write_bytes((b"\xef\xbb\xbf" if bom else b"") + new.encode("utf-8"))
        for a in applied:
            print(f"fixed {rel}:{a.line}: {a.rule} {a.message}")
        total += len(applied)
    print(f"{total} fix(es) applied\n")


def _rule_order(item: tuple[str, int]) -> tuple[int, str]:
    """Sort R2 before R10; PARSE and other ids last."""
    rule = item[0]
    return (int(rule[1:]), rule) if rule[1:].isdigit() else (10**6, rule)


def _workflow_files(repo: Path) -> list[Path]:
    wf_dir = repo / ".github" / "workflows"
    return sorted([*wf_dir.glob("*.yml"), *wf_dir.glob("*.yaml")]) if wf_dir.is_dir() else []


def _doctor_findings(repo: Path, files: list[Path]) -> list[rules.Finding]:
    findings: list[rules.Finding] = []
    for f in files:
        rel = f.relative_to(repo).as_posix()
        try:
            findings += rules.check_workflow(rel, f.read_text(encoding="utf-8-sig"))
        except Exception as exc:  # a broken file is itself a finding
            findings.append(rules.Finding("PARSE", rel, 1, f"cannot parse: {exc}", ""))
    dep = repo / ".github" / "dependabot.yml"
    lock = repo / ".github" / "workflows" / "actions.lock"
    findings += rules.check_repository_files(
        bool(files), lock.exists(), dep.read_text(encoding="utf-8-sig") if dep.exists() else None
    )
    return findings


def cmd_doctor(args: argparse.Namespace) -> int:
    """Check every workflow (and fix some with `--fix`); exit 1 on findings."""
    repo = _repo(args)
    files = _workflow_files(repo)
    wanted = _wanted_fixes(args)
    if args.fix:
        _apply_fixes(repo, files, wanted, args.timeout)
    findings = _doctor_findings(repo, files)
    if args.format == "json":
        print(json.dumps([asdict(f) for f in findings], indent=2))
    elif args.format == "github":
        # Workflow commands: each finding becomes an annotation on the pull request.
        for f in findings:
            msg = _escape_data(f"{f.message} ({f.source})")
            print(f"::warning file={_escape_property(f.file)},line={f.line},title=actionshelf {f.rule}::{msg}")
    else:
        for f in findings:
            print(f"{f.file}:{f.line}: {f.rule} {f.message}")
        by_rule: dict[str, int] = {}
        for f in findings:
            by_rule[f.rule] = by_rule.get(f.rule, 0) + 1
        summary = ", ".join(f"{k}={v}" for k, v in sorted(by_rule.items(), key=_rule_order)) or "none"
        print(f"\n{len(findings)} finding(s) in {len(files)} workflow(s): {summary}")
    return 1 if findings else 0


def _escape_data(text: str) -> str:
    """Escape the message of a workflow command (GitHub docs: workflow commands)."""
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _escape_property(text: str) -> str:
    """Escape a property value of a workflow command, where `,` and `:` also separate."""
    return _escape_data(text).replace(":", "%3A").replace(",", "%2C")


def cmd_baseline(args: argparse.Namespace) -> int:
    """Report the repository against the OpenSSF OSPS Baseline; exit 1 on a failed control."""
    facts = baseline.gather(_repo(args), args.github)
    results = baseline.evaluate(facts, args.level)
    if args.format == "json":
        rows = [
            {"id": r.control.id, "level": r.control.level, "status": r.status, "evidence": r.evidence} for r in results
        ]
        print(json.dumps({"baseline": baseline.VERSION, "source": baseline.SOURCE, "controls": rows}, indent=2))
    else:
        mark = {"pass": "ok  ", "fail": "FAIL", "manual": "  ? "}
        for r in results:
            if args.verbose or r.status != "manual":
                print(f"{mark[r.status]} L{r.control.level} {r.control.id}  {r.evidence}")
        counts = {s: sum(r.status == s for r in results) for s in ("pass", "fail", "manual")}
        print(
            f"\nOSPS Baseline {baseline.VERSION}, levels 1-{args.level}: "
            f"{counts['pass']} pass, {counts['fail']} fail, {counts['manual']} to check by hand"
            + ("" if args.verbose else " (-v lists them)")
            + ("" if args.github else "; add --github OWNER/REPO for the settings")
        )
    return 1 if any(r.status == "fail" for r in results) else 0


def cmd_policy(args: argparse.Namespace) -> int:
    """Print the smallest event policy the workflows need, or check a saved one."""
    repo = _repo(args)
    if args.check:
        problems = policy.check(repo, _read_input(Path(args.check)))
        for p in problems:
            print(p)
        print(f"{len(problems)} workflow event(s) would be blocked" if problems else "policy covers every workflow")
        return 1 if problems else 0
    if args.explain:
        for event, files in policy.repository_events(repo).items():
            print(f"{event:24} {', '.join(files)}")
        return 0
    print(json.dumps(policy.render(repo, args.enforcement), indent=2))
    return 0


def cmd_catalog_check(args: argparse.Namespace) -> int:
    """Check a catalog checkout for what would fail its callers; exit 1 on problems."""
    problems = catalog.check_dir(Path(args.path).resolve())
    for p in problems:
        print(p)
    print(f"{len(problems)} problem(s)" if problems else "catalog ok")
    return 1 if problems else 0


@dataclass
class _Check:
    name: str
    status: str  # pass, fail or skip
    details: list[str] = field(default_factory=list)


def cmd_check(args: argparse.Namespace) -> int:
    """Run every read-only check that applies to the repository; exit 1 if one fails.

    This is the conformance gate: the rules of `doctor`, generated files in step with the
    manifest (`sync --check`) when there is a manifest, and `catalog-check` when the
    repository is a catalog. Each check reports pass, fail or skip with its details.
    """
    repo = _repo(args)
    checks: list[_Check] = []

    files = _workflow_files(repo)
    findings = _doctor_findings(repo, files)
    details = [f"{f.file}:{f.line}: {f.rule} {f.message}" for f in findings]
    checks.append(_Check("doctor", "fail" if findings else "pass", details))

    path = repo / manifest.MANIFEST_PATH
    if path.exists():
        text = path.read_text(encoding="utf-8")
        m = manifest.load(text)
        cat = _load_catalog(m.catalog, args.catalog_dir)
        result = sync.plan(repo, m, text, cat, detect(repo), repo_name=args.repo_name, resolve=_resolver(args))
        stale = [f"{c.action} {c.path}" for c in result.changes if c.action != "keep"]
        if result.manifest_text is not None:
            stale.append(f"update {manifest.MANIFEST_PATH.as_posix()}")
        checks.append(_Check("sync", "fail" if stale else "pass", stale))
    else:
        checks.append(_Check("sync", "skip", ["no manifest"]))

    if (repo / catalog.CATALOG_FILE).exists():
        problems = catalog.check_dir(repo)
        checks.append(_Check("catalog", "fail" if problems else "pass", problems))
    else:
        checks.append(_Check("catalog", "skip", ["not a catalog"]))

    failed = [c.name for c in checks if c.status == "fail"]
    if args.format == "json":
        print(json.dumps({"ok": not failed, "checks": [asdict(c) for c in checks]}, indent=2))
    else:
        for c in checks:
            print(f"{c.status:4}  {c.name}")
            for d in c.details if c.status == "fail" else []:
                print(f"      {d}")
        print(f"\nfailed: {', '.join(failed)}" if failed else "\nall checks passed")
    return 1 if failed else 0


def cmd_schema(args: argparse.Namespace) -> int:
    """Print the manifest JSON Schema."""
    sys.stdout.write(manifest.json_schema())
    return 0


def _resolver(args: argparse.Namespace) -> sync.Resolver:
    """`--catalog-sha` pins the catalog commit by hand (offline); else `git ls-remote`."""
    sha = getattr(args, "catalog_sha", None)
    if sha:
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise UsageError("--catalog-sha takes a full 40-character commit SHA")
        return lambda _repo, _ref: sha
    return sync.git_resolver


def _read_input(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise UsageError(f"cannot read {path}: {exc.strerror or exc}") from exc


def _load_catalog(spec: str, catalog_dir: str | None) -> catalog.Catalog:
    if catalog_dir:
        return catalog.load_dir(Path(catalog_dir).resolve())
    repo, ref = catalog.parse_ref(spec)
    url = f"https://raw.githubusercontent.com/{repo}/{ref}/{catalog.CATALOG_FILE}"
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            return catalog.load_text(resp.read().decode("utf-8"))
    except OSError as exc:
        raise UsageError(f"cannot fetch {url}: {exc} (use --catalog-dir for a local catalog)") from exc


def cmd_adopt(args: argparse.Namespace) -> int:
    """Hand the workflows the catalog fully covers over to it (replace or delete)."""
    repo = _repo(args)
    path, text = _read_manifest(repo)
    m = manifest.load(text)
    cat = _load_catalog(m.catalog, args.catalog_dir)
    found = detect(repo)
    name = args.repo_name or repo.name
    ours = YAML(typ="safe").load(sync.render_dependabot(m, found, name))
    plan = adopt.plan_adoption(repo, text, cat, {u["package-ecosystem"] for u in ours["updates"]})
    for line in plan.messages:
        print(line)
    if not plan.replace and not plan.delete:
        print("nothing to adopt")
        return 0
    result = sync.plan(
        repo,
        manifest.load(plan.manifest_text),
        plan.manifest_text,
        cat,
        found,
        repo_name=name,
        replace=frozenset(plan.replace),
        remove=frozenset(plan.delete),
        resolve=_resolver(args),
    )
    for c in result.changes:
        if c.action != "keep":
            print(f"{c.action:8} {c.path}" + (f"  ({c.reason})" if c.reason else ""))
    for d in plan.delete:
        print(f"{'delete':8} {d}  (covered by the catalog)")
    if args.dry_run:
        print("\n(dry run: nothing written)")
        return 1 if result.conflicts else 0
    if result.conflicts:
        print(f"\n{len(result.conflicts)} conflict(s): nothing written", file=sys.stderr)
        return 1
    path.write_text(plan.manifest_text, encoding="utf-8", newline="\n")
    sync.apply(repo, result)
    for d in plan.delete:
        (repo / d).unlink(missing_ok=True)
    print("\nnext: review the diff, refresh the lockfile with `gh actions-lock`, commit")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    """Write the generated files, or report what would change (`--check`, `--dry-run`)."""
    repo = _repo(args)
    _, text = _read_manifest(repo)
    m = manifest.load(text)
    cat = _load_catalog(m.catalog, args.catalog_dir)
    result = sync.plan(
        repo, m, text, cat, detect(repo), repo_name=args.repo_name, force=args.force, resolve=_resolver(args)
    )
    for note in result.notes:
        print(f"note: {note}")
    for c in result.changes:
        if c.action != "keep" or args.verbose:
            print(f"{c.action:8} {c.path}" + (f"  ({c.reason})" if c.reason else ""))
        if args.diff and c.action in ("create", "update", "delete", "conflict"):
            sys.stdout.write(c.diff())
    if args.check or args.dry_run:
        if result.dirty:
            print("\nout of date: run `actionshelf sync`" if args.check else "\n(dry run: nothing written)")
        return 1 if (args.check and result.dirty) or result.conflicts else 0
    if result.conflicts:
        print(f"\n{len(result.conflicts)} conflict(s): nothing written", file=sys.stderr)
        return 1
    sync.apply(repo, result)
    written = [c for c in result.changes if c.action in ("create", "update", "delete")]
    if written and any(c.path.startswith(".github/workflows/") for c in written):
        print("\nnext: refresh the lockfile with `gh actions-lock`, then review and commit")
    elif not written and result.manifest_text is None:
        print("up to date")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser of every subcommand."""
    p = argparse.ArgumentParser(
        prog="actionshelf",
        description="Pick workflows from a catalog, keep them current, check them against sourced rules.",
        epilog=(
            "examples:\n"
            "  actionshelf init                      write .github/actionshelf.yml from the repository\n"
            "  actionshelf adopt                     hand existing workflows over to the catalog\n"
            "  actionshelf sync --check              CI: fail when generated files drifted\n"
            "  actionshelf doctor --fix              fix what can be fixed, report the rest\n\n"
            f"docs: {DOCS_URL}"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--version", action="version", version=f"actionshelf {__version__}")
    p.add_argument("-C", "--repo", default=".", help="repository root (default: current directory)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("detect", help="show detected stacks and Dependabot ecosystems")
    s.set_defaults(func=cmd_detect)

    s = sub.add_parser("init", help="write a first .github/actionshelf.yml from what the repository contains")
    s.add_argument(
        "--catalog", default=DEFAULT_CATALOG, help=f"owner/repo@ref of the catalog (default: {DEFAULT_CATALOG})"
    )
    s.add_argument("--dry-run", action="store_true", help="print instead of writing")
    s.add_argument("--force", action="store_true", help="overwrite an existing manifest")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("add", help="add catalog entries to the manifest (comments are kept)")
    s.add_argument("names", nargs="+", metavar="entry", help="catalog entry name")
    s.set_defaults(func=cmd_add)

    s = sub.add_parser("remove", help="remove catalog entries from the manifest")
    s.add_argument("names", nargs="+", metavar="entry", help="catalog entry name")
    s.set_defaults(func=cmd_remove)

    s = sub.add_parser("doctor", help="check every workflow against the rules (read-only unless --fix)")
    s.add_argument(
        "--format",
        choices=["text", "json", "github"],
        default="text",
        help="text (default), json, or github (annotations on the pull request)",
    )
    s.add_argument("--fix", action="store_true", help="fix R5, R7, R8, R9 and R12 in place, then report the rest")
    s.add_argument("--rules", help="with --fix: only these rules, e.g. R12,R8")
    s.add_argument("--timeout", type=int, default=30, help="with --fix: timeout-minutes added by R8 (default 30)")
    s.set_defaults(func=cmd_doctor)

    s = sub.add_parser("sync", help="write workflows and dependabot.yml from the manifest")
    s.add_argument("--catalog-dir", help="use a local catalog checkout instead of fetching the manifest's ref")
    s.add_argument("--catalog-sha", help="commit the catalog version points to (offline; default: git ls-remote)")
    s.add_argument("--repo-name", help="name used to spread schedules (default: directory name)")
    s.add_argument("--check", action="store_true", help="write nothing; exit 1 if anything is out of date")
    s.add_argument("--dry-run", action="store_true", help="write nothing")
    s.add_argument("--diff", action="store_true", help="show a unified diff of each change")
    s.add_argument("--force", action="store_true", help="overwrite hand-edited and hand-written files")
    s.add_argument("-v", "--verbose", action="store_true", help="also list unchanged files")
    s.set_defaults(func=cmd_sync)

    s = sub.add_parser("adopt", help="replace hand-written workflows the catalog fully covers")
    s.add_argument("--catalog-dir", help="use a local catalog checkout")
    s.add_argument("--catalog-sha", help="commit the catalog version points to (offline; default: git ls-remote)")
    s.add_argument("--repo-name", help="name used to spread schedules (default: directory name)")
    s.add_argument("--dry-run", action="store_true", help="write nothing")
    s.set_defaults(func=cmd_adopt)

    s = sub.add_parser("baseline", help="check the repository against the OpenSSF OSPS Baseline")
    s.add_argument(
        "--level", type=int, choices=[1, 2, 3], default=1, help="highest maturity level to check (default 1)"
    )
    s.add_argument("--github", metavar="OWNER/REPO", help="also read the settings from the GitHub API (read-only)")
    s.add_argument("--format", choices=["text", "json"], default="text")
    s.add_argument("-v", "--verbose", action="store_true", help="also list the controls to check by hand")
    s.set_defaults(func=cmd_baseline)

    s = sub.add_parser("policy", help="the smallest Actions event policy the workflows need (JSON for the API)")
    s.add_argument("--enforcement", choices=["active", "evaluate", "disabled"], default="active")
    s.add_argument("--explain", action="store_true", help="list each allowed event with the workflows that use it")
    s.add_argument("--check", metavar="POLICY_JSON", help="fail if a workflow needs an event the saved policy blocks")
    s.set_defaults(func=cmd_policy)

    s = sub.add_parser("catalog-check", help="check a catalog checkout (index, inputs, permissions)")
    s.add_argument("path", nargs="?", default=".", help="catalog repository root (default: current directory)")
    s.set_defaults(func=cmd_catalog_check)

    s = sub.add_parser("check", help="every read-only check in one verdict, for CI and conformance jobs")
    s.add_argument("--format", choices=["text", "json"], default="text")
    s.add_argument("--catalog-dir", help="use a local catalog checkout instead of fetching the manifest's ref")
    s.add_argument("--catalog-sha", help="commit the catalog version points to (offline; default: git ls-remote)")
    s.add_argument("--repo-name", help="name used to spread schedules (default: directory name)")
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("schema", help="print the manifest JSON Schema")
    s.set_defaults(func=cmd_schema)
    return p


def main(argv: list[str] | None = None) -> int:
    """Run the command line.

    Args:
        argv: Arguments without the program name (default: `sys.argv[1:]`).

    Returns:
        The exit status: 0 success, 1 findings or out of date, 2 usage or input error.
    """
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (
        UsageError,
        manifest.ManifestError,
        catalog.CatalogError,
        sync.SyncError,
        yamledit.EditError,
        policy.PolicyError,
        baseline.BaselineError,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
