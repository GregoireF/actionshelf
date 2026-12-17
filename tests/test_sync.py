# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from actionshelf import catalog, manifest, rules, sync
from actionshelf.cli import main
from actionshelf.detect import detect

FIXTURE = Path(__file__).parent / "fixtures" / "catalog" / "catalog.yml"
SIBLING = Path(__file__).parents[2] / "actionshelf-catalog"


def load_catalog() -> catalog.Catalog:
    return catalog.load_text(FIXTURE.read_text(encoding="utf-8"))


def fake_sha(_repo: str, ref: str) -> str:
    """A deterministic stand-in for `git ls-remote`: one SHA per version."""
    return hashlib.sha1(ref.encode()).hexdigest()  # noqa: S324 - not security, a fixture


def pin(version: str) -> str:
    """How a caller pins the catalog: full SHA, version in a comment (Dependabot's format)."""
    return f"@{fake_sha('', version)} # {version}"


def make_repo(tmp_path: Path, workflows: list[str]) -> Path:
    repo = tmp_path / "demo"
    (repo / ".github").mkdir(parents=True)
    (repo / "go.mod").write_text("module example.com/x\n", encoding="utf-8")
    lines = ["version: 1", "catalog: GregoireF/actionshelf-catalog@v0.1.0", "workflows:"]
    lines += [f"  - {w}" for w in workflows]
    lines += ["dependabot:", "  automerge: [patch, minor]"]
    (repo / manifest.MANIFEST_PATH).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return repo


def run(repo: Path, *, force: bool = False) -> sync.Plan:
    text = (repo / manifest.MANIFEST_PATH).read_text(encoding="utf-8")
    result = sync.plan(repo, manifest.load(text), text, load_catalog(), detect(repo), force=force, resolve=fake_sha)
    if not result.conflicts:
        sync.apply(repo, result)
    return result


def actions(result: sync.Plan) -> dict[str, str]:
    return {c.path: c.action for c in result.changes}


def test_fixture_matches_the_local_catalog():
    if not (SIBLING / "catalog.yml").is_file():
        pytest.skip("no ../actionshelf-catalog checkout with a catalog.yml")
    assert (SIBLING / "catalog.yml").read_text(encoding="utf-8") == FIXTURE.read_text(encoding="utf-8")
    catalog.load_dir(SIBLING)  # every entry has its reusable workflow


def test_init_suggestions_exist_in_catalog():
    names = set(load_catalog().entries)
    for suggested in manifest._SUGGEST.values():
        assert set(suggested) <= names


GROUPED = ".github/workflows/actionshelf.yml"


def read(repo: Path, rel: str) -> str:
    return (repo / rel).read_text(encoding="utf-8")


def test_create_then_idempotent(tmp_path):
    repo = make_repo(tmp_path, ["zizmor", "codeql", "stale"])
    first = actions(run(repo))
    assert first == {
        ".github/dependabot.yml": "create",
        GROUPED: "create",  # zizmor, codeql, dependabot-automerge and the gate
        ".github/workflows/stale.yml": "create",  # schedules only: its own caller
    }
    second = run(repo)
    assert not second.dirty
    assert set(actions(second).values()) == {"keep"}


def test_generated_files_are_valid_and_pass_doctor(tmp_path):
    names: list[str] = []
    for n, e in load_catalog().entries.items():
        if e.kind == "workflow" and e.status == "stable" and not set(e.excludes) & set(names):
            names.append(n)  # one of each pair doing the same job (scorecard / scorecard-publish)
    repo = make_repo(tmp_path, names)
    run(repo)
    for path in (repo / ".github" / "workflows").glob("*.yml"):
        text = path.read_text(encoding="utf-8")
        assert YAML(typ="safe").load(text)["jobs"]
        assert rules.check_workflow(path.name, text) == [], path.name
    dep = read(repo, ".github/dependabot.yml")
    assert rules.check_repository_files(True, True, dep) == []


