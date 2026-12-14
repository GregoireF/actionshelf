# SPDX-License-Identifier: Apache-2.0
from pathlib import Path

from actionshelf import manifest
from actionshelf.cli import main


def make_repo(tmp_path: Path) -> Path:
    (tmp_path / "go.mod").write_text("module example.com/x\n")
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "ci.yml").write_text("on: push\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n      - run: true\n")
    return tmp_path


def test_init_add_remove(tmp_path: Path, capsys):
    repo = make_repo(tmp_path)
    assert main(["-C", str(repo), "init"]) == 0
    text = (repo / manifest.MANIFEST_PATH).read_text()
    m = manifest.load(text)
    assert "zizmor" in m.workflow_names()
    assert "codeql" in m.workflow_names()  # go detected
    assert "gomod" in text
    assert "github-actions" in text

    assert main(["-C", str(repo), "add", "links"]) == 0
    assert manifest.load((repo / manifest.MANIFEST_PATH).read_text()).workflow_names()[-1] == "links"
    assert main(["-C", str(repo), "remove", "links"]) == 0
    assert (repo / manifest.MANIFEST_PATH).read_text() == text


def test_init_refuses_overwrite(tmp_path: Path):
    repo = make_repo(tmp_path)
    assert main(["-C", str(repo), "init"]) == 0
    assert main(["-C", str(repo), "init"]) == 1


def test_doctor_reports_and_fails(tmp_path: Path, capsys):
    repo = make_repo(tmp_path)
    assert main(["-C", str(repo), "doctor"]) == 1
    out = capsys.readouterr().out
    for rule in ("R1", "R4", "R8", "R9", "R10", "R12"):
        assert rule in out


def test_schema_is_json(capsys):
    import json

    assert main(["schema"]) == 0
    out = capsys.readouterr().out
    schema = json.loads(out)
    assert schema["title"] == "actionshelf manifest"
    # Every manifest `init` writes points editors at this file on main: it must exist and be current.
    assert manifest.SCHEMA_URL.endswith("/main/schema/actionshelf.schema.json")
    committed = Path(__file__).parent.parent / "schema" / "actionshelf.schema.json"
    assert committed.read_text(encoding="utf-8") == out, "run: actionshelf schema > schema/actionshelf.schema.json"


MANIFEST = "version: 1\ncatalog: GregoireF/actionshelf-catalog@v0.1.0\n"


def write_manifest(tmp_path: Path, body: str) -> Path:
    path = tmp_path / manifest.MANIFEST_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(MANIFEST + body, encoding="utf-8")
    return path


TAIL = "dependabot:\n  profile: manual\n"


def test_add_and_remove_keep_a_flow_list_on_its_line(tmp_path: Path):
    path = write_manifest(tmp_path, "workflows: [zizmor, secrets]  # norms\n" + TAIL)
    assert main(["-C", str(tmp_path), "add", "dco"]) == 0
    assert path.read_text(encoding="utf-8") == MANIFEST + "workflows: [zizmor, secrets, dco]  # norms\n" + TAIL
    assert main(["-C", str(tmp_path), "remove", "zizmor"]) == 0
    assert path.read_text(encoding="utf-8") == MANIFEST + "workflows: [secrets, dco]  # norms\n" + TAIL


def test_add_to_an_empty_or_missing_list(tmp_path: Path):
    path = write_manifest(tmp_path, "workflows: []\n")
    assert main(["-C", str(tmp_path), "add", "zizmor"]) == 0
    assert path.read_text(encoding="utf-8") == MANIFEST + "workflows: [zizmor]\n"
    path = write_manifest(tmp_path, "")
    assert main(["-C", str(tmp_path), "add", "zizmor"]) == 0
    assert manifest.load(path.read_text(encoding="utf-8")).workflow_names() == ["zizmor"]


def test_input_errors_exit_2_without_a_traceback(tmp_path: Path, capsys):
    assert main(["-C", str(tmp_path), "add", "zizmor"]) == 2  # no manifest
    write_manifest(tmp_path, "workflows: nope\n")
    assert main(["-C", str(tmp_path), "add", "zizmor"]) == 2
    assert main(["-C", str(tmp_path), "policy", "--check", str(tmp_path / "missing.json")]) == 2
    (tmp_path / "p.json").write_text("{not json", encoding="utf-8")
    assert main(["-C", str(tmp_path), "policy", "--check", str(tmp_path / "p.json")]) == 2
    assert main(["-C", str(tmp_path), "doctor", "--rules", "R8"]) == 2  # --rules needs --fix
    assert main(["-C", str(tmp_path), "doctor", "--fix", "--rules", "R2"]) == 2  # R2 is not fixable
    assert main(["-C", str(tmp_path), "sync", "--catalog-sha", "abc"]) == 2
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert err.count("error: ") == 7


def test_github_annotations_escape_their_properties():
    from actionshelf.cli import _escape_property

    assert _escape_property(".github/workflows/a,b:c.yml") == ".github/workflows/a%2Cb%3Ac.yml"
