# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path

from actionshelf import policy
from actionshelf.cli import main


def make(tmp_path: Path, files: dict[str, str]) -> Path:
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    for name, text in files.items():
        (wf / name).write_text(text, encoding="utf-8")
    return tmp_path


def test_policy_allows_exactly_the_events_in_use(tmp_path):
    repo = make(
        tmp_path,
        {
            "ci.yml": "on: [push, pull_request]\njobs: {}\n",
            "nightly.yml": "on:\n  schedule:\n    - cron: '3 4 * * *'\n  workflow_dispatch:\njobs: {}\n",
            "reusable.yml": "on:\n  workflow_call:\njobs: {}\n",
            "broken.yml": "on: [push\n",
        },
    )
    body = policy.render(repo)
    (rule,) = body["rules"]
    assert rule["type"] == "restrict_action_events"
    assert rule["parameters"]["allowed_events"] == ["pull_request", "push", "schedule", "workflow_dispatch"]
    assert "pull_request_target" not in rule["parameters"]["allowed_events"]


def test_check_reports_a_workflow_the_policy_would_block(tmp_path):
    repo = make(tmp_path, {"ci.yml": "on: [push]\njobs: {}\n"})
    saved = json.dumps(policy.render(repo))
    assert policy.check(repo, saved) == []
    (repo / ".github" / "workflows" / "bot.yml").write_text("on: issue_comment\njobs: {}\n", encoding="utf-8")
    (problem,) = policy.check(repo, saved)
    assert problem.startswith("issue_comment (used by .github/workflows/bot.yml)")


def test_cli_policy_and_check(tmp_path, capsys):
    repo = make(tmp_path, {"ci.yml": "on: [push]\njobs: {}\n"})
    assert main(["-C", str(repo), "policy"]) == 0
    saved = tmp_path / "policy.json"
    saved.write_text(capsys.readouterr().out, encoding="utf-8")
    assert main(["-C", str(repo), "policy", "--check", str(saved)]) == 0
    (repo / ".github" / "workflows" / "x.yml").write_text("on: workflow_dispatch\njobs: {}\n", encoding="utf-8")
    assert main(["-C", str(repo), "policy", "--check", str(saved)]) == 1
