"""Generate the AXTI investment research memo from extracted facts/relations.

Uses the OpenAI API (prompts/memo_generation.md) when configured to
synthesize a narrative memo. Otherwise falls back to a template-based memo
built directly from the facts.jsonl / relations.jsonl records, still
following the required section structure with full citations.
"""

import json

from config import (
    COMPANY_NAME,
    FACTS_PATH,
    MEMO_PATH,
    PROMPTS_DIR,
    RELATIONS_PATH,
    TICKER,
    ensure_dirs,
    llm_available,
)
from utils import call_llm_text, read_jsonl

AI_KEYWORDS = [
    "ai", "artificial intelligence", "data center", "optical", "semiconductor",
    "substrate", "compound semiconductor", "power device", "advanced material",
]


def _load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def _cite(record: dict) -> str:
    record_id = record.get("fact_id") or record.get("relation_id", "")
    return f"[{record_id} | {record.get('source_file', '')} | {record.get('chunk_id', '')}]"


def _is_ai_relevant(text: str) -> bool:
    lowered = text.lower()
    return any(kw in lowered for kw in AI_KEYWORDS)


def _build_llm_memo(facts: list[dict], relations: list[dict]) -> str | None:
    system_prompt = _load_prompt("memo_generation.md")
    payload = {
        "ticker": TICKER,
        "company": COMPANY_NAME,
        "facts": facts,
        "relations": relations,
    }
    user_prompt = json.dumps(payload, ensure_ascii=False)
    return call_llm_text(system_prompt, user_prompt)


