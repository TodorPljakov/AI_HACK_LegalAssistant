"""Import a small EUR-Lex subset (multi_eurlex JSONL) into the project's chunk JSONL format.

Usage:
  python -m ingestion.eurlex_import --input "C:\\Users\\-fvc\\Desktop\\multi_eurlex\\dev.jsonl" --output data/processed/eurlex.jsonl --limit 300
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Iterable

from ingestion.normalize import normalize_legal_text as normalize_text


def _split_articles(text: str) -> list[tuple[str, str]]:
    """Split EU act text into (article_label, body) chunks; fallback to size blocks."""
    # Find article markers
    matches = list(re.finditer(r"(?im)^(Article\s+\d+[a-zA-Z]?)\b", text))
    if len(matches) < 2:
        return []
    parts: list[tuple[str, str]] = []
    for i, m in enumerate(matches):
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        label = m.group(1).strip()
        body = text[start:end].strip()
        if body:
            parts.append((label, body))
    return parts


def _size_chunks(text: str, max_chars: int = 1800) -> list[str]:
    text = normalize_text(text)
    if not text:
        return []
    paras = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    if not paras:
        paras = [text]
    chunks: list[str] = []
    buf = ""
    for p in paras:
        if len(p) > max_chars:
            if buf:
                chunks.append(buf.strip())
                buf = ""
            for i in range(0, len(p), max_chars):
                chunks.append(p[i:i + max_chars].strip())
            continue
        candidate = f"{buf}\n\n{p}".strip() if buf else p
        if len(candidate) <= max_chars:
            buf = candidate
        else:
            if buf:
                chunks.append(buf.strip())
            buf = p
    if buf:
        chunks.append(buf.strip())
    return chunks


def _iter_eurlex(path: Path, limit: int) -> Iterable[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        for i, line in enumerate(f):
            if i >= limit:
                break
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def _guess_title(text: str, celex_id: str) -> str:
    # Prefer a line that looks like an act title.
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    best = ""
    for line in lines[:12]:
        if len(line) < 10:
            continue
        upper = line.upper()
        if any(k in upper for k in ["REGULATION", "DIRECTIVE", "DECISION", "RECOMMENDATION", "OPINION", "CONVENTION"]):
            best = line
            break
        if not best:
            best = line
    if not best:
        best = f"EU Legal Act {celex_id}"
    return (best[:180] + "...") if len(best) > 180 else best


def convert_record(obj: dict[str, Any]) -> list[dict[str, Any]]:
    celex = str(obj.get("celex_id") or obj.get("celex") or "unknown")
    pub_date = obj.get("publication_date")
    text_map = obj.get("text") or {}
    if isinstance(text_map, str):
        text = text_map
    else:
        text = text_map.get("en") or next(iter(text_map.values()), "")
    text = normalize_text(text)
    if not text:
        return []

    title = _guess_title(text, celex)
    law_id = f"eu_{celex.lower()}"
    source = f"EUR-Lex (CELEX:{celex})"
    url = f"https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:{celex}"

    article_parts = _split_articles(text)
    chunks: list[dict[str, Any]] = []

    if article_parts:
        for art_label, body in article_parts:
            # keep articles reasonably sized
            bodies = _size_chunks(body, max_chars=1800) if len(body) > 2000 else [normalize_text(body)]
            for idx, b in enumerate(bodies, start=1):
                if not b:
                    continue
                paragraph = str(idx) if len(bodies) > 1 else None
                chunks.append({
                    "chunk_id": f"{law_id}:{art_label.lower().replace(' ', '_')}" + (f":{idx}" if paragraph else ""),
                    "law_id": law_id,
                    "law_title": title,
                    "jurisdiction": "EU",
                    "article": art_label,
                    "paragraph": paragraph,
                    "text": b,
                    "keywords": ["eu", "eur-lex", celex.lower()],
                    "source": source,
                    "source_url": url,
                    "version": "eurlex",
                    "valid_from": pub_date,
                    "valid_until": None,
                })
    else:
        # fallback: chunk by size
        bodies = _size_chunks(text, max_chars=1800)
        for idx, b in enumerate(bodies[:8], start=1):  # cap to avoid huge docs
            chunks.append({
                "chunk_id": f"{law_id}:part:{idx}",
                "law_id": law_id,
                "law_title": title,
                "jurisdiction": "EU",
                "article": f"Part {idx}",
                "paragraph": None,
                "text": b,
                "keywords": ["eu", "eur-lex", celex.lower()],
                "source": source,
                "source_url": url,
                "version": "eurlex",
                "valid_from": pub_date,
                "valid_until": None,
            })

    # cap per document to keep index manageable
    return chunks[:20]


def main() -> None:
    parser = argparse.ArgumentParser(description="Import EUR-Lex subset into chunk JSONL.")
    parser.add_argument("--input", required=True, help="Path to multi_eurlex dev/test/train jsonl")
    parser.add_argument("--output", default="data/processed/eurlex.jsonl", help="Output JSONL path")
    parser.add_argument("--limit", type=int, default=300, help="Max number of EUR-Lex records to import")
    args = parser.parse_args()

    in_path = Path(args.input)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    total = 0
    docs = 0
    with out_path.open("w", encoding="utf-8") as out:
        for obj in _iter_eurlex(in_path, args.limit):
            chunks = convert_record(obj)
            if not chunks:
                continue
            docs += 1
            for ch in chunks:
                out.write(json.dumps(ch, ensure_ascii=False) + "\n")
                total += 1
    print(f"Imported {docs} EUR-Lex docs -> {total} chunks into {out_path}")


if __name__ == "__main__":
    main()
