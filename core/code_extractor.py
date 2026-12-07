
import ast
from pathlib import Path


def get_node_start_line(node):
    """Include decorators when finding the starting line."""
    lines = [node.lineno]

    for decorator in getattr(node, "decorator_list", []):
        lines.append(decorator.lineno)

    return min(lines)


def extract_module_chunks(tree, source_lines, file_path):
    """Extract imports, constants and other module-level code."""
    chunks = []

    module_statements = [
        node for node in tree.body
        if not isinstance(
            node,
            (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        )
    ]

    if not module_statements:
        return chunks

    start_line = min(node.lineno for node in module_statements)
    end_line = max(node.end_lineno for node in module_statements)

    code = "\n".join(
        source_lines[start_line - 1:end_line]
    ).strip()

    if code:
        chunks.append({
            "file_path": str(file_path),
            "symbol_name": "module",
            "symbol_type": "module",
            "class_name": None,
            "start_line": start_line,
            "end_line": end_line,
            "source_code": code,
        })

    return chunks


def extract_python_file(file_path, project_path):
    """Extract functions, classes and module-level code."""
    file_path = Path(file_path)
    project_path = Path(project_path)

    try:
        file_path = file_path.resolve()
        project_path = project_path.resolve()

        # Ensure the file belongs to the uploaded project.
        file_path.relative_to(project_path)

        source = file_path.read_text(
            encoding="utf-8",
            errors="replace"
        )

        tree = ast.parse(source)
        source_lines = source.splitlines()

    except (OSError, ValueError, SyntaxError):
        return []

    relative_path = str(file_path.relative_to(project_path))
    chunks = []

    # Extract top-level functions.
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = get_node_start_line(node)
            end = node.end_lineno

            chunks.append({
                "file_path": relative_path,
                "symbol_name": node.name,
                "symbol_type": "function",
                "class_name": None,
                "start_line": start,
                "end_line": end,
                "source_code": "\n".join(
                    source_lines[start - 1:end]
                ),
            })

        # Extract complete classes, including their methods.
        elif isinstance(node, ast.ClassDef):
            start = get_node_start_line(node)
            end = node.end_lineno

            methods = [
                method.name
                for method in node.body
                if isinstance(
                    method,
                    (ast.FunctionDef, ast.AsyncFunctionDef)
                )
            ]

            chunks.append({
                "file_path": relative_path,
                "symbol_name": node.name,
                "symbol_type": "class",
                "class_name": node.name,
                "methods": methods,
                "start_line": start,
                "end_line": end,
                "source_code": "\n".join(
                    source_lines[start - 1:end]
                ),
            })

    # Extract imports, constants and other module-level statements.
    chunks.extend(
        extract_module_chunks(tree, source_lines, relative_path)
    )

    return chunks


def extract_project_code(project_path):
    """Extract code from all Python files in a project."""
    project_path = Path(project_path)
    all_chunks = []

    ignored_directories = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        "chroma_db",
    }

    for file_path in project_path.rglob("*.py"):
        if any(
            part in ignored_directories
            for part in file_path.relative_to(project_path).parts
        ):
            continue

        all_chunks.extend(
            extract_python_file(file_path, project_path)
        )

    return all_chunks
