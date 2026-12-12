"""End-to-end tests for ingestion, retrieval, citation grounding, and HTTP server."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path

from backend.api.routes import AppState
from backend.config import PROJECT_ROOT, Settings
from backend.main import _make_stdlib_handler
from ingestion.chunk import LegalMetadata, chunk_law_text
from ingestion.extract import extract_text_from_html
from ingestion.normalize import normalize_legal_text
from ingestion.pipeline import ingest_directory


def _dispatch_stdlib_request(
    handler_cls,
    method: str,
    path: str,
    body: bytes = b"",
) -> tuple[int, dict]:
    """Invoke BaseHTTPRequestHandler in-memory without binding a TCP port."""
    raw_req = (
        f"{method} {path} HTTP/1.1\r\n"
        f"Host: localhost\r\n"
        f"Content-Length: {len(body)}\r\n"
        f"Content-Type: application/json\r\n\r\n"
    ).encode("utf-8") + body

    rfile = io.BytesIO(raw_req)
    wfile = io.BytesIO()

    class _DummySocket:
        def makefile(self, mode: str, *args, **kwargs):
            return rfile if "r" in mode else wfile

        def sendall(self, data: bytes) -> None:
            wfile.write(data)

    handler_cls(_DummySocket(), ("127.0.0.1", 0), None)
    raw_resp = wfile.getvalue().decode("utf-8", errors="replace")
    header_block, json_body = raw_resp.split("\r\n\r\n", 1)
    status_code = int(header_block.splitlines()[0].split()[1])
    return status_code, json.loads(json_body)


class LegalAssistantTests(unittest.TestCase):
    def test_html_extract_and_chunking(self) -> None:
        html = """
        <html><body>
          <script>console.log('ignore');</script>
          <h1>Закон за тест</h1>
          <p>Службен весник на РМ, бр. 169 од 30.09.2015 година</p>
          <p>Член 5-а</p>
          <p>(1) Прв став од законот. Види член 6 од овој закон.</p>
          <p>(2) Втор став од законот.</p>
        </body></html>
        """
        raw = extract_text_from_html(html)
        norm = normalize_legal_text(raw)
        meta = LegalMetadata(law_id="test_law", law_title="Закон за тест", valid_from="2025-01-01")
        chunks = chunk_law_text(norm, meta)

        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0]["article"], "5-а")
        self.assertEqual(chunks[0]["paragraph"], "1")
        self.assertEqual(chunks[1]["paragraph"], "2")
        self.assertNotIn("console.log", chunks[0]["text"])
        self.assertNotIn("Службен весник", chunks[0]["text"])

    def test_ingest_directory_and_rag_citations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp) / "raw"
            raw_dir.mkdir()
            (raw_dir / "sample.txt").write_text(
                "Член 60\n(1) Пробна работа.\n(2) Пробната работа трае најмногу четири месеци.\n",
                encoding="utf-8",
            )
            out_jsonl = Path(tmp) / "laws.jsonl"
            count = ingest_directory(raw_dir, out_jsonl)
            self.assertEqual(count, 2)

            settings = Settings(
                llm_base_url="https://api.openai.com/v1",
                llm_api_key="",
                llm_model="gpt-4o-mini",
                llm_temperature=0.1,
                embedding_base_url="",
                embedding_api_key="",
                embedding_model="",
                data_processed_path=out_jsonl,
                top_k=5,
                min_retrieval_score=0.15,
                host="127.0.0.1",
                port=0,
            )
            state = AppState(settings)

            res = state.ask_payload("Колку долго трае пробната работа?")
            self.assertIn(res["confidence"], ("high", "medium", "low"))
            self.assertTrue(any(c["article"] == "60" for c in res["citations"]))

            neg = state.ask_payload("Какви се правилата за вселенски летови на Марс?")
            self.assertEqual(neg["confidence"], "insufficient_evidence")
            self.assertEqual(neg["citations"], [])

    def test_full_ldbis_corpus_dui_and_http_handler(self) -> None:
        state = AppState(
            Settings(
                llm_base_url="https://api.openai.com/v1",
                llm_api_key="",
                llm_model="gpt-4o-mini",
                llm_temperature=0.1,
                embedding_base_url="",
                embedding_api_key="",
                embedding_model="",
                data_processed_path=PROJECT_ROOT / "data" / "processed" / "laws.jsonl",
                top_k=5,
                min_retrieval_score=0.15,
                host="127.0.0.1",
                port=0,
            )
        )
        handler_cls = _make_stdlib_handler(state, PROJECT_ROOT / "frontend")

        status, health = _dispatch_stdlib_request(handler_cls, "GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")
        self.assertGreater(health["chunks_loaded"], 4000)

        payload = json.dumps(
            {"question": "Што предвидува законот за возење под дејство на алкохол?"}
        ).encode("utf-8")
        status, ask_res = _dispatch_stdlib_request(handler_cls, "POST", "/ask", payload)
        self.assertEqual(status, 200)
        self.assertTrue(any(c["article"] == "228" for c in ask_res["citations"]))


if __name__ == "__main__":
    unittest.main()
