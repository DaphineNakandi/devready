# DevReady

**Know your code. Defend your decisions.**

DevReady is an AI-powered codebase review and technical interview workspace. Upload a project to explore its structure, ask questions grounded in source code, prepare an evidence-based explanation, and practise defending engineering decisions.

## What it does

- **Explore:** inspect project structure, dependencies, entry points and code relationships.
- **Ask:** investigate implementation details with a LangGraph agent and configurable repository tools.
- **Prepare:** build a project explanation using repository evidence and clearly identified unknowns.
- **Practise:** answer technical review questions and receive feedback against available source evidence.

## Built with

Python · Streamlit · LangGraph · LangChain · ChromaDB · Sentence Transformers · SQLite · Tree-sitter

## Run locally

Clone the repository and enter the project folder:

```bash
git clone https://github.com/DaphineNakandi/devready.git
cd devready
```

Create and activate a virtual environment, then install dependencies:

```bash
python -m venv .venv
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```env
OPENAI_API_KEY=your_api_key
OPENAI_MODEL=gpt-5.2
```

Start the app:

```bash
streamlit run app.py
```

Upload a ZIP archive of the repository you want to inspect. Build the code search index in Codebase Explorer before using semantic code search.

## Screenshots

### Project overview
![DevReady project overview](docs/screenshots/project-overview.png)

### Ask DevReady
![Ask DevReady](docs/screenshots/ask-devready.png)

### Codebase Explorer
![Codebase Explorer](docs/screenshots/codebase-explorer.png)

![Dependency graph](docs/screenshots/dependency-graph.png)

![File relationship graph](docs/screenshots/file-relationships.png)

### Build My Pitch
![Build My Pitch](docs/screenshots/build-mypitch.png)

### Defend My Project
![Defend My Project](docs/screenshots/defend-myproject.png)

## Notes and limitations

DevReady analyses source code; it does not execute uploaded projects or prove runtime behaviour. JavaScript and JSX receive structural analysis; other detected languages may have limited analysis. AI-generated explanations and feedback should be checked against the source. When using AI features, relevant source content and prompts are sent to the configured model provider. Only upload code you are authorised to share.

## Checks

```bash
ruff check .
ruff format --check .
python -m compileall -q .
python -m pytest -v
```
