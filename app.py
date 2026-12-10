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
    page_icon="🧠",
    layout="wide",
)

st.markdown(
    """
    <style>
    :root {
        --devready-bg: #151513;
        --devready-panel: #201f1c;
        --devready-border: #393630;
        --devready-text: #eee9df;
        --devready-muted: #aaa398;
        --devready-accent: #c8754d;
    }
    .stApp { background: var(--devready-bg); }
    .block-container {
        max-width: 1380px;
        padding-top: 1.7rem;
        padding-bottom: 3rem;
    }
    h1, h2, h3 { letter-spacing: -0.035em; }
    h1 { color: var(--devready-text); }
    [data-testid="stMetric"] {
        background: var(--devready-panel);
        border: 1px solid var(--devready-border);
        border-radius: 12px;
        padding: 14px 16px;
    }
    [data-testid="stMetricLabel"] { color: var(--devready-muted); }
    [data-testid="stMetricValue"] { color: var(--devready-text); }
    div[data-testid="stVerticalBlockBorderWrapper"] {
        border-color: var(--devready-border);
        border-radius: 12px;
    }
    div.stButton > button {
        border-radius: 9px;
        border-color: var(--devready-border);
        min-height: 2.55rem;
        transition: border-color 120ms ease, background 120ms ease;
    }
    div.stButton > button[kind="primary"] {
        background: var(--devready-accent);
        border-color: var(--devready-accent);
        color: #171411;
        font-weight: 650;
    }
    div.stButton > button:hover { border-color: var(--devready-accent); }
    [data-testid="stExpander"] {
        border-color: var(--devready-border);
        border-radius: 10px;
    }
    [data-testid="stCaptionContainer"] p { color: var(--devready-muted); }
    div[role="radiogroup"] { gap: 0.45rem; flex-wrap: wrap; }
    div[role="radiogroup"] label {
        background: var(--devready-panel);
        border: 1px solid var(--devready-border);
        border-radius: 9px;
        padding: 0.45rem 0.8rem;
    }
    div[role="radiogroup"] label:has(input:checked) {
        border-color: var(--devready-accent);
        background: #30251f;
    }
    @media (max-width: 800px) {
        .block-container { padding-left: 1rem; padding-right: 1rem; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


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


def build_call_graph(architecture):
    """Build a Graphviz diagram of detected function and method calls."""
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

    st.session_state.devready_chat_history = load_recent_messages(
        st.session_state.project_id,
        limit=40,
    )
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
    st.markdown("### What would you like to do next?")
    next_cols = st.columns(3)
    actions = [
        ("Ask about the code", "Ask DevReady"),
        ("Prepare a project pitch", "Build my pitch"),
        ("Practise reviewer questions", "Defend my project"),
    ]
    for column, (label, section) in zip(next_cols, actions):
        with column:
            if st.button(label, use_container_width=True):
                st.session_state.workspace_section = section
                st.rerun()

def render_chat():
    """Display the repository-aware DevReady conversation."""

    st.subheader("Ask DevReady")

    st.write(
        "Ask questions about your project. DevReady can inspect files, "
        "look up symbols, trace recorded relationships and gather evidence "
        "before explaining its findings."
    )

    history = st.session_state.devready_chat_history

    if st.button("Clear conversation and project memory", key="clear_devready_chat"):
        clear_project_memory(st.session_state.project_id)
        st.session_state.devready_chat_history = []
        st.rerun()

    memory_caption = st.empty()
    for message in history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    prompt = st.chat_input(
        "Ask about your project, code or architecture...",
        key="devready_chat_input",
    )

    if prompt:
        previous_history = history[-20:].copy()

        history.append(
            {
                "role": "user",
                "content": prompt,
            }
        )
        save_message(st.session_state.project_id, "user", prompt)

        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"), st.spinner("Investigating your project..."):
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
                st.markdown(response)
                history.append({"role": "assistant", "content": response})
                save_message(st.session_state.project_id, "assistant", response)

    memory_count = count_project_messages(st.session_state.project_id)
    memory_caption.caption(
        f"SQLite project memory: {memory_count} saved messages. "
        "Recent conversation context is restored when you upload the same ZIP again."
    )


def render_technical_details():
    """Keep the detailed repository evidence available without crowding the overview."""

    analysis = st.session_state.analysis
    profile = st.session_state.project_profile
    architecture = st.session_state.architecture

    st.subheader("Codebase explorer")

    st.write(
        "Explore the evidence extracted from your repository. "
        "These are static analysis results, not proof of runtime behaviour."
    )

    with st.expander("Repository map — folders and files"):
        st.write(
            f"**{analysis['total_files']} files** across "
            f"**{analysis['total_directories']} directories**."
        )
        st.code("\n".join(analysis["file_tree"]), language="text")

    with st.expander("Language support — detected vs analysed"):
        for item in st.session_state.languages:
            st.markdown(f"**{item['language']} — {item['file_count']} files**")

            if item["analyzer_available"]:
                st.caption("A code analyzer is available for this language.")
            else:
                st.caption(
                    "The language was detected, but a dedicated code analyzer "
                    "is not currently available."
                )

            for file_path in item["files"]:
                st.write(f"- `{file_path}`")

    with st.expander("External packages — libraries used"):
        if analysis["dependencies"]:
            for dependency in analysis["dependencies"]:
                st.write(f"- {dependency}")
        else:
            st.info("No dependencies were detected in supported configuration files.")

    with st.expander("Python imports — file-to-file dependencies"):
        dependencies = st.session_state.dependencies

        if dependencies:
            for dependency in dependencies:
                st.write(f"**{dependency['source']}** → **{dependency['target']}**")
                st.caption(f"Imported as: {dependency['import']}")

            st.markdown("**Python import map**")
            graph = build_dependency_graph(
                dependencies,
                analysis["python_files"],
            )
            st.graphviz_chart(graph, use_container_width=True)
        else:
            st.info("No internal Python import relationships were detected.")

    with st.expander("Architecture map — module relationships"):
        if architecture:
            statistics = architecture["statistics"]

            col1, col2, col3 = st.columns(3)
            col1.metric("Graph nodes", statistics["total_nodes"])
            col2.metric("Resolved imports", statistics["resolved_imports"])
            col3.metric("Unresolved imports", statistics["unresolved_imports"])

            import_edges = [
                edge
                for edge in architecture["edges"]
                if edge["relationship"] == "imports" and edge["target"] is not None
            ]

            st.markdown("**Resolved file relationships**")

            if import_edges:
                for edge in import_edges:
                    source = edge["source"].removeprefix("file:")
                    target = edge["target"].removeprefix("file:")
                    st.write(f"**{source}** → **{target}**")

                    evidence = edge.get("evidence", {})
                    details = []

                    if evidence.get("line") is not None:
                        details.append(f"Line {evidence['line']}")

                    if evidence.get("statement"):
                        details.append(evidence["statement"])

                    if details:
                        st.caption(" · ".join(details))
            else:
                st.info("No resolved file-to-file imports were found.")

            unresolved = [
                edge
                for edge in architecture["edges"]
                if edge["relationship"] == "imports" and edge["target"] is None
            ]

            with st.expander(f"Unresolved relationships ({len(unresolved)})"):
                if unresolved:
                    for edge in unresolved:
                        source = edge["source"].removeprefix("file:")
                        evidence = edge.get("evidence", {})

                        st.warning(f"Unresolved relationship in {source}")

                        if evidence.get("statement"):
                            st.code(evidence["statement"])

                        if evidence.get("line") is not None:
                            st.caption(f"Line {evidence['line']}")
                else:
                    st.success("No unresolved relationships.")

            st.divider()
            st.markdown("**Code flow — detected function and method calls**")

            call_col1, call_col2, call_col3 = st.columns(3)

            call_col1.metric(
                "Detected calls",
                statistics.get("total_calls", 0),
            )
            call_col2.metric(
                "Resolved calls",
                statistics.get("resolved_calls", 0),
            )
            call_col3.metric(
                "Ambiguous calls",
                statistics.get("ambiguous_calls", 0),
            )

            call_graph = build_call_graph(architecture)

            if call_graph:
                st.graphviz_chart(
                    call_graph,
                    use_container_width=True,
                )

                st.caption(
                    "Solid orange edges represent statically matched calls. "
                    "Dashed amber edges represent ambiguous matches. "
                    "These relationships are inferred from source code, "
                    "not observed at runtime."
                )
            else:
                st.info(
                    "No calls between extracted functions methods or module-level "
                    "code could be connected to local definitions."
                )

        else:
            st.info("Architecture analysis is not available.")

    with st.expander("JavaScript analysis — symbols and imports"):
        javascript_results = st.session_state.javascript_results

        if javascript_results:
            for file_info in javascript_results:
                with st.expander(file_info["file_path"]):
                    st.write(
                        "**Syntax errors:**",
                        "Detected"
                        if file_info["has_syntax_errors"]
                        else "None detected",
                    )

                    for section, key in [
                        ("Classes", "classes"),
                        ("Functions", "functions"),
                        ("Methods", "methods"),
                    ]:
                        st.markdown(f"**{section}**")

                        if file_info[key]:
                            for item in file_info[key]:
                                st.write(
                                    f"- `{item['name']}` "
                                    f"(Lines {item['start_line']}-"
                                    f"{item['end_line']})"
                                )
                        else:
                            st.caption(f"No {section.lower()} detected.")

                    st.markdown("**Imports**")
                    st.code(
                        "\n".join(file_info["imports"])
                        if file_info["imports"]
                        else "No imports detected.",
                        language="javascript",
                    )

                    st.markdown("**Function calls**")
                    st.write(
                        file_info["function_calls"] or "No function calls detected."
                    )
        else:
            st.info("No JavaScript or JSX files were found.")

    with st.expander("Python analysis — classes, functions and imports"):
        if st.button("Analyze Python code structure"):
            with st.spinner("Analyzing Python source files..."):
                st.session_state.code_results = analyze_project_code(
                    st.session_state.project_path
                )

        code_results = st.session_state.get("code_results")

        if code_results is not None:
            for file_info in code_results:
                with st.expander(file_info["file"]):
                    st.markdown("**Imports**")
                    st.write(file_info["imports"] or "No imports detected.")

                    st.markdown("**Classes**")
                    if file_info["classes"]:
                        for class_info in file_info["classes"]:
                            st.write(f"Class: `{class_info['name']}`")

                            for method in class_info["methods"]:
                                st.write(
                                    f"- `{method['name']}()` "
                                    f"Arguments: {method['arguments']}"
                                )
                    else:
                        st.caption("No classes detected.")

                    st.markdown("**Functions**")
                    if file_info["functions"]:
                        for function in file_info["functions"]:
                            st.write(
                                f"- `{function['name']}()` "
                                f"Arguments: {function['arguments']}"
                            )
                            st.caption(
                                f"Line {function['line']} · "
                                f"Calls: {', '.join(function['calls']) or 'None detected'}"
                            )
                    else:
                        st.caption("No standalone functions detected.")

    with st.expander("Indexed code sections — extracted source"):
        code_chunks = st.session_state.code_chunks
        st.metric("Extracted sections", len(code_chunks))

        for chunk in code_chunks:
            with st.expander(f"{chunk['file_path']} — {chunk['symbol_name']}"):
                st.caption(
                    f"Type: {chunk['symbol_type']} · "
                    f"Lines: {chunk['start_line']}-{chunk['end_line']}"
                )

                if chunk.get("methods"):
                    st.write("**Methods:**", ", ".join(chunk["methods"]))

                st.code(
                    chunk["source_code"],
                    language=chunk.get("language", "text"),
                )

    with st.expander("Project evidence — confirmed facts and unknowns"):
        st.markdown("**Confirmed facts**")

        for fact in profile["evidence_summary"]["confirmed_facts"]:
            st.write(f"- {fact}")

        st.markdown("**Important code symbols**")

        if profile["code_evidence"]:
            for item in profile["code_evidence"]:
                st.write(f"**{item['symbol']}** ({item['type']})")
                st.caption(
                    f"{item['file']} · Lines {item['start_line']}-{item['end_line']}"
                )
        else:
            st.info("No supported code symbols were extracted.")

        st.markdown("**What static analysis cannot establish**")

        for unknown in profile["evidence_summary"]["unknowns"]:
            st.write(f"- {unknown}")

    with st.expander("Search code — semantic and keyword retrieval"):
        st.write(
            "Build a ChromaDB index to search extracted code using "
            "semantic similarity and keyword matching."
        )

        if st.button("Build searchable code index", type="primary"):
            try:
                with st.spinner("Creating embeddings and storing code in ChromaDB..."):
                    indexed_count = build_code_index(
                        st.session_state.code_chunks,
                        st.session_state.project_id,
                    )

                st.session_state.index_count = indexed_count
                st.session_state.pop("search_results", None)

                st.success(f"Indexed {indexed_count} code sections.")

            except Exception as error:
                st.error(f"Could not build the code index: {error}")

        if "index_count" in st.session_state:
            st.metric(
                "Indexed code sections",
                st.session_state.index_count,
            )

            question = st.text_input(
                "Search your code",
                placeholder="Where is prompt injection handled?",
                key="semantic_search_question",
            )

            if st.button("Search code"):
                if not question.strip():
                    st.warning("Enter a search question first.")
                else:
                    try:
                        with st.spinner("Searching your code..."):
                            matches = search_code(
                                question,
                                project_id=st.session_state.project_id,
                                top_k=5,
                            )

                        st.session_state.search_results = matches
                        st.session_state.last_search_question = question

                    except Exception as error:
                        st.error(f"Search failed: {error}")

        if "search_results" in st.session_state:
            st.markdown("**Search results**")
            st.caption(f"Question: {st.session_state.get('last_search_question', '')}")

            matches = st.session_state.search_results

            if matches:
                for index, match in enumerate(matches, start=1):
                    metadata = match["metadata"]

                    with st.expander(
                        f"{index}. {metadata['symbol_name']} — {metadata['file_path']}"
                    ):
                        st.caption(
                            f"Type: {metadata['symbol_type']} · "
                            f"Lines: {metadata['start_line']}-"
                            f"{metadata['end_line']}"
                        )

                        distance = match.get("distance")
                        if distance is not None:
                            st.caption(f"Semantic distance: {distance:.4f}")

                        st.code(
                            match["source_code"],
                            language=metadata.get("language", "text"),
                        )
            else:
                st.info("No sufficiently relevant code sections were found.")


def render_pitch_builder():
    """Generate a pitch grounded in repository evidence and user-supplied context."""
    st.subheader("Build my pitch")
    st.write(
        "Turn verified implementation details into a clear explanation of your project. "
        "Prepare for a project review, demo, interview or hackathon presentation. "
        "DevReady separates repository evidence from claims you still need to verify."
    )

    with st.form("pitch_builder_form"):
        problem = st.text_area(
            "What problem are you trying to solve?",
            placeholder="What challenge does your project address, and who experiences it?",
        )
        audience = st.text_input(
            "Who is the intended audience or beneficiary?",
            placeholder="For example: students, developers, project reviewers or potential collaborators",
        )
        impact_evidence = st.text_area(
            "What evidence of impact do you have?",
            placeholder=(
                "Share user feedback, pilot results, measured outcomes, "
                "or explain what is still unverified."
            ),
        )
        duration = st.selectbox(
            "Pitch duration",
            ["60 seconds", "2 minutes", "3 minutes", "5 minutes"],
            index=2,
        )
        submitted = st.form_submit_button("Build evidence-based pitch", type="primary")

    if submitted:
        try:
            with st.spinner("Checking repository evidence and preparing your pitch..."):
                st.session_state.pitch_result = generate_pitch(
                    project_profile=st.session_state.project_profile,
                    project_id=st.session_state.project_id,
                    problem=problem,
                    audience=audience,
                    impact_evidence=impact_evidence,
                    duration=duration,
                )
        except Exception as error:
            st.error(f"Could not generate the pitch: {error}")

    if st.session_state.get("pitch_result"):
        st.markdown("### Your pitch")
        st.markdown(st.session_state.pitch_result)


def render_judge_defence():
    """Run a repository-grounded judge practice session."""
    st.subheader("Defend my project")
    st.write(
        "Practise answering difficult reviewer questions. Your answers are "
        "evaluated against the uploaded repository, not confidence or buzzwords."
    )

    if "judge_history" not in st.session_state:
        st.session_state.judge_history = []

    if st.button("Generate a judge question", type="primary"):
        st.session_state["judge_answer_input"] = ""
        try:
            previous = [item["question"] for item in st.session_state.judge_history]
            with st.spinner("Finding a useful question from your project evidence..."):
                question = generate_judge_question(
                    st.session_state.project_profile,
                    st.session_state.project_id,
                    previous_questions=previous,
                )
            st.session_state.judge_question = question
            st.session_state.judge_evaluation = None
        except Exception as error:
            st.error(f"Could not generate a judge question: {error}")

    question = st.session_state.get("judge_question")
    if question:
        st.markdown("### Judge question")
        st.info(question)
        answer = st.text_area(
            "Your answer",
            key="judge_answer_input",
            placeholder="Answer as if you were explaining this to a judge.",
        )

        if st.button("Evaluate my answer"):
            if not answer.strip():
                st.warning("Write your answer before requesting feedback.")
            else:
                try:
                    with st.spinner(
                        "Comparing your answer with repository evidence..."
                    ):
                        evaluation = evaluate_judge_answer(
                            st.session_state.project_profile,
                            st.session_state.project_id,
                            question,
                            answer,
                        )
                    st.session_state.judge_evaluation = evaluation
                    st.session_state.judge_history.append(
                        {"question": question, "answer": answer}
                    )
                except Exception as error:
                    st.error(f"Could not evaluate your answer: {error}")

    if st.session_state.get("judge_evaluation"):
        st.markdown("### Defence feedback")
        st.markdown(st.session_state.judge_evaluation)

    if st.session_state.judge_history:
        with st.expander("Previous practice questions"):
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
# MAIN PAGE
# --------------------------------------------------


st.title("DevReady")
st.caption("Understand your code. Own your decisions. Defend your work.")
st.markdown(
    "A workspace to understand the software you build or maintain, explain how it works, "
    "and practise defending your decisions."
)

if "analysis" not in st.session_state:
    with st.container(border=True):
        st.markdown("### Start with your project")
        st.write(
            "Upload a ZIP of your source-code repository. DevReady will map "
            "the project and prepare it for investigation."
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
                    "Mapping files, analysing code and preparing your workspace..."
                ):
                    analyze_uploaded_project(uploaded_file)
                st.success("Your project workspace is ready.")
                st.rerun()
            except Exception as error:
                st.error(f"Could not analyze the project: {error}")
else:
    with st.expander("Upload a different project"):
        replacement_file = st.file_uploader(
            "Choose another project ZIP",
            type=["zip"],
            key="replacement_project_upload",
        )
        if replacement_file is not None and st.button(
            "Analyze new project", type="primary"
        ):
            try:
                with st.spinner("Preparing the new project workspace..."):
                    analyze_uploaded_project(replacement_file)
                st.success("The new project workspace is ready.")
                st.rerun()
            except Exception as error:
                st.error(f"Could not analyze the project: {error}")


# --------------------------------------------------
# PROJECT WORKSPACE
# --------------------------------------------------


if "analysis" not in st.session_state:
    st.info(
        "Upload a project ZIP file and select **Analyze project** "
        "to open your DevReady workspace."
    )
else:
    project_name = st.session_state.project_profile["project_name"]

    st.divider()

    st.markdown(f"### {project_name}")
    st.caption("Your project workspace")

    selected_section = st.radio(
        "Workspace",
        [
            "Overview",
            "Ask DevReady",
            "Build my pitch",
            "Defend my project",
            "Codebase explorer",
        ],
        horizontal=True,
        label_visibility="collapsed",
        key="workspace_section",
    )

    st.divider()

    if selected_section == "Overview":
        render_overview()

    elif selected_section == "Ask DevReady":
        render_agent_tool_settings()
        render_chat()

    elif selected_section == "Build my pitch":
        render_pitch_builder()

    elif selected_section == "Defend my project":
        render_judge_defence()

    elif selected_section == "Codebase explorer":
        render_technical_details()
