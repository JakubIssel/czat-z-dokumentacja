"""Serwer czatu: strona z static/ i API POST /api/ask."""
from __future__ import annotations

import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import llm
from rag import DocsAssistant, demo_client

HERE = Path(__file__).parent
STATIC = HERE / "static"
MAX_QUESTION = 1000
MAX_BODY = 10_000


def make_handler(assistant: DocsAssistant):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, payload: dict) -> None:
            self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def do_GET(self):  # noqa: N802
            name = "index.html" if self.path in ("/", "") else self.path.lstrip("/").split("?")[0]
            path = (STATIC / name).resolve()
            if STATIC.resolve() not in path.parents or not path.is_file():
                return self._json(404, {"error": "nie ma takiej strony"})
            ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype == "application/javascript":
                ctype += "; charset=utf-8"
            self._send(200, path.read_bytes(), ctype)

        def do_POST(self):  # noqa: N802
            if self.path != "/api/ask":
                return self._json(404, {"error": "nie ma takiej ścieżki"})
            # Wymóg application/json blokuje CSRF: obca strona nie wyśle takiego zapytania bez zgody CORS,
            # więc nie może zadawać pytań (i wydawać pieniędzy na API) z przeglądarki użytkownika.
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                return self._json(415, {"error": "oczekuję Content-Type: application/json"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._json(400, {"error": "zły nagłówek Content-Length"})
            if length <= 0 or length > MAX_BODY:
                return self._json(413 if length > MAX_BODY else 400, {"error": "zły rozmiar treści"})
            try:
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError("JSON musi być obiektem")
                question = str(data.get("question", "")).strip()
            except ValueError:
                return self._json(400, {"error": "oczekuję JSON z polem question"})
            if not question or len(question) > MAX_QUESTION:
                return self._json(400, {"error": f"pytanie musi mieć od 1 do {MAX_QUESTION} znaków"})
            try:
                return self._json(200, assistant.ask(question))
            except llm.RefusalError as exc:
                return self._json(422, {"error": str(exc)})
            except Exception as exc:
                return self._json(502, {"error": f"błąd modelu: {exc}"})

        def log_message(self, fmt, *args):
            print(f"{self.address_string()} {fmt % args}")

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="Czat z dokumentacją firmy.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--docs", default=str(HERE / "docs"))
    parser.add_argument("--model", default=None)
    parser.add_argument("--demo", action="store_true", help="bez API: odpowiedź to cytat z najlepszego fragmentu")
    args = parser.parse_args()
    llm.safe_console()
    client = demo_client() if args.demo else llm.make_client()
    assistant = DocsAssistant(client, Path(args.docs), model=args.model)
    print(f"Wczytano {len(assistant.chunks)} fragmentów. Czat: http://127.0.0.1:{args.port}")
    ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(assistant)).serve_forever()


if __name__ == "__main__":
    main()
