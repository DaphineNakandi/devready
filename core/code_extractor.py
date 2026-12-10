import ast
from pathlib import Path

from core.javascript_analyzer import analyze_javascript_file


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
        node
        for node in tree.body
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]

    if not module_statements:
        return chunks

    start_line = min(node.lineno for node in module_statements)
    end_line = max(node.end_lineno for node in module_statements)

    code = "\n".join(source_lines[start_line - 1 : end_line]).strip()

    if code:
        chunks.append(
            {
                "file_path": str(file_path),
                "symbol_name": "module",
                "symbol_type": "module",
                "language": "python",
                "class_name": None,
                "start_line": start_line,
                "end_line": end_line,
                "source_code": code,
            }
        )

    return chunks


def extract_python_file(file_path, project_path):
    """Extract functions, classes and module-level code from Python."""
    file_path = Path(file_path)
    project_path = Path(project_path)

    try:
        file_path = file_path.resolve()
        project_path = project_path.resolve()

        # Ensure the file belongs to the uploaded project.
        file_path.relative_to(project_path)

        source = file_path.read_text(encoding="utf-8", errors="replace")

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

            chunks.append(
                {
                    "file_path": relative_path,
                    "symbol_name": node.name,
                    "symbol_type": "function",
                    "language": "python",
                    "class_name": None,
                    "start_line": start,
                    "end_line": end,
                    "source_code": "\n".join(source_lines[start - 1 : end]),
                }
            )

        # Extract complete classes, including their methods.
        elif isinstance(node, ast.ClassDef):
            start = get_node_start_line(node)
            end = node.end_lineno

            methods = [
                method.name
                for method in node.body
                if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]

            chunks.append(
                {
                    "file_path": relative_path,
                    "symbol_name": node.name,
                    "symbol_type": "class",
                    "language": "python",
                    "class_name": node.name,
                    "methods": methods,
                    "start_line": start,
                    "end_line": end,
                    "source_code": "\n".join(source_lines[start - 1 : end]),
                }
            )

    # Extract imports, constants and other module-level statements.
    chunks.extend(extract_module_chunks(tree, source_lines, relative_path))

    return chunks


def extract_javascript_file(file_path, project_path):
    """Extract functions, classes and module context from JS/JSX."""
    file_path = Path(file_path)
    project_path = Path(project_path)

    try:
        file_path = file_path.resolve()
        project_path = project_path.resolve()

        # Ensure the file belongs to the uploaded project.
        file_path.relative_to(project_path)

        analysis = analyze_javascript_file(file_path)

        source = file_path.read_text(encoding="utf-8", errors="replace")

    except (OSError, ValueError, UnicodeError):
        return []

    relative_path = str(file_path.relative_to(project_path))
    language = "javascript"
    chunks = []

    # Extract functions and function components.
    for function in analysis["functions"]:
        chunks.append(
            {
                "file_path": relative_path,
                "symbol_name": function["name"],
                "symbol_type": "function",
                "language": language,
                "class_name": None,
                "start_line": function["start_line"],
                "end_line": function["end_line"],
                "source_code": function["source_code"],
            }
        )

    # Extract complete classes, including their methods.
    for class_info in analysis["classes"]:
        class_methods = [
            method["name"]
            for method in analysis["methods"]
            if (
                class_info["start_line"]
                <= method["start_line"]
                <= class_info["end_line"]
            )
        ]

        chunks.append(
            {
                "file_path": relative_path,
                "symbol_name": class_info["name"],
                "symbol_type": "class",
                "language": language,
                "class_name": class_info["name"],
                "methods": class_methods,
                "start_line": class_info["start_line"],
                "end_line": class_info["end_line"],
                "source_code": class_info["source_code"],
            }
        )

    # Extract individual class methods so they can become graph nodes.
    for method in analysis["methods"]:
        chunks.append(
            {
                "file_path": relative_path,
                "symbol_name": method["name"],
                "symbol_type": "method",
                "language": language,
                "class_name": method.get("class_name"),
                "start_line": method["start_line"],
                "end_line": method["end_line"],
                "source_code": method["source_code"],
            }
        )

    # Preserve the complete file as module-level context.
    if source.strip():
        source_lines = source.splitlines()

        chunks.append(
            {
                "file_path": relative_path,
                "symbol_name": "module",
                "symbol_type": "module",
                "language": language,
                "class_name": None,
                "start_line": 1,
                "end_line": len(source_lines),
                "source_code": source,
            }
        )

    return chunks


def extract_project_code(project_path):
    """Extract code from supported Python, JavaScript and JSX files."""
    project_path = Path(project_path)
    all_chunks = []

    ignored_directories = {
        ".git",
        ".venv",
        "venv",
        "venv312",
        "__pycache__",
        "node_modules",
        "chroma_db",
        "devready_chroma",
        "dist",
        "build",
    }

    supported_extensions = {
        ".py",
        ".js",
        ".jsx",
    }

    for file_path in project_path.rglob("*"):
        if not file_path.is_file():
            continue

        relative_path = file_path.relative_to(project_path)

        if any(part in ignored_directories for part in relative_path.parts):
            continue

        if file_path.suffix.lower() not in supported_extensions:
            continue

        if file_path.suffix.lower() == ".py":
            chunks = extract_python_file(file_path, project_path)

        else:
            chunks = extract_javascript_file(file_path, project_path)

        all_chunks.extend(chunks)

    return all_chunks
