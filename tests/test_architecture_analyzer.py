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


def test_architecture_detects_function_calls():
    chunks = [
        {
            "file_path": "checkout.py",
            "symbol_name": "checkout",
            "symbol_type": "function",
            "language": "python",
            "start_line": 1,
            "end_line": 3,
            "source_code": (
                "def checkout():\n    validate_payment()\n    save_order()"
            ),
        },
        {
            "file_path": "checkout.py",
            "symbol_name": "validate_payment",
            "symbol_type": "function",
            "language": "python",
            "start_line": 6,
            "end_line": 7,
            "source_code": ("def validate_payment():\n    print('Payment validated')"),
        },
        {
            "file_path": "checkout.py",
            "symbol_name": "save_order",
            "symbol_type": "function",
            "language": "python",
            "start_line": 10,
            "end_line": 11,
            "source_code": ("def save_order():\n    print('Order saved')"),
        },
    ]

    architecture = build_architecture([], [], chunks)

    calls = [edge for edge in architecture["edges"] if edge["relationship"] == "calls"]

    assert len(calls) == 2
    assert all(edge["target"] is not None for edge in calls)
    assert architecture["statistics"]["resolved_calls"] == 2


def test_architecture_creates_method_nodes_and_call_edges():
    chunks = [
        {
            "file_path": "payments.py",
            "symbol_name": "Payment",
            "symbol_type": "class",
            "language": "python",
            "class_name": "Payment",
            "start_line": 1,
            "end_line": 5,
            "source_code": (
                "class Payment:\n"
                "    def process(self):\n"
                "        self.validate()\n"
                "    def validate(self):\n"
                "        return True"
            ),
            "methods": ["process", "validate"],
        }
    ]

    architecture = build_architecture([], [], chunks)

    methods = [node for node in architecture["nodes"] if node["type"] == "method"]

    calls = [edge for edge in architecture["edges"] if edge["relationship"] == "calls"]

    assert {node["name"] for node in methods} == {"process", "validate"}
    assert len(calls) == 1
    assert calls[0]["target"] is not None
    assert calls[0]["confidence"] == "static_match"


def test_architecture_marks_ambiguous_function_calls():
    chunks = [
        {
            "file_path": "main.py",
            "symbol_name": "run",
            "symbol_type": "function",
            "language": "python",
            "start_line": 1,
            "end_line": 2,
            "source_code": "def run():\n    process()",
        },
        {
            "file_path": "first.py",
            "symbol_name": "process",
            "symbol_type": "function",
            "language": "python",
            "start_line": 1,
            "end_line": 2,
            "source_code": "def process():\n    pass",
        },
        {
            "file_path": "second.py",
            "symbol_name": "process",
            "symbol_type": "function",
            "language": "python",
            "start_line": 1,
            "end_line": 2,
            "source_code": "def process():\n    pass",
        },
    ]

    architecture = build_architecture([], [], chunks)

    calls = [edge for edge in architecture["edges"] if edge["relationship"] == "calls"]

    assert len(calls) == 1
    assert calls[0]["target"] is None
    assert calls[0]["confidence"] == "ambiguous"
    assert len(calls[0]["evidence"]["candidate_ids"]) == 2
