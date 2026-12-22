"""Silnik montażu rolek 9:16. Składa rolkę z pliku opisu (rolka.json).

Użycie: python skrypty/montuj.py <rolka.json> [--podglad] [--os plik.json]
  --podglad  tylko kadry kontrolne nakładek (PNG) bez pełnego renderu, do szybkiej oceny
  --os       zapisuje oś czasu (elementy z przeliczonymi czasami, ikony, napisy, ujęcia z czasami w rolce) i kończy

Kroki: 1) ujęcia -> 1080x1920, 30 kl/s, przejścia (xfade)  2) dźwięk: muzyka, lektor, ściszanie muzyki
pod głos, efekty na przejściach, -14 LUFS  3) nakładki HTML renderowane klatka po klatce (Playwright)
4) nałożenie nakładek, eksport H.264  5) arkusz kontrolny (klatka co 1 s) do przeglądu.
"""
import json, os, re, subprocess, sys, shutil, tempfile, pathlib

SILNIK = pathlib.Path(__file__).resolve().parent.parent

# Animowane emoji do naklejek, kart i planszy "emoji" (pole "emoji": nazwa z szablony/emoji.json albo kod Noto, np. "1f525")
EMOJI = json.loads((SILNIK / "szablony" / "emoji.json").read_text(encoding="utf-8"))

FPS = 30
PRZEJSCIA = {  # nazwa w rolka.json -> efekt xfade w ffmpeg
    "ciecie": "fade", "przenikanie": "fade", "karta": "slideleft", "karta_prawo": "slideright",
    "whip": "smoothleft", "kurtyna": "wipeleft", "zoom": "zoomin", "kolo": "circleopen",
}


def uruchom(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:], file=sys.stderr)
        sedno = next((l.strip() for l in reversed((r.stderr or "").splitlines()) if l.strip()), "")
        raise SystemExit(f"Błąd: {pathlib.Path(str(cmd[0])).name}: {sedno[:240]}" if sedno else f"Błąd: {' '.join(map(str, cmd[:3]))} ...")
    return r


def ma_dzwiek(plik):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(plik)],
                       capture_output=True, text=True)
    return bool(r.stdout.strip())


_hdr = {}


def lut_hdr(tr):
    """Mapowanie HDR -> SDR policzone raz do tabeli 3D (.cube). Potem lut3d jest wielokrotnie szybszy niż zscale+tonemap."""
    import numpy as np
    cube = SILNIK / "modele" / f"hdr_{tr}.cube"
    if cube.exists(): return cube
    cube.parent.mkdir(exist_ok=True)
    tmp = pathlib.Path(tempfile.mkdtemp())
    uruchom(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "haldclutsrc=level=8", "-frames:v", "1", str(tmp / "id.png")])
    npl = 203 if tr == "arib-std-b67" else 100
    uruchom(["ffmpeg", "-v", "error", "-y", "-i", str(tmp / "id.png"), "-vf",
             f"setparams=color_trc={tr}:color_primaries=bt2020:colorspace=bt2020nc:range=pc,format=gbrp,"
             f"zscale=tin={tr}:pin=bt2020:min=bt2020nc:rin=pc:t=linear:npl={npl},format=gbrpf32le,zscale=p=bt709,"
             f"tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=pc,format=rgb24", "-f", "rawvideo", str(tmp / "out.rgb")])
    px = np.fromfile(tmp / "out.rgb", np.uint8).reshape(-1, 3) / 255.0  # 512x512 = 64^3, kolejność: R najszybciej
    with open(cube, "w") as f:
        f.write("LUT_3D_SIZE 64\n")
        f.writelines(f"{r:.5f} {g:.5f} {b:.5f}\n" for r, g, b in px)
    shutil.rmtree(tmp, ignore_errors=True)
    return cube


