"""Logika Studia rolek bez zależności: propozycja cięć, plan ekranów, budowa rolka.json dla silnika.

Czasy plansz w rolkach „Ty w kadrze” zapisuję jako "z<sekunda nagrania źródłowego>" (silnik przelicza je na czas
w rolce), więc plan nie rozjeżdża się, gdy zmienisz cięcie. W spacerze czasy liczę od ujęć ("u2+0.2", "koniec-2.5").
"""
import re, unicodedata

OGONKI = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")


def bez_ogonkow(s):
    return unicodedata.normalize("NFKD", s.translate(OGONKI)).encode("ascii", "ignore").decode()


def norm(w):
    return re.sub(r"[^\wąćęłńóśźż]", "", w.lower())


WYPELNIACZE = re.compile(r"^(y+|e+|ee+m*|y+m+|m+|hm+|yhm|aaa+|eh+)$")


def cena_tekst(c):
    try:
        n = int(re.sub(r"\D", "", str(c)))
    except ValueError:
        return str(c)
    return f"{n:,}".replace(",", " ") + " zł"


def kwota(c):
    d = re.sub(r"\D", "", str(c or ""))
    return int(d) if d else None


# ------------------------------------------------------------------ cięcie
def frazy(slowa, przerwa=0.6):
    """Dzieli słowa na frazy po pauzach i końcach zdań. Zwraca listy indeksów."""
    out, cur = [], []
    for i, w in enumerate(slowa):
        if cur and (w["od"] - slowa[cur[-1]]["do"] > przerwa):
            out.append(cur); cur = []
        cur.append(i)
        if w["slowo"].rstrip()[-1:] in ".?!":
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    return out


def propozycja_usuniec(slowa, scenariusz=""):
    """Automat jak w filmie: wypełniacze („yyy”), nieudane podejścia (fraza powtórzona dalej) i urwane początki.
    Zostawia ostatnie podejście. Zwraca (zbiór indeksów do usunięcia, {indeks: powód})."""
    usun, powody = set(), {}
    for i, w in enumerate(slowa):
        if WYPELNIACZE.match(norm(w["slowo"])):
            usun.add(i); powody[str(i)] = "wypełniacz"
    fr = frazy(slowa)
    klucz = lambda f, n: [norm(slowa[i]["slowo"]) for i in f if i not in usun][:n]
    for a in range(len(fr)):
        ka = klucz(fr[a], 3)
        if len(ka) < 2:
            continue
        for b in range(a + 1, min(a + 4, len(fr))):
            kb = klucz(fr[b], 3)
            n = min(len(ka), len(kb), 3)
            if n >= 2 and ka[:n] == kb[:n]:
                for i in fr[a]:
                    if i not in usun:
                        usun.add(i); powody[str(i)] = "dubel"
                break
    # powtórzone słowo tuż obok („dla dla”): zostaw drugie
    for i in range(1, len(slowa)):
        if i - 1 not in usun and i not in usun and norm(slowa[i]["slowo"]) == norm(slowa[i - 1]["slowo"]) and len(norm(slowa[i]["slowo"])) > 1 \
                and slowa[i]["od"] - slowa[i - 1]["do"] < 0.8:
            usun.add(i - 1); powody[str(i - 1)] = "pomyłka"
    return usun, powody


def zakresy_do_zostawienia(slowa, usun):
    out, cur = [], None
    for i, w in enumerate(slowa):
        if i in usun:
            if cur:
                out.append(cur); cur = None
            continue
        if cur is None:
            cur = [w["od"], w["do"]]
        else:
            cur[1] = w["do"]
    if cur:
        out.append(cur)
    return [(round(a, 2), round(b, 2)) for a, b in out]


# ------------------------------------------------------------------ spacer
def tekst_lektora(m):
    """Szkic tekstu lektora z danych oferty (60–90 słów). Liczby tylko z formularza."""
    o = m.get("oferta", {})
    sc = m.get("scenariusz", {})
    if sc.get("tryb") == "mam" and sc.get("sceny"):
        return "\n".join(s.get("lektor", "") for s in sc["sceny"] if s.get("lektor"))
    zd = []
    lok = o.get("lokalizacja")
    zd.append(f"Szukasz mieszkania{' – ' + lok if lok else ''}? Zobacz to.")
    par = []
    if o.get("pokoje"):
        par.append(f"{o['pokoje']} pokoje" if str(o["pokoje"]) in "234" else f"{o['pokoje']} pokoi")
    if o.get("metraz"):
        par.append(f"{str(o['metraz']).replace('m²', '').strip()} metrów")
    if o.get("pietro"):
        par.append(f"piętro {o['pietro']}")
    if par:
        zd.append(", ".join(par).capitalize() + ".")
    for a in o.get("atuty", []) or []:
        if a:
            zd.append(a[0].upper() + a[1:] + ".")
    if o.get("cena"):
        zd.append(f"Cena: {cena_tekst(o['cena'])}.")
    zd.append(re.sub(r"\*", "", o.get("cta") or "Napisz OFERTA") + ", a wyślę Ci plan i szczegóły.")
    return " ".join(zd)


PRZEJSCIA_SPACERU = ["whip", "karta", "przenikanie", "kurtyna", "zoom"]


def ujecia_spaceru(m, slowa):
    uj = m["pliki"]["ujecia"]
    calosc = (slowa[-1]["do"] + 0.8) if slowa else max(12, 3.2 * len(uj))
    na_ujecie = max(1.6, calosc / max(1, len(uj)))
    out = []
    for i, u in enumerate(uj):
        d = (u.get("info") or {}).get("czas") or na_ujecie + 1
        od = 0.4 if d > na_ujecie + 0.8 else 0
        e = {"plik": "zrodlo/" + u["plik"], "od": round(od, 2), "do": round(min(d - 0.1, od + na_ujecie), 2), "nazwa": u.get("nazwa", "")}
        if i:
            e["przejscie"] = PRZEJSCIA_SPACERU[(i - 1) % len(PRZEJSCIA_SPACERU)]
        out.append(e)
    if out:
        out[-1]["stopklatka"] = 2.6
    return out


# ------------------------------------------------------------------ styl „Prezentacja” (spacer bez lektora, cięcia w rytm muzyki)
TEMPO_CIEC = {"szybkie": 0.6, "spokojne": 1.2, "wolne": 1.6}  # docelowa długość ujęcia w sekundach (dociągana do uderzeń)
FPS = 30


# Kolejność pomieszczeń jak we wzorach premium. Ujęcia jednego pomieszczenia zawsze obok siebie (zasada Mateusza, 19.12).
# Po mocnym otwarciu: kolejność jak spacer po mieszkaniu (strefa dzienna, korytarz, łazienka, strefa nocna, na koniec widoki).
POMIESZCZENIA = ["salon", "jadalnia", "kuchnia", "przedpokoj", "lazienka", "sypialnia", "pokoj", "gabinet", "garderoba", "inne",
                 "balkon", "taras", "widok", "ogrod", "klatka", "zewnatrz", "dron"]
