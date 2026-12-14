# SPDX-License-Identifier: Apache-2.0
"""Startup benchmark: composite action (uv) against a Docker container action.

What actionshelf-action would cost per job, measured on the same `doctor` run:

* composite: `uv tool run --from <wheel> actionshelf ...`, cold (empty uv cache) and
  warm (cache filled);
* docker: image size, cold base image pull, and warm `docker run`.

Usage (Docker running, wheel built with `uv build`):
  uv run python bench/startup.py <repository to check>

The base image pull depends on the network; on a GitHub runner both the pull and uv's
download are faster, so read the ratio, not the absolute numbers.
"""

from __future__ import annotations

import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "actionshelf-bench:local"
BASE = "python:3.13-slim"


def timed(cmd: list[str], env: dict[str, str] | None = None) -> float:
    start = time.perf_counter()
    subprocess.run(cmd, check=False, capture_output=True, env=env)  # noqa: S603 - fixed argv
    return time.perf_counter() - start


def runs(n: int, cmd: list[str], env: dict[str, str] | None = None) -> list[float]:
    return [timed(cmd, env) for _ in range(n)]


def fmt(xs: list[float]) -> str:
    return f"{statistics.median(xs):.2f} s (min {min(xs):.2f}, n={len(xs)})"


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    repo = Path(sys.argv[1]).resolve()
    wheels = sorted((ROOT / "dist").glob("actionshelf-*.whl"))
    if not wheels:
        print("no wheel in dist/: run `uv build` first")
        return 2
    wheel = str(wheels[-1])
    doctor = ["doctor", "--format", "json"]

    # composite: uv tool run, cold then warm
    cold: list[float] = []
    for _ in range(3):
        with tempfile.TemporaryDirectory() as cache:
            env = {**os.environ, "UV_CACHE_DIR": cache, "UV_TOOL_DIR": cache + "/tools"}
            cold.append(
                timed(
                    ["uv", "tool", "run", "--isolated", "--from", wheel, "actionshelf", "-C", str(repo), *doctor], env
                )
            )
    warm = runs(5, ["uv", "tool", "run", "--from", wheel, "actionshelf", "-C", str(repo), *doctor])

    # docker: build (not timed: a released image is built once), size, cold pull, warm run
    subprocess.run(["docker", "build", "-q", "-t", IMAGE, "-f", "bench/Dockerfile", "."], check=True, cwd=ROOT)  # noqa: S603, S607
    inspect = ["docker", "image", "inspect", IMAGE, "--format", "{{.Size}}"]
    size = subprocess.run(inspect, check=True, capture_output=True, text=True).stdout.strip()  # noqa: S603
    pull: list[float] = []
    for _ in range(2):
        subprocess.run(["docker", "rmi", "-f", BASE], check=False, capture_output=True)  # noqa: S603, S607
        pull.append(timed(["docker", "pull", "-q", BASE]))
    mount = f"{repo}:/repo:ro"
    dwarm = runs(5, ["docker", "run", "--rm", "-v", mount, IMAGE, *doctor])

    print("| Variant | Cold | Warm |")
    print("|---|---|---|")
    print(f"| composite (uv tool run) | {fmt(cold)} | {fmt(warm)} |")
    print(f"| docker (image {int(size) / 1e6:.0f} MB) | base pull {fmt(pull)} | {fmt(dwarm)} |")
    shutil.rmtree(ROOT / ".bench", ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
