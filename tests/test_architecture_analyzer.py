from core.architecture_analyzer import build_architecture, make_symbol_node


def test_different_functions_have_different_ids():
    first = make_symbol_node(
        {
            "file_path": "payments.py",
            "symbol_name": "checkout",
            "symbol_type": "function",
            "start_line": 1,
        }
    )

    second = make_symbol_node(
        {
            "file_path": "payments.py",
            "symbol_name": "refund",
            "symbol_type": "function",
            "start_line": 10,
        }
    )

    assert first["id"] != second["id"]


def test_method_and_function_with_same_name_have_different_ids():
    function = make_symbol_node(
        {
            "file_path": "payments.py",
            "symbol_name": "process",
            "symbol_type": "function",
            "start_line": 1,
        }
    )

    method = make_symbol_node(
        {
            "file_path": "payments.py",
            "symbol_name": "process",
            "symbol_type": "method",
            "class_name": "Payment",
            "start_line": 5,
        }
    )

    assert function["id"] != method["id"]


def test_architecture_contains_edges_reference_existing_nodes():
    chunks = [
        {
            "file_path": "payments.py",
            "symbol_name": "checkout",
            "symbol_type": "function",
            "language": "python",
            "start_line": 1,
            "end_line": 3,
            "source_code": "def checkout():\n    pass",
        }
    ]

    architecture = build_architecture(
        internal_dependencies=[],
        javascript_relationships=[],
        code_chunks=chunks,
    )

    node_ids = {node["id"] for node in architecture["nodes"]}

    for edge in architecture["edges"]:
        assert edge["source"] in node_ids

        if edge["target"] is not None:
            assert edge["target"] in node_ids


def test_methods_with_same_name_in_different_classes_have_different_ids():
    payment_method = make_symbol_node(
        {
            "file_path": "payments.py",
            "symbol_name": "process",
            "symbol_type": "method",
            "class_name": "Payment",
            "start_line": 5,
        }
    )

    refund_method = make_symbol_node(
        {
            "file_path": "payments.py",
            "symbol_name": "process",
            "symbol_type": "method",
            "class_name": "Refund",
            "start_line": 15,
        }
    )

    assert payment_method["id"] != refund_method["id"]
