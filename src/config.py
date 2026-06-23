"""Shared configuration and paths for the Market Intelligence KB project.

Centralizes file paths, demo constants, and environment-variable access so
every pipeline stage (parsing, extraction, indexing, graph, memo) agrees on
where data lives and which company/ticker the demo is built around.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# --- Project paths -----------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
PROMPTS_DIR = PROJECT_ROOT / "prompts"

# --- Demo company constants --------------------------------------------

COMPANY_NAME = "AXT, Inc."
TICKER = "AXTI"

RAW_COMPANY_DIR = RAW_DIR / TICKER
PROCESSED_COMPANY_DIR = PROCESSED_DIR / TICKER
OUTPUTS_COMPANY_DIR = OUTPUTS_DIR / TICKER
VECTOR_DB_DIR = PROCESSED_COMPANY_DIR / "vector_db"

CHUNKS_PATH = PROCESSED_COMPANY_DIR / "chunks.jsonl"
FACTS_PATH = PROCESSED_COMPANY_DIR / "facts.jsonl"
RELATIONS_PATH = PROCESSED_COMPANY_DIR / "relations.jsonl"

GRAPH_GRAPHML_PATH = OUTPUTS_COMPANY_DIR / "supply_chain_graph.graphml"
GRAPH_PNG_PATH = OUTPUTS_COMPANY_DIR / "supply_chain_graph.png"
MEMO_PATH = OUTPUTS_COMPANY_DIR / "investment_memo.md"

# --- Chunking parameters -------------------------------------------------

CHUNK_TARGET_WORDS = 1000
CHUNK_MIN_WORDS = 800
CHUNK_MAX_WORDS = 1200

# --- OpenAI / LLM configuration -----------------------------------------

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
SEC_EDGAR_USER_AGENT = os.getenv("SEC_EDGAR_USER_AGENT", "market-intelligence-kb research@example.com")


def llm_available() -> bool:
    """Return True if an OpenAI API key is configured."""
    return bool(OPENAI_API_KEY)


def ensure_dirs() -> None:
    """Create all directories the pipeline writes to, if they don't exist."""
    for d in [
        RAW_COMPANY_DIR,
        PROCESSED_COMPANY_DIR,
        OUTPUTS_COMPANY_DIR,
        VECTOR_DB_DIR,
        PROMPTS_DIR,
    ]:
        d.mkdir(parents=True, exist_ok=True)
