# actionshelf documentation

actionshelf keeps the GitHub Actions workflows of many repositories consistent with one catalog. Each repository lists the workflows it wants in `.github/actionshelf.yml`. actionshelf writes the matching callers and `dependabot.yml`, keeps them current, and checks every workflow against rules that each cite their source.

```mermaid
flowchart LR
    subgraph catalog["actionshelf-catalog (tags)"]
        RW["reusable workflows<br/>zizmor, codeql, dco, ..."]
        IDX["catalog.yml"]
    end
    subgraph repo["any repository"]
        M[".github/actionshelf.yml"]
        G[".github/workflows/actionshelf.yml<br/>(jobs + gate)"]
        D[".github/dependabot.yml"]
    end
    CLI["actionshelf CLI<br/>(uvx, local or in CI)"]
    DB["Dependabot"]
    M --> CLI
    IDX --> CLI
    CLI --> G
    CLI --> D
    G -- "uses: ...@sha # v0.1.0" --> RW
    DB -- "bumps @v0.1.0 to @v0.2.0" --> G
```

## Where to start

| You want to | Read |
|---|---|
| Learn on a repository you already have | [Tutorial: bring an existing repository under actionshelf](tutorials/adopt-an-existing-repository.md) |
| Start a repository with everything in place | [Tutorial: start a new repository](tutorials/start-a-new-repository.md) |
| Get one task done | [How-to guides](how-to/index.md) |
| Look up a command, a field, an entry or a rule | [Reference](reference/index.md) |
| Understand why it works this way | [Explanation](explanation/index.md) and the [decision records](adr/README.md) |

The documentation follows [Diátaxis](https://diataxis.fr/). Tutorials teach, how-to guides solve one problem, the reference describes, and the explanation pages give the reasons.

## The repositories

| Repository | What it is | Released as |
|---|---|---|
| [actionshelf](https://github.com/GregoireF/actionshelf) | The command line tool, in this repository. | A package on PyPI |
| [actionshelf-catalog](https://github.com/GregoireF/actionshelf-catalog) | The reusable workflows and their index. | Immutable tags |
| [actionshelf-action](https://github.com/GregoireF/actionshelf-action) | A Marketplace action that runs the tool in CI. | Marketplace releases |
| [sandbox](https://github.com/GregoireF/sandbox) | The account's shared test repository, where each catalog release runs before it is tagged. | Nothing |

[ADR 0001](adr/0001-repositories.md) explains why the tool, the catalog and the action live apart.
