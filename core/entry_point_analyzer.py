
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


# Conventional Python entry-point filenames.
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
    """Find Python files while ignoring generated directories."""

    project_path = Path(project_path)
    python_files = []

    for file_path in project_path.rglob("*.py"):

        relative_parts = file_path.relative_to(project_path).parts

        if any(part in IGNORED_DIRECTORIES for part in relative_parts):
            continue

        python_files.append(file_path)

    return python_files


def has_main_guard(tree):
    """Check whether a file contains an if __name__ == '__main__' block."""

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

            for alias in node.names:
                if alias.name == "streamlit":
                    return True

        elif isinstance(node, ast.ImportFrom):

            if node.module == "streamlit":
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
                errors="replace"
            )

            tree = ast.parse(source)

        except (SyntaxError, OSError, ValueError):
            continue

        filename = file_path.name.lower()

        reasons = []
        entry_type = "Script entry point"
        confidence = "Medium"

        # Rule 1: Look for conventional entry-point filenames.
        if filename in ENTRY_POINT_NAMES:

            reasons.append(ENTRY_POINT_NAMES[filename])

        # Rule 2: Look for a Python main guard.
        if has_main_guard(tree):

            reasons.append(
                "Contains an if __name__ == '__main__' block"
            )

            confidence = "High"

        # Rule 3: Identify Streamlit applications.
        if imports_streamlit(tree):

            reasons.append(
                "Imports Streamlit and may launch a user interface"
            )

            entry_type = "Streamlit application"
            confidence = "High"

        # Rule 4: Identify Django's conventional management script.
        if filename == "manage.py":

            entry_type = "Django management entry point"
            confidence = "High"

        # Only report files with at least one detection signal.
        if reasons:

            results.append({
                "file": file_path.relative_to(
                    project_path
                ).as_posix(),

                "type": entry_type,
                "reasons": reasons,
                "confidence": confidence,
            })

    # Show stronger candidates first.
    results.sort(
        key=lambda item: (
            item["confidence"] != "High",
            item["file"]
        )
    )

    return results
