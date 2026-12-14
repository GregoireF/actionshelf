# 0002: Locate with ruamel.yaml, patch the text

Status: accepted on 2026-11-29.

## Question

Can actionshelf edit workflow and Dependabot files without changing lines it does not mean to change?

## Benchmark

The corpus has 496 real files, downloaded on 2026-11-29. They come from the maintainer's 14 repositories and from 16 reference projects: zizmor, uv, ruff, cosign, sigstore-python, scorecard, harden-runner, cli/cli, pip, gh-actions-lock, actions/checkout, cpython, node, gh-action-pypi-publish, cargo and grafana.

Each strategy made four edits. E0 parses the file and writes it back unchanged. E1 changes the ref of the first `uses:`. E2 adds `timeout-minutes` to a job. E3 appends an entry to the Dependabot `updates` list. The table gives the share of files with no line changed outside the edit.

| Strategy | E0 | E1 | E2 | E3 |
|---|---|---|---|---|
| ruamel.yaml 0.19, load then dump, with the indentation detected per file | 85.5 % | 84.6 % | 80.3 % | 91.3 % |
| yamlsmith, which offers a ruamel-compatible API | 0 % | 0 % | n/a | 0 % |
| ruamel.yaml to locate the node, then a text patch | 100 % | 100 % | 100 % | 95.7 % |

The worst load-and-dump case changed 276 lines of cpython's `build.yml`. yamlsmith crashed on anchors and has no `insert`. The one file the text patch did not keep intact in E3 had a second trailing newline added by the download script, not by the patch.

## Decision

`actionshelf.yamledit` parses with ruamel.yaml only to get line and column positions, then edits the text. Comments, quotes, indentation and blank lines stay as they were. Each edit is parsed again, so a patch that would produce invalid YAML fails at once.

zizmor uses the same approach in Rust, with `yamlpath` and `yamlpatch` ([comparison](https://verrchu.github.io/blog/2-respectful-yaml-patching-in-rust/)).

`tests/test_yamledit.py` replays E1 on the maintainer's 92 workflow files in `tests/fixtures/workflows`.
