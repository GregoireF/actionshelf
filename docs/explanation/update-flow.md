# How an update reaches every repository

A fix to a workflow is made once, in the catalog. Each repository then receives one pull request, which merges itself when the gate passes.

```mermaid
sequenceDiagram
    autonumber
    participant You
    participant Cat as actionshelf-catalog
    participant DB as Dependabot (per repository)
    participant Repo as repository
    participant Gate as actionshelf.yml (gate)

    You->>Cat: fix a reusable workflow, test it on the sandbox
    You->>Cat: tag v0.2.0 (immutable release)
    Note over DB: weekly slot of this repository,<br/>after the 7-day cooldown
    DB->>Repo: one PR: SHA and "# v0.1.0" to v0.2.0 in every caller
    Repo->>Gate: pull_request runs every grouped job
    Gate-->>Repo: gate passes
    Repo->>Repo: dependabot-automerge merges (catalog bumps: any semver level)
    You->>Repo: later, actionshelf sync
    Note over Repo: sync sees every caller on v0.2.0<br/>and moves catalog: in the manifest
```

## Why one pull request per repository

The callers of a repository all point at the same catalog version, and the `github-actions` ecosystem is grouped, so Dependabot bumps them together in one pull request. The actions used inside the catalog are bumped once, in the catalog, and the repositories never see those pull requests. A catalog release therefore costs one pull request per repository, instead of one per action and per repository.

## Why sync follows Dependabot

Dependabot edits the callers, not the manifest, whose format it does not know. If `sync` wrote the manifest's version back into the callers, it would undo every bump. Instead, the ownership hash ignores the version, and when every caller that nobody edited agrees on a newer version, `sync` updates `catalog:` in the manifest. Two different versions mean that a bump was only partly merged, so `sync` stops and says so ([ADR 0005](../adr/0005-sync-ownership.md)).

## When a release needs a look

The catalog's own bumps merge at any level, because each catalog release is tested before it is tagged. For every other dependency, `dependabot.automerge` lists the semver levels that merge without review, `[patch, minor]` by default, and major updates wait for a review.
