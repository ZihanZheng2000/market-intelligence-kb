"""Query engine over the AXTI knowledge base.

Retrieves relevant facts and relations for a natural-language question and
produces an evidence-backed answer with citations to fact_id/relation_id,
source_file, and chunk_id. Uses the OpenAI API to synthesize a concise
answer when available; otherwise falls back to a structured summary built
directly from the retrieved records.
"""

import json
import pickle

from config import COMPANY_NAME, TICKER, VECTOR_DB_DIR, llm_available
from utils import call_llm_text

BACKEND_MARKER = "backend.json"
TFIDF_INDEX_FILE = "tfidf_index.pkl"
CHROMA_COLLECTION_NAME = f"{TICKER.lower()}_kb"

DEFAULT_TOP_K = 8


def _load_backend() -> str:
    marker_path = VECTOR_DB_DIR / BACKEND_MARKER
    if not marker_path.exists():
        raise FileNotFoundError(
            f"No vector index found at {VECTOR_DB_DIR}. Run build_vector_db.py first."
        )
    with marker_path.open("r", encoding="utf-8") as f:
        return json.load(f)["backend"]


def _retrieve_chroma(query: str, top_k: int) -> list[dict]:
    import chromadb

    client = chromadb.PersistentClient(path=str(VECTOR_DB_DIR))
    collection = client.get_collection(CHROMA_COLLECTION_NAME)
    results = collection.query(query_texts=[query], n_results=top_k)

    retrieved = []
    ids = results.get("ids", [[]])[0]
    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0] if results.get("distances") else [None] * len(ids)

    for doc_id, text, metadata, distance in zip(ids, documents, metadatas, distances):
        retrieved.append(
            {
                "id": doc_id,
                "doc_type": metadata.get("doc_type", "unknown"),
                "text": text,
                "metadata": metadata,
                "score": 1 - distance if distance is not None else None,
            }
        )
    return retrieved


def _retrieve_tfidf(query: str, top_k: int) -> list[dict]:
    from sklearn.metrics.pairwise import cosine_similarity

    index_path = VECTOR_DB_DIR / TFIDF_INDEX_FILE
    with index_path.open("rb") as f:
        index = pickle.load(f)

    documents = index["documents"]
    if not documents:
        return []

    vectorizer = index["vectorizer"]
    matrix = index["matrix"]

    query_vec = vectorizer.transform([query])
    scores = cosine_similarity(query_vec, matrix).flatten()
    ranked = sorted(zip(documents, scores), key=lambda pair: pair[1], reverse=True)[:top_k]

    retrieved = []
    for doc, score in ranked:
        retrieved.append(
            {
                "id": doc["id"],
                "doc_type": doc["doc_type"],
                "text": doc["text"],
                "metadata": doc["metadata"],
                "score": float(score),
            }
        )
    return retrieved


def retrieve(query: str, top_k: int = DEFAULT_TOP_K) -> list[dict]:
    """Retrieve the top_k most relevant indexed documents (chunks, facts,
    relations) for a natural-language query, using whichever backend
    build_vector_db.py produced.
    """
    backend = _load_backend()
    if backend == "chroma":
        try:
            return _retrieve_chroma(query, top_k)
        except Exception as exc:
            print(f"[query_kb] Chroma retrieval failed ({exc}); falling back to TF-IDF.")
    return _retrieve_tfidf(query, top_k)


def _citation(record: dict) -> str:
    record_id = record.get("fact_id") or record.get("relation_id") or record.get("chunk_id", "")
    return f"[{record_id} | {record.get('source_file', '')} | {record.get('chunk_id', '')}]"


def _build_structured_answer(question: str, retrieved: list[dict]) -> str:
    """Build a structured, citation-backed answer without an LLM, by
    grouping retrieved facts and relations and listing them as bullet points.
    """
    facts = [r for r in retrieved if r["doc_type"] == "fact"]
    relations = [r for r in retrieved if r["doc_type"] == "relation"]

    lines = [f"Evidence-based summary for: \"{question}\"", ""]

    if facts:
        lines.append("Relevant facts:")
        for r in facts:
            meta = r["metadata"]
            lines.append(f"- {meta.get('claim', r['text'])} {_citation(meta)}")
        lines.append("")

    if relations:
        lines.append("Relevant relations:")
        for r in relations:
            meta = r["metadata"]
            lines.append(
                f"- {meta.get('subject')} {meta.get('relation')} {meta.get('object')} {_citation(meta)}"
            )
        lines.append("")

    if not facts and not relations:
        lines.append("No directly relevant facts or relations were found in the knowledge base for this question.")

    return "\n".join(lines)


def _build_llm_answer(question: str, retrieved: list[dict]) -> str | None:
    evidence_blocks = []
    for r in retrieved:
        meta = r["metadata"]
        record_id = meta.get("fact_id") or meta.get("relation_id") or meta.get("chunk_id", "")
        evidence_blocks.append(
            f"id: {record_id}\ntype: {r['doc_type']}\nsource_file: {meta.get('source_file', '')}\n"
            f"chunk_id: {meta.get('chunk_id', '')}\ntext: {r['text']}"
        )
    evidence_text = "\n\n".join(evidence_blocks)

    system_prompt = (
        f"You are an equity research assistant answering questions about {COMPANY_NAME} ({TICKER}) "
        "using only the provided evidence snippets (facts and relations extracted from public documents). "
        "Answer concisely (3-6 sentences). Cite every claim using the format [id | source_file | chunk_id], "
        "using only ids that appear in the evidence. If the evidence doesn't support an answer, say so "
        "explicitly rather than guessing. Do not give investment advice or price predictions."
    )
    user_prompt = f"Question: {question}\n\nEvidence:\n{evidence_text}"

    return call_llm_text(system_prompt, user_prompt)


def answer_question(question: str, top_k: int = DEFAULT_TOP_K) -> dict:
    """Answer a natural-language question about AXTI using the knowledge base.

    Returns a dict:
      {
        "question": str,
        "answer": str,
        "facts": [...],       # retrieved fact records used as evidence
        "relations": [...],   # retrieved relation records used as evidence
        "used_llm": bool,
      }
    """
    retrieved = retrieve(question, top_k=top_k)

    answer = None
    used_llm = False
    if llm_available() and retrieved:
        answer = _build_llm_answer(question, retrieved)
        used_llm = answer is not None

    if answer is None:
        answer = _build_structured_answer(question, retrieved)

    facts = [r["metadata"] for r in retrieved if r["doc_type"] == "fact"]
    relations = [r["metadata"] for r in retrieved if r["doc_type"] == "relation"]

    return {
        "question": question,
        "answer": answer,
        "facts": facts,
        "relations": relations,
        "used_llm": used_llm,
    }


if __name__ == "__main__":
    demo_questions = [
        "What is AXTI's role in the AI infrastructure supply chain?",
        "Is AXTI a direct AI chip company?",
        "What are AXTI's main risks?",
    ]
    for q in demo_questions:
        result = answer_question(q)
        print(f"\nQ: {q}\nA: {result['answer']}\n")