def test_grouped_workflow_and_gate(tmp_path):
    repo = make_repo(tmp_path, ["zizmor", "codeql", "pr-title", "dco"])
    run(repo)
    data = YAML(typ="safe").load(read(repo, GROUPED))
    jobs = data["jobs"]
    assert set(jobs) == {"zizmor", "codeql", "pr-title", "dco", "dependabot-automerge", "gate"}
    gate = jobs["gate"]
    assert gate["if"] == "always()"
    assert set(gate["needs"]) == set(jobs) - {"gate"}
    assert gate["steps"][0]["uses"] == sync.GATE_ACTION
    # The union of the activity types, and every pull request job runs on all of them: a
    # run started by a title edit must check the code too, or its gate would pass alone.
    assert data["on"]["pull_request"]["types"] == ["opened", "edited", "synchronize", "reopened"]
    assert all("github.event.action" not in job.get("if", "") for job in jobs.values())
    assert "github.event_name == 'pull_request'" in jobs["dco"]["if"]
    # A scheduled CodeQL run must not start the pull request checks.
    assert "schedule" in data["on"]
    assert jobs["dco"]["if"] == "github.event_name == 'pull_request'"
    assert jobs["pr-title"]["if"] == "github.event_name == 'pull_request'"
    assert "vars.CODE_SCANNING" in jobs["codeql"]["if"]


def test_heal_watches_every_other_workflow(tmp_path):
    repo = make_repo(tmp_path, ["zizmor", "stale", "heal"])
    wf = repo / ".github" / "workflows"
    wf.mkdir()
    (wf / "ci.yml").write_text("name: CI\non: push\njobs:\n  a:\n    runs-on: x\n    steps: []\n", encoding="utf-8")
    run(repo)
    heal = YAML(typ="safe").load(read(repo, ".github/workflows/heal.yml"))
    assert heal["on"]["workflow_run"]["workflows"] == ["CI", "actionshelf", "stale"]
    assert "zizmor: ignore[dangerous-triggers]" in read(repo, ".github/workflows/heal.yml")
    # Each watched run gets its own heal run: they all come from the default branch, so a
    # group keyed on the ref would cancel all but the last.
    assert heal["concurrency"]["group"] == "heal-${{ github.event.workflow_run.id || github.ref }}"
    stale = YAML(typ="safe").load(read(repo, ".github/workflows/stale.yml"))
    assert stale["concurrency"]["group"] == "stale-${{ github.event.pull_request.number || github.ref }}"


def test_brick_cannot_be_listed(tmp_path):
    repo = make_repo(tmp_path, ["release-provenance"])
    with pytest.raises(sync.SyncError, match="brick"):
        run(repo)


def test_dependabot_options(tmp_path):
    repo = make_repo(tmp_path, ["zizmor"])
    m = repo / manifest.MANIFEST_PATH
    m.write_text(
        m.read_text(encoding="utf-8")
        + "  labels: [dependencies]\n  open-pull-requests-limit: 3\n"
        + "  ignore:\n    - dependency-name: golang.org/x/*\n      ecosystem: gomod\n"
        + "      update-types: [version-update:semver-major]\n",
        encoding="utf-8",
    )
    run(repo)
    dep = YAML(typ="safe").load(read(repo, ".github/dependabot.yml"))
    by_eco = {u["package-ecosystem"]: u for u in dep["updates"]}
    assert by_eco["gomod"]["ignore"] == [
        {"dependency-name": "golang.org/x/*", "update-types": ["version-update:semver-major"]}
    ]
    assert "ignore" not in by_eco["github-actions"]
    assert all(u["labels"] == ["dependencies"] and u["open-pull-requests-limit"] == 3 for u in dep["updates"])


def test_dependabot_commit_prefix_follows_the_norms(tmp_path):
    repo = make_repo(tmp_path, ["zizmor"])
    run(repo)
    dep = YAML(typ="safe").load(read(repo, ".github/dependabot.yml"))
    by_eco = {u["package-ecosystem"]: u["commit-message"] for u in dep["updates"]}
    assert by_eco["github-actions"] == {"prefix": "👷 ci", "include": "scope"}
    assert by_eco["gomod"] == {"prefix": "📦️ build", "include": "scope"}


