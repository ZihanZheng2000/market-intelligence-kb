"""Parse raw AXTI source documents into clean, chunked text.

Reads every supported file under data/raw/AXTI/, converts it to plain text,
splits it into ~800-1200 word chunks, and writes the result (with metadata)
to data/processed/AXTI/chunks.jsonl for downstream fact/relation extraction
and indexing.
"""

import json
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader

from collect_sources import list_local_sources
from config import (
    CHUNK_MAX_WORDS,
    CHUNK_MIN_WORDS,
    CHUNK_TARGET_WORDS,
    CHUNKS_PATH,
    COMPANY_NAME,
    RAW_COMPANY_DIR,
    TICKER,
    ensure_dirs,
)


def _read_txt_or_md(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _read_html(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _read_pdf(path: Path) -> str:
    try:
        reader = PdfReader(str(path))
    except Exception as exc:  # malformed PDF
        print(f"[parse_documents] Failed to open PDF {path}: {exc}")
        return ""
    pages_text = []
    for page in reader.pages:
        try:
            pages_text.append(page.extract_text() or "")
        except Exception as exc:
            print(f"[parse_documents] Failed to extract a page from {path}: {exc}")
    return "\n".join(pages_text)


def document_to_text(path: Path) -> str:
    """Convert a single source document to clean plain text based on extension."""
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md"}:
        return _read_txt_or_md(path)
    if suffix in {".html", ".htm"}:
        return _read_html(path)
    if suffix == ".pdf":
        return _read_pdf(path)
    raise ValueError(f"Unsupported file type: {path}")


def infer_source_type(path: Path) -> str:
    """Best-effort guess of the document's source type from its filename."""
    name = path.name.lower()
    if "10-k" in name or "10k" in name:
        return "10-K"
    if "10-q" in name or "10q" in name:
        return "10-Q"
    if "transcript" in name or "call" in name:
        return "transcript"
    if "website" in name or "overview" in name or "ir" in name:
        return "website"
    if path.suffix.lower() in {".html", ".htm"}:
        return "website"
    return "unknown"


def split_into_chunks(
    text: str,
    target_words: int = CHUNK_TARGET_WORDS,
    min_words: int = CHUNK_MIN_WORDS,
    max_words: int = CHUNK_MAX_WORDS,
) -> list[str]:
    """Split text into chunks of roughly target_words, on paragraph boundaries.

    Paragraphs are accumulated into a chunk until adding another paragraph
    would exceed max_words, at which point the chunk is flushed. If a single
    paragraph itself exceeds max_words, it is hard-split on word boundaries.
    """
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not paragraphs:
        paragraphs = [text.strip()] if text.strip() else []

    chunks: list[str] = []
    current: list[str] = []
    current_words = 0

    def flush():
        nonlocal current, current_words
        if current:
            chunks.append("\n\n".join(current).strip())
        current = []
        current_words = 0

    for para in paragraphs:
        para_words = len(para.split())

        if para_words > max_words:
            flush()
            words = para.split()
            for i in range(0, len(words), target_words):
                chunks.append(" ".join(words[i : i + target_words]))
            continue

        if current_words + para_words > max_words and current_words >= min_words:
            flush()

        current.append(para)
        current_words += para_words

        if current_words >= target_words:
            flush()

    flush()
    return [c for c in chunks if c]


def parse_all_documents(
    raw_dir: Path = RAW_COMPANY_DIR,
    out_path: Path = CHUNKS_PATH,
    ticker: str = TICKER,
    company: str = COMPANY_NAME,
) -> list[dict]:
    """Parse every supported document under raw_dir into chunk records and
    write them as JSONL to out_path. Returns the list of chunk records.
    """
    ensure_dirs()
    sources = list_local_sources(raw_dir)
    if not sources:
        print(f"[parse_documents] No source documents found under {raw_dir}.")
        out_path.write_text("", encoding="utf-8")
        return []

    records: list[dict] = []
    chunk_counter = 0

    for path in sources:
        try:
            text = document_to_text(path)
        except ValueError as exc:
            print(f"[parse_documents] Skipping {path}: {exc}")
            continue

        if not text.strip():
            print(f"[parse_documents] No extractable text in {path}; skipping.")
            continue

        source_type = infer_source_type(path)
        chunks = split_into_chunks(text)

        for chunk_text in chunks:
            chunk_counter += 1
            records.append(
                {
                    "company": company,
                    "ticker": ticker,
                    "source_file": path.name,
                    "source_type": source_type,
                    "chunk_id": f"{ticker}_chunk_{chunk_counter:04d}",
                    "text": chunk_text,
                }
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"[parse_documents] Wrote {len(records)} chunks from {len(sources)} source file(s) to {out_path}")
    return records


if __name__ == "__main__":
    parse_all_documents()
