# Market Intelligence KB

**An evidence-backed market intelligence system for public-company supply-chain discovery and investment research.**

## What this is — and isn't

This project is **not** a stock price prediction tool. It does not forecast prices,
generate buy/sell signals, or model returns.

Instead, it:

- Ingests public documents about a company (filings, website content, transcripts).
- Extracts **structured, source-cited facts** and **supply-chain relations**.
- Builds a small, searchable **knowledge base** (vector index + relationship graph)
  over that evidence.
- Answers questions and generates an **investment research memo** where every major
  claim is traceable back to a specific fact/relation ID, source file, and text chunk.

The demo company is **AXT, Inc. (NASDAQ: AXTI)**, a compound semiconductor substrate
maker, used to answer the question: *"What is AXTI's role in the AI infrastructure
supply chain?"*

## Why this approach

Investment research is only as trustworthy as its citations. Rather than asking an
LLM to "tell me about AXTI" and hoping it doesn't hallucinate, this pipeline:

1. Chunks real source documents with metadata preserved.
2. Extracts atomic facts/relations that each point back to the exact chunk and file
   they came from.
3. Only lets the memo-generation step write claims it can cite.

If no documents are ingested, or no OpenAI API key is configured, the pipeline still
runs end-to-end using rule-based fallbacks — it just produces a thinner, more
literal evidence base instead of failing.

## Project structure

```
market-intelligence-kb/
  README.md
  requirements.txt
  .env.example
  data/
    raw/AXTI/                 # drop source documents here (.txt/.html/.md/.pdf)
    processed/AXTI/           # chunks.jsonl, facts.jsonl, relations.jsonl, vector_db/
  outputs/AXTI/                # investment_memo.md, supply_chain_graph.{graphml,png}
  prompts/                     # LLM prompt specs for extraction + memo generation
  src/                         # pipeline stages (see below)
  app/streamlit_app.py         # minimal UI
```

Pipeline stages in `src/`:

| File | Purpose |
|---|---|
| `config.py` | Paths, constants, env var access |
| `collect_sources.py` | Lists local source files; optional best-effort SEC EDGAR fetch |
| `parse_documents.py` | Converts raw docs to clean text, splits into ~800-1200 word chunks |
| `extract_facts.py` | Extracts structured facts (OpenAI if configured, else rule-based) |
| `extract_relations.py` | Extracts supply-chain/market relation triples |
| `build_vector_db.py` | Indexes chunks/facts/relations (ChromaDB if available, else TF-IDF) |
| `build_graph.py` | Builds a NetworkX supply-chain graph, saves `.graphml` + `.png` |
| `query_kb.py` | `answer_question(question)` — retrieval + cited answer synthesis |
| `generate_memo.py` | Generates the full cited investment memo |
| `run_demo.py` | Runs the entire pipeline end-to-end |

## Setup

```bash
cd market-intelligence-kb
python -m venv .venv
source .venv/bin/activate   # on Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# Optionally edit .env and set OPENAI_API_KEY to enable LLM-based extraction
# and synthesis. Without it, the pipeline uses rule-based fallbacks.
```

No API key is required to run the demo — it will just use simpler, deterministic
extraction logic instead of an LLM.

## Adding AXTI documents

Drop any of the following into `data/raw/AXTI/`:

- `.txt` / `.md` — plain text or markdown notes
- `.html` / `.htm` — saved web pages (company website, IR pages, news)
- `.pdf` — filings, investor decks, transcripts

A sample `axti_company_overview.txt` is included so the demo works out of the box.
**This sample file is synthetic demo content, not a real SEC filing** — it was
written to exercise the pipeline end-to-end and is directionally accurate at a
high level, but specific figures, quotes, and named customers/competitors in it
are illustrative, not verified. Replace it with AXTI's actual 10-K/10-Q filings
(downloaded manually from SEC EDGAR, or via `collect_sources.fetch_sec_filings()`
— see below) before treating any generated memo as real research output.

Filenames containing `10-k`, `10-q`, `transcript`, or `website`/`overview` are used
to infer `source_type`; anything else is tagged `unknown`.

