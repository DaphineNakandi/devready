
import ast
from pathlib import Path


IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "devready_chroma",
}


def get_python_files(project_path):
    """Find Python files while ignoring generated directories."""

    project_path = Path(project_path)
    python_files = []

    for file_path in project_path.rglob("*.py"):

        if any(
            part in IGNORED_DIRECTORIES
            for part in file_path.relative_to(project_path).parts
        ):
            continue

        python_files.append(file_path)

    return python_files


def get_module_name(file_path, project_path):
    """Convert a Python file path into its module name."""

    relative_path = Path(file_path).relative_to(project_path)
    parts = list(relative_path.with_suffix("").parts)

    if parts[-1] == "__init__":
        parts.pop()

    return ".".join(parts)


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
        module_map[module_name] = file_path

    dependencies = []

    for file_path in python_files:

        try:
            source = file_path.read_text(
                encoding="utf-8",
                errors="replace"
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
                        project_path
                    )

                    package_parts = current_module.split(".")[:-1]

                    if node.level > 1:
                        package_parts = package_parts[
                            :-(node.level - 1)
                        ]

                    if module:
                        package_parts.extend(module.split("."))

                    module = ".".join(package_parts)

                if module:
                    imported_modules.add(module)

        # Match imports against files in this repository.
        for imported_module in imported_modules:

            matching_module = None

            for module_name in sorted(
                module_map,
                key=len,
                reverse=True
            ):

                if (
                    imported_module == module_name
                    or imported_module.startswith(module_name + ".")
                ):
                    matching_module = module_name
                    break

            if matching_module:

                target_file = module_map[matching_module]

                if target_file != file_path:

                    dependencies.append({
                        "source": file_path.relative_to(
                            project_path
                        ).as_posix(),

                        "target": target_file.relative_to(
                            project_path
                        ).as_posix(),

                        "import": imported_module,
                    })

    return dependencies
