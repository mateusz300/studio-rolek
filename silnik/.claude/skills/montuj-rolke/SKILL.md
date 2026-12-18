---
name: montuj-rolke
description: Montuje rolkę 9:16 o nieruchomości z nagrań Mateusza (wariant "kamera" albo "spacer") silnikiem z tego folderu. Użyj, gdy Mateusz prosi o rolkę, montaż albo podaje nagrania i dane oferty.
---

# Montaż rolki

1. Przeczytaj `CLAUDE.md`, `lekcje.md`, `marka/marka.json`.
2. Ustal wariant:
   - **kamera** (Mateusz mówi do kamery): `python skrypty/tnij_cisze.py surowe.mp4 pociete.mp4`, pokaż listę cięć i poczekaj na akceptację. Potem `python skrypty/transkrybuj.py pociete.mp4 slowa.json`, przeczytaj tekst i zaproponuj dodatkowe cięcia pomyłek i powtórzeń (`--usun`).
   - **spacer** (ujęcia mieszkania + lektor): wytnij klatki co 1 s z każdego ujęcia (`ffmpeg -vf fps=1`), opisz co widać i które fragmenty są stabilne. Napisz tekst lektora z danych oferty (60–90 słów na 30 s) i daj Mateuszowi do akceptacji. Mateusz nagrywa go sam (`lektor.m4a`); głos AI tylko gdy o to poprosi. Transkrybuj lektora do `slowa.json`.
3. Zbierz dane oferty: cena, metraż, pokoje, piętro, lokalizacja, CTA. Nie wymyślaj liczb.
4. Napisz `rolka.json` na wzór `przyklady/` (hook w pierwszych 1,5 s, plansza co 1,5–2 s, cena jako licznik, CTA na końcu). Dopasuj ujęcia do zdań lektora.
5. `python skrypty/montuj.py rolka.json --podglad`, obejrzyj kadry, popraw.
6. `python skrypty/montuj.py rolka.json`, obejrzyj `*_kontrola.jpg`, popraw jeśli trzeba, oddaj plik.
7. Uwagi Mateusza zamieniaj na zasady w `lekcje.md`.
