import ast
from pathlib import Path

import tree_sitter_javascript
from tree_sitter import Language, Parser

JS_LANGUAGE = Language(tree_sitter_javascript.language())
js_parser = Parser(JS_LANGUAGE)


def make_file_node(file_path):
    """Create a normalized node representing a source file."""
    return {
        "id": f"file:{file_path}",
        "type": "file",
        "name": Path(file_path).name,
        "file_path": file_path,
    }


def make_symbol_node(chunk):
    """Create a uniquely identifiable node representing a code symbol."""
    file_path = chunk["file_path"]
    symbol_name = chunk["symbol_name"]
    symbol_type = chunk["symbol_type"]
    class_name = chunk.get("class_name")
    start_line = chunk.get("start_line")

    if symbol_type == "method" and class_name:
        qualified_name = f"{class_name}.{symbol_name}"
    else:
        qualified_name = symbol_name

    symbol_id = f"symbol:{file_path}:{symbol_type}:{qualified_name}:{start_line}"

    return {
        "id": symbol_id,
        "type": symbol_type,
        "name": symbol_name,
        "file_path": file_path,
        "language": chunk.get("language"),
        "class_name": class_name,
        "start_line": start_line,
        "end_line": chunk.get("end_line"),
    }


def make_edge(source, target, relationship, confidence, evidence):
    """Create a normalized relationship between two nodes."""
    return {
        "source": source,
        "target": target,
        "relationship": relationship,
        "confidence": confidence,
        "evidence": evidence,
    }


class FunctionCallVisitor(ast.NodeVisitor):
    """Collect function calls inside one function or method."""

    def __init__(self):
        self.calls = []

    def visit_root(self, node):
        """Visit the root body without skipping it."""
        for child in node.body:
            self.visit(child)

    def visit_FunctionDef(self, node):
        # Do not enter nested functions.
        return

    def visit_AsyncFunctionDef(self, node):
        # Do not enter nested async functions.
        return

    def visit_ClassDef(self, node):
        # Do not enter nested classes.
        return

    def visit_Lambda(self, node):
        # Keep calls inside separate lambda scopes out of this analysis.
        return

    def visit_Call(self, node):
        function = node.func

        if isinstance(function, ast.Name):
            call_name = function.id
        elif isinstance(function, ast.Attribute):
            call_name = function.attr
        else:
            call_name = None

        if call_name:
            self.calls.append(
                {
                    "name": call_name,
                    "expression": ast.unparse(function),
                    "line": node.lineno,
                }
            )

        self.generic_visit(node)


def extract_python_call_relationships(chunk):
    """Extract calls from a Python function or class chunk."""
    if chunk.get("language") != "python":
        return []

    try:
        tree = ast.parse(chunk.get("source_code", ""))
    except (SyntaxError, ValueError):
        return []

    base_line = (chunk.get("start_line") or 1) - 1
    relationships = []

    if chunk["symbol_type"] == "function":
        definitions = [
            node
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]

        for definition in definitions:
            visitor = FunctionCallVisitor()
            visitor.visit_root(definition)

            relationships.extend(
                {
                    "caller_name": definition.name,
                    "caller_type": "function",
                    "class_name": None,
                    "caller_line": base_line + definition.lineno,
                    "call": call["name"],
                    "call_line": base_line + call["line"],
                    "expression": call["expression"],
                }
                for call in visitor.calls
            )

    elif chunk["symbol_type"] == "class":
        definitions = [node for node in tree.body if isinstance(node, ast.ClassDef)]

        for class_definition in definitions:
            for method in class_definition.body:
                if not isinstance(
                    method,
                    (ast.FunctionDef, ast.AsyncFunctionDef),
                ):
                    continue

                visitor = FunctionCallVisitor()
                visitor.visit_root(method)

                relationships.extend(
                    {
                        "caller_name": method.name,
                        "caller_type": "method",
                        "class_name": class_definition.name,
                        "caller_line": base_line + method.lineno,
                        "call": call["name"],
                        "call_line": base_line + call["line"],
                        "expression": call["expression"],
                    }
                    for call in visitor.calls
                )

    return relationships


