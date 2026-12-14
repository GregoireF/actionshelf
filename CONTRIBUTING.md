# Contributing

Issues and pull requests are welcome. For a large change, open an issue first so the approach can be agreed on before you write the code.

## Before you open a pull request

```sh
uv sync
uv run pytest                                  # tests, doctests and documentation checks
uv run ruff check . && uv run ruff format --check .
uv run ty check
uv run --group docs zensical build --strict    # when you change docs/ or a docstring
```

## What a pull request needs

Every commit carries a sign-off (`git commit -s`), which certifies the [Developer Certificate of Origin](https://developercertificate.org/).

The title follows the project's format: a gitmoji, then a Conventional Commits type, an optional scope and a short subject, for example `✨ feat(sync): group pull request entries`. Pull requests are squash-merged, so the title becomes the commit on `main`.

A `feat`, `fix`, `perf` or `security` change adds a changelog fragment in `changelog.d/`, as its README explains. A pull request with nothing for users gets the `changelog/skip` label instead.

Any behavior you add or change comes with tests. A new rule or check needs a test on a real workflow, and a proof that what it reports is true, not only that it runs.

Any GitHub syntax, version or behavior the change relies on is backed by a source, such as the official documentation, a schema or GitHub's code, cited next to it.

Public code has Google-style docstrings, which ruff checks, and the pages of `docs/` that the change affects are updated with it.

## How to write the documentation

The documentation and the comments are written in English, in full sentences. Use no bold lead-ins and no em dash, and keep lists for items that really are a list. Give figures, dates and sources where a reader needs them to trust a claim, which is mostly in the decision records. `tests/test_docs.py` checks links, em dashes and bold text.

## How changes are reviewed

The maintainer reviews every pull request. The required check is `gate`, which passes when no other job failed. A decision that shapes the tool is written as a record in `docs/adr/`.

## Report a bug

Open an issue with the command you ran, what you expected, what happened, and the output of `actionshelf --version`. A security problem goes through [SECURITY.md](SECURITY.md), never through a public issue.
