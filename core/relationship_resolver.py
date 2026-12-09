import re
from pathlib import Path

IMPORT_SPECIFIER_PATTERN = re.compile(r"""["']([^"']+)["']""")

SUPPORTED_EXTENSIONS = (
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
)


def get_relative_path(file_path, project_root):
    """Return a project-relative path using forward slashes."""
    return (
        Path(file_path).resolve().relative_to(Path(project_root).resolve()).as_posix()
    )


def extract_module_specifier(import_statement):
    """Extract the quoted module path from an import statement."""
    match = IMPORT_SPECIFIER_PATTERN.search(import_statement)

    if not match:
        return None

    return match.group(1)


def find_import_evidence(source_path, import_statement, specifier):
    """Find the import's location and source evidence."""
    source_text = source_path.read_text(
        encoding="utf-8",
        errors="replace",
    )

    position = source_text.find(import_statement.strip())

    if position == -1:
        match = re.search(
            rf"""["']{re.escape(specifier)}["']""",
            source_text,
        )

        if not match:
            return {
                "file": source_path.as_posix(),
                "line": None,
                "statement": import_statement,
                "snippet": None,
            }

        position = match.start()

    line_number = source_text.count("\n", 0, position) + 1
    lines = source_text.splitlines()

    snippet = lines[line_number - 1].strip() if line_number <= len(lines) else None

    return {
        "file": source_path.as_posix(),
        "line": line_number,
        "statement": import_statement,
        "snippet": snippet,
    }


def resolve_local_import(source_path, specifier, project_root):
    """Resolve a relative JavaScript import to a project file."""
    if not specifier.startswith(("./", "../")):
        return None

    project_root = Path(project_root).resolve()
    base_path = source_path.parent / specifier

    candidates = [base_path]

    if not base_path.suffix:
        candidates.extend(
            base_path.with_suffix(extension) for extension in SUPPORTED_EXTENSIONS
        )

        candidates.extend(
            base_path / f"index{extension}" for extension in SUPPORTED_EXTENSIONS[:2]
        )

    for candidate in candidates:
        if not candidate.is_file():
            continue

        resolved_path = candidate.resolve()

        try:
            resolved_path.relative_to(project_root)
        except ValueError:
            continue

        return resolved_path

    return None


def resolve_javascript_imports(project_path, javascript_results):
    """
    Resolve local JavaScript/JSX imports.

    Returns relationships with source, target, relationship type,
    confidence and source evidence.
    """
    project_root = Path(project_path).resolve()
    relationships = []

    if isinstance(javascript_results, dict):
        javascript_results = [javascript_results]

    for analysis in javascript_results:
        file_path = analysis.get("file_path")

        if not file_path:
            continue

        source_path = Path(file_path)

        if not source_path.is_absolute():
            source_path = project_root / source_path

        source_path = source_path.resolve()

        try:
            source_relative = get_relative_path(
                source_path,
                project_root,
            )
        except ValueError:
            continue

        if not source_path.is_file():
            continue

        for import_statement in analysis.get("imports", []):
            specifier = extract_module_specifier(import_statement)

            if not specifier:
                continue

            # External packages are not local file relationships.
            if not specifier.startswith(("./", "../")):
                continue

            target_path = resolve_local_import(
                source_path,
                specifier,
                project_root,
            )

            evidence = find_import_evidence(
                source_path,
                import_statement,
                specifier,
            )

            relationships.append(
                {
                    "source": source_relative,
                    "target": (
                        get_relative_path(target_path, project_root)
                        if target_path
                        else None
                    ),
                    "relationship": "imports",
                    "confidence": ("confirmed" if target_path else "unknown"),
                    "status": ("resolved" if target_path else "unresolved"),
                    "specifier": specifier,
                    "evidence": evidence,
                }
            )

    return relationships