PROMPT_SELEKCJA = """Jesteś montażystą rolek z prezentacją mieszkań premium. Obejrzyj obrazy: {pliki}.
Każdy kafelek to kadr z jednego klipu, numer klipu jest w lewym górnym rogu. Ocen KAŻDY numer: {numery}.
Zwróć wyłącznie JSON: lista obiektów {{"nr": 1, "pomieszczenie": "...", "typ": "szeroki|detal|dron", "ladnosc": 1-10, "duplikat_z": null, "opis": "3-6 słów po polsku"}}.
pomieszczenie: jedno z {pomieszczenia}. Detal (lampa, kran, klamka, wazon) przypisz do pomieszczenia, w którym jest.
ladnosc: światło, kompozycja, porządek w kadrze, czy to dobre ujęcie do reklamy. duplikat_z: numer klipu prawie identycznego, gorszego nie oceniaj wyżej.
Nie zgaduj pomieszczenia, gdy nie widać: wtedy "inne"."""


PROG_POWTORKI = 0.86  # podobieństwo kadrów (korelacja miniatur), od którego dwa klipy to „to samo ujęcie”


def _norm(v):
    n = len(v); sr = sum(v) / n
    d = [x - sr for x in v]
    sd = (sum(x * x for x in d) / n) ** 0.5 or 1.0
    return [x / sd for x in d]


def podobienstwo(p1, p2):
    """Jak bardzo dwa klipy pokazują to samo: najwyższa korelacja z 3x3 par miniatur (początek/środek/koniec najlepszego fragmentu).
    Odporne na inną jasność; kamera, która przejechała tę samą drogę, daje wysoką wartość w którejś parze."""
    if not p1 or not p2:
        return 0.0
    a = [_norm(x) for x in p1]; b = [_norm(x) for x in p2]
    return max(sum(x * y for x, y in zip(u, w)) / len(u) for u in a for w in b)


def powtorki(klipy, prog=PROG_POWTORKI):
    """Pary klipów prawie identycznych (wg podpisu wizualnego z selekcja.py): [(nr1, nr2, podobieństwo)], od najbardziej podobnych."""
    z = [k for k in klipy if k.get("podpis")]
    pary = []
    for i in range(len(z)):
        for j in range(i + 1, len(z)):
            s = podobienstwo(z[i]["podpis"], z[j]["podpis"])
            if s >= prog:
                pary.append((z[i]["nr"], z[j]["nr"], round(s, 3)))
    return sorted(pary, key=lambda x: -x[2])


def kolejnosc_prezentacji(klipy, reczne=None, max_ujec=16):
    """klipy: wyniki selekcji (nr od 1, ocena_tech, od, do) + opis AI (pomieszczenie, typ, ladnosc, duplikat_z).
    Zwraca (wybrane w kolejności, odrzucone z powodem). Ujęcia jednego pomieszczenia idą razem, detal co 2–3 ujęcia w obrębie pomieszczenia."""
    reczne = reczne or {}
    wymus, wyrzuc = set(reczne.get("wymuszone", [])), set(reczne.get("wyrzucone", []))
    for k in klipy:
        k["wynik"] = 0.5 * (k.get("ocena_tech") or 50) + 5 * (k.get("ladnosc") or 6)
    wybrane, odrzucone = [], []
    po_nr = {k["nr"]: k for k in klipy}
    # powtórki: grupy prawie identycznych klipów (po obrazie z selekcja.py + wskazania AI). Z każdej grupy zostaje JEDNO,
    # najlepsze ujęcie (albo to, które przywróciłeś ręcznie). Wcześniej flaga AI potrafiła wyrzucić lepsze, a zostawić duplikat.
    # Grupowanie „każdy z każdym” (nie łańcuchem): klip dołącza do grupy tylko, gdy jest podobny do WSZYSTKICH jej członków.
    # Szeroki z detalem tego samego miejsca łączymy dopiero przy prawie pełnej zgodności (0,93), żeby nie gubić dobrych detali.
    pod = {}
    z = [k for k in klipy if k.get("podpis") and "od" in k and k["nr"] not in wyrzuc]
    for i in range(len(z)):
        for j in range(i + 1, len(z)):
            pod[(z[i]["nr"], z[j]["nr"])] = pod[(z[j]["nr"], z[i]["nr"])] = podobienstwo(z[i]["podpis"], z[j]["podpis"])

    def ta_sama(x, y):
        if (x.get("duplikat_z") == y["nr"] or y.get("duplikat_z") == x["nr"]) and x.get("typ") == y.get("typ"):
            return True
        prog = PROG_POWTORKI if (x.get("typ") == "detal") == (y.get("typ") == "detal") else 0.93
        return pod.get((x["nr"], y["nr"]), 0) >= prog
    grupy_p = []
    for k in sorted([k for k in klipy if "od" in k and k["nr"] not in wyrzuc], key=lambda k: (k["nr"] not in wymus, -k["wynik"])):
        for g in grupy_p:  # najlepsze idą pierwsze, więc pierwszy członek grupy to jej najlepsze ujęcie
            if all(ta_sama(k, c) for c in g):
                g.append(k); break
        else:
            grupy_p.append([k])
    for g in grupy_p:
        for k in g[1:]:
            if k["nr"] not in wymus:
                k["_powtorka_z"] = g[0]["nr"]
    for k in klipy:
        powod = None
        if k["nr"] in wyrzuc: powod = "wyrzucone przez Ciebie"
        elif "od" not in k: powod = "za krótki klip"
        elif k["nr"] in wymus: powod = None
        elif k.get("_powtorka_z"): powod = f"prawie to samo co ujęcie {k['_powtorka_z']}"
        elif (k.get("drgania") or 0) > 3.8 or (k.get("drgania_max") or 0) > 15: powod = "kamera drga (nawet w najspokojniejszym fragmencie)"
        elif (k.get("ocena_tech") or 50) < 30: powod = ", ".join(k.get("uwagi") or ["słaba jakość"])
        elif (k.get("ladnosc") or 6) <= 3 or (k.get("pomieszczenie") == "inne" and (k.get("ladnosc") or 6) <= 4): powod = "słabe ujęcie (ocena AI)"
        elif k.get("typ") == "detal" and (k.get("ocena_tech") or 50) < 45: powod = "detal: " + ", ".join(k.get("uwagi") or ["słaba jakość"])
        (odrzucone.append(dict(k, powod=powod)) if powod else wybrane.append(k))
    # najwyżej 3 ujęcia z jednego pomieszczenia (salon 4): kolejne kadry tego samego wnętrza nudzą
    # Wyjątek: kadr zupełnie inny niż już wybrane z tej etykiety (np. druga łazienka) wchodzi ponad limit.
    # Trzeci szeroki z jednego pomieszczenia tylko, gdy wyraźnie inny niż dwa poprzednie (podobieństwo < 0,75).
    # Dwa szerokie z prawie tego samego miejsca (>= 0,80) albo dwa podobne detale (>= 0,70) w jednym pomieszczeniu: zostaje lepszy.
    limit_p = lambda p: 4 if p in ("salon", "dron") else 3
    ile_p, juz = {}, {}
    sim = lambda x, y: pod.get((x["nr"], y["nr"]), 0)
    for k in sorted(wybrane, key=lambda k: (k["nr"] not in wymus, -k["wynik"])):
        p = k.get("pomieszczenie")
        if not p or p == "inne":
            continue
        inne_juz = juz.setdefault(p, [])
        szer_juz = [x for x in inne_juz if x.get("typ") != "detal"]
        osobne = inne_juz and max(sim(k, x) for x in inne_juz) < 0.65
        za_duzo = (ile_p.get(p, 0) >= limit_p(p) and not (osobne and ile_p.get(p, 0) < 4)) or \
                  (k.get("typ") == "detal" and sum(1 for x in inne_juz if x.get("typ") == "detal") >= 2) or \
                  (k.get("typ") != "detal" and len(szer_juz) >= 2 and max(sim(k, x) for x in szer_juz) >= 0.75) or \
                  (k.get("typ") != "detal" and any(sim(k, x) >= 0.80 for x in inne_juz)) or \
                  (k.get("typ") == "detal" and any(sim(k, x) >= 0.70 for x in inne_juz if x.get("typ") == "detal"))
        if za_duzo and k["nr"] not in wymus:
            k["_za_duzo"] = True
            continue
        ile_p[p] = ile_p.get(p, 0) + 1; inne_juz.append(k)
    odrzucone += [dict(k, powod="z tego pomieszczenia są już lepsze, podobne ujęcia") for k in wybrane if k.get("_za_duzo")]
    wybrane = [k for k in wybrane if not k.get("_za_duzo")]
    if len(wybrane) > max_ujec:  # rolka ok. 20–30 s, ok. 14–16 ujęć
        wybrane.sort(key=lambda k: -k["wynik"])
        odrzucone += [dict(k, powod="za dużo ujęć, słabsze odpadło") for k in wybrane[max_ujec:] if k["nr"] not in wymus]
        wybrane = [k for k in wybrane[:max_ujec]] + [k for k in wybrane[max_ujec:] if k["nr"] in wymus]
    if not any(k.get("pomieszczenie") for k in wybrane):  # bez opisu AI: kolejność wgrania, tylko odsiew
        return sorted(wybrane, key=lambda k: k["nr"]), odrzucone
    grupy = {}
    for k in wybrane:
        p = k.get("pomieszczenie") if k.get("pomieszczenie") in POMIESZCZENIA else "inne"
        grupy.setdefault(p, []).append(k)
    otw = max((k for k in wybrane if k.get("typ") != "detal" and k.get("pomieszczenie") not in ("dron", "zewnatrz", "klatka", "przedpokoj", "inne", "garderoba")), key=lambda k: k["wynik"], default=None)
    porz = sorted(grupy, key=POMIESZCZENIA.index)
    if otw:  # najładniejsze wnętrze otwiera rolkę razem ze swoim pomieszczeniem
        p0 = otw.get("pomieszczenie") if otw.get("pomieszczenie") in POMIESZCZENIA else "inne"
        porz.remove(p0); porz.insert(0, p0)
    # dron: najładniejszy otwiera rolkę (jak we wzorach, z lokalizacją), pozostałe zamykają
    drony = grupy.get("dron", [])
    dron_start = max(drony, key=lambda k: k["wynik"]) if drony and max(k.get("ladnosc") or 0 for k in drony) >= 8 else None
    wynik = [dron_start] if dron_start else []
    if dron_start:
        drony.remove(dron_start)
        if not drony: porz.remove("dron")
    for p in porz:
        g = grupy[p]
        szer = sorted([k for k in g if k.get("typ") != "detal"], key=lambda k: -k["wynik"])
        det = sorted([k for k in g if k.get("typ") == "detal"], key=lambda k: -k["wynik"])
        if otw in szer:
            szer.remove(otw); szer.insert(0, otw)
        seq = []
        while szer or det:  # szeroki, detal, szeroki, detal... (najpierw widać, gdzie jesteśmy, potem szczegół)
            seq += szer[:1]; szer = szer[1:]
            if det: seq.append(det.pop(0))
            if not szer: seq += det; det = []
        wynik += seq
    # słaby kadr (korytarz, pusty pokój, niska ocena) nie zamyka rolki: ostatnie ujęcie stoi pod planszą z logo
    slabe = lambda k: k.get("pomieszczenie") in ("przedpokoj", "inne", "garderoba", "klatka") or (k.get("ladnosc") or 6) <= 5
    while len(wynik) > 10 and slabe(wynik[-1]) and wynik[-1]["nr"] not in wymus:
        odrzucone.append(dict(wynik.pop(), powod="słaby kadr na koniec rolki"))
    return wynik, odrzucone