def sdr(plik):
    """Nagrania z telefonu bywają w HDR (HLG/PQ). Bez konwersji do SDR wychodzą wyblakłe. Konwertujemy raz
    i trzymamy kopię obok oryginału (plik.sdr.mp4), kolejne rendery używają już kopii."""
    plik = pathlib.Path(plik)
    if plik in _hdr: return _hdr[plik]
    tr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_transfer", "-of", "csv=p=0", str(plik)],
                        capture_output=True, text=True).stdout.strip()
    wynik = plik
    if tr in ("arib-std-b67", "smpte2084"):
        kopia = plik.with_name(plik.stem + ".sdr.mp4")
        if kopia.exists() and kopia.stat().st_mtime >= plik.stat().st_mtime:
            # kopia mogła zostać ucięta (np. przerwany proces przy restarcie Studia): sprawdzamy, czy jest cała
            def czas_(f):
                r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True)
                try: return float(r.stdout.strip())
                except ValueError: return None
            dk, do_ = czas_(kopia), czas_(plik)
            if dk is None or (do_ and abs(dk - do_) > 0.5):
                print(f"   kopia SDR {kopia.name} jest uszkodzona, przeliczam od nowa", flush=True)
                kopia.unlink(missing_ok=True)
        if not kopia.exists() or kopia.stat().st_mtime < plik.stat().st_mtime:
            print(f"   przeliczam HDR -> SDR (raz): {plik.name}", flush=True)
            tmp = plik.with_name(plik.stem + ".sdr.tmp.mp4")
            try:
                lut = lut_hdr(tr)
                # ścieżka względna: ffmpeg w folderze modele/ (bez kłopotów z "C:" w filtrach na Windows)
                # Rolka ma 1080x1920 i 30 kl./s, więc kopia nie potrzebuje 4K/60: krótszy bok do 1350 px (zapas na zbliżenia)
                # i maks. 30 kl./s. Przy nagraniach 4K60 to kilka razy szybciej.
                fr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate", "-of", "csv=p=0", str(plik)],
                                    capture_output=True, text=True).stdout.strip()
                try: kl = eval(fr, {"__builtins__": {}}) if fr else 30
                except Exception: kl = 30
                vf = ("scale=w='if(gt(iw,ih),-2,min(iw,1350))':h='if(gt(iw,ih),min(ih,1350),-2)':flags=bicubic,"
                      + ("fps=30," if kl > 31 else "") + f"lut3d=file={lut.name}")
                uruchom(["ffmpeg", "-v", "error", "-y", "-i", str(plik), "-map", "0:v:0", "-map", "0:a?", "-vf", vf,
                         "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                         "-c:a", "copy", str(tmp)], cwd=lut.parent)
                os.replace(tmp, kopia)  # dopiero cały plik dostaje nazwę .sdr.mp4
                wynik = kopia
            except SystemExit:
                tmp.unlink(missing_ok=True)
                print(f"Uwaga: nie udało się przeliczyć HDR dla {plik.name}, kolory mogą być wyblakłe", file=sys.stderr)
        else:
            wynik = kopia
    _hdr[plik] = wynik
    return wynik


def _probe(plik, pole):
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", f"stream={pole}", "-of", "csv=p=0", str(plik)],
                          capture_output=True, text=True).stdout.strip()


def kl_s(plik):
    try:
        a, b = (_probe(plik, "avg_frame_rate") + "/1").split("/")[:2]
        return float(a) / float(b or 1)
    except Exception:
        return 30.0


def fragment_natywny(plik, od, do):
    """Zwolnienie nagrania HDR 50/60 kl./s: pełna kopia SDR ma tylko 30 kl./s (szybciej się liczy), więc do zwolnienia
    robimy krótką kopię SDR samego fragmentu w pełnej płynności. Zwraca (plik, przesunięcie) albo None."""
    plik = pathlib.Path(plik)
    tr = _probe(plik, "color_transfer")
    if tr not in ("arib-std-b67", "smpte2084") or kl_s(plik) <= 31:
        return None
    a, b = max(0.0, od - 0.2), do + 0.2
    kat = plik.parent / ".fragmenty"; kat.mkdir(exist_ok=True)
    cel = kat / f"{plik.stem}_{a:.2f}_{b:.2f}.mp4"
    if not cel.exists() or cel.stat().st_mtime < plik.stat().st_mtime:
        print(f"   kopia do zwolnienia (60 kl./s, {b - a:.1f} s): {plik.name}", flush=True)
        lut = lut_hdr(tr); tmp = cel.with_suffix(".tmp.mp4")
        vf = "scale=w='if(gt(iw,ih),-2,min(iw,1350))':h='if(gt(iw,ih),min(ih,1350),-2)':flags=bicubic," + f"lut3d=file={lut.name}"
        uruchom(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(plik), "-map", "0:v:0", "-map", "0:a?", "-vf", vf,
                 "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                 "-c:a", "aac", str(tmp)], cwd=lut.parent)
        os.replace(tmp, cel)
    return cel, a


def poziomy(plik, od, do):
    """Automatyczne poziomy (styl Prezentacja): czerń ok. 4%, biel ok. 92%, jak we wzorach premium.
    Mierzymy 3 klatki fragmentu; rozciągamy jasność jednakowo dla R, G i B (bez przesunięcia barw), najwyżej 1,6x."""
    import numpy as np
    kl = []
    for t in (od + 0.1, (od + do) / 2, max(od, do - 0.1)):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(plik), "-frames:v", "1", "-vf", "scale=96:-2",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if r:
            kl.append(np.frombuffer(r, np.uint8).reshape(-1, 3) / 255.0)
    if not kl:
        return ""
    px = np.concatenate(kl)
    y = 0.2126 * px[:, 0] + 0.7152 * px[:, 1] + 0.0722 * px[:, 2]
    lo, hi = float(np.percentile(y, 2)), float(np.percentile(y, 98))
    if hi - lo < 0.15:
        return ""
    s = min(1.6, 0.88 / (hi - lo))
    if s <= 1.03 and lo <= 0.06:
        return ""
    imin = max(0.0, lo - 0.04 / s); imax = min(1.0, imin + 1 / s)
    if imax - imin < 0.3:
        return ""
    return f"colorlevels=rimin={imin:.3f}:gimin={imin:.3f}:bimin={imin:.3f}:rimax={imax:.3f}:gimax={imax:.3f}:bimax={imax:.3f},"


def twarz_box(plik, czasy):
    """Wspólny prostokąt twarzy [px w kadrze 1080x1920] z kilku chwil nagrania (MediaPipe Face Landmarker). None, gdy brak twarzy."""
    try:
        import numpy as np, mediapipe as mp
    except ImportError:
        return None
    tw = mp.tasks.vision.FaceLandmarker.create_from_options(mp.tasks.vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(SILNIK / "modele" / "face_landmarker.task")), num_faces=1))
    pudla = []
    for t in czasy:
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", str(plik), "-frames:v", "1", "-vf", "scale=540:960",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if len(r) < 540 * 960 * 3:
            continue
        w = tw.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.frombuffer(r[:540 * 960 * 3], np.uint8).reshape(960, 540, 3).copy()))
        if w.face_landmarks:
            pk = np.array([[q.x, q.y] for q in w.face_landmarks[0]])
            pudla.append([pk[:, 0].min() * 1080, pk[:, 1].min() * 1920, pk[:, 0].max() * 1080, pk[:, 1].max() * 1920])
    if not pudla:
        return None
    b = np.array(pudla)
    return float(b[:, 0].min()), float(b[:, 1].min()), float(b[:, 2].max()), float(b[:, 3].max())


SZER_KART_KRAG = 230  # krąg: 1,35x większe niż w pierwszej wersji
SZER_KART_3, SZER_KART_2 = 224, 250  # szerokość karty w rzędach (3 kolumny): ok. 2/3 i 3/4 szerokości ekranu, pokoje czytelne na telefonie


