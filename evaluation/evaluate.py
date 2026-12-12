"""Evaluation runner: measures retrieval hit rate and citation grounding against questions.json."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config import PROJECT_ROOT, get_settings
from backend.generation.rag import LegalRAGService
from backend.retrieval.store import LegalRetriever


def evaluate_dataset(questions_path: Path, output_path: Path | None = None) -> dict[str, Any]:
    settings = get_settings()
    retriever = LegalRetriever.from_jsonl(
        jsonl_path=settings.data_processed_path,
        embedding_base_url=settings.embedding_base_url,
        embedding_api_key=settings.embedding_api_key,
        embedding_model=settings.embedding_model,
    )
    rag = LegalRAGService(retriever, settings)
    questions = json.loads(questions_path.read_text(encoding="utf-8"))

    details: list[dict[str, Any]] = []
    passed = 0

    for item in questions:
        qid = item["id"]
        question = item["question"]
        expected_art = item.get("expected_article")
        expected_par = item.get("expected_paragraph")

        response = rag.answer_question(question)
        citations = response.get("citations", [])

        if expected_art is None:
            is_pass = response.get("confidence") == "insufficient_evidence" and len(citations) == 0
        else:
            is_pass = any(
                str(c.get("article")) == str(expected_art)
                and (expected_par is None or str(c.get("paragraph")) == str(expected_par))
                for c in citations
            )

        if is_pass:
            passed += 1

        details.append(
            {
                "id": qid,
                "question": question,
                "passed": is_pass,
                "confidence": response.get("confidence"),
                "expected_article": expected_art,
                "expected_paragraph": expected_par,
                "cited_articles": [
                    {"law": c.get("law"), "article": c.get("article"), "paragraph": c.get("paragraph")}
                    for c in citations
                ],
            }
        )

    total = len(questions)
    summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total": total,
        "passed": passed,
        "accuracy": round(passed / total, 4) if total else 0.0,
        "details": details,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate citation accuracy on legal benchmark questions.")
    parser.add_argument(
        "--questions",
        type=Path,
        default=PROJECT_ROOT / "evaluation" / "questions.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "evaluation" / "results" / "latest.json",
    )
    args = parser.parse_args(argv)

    summary = evaluate_dataset(args.questions, args.output)
    print(f"Evaluation: {summary['passed']}/{summary['total']} passed ({summary['accuracy'] * 100:.1f}%)")
    for row in summary["details"]:
        mark = "PASS" if row["passed"] else "FAIL"
        print(f"  [{mark}] {row['id']}: {row['question']} -> confidence={row['confidence']}")
    return 0 if summary["passed"] == summary["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
