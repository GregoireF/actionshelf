# Tutorial: bring an existing repository under actionshelf

In this tutorial you take a repository that already has hand-written workflows. You hand the ones the catalog covers over to it, fix what can be fixed in the others, and finish with one required check. Nothing leaves your machine until you push.

You need [uv](https://docs.astral.sh/uv/), git, and a repository with a `.github/workflows/` directory. The examples come from a run on GregoireF/kiwa.

## 1. See where you start

From the root of the repository:

```console
$ uvx actionshelf doctor
.github/workflows/ci.yml:26: R12 job `lint`: `ubuntu-latest` changes OS without a commit; use an explicit label
.github/workflows/ci.yml:96: R12 job `coverage`: `ubuntu-latest` changes OS without a commit; use an explicit label
...
60 finding(s) in 18 workflow(s): R1=1, R7=7, R8=5, R9=1, R12=31, R13=15
```

Each line names a rule. `doctor` changes nothing, and the [rules reference](../reference/rules.md) gives the source of each rule.

## 2. Write the manifest

```console
$ uvx actionshelf init
wrote .github/actionshelf.yml
```

Open the file. `init` looked at the files git tracks (`Cargo.toml`, `Dockerfile`, the workflows) and proposed the entries that fit:

```yaml
version: 1
catalog: GregoireF/actionshelf-catalog@v0.1.0
workflows:
  - zizmor
  - actions-lock
  - secrets
  ...
dependabot:
  profile: solo-safe  # cooldown 7 days, grouped updates, majors apart
  ecosystems: auto   # detected: cargo, docker, github-actions
  automerge: [patch, minor]
```

Remove the entries you do not want with `actionshelf remove <entry>`. Your comments stay.

## 3. Hand your workflows over

```console
$ uvx actionshelf adopt --dry-run
adopt    .github/workflows/codeql.yml -> codeql
...
adopt    .github/workflows/license.yml -> license-headers
         license-headers: settings carried: {args: '--check --template .github/license-header.txt ...'}
...
partial  .github/workflows/zizmor.yml: zizmor; jobs left alone: zizmor-sarif
skip     zizmor: a hand-written workflow already does it and more; entry left out of the manifest
adopt    .github/dependabot.yml -> solo-safe profile
update   .github/dependabot.yml
create   .github/workflows/actionshelf.yml
...
delete   .github/workflows/codeql.yml  (covered by the catalog)
...
```

Each line starts with what `adopt` decided:

- `adopt` means the catalog does exactly what the file did. Its settings move into the manifest as inputs.
- `partial` means the file does more than the catalog entry, here a SARIF upload. The file stays, and the entry stays out of the manifest so the work does not run twice.
- `delete` means the new grouped workflow covers the file.

When the plan looks right, run it:

```console
$ uvx actionshelf adopt
```

## 4. Fix the rest

```console
$ uvx actionshelf doctor --fix
fixed .github/workflows/ci.yml:26: R12 job `lint`: ubuntu-latest -> ubuntu-26.04
fixed .github/workflows/ci.yml:96: R12 job `coverage`: ubuntu-latest -> ubuntu-26.04
...
15 finding(s) in 16 workflow(s): R1=1, R12=4, R13=10
```

`--fix` changes only the lines it reports: moving runner labels, missing timeouts, missing concurrency groups, checkout credentials and caches in workflows that publish. The findings left need your judgement. Here they are the missing lockfile, a retired runner set in the release tool's own configuration, and jobs that hold a write token without harden-runner: adding it means choosing between audit and block mode for each job.

## 5. Lock the actions

```console
$ gh extension install github/gh-actions-lock
$ gh actions-lock
```

Review `.github/workflows/actions.lock`. It holds one SHA per action, including the actions that other actions use. If a workflow uses a local action (`uses: ./actions/x`), run `gh actions-lock --ignore-local-actions` instead. From now on, the `actions-lock` entry fails any pull request whose workflows and lockfile disagree.

## 6. Check, commit and require the gate

```console
$ uvx actionshelf sync --check && uvx actionshelf doctor
$ git switch -c chore/actionshelf && git add -A && git commit -s
```

Open the pull request. The check that matters is `gate`. Make it the only required check of the branch ruleset, as [require the gate](../how-to/require-the-gate.md) explains.

## What you did

You replaced copies of workflows with callers of one catalog, kept what the catalog cannot do yet, and fixed the rest line by line. The next time the catalog improves, this repository gets one Dependabot pull request. [How an update reaches every repository](../explanation/update-flow.md) explains how.