def przesun_kadr(mov, rzedy):
    """Karty w rzędach nad głową: robi im miejsce. Tryb elementu „kadr”: auto (domyślnie: tylko gdy głowa wchodzi pod siatkę),
    zsun (płynnie zsuwa kadr w dół, górę wypełnia rozmyta kopia ujęcia), pomniejsz (kadr maleje jak okno na dole), bez.
    Działa na obrazie bazowym przed maską, więc wycięcie postaci i warstwa „za” zgadzają się z nowym kadrem."""
    okna, tryb, D, S = [], None, 0, 1.0
    for e in rzedy:
        k = e.get("kadr", "auto")
        if k == "bez":
            continue
        rz = int(e.get("rzedy", 2)); w = e.get("szer") or (SZER_KART_3 if rz >= 3 else SZER_KART_2); h = round(w * 4 / 3)
        dol = (e.get("top") or 230) + rz * h + (rz - 1) * 22  # dolna krawędź siatki
        bx = twarz_box(mov, [e["od"] + 0.1, (e["od"] + e["do"]) / 2, e["do"] - 0.1])
        glowa = (bx[1] - 0.3 * (bx[3] - bx[1])) if bx else 600  # czubek głowy (twarz bez włosów + zapas)
        potrzeba = dol + 40 - glowa
        if k == "auto" and (potrzeba <= 0 or (rz < 3 and potrzeba < 0.6 * h)):
            continue  # 2 rzędy zostają za Tobą (głębia); kadr rusza się dopiero, gdy głowa zasłania większość dolnego rzędu
        if k == "zsun":
            tryb = tryb or "zsun"; D = max(D, min(0.35 * 1920, max(potrzeba, 160)))
        else:  # auto i pomniejsz: kadr maleje do dołu ekranu; broda (i napisy pod nią) przesuwa się mniej niż przy zsuwaniu
            tryb = "pomniejsz"; S = min(S, max(0.66, min(0.95, (1920 - (dol + 50)) / max(1.0, 1920 - glowa))))
        okna.append((max(0.0, e["od"] - 0.25), e["do"] + 0.15))
    if not okna:
        return None
    U = "+".join(f"clip((t-{a:.3f})/0.45,0,1)*clip(({b:.3f}-t)/0.45,0,1)" for a, b in okna)
    P = f"(({U})*({U})*(3-2*({U})))"
    tlo = "[0:v]split[a][b];[b]scale=270:480,gblur=sigma=10,scale=1080:1920,eq=brightness=-0.06[tl];"
    if tryb == "pomniejsz":
        # zmienny rozmiar klatki dopełniony przezroczystym pad do stałego 1080x1920: overlay w nowszym ffmpeg (Windows)
        # nie przelicza pozycji przy zmianie rozmiaru wejścia i okno uciekało w prawo
        graf = tlo + (f"[a]scale=w='trunc(1080*(1-{1 - S:.3f}*{P})/2)*2':h='trunc(1920*(1-{1 - S:.3f}*{P})/2)*2':eval=frame,format=yuva420p,"
                      f"pad=w=1080:h=1920:x='(ow-iw)/2':y='oh-ih':color=black@0:eval=frame[fg];"
                      f"[tl][fg]overlay=x=0:y=0,format=yuv420p[v]")
    else:
        graf = tlo + f"[tl][a]overlay=x=0:y='{D:.0f}*{P}':eval=frame,format=yuv420p[v]"
    tmp_mov = pathlib.Path(mov).with_name("baza_przes.mov")
    uruchom(["ffmpeg", "-y", "-v", "error", "-i", str(mov), "-filter_complex", graf, "-map", "[v]", "-map", "0:a",
             "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-c:a", "copy", str(tmp_mov)])
    os.replace(tmp_mov, mov)
    print(f"   miejsce na karty: {'pomniejszam kadr do ' + str(round(S * 100)) + '%' if tryb == 'pomniejsz' else 'zsuwam kadr o ' + str(round(D)) + ' px'}", flush=True)
    return {"okna": okna, "tryb": tryb, "D": D, "S": S}


def dlugosc(plik):
    return float(uruchom(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(plik)]).stdout)


