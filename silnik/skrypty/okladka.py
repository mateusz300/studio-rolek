"""Okładki rolki: 3 warianty JPG 1080x1920 z najlepszych kadrów nagrania.
Użycie: python skrypty/okladka.py <rolka.json> <folder_wyjsciowy> --tytul "Tytuł z *akcentem*" [--nadtytul "mała kursywa"]
        [--czasy 3.2,10.5,22]   (własne chwile rolki zamiast automatycznego wyboru)

1. Przegląda ujęcia rolki (co 0,4 s) i ocenia klatki: ostrość twarzy, otwarte oczy, lekki uśmiech,
   usta nie w połowie słowa, twarz w środkowej strefie 3:4. Bez twarzy (spacer) liczy się sama ostrość.
2. Bierze 3 najlepsze kadry odległe od siebie o co najmniej 2 s.
3. Każdy kadr dostaje inny układ tytułu: „nad” (nad głową), „za” (za Tobą, głowa zasłania dół liter), „dol” (pod brodą).
   Tytuł nigdy nie wchodzi na twarz i zawsze mieści się w strefie 3:4, którą Instagram pokazuje na siatce profilu.
Wynik: okladka_1..3.jpg, profil_1..3.jpg (przycięcie 3:4 jak na siatce), okladki.json."""
import argparse, json, pathlib, subprocess, sys, shutil
import numpy as np
import cv2
import mediapipe as mp

SILNIK = pathlib.Path(__file__).resolve().parent.parent
MODELE = SILNIK / "modele"
W, H = 1080, 1920
STREFA = (240, 1680)  # widoczne na siatce profilu (3:4 ze środka kadru 9:16)
w2, h2 = 540, 960     # rozdzielczość oceny


def args():
    p = argparse.ArgumentParser()
    p.add_argument("rolka"); p.add_argument("wyjscie")
    p.add_argument("--tytul", default=""); p.add_argument("--nadtytul", default="")
    p.add_argument("--czasy", default="")
    p.add_argument("--ile", type=int, default=3)
    return p.parse_args()


def plik_zrodla(baza, p):
    f = pathlib.Path(p)
    f = f if f.is_absolute() else (baza / f)
    s = f.with_name(f.stem + ".sdr.mp4")  # kopia SDR (z HDR) ma poprawne kolory
    return s if s.exists() else f


def filtr_wygladu(R):
    """Ten sam wygląd co w renderze: korekta koloru + kontrast/ostrość wybrane przy rolce."""
    K = dict(R.get("kolor") or {}); O = R.get("obraz") or {}
    f = [f"eq=contrast={K.get('kontrast', 1.0) * (1.1 if O.get('kontrast') == 'mocny' else 1)}"
         f":saturation={K.get('nasycenie', 1.0) * (1.08 if O.get('kontrast') == 'mocny' else 1)}"
         f":brightness={K.get('jasnosc', 0.0)}:gamma={K.get('gamma', 1.0)}"]
    if K.get("dodatkowe"): f.append(K["dodatkowe"])
    if O.get("kontrast") == "mocny": f.append("curves=all='0/0 0.12/0.09 0.5/0.5 0.88/0.91 1/1'")
    f.append("unsharp=5:5:%s:5:5:0" % (0.9 if O.get("ostrosc") == "mocno" else 0.55 if O.get("ostrosc") == "ostrzej" else 0.35))
    return ",".join(f)


def kadruj(u, w, h):
    """Kadr 9:16 jak w rolce (zoom i środek ujęcia)."""
    z = max(1.0, float(u.get("zoom", 1.0))); sx, sy = (u.get("srodek") or [0.5, 0.5])
    f = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    if z > 1.001:
        cw, ch = int(w / z) // 2 * 2, int(h / z) // 2 * 2
        f += f",crop={cw}:{ch}:'min(max(0,{sx}*iw-{cw}/2),iw-{cw})':'min(max(0,{sy}*ih-{ch}/2),ih-{ch})',scale={w}:{h}"
    return f


