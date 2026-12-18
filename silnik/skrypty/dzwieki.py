"""Efekty dźwiękowe generowane kodem (bez pobierania plików): świst przejścia i uderzenie pod liczbę.
Użycie: python skrypty/dzwieki.py <folder>  (tworzy swist.wav i uderzenie.wav)"""
import sys, wave, pathlib
import numpy as np

SR = 44100


def zapisz(plik, x):
    x = np.clip(x / (np.abs(x).max() + 1e-9) * 0.9, -1, 1)
    st = np.stack([x, x], axis=1)
    with wave.open(str(plik), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())


def swist(czas=0.45):
    n = int(SR * czas)
    rng = np.random.default_rng(7)
    szum = rng.standard_normal(n)
    t = np.linspace(0, 1, n)
    # filtr dolnoprzepustowy o zmiennej częstotliwości: rośnie, potem opada (efekt przelotu)
    alfa = 0.02 + 0.5 * np.sin(np.pi * t) ** 2
    y = np.zeros(n); acc = 0.0
    for i in range(n):
        acc += alfa[i] * (szum[i] - acc)
        y[i] = acc
    obw = np.sin(np.pi * t) ** 1.5
    return y * obw


def uderzenie(czas=0.7):
    n = int(SR * czas)
    t = np.arange(n) / SR
    czest = 50 + 90 * np.exp(-t * 30)
    faza = 2 * np.pi * np.cumsum(czest) / SR
    bas = np.sin(faza) * np.exp(-t * 6)
    klik = np.random.default_rng(3).standard_normal(n) * np.exp(-t * 160) * 0.5
    return bas + klik


if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "dzwieki")
    out.mkdir(parents=True, exist_ok=True)
    zapisz(out / "swist.wav", swist())
    zapisz(out / "uderzenie.wav", uderzenie())
    print("zapisano:", out / "swist.wav", out / "uderzenie.wav")
