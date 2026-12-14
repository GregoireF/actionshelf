# SPDX-License-Identifier: Apache-2.0
"""Detect a repository's stacks from the files it contains."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

_PYPROJECT = "pyproject"
# Marker file (glob) -> (stack, Dependabot package-ecosystem)
_MARKERS: tuple[tuple[str, str, str], ...] = (
    ("go.mod", "go", "gomod"),
    ("Cargo.toml", "rust", "cargo"),
    ("*.csproj", "dotnet", "nuget"),
    ("*.sln", "dotnet", "nuget"),
    ("global.json", "dotnet", "dotnet-sdk"),
    # Resolved after the scan: `uv` next to a uv.lock (or under a uv workspace), `pip` otherwise.
    ("pyproject.toml", "python", _PYPROJECT),
    ("uv.lock", "python", "uv"),
    ("requirements*.txt", "python", "pip"),
    ("package.json", "node", "npm"),
    ("bun.lock", "node", "bun"),
    ("*.tf", "opentofu", "terraform"),
    ("Dockerfile", "docker", "docker"),
    (".devcontainer/devcontainer.json", "devcontainer", "devcontainers"),
    ("Gemfile", "ruby", "bundler"),
    ("apm.yml", "agent-packages", "apm"),
)

_SKIP_DIRS = {".git", "node_modules", "target", ".venv", "venv", "dist", "build", ".terraform"}
# Sample and test projects are not dependencies of the repository.
DEFAULT_EXCLUDES = frozenset({"examples", "testdata", "fixtures", "test-fixtures", "__fixtures__"})
# A manifest at the root of these ecosystems is a workspace that already covers its members
# (Cargo workspace + Cargo.lock, .sln for NuGet, uv workspace + uv.lock).
_WORKSPACE_ECOSYSTEMS = frozenset({"cargo", "nuget", "uv"})


@dataclass
class Detection:
    """Stacks and Dependabot ecosystems found in a repository.

    Attributes:
        stacks: Stack names (`go`, `rust`, `python`, `docker`...).
        ecosystems: Dependabot ecosystem -> directories where it was found.
    """

    stacks: set[str] = field(default_factory=set)
    ecosystems: dict[str, set[str]] = field(default_factory=dict)  # ecosystem -> directories

    def add(self, stack: str, ecosystem: str, directory: str) -> None:
        """Record one marker file: its stack, and its ecosystem in *directory*."""
        self.stacks.add(stack)
        self.ecosystems.setdefault(ecosystem, set()).add(directory)


def _git_files(root: Path) -> list[Path] | None:
    """Files tracked by git (build outputs and ignored files never count), or None."""
    if not (root / ".git").exists():
        return None
    try:
        out = subprocess.run(  # noqa: S603 - fixed argv, no shell
            ["git", "-C", str(root), "ls-files", "-z"],  # noqa: S607 - git from PATH
            capture_output=True,
            check=True,
            timeout=30,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return [root / p for p in out.decode("utf-8", "replace").split("\0") if p]


def _iter_files(root: Path, max_depth: int, excludes: frozenset[str]):
    tracked = _git_files(root)
    if tracked is not None:
        for file in tracked:
            parts = file.relative_to(root).parts[:-1]
            if len(parts) <= max_depth and not any(p in excludes for p in parts):
                yield file
        return
    stack = [(root, 0)]
    while stack:
        current, depth = stack.pop()
        try:
            entries = list(current.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.is_dir():
                if entry.name not in _SKIP_DIRS and entry.name not in excludes and depth < max_depth:
                    stack.append((entry, depth + 1))
            else:
                yield entry


def detect(root: Path, max_depth: int = 3, excludes: frozenset[str] = DEFAULT_EXCLUDES) -> Detection:
    """Scan *root* (up to *max_depth* directories deep) for stack markers."""
    found = Detection()
    workflows = root / ".github" / "workflows"
    if workflows.is_dir() and any(workflows.glob("*.y*ml")):
        found.add("github-actions", "github-actions", "/")
    for file in _iter_files(root, max_depth, excludes):
        rel_dir = "/" + file.parent.relative_to(root).as_posix()
        rel_dir = "/" if rel_dir == "/." else rel_dir
        rel_path = file.relative_to(root).as_posix()
        for pattern, stack, ecosystem in _MARKERS:
            if "/" in pattern:
                if rel_path == pattern:
                    found.add(stack, ecosystem, "/")
            elif file.match(pattern):
                found.add(stack, ecosystem, rel_dir)
    # Dependabot's `uv` ecosystem needs a uv.lock; `pip` reads pyproject.toml for pip,
    # Poetry and the other PEP 621 tools.
    pyprojects = found.ecosystems.pop(_PYPROJECT, set())
    uv_dirs = found.ecosystems.get("uv", set())
    others = {d for d in pyprojects if d not in uv_dirs and "/" not in uv_dirs}
    if others:
        found.ecosystems.setdefault("pip", set()).update(others)
    # global.json pins an SDK for projects next to it; alone it is a template or a config file.
    if "dotnet-sdk" in found.ecosystems and "nuget" not in found.ecosystems:
        del found.ecosystems["dotnet-sdk"]
        found.stacks.discard("dotnet")
    for ecosystem in _WORKSPACE_ECOSYSTEMS & found.ecosystems.keys():
        if "/" in found.ecosystems[ecosystem]:
            found.ecosystems[ecosystem] = {"/"}
    # Dependabot's `bun` ecosystem owns the package.json next to a bun.lock.
    if "bun" in found.ecosystems and "npm" in found.ecosystems:
        found.ecosystems["npm"] -= found.ecosystems["bun"]
        if not found.ecosystems["npm"]:
            del found.ecosystems["npm"]
    return found
