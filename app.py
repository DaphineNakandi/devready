import json
import uuid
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


# --------------------------------------------------
# DEPENDENCY GRAPH
# --------------------------------------------------


def build_dependency_graph(dependencies, python_files):
    """Build a graph containing every Python file and its dependencies."""

    def normalize_path(path):
        return str(path).replace("\\", "/").lstrip("./")

    files = {normalize_path(file_path) for file_path in python_files}

    def resolve_dependency_path(dependency_path):
        dependency_path = normalize_path(dependency_path)

        matches = [
            file_path
            for file_path in files
            if (
                file_path == dependency_path
                or file_path.endswith("/" + dependency_path)
            )
        ]

        if matches:
            return min(matches, key=len)

        return dependency_path

    edges = []

    for dependency in dependencies:
        source = resolve_dependency_path(dependency["source"])
        target = resolve_dependency_path(dependency["target"])

        edges.append((source, target))

    connected_files = set()

    for source, target in edges:
        connected_files.add(source)
        connected_files.add(target)

    graph = [
        "digraph dependencies {",
        'rankdir="LR";',
        'node [shape=box, style="rounded,filled", color="#526579", fontname="Arial"];',
        'edge [color="#64748B", arrowsize=0.8];',
        'bgcolor="transparent";',
    ]

    filename_counts = {}

    for file_path in files:
        filename = file_path.split("/")[-1]
        filename_counts[filename] = filename_counts.get(filename, 0) + 1

    for file_path in sorted(files):
        filename = file_path.split("/")[-1]

        if filename_counts[filename] > 1:
            label = file_path
        else:
            label = filename

        if file_path in connected_files:
            fill_color = "#E8EEF4"
        else:
            fill_color = "#F5E9D2"

        graph.append(
            f"{json.dumps(file_path)} "
            f"[label={json.dumps(label)}, fillcolor={json.dumps(fill_color)}];"
        )

    for source, target in edges:
        graph.append(f"{json.dumps(source)} -> {json.dumps(target)};")

    graph.append("}")

    return "\n".join(graph)


# --------------------------------------------------
# PAGE INTRODUCTION
# --------------------------------------------------

st.title("DevReady")

st.caption("Understand your code. Own your decisions. Defend your work.")

st.markdown("Upload your project and start exploring how it works.")


# --------------------------------------------------
# PROJECT UPLOAD AND ANALYSIS
# --------------------------------------------------

uploaded_file = st.file_uploader(
    "Upload your project",
    type=["zip"],
)

if uploaded_file is not None:
    if st.button("Analyze project", type="primary"):
        try:
            with st.spinner("Inspecting your repository..."):
                temp_directory, project_path = extract_project(uploaded_file)
                st.session_state.project_id = uuid.uuid4().hex

                previous = st.session_state.get("project_temp")

                if previous:
                    previous.cleanup()

                st.session_state.project_temp = temp_directory
                st.session_state.project_path = str(project_path)

                # Clear results belonging to the previous project.
                for key in [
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
                ]:
                    st.session_state.pop(key, None)

                # Analyze repository dependencies.
                dependencies = analyze_dependencies(project_path)
                st.session_state.dependencies = dependencies

                # Analyze repository structure.
                analysis = analyze_repository(project_path)
                st.session_state.analysis = analysis

                # Detect programming and markup languages.
                languages = detect_languages(project_path)
                st.session_state.languages = languages

                # Analyze JavaScript and JSX files.
                javascript_results = analyze_javascript_project(project_path)
                st.session_state.javascript_results = javascript_results

                # Identify likely application entry points.
                entry_points = analyze_entry_points(project_path)
                st.session_state.entry_points = entry_points

                # Extract source code for project understanding and search
                code_chunks = extract_project_code(project_path)
                st.session_state.code_chunks = code_chunks

                # Resolve JavaScript and JSX file relationships.
                javascript_relationships = resolve_javascript_imports(
                    project_path,
                    javascript_results,
                )
                st.session_state.javascript_relationships = javascript_relationships

                # Build the combined repository architecture graph.
                architecture = build_architecture(
                    internal_dependencies=dependencies,
                    javascript_relationships=javascript_relationships,
                    code_chunks=code_chunks,
                )
                st.session_state.architecture = architecture

                # Build the structured project evidence profile
                project_profile = build_project_profile(
                    project_path=project_path,
                    repository_analysis=analysis,
                    languages=languages,
                    internal_dependencies=dependencies,
                    entry_points=entry_points,
                    code_chunks=code_chunks,
                    project_name=Path(uploaded_file.name).stem,
                )
                st.session_state.project_profile = project_profile

                # Create a repository-aware agent for this uploaded project.
                st.session_state.devready_agent = create_devready_agent(
                    project_root=project_path,
                    project_id=st.session_state.project_id,
                    code_chunks=code_chunks,
                    architecture=architecture,
                    entry_points=entry_points,
                    project_profile=project_profile,
                )

                st.session_state.devready_chat_history = []

            st.success("Project successfully analyzed!")

        except Exception as error:
            st.error(f"Could not analyze project: {error}")


