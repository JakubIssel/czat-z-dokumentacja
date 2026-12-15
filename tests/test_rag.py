import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import evaluate  # noqa: E402
from fake_client import FakeClient, message  # noqa: E402
from rag import NO_ANSWER, DocsAssistant, demo_client, format_answer, load_chunks, tokenize  # noqa: E402
from server import make_handler  # noqa: E402

DOCS = ROOT / "docs"


def test_chunks_follow_headings():
    chunks = load_chunks(DOCS)
    assert len(chunks) == 19
    assert all(c.text and not c.text.startswith("#") for c in chunks)


def test_tokenize_handles_polish_inflection():
    assert tokenize("urlopu") == tokenize("urlopowy") == ["urlop"]
    assert "się" not in " ".join(tokenize("zgłasza się urlop"))


def test_retrieval_finds_right_document_for_all_questions():
    questions = json.loads((ROOT / "eval" / "questions.json").read_text(encoding="utf-8"))
    hits, top1, total, misses = evaluate.retrieval_report(DocsAssistant(None, DOCS), questions)
    assert hits == total, misses
    assert top1 >= total - 1


def test_unrelated_question_skips_model():
    client = FakeClient(lambda p: pytest.fail("model nie powinien być wołany"))
    result = DocsAssistant(client, DOCS).ask("Jaka jest pogoda w Paryżu?")
    assert result["answer"] == NO_ANSWER and result["model_called"] is False


def test_request_sends_documents_with_citations():
    client = demo_client()
    result = DocsAssistant(client, DOCS).ask("Ile znaków musi mieć hasło?")
    content = client.calls[0]["messages"][0]["content"]
    docs = [b for b in content if b["type"] == "document"]
    assert docs and all(d["citations"] == {"enabled": True} for d in docs)
    assert docs[0]["title"].startswith("it_i_sprzet.md")
    assert content[-1] == {"type": "text", "text": "Ile znaków musi mieć hasło?"}
    assert result["sources"][0]["title"].startswith("it_i_sprzet.md")


def test_format_answer_numbers_repeated_sources_once():
    cit = NS(document_title="a.md › X", cited_text="Fakt.")
    response = message([
        NS(type="text", text="Pierwsze", citations=[cit]),
        NS(type="text", text=" i drugie", citations=[cit]),
        NS(type="thinking", thinking=""),
    ])
    answer, sources = format_answer(response)
    assert answer == "Pierwsze [1] i drugie [1]"
    assert len(sources) == 1


@pytest.fixture()
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(DocsAssistant(demo_client(), DOCS)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_server_serves_page_and_answers(server):
    with urllib.request.urlopen(server + "/") as resp:
        assert "Zapytaj dokumentację" in resp.read().decode("utf-8")
    req = urllib.request.Request(server + "/api/ask", data=json.dumps({"question": "Limit za hotel w Warszawie?"}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read())
    assert data["sources"][0]["title"].startswith("delegacje.md")


def test_server_blocks_path_traversal(server):
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(server + "/..%2Frag.py")
    assert err.value.code == 404


def _raw_post(base, body: bytes, headers: dict):
    import http.client
    from urllib.parse import urlparse

    u = urlparse(base)
    conn = http.client.HTTPConnection(u.hostname, u.port, timeout=5)
    conn.putrequest("POST", "/api/ask")
    for k, v in headers.items():
        conn.putheader(k, v)
    conn.endheaders(body)
    status = conn.getresponse().status
    conn.close()
    return status


@pytest.mark.parametrize("body,headers,expected", [
    (b"[1]", {"Content-Type": "application/json", "Content-Length": "3"}, 400),
    (b"{}", {"Content-Type": "application/json", "Content-Length": "-1"}, 400),
    (b"{}", {"Content-Type": "application/json", "Content-Length": "abc"}, 400),
    (b'{"question":"x"}', {"Content-Type": "text/plain", "Content-Length": "16"}, 415),
])
def test_server_answers_bad_requests(server, body, headers, expected):
    assert _raw_post(server, body, headers) == expected


def test_eval_uses_same_filter_as_chat():
    assistant = DocsAssistant(None, DOCS)
    assert all(s >= 1.0 for _, s in assistant.retrieve("Ile kosztuje bitcoin?"))
    assert assistant.retrieve("Jaka jest pogoda w Paryżu?") == []
