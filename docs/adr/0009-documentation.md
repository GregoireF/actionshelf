# 0009: Documentation with Diátaxis, Mermaid and Zensical

Status: accepted on 2026-11-29, updated on 2026-12-10.

## Decision

The documentation follows [Diátaxis](https://diataxis.fr/), with `docs/tutorials`, `docs/how-to`, `docs/reference` and `docs/explanation`, and the decision records in `docs/adr`. GregoireF/kiwa and GregoireF/telly use the same layout.

Diagrams are written in Mermaid inside fenced code blocks, which both GitHub and the site render.

The API reference is generated from Google-style docstrings by mkdocstrings. ruff checks the docstrings with its `D` rules and the Google convention, and the examples in them run as doctests.

The site is built by [Zensical](https://zensical.org), which reads `mkdocs.yml`. The pages stay plain Markdown and read well on GitHub without the site.

Everything in the repositories is written in English, in full sentences, without bold lead-ins or filler. `tests/test_docs.py` checks that relative links resolve, that no em dash is used, and that the catalog reference matches `catalog.yml`.

## Why not MkDocs with Material

These facts were checked on 2026-11-29. MkDocs 1.x has had no release since 1.6.1 on 2024-08-30, and its repository is closed to outside contributions. MkDocs 2.0 is an incompatible rewrite without plugins, still in pre-release (2.0.dev6 on 2026-09-15). Material for MkDocs is in maintenance mode, its team now builds Zensical, and it says the theme will not work with MkDocs 2.0. Zensical supports mkdocstrings, declared complete on 2026-01-24, with the API reference, cross-references and `objects.inv`.

Sources: [What MkDocs 2.0 means](https://squidfunk.github.io/mkdocs-material/blog/2026/02/18/mkdocs-2.0/), [Zensical backlog: mkdocstrings](https://github.com/zensical/backlog/issues/4), [Zensical roadmap](https://zensical.org/roadmap/).

## Consequences

Zensical is still before 1.0, at 0.1.5 on 2026-12-10. The site is built with `--strict` in CI, so a breaking release shows at once, and the documentation dependencies live in their own `docs` group, never in the package.