# --------------------------------------------------
# PROJECT RESULTS
# --------------------------------------------------

if "analysis" in st.session_state:
    analysis = st.session_state.analysis

    # --------------------------------------------------
    # PROJECT EVIDENCE PROFILE
    # --------------------------------------------------

    st.divider()
    st.subheader("Project Evidence Profile")

    st.markdown(
        "A structured overview of your project, "
        "built from evidence found in its repository."
    )

    profile = st.session_state.get("project_profile")

    if profile:
        stats = profile["statistics"]

        col1, col2, col3, col4, col5 = st.columns(5)

        col1.metric("Languages", stats["language_count"])
        col2.metric("Dependencies", stats["dependency_count"])
        col3.metric("Entry points", stats["entry_point_count"])
        col4.metric("Relationships", stats["internal_relationship_count"])
        col5.metric("Code symbols", stats["code_symbol_count"])

        st.write("**Project identity:**", profile["project_name"])

        with st.expander("Confirmed repository evidence"):
            for fact in profile["evidence_summary"]["confirmed_facts"]:
                st.write(f"- {fact}")

        with st.expander("Detected architecture"):
            if profile["architecture"]:
                for relationship in profile["architecture"]:
                    st.write(
                        f"**{relationship['source']}** → **{relationship['target']}**"
                    )

                    st.caption(f"Import: {relationship['import']}")

            else:
                st.info("No internal Python import relationships detected.")

        with st.expander("Important code symbols"):
            if profile["code_evidence"]:
                for item in profile["code_evidence"]:
                    st.write(f"**{item['symbol']}** ({item['type']})")

                    st.caption(
                        f"{item['file']} · "
                        f"Lines {item['start_line']}-{item['end_line']}"
                    )

            else:
                st.info("No supported code symbols were extracted.")

        with st.expander("What repository analysis cannot establish"):
            for unknown in profile["evidence_summary"]["unknowns"]:
                st.write(f"- {unknown}")

    # --------------------------------------------------
    # PROJECT OVERVIEW
    # --------------------------------------------------

    st.divider()
    st.subheader("Your project overview")

    col1, col2, col3 = st.columns(3)

    col1.metric("Total files", analysis["total_files"])
    col2.metric("Directories", analysis["total_directories"])
    col3.metric("Python files", len(analysis["python_files"]))

    st.subheader("Project structure")

    st.code(
        "\n".join(analysis["file_tree"]),
        language="text",
    )

    # --------------------------------------------------
    # REPOSITORY DEPENDENCIES
    # --------------------------------------------------

    st.divider()
    st.subheader("Repository Dependencies")

    dependencies = st.session_state.get("dependencies", [])

    if dependencies:
        st.write(f"Found {len(dependencies)} internal dependencies.")

        st.markdown("**Dependency relationships**")

        for dependency in dependencies:
            st.write(f"**{dependency['source']}** → **{dependency['target']}**")

            st.caption(f"Imported as: {dependency['import']}")

        st.markdown("**Visual dependency graph**")

        graph = build_dependency_graph(dependencies, analysis["python_files"])

        st.graphviz_chart(graph, use_container_width=True)

    else:
        st.info("No internal Python dependencies detected.")

    # --------------------------------------------------
    # ARCHITECTURE OVERVIEW
    # --------------------------------------------------

    st.divider()
    st.subheader("Architecture Overview")

    architecture = st.session_state.get("architecture")

    if architecture:
        statistics = architecture["statistics"]
        nodes = architecture["nodes"]
        edges = architecture["edges"]

        symbol_nodes = [node for node in nodes if node["type"] != "file"]

        col1, col2, col3, col4 = st.columns(4)

        col1.metric("Graph nodes", statistics["total_nodes"])
        col2.metric("Code symbols", len(symbol_nodes))
        col3.metric(
            "Resolved imports",
            statistics["resolved_imports"],
        )
        col4.metric(
            "Unresolved imports",
            statistics["unresolved_imports"],
        )

        # Show confirmed file-to-file relationships.
        import_edges = [
            edge
            for edge in edges
            if edge["relationship"] == "imports" and edge["target"] is not None
        ]

        st.markdown("**Resolved file relationships**")

        if import_edges:
            for edge in import_edges:
                source = edge["source"].replace("file:", "", 1)
                target = edge["target"].replace("file:", "", 1)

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

        # Show imports that could not be resolved.
        unresolved_edges = [edge for edge in edges if edge["target"] is None]

        with st.expander(f"Unresolved relationships ({len(unresolved_edges)})"):
            if unresolved_edges:
                for edge in unresolved_edges:
                    source = edge["source"].replace("file:", "", 1)
                    evidence = edge.get("evidence", {})

                    st.warning(f"Unresolved import in {source}")

                    if evidence.get("statement"):
                        st.code(evidence["statement"], language="javascript")

                    if evidence.get("line") is not None:
                        st.caption(f"Line {evidence['line']}")

            else:
                st.success("No unresolved relationships.")

        # Show which files contain extracted symbols.
        with st.expander("Code symbols in the architecture"):
            if symbol_nodes:
                for node in symbol_nodes:
                    st.write(
                        f"**{node['name']}** ({node['type']}) — {node['file_path']}"
                    )
            else:
                st.info("No code symbols were extracted.")

    else:
        st.info("Architecture analysis is not available.")

    # --------------------------------------------------
    # DETECTED DEPENDENCIES
    # --------------------------------------------------

    st.subheader("Detected dependencies")

    if analysis["dependencies"]:
        for dependency in analysis["dependencies"]:
            st.write(f"- {dependency}")

    else:
        st.info("No dependencies were detected in the supported configuration files.")

    # --------------------------------------------------
    # PYTHON SOURCE FILES
    # --------------------------------------------------

    st.subheader("Python source files")

    for filename in analysis["python_files"]:
        st.write(f"- {filename}")

    # --------------------------------------------------
    # DETECTED LANGUAGES
    # --------------------------------------------------

    st.divider()
    st.subheader("Languages Detected")

    languages = st.session_state.get("languages", [])

    if languages:
        for item in languages:
            with st.expander(f"{item['language']} — {item['file_count']} files"):
                if item["analyzer_available"]:
                    st.success("Code analyzer available")
                else:
                    st.info("Language detected. Code analyzer not yet available.")

                st.write("**Files found:**")

                for file in item["files"]:
                    st.code(file, language="text")

    else:
        st.info("No supported source files were detected.")

    # --------------------------------------------------
    # JAVASCRIPT AND JSX CODE ANALYSIS
    # --------------------------------------------------

    st.divider()
    st.subheader("JavaScript and JSX Code Analysis")

    javascript_results = st.session_state.get("javascript_results", [])

    if javascript_results:
        st.write(f"Analyzed {len(javascript_results)} JavaScript/JSX files.")

        for file_info in javascript_results:
            with st.expander(file_info["file_path"]):
                st.write(
                    "**Syntax errors:**",
                    "Detected" if file_info["has_syntax_errors"] else "None detected",
                )

                st.write("**Classes**")

                if file_info["classes"]:
                    for class_info in file_info["classes"]:
                        st.write(
                            f"- `{class_info['name']}` "
                            f"(Lines {class_info['start_line']}-"
                            f"{class_info['end_line']})"
                        )

                else:
                    st.write("No classes detected.")

                st.write("**Functions**")

                if file_info["functions"]:
                    for function in file_info["functions"]:
                        st.write(
                            f"- `{function['name']}` "
                            f"(Lines {function['start_line']}-"
                            f"{function['end_line']})"
                        )

                else:
                    st.write("No standalone functions detected.")

                st.write("**Methods**")

                if file_info["methods"]:
                    for method in file_info["methods"]:
                        st.write(
                            f"- `{method['name']}` "
                            f"(Lines {method['start_line']}-"
                            f"{method['end_line']})"
                        )

                else:
                    st.write("No methods detected.")

                st.write("**Imports**")

                st.code(
                    "\n".join(file_info["imports"])
                    if file_info["imports"]
                    else "No imports detected.",
                    language="javascript",
                )

                st.write("**Function calls**")

                st.write(file_info["function_calls"] or "No function calls detected.")

    else:
        st.info("No JavaScript or JSX files were found in this project.")

    # --------------------------------------------------
    # GUIDED CODEBASE EXPLORATION
    # --------------------------------------------------

    st.divider()
    st.subheader("Guided Codebase Exploration")

    st.markdown(
        "Discover where execution may begin in your project "
        "and identify important starting points."
    )

    if "entry_points" in st.session_state:
        entry_points = st.session_state.entry_points

        if entry_points:
            st.write(f"Found {len(entry_points)} possible entry points.")

            for entry in entry_points:
                with st.expander(entry["file"]):
                    st.write(f"**Type:** {entry['type']}")

                    st.write(f"**Confidence:** {entry['confidence']}")

                    st.write("**Why it was identified:**")

                    for reason in entry["reasons"]:
                        st.write(f"- {reason}")

        else:
            st.info("No likely entry points were detected.")

    # --------------------------------------------------
    # PYTHON CODE INTELLIGENCE
    # --------------------------------------------------

    st.divider()
    st.subheader("Code intelligence")

    st.markdown(
        "Explore the functions, classes, imports and methods "
        "detected in your Python project."
    )

    if st.button("Analyze code structure"):
        with st.spinner("Understanding your Python code..."):
            code_results = analyze_project_code(st.session_state.project_path)

            st.session_state.code_results = code_results

    if "code_results" in st.session_state:
        for file_info in st.session_state.code_results:
            with st.expander(file_info["file"]):
                st.write("**Imports**")

                st.write(file_info["imports"] or "No imports detected.")

                st.write("**Classes**")

                if file_info["classes"]:
                    for class_info in file_info["classes"]:
                        st.write(f"Class: `{class_info['name']}`")

                        for method in class_info["methods"]:
                            st.write(
                                f"- `{method['name']}()` "
                                f"Arguments: {method['arguments']}"
                            )

                else:
                    st.write("No classes detected.")

                st.write("**Functions**")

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
                    st.write("No standalone functions detected.")

    # --------------------------------------------------
    # SOURCE CODE EXTRACTION
    # --------------------------------------------------

    st.divider()
    st.subheader("Source code extraction")

    st.markdown(
        "Extract meaningful sections of your supported code. "
        "DevReady will use these sections to retrieve relevant "
        "implementation details."
    )

    if "code_chunks" in st.session_state:
        code_chunks = st.session_state.code_chunks

        st.metric("Extracted code sections", len(code_chunks))

        if code_chunks:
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

    # --------------------------------------------------
    # DEVREADY AI PROJECT ASSISTANT
    # --------------------------------------------------

    st.divider()
    st.subheader("Chat with DevReady")

    st.markdown(
        "Ask questions about your uploaded project. "
        "DevReady investigates your source code and uses repository "
        "evidence to explain how your application works."
    )

    if "devready_agent" in st.session_state:
        if "devready_chat_history" not in st.session_state:
            st.session_state.devready_chat_history = []

        if st.button(
            "Clear conversation",
            key="clear_devready_chat",
        ):
            st.session_state.devready_chat_history = []
            st.rerun()

        # Display previous messages.
        for message in st.session_state.devready_chat_history:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

        # Accept a new question.
        prompt = st.chat_input(
            "Ask DevReady about your code...",
            key="devready_chat_input",
        )

        if prompt:
            history = st.session_state.devready_chat_history

            # Display and store the user's question.
            with st.chat_message("user"):
                st.markdown(prompt)

            previous_history = history.copy()

            history.append(
                {
                    "role": "user",
                    "content": prompt,
                }
            )

            # Investigate the question using the LangGraph agent.
            with (
                st.chat_message("assistant"),
                st.spinner("Investigating your project..."),
            ):
                try:
                    response = ask_devready(
                        st.session_state.devready_agent,
                        prompt,
                        conversation_history=previous_history,
                    )

                    st.markdown(response)

                    history.append(
                        {
                            "role": "assistant",
                            "content": response,
                        }
                    )

                except Exception as error:
                    st.error(
                        "DevReady could not complete the investigation. "
                        "Please try again or narrow your question."
                    )

                    st.caption(f"Technical details: {error}")