### Optional: SEC EDGAR auto-fetch

`collect_sources.py` includes a best-effort `fetch_sec_filings()` function that
looks up AXTI's CIK and downloads its most recent 10-K/10-Q filings into
`data/raw/AXTI/`. It is not wired into `run_demo.py` by default (to keep the demo
offline-friendly); call it explicitly if you want live filings:

```bash
python -c "from collect_sources import fetch_sec_filings; fetch_sec_filings()"
```

Set `SEC_EDGAR_USER_AGENT` in `.env` to a real contact email — SEC requires a
descriptive User-Agent header on EDGAR requests.

## Running the demo

```bash
python src/run_demo.py
```

This runs the full pipeline: parse → extract facts → extract relations → build
vector index → build graph → generate memo → print answers to example questions.

Outputs produced:

```
data/processed/AXTI/chunks.jsonl
data/processed/AXTI/facts.jsonl
data/processed/AXTI/relations.jsonl
data/processed/AXTI/vector_db/
outputs/AXTI/investment_memo.md
outputs/AXTI/supply_chain_graph.graphml
outputs/AXTI/supply_chain_graph.png
```

## Example questions

- What is AXTI's role in the AI infrastructure supply chain?
- Is AXTI a direct AI chip company?
- What are AXTI's main risks?
- What markets does AXTI serve?
- What evidence supports AXTI's AI infrastructure exposure?

You can ask these (or your own questions) programmatically:

```python
from query_kb import answer_question
result = answer_question("What is AXTI's role in the AI infrastructure supply chain?")
print(result["answer"])
```

Or interactively:

```bash
streamlit run app/streamlit_app.py
```

## Output examples

`facts.jsonl` (one fact per line):

```json
{"fact_id": "AXTI_FACT_0012", "ticker": "AXTI", "fact_type": "product",
 "claim": "AXT manufactures indium phosphide (InP) substrates used in optical components.",
 "evidence": "AXT also manufactures InP substrates, which are critical raw materials for high-speed optical communication components...",
 "source_file": "axti_company_overview.txt", "chunk_id": "AXTI_chunk_0001", "confidence": "high"}
```

`relations.jsonl`:

```json
{"relation_id": "AXTI_REL_0007", "subject": "AXTI", "relation": "exposed_to",
 "object": "AI infrastructure data center demand",
 "evidence": "growth in AI-related data center buildouts is expected to increase demand for indium phosphide substrates...",
 "source_file": "axti_company_overview.txt", "chunk_id": "AXTI_chunk_0001", "confidence": "medium"}
```

`investment_memo.md` excerpt:

```markdown
## 4. AI Infrastructure Exposure
- AXTI is exposed_to AI infrastructure data center demand [AXTI_REL_0007 | axti_company_overview.txt | AXTI_chunk_0001]
- AXT does not design or manufacture AI chips, GPUs, or accelerators itself [AXTI_FACT_0019 | axti_company_overview.txt | AXTI_chunk_0001]
```

## Future roadmap

- Wire `fetch_sec_filings()` directly into `run_demo.py` behind a `--fetch-sec` flag.
- Multi-company support (parameterize ticker end-to-end instead of AXTI-only paths).
- Add a transcript ingestion path (earnings call PDFs/text) with speaker attribution.
- Cross-document fact reconciliation/deduplication (merge near-duplicate facts across
  filings into a single fact with multiple evidence citations).
- Richer graph analytics (centrality, shortest path from AXTI to "AI infrastructure"
  node) surfaced in the memo and Streamlit app.
- Confidence calibration: weight LLM- vs. rule-based extraction confidence differently.

## Code quality notes

- Every pipeline stage is a small, independently runnable script with a clear
  single responsibility and docstrings.
- All API keys are read from environment variables (`.env`, never committed) — see
  `.env.example`.
- Every stage degrades gracefully without an OpenAI key or without ChromaDB
  installed, so `python src/run_demo.py` always produces a complete, valid set of
  outputs.
