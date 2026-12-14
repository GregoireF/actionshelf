# SPDX-License-Identifier: Apache-2.0
"""`actionshelf policy`: the smallest event policy a repository's workflows need.

The policy allows exactly the events the workflows declare, so an event nobody uses is
not available to an attacker either. `workflow_call` is left out, because a called
workflow runs under its caller's event. The output is the request body of
`POST /repos/{owner}/{repo}/actions/policies` (docs/reference/cli.md).

Example:
    >>> events({"on": {"push": None, "pull_request": None}}, {"on": "schedule"})
    ['pull_request', 'push', 'schedule']
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

NOT_AN_ENTRY_EVENT = {"workflow_call"}


class PolicyError(ValueError):
    """A saved policy is not the JSON `render` writes or the API returns."""


def _triggers(data: Any) -> set[str]:
    on = data.get("on", data.get(True)) if isinstance(data, dict) else None
    if isinstance(on, str):
        return {on}
    if isinstance(on, list):
        return {str(x) for x in on}
    if isinstance(on, dict):
        return {str(k) for k in on}
    return set()


def events(*workflows: Any) -> list[str]:
    """Return the sorted events that start at least one of *workflows* (parsed YAML)."""
    found: set[str] = set()
    for data in workflows:
        found |= _triggers(data)
    return sorted(found - NOT_AN_ENTRY_EVENT)


def repository_events(repo: Path) -> dict[str, list[str]]:
    """Return event -> workflow files that use it, for every workflow of *repo*."""
    by_event: dict[str, list[str]] = {}
    wf = repo / ".github" / "workflows"
    safe = YAML(typ="safe")
    for path in sorted([*wf.glob("*.yml"), *wf.glob("*.yaml")]) if wf.is_dir() else []:
        try:
            data = safe.load(path.read_text(encoding="utf-8-sig"))
        except Exception:  # noqa: S112 - an unparsable file is doctor's business
            continue
        for event in events(data):
            by_event.setdefault(event, []).append(path.relative_to(repo).as_posix())
    return dict(sorted(by_event.items()))


def render(repo: Path, enforcement: str = "active") -> dict[str, Any]:
    """Return the policy request body for *repo*.

    Args:
        repo: Repository root.
        enforcement: `active`, `evaluate` (GitHub Enterprise only, per the REST docs) or
            `disabled`.

    Returns:
        The JSON body, with the allowed events in a `restrict_action_events` rule.
    """
    allowed = list(repository_events(repo))
    return {
        "name": "actionshelf: only the events this repository's workflows use",
        "enforcement": enforcement,
        "rules": [{"type": "restrict_action_events", "parameters": {"allowed_events": allowed}}],
    }


def check(repo: Path, policy_text: str) -> list[str]:
    """Return the workflows a saved policy would stop from starting (empty: none).

    Args:
        repo: Repository root.
        policy_text: JSON of a policy, as `render` writes it or the API returns it.

    Returns:
        One message per event a workflow needs and the policy does not allow.

    Raises:
        PolicyError: When *policy_text* is not a policy.
    """
    try:
        data = json.loads(policy_text)
    except json.JSONDecodeError as exc:
        raise PolicyError(f"the policy is not JSON: {exc}") from exc
    rules = data.get("rules") if isinstance(data, dict) else None
    if not isinstance(rules, list):
        raise PolicyError("the policy has no `rules` list")
    allowed: set[str] = set()
    for rule in rules:
        if isinstance(rule, dict) and rule.get("type") == "restrict_action_events":
            allowed |= set((rule.get("parameters") or {}).get("allowed_events") or [])
    return [
        f"{event} (used by {', '.join(files)}) is not allowed by the policy"
        for event, files in repository_events(repo).items()
        if event not in allowed
    ]
