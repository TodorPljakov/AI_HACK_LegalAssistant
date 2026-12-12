"""Application entrypoint: serves FastAPI (or stdlib HTTP fallback) + frontend UI."""

from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from backend.api.routes import AppState, create_fastapi_router
from backend.config import PROJECT_ROOT, get_settings

FRONTEND_DIR = PROJECT_ROOT / "frontend"
STATE = AppState(get_settings())


def create_app() -> Any:
    """Create the FastAPI application if FastAPI is installed."""
    from fastapi import FastAPI  # type: ignore
    from fastapi.middleware.cors import CORSMiddleware  # type: ignore
    from fastapi.staticfiles import StaticFiles  # type: ignore

    fast_app = FastAPI(
        title="Macedonian Legal Assistant (VEZILKA)",
        description="Citation-grounded RAG backend for Macedonian legislation.",
        version="0.1.0",
    )
    fast_app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    fast_app.include_router(create_fastapi_router(STATE))
    if FRONTEND_DIR.is_dir():
        fast_app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
    return fast_app


try:
    app = create_app()
except ImportError:
    app = None


def _make_stdlib_handler(state: AppState, frontend_dir: Path):
    """Create a stdlib HTTP handler implementing the exact same API + static UI."""

    class LegalRequestHandler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(HTTPStatus.NO_CONTENT)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path == "/health":
                return self._send_json(HTTPStatus.OK, state.health_payload())
            if path == "/laws":
                return self._send_json(HTTPStatus.OK, state.laws_payload())

            rel = "index.html" if path == "/" else path.lstrip("/")
            candidate = (frontend_dir / rel).resolve()
            if frontend_dir.resolve() not in candidate.parents and candidate != frontend_dir.resolve():
                return self._send_json(HTTPStatus.FORBIDDEN, {"detail": "Forbidden"})
            if not candidate.is_file():
                return self._send_json(HTTPStatus.NOT_FOUND, {"detail": "Not found"})

            mime, _ = mimetypes.guess_type(str(candidate))
            content = candidate.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path == "/reload":
                count = state.reload()
                return self._send_json(HTTPStatus.OK, {"status": "reloaded", "chunks_loaded": count})
            if path not in {"/ask", "/assess"}:
                return self._send_json(HTTPStatus.NOT_FOUND, {"detail": "Not found"})

            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length) if length > 0 else b"{}"
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except json.JSONDecodeError:
                return self._send_json(HTTPStatus.BAD_REQUEST, {"detail": "Invalid JSON body"})

            question = str(data.get("question", "")).strip()
            if not question:
                return self._send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {"detail": "Field 'question' is required"})
            mode = "assess" if path == "/assess" else str(data.get("mode", "qa"))
            return self._send_json(HTTPStatus.OK, state.ask_payload(question, mode=mode))

        def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
            print(f"[HTTP] {self.address_string()} - {fmt % args}")

    return LegalRequestHandler


def run_server() -> None:
    """Start uvicorn if available, otherwise start the built-in ThreadingHTTPServer."""
    settings = STATE.settings
    if app is not None:
        try:
            import uvicorn  # type: ignore

            uvicorn.run(app, host=settings.host, port=settings.port)
            return
        except ImportError:
            pass

    server = ThreadingHTTPServer(
        (settings.host, settings.port),
        _make_stdlib_handler(STATE, FRONTEND_DIR),
    )
    print(f"Serving Legal Assistant (stdlib HTTP fallback) at http://{settings.host}:{settings.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    run_server()
