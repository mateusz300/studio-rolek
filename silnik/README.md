# Silnik rolek 9:16 (etap 1)

Skrypty, które składają rolkę o nieruchomości: ujęcia, przejścia, animowane plansze, napisy słowo po słowie i dźwięk wyrównany do -14 LUFS. Zrobione tak jak w filmie: animacje to strona HTML, którą przeglądarka bez okna nagrywa klatka po klatce, a ffmpeg nakłada je na nagranie.

## Instalacja (raz)

Potrzebne: Python 3.10+, Node.js 18+, ffmpeg, Google Chrome. Najprościej poprosić Claude Code w tym folderze: „sprawdź i zainstaluj, czego brakuje do silnika rolek”.

```
pip install -r requirements.txt
npm install
```

Jeśli nie masz Chrome: `npx playwright install chromium`.

## Jak zrobić rolkę

1. Wrzuć nagrania do folderu rolki i skopiuj wzór z `przyklady/` jako `rolka.json`.
2. Podgląd kadrów (kilka sekund): `python skrypty/montuj.py rolka.json --podglad`
3. Pełny render (ok. 1–2 min na 20 s rolki): `python skrypty/montuj.py rolka.json`
4. Obok rolki powstaje `*_kontrola.jpg` z klatką co sekundę.

W Claude Code wystarczy powiedzieć „zmontuj rolkę z tych nagrań”, skill `montuj-rolke` przeprowadzi przez całość.

## Dwa warianty

| | Ty w kadrze (`kamera`) | Spacer z lektorem (`spacer`) |
|---|---|---|
| Przygotowanie | `tnij_cisze.py` wycina pauzy, potem `transkrybuj.py` | Nagrywasz lektora sam (telefon wystarczy), `transkrybuj.py lektor.m4a` |
| Dźwięk | Twój głos + cichy podkład | Lektor + podkład ściszany automatycznie pod głos |
| Napisy | Słowo po słowie z Twojej mowy | Słowo po słowie z lektora |

Transkrypcja działa lokalnie i za darmo (Whisper). Pierwsze uruchomienie pobiera model (ok. 1,5 GB).

## Plansze (pole `elementy`)

Czasy podajesz w sekundach albo względem ujęć: `"u3+0.4"` (0,4 s po wejściu 3. ujęcia), `"koniec-2"`. W tekstach `*gwiazdki*` = kolor akcentu.

| typ | pola | co robi |
|---|---|---|
| `hook` | `tekst`, `podtekst` | Duży tytuł na górze, słowa wskakują po kolei |
| `etykieta` | `tekst`, `opis` | Nazwa pomieszczenia, wjeżdża z lewej |
| `parametry` | `karty: [{wartosc, etykieta}]` | Karty metraż / pokoje / piętro, po kolei |
| `cena` | `kwota`, `waluta`, `dopisek` | Licznik ceny z uderzeniem w dźwięku |
| `cta` | `tekst`, `podtekst`, `kontakt` | Plansza końcowa ze strzałką |
| `znak` | | Nazwa marki lub logo w rogu |
| `winieta` | `pozycja: gora/dol`, `sila` | Przyciemnienie pod tekst |

Przejścia między ujęciami (`przejscie`): `ciecie`, `przenikanie`, `karta`, `karta_prawo`, `whip`, `kurtyna`, `zoom`, `kolo`.

## Animacje

Ikony Lucide w naklejkach, kartach i etykietach same się rysują przy wejściu. Zamiast ikony możesz dać animowane emoji: pole `"emoji": "ogien"` (naklejka, karta_info, etykieta) albo osobna plansza `{"typ": "emoji", "emoji": "spadek", "x": 700, "top": 300, "rozmiar": 260}`. Nazwy: lista EMOJI w `skrypty/montuj.py`. Animacje to Noto Animated Emoji od Google (licencja CC BY 4.0), pobierane raz z fonts.gstatic.com do `szablony/animacje/`.

Własne animacje nieruchomości i budowy (SVG w kolorach marki, `szablony/animacje_nieruchomosci.js`): pole `"animacja"` w naklejce/karcie_info albo plansza `{"typ": "animacja", "animacja": "klucz"}`. Dostępne: klucz, kalendarz, rzut, dom_buduje, dzwig, metraz, lokalizacja, podpis_umowy, drzwi, wykres_cen, sprzedane, kredyt, slonce_w_oknie, szukam_domu, przeprowadzka_karton.

## Scena „mapa z lokalizacją”

`node skrypty/mapa.mjs mapa.json mapa.mp4` (podgląd: `--podglad 1,4,5.9`). Przelot kamery nad miastem, pinezka mieszkania, linie do 3–4 miejsc w okolicy z kartami „metro 4 min”. Wzór: `przyklady/mapa_przyklad.json` (pola: srodek, start, tytul, nad, punkty[{nazwa, czas, ikona, pozycja}], styl jasny/ciemny/kolorowy, dlugosc, zoom_od, zoom_do, pochylenie, obrot). Kolory z `marka/marka.json`. Mapa z OpenFreeMap (dane OpenStreetMap, wolno komercyjnie, atrybucja w rogu), render potrzebuje internetu. Gotowy MP4 wstaw do rolki jako wstawkę `"tryb": "pelny"`. Pinezka tylko na rejon lub ulicę, nigdy na dokładny adres.

