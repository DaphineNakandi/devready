from pathlib import Path

from core.agent import ask_devready, create_devready_agent
from core.architecture_analyzer import build_architecture
from core.code_extractor import extract_project_code
from core.dependency_analyzer import analyze_dependencies
from core.entry_point_analyzer import analyze_entry_points
from core.javascript_analyzer import analyze_javascript_project
from core.project_profiler import build_project_profile
from core.relationship_resolver import resolve_javascript_imports
from core.repository_analyzer import analyze_repository
from core.language_detector import detect_languages


PROJECT_ROOT = Path(__file__).resolve().parent


def main():
    print("Preparing repository evidence...")

    dependencies = analyze_dependencies(PROJECT_ROOT)
    repository_analysis = analyze_repository(PROJECT_ROOT)
    languages = detect_languages(PROJECT_ROOT)
    entry_points = analyze_entry_points(PROJECT_ROOT)
    javascript_results = analyze_javascript_project(PROJECT_ROOT)
    javascript_relationships = resolve_javascript_imports(
        PROJECT_ROOT,
        javascript_results,
    )
    code_chunks = extract_project_code(PROJECT_ROOT)

    architecture = build_architecture(
        internal_dependencies=dependencies,
        javascript_relationships=javascript_relationships,
        code_chunks=code_chunks,
    )

    project_profile = build_project_profile(
        project_path=PROJECT_ROOT,
        repository_analysis=repository_analysis,
        languages=languages,
        internal_dependencies=dependencies,
        entry_points=entry_points,
        code_chunks=code_chunks,
        project_name=PROJECT_ROOT.name,
    )

    print(f"Extracted code sections: {len(code_chunks)}")
    print(f"Architecture nodes: {architecture['statistics']['total_nodes']}")
    print(f"Architecture edges: {architecture['statistics']['total_edges']}")

    print("\nCreating the DevReady agent...")

    agent = create_devready_agent(
        project_root=PROJECT_ROOT,
        code_chunks=code_chunks,
        architecture=architecture,
        entry_points=entry_points,
        project_profile=project_profile,
    )

    question = (
        "Investigate how DevReady creates its language model connection. "
        "Find get_llm, inspect the relevant source file, and explain "
        "the implementation. Identify the file and important details. "
        "Do not guess."
    )

    print("\nAsking DevReady to investigate its own code...\n")

    response = ask_devready(agent, question)

    print("DevReady's response:\n")
    print(response)


if __name__ == "__main__":
    main()