def _build_template_memo(facts: list[dict], relations: list[dict]) -> str:
    """Build the memo directly from facts/relations without an LLM.

    Groups records by fact_type/relation type into the required sections,
    citing every claim with [id | source_file | chunk_id].
    """
    by_type: dict[str, list[dict]] = {}
    for f in facts:
        by_type.setdefault(f["fact_type"], []).append(f)

    rel_by_type: dict[str, list[dict]] = {}
    for r in relations:
        rel_by_type.setdefault(r["relation"], []).append(r)

    ai_facts = [f for f in facts if _is_ai_relevant(f["claim"] + " " + f["evidence"])]
    ai_relations = [
        r for r in relations
        if _is_ai_relevant(r["object"] + " " + r["evidence"])
        or r["relation"] in {"exposed_to", "benefits_from"}
    ]

    lines: list[str] = []
    lines.append(f"# {TICKER} Market Intelligence Memo")
    lines.append("")

    # 1. Executive Summary
    lines.append("## 1. Executive Summary")
    product_facts = by_type.get("product", [])[:2]
    if product_facts:
        summary_bits = "; ".join(f"{f['claim']} {_cite(f)}" for f in product_facts)
        lines.append(f"{COMPANY_NAME} ({TICKER}): {summary_bits}")
    else:
        lines.append(f"{COMPANY_NAME} ({TICKER}) is profiled below based on the available evidence base.")
    if ai_facts or ai_relations:
        lines.append(
            "The evidence base indicates AI-infrastructure-adjacent exposure (see Section 4) rather than "
            "direct AI chip production."
        )
    lines.append("")

    # 2. Company Position
    lines.append("## 2. Company Position")
    for f in by_type.get("product", []) + by_type.get("market", []):
        lines.append(f"- {f['claim']} {_cite(f)}")
    if not by_type.get("product") and not by_type.get("market"):
        lines.append("- No product/market facts were extracted from the available evidence.")
    lines.append("")

    # 3. Supply-Chain Role
    lines.append("## 3. Supply-Chain Role")
    supply_relations = (
        rel_by_type.get("produces", [])
        + rel_by_type.get("supplies", [])
        + rel_by_type.get("depends_on", [])
        + rel_by_type.get("customer_of", [])
        + rel_by_type.get("supplier_of", [])
        + rel_by_type.get("competes_with", [])
        + by_type.get("supplier", [])
        + by_type.get("customer", [])
        + by_type.get("competitor", [])
    )
    for r in supply_relations:
        if "relation" in r:
            lines.append(f"- {r['subject']} {r['relation']} {r['object']} {_cite(r)}")
        else:
            lines.append(f"- {r['claim']} {_cite(r)}")
    if not supply_relations:
        lines.append("- No supply-chain relations were extracted from the available evidence.")
    lines.append("")

    # 4. AI Infrastructure Exposure
    lines.append("## 4. AI Infrastructure Exposure")
    if ai_facts or ai_relations:
        for f in ai_facts:
            lines.append(f"- {f['claim']} {_cite(f)}")
        for r in ai_relations:
            lines.append(f"- {r['subject']} {r['relation']} {r['object']} {_cite(r)}")
    else:
        lines.append("- No explicit AI infrastructure exposure was found in the available evidence.")
    lines.append("")

    # 5. Bull Case
    lines.append("## 5. Bull Case")
    catalysts = by_type.get("catalyst", []) + rel_by_type.get("benefits_from", [])
    for c in catalysts:
        if "relation" in c:
            lines.append(f"- {c['subject']} {c['relation']} {c['object']} {_cite(c)}")
        else:
            lines.append(f"- {c['claim']} {_cite(c)}")
    if not catalysts:
        lines.append("- No explicit growth catalysts were extracted from the available evidence.")
    lines.append("")

    # 6. Bear Case
    lines.append("## 6. Bear Case")
    risks_for_bear = by_type.get("risk", [])[:5] + rel_by_type.get("at_risk_from", [])[:5]
    for r in risks_for_bear:
        if "relation" in r:
            lines.append(f"- {r['subject']} {r['relation']} {r['object']} {_cite(r)}")
        else:
            lines.append(f"- {r['claim']} {_cite(r)}")
    if not risks_for_bear:
        lines.append("- No explicit headwinds were extracted from the available evidence.")
    lines.append("")

    # 7. Key Risks
    lines.append("## 7. Key Risks")
    all_risks = by_type.get("risk", []) + rel_by_type.get("at_risk_from", [])
    for r in all_risks:
        if "relation" in r:
            lines.append(f"- {r['subject']} {r['relation']} {r['object']} {_cite(r)}")
        else:
            lines.append(f"- {r['claim']} {_cite(r)}")
    if not all_risks:
        lines.append("- No explicit risks were extracted from the available evidence.")
    lines.append("")

    # 8. Evidence Table
    lines.append("## 8. Evidence Table")
    lines.append("| ID | Type | Claim/Relation | Source File | Chunk ID | Confidence |")
    lines.append("|---|---|---|---|---|---|")
    for f in facts:
        claim = f["claim"].replace("|", "/").replace("\n", " ")[:120]
        lines.append(
            f"| {f['fact_id']} | {f['fact_type']} | {claim} | {f['source_file']} | {f['chunk_id']} | {f['confidence']} |"
        )
    for r in relations:
        rel_text = f"{r['subject']} {r['relation']} {r['object']}".replace("|", "/").replace("\n", " ")[:120]
        lines.append(
            f"| {r['relation_id']} | {r['relation']} | {rel_text} | {r['source_file']} | {r['chunk_id']} | {r['confidence']} |"
        )
    if not facts and not relations:
        lines.append("| - | - | No evidence extracted | - | - | - |")
    lines.append("")

    # 9. Confidence and Limitations
    lines.append("## 9. Confidence and Limitations")
    n_sources = len({f["source_file"] for f in facts} | {r["source_file"] for r in relations})
    lines.append(
        f"- This memo is generated from {len(facts)} extracted facts and {len(relations)} extracted relations "
        f"drawn from {n_sources} source document(s) under data/raw/{TICKER}/."
    )
    lines.append(
        "- Coverage is limited to the documents currently ingested; adding more filings, transcripts, and "
        "third-party sources would materially improve completeness."
    )
    lines.append(
        "- This is a market intelligence and supply-chain research artifact, not investment advice and not "
        "a stock price prediction."
    )
    lines.append("")

    return "\n".join(lines)


def generate_memo(facts_path=FACTS_PATH, relations_path=RELATIONS_PATH, out_path=MEMO_PATH) -> str:
    """Generate the investment memo and write it to out_path. Returns the
    memo text.
    """
    ensure_dirs()
    facts = read_jsonl(facts_path)
    relations = read_jsonl(relations_path)

    memo_text = None
    if llm_available():
        memo_text = _build_llm_memo(facts, relations)

    if memo_text is None:
        memo_text = _build_template_memo(facts, relations)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(memo_text, encoding="utf-8")
    print(f"[generate_memo] Wrote memo ({len(facts)} facts, {len(relations)} relations) -> {out_path}")
    return memo_text


if __name__ == "__main__":
    generate_memo()
