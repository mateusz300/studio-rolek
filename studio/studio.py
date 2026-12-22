"""Studio rolek: lokalna aplikacja do montażu rolek o nieruchomościach (wzór: „Video Studio” z filmu).

Uruchomienie:  python studio.py   (najlepiej pythonem z venv silnika, patrz uruchom_studio.bat)
Otwiera http://127.0.0.1:8670 w przeglądarce. Działa tylko na tym komputerze.

Pod spodem woła silnik rolek (montuj.py, transkrybuj.py, plan_ciec.py). Bez dodatkowych bibliotek:
serwer to sama biblioteka standardowa Pythona.
"""
import json, os, re, shutil, subprocess, sys, threading, time, traceback, webbrowser, pathlib, urllib.parse, mimetypes
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

TU = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(TU))
import plan as P  # noqa: E402  (logika planu ekranów i cięcia, bez zależności)

KONFIG_PLIK = TU / "studio.json"
DOMYSLNA_KONFIG = {"port": 8670, "silnik": "", "python": "", "dane": "rolki", "claude": "claude", "otworz_przegladarke": True}


def konfig():
    k = dict(DOMYSLNA_KONFIG)
    if KONFIG_PLIK.exists():
        k.update(json.loads(KONFIG_PLIK.read_text(encoding="utf-8")))
    return k


K = konfig()


def znajdz_silnik():
    kand = [K.get("silnik"), os.environ.get("SILNIK"), TU.parent / "silnik", TU.parent, pathlib.Path.home() / "silnik-rolek" / "silnik",
            pathlib.Path.home() / "silnik-rolek"]
    for k in kand:
        if k and (pathlib.Path(k) / "skrypty" / "montuj.py").exists():
            return pathlib.Path(k).resolve()
    return None


SILNIK = znajdz_silnik()
PYTHON = K.get("python") or sys.executable
DANE = (TU / K["dane"]).resolve()
DANE.mkdir(parents=True, exist_ok=True)
WEB = TU / "web"
BLOKADA = threading.Lock()
ZADANIA = {}  # id rolki -> wątek
NOWA_LINIA = "\n"
if os.name == "nt":  # okna konsoli dla podprocesów nie wyskakują
    UKRYJ = {"creationflags": 0x08000000}
else:
    UKRYJ = {}

ETAPY = ["nagranie", "ciecie", "plan", "podglad", "render", "gotowy"]
NAZWY_ETAPOW = {"nagranie": "Nagranie", "ciecie": "Cięcie", "plan": "Plan ekranów", "podglad": "Podgląd", "render": "Render", "gotowy": "Gotowa rolka"}


# ---------------------------------------------------------------- pomocnicze
def teraz():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def czytaj(p, dom=None):
    p = pathlib.Path(p)
    if not p.exists():
        return dom
    return json.loads(p.read_text(encoding="utf-8"))


def zapisz_json(p, d):
    p = pathlib.Path(p)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def folder(rid):
    f = (DANE / rid).resolve()
    if DANE not in f.parents:
        raise ValueError("zła rolka")
    return f


def meta(rid):
    return czytaj(folder(rid) / "studio.json")


def zapisz_meta(m):
    with BLOKADA:
        zapisz_json(folder(m["id"]) / "studio.json", m)


def zmien(rid, fn):
    with BLOKADA:
        p = folder(rid) / "studio.json"
        m = czytaj(p)
        fn(m)
        zapisz_json(p, m)
        return m


def log(rid, tekst):
    with open(folder(rid) / "log.txt", "a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%H:%M:%S')}] {tekst}\n")


