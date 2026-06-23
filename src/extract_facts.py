"""Extract structured facts from parsed AXTI document chunks.

Uses the OpenAI API (prompts/fact_extraction.md) when OPENAI_API_KEY is
configured. Otherwise falls back to a rule-based keyword/sentence extractor
so the pipeline still produces a usable facts.jsonl without any API key.
"""

from config import CHUNKS_PATH, FACTS_PATH, PROMPTS_DIR, TICKER, ensure_dirs, llm_available
from utils import call_llm_json, read_jsonl, split_sentences, write_jsonl

VALID_FACT_TYPES = {
    "product",
    "market",
    "customer",
    "supplier",
    "competitor",
    "financial",
    "risk",
    "catalyst",
    "other",
}
VALID_CONFIDENCE = {"high", "medium", "low"}

# Keyword -> fact_type heuristics for the rule-based fallback extractor.
_RULE_KEYWORDS: list[tuple[str, list[str]]] = [
    ("risk", ["risk", "export control", "export restriction", "concentration", "geopolitical", "regulatory"]),
    ("catalyst", ["growth driver", "catalyst", "demand for", "increase demand", "expected to increase", "upgrade cycle"]),
    ("customer", ["customer", "customers"]),
    ("supplier", ["supplier", "depends on", "raw material", "sourced from", "joint venture"]),
    ("competitor", ["competitor", "competes", "competitive"]),
    ("financial", ["revenue", "margin", "net loss", "net income", "million"]),
    ("market", ["market", "industry", "end market", "data center", "data centers", "telecommunications"]),
    ("product", ["produces", "manufactures", "substrate", "designs", "develops"]),
]

_AI_KEYWORDS = [
    "ai infrastructure",
    "artificial intelligence",
    "data center",
    "data centers",
    "optical communication",
    "optical transceiver",
    "semiconductor",
    "compound semiconductor",
    "substrate",
    "power device",
    "advanced materials",
]


def _load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def _classify_sentence(sentence: str) -> str:
    lowered = sentence.lower()
    for fact_type, keywords in _RULE_KEYWORDS:
        if any(kw in lowered for kw in keywords):
            return fact_type
    return "other"


def _rule_based_extract(chunk_text: str) -> list[dict]:
    """Extract candidate facts from a chunk using keyword-driven sentence
    classification. Used when no OpenAI API key is configured.
    """
    facts = []
    for sentence in split_sentences(chunk_text):
        fact_type = _classify_sentence(sentence)
        lowered = sentence.lower()

        # Only keep sentences that hit a known keyword category, or that
        # mention AI-infrastructure-relevant terms even if otherwise generic.
        is_ai_relevant = any(kw in lowered for kw in _AI_KEYWORDS)
        if fact_type == "other" and not is_ai_relevant:
            continue

        confidence = "medium"
        if any(verb in lowered for verb in ["stated", "disclosed", "reported", "produces", "manufactures"]):
            confidence = "high"

        facts.append(
            {
                "fact_type": fact_type,
                "claim": sentence,
                "evidence": sentence,
                "confidence": confidence,
            }
        )
    return facts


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
    facts = result.get("facts", []) if isinstance(result, dict) else result
    if not isinstance(facts, list):
        return None
    return facts


def _validate_fact(fact: dict) -> bool:
    if fact.get("fact_type") not in VALID_FACT_TYPES:
        fact["fact_type"] = "other"
    if fact.get("confidence") not in VALID_CONFIDENCE:
        fact["confidence"] = "low"
    return bool(fact.get("claim")) and bool(fact.get("evidence"))


def extract_facts(chunks_path=CHUNKS_PATH, out_path=FACTS_PATH, ticker: str = TICKER) -> list[dict]:
    """Extract facts from all chunks in chunks_path and write them to out_path.

    Returns the list of fact records written.
    """
    ensure_dirs()
    chunks = read_jsonl(chunks_path)
    if not chunks:
        print(f"[extract_facts] No chunks found at {chunks_path}; nothing to extract.")
        write_jsonl(out_path, [])
        return []

    use_llm = llm_available()
    system_prompt = _load_prompt("fact_extraction.md") if use_llm else None
    print(f"[extract_facts] Extracting facts from {len(chunks)} chunks using "
          f"{'OpenAI API' if use_llm else 'rule-based fallback'}.")

    all_facts: list[dict] = []
    fact_counter = 0

    for chunk in chunks:
        raw_facts: list[dict] | None = None
        if use_llm:
            raw_facts = _llm_extract(chunk, system_prompt)
        if raw_facts is None:
            raw_facts = _rule_based_extract(chunk["text"])

        for raw_fact in raw_facts:
            if not _validate_fact(raw_fact):
                continue
            fact_counter += 1
            all_facts.append(
                {
                    "fact_id": f"{ticker}_FACT_{fact_counter:04d}",
                    "ticker": chunk["ticker"],
                    "fact_type": raw_fact["fact_type"],
                    "claim": raw_fact["claim"],
                    "evidence": raw_fact["evidence"],
                    "source_file": chunk["source_file"],
                    "chunk_id": chunk["chunk_id"],
                    "confidence": raw_fact["confidence"],
                }
            )

    write_jsonl(out_path, all_facts)
    print(f"[extract_facts] Wrote {len(all_facts)} facts to {out_path}")
    return all_facts


if __name__ == "__main__":
    extract_facts()
