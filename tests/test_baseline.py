# SPDX-License-Identifier: Apache-2.0
import re
from pathlib import Path

import pytest

from actionshelf import baseline
from actionshelf.cli import main


def test_the_vendored_checklist_is_whole():
    controls = baseline.load_controls()
    assert len(controls) == 64
    assert {c.level for c in controls.values()} == {1, 2, 3}
    assert all(re.fullmatch(r"OSPS-[A-Z]{2}-\d{2}\.\d{2}", i) for i in controls)


def test_no_check_claims_a_control_the_baseline_does_not_have():
    assert set(baseline.CHECKS) <= set(baseline.load_controls())


def make(tmp_path: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def results(root: Path) -> dict[str, baseline.Result]:
    return {r.control.id: r for r in baseline.evaluate(baseline.gather(root), level=3)}


RELEASE_NO_SBOM = (
    "# SPDX-"
    "License-Identifier: MIT\n"  # a license header, not an SBOM step (split for reuse lint)
    "on: {push: {tags: ['v*']}}\npermissions: {}\njobs:\n"
    "  r:\n    runs-on: ubuntu-slim\n    permissions: {id-token: write}\n"
    "    steps:\n      - run: uv build\n      - uses: actions/attest@v4.2.2\n        with: {subject-path: dist/*}\n"
)


def test_a_license_header_is_not_an_sbom(tmp_path):
    r = results(make(tmp_path, {".github/workflows/release.yml": RELEASE_NO_SBOM}))
    assert r["OSPS-QA-02.02"].status == "fail"
    assert r["OSPS-BR-06.01"].status == "pass"


def test_ignored_caches_are_not_binaries_in_version_control(tmp_path):
    root = make(tmp_path, {"__pycache__/x.cpython-313.pyc": "x", ".ruff_cache/a.bin": "x"})
    assert results(root)["OSPS-QA-05.01"].status == "pass"
    (root / "tool.exe").write_text("x", encoding="utf-8")
    assert results(root)["OSPS-QA-05.01"].status == "fail"


@pytest.mark.parametrize(
    ("control", "files", "status"),
    [
        ("OSPS-VM-02.01", {}, "fail"),
        ("OSPS-VM-02.01", {"SECURITY.md": "Report at https://github.com/o/r/security/advisories/new"}, "pass"),
        ("OSPS-VM-01.01", {"SECURITY.md": "We answer within 7 days."}, "pass"),
        ("OSPS-GV-03.01", {".github/CONTRIBUTING.md": "x"}, "pass"),
        ("OSPS-LE-03.01", {"LICENSE": "MIT License\n\nPermission is hereby granted, free of charge"}, "pass"),
        ("OSPS-LE-02.01", {"LICENSE": "All rights reserved."}, "fail"),
        ("OSPS-BR-04.01", {"changelog.d/README.md": "x"}, "pass"),
        ("OSPS-SA-03.02", {"docs/explanation/threat-model.md": "x"}, "pass"),
    ],
)
def test_file_controls(tmp_path, control, files, status):
    assert results(make(tmp_path, files))[control].status == status


INJECTABLE = (
    "on: issues\npermissions: {}\njobs:\n  a:\n    runs-on: x\n    steps:\n"
    "      - run: echo ${{ github.event.issue.title }}\n"
)


def test_untrusted_text_expanded_in_run_fails_br_01_01(tmp_path):
    r = results(make(tmp_path, {".github/workflows/a.yml": INJECTABLE}))
    assert r["OSPS-BR-01.01"].status == "fail"
    safe = INJECTABLE.replace(
        "      - run: echo ${{ github.event.issue.title }}\n",
        ("      - env: {TITLE: '${{ github.event.issue.title }}'}\n        run: echo \"$TITLE\"\n"),
    )
    assert results(make(tmp_path / "safe", {".github/workflows/a.yml": safe}))["OSPS-BR-01.01"].status == "pass"


def test_settings_are_manual_offline_and_judged_from_the_api(tmp_path):
    root = make(tmp_path, {})
    assert results(root)["OSPS-AC-03.01"].status == "manual"
    repo = baseline.gather(root)
    repo.api = {
        "repo": {"private": False, "html_url": "u"},
        "rules": [{"type": "pull_request", "parameters": {"required_approving_review_count": 0}}, {"type": "deletion"}],
        "pvr": {"enabled": True},
    }
    got = {r.control.id: r.status for r in baseline.evaluate(repo, level=3)}
    assert got["OSPS-AC-03.01"] == "pass"
    assert got["OSPS-AC-03.02"] == "pass"
    assert got["OSPS-QA-03.01"] == "fail"
    assert got["OSPS-QA-07.01"] == "fail"
    assert got["OSPS-VM-03.01"] == "pass"
    assert got["OSPS-QA-01.01"] == "pass"


def test_cli_baseline(tmp_path, capsys):
    root = make(tmp_path, {"SECURITY.md": "x"})
    assert main(["-C", str(root), "baseline", "--level", "1"]) == 1  # no contact, no CONTRIBUTING...
    assert "OSPS Baseline 2026.08.28" in capsys.readouterr().out
    assert main(["-C", str(root), "baseline", "--github", "not a slug"]) == 2


@pytest.mark.parametrize(
    "run", ["rake", "./build/coverage.ps1 -Configuration Release", "uv run pytest", "go test ./..."]
)
def test_test_suites_run_by_scripts_count(tmp_path, run):
    wf = f"on: pull_request\npermissions: {{}}\njobs:\n  t:\n    runs-on: x\n    steps:\n      - run: {run}\n"
    assert results(make(tmp_path, {".github/workflows/ci.yml": wf}))["OSPS-QA-06.01"].status == "pass"


def test_a_build_without_tests_does_not_count(tmp_path):
    wf = "on: pull_request\npermissions: {}\njobs:\n  b:\n    runs-on: x\n    steps:\n      - run: dotnet build\n"
    assert results(make(tmp_path, {".github/workflows/ci.yml": wf}))["OSPS-QA-06.01"].status == "fail"


def test_a_release_that_builds_nothing_needs_no_sbom_but_must_be_signed(tmp_path):
    wf = (
        "on: {push: {tags: ['v*']}}\npermissions: {}\njobs:\n  r:\n    runs-on: x\n"
        '    permissions: {contents: write}\n    steps:\n      - run: gh release create "$TAG" --verify-tag\n'
    )
    r = results(make(tmp_path, {".github/workflows/release.yml": wf}))
    assert r["OSPS-QA-02.02"].status == "manual"
    assert r["OSPS-BR-06.01"].status == "fail"
    signed = wf + '      - run: gh release verify "$TAG"\n'
    assert results(make(tmp_path / "s", {".github/workflows/release.yml": signed}))["OSPS-BR-06.01"].status == "pass"