def uruchom(rid, cmd, cwd=None, env=None, cichy=False):
    """Uruchamia polecenie, przepisuje jego wyjście do logu rolki. Zwraca stdout."""
    log(rid, "$ " + " ".join(str(c) if "\n" not in str(c) else "<skrypt>" for c in cmd[:4]) + (" ..." if len(cmd) > 4 else ""))
    e = dict(os.environ, PYTHONIOENCODING="utf-8", **(env or {}))
    p = subprocess.Popen([str(c) for c in cmd], cwd=cwd, env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", **UKRYJ)
    wyj = []
    linia = ""
    for znak in iter(lambda: p.stdout.read(1), ""):
        if znak in "\r\n":
            if linia.strip():
                wyj.append(linia)
                if not cichy or not linia.strip()[:1] in '[]{}"0123456789-':
                    log(rid, "  " + linia.strip()[:300])
            linia = ""
        else:
            linia += znak
        if czy_anulowana(rid):
            p.kill()
            raise Anulowano()
    if linia.strip():
        wyj.append(linia); log(rid, "  " + linia.strip()[:300])
    p.wait()
    if p.returncode:
        ost = next((l.strip() for l in reversed(wyj) if l.strip() and not l.strip().startswith(("File ", "Traceback", "^", "~"))), "")
        raise RuntimeError(f"{pathlib.Path(str(cmd[1] if str(cmd[0]) == str(PYTHON) else cmd[0])).name} zakończył się błędem: {ost[:200] or 'kod ' + str(p.returncode)}")
    return "\n".join(wyj)


def wynik(cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace", **UKRYJ)
    return r


class Anulowano(Exception):
    pass


def czy_anulowana(rid):
    return (folder(rid) / "ANULUJ").exists()


def info_pliku(p):
    r = wynik(["ffprobe", "-v", "error", "-show_entries", "format=duration,size:stream=codec_type,width,height,color_transfer,r_frame_rate",
               "-of", "json", str(p)])
    try:
        d = json.loads(r.stdout)
    except Exception:
        return {}
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    return {"czas": float(d.get("format", {}).get("duration", 0) or 0), "rozmiar": int(d.get("format", {}).get("size", 0) or 0),
            "szer": v.get("width"), "wys": v.get("height"), "hdr": v.get("color_transfer") in ("arib-std-b67", "smpte2084"), "transfer": v.get("color_transfer"),
            "dzwiek": any(s.get("codec_type") == "audio" for s in d.get("streams", [])), "obraz": bool(v), "fps": kl_s(v.get("r_frame_rate"))}


def kl_s(r):
    """'60000/1001' -> 59.94"""
    try:
        a, b = (str(r) + "/1").split("/")[:2]
        return round(float(a) / float(b or 1), 2)
    except Exception:
        return None


def uzupelnij_fps(rid):
    """Starsze rolki nie mają kl./s w info ujęć (potrzebne do zwolnień): doczytujemy raz."""
    m = meta(rid); f = folder(rid)
    brak = [i for i, u in enumerate(m["pliki"].get("ujecia", [])) if "fps" not in (u.get("info") or {})]
    if not brak:
        return m
    fps = {i: info_pliku(f / "zrodlo" / m["pliki"]["ujecia"][i]["plik"]).get("fps") for i in brak}

    def z(m):
        for i, v in fps.items():
            m["pliki"]["ujecia"][i].setdefault("info", {})["fps"] = v
    zmien(rid, z)
    return meta(rid)


TONEMAP = ("zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,")


def kopia_podgladowa(rid, src, cel):
    """Lekka kopia 540x960 H.264 do odtwarzania w przeglądarce (z poprawką kolorów HDR)."""
    inf = info_pliku(src)
    baza = "scale=540:960:force_original_aspect_ratio=increase,crop=540:960,fps=30"
    tm = TONEMAP.replace("zscale=t=linear", f"zscale=tin={inf.get('transfer') or 'arib-std-b67'}:pin=bt2020:min=bt2020nc:t=linear", 1)
    for vf in ([tm + baza, baza] if inf.get("hdr") else [baza]):
        try:
            uruchom(rid, ["ffmpeg", "-y", "-v", "error", "-i", src, "-map", "0:v:0", "-map", "0:a:0?", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "26", "-g", "15", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", cel])
            break
        except RuntimeError:
            if vf == baza:
                raise
            log(rid, "Korekta HDR się nie udała, robię kopię podglądową bez niej.")
    uruchom(rid, ["ffmpeg", "-y", "-v", "error", "-ss", str(min(1.0, inf.get("czas", 2) / 2)), "-i", cel, "-frames:v", "1", "-q:v", "4",
                  str(pathlib.Path(cel).with_suffix(".jpg"))])


# ---------------------------------------------------------------- rolki
def nowe_id(tytul):
    istn = [int(m.group(1)) for d in DANE.iterdir() if (m := re.match(r"(\d+)-", d.name))]
    nr = max(istn, default=0) + 1
    slug = re.sub(r"[^a-z0-9]+", "-", P.bez_ogonkow(tytul.lower())).strip("-")[:40] or "rolka"
    return nr, f"{nr:03d}-{slug}"


def utworz(dane):
    tytul = (dane.get("tytul") or "").strip() or "Nowa rolka"
    nr, rid = nowe_id(tytul)
    f = DANE / rid
    (f / "zrodlo").mkdir(parents=True)
    m = {
        "id": rid, "nr": nr, "tytul": tytul, "utworzona": teraz(),
        "rodzaj": dane.get("rodzaj", "kamera"), "format": dane.get("format", "9:16"),
        "styl": dane.get("styl", "kinowy"), "kolor_akcent": dane.get("kolor_akcent", ""),
        "oferta": dane.get("oferta", {}), "scenariusz": dane.get("scenariusz", {"tryb": "nagranie", "sceny": []}),
        "firma": dane.get("firma", "claude"), "model": dane.get("model", "opus"), "effort": dane.get("effort", "medium"), "tryb_pracy": dane.get("tryb_pracy", "kontrolne"),
        "orbita": dane.get("orbita") if dane.get("orbita") in ("tak", "rzedy2", "rzedy3") else "bez",
        "karty_zrodlo": dane.get("karty_zrodlo") or "mieszkania",
        "baner_cta": dane.get("baner_cta") if dane.get("baner_cta") in ("bez", "krotko") else "bez",  # Mateusz 22.12: domyślnie bez paska CTA
        "karty_kadr": dane.get("karty_kadr") if dane.get("karty_kadr") in ("auto", "pomniejsz", "zsun", "bez") else "auto",
        "pliki": {"nagranie": None, "ujecia": [], "lektor": None, "muzyka": None},
        "etapy": {e: {"stan": "czeka"} for e in ETAPY}, "stan": "szkic", "czeka_od": None, "notatka": "", "poprawki": [], "wersje": [],
    }
    zapisz_json(f / "studio.json", m)
    return m


def lista_rolek():
    out = []
    for d in sorted(DANE.iterdir(), reverse=True):
        m = czytaj(d / "studio.json")
        if m:
            out.append(skrot(m))
    return out


def skrot(m):
    f = folder(m["id"])
    min_ = None
    for kand in ["wynik/rolka_kontrola.jpg", "zrodlo/podglad.jpg"] + [f"zrodlo/{u['podglad']}".replace(".mp4", ".jpg") for u in m["pliki"].get("ujecia", []) if u.get("podglad")]:
        if (f / kand).exists():
            min_ = kand if not kand.endswith("kontrola.jpg") else None
            if min_:
                break
    return {k: m.get(k) for k in ("id", "nr", "tytul", "rodzaj", "styl", "stan", "czeka_od", "utworzona", "format")} | {
        "miniatura": min_, "etap": aktualny_etap(m), "gotowa": (f / "wynik" / "rolka.mp4").exists()}


def aktualny_etap(m):
    for e in ETAPY:
        if m["etapy"][e]["stan"] != "zaakceptowane":
            return e
    return "gotowy"


def ustaw_etap(rid, etap, stan, **kw):
    def fn(m):
        m["etapy"][etap].update(stan=stan, **kw)
        if stan == "do_decyzji":
            m["stan"] = "czeka"; m["czeka_od"] = teraz()
        elif stan == "pracuje":
            m["stan"] = "pracuje"; m["czeka_od"] = None
        elif stan == "blad":
            m["stan"] = "blad"
    return zmien(rid, fn)


# ---------------------------------------------------------------- etapy (automat)
def automat(rid, od_etapu=None):
    """Prowadzi rolkę przez etapy aż do punktu kontrolnego (albo do końca w trybie YOLO)."""
    try:
        (folder(rid) / "ANULUJ").unlink(missing_ok=True)
        while True:
            m = meta(rid)
            e = od_etapu or aktualny_etap(m)
            od_etapu = None
            st = m["etapy"][e]["stan"]
            if st == "do_decyzji":
                if m["tryb_pracy"] == "yolo" and e != "gotowy":
                    log(rid, f"YOLO: akceptuję etap {NAZWY_ETAPOW[e]}")
                    akceptuj(rid, e, w_watku=True)
                    continue
                return
            t_start, jedn = time.time(), jednostki_czasu(rid, e)
            szac = szacunek_etapu(e, jedn, meta(rid))
            ustaw_etap(rid, e, "pracuje", od=teraz(), start=t_start, szacunek=szac)
            log(rid, f"== {NAZWY_ETAPOW[e]} ==" + (f" (szacunek ok. {max(1, round(szac / 60))} min)" if szac else ""))
            KROKI[e](rid)
            m = meta(rid)
            if m["etapy"][e]["stan"] == "pracuje":
                ustaw_etap(rid, e, "do_decyzji", gotowe=teraz())
            zapisz_czas_etapu(e, time.time() - t_start, jedn)
    except Anulowano:
        log(rid, "Przerwano.")
        zmien(rid, lambda m: m.update(stan="anulowana"))
    except Exception as ex:
        log(rid, "BŁĄD: " + str(ex))
        log(rid, traceback.format_exc()[-1500:])
        e = aktualny_etap(meta(rid))
        ustaw_etap(rid, e, "blad", blad=str(ex))
    finally:
        ZADANIA.pop(rid, None)


def start_automatu(rid, od_etapu=None):
    if rid in ZADANIA and ZADANIA[rid].is_alive():
        return False
    t = threading.Thread(target=automat, args=(rid, od_etapu), daemon=True)
    ZADANIA[rid] = t
    t.start()
    return True


def krok_nagranie(rid):
    m = meta(rid); f = folder(rid)
    pl = m["pliki"]
    if m["rodzaj"] in ("kamera", "porada"):
        if not pl.get("nagranie"):
            raise RuntimeError("Brak nagrania. Dodaj plik na ekranie rolki.")
        src = f / "zrodlo" / pl["nagranie"]
        inf = info_pliku(src)
        if not inf.get("obraz"):
            raise RuntimeError("Tego pliku nie da się odczytać jako wideo.")
        kopia_podgladowa(rid, src, f / "zrodlo" / "podglad.mp4")
        if inf.get("hdr"):
            sdr_w_tle(rid, [src])
        zmien(rid, lambda m: m["pliki"].update(info=inf))
    else:
        if not pl.get("ujecia"):
            raise RuntimeError("Brak ujęć mieszkania. Dodaj pliki na ekranie rolki.")
        for i, u in enumerate(pl["ujecia"]):
            src = f / "zrodlo" / u["plik"]
            u["info"] = info_pliku(src)
            u["podglad"] = f"podglad_u{i + 1}.mp4"
            kopia_podgladowa(rid, src, f / "zrodlo" / u["podglad"])
        hdr = [f / "zrodlo" / u["plik"] for u in pl["ujecia"] if u["info"].get("hdr")]
        if hdr:
            sdr_w_tle(rid, hdr)
        zmien(rid, lambda m: m["pliki"].update(ujecia=pl["ujecia"]))
    # nagranie nie wymaga decyzji: od razu akceptujemy
    ustaw_etap(rid, "nagranie", "zaakceptowane", gotowe=teraz())


def transkrypcja(rid, src, cel):
    if cel.exists():
        log(rid, f"Transkrypcja już jest ({cel.name}), pomijam.")
        return czytaj(cel)
    if not SILNIK:
        raise RuntimeError("Nie znalazłem silnika rolek (skrypty/montuj.py). Ustaw ścieżkę w studio.json.")
    log(rid, "Transkrypcja Whisper (lokalnie). Na Twoim komputerze to ok. 3 min na minutę nagrania.")
    uruchom(rid, [PYTHON, SILNIK / "skrypty" / "transkrybuj.py", src, cel], cwd=SILNIK)
    return czytaj(cel)


def krok_ciecie(rid):
    m = meta(rid); f = folder(rid)
    if m["rodzaj"] in ("kamera", "porada"):
        slowa = transkrypcja(rid, f / "zrodlo" / m["pliki"]["nagranie"], f / "slowa.json")
        sceny_tekst = " ".join(s.get("lektor", "") for s in m["scenariusz"].get("sceny", []))
        usun, powody = P.propozycja_usuniec(slowa, sceny_tekst)
        zapisz_json(f / "ciecie.json", {"usun": sorted(usun), "powody": powody, "auto": sorted(usun)})
        przelicz_ciecie(rid)
    elif m.get("styl") == "prezentacja":
        # prezentacja: bez lektora, ujęcia równe w takt muzyki
        zmien(rid, lambda m: m.update(rytm=rytm_muzyki(rid)))
        m = meta(rid)
        wybor = selekcja_ujec(rid)
        m = uzupelnij_fps(rid)
        uj = czytaj(f / "ujecia.json") or P.ujecia_prezentacji(m, m.get("rytm"), wybor)
        zapisz_json(f / "ujecia.json", uj)
        zmien(rid, lambda m: m["etapy"]["ciecie"].update(statystyki=P.statystyki_spaceru(uj, None)))
    else:
        # spacer: tekst lektora (z oferty albo od Ciebie) + ujęcia po kolei
        if not (f / "lektor_tekst.txt").exists():
            tekst = P.tekst_lektora(m)
            (f / "lektor_tekst.txt").write_text(tekst, encoding="utf-8")
        slowa = None
        if m["pliki"].get("lektor"):
            slowa = transkrypcja(rid, f / "zrodlo" / m["pliki"]["lektor"], f / "slowa_lektor.json")
        uj = czytaj(f / "ujecia.json") or P.ujecia_spaceru(m, slowa)
        zapisz_json(f / "ujecia.json", uj)
        zmien(rid, lambda m: m["etapy"]["ciecie"].update(statystyki=P.statystyki_spaceru(uj, slowa)))


def selekcja_ujec(rid, tylko_kolejnosc=False):
    """Prezentacja: najlepszy fragment każdego klipu (silnik: skrypty/selekcja.py, na lekkich kopiach podglądowych),
    opis kadrów przez AI (pomieszczenie, szeroki/detal/dron, ocena), potem kolejność: pomieszczenia razem, detal co 2–3 ujęcia."""
    m = meta(rid); f = folder(rid); kat = f / "selekcja"
    uj = m["pliki"]["ujecia"]
    if not uj:
        return None
    stara = czytaj(kat / "selekcja.json") if (kat / "selekcja.json").exists() else None
    if tylko_kolejnosc and stara and not any(k.get("podpis") and "drgania" in k for k in stara["klipy"]):
        # selekcja ze starszej wersji (bez podpisów kadrów albo bez pomiaru drgań): przelicz ocenę techniczną, opis AI zostaje
        pliki = [f / "zrodlo" / (u.get("podglad") if u.get("podglad") and (f / "zrodlo" / u["podglad"]).exists() else u["plik"]) for u in uj]
        log(rid, "Selekcja: szukam prawie identycznych ujęć...")
        uruchom(rid, [PYTHON, SILNIK / "skrypty" / "selekcja.py", kat, *pliki, "--okno", "2.0"], cwd=SILNIK)
        sel = czytaj(kat / "selekcja.json"); po_nr = {k["nr"]: k for k in stara["klipy"]}
        for k in sel["klipy"]:
            k.update({x: po_nr.get(k["nr"], {})[x] for x in ("pomieszczenie", "typ", "ladnosc", "duplikat_z", "opis") if x in po_nr.get(k["nr"], {})})
        zapisz_json(kat / "selekcja.json", sel)
    if not tylko_kolejnosc or not (kat / "selekcja.json").exists():
        pliki = [f / "zrodlo" / (u.get("podglad") if u.get("podglad") and (f / "zrodlo" / u["podglad"]).exists() else u["plik"]) for u in uj]
        log(rid, f"Selekcja: oceniam {len(pliki)} klipów (stabilność, ostrość, światło)...")
        uruchom(rid, [PYTHON, SILNIK / "skrypty" / "selekcja.py", kat, *pliki, "--okno", "2.0"], cwd=SILNIK)
        sel = czytaj(kat / "selekcja.json")
        opis = {}
        if m["pliki"].get("ujecia") and polecenie_ai(m.get("firma", "claude")):
            try:
                ark = [f"selekcja/{a}" for a in sel["arkusze"]]
                pr = P.PROMPT_SELEKCJA.format(pliki=", ".join(ark), numery=", ".join(str(k["nr"]) for k in sel["klipy"] if "od" in k),
                                              pomieszczenia=", ".join(P.POMIESZCZENIA))
                odp = zapytaj_claude(rid, pr, m.get("model"), m.get("firma", "claude"), m.get("effort"), obrazy=ark)
                opis = {int(o["nr"]): o for o in wyciagnij_json(odp) if isinstance(o, dict) and "nr" in o}
                log(rid, f"Selekcja: opisano {len(opis)} ujęć.")
            except Exception as e:
                log(rid, f"Selekcja: opis ujęć przez AI się nie udał ({str(e)[:200]}), układam bez pomieszczeń.")
        for k in sel["klipy"]:
            o = opis.get(k["nr"], {})
            k.update({x: o[x] for x in ("pomieszczenie", "typ", "ladnosc", "duplikat_z", "opis") if x in o})
        zapisz_json(kat / "selekcja.json", sel)
    sel = czytaj(kat / "selekcja.json")
    wybrane, odrzucone = P.kolejnosc_prezentacji(sel["klipy"], m.get("selekcja_reczna"))
    NAZWY_P = {"lazienka": "Łazienka", "pokoj": "Pokój", "ogrod": "Ogród", "przedpokoj": "Przedpokój", "zewnatrz": "Na zewnątrz", "klatka": "Klatka"}
    nazwa = lambda k: NAZWY_P.get(k.get("pomieszczenie"), (k.get("pomieszczenie") or "").capitalize()) + (" · detal" if k.get("typ") == "detal" else "")
    wybor = [{"i": k["nr"] - 1, "od": k["od"], "do": k["do"], "nazwa": nazwa(k), "pomieszczenie": k.get("pomieszczenie"),
              "typ": k.get("typ"), "ladnosc": k.get("ladnosc")} for k in wybrane]
    bez_p = lambda k: {x: v for x, v in k.items() if x != "podpis"}
    zapisz_json(kat / "wybor.json", {"wybrane": [dict(bez_p(k), nazwa=nazwa(k)) for k in wybrane], "odrzucone": [dict(bez_p(k), nazwa=nazwa(k)) for k in odrzucone]})
    pow_ = sum(1 for k in odrzucone if k.get("_powtorka_z"))
    log(rid, f"Selekcja: {len(wybrane)} ujęć w rolce, {len(odrzucone)} odrzuconych" + (f" (w tym {pow_} prawie identycznych)." if pow_ else "."))
    return wybor


def rytm_muzyki(rid):
    """Tempo i pierwsze uderzenie muzyki (silnik: skrypty/rytm.py). Bez muzyki: None (cięcia co 1,2 s)."""
    m = meta(rid); f = folder(rid)
    if not m["pliki"].get("muzyka"):
        log(rid, "Brak muzyki: tnę równo co ok. 1,2 s. Dodaj muzykę, a cięcia wpadną w jej rytm.")
        return None
    uruchom(rid, [PYTHON, SILNIK / "skrypty" / "rytm.py", f / "zrodlo" / m["pliki"]["muzyka"], "--json", f / "rytm.json"], cwd=SILNIK)
    r = czytaj(f / "rytm.json") or {}
    return {k: r.get(k) for k in ("bpm", "okres", "pierwsze")}


def przelicz_ciecie(rid):
    """Z listy słów do usunięcia robi plan cięć (plan_ciec.py: cięcia w ciszy, jump cuty z przybliżeniem)."""
    m = meta(rid); f = folder(rid)
    slowa = czytaj(f / "slowa.json")
    c = czytaj(f / "ciecie.json")
    zostaw = P.zakresy_do_zostawienia(slowa, set(c["usun"]))
    if not zostaw:
        raise RuntimeError("Po cięciu nic nie zostaje.")
    zak = ",".join(f"{a:.2f}-{b:.2f}" for a, b in zostaw)
    out = uruchom(rid, [PYTHON, SILNIK / "skrypty" / "plan_ciec.py", f / "slowa.json", f / "zrodlo" / m["pliki"]["nagranie"],
                        "--zostaw", zak, "--srodek", "0.5,0.38"], cwd=SILNIK, cichy=True)
    js = out[out.index("["): out.rindex("]") + 1]
    uj = json.loads(js)
    for u in uj:
        u["plik"] = "zrodlo/" + pathlib.Path(u["plik"]).name
    zapisz_json(f / "ujecia.json", uj)
    przed = m["pliki"].get("info", {}).get("czas") or (slowa[-1]["do"] if slowa else 0)
    po = sum(u["do"] - u["od"] for u in uj)
    st = {"przed": round(przed, 1), "po": round(po, 1), "ujec": len(uj),
          "pomylki": sum(1 for p in c["powody"].values() if p in ("dubel", "pomyłka")),
          "wypelniacze": sum(1 for p in c["powody"].values() if p == "wypełniacz"),
          "pauzy": max(0, len(uj) - 1), "usuniete_slowa": len(c["usun"])}
    zmien(rid, lambda m: m["etapy"]["ciecie"].update(statystyki=st))


def krok_plan(rid):
    m = meta(rid); f = folder(rid)
    if not (f / "plan.json").exists():
        slowa = czytaj(f / "slowa.json") if m["rodzaj"] != "spacer" else czytaj(f / "slowa_lektor.json")
        uj = czytaj(f / "ujecia.json")
        if m["rodzaj"] != "spacer" and m.get("orbita") in ("tak", "rzedy2", "rzedy3"):  # efekt na wybrane rolki, nie na każdą
            try:
                m["_orbita_karty"] = karty_orbity(9 if m["orbita"] == "rzedy3" else 8, m.get("karty_zrodlo"))
            except Exception as ex:
                log(rid, f"Orbita: nie czytam B-rollu ({ex})")
        plan = P.plan_ekranow(m, uj, slowa)
        zapisz_json(f / "plan.json", plan)
    zbuduj_rolke(rid)
    os_czasu(rid)


def zbuduj_rolke(rid):
    m = meta(rid); f = folder(rid)
    plan = czytaj(f / "plan.json")
    uj = czytaj(f / "ujecia.json")
    R = P.rolka_json(m, uj, plan, (f / "slowa.json").exists(), (f / "slowa_lektor.json").exists())
    (f / "wynik").mkdir(exist_ok=True)
    zapisz_json(f / "rolka.json", R)
    return R


SDR = {}  # id rolki -> wątek, który robi kopię SDR nagrań HDR (silnik: montuj.sdr)


def sdr_w_tle(rid, pliki):
    """Kopia SDR nagrania z telefonu (HDR) od razu po imporcie, równolegle z transkrypcją.
    Na Surface trwa kilka minut; bez tego pierwsze przeliczenie planu by na nią czekało."""
    if not SILNIK:
        return
    kod = ("import sys, pathlib; sys.path.insert(0, sys.argv[1]); import montuj\n"
           "for p in sys.argv[2:]: print('SDR gotowe:', pathlib.Path(str(montuj.sdr(p))).name, flush=True)")

    def praca():
        try:
            log(rid, "Kopia SDR nagrania (kolory z HDR) w tle...")
            uruchom(rid, [PYTHON, "-c", kod, SILNIK / "skrypty", *pliki], cwd=SILNIK)
        except Exception as ex:
            log(rid, f"Kopia SDR się nie udała ({ex}). Silnik spróbuje przy renderze.")
    t = threading.Thread(target=praca, daemon=True)
    SDR[rid] = t
    t.start()


def czekaj_na_sdr(rid):
    t = SDR.get(rid)
    if t and t.is_alive():
        log(rid, "Czekam, aż skończy się kopia SDR nagrania...")
        while t.is_alive():
            t.join(2)
            if czy_anulowana(rid):
                raise Anulowano()


def os_czasu(rid):
    czekaj_na_sdr(rid)
    f = folder(rid)
    uruchom(rid, [PYTHON, SILNIK / "skrypty" / "montuj.py", f / "rolka.json", "--os", f / "os.json"], cwd=SILNIK)


def krok_podglad(rid):
    # podgląd na żywo liczy przeglądarka (nagranie + plansze HTML), tu tylko odświeżamy oś czasu
    zbuduj_rolke(rid)
    os_czasu(rid)


def krok_render(rid):
    f = folder(rid)
    zbuduj_rolke(rid)
    w = f / "wynik" / "rolka.mp4"
    if w.exists():
        nr = len(list((f / "wynik").glob("rolka_v*.mp4"))) + 1
        shutil.move(str(w), str(f / "wynik" / f"rolka_v{nr}.mp4"))
    czekaj_na_sdr(rid)
    t0 = time.time()
    plik_rolki = f / "rolka.json"
    r = czytaj(plik_rolki)
    # Wygląd obrazu wybrany przy tej rolce (kontrast, ostrość, rozmycie tła) idzie do silnika w chwili renderu,
    # więc zmiana przełączników na etapie podglądu nie wymaga przebudowy planu.
    r["obraz"] = obraz_rolki(meta(rid))
    plik_rolki = f / "rolka_render.json"
    zapisz_json(plik_rolki, r)
    if r["obraz"].get("tlo") in ("lekko", "mocno"):
        log(rid, "Rozmyte tło: wycinam Cię z każdej klatki (to wydłuża render).")
    if meta(rid).get("render_tryb") == "szybki":  # bez wycinania tła: wszystko na wierzchu, ok. 2x szybciej
        # Krótkie plansze „za Tobą” (np. tytuł na start) zostają: silnik liczy maskę tylko w ich oknach czasu, więc to tanie.
        # Wycinanie przez całą rolkę (napisy za Tobą, ujęcia za Tobą) w szybkim trybie pomijamy.
        if isinstance(r.get("styl_napisow"), dict):
            r["styl_napisow"].pop("warstwa", None)
        r["wstawki"] = [w for w in r.get("wstawki", []) if w.get("tryb") != "za_toba"]
        plik_rolki = f / "rolka_szybki.json"
        zapisz_json(plik_rolki, r)
        log(rid, "Szybki render: wycinanie tła tylko pod planszami za Tobą.")
    uruchom(rid, [PYTHON, SILNIK / "skrypty" / "montuj.py", plik_rolki], cwd=SILNIK)
    kontrola = kontrola_techniczna(rid, w)
    zmien(rid, lambda m: (m["etapy"]["render"].update(czas_renderu=round(time.time() - t0)), m["etapy"]["gotowy"].update(kontrola=kontrola)))
    ustaw_etap(rid, "render", "zaakceptowane", gotowe=teraz())
    ustaw_etap(rid, "gotowy", "do_decyzji")
    try:  # okładki od razu po renderze (kilkanaście sekund); błąd okładek nie psuje gotowej rolki
        zrob_okladki(rid)
    except Anulowano:
        raise
    except Exception as e:
        log(rid, f"Okładki się nie udały: {e}")


# ---------------------------------------------------------------- okładki
def tytul_okladki(rid):
    """Domyślny tytuł okładki: duży tytuł z początku rolki (ten za Tobą), inaczej tytuł rolki."""
    r = czytaj(folder(rid) / "rolka.json") or {}
    for e in r.get("elementy", []):
        if e.get("typ") in ("duzy", "hook") and e.get("tekst"):
            return re.sub(r"\s*\|\s*", " ", e["tekst"]).strip(), (e.get("nad") or "").strip()
    return meta(rid).get("tytul", ""), ""


def zrob_okladki(rid, tytul=None, nadtytul=None, czasy=""):
    f = folder(rid)
    m = meta(rid)
    poprz = m.get("okladka") or {}
    if tytul is None:
        tytul, nadtytul = (poprz["tytul"], poprz.get("nadtytul", "")) if poprz.get("tytul") else tytul_okladki(rid)
    zmien(rid, lambda m: m.update(okladka={"stan": "pracuje", "tytul": tytul, "nadtytul": nadtytul or "", "wybrana": None}))
    log(rid, "Okładki: wybieram kadry i składam 3 warianty...")
    rj = f / "rolka_render.json" if (f / "rolka_render.json").exists() else f / "rolka.json"
    wyj = f / "wynik" / "okladki"
    try:
        cmd = [PYTHON, SILNIK / "skrypty" / "okladka.py", rj, wyj, "--tytul", tytul, "--nadtytul", nadtytul or ""]
        if czasy:
            cmd += ["--czasy", czasy]
        uruchom(rid, cmd, cwd=SILNIK, cichy=True)
    except Exception as e:
        zmien(rid, lambda m: m["okladka"].update(stan="blad", blad=str(e)[:300]))
        raise
    zmien(rid, lambda m: m["okladka"].update(stan="gotowe", kiedy=int(time.time())))


def wybierz_okladke(rid, nr):
    f = folder(rid) / "wynik"
    shutil.copyfile(f / "okladki" / f"okladka_{int(nr)}.jpg", f / "okladka.jpg")
    zmien(rid, lambda m: m.setdefault("okladka", {}).update(wybrana=int(nr)))


OBRAZ_DOMYSLNY = {"kontrast": "mocny", "ostrosc": "ostrzej", "tlo": "bez"}


def obraz_rolki(m):
    dom = dict(OBRAZ_DOMYSLNY, kontrast="mocny", ostrosc="zwykla", poziomy="auto") if m.get("styl") == "prezentacja" else OBRAZ_DOMYSLNY
    o = dict(dom, **(m.get("obraz") or {}))
    if m.get("rodzaj") == "spacer":  # w spacerze nie ma osoby do odcięcia od tła
        o["tlo"] = "bez"
    return o


def kontrola_techniczna(rid, plik):
    wyn = []
    inf = info_pliku(plik)
    wyn.append({"co": "Plik i długość", "ok": inf.get("czas", 0) > 1, "wynik": f"{inf.get('czas', 0):.1f} s, {inf.get('rozmiar', 0) / 1e6:.1f} MB"})
    wyn.append({"co": "Format", "ok": (inf.get("szer"), inf.get("wys")) == (1080, 1920), "wynik": f"{inf.get('szer')}×{inf.get('wys')}"})
    r = wynik(["ffmpeg", "-i", plik, "-af", "ebur128", "-f", "null", "-"]).stderr
    lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", r)
    L = float(lufs[-1]) if lufs else None
    wyn.append({"co": "Głośność", "ok": L is not None and abs(L + 14) <= 1, "wynik": f"{L:.1f} LUFS" if L is not None else "brak dźwięku"})
    r = wynik(["ffmpeg", "-i", plik, "-vf", "blackdetect=d=0.15:pix_th=0.08", "-an", "-f", "null", "-"]).stderr
    czarne = re.findall(r"black_start:([\d.]+)", r)
    wyn.append({"co": "Czarne klatki", "ok": not czarne, "wynik": "brak" if not czarne else "od " + ", ".join(f"{float(c):.1f} s" for c in czarne[:3])})
    r = wynik(["ffmpeg", "-i", plik, "-vf", "freezedetect=n=0.001:d=2", "-an", "-f", "null", "-"]).stderr
    zam = re.findall(r"freeze_start: ([\d.]+)", r)
    wyn.append({"co": "Zamrożony obraz (ponad 2 s)", "ok": True, "wynik": "brak" if not zam else "od " + ", ".join(f"{float(c):.1f} s" for c in zam[:3]) + " (stopklatka?)"})
    m = meta(rid)
    wyn.append({"co": "Strefy Instagrama", "ok": True, "wynik": "plansze w bezpiecznej strefie silnika (220 px góra, 480 px dół)"})
    if m["oferta"].get("cena"):
        wyn.append({"co": "Cena z „zł” i spacjami", "ok": bool(re.search(r"\d{1,3}( \d{3})+ zł", P.cena_tekst(m["oferta"]["cena"]))), "wynik": P.cena_tekst(m["oferta"]["cena"])})
    return wyn


def krok_gotowy(rid):
    pass


KROKI = {"nagranie": krok_nagranie, "ciecie": krok_ciecie, "plan": krok_plan, "podglad": krok_podglad, "render": krok_render, "gotowy": krok_gotowy}


def akceptuj(rid, etap, w_watku=False):
    m = meta(rid)
    if m["etapy"][etap]["stan"] != "do_decyzji":
        raise ValueError("Ten etap nie czeka na decyzję.")
    ustaw_etap(rid, etap, "zaakceptowane", zaakceptowane=teraz())
    if etap == "gotowy":
        zmien(rid, lambda m: m.update(stan="gotowe", czeka_od=None))
        return
    if not w_watku:
        start_automatu(rid)


def cofnij_do(rid, etap):
    """Otwiera ponownie etap (i kasuje akceptację kolejnych)."""
    def fn(m):
        i = ETAPY.index(etap)
        for e in ETAPY[i:]:
            m["etapy"][e] = {"stan": "czeka"}
        m["stan"] = "pracuje"
    zmien(rid, fn)


# ---------------------------------------------------------------- Claude (poprawki słowami)
FIRMY = {
    "claude": {"nazwa": "Claude", "firma": "Anthropic", "cmd": "claude", "modele": [["opus", "Opus 5.5", "najmocniejszy"], ["sonnet", "Sonnet 5.5", "szybszy"]]},
    "gpt": {"nazwa": "GPT", "firma": "OpenAI", "cmd": "codex", "modele": [["", "domyślny w Codex", "z Twojego planu ChatGPT"]]},
    "gemini": {"nazwa": "Gemini", "firma": "Google", "cmd": "gemini", "modele": [["pro", "Gemini Pro", "najmocniejszy"], ["flash", "Gemini Flash", "szybszy"], ["auto", "auto", "wybiera sam"]]},
}


def polecenie_ai(firma):
    return shutil.which((K.get("polecenia") or {}).get(firma) or FIRMY[firma]["cmd"])


def claude_dostepny():
    return any(polecenie_ai(f) for f in FIRMY)


def zapytaj_claude(rid, polecenie, model, firma="claude", effort="medium", obrazy=None, katalog=None):
    """Pyta wybrany model przez jego program w terminalu (Claude Code, Codex, Gemini CLI), na Twojej subskrypcji.
    Polecenie idzie przez standardowe wejście (długie transkrypcje nie mieszczą się w linii poleceń Windows)."""
    exe = polecenie_ai(firma)
    if not exe:
        raise RuntimeError(f"Nie znalazłem programu {FIRMY[firma]['cmd']} ({FIRMY[firma]['nazwa']}). Wybierz inną firmę albo zainstaluj go.")
    f = pathlib.Path(katalog) if katalog else folder(rid)
    loguj = (lambda t: log(rid, t)) if not katalog else (lambda t: open(f / "log.txt", "a", encoding="utf-8").write(f"[{time.strftime('%H:%M:%S')}] {t}\n"))
    if firma == "claude":
        cmd = [exe, "-p", "--output-format", "text"] + (["--model", model] if model else [])
    elif firma == "gpt":
        cmd = [exe, "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral", "-o", str(f / "odpowiedz_ai.txt"),
               "-c", f"model_reasoning_effort={effort if effort in ('low', 'medium', 'high', 'xhigh') else 'high'}"] + (["-m", model] if model else []) + ["-"]
    else:
        cmd = [exe, "-p", "Wykonaj polecenie podane na wejściu.", "-o", "text"] + (["-m", model] if model else [])
    if obrazy:  # obrazki (ścieżki względem folderu rolki): Claude czyta je narzędziem Read, Codex dostaje -i, Gemini @plik
        if firma == "claude":
            cmd += ["--allowedTools", "Read"]
        elif firma == "gpt":
            for o in obrazy:
                cmd[2:2] = ["-i", str(f / o)]
        else:
            polecenie = " ".join("@" + o for o in obrazy) + "\n" + polecenie
    loguj(f"{FIRMY[firma]['nazwa']} {model or ''}: " + polecenie[:140].replace("\n", " ") + "...")
    r = subprocess.run(cmd, input=polecenie, cwd=f, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800, **UKRYJ)
    if r.returncode:
        raise RuntimeError(f"{FIRMY[firma]['nazwa']} zakończył się błędem: " + (r.stderr or r.stdout)[-400:])
    if firma == "gpt" and (f / "odpowiedz_ai.txt").exists():
        return (f / "odpowiedz_ai.txt").read_text(encoding="utf-8")
    return r.stdout


def wyciagnij_json(tekst):
    m = re.search(r"```(?:json)?\s*(.*?)```", tekst, re.S)
    t = m.group(1) if m else tekst
    a = min([i for i in (t.find("{"), t.find("[")) if i >= 0], default=-1)
    if a < 0:
        raise ValueError("Claude nie zwrócił JSON-a")
    return json.loads(t[a: max(t.rfind("}"), t.rfind("]")) + 1])


def poprawka(rid, etap, uwaga):
    """„Poproś o poprawki”: Claude poprawia cięcie albo plan ekranów według uwagi."""
    m = meta(rid); f = folder(rid)
    zmien(rid, lambda m: m["poprawki"].append({"kiedy": teraz(), "etap": etap, "uwaga": uwaga}))
    ustaw_etap(rid, etap, "pracuje")
    try:
        if etap == "ciecie" and m["rodzaj"] != "spacer":
            slowa = czytaj(f / "slowa.json"); c = czytaj(f / "ciecie.json")
            tekst = " ".join(f"[{i}]{'~' if i in c['usun'] else ''}{w['slowo']}" for i, w in enumerate(slowa))
            odp = zapytaj_claude(rid, P.PROMPT_CIECIE.format(uwaga=uwaga, tekst=tekst), m["model"], m.get("firma", "claude"), m.get("effort"))
            nowe = wyciagnij_json(odp)
            c["usun"] = sorted(int(i) for i in nowe["usun"])
            for i in c["usun"]:
                c["powody"].setdefault(str(i), "Claude")
            zapisz_json(f / "ciecie.json", c)
            przelicz_ciecie(rid)
        elif etap == "ciecie" and m.get("styl") == "prezentacja":
            # Prezentacja: uwaga słowami o selekcji ujęć („17 do wyrzucenia”, „przywróć 4”, „szybsze tempo”)
            wyb = czytaj(f / "selekcja" / "wybor.json") or {"wybrane": [], "odrzucone": []}
            kafle = "\n".join(f"{k['nr']}. {k.get('nazwa') or ''} {k.get('opis') or ''} ({'w rolce' if i == 0 else 'odrzucone: ' + str(k.get('powod', ''))})"
                              for i, lista in enumerate((wyb["wybrane"], wyb["odrzucone"])) for k in lista)
            pr = (f"Montujesz rolkę z prezentacją mieszkania. Klipy (numer jak na kafelkach w aplikacji):\n{kafle}\n\n"
                  f"Uwaga użytkownika: {uwaga}\n\nZwróć wyłącznie JSON: {{\"wyrzucone\": [numery do usunięcia z rolki], "
                  f"\"przywrocone\": [numery odrzuconych do przywrócenia], \"tempo\": null albo \"szybkie\"|\"spokojne\"|\"wolne\"}}. "
                  f"Numery to numery klipów z listy, nie pozycje w rolce.")
            nowe = wyciagnij_json(zapytaj_claude(rid, pr, m["model"], m.get("firma", "claude"), m.get("effort")))
            wy = [int(x) for x in nowe.get("wyrzucone") or []]; pz = [int(x) for x in nowe.get("przywrocone") or []]
            tp = nowe.get("tempo") if nowe.get("tempo") in TEMPA_CIEC else None
            if not (wy or pz or tp):
                raise ValueError("Nie rozpoznałem, które ujęcia zmienić. Napisz numer z kafelka, np. „wyrzuć 17” albo „przywróć 4”.")

            def fn(m):
                r = m.setdefault("selekcja_reczna", {"wymuszone": [], "wyrzucone": []})
                for nr, gdzie in [(n, "wyrzucone") for n in wy] + [(n, "wymuszone") for n in pz]:
                    for k_ in ("wymuszone", "wyrzucone"):
                        if nr in r[k_]: r[k_].remove(nr)
                    r[gdzie].append(nr)
                if tp: m["tempo_ciec"] = tp
            zmien(rid, fn)
            przelicz_prezentacje(rid)
            log(rid, "Poprawka: " + ", ".join(x for x in [("wyrzucone " + ", ".join(map(str, wy))) if wy else "", ("przywrócone " + ", ".join(map(str, pz))) if pz else "",
                                                          ("tempo " + tp) if tp else ""] if x) + ".")
        elif etap == "ciecie":
            raise ValueError("Poprawki słowami na tym etapie jeszcze nie działają w tym rodzaju rolki. Zmień ujęcia ręcznie poniżej.")
        elif etap in ("plan", "podglad", "gotowy"):
            plan = czytaj(f / "plan.json")
            lekcje = (SILNIK / "lekcje.md").read_text(encoding="utf-8") if SILNIK and (SILNIK / "lekcje.md").exists() else ""
            slowa = czytaj(f / "slowa.json") or czytaj(f / "slowa_lektor.json") or []
            os_ = czytaj(f / "os.json") or {}
            tekst = P.tekst_z_czasami(slowa, os_.get("ujecia", []))
            ik = ", ".join(sorted(p.stem for p in (SILNIK / "szablony" / "ikony").glob("*.svg"))) if SILNIK else ""
            em = ", ".join(czytaj(SILNIK / "szablony" / "emoji.json") or {}) if SILNIK else ""
            odp = zapytaj_claude(rid, P.PROMPT_PLAN.format(uwaga=uwaga, plan=json.dumps(plan, ensure_ascii=False), lekcje=lekcje + ("\nDostępne ikony (tylko te nazwy): " + ik if ik else "") + ("\nDostępne emoji (tylko te nazwy): " + em if em else ""),
                                                            tekst=tekst, oferta=json.dumps(m["oferta"], ensure_ascii=False)), m["model"], m.get("firma", "claude"), m.get("effort"))
            nowy = wyciagnij_json(odp)
            if "sceny" not in nowy:
                raise ValueError("Odpowiedź Claude nie ma pola „sceny”.")
            ikony = {p.stem for p in (SILNIK / "szablony" / "ikony").glob("*.svg")} if SILNIK else set()
            for s_ in nowy.get("sceny", []) + [{"elementy": nowy.get("globalne", [])}]:
                for e_ in s_.get("elementy", []):
                    if ikony and e_.get("ikona") and e_["ikona"] not in ikony:
                        log(rid, f"Ikona „{e_['ikona']}” nie istnieje w silniku, daję „check”.")
                        e_["ikona"] = "check"
                    for pk in e_.get("punkty") or []:
                        if isinstance(pk, dict) and ikony and pk.get("ikona") and pk["ikona"] not in ikony:
                            pk["ikona"] = "check"
            zapisz_json(f / "plan_poprzedni.json", plan)
            zapisz_json(f / "plan.json", nowy)
            try:
                zbuduj_rolke(rid); os_czasu(rid)
            except Exception:  # silnik nie przyjął planu od modelu: przywracamy poprzedni
                zapisz_json(f / "plan.json", plan)
                zbuduj_rolke(rid); os_czasu(rid)
                raise
            if etap == "gotowy":  # poprawka gotowej rolki: wracamy do podglądu
                cofnij_do(rid, "podglad")
                ustaw_etap(rid, "plan", "zaakceptowane")
                ustaw_etap(rid, "podglad", "do_decyzji")
                return
        ustaw_etap(rid, etap, "do_decyzji")
    except Exception as ex:
        log(rid, "BŁĄD poprawki: " + str(ex))
        ustaw_etap(rid, etap, "do_decyzji", blad_poprawki=str(ex))


TEMPA_CIEC = ("szybkie", "spokojne", "wolne")


def przelicz_prezentacje(rid):
    """Selekcja (bez ponownego opisu AI) i ujęcia w takt od nowa, po kolei dla jednej rolki."""
    with ZAMEK_UJEC.setdefault(rid, threading.Lock()):  # kilka kliknięć naraz: przeliczamy po kolei, nie równolegle
        m = uzupelnij_fps(rid)
        wybor = selekcja_ujec(rid, tylko_kolejnosc=True) if (folder(rid) / "selekcja" / "selekcja.json").exists() else None
        uj = P.ujecia_prezentacji(m, m.get("rytm"), wybor)
        zapisz_json(folder(rid) / "ujecia.json", uj)
        zmien(rid, lambda m: m["etapy"]["ciecie"].update(statystyki=P.statystyki_spaceru(uj, None)))


def zapisz_lekcje(uwaga):
    if not SILNIK:
        return
    p = SILNIK / "lekcje.md"
    with open(p, "a", encoding="utf-8") as fp:
        fp.write(f"- (ze Studia, {time.strftime('%d.%m.%Y')}) {uwaga.strip()}\n")


# ---------------------------------------------------------------- system
def stan_systemu():
    def jest(cmd):
        return shutil.which(cmd) is not None
    pyok = wynik([PYTHON, "-c", "import faster_whisper, numpy; print('ok')"]).stdout.strip() == "ok"
    pw = SILNIK and (SILNIK / "node_modules" / "playwright").exists()
    return {
        "silnik": str(SILNIK) if SILNIK else None, "python": PYTHON, "dane": str(DANE),
        "narzedzia": [
            {"co": "Silnik rolek", "ok": bool(SILNIK), "opis": str(SILNIK) if SILNIK else "nie znaleziono (ustaw „silnik” w studio.json)"},
            {"co": "ffmpeg", "ok": jest("ffmpeg") and jest("ffprobe"), "opis": "cięcie, kopie podglądowe, render"},
            {"co": "Python silnika (Whisper, numpy)", "ok": pyok, "opis": PYTHON},
            {"co": "Node.js", "ok": jest("node"), "opis": "render plansz HTML"},
            {"co": "Playwright w silniku", "ok": bool(pw), "opis": "npm install w folderze silnika"},
            *[{"co": f"{v['nazwa']} ({v['cmd']})", "ok": bool(polecenie_ai(k)), "opis": f"poprawki słowami przez {v['firma']} (opcjonalne)"} for k, v in FIRMY.items()],
        ],
    }


STYLE = [
    {"id": "kinowy", "nazwa": "Kinowy", "opis": "Duży napis za Tobą (wycięte tło), napisy po 1–2 słowa, karty z ikonami. Wzór: rolki by.annasem.",
     "stan": "sprawdzony", "pasuje": "Ty w kadrze, porady", "czcionki": "Anton + Inter Tight + Instrument Serif", "akcent": "#EDBE52"},
    {"id": "nowoczesny", "nazwa": "Karty w pokoju", "opis": "Białe karty z metrażem i atutami wjeżdżają obok Ciebie albo nad ujęciem.",
     "stan": "po teście", "pasuje": "spacer, oferta", "czcionki": "Bricolage Grotesque + Manrope", "akcent": "#C8A46A"},
    {"id": "premium", "nazwa": "Premium", "opis": "Spokojne przejścia, szerokie nagłówki, cena jako licznik.",
     "stan": "szkic", "pasuje": "droższe mieszkania", "czcionki": "Unbounded + Manrope", "akcent": "#C8A46A"},
    {"id": "prezentacja", "nazwa": "Prezentacja premium", "opis": "Same ujęcia mieszkania w rytm muzyki, bez lektora i napisów. Małe logo na starcie, lokalizacja w rogach, grafitowa plansza z logo na końcu. Naturalne, jasne kolory. Wzór: 4 rolki premium od Ciebie (19.12).",
     "stan": "po teście", "pasuje": "spacer, droższe mieszkania", "czcionki": "Michroma + Manrope", "akcent": "#FFFFFF"},
    {"id": "klasyczny", "nazwa": "Klasyczny", "opis": "Pierwszy styl silnika: Montserrat, winiety, etykiety pomieszczeń.",
     "stan": "sprawdzony", "pasuje": "spacer", "czcionki": "Montserrat + Inter", "akcent": "#C8A46A"},
    {"id": "mocny", "nazwa": "Mocny", "opis": "Wielkie litery Anton w nagłówkach i napisach, dużo kontrastu.",
     "stan": "szkic", "pasuje": "hooki, porady", "czcionki": "Anton + Inter Tight", "akcent": "#EDBE52"},
]


# ---------------------------------------------------------------- HTTP
class H(BaseHTTPRequestHandler):
    server_version = "StudioRolek/1"

    def log_message(self, fmt, *a):
        pass

    def _json(self, d, kod=200):
        b = json.dumps(d, ensure_ascii=False).encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def _cialo(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def _plik(self, p, cache=False):
        p = pathlib.Path(p)
        if not p.is_file():
            return self._json({"blad": "nie ma pliku"}, 404)
        typ = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        if p.suffix in (".js", ".mjs"):
            typ = "text/javascript"
        rozm = p.stat().st_size
        zak = self.headers.get("Range")
        a, b = 0, rozm - 1
        if zak and (mm := re.match(r"bytes=(\d*)-(\d*)", zak)):
            if mm.group(1):
                a = int(mm.group(1)); b = int(mm.group(2)) if mm.group(2) else rozm - 1
            else:
                a = rozm - int(mm.group(2))
            b = min(b, rozm - 1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {a}-{b}/{rozm}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", typ + ("; charset=utf-8" if typ.startswith("text/") else ""))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(b - a + 1))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-cache")
        self.end_headers()
        with open(p, "rb") as fp:
            fp.seek(a)
            zostalo = b - a + 1
            try:
                while zostalo > 0:
                    kaw = fp.read(min(1 << 20, zostalo))
                    if not kaw:
                        break
                    self.wfile.write(kaw)
                    zostalo -= len(kaw)
            except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
                pass

    def do_GET(self):
        try:
            self._get()
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            pass
        except Exception as ex:
            traceback.print_exc()
            self._json({"blad": str(ex)}, 500)

    def _get(self):
        u = urllib.parse.urlparse(self.path)
        sc = urllib.parse.unquote(u.path)
        if sc in ("/", "/index.html"):
            return self._plik(WEB / "index.html")
        if sc.startswith("/web/"):
            return self._plik(bezpiecznie(WEB, sc[5:]), cache=False)
        if sc.startswith("/silnik/szablony/"):
            if not SILNIK:
                return self._json({"blad": "brak silnika"}, 404)
            reszta = sc[len("/silnik/szablony/"):]
            return self._plik(bezpiecznie(SILNIK / "szablony", reszta), cache=not reszta.endswith((".html", ".js")))
        if sc.startswith(("/silnik/node_modules/lottie-web/", "/silnik/node_modules/maplibre-gl/")):  # biblioteki animacji i map dla podglądu
            if not SILNIK:
                return self._json({"blad": "brak silnika"}, 404)
            return self._plik(bezpiecznie(SILNIK / "node_modules", sc[len("/silnik/node_modules/"):]), cache=True)
        if sc.startswith("/pliki/"):
            rid, _, reszta = sc[7:].partition("/")
            return self._plik(bezpiecznie(folder(rid), reszta))
        if sc == "/api/rolki":
            return self._json(lista_rolek())
        if sc == "/api/system":
            return self._json(stan_systemu())
        if sc == "/api/wersja":
            return self._json(wersja(sprawdz="sprawdz" in u.query))
        if sc == "/api/firmy":
            return self._json({k: dict(v, dostepny=bool(polecenie_ai(k))) for k, v in FIRMY.items()})
        if sc == "/api/style":
            return self._json(STYLE)
        if sc == "/api/marka":
            return self._json(czytaj(SILNIK / "marka" / "marka.json", {}) if SILNIK else {})
        if sc == "/api/lekcje":
            return self._json({"tekst": (SILNIK / "lekcje.md").read_text(encoding="utf-8") if SILNIK else ""})
        if sc == "/api/koszty":
            return self._json(koszty())
        if sc == "/api/inspiracje":
            return self._json(lista_inspiracji())
        if sc == "/api/skrypty":
            return self._json(lista_skryptow())
        if sc == "/api/broll":
            return self._json(stan_broll())
        if sc.startswith("/broll/"):
            return self._plik(bezpiecznie(folder_broll() / "_sr", sc[7:]))
        if sc.startswith("/insp/"):
            iid, _, reszta = sc[6:].partition("/")
            return self._plik(bezpiecznie(folder_insp(iid), reszta))
        if m_ := re.fullmatch(r"/api/rolki/([\w-]+)", sc):
            return self._json(pelna(m_.group(1)))
        if m_ := re.fullmatch(r"/api/rolki/([\w-]+)/log", sc):
            p = folder(m_.group(1)) / "log.txt"
            linie = p.read_text(encoding="utf-8").splitlines()[-60:] if p.exists() else []
            return self._json({"linie": linie})
        return self._json({"blad": "nie ma takiej strony"}, 404)

    def do_PUT(self):
        try:
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            if m_ := re.fullmatch(r"/api/rolki/([\w-]+)/plik", u.path):
                return self._json(wgraj(self, m_.group(1), q.get("rola", ["nagranie"])[0], q.get("nazwa", ["plik.mp4"])[0]))
            if u.path == "/api/marka":
                d = self._cialo()
                zapisz_json(SILNIK / "marka" / "marka.json", d)
                return self._json({"ok": True})
            return self._json({"blad": "nie ma takiej strony"}, 404)
        except Exception as ex:
            traceback.print_exc()
            self._json({"blad": str(ex)}, 400)

    def do_POST(self):
        try:
            u = urllib.parse.urlparse(self.path)
            d = self._cialo()
            if u.path == "/api/rolki":
                return self._json(utworz(d))
            if u.path == "/api/inspiracje":
                return self._json(dodaj_inspiracje(d))
            if u.path == "/api/skrypty":
                return self._json(nowy_skrypt(d))
            if m_ := re.fullmatch(r"/api/skrypty/([\w-]+)/usun", u.path):
                return self._json(usun_skrypt(m_.group(1)))
            if u.path == "/api/broll/skanuj":
                return self._json(start_skanu_broll(d))
            if u.path == "/api/broll/otworz":
                return self._json(otworz_folder_broll())
            if u.path == "/api/inspiracje/wzory":
                return self._json(start_wzorow(d))
            if m_ := re.fullmatch(r"/api/inspiracje/([\w-]+)/liczby", u.path):
                return self._json(liczby_inspiracji(m_.group(1), d))
            if m_ := re.fullmatch(r"/api/inspiracje/([\w-]+)/(usun|ponow)", u.path):
                return self._json(usun_inspiracje(m_.group(1)) if m_.group(2) == "usun" else analizuj_inspiracje_w_tle(m_.group(1)))
            if u.path == "/api/aktualizuj":
                return self._json(aktualizuj())
            if m_ := re.fullmatch(r"/api/rolki/([\w-]+)/akcja", u.path):
                return self._json(akcja(m_.group(1), d))
            return self._json({"blad": "nie ma takiej strony"}, 404)
        except Exception as ex:
            traceback.print_exc()
            self._json({"blad": str(ex)}, 400)


# ---------------------------------------------------------------- B-roll: stały folder z klipami, które SR sam ogląda i wstawia do rolek
KATEGORIE_BROLL = {"mieszkania": "Mieszkania (pokoje, detale, widoki)", "ja": "Ja (przejścia, gesty, spacer)",
                   "miasto": "Miasto i okolica", "ekran": "Nagrania ekranu (np. przewijanie Instagrama)",
                   "moje_rolki": "Moje rolki (np. fragmenty, w których jestem ekspertem)"}
ROZSZ_WIDEO = (".mp4", ".mov", ".m4v", ".mkv")
ZAMEK_BROLL = threading.Lock()


def folder_broll():
    p = pathlib.Path(K["broll"]) if K.get("broll") else ((repo() or TU.parent) / "broll")
    for k in KATEGORIE_BROLL:
        (p / k).mkdir(parents=True, exist_ok=True)
    (p / "_sr").mkdir(exist_ok=True)
    return p


def indeks_broll():
    return czytaj(folder_broll() / "_sr" / "indeks.json", {}) or {}


def stan_broll():
    b = folder_broll(); ix = indeks_broll()
    klipy = sorted(ix.values(), key=lambda k: (k.get("kategoria", ""), -(k.get("ladnosc") or 0)))
    foldery = {}
    for k in klipy:  # źródła kart: kategoria i jej podfoldery (np. mieszkania/Kolejowa)
        for z in [k.get("kategoria")] + ([k["kategoria"] + "/" + k["podfolder"]] if k.get("podfolder") else []):
            foldery[z] = foldery.get(z, 0) + 1
    return {"folder": str(b), "kategorie": KATEGORIE_BROLL, "klipy": klipy, "foldery": foldery, "stan": czytaj(b / "_sr" / "stan.json", {}) or {}}


def start_skanu_broll(d=None):
    if ZAMEK_BROLL.locked():
        return {"ok": True, "juz": True}
    threading.Thread(target=skanuj_broll, args=((d or {}).get("firma", "claude"),), daemon=True).start()
    return {"ok": True}


def skanuj_broll(firma="claude"):
    """Nowe i zmienione klipy z folderu B-roll: lekka kopia 540x960 (z korektą HDR), najlepszy fragment i drgania (selekcja.py),
    opis kadru przez AI (pomieszczenie, szeroki/detal, ładność). Usunięte z folderu znikają z indeksu."""
    with ZAMEK_BROLL:
        b = folder_broll(); sr = b / "_sr"; (sr / "podglad").mkdir(exist_ok=True)
        stan_p = sr / "stan.json"
        ustaw = lambda **kw: zapisz_json(stan_p, dict({"kiedy": teraz()}, **kw))
        try:
            ix = indeks_broll()
            pliki = [p for p in b.rglob("*") if p.suffix.lower() in ROZSZ_WIDEO and "_sr" not in p.relative_to(b).parts and not p.name.endswith(".sdr.mp4")]
            klucze = {}
            for p in pliki:
                s = p.stat(); rel = p.relative_to(b).as_posix()
                klucze[f"{rel}|{s.st_size}|{int(s.st_mtime)}"] = (p, rel)
            for k in [k for k in ix if k not in klucze]:
                del ix[k]
            for v in ix.values():  # klipy zindeksowane starszą wersją: kategoria i podfolder z ścieżki
                cz = v["plik"].split("/")
                v["kategoria"] = cz[0] if len(cz) > 1 and cz[0] in KATEGORIE_BROLL else "inne"
                v["podfolder"] = cz[1] if len(cz) > 2 else ""
            nowe = [k for k in klucze if k not in ix]
            t0 = time.time()
            for i, k in enumerate(nowe, 1):
                p, rel = klucze[k]
                zost = ""
                if i > 2:  # szacunek z dotychczasowego tempa (4K HDR liczy się dłużej niż 1080p)
                    m = round((time.time() - t0) / (i - 1) * (len(nowe) - i + 1) / 60)
                    zost = f" · zostało ok. {m} min" if m >= 1 else " · zostało mniej niż minuta"
                ustaw(stan="pracuje", co=f"Kopia podglądowa {i}/{len(nowe)}: {p.name}{zost}")
                nazwa = re.sub(r"[^\w.-]+", "_", rel.rsplit(".", 1)[0])[:80]
                cel = sr / "podglad" / f"{nazwa}.mp4"
                inf = info_pliku(p)
                baza = "scale=540:960:force_original_aspect_ratio=increase,crop=540:960,fps=30"
                tm = TONEMAP.replace("zscale=t=linear", f"zscale=tin={inf.get('transfer') or 'arib-std-b67'}:pin=bt2020:min=bt2020nc:t=linear", 1)
                for vf in ([tm + baza, baza] if inf.get("hdr") else [baza]):
                    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(p), "-map", "0:v:0", "-an", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
                                        "-crf", "26", "-g", "15", "-movflags", "+faststart", str(cel)], capture_output=True, **UKRYJ)
                    if not r.returncode:
                        break
                if r.returncode:
                    continue
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(min(1.0, (inf.get("czas") or 2) / 2)), "-i", str(cel), "-frames:v", "1", "-q:v", "4",
                                str(cel.with_suffix(".jpg"))], capture_output=True, **UKRYJ)
                cz = rel.split("/")
                ix[k] = {"klucz": k, "plik": rel, "kategoria": cz[0] if len(cz) > 1 and cz[0] in KATEGORIE_BROLL else "inne",
                         "podfolder": cz[1] if len(cz) > 2 else "",
                         "podglad": f"podglad/{cel.name}", "miniatura": f"podglad/{cel.with_suffix('.jpg').name}", "dlugosc": inf.get("czas"),
                         "fps": inf.get("fps"), "hdr": bool(inf.get("hdr")), "dodano": teraz()}
            do_oceny = [k for k, v in ix.items() if "od" not in v]
            if do_oceny:
                ustaw(stan="pracuje", co=f"Oceniam {len(do_oceny)} klipów (stabilność, ostrość, światło)...")
                kat = sr / "selekcja"
                r = subprocess.run([PYTHON, SILNIK / "skrypty" / "selekcja.py", kat, *[sr / ix[k]["podglad"] for k in do_oceny], "--okno", "1.5"],
                                   cwd=SILNIK, capture_output=True, text=True, encoding="utf-8", errors="replace", **UKRYJ)
                if r.returncode:
                    raise RuntimeError("selekcja.py: " + (r.stderr or r.stdout).strip()[-300:])
                sel = czytaj(kat / "selekcja.json")
                for k, w in zip(do_oceny, sel["klipy"]):
                    ix[k].update({x: w[x] for x in ("od", "do", "ocena_tech", "drgania", "drgania_max", "uwagi") if x in w})
                    ix[k].setdefault("od", 0.0)
                if polecenie_ai(firma) and sel.get("arkusze"):
                    ustaw(stan="pracuje", co="AI opisuje kadry (pomieszczenie, ładność)...")
                    try:
                        ark = [f"selekcja/{a}" for a in sel["arkusze"]]
                        pr = P.PROMPT_SELEKCJA.format(pliki=", ".join(ark), numery=", ".join(str(w["nr"]) for w in sel["klipy"] if "od" in w),
                                                      pomieszczenia=", ".join(P.POMIESZCZENIA))
                        opis = {int(o["nr"]): o for o in wyciagnij_json(zapytaj_claude(None, pr, "", firma, "medium", obrazy=ark, katalog=sr))
                                if isinstance(o, dict) and "nr" in o}
                        for k, w in zip(do_oceny, sel["klipy"]):
                            ix[k].update({x: opis.get(w["nr"], {})[x] for x in ("pomieszczenie", "typ", "ladnosc", "opis") if x in opis.get(w["nr"], {})})
                    except Exception as ex:
                        traceback.print_exc()
                        ustaw(stan="pracuje", co=f"Opis AI się nie udał ({str(ex)[:120]}), zostaje ocena techniczna.")
            zapisz_json(sr / "indeks.json", ix)
            ustaw(stan="gotowe", co=f"{len(ix)} klipów w B-rollu" + (f", {len(nowe)} nowych" if nowe else ""))
        except Exception as ex:
            traceback.print_exc()
            ustaw(stan="blad", co=str(ex)[:300])


def otworz_folder_broll():
    b = folder_broll()
    if os.name == "nt":
        os.startfile(str(b))  # noqa: S606 (tylko lokalny folder B-rollu)
    return {"ok": True, "folder": str(b)}


def karty_orbity(n=6, zrodlo="mieszkania"):
    """Karty do orbity/rzędów: najładniejsze, stabilne klipy z wybranego źródła (kategoria albo jej podfolder, np. mieszkania/Kolejowa),
    każdy z innego pomieszczenia (gdy się da)."""
    b = folder_broll(); zrodlo = (zrodlo or "mieszkania").strip("/")
    kl = [k for k in indeks_broll().values() if (k["plik"].startswith(zrodlo + "/")) and (b / "_sr" / k.get("podglad", "-")).exists()
          and (k.get("drgania") or 0) <= 3.8 and (k.get("drgania_max") or 0) <= 15 and "nieostre" not in (k.get("uwagi") or [])]
    kl.sort(key=lambda k: -((k.get("ladnosc") or 5) + (k.get("ocena_tech") or 50) / 20))
    wyb, pom, kat = [], set(), set()
    for k in kl:  # najpierw po jednym klipie z każdego folderu (np. „Sprzedane 2026”: jedna karta = jedno sprzedane mieszkanie)
        d_ = k["plik"].rsplit("/", 1)[0]
        if d_ not in kat:
            wyb.append(k); kat.add(d_); pom.add(k.get("pomieszczenie"))
    if len(kat) < 4:  # jedno-trzy mieszkania: dobieramy różne pomieszczenia
        for k in kl:
            if k not in wyb and (k.get("pomieszczenie") not in pom or k.get("pomieszczenie") in (None, "inne")):
                wyb.append(k); pom.add(k.get("pomieszczenie"))
    for k in kl if len(kat) < 4 else []:  # od 4 mieszkań: tyle kart, ile mieszkań (5 sprzedanych to 5 kart, bez dopychania)
        if len(wyb) >= n:
            break
        if k not in wyb:
            wyb.append(k)
    # lekka kopia SDR 540x960 wystarcza do kart 180x320 i nie wymaga przeliczania 4K HDR przy renderze
    # w moich rolkach początek to zwykle hook z tekstem: bierzemy środek klipu
    od = lambda k: max(0.0, (k.get("dlugosc") or 3) / 2 - 0.75) if k.get("kategoria") == "moje_rolki" else float(k.get("od") or 0)
    return [{"plik": str(b / "_sr" / k["podglad"]), "od": round(od(k), 2)} for k in wyb[:n]]


# ---------------------------------------------------------------- Inspiracje: analiza cudzych rolek i wzory viralowości
INSP = DANE.parent / "inspiracje"
INSP.mkdir(parents=True, exist_ok=True)

PROMPT_INSPIRACJA = """Jesteś analitykiem krótkich filmów (Reels/TikTok) dla agenta nieruchomości z Polski. Przeanalizuj jedną rolkę.
Obejrzyj obrazy narzędziem Read: hook.jpg (pierwsze 2 sekundy, klatka co 0,25 s, czas w rogu) i ujecia.jpg (środek każdego ujęcia).
Zmierzone liczby (bez AI): {liczby}
Podpis pod rolką: {podpis}
Słowa z dźwięku (Whisper; {pewnosc}): {mowa}

Odpowiedz WYŁĄCZNIE JSON-em, po polsku:
{{"temat": "o czym jest rolka, 1 zdanie",
 "format": "jeden z: oferta-spacer, ja-w-kadrze, porada, przed-po, lista, historia, trend-humor, inne",
 "hook_tekst": "dokładny tekst na ekranie albo pierwsze zdanie w 0-2 s (pusto, gdy brak)",
 "hook_typ": "jeden z: teza-kontrowersja, pytanie, liczba-cena, obietnica, ciekawostka, efekt-wizualny, ja-mówię, brak",
 "hook_obraz": "co widać i co się rusza w 0-2 s",
 "ocena_hooka": 1-10,
 "tekst_na_ekranie": ["najważniejsze napisy po kolei"],
 "grafiki": ["efekty i grafiki: np. licznik ceny, mapa, karty, napisy słowo po słowie, zoom, przejścia"],
 "struktura": "przebieg w 3-5 krokach, z sekundami",
 "cta": "wezwanie do działania (tekst i gdzie: komentarz ze słowem, link w bio, DM, brak)",
 "muzyka": "charakter muzyki i czy cięcia są w takt",
 "dlaczego_dziala": ["2-4 konkretne powody, odnieś się do liczb (wyświetlenia, komentarze), jeśli są"],
 "slabe_strony": ["1-3 rzeczy do poprawy"],
 "do_wziecia": ["2-4 rzeczy, które Mateusz może przenieść do swoich rolek (konkretnie: tekst hooka, efekt, rytm)"]}}"""

PROMPT_WZORY = """Jesteś strategiem rolek nieruchomości na Instagramie. Poniżej karty {n} przeanalizowanych rolek z branży,
posortowane od najlepszego wyniku (wynik = wyświetlenia względem obserwujących autora, gdy są; inaczej wyświetlenia; zaangażowanie = (polubienia+komentarze)/wyświetlenia).
{karty}

Znajdź, co odróżnia najlepsze rolki od reszty. Opieraj się tylko na tych danych, nie na ogólnikach. Gdy danych jest mało, powiedz to wprost.
Odpowiedz WYŁĄCZNIE JSON-em, po polsku:
{{"podsumowanie": "3-4 zdania",
 "wzory": [{{"co": "wzór (np. hook z ceną w pierwszej sekundzie)", "dowod": "które rolki i jakie liczby", "sila": "mocny|średni|słaby"}}],
 "hooki_do_uzycia": ["5-8 gotowych hooków po polsku dla agenta z Warszawy, zbudowanych na najlepszych wzorach"],
 "dlugosc": "zalecana długość i tempo cięć z uzasadnieniem",
 "cta": "jakie CTA działa najlepiej",
 "formaty": ["formaty warte testu, od najlepszego"],
 "unikaj": ["czego unikać"],
 "nastepny_test": "jedna rolka do nagrania w tym tygodniu: temat, hook, format"}}"""


def folder_insp(iid):
    f = (INSP / iid).resolve()
    if INSP.resolve() not in f.parents:
        raise ValueError("zła inspiracja")
    return f


def statystyki_insp(k):
    """Statystyki z yt-dlp uzupełnione ręcznie (Instagram bez logowania nie podaje wyświetleń ani obserwujących)."""
    st = dict((k.get("analiza") or {}).get("statystyki") or {})
    st.update({x: v for x, v in (k.get("reczne") or {}).items() if v})
    return st


def wynik_insp(k):
    """Liczba do porównań: wyświetlenia/obserwujący, gdy znamy obserwujących; inaczej same wyświetlenia (w tys.); bez wyświetleń komentarze."""
    st = statystyki_insp(k)
    v, f = st.get("view_count"), st.get("channel_follower_count")
    if v and f:
        return round(v / f, 2)
    return round(v / 1000, 1) if v else (st.get("comment_count") or 0) / 100 or None


def lista_inspiracji():
    karty = []
    for d in sorted(INSP.iterdir(), reverse=True):
        k = czytaj(d / "karta.json") if d.is_dir() else None
        if k:
            k["wynik"] = wynik_insp(k); k["stat"] = statystyki_insp(k)
            karty.append(k)
    return {"karty": karty, "wzory": czytaj(INSP / "wzory.json"), "firmy": {f: bool(polecenie_ai(f)) for f in FIRMY}}


def dodaj_inspiracje(d):
    zr = (d.get("zrodlo") or "").strip().strip('"')
    if not zr:
        raise ValueError("Wklej link do rolki albo ścieżkę do pliku.")
    if not re.match(r"https?://", zr) and not pathlib.Path(zr).exists():
        raise ValueError("To nie jest link ani plik, który widzę na dysku.")
    with BLOKADA:
        iid, i = time.strftime("%Y%m%d-%H%M%S"), 1
        while (INSP / iid).exists():
            i += 1; iid = time.strftime("%Y%m%d-%H%M%S") + f"-{i}"
        f = INSP / iid; f.mkdir()
    zapisz_json(f / "karta.json", {"id": iid, "zrodlo": zr, "stan": "pracuje", "dodano": teraz(), "notatka": d.get("notatka", ""),
                                   "firma": d.get("firma", "claude"), "model": d.get("model", "")})
    return analizuj_inspiracje_w_tle(iid)


def analizuj_inspiracje_w_tle(iid):
    threading.Thread(target=analizuj_inspiracje, args=(iid,), daemon=True).start()
    return {"ok": True, "id": iid}


def analizuj_inspiracje(iid):
    f = folder_insp(iid); kp = f / "karta.json"
    k = czytaj(kp)
    k.update(stan="pracuje", blad=None); zapisz_json(kp, k)
    try:
        if not (f / "analiza.json").exists():
            k["etap"] = "Pobieram i mierzę rolkę"; zapisz_json(kp, k)
            r = subprocess.run([PYTHON, SILNIK / "skrypty" / "analizuj_rolke.py", k["zrodlo"], f], cwd=SILNIK, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"), **UKRYJ)
            (f / "log.txt").write_text(r.stdout + r.stderr, encoding="utf-8")
            if r.returncode:
                raise RuntimeError((r.stderr.strip().splitlines() or ["analiza się nie udała"])[-1])
        a = czytaj(f / "analiza.json"); k["analiza"] = a
        firma = k.get("firma") or "claude"
        if polecenie_ai(firma):
            k["etap"] = f"{FIRMY[firma]['nazwa']} ogląda klatki"; zapisz_json(kp, k)
            liczby = {x: a.get(x) for x in ("dlugosc", "liczba_ujec", "sr_ujecia", "ciecia_2s", "bpm", "glosnosc_lufs", "autor", "data", "muzyka")}
            liczby["statystyki"] = statystyki_insp(k)
            pr = PROMPT_INSPIRACJA.format(liczby=json.dumps(liczby, ensure_ascii=False), podpis=(a.get("podpis") or "brak")[:1500],
                                          mowa=(a.get("mowa") or "brak (sama muzyka)")[:3000],
                                          pewnosc="raczej mowa" if a.get("mowa_pewna") else "UWAGA: to może być tekst piosenki z tła, nie mowa autora")
            if k.get("notatka"):
                pr += "\nUwaga Mateusza do tej rolki: " + k["notatka"]
            k["ai"] = wyciagnij_json(zapytaj_claude(None, pr, k.get("model") or "", firma, "medium",
                                                    obrazy=[o for o in ("hook.jpg", "ujecia.jpg") if (f / o).exists()], katalog=f))
        else:
            k["ai"] = None; k["uwaga"] = "Brak programu AI: są tylko liczby, bez opisu hooka."
        k.update(stan="gotowe", etap=None)
    except Exception as ex:
        traceback.print_exc()
        k.update(stan="blad", etap=None, blad=str(ex)[:400])
    zapisz_json(kp, k)


def liczby_inspiracji(iid, d):
    kp = folder_insp(iid) / "karta.json"
    with BLOKADA:
        k = czytaj(kp)
        k["reczne"] = {x: int(d[x]) for x in ("view_count", "channel_follower_count", "like_count", "comment_count") if str(d.get(x, "")).strip().isdigit()}
        zapisz_json(kp, k)
    return {"ok": True}


def usun_inspiracje(iid):
    shutil.rmtree(folder_insp(iid), ignore_errors=True)
    return {"ok": True}


def start_wzorow(d):
    stan = czytaj(INSP / "wzory.json", {}) or {}
    if stan.get("stan") == "pracuje":
        return {"ok": True}
    zapisz_json(INSP / "wzory.json", dict(stan, stan="pracuje", blad=None))
    threading.Thread(target=licz_wzory, args=(d.get("firma", "claude"), d.get("model", "")), daemon=True).start()
    return {"ok": True}


def licz_wzory(firma, model):
    stare = czytaj(INSP / "wzory.json", {}) or {}
    try:
        karty = [k for k in lista_inspiracji()["karty"] if k.get("stan") == "gotowe"]
        if len(karty) < 3:
            raise ValueError("Potrzebuję co najmniej 3 przeanalizowanych rolek.")
        karty.sort(key=lambda k: -(k.get("wynik") or -1))
        linie = []
        for i, k in enumerate(karty, 1):
            a, ai = k.get("analiza") or {}, k.get("ai") or {}
            st = statystyki_insp(k)
            v = st.get("view_count")
            zaang = round(((st.get("like_count") or 0) + (st.get("comment_count") or 0)) / v * 100, 2) if v else None
            linie.append(json.dumps({"nr": i, "autor": a.get("autor"), "wynik": k.get("wynik"), "wyswietlenia": v, "obserwujacy": st.get("channel_follower_count"),
                                     "komentarze": st.get("comment_count"), "zaangazowanie_%": zaang, "dlugosc_s": a.get("dlugosc"), "ujec": a.get("liczba_ujec"),
                                     "sr_ujecia_s": a.get("sr_ujecia"), "mowa": bool(a.get("mowa")),
                                     **{x: ai.get(x) for x in ("format", "hook_typ", "hook_tekst", "ocena_hooka", "grafiki", "cta", "dlaczego_dziala")},
                                     "podpis": (a.get("podpis") or "")[:200]}, ensure_ascii=False))
        wynik = wyciagnij_json(zapytaj_claude(None, PROMPT_WZORY.format(n=len(karty), karty="\n".join(linie)), model, firma, "high", katalog=INSP))
        zapisz_json(INSP / "wzory.json", dict(wynik, stan="gotowe", liczba=len(karty), kiedy=teraz()))
    except Exception as ex:
        traceback.print_exc()
        zapisz_json(INSP / "wzory.json", dict(stare, stan="blad", blad=str(ex)[:400]))


# ---------------------------------------------------------------- Skrypty: generator skryptów rolek (wiedza + wzory z Inspiracji + Twoje lekcje)
SKRYPTY = DANE.parent / "skrypty"
SKRYPTY.mkdir(parents=True, exist_ok=True)

RODZAJE_SKRYPTU = {"kamera": "Ty w kadrze, mówisz do kamery", "spacer": "spacer po mieszkaniu z Twoim głosem z offu",
                   "prezentacja": "prezentacja bez mowy: same ujęcia, muzyka i tekst na ekranie", "porada": "porada rynkowa, Ty w kadrze"}

PROMPT_SKRYPT = """Jesteś scenarzystą rolek na Instagram dla Mateusza, agenta nieruchomości z Warszawy. Piszesz po polsku, naturalnie, tak jak mówi się do kamery (krótkie zdania, bez urzędowego stylu, bez anglicyzmów marketingowych).

ZASADY PISANIA (stosuj je, ale nie cytuj):
{wiedza}

ZASADY Z POPRAWEK MATEUSZA (lekcje):
{lekcje}

WZORY Z BAZY INSPIRACJI (prawdziwe rolki z branży z liczbami; jeśli są, mają pierwszeństwo przed ogólnymi zasadami):
{wzory}
{remake}
ZADANIE:
Rodzaj rolki: {rodzaj}
Długość: ok. {dlugosc} s
Temat albo oferta: {temat}
Dane oferty od Mateusza (używaj tylko tych liczb, niczego nie dopisuj): {oferta}

Odpowiedz WYŁĄCZNIE JSON-em:
{{"hooki": [{{"archetyp": "śledczy|kontrarianin|magik|eksperymentator|nauczyciel|wróżbita", "obraz": "co widać w 1. klatce", "mowa": "zdanie 5-10 słów (przy prezentacji bez mowy: pusto)", "tekst": "3-7 słów na ekranie", "ocena": 1-10, "uwaga": "mocna strona albo ryzyko, 1 zdanie"}}],
 "wybrany": 0,
 "skrypt": [{{"czas": "0-3 s", "krok": "hook|podbicie|ponowny hook|puenta|cta", "mowa": "co mówi Mateusz", "tekst": "tekst na ekranie", "ujecie": "co nagrać / co widać"}}],
 "ujecia_do_nagrania": ["lista ujęć do nagrania telefonem, po kolei"],
 "cta_rolka": "CTA w rolce", "cta_podpis": "CTA w podpisie ze słowem-kluczem",
 "fraza_klucz": "fraza do wyszukiwania", "podpis": "gotowy podpis: 1. linia z frazą-kluczem, 2-4 krótkie linie, CTA",
 "hashtagi": ["3-5 hashtagów"],
 "kontrola": [{{"zasada": "nazwa zasady", "ok": true, "uwaga": "krótko"}}],
 "brakuje": ["dane, o które trzeba dopytać Mateusza (np. cena), puste gdy nic"]}}
Daj 6-8 hooków w co najmniej 3 archetypach, posortowanych od najlepszego; „wybrany” = indeks najlepszego, a skrypt zbuduj na nim.
Hook w skrypcie dosłownie jak wybrany. W „kontrola” sprawdź skrypt: hook do 2 s, 3 warstwy hooka, brak otwarć z czarnej listy,
eskalacja ale/więc, puenta dowozi obietnicę, jedno CTA, liczby tylko od Mateusza, długość."""


def folder_skryptu(sid):
    f = (SKRYPTY / sid).resolve()
    if SKRYPTY.resolve() not in f.parents:
        raise ValueError("zły skrypt")
    return f


def lista_skryptow():
    out = []
    for d in sorted(SKRYPTY.iterdir(), reverse=True):
        s = czytaj(d / "skrypt.json") if d.is_dir() else None
        if s:
            out.append(s)
    return {"skrypty": out, "rodzaje": RODZAJE_SKRYPTU, "wzory": bool((czytaj(INSP / "wzory.json", {}) or {}).get("podsumowanie"))}


def nowy_skrypt(d):
    temat = (d.get("temat") or "").strip()
    if not temat:
        raise ValueError("Wpisz temat albo opis oferty.")
    with BLOKADA:
        sid, i = time.strftime("%Y%m%d-%H%M%S"), 1
        while (SKRYPTY / sid).exists():
            i += 1; sid = time.strftime("%Y%m%d-%H%M%S") + f"-{i}"
        (SKRYPTY / sid).mkdir()
    s = {"id": sid, "temat": temat, "rodzaj": d.get("rodzaj") if d.get("rodzaj") in RODZAJE_SKRYPTU else "kamera",
         "dlugosc": int(d.get("dlugosc") or 30), "oferta": (d.get("oferta") or "").strip(), "inspiracja": d.get("inspiracja") or "",
         "firma": d.get("firma", "claude"), "model": d.get("model", ""), "stan": "pracuje", "dodano": teraz()}
    zapisz_json(SKRYPTY / sid / "skrypt.json", s)
    threading.Thread(target=pisz_skrypt, args=(sid,), daemon=True).start()
    return {"ok": True, "id": sid}


def pisz_skrypt(sid):
    f = folder_skryptu(sid); p = f / "skrypt.json"
    s = czytaj(p)
    try:
        wiedza = (SILNIK / "wiedza" / "skrypty_rolek.md").read_text(encoding="utf-8") if SILNIK and (SILNIK / "wiedza" / "skrypty_rolek.md").exists() else ""
        lekcje = (SILNIK / "lekcje.md").read_text(encoding="utf-8")[-4000:] if SILNIK and (SILNIK / "lekcje.md").exists() else "brak"
        pom_p = repo() / "pomysly_na_rolki.md" if repo() else None  # notatnik pomysłów Mateusza (sam dopisuje)
        if pom_p and pom_p.exists():
            lekcje += "\n\nPOMYSŁY MATEUSZA NA FORMATY (proponuj, gdy pasują do tematu; liczby tylko jego):\n" + pom_p.read_text(encoding="utf-8")[-3000:]
        w = czytaj(INSP / "wzory.json", {}) or {}
        wzory = json.dumps({x: w.get(x) for x in ("podsumowanie", "wzory", "hooki_do_uzycia", "dlugosc", "cta", "formaty", "unikaj")}, ensure_ascii=False) if w.get("podsumowanie") else "brak (baza jeszcze pusta)"
        remake = ""
        if s.get("inspiracja"):
            k = czytaj(folder_insp(s["inspiracja"]) / "karta.json") or {}
            a, ai = k.get("analiza") or {}, k.get("ai") or {}
            remake = ("\nWZÓR DO PRZERÓBKI (rolka, która się Mateuszowi podoba): weź jej STRUKTURĘ, rytm i typ hooka, ale napisz własne słowa "
                      "o temacie Mateusza, bez kopiowania zdań.\n" + json.dumps({"dlugosc_s": a.get("dlugosc"), "ujec": a.get("liczba_ujec"), "sr_ujecia_s": a.get("sr_ujecia"),
                      **{x: ai.get(x) for x in ("format", "hook_typ", "hook_tekst", "hook_obraz", "struktura", "grafiki", "cta", "dlaczego_dziala")}}, ensure_ascii=False) + "\n")
        pr = PROMPT_SKRYPT.format(wiedza=wiedza, lekcje=lekcje, wzory=wzory, remake=remake, rodzaj=RODZAJE_SKRYPTU[s["rodzaj"]], dlugosc=s["dlugosc"],
                                  temat=s["temat"], oferta=s.get("oferta") or "brak (nie podawaj żadnych liczb oferty)")
        firma = s.get("firma") or "claude"
        if not polecenie_ai(firma):
            firma = next((x for x in FIRMY if polecenie_ai(x)), None)
            if not firma:
                raise RuntimeError("Brak programu AI (Claude Code, Codex albo Gemini CLI).")
        wynik = wyciagnij_json(zapytaj_claude(None, pr, s.get("model") or "", firma, "high", katalog=f))
        s.update(wynik=wynik, stan="gotowe", blad=None)
    except Exception as ex:
        traceback.print_exc()
        s.update(stan="blad", blad=str(ex)[:400])
    zapisz_json(p, s)


def usun_skrypt(sid):
    shutil.rmtree(folder_skryptu(sid), ignore_errors=True)
    return {"ok": True}


# ---------------------------------------------------------------- aktualizacje (git)
def repo():
    """Folder repozytorium (silnik/ + studio/), jeśli Studio jest z niego uruchomione."""
    for p in [TU, *TU.parents]:
        if (p / ".git").exists():
            return p
    return None


def git(*args, timeout=120):
    r = repo()
    if not r or not shutil.which("git"):
        return None
    try:
        return subprocess.run(["git", "-C", str(r), *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, **UKRYJ)
    except subprocess.TimeoutExpired:
        return None


def wersja(sprawdz=False):
    w = {"repo": str(repo() or ""), "git": bool(shutil.which("git"))}
    r = git("log", "-1", "--format=%h|%cd|%s", "--date=format:%d.%m.%Y %H:%M")
    if not r or r.returncode:
        w["wersja"] = "bez repozytorium"
        return w
    w["commit"], w["data"], w["opis"] = (r.stdout.strip().split("|", 2) + ["", ""])[:3]
    w["wersja"] = f"{w['data']} ({w['commit']})"
    if sprawdz:
        f = git("fetch", "--quiet", timeout=60)
        if not f or f.returncode:
            w["blad"] = "Nie udało się połączyć z GitHubem" + (f": {f.stderr.strip()[:200]}" if f else "")
        else:
            n = git("rev-list", "--count", "HEAD..@{u}")
            w["nowsze"] = int(n.stdout.strip() or 0) if n and not n.returncode else 0
            lg = git("log", "--format=%cd · %s", "--date=format:%d.%m", "HEAD..@{u}", "-n", "15")
            w["zmiany"] = lg.stdout.strip().splitlines() if lg and not lg.returncode else []
    return w


def log_aktualizacji(tekst):
    try:
        with open(TU / "aktualizacja.log", "a", encoding="utf-8") as f:
            f.write(f"[{teraz()}] {tekst}\n")
    except OSError:
        pass


def aktualizuj():
    try:
        w = _aktualizuj()
        log_aktualizacji(f"OK {w.get('wersja')} zmieniono={w.get('zmieniono')} | {w.get('wyjscie', '')[-300:]}")
        return w
    except Exception as ex:
        log_aktualizacji("BŁĄD " + str(ex))
        raise


def odduplikuj_lekcje():
    """merge=union przy scalaniu lekcje.md dubluje punkty obecne po obu stronach: zostawiamy pierwszy z identycznych."""
    p = SILNIK / "lekcje.md" if SILNIK else None
    if not p or not p.exists():
        return
    linie, byly, wyn = p.read_text(encoding="utf-8").splitlines(), set(), []
    for l in linie:
        k = l.strip()
        if k and not k.startswith("#") and k in byly:
            continue
        byly.add(k); wyn.append(l)
    if len(wyn) != len(linie):
        p.write_text("\n".join(wyn) + "\n", encoding="utf-8")
        git("-c", "user.name=Studio rolek", "-c", "user.email=studio@localhost", "commit", "-qm", "Lekcje bez powtórzeń", "--", str(p))


def _aktualizuj():
    if any(meta(d.name).get("stan") == "pracuje" for d in DANE.iterdir() if (d / "studio.json").exists()):
        raise RuntimeError("Automat pracuje nad rolką. Zaktualizuj, gdy skończy.")
    przed = wersja().get("commit")
    if przed is None:
        raise RuntimeError("Brak repozytorium albo programu git.")
    # Twoje zmiany w plikach z repo (lekcje.md, marka.json) zapisuję jako lokalny commit (tylko na tym komputerze),
    # żeby aktualizacja ich nie zgubiła i nie wstawiła znaczników konfliktu.
    st = git("status", "--porcelain", "--untracked-files=no")
    if st and st.stdout.strip():
        git("-c", "user.name=Studio rolek", "-c", "user.email=studio@localhost", "commit", "-qam", "Zmiany ze Studia (lekcje, marka)")
    r = git("-c", "user.name=Studio rolek", "-c", "user.email=studio@localhost", "pull", "--rebase", "--autostash", timeout=300)  # rebase lokalnych commitów wymaga tożsamości
    if r is None or r.returncode:
        git("rebase", "--abort")
        raise RuntimeError("Aktualizacja się nie udała, nic nie zmieniłem. " + ((r.stderr or r.stdout).strip()[-300:] if r else "Brak połączenia."))
    odduplikuj_lekcje()
    po = wersja().get("commit")
    # porównujemy też z wersją, z którą SR wystartował: kod mógł zostać pobrany wcześniej (np. ręcznie), a SR dalej ma stary w pamięci
    if po != przed or (START_COMMIT and po != START_COMMIT):  # Studio wyłącza się z kodem 3, a uruchom_studio.bat startuje je od nowa z nowym kodem
        threading.Timer(1.0, lambda: os._exit(3)).start()
    return {"zmieniono": po != przed or bool(START_COMMIT and po != START_COMMIT), "wersja": wersja()["wersja"], "wyjscie": r.stdout.strip()[-500:]}


def bezpiecznie(baza, rel):
    p = (pathlib.Path(baza) / rel).resolve()
    if pathlib.Path(baza).resolve() not in p.parents and p != pathlib.Path(baza).resolve():
        raise ValueError("zła ścieżka")
    return p


def wgraj(h, rid, rola, nazwa):
    f = folder(rid) / "zrodlo"
    nazwa = re.sub(r"[^\w.\-]+", "_", pathlib.Path(nazwa).name)[-80:]
    if rola == "ujecie":
        nazwa = f"u{len(meta(rid)['pliki']['ujecia']) + 1:02d}_{nazwa}"
    cel = f / nazwa
    n = int(h.headers.get("Content-Length") or 0)
    with open(cel, "wb") as fp:
        zostalo = n
        while zostalo > 0:
            kaw = h.rfile.read(min(1 << 20, zostalo))
            if not kaw:
                break
            fp.write(kaw); zostalo -= len(kaw)
    inf = info_pliku(cel)

    def fn(m):
        if rola == "nagranie":
            m["pliki"]["nagranie"] = nazwa; m["pliki"]["info"] = inf
        elif rola == "ujecie":
            m["pliki"]["ujecia"].append({"plik": nazwa, "info": inf})
        elif rola == "lektor":
            m["pliki"]["lektor"] = nazwa
        elif rola == "muzyka":
            m["pliki"]["muzyka"] = nazwa
    zmien(rid, fn)
    return {"ok": True, "plik": nazwa, "info": inf}


def pelna(rid):
    m = meta(rid); f = folder(rid)
    m["pracuje"] = rid in ZADANIA and ZADANIA[rid].is_alive()
    m["etap"] = aktualny_etap(m)
    m["dane"] = {
        "slowa": czytaj(f / "slowa.json") or czytaj(f / "slowa_lektor.json"),
        "ciecie": czytaj(f / "ciecie.json"), "ujecia": czytaj(f / "ujecia.json"), "plan": czytaj(f / "plan.json"),
        "os": czytaj(f / "os.json"), "lektor_tekst": (f / "lektor_tekst.txt").read_text(encoding="utf-8") if (f / "lektor_tekst.txt").exists() else None,
        "wynik": "wynik/rolka.mp4" if (f / "wynik" / "rolka.mp4").exists() else None,
        "kontrola": "wynik/rolka_kontrola.jpg" if (f / "wynik" / "rolka_kontrola.jpg").exists() else None,
        "wersje": sorted(p.name for p in (f / "wynik").glob("rolka_v*.mp4")) if (f / "wynik").exists() else [],
        "okladki": (czytaj(f / "wynik" / "okladki" / "okladki.json") or {}).get("okladki", []),
        "selekcja": czytaj(f / "selekcja" / "wybor.json"),
    }
    m["ai"] = {k: bool(polecenie_ai(k)) for k in FIRMY}
    m["sek_renderu_na_sek"] = tempo_renderu()
    return m


# ---------------------------------------------------------------- szacunki czasu etapów
# Czas etapu = stała + tempo × jednostki (sekundy nagrań źródłowych, a dla renderu sekundy rolki).
# Tempo uczy się z poprzednich rolek na tym komputerze (rolki/_czasy.json); domyślne to przypuszczenia dla Surface ARM.
DOMYSLNE_TEMPO = {"nagranie": (20, 2.0), "ciecie": (30, 3.0), "plan": (40, 1.0), "podglad": (15, 0.2)}


def dlugosc_zrodla(rid):
    m = meta(rid)
    if m.get("dlugosc_zrodla"):
        return m["dlugosc_zrodla"]
    suma = 0.0
    for p in (folder(rid) / "zrodlo").glob("*"):
        if p.suffix.lower() in (".mp4", ".mov", ".m4v") and ".sdr" not in p.name and "_robocza" not in p.name:
            try:
                suma += float(wynik(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]).strip() or 0)
            except Exception:
                pass
    if suma:
        zmien(rid, lambda m: m.update(dlugosc_zrodla=round(suma, 1)))
    return suma


def jednostki_czasu(rid, e):
    try:
        if e == "render":
            return float((czytaj(folder(rid) / "os.json") or {}).get("czas") or 0)
        return dlugosc_zrodla(rid)
    except Exception:
        return 0.0


def szacunek_etapu(e, jedn, m):
    if e == "gotowy" or not jedn:
        return None
    if e == "render":
        rozmyte = obraz_rolki(m).get("tlo") in ("lekko", "mocno")  # rozmyte tło = maska przez całą rolkę
        return round(jedn * tempo_renderu() * (0.5 if m.get("render_tryb") == "szybki" and not rozmyte else 1))
    st, tempo = DOMYSLNE_TEMPO.get(e, (20, 1.0))
    pomiary = (czytaj(DANE / "_czasy.json") or {}).get(e, [])
    if pomiary:  # średnie tempo z ostatnich pomiarów (stała zostaje domyślna)
        tempo = sum(max(0.0, (t - st) / j) for t, j in pomiary) / len(pomiary)
    return round(st + tempo * jedn)


def zapisz_czas_etapu(e, sek, jedn):
    if e in ("render", "gotowy") or not jedn or sek < 1:
        return
    try:
        d = czytaj(DANE / "_czasy.json") or {}
        d[e] = (d.get(e, []) + [[round(sek, 1), round(jedn, 1)]])[-10:]
        zapisz_json(DANE / "_czasy.json", d)
    except Exception:
        pass


def tempo_renderu():
    """Ile sekund renderu na sekundę rolki, ze średniej poprzednich renderów na tym komputerze (domyślnie 25: przypuszczenie dla Surface ARM)."""
    pr = []
    for p in DANE.glob("*/studio.json"):
        try:
            m = czytaj(p); o = czytaj(p.parent / "os.json")
            t = m["etapy"]["render"].get("czas_renderu")
            if t and o.get("czas") and m.get("render_tryb") != "szybki":
                pr.append(t / o["czas"])
        except Exception:
            pass
    return round(sum(pr) / len(pr), 1) if pr else 25


def akcja(rid, d):
    a = d.get("akcja")
    if a == "start":
        start_automatu(rid)
    elif a == "akceptuj":
        akceptuj(rid, d["etap"])
    elif a == "ponow":
        m = meta(rid)
        e = aktualny_etap(m)
        ustaw_etap(rid, e, "czeka")
        start_automatu(rid)
    elif a == "anuluj":
        (folder(rid) / "ANULUJ").write_text("1")
        zmien(rid, lambda m: m.update(stan="anulowana"))
    elif a == "okladki":  # nowe okładki z innym tytułem albo z wybranych sekund rolki
        def praca():
            try:
                zrob_okladki(rid, d.get("tytul", "").strip() or None, d.get("nadtytul", "").strip(), d.get("czasy", ""))
            except Exception as e:
                log(rid, f"Okładki się nie udały: {e}")
        threading.Thread(target=praca, daemon=True).start()
    elif a in ("tempo_ciec", "zwolnienia", "selekcja"):  # prezentacja: tempo cięć, zwolnienia albo ręczna zmiana selekcji (przywróć / wyrzuć ujęcie)
        if a == "tempo_ciec":
            zmien(rid, lambda m: m.update(tempo_ciec=d["tempo"]))
        elif a == "zwolnienia":
            zmien(rid, lambda m: m.update(zwolnienia="bez" if d.get("zwolnienia") == "bez" else "auto"))
        else:
            def fn(m):
                r = m.setdefault("selekcja_reczna", {"wymuszone": [], "wyrzucone": []}); nr = int(d["nr"])
                for k in ("wymuszone", "wyrzucone"):
                    if nr in r[k]: r[k].remove(nr)
                r["wymuszone" if d["co"] == "przywroc" else "wyrzucone"].append(nr)
            zmien(rid, fn)
        przelicz_prezentacje(rid)
    elif a == "wybierz_okladke":
        wybierz_okladke(rid, d["nr"])
    elif a == "zapisz_ustawienia":
        zmien(rid, lambda m: m.update({k: v for k, v in d["dane"].items() if k in ("tytul", "oferta", "styl", "kolor_akcent", "firma", "model", "effort", "tryb_pracy", "scenariusz", "render_tryb", "obraz")}))
    elif a == "zapisz_ciecie":  # ręczne zaznaczenie słów do wycięcia
        f = folder(rid); c = czytaj(f / "ciecie.json")
        c["usun"] = sorted(set(int(i) for i in d["usun"]))
        for i in c["usun"]:
            c["powody"].setdefault(str(i), "Ty")
        c["powody"] = {k: v for k, v in c["powody"].items() if int(k) in c["usun"]}
        zapisz_json(f / "ciecie.json", c)
        przelicz_ciecie(rid)
    elif a == "zapisz_ujecia":  # spacer: kolejność, od/do, przejścia
        zapisz_json(folder(rid) / "ujecia.json", d["ujecia"])
    elif a == "zapisz_lektor_tekst":
        (folder(rid) / "lektor_tekst.txt").write_text(d["tekst"], encoding="utf-8")
    elif a == "zapisz_plan":
        zapisz_json(folder(rid) / "plan.json", d["plan"])
        zbuduj_rolke(rid); os_czasu(rid)
    elif a == "nowy_plan":
        (folder(rid) / "plan.json").unlink(missing_ok=True)
        cofnij_do(rid, "plan"); start_automatu(rid)
    elif a == "poprawki":
        threading.Thread(target=poprawka, args=(rid, d["etap"], d["uwaga"]), daemon=True).start()
        if d.get("do_lekcji"):
            zapisz_lekcje(d["uwaga"])
    elif a == "podmien":  # nowe nagranie: od początku
        f = folder(rid)
        for n in ("slowa.json", "ciecie.json", "ujecia.json", "plan.json", "os.json", "slowa_lektor.json"):
            (f / n).unlink(missing_ok=True)
        cofnij_do(rid, "nagranie")
    elif a == "wroc":
        cofnij_do(rid, d["etap"])
        start_automatu(rid)
    elif a == "usun_ujecie":
        def fn(m):
            m["pliki"]["ujecia"] = [u for u in m["pliki"]["ujecia"] if u["plik"] != d["plik"]]
        zmien(rid, fn)
    else:
        raise ValueError("nieznana akcja")
    return pelna(rid)


def koszty():
    out = []
    for r in lista_rolek():
        m = meta(r["id"])
        out.append({"id": r["id"], "tytul": r["tytul"], "rodzaj": r["rodzaj"], "render_s": m["etapy"]["render"].get("czas_renderu"),
                    "poprawki": len(m.get("poprawki", [])), "model": f"{m.get('firma', 'claude')} {m.get('model') or ''}".strip()})
    return out


START_COMMIT = None
ZAMEK_UJEC = {}


def main():
    global START_COMMIT
    try:
        START_COMMIT = wersja().get("commit")
    except Exception:
        pass
    port = int(K["port"])
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = f"http://127.0.0.1:{port}/"
    print(f"Studio rolek działa: {url}")
    print(f"Silnik: {SILNIK or 'NIE ZNALEZIONO'}")
    print(f"Rolki zapisuję w: {DANE}")
    print(f"Wersja: {wersja()['wersja']}")
    print("Zamknij to okno, żeby wyłączyć Studio.")
    # rolki przerwane przy zamknięciu: oznacz, żeby można było wznowić
    for d in DANE.iterdir():
        m = czytaj(d / "studio.json")
        if m and m.get("stan") == "pracuje":
            for e in ETAPY:
                if m["etapy"][e]["stan"] == "pracuje":
                    m["etapy"][e]["stan"] = "blad"; m["etapy"][e]["blad"] = "Studio zostało zamknięte w trakcie pracy. Kliknij „Spróbuj ponownie”."
            m["stan"] = "blad"
            zapisz_json(d / "studio.json", m)
    for d in INSP.iterdir():  # analizy przerwane zamknięciem Studia
        k = czytaj(d / "karta.json") if d.is_dir() else None
        if k and k.get("stan") == "pracuje":
            zapisz_json(d / "karta.json", dict(k, stan="blad", etap=None, blad="Studio zostało zamknięte w trakcie analizy. Kliknij „Ponów”."))
    for d in SKRYPTY.iterdir():
        sk = czytaj(d / "skrypt.json") if d.is_dir() else None
        if sk and sk.get("stan") == "pracuje":
            zapisz_json(d / "skrypt.json", dict(sk, stan="blad", blad="Studio zostało zamknięte w trakcie pisania. Napisz od nowa."))
    w = czytaj(INSP / "wzory.json")
    if w and w.get("stan") == "pracuje":
        zapisz_json(INSP / "wzory.json", dict(w, stan="blad", blad="Przerwane zamknięciem Studia."))
    try:
        start_skanu_broll()  # nowe klipy wrzucone do folderu B-roll od ostatniego uruchomienia
    except Exception:
        traceback.print_exc()
    if K.get("otworz_przegladarke") and "--bez-przegladarki" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
