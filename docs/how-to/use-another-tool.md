# Use another tool than the catalog's

The catalog picks one tool for each job: ship-it for conventions, addlicense for license headers, Dependabot for updates and gitleaks for secrets. It does not offer alternatives. To use another tool, keep a hand-written workflow for that job and leave the entry out of the manifest. Everything else keeps working, and `adopt` recognizes several common tools so it does not add a second workflow for the same job.

| Job | Catalog entry | Common alternative | What to do |
|---|---|---|---|
| Pull request title | `pr-title` (ship-it, gitmoji and Conventional Commits) | [`amannn/action-semantic-pull-request`](https://github.com/amannn/action-semantic-pull-request) | Keep your workflow. `adopt` already recognizes it as `pr-title`. |
| Repository labels | `labels` (`ship sync`) | [`EndBug/label-sync`](https://github.com/EndBug/label-sync), [`crazy-max/ghaction-github-labeler`](https://github.com/crazy-max/ghaction-github-labeler) | Keep your workflow. `adopt` recognizes both as `labels`. |
| Pull request labels | `pr-labels` (`ship label`, by type and size) | [`actions/labeler`](https://github.com/actions/labeler) (by changed paths) | Keep both if you want both kinds of labels. |
| Changelog | `changelog` (fragments in `changelog.d/`) | [git-cliff](https://git-cliff.org), [release-please](https://github.com/googleapis/release-please-action) | Remove the entry. Your release workflow writes the changelog. |
| Dependency updates | Dependabot with the `solo-safe` profile | [Renovate](https://docs.renovatebot.com) | Set `dependabot.profile: manual`, delete `dependabot.yml`, and set `automerge: []`. |
| License headers | `license-headers` (addlicense) | [`apache/skywalking-eyes`](https://github.com/apache/skywalking-eyes) | Remove the entry. |
| Secrets | `secrets` (the gitleaks binary) | [trufflehog](https://github.com/trufflesecurity/trufflehog) | Remove the entry. Note that trufflehog verifies a secret by calling the service it belongs to. |

## Share your alternative

A tool that several of your repositories use belongs in a catalog, and any repository can be one. Fork actionshelf-catalog or start your own with the same `catalog.yml` format, then point `catalog:` at it. [Write a catalog entry](write-a-catalog-entry.md) explains the format.