## Pliki

- `skrypty/montuj.py` – składa rolkę z `rolka.json`
- `skrypty/render_nakladki.mjs` – render plansz HTML do przezroczystych klatek
- `skrypty/transkrybuj.py` – transkrypcja słowo po słowie (Whisper, lokalnie)
- `skrypty/tnij_cisze.py` – wycinanie pauz (wariant kamera)
- `skrypty/dzwieki.py` – świst i uderzenie generowane kodem
- `szablony/nakladki.html` – wygląd i animacje wszystkich plansz
- `marka/marka.json` – kolory, nazwa, logo (na razie tymczasowe)
- `lekcje.md`, `CLAUDE.md`, `.claude/skills/montuj-rolke/` – zasady i skill dla Claude Code

## Wygląd obrazu (przy każdej rolce)

Pole `"obraz"` w rolka.json (SR ustawia je na etapie podglądu):
- `kontrast`: `naturalny` / `mocny` (głębsze czernie, krzywa S, +8% nasycenia),
- `ostrosc`: `zwykla` / `ostrzej` / `mocno` (unsharp tylko na jasności),
- `tlo`: `bez` / `lekko` / `mocno` – rozmycie tła za osobą (gblur sigma 7 / 16) z maską MediaPipe przez całą rolkę.
  Wstawki b-roll na pełny ekran i w okienku zostają ostre. Rozmycie wydłuża render (maska na każdej klatce).

## Okładki

`python skrypty/okladka.py rolka.json wynik/okladki --tytul "Tytuł z *akcentem*" [--nadtytul "..."] [--czasy 3.5,12]`
- ocenia klatki ujęć co 0,4 s (MediaPipe Face Landmarker, `modele/face_landmarker.task`): ostrość twarzy, otwarte oczy, uśmiech, usta nie w połowie słowa, twarz w strefie 3:4,
- 3 najlepsze kadry (co najmniej 2 s od siebie), każdy z innym układem tytułu: `nad` (nad głową), `za` (za postacią, maska osoby), `dol` (pod brodą),
- tytuł nigdy na twarzy, zawsze w strefie 240–1680 px (siatka profilu Instagrama przycina okładkę do 3:4),
- wygląd kadru jak w renderze (pole `kolor` i `obraz`), czcionka tytułu z `marka.czcionki`,
- wynik: `okladka_N.jpg` (1080×1920), `profil_N.jpg` (podgląd siatki), `okladki.json`. Szablon: `szablony/okladka.html`, render `skrypty/okladka.mjs`.
SR robi okładki sam po renderze (etap „Gotowa rolka”): wybór, zmiana tytułu, własne sekundy kadrów.

## Styl „Prezentacja” (spacer premium, bez lektora)

Wzór: 4 rolki premium od Mateusza (19.12.2026). Same ujęcia mieszkania, cięcia równo w rytm muzyki, minimum tekstu.
- `skrypty/rytm.py muzyka.mp3 --json rytm.json`: tempo i pierwsze uderzenie (bez dodatkowych bibliotek). SR ustawia `dzwiek.muzyka_od` na pierwsze uderzenie, a ujęcia mają długość całkowitej liczby uderzeń (`plan.ujecia_prezentacji`, tempo szybkie/spokojne/wolne).
- Plansze: `logo_lux` (nazwa marki + `marka.podpis`, wyłania się z rozmycia), `lokalizacja_lux` (`lewa`/`prawa`, `|` = nowa linia), `parametry_lux` (jedna linia liczb, tylko z oferty), `plansza_lux` (grafitowa plansza z logo, `linia: true` = rysowana linia).
- Czcionka Michroma (OFL, szablony/fonty), kolory naturalne (kontrast 1.0, podniesione cienie), przejścia `ciecie`.

## Selekcja ujęć (Prezentacja)

`python skrypty/selekcja.py <folder> klip1.mp4 klip2.mp4 ... [--okno 2.0]`: w każdym klipie najlepszy fragment (ostrość z laplasjanu, szarpnięcia z korelacji fazowej, światło), ocena 0–100 i arkusze ponumerowanych kadrów (po 12) do opisu przez AI. Liczy na małym obrazie (270×480, 6 kl/s), 3 klipy naraz, wyniki w `pamiec.json` (każdy klip raz).
SR (`selekcja_ujec`) daje arkusze modelowi (pomieszczenie, szeroki/detal/dron, ocena, powtórki), a `plan.kolejnosc_prezentacji` układa: najładniejsze wnętrze na start, pomieszczenia razem, detal co 2–3 ujęcia, dron na końcu. Odrzucone mają powód i da się je przywrócić w SR.
