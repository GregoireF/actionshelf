# SPDX-License-Identifier: Apache-2.0
"""Fleet benchmark: what `actionshelf sync` and `doctor --fix` change on real repositories.

For each repository, a throwaway clone (originals are only read) gets:
  1. `doctor` on its current workflows (baseline),
  2. `init` then `sync --force` against a local catalog checkout,
  3. a second sync plan (must be clean: idempotence),
  4. `doctor --fix` on the files sync does not own,
  5. `doctor` again, and a YAML parse of every file written.

Usage:
  uv run python bench/fleet.py --catalog-dir ../actionshelf-catalog ../kiwa ../ship-it ...

Prints a Markdown table (paste it into docs/adr). Nothing leaves the machine.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from ruamel.yaml import YAML

from actionshelf import catalog, fix, manifest, rules, sync
from actionshelf.detect import detect


@dataclass
class Row:
    """One repository of the benchmark: counts before and after each stage."""

    repo: str
    replaced: int = 0
    created: int = 0
    before: int = 0
    after_sync: int = 0
    after_fix: int = 0
    fixes: int = 0
    in_generated: int = 0
    idempotent: bool = False
    yaml_ok: bool = False
    before_by_rule: Counter[str] = field(default_factory=Counter)
    after_by_rule: Counter[str] = field(default_factory=Counter)


def OFFLINE(_repo: str, _ref: str) -> str:
    """The catalog is not published yet: a fixed SHA stands in for its tag."""
    return "0" * 40


def workflow_files(repo: Path) -> list[Path]:
    wf = repo / ".github" / "workflows"
    return sorted([*wf.glob("*.yml"), *wf.glob("*.yaml")]) if wf.is_dir() else []


def doctor(repo: Path) -> list[rules.Finding]:
    files = workflow_files(repo)
    out: list[rules.Finding] = []
    for f in files:
        try:
            out += rules.check_workflow(f.relative_to(repo).as_posix(), f.read_text(encoding="utf-8-sig"))
        except Exception:  # a broken file counts as one finding
            out.append(rules.Finding("PARSE", f.name, 1, "", ""))
    dep = repo / ".github" / "dependabot.yml"
    has_lock = (repo / ".github" / "workflows" / "actions.lock").exists()
    dep_text = dep.read_text(encoding="utf-8-sig") if dep.exists() else None
    return out + rules.check_repository_files(bool(files), has_lock, dep_text)


def bench(src: Path, cat: catalog.Catalog, tmp: Path) -> Row:
    repo = tmp / src.name
    subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(src), str(repo)], check=True)  # noqa: S603, S607
    row = Row(src.name)
    before = doctor(repo)
    row.before, row.before_by_rule = len(before), Counter(f.rule for f in before)

    text = manifest.render_initial("GregoireF/actionshelf-catalog@v0.1.0", detect(repo))
    (repo / manifest.MANIFEST_PATH).write_text(text, encoding="utf-8", newline="\n")
    m = manifest.load(text)
    plan = sync.plan(repo, m, text, cat, detect(repo), repo_name=src.name, force=True, resolve=OFFLINE)
    sync.apply(repo, plan)
    generated = {c.path for c in plan.changes if c.action in ("create", "update")}
    row.replaced = sum(1 for c in plan.changes if c.action == "update")
    row.created = sum(1 for c in plan.changes if c.action == "create")
    row.idempotent = not sync.plan(repo, m, text, cat, detect(repo), repo_name=src.name, resolve=OFFLINE).dirty
    row.after_sync = len(doctor(repo))

    touched = set()
    for f in workflow_files(repo):
        rel = f.relative_to(repo).as_posix()
        if rel in generated:
            continue
        raw = f.read_text(encoding="utf-8-sig")
        new, applied, _ = fix.fix_text(raw.replace("\r\n", "\n"))
        if applied:
            f.write_text(new, encoding="utf-8", newline="\n")
            row.fixes += len(applied)
            touched.add(rel)

    after = doctor(repo)
    row.after_fix, row.after_by_rule = len(after), Counter(f.rule for f in after)
    row.in_generated = sum(1 for f in after if f.file in generated and f.rule != "R1")
    safe = YAML(typ="safe")
    row.yaml_ok = all(safe.load((repo / p).read_text(encoding="utf-8")) for p in generated | touched)
    return row


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--catalog-dir", required=True, type=Path)
    p.add_argument("repos", nargs="+", type=Path)
    args = p.parse_args()
    cat = catalog.load_dir(args.catalog_dir.resolve())
    with tempfile.TemporaryDirectory(prefix="actionshelf-bench-") as tmp:
        rows = [bench(src.resolve(), cat, Path(tmp)) for src in args.repos]

    head = [
        "Repository",
        "Replaced",
        "Added",
        "Before",
        "After sync",
        "Fixes",
        "After fix",
        "In generated",
        "Idempotent",
        "YAML",
    ]
    print("| " + " | ".join(head) + " |")
    print("|" + "---|" * len(head))
    for r in rows:
        cells = [r.repo, r.replaced, r.created, r.before, r.after_sync, r.fixes, r.after_fix, r.in_generated]
        cells += ["yes" if r.idempotent else "NO", "yes" if r.yaml_ok else "NO"]
        print("| " + " | ".join(str(c) for c in cells) + " |")
    before: Counter[str] = Counter()
    after: Counter[str] = Counter()
    for r in rows:
        before.update(r.before_by_rule)
        after.update(r.after_by_rule)
    total = sum(r.before for r in rows), sum(r.after_sync for r in rows), sum(r.after_fix for r in rows)
    print(f"\nTotal findings: {total[0]} -> {total[1]} after sync -> {total[2]} after fix")
    print("Before, by rule: " + ", ".join(f"{k}={v}" for k, v in sorted(before.items())))
    print("After,  by rule: " + ", ".join(f"{k}={v}" for k, v in sorted(after.items())))
    ok = all(r.idempotent and r.yaml_ok and r.in_generated == 0 for r in rows)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
