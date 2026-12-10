from pathlib import Path

import tree_sitter_javascript
from tree_sitter import Language, Parser

JS_LANGUAGE = Language(tree_sitter_javascript.language())
parser = Parser(JS_LANGUAGE)


def get_node_text(node, source_code):
    """Extract readable text from a syntax-tree node."""
    return source_code[node.start_byte : node.end_byte].decode("utf-8")


def analyze_javascript_file(file_path):
    """Analyze the structure of one JavaScript or JSX file."""
    file_path = Path(file_path)
    source_code = file_path.read_bytes()
    tree = parser.parse(source_code)
    root_node = tree.root_node

    results = {
        "file_path": str(file_path),
        "functions": [],
        "classes": [],
        "methods": [],
        "imports": [],
        "function_calls": [],
        "has_syntax_errors": root_node.has_error,
    }

    def visit(node, class_name=None):
        if node.type == "class_declaration":
            name_node = node.child_by_field_name("name")
            current_class = (
                get_node_text(name_node, source_code) if name_node else "anonymous"
            )

            results["classes"].append(
                {
                    "name": current_class,
                    "start_line": node.start_point.row + 1,
                    "end_line": node.end_point.row + 1,
                    "source_code": get_node_text(node, source_code),
                }
            )

            for child in node.children:
                visit(child, class_name=current_class)
            return

        if node.type in {
            "function_declaration",
            "function_expression",
            "arrow_function",
            "method_definition",
        }:
            name_node = node.child_by_field_name("name")

            if name_node:
                name = get_node_text(name_node, source_code)
            elif (
                node.type in {"arrow_function", "function_expression"}
                and node.parent
                and node.parent.type == "variable_declarator"
            ):
                variable_name = node.parent.child_by_field_name("name")
                name = (
                    get_node_text(variable_name, source_code)
                    if variable_name
                    else "anonymous"
                )
            else:
                name = "anonymous"

            item = {
                "name": name,
                "class_name": class_name,
                "start_line": node.start_point.row + 1,
                "end_line": node.end_point.row + 1,
                "source_code": get_node_text(node, source_code),
            }

            if node.type == "method_definition" and class_name:
                results["methods"].append(item)
            else:
                results["functions"].append(item)

        elif node.type == "import_statement":
            results["imports"].append(get_node_text(node, source_code))

        elif node.type == "call_expression":
            function_node = node.child_by_field_name("function")

            if function_node:
                results["function_calls"].append(
                    get_node_text(function_node, source_code)
                )

        for child in node.children:
            visit(child, class_name=class_name)

    visit(root_node)
    return results


def analyze_javascript_project(project_path):
    """Analyze all JavaScript and JSX files in a project."""
    project_path = Path(project_path)

    ignored_directories = {
        ".git",
        "node_modules",
        "venv",
        "venv312",
        ".venv",
        "__pycache__",
        "dist",
        "build",
        "devready_chroma",
    }

    results = []

    for file_path in project_path.rglob("*"):
        if not file_path.is_file():
            continue

        relative_path = file_path.relative_to(project_path)

        if any(part in ignored_directories for part in relative_path.parts):
            continue

        if file_path.suffix.lower() not in {".js", ".jsx"}:
            continue

        results.append(analyze_javascript_file(file_path))

    return results
