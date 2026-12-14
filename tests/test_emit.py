# SPDX-License-Identifier: Apache-2.0
import pytest
from ruamel.yaml import YAML

from actionshelf import emit

TRICKY = [
    "main",
    "on",
    "true",
    "yes",
    "1.31.1",
    "13 5 * * 2",
    "**.md",
    "patch,minor",
    '["actions","rust"]',
    "${{ github.ref }}",
    "codeql-${{ github.event.pull_request.number || github.ref }}",
    "GregoireF/actionshelf-catalog/.github/workflows/codeql.yml@v0.1.0",
    "⬆️",
    "a: b",
    "x #y",
    "it's",
    "-1",
    "",
    "@scope/pkg",
    "/",
]


@pytest.mark.parametrize("value", TRICKY)
def test_scalars_read_back_identical(value):
    doc = {"k": value, "lst": [value, "x"], "nested": {"v": value}}
    assert YAML(typ="safe").load(emit.dump(doc)) == doc


def test_on_key_stays_bare():
    assert emit.dump({"on": {"push": None}}).startswith("on:\n")


def test_list_of_mappings():
    text = emit.dump({"schedule": [{"cron": "3 4 * * 1"}]})
    assert text == "schedule:\n  - cron: '3 4 * * 1'\n"
    assert YAML(typ="safe").load(text) == {"schedule": [{"cron": "3 4 * * 1"}]}
