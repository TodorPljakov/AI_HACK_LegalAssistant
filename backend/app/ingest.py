import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from .models import LegalChunk


ARTICLE_HEADING_RE = re.compile(
    r"^(?:#{1,4}\s*)?(?:(\*{1,2}))?(Член\s+\d+[а-шА-Ш-]*(?:\s*\([^)]+\))?|Чл\.\s*\d+[а-шА-Ш-]*|Article\s+\d+[a-zA-Z-]*)\1?(?:\s*[-—–:.]?\s*(.*))?$",
    re.IGNORECASE,
)
SECTION_HEADING_RE = re.compile(r"^#{1,2}\s+(.+)$")
FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

SUPPORTED_EXTENSIONS = {".txt", ".md", ".json", ".jsonl", ".csv", ".pdf"}

# EUR-Lex titles that are too generic to tell laws apart without the CELEX id.
GENERIC_EU_TITLES = {
    "COMMISSION DECISION",
    "COUNCIL DECISION",
    "COMMISSION IMPLEMENTING DECISION",
    "COMMISSION IMPLEMENTING REGULATION",
    "COMMISSION DELEGATED REGULATION",
    "COUNCIL IMPLEMENTING REGULATION",
    "COMMISSION REGULATION",
    "COUNCIL REGULATION",
}


def infer_category(title: str, text: str = "") -> str:
    combined = f"{title} {text[:500]}".lower()
    if any(k in combined for k in ["работн", "плата", "одмор", "вработ", "трудов"]):
        return "Работни односи"
    if any(k in combined for k in ["потрошувач", "рекламаци", "гаранци", "купувач", "тргов"]):
        return "Потрошувачки права"
    if any(k in combined for k in ["домува", "закуп", "станбен", "кири", "иселува"]):
        return "Домување и закуп"
    if any(k in combined for k in ["лични податоци", "лична карта", "приватност", "азлп", "gdpr"]):
        return "Лични податоци"
    if any(k in combined for k in ["устав", "слободи и права", "народен правобранител", "неприкосновеност"]):
        return "Уставни права"
    if any(k in combined for k in ["облигацион", "застарен", "долг", "штета", "комунални"]):
        return "Договори и долгови"
    if any(k in combined for k in ["сообраќа", "возил", "прекршок", "полици", "глоба", "алкохол"]):
        return "Сообраќај и прекршоци"
    if any(k in combined for k in ["семеј", "брак", "дете", "алиментац", "наслед", "развод"]):
        return "Семејно и наследно право"
    if any(k in combined for k in ["кривич", "измама", "укажувач", "нужна одбрана", "закана"]):
        return "Кривично и јавен интерес"
    if any(k in combined for k in ["еу", "европск", "regulation", "directive", "eur-lex"]):
        return "ЕУ Регулативи"
    return "Општи прописи"


def infer_source_type(title: str, raw_type: str | None = None) -> str:
    if raw_type:
        low = raw_type.lower()
        if "eu" in low or "еу" in low or "regulation" in low or "directive" in low:
            return "ЕУ Регулатива"
        if low in {"mk", "macedonia", "мк", "македонија"}:
            return "МК Закон"
        return raw_type
    low = title.lower()
    if any(k in low for k in ["регулатива", "директива", "regulation", "directive", "eur-lex", "еу"]):
        return "ЕУ Регулатива"
    if "правилник" in low or "уредба" in low or "одлука" in low:
        return "Подзаконски акт"
    return "МК Закон"


def make_slug_id(text: str) -> str:
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]
    return f"law_{digest}"


def _parse_frontmatter(raw: str) -> tuple[dict[str, str], str]:
    match = FRONTMATTER_RE.match(raw)
    if not match:
        return {}, raw
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            key, val = line.split(":", 1)
            meta[key.strip().lower()] = val.strip().strip('"').strip("'")
    return meta, raw[match.end() :]