def test_dependabot_timezone(tmp_path):
    repo = make_repo(tmp_path, ["zizmor"])
    run(repo)
    dep = YAML(typ="safe").load(read(repo, ".github/dependabot.yml"))
    assert {u["schedule"]["timezone"] for u in dep["updates"]} == {"UTC"}
    m = repo / manifest.MANIFEST_PATH
    m.write_text(m.read_text(encoding="utf-8") + "  timezone: Europe/Paris\n", encoding="utf-8")
    run(repo)
    dep = YAML(typ="safe").load(read(repo, ".github/dependabot.yml"))
    assert {u["schedule"]["timezone"] for u in dep["updates"]} == {"Europe/Paris"}


def test_codeql_languages_from_detected_stacks(tmp_path):
    repo = make_repo(tmp_path, ["codeql"])
    run(repo)
    assert """languages: '["actions","go"]'""" in read(repo, GROUPED)


def test_schedules_spread_and_off_the_hour():
    crons = {sync.cron("weekly", f"repo{i}", "codeql") for i in range(14)}
    assert len(crons) >= 12
    assert all(not c.startswith("0 ") for c in crons)
    assert sync.cron("weekly", "kiwa", "codeql") == sync.cron("weekly", "kiwa", "codeql")


def test_hand_edit_is_a_conflict(tmp_path):
    repo = make_repo(tmp_path, ["zizmor"])
    run(repo)
    path = repo / GROUPED
    path.write_text(
        path.read_text(encoding="utf-8").replace("  pull_request:", "  pull_request:\n    branches: [dev]"),
        encoding="utf-8",
    )
    result = run(repo)
    assert actions(result)[GROUPED] == "conflict"
    with pytest.raises(sync.SyncError):
        sync.apply(repo, result)
    assert "dev" in path.read_text(encoding="utf-8")  # untouched
    assert actions(run(repo, force=True))[GROUPED] == "update"


def test_hand_written_file_is_never_replaced_silently(tmp_path):
    repo = make_repo(tmp_path, ["zizmor"])
    wf = repo / ".github" / "workflows"
    wf.mkdir()
    (wf / "actionshelf.yml").write_text("on: push\njobs: {}\n", encoding="utf-8")
    assert actions(run(repo))[GROUPED] == "conflict"


def test_follows_dependabot_ref_bump(tmp_path):
    repo = make_repo(tmp_path, ["zizmor", "stale"])
    run(repo)
    for path in (repo / ".github" / "workflows").glob("*.yml"):
        path.write_text(path.read_text(encoding="utf-8").replace(pin("v0.1.0"), pin("v0.2.0")), encoding="utf-8")
    result = run(repo)
    assert not result.conflicts
    assert result.notes
    assert "v0.2.0" in result.notes[0]
    assert "catalog: GregoireF/actionshelf-catalog@v0.2.0" in read(repo, str(manifest.MANIFEST_PATH))
    assert pin("v0.2.0") in read(repo, GROUPED)
    assert "# v0.1.0" not in read(repo, GROUPED)
    assert not run(repo).dirty


def test_mixed_refs_stop(tmp_path):
    repo = make_repo(tmp_path, ["zizmor", "stale"])
    run(repo)
    path = repo / GROUPED
    path.write_text(path.read_text(encoding="utf-8").replace(pin("v0.1.0"), pin("v0.2.0")), encoding="utf-8")
    with pytest.raises(sync.SyncError, match="several catalog refs"):
        run(repo)


def test_moving_from_split_to_grouped_deletes_old_callers(tmp_path):
    repo = make_repo(tmp_path, ["zizmor"])
    wf = repo / ".github" / "workflows"
    wf.mkdir()
    body = "name: zizmor\non: push\njobs: {}\n"
    old = (
        f"# Generated by actionshelf from x/y (entry: zizmor).\n# x\n# actionshelf-hash: {sync.body_hash(body)}\n{body}"
    )
    (wf / "zizmor.yml").write_text(old, encoding="utf-8")
    assert actions(run(repo))[".github/workflows/zizmor.yml"] == "delete"


def test_removed_entry_is_deleted(tmp_path):
    repo = make_repo(tmp_path, ["zizmor", "stale"])
    run(repo)
    assert main(["-C", str(repo), "remove", "stale"]) == 0
    assert actions(run(repo))[".github/workflows/stale.yml"] == "delete"
    assert not (repo / ".github" / "workflows" / "stale.yml").exists()


