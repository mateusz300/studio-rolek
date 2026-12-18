"""Generuje kamera_v2.json z planu cięć (ujecia.json) – rolka testowa, wersja 2."""
import json
uj = json.load(open("ujecia.json"))
for u in uj: u["srodek"] = [0.48, 0.38]
uj[0].update(zoom=1.0, zoom_do=1.12)
i = next(k for k, u in enumerate(uj) if u["od"] <= 42.0 < u["do"])
a = dict(uj[i]); b = dict(uj[i]); a["do"] = 41.98; b["od"] = 41.98; b["zoom"] = 1.32; b["przejscie"] = "ciecie"
uj[i:i+1] = [a, b]
for u in uj:
    if abs(u["od"] - 84.89) < 0.05: u["zoom"] = 1.28
uj[-1]["stopklatka"] = 2.8
Z = "za"
R = {
 "_opis": "Wersja 2. Styl inspirowany rolkami wskazanymi przez Mateusza (tekst za postacią, karty, minimalne napisy). Teksty plansz to propozycja.",
 "typ": "kamera", "ujecia": uj,
 "marka": {"czcionki": "kinowy", "kolor_akcent": "#EDBE52"},
 "kolor": {"kontrast": 1.06, "nasycenie": 1.1, "cieplo": 3},
 "dzwiek": {"glosnosc_ujec": 1.0, "czyszczenie": True, "efekty": True, "glosnosc_efektow": 0.3},
 "napisy": {"plik": "slowa.json", "ze_zrodla": True, "poprawki": {"obużyła.": "oburzyła."}},
 "styl_napisow": {"top": 1150, "max_slow": 2, "max_znakow": 14, "minimal": True, "rozmiar": 62, "male_litery": True,
                  "wyroznij": ["złe", "mogę", "papierze", "śmietnik", "północ", "południe", "słaby", "wprost", "kupisz", "folderze"]},
 "wstawki": [{"plik": "mieszkanie_broll.mp4", "zrodlo_od": 2.6, "od": "z47.5", "do": "z49.38", "tryb": "za_toba"}],
 "elementy": [
   {"typ": "pasek_postepu", "od": 0, "do": "koniec"},
   {"typ": "duzy", "warstwa": Z, "od": 0.05, "do": "z38.5", "top": 250, "rozmiar": 200, "nad": "powiedziałem klientowi", "tekst": "Nie kupuj|tego|mieszkania", "jasne_linie": [1]},
   {"typ": "duzy", "warstwa": Z, "od": "z41.98", "do": "z42.7", "top": 330, "rozmiar": 300, "tekst": "Ja|mogę."},
   {"typ": "wyszukiwarka", "od": "z43.3", "do": "z45.7", "tekst": "mieszkanie z planu – na co uważać?"},
   {"typ": "lista", "od": "z45.8", "do": "z51.2", "tytul": "Kupujesz na papierze", "podswietl_aktualny": True,
    "punkty": [{"tekst": "Co jest *pod oknem*?", "od": "z45.86", "ikona": "eye-off"}, {"tekst": "Na którą stronę *okna*?", "od": "z47.56", "ikona": "compass"}, {"tekst": "Co powstanie *obok*?", "od": "z49.44", "ikona": "construction"}]},
   {"typ": "naklejka", "od": "z52.4", "do": "z53.8", "ikona": "trash-2", "tekst": "śmietnik", "x": 620, "top": 400},
   {"typ": "naklejka", "od": "z53.88", "do": "z56.7", "ikona": "compass", "tekst": "północ = południe?", "x": 90, "top": 400},
   {"typ": "naklejka", "od": "z56.94", "do": "z59.9", "ikona": "car", "tekst": "droga szybkiego ruchu", "x": 620, "top": 400},
   {"typ": "karta_info", "od": "z59.94", "do": "z61.15", "ikona": "file-text", "tytul": "Nie ma w folderze", "opis": "dewelopera", "top": 420},
   {"typ": "etykieta", "od": "z66.0", "do": "z69.5", "tekst": "Biuro sprzedaży", "opis": "historia z mojej pracy", "ikona": "building-2", "top": 330},
   {"typ": "karta_info", "od": "z69.6", "do": "z71.15", "ikona": "megaphone", "tytul": "„Układ jest słaby”", "opis": "powiedziałem wprost", "obrot": 3, "top": 420},
   {"typ": "duzy", "warstwa": Z, "od": "z84.9", "do": "z87.0", "top": 300, "rozmiar": 220, "nad": "i właśnie to", "tekst": "Nas|różniło", "jasne_linie": [0]},
   {"typ": "lista", "od": "z87.0", "do": "z92.05", "tytul": "Różnica",
    "punkty": [{"tekst": "Ona: pracuje dla *jednej inwestycji*", "od": "z87.08", "ikona": "building"}, {"tekst": "Ja: mówię *wprost*", "od": "z89.46", "ikona": "handshake"}]},
   {"typ": "duzy", "warstwa": Z, "od": "z94.6", "do": "z95.33", "top": 330, "rozmiar": 270, "tekst": "Wprost."},
   {"typ": "cta", "od": "z98.6", "do": "koniec", "tekst": "Kupujesz mieszkanie? *Zapytaj mnie wprost*", "podtekst": "Napisz, co oglądasz. Powiem Ci, co o nim myślę."}
 ],
 "wyjscie": "kamera_v2.mp4"
}
json.dump(R, open("kamera_v2.json", "w"), ensure_ascii=False, indent=1)