def ujecia_prezentacji(m, rytm=None, wybor=None):
    """Ujęcia w takt muzyki: cięcie zawsze na uderzeniu. Tryb „szybkie”: każde ujęcie tyle samo uderzeń.
    „spokojne”/„wolne”: ujęcie trwa tyle, ile płynny ruch kamery z selekcji (nudne pomieszczenia krócej), max ok. 30 s rolki.
    wybor: kolejność z selekcji [{"i": indeks pliku, "od", "do" najlepszego fragmentu, "nazwa"}]."""
    wszystkie = m["pliki"]["ujecia"]
    if wybor:
        uj = [dict(wszystkie[w["i"]], _okno=(w["od"], w["do"]), nazwa=w.get("nazwa", ""), pomieszczenie=w.get("pomieszczenie"), ladnosc=w.get("ladnosc"))
              for w in wybor if w["i"] < len(wszystkie)]
    else:
        uj = wszystkie
    okres = (rytm or {}).get("okres") or 0.6
    # zwolnienia: nagrania 50+ kl./s grają w połowie prędkości (płynnie, bo rolka ma 30 kl./s). "bez" = wszystko w normalnym tempie.
    zw = m.get("zwolnienia") or "auto"
    # 50/60 kl./s: pół prędkości bez utraty płynności; 30 kl./s: lekko, 0,8x (klatki pośrednie mieszane w silniku)
    tempo_u = lambda u: 1.0 if zw != "auto" else (0.5 if ((u.get("info") or {}).get("fps") or 30) >= 49 else 0.8)
    tryb = m.get("tempo_ciec") or "spokojne"
    zakres = {"spokojne": (1.2, 3.4), "wolne": (1.6, 4.0)}.get(tryb)
    if zakres:  # długość ujęcia = długość płynnego ruchu kamery z selekcji, dociągnięta do całych uderzeń
        dlug = []
        for u in uj:
            tp = tempo_u(u)
            chce = ((u["_okno"][1] - u["_okno"][0]) if u.get("_okno") else 2.0) / tp
            nudne = u.get("pomieszczenie") in ("przedpokoj", "inne", "garderoba") or (u.get("ladnosc") or 6) <= 5
            gora = min(zakres[1], 1.6) if nudne else zakres[1]
            chce = max(zakres[0], min(gora, chce))
            # w dół do całych uderzeń: ujęcie nie wychodzi poza spokojny fragment z selekcji (najwyżej o 15% uderzenia)
            kk = max(1, int(chce / okres + 0.15))
            if okres < 0.55 and kk % 2 and kk > 1:  # szybka muzyka: parzyście uderzeń, cięcia na mocnych częściach taktu
                kk -= 1
            dlug.append(max(1, kk))
        while sum(dlug) * okres > 30 and max(dlug) > 1:  # rolka najwyżej ok. 30 s: skracamy najdłuższe
            dlug[dlug.index(max(dlug))] -= 1
    else:
        dlug = None
    cel = TEMPO_CIEC.get(m.get("tempo_ciec") or "spokojne", 1.2)
    k = max(1, round(cel / okres))
    while len(uj) * k * okres < 18 and k * okres < 4:
        k += 1
    out, bity = [], 0
    for i, u in enumerate(uj):
        dl = (u.get("info") or {}).get("czas") or 6
        tp = tempo_u(u)
        kk = dlug[i] if dlug else k
        while kk > 1 and 0.5 + kk * okres * tp > dl - 0.1:  # krótkie ujęcie: mniej uderzeń
            kk -= 1
        # granice w klatkach liczone od początku rolki, żeby błędy zaokrągleń się nie sumowały
        a, b = round(bity * okres * FPS), round((bity + kk) * okres * FPS)
        d = (b - a) / FPS + (1 / FPS if i < len(uj) - 1 else 0)  # cięcie „zjada” 1 klatkę w silniku
        d_zr = d * tp  # tyle sekund nagrania zużywa ujęcie (przy zwolnieniu połowa)
        od = 0.5 if dl > d_zr + 0.7 else 0
        if u.get("_okno"):  # środek najlepszego fragmentu z selekcji
            srodek = (u["_okno"][0] + u["_okno"][1]) / 2
            od = max(0.0, min(dl - d_zr - 0.05, srodek - d_zr / 2))
        e = {"plik": "zrodlo/" + u["plik"], "od": round(od, 3), "do": round(min(dl - 0.05, od + d_zr), 3), "nazwa": u.get("nazwa", "")}
        if tp != 1.0:
            e["tempo"] = tp
        if i:
            e["przejscie"] = "ciecie"
        out.append(e); bity += kk
    if out:
        out[-1]["stopklatka"] = 2.6  # pod ciemną planszę z logo
    return out


