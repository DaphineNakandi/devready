
from pathlib import Path


IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".idea",
    "dist",
    "build",
    "devready_chroma",
}


LANGUAGE_EXTENSIONS = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".mts": "TypeScript",
    ".cts": "TypeScript",
    ".java": "Java",
    ".go": "Go",
    ".cs": "C#",
    ".php": "PHP",
    ".rb": "Ruby",
    ".rs": "Rust",
    ".c": "C",
    ".h": "C/C++",
    ".cpp": "C++",
    ".hpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".swift": "Swift",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".scala": "Scala",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sql": "SQL",
}


SUPPORTED_ANALYZERS = {
    "Python",
    "JavaScript",
}


def detect_languages(project_path):
    """Detect programming and markup languages in a repository."""

    project_path = Path(project_path)

    language_files = {}

    for file_path in project_path.rglob("*"):

        if not file_path.is_file():
            continue

        relative_path = file_path.relative_to(project_path)

        if any(
            part in IGNORED_DIRECTORIES
            for part in relative_path.parts
        ):
            continue

        language = LANGUAGE_EXTENSIONS.get(
            file_path.suffix.lower()
        )

        if language is None:
            continue

        language_files.setdefault(language, []).append(
            relative_path.as_posix()
        )

    results = []

    for language, files in sorted(
        language_files.items(),
        key=lambda item: (-len(item[1]), item[0])
    ):

        results.append({
            "language": language,
            "file_count": len(files),
            "files": sorted(files),
            "analyzer_available": (
                language in SUPPORTED_ANALYZERS
            ),
        })

    return results
