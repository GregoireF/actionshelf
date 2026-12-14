# SPDX-License-Identifier: Apache-2.0
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from actionshelf import adopt, catalog, manifest
from actionshelf.cli import main

ROOT = Path(__file__).parent / "fixtures"
CAT = catalog.load_text((ROOT / "catalog" / "catalog.yml").read_text(encoding="utf-8"))
SIBLING = Path(__file__).parents[2] / "actionshelf-catalog"


def fixture(name: str) -> str:
    return (ROOT / "workflows" / name).read_text(encoding="utf-8-sig")


def test_real_workflows_classified():
    expected = {
        "kiwa--stale.yml": ("replace", {"stale"}),
        "kiwa--codeql.yml": ("replace", {"codeql"}),
        "kiwa--dco.yml": ("replace", {"dco"}),
        "kiwa--zizmor.yml": ("partial", {"zizmor"}),  # zizmor-sarif needs security-events: write
        "ship-it--pr-title.yml": ("partial", {"pr-title", "changelog"}),  # + its authorship job
        "addlicense--auto-merge.yml": ("replace", {"dependabot-automerge"}),
        "kiwa--ci.yml": ("keep", set()),
        "kiwa--release.yml": ("keep", set()),
    }
    for name, (status, entries) in expected.items():
        m = adopt.match_file(name, fixture(name), CAT)
        assert (m.status, m.entries) == (status, entries), name


def test_no_fixture_job_is_claimed_with_more_permissions_than_its_entry():
    for path in sorted((ROOT / "workflows").glob("*.yml")):
        tree = YAML(typ="safe").load(path.read_text(encoding="utf-8-sig"))
        m = adopt.match_file(path.name, path.read_text(encoding="utf-8-sig"), CAT)
        for job in (tree.get("jobs") or {}).values():
            perms = job.get("permissions") if isinstance(job, dict) else None
            if m.status == "replace" and isinstance(perms, dict):
                (entry,) = m.entries if len(m.entries) == 1 else (next(iter(m.entries)),)
                granted = CAT.entries[entry].permissions
                for k, v in perms.items():
                    assert v in ("none", "read") or granted.get(k) == "write", (path.name, k)


def test_dependabot_settings_are_carried():
    simple = "version: 2\nupdates:\n  - package-ecosystem: cargo\n    directory: /\n    schedule: {interval: weekly}\n"
    assert adopt.dependabot_losses(simple, {"cargo", "github-actions"}) == []
    assert adopt.dependabot_losses(simple, {"github-actions"}) == ["`cargo` is not detected"]
    custom = simple + "    labels: [deps]\n    ignore:\n      - dependency-name: x\n"
    s = adopt.read_dependabot(custom, {"cargo"})
    assert s.losses == []
    assert s.labels == ["deps"]
    assert s.ignore == [{"dependency-name": "x"}]  # every ecosystem has it: no `ecosystem:` tag
    two = custom + "  - package-ecosystem: gomod\n    directory: /\n    labels: [go]\n"
    assert "labels differ between ecosystems" in adopt.read_dependabot(two, {"cargo", "gomod"}).losses
    assert adopt.read_dependabot(two, {"cargo", "gomod"}).ignore == [{"dependency-name": "x", "ecosystem": "cargo"}]
    registries = "registries: {npm: {type: npm-registry, url: x}}\n" + simple
    assert adopt.dependabot_losses(registries, {"cargo"}) == ["top-level `registries`"]


