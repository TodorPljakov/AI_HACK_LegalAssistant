"""Extract raw text from TXT, HTML, PDF, or JSON/JSONL legal source files."""

from __future__ import annotations

import json
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable


class _StdlibHTMLTextExtractor(HTMLParser):
    """Minimal stdlib fallback to extract visible text from HTML."""

    _SKIP_TAGS = {"script", "style", "noscript"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if tag_l in self._SKIP_TAGS:
            self._skip_depth += 1
        elif tag_l in {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4"}:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag_l in {"p", "div", "li", "tr", "h1", "h2", "h3", "h4"}:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0 and data:
            self._parts.append(data)

    def get_text(self) -> str:
        return "".join(self._parts)


def extract_text_from_html(html_content: str) -> str:
    """Extract readable text from an HTML page (LDBIS, ENER, Dejure, etc.)."""
    try:
        from bs4 import BeautifulSoup  # type: ignore

        soup = BeautifulSoup(html_content, "lxml" if _has_module("lxml") else "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        return soup.get_text(separator="\n")
    except ImportError:
        parser = _StdlibHTMLTextExtractor()
        parser.feed(html_content)
        parser.close()
        return parser.get_text()


def extract_text_from_pdf(pdf_path: Path) -> str:
    """Extract text page-by-page from a PDF file using pypdf."""
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "PDF extraction requires 'pypdf'. Install dependencies with: pip install -r requirements.txt"
        ) from exc

    reader = PdfReader(str(pdf_path))
    pages: list[str] = []
    for page in reader.pages:
        pages.append(page.extract_text() or "")
    return "\n".join(pages)


def extract_text_from_file(path: Path) -> str:
    """Extract raw text from a supported source file (.txt, .md, .html, .htm, .pdf)."""
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md"}:
        return path.read_text(encoding="utf-8")
    if suffix in {".html", ".htm"}:
        return extract_text_from_html(path.read_text(encoding="utf-8", errors="replace"))
    if suffix == ".pdf":
        return extract_text_from_pdf(path)
    if suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and "text" in payload:
            return str(payload["text"])
        raise ValueError(f"JSON file {path} must contain a top-level 'text' key or use JSONL.")
    raise ValueError(f"Unsupported file format for text extraction: {path.suffix}")


def iter_raw_files(raw_dir: Path, extensions: Iterable[str] = (".txt", ".html", ".htm", ".pdf")) -> list[Path]:
    """Return sorted raw files in raw_dir matching supported extensions."""
    ext_set = {e.lower() for e in extensions}
    return sorted(
        p for p in raw_dir.iterdir()
        if p.is_file() and p.suffix.lower() in ext_set
    )


def _has_module(name: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(name) is not None
