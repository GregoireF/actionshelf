# 0003: Toolchain and dependencies

Status: accepted on 2026-11-29, updated on 2026-12-10. Measured on Windows 11 with Python 3.13.14 and uv 0.11.10.

## Runtime dependencies

actionshelf checks the supply chain of other repositories, so its own supply chain is part of the product, and it should be as short as possible.

Startup cost, as the median of seven runs of process start and import:

| Library | ms |
|---|---|
| argparse (standard library) | 89 |
| msgspec | 126 |
| ruamel.yaml | 128 |
| click | 132 |
| pydantic | 153 |
| typer | 186 |
| cyclopts | 186 |

All of them are far below the budget of two seconds, so speed does not decide. The number of dependencies does. The CLI uses argparse, which needs nothing, where typer would pull in click and rich. YAML goes through ruamel.yaml, which [0002](0002-yaml-editing.md) requires. msgspec validates the manifest and generates its JSON Schema as one compiled package with no dependency of its own, where pydantic needs pydantic-core and typing-extensions.

## Development tools

The project uses uv with the `uv_build` backend, which `uv init` has chosen by default since 2025 and which [Astral recommends](https://docs.astral.sh/uv/concepts/build-backend/) for pure Python packages. Astral was announced as being acquired by OpenAI on 2026-03-19. Its tools remain under MIT and Apache-2.0, and the packaging stays standard (`pyproject.toml`, PEP 517), so changing the backend would be a one-line change.

ruff lints and formats, pytest runs the tests, and ty checks types. ty is used but not trusted alone, and comparing it with pyrefly and pyright on this code base is still to do.

The floor is Python 3.13. `uvx` downloads an interpreter for users, so the floor only matters to people who install with pip.

## Update of 2026-12-10

The build backend moved to `uv_build>=0.13.12,<0.14.0`, the newest version past the seven-day cooldown. The lockfile and the built packages are the same with it.

ty reached 1.0.0 on 2026-12-01. The project uses 1.1.0, which reports nothing on the code base.

CI now tests Python 3.13, 3.14 and 3.15, as the classifiers declare. The full suite also passed locally on 3.15.2.
