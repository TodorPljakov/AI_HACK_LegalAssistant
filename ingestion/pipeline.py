"""End-to-end ingestion CLI: raw law files -> normalized JSONL dataset."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ingestion.chunk import LegalMetadata, chunk_law_text
from ingestion.extract import extract_text_from_file, iter_raw_files
from ingestion.normalize import normalize_legal_text

REQUIRED_CHUNK_FIELDS = (
    "law_id",
    "law_title",
    "article",
    "paragraph",
    "text",
    "source",
    "valid_from",
    "valid_until",
)


def validate_chunk(record: dict[str, Any]) -> None:
    """Raise ValueError if a chunk violates the shared schema contract."""
    for field in REQUIRED_CHUNK_FIELDS:
        if field not in record:
            raise ValueError(f"Missing required field '{field}' in chunk {record.get('chunk_id')}")
    if not str(record["text"]).strip():
        raise ValueError(f"Empty 'text' in chunk {record.get('chunk_id')}")


def load_manifest(manifest_path: Path) -> dict[str, LegalMetadata]:
    """Load optional data/raw/manifest.json mapping filename -> LegalMetadata."""
    if not manifest_path.is_file():
        return {}
    raw_items = json.loads(manifest_path.read_text(encoding="utf-8"))
    mapping: dict[str, LegalMetadata] = {}
    for entry in raw_items:
        filename = entry["file"]
        mapping[filename] = LegalMetadata(
            law_id=entry["law_id"],
            law_title=entry["law_title"],
            source=entry.get("source", "LDBIS"),
            version=entry.get("version", "consolidated"),
            publication_date=entry.get("publication_date"),
            valid_from=entry.get("valid_from"),
            valid_until=entry.get("valid_until"),
            source_url=entry.get("source_url"),
        )
    return mapping


def ingest_directory(raw_dir: Path, output_jsonl: Path) -> int:
    """Process all supported raw files in raw_dir and write records to output_jsonl."""
    manifest = load_manifest(raw_dir / "manifest.json")
    raw_files = iter_raw_files(raw_dir)
    if not raw_files:
        raise FileNotFoundError(f"No raw law files found in {raw_dir}")

    all_chunks: list[dict[str, Any]] = []
    for path in raw_files:
        meta = manifest.get(path.name) or LegalMetadata(
            law_id=path.stem.lower().replace(" ", "_"),
            law_title=path.stem.replace("_", " "),
            source="Local raw file",
        )
        raw_text = extract_text_from_file(path)
        normalized = normalize_legal_text(raw_text)
        chunks = chunk_law_text(normalized, meta)
        for chunk in chunks:
            validate_chunk(chunk)
        all_chunks.extend(chunks)

    output_jsonl.parent.mkdir(parents=True, exist_ok=True)
    with output_jsonl.open("w", encoding="utf-8") as fh:
        for chunk in all_chunks:
            fh.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    return len(all_chunks)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest Macedonian legislation into JSONL chunks.")
    parser.add_argument("--input", type=Path, default=Path("data/raw"), help="Directory with raw law files")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/processed/laws.jsonl"),
        help="Output JSONL path",
    )
    args = parser.parse_args(argv)

    count = ingest_directory(args.input, args.output)
    print(f"Ingested {count} legal chunks into {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
