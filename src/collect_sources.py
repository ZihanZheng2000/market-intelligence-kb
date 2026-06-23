"""Source collection layer.

Minimum supported path: a human (or another script) drops .txt, .html, .md,
or .pdf files into data/raw/<TICKER>/ and the rest of the pipeline picks
them up from there. This module also offers an optional, best-effort SEC
EDGAR downloader for 10-K/10-Q filings; if network access or parsing fails,
it fails gracefully and the local-files path still works.
"""

import json
import time
from pathlib import Path
from typing import Optional

import requests

from config import COMPANY_NAME, RAW_COMPANY_DIR, SEC_EDGAR_USER_AGENT, TICKER, ensure_dirs

SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_ARCHIVES_BASE = "https://www.sec.gov/Archives/edgar/data"


def list_local_sources(raw_dir: Path = RAW_COMPANY_DIR) -> list[Path]:
    """Return all supported local source files under raw_dir.

    Supported extensions: .txt, .html, .htm, .md, .pdf
    """
    if not raw_dir.exists():
        return []
    exts = {".txt", ".html", ".htm", ".md", ".pdf"}
    return sorted(p for p in raw_dir.rglob("*") if p.is_file() and p.suffix.lower() in exts)


def _lookup_cik(ticker: str) -> Optional[str]:
    """Look up a company's 10-digit zero-padded CIK from its ticker via SEC's
    public ticker map. Returns None on any failure (network, parsing, not found).
    """
    headers = {"User-Agent": SEC_EDGAR_USER_AGENT}
    try:
        resp = requests.get(SEC_TICKER_MAP_URL, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, json.JSONDecodeError):
        return None

    for entry in data.values():
        if entry.get("ticker", "").upper() == ticker.upper():
            return str(entry["cik_str"]).zfill(10)
    return None


def fetch_sec_filings(
    ticker: str = TICKER,
    forms: tuple[str, ...] = ("10-K", "10-Q"),
    limit: int = 4,
    out_dir: Path = RAW_COMPANY_DIR,
) -> list[Path]:
    """Best-effort download of recent SEC filings (10-K/10-Q) for a ticker.

    TODO (optional / not required for the demo to run):
      - This currently fetches the filing *index* pages and primary document
        HTML for the most recent `limit` filings matching `forms`.
      - It does not paginate beyond the first page of `submissions` results.
      - It does not deduplicate against already-downloaded filings beyond a
        simple file-exists check.
      - Rate limiting: SEC asks for <= 10 requests/sec with a descriptive
        User-Agent (set via SEC_EDGAR_USER_AGENT env var). This function adds
        a small delay between requests to stay well under that limit.

    Returns the list of local file paths written. Returns an empty list and
    prints a warning if anything goes wrong (no network, SEC layout change,
    etc.) so the rest of the pipeline can fall back to local files only.
    """
    ensure_dirs()
    out_dir.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": SEC_EDGAR_USER_AGENT}

    cik = _lookup_cik(ticker)
    if cik is None:
        print(f"[collect_sources] Could not resolve CIK for ticker {ticker!r}; skipping SEC fetch.")
        return []

    try:
        resp = requests.get(SEC_SUBMISSIONS_URL.format(cik=cik), headers=headers, timeout=15)
        resp.raise_for_status()
        submissions = resp.json()
    except (requests.RequestException, json.JSONDecodeError) as exc:
        print(f"[collect_sources] Failed to fetch SEC submissions for {ticker}: {exc}")
        return []

    recent = submissions.get("filings", {}).get("recent", {})
    forms_list = recent.get("form", [])
    accession_list = recent.get("accessionNumber", [])
    primary_doc_list = recent.get("primaryDocument", [])
    filing_dates = recent.get("filingDate", [])

    written: list[Path] = []
    count = 0
    for form, accession, primary_doc, filing_date in zip(
        forms_list, accession_list, primary_doc_list, filing_dates
    ):
        if form not in forms:
            continue
        if count >= limit:
            break

        accession_nodash = accession.replace("-", "")
        doc_url = f"{SEC_ARCHIVES_BASE}/{int(cik)}/{accession_nodash}/{primary_doc}"
        out_name = f"{ticker}_{form.replace('/', '-')}_{filing_date}.html"
        out_path = out_dir / out_name

        if out_path.exists():
            count += 1
            continue

        try:
            doc_resp = requests.get(doc_url, headers=headers, timeout=20)
            doc_resp.raise_for_status()
            out_path.write_text(doc_resp.text, encoding="utf-8")
            written.append(out_path)
            print(f"[collect_sources] Downloaded {form} ({filing_date}) -> {out_path}")
        except requests.RequestException as exc:
            print(f"[collect_sources] Failed to download {doc_url}: {exc}")

        count += 1
        time.sleep(0.2)  # stay well under SEC's rate limit

    return written


if __name__ == "__main__":
    print(f"Local sources for {TICKER}:")
    for p in list_local_sources():
        print(f"  - {p}")
    print(f"\nCompany: {COMPANY_NAME}")
    print("To attempt an SEC EDGAR fetch, call fetch_sec_filings() explicitly.")
