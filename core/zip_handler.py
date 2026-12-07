
import tempfile
import zipfile
from pathlib import PurePosixPath
from pathlib import Path


MAX_UPLOAD_SIZE = 25 * 1024 * 1024  # 25 MB
MAX_EXTRACTED_SIZE = 100 * 1024 * 1024  # 100 MB
MAX_FILES = 2000

IGNORED_DIRS = {
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
    ".idea",
}

IGNORED_FILES = {
    ".env",
    ".env.local",
    "id_rsa",
    "id_ed25519",
}

IGNORED_SUFFIXES = {
    ".pyc",
    ".pyo",
}


def is_safe_file(filename):
    """Check whether a file should be extracted."""

    normalized = filename.replace("\\", "/")
    path = PurePosixPath(normalized)

    if path.is_absolute() or ".." in path.parts:
        return False

    if not path.parts:
        return False

    if any(part in IGNORED_DIRS for part in path.parts):
        return False

    if path.name in IGNORED_FILES:
        return False

    if path.name.lower().startswith(".env"):
        return False

    if path.suffix.lower() in IGNORED_SUFFIXES:
        return False

    return True


def extract_project(uploaded_file):
    """Validate and safely extract an uploaded ZIP."""

    data = uploaded_file.getvalue()

    if len(data) > MAX_UPLOAD_SIZE:
        raise ValueError("ZIP file exceeds the 25 MB upload limit.")

    temporary_directory = tempfile.TemporaryDirectory()
    destination = Path(temporary_directory.name)

    try:
        with zipfile.ZipFile(uploaded_file) as archive:

            members = archive.infolist()

            if len(members) > MAX_FILES:
                raise ValueError("ZIP contains too many files.")

            total_size = 0
            accepted_files = []

            for member in members:
                if not is_safe_file(member.filename):
                    continue

                # Reject symbolic links.
                unix_mode = member.external_attr >> 16
                if (unix_mode & 0o170000) == 0o120000:
                    continue

                if member.is_dir():
                    continue

                total_size += member.file_size

                if total_size > MAX_EXTRACTED_SIZE:
                    raise ValueError(
                        "Extracted project exceeds the 100 MB limit."
                    )

                accepted_files.append(member)

            for member in accepted_files:
                relative_path = Path(
                    *PurePosixPath(
                        member.filename.replace("\\", "/")
                    ).parts
                )

                target = destination / relative_path

                # Final path containment check.
                if not target.resolve().is_relative_to(
                    destination.resolve()
                ):
                    raise ValueError("Unsafe file path detected.")

                target.parent.mkdir(parents=True, exist_ok=True)

                with archive.open(member) as source:
                    with target.open("wb") as output:
                        while chunk := source.read(1024 * 1024):
                            output.write(chunk)

        return temporary_directory, destination

    except Exception:
        temporary_directory.cleanup()
        raise