else:
    st.info("Upload and analyze a project to start chatting with DevReady.")

    # --------------------------------------------------
    # VECTOR DATABASE AND CODE SEARCH
    # --------------------------------------------------

    st.divider()
    st.subheader("Semantic code search")

    st.markdown(
        "Build a searchable index of your extracted code, "
        "then ask questions to find relevant implementation sections."
    )

    if "code_chunks" in st.session_state:
        if st.button("Build searchable code index", type="primary"):
            try:
                with st.spinner("Creating embeddings and storing code in ChromaDB..."):
                    indexed_count = build_code_index(
                        st.session_state.code_chunks, st.session_state.project_id
                    )

                    st.session_state.index_count = indexed_count

                    st.session_state.pop("search_results", None)

                st.success(f"Successfully indexed {indexed_count} code sections!")

            except Exception as error:
                st.error(f"Could not build code index: {error}")

    if "index_count" in st.session_state:
        st.metric("Indexed code sections", st.session_state.index_count)

        st.write("**Ask a question about your code**")

        question = st.text_input(
            "Your question", placeholder="Where is prompt injection handled?"
        )

        if st.button("Search my code"):
            if not question.strip():
                st.warning("Please enter a question first.")

            else:
                try:
                    with st.spinner("Searching your code..."):
                        matches = search_code(
                            question, project_id=st.session_state.project_id, top_k=5
                        )

                    st.session_state.search_results = matches
                    st.session_state.last_search_question = question

                except Exception as error:
                    st.error(f"Search failed: {error}")

        if "search_results" in st.session_state:
            st.subheader("Search results")

            st.caption(f"Question: {st.session_state.last_search_question}")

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

                        st.caption(f"Distance: {match['distance']:.4f}")

                        st.code(
                            match["source_code"],
                            language=metadata.get("language", "text"),
                        )

            else:
                st.info("No matching code sections were found.")
