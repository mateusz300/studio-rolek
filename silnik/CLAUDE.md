# Silnik rolek: zasady dla każdej sesji Claude Code w tym folderze

Przed każdym montażem przeczytaj: `marka/marka.json`, `lekcje.md` i `README.md` (typy plansz i pola rolka.json).

- Rolkę opisujesz w pliku `rolka.json` (wzory w `przyklady/`), a składa ją `python skrypty/montuj.py rolka.json`.
- Zanim puścisz pełny render, zrób `--podglad` i obejrzyj kadry kontrolne. Po renderze obejrzyj `*_kontrola.jpg` (klatka co 1 s): czy nic się nie nakłada, czy tekst jest czytelny i w bezpiecznej strefie.
- Nowy rodzaj planszy dodajesz w `szablony/nakladki.html` (obiekt TYPY). Animacja musi zależeć tylko od czasu t (bez CSS animation i setTimeout), inaczej render klatka po klatce się rozjedzie.
- Liczby oferty bierz tylko od Mateusza. Gdy ich brak, pytaj, nie zgaduj.
- Każdą uwagę Mateusza do gotowej rolki zamień na zasadę w `lekcje.md`.
- Odpowiadaj po polsku.
