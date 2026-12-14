# Security policy

actionshelf writes and checks CI workflows for other repositories, so a flaw in it reaches every repository that uses it.

## Reporting a vulnerability

Report it privately through GitHub's [private vulnerability reporting](https://github.com/GregoireF/actionshelf/security/advisories/new), not in a public issue.

- You get a first answer within 7 days.
- A confirmed vulnerability is fixed in the next release, announced in a GitHub security advisory once the fix ships, and credited to you unless you prefer otherwise.

The security contact is the maintainer, [@GregoireF](https://github.com/GregoireF), through the private report above.

## Supported versions

Only the latest release receives security fixes. actionshelf is before 1.0, so a fix ships as a new patch or minor release, never as a backport.

## Verifying a release

Every release is built by `.github/workflows/release.yml` and attached to its GitHub release. PyPI will receive the same files through trusted publishing, without a long-lived token, once it is set up. The wheel and the source archive carry a signed SLSA provenance and an SPDX SBOM attestation made by that workflow:

```console
$ gh release download v0.1.0 --repo GregoireF/actionshelf --pattern '*.whl' --dir dist
$ gh attestation verify dist/actionshelf-0.1.0-py3-none-any.whl \
    --repo GregoireF/actionshelf \
    --signer-workflow GregoireF/actionshelf/.github/workflows/release.yml
```

The SBOM is also attached to the GitHub release as `sbom.spdx.json`.

## How the project protects itself

The workflows pin actions by exact tag with their SHAs in `.github/workflows/actions.lock`, use no cache in the release and documentation workflows, run with the least permissions, and start with harden-runner in every job that holds a write or OIDC token. The [threat model](https://gregoiref.github.io/actionshelf/explanation/threat-model/) and the [decision records](docs/adr/README.md) give the details and their sources.
