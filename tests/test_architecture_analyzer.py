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
            "source_code": "def validate_payment():\n    print('Payment validated')",
        },
        {
            "file_path": "checkout.py",
            "symbol_name": "save_order",
            "symbol_type": "function",
            "language": "python",
            "start_line": 10,
            "end_line": 11,
            "source_code": "def save_order():\n    print('Order saved')",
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


def test_architecture_detects_javascript_function_calls():
    chunks = [
        {
            "file_path": "server.js",
            "symbol_name": "greetUser",
            "symbol_type": "function",
            "language": "javascript",
            "class_name": None,
            "start_line": 1,
            "end_line": 4,
            "source_code": (
                "function greetUser(name) {\n"
                "    const total = calculateTotal(2, 3);\n"
                "    console.log(name);\n"
                "}"
            ),
        },
        {
            "file_path": "utils.js",
            "symbol_name": "calculateTotal",
            "symbol_type": "function",
            "language": "javascript",
            "class_name": None,
            "start_line": 1,
            "end_line": 3,
            "source_code": "function calculateTotal(a, b) {\n    return a + b;\n}",
        },
    ]

    architecture = build_architecture([], [], chunks)

    calls = [edge for edge in architecture["edges"] if edge["relationship"] == "calls"]

    assert len(calls) == 1
    assert calls[0]["target"] is not None
    assert calls[0]["confidence"] == "static_match"
    assert calls[0]["evidence"]["expression"] == "calculateTotal"
    assert calls[0]["evidence"]["language"] == "javascript"


def test_architecture_detects_javascript_class_method_calls():
    chunks = [
        {
            "file_path": "payment.js",
            "symbol_name": "Payment",
            "symbol_type": "class",
            "language": "javascript",
            "class_name": "Payment",
            "start_line": 1,
            "end_line": 7,
            "source_code": (
                "class Payment {\n"
                "    process() {\n"
                "        this.validate();\n"
                "    }\n"
                "    validate() {\n"
                "        return true;\n"
                "    }\n"
                "}"
            ),
        },
        {
            "file_path": "payment.js",
            "symbol_name": "process",
            "symbol_type": "method",
            "language": "javascript",
            "class_name": "Payment",
            "start_line": 2,
            "end_line": 4,
            "source_code": "process() {\n    this.validate();\n}",
        },
        {
            "file_path": "payment.js",
            "symbol_name": "validate",
            "symbol_type": "method",
            "language": "javascript",
            "class_name": "Payment",
            "start_line": 5,
            "end_line": 7,
            "source_code": "validate() {\n    return true;\n}",
        },
    ]

    architecture = build_architecture([], [], chunks)

    calls = [edge for edge in architecture["edges"] if edge["relationship"] == "calls"]

    assert len(calls) == 1
    assert calls[0]["target"] is not None
    assert calls[0]["confidence"] == "static_match"
    assert calls[0]["evidence"]["expression"] == "this.validate"


def test_javascript_calls_without_local_definitions_are_not_linked():
    chunks = [
        {
            "file_path": "server.js",
            "symbol_name": "startServer",
            "symbol_type": "function",
            "language": "javascript",
            "class_name": None,
            "start_line": 1,
            "end_line": 3,
            "source_code": (
                "function startServer() {\n    console.log('Starting');\n}"
            ),
        }
    ]

    architecture = build_architecture([], [], chunks)

    calls = [edge for edge in architecture["edges"] if edge["relationship"] == "calls"]

    assert calls == []
    assert architecture["statistics"]["total_calls"] == 0


def test_architecture_detects_python_module_level_calls():
    chunks = [
        {
            "file_path": "app.py",
            "symbol_name": "main",
            "symbol_type": "module",
            "language": "python",
            "start_line": 1,
            "end_line": 5,
            "source_code": (
                'if __name__ == "__main__":\n    greet_user()\n    calculate_total()\n'
            ),
        },
        {
            "file_path": "app.py",
            "symbol_name": "greet_user",
            "symbol_type": "function",
            "language": "python",
            "start_line": 1,
            "end_line": 2,
            "source_code": "def greet_user():\n    return 'Hello'",
        },
        {
            "file_path": "app.py",
            "symbol_name": "calculate_total",
            "symbol_type": "function",
            "language": "python",
            "start_line": 4,
            "end_line": 5,
            "source_code": "def calculate_total():\n    return 100",
        },
    ]

    architecture = build_architecture([], [], chunks)

    calls = [edge for edge in architecture["edges"] if edge["relationship"] == "calls"]

    assert len(calls) == 2
    assert all(edge["target"] is not None for edge in calls)
    assert all(edge["source"].startswith("symbol:app.py:module:") for edge in calls)
    assert architecture["statistics"]["resolved_calls"] == 2


def test_architecture_detects_javascript_module_level_calls():
    chunks = [
        {
            "file_path": "server.js",
            "symbol_name": "server.js",
            "symbol_type": "module",
            "language": "javascript",
            "start_line": 1,
            "end_line": 5,
            "source_code": (
                'import { calculateTotal } from "./utils.js";\n'
                "function greetUser() { return 'Hello'; }\n"
                "const total = calculateTotal(100, 3);\n"
                "greetUser();\n"
            ),
        },
        {
            "file_path": "server.js",
            "symbol_name": "greetUser",
            "symbol_type": "function",
            "language": "javascript",
            "start_line": 2,
            "end_line": 2,
            "source_code": "function greetUser() { return 'Hello'; }",
        },
        {
            "file_path": "utils.js",
            "symbol_name": "calculateTotal",
            "symbol_type": "function",
            "language": "javascript",
            "start_line": 1,
            "end_line": 1,
            "source_code": "function calculateTotal(a, b) { return a + b; }",
        },
    ]

    javascript_relationships = [
        {
            "source": "server.js",
            "target": "utils.js",
            "relationship": "imports",
            "confidence": "confirmed",
            "status": "resolved",
        }
    ]

    architecture = build_architecture(
        [],
        javascript_relationships,
        chunks,
    )

    calls = [edge for edge in architecture["edges"] if edge["relationship"] == "calls"]

    assert len(calls) == 2
    assert all(edge["target"] is not None for edge in calls)
    assert all(edge["source"].startswith("symbol:server.js:module:") for edge in calls)
    assert architecture["statistics"]["resolved_calls"] == 2


def test_module_level_calls_do_not_duplicate_function_level_calls():
    chunks = [
        {
            "file_path": "app.py",
            "symbol_name": "app.py",
            "symbol_type": "module",
            "language": "python",
            "start_line": 1,
            "end_line": 4,
            "source_code": ("def run():\n    validate()\n\nrun()\n"),
        },
        {
            "file_path": "app.py",
            "symbol_name": "run",
            "symbol_type": "function",
            "language": "python",
            "start_line": 1,
            "end_line": 2,
            "source_code": "def run():\n    validate()",
        },
        {
            "file_path": "app.py",
            "symbol_name": "validate",
            "symbol_type": "function",
            "language": "python",
            "start_line": 5,
            "end_line": 6,
            "source_code": "def validate():\n    return True",
        },
    ]

    architecture = build_architecture([], [], chunks)

    calls = [edge for edge in architecture["edges"] if edge["relationship"] == "calls"]

    assert len(calls) == 2
    assert architecture["statistics"]["resolved_calls"] == 2
    assert (
        len({(edge["source"], edge["evidence"]["expression"]) for edge in calls}) == 2
    )
