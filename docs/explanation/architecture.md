# Architecture

## Why repositories pull from the catalog

Tools that keep workflows in sync across repositories usually push. One token with write access to every repository copies the files into them, and that token becomes the most valuable secret of the whole setup. actionshelf works the other way round.

Each repository declares what it wants in `.github/actionshelf.yml`. The generated files are small callers that hold the triggers, the permissions and a line such as `uses: <catalog>/.github/workflows/<entry>.yml@<sha> # <version>`, while the logic stays in the catalog. Dependabot then moves the catalog version forward in each repository, with that repository's own token, so nothing outside the repository needs a token to keep it current.

```mermaid
flowchart TB
    subgraph local["your machine or the repository's CI"]
        CLI["actionshelf CLI"]
    end
    subgraph cat["actionshelf-catalog"]
        IDX["catalog.yml<br/>(entries: triggers, permissions, inputs)"]
        RW[".github/workflows/*.yml<br/>(on: workflow_call)"]
        LOCK1["actions.lock"]
    end
    subgraph repo["a repository"]
        MAN[".github/actionshelf.yml"]
        GEN["generated callers<br/>+ dependabot.yml"]
        LOCK2["actions.lock"]
        HAND["hand-written workflows<br/>(ci, release...)"]
    end
    MAN --> CLI
    IDX --> CLI
    CLI -- "sync" --> GEN
    CLI -- "doctor, --fix" --> HAND
    GEN -- "uses @sha" --> RW
    RW --- LOCK1
    GEN --- LOCK2
```

## What each part does

| Part | Does | Never does |
|---|---|---|
| The CLI, `actionshelf` | Detects stacks, writes the manifest, generates callers and `dependabot.yml`, checks and fixes workflows, adopts existing ones. | Push, open pull requests or hold a token. |
| The catalog | Defines each entry once: the reusable workflow, and how to call it. | Know which repositories use it. |
| The action, `actionshelf-action` | Runs `doctor`, `sync --check`, `baseline` or `policy --check` in a repository's CI. | Write files. |
| The sandbox, GregoireF/sandbox (shared with the other tools) | Tests what the documentation claims about GitHub on real runners, before a claim is written. | Serve as a template. |
| Dependabot | Moves the catalog version and every action forward. | Belong to actionshelf. It is GitHub's. |

## Inside the CLI

```mermaid
flowchart LR
    detect["detect.py<br/>stacks, ecosystems"] --> manifest["manifest.py<br/>schema, init"]
    catalog["catalog.py<br/>index"] --> sync
    manifest --> sync["sync.py<br/>plan, apply"]
    sync --> emit["emit.py<br/>fixed YAML writer"]
    adopt["adopt.py<br/>signatures"] --> sync
    rules["rules.py<br/>R1 to R13"] --> doctor(("doctor"))
    fix["fix.py<br/>R5, R7, R8, R9, R12"] --> yamledit["yamledit.py<br/>locate + patch"]
    adopt --> yamledit
    manifest --> yamledit
```

Generated files are written whole by `emit.py`, a small writer with a fixed layout ([ADR 0005](../adr/0005-sync-ownership.md)).

Hand-written files are only patched. `yamledit.py` finds the node with ruamel.yaml and edits the text around it, so no other line moves. Reserializing the whole file would have changed lines nobody asked to change ([ADR 0002](../adr/0002-yaml-editing.md) has the measurement).

The CLI has two runtime dependencies, ruamel.yaml and msgspec ([ADR 0003](../adr/0003-toolchain.md)).

## What runs where

| Generated file | Contents | Why it is a separate file |
|---|---|---|
| `actionshelf.yml` | Every pull request entry as a job, and `gate`. | One required check ([ADR 0007](../adr/0007-grouped-workflow-and-gate.md)). |
| `<entry>.yml` | Schedules, path filters, `workflow_run`. | A filter cannot be set per job. |
| `dependabot.yml` | The `solo-safe` profile. | Dependabot cannot share a configuration between repositories. |