def main():
    import time; START = time.time(); kiedy = lambda: f"[{time.time() - START:5.0f} s]"
    plik = pathlib.Path(sys.argv[1]).resolve()
    tylko_podglad = "--podglad" in sys.argv
    R = json.loads(plik.read_text(encoding="utf-8"))
    baza = plik.parent
    sciezka = lambda p: (baza / p).resolve()

    marka = json.loads((SILNIK / "marka" / "marka.json").read_text(encoding="utf-8"))
    marka.update(R.get("marka", {}))
    if marka.get("logo"):
        marka["logo"] = (SILNIK / "marka" / marka["logo"]).resolve().as_uri()

    wyjscie = sciezka(R.get("wyjscie", plik.stem + ".mp4"))
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="rolka_"))
    dzw = SILNIK / "dzwieki"
    if not (dzw / "swist.wav").exists():
        uruchom([sys.executable, str(SILNIK / "skrypty" / "dzwieki.py"), str(dzw)])

    # ---------- 1. Ujęcia i przejścia ----------
    ujecia = R["ujecia"]
    wej, fv, fa = [], [], []
    for i, u in enumerate(ujecia):
        src = sdr(sciezka(u["plik"]))
        od = u.get("od", 0); do = u.get("do", dlugosc(src))
        tempo = float(u.get("tempo", 1.0))
        if tempo < 1:
            fr = fragment_natywny(sciezka(u["plik"]), od, do)
            if fr:
                src, przes = fr; od -= przes; do -= przes
        # zwolnienie poniżej płynności źródła (np. 0,8x z 30 kl./s): klatki pośrednie mieszane zamiast powtarzanych
        fps_f = f"framerate=fps={FPS},settb=1/{FPS}" if tempo < 1 and kl_s(src) * tempo < FPS - 1 else f"fps={FPS}"
        lv = poziomy(src, od, do) if (R.get("obraz") or {}).get("poziomy") == "auto" else ""
        nkl_u = max(2, round((do - od) / tempo * FPS))  # długość w pełnych klatkach, żeby przejścia nie dryfowały
        u["_d"] = nkl_u / FPS
        z0 = float(u.get("zoom", 1.0)); z1 = float(u.get("zoom_do", z0)); cx, cy = u.get("srodek", [0.5, 0.4])
        wej += ["-ss", f"{od:.3f}", "-t", f"{do - od:.3f}", "-i", str(src)]  # szybkie przewinięcie zamiast dekodowania od początku
        v = (f"[{i}:v]trim=0:{do - od:.3f},setpts=(PTS-STARTPTS)/{tempo},{lv}scale=1080:1920:force_original_aspect_ratio=increase,"
             f"crop=1080:1920,{fps_f},tpad=stop_mode=clone:stop=3,trim=end_frame={nkl_u},setpts=PTS-STARTPTS,setsar=1")
        if z0 == z1 and z0 != 1.0:  # stałe przybliżenie (jump cut / punch-in)
            v += (f",crop=w={1080 / z0:.1f}:h={1920 / z0:.1f}:x='max(0,min(iw-ow,{cx}*iw-ow/2))':y='max(0,min(ih-oh,{cy}*ih-oh/2))',"
                  f"scale=1080:1920:flags=lanczos")
        elif z0 != z1:  # płynny najazd / odjazd (2x nadpróbkowanie przeciw drganiom)
            nkl = max(1, round(u["_d"] * FPS) - 1)
            v += (f",scale=2160:3840:flags=bicubic,zoompan=z='{z0}+({z1}-{z0})*on/{nkl}':"
                  f"x='max(0,min(iw-iw/zoom,{cx}*iw-iw/zoom/2))':y='max(0,min(ih-ih/zoom,{cy}*ih-ih/zoom/2))':d=1:s=1080x1920:fps={FPS}")
        if u.get("stopklatka"):  # zatrzymanie ostatniej klatki na końcu ujęcia (pod planszę końcową)
            sk = round(u["stopklatka"] * FPS)
            v += f",tpad=stop_mode=clone:stop={sk}"
            u["_d"] += sk / FPS
        fv.append(v + f",format=yuv420p[v{i}]")
        if ma_dzwiek(src):
            fa.append(f"[{i}:a]atrim=0:{do - od:.3f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo"
                      + (f",atempo={tempo}" if tempo != 1.0 else "") + (f",apad=pad_dur={u['stopklatka']}" if u.get("stopklatka") else "") + f",apad=pad_dur=0.2,atrim=0:{u['_d']:.4f}[ua{i}]")
        else:
            fa.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{u['_d']}[ua{i}]")

    domyslny = R.get("przejscie", "karta")
    T0 = R.get("czas_przejscia", 0.35)
    poczatki, przejscia, starty = [0.0], [], [0.0]
    L, ostv, osta = ujecia[0]["_d"], "v0", "ua0"
    for k in range(1, len(ujecia)):
        nazwa = ujecia[k].get("przejscie", domyslny)
        T = 1 / FPS if nazwa == "ciecie" else round(ujecia[k].get("czas_przejscia", T0) * FPS) / FPS
        off = L - T
        fv.append(f"[{ostv}][v{k}]xfade=transition={PRZEJSCIA[nazwa]}:duration={T:.3f}:offset={off:.3f}[x{k}]")
        fa.append(f"[{osta}][ua{k}]acrossfade=d={max(T, 0.02):.3f}[xa{k}]")
        ostv, osta = f"x{k}", f"xa{k}"
        poczatki.append(off + T / 2); starty.append(off)
        if nazwa != "ciecie":
            przejscia.append(off)
        L = L + ujecia[k]["_d"] - T
    if R.get("max_czas"):
        L = min(L, R["max_czas"])
    print(f"Ujęć: {len(ujecia)}, długość rolki: {L:.2f} s")

    # Czasy elementów mogą odwoływać się do ujęć: "u3+0.4" = 0,4 s po wejściu 3. ujęcia, "koniec-2" itd.
    # Czas źródłowy -> czas w rolce (dla montażu z jednego nagrania pociętego na kawałki)
    def ze_zrodla(t):
        for k, u in enumerate(ujecia):
            od = u.get("od", 0)
            if od - 1e-3 <= t <= od + u["_d"] * float(u.get("tempo", 1.0)) + 1e-3:
                return starty[k] + (t - od) / float(u.get("tempo", 1.0))
        return None

    def czas(v):
        if isinstance(v, (int, float)): return float(v)
        mz = re.fullmatch(r"\s*z([\d.]+)\s*([+-]\s*[\d.]+)?\s*", str(v))
        if mz:  # "z47.5" = chwila 47,5 s nagrania źródłowego
            t = ze_zrodla(float(mz.group(1)))
            if t is None:  # chwila w wyciętym fragmencie: przesuń na najbliższy zachowany moment (np. po poprawce od AI)
                t_src = float(mz.group(1)); best = None
                for k, u in enumerate(ujecia):
                    od, tp = u.get("od", 0), float(u.get("tempo", 1.0)); do = od + u["_d"] * tp
                    for zr, wr in ((od, starty[k]), (do, starty[k] + u["_d"])):
                        if best is None or abs(zr - t_src) < best[0]: best = (abs(zr - t_src), wr, zr)
                if best is None: raise SystemExit(f"Czas {v} wypada w wyciętym fragmencie")
                print(f"Uwaga: czas {v} wypada w wyciętym fragmencie, przesuwam na z{best[2]:.2f}")
                t = best[1]
            return t + (float(mz.group(2).replace(" ", "")) if mz.group(2) else 0)
        m = re.fullmatch(r"\s*(u(\d+)|koniec)\s*([+-]\s*[\d.]+)?\s*", str(v))
        if not m: raise SystemExit(f"Nieczytelny czas: {v}")
        b = L if m.group(1) == "koniec" else poczatki[int(m.group(2)) - 1]
        return b + (float(m.group(3).replace(" ", "")) if m.group(3) else 0)

    def emoji_lottie(nazwa):  # "emoji": "ogien" -> animacja Lottie (Noto Animated Emoji, CC BY 4.0), z pamięcią w szablony/animacje
        kod = EMOJI.get(nazwa, nazwa)
        f = SILNIK / "szablony" / "animacje" / f"{kod}.json"
        if not f.exists():
            try:
                import urllib.request
                f.parent.mkdir(exist_ok=True)
                with urllib.request.urlopen(f"https://fonts.gstatic.com/s/e/notoemoji/latest/{kod}/lottie.json", timeout=30) as r:
                    f.write_bytes(r.read())
            except Exception as ex:
                print(f"Uwaga: nie mam animacji emoji „{nazwa}” ({ex}), zostaje zwykła ikona", file=sys.stderr)
                return None
        return json.loads(f.read_text(encoding="utf-8"))

    def wstaw_ikony(o):  # "ikona": "trash-2" -> treść SVG (ikony Lucide, licencja ISC, w szablony/ikony)
        if isinstance(o, dict):
            if o.get("ikona"):
                f = SILNIK / "szablony" / "ikony" / f"{o['ikona']}.svg"
                if not f.exists():
                    print(f"Uwaga: brak ikony {o['ikona']} w szablony/ikony, używam circle-check", file=sys.stderr)
                    f = SILNIK / "szablony" / "ikony" / "circle-check.svg"
                o["ikona_svg"] = re.sub(r"<!--.*?-->", "", f.read_text(encoding="utf-8")).replace('class="lucide', 'class="ik lucide')
            if o.get("emoji"):
                o["lottie"] = emoji_lottie(o["emoji"])
            for v in o.values(): wstaw_ikony(v)
        elif isinstance(o, list):
            for v in o: wstaw_ikony(v)

    # Grafiki bez ustalonej pozycji krążą po miejscach nad głową, nigdy dwa razy z rzędu w tym samym (styl rolki "kamera").
    def czas_lub_0(v):
        try: return czas(v)
        except (SystemExit, Exception): return 0.0
    KOLEJ = ["gora_lewo", "gora_prawo", "gora_srodek"]
    ostatnie, k_m = None, 0
    for e in sorted((e for e in R.get("elementy", []) if e.get("typ") in ("naklejka", "karta_info", "emoji", "przelaczniki", "karta_licznik")),
                    key=lambda e: czas_lub_0(e.get("od", 0))):
        if e.get("miejsce") or e.get("x") is not None or e.get("top") is not None or R.get("typ") == "spacer":
            ostatnie = e.get("miejsce"); continue
        while KOLEJ[k_m % 3] == ostatnie: k_m += 1
        e["miejsce"] = ostatnie = KOLEJ[k_m % 3]; k_m += 1

    # Orbita: z każdego klipu karty wycinamy raz krótką pętlę małych klatek (12 kl./s, 180x320), strona tylko je przełącza.
    # W rolce z osobą orbita idzie dwiema warstwami: tylna połowa za postacią (maska), przednia przed nią.
    lista_el = []
    for j, e in enumerate(R.get("elementy", [])):
        if e.get("typ") != "orbita":
            lista_el.append(e); continue
        e = dict(e); karty = []
        for k_, k in enumerate(e.get("karty", [])):
            k = dict(k)
            if k.get("plik"):
                kat_k = tmp / "orbita" / f"{j}_{k_}"; kat_k.mkdir(parents=True, exist_ok=True)
                uruchom(["ffmpeg", "-v", "error", "-y", "-ss", f"{float(k.get('od', 0.5)):.2f}", "-t", f"{float(k.get('dlugosc', 1.5)):.2f}",
                         "-i", str(sdr(sciezka(k["plik"]))), "-vf", "fps=12,scale=270:480:force_original_aspect_ratio=increase,crop=270:480" if e.get("uklad") == "rzedy" else "fps=12,scale=270:480:force_original_aspect_ratio=increase,crop=270:480",
                         "-q:v", "4", str(kat_k / "f%02d.jpg")])
                k["klatki"] = [f.as_uri() for f in sorted(kat_k.glob("f*.jpg"))]
            elif k.get("obraz"):
                k["obraz"] = sciezka(k["obraz"]).as_uri()
            if k.get("klatki") or k.get("obraz"):
                karty.append(k)
        if not karty:
            continue
        e["karty"] = karty
        if R.get("typ") == "spacer" or e.get("warstwa") == "przod":
            lista_el.append(e)
        elif e.get("uklad") == "rzedy":  # rzędy nad głową: cała ściana kart za postacią
            lista_el.append(dict(e, warstwa="za"))
        else:
            lista_el += [dict(e, warstwa="za", polowa="tyl"), dict(e, polowa="przod")]

    elementy = []
    for e in lista_el:
        wstaw_ikony(e)
        e = dict(e); e["od"] = czas(e.get("od", 0)); e["do"] = czas(e.get("do", "koniec"))
        if isinstance(e.get("punkty"), list):  # czasy pojedynczych punktów listy też mogą być "z47.5" / "u3+0.2"
            e["punkty"] = [dict(pk, od=czas(pk["od"])) if isinstance(pk, dict) and "od" in pk else pk for pk in e["punkty"]]
        elementy.append(e)

    # ---------- 2. Dźwięk ----------
    D = R.get("dzwiek", {})
    n = len(ujecia)
    miks = []
    czysc = ",highpass=f=80,afftdn=nf=-25,acompressor=threshold=-20dB:ratio=3:attack=5:release=120:makeup=2" if D.get("czyszczenie") else ""
    fa.append(f"[{osta}]volume={D.get('glosnosc_ujec', 1.0)}{czysc}[orig]"); miks.append("orig")
    lektor = None
    if D.get("muzyka"):
        wej += ["-i", str(sciezka(D["muzyka"]))]; im = n; n += 1
        fa.append(f"[{im}:a]atrim=start={D.get('muzyka_od', 0)},asetpts=PTS-STARTPTS,aresample=48000,"
                  f"aformat=channel_layouts=stereo,volume={D.get('glosnosc_muzyki', 0.3)}[muz]")
    if D.get("lektor"):
        wej += ["-i", str(sciezka(D["lektor"]))]; il = n; n += 1
        ms = int(D.get("lektor_start", 0.3) * 1000)
        fa.append(f"[{il}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms},volume={D.get('glosnosc_lektora', 1.0)}" + (",asplit=2[lek][lekSC]" if D.get("muzyka") else "[lek]"))
        lektor = "lek"
    if D.get("muzyka"):
        if lektor:
            fa.append("[muz][lekSC]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350[muzd]"); miks.append("muzd")
        else:
            miks.append("muz")
    if lektor: miks.append(lektor)
    if D.get("efekty", True):
        for j, t in enumerate(przejscia):
            wej += ["-i", str(dzw / "swist.wav")]
            ms = int(max(0, t - 0.1) * 1000)
            fa.append(f"[{n}:a]aresample=48000,adelay={ms}|{ms},volume={D.get('glosnosc_efektow', 0.35)}[sw{j}]"); miks.append(f"sw{j}"); n += 1
        for j, e in enumerate(x for x in elementy if x["typ"] in ("cena", "slowo") and x.get("uderzenie", True)):
            wej += ["-i", str(dzw / "uderzenie.wav")]
            ms = int(e["od"] * 1000)
            fa.append(f"[{n}:a]aresample=48000,adelay={ms}|{ms},volume={D.get('glosnosc_efektow', 0.35) * 1.6}[ud{j}]"); miks.append(f"ud{j}"); n += 1
    fa.append("".join(f"[{m}]" for m in miks) + f"amix=inputs={len(miks)}:normalize=0:duration=longest,"
              f"loudnorm=I=-14:TP=-1.5:LRA=11,atrim=0:{L:.3f},afade=t=in:d=0.05,afade=t=out:st={L - 0.7:.3f}:d=0.7,aresample=48000[aout]")
    # Korekcja koloru całości
    K = dict(R.get("kolor") or {})
    O = R.get("obraz") or {}  # wygląd obrazu wybierany przy każdej rolce: kontrast, ostrość, rozmycie tła
    if O.get("kontrast") == "mocny":  # głębsze czernie i soczystsze kolory, bez przepalania świateł
        K["kontrast"] = round(K.get("kontrast", 1.0) * 1.1, 3); K["nasycenie"] = round(K.get("nasycenie", 1.0) * 1.08, 3)
        K["dodatkowe"] = ",".join(x for x in (K.get("dodatkowe"), "curves=all='0/0 0.12/0.09 0.5/0.5 0.88/0.91 1/1'") if x)
    if O.get("ostrosc") in ("ostrzej", "mocno"):  # wyostrzenie tylko jasności (bez kolorowych obwódek)
        sila = 0.9 if O["ostrosc"] == "mocno" else 0.55
        K["dodatkowe"] = ",".join(x for x in (K.get("dodatkowe"), f"unsharp=5:5:{sila}:5:5:0") if x)
    if K:
        fv.append(f"[{ostv}]eq=contrast={K.get('kontrast', 1.0)}:saturation={K.get('nasycenie', 1.0)}:brightness={K.get('jasnosc', 0.0)}:gamma={K.get('gamma', 1.0)}"
                  + (f",colortemperature=temperature={K['temperatura']}" if K.get("temperatura") else "")
                  + (f",lutyuv=u='val-{K['cieplo']}':v='val+{K['cieplo']}'" if K.get("cieplo") else "")  # ocieplenie w YUV (szybkie)
                  + (f",vibrance=intensity={K['vibrance']}" if K.get("vibrance") else "") + (f",{K['dodatkowe']}" if K.get("dodatkowe") else "") + "[kol]")
        ostv = "kol"
    # Wstawki wideo (b-roll) na pełny ekran albo w okienku, dźwięk zostaje z głównego nagrania
    za_toba = [w for w in R.get("wstawki", []) if w.get("tryb") == "za_toba"]
    for j, w in enumerate(w for w in R.get("wstawki", []) if w.get("tryb") != "za_toba"):
        wej += ["-i", str(sdr(sciezka(w["plik"])))]
        a_, b_ = czas(w["od"]), czas(w["do"])
        tryb = w.get("tryb", "pelny")
        if tryb == "okno":
            sz = w.get("szerokosc", 760); wy = round(sz * 5 / 4)
            geom = (f"scale={sz}:{wy}:force_original_aspect_ratio=increase,crop={sz}:{wy},pad={sz + 16}:{wy + 16}:8:8:color={marka.get('kolor_akcent', '#C8A46A')}")
            pos = f"x={w.get('x', 160)}:y='{w.get('y', 330)}+40*max(0,1-(t-{a_})/0.3)'"
        else:
            geom = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"; pos = "x=0:y=0"
        fv.append(f"[{n}:v]trim=start={w.get('zrodlo_od', 0)}:duration={b_ - a_:.3f},setpts=PTS-STARTPTS+{a_:.3f}/TB,fps={FPS},{geom},"
                  f"format=yuva420p,fade=t=in:st={a_:.3f}:d=0.2:alpha=1,fade=t=out:st={b_ - 0.2:.3f}:d=0.2:alpha=1[ws{j}];"
                  f"[{ostv}][ws{j}]overlay={pos}:eof_action=pass:enable='between(t,{a_:.3f},{b_:.3f})'[wv{j}]")
        ostv = f"wv{j}"; n += 1
        if w.get("swist", True) and D.get("efekty", True):
            wej += ["-i", str(dzw / "swist.wav")]; ms = int(max(0, a_ - 0.1) * 1000)
            fa.insert(-1, f"[{n}:a]aresample=48000,adelay={ms}|{ms},volume={D.get('glosnosc_efektow', 0.35)}[wsw{j}]"); n += 1
            fa[-1] = fa[-1].replace("amix=inputs=", f"[wsw{j}]amix=inputs=", 1)
            fa[-1] = re.sub(r"amix=inputs=(\d+)", lambda m: f"amix=inputs={int(m.group(1)) + 1}", fa[-1], count=1)
    fv.append(f"[{ostv}]trim=0:{L:.3f},setpts=PTS-STARTPTS[vout]")

    # ---------- 3. Napisy i oś czasu nakładek ----------
    napisy = []
    N = R.get("napisy")
    if N:
        przes = N.get("przesuniecie", D.get("lektor_start", 0.3) if D.get("lektor") else 0)
        popr = N.get("poprawki", {})
        for w in json.loads(sciezka(N["plik"]).read_text(encoding="utf-8")):
            slowo = popr.get(w["slowo"], w["slowo"])
            if N.get("ze_zrodla"):  # słowa z transkrypcji surowego nagrania: przelicz na czas rolki, wycięte pomiń
                a_, b_ = ze_zrodla(w["od"]), ze_zrodla(w["do"])
                if a_ is None: continue
                napisy.append({"slowo": slowo, "od": a_, "do": b_ if b_ is not None else a_ + 0.25})
            else:
                napisy.append({"slowo": slowo, "od": w["od"] + przes, "do": w["do"] + przes})
    styl_n = R.get("styl_napisow", {})
    za = [e for e in elementy if e.get("warstwa") == "za"]
    elementy_html = [e for e in elementy if e["typ"] != "pasek_postepu"]
    os_czasu = {"fps": FPS, "czas": L, "marka": marka, "elementy": [e for e in elementy_html if e.get("warstwa") != "za"],
                "napisy": napisy if styl_n.get("warstwa") != "za" else [], "styl_napisow": styl_n, "podglad_strefy": R.get("podglad_strefy", False)}
    (tmp / "os.json").write_text(json.dumps(os_czasu, ensure_ascii=False, indent=1), encoding="utf-8")
    rozmycie = {"lekko": 7, "mocno": 16}.get(O.get("tlo"), 0)  # siła rozmycia tła (sigma w pikselach przy 1080 px)
    potrzebna_maska = bool(za or za_toba or styl_n.get("warstwa") == "za" or rozmycie)
    if potrzebna_maska:  # warstwa „za Tobą”: grafiki/napisy wchodzą między tło a osobę
        os_za = dict(os_czasu, elementy=za, napisy=napisy if styl_n.get("warstwa") == "za" else [])
        (tmp / "os_za.json").write_text(json.dumps(os_za, ensure_ascii=False, indent=1), encoding="utf-8")
    if "--os" in sys.argv:  # tylko oś czasu (dla aplikacji Studio rolek), bez renderu
        cel = pathlib.Path(sys.argv[sys.argv.index("--os") + 1]).resolve()
        wynik = dict(os_czasu, elementy=elementy, napisy=napisy,
                     ujecia=[{"start": round(starty[k], 4), "dlugosc": round(u["_d"], 4), "od": u.get("od", 0), "do": u.get("do"),
                              "zoom": u.get("zoom", 1.0), "zoom_do": u.get("zoom_do", u.get("zoom", 1.0)), "plik": str(sciezka(u["plik"])),
                              "przejscie": u.get("przejscie", "" if k == 0 else domyslny)} for k, u in enumerate(ujecia)],
                     wstawki=[dict(w, od=czas(w["od"]), do=czas(w["do"])) for w in R.get("wstawki", [])])
        cel.write_text(json.dumps(wynik, ensure_ascii=False, indent=1), encoding="utf-8")
        print("Oś czasu:", cel)
        return
    node = shutil.which("node") or "node"
    render = SILNIK / "skrypty" / "render_nakladki.mjs"

    if tylko_podglad:
        chwile = R.get("kadry_kontrolne") or [round(e["od"] + 1.2, 2) for e in elementy if e["typ"] != "winieta" and e["typ"] != "znak"]
        kat = wyjscie.with_name(wyjscie.stem + "_podglad")
        uruchom([node, str(render), str(tmp / "os.json"), str(kat), "--podglad", ",".join(map(str, chwile))], cwd=SILNIK)
        print("Podgląd nakładek:", kat)
        return

    print("1/4 ujęcia, przejścia i dźwięk...", kiedy(), flush=True)
    if os.environ.get("GRAF_DO"): pathlib.Path(os.environ["GRAF_DO"]).write_text(json.dumps(wej + ["-filter_complex", ";".join(fv + fa)]), encoding="utf-8")
    baza_mp4 = tmp / "baza.mp4"
    uruchom(["ffmpeg", "-y", "-v", "error", *wej, "-filter_complex", ";".join(fv + fa), "-map", "[vout]", "-map", "[aout]",
             "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-c:a", "pcm_s16le", str(baza_mp4.with_suffix(".mov"))], cwd=SILNIK / "modele")
    rzedy = [e for e in elementy if e["typ"] == "orbita" and e.get("uklad") == "rzedy" and e.get("warstwa") == "za" and R.get("typ") != "spacer"]
    if rzedy and (pk := przesun_kadr(baza_mp4.with_suffix(".mov"), rzedy)):
        # napisy pod brodą jadą razem z kadrem, żeby nie weszły na twarz
        top_n = (R.get("styl_napisow") or {}).get("top", 1060)
        dy = pk["D"] if pk["tryb"] == "zsun" else (1920 - top_n - 60) * (1 - pk["S"])
        for plik_os in (tmp / "os.json", tmp / "os_za.json"):
            if plik_os.exists():
                o_ = json.loads(plik_os.read_text(encoding="utf-8"))
                o_["styl_napisow"] = dict(o_.get("styl_napisow") or {}, przesuniecia=[{"od": a, "do": b, "dy": round(dy)} for a, b in pk["okna"]])
                for e2 in o_.get("elementy", []):  # pasek CTA na dole chowa się, gdy zsunięta twarz wchodzi na jego wysokość
                    if e2.get("typ") == "baner_cta":
                        e2["ukryj"] = [[a, b] for a, b in pk["okna"]]
                plik_os.write_text(json.dumps(o_, ensure_ascii=False, indent=1), encoding="utf-8")
    orb = [e for e in elementy if e["typ"] == "orbita" and e.get("y") is None and e.get("uklad") != "rzedy" and R.get("typ") != "spacer"]
    if orb:  # orbita wokół głowy: pozycja twarzy z gotowego obrazu, żeby karty z przodu szły pod brodą, nigdy przez twarz
        bx = twarz_box(baza_mp4.with_suffix(".mov"), [t for e in orb for t in (e["od"] + 0.2, (e["od"] + e["do"]) / 2, e["do"] - 0.2)])
        if bx:
            fx0, fy0, fx1, fy1 = bx
            for e in orb:
                # Krąg na wysokości głowy (test 22.12: pod brodą wchodził na napisy i pasek CTA). Lekko pochylony,
                # cały nad napisami; z przodu karta znika, zanim wejdzie na twarz (strona dostaje ramkę twarzy).
                w_ = e.get("szer", SZER_KART_KRAG); h_ = w_ * 16 / 9
                top_n = (R.get("styl_napisow") or {}).get("top", 1060) if R.get("napisy") else 1400
                cy = (fy0 + fy1) / 2 - 0.15 * (fy1 - fy0)
                B = max(40, min(140, top_n - 30 - h_ * 0.53 - cy, cy - h_ * 0.5 - 230))
                # tył kręgu wyżej, nad czubkiem głowy, żeby karty z tyłu było widać (test 22.12: chowały się za głową)
                tyl_y = max(230 + h_ * 0.5, fy0 - 0.35 * (fy1 - fy0) - h_ * 0.25)
                e.update(x=round((fx0 + fx1) / 2), y=round(cy), pochylenie=round(B), pochylenie_tyl=round(max(B, cy - tyl_y)), szer=w_,
                         promien=round(max(380, min(470, (fx1 - fx0) / 2 + w_ * 0.6 + 80))), twarz=[round(v) for v in bx])
            for plik_os in (tmp / "os.json", tmp / "os_za.json"):
                if plik_os.exists():
                    o_ = json.loads(plik_os.read_text(encoding="utf-8"))
                    for e2 in o_.get("elementy", []):
                        if e2.get("typ") == "orbita":
                            src_ = next((e for e in orb if e.get("_id") == e2.get("_id") and e["od"] == e2["od"]), orb[0])
                            e2.update({k: src_[k] for k in ("x", "y", "pochylenie", "pochylenie_tyl", "promien", "szer", "twarz")})
                    plik_os.write_text(json.dumps(o_, ensure_ascii=False, indent=1), encoding="utf-8")
    print("2/4 render nakładek HTML...", kiedy(), flush=True)
    subprocess.run([node, str(render), str(tmp / "os.json"), str(tmp / "kl")], check=True, cwd=SILNIK)
    baza_mov = str(baza_mp4.with_suffix(".mov"))
    wej3 = ["-i", baza_mov, "-framerate", str(FPS), "-i", str(tmp / "kl" / "k%05d.png")]
    graf = []
    if potrzebna_maska:
        print("   wycinanie tła (maska osoby)...", kiedy(), flush=True)
        # Gdy za Tobą stoją tylko krótkie plansze (np. tytuł na start), maskę liczymy wyłącznie w ich oknach czasu:
        # poza nimi warstwa „za” jest pusta, więc maska nie jest potrzebna. Kilka razy szybciej niż cała rolka.
        env_m = dict(os.environ)
        if za and not za_toba and styl_n.get("warstwa") != "za" and not rozmycie:
            env_m["MASKA_OKNA"] = ",".join(f"{max(0, e['od'] - 0.15):.3f}-{e['do'] + 0.15:.3f}" for e in za)
        uruchom([sys.executable, str(SILNIK / "skrypty" / "maska.py"), baza_mov, str(tmp / "maska.mkv")], env=env_m)
        wej3 += ["-i", str(tmp / "maska.mkv")]; nx = 3
        tlo = "0:v"
        if rozmycie:  # tło rozmyte jak z jasnego obiektywu; Ty zostajesz ostry (warstwa osoby z maski idzie na wierzch)
            # Wstawki na pełny ekran i w okienku (b-roll) zostają ostre: tam nie ma osoby do odcięcia.
            okna_b = [(czas(w["od"]), czas(w["do"])) for w in R.get("wstawki", []) if w.get("tryb") != "za_toba"]
            wyl = "+".join(f"between(t,{a_:.3f},{b_:.3f})" for a_, b_ in okna_b)
            graf.append(f"[0:v]split[ost][dor];[dor]gblur=sigma={rozmycie}:steps=2[roz];"
                        f"[ost][roz]overlay=0:0" + (f":enable='not({wyl})'" if wyl else "") + "[tlr]")
            tlo = "tlr"
        for j, w in enumerate(za_toba):  # ujęcie mieszkania zamiast tła za Tobą
            wej3 += ["-i", str(sdr(sciezka(w["plik"])))]
            a_, b_ = czas(w["od"]), czas(w["do"])
            graf.append(f"[{nx}:v]trim=start={w.get('zrodlo_od', 0)}:duration={b_ - a_:.3f},setpts=PTS-STARTPTS+{a_:.3f}/TB,"
                        f"fps={FPS},scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,format=yuva420p,"
                        f"fade=t=in:st={a_:.3f}:d=0.25:alpha=1,fade=t=out:st={b_ - 0.25:.3f}:d=0.25:alpha=1[zt{j}];"
                        f"[{tlo}][zt{j}]overlay=eof_action=pass:enable='between(t,{a_:.3f},{b_:.3f})'[tl{j}]")
            tlo = f"tl{j}"; nx += 1
        if za or styl_n.get("warstwa") == "za":
            subprocess.run([node, str(render), str(tmp / "os_za.json"), str(tmp / "kl_za")], check=True, cwd=SILNIK)
            wej3 += ["-framerate", str(FPS), "-i", str(tmp / "kl_za" / "k%05d.png")]
            graf.append(f"[{tlo}][{nx}:v]overlay=0:0:shortest=1:format=auto[tz]"); tlo = "tz"; nx += 1
        graf.append(f"[2:v]format=gray[msk];[0:v][msk]alphamerge[osoba];[{tlo}][osoba]overlay=0:0:format=auto[kmp]")
        baza_v = "kmp"
    else:
        baza_v = "0:v"
    if any(e["typ"] == "pasek_postepu" for e in elementy):  # pasek postępu rysuje ffmpeg (szybciej niż HTML na każdej klatce)
        # Wypełnienie to wąski kolorowy pasek wsuwany z lewej (overlay z eval=frame). drawbox nie ma zmiennej czasu:
        # jego „t” to grubość, więc w='iw*t/L' nowsze ffmpeg (9.x) odrzucają.
        ak = marka.get("kolor_akcent", "#C8A46A").lstrip("#")
        graf.append(f"[{baza_v}][1:v]overlay=0:0:shortest=1:format=auto,drawbox=x=0:y=0:w=iw:h=12:color=white@0.18:t=fill[pb]")
        graf.append(f"color=c=0x{ak}:s=1080x12:r={FPS}[pc]")
        graf.append(f"[pb][pc]overlay=x='-w+W*t/{L:.3f}':y=0:eval=frame:shortest=1,format=yuv420p[v]")
    else:
        graf.append(f"[{baza_v}][1:v]overlay=0:0:shortest=1:format=auto,format=yuv420p[v]")
    print("3/4 składanie i eksport...", kiedy(), flush=True)
    uruchom(["ffmpeg", "-y", "-v", "error", *wej3,
             "-filter_complex", ";".join(graf), "-map", "[v]", "-map", "0:a",
             "-c:v", "libx264", "-crf", "18", "-preset", os.environ.get("PRESET", "fast"), "-profile:v", "high", "-c:a", "aac", "-b:a", "192k",
             "-movflags", "+faststart", str(wyjscie)], cwd=SILNIK / "modele")
    # korekta głośności do -14 LUFS (loudnorm w jednym przebiegu potrafi chybić o 1-2 dB)
    log = uruchom(["ffmpeg", "-i", str(wyjscie), "-af", "ebur128", "-f", "null", "-"]).stderr
    I = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", log)[-1])
    if abs(I + 14) > 0.4:
        popr = wyjscie.with_name(wyjscie.stem + "_tmp.mp4")
        uruchom(["ffmpeg", "-y", "-v", "error", "-i", str(wyjscie), "-c:v", "copy", "-af", f"volume={-14 - I:.2f}dB,alimiter=limit=0.89:level=disabled",
                 "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(popr)])
        popr.replace(wyjscie)
    print("4/4 arkusz kontrolny...", kiedy(), flush=True)
    rzedy = int(L // 6) + 1
    uruchom(["ffmpeg", "-y", "-v", "error", "-i", str(wyjscie), "-vf", f"fps=1,scale=270:480,tile=6x{rzedy}", "-frames:v", "1",
             str(wyjscie.with_name(wyjscie.stem + "_kontrola.jpg"))])
    if not os.environ.get("ZOSTAW_TMP"): shutil.rmtree(tmp, ignore_errors=True)
    print("Gotowe:", wyjscie, f"({L:.1f} s)")


if __name__ == "__main__":
    main()
