"""Rytm muzyki: tempo (BPM) i chwile uderzeń, żeby ciąć ujęcia równo w takt.
Użycie: python skrypty/rytm.py <muzyka.mp3> [--od 0] [--json wynik.json]
Wynik: {"bpm": 120.0, "okres": 0.5, "pierwsze": 0.23, "uderzenia": [0.23, 0.73, ...]}
Bez dodatkowych bibliotek: obwiednia „nowych dźwięków” (spectral flux) z FFT, tempo z autokorelacji (70–180 BPM),
faza siatki dobrana tak, żeby trafiała w najmocniejsze uderzenia. Działa dobrze dla muzyki o stałym tempie (jak w rolkach)."""
import json, subprocess, sys
import numpy as np

SR, HOP, N = 22050, 256, 1024


def obwiednia(plik, od=0.0, dlugosc=90.0):
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(od), "-t", str(dlugosc), "-i", plik, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(pcm, np.float32)
    if len(x) < SR * 3:
        raise SystemExit("Muzyka za krótka do wykrycia rytmu (min. 3 s).")
    ramki = np.lib.stride_tricks.sliding_window_view(x, N)[::HOP] * np.hanning(N)
    widmo = np.log1p(100 * np.abs(np.fft.rfft(ramki, axis=1)))
    flux = np.maximum(0, np.diff(widmo, axis=0)).sum(1)
    flux = flux - np.convolve(flux, np.ones(16) / 16, mode="same")  # bez wolnych zmian głośności
    return np.maximum(flux, 0)


def rytm(plik, od=0.0):
    o = obwiednia(plik, od)
    fps = SR / HOP
    ac = np.correlate(o - o.mean(), o - o.mean(), mode="full")[len(o) - 1:]
    lag = np.arange(len(ac))
    bpm_lag = 60 * fps / np.maximum(lag, 1)
    waga = np.exp(-0.5 * (np.log2(np.maximum(bpm_lag, 1) / 115) / 0.9) ** 2)  # lekka preferencja ok. 115 BPM
    ok = (bpm_lag >= 70) & (bpm_lag <= 180)
    najl = lag[ok][np.argmax((ac * waga)[ok])]
    # dokładniejszy okres: parabola wokół maksimum
    if 1 <= najl < len(ac) - 1:
        a, b, c = ac[najl - 1], ac[najl], ac[najl + 1]
        najl = najl + 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) else najl
    okres = najl / fps
    # faza: przesunięcie siatki z największą sumą obwiedni na uderzeniach
    kroki = np.arange(0, okres, 1 / fps)
    def suma(f):
        idx = np.round((np.arange(f, len(o) / fps, okres)) * fps).astype(int)
        return o[idx[idx < len(o)]].sum()
    faza = max(kroki, key=suma)
    # dopasowanie siatki do rzeczywistych szczytów (okres i faza z prostej przez lokalne maksima)
    dl = len(o) / fps
    k_, t_, w_ = [], [], []
    for k, t in enumerate(np.arange(faza, dl, okres)):
        a_, b_ = int((t - 0.15 * okres) * fps), int((t + 0.15 * okres) * fps) + 1
        if a_ < 0 or b_ > len(o): continue
        i = a_ + int(np.argmax(o[a_:b_]))
        k_.append(k); t_.append(i / fps); w_.append(o[i])
    if len(k_) >= 4:
        okres, faza = np.polyfit(k_, t_, 1, w=np.sqrt(np.array(w_) + 1e-9))
        faza = faza % okres
    faza = faza + 1 / fps + N / (2 * SR)  # szczyt różnicy widma wypada przed dźwiękiem: przesunięcie okna FFT
    uderzenia = [round(od + float(t), 3) for t in np.arange(faza, dl, okres)]
    return {"bpm": round(60 / okres, 2), "okres": round(float(okres), 4), "pierwsze": round(od + float(faza), 3), "uderzenia": uderzenia}


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    od = float(a[a.index("--od") + 1]) if "--od" in a else 0.0
    w = rytm(a[0], od)
    if "--json" in a:
        open(a[a.index("--json") + 1], "w", encoding="utf-8").write(json.dumps(w, ensure_ascii=False))
    print(f"Tempo: {w['bpm']} BPM (uderzenie co {w['okres']:.3f} s), pierwsze uderzenie: {w['pierwsze']:.2f} s")