def extract_javascript_call_relationships(chunk):
    """Extract calls made by one JavaScript function or method."""
    if chunk.get("language") != "javascript":
        return []

    symbol_type = chunk.get("symbol_type")

    if symbol_type not in {"function", "method"}:
        return []

    source = chunk.get("source_code", "")
    if not source:
        return []

    # A class method is not valid JavaScript by itself.
    # Wrap it in a temporary class so Tree-sitter can parse it correctly.
    line_offset = 0

    if symbol_type == "method":
        source = f"class __DevReadyWrapper {{\n{source}\n}}"
        line_offset = 1

    tree = js_parser.parse(source.encode("utf-8"))

    callable_types = {
        "function_declaration",
        "function_expression",
        "arrow_function",
        "method_definition",
    }

    def find_callable(node):
        if node.type in callable_types:
            return node

        for child in node.children:
            found = find_callable(child)
            if found:
                return found

        return None

    root_function = find_callable(tree.root_node)

    if root_function is None:
        return []

    base_line = (chunk.get("start_line") or 1) - 1
    relationships = []

    def visit(node):
        # Don't attribute nested function calls to the outer function.
        if node is not root_function and node.type in callable_types:
            return

        if node.type == "call_expression":
            function_node = node.child_by_field_name("function")

            if function_node:
                call_name = None
                expression = function_node.text.decode("utf-8")

                if function_node.type == "identifier":
                    call_name = expression

                elif function_node.type == "member_expression":
                    object_node = function_node.child_by_field_name("object")
                    property_node = function_node.child_by_field_name("property")

                    # Resolve this.method() within the same class.
                    if (
                        object_node
                        and property_node
                        and object_node.text.decode("utf-8") == "this"
                    ):
                        call_name = property_node.text.decode("utf-8")

                if call_name:
                    relationships.append(
                        {
                            "caller_name": chunk["symbol_name"],
                            "caller_type": symbol_type,
                            "class_name": chunk.get("class_name"),
                            "caller_line": chunk.get("start_line"),
                            "call": call_name,
                            "call_line": (
                                base_line + node.start_point.row + 1 - line_offset
                            ),
                            "expression": expression,
                        }
                    )

        for child in node.children:
            visit(child)

    visit(root_function)
    return relationships


def extract_python_module_call_relationships(chunk):
    """Extract calls made directly from Python module-level statements."""
    if chunk.get("language") != "python" or chunk.get("symbol_type") != "module":
        return []

    try:
        tree = ast.parse(chunk.get("source_code", ""))
    except (SyntaxError, ValueError):
        return []

    visitor = FunctionCallVisitor()
    visitor.visit_root(tree)

    base_line = (chunk.get("start_line") or 1) - 1

    return [
        {
            "caller_name": "module",
            "caller_type": "module",
            "class_name": None,
            "caller_line": chunk.get("start_line"),
            "call": call["name"],
            "call_line": base_line + call["line"],
            "expression": call["expression"],
        }
        for call in visitor.calls
    ]


def extract_javascript_module_call_relationships(chunk):
    """Extract calls made directly at JavaScript module level."""
    if chunk.get("language") != "javascript" or chunk.get("symbol_type") != "module":
        return []

    source = chunk.get("source_code", "")
    if not source:
        return []

    tree = js_parser.parse(source.encode("utf-8"))

    callable_types = {
        "function_declaration",
        "function_expression",
        "arrow_function",
        "method_definition",
        "class_declaration",
        "class",
    }

    base_line = (chunk.get("start_line") or 1) - 1
    relationships = []

    def visit(node):
        # Calls inside functions, methods and classes belong to those symbols,
        # not to the module itself.
        if node.type in callable_types:
            return

        if node.type == "call_expression":
            function_node = node.child_by_field_name("function")

            # Only direct identifier calls are resolved here.
            if function_node and function_node.type == "identifier":
                call_name = function_node.text.decode("utf-8")

                relationships.append(
                    {
                        "caller_name": "module",
                        "caller_type": "module",
                        "class_name": None,
                        "caller_line": chunk.get("start_line"),
                        "call": call_name,
                        "call_line": base_line + node.start_point.row + 1,
                        "expression": call_name,
                    }
                )

        for child in node.children:
            visit(child)

    visit(tree.root_node)
    return relationships


