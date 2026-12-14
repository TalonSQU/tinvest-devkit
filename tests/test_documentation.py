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
