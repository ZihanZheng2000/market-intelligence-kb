"""Small shared helpers used across the extraction, indexing, and memo stages.

Not part of the required pipeline stages itself -- just JSONL I/O and a thin
OpenAI chat-completion wrapper so each stage doesn't reimplement them.
"""

import json
import re
from pathlib import Path
from typing import Optional

from config import OPENAI_API_KEY, OPENAI_MODEL, llm_available

# Common abbreviations that end in a period but don't end a sentence -- used
# by split_sentences() to avoid splitting mid-sentence on e.g. "AXT, Inc. is...".
_ABBREVIATIONS = {
    "inc", "co", "corp", "ltd", "mr", "mrs", "ms", "dr", "jr", "sr",
    "vs", "etc", "no", "u.s", "fig", "vol", "approx",
}


def split_sentences(text: str, min_length: int = 30) -> list[str]:
    """Split text into sentences on '.', '!', '?' boundaries, while avoiding
    false splits after common abbreviations (e.g. "AXT, Inc."). Sentences
    shorter than min_length characters are dropped as noise.
    """
    raw_pieces = re.split(r"(?<=[.!?])\s+", text.replace("\n", " "))

    sentences: list[str] = []
    buffer = ""
    for piece in raw_pieces:
        buffer = f"{buffer} {piece}".strip() if buffer else piece
        words = buffer.split()
        last_word = words[-1].rstrip(".").lower() if words else ""
        if last_word in _ABBREVIATIONS:
            continue  # likely an abbreviation, not a sentence end -- keep accumulating
        sentences.append(buffer)
        buffer = ""
    if buffer:
        sentences.append(buffer)

    return [s.strip() for s in sentences if len(s.strip()) > min_length]


def read_jsonl(path: Path) -> list[dict]:
    """Read a JSONL file into a list of dicts. Returns [] if missing/empty."""
    if not path.exists():
        return []
    records = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def write_jsonl(path: Path, records: list[dict]) -> None:
    """Write a list of dicts to a JSONL file, creating parent dirs as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def call_llm_json(system_prompt: str, user_prompt: str) -> Optional[list | dict]:
    """Call the OpenAI chat completions API and parse the response as JSON.

    Returns None if the LLM is not configured, the call fails, or the
    response is not valid JSON -- callers should fall back to rule-based
    logic in that case.
    """
    if not llm_available():
        return None

    try:
        from openai import OpenAI

        client = OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.0,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content
        return json.loads(content)
    except Exception as exc:  # network, auth, parsing, rate-limit, etc.
        print(f"[utils] LLM call failed, falling back to rule-based logic: {exc}")
        return None


def call_llm_text(system_prompt: str, user_prompt: str) -> Optional[str]:
    """Call the OpenAI chat completions API and return raw text content.

    Returns None if the LLM is not configured or the call fails.
    """
    if not llm_available():
        return None

    try:
        from openai import OpenAI

        client = OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
        )
        return response.choices[0].message.content
    except Exception as exc:
        print(f"[utils] LLM call failed, falling back to template logic: {exc}")
        return None