def main():
    a = args()
    rp = pathlib.Path(a.rolka).resolve(); baza = rp.parent
    R = json.loads(rp.read_text(encoding="utf-8"))
    wyj = pathlib.Path(a.wyjscie); wyj.mkdir(parents=True, exist_ok=True)
    ujecia = [u for u in R.get("ujecia", []) if u.get("plik")]

    tw = mp.tasks.vision.FaceLandmarker.create_from_options(mp.tasks.vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(MODELE / "face_landmarker.task")),
        output_face_blendshapes=True, num_faces=1))

    def ocen(rgb):
        szary = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        wynik = tw.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
        if not wynik.face_landmarks:
            return {"twarz": None, "ostrosc": float(cv2.Laplacian(szary, cv2.CV_64F).var())}
        pk = np.array([[p.x, p.y] for p in wynik.face_landmarks[0]])
        x0, y0 = pk.min(0); x1, y1 = pk.max(0)
        bs = {c.category_name: c.score for c in wynik.face_blendshapes[0]}
        bx = (max(0, int(x0 * w2)), max(0, int(y0 * h2)), min(w2, int(x1 * w2)), min(h2, int(y1 * h2)))
        wyc = szary[bx[1]:bx[3], bx[0]:bx[2]]
        return {"twarz": [float(x0), float(y0), float(x1), float(y1)],
                "ostrosc": float(cv2.Laplacian(wyc, cv2.CV_64F).var()) if wyc.size > 100 else 0.0,
                "oczy": 1 - max(bs.get("eyeBlinkLeft", 0), bs.get("eyeBlinkRight", 0)),
                "usmiech": (bs.get("mouthSmileLeft", 0) + bs.get("mouthSmileRight", 0)) / 2,
                "usta": bs.get("jawOpen", 0)}

    # ---- kandydaci: czas rolki -> (ujęcie, sekunda źródła)
    kandydaci, start = [], 0.0
    for k, u in enumerate(ujecia):
        od, do = float(u.get("od", 0)), float(u.get("do") or 0)
        d = max(0.0, do - od)
        if d < 0.5:
            start += d; continue
        cmd = ["ffmpeg", "-v", "error", "-ss", f"{od + 0.15:.3f}", "-t", f"{d - 0.3:.3f}", "-i", str(plik_zrodla(baza, u["plik"])),
               "-vf", f"fps=2.5,{kadruj(u, w2, h2)}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        buf = subprocess.run(cmd, capture_output=True).stdout
        n = len(buf) // (w2 * h2 * 3)
        for i in range(n):
            rgb = np.frombuffer(buf, np.uint8, w2 * h2 * 3, i * w2 * h2 * 3).reshape(h2, w2, 3)
            o = ocen(rgb); o.update(ujecie=k, zrodlo=od + 0.15 + i * 0.4, czas=start + 0.15 + i * 0.4)
            kandydaci.append(o)
        start += d
    if not kandydaci:
        sys.exit("Nie znalazłem klatek do okładki (brak ujęć w rolce).")
    maxo = max(k["ostrosc"] for k in kandydaci) or 1
    for k in kandydaci:
        s = 0.35 * min(1, k["ostrosc"] / maxo * 1.3)
        if k["twarz"]:
            x0, y0, x1, y1 = k["twarz"]
            s += 0.35 * k["oczy"] + 0.15 * min(1, k["usmiech"] * 2) - 0.6 * max(0, k["usta"] - 0.25)
            cy = (y0 + y1) / 2 * H
            s += 0.15 if STREFA[0] + 250 < cy < STREFA[1] - 350 else -0.2  # twarz musi być widoczna na siatce
            s += 0.1 * min(1, (x1 - x0) / 0.3)  # większa twarz lepiej
            if k["oczy"] < 0.6: s -= 0.5  # mrugnięcie odpada
        k["wynik"] = round(s, 4)

    if a.czasy:  # własne chwile: najbliższy kandydat
        wybrane = [min(kandydaci, key=lambda k: abs(k["czas"] - float(t))) for t in a.czasy.split(",")]
    else:
        wybrane = []
        for k in sorted(kandydaci, key=lambda k: -k["wynik"]):
            if all(abs(k["czas"] - w["czas"]) >= 2.0 for w in wybrane):
                wybrane.append(k)
            if len(wybrane) == a.ile: break

    # ---- pełne kadry, maska osoby (wariant „za”), układ tytułu
    seg = mp.tasks.vision.ImageSegmenter.create_from_options(mp.tasks.vision.ImageSegmenterOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(MODELE / "selfie_multiclass_256x256.tflite")),
        output_confidence_masks=True))
    uklady = ["nad", "za", "dol"]
    okladki = []
    for i, k in enumerate(wybrane, 1):
        u = ujecia[k["ujecie"]]
        kadr = wyj / f"kadr_{i}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{k['zrodlo']:.3f}", "-i", str(plik_zrodla(baza, u["plik"])),
                        "-frames:v", "1", "-vf", f"{kadruj(u, W, H)},{filtr_wygladu(R)}", "-q:v", "2", str(kadr)], check=True)
        uklad = uklady[(i - 1) % 3] if k["twarz"] else ["nad", "dol", "nad"][(i - 1) % 3]
        osoba = None
        if uklad == "za":
            obraz = cv2.cvtColor(cv2.imread(str(kadr)), cv2.COLOR_BGR2RGB)
            m = 1.0 - seg.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(obraz))).confidence_masks[0].numpy_view()
            m = cv2.GaussianBlur(np.clip((cv2.resize(m, (W, H)) - 0.35) / 0.3, 0, 1), (0, 0), 1.5)
            rgba = np.dstack([obraz, (m * 255).astype(np.uint8)])
            osoba = wyj / f"osoba_{i}.png"
            cv2.imwrite(str(osoba), cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA))
        tw_px = [round(v * (W if j % 2 == 0 else H)) for j, v in enumerate(k["twarz"])] if k["twarz"] else None
        okladki.append({"nr": i, "uklad": uklad, "kadr": kadr.name, "osoba": osoba.name if osoba else None, "twarz": tw_px,
                        "czas": round(k["czas"], 2), "wynik": k["wynik"]})
    seg.close(); tw.close()

    dane = {"tytul": a.tytul or R.get("_tytul", ""), "nadtytul": a.nadtytul, "marka": R.get("marka", {}), "strefa": STREFA, "okladki": okladki}
    (wyj / "okladki.json").write_text(json.dumps(dane, ensure_ascii=False, indent=1), encoding="utf-8")
    node = shutil.which("node") or "node"
    subprocess.run([node, str(SILNIK / "skrypty" / "okladka.mjs"), str((wyj / "okladki.json").resolve())], check=True, cwd=SILNIK)
    for o in okladki:  # podgląd siatki profilu: środek 3:4
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wyj / f"okladka_{o['nr']}.jpg"), "-vf",
                        f"crop={W}:{STREFA[1] - STREFA[0]}:0:{STREFA[0]},scale=540:-2", "-q:v", "3", str(wyj / f"profil_{o['nr']}.jpg")], check=True)
    print("Okładki:", ", ".join(f"okladka_{o['nr']}.jpg ({o['uklad']}, {o['czas']} s)" for o in okladki))


if __name__ == "__main__":
    main()
