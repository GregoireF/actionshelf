# SPDX-License-Identifier: Apache-2.0
import datetime as dt

from actionshelf import rules
from actionshelf.yamledit import Document

BAD = """\
name: Auto-merge
on: pull_request_target
jobs:
  merge:
    runs-on: ubuntu-22.04
    steps:
      - uses: actions/checkout@v7.0.1
      - uses: ./.github/actions/local
  call:
    uses: ./.github/workflows/reusable.yml
"""

GOOD = """\
name: CI
on: [pull_request]
permissions: {}
concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true
jobs:
  test:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v7.0.1
        with:
          persist-credentials: false
  call:
    uses: $/.github/workflows/reusable.yml
"""


def ids(findings):
    return sorted({f.rule for f in findings}, key=lambda r: int(r[1:]))


def test_bad_workflow_triggers_every_rule():
    found = rules.check_workflow("bad.yml", BAD)
    assert ids(found) == ["R3", "R4", "R5", "R6", "R8", "R9", "R12"]
    assert all(f.source.startswith("https://") for f in found)


def test_good_workflow_is_clean():
    assert rules.check_workflow("good.yml", GOOD) == []


def test_runner_retirement_wording_depends_on_date():
    doc = Document.parse(BAD)
    before = list(rules.check_runner_labels("bad.yml", doc, today=dt.date(2026, 12, 1)))
    after = list(rules.check_runner_labels("bad.yml", doc, today=dt.date(2027, 5, 1)))
    assert "will be retired on 2027-04-17" in before[0].message
    assert "was retired on 2027-04-17" in after[0].message


def test_ubuntu_latest_is_flagged():
    text = GOOD.replace("ubuntu-24.04", "ubuntu-latest")
    found = rules.check_workflow("x.yml", text)
    assert [f.rule for f in found] == ["R12"]


def test_repository_rules():
    dependabot = """\
version: 2
updates:
  - package-ecosystem: gomod
    directory: /
    schedule: {interval: weekly}
"""
    found = rules.check_repository_files(has_workflows=True, has_lock=False, dependabot_text=dependabot)
    messages = [f.message for f in found]
    assert any("lockfile" in m for m in messages)
    assert any("cooldown below 7 days" in m for m in messages)
    assert any("`github-actions` ecosystem missing" in m for m in messages)


def test_repository_rules_clean():
    dependabot = """\
version: 2
updates:
  - package-ecosystem: github-actions
    directory: /
    schedule: {interval: weekly}
    cooldown: {default-days: 7}
"""
    assert rules.check_repository_files(True, True, dependabot) == []


def test_reusable_workflow_needs_no_concurrency_group():
    text = (
        "on:\n  workflow_call:\npermissions: {}\n"
        "jobs:\n  a:\n    runs-on: ubuntu-slim\n    timeout-minutes: 5\n    steps: []\n"
    )
    assert [f for f in rules.check_workflow("x.yml", text) if f.rule == "R9"] == []


# R11: the shape of CVE-2025-66032's triage example (GHSA-xq4m-mc3c-vvg3): an agent run
# on any new issue, with a write token and every user allowed to drive it.
VULNERABLE_TRIAGE = """\
on:
  issues:
    types: [opened]
permissions: {}
jobs:
  triage:
    runs-on: ubuntu-slim
    timeout-minutes: 10
    permissions:
      contents: read
      issues: write
      id-token: write
    steps:
      - uses: anthropics/claude-code-action@v1.0.94
        with:
          allowed_non_write_users: "*"
          prompt: Triage this issue.
"""


def test_r11_flags_an_agent_driven_by_anyone_with_a_write_token():
    (f,) = [f for f in rules.check_workflow("triage.yml", VULNERABLE_TRIAGE) if f.rule == "R11"]
    assert "issues content" in f.message
    assert "id-token" in f.message
    assert "issues" in f.message
    assert 'allowed_non_write_users: "*"' in f.message


def test_r11_accepts_a_read_only_agent_and_trusted_triggers():
    read_only = VULNERABLE_TRIAGE.replace("      issues: write\n      id-token: write\n", "").replace(
        '          allowed_non_write_users: "*"\n', ""
    )
    assert [f for f in rules.check_workflow("t.yml", read_only) if f.rule == "R11"] == []
    on_push = VULNERABLE_TRIAGE.replace("  issues:\n    types: [opened]\n", "  push:\n")
    assert [f for f in rules.check_workflow("t.yml", on_push) if f.rule == "R11"] == []