def _split_long_article(
    law_id: str,
    law_title: str,
    category: str,
    source_type: str,
    article: str,
    article_title: str,
    section: str,
    body: str,
    source_file: str,
    is_sample: bool,
    max_chars: int = 1900,
    preferred_chunk_id: str | None = None,
) -> list[LegalChunk]:
    clean_body = body.strip()
    if not clean_body:
        return []
    if len(clean_body) <= max_chars:
        chunk_id = preferred_chunk_id or (
            f"{law_id}_{hashlib.sha1(f'{article}:{clean_body[:80]}'.encode('utf-8')).hexdigest()[:8]}"
        )
        return [
            LegalChunk(
                chunk_id=chunk_id,
                law_id=law_id,
                law_title=law_title,
                category=category,
                source_type=source_type,
                article=article,
                article_title=article_title,
                section=section,
                text=clean_body,
                source_file=source_file,
                is_sample=is_sample,
            )
        ]

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", clean_body) if p.strip()]
    # A single paragraph can be far longer than max_chars (e.g. a definitions
    # article with no blank lines). Hard-split those at sentence/word boundaries
    # so every chunk stays under the embedding model's input limit.
    normalized: list[str] = []
    for para in paragraphs:
        if len(para) <= max_chars:
            normalized.append(para)
            continue
        remaining = para
        while len(remaining) > max_chars:
            cut = remaining.rfind(". ", 0, max_chars)
            if cut < max_chars // 2:
                cut = remaining.rfind("; ", 0, max_chars)
            if cut < max_chars // 2:
                cut = remaining.rfind(" ", 0, max_chars)
            if cut < max_chars // 2:
                cut = max_chars
            normalized.append(remaining[:cut].strip())
            remaining = remaining[cut:].strip()
        if remaining:
            normalized.append(remaining)
    paragraphs = normalized

    parts: list[str] = []
    current: list[str] = []
    current_len = 0
    for para in paragraphs:
        if current and current_len + len(para) + 2 > max_chars:
            parts.append("\n\n".join(current))
            current = [para]
            current_len = len(para)
        else:
            current.append(para)
            current_len += len(para) + 2
    if current:
        parts.append("\n\n".join(current))

    chunks: list[LegalChunk] = []
    for idx, part in enumerate(parts, 1):
        part_label = f"{article} (дел {idx}/{len(parts)})" if len(parts) > 1 else article
        if preferred_chunk_id:
            chunk_id = f"{preferred_chunk_id}__part{idx}" if len(parts) > 1 else preferred_chunk_id
        else:
            chunk_id = f"{law_id}_{hashlib.sha1(f'{part_label}:{part[:80]}'.encode('utf-8')).hexdigest()[:8]}"
        chunks.append(
            LegalChunk(
                chunk_id=chunk_id,
                law_id=law_id,
                law_title=law_title,
                category=category,
                source_type=source_type,
                article=part_label,
                article_title=article_title,
                section=section,
                text=part,
                source_file=source_file,
                is_sample=is_sample,
            )
        )
    return chunks


