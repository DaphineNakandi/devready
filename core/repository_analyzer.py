
from pathlib import Path
import tomllib


IGNORED_DIRS = {
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
}

IGNORED_BINARY_SUFFIXES = {
    ".bin",
    ".pyc",
    ".pyo",
    ".sqlite",
    ".sqlite3",
}



def get_dependencies(project_path):
    """Find dependencies in supported Python configuration files."""

    dependencies = []
    project_path = Path(project_path)

    config_files = []

    for filename in ["requirements.txt", "requirements-dev.txt",
                     "pyproject.toml"]:

        config_files.extend(project_path.rglob(filename))

    for path in config_files:

        if any(
            part in IGNORED_DIRS
            for part in path.relative_to(project_path).parts
        ):
            continue

        if path.name.startswith("requirements"):
            try:
                content = path.read_text(
                    encoding="utf-8",
                    errors="replace"
                )

                dependencies.extend(
                    line.strip()
                    for line in content.splitlines()
                    if line.strip()
                    and not line.strip().startswith("#")
                )

            except OSError:
                continue

        elif path.name == "pyproject.toml":
            try:
                with path.open("rb") as file:
                    config = tomllib.load(file)

                dependencies.extend(
                    config.get("project", {}).get("dependencies", [])
                )

                optional = config.get("project", {}).get(
                    "optional-dependencies", {}
                )

                for group in optional.values():
                    dependencies.extend(group)

            except (tomllib.TOMLDecodeError, OSError):
                continue

    return sorted(set(dependencies))


def build_file_tree(files):
    """Create a readable tree from repository paths."""

    tree = []

    for index, filename in enumerate(sorted(files)):
        parts = Path(filename).parts
        prefix = "└── " if index == len(files) - 1 else "├── "

        tree.append(prefix + str(Path(*parts)))

    return tree


def analyze_repository(project_path):
    """Generate an overview of a Python repository."""

    project_path = Path(project_path)

    files = []
    python_files = []
    directories = set()

    for path in project_path.rglob("*"):

        relative_path = path.relative_to(project_path)

        if any(part in IGNORED_DIRS for part in relative_path.parts):
            continue

        # Show the database directory as a project asset,
        # without listing its internal binary files.
        if "chroma_db" in relative_path.parts:
            if path.is_dir() and path.name == "chroma_db":
                files.append(str(relative_path) + "/")
            continue

        if not path.is_file():
            continue

        if path.suffix.lower() in IGNORED_BINARY_SUFFIXES:
            continue

        filename = str(relative_path)
        files.append(filename)

        if path.suffix.lower() == ".py":
            python_files.append(filename)

        for parent in relative_path.parents:
            if str(parent) != ".":
                directories.add(str(parent))

    dependencies = get_dependencies(project_path)

    return {
        "total_files": len(files),
        "total_directories": len(directories),
        "python_files": sorted(python_files),
        "dependencies": dependencies,
        "file_tree": build_file_tree(files),
    }
