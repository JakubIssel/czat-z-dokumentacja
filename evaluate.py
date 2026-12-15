"""Mierzy jakość czatu na 20 pytaniach z eval/questions.json.

Bez flag: tylko wyszukiwanie (darmowe, bez API) - czy właściwy dokument jest w top-k.
--llm: pełne odpowiedzi modelu - czy padają oczekiwane fakty i czy na pytania spoza dokumentów jest „nie wiem”.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import llm
from rag import NO_ANSWER, TOP_K, DocsAssistant

HERE = Path(__file__).parent


def retrieval_report(assistant: DocsAssistant, questions: list[dict]) -> tuple[int, int, int, list[str]]:
    hits, top1, total, misses = 0, 0, 0, []
    for item in questions:
        if item["file"] is None:
            continue
        total += 1
        found = [c.file for c, _ in assistant.retrieve(item["q"])]
        top1 += bool(found) and found[0] == item["file"]
        if item["file"] in found[:TOP_K]:
            hits += 1
        else:
            misses.append(f"{item['q']} → znaleziono {found[:2]}")
    return hits, top1, total, misses


def answer_report(assistant: DocsAssistant, questions: list[dict]) -> tuple[int, list[str]]:
    ok, problems = 0, []
    for item in questions:
        result = assistant.ask(item["q"])
        answer = result["answer"].lower()
        if item["file"] is None:
            passed = NO_ANSWER.lower().rstrip(".") in answer
        else:
            passed = NO_ANSWER.lower().rstrip(".") not in answer and all(k.lower() in answer for k in item["keywords"])
            passed = passed and any(s["title"].startswith(item["file"]) for s in result["sources"])
        ok += passed
        if not passed:
            problems.append(f"{item['q']} → {result['answer'][:120]}")
    return ok, problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llm", action="store_true", help="oceń też odpowiedzi modelu (płatne)")
    parser.add_argument("--model", default=None)
    args = parser.parse_args(argv)

    questions = json.loads((HERE / "eval" / "questions.json").read_text(encoding="utf-8"))
    client = llm.make_client() if args.llm else None
    assistant = DocsAssistant(client, HERE / "docs", model=args.model)

    llm.safe_console()
    hits, top1, total, misses = retrieval_report(assistant, questions)
    print(f"Wyszukiwanie: właściwy dokument na 1. miejscu: {top1}/{total} ({100 * top1 / total:.0f}%), "
          f"w top-{TOP_K}: {hits}/{total} ({100 * hits / total:.0f}%).")
    for m in misses:
        print(f"  - {m}")
    outside = [item["q"] for item in questions if item["file"] is None]
    skipped = sum(1 for q in outside if not assistant.retrieve(q))
    print(f"Pytania spoza dokumentów odrzucone bez wołania modelu: {skipped}/{len(outside)} "
          "(reszta trafia do modelu, który ma odpowiedzieć „nie wiem”).")

    if args.llm:
        ok, problems = answer_report(assistant, questions)
        print(f"Odpowiedzi: poprawne {ok}/{len(questions)} ({100 * ok / len(questions):.0f}%).")
        for p in problems:
            print(f"  - {p}")
    return 0 if hits == total else 1


if __name__ == "__main__":
    sys.exit(main())