def build_architecture(
    internal_dependencies,
    javascript_relationships,
    code_chunks,
):
    """
    Build a repository architecture graph.

    Nodes represent files, classes, functions and methods.
    Edges represent containment, imports and statically detected calls.
    """
    nodes = {}
    edges = []

    def add_node(node):
        nodes[node["id"]] = node

    # Add file and extracted symbol nodes.
    for chunk in code_chunks:
        file_path = chunk["file_path"]

        file_node = make_file_node(file_path)
        symbol_node = make_symbol_node(chunk)

        add_node(file_node)
        add_node(symbol_node)

        edges.append(
            make_edge(
                source=file_node["id"],
                target=symbol_node["id"],
                relationship="contains",
                confidence="confirmed",
                evidence={
                    "file": file_path,
                    "start_line": chunk.get("start_line"),
                    "end_line": chunk.get("end_line"),
                    "snippet": chunk.get("source_code"),
                },
            )
        )

        # Create individual method nodes from extracted class chunks.
        if chunk.get("language") == "python" and chunk.get("symbol_type") == "class":
            try:
                tree = ast.parse(chunk.get("source_code", ""))
            except (SyntaxError, ValueError):
                tree = None

            if tree:
                base_line = (chunk.get("start_line") or 1) - 1

                for class_definition in tree.body:
                    if not isinstance(class_definition, ast.ClassDef):
                        continue

                    for method in class_definition.body:
                        if not isinstance(
                            method,
                            (ast.FunctionDef, ast.AsyncFunctionDef),
                        ):
                            continue

                        method_chunk = {
                            "file_path": file_path,
                            "symbol_name": method.name,
                            "symbol_type": "method",
                            "language": "python",
                            "class_name": class_definition.name,
                            "start_line": base_line + method.lineno,
                            "end_line": base_line + method.end_lineno,
                        }

                        method_node = make_symbol_node(method_chunk)
                        add_node(method_node)

                        edges.append(
                            make_edge(
                                source=symbol_node["id"],
                                target=method_node["id"],
                                relationship="contains",
                                confidence="confirmed",
                                evidence={
                                    "file": file_path,
                                    "start_line": method_node["start_line"],
                                    "end_line": method_node["end_line"],
                                },
                            )
                        )

    # Convert Python internal dependencies into import edges.
    for dependency in internal_dependencies:
        source_node = make_file_node(dependency["source"])
        target_node = make_file_node(dependency["target"])

        add_node(source_node)
        add_node(target_node)

        edges.append(
            make_edge(
                source=source_node["id"],
                target=target_node["id"],
                relationship="imports",
                confidence="confirmed",
                evidence={
                    "file": dependency["source"],
                    "statement": dependency.get("import"),
                    "line": None,
                },
            )
        )

    # Add JavaScript/JSX import relationships.
    for relationship in javascript_relationships:
        source_node = make_file_node(relationship["source"])
        add_node(source_node)

        target_path = relationship.get("target")

        if target_path:
            target_node = make_file_node(target_path)
            add_node(target_node)
            target_id = target_node["id"]
        else:
            target_id = None

        edges.append(
            make_edge(
                source=source_node["id"],
                target=target_id,
                relationship=relationship["relationship"],
                confidence=relationship["confidence"],
                evidence=relationship.get("evidence", {}),
            )
        )

    # Build a lookup of extracted function and method definitions.
    definitions = {}

    for node in nodes.values():
        if node["type"] not in {"function", "method"}:
            continue

        definitions.setdefault(node["name"], []).append(node)

    # Connect detected Python calls to matching local definitions.
    for chunk in code_chunks:
        for call in extract_python_call_relationships(chunk):
            candidates = [
                candidate
                for candidate in definitions.get(call["call"], [])
                if candidate.get("language") == "python"
            ]

            # Prefer a method defined in the same class for self.method().
            if call["caller_type"] == "method" and call["expression"].startswith(
                "self."
            ):
                same_class = [
                    candidate
                    for candidate in candidates
                    if candidate.get("class_name") == call["class_name"]
                    and candidate["file_path"] == chunk["file_path"]
                ]

                if same_class:
                    candidates = same_class

            if not candidates:
                continue

            caller_candidates = [
                node
                for node in definitions.get(call["caller_name"], [])
                if (
                    node["file_path"] == chunk["file_path"]
                    and node["start_line"] == call["caller_line"]
                    and node["type"] == call["caller_type"]
                    and node.get("class_name") == call["class_name"]
                    and node.get("language") == "python"
                )
            ]

            if len(caller_candidates) != 1:
                continue

            caller = caller_candidates[0]

            evidence = {
                "file": chunk["file_path"],
                "line": call["call_line"],
                "expression": call["expression"],
                "language": "python",
            }

            if len(candidates) == 1:
                edges.append(
                    make_edge(
                        source=caller["id"],
                        target=candidates[0]["id"],
                        relationship="calls",
                        confidence="static_match",
                        evidence=evidence,
                    )
                )
            else:
                evidence["candidate_ids"] = [
                    candidate["id"] for candidate in candidates
                ]

                edges.append(
                    make_edge(
                        source=caller["id"],
                        target=None,
                        relationship="calls",
                        confidence="ambiguous",
                        evidence=evidence,
                    )
                )

    # Connect detected JavaScript calls to matching local definitions.
    for chunk in code_chunks:
        if chunk.get("language") != "javascript":
            continue

        for call in extract_javascript_call_relationships(chunk):
            candidates = [
                candidate
                for candidate in definitions.get(call["call"], [])
                if candidate.get("language") == "javascript"
            ]

            # Prefer this.method() targets in the same class and file.
            if call["caller_type"] == "method" and call["expression"].startswith(
                "this."
            ):
                same_class = [
                    candidate
                    for candidate in candidates
                    if (
                        candidate.get("class_name") == call["class_name"]
                        and candidate["file_path"] == chunk["file_path"]
                    )
                ]

                if same_class:
                    candidates = same_class

            if not candidates:
                continue

            caller_candidates = [
                node
                for node in definitions.get(call["caller_name"], [])
                if (
                    node["file_path"] == chunk["file_path"]
                    and node["start_line"] == call["caller_line"]
                    and node["type"] == call["caller_type"]
                    and node.get("class_name") == call["class_name"]
                    and node.get("language") == "javascript"
                )
            ]

            if len(caller_candidates) != 1:
                continue

            caller = caller_candidates[0]

            evidence = {
                "file": chunk["file_path"],
                "line": call["call_line"],
                "expression": call["expression"],
                "language": "javascript",
            }

            if len(candidates) == 1:
                edges.append(
                    make_edge(
                        source=caller["id"],
                        target=candidates[0]["id"],
                        relationship="calls",
                        confidence="static_match",
                        evidence=evidence,
                    )
                )
            else:
                evidence["candidate_ids"] = [
                    candidate["id"] for candidate in candidates
                ]

                edges.append(
                    make_edge(
                        source=caller["id"],
                        target=None,
                        relationship="calls",
                        confidence="ambiguous",
                        evidence=evidence,
                    )
                )

    # Build file-level import lookup for module-level call resolution.
    file_imports = {}

    for edge in edges:
        if edge["relationship"] != "imports" or edge["target"] is None:
            continue

        source_node = nodes.get(edge["source"])
        target_node = nodes.get(edge["target"])

        if (
            source_node
            and target_node
            and source_node["type"] == "file"
            and target_node["type"] == "file"
        ):
            file_imports.setdefault(source_node["file_path"], set()).add(
                target_node["file_path"]
            )

    # Resolve calls made directly from module-level code.
    module_extractors = {
        "python": extract_python_module_call_relationships,
        "javascript": extract_javascript_module_call_relationships,
    }

    for chunk in code_chunks:
        if chunk.get("symbol_type") != "module":
            continue

        language = chunk.get("language")
        extractor = module_extractors.get(language)

        if extractor is None:
            continue

        caller_candidates = [
            node
            for node in nodes.values()
            if (
                node["type"] == "module"
                and node["file_path"] == chunk["file_path"]
                and node.get("language") == language
            )
        ]

        if len(caller_candidates) != 1:
            continue

        caller = caller_candidates[0]

        # Only resolve within this file or files it imports.
        allowed_files = {chunk["file_path"]}
        allowed_files.update(file_imports.get(chunk["file_path"], set()))

        for call in extractor(chunk):
            candidates = [
                candidate
                for candidate in definitions.get(call["call"], [])
                if (
                    candidate.get("language") == language
                    and candidate["file_path"] in allowed_files
                )
            ]

            if not candidates:
                continue

            evidence = {
                "file": chunk["file_path"],
                "line": call["call_line"],
                "expression": call["expression"],
                "language": language,
            }

            if len(candidates) == 1:
                edges.append(
                    make_edge(
                        source=caller["id"],
                        target=candidates[0]["id"],
                        relationship="calls",
                        confidence="static_match",
                        evidence=evidence,
                    )
                )
            else:
                evidence["candidate_ids"] = [
                    candidate["id"] for candidate in candidates
                ]

                edges.append(
                    make_edge(
                        source=caller["id"],
                        target=None,
                        relationship="calls",
                        confidence="ambiguous",
                        evidence=evidence,
                    )
                )

    # Calculate architecture statistics.
    import_edges = [edge for edge in edges if edge["relationship"] == "imports"]
    containment_edges = [edge for edge in edges if edge["relationship"] == "contains"]
    call_edges = [edge for edge in edges if edge["relationship"] == "calls"]

    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "statistics": {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "total_imports": len(import_edges),
            "resolved_imports": sum(
                edge["target"] is not None for edge in import_edges
            ),
            "unresolved_imports": sum(edge["target"] is None for edge in import_edges),
            "containment_relationships": len(containment_edges),
            "total_calls": len(call_edges),
            "resolved_calls": sum(edge["target"] is not None for edge in call_edges),
            "ambiguous_calls": sum(
                edge["confidence"] == "ambiguous" for edge in call_edges
            ),
        },
    }
