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
