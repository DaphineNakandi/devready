import io
import stat
import zipfile

import pytest

from core import zip_handler


def make_archive(entries):
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in entries:
            archive.writestr(name, content)

    buffer.seek(0)
    return buffer


def test_extract_project_keeps_safe_files_and_skips_secrets_and_traversal():
    archive = make_archive(
        [
            ("project/app.py", "print('hello')"),
            ("project/.env", "OPENAI_API_KEY=secret"),
            ("project/.env.local", "SECRET=value"),
            ("../outside.py", "print('unsafe')"),
            ("project/node_modules/pkg/index.js", "ignored"),
        ]
    )

    temporary_directory, project_path = zip_handler.extract_project(archive)

    try:
        assert (project_path / "project" / "app.py").read_text() == "print('hello')"
        assert not (project_path / "project" / ".env").exists()
        assert not (project_path / "project" / ".env.local").exists()
        assert not (temporary_directory.name and project_path.parent / "outside.py").exists()
        assert not (project_path / "project" / "node_modules").exists()
    finally:
        temporary_directory.cleanup()


def test_extract_project_rejects_oversized_upload(monkeypatch):
    monkeypatch.setattr(zip_handler, "MAX_UPLOAD_SIZE", 4)

    with pytest.raises(ValueError, match="25 MB upload limit"):
        zip_handler.extract_project(io.BytesIO(b"12345"))


def test_extract_project_rejects_excessive_uncompressed_size(monkeypatch):
    monkeypatch.setattr(zip_handler, "MAX_EXTRACTED_SIZE", 5)
    archive = make_archive([("project/app.py", "123456789")])

    with pytest.raises(ValueError, match="100 MB limit"):
        zip_handler.extract_project(archive)


def test_extract_project_skips_symbolic_links():
    buffer = io.BytesIO()
    link = zipfile.ZipInfo("project/shortcut.py")
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16

    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(link, "../outside.py")
        archive.writestr("project/real.py", "print('safe')")

    buffer.seek(0)
    temporary_directory, project_path = zip_handler.extract_project(buffer)

    try:
        assert not (project_path / "project" / "shortcut.py").exists()
        assert (project_path / "project" / "real.py").exists()
    finally:
        temporary_directory.cleanup()


def test_is_safe_file_rejects_traversal_and_environment_files():
    assert not zip_handler.is_safe_file("../outside.py")
    assert not zip_handler.is_safe_file("project/../../outside.py")
    assert not zip_handler.is_safe_file("project/.env.production")
    assert zip_handler.is_safe_file("project/core/app.py")
