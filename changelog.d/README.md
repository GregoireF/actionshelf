# Changelog fragments

A pull request that changes behavior (`feat`, `fix`, `perf` or `security`) adds one Markdown file here, named after its branch, such as `feat-container-entry.md`. Write it as the release notes will show it:

```markdown
### Added

- The `container` entry runs hadolint and builds the image without pushing it, for repositories with a Dockerfile.
```

The headings are `### Added`, `### Changed`, `### Fixed` and `### Security`. A pull request labeled `changelog/skip` needs no fragment. The `changelog` entry checks fragments with ship-it's `tools/releasenotes`, and it never reads this README as a fragment. When a version is released, the fragments are folded into `CHANGELOG.md` and removed.
