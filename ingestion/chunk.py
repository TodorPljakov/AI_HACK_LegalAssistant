"""Article- and paragraph-level chunking for Macedonian legislation."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

# Matches normalized article headers like "Член 100" or "Член 100-а"
ARTICLE_SPLIT_RE = re.compile(r"(?m)^Член\s+(\d+(?:-[а-шa-z])?)\s*$")

# Matches Macedonian paragraph prefixes "(1) ...", "(2) ..." at line starts
PARAGRAPH_SPLIT_RE = re.compile(r"(?m)^\((\d+)\)\s+")


@dataclass
class LegalMetadata:
    """Document-level metadata attached to each extracted legal chunk."""

    law_id: str
    law_title: str
    source: str = "LDBIS"
    version: str = "consolidated"
    publication_date: str | None = None
    valid_from: str | None = None
    valid_until: str | None = None
    source_url: str | None = None


def _build_chunk_record(
    meta: LegalMetadata,
    article: str,
    paragraph: str | None,
    text: str,
) -> dict[str, Any]:
    par_slug = f"par_{paragraph}" if paragraph else "full"
    chunk_id = f"{meta.law_id}__art_{article}__{par_slug}"
    record = {
        "chunk_id": chunk_id,
        "law_id": meta.law_id,
        "law_title": meta.law_title,
        "article": article,
        "paragraph": paragraph,
        "text": text.strip(),
        **{
            k: v
            for k, v in asdict(meta).items()
            if k not in {"law_id", "law_title"}
        },
    }
    return record


def split_paragraphs(article_body: str) -> list[tuple[str | None, str]]:
    """Split an article body into (paragraph_number, text) tuples."""
    matches = list(PARAGRAPH_SPLIT_RE.finditer(article_body))
    if not matches:
        clean = article_body.strip()
        return [(None, clean)] if clean else []

    paragraphs: list[tuple[str | None, str]] = []
    # Preserve any lead-in sentence before (1) by attaching it to paragraph 1 or as intro
    preamble = article_body[: matches[0].start()].strip()

    for idx, match in enumerate(matches):
        par_num = match.group(1)
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(article_body)
        body = re.sub(r"\s+", " ", article_body[start:end]).strip()
        if idx == 0 and preamble:
            body = f"{preamble} {body}".strip()
        if body:
            paragraphs.append((par_num, body))

    return paragraphs


def chunk_law_text(normalized_text: str, meta: LegalMetadata) -> list[dict[str, Any]]:
    """Split normalized Macedonian law text into article/paragraph JSON-serializable records."""
    matches = list(ARTICLE_SPLIT_RE.finditer(normalized_text))
    if not matches:
        clean = re.sub(r"\s+", " ", normalized_text).strip()
        if not clean:
            return []
        return [_build_chunk_record(meta, article="0", paragraph=None, text=clean)]

    chunks: list[dict[str, Any]] = []
    for idx, match in enumerate(matches):
        article_num = match.group(1)
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(normalized_text)
        article_body = normalized_text[start:end].strip()
        for par_num, par_text in split_paragraphs(article_body):
            chunks.append(_build_chunk_record(meta, article_num, par_num, par_text))

    return chunks
