# SPDX-License-Identifier: Apache-2.0
"""The documentation stays true: generated pages are current, links resolve, house style holds."""

import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
CATALOG = ROOT.parent / "actionshelf-catalog"
PAGES = sorted([*ROOT.glob("*.md"), *(ROOT / "changelog.d").glob("*.md"), *(ROOT / "docs").rglob("*.md")])
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")


def test_catalog_reference_is_current():
    if not (CATALOG / "catalog.yml").is_file():
        pytest.skip("no ../actionshelf-catalog checkout with a catalog.yml")
    out = subprocess.run(  # noqa: S603 - fixed argv
        [sys.executable, str(ROOT / "scripts" / "catalog_reference.py"), str(CATALOG)],
        check=True,
        capture_output=True,
        encoding="utf-8",
    ).stdout
    page = (ROOT / "docs" / "reference" / "catalog-entries.md").read_text(encoding="utf-8")
    assert page == out, "run scripts/catalog_reference.py ../actionshelf-catalog > docs/reference/catalog-entries.md"


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_relative_links_resolve(page):
    text = page.read_text(encoding="utf-8")
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)  # code blocks are examples
    for target in LINK.findall(text):
        if re.match(r"^[a-z]+:", target):
            continue  # https:, mailto:
        assert (page.parent / target).resolve().exists(), f"{page.name}: broken link {target}"


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_no_em_dash(page):
    assert "—" not in page.read_text(encoding="utf-8"), "house style: no em dash"


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_no_bold(page):
    if page.name == "catalog-entries.md":
        pytest.skip("generated from catalog.yml, where ** is a path glob")
    text = re.sub(r"```.*?```", "", page.read_text(encoding="utf-8"), flags=re.DOTALL)
    text = re.sub(r"`[^`\n]*`", "", text)  # inline code, such as a glob like **/*.md
    assert "**" not in text, "house style: no bold, write a plain sentence"
