"""Text normalization utilities for Macedonian legal documents."""

from __future__ import annotations

import re
import unicodedata

# Common noisy lines in Official Gazette / LDBIS exports (page numbers, separator bars, gazette headers)
_NOISE_LINE_PATTERNS = (
    re.compile(r"^\s*[-_=]{3,}\s*$"),
    re.compile(r"^\s*Стр\.?\s*\d+\s*(од\s*\d+)?\s*$", re.IGNORECASE),
    re.compile(r"^\s*\d+\s+од\s+\d+\s*$", re.IGNORECASE),
    re.compile(r"^\s*Службен весник на (?:РМ|РСМ|Република (?:Северна )?Македонија).*$", re.IGNORECASE),
    re.compile(r"^\s*\d{8,}\s*$"),
    re.compile(r"^\s*\d+\s*$"),
)

# Match standalone Macedonian article headers ("Член 12", "Член 12-а", "ЧЛЕН 12")
# without accidentally splitting wrapped prose lines starting with "член 6 од овој закон".
_ARTICLE_HEADER_RE = re.compile(
    r"^\s*(?:Член|ЧЛЕН|Чл\.?)\s+(\d+(?:-[а-шa-zА-ШA-Z])?)\s*\.?\s*(\(\d+\).*)?$"
)


def normalize_legal_text(raw_text: str) -> str:
    """Clean Unicode, line breaks, and noisy headers while preserving article structure."""
    text = unicodedata.normalize("NFC", raw_text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")

    cleaned_lines: list[str] = []
    for line in text.split("\n"):
        stripped = re.sub(r"[ \t]+", " ", line).strip()
        if not stripped:
            if cleaned_lines and cleaned_lines[-1] != "":
                cleaned_lines.append("")
            continue
        if any(pat.match(stripped) for pat in _NOISE_LINE_PATTERNS):
            continue

        match = _ARTICLE_HEADER_RE.match(stripped)
        if match:
            art_num = match.group(1).lower()
            remainder = (match.group(2) or "").strip()
            header = f"Член {art_num}"
            cleaned_lines.append(f"{header}\n{remainder}" if remainder else header)
            continue

        cleaned_lines.append(stripped)

    return "\n".join(cleaned_lines).strip()
