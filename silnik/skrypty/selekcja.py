"""Selekcja ujęć: w każdym klipie najlepszy fragment (stabilny, ostry, dobrze naświetlony) + arkusze klatek do opisu przez AI.
Użycie: python skrypty/selekcja.py <folder_wyjscia> <klip1.mp4> <klip2.mp4> ... [--okno 2.5]
Wynik: <folder>/selekcja.json (dla każdego klipu: od, do, ocena techniczna 0-100 i jej składniki)
       <folder>/arkusz_1.jpg, arkusz_2.jpg... (po 12 ponumerowanych kadrów: środek najlepszego fragmentu)
Bez AI i bez internetu: ostrość z laplasjanu, światło z histogramu, drgania z korelacji fazowej kolejnych klatek
(szarpnięcie = zmiana prędkości ruchu kamery; płynny najazd gimbala jest OK)."""
import json, pathlib, subprocess, sys
import numpy as np
import cv2

FPS_A, W, H = 6, 270, 480


def klatki(plik):
    """Klatki w pionie 270x480 (kadr 9:16 ze środka, jak w rolce), szarość, 6 kl/s."""
    cmd = ["ffmpeg", "-v", "error", "-hwaccel", "auto", "-i", str(plik), "-vf",
           f"fps={FPS_A},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    buf = subprocess.run(cmd, capture_output=True).stdout
    n = len(buf) // (W * H)
    return np.frombuffer(buf[:n * W * H], np.uint8).reshape(n, H, W)


def ocen_klip(plik, okno):
    k = klatki(plik)
    n = len(k)
    if n < 3:
        return None
    ostr = np.array([cv2.Laplacian(f, cv2.CV_64F).var() for f in k])
    jasn = k.reshape(n, -1).mean(1) / 255
    przep = np.array([((f > 250).mean() + (f < 6).mean()) for f in k])
    ruch = np.zeros((n, 2))
    okno_h = cv2.createHanningWindow((W, H), cv2.CV_32F)
    for i in range(1, n):
        (dx, dy), _ = cv2.phaseCorrelate(k[i - 1].astype(np.float32), k[i].astype(np.float32), okno_h)
        ruch[i] = (dx, dy)
    szarp = np.r_[0, np.linalg.norm(np.diff(ruch, axis=0), axis=1)]  # zmiana prędkości między klatkami
    predk = np.linalg.norm(ruch, axis=1)
    L = max(3, int(round(okno * FPS_A)))
    if n <= L:
        a_list = [0]; L = n
    else:
        a_list = range(0, n - L + 1)
    najl = None
    for a in a_list:
        s = slice(a, a + L)
        o_ = float(np.median(ostr[s]))
        st = float(np.mean(szarp[s][1:])) if L > 1 else 0.0
        pr = float(np.mean(predk[s]))
        sw = float(np.mean(jasn[s])); pz = float(np.mean(przep[s]))
        wynik = {"a": a, "ostrosc": o_, "szarpanie": st, "predkosc": pr, "jasnosc": sw, "przepalenia": pz}
        # ocena okna (porównujemy okna w obrębie klipu; skala ostrości jest względna)
        wynik["_s"] = np.log1p(o_) - 0.35 * st - 0.04 * max(0, pr - 6) - 3 * pz - 2 * abs(sw - 0.5) ** 2 + (0.15 if a >= FPS_A * 0.4 else 0)
        if najl is None or wynik["_s"] > najl["_s"]:
            najl = wynik
    od = najl["a"] / FPS_A
    return {"od": round(od, 2), "do": round(od + L / FPS_A, 2), "dlugosc": round(n / FPS_A, 2),
            "ostrosc": round(najl["ostrosc"], 1), "szarpanie": round(najl["szarpanie"], 2), "predkosc": round(najl["predkosc"], 2),
            "jasnosc": round(najl["jasnosc"], 3), "przepalenia": round(najl["przepalenia"], 3)}


def oceny_0_100(wyniki):
    """Ocena techniczna 0-100 względem pozostałych klipów tej samej rolki (ten sam telefon i mieszkanie)."""
    ok = [w for w in wyniki if w]
    if not ok:
        return
    lo = np.log1p([w["ostrosc"] for w in ok]); lo_min, lo_max = lo.min(), max(lo.max(), lo.min() + 1e-6)
    for w in ok:
        o = (np.log1p(w["ostrosc"]) - lo_min) / (lo_max - lo_min)                # 0..1 względem najostrzejszego
        st = 1 / (1 + w["szarpanie"] / 3.0)                                       # 1 = płynnie
        sw = max(0.0, 1 - 4 * (w["jasnosc"] - 0.5) ** 2 - 4 * w["przepalenia"])  # 1 = dobrze naświetlone
        w["ocena_tech"] = int(round(100 * (0.4 * o + 0.4 * st + 0.2 * sw)))
        w["uwagi"] = [x for x, war in [("nieostre", o < 0.25), ("drga", st < 0.45), ("ciemne", w["jasnosc"] < 0.22),
                                       ("prześwietlone", w["jasnosc"] > 0.8 or w["przepalenia"] > 0.15), ("szybki ruch", w["predkosc"] > 12)] if war]


def arkusze(wyniki, pliki, wyj):
    kafle = []
    for i, (w, p) in enumerate(zip(wyniki, pliki), 1):
        if not w:
            continue
        t = (w["od"] + w["do"]) / 2
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(p), "-frames:v", "1", "-vf",
                            "scale=300:533:force_original_aspect_ratio=increase,crop=300:533", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
        if len(r) < 300 * 533 * 3:
            continue
        img = np.frombuffer(r[:300 * 533 * 3], np.uint8).reshape(533, 300, 3).copy()
        cv2.rectangle(img, (0, 0), (74, 54), (0, 0, 0), -1)
        cv2.putText(img, str(i), (8, 42), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (255, 255, 255), 3, cv2.LINE_AA)
        kafle.append(img)
    nazwy = []
    for a in range(0, len(kafle), 12):
        grupa = kafle[a:a + 12]
        while len(grupa) % 4:
            grupa.append(np.full((533, 300, 3), 40, np.uint8))
        rzedy = [np.hstack(grupa[r:r + 4]) for r in range(0, len(grupa), 4)]
        nazwa = f"arkusz_{a // 12 + 1}.jpg"
        cv2.imwrite(str(wyj / nazwa), np.vstack(rzedy), [cv2.IMWRITE_JPEG_QUALITY, 85])
        nazwy.append(nazwa)
    return nazwy


def main():
    a = sys.argv[1:]
    okno = 2.5
    if "--okno" in a:
        i = a.index("--okno"); okno = float(a[i + 1]); del a[i:i + 2]
    if len(a) < 2:
        sys.exit(__doc__)
    wyj = pathlib.Path(a[0]); wyj.mkdir(parents=True, exist_ok=True)
    pliki = [pathlib.Path(p) for p in a[1:]]
    wyniki = []
    pamiec_p = wyj / "pamiec.json"  # wynik każdego klipu liczony raz (klucz: nazwa, rozmiar, okno)
    pamiec = json.loads(pamiec_p.read_text(encoding="utf-8")) if pamiec_p.exists() else {}
    from concurrent.futures import ThreadPoolExecutor  # 3 klipy naraz: ffmpeg i OpenCV pracują poza GIL

    def jeden(p):
        klucz = f"{p.name}|{p.stat().st_size}|{okno}"
        return klucz, (pamiec.get(klucz) or ocen_klip(p, okno))
    with ThreadPoolExecutor(3) as ex:
        for i, (p, (klucz, w)) in enumerate(zip(pliki, ex.map(jeden, pliki)), 1):
            pamiec[klucz] = w
            wyniki.append(w)
            print(f"  {i}/{len(pliki)} {p.name}: " + (f"najlepiej {w['od']:.1f}-{w['do']:.1f} s" if w else "za krótki"), flush=True)
    pamiec_p.write_text(json.dumps(pamiec), encoding="utf-8")
    wyniki = [dict(w) if w else None for w in wyniki]
    oceny_0_100(wyniki)
    ark = arkusze(wyniki, pliki, wyj)
    dane = {"okno": okno, "arkusze": ark, "klipy": [dict(w or {}, nr=i, plik=p.name) for i, (w, p) in enumerate(zip(wyniki, pliki), 1)]}
    (wyj / "selekcja.json").write_text(json.dumps(dane, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Selekcja:", ", ".join(f"{k['nr']}: {k.get('ocena_tech', '-')}" for k in dane["klipy"]))


if __name__ == "__main__":
    main()
