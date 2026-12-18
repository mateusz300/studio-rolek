"""Wariant „Ty w kadrze”: plan cięć z transkrypcji słowo po słowie.
Zostawia tylko wskazane fragmenty (np. najlepsze duble), wycina pauzy między słowami dłuższe niż --przerwa
i na każdym cięciu zmienia przybliżenie (jump cut z punch-inem), żeby obraz żył co 1,5–3 s.

Użycie:
  python skrypty/plan_ciec.py slowa.json nagranie.mp4 --zostaw "35.2-42.7,43.3-61.2" > ujecia.json
Wynik: lista ujęć do wklejenia w rolka.json (pole "ujecia"). Czasy plansz podawaj potem jako "z47.5"
(chwila nagrania źródłowego), a napisy jako {"plik": "slowa.json", "ze_zrodla": true}.
"""
import argparse, json, sys

p = argparse.ArgumentParser()
p.add_argument("slowa"); p.add_argument("nagranie")
p.add_argument("--zostaw", required=True, help="fragmenty źródła do zachowania, np. 35.2-42.7,43.3-61.2")
p.add_argument("--przerwa", type=float, default=0.38, help="pauza między słowami, od której tniemy [s]")
p.add_argument("--margines", type=float, default=0.09, help="oddech przed i po słowach [s]")
p.add_argument("--zoomy", default="1.0,1.16", help="przybliżenia na zmianę przy kolejnych cięciach")
p.add_argument("--srodek", default="0.5,0.36", help="punkt, na który robimy zoom (twarz), ułamki szer./wys.")
p.add_argument("--min", type=float, default=0.9, help="najkrótsze ujęcie [s]; krótsze łączy z poprzednim")
p.add_argument("--max", type=float, default=3.5, help="dłuższe ujęcia dzieli na granicy zdań/fraz (zmiana zoomu bez cięcia czasu)")
a = p.parse_args()

slowa = json.load(open(a.slowa, encoding="utf-8"))
zakresy = [tuple(map(float, z.split("-"))) for z in a.zostaw.split(",")]
zoomy = [float(z) for z in a.zoomy.split(",")]
srodek = [float(x) for x in a.srodek.split(",")]

kawalki = []  # [start, koniec, słowa]
for z0, z1 in zakresy:
    ws = [w for w in slowa if w["od"] >= z0 - 0.05 and w["do"] <= z1 + 0.05]
    if not ws: continue
    grupa = [ws[0]]
    for prev, cur in zip(ws, ws[1:]):
        if cur["od"] - prev["do"] > a.przerwa:
            kawalki.append([grupa[0]["od"], grupa[-1]["do"], grupa]); grupa = []
        grupa.append(cur)
    kawalki.append([grupa[0]["od"], grupa[-1]["do"], grupa])


def podziel(k):
    """Za długi kawałek dzielimy w połowie pauzy po słowie z interpunkcją najbliżej środka."""
    s, e, ws = k
    if e - s <= a.max or len(ws) < 4: return [k]
    srodek_t = (s + e) / 2
    kand = [i for i in range(1, len(ws) - 1) if ws[i - 1]["slowo"][-1] in ".,?!:;" and ws[i]["od"] - s > 1.2 and e - ws[i - 1]["do"] > 1.2]
    if not kand: kand = [i for i in range(2, len(ws) - 1) if ws[i]["od"] - s > 1.5 and e - ws[i - 1]["do"] > 1.5]
    if not kand: return [k]
    i = min(kand, key=lambda j: abs(ws[j]["od"] - srodek_t))
    ciecie = (ws[i - 1]["do"] + ws[i]["od"]) / 2
    return podziel([s, ciecie - a.margines, ws[:i]]) + [dict(ciagly=True)] + podziel([ciecie + a.margines, e, ws[i:]])


podzielone = []
for k in kawalki:
    podzielone += podziel(k)
kawalki = []
ciagly = False
for k in podzielone:
    if isinstance(k, dict): ciagly = True; continue
    kawalki.append([k[0], k[1], ciagly]); ciagly = False

# zbyt krótkie kawałki dołącz do poprzednich (zostawiając pauzę), żeby nie migało
scalone = []
for k in kawalki:
    if scalone and k[1] - k[0] < a.min and k[0] - scalone[-1][1] < 1.0:
        scalone[-1][1] = k[1]
    else:
        scalone.append(list(k))

# --- Dociągnięcie cięć do ciszy w dźwięku (Whisper często kończy słowo za wcześnie i ucina końcówkę) ---
import subprocess
import numpy as np
SR = 16000
pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", a.nagranie, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], capture_output=True).stdout
x = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
RAM = int(SR * 0.01)
db = 20 * np.log10(np.sqrt(np.mean(x[: len(x) // RAM * RAM].reshape(-1, RAM) ** 2, axis=1)) + 1e-6)
prog = max(np.percentile(db, 15) + 8, np.median(db) - 14)  # próg ciszy względem szumu tła i typowej głośności mowy
starty_slow = sorted(w["od"] for w in slowa)


def koniec_dzwieku(t, limit):
    """Pierwsza chwila po t, gdy przez 80 ms jest cisza (nie dalej niż limit)."""
    i = int(t * 100)
    while i < min(len(db) - 8, int(limit * 100)):
        if (db[i:i + 8] < prog).all(): return i / 100
        i += 1
    return limit


def poczatek_dzwieku(t, limit):
    i = int(t * 100)
    while i > max(8, int(limit * 100)):
        if (db[i - 8:i] < prog).all(): return i / 100
        i -= 1
    return limit


ujecia = []
for i, (s, e, ciag) in enumerate(scalone):
    if i + 1 == len(scalone) or not scalone[i + 1][2]:  # prawdziwe cięcie (z wycięciem czasu) po tym ujęciu
        nast = next((t for t in starty_slow if t > e + 0.02), e + 1.0)
        e = koniec_dzwieku(e, min(e + 0.6, nast - 0.06)) + 0.04 - a.margines
    if not ciag:
        poprz = max([w["do"] for w in slowa if w["do"] < s - 0.02], default=0)
        s = poczatek_dzwieku(s, max(s - 0.4, poprz + 0.06)) - 0.03 + a.margines
    # przy podziale ciągłym (bez wycinania czasu) końce stykają się dokładnie w połowie pauzy
    s_ = s - a.margines if not ciag else s - a.margines
    u = {"plik": a.nagranie, "od": round(max(0, s_), 3), "do": round(e + a.margines, 3),
         "zoom": zoomy[i % len(zoomy)], "srodek": srodek}
    if i: u["przejscie"] = "ciecie"
    ujecia.append(u)
# Jeśli po dociągnięciu do ciszy ujęcia na siebie zachodzą, pauzy tak naprawdę nie było (Whisper źle
# podał czasy): łączymy je bez wycinania czasu, w najcichszym miejscu między nimi.
for p_, c_ in zip(ujecia, ujecia[1:]):
    if p_["do"] > c_["od"] - 0.02:
        a_, b_ = int(min(c_["od"], p_["do"]) * 100) - 5, int(max(c_["od"], p_["do"]) * 100) + 5
        t = (a_ + int(np.argmin(db[a_:b_]))) / 100
        p_["do"] = c_["od"] = round(t, 3)
dl = sum(u["do"] - u["od"] for u in ujecia)
print(json.dumps(ujecia, ensure_ascii=False, indent=1))
print(f"ujęć: {len(ujecia)}, długość po cięciu: {dl:.1f} s", file=sys.stderr)
