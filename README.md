# DevReady — The Hackathon Pitch Defender

**Understand your code. Own your decisions. Defend your work.**

DevReady is a repository-aware technical mentor for hackathon developers. It helps a builder inspect an uploaded codebase, understand implementation evidence, prepare a truthful project pitch, and practise defending technical decisions.

## The problem

Hackathon teams often have little time to build. A working demo does not automatically mean every team member understands the architecture, implementation trade-offs, or limitations well enough to explain them to reviewers. Generic code explanations also do not prepare a team to defend what is actually implemented.

DevReady connects four activities:
1. **Understand the repository** — inspect structure, technologies, dependencies, entry points, symbols and relationships.
2. **Ask evidence-based questions** — use a LangGraph agent with repository tools and code retrieval.
3. **Build a pitch** — turn verified implementation details and user-provided context into a presentation, while flagging unsupported claims.
4. **Defend the project** — practise judge questions and evaluate answers against available repository evidence.

## Current capabilities

- ZIP upload with size, path traversal, symlink and file-count protections.
- Repository structure and dependency inspection.
- Python AST analysis and JavaScript/JSX Tree-sitter analysis.
- Extracted module, function, class and method chunks.
- Static import and call relationship graphs, including module-level calls.
- Project evidence profile with confirmed observations and explicit unknowns.
- LangGraph repository agent with nine tools: inspect structure, list files, read source, find symbols, search indexed code, inspect architecture, trace relationships, inspect entry points, and inspect the evidence profile.
- User-configurable agent tool permissions.
- ChromaDB semantic retrieval combined with keyword ranking.
- SQLite conversation history isolated by uploaded archive fingerprint.
- Evidence-grounded pitch generation.
- Judge-question practice and evidence-based answer feedback.

## Architecture

- Frontend: Streamlit
- Agent orchestration: LangGraph
- LLM integration: LangChain OpenAI chat model
- Static analysis: Python AST and Tree-sitter JavaScript
- Code retrieval: ChromaDB and Sentence Transformers (all-MiniLM-L6-v2)
- Conversation persistence: SQLite
- Tests and quality: pytest, Ruff and Python compile checks

Static analysis extracts observable source facts. Retrieval finds relevant source sections. The language model uses those facts to explain, draft and evaluate. These layers should not be confused: a static call edge is not proof that a call succeeds at runtime.

## Requirements

- Python 3.12 recommended
- An OpenAI API key for agent, pitch and judge workflows
- Internet access on first use to download the sentence-transformer embedding model

## Setup

1. Clone the repository and enter its directory.
2. Create and activate a virtual environment.
3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Create a .env file:

   ```env
   OPENAI_API_KEY=your_api_key
   OPENAI_MODEL=gpt-5.2
   ```

   Keep .env private. It is excluded from Git.

5. Start the application:

   ```bash
   streamlit run app.py
   ```

6. Upload a ZIP of the project you want to inspect. Open the workspace sections to explore the overview, ask questions, build a pitch, practise judge defence and inspect technical details.

## Using DevReady

### Understand the project

Upload a repository ZIP and select Analyze project. Review the overview, detected languages, entry points, dependency graph, architecture relationships and extracted code.

### Ask DevReady

Open Ask DevReady and ask focused questions such as:
- Where is authentication handled?
- Trace how an order is created.
- Which functions call the payment validator?
- What evidence supports the claim that this feature is implemented?

Build the searchable code index in Technical details to enable semantic code search. The agent's search tool uses this project-specific index.

### Build a pitch

Open Build my pitch. Supply the problem, intended audience, any measured impact evidence and the target speaking duration. Review the generated script and verify every claim before presenting it.

### Defend the project

Open Defend my project, generate a judge question, write your answer and request an evidence-based evaluation. Use the feedback to identify what you should inspect or learn next.

### Configure tools

Use Agent tool permissions to enable or disable repository investigation tools. With all tools disabled, the model can still respond, but it cannot inspect the uploaded repository during that turn.

## Memory and project isolation

Conversation turns are stored locally in devready_memory.sqlite3. The project identifier is derived from the uploaded ZIP bytes, so re-uploading the same archive restores its conversation history. A changed ZIP produces a different project identifier. The Ask workspace offers a control to clear that project's stored conversation history.

The ChromaDB index is also separated by project identifier. Local databases are excluded from Git.

## Security and limitations

- ZIP extraction rejects unsafe paths, skips symlinks and excludes common secret files and generated directories.
- Agent file reads are constrained to the extracted project root, use an allowlist of file extensions, and have a per-file size limit.
- The agent is instructed not to reveal secrets or claim static analysis proves runtime behaviour.
- Uploaded source code is sent to the configured language-model provider when the agent, pitch or judge workflows require it. Do not upload repositories you are not authorised to share with that provider.
- SQLite memory is stored locally and is not encrypted by this application. Protect the machine and local project directory.
- The current project identifier is based on the exact ZIP bytes; repacking the same source into a different ZIP may create a separate memory namespace.
- Static analysis cannot prove that the application runs, that a feature works end-to-end, that deployment is healthy, or that users adopted the product.
- JavaScript and JSX are analysed; TypeScript and TSX may be detected but do not yet have full dedicated symbol/call analysis.
- Import aliases, dynamic dispatch, runtime-generated calls and complex framework wiring may not be resolved.
- Pitch and judge outputs are model-generated coaching material. Review them against your implementation and actual evidence before presenting.

## Tests and quality checks

Activate the virtual environment, then run:

```bash
ruff check .
ruff format --check .
python -m compileall -q .
python -m pytest -v
```

## Design principle

**Evidence first. Explanation second. Claims last.**

DevReady should help a builder understand and defend what they actually built—not manufacture a more impressive story than the code supports.