def test_unknown_entry_and_input(tmp_path):
    repo = make_repo(tmp_path, ["nope"])
    with pytest.raises(sync.SyncError, match="not in the catalog"):
        run(repo)
    repo2 = make_repo(tmp_path / "b", [])
    m = repo2 / manifest.MANIFEST_PATH
    m.write_text(m.read_text(encoding="utf-8").replace("workflows:\n", "workflows:\n  - stale: {days: 3}\n"))
    with pytest.raises(sync.SyncError, match="unknown input"):
        run(repo2)


def test_input_type_is_checked(tmp_path):
    repo = make_repo(tmp_path, [])
    m = repo / manifest.MANIFEST_PATH
    m.write_text(
        m.read_text(encoding="utf-8").replace("workflows:\n", "workflows:\n  - stale: {days-before-stale: soon}\n")
    )
    with pytest.raises(sync.SyncError, match="must be a number"):
        run(repo)


def test_cli_check(tmp_path, capsys):
    repo = make_repo(tmp_path, ["zizmor"])
    args = ["-C", str(repo), "sync", "--catalog-dir", str(SIBLING), "--catalog-sha", "a" * 40]
    if not (SIBLING / "catalog.yml").is_file():
        pytest.skip("no ../actionshelf-catalog checkout with a catalog.yml")
    assert main([*args, "--check"]) == 1
    assert main(args) == 0
    assert main([*args, "--check"]) == 0


def test_planned_entry_is_refused(tmp_path):
    repo = make_repo(tmp_path, ["stale"])
    cat = load_catalog()
    cat.entries["stale"].status = "planned"
    text = (repo / manifest.MANIFEST_PATH).read_text(encoding="utf-8")
    with pytest.raises(sync.SyncError, match="planned"):
        sync.plan(repo, manifest.load(text), text, cat, detect(repo), resolve=fake_sha)


def test_merge_group_runs_code_checks_only(tmp_path):
    repo = make_repo(tmp_path, ["zizmor", "pr-title"])
    run(repo)
    data = YAML(typ="safe").load(read(repo, GROUPED))
    assert "merge_group" in data["on"]
    # zizmor runs on every event of the workflow, merge_group included: no condition.
    assert "if" not in data["jobs"]["zizmor"]
    assert "merge_group" not in data["jobs"]["pr-title"]["if"]


def test_callers_pin_the_catalog_by_sha_with_the_version_comment(tmp_path):
    repo = make_repo(tmp_path, ["zizmor", "stale"])
    run(repo)
    for rel in (GROUPED, ".github/workflows/stale.yml"):
        text = read(repo, rel)
        assert pin("v0.1.0") in text
        assert rules.check_workflow(rel, text) == []  # R2 satisfied


def test_hand_bump_of_the_manifest_resolves_the_new_version(tmp_path):
    repo = make_repo(tmp_path, ["zizmor"])
    run(repo)
    m = repo / manifest.MANIFEST_PATH
    m.write_text(m.read_text(encoding="utf-8").replace("@v0.1.0", "@v0.3.0"), encoding="utf-8")
    result = run(repo)
    assert not result.notes  # not mistaken for a Dependabot move
    assert pin("v0.3.0") in read(repo, GROUPED)


def test_tag_pinned_caller_is_reported_by_r2():
    text = "on: push\npermissions: {}\njobs:\n  a:\n    uses: o/r/.github/workflows/x.yml@v1.0.0\n"
    assert {f.rule for f in rules.check_workflow("x.yml", text)} == {"R2", "R9"}


def test_catalog_check_finds_what_would_fail_callers(tmp_path):
    root = tmp_path / "cat"
    wf = root / ".github" / "workflows"
    wf.mkdir(parents=True)
    (root / "catalog.yml").write_text(
        "version: 1\nentries:\n"
        "  bad:\n    description: d\n    triggers: {pull_request: }\n    permissions: {contents: read}\n"
        "    inputs: {level: {type: number, default: 1}, extra: {type: string, default: x}}\n",
        encoding="utf-8",
    )
    (wf / "bad.yml").write_text(
        "on:\n  workflow_call:\n    inputs:\n      level: {type: string}\n      must: {type: string, required: true}\n"
        "jobs:\n  a:\n    permissions: {contents: write, issues: write}\n    runs-on: x\n    steps: []\n",
        encoding="utf-8",
    )
    problems = catalog.check_dir(root)
    assert any("'level' is number in catalog.yml, string" in p for p in problems)
    assert any("'extra' is in catalog.yml but not in the workflow" in p for p in problems)
    assert any("required input 'must'" in p for p in problems)
    assert any("contents: write, catalog.yml grants read" in p for p in problems)
    assert any("issues: write, catalog.yml grants none" in p for p in problems)


