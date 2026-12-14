# SPDX-License-Identifier: Apache-2.0
"""Generate docs/reference/catalog-entries.md from a catalog checkout.

Usage:
  uv run python scripts/catalog_reference.py ../actionshelf-catalog > docs/reference/catalog-entries.md

tests/test_docs.py checks that the committed page matches this output, so the reference
never drifts from catalog.yml.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from actionshelf import catalog, sync

HEADER = """# Catalog entries

This page is generated from `catalog.yml` by `scripts/catalog_reference.py`. Do not edit it by hand.

A grouped entry runs as a job of `.github/workflows/actionshelf.yml`, behind the `gate`
check. Every other entry gets its own caller. A brick is called from your own workflows.
The runner and the pinned tools come from each reusable workflow.
"""


def _triggers(entry: catalog.Entry) -> str:
    parts = []
    for event, cfg in entry.triggers.items():
        if event == "schedule":
            parts.append(f"schedule ({cfg})")
        elif isinstance(cfg, dict) and cfg:
            detail = ", ".join(
                f"{k}: {v if not isinstance(v, list) else ' '.join(map(str, v))}" for k, v in cfg.items()
            )
            parts.append(f"{event} ({detail})")
        else:
            parts.append(event)
    return ", ".join(parts) or "called by your workflow"


def _runner_and_pins(text: str) -> tuple[str, str]:
    runners = sorted(set(re.findall(r"runs-on: (\S+)", text)))
    pins = sorted(set(re.findall(r"uses: ([\w.-]+/[\w./-]+@[\w.-]+)", text)))
    # Tools pinned by a comment: `...@v0.2.0 # pin: ship`, `reuse==6.3.0 # pin: reuse`,
    # `GITLEAKS_VERSION: 8.30.1 # pin: gitleaks`.
    # The version is the last one written before the comment (it may sit on the line above).
    tools = set()
    for m in re.finditer(r"# pin: ([\w-]+)", text):
        before = text[max(0, m.start() - 300) : m.start()]
        versions = re.findall(r"(?:@v?|==|--pin v?|version: v?|_VERSION: )(\d[\w.]*)", before)
        if versions:
            tools.add(f"{m.group(1)} {versions[-1]}")
    pins += sorted(tools)
    return ", ".join(runners), "<br>".join(f"`{p}`" for p in pins)


def render(root: Path) -> str:
    """Return the Markdown reference of every entry of the catalog at *root*."""
    cat = catalog.load_dir(root)
    out = [HEADER]
    out.append("| Entry | Layout | What it does | Triggers | Permissions | Inputs |")
    out.append("|---|---|---|---|---|---|")
    for name, e in cat.entries.items():
        layout = "brick" if e.kind == "brick" else "grouped" if sync.is_grouped(e) else "own file"
        if e.status == "planned":
            layout += " (planned)"
        perms = "<br>".join(f"{k}: {v}" for k, v in e.permissions.items()) or "none"
        inputs = "<br>".join(
            f"`{k}` ({i.type}{', default ' + json.dumps(i.default) if i.default not in (None, '') else ''})"
            for k, i in e.inputs.items()
        )
        cond = f"<br>runs when `{e.condition}`" if e.condition else ""
        out.append(f"| `{name}` | {layout} | {e.description}{cond} | {_triggers(e)} | {perms} | {inputs or 'none'} |")
    out.append("\n## Runners and pinned tools\n")
    out.append("| Entry | Runner | Pinned actions and tools | Egress |")
    out.append("|---|---|---|---|")
    for name in cat.entries:
        text = (root / ".github" / "workflows" / f"{name}.yml").read_text(encoding="utf-8")
        runner, pins = _runner_and_pins(text)
        egress = "<br>".join(f"`{e}`" for e in cat.entries[name].egress) or "audit (not measured yet)"
        out.append(f"| `{name}` | {runner} | {pins or 'none'} | {egress} |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.stdout.buffer.write(render(Path(sys.argv[1]).resolve()).encode("utf-8"))
