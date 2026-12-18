# Studio rolek (wersja 1, 18.12.2026)

Lokalna aplikacja do montażu rolek, wzorowana na „Video Studio” z filmu. Działa w przeglądarce pod adresem http://127.0.0.1:8670, tylko na Twoim komputerze. Pod spodem używa silnika rolek (montuj.py i reszta).

## Gdzie położyć

Skopiuj cały folder `aplikacja` do `C:\Users\mateu\silnik-rolek\` i zmień jego nazwę na `studio`. Studio samo znajdzie silnik w `C:\Users\mateu\silnik-rolek\silnik` (albo w `C:\Users\mateu\silnik-rolek`). Jeśli silnik leży gdzie indziej, utwórz obok `studio.py` plik `studio.json`:

```json
{ "silnik": "C:\\sciezka\\do\\silnika" }
```

## Jak uruchomić

Kliknij dwa razy `uruchom_studio.bat`. Używa Pythona z venv silnika (`C:\Users\mateu\silnik-rolek\.venv`), więc nic nowego nie instaluje. Przeglądarka otworzy się sama. Rolki zapisują się w folderze `studio\rolki\`.

## Aktualizacje

Gdy Studio leży w repozytorium GitHub (folder `silnik-rolek` z podfolderami `silnik` i `studio`), `uruchom_studio.bat` przy każdym starcie pobiera najnowszą wersję. Na stronie „Stan komputera” jest też przycisk „Aktualizuj teraz” (kropka przy ikonie oznacza, że jest nowa wersja). Twoje lekcje i marka zostają: przed aktualizacją Studio zapisuje je lokalnie i nie wysyła ich nigdzie. Rolki (`studio\rolki`) nie są w repozytorium.

## Czego potrzebuje

Strona „Stan komputera” (ikona monitora na dole paska) pokazuje, co jest, a czego brakuje.

| Co | Po co | U Ciebie |
|---|---|---|
| Python z venv silnika, faster-whisper | transkrypcja | jest |
| ffmpeg | cięcie, podgląd, render | jest |
| Node.js + `npm install` w folderze silnika | render plansz | do sprawdzenia |
| mediapipe w venv | tekst za Tobą (wycinanie tła) | do sprawdzenia |
| Git | aktualizacje z GitHuba | do instalacji (ARM64) |
| Claude Code / Codex / Gemini CLI | „Poproś o poprawki” słowami | opcjonalne |

Niczego nie instaluję bez Twojej zgody. Bez Node.js działa wszystko oprócz renderu, a bez programów AI wszystko poza poprawkami słowami (plan i cięcie zmienisz ręcznie).

## Jak to działa

1. **Nowa rolka**: rodzaj (Ty w kadrze, spacer z lektorem, porada), dane oferty, styl, nagranie, kto robi poprawki (Claude, GPT albo Gemini), tryb pracy (punkty kontrolne albo YOLO).
2. **Nagranie**: lekka kopia do podglądu (z korektą kolorów HDR z telefonu).
3. **Cięcie**: Whisper + automat wycina pomyłki, powtórzone podejścia i pauzy. Klikasz słowa, żeby je wyciąć albo przywrócić.
4. **Plan ekranów**: sceny z planszami (hook, parametry, atuty, cena, CTA) i podgląd na żywo w przeglądarce. Każdą planszę możesz edytować.
5. **Podgląd**: całość na żywo, bez renderu. Wybierasz render pełny (tekst za Tobą) albo szybki.
6. **Render i gotowa rolka**: plik mp4, kontrola techniczna (format, głośność -14 LUFS, czarne i zamrożone klatki, strefy Instagrama) i arkusz „klatka co sekundę”. Uwagi możesz zapisać jako lekcje dla kolejnych rolek.

## Czasy na Surface (ARM)

W chmurze render 52 s rolki z wycinaniem tła trwał ok. 9,5 min. Na Surface spodziewam się 2–3 razy dłużej (przypuszczenie, sprawdzimy). Studio liczy szacunek z Twoich poprzednich renderów. Podgląd na żywo nie wymaga renderu.

## Przypuszczenia do sprawdzenia

- Polecenia Codex (`codex exec`) i Gemini CLI (`gemini -p`) ustawione według ich dokumentacji, nie testowane na Twoim komputerze. Nazwy modeli GPT zostawiłem domyślne z Twojego planu.
- Formaty 4:5 i 16:9 jeszcze nie działają (tylko 9:16).
- Koszty: transkrypcja i render są lokalne (0 zł), modele AI liczą się do limitów subskrypcji.
