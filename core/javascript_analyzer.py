
from pathlib import Path

import tree_sitter_javascript
from tree_sitter import Language, Parser


# Load the JavaScript grammar.
JS_LANGUAGE = Language(tree_sitter_javascript.language())

# Create a parser.
parser = Parser(JS_LANGUAGE)


def get_node_text(node, source_code):
    """Extract readable text from a syntax-tree node."""

    return source_code[node.start_byte:node.end_byte].decode("utf-8")


def analyze_javascript_file(file_path):
    """Analyze the structure of one JavaScript file."""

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


    def visit(node, inside_class=False):

        # Detect class declarations.
        if node.type == "class_declaration":

            name_node = node.child_by_field_name("name")

            class_name = (
                get_node_text(name_node, source_code)
                if name_node
                else "anonymous"
            )

            results["classes"].append({
                "name": class_name,
                "start_line": node.start_point.row + 1,
                "end_line": node.end_point.row + 1,
                "source_code": get_node_text(node, source_code),
            })

            # Visit the contents of the class.
            for child in node.children:
                visit(child, inside_class=True)

            return

        # Detect functions and methods.
        if node.type in {
            "function_declaration",
            "function_expression",
            "arrow_function",
            "method_definition",
        }:

            name_node = node.child_by_field_name("name")

            name = (
                get_node_text(name_node, source_code)
                if name_node
                else "anonymous"
            )

            item = {
                "name": name,
                "start_line": node.start_point.row + 1,
                "end_line": node.end_point.row + 1,
                "source_code": get_node_text(node, source_code),
            }

            if inside_class and node.type == "method_definition":
                results["methods"].append(item)
            else:
                results["functions"].append(item)

        # Detect imports.
        elif node.type == "import_statement":

            results["imports"].append(
                get_node_text(node, source_code)
            )

        # Detect function calls.
        elif node.type == "call_expression":

            function_node = node.child_by_field_name("function")

            if function_node:

                results["function_calls"].append(
                    get_node_text(function_node, source_code)
                )

        # Continue visiting child nodes.
        for child in node.children:
            visit(child, inside_class)


    visit(root_node, inside_class=False)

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

        if any(
            part in ignored_directories
            for part in relative_path.parts
        ):
            continue

        if file_path.suffix.lower() not in {".js", ".jsx"}:
            continue

        results.append(
            analyze_javascript_file(file_path)
        )

    return results