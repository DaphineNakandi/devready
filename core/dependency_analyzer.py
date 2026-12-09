
import ast
import os
from pathlib import Path

IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "venv312",
    "__pycache__",
    "node_modules",
    "devready_chroma",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".tox",
    ".nox",
    "build",
    "dist",
    "site-packages",
}


def get_python_files(project_path):
    """Find project Python files without scanning generated directories."""

    project_path = Path(project_path).resolve()
    python_files = []

    for root, directories, filenames in os.walk(
        project_path,
        followlinks=False,
    ):
        # Prune ignored directories before os.walk enters them.
        directories[:] = sorted(
            directory
            for directory in directories
            if directory not in IGNORED_DIRECTORIES
        )

        for filename in filenames:
            if filename.endswith(".py"):
                python_files.append(Path(root) / filename)

    return sorted(python_files)


def get_module_name(file_path, project_path):
    """Convert a Python file path into its module name."""

    relative_path = Path(file_path).relative_to(project_path)
    parts = list(relative_path.with_suffix("").parts)

    if parts[-1] == "__init__":
        parts.pop()

    return ".".join(parts)


def find_matching_module(imported_module, module_map):
    """Find the most specific repository module matching an import."""

    parts = imported_module.split(".")

    for end in range(len(parts), 0, -1):
        candidate = ".".join(parts[:end])

        if candidate in module_map:
            return candidate

    return None


def analyze_dependencies(project_path):
    """Find relationships between Python files using their imports."""

    project_path = Path(project_path).resolve()

    # Handle ZIP files that contain one extra enclosing folder.
    entries = list(project_path.iterdir())

    if (
        len(entries) == 1
        and entries[0].is_dir()
        and not list(project_path.glob("*.py"))
    ):
        project_path = entries[0]

    python_files = get_python_files(project_path)

    # Map Python module names to their corresponding files.
    module_map = {}

    for file_path in python_files:
        module_name = get_module_name(file_path, project_path)

        if module_name:
            module_map[module_name] = file_path

    dependencies = []

    for file_path in python_files:
        try:
            source = file_path.read_text(
                encoding="utf-8",
                errors="replace",
            )
            tree = ast.parse(source)

        except (SyntaxError, OSError, ValueError):
            continue

        imported_modules = set()

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported_modules.add(alias.name)

            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""

                # Handle relative imports.
                if node.level > 0:
                    current_module = get_module_name(
                        file_path,
                        project_path,
                    )

                    package_parts = current_module.split(".")[:-1]

                    if node.level > 1:
                        package_parts = package_parts[
                            : -(node.level - 1)
                        ]

                    if module:
                        package_parts.extend(module.split("."))

                    module = ".".join(package_parts)

                if module:
                    imported_modules.add(module)

        # Match imports against repository modules.
        for imported_module in imported_modules:
            matching_module = find_matching_module(
                imported_module,
                module_map,
            )

            if matching_module:
                target_file = module_map[matching_module]

                if target_file != file_path:
                    dependencies.append(
                        {
                            "source": file_path.relative_to(
                                project_path
                            ).as_posix(),
                            "target": target_file.relative_to(
                                project_path
                            ).as_posix(),
                            "import": imported_module,
                        }
                    )

    return dependencies
