"""Extract structured supply-chain/market relations from parsed AXTI chunks.

Uses the OpenAI API (prompts/relation_extraction.md) when OPENAI_API_KEY is
configured. Otherwise falls back to a rule-based pattern extractor so the
pipeline still produces a usable relations.jsonl without any API key.
"""

import re

from config import CHUNKS_PATH, PROMPTS_DIR, RELATIONS_PATH, TICKER, ensure_dirs, llm_available
from utils import call_llm_json, read_jsonl, split_sentences, write_jsonl

VALID_RELATIONS = {
    "produces",
    "supplies",
    "depends_on",
    "competes_with",
    "serves_market",
    "exposed_to",
    "benefits_from",
    "at_risk_from",
    "customer_of",
    "supplier_of",
    "related_to",
}
VALID_CONFIDENCE = {"high", "medium", "low"}

# (relation, trigger phrase, object-extraction regex) tuples for the
# rule-based fallback. Each regex captures the relation's object.
_RULE_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("produces", re.compile(r"\b(?:produces?|manufactures?)\s+([a-z][\w\s\-/]{3,80}?)(?:[.,;]|\bused\b|\bwhich\b|$)", re.I)),
    ("serves_market", re.compile(r"\b(?:serves?|used (?:in|across)|end markets?(?: include)?)\s*:?\s*([a-z][\w\s\-/,]{3,100}?)(?:[.;]|$)", re.I)),
    ("depends_on", re.compile(r"\bdepends? on\s+([a-z][\w\s\-/]{3,80}?)(?:[.,;]|\bfor\b|$)", re.I)),
    ("competes_with", re.compile(r"\bcompetitors? (?:include|includes)\s+([a-zA-Z0-9,.\s\-/&]{3,150}?)(?:[.;]|$)", re.I)),
    ("exposed_to", re.compile(r"\bexposure to\s+([a-z][\w\s\-/]{3,100}?)(?:[.,;]|$)", re.I)),
    ("benefits_from", re.compile(r"\b(?:beneficiary of|growth driver|catalyst)\b[:\s]*([a-z][\w\s\-/]{3,100}?)(?:[.,;]|$)", re.I)),
    ("at_risk_from", re.compile(r"\brisks? (?:include|related to|from)\s*:?\s*([a-z][\w\s\-/,]{3,150}?)(?:[.;]|$)", re.I)),
]


def _load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


_NEGATION_PATTERN = re.compile(
    r"\b(not|n't|no longer|never|without|neither|nor)\b", re.I
)


def _is_negated(sentence: str, match_start: int) -> bool:
    """Check whether the clause leading up to a regex match contains a
    negation cue (e.g. "does not produce"), so the match can be discarded
    instead of asserting a relation the source text actually denies.
    """
    clause_start = max(sentence.rfind(".", 0, match_start), sentence.rfind(";", 0, match_start)) + 1
    clause = sentence[clause_start:match_start]
    return bool(_NEGATION_PATTERN.search(clause))


def _rule_based_extract(chunk_text: str, ticker: str) -> list[dict]:
    """Extract candidate (subject, relation, object) triples from a chunk
    using regex patterns. Used when no OpenAI API key is configured.
    """
    relations = []
    for sentence in split_sentences(chunk_text):
        for relation, pattern in _RULE_PATTERNS:
            match = pattern.search(sentence)
            if not match:
                continue
            if _is_negated(sentence, match.start()):
                continue
            obj = match.group(1).strip(" .,;:")
            # Trim overly long captures to keep objects concise.
            if len(obj.split()) > 12:
                obj = " ".join(obj.split()[:12])
            if len(obj) < 3:
                continue
            relations.append(
                {
                    "subject": ticker,
                    "relation": relation,
                    "object": obj,
                    "evidence": sentence,
                    "confidence": "medium",
                }
            )
    return relations


def _llm_extract(chunk: dict, system_prompt: str) -> list[dict] | None:
    user_prompt = (
        f"ticker: {chunk['ticker']}\n"
        f"company: {chunk['company']}\n"
        f"source_file: {chunk['source_file']}\n"
        f"chunk_id: {chunk['chunk_id']}\n\n"
        f"text:\n{chunk['text']}"
    )
    result = call_llm_json(system_prompt, user_prompt)
    if result is None:
        return None
    relations = result.get("relations", []) if isinstance(result, dict) else result
    if not isinstance(relations, list):
        return None
    return relations


def _validate_relation(rel: dict) -> bool:
    if rel.get("relation") not in VALID_RELATIONS:
        rel["relation"] = "related_to"
    if rel.get("confidence") not in VALID_CONFIDENCE:
        rel["confidence"] = "low"
    return bool(rel.get("subject")) and bool(rel.get("object")) and bool(rel.get("evidence"))


def extract_relations(
    chunks_path=CHUNKS_PATH, out_path=RELATIONS_PATH, ticker: str = TICKER
) -> list[dict]:
    """Extract relations from all chunks in chunks_path and write them to out_path.

    Returns the list of relation records written.
    """
    ensure_dirs()
    chunks = read_jsonl(chunks_path)
    if not chunks:
        print(f"[extract_relations] No chunks found at {chunks_path}; nothing to extract.")
        write_jsonl(out_path, [])
        return []

    use_llm = llm_available()
    system_prompt = _load_prompt("relation_extraction.md") if use_llm else None
    print(f"[extract_relations] Extracting relations from {len(chunks)} chunks using "
          f"{'OpenAI API' if use_llm else 'rule-based fallback'}.")

    all_relations: list[dict] = []
    rel_counter = 0

    for chunk in chunks:
        raw_relations: list[dict] | None = None
        if use_llm:
            raw_relations = _llm_extract(chunk, system_prompt)
        if raw_relations is None:
            raw_relations = _rule_based_extract(chunk["text"], chunk["ticker"])

        for raw_rel in raw_relations:
            if not _validate_relation(raw_rel):
                continue
            rel_counter += 1
            all_relations.append(
                {
                    "relation_id": f"{ticker}_REL_{rel_counter:04d}",
                    "subject": raw_rel["subject"],
                    "relation": raw_rel["relation"],
                    "object": raw_rel["object"],
                    "evidence": raw_rel["evidence"],
                    "source_file": chunk["source_file"],
                    "chunk_id": chunk["chunk_id"],
                    "confidence": raw_rel["confidence"],
                }
            )

    write_jsonl(out_path, all_relations)
    print(f"[extract_relations] Wrote {len(all_relations)} relations to {out_path}")
    return all_relations


if __name__ == "__main__":
    extract_relations()
