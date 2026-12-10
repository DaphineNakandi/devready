from types import SimpleNamespace

from core import pitch_defender


def test_pitch_retrieval_combines_profile_and_code_evidence(monkeypatch):
    monkeypatch.setattr(
        pitch_defender,
        "search_code",
        lambda query, project_id, top_k: [
            {
                "metadata": {
                    "file_path": "app.py",
                    "symbol_name": "checkout",
                    "symbol_type": "function",
                    "start_line": 10,
                    "end_line": 18,
                },
                "source_code": "def checkout(): pass",
            }
        ],
    )

    profile = {
        "evidence_summary": {
            "confirmed_facts": ["One Python file"],
            "unknowns": ["Impact"],
        },
        "code_evidence": [{"symbol": "checkout"}],
    }

    evidence = pitch_defender._retrieve_evidence("project-a", "checkout", profile)

    assert evidence["confirmed_facts"] == ["One Python file"]
    assert evidence["unknowns"] == ["Impact"]
    assert evidence["retrieved_code"][0]["file"] == "app.py"
    assert evidence["retrieved_code"][0]["lines"] == "10-18"


def test_pitch_generation_returns_model_response(monkeypatch):
    monkeypatch.setattr(
        pitch_defender,
        "_retrieve_evidence",
        lambda *args, **kwargs: {"confirmed_facts": ["Project has checkout flow"]},
    )

    class FakeLLM:
        def invoke(self, prompt):
            assert "Never invent users" in prompt
            assert "Project has checkout flow" in prompt
            return SimpleNamespace(content="A grounded pitch.")

    monkeypatch.setattr(pitch_defender, "get_llm", lambda: FakeLLM())

    result = pitch_defender.generate_pitch(
        {"project_name": "Demo"},
        "project-a",
        "Slow checkout",
        "Online shoppers",
        "",
        "2 minutes",
    )

    assert result == "A grounded pitch."


def test_judge_answer_evaluation_checks_evidence(monkeypatch):
    monkeypatch.setattr(
        pitch_defender,
        "_retrieve_evidence",
        lambda *args, **kwargs: {"retrieved_code": [{"file": "app.py"}]},
    )

    class FakeLLM:
        def invoke(self, prompt):
            assert "Do not reward confident wording" in prompt
            assert "Question:" in prompt
            return SimpleNamespace(content="Partially supported.")

    monkeypatch.setattr(pitch_defender, "get_llm", lambda: FakeLLM())

    result = pitch_defender.evaluate_judge_answer(
        {},
        "project-a",
        "How does checkout work?",
        "It validates the payment.",
    )

    assert result == "Partially supported."


def test_judge_question_is_generated_from_project_evidence(monkeypatch):
    monkeypatch.setattr(
        pitch_defender,
        "_retrieve_evidence",
        lambda *args, **kwargs: {"retrieved_code": [{"file": "payments.py"}]},
    )

    class FakeLLM:
        def invoke(self, prompt):
            assert "exactly ONE specific question" in prompt
            assert "payments.py" in prompt
            return SimpleNamespace(content="How is payment validation handled?")

    monkeypatch.setattr(pitch_defender, "get_llm", lambda: FakeLLM())

    result = pitch_defender.generate_judge_question(
        {"project_name": "Demo"},
        "project-a",
        previous_questions=["How does the UI load?"],
    )

    assert result == "How is payment validation handled?"