def plan_prezentacji(m, uj):
    o = m.get("oferta", {}) or {}
    nid = [0]

    def el(**e):
        nid[0] += 1
        e["_id"] = f"e{nid[0]}"
        return e
    n = len(uj)
    lok = (o.get("lokalizacja") or "").strip()
    start = [el(typ="logo_lux", od=0.3, do="u4" if n > 3 else 4.5, top=1400)]
    if lok:
        czesci = [x.strip() for x in lok.split(",") if x.strip()]  # „Mokotów, ul. Puławska”: dzielnica po lewej, ulica po prawej
        ulice = [x for x in czesci if re.match(r"(ul|al|pl|os)\.?\s", x, re.I)]
        reszta = [x for x in czesci if x not in ulice]
        start.append(el(typ="lokalizacja_lux", od=0.5, do="u6" if n > 5 else 6.5, top=630,
                        lewa="|".join(reszta or czesci[:1]), prawa="|".join(ulice if reszta else [])))
    sceny = [{"nazwa": "Otwarcie", "od": 0, "do": "u4" if n > 3 else 4.5, "lektor": "", "ekran": "Najładniejsze ujęcie od pierwszej klatki, logo wyłania się na dole"
              + (", lokalizacja w rogach." if lok else "."), "dlaczego": "Bez planszy tytułowej: to kadr ma zatrzymać kciuk.", "kadr": uj[0].get("nazwa") or "ujęcie 1", "elementy": start}]
    liczby = " · ".join(x for x in [m2(o.get("metraz")), (f"{o['pokoje']} pok." if o.get("pokoje") else ""), (cena_tekst(o["cena"]) if o.get("cena") else "")] if x)
    srodek = max(2, n // 2)
    if liczby and n > 4:
        sceny.append({"nazwa": "Liczby oferty", "od": f"u{srodek}", "do": f"u{srodek + 2}", "lektor": "", "ekran": f"Jedna linia: {liczby}.",
                      "dlaczego": "Minimum tekstu, dane tylko z formularza oferty.", "kadr": f"ujęcie {srodek}",
                      "elementy": [el(typ="parametry_lux", od=f"u{srodek}+0.2", do=f"u{srodek + 2}-0.1", tekst=liczby, top=1400)]})
    sceny.append({"nazwa": "Spacer", "od": "u4" if n > 3 else 4.5, "do": "koniec-2.6", "lektor": "", "ekran": "Ujęcia równo w rytm muzyki: szerokie przeplatane detalami, bez efektów.",
                  "dlaczego": "Spokojny rytm i światło sprzedają klimat mieszkania.", "kadr": "kolejne ujęcia", "elementy": []})
    sceny.append({"nazwa": "Plansza z logo", "od": "koniec-2.6", "do": "koniec", "lektor": "", "ekran": "Grafitowa plansza, rysowana linia i logo.",
                  "dlaczego": "Spokojne zakończenie zamiast wezwania do działania.", "kadr": "plansza",
                  "elementy": [el(typ="plansza_lux", od="koniec-2.5", do="koniec", linia=True)]})
    return {"pomysl": "Prezentacja premium: same ujęcia mieszkania w rytm muzyki, bez lektora i bez napisów. Logo na starcie, lokalizacja, ciemna plansza na końcu.",
            "sceny": sceny, "globalne": [], "wersja": 1}


def statystyki_spaceru(uj, slowa):
    return {"ujec": len(uj), "po": round(sum(u["do"] - u["od"] for u in uj), 1), "lektor": round(slowa[-1]["do"], 1) if slowa else None}


# ------------------------------------------------------------------ plan ekranów
IKONY = [(r"taras|balkon|słoń|slon|ogród|ogrod", "sun"), (r"metro|tramwaj|pociąg|pociag|kolej", "train-front"), (r"autobus", "bus"),
         (r"remont|wykończ|wykoncz|pod klucz", "paint-roller"), (r"parking|garaż|garaz|miejsce post", "car"), (r"szkoł|szkol|przedszk", "school"),
         (r"park|zielon|las", "trees"), (r"cich|cisz", "volume-x"), (r"widok|okn", "eye"), (r"kuchni", "house"), (r"łazien|lazien|wann", "bath"),
         (r"sypial|łóżk|lozk", "bed"), (r"salon|kanap", "sofa"), (r"cena|zł|kredyt|rata", "banknote"), (r"ochron|monitor|bezpiecz", "shield-check")]


# Słowo z nagrania -> animowane emoji (silnik: EMOJI w montuj.py). Pierwsze dopasowanie wygrywa.
EMOJI_SLOWA = [(r"spad|tani|obniż|obniz|kryzys|bańk|bank", "spadek"), (r"rośn|rosn|wzrost|drożej|drozej|zysk|inwest", "wzrost"),
               (r"pieniąd|pieniad|kasa|cena|ceny|zł|złot|kredyt|rata|koszt|drog", "pieniadze"), (r"mit|nie\b|błąd|blad|bzdur|fałsz|falsz", "nie"),
               (r"praw|tak\b|pewn|gwarant", "tak"), (r"przesąd|przesad|myśl|mysl|zastanów|zastanow|pytan|dlaczego", "mysli"),
               (r"uwag|ostrzeg|ryzyk|pułapk|pulapk|niebezp", "uwaga"), (r"szok|niesamow|wow|zaskocz", "szok"), (r"dom|mieszkan|lokal|nieruchom", "dom"),
               (r"umow|notariusz|transakc|sprzeda|kupi", "umowa"), (r"deweloper|firm|przedsięb|przedsieb|biznes", "monokl"),
               (r"szybk|tydzień|tydzien|ekspres", "rakieta"), (r"super|świetn|swietn|ideal|najlep", "iskry"),
               (r"bezpiecz|zamk|ochron", "klodka"), (r"szuka|znajd|okazj", "lupa"), (r"przeprowadz|wyprowadz", "przeprowadzka"),
               (r"podpis|akt\b|papier|dokument", "podpis"), (r"remont|budow|wykończ|wykoncz", "budowa"), (r"słońc|slonc|jasn|widok", "slonce"),
               (r"sukces|wygra|udało|udalo", "puchar"), (r"klient|kupując|kupujac|ludzi", "oczy"), (r"agent|pośredn|posredn", "ty"),
               (r"sąsiad|sasiad", "brew"), (r"czas|długo|dlugo|czeka", "slimak"), (r"cel\b|plan", "cel")]


# Słowo -> własna animacja „nieruchomości i budowa” (silnik/szablony/animacje_nieruchomosci.js). Ma pierwszeństwo przed emoji.
ANIM_SLOWA = [(r"sprzedan|zarezerw", "sprzedane"), (r"kredyt|procent|oprocent|odset|\brat", "kredyt"), (r"umow|notariusz|akt\b|podpis", "podpis_umowy"),
              (r"klucz|odbiór|odbior", "klucz"), (r"przeprowadz|wprowadz", "przeprowadzka_karton"), (r"metr|m2|m²|powierzch", "metraz"),
              (r"rozkład|rozklad|układ|uklad|pokoj|pokój|rzut", "rzut"), (r"dźwig|dzwig|stan surow|plac budowy", "dzwig"),
              (r"budow|deweloper|inwestycj|osiedl", "dom_buduje"), (r"lokaliz|okolic|dzielnic|blisko|dojazd", "lokalizacja"),
              (r"termin|kalendarz|tydzień|tydzien|miesiąc|miesiac|dni\b", "kalendarz"), (r"słoneczn|slonecz|nasłonecz|naslonecz|widok", "slonce_w_oknie"),
              (r"szuka|wyszuk|okazj", "szukam_domu"), (r"drzwi|wejści|wejsci|zaprasz", "drzwi"),
              (r"cen|wartoś|wartos|wzrost|zysk|spad|tanie", "wykres_cen")]


def animacja(t):
    t = (t or "").lower()
    return next((a for wz, a in ANIM_SLOWA if re.search(wz, t)), None)


def emoji(t):
    t = (t or "").lower()
    return next((e for wz, e in EMOJI_SLOWA if re.search(wz, t)), None)


def ikona(t):
    t = (t or "").lower()
    return next((ik for wz, ik in IKONY if re.search(wz, t)), "check")


def tekst_fraz(slowa, idx):
    return " ".join(slowa[i]["slowo"] for i in idx)


def m2(x):
    """62 -> 62 m² (gdy wpisano samą liczbę)."""
    x = str(x or "").strip()
    return f"{x} m²" if re.fullmatch(r"[\d.,]+", x) else x


def linie_napisu(t, max_znakow=12, max_linii=3):
    slowa = re.sub(r"[.,!?…]+$", "", t).split()
    linie, cur = [], ""
    for w in slowa:
        if cur and len(cur) + 1 + len(w) > max_znakow:
            linie.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        linie.append(cur)
    return "|".join(linie[:max_linii])


def plan_ekranow(m, uj, slowa):
    """Plan ekranów ze sceną na każdą część rolki. Każda scena ma tekst, opis ekranu, powód i elementy dla silnika."""
    if m["rodzaj"] == "spacer":
        return plan_prezentacji(m, uj) if m.get("styl") == "prezentacja" else plan_spaceru(m, uj, slowa)
    o = m.get("oferta", {}) or {}
    styl = m.get("styl", "kinowy")
    kept = []  # indeksy słów, które zostały po cięciu
    for i, w in enumerate(slowa or []):
        if any(u["od"] - 0.05 <= w["od"] and w["do"] <= u["do"] + 0.05 for u in uj):
            kept.append(i)
    if not kept:
        kept = list(range(len(slowa or [])))
    fr = [f for f in frazy(slowa) if any(i in kept for i in f)]
    fr = [[i for i in f if i in kept] for f in fr]
    start = uj[0]["od"]; koniec = uj[-1]["do"]
    nid = [0]

    def el(**e):
        nid[0] += 1
        e["_id"] = f"e{nid[0]}"
        return e
    def z(t):
        # czas źródła zawsze w zachowanym fragmencie (silnik odrzuca czasy z wyciętych miejsc)
        kand = [min(max(t, u["od"] + 0.02), u["do"] - 0.02) for u in uj] or [t]
        return f"z{min(kand, key=lambda c: abs(c - t)):.2f}"
    sceny = []
    # 1. hook: pierwsza fraza (do ok. 4 s)
    h = fr[0] if fr else []
    hook_do = slowa[h[-1]]["do"] if h else start + 2.5
    tekst_hook = tekst_fraz(slowa, h)
    if styl in ("kinowy", "mocny"):
        sl = re.sub(r"[.!?…]+$", "", tekst_hook).split()
        # Duży napis: końcówka frazy, która mieści się w 3 liniach; początek idzie małą kursywą nad nim.
        k = len(sl)
        while k > 0 and len(linie_napisu(" ".join(sl[k - 1:]), 14, 99).split("|")) <= 3:
            k -= 1
        if len(sl) <= 5 and len(linie_napisu(" ".join(sl), 14, 99).split("|")) <= 3:
            k = 0
        nad, glowny = " ".join(sl[:k]).rstrip(",;:"), " ".join(sl[k:])
        if len(nad) > 40:
            nad = "…" + nad[-38:].split(" ", 1)[-1]
        glowny = re.split(r",\s*", glowny)[0] if len(glowny) > 30 and "," in glowny else glowny
        e_hook = el(typ="duzy", warstwa="za", od=z(start + 0.05), do=z(hook_do), top=260, rozmiar=min(200, int(1000 / (0.47 * max(len(x) for x in linie_napisu(glowny, 14, 3).split("|"))))),
                    nad=nad.lower(), tekst=linie_napisu(glowny, 14, 3), jasne_linie=[1])
        opis = "Wielki napis za Tobą (wycięte tło), linia po linii, w rytm Twoich słów."
    else:
        e_hook = el(typ="hook", od=z(start), do=z(hook_do), tekst=tekst_hook)
        opis = "Duży tytuł na górze, słowa wskakują po kolei."
    sceny.append({"nazwa": "Hook", "od": z(start), "do": z(hook_do), "lektor": tekst_hook, "ekran": opis,
                  "dlaczego": "Pierwsze 1,5 s decyduje, czy ktoś zostanie. Teza od razu, dużym napisem.", "kadr": "blisko", "elementy": [e_hook]})
    karty = m.get("_orbita_karty") or []
    if len(karty) >= 4:  # pokaz mieszkania zaraz po tezie: karty z Twoich klipów krążą wokół Ciebie (tył za Tobą, przód pod brodą)
        orb_do = min(hook_do + 3.6, koniec - 4)  # Mateusz 22.12: karty o sekundę dłużej
        if orb_do - hook_do >= 1.5:
            rz = {"rzedy2": 2, "rzedy3": 3}.get(m.get("orbita"))
            if rz and len(karty) >= rz * 3:
                sceny[-1]["elementy"].append(el(typ="orbita", uklad="rzedy", rzedy=rz, kolumny=3, kadr=m.get("karty_kadr", "auto"), od=z(hook_do - 0.1), do=z(orb_do + 0.4), karty=karty[:rz * 3]))
                sceny[-1]["ekran"] += f" Potem nad Tobą wskakuje {rz * 3} kart z klipami (B-roll), {rz} rzędy po 3."
            else:
                sceny[-1]["elementy"].append(el(typ="orbita", od=z(hook_do - 0.1), do=z(orb_do), karty=karty[:8]))
                sceny[-1]["ekran"] += f" Potem {len(karty[:8])} kart z klipami krąży wokół Ciebie (B-roll)."
    reszta = fr[1:]
    cta_od = max(hook_do + 2, koniec - 3.5)
    srodek = [f for f in reszta if slowa[f[0]]["od"] < cta_od - 0.5]
    # podział środka na 2–3 sceny
    n = 3 if len(srodek) >= 6 else (2 if len(srodek) >= 3 else 1)
    grupy = [srodek[i * len(srodek) // n:(i + 1) * len(srodek) // n] for i in range(n)] if srodek else []
    atuty = [a for a in (o.get("atuty") or []) if a]
    karty = [k for k in [(m2(o.get("metraz")), "metraż"), (o.get("pokoje"), "pokoje"), (o.get("pietro"), "piętro")] if k[0]]
    plansze = []
    if karty:
        plansze.append(("Parametry", lambda a, b: [el(typ="parametry", od=z(a + 0.2), do=z(min(b, a + 4.5)), karty=[{"wartosc": str(w), "etykieta": e} for w, e in karty])],
                        "Karty z metrażem, pokojami i piętrem wjeżdżają po kolei.", "Liczby to pierwsze, o co pytają kupujący."))
    if atuty:
        plansze.append(("Atuty", lambda a, b: [el(typ="przelaczniki", od=z(a + 0.2), do=z(b), tytul="W cenie", miejsce="bok_lewo",
                                                 punkty=[{"tekst": t, "od": z(a + 0.7 + k * max(0.55, (b - a - 1.0) / max(1, len(atuty))))} for k, t in enumerate(atuty[:4])])],
                        "Karta jak w iPhonie: atuty z przełącznikami, które włączają się po kolei, gdy o nich mówisz.", "Konkrety zatrzymują, a przełączniki czyta się w ułamek sekundy."))
    if o.get("cena"):
        plansze.append(("Cena", lambda a, b: [el(typ="karta_licznik", od=z(a + 0.2), do=z(min(b, a + 4)), etykieta="Cena", wartosc=kwota(o["cena"]), jednostka="zł",
                                                miejsce="gora_prawo",
                                                podpis=(f"ok. *{round(kwota(o['cena']) / float(re.sub(r'[^0-9.,]', '', str(o['metraz'])).replace(',', '.'))):,} zł/m²*".replace(",", " ") if o.get("metraz") and re.search(r"\d", str(o["metraz"])) else ""))],
                        "Karta z matowego szkła nad Tobą, cena odlicza się od zera.", "Numer popisowy: liczba, którą widz zapamięta."))
    if not plansze and m["scenariusz"].get("sceny"):
        for s in m["scenariusz"]["sceny"][1:4]:
            if s.get("ekran"):
                plansze.append((s.get("nazwa") or "Scena", lambda a, b, s=s: [el(typ="karta_info", od=z(a + 0.2), do=z(min(b, a + 3)), tytul=s["ekran"][:40], ikona="check", top=420)],
                                s["ekran"], "Twoja propozycja ekranu ze scenariusza."))
    for k, g in enumerate(grupy):
        a = slowa[g[0][0]]["od"]; b = slowa[g[-1][-1]]["do"]
        t = " ".join(tekst_fraz(slowa, f) for f in g)
        if k < len(plansze):
            nazwa, fn, opis, dla = plansze[k]
            elementy = fn(a, b)
        else:
            # bez danych oferty: najmocniejsze słowa fraz jako naklejki, co ok. 3 s, na zmianę z lewej i z prawej
            elementy, ost, slowa_kl = [], -9, []
            for f in g:
                dl = max((slowa[i] for i in f), key=lambda w: len(norm(w["slowo"])))
                if dl["od"] - ost < 3.0 or len(norm(dl["slowo"])) < 5:
                    continue
                ost = dl["od"]
                t_ = re.sub(r"[.,!?]", "", dl["slowo"]).lower()
                slowa_kl.append(t_)
                # bez x/top: silnik sam rozkłada naklejki nad głową (lewo, prawo, środek), co druga z animowanym emoji
                tekst_frazy = tekst_fraz(slowa, f)
                an = animacja(t_) or animacja(tekst_frazy)
                em = None if an else (emoji(t_) or (emoji(tekst_frazy) if len(elementy) % 2 == 0 else None))
                extra = {"animacja": an} if an else {"emoji": em} if em else {"ikona": ikona(t_)}
                if an == "wykres_cen" and re.search(r"spad|tani|obniż|obniz", tekst_frazy.lower()):
                    extra["w_dol"] = True
                elementy.append(el(typ="naklejka", od=z(dl["od"]), do=z(min(slowa[f[-1]]["do"] + 0.3, dl["od"] + 2.4)), tekst=t_, **extra))
            nazwa, opis, dla = f"Scena {k + 2}", "Naklejki z kluczowymi słowami („" + "”, „".join(slowa_kl[:4]) + "”) w chwili, gdy je mówisz.", "Coś zmienia się na ekranie co 1,5–3 s."
        sceny.append({"nazwa": nazwa, "od": z(a), "do": z(b), "lektor": t, "ekran": opis, "dlaczego": dla, "kadr": "przybliżenie co cięcie", "elementy": elementy})
    # CTA
    cta = o.get("cta") or "Napisz *OFERTA*"
    if "*" not in cta:
        cta = re.sub(r"\b([A-ZĄĆĘŁŃÓŚŹŻ]{3,})\b", r"*\1*", cta)
    t_cta = " ".join(tekst_fraz(slowa, f) for f in reszta if slowa[f[0]]["od"] >= cta_od - 0.5)
    sceny.append({"nazwa": "CTA", "od": z(cta_od), "do": "koniec", "lektor": t_cta, "ekran": "Stopklatka i karta z wezwaniem do działania, strzałka w dół.",
                  "dlaczego": "Jedno działanie na końcu.", "kadr": "stopklatka",
                  "elementy": [el(typ="cta", od=z(cta_od), do="koniec", tekst=cta, podtekst=o.get("cta_podtekst") or "Wyślę plan i szczegóły")]})
    globalne = [el(typ="pasek_postepu", od=0, do="koniec")]
    slowo_cta = re.search(r"\*([^*]+)\*", cta)
    if slowo_cta and m.get("baner_cta", "bez") != "bez":  # mały baner „Napisz SŁOWO w komentarzu” tylko w dwóch momentach (Mateusz 22.12: nie przez cały film, bo spycha napisy):
        # raz na 3 s w pierwszej części rolki (po kartach) i raz przed końcówką
        tb = f"Napisz *{slowo_cta.group(1)}* w komentarzu"
        a1 = hook_do + (4.4 if m.get("orbita", "bez") != "bez" else 1.5)
        if a1 + 3 < cta_od - 6:
            globalne.append(el(typ="baner_cta", od=z(a1), do=z(a1 + 3), tekst=tb))
        globalne.append(el(typ="baner_cta", od=z(max(hook_do + 0.3, cta_od - 4)), do=z(cta_od), tekst=tb))
    if o.get("lokalizacja"):
        globalne.append(el(typ="etykieta", od=z(hook_do + 0.1), do=z(min(cta_od, hook_do + 3.2)), tekst=o["lokalizacja"], ikona="map-pin", top=330))
    pomysl = ("Mówisz do kamery, a obraz żyje co 1,5–3 s: przybliżenia na cięciach, plansze z liczbami oferty, napisy po 1–2 słowa. "
              + ("Hook to wielki napis za Tobą." if styl in ("kinowy", "mocny") else "Hook to duży tytuł nad Tobą."))
    return {"pomysl": pomysl, "sceny": sceny, "globalne": globalne, "wersja": 1}


def plan_spaceru(m, uj, slowa):
    o = m.get("oferta", {}) or {}
    nid = [0]

    def el(**e):
        nid[0] += 1
        e["_id"] = f"e{nid[0]}"
        return e
    n = len(uj)
    hook = o.get("hook") or (f"{m2(o['metraz'])} · {o['lokalizacja']}" if o.get("metraz") and o.get("lokalizacja") else (o.get("atuty") or ["Zobacz to mieszkanie"])[0])
    sceny = [{"nazwa": "Hook", "od": 0, "do": "u2" if n > 1 else 2.5, "lektor": "", "ekran": "Najlepsze ujęcie i duży tytuł z najmocniejszą cechą.",
              "dlaczego": "Pierwsze 1,5 s decyduje, czy ktoś zostanie.", "kadr": uj[0].get("nazwa") or "ujęcie 1",
              "elementy": [el(typ="winieta", pozycja="gora", od=0, do="u2" if n > 1 else 2.5), el(typ="hook", od=0.05, do="u2-0.2" if n > 1 else 2.4, tekst=hook,
                                                                                                          podtekst="" if o.get("lokalizacja", "") in hook else o.get("lokalizacja", ""))]}]
    karty = [{"wartosc": str(w), "etykieta": e} for w, e in [(m2(o.get("metraz")), "metraż"), (o.get("pokoje"), "pokoje"), (o.get("pietro"), "piętro")] if w]
    for k in range(1, n):
        u = uj[k]
        elementy = []
        nast = f"u{k + 2}-0.2" if k + 1 < n else "koniec-2.6"
        if k == 1 and karty:
            elementy.append(el(typ="parametry", od=f"u{k + 1}+0.2", do=nast, karty=karty)); opis = "Karty z parametrami po kolei."
        elif k == n - 1 and o.get("cena"):
            elementy.append(el(typ="cena", od=f"u{k + 1}+0.2", do="koniec-2.6", kwota=kwota(o["cena"]))); opis = "Licznik ceny z uderzeniem."
        elif u.get("nazwa"):
            elementy.append(el(typ="etykieta", od=f"u{k + 1}+0.2", do=nast, tekst=u["nazwa"])); opis = f"Etykieta pomieszczenia: {u['nazwa']}."
        else:
            atuty = [a for a in (o.get("atuty") or []) if a]
            if atuty:
                a = atuty[(k - 1) % len(atuty)]
                elementy.append(el(typ="etykieta", od=f"u{k + 1}+0.2", do=nast, tekst=a, ikona=ikona(a))); opis = f"Atut: {a}."
            else:
                opis = "Samo ujęcie, bez planszy."
        sceny.append({"nazwa": u.get("nazwa") or f"Ujęcie {k + 1}", "od": f"u{k + 1}", "do": nast, "lektor": "", "ekran": opis,
                      "dlaczego": "Każde ujęcie pod jedno zdanie lektora.", "kadr": u.get("nazwa") or f"ujęcie {k + 1}", "elementy": elementy})
    cta = o.get("cta") or "Napisz *OFERTA*"
    if "*" not in cta:
        cta = re.sub(r"\b([A-ZĄĆĘŁŃÓŚŹŻ]{3,})\b", r"*\1*", cta)
    sceny.append({"nazwa": "CTA", "od": "koniec-2.6", "do": "koniec", "lektor": "", "ekran": "Plansza końcowa ze strzałką.", "dlaczego": "Jedno działanie na końcu.",
                  "kadr": "stopklatka", "elementy": [el(typ="cta", od="koniec-2.5", do="koniec", tekst=cta, podtekst="Wyślę plan, zdjęcia i pełny opis")]})
    return {"pomysl": "Spacer po mieszkaniu: każde ujęcie pod jedno zdanie lektora, plansze z liczbami oferty, na końcu cena i CTA.",
            "sceny": sceny, "globalne": [el(typ="znak", od=0.1, do="koniec-2.7")], "wersja": 1}


# ------------------------------------------------------------------ rolka.json
STYL_NAPISOW = {
    "kinowy": {"top": 1150, "max_slow": 2, "max_znakow": 14, "minimal": True, "rozmiar": 62, "male_litery": True},
    "mocny": {"top": 1120, "max_slow": 2, "max_znakow": 14, "rozmiar": 70},
    "nowoczesny": {"top": 1100, "max_slow": 3},
    "premium": {"top": 1100, "max_slow": 3, "minimal": True},
    "klasyczny": {"top": 1060, "max_slow": 3},
}


def rolka_json(m, uj, plan, ma_slowa, ma_lektor):
    styl = m.get("styl", "kinowy")
    marka = {"czcionki": styl if styl != "klasyczny" else "klasyczny"}
    if m.get("kolor_akcent"):
        marka["kolor_akcent"] = m["kolor_akcent"]
    elementy = list(plan.get("globalne", []))
    for s in plan["sceny"]:
        elementy += s.get("elementy", [])
    uj = [dict(u) for u in uj]
    for u in uj:
        u.pop("nazwa", None)
    R = {"_opis": f"Rolka ze Studia: {m['tytul']}", "typ": "spacer" if m["rodzaj"] == "spacer" else "kamera", "ujecia": uj,
         "marka": marka, "elementy": elementy, "wyjscie": "wynik/rolka.mp4"}
    if m["rodzaj"] == "spacer":
        R["czas_przejscia"] = 0.35
        R["dzwiek"] = {"glosnosc_ujec": 0, "efekty": True}
        if m["pliki"].get("lektor"):
            R["dzwiek"].update(lektor="zrodlo/" + m["pliki"]["lektor"], lektor_start=0.3)
        if ma_lektor:
            R["napisy"] = {"plik": "slowa_lektor.json"}
            R["styl_napisow"] = dict(STYL_NAPISOW.get(styl, {}))
    else:
        R["kolor"] = {"kontrast": 1.06, "nasycenie": 1.1, "dodatkowe": "colorbalance=rs=0.02:bs=-0.03:rh=0.03:bh=-0.03"}
        R["dzwiek"] = {"glosnosc_ujec": 1.0, "czyszczenie": True, "efekty": True, "glosnosc_efektow": 0.3}
        if uj and not uj[-1].get("stopklatka"):
            uj[-1]["stopklatka"] = 2.0
        if ma_slowa:
            R["napisy"] = {"plik": "slowa.json", "ze_zrodla": True}
            R["styl_napisow"] = dict(STYL_NAPISOW.get(styl, {}))
    # Ustawienia napisów z planu (np. po poprawce „napisy zasłaniają brodę”) nadpisują domyślne ze stylu.
    if R.get("styl_napisow") is not None and isinstance(plan.get("napisy"), dict):
        dozwolone = ("top", "rozmiar", "max_slow", "max_znakow", "minimal", "male_litery", "ramka", "wyroznij")
        R["styl_napisow"].update({k: v for k, v in plan["napisy"].items() if k in dozwolone})
        if isinstance(R["styl_napisow"].get("top"), (int, float)):
            R["styl_napisow"]["top"] = max(220, min(1440, R["styl_napisow"]["top"]))
    if m["pliki"].get("muzyka"):
        R["dzwiek"].update(muzyka="zrodlo/" + m["pliki"]["muzyka"], glosnosc_muzyki=0.12 if m["rodzaj"] != "spacer" else 0.35)
    if styl == "prezentacja" and m["rodzaj"] == "spacer":  # sama muzyka, cięcia w takt, naturalne jasne kolory
        R["dzwiek"] = {"glosnosc_ujec": 0, "efekty": False}
        if m["pliki"].get("muzyka"):
            R["dzwiek"].update(muzyka="zrodlo/" + m["pliki"]["muzyka"], glosnosc_muzyki=1.0, muzyka_od=(m.get("rytm") or {}).get("pierwsze", 0))
        R.pop("napisy", None); R.pop("styl_napisow", None)
        R["kolor"] = {"kontrast": 1.0, "nasycenie": 1.03,
                      "dodatkowe": "curves=all='0/0.025 0.25/0.262 0.75/0.758 1/0.985',colorbalance=rm=0.012:bm=-0.012"}
    return R


def tekst_z_czasami(slowa, ujecia):
    return " ".join(f"{w['slowo']}@{w['od']:.1f}" for w in (slowa or []))


PROMPT_CIECIE = """Jesteś montażystą rolek. Poniżej transkrypcja nagrania słowo po słowie. Każde słowo ma numer w nawiasie,
a słowa poprzedzone ~ są teraz wycięte. Uwaga od autora: {uwaga}

Transkrypcja:
{tekst}

Popraw listę wyciętych słów zgodnie z uwagą. Zasady: wycinaj nieudane podejścia (zostaw ostatnie dobre), wypełniacze
i pomyłki; nie wycinaj pojedynczych słów ze środka zdania, jeśli zdanie straci sens. Odpowiedz WYŁĄCZNIE JSON-em:
{{"usun": [numery słów do wycięcia], "dlaczego": "jedno zdanie po polsku"}}"""

PROMPT_PLAN = """Jesteś montażystą rolek o nieruchomościach. Poprawiasz plan ekranów rolki (JSON dla silnika montażu).
Uwaga od autora: {uwaga}

Dane oferty (liczby wolno brać TYLKO stąd albo z tego, co pada w nagraniu): {oferta}

Zasady z poprzednich poprawek (lekcje.md):
{lekcje}

Transkrypcja z czasami (słowo@sekunda nagrania źródłowego): {tekst}

Obecny plan: {plan}

Typy elementów silnika: hook(tekst,podtekst), etykieta(tekst,opis,ikona), parametry(karty:[{{wartosc,etykieta}}]), cena(kwota,dopisek),
cta(tekst,podtekst), znak, winieta(pozycja,sila), duzy(tekst z | między liniami, nad, rozmiar, top, warstwa:"za", jasne_linie),
naklejka(tekst,ikona,x,top), karta_info(tytul,opis,ikona,top,obrot), wyszukiwarka(tekst), lista(tytul,punkty:[{{tekst,od,ikona}}],podswietl_aktualny),
slowo(tekst,podpis), pasek_postepu, emoji(emoji,x,top,rozmiar: samo animowane emoji),
baner_cta(tekst: mała pigułka na dole, najwyżej 2 razy po 3–4 s, nigdy przez całą rolkę, np. "Napisz *MIESZKANIE* w komentarzu"; top domyślnie 1470, pod napisami),
przelaczniki(tytul, punkty:[{{tekst,od}}], miejsce: karta jak w iPhonie, przełączniki włączają się po kolei; do atutów typu balkon, garaż, winda),
karta_licznik(etykieta, wartosc: liczba, jednostka, wykres: [liczby do wykresu liniowego, opcjonalnie], podpis, miejsce: karta z matowego szkła, liczba odlicza się od zera).
Animacje: naklejka, karta_info i etykieta mogą mieć pole "emoji" zamiast "ikona" (animowane emoji, żywsze niż ikona; ikony Lucide też same się rysują).
Emoji: tylko nazwy z listy „Dostępne emoji” na końcu zasad (jest ich ponad 150: dom, pieniadze, wzrost, spadek, umowa, podpis, klodka, lupa, przeprowadzka, slonce, kawa, szampan, puchar, zachwyt, szok, mysli, nie, tak, uwaga...).
Własne animacje nieruchomości (pole "animacja" zamiast "emoji"/"ikona" w naklejce i karcie_info, albo plansza typ "animacja"):
klucz, kalendarz (od_dnia, dzien), rzut, dom_buduje, dzwig, metraz (metraz: liczba), lokalizacja, podpis_umowy, drzwi, wykres_cen (w_dol: true gdy ceny spadają),
sprzedane (tekst_pieczatki), kredyt, slonce_w_oknie, szukam_domu, przeprowadzka_karton. Przy tematach nieruchomości i budowy wybieraj je przed emoji.
Dobieraj emoji do sensu zdania (np. „ceny spadną” -> spadek, „to mit” -> nie). Nie więcej niż jedno animowane emoji naraz w kadrze. Czasy: "z12.5" = sekunda nagrania źródłowego, "u3+0.2" = po wejściu 3. ujęcia, "koniec-2".
Ikony (Lucide): sun, train-front, bus, paint-roller, car, school, trees, volume-x, eye, house, bath, bed, sofa, banknote, shield-check,
map-pin, check, trash-2, compass, construction, building, building-2, handshake, megaphone, file-text, key, ruler, wallet, percent.
W tekstach *gwiazdki* = kolor akcentu. Tekst w bezpiecznej strefie: top między 220 a 1400.
Napisy (transkrypcja na dole kadru) ustawiasz polem planu "napisy": {{"top": px od góry kadru 1920, "rozmiar": px, "max_slow": 1-3}}.
Domyślnie top ok. 1150. Jeśli autor pisze, że napisy zasłaniają twarz lub brodę, przesuń je niżej (np. top 1300-1400) albo zmniejsz rozmiar.
Napisy zajmują pas od ich top do top+220 px. Żaden element (karta_info, naklejka, etykieta, lista, duzy itd.) nie może wchodzić w ten pas:
gdy przesuwasz napisy, sprawdź top wszystkich elementów i w razie kolizji przesuń elementy wyżej (nad napisy), a nie napisy.
Grafiki nie mogą też zasłaniać twarzy autora (w kadrze z nim twarz to zwykle środek kadru, ok. 450-1250 px od góry):
karty i naklejki dawaj nad głową, z boku (pole x) albo jako warstwa "za" (za postacią), nigdy na twarz.
Miejsce grafik: naklejka, karta_info i emoji mają pole "miejsce": gora_lewo, gora_srodek, gora_prawo (nad głową), bok_lewo, bok_prawo
(z boku, mniejsze). Zmieniaj miejsce przy każdej kolejnej grafice, nigdy dwa razy z rzędu to samo. Bez x/top/miejsce silnik sam je rozłoży.
Zmieniaj tylko to, o co prosi autor; reszty planu nie ruszaj.

Zwróć WYŁĄCZNIE poprawiony plan jako JSON o tej samej budowie (pomysl, sceny[{{nazwa,od,do,lektor,ekran,dlaczego,kadr,elementy}}], globalne, opcjonalnie napisy).
Zachowaj pola _id istniejących elementów, nowym nadaj nowe."""
