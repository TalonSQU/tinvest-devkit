"""Check bilingual documentation and generated templates without network access."""

from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from tinvest_devkit.scaffold import scaffold_project


ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\[[^\]\n]+\]\(([^\s)]+)\)")


def _documents(root: Path) -> set[Path]:
    return set(root.glob("*.md")) | set((root / "docs").rglob("*.md"))


def _check_pairs(root: Path) -> None:
    docs = _documents(root)
    assert docs, "no documentation found"
    for path in sorted(docs):
        if path.name.endswith(".en.md"):
            original = path.with_name(path.name.removesuffix(".en.md") + ".md")
            translation = path
        else:
            original = path
            translation = path.with_name(path.stem + ".en.md")
        assert original in docs and translation in docs, f"missing pair: {path}"
        source = path.read_text(encoding="utf-8")
        header = "\n".join(source.splitlines()[:5])
        assert f"]({original.name})" in header, f"missing Russian navigation: {path}"
        assert f"]({translation.name})" in header, f"missing English navigation: {path}"
        assert re.search(r"[А-Яа-яЁё]", "\n".join(original.read_text(encoding="utf-8").splitlines()[4:])), original


def _check_local_links(root: Path) -> None:
    for path in sorted(_documents(root)):
        for target in LINK.findall(path.read_text(encoding="utf-8")):
            url = urlsplit(target)
            if url.scheme or url.netloc or not url.path:
                continue
            resolved = (path.parent / unquote(url.path)).resolve()
            assert resolved.is_relative_to(root.resolve()), (path, target)
            assert resolved.exists(), (path, target)


def _code_blocks(path: Path) -> list[str]:
    return re.findall(r"^~~~[^\n]*\n(.*?)^~~~[ \t]*$", path.read_text(encoding="utf-8"),
                      re.MULTILINE | re.DOTALL)


def test_repository_documentation_has_language_pairs():
    _check_pairs(ROOT)


def test_repository_documentation_local_links_resolve():
    _check_local_links(ROOT)


def test_active_documentation_commands_match():
    for name in ("README.md", "docs/ARCHITECTURE.md", "docs/DEVELOPMENT.md",
                 "docs/TROUBLESHOOTING.md"):
        path = ROOT / name
        translation = path.with_name(path.stem + ".en.md")
        assert _code_blocks(path) == _code_blocks(translation), name


def test_generated_project_has_bilingual_documentation(tmp_path):
    result = scaffold_project("BilingualExample", destination=tmp_path)
    root = result.project_path
    assert {p.relative_to(root).as_posix() for p in _documents(root)} == {
        "README.md", "README.en.md", "docs/ARCHITECTURE.md",
        "docs/ARCHITECTURE.en.md",
    }
    _check_pairs(root)
    _check_local_links(root)
    assert not (root / ".env").exists()
    assert not (root / ".venv").exists()


def test_active_release_metadata_matches_package():
    import tomllib
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    for suffix in ("", ".en"):
        readme = (ROOT / f"README{suffix}.md").read_text(encoding="utf-8")
        roadmap = (ROOT / f"docs/ROADMAP{suffix}.md").read_text(encoding="utf-8")
        changelog = (ROOT / f"CHANGELOG{suffix}.md").read_text(encoding="utf-8")
        assert version in readme.splitlines()[4]
        assert version in roadmap.splitlines()[6]
        assert re.search(r"^## (\\d+\\.\\d+\\.\\d+)", changelog, re.M).group(1) == version


def test_consumer_import_contract_matches_distribution_smoke():
    import ast
    source = ast.parse((ROOT / "tools/ci_distribution.py").read_text(encoding="utf-8"))
    script = next(node.value.value for node in ast.walk(source)
                  if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                  and any(isinstance(t, ast.Name) and t.id == "script" for t in node.targets))
    actual = {(node.module.removeprefix("tinvest_devkit."), alias.name)
              for node in ast.walk(ast.parse(script)) if isinstance(node, ast.ImportFrom)
              and node.module and node.module.startswith("tinvest_devkit.") for alias in node.names}
    assert actual
    for suffix in ("", ".en"):
        doc = (ROOT / f"docs/CONSUMER_API{suffix}.md").read_text(encoding="utf-8")
        expected = {(module, name) for module, entries in re.findall(r"^\\| `(\\w+)` \\| (.+) \\|$", doc, re.M)
                    for name in re.findall(r"`(\\w+)`", entries)}
        assert expected == actual
