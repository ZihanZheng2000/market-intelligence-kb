"""Minimal Streamlit UI for the AXTI Market Intelligence KB.

Run with:
    streamlit run app/streamlit_app.py

Lets a user ask a question, see the evidence-backed answer with citations,
inspect the supporting facts/relations, and view the generated memo.
"""

import sys
from pathlib import Path

import streamlit as st

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from config import COMPANY_NAME, MEMO_PATH, TICKER, VECTOR_DB_DIR  # noqa: E402
from query_kb import answer_question  # noqa: E402

st.set_page_config(page_title="Market Intelligence KB — AXTI", layout="wide")

st.title("Market Intelligence KB")
st.caption(f"Evidence-backed supply-chain & investment research — {COMPANY_NAME} ({TICKER})")

if not VECTOR_DB_DIR.exists() or not (VECTOR_DB_DIR / "backend.json").exists():
    st.warning(
        "No vector index found yet. Run `python src/run_demo.py` first to parse documents, "
        "extract facts/relations, and build the index."
    )

EXAMPLE_QUESTIONS = [
    "What is AXTI's role in the AI infrastructure supply chain?",
    "Is AXTI a direct AI chip company?",
    "What are AXTI's main risks?",
    "What markets does AXTI serve?",
    "What evidence supports AXTI's AI infrastructure exposure?",
]

question = st.text_input(
    "Ask a question about AXTI",
    value="What is AXTI's role in the AI infrastructure supply chain?",
)

cols = st.columns(len(EXAMPLE_QUESTIONS))
for col, eq in zip(cols, EXAMPLE_QUESTIONS):
    if col.button(eq, use_container_width=True):
        question = eq

if st.button("Ask", type="primary") or question:
    if question.strip():
        try:
            with st.spinner("Retrieving evidence and generating answer..."):
                result = answer_question(question)
        except FileNotFoundError as exc:
            st.error(str(exc))
        else:
            st.subheader("Answer")
            st.markdown(result["answer"])
            st.caption(f"Synthesized via {'OpenAI API' if result['used_llm'] else 'structured rule-based summary'}")

            st.subheader("Supporting Facts")
            if result["facts"]:
                for f in result["facts"]:
                    with st.expander(f"{f.get('fact_id', '')} — {f.get('fact_type', '')} ({f.get('confidence', '')})"):
                        st.write(f.get("claim", ""))
                        st.caption(f"Evidence: {f.get('evidence', '')}")
                        st.caption(f"Source: {f.get('source_file', '')} | {f.get('chunk_id', '')}")
            else:
                st.write("No supporting facts retrieved.")

            st.subheader("Supporting Relations")
            if result["relations"]:
                for r in result["relations"]:
                    with st.expander(
                        f"{r.get('relation_id', '')} — {r.get('subject', '')} "
                        f"{r.get('relation', '')} {r.get('object', '')}"
                    ):
                        st.caption(f"Evidence: {r.get('evidence', '')}")
                        st.caption(f"Source: {r.get('source_file', '')} | {r.get('chunk_id', '')}")
            else:
                st.write("No supporting relations retrieved.")

st.divider()
st.subheader("Investment Memo")
if MEMO_PATH.exists():
    with st.expander("Show full memo", expanded=False):
        st.markdown(MEMO_PATH.read_text(encoding="utf-8"))
else:
    st.info("No memo generated yet. Run `python src/run_demo.py` to generate it.")
