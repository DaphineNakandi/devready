from pathlib import Path

from langchain_core.messages import SystemMessage
from langchain_core.tools import tool
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from core.llm_client import get_llm

EXCLUDED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "venv312",
    "__pycache__",
    ".pytest_cache",
    ".streamlit",
    ".ruff_cache",
    "devready_chroma",
}


def create_devready_agent(project_root):
    """Create a repository-aware DevReady agent."""

    project_root = Path(project_root).resolve()

    @tool
    def inspect_project_structure() -> str:
        """Inspect the uploaded repository's root files and core modules."""

        root_items = sorted(
            item.name
            for item in project_root.iterdir()
            if item.name not in EXCLUDED_DIRECTORIES and item.name != ".env"
        )

        core_path = project_root / "core"

        core_items = (
            sorted(
                item.name
                for item in core_path.iterdir()
                if item.is_file() and item.name != ".env"
            )
            if core_path.exists()
            else []
        )

        return f"Project root items: {root_items}\nCore modules: {core_items}"

    tools = [inspect_project_structure]

    llm = get_llm()
    model_with_tools = llm.bind_tools(tools)

    def call_model(state: MessagesState):
        """Let the model decide what to do next."""

        response = model_with_tools.invoke(state["messages"])

        return {"messages": [response]}

    graph_builder = StateGraph(MessagesState)

    graph_builder.add_node("agent", call_model)
    graph_builder.add_node("tools", ToolNode(tools))

    graph_builder.add_edge(START, "agent")

    graph_builder.add_conditional_edges(
        "agent",
        tools_condition,
    )

    graph_builder.add_edge("tools", "agent")

    return graph_builder.compile()


def ask_devready(agent, question):
    """Send a question to DevReady and return its response."""

    system_message = SystemMessage(
        content=(
            "You are DevReady, a repository-aware technical mentor. "
            "Your job is to help developers understand and defend "
            "their software projects. "
            "Use repository tools when you need actual project evidence. "
            "Never invent files, functions, dependencies or features. "
            "Clearly distinguish verified facts from assumptions. "
            "Explain technical concepts in accessible language."
        )
    )

    result = agent.invoke(
        {
            "messages": [
                system_message,
                ("user", question),
            ]
        }
    )

    return result["messages"][-1].content
