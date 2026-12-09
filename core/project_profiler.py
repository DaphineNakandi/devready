from pathlib import Path


def build_project_profile(
    project_path,
    repository_analysis,
    languages,
    internal_dependencies,
    entry_points,
    code_chunks,
    project_name=None,
):
    """
    Combine existing repository analysis results into one
    structured, evidence-based project profile.
    """

    project_path = Path(project_path)
    project_name = project_name or project_path.name

    # Summarize detected languages.
    language_summary = [
        {
            "name": item["language"],
            "file_count": item["file_count"],
            "analyzer_available": item["analyzer_available"],
            "files": item["files"],
        }
        for item in languages
    ]

    # Extract important code symbols without duplicating
    # their entire source code in the profile.
    code_evidence = []

    for chunk in code_chunks:
        if chunk["symbol_type"] == "module":
            continue

        evidence = {
            "file": chunk["file_path"],
            "symbol": chunk["symbol_name"],
            "type": chunk["symbol_type"],
            "language": chunk["language"],
            "start_line": chunk["start_line"],
            "end_line": chunk["end_line"],
        }

        if chunk.get("methods"):
            evidence["methods"] = chunk["methods"]

        code_evidence.append(evidence)

    # Preserve internal import relationships as discovered.
    architecture = [
        {
            "source": dependency["source"],
            "target": dependency["target"],
            "import": dependency["import"],
            "relationship": "imports",
        }
        for dependency in internal_dependencies
    ]

    # Separate confirmed repository observations from
    # things that cannot be established through static analysis.
    confirmed_facts = [
        f"Repository contains {repository_analysis['total_files']} files.",
        f"Repository contains {repository_analysis['total_directories']} directories.",
    ]

    for language in language_summary:
        confirmed_facts.append(
            f"{language['name']} is detected in {language['file_count']} files."
        )

    if repository_analysis.get("dependencies"):
        confirmed_facts.append(
            f"{len(repository_analysis['dependencies'])} "
            "external package dependencies were detected."
        )

    if architecture:
        confirmed_facts.append(
            f"{len(architecture)} internal import relationships were identified."
        )

    if code_evidence:
        confirmed_facts.append(
            f"{len(code_evidence)} functions, classes or components were extracted."
        )

    unknowns = [
        "Actual runtime behavior has not been verified.",
        (
            "Real-world user adoption and project impact cannot be "
            "established from source code alone."
        ),
        "Production deployment and operational reliability have not been verified.",
        (
            "Project claims not supported by repository evidence "
            "require additional information."
        ),
    ]

    return {
        "project_name": project_name,
        "overview": {
            "total_files": repository_analysis["total_files"],
            "total_directories": repository_analysis["total_directories"],
            "file_tree": repository_analysis["file_tree"],
        },
        "languages": language_summary,
        "external_dependencies": repository_analysis["dependencies"],
        "entry_points": entry_points,
        "architecture": architecture,
        "code_evidence": code_evidence,
        "evidence_summary": {
            "confirmed_facts": confirmed_facts,
            "unknowns": unknowns,
        },
        "statistics": {
            "language_count": len(language_summary),
            "dependency_count": len(repository_analysis["dependencies"]),
            "entry_point_count": len(entry_points),
            "internal_relationship_count": len(architecture),
            "code_symbol_count": len(code_evidence),
        },
    }
