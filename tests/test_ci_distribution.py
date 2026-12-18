import io
import tarfile
import zipfile

import pytest

from tools.ci_distribution import inspect_sdist, inspect_wheel


def write_wheel(path, names):
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            entry = zipfile.ZipInfo(name)
            # ZipInfo normalizes native separators on Windows; preserve raw fixture.
            entry.filename = name
            archive.writestr(entry, b"fixture")


def write_sdist(path, names):
    with tarfile.open(path, "w:gz") as archive:
        for name in names:
            entry = tarfile.TarInfo(name)
            entry.size = 1
            archive.addfile(entry, io.BytesIO(b"x"))


def test_distribution_positive_controls(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "README.md").touch()
    (source / "docs").mkdir()
    (source / "docs" / "guide.md").touch()
    wheel = tmp_path / "package.whl"
    write_wheel(wheel, ["tinvest_devkit/client.py"])
    assert inspect_wheel(wheel) == 1
    sdist = tmp_path / "package.tar.gz"
    write_sdist(sdist, ["package/README.md", "package/docs/guide.md",
                        "package/LICENSE", "package/requirements.txt"])
    assert inspect_sdist(sdist, source) == 2


@pytest.mark.parametrize("name", [".env", "private.db", "pkg/../outside", "/absolute"])
def test_wheel_rejects_unsafe_members(tmp_path, name):
    wheel = tmp_path / "package.whl"
    write_wheel(wheel, ["tinvest_devkit/client.py", name])
    with pytest.raises(ValueError, match="wheel content"):
        inspect_wheel(wheel)


def test_sdist_rejects_missing_docs_and_secret(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "README.md").touch()
    sdist = tmp_path / "package.tar.gz"
    write_sdist(sdist, ["package/LICENSE", "package/requirements.txt"])
    with pytest.raises(ValueError, match="missing"):
        inspect_sdist(sdist, source)
    write_sdist(sdist, ["package/README.md", "package/LICENSE",
                        "package/requirements.txt", "package/.env"])
    with pytest.raises(ValueError, match="archive content"):
        inspect_sdist(sdist, source)


@pytest.mark.parametrize("name", ["C:/outside", "pkg\\outside", "pkg/.ENV",
                                  "pkg/.env.", "pkg/private.DB", "pkg/private.SQLITE3", "pkg/private.db.", "pkg/.. /outside",
                                  "pkg/CON.txt", "pkg/a//b", "pkg/a/./b"])
def test_cross_platform_archive_names(tmp_path, name):
    wheel = tmp_path / "package.whl"
    write_wheel(wheel, ["tinvest_devkit/client.py", name])
    with pytest.raises(ValueError, match="wheel content"):
        inspect_wheel(wheel)
    source = tmp_path / "source"
    source.mkdir()
    (source / "README.md").touch()
    sdist = tmp_path / "package.tar.gz"
    write_sdist(sdist, ["package/README.md", "package/LICENSE",
                        "package/requirements.txt", name])
    with pytest.raises(ValueError, match="archive content"):
        inspect_sdist(sdist, source)


def test_wheel_case_alias_and_special_member(tmp_path):
    import stat
    wheel = tmp_path / "package.whl"
    write_wheel(wheel, ["tinvest_devkit/client.py", "Pkg/a", "pkg/b"])
    with pytest.raises(ValueError, match="wheel content"):
        inspect_wheel(wheel)
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("tinvest_devkit/client.py", b"fixture")
        entry = zipfile.ZipInfo("link")
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(entry, b"target")
    with pytest.raises(ValueError, match="wheel content"):
        inspect_wheel(wheel)


@pytest.mark.parametrize("names", [("pkg/a", "pkg/a/b"), ("pkg/a/b", "pkg/a")])
def test_file_parent_conflict(tmp_path, names):
    wheel = tmp_path / "package.whl"
    write_wheel(wheel, ["tinvest_devkit/client.py", *names])
    with pytest.raises(ValueError, match="wheel content"):
        inspect_wheel(wheel)
    source = tmp_path / "source"
    source.mkdir()
    (source / "README.md").touch()
    sdist = tmp_path / "package.tar.gz"
    write_sdist(sdist, ["pkg/README.md", "pkg/LICENSE", "pkg/requirements.txt", *names])
    with pytest.raises(ValueError, match="archive content"):
        inspect_sdist(sdist, source)


def test_required_document_must_be_file(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "README.md").touch()
    sdist = tmp_path / "package.tar.gz"
    with tarfile.open(sdist, "w:gz") as archive:
        for name in ("pkg", "pkg/README.md"):
            entry = tarfile.TarInfo(name)
            entry.type = tarfile.DIRTYPE
            archive.addfile(entry)
        for name in ("pkg/LICENSE", "pkg/requirements.txt"):
            archive.addfile(tarfile.TarInfo(name))
    with pytest.raises(ValueError, match="missing"):
        inspect_sdist(sdist, source)


def test_explicit_directory_allowed(tmp_path):
    wheel = tmp_path / "package.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("tinvest_devkit/", b"")
        archive.writestr("tinvest_devkit/client.py", b"x")
    assert inspect_wheel(wheel) == 2
