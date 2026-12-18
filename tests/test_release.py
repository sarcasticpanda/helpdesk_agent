"""The release zip holds the tracked project files and nothing private."""

import zipfile

import pytest

from scripts import package_release

needs_git = pytest.mark.skipif(not (package_release.ROOT / ".git").exists(), reason="building a release needs the git checkout")


@needs_git
def test_release_zip_has_required_files_and_no_private_ones(tmp_path, monkeypatch):
    files = package_release.tracked_files()
    monkeypatch.setattr(package_release, "tracked_files", lambda root=package_release.ROOT: [
        name for name in files if (package_release.ROOT / name).is_file()
    ])
    archive = package_release.build(tmp_path)
    version = package_release.project_version()
    assert archive.name == f"helpdesk-{version}.zip"
    with zipfile.ZipFile(archive) as bundle:
        names = bundle.namelist()
    assert all(name.startswith(f"helpdesk-{version}/") for name in names)
    for required in package_release.REQUIRED:
        assert f"helpdesk-{version}/{required}" in names
    assert not any(package_release.NEVER.search(name) for name in names)
    assert (tmp_path / f"{archive.name}.sha256").read_text(encoding="utf-8").split()[1] == archive.name


def test_release_refuses_private_files_and_missing_changelog_section(tmp_path):
    files = list(package_release.REQUIRED)
    version = package_release.project_version()
    with pytest.raises(ValueError, match="private"):
        package_release.check_contents([*files, "runtime/helpdesk.db"], version)
    with pytest.raises(ValueError, match="private"):
        package_release.check_contents([*files, "settings.toml"], version)
    with pytest.raises(ValueError, match="missing"):
        package_release.check_contents(files[1:], version)
    with pytest.raises(ValueError, match="no section"):
        package_release.check_contents(files, "9.9.9")
