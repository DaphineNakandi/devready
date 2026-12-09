from pathlib import Path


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


def build_architecture(
    internal_dependencies,
    javascript_relationships,
    code_chunks,
):
    """
    Build a preliminary architecture graph from existing analysis results.

    Nodes represent files and extracted symbols.
    Edges represent imports and file-to-symbol containment.
    """
    nodes = {}
    edges = []

    def add_node(node):
        nodes[node["id"]] = node

    # Add file and symbol nodes from extracted source code.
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

    # Convert existing Python internal dependencies into graph edges.
    for dependency in internal_dependencies:
        source_path = dependency["source"]
        target_path = dependency["target"]

        source_node = make_file_node(source_path)
        target_node = make_file_node(target_path)

        add_node(source_node)
        add_node(target_node)

        edges.append(
            make_edge(
                source=source_node["id"],
                target=target_node["id"],
                relationship="imports",
                confidence="confirmed",
                evidence={
                    "file": source_path,
                    "statement": dependency.get("import"),
                    "line": None,
                },
            )
        )

    # Add resolved and unresolved JavaScript/JSX imports.
    for relationship in javascript_relationships:
        source_path = relationship["source"]
        target_path = relationship.get("target")

        source_node = make_file_node(source_path)
        add_node(source_node)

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

    # Calculate graph statistics after building all nodes and edges.
    import_edges = [edge for edge in edges if edge["relationship"] == "imports"]

    containment_edges = [edge for edge in edges if edge["relationship"] == "contains"]

    resolved_imports = [edge for edge in import_edges if edge["target"] is not None]

    unresolved_imports = [edge for edge in import_edges if edge["target"] is None]

    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "statistics": {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "total_imports": len(import_edges),
            "resolved_imports": len(resolved_imports),
            "unresolved_imports": len(unresolved_imports),
            "containment_relationships": len(containment_edges),
        },
    }
