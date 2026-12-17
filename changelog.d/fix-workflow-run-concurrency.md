### Fixed

- A caller triggered by `workflow_run`, such as `heal`, takes one concurrency group per watched run. Every such run comes from the default branch, so the shared group cancelled all but the last when several workflows failed together. Run `actionshelf sync` to rewrite it.