def test_the_real_catalog_passes_its_check():
    if not (SIBLING / "catalog.yml").is_file():
        pytest.skip("no ../actionshelf-catalog checkout with a catalog.yml")
    assert catalog.check_dir(SIBLING) == []


def test_heal_list_is_stable_when_sync_replaces_a_named_file(tmp_path):
    repo = make_repo(tmp_path, ["stale", "heal"])
    wf = repo / ".github" / "workflows"
    wf.mkdir()
    (wf / "stale.yml").write_text("name: Close stale\non: push\njobs: {a: {runs-on: x, steps: []}}\n", encoding="utf-8")
    run(repo, force=True)  # replaces the hand-written stale.yml
    assert "Close stale" not in read(repo, ".github/workflows/heal.yml")
    assert not run(repo).dirty


def test_catalog_check_holds_block_mode_to_the_declared_egress(tmp_path):
    root = tmp_path / "cat"
    wf = root / ".github" / "workflows"
    wf.mkdir(parents=True)
    (root / "catalog.yml").write_text(
        "version: 1\nentries:\n  e:\n    description: d\n    triggers: {pull_request: }\n"
        "    permissions: {contents: read}\n    egress: [api.github.com:443]\n",
        encoding="utf-8",
    )
    (wf / "e.yml").write_text(
        "on:\n  workflow_call:\npermissions: {}\njobs:\n  a:\n    permissions: {contents: read}\n    runs-on: x\n"
        "    steps:\n"
        "      - uses: step-security/harden-runner@v2.24.0\n        with:\n          egress-policy: block\n"
        "          allowed-endpoints: >\n            api.github.com:443\n            evil.example:443\n",
        encoding="utf-8",
    )
    assert catalog.check_dir(root) == ["e: job 'a' allows evil.example:443, not in catalog.yml `egress:`"]
    (wf / "e.yml").write_text("on:\n  workflow_call:\npermissions: {contents: read}\njobs: {}\n", encoding="utf-8")
    assert catalog.check_dir(root) == ["e: top-level permissions must be {}, got {'contents': 'read'}"]


def test_two_entries_doing_the_same_job_are_refused(tmp_path):
    repo = make_repo(tmp_path, ["scorecard", "scorecard-publish"])
    with pytest.raises(sync.SyncError, match="do the same job"):
        run(repo)


def test_cli_check_runs_doctor_sync_and_catalog(tmp_path, capsys):
    if not (SIBLING / "catalog.yml").is_file():
        pytest.skip("no ../actionshelf-catalog checkout with a catalog.yml")
    repo = make_repo(tmp_path, ["zizmor"])
    offline = ["--catalog-dir", str(SIBLING), "--catalog-sha", "a" * 40]
    assert main(["-C", str(repo), "check", *offline]) == 1  # callers not written yet
    assert "fail  sync" in capsys.readouterr().out
    assert main(["-C", str(repo), "sync", *offline]) == 0
    capsys.readouterr()
    assert main(["-C", str(repo), "check", "--format", "json", *offline]) in (0, 1)
    report = json.loads(capsys.readouterr().out)
    by_name = {c["name"]: c for c in report["checks"]}
    assert by_name["sync"]["status"] == "pass"
    assert by_name["catalog"]["status"] == "skip"
    assert report["ok"] is (by_name["doctor"]["status"] == "pass")


def test_cli_check_on_the_catalog_itself(capsys):
    if not (SIBLING / "catalog.yml").is_file():
        pytest.skip("no ../actionshelf-catalog checkout with a catalog.yml")
    main(["-C", str(SIBLING), "check", "--format", "json"])
    by_name = {c["name"]: c for c in json.loads(capsys.readouterr().out)["checks"]}
    assert by_name["catalog"]["status"] == "pass"
    assert by_name["sync"]["status"] == "skip"