def test_r11_without_permissions_block_is_flagged():
    text = (
        "on: issue_comment\njobs:\n  a:\n    runs-on: x\n"
        "    steps:\n      - uses: google-github-actions/run-gemini-cli@v1\n"
    )
    assert any(f.rule == "R11" and "default token" in f.message for f in rules.check_workflow("g.yml", text))


RELEASE = """\
on:
  push:
    tags: ["v*"]
permissions: {}
concurrency: release
jobs:
  build:
    runs-on: ubuntu-slim
    timeout-minutes: 10
    permissions: {contents: read}
    steps: []
  publish:
    runs-on: ubuntu-slim
    timeout-minutes: 10
    permissions:
      id-token: write
    steps: []
"""


def test_r7_covers_the_build_job_that_feeds_the_signer():
    found = [f for f in rules.check_workflow("release.yml", RELEASE) if f.rule == "R7"]
    assert [f.message.split("`")[1] for f in found] == ["build", "publish"]
    assert "runs next to `publish`" in found[0].message
    assert all("default on trusted triggers" in f.message for f in found)


def test_r7_ignores_workflows_that_sign_nothing():
    ci = RELEASE.replace("      id-token: write\n", "      contents: read\n")
    assert [f for f in rules.check_workflow("ci.yml", ci) if f.rule == "R7"] == []


def test_r7_wants_no_cache_in_every_job_of_a_signing_workflow():
    only_signer = RELEASE.replace(
        "    permissions:\n      id-token: write\n", "    cache-mode: none\n    permissions:\n      id-token: write\n"
    )
    assert [f.message.split("`")[1] for f in rules.check_workflow("r.yml", only_signer) if f.rule == "R7"] == ["build"]
    top_level = RELEASE.replace("concurrency: release\n", "concurrency: release\ncache-mode: none\n")
    assert [f for f in rules.check_workflow("r.yml", top_level) if f.rule == "R7"] == []
    read = RELEASE.replace("concurrency: release\n", "concurrency: release\ncache-mode: read\n")
    assert {f.rule for f in rules.check_workflow("r.yml", read) if f.rule == "R7"} == {"R7"}


def test_r12_knows_the_runner_retirements_of_late_2026():
    import datetime as dt

    def found(label: str, today: dt.date) -> list[str]:
        text = f"on: push\njobs:\n  a:\n    runs-on: {label}\n    steps: []\n"
        doc = Document.parse(text)
        return [f.message for f in rules.check_runner_labels("x.yml", doc, today)]

    assert found("macos-14", dt.date(2026, 11, 30)) == ["job `a`: `macos-14` was retired on 2026-11-02"]
    (msg,) = found("windows-2025-vs2026", dt.date(2026, 12, 2))
    assert msg == "job `a`: `windows-2025-vs2026` is deprecated since 2026-12-01; use `windows-2025`"
    assert found("windows-2025", dt.date(2026, 12, 2)) == []


def test_r10_reports_a_cooldown_that_is_not_a_number():
    dependabot = (
        "version: 2\nupdates:\n  - package-ecosystem: github-actions\n    directory: /\n"
        "    cooldown: {default-days: soon}\n"
    )
    (f,) = rules.check_repository_files(True, True, dependabot)
    assert (f.rule, f.message) == ("R10", "`github-actions`: cooldown below 7 days")


WRITER = """\
on: push
permissions: {}
concurrency: w
jobs:
  label:
    runs-on: ubuntu-slim
    timeout-minutes: 5
    permissions:
      contents: read
      issues: write
    steps:
      - run: gh issue edit 1 --add-label x
"""


def test_r13_wants_harden_runner_first_in_a_job_with_a_write_token():
    (f,) = [f for f in rules.check_workflow("w.yml", WRITER) if f.rule == "R13"]
    assert f.message == "job `label` holds a write token (issues); make harden-runner its first step"
    hardened = WRITER.replace("    steps:\n", "    steps:\n      - uses: step-security/harden-runner@v2.24.0\n")
    assert [f for f in rules.check_workflow("w.yml", hardened) if f.rule == "R13"] == []


def test_r13_ignores_read_only_jobs_and_reusable_calls():
    read_only = WRITER.replace("      issues: write\n", "")
    assert [f for f in rules.check_workflow("w.yml", read_only) if f.rule == "R13"] == []
    call = (
        "on: push\npermissions: {}\njobs:\n  a:\n    permissions: {issues: write}\n"
        + "    uses: o/r/.github/workflows/x.yml@"
        + "a" * 40
        + "\n"
    )
    assert [f for f in rules.check_workflow("c.yml", call) if f.rule == "R13"] == []
