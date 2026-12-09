
import ast
import os
from pathlib import Path

from core.dependency_analyzer import IGNORED_DIRECTORIES

ENTRY_POINT_NAMES = {
    "main.py": "Main application script",
    "app.py": "Application script",
    "run.py": "Application runner",
    "manage.py": "Django management entry point",
    "streamlit_app.py": "Streamlit application",
    "wsgi.py": "WSGI server entry point",
    "asgi.py": "ASGI server entry point",
    "cli.py": "Command-line entry point",
}


def get_python_files(project_path):
    """Find Python files without scanning generated directories."""

    project_path = Path(project_path).resolve()
    python_files = []

    for root, directories, filenames in os.walk(
        project_path,
        followlinks=False,
    ):
        directories[:] = sorted(
            directory
            for directory in directories
            if directory not in IGNORED_DIRECTORIES
        )

        for filename in filenames:
            if filename.endswith(".py"):
                python_files.append(Path(root) / filename)

    return sorted(python_files)


def has_main_guard(tree):
    """Check whether a file contains a Python main guard."""

    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue

        test = node.test

        if not isinstance(test, ast.Compare):
            continue

        if len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
            continue

        if len(test.comparators) != 1:
            continue

        left = test.left
        right = test.comparators[0]

        if (
            isinstance(left, ast.Name)
            and left.id == "__name__"
            and isinstance(right, ast.Constant)
            and right.value == "__main__"
        ):
            return True

        if (
            isinstance(right, ast.Name)
            and right.id == "__name__"
            and isinstance(left, ast.Constant)
            and left.value == "__main__"
        ):
            return True

    return False


def imports_streamlit(tree):
    """Check whether a file imports Streamlit."""

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name == "streamlit" for alias in node.names):
                return True

        elif isinstance(node, ast.ImportFrom) and node.module == "streamlit":
            return True

    return False


def analyze_entry_points(project_path):
    """Identify likely application and script entry points."""

    project_path = Path(project_path).resolve()
    python_files = get_python_files(project_path)

    results = []

    for file_path in python_files:
        try:
            source = file_path.read_text(
                encoding="utf-8",
                errors="replace",
            )
            tree = ast.parse(source)

        except (SyntaxError, OSError, ValueError):
            continue

        filename = file_path.name.lower()

        reasons = []
        entry_type = "Script entry point"
        confidence = "Medium"

        if filename in ENTRY_POINT_NAMES:
            reasons.append(ENTRY_POINT_NAMES[filename])

        if has_main_guard(tree):
            reasons.append("Contains an if __name__ == '__main__' block")
            confidence = "High"

        if imports_streamlit(tree):
            reasons.append(
                "Imports Streamlit and may launch a user interface"
            )
            entry_type = "Streamlit application"
            confidence = "High"

        if filename == "manage.py":
            entry_type = "Django management entry point"
            confidence = "High"

        if reasons:
            results.append(
                {
                    "file": file_path.relative_to(project_path).as_posix(),
                    "type": entry_type,
                    "reasons": reasons,
                    "confidence": confidence,
                }
            )

    results.sort(
        key=lambda item: (
            item["confidence"] != "High",
            item["file"],
        )
    )

    return results
