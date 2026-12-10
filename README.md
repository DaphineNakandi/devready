# DevReady

**Know your code. Defend your decisions.**

DevReady is an AI technical interview and codebase due diligence workspace. It helps developers prepare for high-stakes technical interviews, code reviews and technical due diligence by testing their understanding of a real codebase and evaluating their explanations against source evidence.

## The problem

Building software and understanding it deeply are not always the same thing. A student may need to defend a final-year project. A developer may inherit an unfamiliar codebase. A beginner may have assembled an application but struggle to explain how its parts fit together. A team may have a working product but find it difficult to communicate what is genuinely implemented.

The gap is between **having software that works** and **being able to explain, justify and defend the engineering behind it when someone examines it critically**.

DevReady acts like a demanding but fair Senior Developer or Tech Lead. It investigates the uploaded repository, asks probing questions about architecture and implementation, evaluates answers against available source evidence, and helps developers communicate technical decisions and limitations clearly. It supports preparation for technical due diligence; it does not certify security, production readiness or investment readiness.

## How DevReady helps

DevReady connects four experiences:

1. **Investigate** — upload a repository and inspect its structure, technologies, code symbols and recorded relationships.
2. **Question** — ask the workspace to trace implementation details and gather source evidence before explaining its findings.
3. **Challenge** — practise technical interview and code-review questions that test architecture knowledge, implementation choices and trade-offs.
4. **Prepare** — build a clear, evidence-grounded explanation of the project and identify claims that still need verification.

The intended users include developers preparing for technical interviews, project owners facing code reviews or due diligence, and people taking responsibility for an unfamiliar codebase.

## Current capabilities

- ZIP upload with size, path traversal, symlink and file-count protections.
- Repository structure and dependency inspection.
- Python AST analysis and JavaScript/JSX Tree-sitter analysis.
- Extracted module, function, class and method chunks.
- Static import and call relationship graphs.
- Project evidence profile with confirmed observations and explicit unknowns.
- LangGraph repository agent with nine configurable investigation tools.
- ChromaDB semantic retrieval combined with keyword ranking.
- SQLite conversation history separated by project and individual chat.
- Evidence-grounded presentation generation.
- Reviewer-question practice and evidence-based answer feedback.

## Architecture

- Frontend: Streamlit
- Agent orchestration: LangGraph
- LLM integration: LangChain OpenAI chat model
- Static analysis: Python AST and Tree-sitter JavaScript
- Code retrieval: ChromaDB and Sentence Transformers (all-MiniLM-L6-v2)
- Conversation persistence: SQLite
- Tests and quality: pytest, Ruff and Python compile checks

Static analysis extracts observable source facts. Retrieval finds relevant source sections. The language model uses those facts to explain, draft and evaluate. A static call edge is not proof that a call succeeds at runtime.

## Requirements

- Python 3.12 recommended
- An OpenAI API key for agent, pitch and reviewer-practice workflows
- Internet access on first use to download the sentence-transformer embedding model

## Setup

1. Clone the repository and enter its directory.
2. Create and activate a virtual environment.
3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Create a `.env` file:

   ```env
   OPENAI_API_KEY=your_api_key
   OPENAI_MODEL=gpt-5.2
   ```

   Keep `.env` private. It is excluded from Git.

5. Start the application:

   ```bash
   streamlit run app.py
   ```

6. Upload a ZIP of the project you want to understand and explore the workspace.

## Using DevReady

### Understand your project

Upload a repository ZIP and select **Analyze project**. Review the overview, detected languages, entry points, dependency relationships, architecture and extracted code.

### Ask DevReady

Ask focused questions such as:
- Where is authentication handled?
- Trace how an order is created.
- Which functions call the payment validator?
- What evidence supports the claim that this feature is implemented?

Build the searchable code index in Codebase explorer to enable semantic code search.

### Prepare to explain your project

Open **Build my pitch**. Describe the problem, intended audience and any measured impact evidence. DevReady combines that context with repository evidence to draft a presentation and flag claims that need verification. Adapt the result to the setting: a project defence, demo, review, interview or hackathon presentation.

### Practise defending your decisions

Open **Defend my project** to start a technical interview. DevReady asks a question based on the repository, then evaluates your answer against available evidence. Use the feedback to identify what you should inspect or learn next.

### Configure tools

Use Agent tool permissions in Ask DevReady to enable or disable repository investigation tools. With all tools disabled, the model can still respond using conversation context, but it cannot inspect the uploaded repository during that turn.

## Memory and project isolation

Conversations are stored locally in `devready_memory.sqlite3`, separated by project and individual chat. The project identifier is derived from the uploaded ZIP bytes, so re-uploading the same archive restores its conversation history. A changed ZIP produces a different project identifier. Individual conversations can be deleted without deleting the others; project memory settings clear all conversations for that uploaded project. Existing project-only history is migrated into an earlier conversation when the database is opened.

The ChromaDB index is also separated by project identifier. Local databases are excluded from Git.

## Security and limitations

- ZIP extraction rejects unsafe paths, skips symlinks and excludes common secret files and generated directories.
- Agent file reads are constrained to the extracted project root, use an allowlist of file extensions, and have a per-file size limit.
- The agent is instructed not to reveal secrets or claim static analysis proves runtime behaviour.
- Uploaded source code is sent to the configured language-model provider when AI workflows require it. Do not upload repositories you are not authorised to share with that provider.
- SQLite memory is stored locally and is not encrypted by this application. Protect the machine and local project directory.
- The project identifier is based on the exact ZIP bytes; repacking the same source into a different ZIP may create a separate memory namespace.
- Static analysis cannot prove that an application runs, that a feature works end-to-end, that deployment is healthy, or that users adopted the product.
- JavaScript and JSX are analysed; TypeScript and TSX may be detected but do not yet have full dedicated symbol/call analysis.
- Import aliases, dynamic dispatch, runtime-generated calls and complex framework wiring may not be resolved.
- Generated presentations and feedback are AI-assisted coaching material. Review them against your implementation and actual evidence before relying on them.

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

DevReady should help people understand and stand behind the software they build or maintain—not manufacture a more impressive story than the evidence supports.
