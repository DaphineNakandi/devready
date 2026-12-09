import hashlib
import re
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer

DATABASE_PATH = Path("devready_chroma")


def get_collection_name(project_id):
    """Generate a separate ChromaDB collection name for each project."""
    project_hash = hashlib.sha256(project_id.encode("utf-8")).hexdigest()[:24]

    return f"devready_{project_hash}"


EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
# Initial relevance thresholds.
# These will be calibrated through retrieval tests.
MAX_SEMANTIC_DISTANCE = 0.65
MIN_KEYWORD_SCORE = 2


# Common words that do not help identify code.
STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "does",
    "do",
    "for",
    "from",
    "how",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "the",
    "to",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "with",
    "application",
    "function",
    "code",
    "handle",
}

_embedding_model = None


def get_embedding_model():
    """Load the embedding model once and reuse it."""
    global _embedding_model

    if _embedding_model is None:
        _embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)

    return _embedding_model


def tokenize(text):
    """Extract useful words and split technical identifiers."""
    text = re.sub(
        r"([a-z0-9])([A-Z])",
        r"\1 \2",
        text,
    )

    tokens = re.findall(
        r"[a-zA-Z_][a-zA-Z0-9_]*",
        text.lower(),
    )

    return {token for token in tokens if len(token) > 1 and token not in STOP_WORDS}


def prepare_search_text(chunk):
    """Add context to code before generating embeddings."""
    return (
        f"File: {chunk['file_path']}\n"
        f"Name: {chunk['symbol_name']}\n"
        f"Type: {chunk['symbol_type']}\n"
        f"Source code:\n{chunk['source_code']}"
    )


def build_code_index(code_chunks, project_id):
    """Create a searchable index of project code."""

    if not code_chunks:
        raise ValueError("No code sections were provided.")

    # Ignore broad module chunks.
    useful_chunks = [chunk for chunk in code_chunks if chunk["symbol_type"] != "module"]

    if not useful_chunks:
        raise ValueError("No searchable functions or classes found.")

    model = get_embedding_model()

    client = chromadb.PersistentClient(path=str(DATABASE_PATH))

    collection_name = get_collection_name(project_id)

    try:
        client.delete_collection(collection_name)
    except chromadb.errors.NotFoundError:
        pass

    collection = client.create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    # Enriched text is used for embeddings.
    search_texts = [prepare_search_text(chunk) for chunk in useful_chunks]

    embeddings = model.encode(
        search_texts,
        normalize_embeddings=True,
    ).tolist()

    ids = [f"code_{index}" for index in range(len(useful_chunks))]

    # Store original source code, not the enriched search text.
    documents = [chunk["source_code"] for chunk in useful_chunks]

    metadatas = []

    for chunk in useful_chunks:
        metadata = {
            "file_path": chunk["file_path"],
            "symbol_name": chunk["symbol_name"],
            "symbol_type": chunk["symbol_type"],
            "language": chunk.get("language", "python"),
            "start_line": chunk["start_line"],
            "end_line": chunk["end_line"],
        }

        if chunk.get("class_name"):
            metadata["class_name"] = chunk["class_name"]

        if chunk.get("methods"):
            metadata["methods"] = ", ".join(chunk["methods"])

        metadatas.append(metadata)

    collection.add(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
    )

    return collection.count()


def search_code(query, project_id, top_k=5):
    """
    Combine semantic search and keyword search
    using Reciprocal Rank Fusion.
    """

    if not query.strip():
        raise ValueError("Please enter a search question.")

    client = chromadb.PersistentClient(path=str(DATABASE_PATH))

    try:
        collection = client.get_collection(name=get_collection_name(project_id))
    except chromadb.errors.NotFoundError as error:
        raise ValueError("No code index exists. Index a project first.") from error

    total = collection.count()

    if total == 0:
        return []

    model = get_embedding_model()

    # -----------------------------------
    # 1. Semantic search
    # -----------------------------------

    query_embedding = model.encode(
        [query],
        normalize_embeddings=True,
    ).tolist()

    semantic_results = collection.query(
        query_embeddings=query_embedding,
        n_results=min(total, max(top_k * 3, 10)),
        include=["distances"],
    )

    semantic_ranks = {}

    for rank, item_id in enumerate(
        semantic_results["ids"][0],
        start=1,
    ):
        semantic_ranks[item_id] = rank

    semantic_distances = {}

    for item_id, distance in zip(
        semantic_results["ids"][0],
        semantic_results["distances"][0],
    ):
        semantic_distances[item_id] = distance

    # -----------------------------------
    # 2. Keyword search
    # -----------------------------------

    query_tokens = tokenize(query)

    stored_records = collection.get(include=["documents", "metadatas"])

    keyword_scores = {}

    for index, item_id in enumerate(stored_records["ids"]):
        document = stored_records["documents"][index]
        metadata = stored_records["metadatas"][index]

        # Names and file information receive more weight.
        identifier_text = " ".join(
            [
                metadata.get("file_path", ""),
                metadata.get("symbol_name", ""),
                metadata.get("symbol_type", ""),
                metadata.get("class_name", ""),
                metadata.get("methods", ""),
            ]
        )

        identifier_tokens = tokenize(identifier_text)
        source_tokens = tokenize(document)

        identifier_matches = len(query_tokens & identifier_tokens)

        source_matches = len(query_tokens & source_tokens)

        score = identifier_matches * 3 + source_matches

        if score > 0:
            keyword_scores[item_id] = score

    keyword_order = sorted(
        keyword_scores,
        key=keyword_scores.get,
        reverse=True,
    )

    keyword_ranks = {
        item_id: rank
        for rank, item_id in enumerate(
            keyword_order,
            start=1,
        )
    }

    # -----------------------------------
    # 3. Combine rankings using RRF
    # -----------------------------------

    records = {
        item_id: {
            "source_code": stored_records["documents"][index],
            "metadata": stored_records["metadatas"][index],
        }
        for index, item_id in enumerate(stored_records["ids"])
    }

    candidate_ids = set(semantic_ranks) | set(keyword_ranks)

    fusion_constant = 60
    combined_scores = {}

    for item_id in candidate_ids:
        score = 0

        if item_id in semantic_ranks:
            score += 1 / (fusion_constant + semantic_ranks[item_id])

        if item_id in keyword_ranks:
            score += 1 / (fusion_constant + keyword_ranks[item_id])

        combined_scores[item_id] = score

    ranked_ids = sorted(
        candidate_ids,
        key=combined_scores.get,
        reverse=True,
    )

    # -----------------------------------
    # 4. Filter out irrelevant results
    # -----------------------------------

    relevant_ids = [
        item_id
        for item_id in ranked_ids
        if (
            semantic_distances.get(item_id) is not None
            and semantic_distances[item_id] <= MAX_SEMANTIC_DISTANCE
        )
        or keyword_scores.get(item_id, 0) >= MIN_KEYWORD_SCORE
    ]

    # No sufficiently relevant evidence was found.
    if not relevant_ids:
        return []

    # -----------------------------------
    # 4. Return original code and evidence
    # -----------------------------------

    matches = []

    for item_id in relevant_ids[:top_k]:
        record = records[item_id]

        matches.append(
            {
                "source_code": record["source_code"],
                "metadata": record["metadata"],
                "distance": semantic_distances.get(item_id),
                "keyword_score": keyword_scores.get(item_id, 0),
                "combined_score": combined_scores[item_id],
            }
        )

    return matches
