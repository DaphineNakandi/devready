import ast
from pathlib import Path


def get_arguments(function_node):
    """Extract function arguments."""

    return [arg.arg for arg in function_node.args.args]


def get_function_calls(node):
    """Find function and method calls inside a code block."""

    calls = []

    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            if isinstance(child.func, ast.Name):
                calls.append(child.func.id)

            elif isinstance(child.func, ast.Attribute):
                calls.append(child.func.attr)

    return sorted(set(calls))


def analyze_python_file(file_path):
    """Extract structural information from a Python file."""

    file_path = Path(file_path)

    try:
        source = file_path.read_text(encoding="utf-8", errors="replace")

        tree = ast.parse(source)

    except (SyntaxError, OSError, ValueError):
        return None

    result = {
        "file": file_path.name,
        "classes": [],
        "functions": [],
        "imports": [],
    }

    for node in ast.walk(tree):
        # Identify classes
        if isinstance(node, ast.ClassDef):
            class_info = {
                "name": node.name,
                "line": node.lineno,
                "methods": [],
            }

            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    class_info["methods"].append(
                        {
                            "name": child.name,
                            "arguments": get_arguments(child),
                            "line": child.lineno,
                            "calls": get_function_calls(child),
                        }
                    )

            result["classes"].append(class_info)

        # Identify top-level functions
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result["functions"].append(
                {
                    "name": node.name,
                    "arguments": get_arguments(node),
                    "line": node.lineno,
                    "calls": get_function_calls(node),
                }
            )

        # Identify imports
        if isinstance(node, ast.Import):
            for alias in node.names:
                result["imports"].append(alias.name)

        elif isinstance(node, ast.ImportFrom):
            result["imports"].append(node.module or "")

    # Remove class methods from the top-level function list.
    method_names = {
        method["name"]
        for class_info in result["classes"]
        for method in class_info["methods"]
    }

    result["functions"] = [
        function
        for function in result["functions"]
        if function["name"] not in method_names
    ]

    result["classes"].sort(key=lambda item: item["line"])
    result["functions"].sort(key=lambda item: item["line"])
    result["imports"] = sorted(set(result["imports"]))

    return result


def analyze_project_code(project_path):
    """Analyze every Python file in a repository."""

    project_path = Path(project_path)
    results = []

    for file_path in project_path.rglob("*.py"):
        if any(
            part in {".git", ".venv", "venv", "__pycache__"} for part in file_path.parts
        ):
            continue

        result = analyze_python_file(file_path)

        if result:
            results.append(result)

    return results
