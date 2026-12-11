from langchain_core.messages import AIMessage

from core import agent as agent_module


class FakeLLM:
    def __init__(self):
        self.bound_tool_names = None

    def bind_tools(self, tools):
        self.bound_tool_names = [item.name for item in tools]
        return self

    def invoke(self, messages):
        return AIMessage(content="Test response")


def test_agent_binds_only_enabled_tools(tmp_path, monkeypatch):
    fake_llm = FakeLLM()
    monkeypatch.setattr(agent_module, "get_llm", lambda: fake_llm)

    compiled = agent_module.create_devready_agent(
        project_root=tmp_path,
        enabled_tools=["find_symbol", "inspect_project_profile"],
    )

    result = compiled.invoke({"messages": [("user", "Explain the project.")]})

    assert fake_llm.bound_tool_names == ["find_symbol", "inspect_project_profile"]
    assert result["messages"][-1].content == "Test response"


def test_agent_can_run_without_repository_tools(tmp_path, monkeypatch):
    fake_llm = FakeLLM()
    monkeypatch.setattr(agent_module, "get_llm", lambda: fake_llm)

    compiled = agent_module.create_devready_agent(
        project_root=tmp_path,
        enabled_tools=[],
    )

    result = compiled.invoke({"messages": [("user", "Explain the project.")]})

    assert fake_llm.bound_tool_names is None
    assert "tools" not in compiled.get_graph().nodes
    assert result["messages"][-1].content == "Test response"



class FakeAgent:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error

    def invoke(self, payload, config=None):
        if self.error is not None:
            raise self.error

        return {
            "messages": [
                AIMessage(content=self.response)
            ]
        }


def test_repository_answer_with_file_line_reference_has_no_warning():
    response = agent_module.ask_devready(
        FakeAgent("The upload limit is defined in app.py:42."),
        "Where is the upload limit defined in this codebase?",
    )

    assert response == "The upload limit is defined in app.py:42."
    assert agent_module.EVIDENCE_WARNING not in response


def test_repository_answer_without_reference_gets_warning():
    response = agent_module.ask_devready(
        FakeAgent("The upload handler validates the ZIP."),
        "Explain the ZIP upload workflow in this repository.",
    )

    assert response.endswith(agent_module.EVIDENCE_WARNING)


def test_general_question_does_not_get_evidence_warning():
    response = agent_module.ask_devready(
        FakeAgent("Python is a general-purpose programming language."),
        "What is Python?",
    )

    assert agent_module.EVIDENCE_WARNING not in response


def test_recursion_limit_response_is_preserved():
    from langgraph.errors import GraphRecursionError

    response = agent_module.ask_devready(
        FakeAgent(error=GraphRecursionError("recursion limit reached")),
        "Trace the repository upload workflow.",
    )

    assert response == (
        "I reached the investigation limit before completing the answer. "
        "Try narrowing the question to one file or feature."
    )
    assert agent_module.EVIDENCE_WARNING not in response
