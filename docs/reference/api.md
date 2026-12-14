# Python API

actionshelf is a command line tool, and these modules are what it is built from. This page is generated from the docstrings by mkdocstrings when the site is built. On GitHub, read the modules in [`src/actionshelf/`](https://github.com/GregoireF/actionshelf/tree/main/src/actionshelf).

| Module | Role |
|---|---|
| `actionshelf.detect` | Finds the stacks and Dependabot ecosystems of a repository. |
| `actionshelf.manifest` | The manifest schema, the suggestions of `init` and the edits of `add`, `remove` and `adopt`. |
| `actionshelf.catalog` | The catalog index and `catalog-check`. |
| `actionshelf.sync` | Plans and writes the generated files. |
| `actionshelf.adopt` | Matches hand-written workflows to entries. |
| `actionshelf.rules` | The rules of `doctor`. |
| `actionshelf.fix` | The fixes of `doctor --fix`. |
| `actionshelf.yamledit` | Finds a node in a YAML file and patches the text around it. |
| `actionshelf.emit` | The fixed YAML writer used for generated files. |

::: actionshelf.sync

::: actionshelf.adopt

::: actionshelf.catalog

::: actionshelf.manifest

::: actionshelf.detect

::: actionshelf.rules

::: actionshelf.fix

::: actionshelf.yamledit

::: actionshelf.emit
