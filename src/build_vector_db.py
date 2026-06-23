"""Build a searchable vector index over chunks, facts, and relations.

Tries ChromaDB (with its default local embedding function) first. If Chroma
is not installed, or anything about building/persisting the collection
fails (no network for the embedding model download, etc.), falls back to a
simple local TF-IDF + cosine-similarity index built with scikit-learn, which
has no external dependencies beyond what's already in requirements.txt.

Either way, a small backend.json marker is written to VECTOR_DB_DIR so
query_kb.py knows how to load the index back.
"""

import json
import pickle
import shutil

from config import CHUNKS_PATH, FACTS_PATH, RELATIONS_PATH, TICKER, VECTOR_DB_DIR, ensure_dirs
from utils import read_jsonl

BACKEND_MARKER = "backend.json"
TFIDF_INDEX_FILE = "tfidf_index.pkl"
CHROMA_COLLECTION_NAME = f"{TICKER.lower()}_kb"


def _build_documents() -> list[dict]:
    """Combine chunks, facts, and relations into a single list of indexable
    documents, each with a unique id, doc_type, searchable text, and the
    full original record stashed as metadata for retrieval-time citation.
    """
    documents: list[dict] = []

    for chunk in read_jsonl(CHUNKS_PATH):
        documents.append(
            {
                "id": chunk["chunk_id"],
                "doc_type": "chunk",
                "text": chunk["text"],
                "metadata": chunk,
            }
        )

    for fact in read_jsonl(FACTS_PATH):
        documents.append(
            {
                "id": fact["fact_id"],
                "doc_type": "fact",
                "text": f"{fact['claim']} | {fact['evidence']}",
                "metadata": fact,
            }
        )

    for rel in read_jsonl(RELATIONS_PATH):
        documents.append(
            {
                "id": rel["relation_id"],
                "doc_type": "relation",
                "text": f"{rel['subject']} {rel['relation']} {rel['object']} | {rel['evidence']}",
                "metadata": rel,
            }
        )

    return documents


def _try_build_chroma(documents: list[dict]) -> bool:
    """Attempt to build a persistent Chroma collection. Returns True on success."""
    try:
        import chromadb

        client = chromadb.PersistentClient(path=str(VECTOR_DB_DIR))
        try:
            client.delete_collection(CHROMA_COLLECTION_NAME)
        except Exception:
            pass
        collection = client.create_collection(CHROMA_COLLECTION_NAME)

        collection.add(
            ids=[d["id"] for d in documents],
            documents=[d["text"] for d in documents],
            metadatas=[{"doc_type": d["doc_type"], **_flatten_metadata(d["metadata"])} for d in documents],
        )
        return True
    except Exception as exc:
        print(f"[build_vector_db] Chroma backend unavailable ({exc}); falling back to TF-IDF.")
        return False


def _flatten_metadata(metadata: dict) -> dict:
    """Chroma metadata values must be str/int/float/bool; stringify anything else."""
    flat = {}
    for k, v in metadata.items():
        flat[k] = v if isinstance(v, (str, int, float, bool)) else str(v)
    return flat


def _build_tfidf(documents: list[dict]) -> None:
    """Build a TF-IDF matrix over all document texts and persist it via pickle."""
    from sklearn.feature_extraction.text import TfidfVectorizer

    texts = [d["text"] for d in documents]
    vectorizer = TfidfVectorizer(stop_words="english", max_features=20000)
    matrix = vectorizer.fit_transform(texts)

    VECTOR_DB_DIR.mkdir(parents=True, exist_ok=True)
    with (VECTOR_DB_DIR / TFIDF_INDEX_FILE).open("wb") as f:
        pickle.dump(
            {
                "vectorizer": vectorizer,
                "matrix": matrix,
                "documents": documents,
            },
            f,
        )


def build_vector_db() -> str:
    """Build the vector index for chunks/facts/relations and return the
    backend name that was actually used ("chroma" or "tfidf").
    """
    ensure_dirs()
    if VECTOR_DB_DIR.exists():
        shutil.rmtree(VECTOR_DB_DIR)
    VECTOR_DB_DIR.mkdir(parents=True, exist_ok=True)

    documents = _build_documents()

    if not documents:
        print("[build_vector_db] No chunks/facts/relations found; nothing to index.")
        backend = "tfidf"
        _build_tfidf([])
    else:
        backend = "chroma" if _try_build_chroma(documents) else "tfidf"
        if backend == "tfidf":
            _build_tfidf(documents)

    with (VECTOR_DB_DIR / BACKEND_MARKER).open("w", encoding="utf-8") as f:
        json.dump({"backend": backend, "doc_count": len(documents)}, f)

    print(f"[build_vector_db] Built vector index ({backend} backend) over {len(documents)} documents "
          f"-> {VECTOR_DB_DIR}")
    return backend


if __name__ == "__main__":
    build_vector_db()
