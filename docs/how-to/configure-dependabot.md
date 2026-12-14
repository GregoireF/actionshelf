# Configure Dependabot

`sync` writes `.github/dependabot.yml` from the `dependabot:` section of the manifest. Dependabot cannot share a configuration between repositories, so this section is where the shared part lives.

## The default profile

```yaml
dependabot:
  profile: solo-safe
  ecosystems: auto
  automerge: [patch, minor]
```

With `solo-safe`, every ecosystem gets the same settings. Updates are checked once a week, on a day and at a time derived from the repository name, so your repositories do not all open pull requests at once. A new version waits 7 days before Dependabot proposes it. Minor and patch updates arrive grouped in one pull request, and each major update arrives on its own. Commit messages follow the utils norms: `👷 ci(deps): ...` for an action, `📦️ build(deps): ...` for any other dependency.

## Choose the time zone

The weekly slot is in UTC unless you name a time zone:

```yaml
dependabot:
  timezone: Europe/Paris
```

Any IANA time zone name works.

## Labels, assignees and limits

```yaml
dependabot:
  labels: [dependencies]
  assignees: [GregoireF]
  open-pull-requests-limit: 5
```

Reviewers come from `CODEOWNERS`, not from the Dependabot configuration.

## Ignore a dependency or a version

```yaml
dependabot:
  ignore:
    - dependency-name: "@types/node"
      ecosystem: npm                        # only for npm; leave it out to apply to every ecosystem
      update-types: [version-update:semver-major]
    - dependency-name: golang.org/x/tools
      versions: [">=0.30.0"]
```

## Choose the ecosystems

By default the ecosystems come from what `detect` finds. To name them yourself:

```yaml
dependabot:
  ecosystems: [gomod, github-actions]
```

## Keep your own dependabot.yml

```yaml
dependabot:
  profile: manual
```

With `manual`, `sync` never touches `.github/dependabot.yml`. `adopt` switches to `manual` by itself when your existing file uses something the profile cannot express, such as registries, labels that differ between ecosystems, or `allow` rules.

## Allow auto-merge in the repository

The `dependabot-automerge` entry runs `gh pr merge --auto`, which only works when the repository allows auto-merge. Turn on "Allow auto-merge" under Settings, General. The pull request then merges as soon as `gate` passes.

## Change what merges by itself

`automerge: [patch]` merges patch updates only, and `automerge: []` turns auto-merge off. Updates of the catalog itself always merge, because each catalog release is tested before it is tagged.
