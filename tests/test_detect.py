# SPDX-License-Identifier: Apache-2.0
from pathlib import Path

from actionshelf.detect import detect


def touch(root: Path, *paths: str) -> None:
    for p in paths:
        f = root / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("")


def test_examples_and_fixtures_are_ignored(tmp_path: Path):
    # kiwa ships sample projects under examples/demo/*: they are not its dependencies.
    touch(tmp_path, "Cargo.toml", "examples/demo/billing/go.mod", "tests/fixtures/app/package.json")
    found = detect(tmp_path)
    assert set(found.ecosystems) == {"cargo"}


def test_workspace_root_covers_members(tmp_path: Path):
    touch(tmp_path, "Cargo.toml", "crates/a/Cargo.toml", "crates/b/Cargo.toml")
    assert detect(tmp_path).ecosystems["cargo"] == {"/"}


def test_go_modules_stay_separate(tmp_path: Path):
    touch(tmp_path, "go.mod", "tools/go.mod")
    assert detect(tmp_path).ecosystems["gomod"] == {"/", "/tools"}


def test_bun_owns_package_json(tmp_path: Path):
    touch(tmp_path, "package.json", "bun.lock")
    found = detect(tmp_path)
    assert "npm" not in found.ecosystems
    assert found.ecosystems["bun"] == {"/"}


def test_workflows_mean_github_actions(tmp_path: Path):
    touch(tmp_path, ".github/workflows/ci.yml")
    assert detect(tmp_path).ecosystems["github-actions"] == {"/"}


def test_pyproject_without_uv_lock_is_pip(tmp_path: Path):
    # Poetry, Hatch or plain pip: Dependabot's `uv` ecosystem needs a uv.lock.
    touch(tmp_path, "pyproject.toml", "poetry.lock")
    assert detect(tmp_path).ecosystems == {"pip": {"/"}}


def test_pyproject_with_uv_lock_is_uv(tmp_path: Path):
    touch(tmp_path, "pyproject.toml", "uv.lock")
    assert detect(tmp_path).ecosystems == {"uv": {"/"}}


def test_uv_workspace_covers_its_members(tmp_path: Path):
    touch(tmp_path, "pyproject.toml", "uv.lock", "packages/a/pyproject.toml")
    assert detect(tmp_path).ecosystems == {"uv": {"/"}}


def test_global_json_alone_is_not_a_dotnet_project(tmp_path):
    (tmp_path / "configs" / "dotnet").mkdir(parents=True)
    (tmp_path / "configs" / "dotnet" / "global.json").write_text('{"sdk": {"version": "10.0.100"}}')
    found = detect(tmp_path)
    assert "dotnet" not in found.stacks
    assert "dotnet-sdk" not in found.ecosystems
    (tmp_path / "app.csproj").write_text("<Project />")
    found = detect(tmp_path)
    assert "dotnet" in found.stacks
    assert found.ecosystems["dotnet-sdk"] == {"/configs/dotnet"}