def test_adopt_end_to_end(tmp_path):
    if not (SIBLING / "catalog.yml").is_file():
        pytest.skip("no ../actionshelf-catalog checkout with a catalog.yml")
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "auto-merge.yml").write_text(fixture("addlicense--auto-merge.yml"), encoding="utf-8")
    (wf / "zizmor.yml").write_text(fixture("kiwa--zizmor.yml"), encoding="utf-8")
    (wf / "ci.yml").write_text(fixture("kiwa--ci.yml"), encoding="utf-8")
    dep = "version: 2\nupdates:\n  - package-ecosystem: github-actions\n    directory: /\n    labels: [deps]\n"
    (tmp_path / ".github" / "dependabot.yml").write_text(dep, encoding="utf-8")
    assert main(["-C", str(tmp_path), "init"]) == 0
    args = ["-C", str(tmp_path), "adopt", "--catalog-dir", str(SIBLING), "--catalog-sha", "a" * 40]
    assert main(args) == 0
    assert not (wf / "auto-merge.yml").exists()  # pull_request_target workflow gone
    grouped = (wf / "actionshelf.yml").read_text(encoding="utf-8")
    assert "dependabot-automerge.yml@" in grouped
    assert "zizmor-sarif" in (wf / "zizmor.yml").read_text(encoding="utf-8")  # kept: does more
    assert "zizmor.yml@" not in grouped  # and not run twice
    assert (wf / "ci.yml").read_text(encoding="utf-8") == fixture("kiwa--ci.yml")
    generated = (tmp_path / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert "# actionshelf-hash: " in generated
    assert "labels: [deps]" in generated  # carried through the manifest
    m = manifest.load((tmp_path / manifest.MANIFEST_PATH).read_text(encoding="utf-8"))
    assert "zizmor" not in m.workflow_names()
    assert m.dependabot.profile == "solo-safe"
    assert m.dependabot.labels == ["deps"]
    assert main(["-C", str(tmp_path), "sync", "--catalog-dir", str(SIBLING), "--catalog-sha", "a" * 40, "--check"]) == 0


def test_settings_are_carried_as_inputs():
    m = adopt.match_file("kiwa--license.yml", fixture("kiwa--license.yml"), CAT)
    assert m.status == "replace"
    assert str(m.inputs["license-headers"]["args"]).startswith("--check --template .github/license-header.txt")
    stale = adopt.match_file("kiwa--stale.yml", fixture("kiwa--stale.yml"), CAT)
    assert stale.inputs.get("stale", {}) == {}  # 90 / 30: the catalog defaults, nothing to carry


def test_adopt_keeps_license_settings(tmp_path):
    if not (SIBLING / "catalog.yml").is_file():
        pytest.skip("no ../actionshelf-catalog checkout with a catalog.yml")
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "license.yml").write_text(fixture("kiwa--license.yml"), encoding="utf-8")
    assert main(["-C", str(tmp_path), "init"]) == 0
    assert main(["-C", str(tmp_path), "adopt", "--catalog-dir", str(SIBLING), "--catalog-sha", "a" * 40]) == 0
    grouped = (wf / "actionshelf.yml").read_text(encoding="utf-8")
    assert "--template .github/license-header.txt" in grouped
    assert not (wf / "license.yml").exists()


def test_publishing_scorecard_maps_to_the_oidc_entry_and_says_what_changes():
    m = adopt.match_file("kiwa--scorecard.yml", fixture("kiwa--scorecard.yml"), CAT)
    assert (m.status, m.entries) == ("replace", {"scorecard-publish"})
    assert "vars.SCORECARD_PUBLISH" in m.notes[0]


def test_adopting_a_publishing_scorecard_replaces_the_suggested_one(tmp_path):
    if not (SIBLING / "catalog.yml").is_file():
        pytest.skip("no ../actionshelf-catalog checkout with a catalog.yml")
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "scorecard.yml").write_text(fixture("kiwa--scorecard.yml"), encoding="utf-8")
    assert main(["-C", str(tmp_path), "init"]) == 0  # suggests `scorecard`
    assert main(["-C", str(tmp_path), "adopt", "--catalog-dir", str(SIBLING), "--catalog-sha", "a" * 40]) == 0
    names = manifest.load((tmp_path / manifest.MANIFEST_PATH).read_text(encoding="utf-8")).workflow_names()
    assert "scorecard-publish" in names
    assert "scorecard" not in names
    assert not (wf / "scorecard.yml").exists()
    assert (wf / "scorecard-publish.yml").exists()


def test_adopt_creates_the_dependabot_section_when_the_manifest_has_none(tmp_path):
    github = tmp_path / ".github"
    github.mkdir()
    (github / "actionshelf.yml").write_text(
        "version: 1\ncatalog: GregoireF/actionshelf-catalog@v0.1.0\nworkflows:\n  - zizmor\n", encoding="utf-8"
    )
    (github / "dependabot.yml").write_text(
        "version: 2\nupdates:\n  - package-ecosystem: github-actions\n    directory: /\n    labels: [deps]\n",
        encoding="utf-8",
    )
    plan = adopt.plan_adoption(
        tmp_path, (github / "actionshelf.yml").read_text(encoding="utf-8"), CAT, {"github-actions"}
    )
    assert plan.manifest_text.endswith("dependabot:\n  labels: [deps]\n")
    assert manifest.load(plan.manifest_text).dependabot.labels == ["deps"]
