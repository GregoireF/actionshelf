# 0008: actionshelf-action is a composite action, not a Docker action

Status: accepted on 2026-11-29.

## Question

Should actionshelf-action, and the CLI, ship as a container image?

## Measurement

`bench/startup.py` runs the same `actionshelf doctor` on a clone of kiwa, which has 21 workflows, in both ways. It ran on Windows 11 with Docker Desktop 28.0.1.

| Variant | Cold | Warm |
|---|---|---|
| Composite action (`uv tool run --from <wheel>`) | 1.69 s, with an empty uv cache | 0.65 s |
| Docker container action (a 47 MB image based on python:3.13-slim) | 3.41 s to pull the base image, before the run itself | 0.82 s |

A Docker action is pulled or built at the start of every job. The composite action pays for uv's download once per runner.

Docker container actions also run only on Linux runners ([about custom actions](https://docs.github.com/en/actions/sharing-automations/creating-actions/about-custom-actions)), while the composite action runs on Linux, Windows and macOS.

## Decision

actionshelf-action stays a composite action that runs `setup-uv`, then `uvx actionshelf==<version>`.

The CLI gets no container image. `uvx` already runs it without installing Python by hand, and an image would add a registry, a signature and a release step for no measurable gain.

Docker stays where it helps the repositories themselves, in the `container` catalog entry, which runs hadolint and then builds the image without pushing it.

## To confirm on a runner

What matters is the ratio, since the absolute times depend on the network. Probe P8 on the sandbox measures both variants on `ubuntu-26.04`.