def parse_legal_text(
    raw_text: str,
    source_file: str,
    default_title: str | None = None,
    default_category: str | None = None,
    default_source_type: str | None = None,
) -> list[LegalChunk]:
    meta, body = _parse_frontmatter(raw_text)
    lines = body.splitlines()

    law_title = meta.get("title") or meta.get("law_title") or default_title or ""
    if not law_title:
        for line in lines[:15]:
            stripped = line.strip()
            if stripped.startswith("# "):
                law_title = stripped[2:].strip()
                break
            if stripped and not ARTICLE_HEADING_RE.match(stripped):
                law_title = stripped[:140]
                break
    if not law_title:
        law_title = Path(source_file).stem.replace("_", " ").title()

    is_sample = meta.get("sample", "").lower() in {"true", "1", "yes"} or "sample" in source_file.lower()
    category = meta.get("category") or default_category or infer_category(law_title, body)
    source_type = infer_source_type(law_title, meta.get("source_type") or default_source_type)
    law_id = make_slug_id(f"{law_title}:{source_file}")

    chunks: list[LegalChunk] = []
    current_section = ""
    current_article = ""
    current_article_title = ""
    buffer: list[str] = []

    def flush_buffer() -> None:
        nonlocal buffer
        if not buffer:
            return
        text_block = "\n".join(buffer).strip()
        buffer = []
        if not text_block:
            return
        art_label = current_article or "Вовед / Општи одредби"
        chunks.extend(
            _split_long_article(
                law_id=law_id,
                law_title=law_title,
                category=category,
                source_type=source_type,
                article=art_label,
                article_title=current_article_title,
                section=current_section,
                body=text_block,
                source_file=source_file,
                is_sample=is_sample,
            )
        )

    for line in lines:
        stripped = line.strip()
        if not stripped:
            if buffer:
                buffer.append("")
            continue

        # Skip duplicating top H1 title into the first chunk
        if stripped.startswith("# ") and stripped[2:].strip() == law_title and not current_article and not buffer:
            continue

        art_match = ARTICLE_HEADING_RE.match(stripped)
        if art_match:
            flush_buffer()
            raw_art = re.sub(r"\s+", " ", art_match.group(2).strip())
            if raw_art.lower().startswith("чл."):
                raw_art = "Член" + raw_art[3:]
            else:
                raw_art = raw_art[0].upper() + raw_art[1:]
            current_article = raw_art
            current_article_title = (art_match.group(3) or "").strip().strip("*")
            continue

        sec_match = SECTION_HEADING_RE.match(stripped)
        if sec_match and not stripped.startswith("###"):
            heading_text = sec_match.group(1).strip()
            if heading_text != law_title:
                flush_buffer()
                current_section = heading_text
                continue

        buffer.append(line.rstrip())

    flush_buffer()

    # Fallback if no articles were detected and only one huge chunk came out
    if len(chunks) == 1 and len(chunks[0].text) > 1900:
        big_text = chunks[0].text
        chunks = _split_long_article(
            law_id=law_id,
            law_title=law_title,
            category=category,
            source_type=source_type,
            article="Одредба",
            article_title="",
            section=current_section,
            body=big_text,
            source_file=source_file,
            is_sample=is_sample,
        )
    return chunks


