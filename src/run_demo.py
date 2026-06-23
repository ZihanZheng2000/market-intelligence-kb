"""End-to-end demo runner for the Market Intelligence KB pipeline.

Run with:
    python src/run_demo.py

Pipeline steps:
    1. Parse raw documents into chunks
    2. Extract facts
    3. Extract relations
    4. Build vector index
    5. Build supply-chain graph
    6. Generate investment memo
    7. Print answers to example questions
"""

from build_graph import build_and_save_graph
from build_vector_db import build_vector_db
from config import COMPANY_NAME, MEMO_PATH, TICKER, llm_available
from extract_facts import extract_facts
from extract_relations import extract_relations
from generate_memo import generate_memo
from parse_documents import parse_all_documents
from query_kb import answer_question

EXAMPLE_QUESTIONS = [
    "What is AXTI's role in the AI infrastructure supply chain?",
    "Is AXTI a direct AI chip company?",
    "What are AXTI's main risks?",
    "What markets does AXTI serve?",
    "What evidence supports AXTI's AI infrastructure exposure?",
]


def _section(title: str) -> None:
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def main() -> None:
    _section(f"Market Intelligence KB demo — {COMPANY_NAME} ({TICKER})")
    print(f"LLM mode: {'OpenAI API' if llm_available() else 'rule-based / template fallback (no OPENAI_API_KEY set)'}")

    _section("Step 1/6: Parsing raw documents into chunks")
    chunks = parse_all_documents()
    print(f"-> {len(chunks)} chunks")

    _section("Step 2/6: Extracting facts")
    facts = extract_facts()
    print(f"-> {len(facts)} facts")

    _section("Step 3/6: Extracting relations")
    relations = extract_relations()
    print(f"-> {len(relations)} relations")

    _section("Step 4/6: Building vector index")
    backend = build_vector_db()
    print(f"-> backend: {backend}")

    _section("Step 5/6: Building supply-chain graph")
    graph = build_and_save_graph()
    print(f"-> {graph.number_of_nodes()} nodes, {graph.number_of_edges()} edges")

    _section("Step 6/6: Generating investment memo")
    generate_memo()
    print(f"-> memo written to {MEMO_PATH}")

    _section("Example question answers")
    for question in EXAMPLE_QUESTIONS:
        result = answer_question(question)
        print(f"\nQ: {question}")
        print(f"A: {result['answer']}")

    _section("Demo complete")
    print("Outputs:")
    print(f"  - data/processed/{TICKER}/chunks.jsonl")
    print(f"  - data/processed/{TICKER}/facts.jsonl")
    print(f"  - data/processed/{TICKER}/relations.jsonl")
    print(f"  - outputs/{TICKER}/investment_memo.md")
    print(f"  - outputs/{TICKER}/supply_chain_graph.graphml")
    print(f"  - outputs/{TICKER}/supply_chain_graph.png")


if __name__ == "__main__":
    main()
