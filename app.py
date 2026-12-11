import hashlib
import json
from pathlib import Path

import streamlit as st

from core.agent import ask_devready, create_devready_agent
from core.architecture_analyzer import build_architecture
from core.code_analyzer import analyze_project_code
from core.code_extractor import extract_project_code
from core.dependency_analyzer import analyze_dependencies
from core.entry_point_analyzer import analyze_entry_points
from core.javascript_analyzer import analyze_javascript_project
from core.language_detector import detect_languages
from core.memory_store import (
    clear_project_memory,
    count_project_messages,
    create_conversation,
    delete_conversation,
    list_conversations,
    load_recent_messages,
    save_message,
)
from core.pitch_defender import (
    evaluate_judge_answer,
    generate_judge_question,
    generate_pitch,
)
from core.project_profiler import build_project_profile
from core.relationship_resolver import resolve_javascript_imports
from core.repository_analyzer import analyze_repository
from core.vector_store import build_code_index, search_code
from core.zip_handler import extract_project

st.set_page_config(
    page_title="DevReady",
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "About": (
            "DevReady — an AI technical interview and codebase due diligence workspace."
        )
    },
)

st.markdown(
    """
    <style>
    :root {
        --bg: #151513;
        --sidebar: #191916;
        --panel: #201f1c;
        --panel-hover: #292722;
        --border: #393630;
        --border-soft: #302e29;
        --text: #eee9df;
        --muted: #aaa398;
        --accent: #c8754d;
        --accent-hover: #d88a63;
    }

    .stApp,
    [data-testid="stAppViewContainer"],
    [data-testid="stMain"] {
        background: var(--bg);
        color: var(--text);
    }

    .block-container {
        max-width: 1500px;
        padding: 2rem 2.4rem 2.5rem;
    }

    section[data-testid="stSidebar"] {
        background: var(--sidebar);
        border-right: 1px solid var(--border);
    }

    section[data-testid="stSidebar"] > div {
        padding: 1.4rem 1rem;
    }

    section[data-testid="stSidebar"] [data-testid="stRadio"] {
        gap: 0.3rem;
    }

    section[data-testid="stSidebar"] [data-testid="stRadio"] label {
        padding: 0.55rem 0.7rem;
        border-radius: 7px;
    }

    section[data-testid="stSidebar"] [data-testid="stRadio"] label:hover {
        background: var(--panel-hover);
    }

    h1, h2, h3 {
        color: var(--text);
        letter-spacing: -0.025em;
    }

    [data-testid="stCaptionContainer"] p,
    .stCaption {
        color: var(--muted);
    }

    [data-testid="stMetric"] {
        background: var(--panel);
        border: 1px solid var(--border-soft);
        border-radius: 8px;
        padding: 0.8rem 1rem;
    }

    [data-testid="stMetricLabel"] { color: var(--muted); }
    [data-testid="stMetricValue"] { color: var(--text); }

    [data-testid="stVerticalBlockBorderWrapper"],
    [data-testid="stExpander"] {
        border-color: var(--border-soft);
        border-radius: 8px;
    }

    [data-testid="stExpander"] {
        background: var(--panel);
    }

    .stTextInput input,
    .stTextArea textarea,
    [data-baseweb="select"] > div {
        background: var(--panel);
        color: var(--text);
        border-color: var(--border);
        border-radius: 7px;
    }

    div.stButton > button,
    div.stDownloadButton > button {
        min-height: 2.45rem;
        border-radius: 7px;
        border: 1px solid var(--border);
        background: var(--panel);
        color: var(--text);
        transition: border-color 120ms ease, background 120ms ease;
    }

    div.stButton > button:hover,
    div.stDownloadButton > button:hover {
        border-color: var(--accent);
        color: var(--accent-hover);
    }

    div.stButton > button[kind="primary"] {
        background: var(--accent);
        border-color: var(--accent);
        color: #171411;
        font-weight: 650;
    }

    [data-testid="stChatMessage"] {
        background: var(--panel);
        border: 1px solid var(--border-soft);
        border-radius: 8px;
        padding: 0.9rem 1rem;
    }

    [data-testid="stChatInput"] {
        border-color: var(--border);
    }

    hr { border-color: var(--border); }

    [data-testid="stDecoration"] { display: none; }

    @media (max-width: 800px) {
        .block-container {
            padding-left: 1rem;
            padding-right: 1rem;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# --------------------------------------------------
# HELPERS


# --------------------------------------------------
# HELPERS
# --------------------------------------------------


def build_dependency_graph(dependencies, python_files):
    """Build a visual graph of Python file dependencies."""

    def normalize_path(path):
        normalized = str(path).replace("\\", "/")
        return normalized.removeprefix("./")

    files = {normalize_path(file_path) for file_path in python_files}

    def resolve_dependency_path(dependency_path):
        dependency_path = normalize_path(dependency_path)

        matches = [
            file_path
            for file_path in files
            if file_path == dependency_path or file_path.endswith("/" + dependency_path)
        ]

        return min(matches, key=len) if matches else dependency_path

    edges = [
        (
            resolve_dependency_path(dependency["source"]),
            resolve_dependency_path(dependency["target"]),
        )
        for dependency in dependencies
    ]

    connected_files = {file_path for edge in edges for file_path in edge}

    filename_counts = {}

    for file_path in files:
        filename = file_path.split("/")[-1]
        filename_counts[filename] = filename_counts.get(filename, 0) + 1

    graph = [
        "digraph dependencies {",
        'rankdir="LR";',
        'node [shape=box, style="rounded,filled", color="#526579", fontname="Arial"];',
        'edge [color="#64748B", arrowsize=0.8];',
        'bgcolor="transparent";',
    ]

    for file_path in sorted(files):
        filename = file_path.split("/")[-1]
        label = file_path if filename_counts[filename] > 1 else filename
        fill_color = "#E8EEF4" if file_path in connected_files else "#F5E9D2"

        graph.append(
            f"{json.dumps(file_path)} "
            f"[label={json.dumps(label)}, fillcolor={json.dumps(fill_color)}];"
        )

    for source, target in edges:
        graph.append(f"{json.dumps(source)} -> {json.dumps(target)};")

    graph.append("}")
    return "\n".join(graph)


def build_call_graph(architecture, filter_query=""):
    """Build a Graphviz call graph, optionally focused on matching nodes."""
    nodes = {
        node["id"]: node
        for node in architecture.get("nodes", [])
        if node["type"] in {"function", "method", "module"}
    }

    call_edges = [
        edge
        for edge in architecture.get("edges", [])
        if edge["relationship"] == "calls"
    ]

    if not call_edges:
        return None

    query = filter_query.strip().casefold()
    matching_ids = set()

    if query:
        matching_ids = {
            node_id
            for node_id, node in nodes.items()
            if query in str(node.get("name", "")).casefold()
            or query in str(node.get("file_path", "")).casefold()
            or query in str(node.get("class_name") or "").casefold()
        }

        if not matching_ids:
            return None

        call_edges = [
            edge
            for edge in call_edges
            if edge["source"] in matching_ids
            or edge.get("target") in matching_ids
            or any(
                candidate in matching_ids
                for candidate in edge.get("evidence", {}).get("candidate_ids", [])
            )
        ]

        if not call_edges:
            return None

    connected_ids = set()

    for edge in call_edges:
        connected_ids.add(edge["source"])

        if edge["target"]:
            connected_ids.add(edge["target"])

        connected_ids.update(edge.get("evidence", {}).get("candidate_ids", []))

    graph = [
        "digraph call_graph {",
        'rankdir="LR";',
        'bgcolor="transparent";',
        'graph [nodesep="0.5", ranksep="0.8"];',
        (
            'node [shape=box, style="rounded,filled", '
            'fontname="Arial", fontsize=10, color="#526579", '
            'fontcolor="#17212B", fillcolor="#E8EEF4"];'
        ),
        'edge [fontname="Arial", fontsize=9, arrowsize=0.8];',
    ]

    for node_id in sorted(connected_ids):
        node = nodes.get(node_id)

        if not node:
            continue

        if node["type"] == "module":
            label = f"Module\\n{node['file_path']}"
        else:
            name = node["name"]

            if node["type"] == "method" and node.get("class_name"):
                label = f"{node['class_name']}.{name}"
            else:
                label = name

        if node_id in matching_ids:
            graph.append(
                f"{json.dumps(node_id)} [label={json.dumps(label)}, "
                'fillcolor="#C8754D", penwidth=2.5];'
            )
        else:
            graph.append(f"{json.dumps(node_id)} [label={json.dumps(label)}];")

    for edge in call_edges:
        source = edge["source"]
        target = edge["target"]
        evidence = edge.get("evidence", {})
        line = evidence.get("line", "?")

        if target and target in nodes:
            graph.append(
                f"{json.dumps(source)} -> {json.dumps(target)} "
                f'[label="calls · line {line}", color="#C66A3D", '
                "penwidth=1.5];"
            )

        elif edge.get("confidence") == "ambiguous":
            for candidate_id in evidence.get("candidate_ids", []):
                if candidate_id in nodes:
                    graph.append(
                        f"{json.dumps(source)} -> {json.dumps(candidate_id)} "
                        f'[label="ambiguous · line {line}", '
                        'color="#D69E36", style="dashed"];'
                    )

    graph.append("}")
    return "\n".join(graph)


def analyze_uploaded_project(uploaded_file):
    """Run repository analysis and prepare the project-specific agent."""

    temp_directory, project_path = extract_project(uploaded_file)

    previous = st.session_state.get("project_temp")
    if previous:
        previous.cleanup()

    # Clear all results belonging to the previous project.
    result_keys = [
        "analysis",
        "dependencies",
        "languages",
        "javascript_results",
        "code_results",
        "code_chunks",
        "index_count",
        "entry_points",
        "search_results",
        "last_search_question",
        "project_profile",
        "javascript_relationships",
        "architecture",
        "devready_agent",
        "devready_chat_history",
        "pitch_result",
        "judge_question",
        "judge_history",
        "judge_evaluation",
        "agent_tool_selection",
        "judge_answer_input",
        "explorer_search_results",
        "explorer_search_question",
        "explorer_selected_file",
        "explorer_semantic_query",
        "pitch_problem",
        "pitch_audience",
        "pitch_duration",
        "pitch_step",
        "active_conversation_id",
        "conversations",
    ]

    for key in result_keys:
        st.session_state.pop(key, None)

    st.session_state.project_temp = temp_directory
    st.session_state.project_path = str(project_path)
    st.session_state.project_id = hashlib.sha256(uploaded_file.getvalue()).hexdigest()[
        :32
    ]

    dependencies = analyze_dependencies(project_path)
    analysis = analyze_repository(project_path)
    languages = detect_languages(project_path)
    javascript_results = analyze_javascript_project(project_path)
    entry_points = analyze_entry_points(project_path)
    code_chunks = extract_project_code(project_path)

    javascript_relationships = resolve_javascript_imports(
        project_path,
        javascript_results,
    )

    architecture = build_architecture(
        internal_dependencies=dependencies,
        javascript_relationships=javascript_relationships,
        code_chunks=code_chunks,
    )

    project_profile = build_project_profile(
        project_path=project_path,
        repository_analysis=analysis,
        languages=languages,
        internal_dependencies=dependencies,
        entry_points=entry_points,
        code_chunks=code_chunks,
        project_name=Path(uploaded_file.name).stem,
    )

    # Store the analysis results for the interface.
    st.session_state.dependencies = dependencies
    st.session_state.analysis = analysis
    st.session_state.languages = languages
    st.session_state.javascript_results = javascript_results
    st.session_state.entry_points = entry_points
    st.session_state.code_chunks = code_chunks
    st.session_state.javascript_relationships = javascript_relationships
    st.session_state.architecture = architecture
    st.session_state.project_profile = project_profile

    # Create an agent scoped to this uploaded repository.
    st.session_state.enabled_agent_tools = [
        "inspect_project_structure",
        "list_project_files",
        "read_source_file",
        "find_symbol",
        "search_project_code",
        "inspect_architecture",
        "trace_file_relationships",
        "inspect_entry_points",
        "inspect_project_profile",
    ]
    st.session_state.devready_agent = create_devready_agent(
        project_root=project_path,
        project_id=st.session_state.project_id,
        code_chunks=code_chunks,
        architecture=architecture,
        entry_points=entry_points,
        project_profile=project_profile,
        enabled_tools=st.session_state.enabled_agent_tools,
    )

    conversations = list_conversations(st.session_state.project_id)
    if not conversations:
        conversation_id = create_conversation(st.session_state.project_id)
    else:
        conversation_id = conversations[0]["id"]

    st.session_state.active_conversation_id = conversation_id
    st.session_state.conversations = list_conversations(st.session_state.project_id)
    st.session_state.devready_chat_history = load_recent_messages(
        st.session_state.project_id,
        limit=40,
        conversation_id=conversation_id,
    )
    st.session_state.pitch_step = 1
    st.session_state.judge_history = []


def render_overview():
    """Show a concise, beginner-friendly project snapshot."""

    analysis = st.session_state.analysis
    profile = st.session_state.project_profile
    statistics = profile["statistics"]
    evidence = profile["evidence_summary"]

    st.subheader("Project snapshot")
    st.caption(
        "A quick view of what DevReady discovered. Explore the codebase "
        "for the detailed evidence behind these findings."
    )

    metrics = st.columns(4)
    metric_items = [
        ("Files", analysis["total_files"]),
        ("Languages", statistics["language_count"]),
        ("Dependencies", statistics["dependency_count"]),
        ("Code symbols", statistics["code_symbol_count"]),
    ]
    for column, (label, value) in zip(metrics, metric_items):
        with column:
            st.metric(label, value)

    st.divider()
    left, middle, right = st.columns([1.15, 1, 1])

    with left:
        with st.container(border=True):
            st.markdown("**What was discovered**")
            st.caption("Facts identified from the uploaded repository.")
            facts = evidence["confirmed_facts"]
            if facts:
                for fact in facts[:4]:
                    st.markdown(f"- {fact}")
                if len(facts) > 4:
                    with st.expander(f"See all {len(facts)} findings"):
                        for fact in facts[4:]:
                            st.markdown(f"- {fact}")
            else:
                st.info("No confirmed project facts were extracted.")

    with middle:
        with st.container(border=True):
            st.markdown("**Where to start**")
            st.caption("Likely application entry points.")
            entry_points = st.session_state.entry_points
            if entry_points:
                for entry in entry_points[:3]:
                    st.markdown(f"**{entry['file']}**")
                    st.caption(f"{entry['type']} · {entry['confidence']} confidence")
                if len(entry_points) > 3:
                    with st.expander(f"See {len(entry_points) - 3} more"):
                        for entry in entry_points[3:]:
                            st.write(f"- {entry['file']} ({entry['type']})")
            else:
                st.info("No likely entry points were identified.")

    with right:
        with st.container(border=True):
            st.markdown("**What to keep in mind**")
            st.caption("Things static analysis cannot prove.")
            unknowns = evidence["unknowns"]
            if unknowns:
                for unknown in unknowns[:3]:
                    st.markdown(f"- {unknown}")
                if len(unknowns) > 3:
                    with st.expander(f"See all {len(unknowns)} limitations"):
                        for unknown in unknowns[3:]:
                            st.markdown(f"- {unknown}")
            else:
                st.success("No additional limitations were recorded.")

    st.divider()
    st.markdown("### Recommended next steps")
    st.write(
        "Start with **Ask DevReady** to investigate a design decision, "
        "then use **Defend my project** to test whether you can explain it "
        "clearly. Build a concise presentation when you are ready."
    )


def render_chat():
    """Render conversation history beside the active evidence-led chat."""
    project_id = st.session_state.project_id
    conversations = list_conversations(project_id)
    active_id = st.session_state.get("active_conversation_id")

    if not conversations:
        active_id = create_conversation(project_id)
        conversations = list_conversations(project_id)
        st.session_state.active_conversation_id = active_id

    if active_id not in {item["id"] for item in conversations}:
        active_id = conversations[0]["id"]
        st.session_state.active_conversation_id = active_id

    left, right = st.columns([0.78, 2.2], gap="large")

    with left:
        st.markdown("### Conversations")
        if st.button("+ New chat", type="primary", use_container_width=True):
            active_id = create_conversation(project_id)
            st.session_state.active_conversation_id = active_id
            st.session_state.devready_chat_history = []
            st.rerun()

        st.caption("This project's interview and investigation threads.")
        with st.container(height=510):
            for item in conversations:
                title = item["title"] or "New conversation"
                label = title[:32] + ("…" if len(title) > 32 else "")
                if st.button(
                    label,
                    key=f"conversation_{item['id']}",
                    use_container_width=True,
                    type="secondary" if item["id"] != active_id else "primary",
                    help=f"{item['message_count']} messages",
                ):
                    st.session_state.active_conversation_id = item["id"]
                    st.session_state.devready_chat_history = load_recent_messages(
                        project_id, limit=40, conversation_id=item["id"]
                    )
                    st.rerun()

        st.divider()
        with st.popover("Delete this conversation", use_container_width=True):
            st.warning("Only the selected conversation will be deleted.")
            confirm_delete = st.checkbox(
                "I understand this cannot be undone.",
                key=f"confirm_delete_conversation_{active_id}",
            )
            if st.button(
                "Delete conversation",
                disabled=not confirm_delete,
                use_container_width=True,
            ):
                delete_conversation(project_id, active_id)
                remaining = list_conversations(project_id)
                if remaining:
                    next_id = remaining[0]["id"]
                else:
                    next_id = create_conversation(project_id)
                st.session_state.active_conversation_id = next_id
                st.session_state.devready_chat_history = load_recent_messages(
                    project_id, limit=40, conversation_id=next_id
                )
                st.rerun()

    with right:
        header, settings = st.columns([5, 1])
        with header:
            st.markdown("### Ask DevReady")
            st.caption(
                "Investigate architecture, trace implementation details, "
                "and ask questions grounded in your repository."
            )
        with settings:
            with st.popover(
                "⚙", help="Project memory settings", use_container_width=True
            ):
                st.markdown("**Project memory**")
                st.caption(
                    "This removes every saved conversation for this uploaded project. "
                    "It does not delete the uploaded files."
                )
                confirm_memory = st.checkbox(
                    "Clear all project conversations",
                    key=f"confirm_clear_project_memory_{project_id}",
                )
                if st.button(
                    "Clear project memory",
                    disabled=not confirm_memory,
                    use_container_width=True,
                ):
                    clear_project_memory(project_id)
                    next_id = create_conversation(project_id)
                    st.session_state.active_conversation_id = next_id
                    st.session_state.devready_chat_history = []
                    st.rerun()

        history = load_recent_messages(project_id, limit=40, conversation_id=active_id)
        st.session_state.devready_chat_history = history

        with st.container(height=510, border=True):
            if not history:
                st.markdown("**Start with a question about your codebase.**")
                st.caption(
                    "Try asking how a request flows through the application, "
                    "where a feature is implemented, or why a design decision was made."
                )
            for message in history:
                with st.chat_message(message["role"]):
                    st.markdown(message["content"])

        prompt = st.chat_input(
            "Ask about your architecture, implementation or design decisions…",
            key=f"devready_chat_input_{active_id}",
        )
        if prompt:
            previous_history = history[-20:].copy()
            save_message(project_id, "user", prompt, conversation_id=active_id)
            with st.spinner("Investigating repository evidence…"):
                try:
                    response = ask_devready(
                        st.session_state.devready_agent,
                        prompt,
                        conversation_history=previous_history,
                        tools_enabled=bool(st.session_state.enabled_agent_tools),
                    )
                except Exception as error:
                    st.error("I couldn't complete that investigation.")
                    st.caption(str(error))
                else:
                    save_message(
                        project_id, "assistant", response, conversation_id=active_id
                    )
                    st.rerun()

        st.caption(
            f"{count_project_messages(project_id)} messages stored across "
            f"{len(conversations)} project conversations."
        )


def render_technical_details():
    """Show a split-pane source explorer with repository diagnostics below."""
    analysis = st.session_state.analysis
    profile = st.session_state.project_profile
    architecture = st.session_state.architecture
    project_root = Path(st.session_state.project_path)

    st.markdown("### Codebase explorer")
    st.caption(
        "Browse source files, inspect detected symbols and search indexed code. "
        "Static relationships are evidence from source analysis, not runtime proof."
    )

    search_col, build_col = st.columns([3, 1])
    with search_col:
        query = st.text_input(
            "Search the codebase",
            placeholder="e.g. Where is authentication checked?",
            key="explorer_semantic_query",
            label_visibility="collapsed",
        )
    with build_col:
        if st.button(
            "Build search index"
            if "index_count" not in st.session_state
            else "Refresh index",
            use_container_width=True,
        ):
            try:
                with st.spinner("Indexing extracted code…"):
                    st.session_state.index_count = build_code_index(
                        st.session_state.code_chunks,
                        st.session_state.project_id,
                    )
                st.success(f"Indexed {st.session_state.index_count} code sections.")
            except Exception as error:
                st.error(f"Could not build the code index: {error}")

    if query.strip():
        if "index_count" not in st.session_state:
            st.info(
                "Build the search index once to enable semantic and keyword search."
            )
        elif st.button("Search code", type="primary"):
            try:
                with st.spinner("Searching source evidence…"):
                    st.session_state.explorer_search_results = search_code(
                        query,
                        project_id=st.session_state.project_id,
                        top_k=6,
                    )
                st.session_state.explorer_search_question = query
            except Exception as error:
                st.error(f"Search failed: {error}")

    if st.session_state.get("explorer_search_results") is not None:
        with st.expander(
            f"Search results for: {st.session_state.get('explorer_search_question', '')}",
            expanded=True,
        ):
            matches = st.session_state.explorer_search_results
            if not matches:
                st.info("No sufficiently relevant code sections were found.")
            for index, match in enumerate(matches, start=1):
                metadata = match.get("metadata", {})
                with st.expander(
                    f"{index}. {metadata.get('symbol_name', 'Code')} · "
                    f"{metadata.get('file_path', 'Unknown file')}"
                ):
                    st.caption(
                        f"{metadata.get('symbol_type', 'code')} · "
                        f"Lines {metadata.get('start_line', '?')}-"
                        f"{metadata.get('end_line', '?')}"
                    )
                    st.code(
                        match.get("source_code", ""),
                        language=metadata.get("language", "text"),
                    )

    ignored = {
        ".git",
        ".venv",
        "venv",
        "venv312",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        "node_modules",
        "devready_chroma",
        "chroma_db",
        "dist",
        "build",
    }
    file_paths = []
    for path in project_root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(project_root)
        if any(part in ignored for part in relative.parts):
            continue
        if path.name.lower().startswith(".env"):
            continue
        if path.name.lower() in {
            "credentials.json",
            "secrets.json",
            "id_rsa",
            "id_ed25519",
        } or path.suffix.lower() in {".pem", ".key"}:
            continue
        if path.suffix.lower() in {".pyc", ".pyo", ".sqlite", ".sqlite3", ".bin"}:
            continue
        file_paths.append(relative.as_posix())
    file_paths.sort()

    if not file_paths:
        st.info("No browsable source files were found.")
        return

    selected_default = st.session_state.get("explorer_selected_file")
    if selected_default not in file_paths:
        selected_default = file_paths[0]

    file_col, source_col = st.columns([0.9, 2.1], gap="large")
    with file_col:
        st.markdown("**Repository files**")
        st.caption(f"{len(file_paths)} files")
        selected_file = st.selectbox(
            "Select a file",
            file_paths,
            index=file_paths.index(selected_default),
            key="explorer_file_picker",
            label_visibility="collapsed",
        )
        st.session_state.explorer_selected_file = selected_file

        folder_names = sorted(
            {
                str(Path(item).parent)
                for item in file_paths
                if str(Path(item).parent) != "."
            }
        )
        with st.expander("Browse file tree"):
            st.code("\n".join(analysis["file_tree"]), language="text")
            for folder in folder_names:
                st.caption(f"📁 {folder}")

    with source_col:
        st.markdown(f"**{selected_file}**")
        source_path = (project_root / selected_file).resolve()
        try:
            source_path.relative_to(project_root.resolve())
            source = source_path.read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            source = "This file could not be read safely."

        suffix_languages = {
            ".py": "python",
            ".js": "javascript",
            ".jsx": "javascript",
            ".ts": "typescript",
            ".tsx": "typescript",
            ".json": "json",
            ".html": "html",
            ".css": "css",
            ".sql": "sql",
            ".toml": "toml",
            ".yaml": "yaml",
            ".yml": "yaml",
            ".md": "markdown",
            ".sh": "bash",
        }
        st.code(
            source,
            language=suffix_languages.get(Path(selected_file).suffix.lower(), "text"),
            line_numbers=True,
        )

        symbols = [
            chunk
            for chunk in st.session_state.code_chunks
            if chunk.get("file_path", "").replace("\\", "/") == selected_file
        ]
        st.markdown("**Detected symbols**")
        if symbols:
            for symbol in symbols:
                with st.expander(
                    f"{symbol.get('symbol_type', 'symbol').title()} · "
                    f"{symbol.get('symbol_name', 'unnamed')} "
                    f"(lines {symbol.get('start_line', '?')}-"
                    f"{symbol.get('end_line', '?')})"
                ):
                    if symbol.get("methods"):
                        st.caption("Methods: " + ", ".join(symbol["methods"]))
                    st.code(
                        symbol.get("source_code", ""),
                        language=symbol.get("language", "text"),
                    )
        else:
            st.caption(
                "No supported function, class or module chunks were extracted for this file."
            )

    with st.expander("Repository diagnostics and evidence"):
        st.metric("Files", analysis["total_files"])
        st.metric("Directories", analysis["total_directories"])

        tabs = st.tabs(
            [
                "Languages",
                "Dependencies",
                "Architecture",
                "Evidence profile",
                "Python analysis",
                "JavaScript analysis",
            ]
        )

        with tabs[0]:
            for item in st.session_state.languages:
                st.markdown(f"**{item['language']} · {item['file_count']} files**")
                st.caption(
                    "Analyzer available"
                    if item["analyzer_available"]
                    else "Detected only; dedicated analyzer unavailable"
                )
                with st.expander(f"Files ({item['file_count']})"):
                    for file_path in item["files"]:
                        st.write(f"- {file_path}")

        with tabs[1]:
            st.markdown("**External packages**")
            if analysis["dependencies"]:
                st.write(analysis["dependencies"])
            else:
                st.caption("No dependencies detected in supported configuration files.")
            st.divider()
            st.markdown("**Internal Python imports**")
            dependencies = st.session_state.dependencies
            if dependencies:
                for dependency in dependencies:
                    st.write(
                        f"{dependency['source']} → {dependency['target']} "
                        f"({dependency['import']})"
                    )
                st.graphviz_chart(
                    build_dependency_graph(dependencies, analysis["python_files"]),
                    use_container_width=True,
                )
            else:
                st.caption("No internal Python import relationships detected.")

        with tabs[2]:
            if architecture:
                statistics = architecture["statistics"]
                metric_cols = st.columns(3)
                metric_cols[0].metric("Graph nodes", statistics["total_nodes"])
                metric_cols[1].metric(
                    "Resolved imports", statistics["resolved_imports"]
                )
                metric_cols[2].metric(
                    "Unresolved imports", statistics["unresolved_imports"]
                )
                graph_query = st.text_input(
                    "Find a function, method or file",
                    placeholder="e.g. ask_devready, agent.py, search_code",
                    key="architecture_graph_filter",
                )
                call_graph = build_call_graph(
                    architecture,
                    filter_query=graph_query,
                )
                if call_graph:
                    if graph_query.strip():
                        st.caption(
                            "Showing matching nodes and their directly connected "
                            "relationships. Matching nodes are highlighted."
                        )
                    else:
                        st.caption(
                            "Showing the full detected call graph. Search to focus "
                            "on a particular part."
                        )
                    st.graphviz_chart(call_graph, use_container_width=True)
                elif graph_query.strip():
                    st.info(
                        "No matching connected nodes were found. Try a different "
                        "function, method or file name."
                    )
                else:
                    st.caption("No connected function or method calls were detected.")
                st.caption(
                    "Relationships are inferred from source code and do not establish "
                    "runtime execution."
                )
            else:
                st.info("Architecture analysis is unavailable.")

        with tabs[3]:
            st.markdown("**Confirmed facts**")
            for fact in profile["evidence_summary"]["confirmed_facts"]:
                st.write(f"- {fact}")
            st.markdown("**Important code symbols**")
            for item in profile["code_evidence"]:
                st.write(
                    f"{item['symbol']} · {item['type']} · {item['file']} "
                    f"(lines {item['start_line']}-{item['end_line']})"
                )
            st.markdown("**What static analysis cannot establish**")
            for unknown in profile["evidence_summary"]["unknowns"]:
                st.write(f"- {unknown}")

        with tabs[4]:
            if st.button("Analyze Python code structure"):
                with st.spinner("Analyzing Python source files…"):
                    st.session_state.code_results = analyze_project_code(
                        st.session_state.project_path
                    )
            for file_info in st.session_state.get("code_results", []):
                with st.expander(file_info["file"]):
                    st.write("**Imports**", file_info["imports"] or "None detected")
                    st.write("**Classes**")
                    for class_info in file_info["classes"]:
                        st.write(f"- {class_info['name']}")
                        for method in class_info["methods"]:
                            st.caption(
                                f"  {method['name']}() · Arguments: {method['arguments']}"
                            )
                    st.write("**Functions**")
                    for function in file_info["functions"]:
                        st.write(
                            f"- {function['name']}() · Line {function['line']} · "
                            f"Calls: {', '.join(function['calls']) or 'None detected'}"
                        )

        with tabs[5]:
            javascript_results = st.session_state.javascript_results
            if not javascript_results:
                st.caption("No JavaScript or JSX files were found.")
            for file_info in javascript_results:
                with st.expander(file_info["file_path"]):
                    st.caption(
                        "Syntax errors detected"
                        if file_info["has_syntax_errors"]
                        else "No syntax errors detected by the analyzer"
                    )
                    for label, key in [
                        ("Classes", "classes"),
                        ("Functions", "functions"),
                        ("Methods", "methods"),
                    ]:
                        st.markdown(f"**{label}**")
                        for item in file_info[key]:
                            st.write(
                                f"{item['name']} · Lines "
                                f"{item['start_line']}-{item['end_line']}"
                            )
                    st.markdown("**Imports**")
                    st.code("\n".join(file_info["imports"]), language="javascript")
                    st.markdown("**Function calls**")
                    st.write(file_info["function_calls"] or "None detected")


def render_pitch_builder():
    """Guide the user through a short, evidence-grounded pitch sequence."""
    st.markdown("### Build my pitch")
    st.caption(
        "A short guided process to explain the project clearly without "
        "inventing impact or implementation claims."
    )

    if "pitch_step" not in st.session_state:
        st.session_state.pitch_step = 1

    step = st.session_state.pitch_step
    st.progress(0.5 if step == 1 else 1.0, text=f"Step {step} of 2")

    if step == 1:
        st.markdown("#### 1 · What are you solving?")
        st.text_area(
            "Describe the problem in a few sentences",
            key="pitch_problem",
            placeholder="What is difficult today, and why does it matter?",
            height=120,
        )
        if st.button("Continue", type="primary"):
            st.session_state.pitch_step = 2
            st.rerun()

    else:
        st.markdown("#### 2 · Who needs to understand it?")
        st.text_input(
            "Who is your audience?",
            key="pitch_audience",
            placeholder="e.g. a technical interviewer, reviewer or project partner",
        )
        duration = st.selectbox(
            "How long should the explanation be?",
            ["60 seconds", "2 minutes", "3 minutes", "5 minutes"],
            index=2,
            key="pitch_duration",
        )
        back_col, build_col = st.columns([1, 2])
        with back_col:
            if st.button("Back"):
                st.session_state.pitch_step = 1
                st.rerun()
        with build_col:
            if st.button("Build my pitch", type="primary", use_container_width=True):
                try:
                    with st.spinner(
                        "Checking repository evidence and preparing your pitch…"
                    ):
                        st.session_state.pitch_result = generate_pitch(
                            project_profile=st.session_state.project_profile,
                            project_id=st.session_state.project_id,
                            problem=st.session_state.get("pitch_problem", ""),
                            audience=st.session_state.get("pitch_audience", ""),
                            impact_evidence="",
                            duration=duration,
                        )
                except Exception as error:
                    st.error(f"Could not generate the pitch: {error}")

    if st.session_state.get("pitch_result"):
        st.divider()
        st.markdown("### Your evidence-based pitch")
        st.markdown(st.session_state.pitch_result)


def render_judge_defence():
    """Present evidence-grounded defence practice as a technical interview."""
    st.markdown("### Defend my project")
    st.caption(
        "DevReady takes the role of a demanding technical interviewer. "
        "Answer clearly; your explanation will be checked against repository evidence."
    )

    if "judge_history" not in st.session_state:
        st.session_state.judge_history = []

    if "judge_answer_version" not in st.session_state:
        st.session_state.judge_answer_version = 0

    if not st.session_state.get("judge_question"):
        st.markdown("**Interview session**")
        st.write(
            "Start when you're ready. DevReady will choose a question based on "
            "the implementation it found in your codebase."
        )
        if st.button("Start technical interview", type="primary"):
            try:
                previous = [item["question"] for item in st.session_state.judge_history]
                with st.spinner("Preparing a question from your repository evidence…"):
                    st.session_state.judge_question = generate_judge_question(
                        st.session_state.project_profile,
                        st.session_state.project_id,
                        previous_questions=previous,
                    )
                st.session_state.judge_answer_version += 1
                st.session_state.judge_evaluation = None
                st.rerun()
            except Exception as error:
                st.error(f"Could not generate an interview question: {error}")
        return

    with st.chat_message("assistant"):
        st.markdown("**DevReady · Technical interviewer**")
        st.markdown(st.session_state.judge_question)

    answer = st.text_area(
        "Your answer",
        key=(
            f"judge_answer_input_{st.session_state.project_id}_"
            f"{st.session_state.judge_answer_version}"
        ),
        placeholder="Explain your reasoning as if speaking to a senior developer…",
        height=150,
    )
    action_col, next_col = st.columns([2, 1])
    with action_col:
        evaluate = st.button(
            "Evaluate my answer", type="primary", use_container_width=True
        )
    with next_col:
        next_question = st.button("Skip question", use_container_width=True)

    if next_question:
        st.session_state.judge_question = None
        st.session_state.judge_evaluation = None
        st.rerun()

    if evaluate:
        if not answer.strip():
            st.warning("Write your answer before requesting feedback.")
        else:
            try:
                with st.spinner("Checking your explanation against the codebase…"):
                    evaluation = evaluate_judge_answer(
                        st.session_state.project_profile,
                        st.session_state.project_id,
                        st.session_state.judge_question,
                        answer,
                    )
                st.session_state.judge_evaluation = evaluation
                st.session_state.judge_history.append(
                    {
                        "question": st.session_state.judge_question,
                        "answer": answer,
                    }
                )
            except Exception as error:
                st.error(f"Could not evaluate your answer: {error}")

    if st.session_state.get("judge_evaluation"):
        with st.chat_message("assistant"):
            st.markdown("**DevReady · Assessment**")
            st.markdown(st.session_state.judge_evaluation)
        if st.button("Ask me another question", type="primary"):
            st.session_state.judge_question = None
            st.session_state.judge_evaluation = None
            st.rerun()

    if st.session_state.judge_history:
        with st.expander(f"Previous answers · {len(st.session_state.judge_history)}"):
            for index, item in enumerate(st.session_state.judge_history, start=1):
                st.markdown(f"**{index}. {item['question']}**")
                st.caption(f"Your answer: {item['answer']}")


def render_agent_tool_settings():
    """Let the user enable or disable repository investigation tools."""
    tool_labels = {
        "inspect_project_structure": "Inspect project structure",
        "list_project_files": "List project files",
        "read_source_file": "Read source files",
        "find_symbol": "Find functions, classes and methods",
        "search_project_code": "Search indexed project code",
        "inspect_architecture": "Inspect architecture graph",
        "trace_file_relationships": "Trace file relationships",
        "inspect_entry_points": "Inspect application entry points",
        "inspect_project_profile": "Inspect evidence profile",
    }

    with st.expander("Agent tool permissions", expanded=False):
        st.write(
            "Choose which repository tools DevReady may use in the Ask workspace. "
            "Changes take effect when you apply them."
        )
        current = st.session_state.get("enabled_agent_tools", list(tool_labels))
        selected_labels = st.multiselect(
            "Enabled tools",
            options=list(tool_labels.values()),
            default=[tool_labels[name] for name in current if name in tool_labels],
            key="agent_tool_selection",
        )

        if st.button("Apply tool settings"):
            selected = [
                name for name, label in tool_labels.items() if label in selected_labels
            ]
            st.session_state.enabled_agent_tools = selected
            st.session_state.devready_agent = create_devready_agent(
                project_root=st.session_state.project_path,
                project_id=st.session_state.project_id,
                code_chunks=st.session_state.code_chunks,
                architecture=st.session_state.architecture,
                entry_points=st.session_state.entry_points,
                project_profile=st.session_state.project_profile,
                enabled_tools=selected,
            )
            st.success(f"Agent tools updated: {len(selected)} enabled.")
            st.rerun()


# --------------------------------------------------
# MAIN WORKSPACE
# --------------------------------------------------

WORKSPACES = [
    "Overview",
    "Ask DevReady",
    "Build My Pitch",
    "Defend My Project",
    "Codebase Explorer",
]

legacy_sections = {
    "Build my pitch": "Build My Pitch",
    "Defend my project": "Defend My Project",
    "Codebase explorer": "Codebase Explorer",
}
if st.session_state.get("workspace_section") in legacy_sections:
    st.session_state.workspace_section = legacy_sections[
        st.session_state.workspace_section
    ]

with st.sidebar:
    st.markdown("# DevReady")
    st.caption("TECHNICAL INTERVIEW & DUE DILIGENCE")
    st.divider()

    has_project = "analysis" in st.session_state
    if has_project:
        project_name = st.session_state.project_profile["project_name"]
        st.markdown("**ACTIVE PROJECT**")
        st.write(project_name)
        st.caption(
            f"{st.session_state.analysis['total_files']} files · "
            f"{st.session_state.project_profile['statistics']['language_count']} languages"
        )
        st.divider()

    selected_section = st.radio(
        "Workspace",
        WORKSPACES,
        key="workspace_section",
        label_visibility="collapsed",
        disabled=not has_project,
    )

    st.divider()
    if has_project:
        with st.expander("Project memory", expanded=False):
            st.caption(
                "Conversation history is saved separately for this uploaded project."
            )
            st.write(
                f"{count_project_messages(st.session_state.project_id)} saved messages"
            )
            confirm_sidebar_clear = st.checkbox(
                "Clear all project conversations",
                key=f"sidebar_confirm_clear_memory_{st.session_state.project_id}",
            )
            if st.button(
                "Clear project memory",
                disabled=not confirm_sidebar_clear,
                use_container_width=True,
            ):
                clear_project_memory(st.session_state.project_id)
                new_id = create_conversation(st.session_state.project_id)
                st.session_state.active_conversation_id = new_id
                st.session_state.devready_chat_history = []
                st.rerun()

        if selected_section == "Ask DevReady":
            render_agent_tool_settings()

        with st.expander("Project settings", expanded=False):
            replacement_file = st.file_uploader(
                "Upload a different project",
                type=["zip"],
                key="sidebar_replacement_project",
            )
            if replacement_file is not None and st.button(
                "Analyze new project", type="primary", use_container_width=True
            ):
                try:
                    with st.spinner("Preparing the new project workspace…"):
                        analyze_uploaded_project(replacement_file)
                    st.rerun()
                except Exception as error:
                    st.error(f"Could not analyze the project: {error}")

    else:
        st.caption("Upload a repository ZIP to open the workspace.")

st.title("DevReady")
st.caption("Know your code. Defend your decisions.")
st.markdown("An AI technical interviewer and codebase due diligence workspace.")

if "analysis" not in st.session_state:
    with st.container(border=True):
        st.markdown("### Prepare for a serious technical review")
        st.write(
            "Upload a source-code repository. DevReady will inspect its structure, "
            "prepare evidence, and help you practise explaining and defending "
            "the implementation."
        )
        uploaded_file = st.file_uploader(
            "Project ZIP file",
            type=["zip"],
            help="Upload the source-code repository you want DevReady to inspect.",
            key="initial_project_upload",
        )
        st.caption(
            "When you use AI features, relevant project evidence and your prompts "
            "are sent to the configured model provider."
        )
        if uploaded_file is not None and st.button(
            "Analyze project", type="primary", use_container_width=True
        ):
            try:
                with st.spinner(
                    "Mapping files, analysing code and preparing your workspace…"
                ):
                    analyze_uploaded_project(uploaded_file)
                st.success("Your project workspace is ready.")
                st.rerun()
            except Exception as error:
                st.error(f"Could not analyze the project: {error}")
else:
    st.markdown(f"## {st.session_state.project_profile['project_name']}")
    if selected_section == "Overview":
        render_overview()
    elif selected_section == "Ask DevReady":
        render_chat()
    elif selected_section == "Build My Pitch":
        render_pitch_builder()
    elif selected_section == "Defend My Project":
        render_judge_defence()
    elif selected_section == "Codebase Explorer":
        render_technical_details()
