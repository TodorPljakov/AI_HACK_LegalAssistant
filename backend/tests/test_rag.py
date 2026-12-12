import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.ingest import load_file_chunks, parse_legal_text
from app.main import app, state


def test_parse_macedonian_articles():
    sample = """---
title: Закон за тест
category: Работни односи
---
# Закон за тест
## Глава 1
### Член 10 — Плата
Работникот има право на плата.
### Член 11 — Одмор
Работникот има право на годишен одмор од 20 дена.
"""
    chunks = parse_legal_text(sample, source_file="test.md")
    assert len(chunks) == 2
    assert chunks[0].article == "Член 10"
    assert chunks[0].article_title == "Плата"
    assert chunks[1].article == "Член 11"
    assert chunks[1].law_title == "Закон за тест"


def test_load_json_corpus(tmp_path: Path):
    data = [
        {
            "law_title": "Регулатива ЕУ за права",
            "source_type": "ЕУ Регулатива",
            "articles": [
                {"article": "Article 5", "text": "Право на информација и транспарентност."},
            ],
        }
    ]
    json_path = tmp_path / "eu_reg.json"
    json_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    chunks = load_file_chunks(json_path)
    assert len(chunks) == 1
    assert chunks[0].source_type == "ЕУ Регулатива"
    assert chunks[0].article == "Article 5"


def test_api_health_laws_and_citizen_chat():
    state.reload_corpus()
    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    health_data = health.json()
    assert health_data["indexed_laws"] >= 4
    assert health_data["indexed_chunks"] >= 15

    laws = client.get("/api/laws")
    assert laws.status_code == 200
    assert len(laws.json()) >= 4

    # Citizen-jargon query: "газдата сака да ме избрка од станот"
    chat_resp = client.post(
        "/api/chat",
        json={"question": "Газдата сака да ме избрка од станот, колкав отказен рок имам?"},
    )
    assert chat_resp.status_code == 200
    payload = chat_resp.json()
    assert payload["citations"]
    top_law = payload["citations"][0]["law_title"].lower()
    assert "домување" in top_law or "закуп" in top_law
    assert "[1]" in payload["answer"]

    # Consumer online return query
    online_resp = client.post(
        "/api/chat",
        json={"question": "Нарачав патики онлајн, дали можам да ги вратам без причина?"},
    )
    assert online_resp.status_code == 200
    online_data = online_resp.json()
    assert online_data["citations"]
    assert "потрошувач" in online_data["citations"][0]["law_title"].lower()
