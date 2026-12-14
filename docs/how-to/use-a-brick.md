# Call a brick from your own workflow

A brick is a catalog workflow meant to run inside one of your own workflows, usually a release. `sync` never generates a caller for it, and it refuses a brick listed in the manifest.

## Release provenance

```yaml
jobs:
  build:
    runs-on: ubuntu-26.04
    timeout-minutes: 20
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@v7.0.1
        with:
          persist-credentials: false
      - run: make dist
      - uses: actions/upload-artifact@v7.0.2
        with:
          name: dist
          path: dist/

  provenance:
    needs: build
    permissions:
      contents: read
      actions: read
      id-token: write
      attestations: write
    uses: GregoireF/actionshelf-catalog/.github/workflows/release-provenance.yml@<full commit SHA> # v0.1.0
    with:
      artifact: dist
      subject-path: dist/*
```

Anyone can then verify a released file:

```console
$ gh attestation verify dist/tool_linux_amd64.tar.gz -R owner/repo
```

Pin the catalog by its full commit SHA, with the version in a comment, as the generated callers do. The workflow lockfile does not pin calls to reusable workflows (rule R2), and Dependabot keeps the SHA and the comment up to date.
