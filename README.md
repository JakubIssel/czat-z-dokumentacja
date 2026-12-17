# Czat z dokumentacją firmy (RAG z cytatami)

[![testy](https://github.com/JakubIssel/czat-z-dokumentacja/actions/workflows/testy.yml/badge.svg)](https://github.com/JakubIssel/czat-z-dokumentacja/actions/workflows/testy.yml)

**Problem klienta:** pracownicy co chwilę pytają kadry, IT i obsługę klienta o to samo: limity delegacji, terminy zwrotów, zasady urlopów. Odpowiedzi są w regulaminach, ale nikt ich nie czyta.

**Rozwiązanie:** czat, który odpowiada wyłącznie na podstawie dokumentów firmy i przy każdej odpowiedzi pokazuje cytat ze źródła. Gdy dokumenty nie zawierają odpowiedzi, mówi „nie wiem”, zamiast zgadywać.

**Status:** prototyp zbudowany z pomocą Claude Code. Dane przykładowe są zmyślone.

## Jak to działa

```
pytanie ─► BM25 (wyszukiwanie po sekcjach dokumentów) ─► fragmenty z wynikiem ≥ progu (najwyżej 4)
                                                              │
                         żaden nie przeszedł progu? ── tak ──► „nie wiem” bez wołania modelu
                                                              │ nie
                                                              ▼
                                            Claude z włączonymi cytatami (citations)
                                                              │
                                odpowiedź + przypisy [1] [2] + dokładne cytaty ze źródeł
```

- **Cytaty z API, nie z promptu:** fragmenty idą do Claude jako bloki `document` z `citations: enabled`. Model zwraca dokładne fragmenty tekstu, na których oparł odpowiedź. Strona pokazuje je jako przypisy, więc łatwo sprawdzić, czy odpowiedź jest prawdziwa.
- **„Nie wiem” zamiast zmyślania:** prompt każe odpowiadać tylko z dokumentów. Pytanie, do którego nie pasuje żaden fragment (np. „Jaka jest pogoda w Paryżu?”), nie trafia do modelu wcale. Pytania spoza tematu, które przypadkiem dzielą słowa z dokumentami (np. „Ile kosztuje bitcoin?” i „koszt odesłania”), trafiają do modelu, i to on ma odpowiedzieć „nie wiem”.
- **Serwer odporny na złe zapytania:** przyjmuje tylko JSON z nagłówkiem `application/json`. Dzięki temu obca strona otwarta w przeglądarce nie może zadawać pytań w imieniu użytkownika (i wydawać pieniędzy na API).
- **Wyszukiwanie bez zewnętrznych usług:** BM25 w czystym Pythonie, z prostym ujednoliceniem polskiej odmiany (urlop, urlopu, urlopowy). Dla kilkudziesięciu dokumentów to wystarcza. Przy tysiącach warto przejść na embeddingi i bazę wektorową.
- **Frontend w czystym JavaScripcie** ([static/app.js](static/app.js)): bez frameworka i bez budowania. Odpowiedzi trafiają na stronę przez `textContent`, więc tekst z modelu nie może wstrzyknąć HTML.

## Ocena jakości

[eval/questions.json](eval/questions.json): 20 pytań. 17 ma odpowiedź w dokumentach (z oczekiwanym plikiem i faktami), 3 nie ma.

```powershell
python evaluate.py         # samo wyszukiwanie: darmowe, bez API
python evaluate.py --llm   # pełne odpowiedzi modelu
```

```
Wyszukiwanie: właściwy dokument na 1. miejscu: 16/17 (94%), w top-4: 17/17 (100%).
Pytania spoza dokumentów odrzucone bez wołania modelu: 0/3 (reszta trafia do modelu, który ma odpowiedzieć „nie wiem”).
```

Wyszukiwanie w ocenie działa z tym samym progiem co czat. Druga linia pokazuje, że przy pytaniach spoza dokumentów cała odpowiedzialność za „nie wiem” leży na modelu: to warto zmierzyć przez `--llm`.

Z `--llm` skrypt sprawdza też, czy odpowiedź zawiera oczekiwane fakty i źródło, a na pytania spoza dokumentów odpowiada „nie wiem”. Każdą zmianę promptu czy wyszukiwania warto sprawdzić tym skryptem przed wdrożeniem.

## Demo

```powershell
python server.py --demo
```

<img src="obrazy/czat.png" width="600" alt="Czat w trybie demo: odpowiedzi z przypisami do źródeł">

Otwórz http://127.0.0.1:8000. W trybie demo zamiast modelu odpowiedzią jest pierwsze zdanie najlepszego fragmentu. Wyszukiwanie, cytaty i interfejs działają naprawdę. To zdanie nie zawsze odpowiada na pytanie: trzy pierwsze przykłady na stronie są dobrane tak, żeby pasowało, a na czwarty (urlop macierzyński) w dokumentach nie ma odpowiedzi. W tym trybie nie ma też odpowiedzi „nie wiem”: tę decyzję podejmuje model.

## Uruchomienie z prawdziwym modelem

```powershell
pip install -r requirements.txt
ant auth login   # albo ustaw ANTHROPIC_API_KEY
python server.py
```

Własne dokumenty: pliki Markdown z sekcjami `## Nagłówek` w folderze `docs/` albo `python server.py --docs C:\sciezka`.

## Testy

```powershell
pytest
```

## Ograniczenia

- Dokumenty muszą być w Markdown. PDF i Word trzeba najpierw przekonwertować.
- Brak logowania i uprawnień: każdy, kto ma dostęp do strony, widzi wszystkie dokumenty.
- Indeks budowany jest przy starcie. Zmiana dokumentów wymaga restartu.
