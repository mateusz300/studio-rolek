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


FPS_D = 30  # drgania ręki (5–15 Hz) i skoki obrotu widać dopiero przy 30 kl./s


def klatki(plik, fps=FPS_A):
    """Klatki w pionie 270x480 (kadr 9:16 ze środka, jak w rolce), szarość."""
    cmd = ["ffmpeg", "-v", "error", "-hwaccel", "auto", "-i", str(plik), "-vf",
           f"fps={fps},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    buf = subprocess.run(cmd, capture_output=True).stdout
    n = len(buf) // (W * H)
    return np.frombuffer(buf[:n * W * H], np.uint8).reshape(n, H, W)


def drgania(k30):
    """Drgania na klatkę (30 kl./s): ruch kamery między kolejnymi klatkami (przesunięcie + obrót) z punktów śledzonych
    metodą Lucasa-Kanade, minus ruch wygładzony medianą z 7 klatek. Liczone na prędkości, nie na torze, więc pojedynczy
    skok nie znika. Płynny najazd nie przeszkadza. Wynik = obrót [setne stopnia] + 10 x przesunięcie [px].
    Skala (rolka 005): spokojne ujęcia średnio 0,6–1,8, drgające 3,5–6 ze skokami (98. percentyl) 12–25."""
    n = len(k30)
    v = np.full((n, 3), np.nan); v[0] = 0
    for i in range(1, n):
        a, b = k30[i - 1], k30[i]
        pkt = cv2.goodFeaturesToTrack(a, 150, 0.01, 8)
        if pkt is None or len(pkt) < 8:
            continue  # za mało punktów (np. gładka ściana): klatka bez pomiaru, nie „zero drgań”
        nowe, st, _ = cv2.calcOpticalFlowPyrLK(a, b, pkt, None, winSize=(21, 21), maxLevel=2)
        ok = st.ravel() == 1
        if ok.sum() < 8:
            continue
        M, _ = cv2.estimateAffinePartial2D(pkt[ok], nowe[ok])
        if M is not None:
            v[i] = (M[0, 2], M[1, 2], np.degrees(np.arctan2(M[1, 0], M[0, 0])) * 100)
    if n < 8 or np.isnan(v).all():
        return np.zeros(n), np.zeros((n, 3))
    pad = np.pad(v, ((3, 3), (0, 0)), mode="edge")
    gladki = np.stack([np.nanmedian(pad[i:i + 7], axis=0) if not np.isnan(pad[i:i + 7]).all() else np.zeros(3) for i in range(n)])
    hf = np.abs(v - gladki)
    wynik = hf[:, 2] + 10 * np.hypot(hf[:, 0], hf[:, 1])
    sr = np.nanmedian(wynik)
    # ruch wolny (mediana 15 klatek): do wykrycia kołysania horyzontu, hamowania i zawracania kamery
    pad15 = np.pad(v, ((7, 7), (0, 0)), mode="edge")
    wolny = np.stack([np.nanmedian(pad15[i:i + 15], axis=0) if not np.isnan(pad15[i:i + 15]).all() else np.zeros(3) for i in range(n)])
    return np.where(np.isnan(wynik), sr if np.isfinite(sr) else 0.0, wynik), np.nan_to_num(wolny)


def ruch_klipu(wolny):
    """Najszybszy wygładzony ruch kamery w klipie [px/kl.] i jego główny kierunek (jednostkowy wektor)."""
    xy = wolny[:, :2]; spd = np.hypot(xy[:, 0], xy[:, 1])
    vmax = float(spd.max()) if len(spd) else 0.0
    if vmax <= 0:
        return 0.0, np.array([1.0, 0.0])
    u = xy[spd > 0.5 * vmax].mean(0)
    return vmax, u / (np.hypot(*u) or 1)


def kara_ruchu(w, vmax, kier):
    """Kara za wolne wady ruchu w oknie (w: ruch wolny [dx, dy, obrót] na klatkę 30 kl./s), względem ruchu całego klipu:
    - kołysanie horyzontu: obrót zmienia kierunek w oknie (stały obrót w jedną stronę, np. łuk wokół stołu, jest OK),
    - kamera hamuje albo zawraca w trakcie ujęcia (przejazd urwany),
    - okno to sam postój na końcu albo początku przejazdu."""
    if len(w) < 6:
        return 0.0
    k = 0.0
    r = w[:, 2]
    zn = np.sign(r[np.abs(r) > 4])
    if len(zn) and np.count_nonzero(np.diff(zn)) >= 2:
        k += 0.3  # prawdziwe bujanie: obrót zmienia kierunek co najmniej 2 razy (jedna zmiana albo stały łuk są OK)
    if vmax > 0.8:
        proj = w[:, :2] @ kier; spd = np.hypot(w[:, 0], w[:, 1])
        tr = max(2, len(w) // 3)
        p0, p1 = float(np.mean(proj[:tr])), float(np.mean(proj[-tr:]))
        if p0 > 0.25 * vmax and p1 < 0.25 * p0:
            k += 0.5  # kamera hamuje (albo staje) w trakcie ujęcia
        elif proj.max() > 0.15 * vmax and proj.min() < -0.1 * vmax:
            k += 0.5  # kamera zawraca w trakcie ujęcia
        elif spd.max() < 0.2 * vmax:
            k += 0.3  # sam postój w klipie, który jest przejazdem
    return k


def ostrosc(f):
    """Ostrość krawędzi niezależna od ilości faktury: gładka biała ściana nie jest „nieostra”.
    Liczymy tylko na najmocniejszych krawędziach kadru: stosunek laplasjanu (drugiej pochodnej) do gradientu.
    Rozmyta krawędź ma szeroki, łagodny profil, więc ten stosunek spada niezależnie od tego, ile krawędzi jest w kadrze."""
    f = f.astype(np.float32)
    gx = cv2.Sobel(f, cv2.CV_32F, 1, 0, ksize=3); gy = cv2.Sobel(f, cv2.CV_32F, 0, 1, ksize=3)
    g = np.sqrt(gx * gx + gy * gy)
    prog = max(float(np.percentile(g, 97)), 8.0)  # najmocniejsze 3% krawędzi, a gdy kadr prawie pusty: tylko wyraźne
    m = g >= prog
    if m.sum() < 30:
        return 50.0  # brak krawędzi (np. sufit): nie da się ocenić, nie karzemy
    lap = np.abs(cv2.Laplacian(f, cv2.CV_32F, ksize=3))
    return float(100 * np.mean(lap[m]) / np.mean(g[m]))


DLUGOSCI = (1.2, 1.6, 2.0, 2.6, 3.4)  # możliwe długości fragmentu [s]: dłuższy, gdy ruch kamery długo jest płynny


def ocen_klip(plik, okno):
    k30 = klatki(plik, FPS_D)  # jedno dekodowanie: 30 kl./s do drgań, co 5. klatka do reszty ocen
    k = k30[::FPS_D // FPS_A]
    n = len(k)
    if n < 3:
        return None
    drg30, wolny30 = drgania(k30)
    vmax, kier = ruch_klipu(wolny30)
    ostr = np.array([ostrosc(f) for f in k])
    jasn = k.reshape(n, -1).mean(1) / 255
    przep = np.array([((f > 250).mean() + (f < 6).mean()) for f in k])
    ruch = np.zeros((n, 2))
    okno_h = cv2.createHanningWindow((W, H), cv2.CV_32F)
    for i in range(1, n):
        (dx, dy), _ = cv2.phaseCorrelate(k[i - 1].astype(np.float32), k[i].astype(np.float32), okno_h)
        ruch[i] = (dx, dy)
    szarp = np.r_[0, np.linalg.norm(np.diff(ruch, axis=0), axis=1)]  # zmiana prędkości między klatkami
    predk = np.linalg.norm(ruch, axis=1)
    def najlepsze(L):
        a_list = [0] if n <= L else range(0, n - L + 1)
        L = min(L, n)
        najl = None
        for a in a_list:
            s = slice(a, a + L)
            o_ = float(np.median(ostr[s]))
            st = float(np.mean(szarp[s][1:])) if L > 1 else 0.0
            pr = float(np.mean(predk[s]))
            sw = float(np.mean(jasn[s])); pz = float(np.mean(przep[s]))
            d30 = drg30[a * (FPS_D // FPS_A): (a + L) * (FPS_D // FPS_A)]
            kr = kara_ruchu(wolny30[a * (FPS_D // FPS_A): (a + L) * (FPS_D // FPS_A)], vmax, kier)
            dr, dr_max = (float(np.mean(d30)), float(np.percentile(d30, 98))) if len(d30) else (0.0, 0.0)
            # przy szybszym ruchu pomiar drgań rośnie sam (szum śledzenia, rolling shutter): normalizujemy prędkością okna
            v_ok = wolny30[a * (FPS_D // FPS_A): (a + L) * (FPS_D // FPS_A), :2]
            norm = 1 + 0.4 * (float(np.mean(np.hypot(v_ok[:, 0], v_ok[:, 1]))) if len(v_ok) else 0.0)
            dr, dr_max = dr / norm, dr_max / norm
            wynik = {"a": a, "L": L, "ostrosc": o_, "szarpanie": st, "predkosc": pr, "jasnosc": sw, "przepalenia": pz,
                     "szarp_max": float(np.max(szarp[s][1:])) if L > 1 else 0.0, "drgania": dr, "drgania_max": dr_max, "kara_ruchu": kr}
            # ocena okna (porównujemy okna w obrębie klipu; skala ostrości jest względna)
            wynik["_s"] = np.log1p(o_) - 0.35 * st - 0.04 * max(0, pr - 6) - 3 * pz - 2 * abs(sw - 0.5) ** 2 + (0.15 if a >= FPS_A * 0.4 else 0) \
                - kr - 0.15 * dr - 0.05 * max(0, dr_max - 8) - (1.0 if dr > 3.8 or dr_max > 15 else 0)  # drgania ręki: spokojny fragment
            if najl is None or wynik["_s"] > najl["_s"]:
                najl = wynik
        return najl
    baza = najlepsze(max(3, int(round(okno * FPS_A))))
    najl = baza
    # „ruch”: najdłuższy fragment, w którym kamera dalej jedzie płynnie (bez szarpnięcia i bez spadku jakości),
    # żeby ujęcie nie urywało ruchu w połowie
    for d in DLUGOSCI:
        L = int(round(d * FPS_A))
        if L > n:
            break
        w = najlepsze(L)
        if w["_s"] >= baza["_s"] - 0.12 and w["szarp_max"] <= max(2.5, 3 * baza["szarpanie"] + 1):
            if w["L"] >= najl["L"]:
                najl = w
    L = najl["L"]
    od = najl["a"] / FPS_A
    # podpis wizualny do wykrywania powtórek między klipami: 3 miniatury 12x21 (początek, środek, koniec okna)
    a0 = najl["a"]
    podpis = [cv2.resize(k[min(n - 1, a0 + j)], (12, 21), interpolation=cv2.INTER_AREA).flatten().tolist() for j in (0, L // 2, L - 1)]
    return {"podpis": podpis, "od": round(od, 2), "do": round(od + L / FPS_A, 2), "dlugosc": round(n / FPS_A, 2),
            "drgania": round(najl["drgania"], 2), "kara_ruchu": round(najl["kara_ruchu"], 2), "drgania_max": round(najl["drgania_max"], 1),
            "ostrosc": round(najl["ostrosc"], 1), "szarpanie": round(najl["szarpanie"], 2), "predkosc": round(najl["predkosc"], 2),
            "jasnosc": round(najl["jasnosc"], 3), "przepalenia": round(najl["przepalenia"], 3)}


def oceny_0_100(wyniki):
    """Ocena techniczna 0-100 względem pozostałych klipów tej samej rolki (ten sam telefon i mieszkanie)."""
    ok = [w for w in wyniki if w]
    if not ok:
        return
    # ostrość względem typowo ostrych klipów tej rolki (80. percentyl), a nie min-max: najgorszy klip nie jest z automatu „nieostry”
    ref = max(1e-6, float(np.percentile([w["ostrosc"] for w in ok], 80)))
    for w in ok:
        o = float(np.clip(1 + np.log(max(w["ostrosc"], 1e-6) / ref) / np.log(2.5), 0, 1))  # 1 = jak najostrzejsze, 0 = 2,5x mniej ostre
        st = 1 / (1 + w["szarpanie"] / 3.0) / (1 + max(0, w.get("drgania", 0) - 1) / 3.0)   # 1 = płynnie, bez drgań ręki
        sw = max(0.0, 1 - 4 * (w["jasnosc"] - 0.5) ** 2 - 4 * w["przepalenia"])  # 1 = dobrze naświetlone
        w["ocena_tech"] = int(round(100 * (0.4 * o + 0.4 * st + 0.2 * sw)))
        w["uwagi"] = [x for x, war in [("nieostre", o < 0.35), ("drga", st < 0.45 or w.get("drgania", 0) > 3.8 or w.get("drgania_max", 0) > 15), ("ciemne", w["jasnosc"] < 0.22),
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
        klucz = f"{p.name}|{p.stat().st_size}|{okno}|v8"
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