def _records_to_chunks(records: list[dict[str, Any]], source_file: str) -> list[LegalChunk]:
    chunks: list[LegalChunk] = []
    for idx, item in enumerate(records):
        if not isinstance(item, dict):
            continue
        law_title = str(
            item.get("law_title")
            or item.get("title")
            or item.get("law_name")
            or item.get("zakon")
            or item.get("document_title")
            or Path(source_file).stem
        ).strip()
        category = str(item.get("category") or "").strip() or None
        source_type = str(item.get("source_type") or "").strip() or None
        jurisdiction = str(item.get("jurisdiction") or "").strip().upper()
        explicit_law_id = str(item.get("law_id") or "").strip() or None
        if jurisdiction == "EU" and not category:
            # Preserve the EU/MK split from the combined Matej corpus.
            category = "ЕУ Регулативи"
        if jurisdiction == "EU" and explicit_law_id and explicit_law_id.lower().startswith("eu_"):
            # Many EUR-Lex acts share a generic title ("COMMISSION DECISION");
            # add the CELEX id so each law is distinguishable in the browser.
            celex = explicit_law_id[3:].upper()
            if celex not in law_title.upper() and law_title.upper() in GENERIC_EU_TITLES:
                law_title = f"{law_title} ({celex})"
        raw_type = source_type or (jurisdiction if jurisdiction else None)

        # Nested articles list (common in structured legal JSON)
        nested = item.get("articles") or item.get("clenovi")
        if isinstance(nested, list) and nested:
            law_id = explicit_law_id or make_slug_id(f"{law_title}:{source_file}")
            resolved_cat = category or infer_category(law_title)
            resolved_type = infer_source_type(law_title, raw_type)
            for a_idx, art in enumerate(nested):
                if isinstance(art, dict):
                    art_num = str(art.get("article") or art.get("clan") or art.get("number") or f"Член {a_idx + 1}").strip()
                    if art_num.isdigit():
                        art_num = f"Член {art_num}"
                    art_title = str(art.get("article_title") or art.get("title") or "").strip()
                    art_text = str(art.get("text") or art.get("content") or art.get("body") or "").strip()
                    section = str(art.get("section") or art.get("chapter") or "").strip()
                    chunks.extend(
                        _split_long_article(
                            law_id=law_id,
                            law_title=law_title,
                            category=resolved_cat,
                            source_type=resolved_type,
                            article=art_num,
                            article_title=art_title,
                            section=section,
                            body=art_text,
                            source_file=source_file,
                            is_sample=bool(item.get("is_sample", False)),
                            preferred_chunk_id=str(art.get("chunk_id") or "").strip() or None,
                        )
                    )
            continue

        # Flat record with article + text OR whole document text
        raw_text = str(
            item.get("text")
            or item.get("content")
            or item.get("body")
            or item.get("provision")
            or item.get("full_text")
            or ""
        ).strip()
        if not raw_text:
            continue

        explicit_article = str(item.get("article") or item.get("clan") or item.get("article_number") or "").strip()
        if explicit_article:
            if explicit_article.isdigit():
                explicit_article = f"Член {explicit_article}"
            paragraph = str(item.get("paragraph") or "").strip()
            if paragraph and paragraph.lower() not in {"full", "none", "null"}:
                explicit_article = f"{explicit_article}, став {paragraph}"
            law_id = explicit_law_id or make_slug_id(f"{law_title}:{source_file}")
            chunks.extend(
                _split_long_article(
                    law_id=law_id,
                    law_title=law_title,
                    category=category or infer_category(law_title),
                    source_type=infer_source_type(law_title, raw_type),
                    article=explicit_article,
                    article_title=str(item.get("article_title") or item.get("subtitle") or "").strip(),
                    section=str(item.get("section") or item.get("chapter") or "").strip(),
                    body=raw_text,
                    source_file=source_file,
                    is_sample=bool(item.get("is_sample", False)),
                    preferred_chunk_id=str(item.get("chunk_id") or "").strip() or None,
                )
            )
        else:
            chunks.extend(
                parse_legal_text(
                    raw_text,
                    source_file=f"{source_file}#{idx + 1}" if len(records) > 1 else source_file,
                    default_title=law_title,
                    default_category=category,
                    default_source_type=raw_type,
                )
            )
    return chunks


def load_file_chunks(file_path: Path) -> list[LegalChunk]:
    ext = file_path.suffix.lower()
    source_file = file_path.name

    if ext in {".txt", ".md"}:
        raw = file_path.read_text(encoding="utf-8", errors="replace")
        return parse_legal_text(raw, source_file=source_file)

    if ext == ".json":
        payload = json.loads(file_path.read_text(encoding="utf-8", errors="replace"))
        records = payload if isinstance(payload, list) else [payload]
        return _records_to_chunks(records, source_file=source_file)

    if ext == ".jsonl":
        records = []
        for line in file_path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line:
                records.append(json.loads(line))
        return _records_to_chunks(records, source_file=source_file)

    if ext == ".csv":
        with file_path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
            reader = csv.DictReader(handle)
            return _records_to_chunks(list(reader), source_file=source_file)

    if ext == ".pdf":
        reader = PdfReader(str(file_path))
        pages = [page.extract_text() or "" for page in reader.pages]
        raw = "\n\n".join(pages)
        return parse_legal_text(raw, source_file=source_file)

    return []


def ingest_directories(directories: list[Path]) -> tuple[list[LegalChunk], int]:
    all_chunks: list[LegalChunk] = []
    files_processed = 0

    for directory in directories:
        if not directory.exists():
            continue
        for file_path in sorted(directory.rglob("*")):
            if not file_path.is_file() or file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            if file_path.name.startswith(".") or file_path.name.lower() == "readme.md":
                continue
            chunks = load_file_chunks(file_path)
            if chunks:
                all_chunks.extend(chunks)
                files_processed += 1

    return all_chunks, files_processed
