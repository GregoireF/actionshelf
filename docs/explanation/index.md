# Explanation

These pages explain why actionshelf works the way it does. Each one links to the decision records that hold the evidence.

| Page | Topic |
|---|---|
| [Architecture](architecture.md) | The CLI, the catalog, the action, and what runs where. |
| [How an update reaches every repository](update-flow.md) | One catalog release, one pull request per repository. |
| [Who owns a generated file](ownership.md) | The header, the hash, and what `sync` refuses to overwrite. |
| [Security model](security-model.md) | Tokens, permissions, pins, and the attack each choice answers. |
| [Solo and team use](solo-and-team.md) | What changes when more than one person merges. |
| [Threat model of the catalog](threat-model.md) | The threats, defenses and proofs of each catalog workflow. |
