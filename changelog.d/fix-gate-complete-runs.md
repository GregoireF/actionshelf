### Security

- Every job of `.github/workflows/actionshelf.yml` runs on every pull request activity type. A title or body edit started a run where the code checks were skipped, and its `gate` passed, so a pull request could become mergeable without them. Run `actionshelf sync` to rewrite the workflow.
