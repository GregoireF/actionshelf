# Solo and team use

The defaults fit a maintainer who works alone. Dependabot pull requests merge themselves once the gate passes, and idle issues are closed. A team needs reviews and a shared queue. Nothing in the catalog assumes one or the other. The difference lives in the manifest and in the repository's ruleset.

| Concern | Solo, the default | Team |
|---|---|---|
| Required checks | The ruleset requires `gate`. | The same, with a required review from code owners. |
| Merge queue | Not needed. | Turn it on. The grouped workflow already runs on `merge_group`, and the entries that check code run there. |
| Dependabot auto-merge | `automerge: [patch, minor]` | `automerge: [patch]`, or `[]` to review everything. A review required by the ruleset still applies to auto-merge. |
| Who looks at updates | You. | Set `dependabot.assignees`. Reviewers come from `CODEOWNERS`, which replaced Dependabot's `reviewers` option. |
| Stale issues | Closed after 90 days of inactivity and 30 more days with the stale label. | `stale: {days-before-issue-close: -1}` labels them and never closes them. |
| Labels | The `labels` entry, with ship-it's taxonomy. | The same, one taxonomy for everyone. |
| How a pull request was written | The `authorship` entry. | The same. Agents are welcome, and reviewers see which part they wrote. |

## Why the gate works with a merge queue

A merge queue tests the merged result before it lands, and it only waits for checks that run on `merge_group`. The entries that check the code (zizmor, actions-lock, secrets, codeql, license headers, container) run on `push`, and so also on `merge_group`. The entries that read the pull request itself, such as its title, body, branch or labels, are skipped there, and the gate allows that. One ruleset therefore works with and without a queue ([ADR 0007](../adr/0007-grouped-workflow-and-gate.md)).
