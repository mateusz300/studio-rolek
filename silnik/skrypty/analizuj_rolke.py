"""Analiza cudzej (albo własnej) rolki: liczby, które da się zmierzyć bez AI, plus arkusze klatek dla modelu.
Użycie: python skrypty/analizuj_rolke.py <link|plik.mp4> <folder_wyniku> [--bez-mowy]

Zapisuje w folderze:
  rolka.mp4, rolka.info.json   (z linku: yt-dlp; bez logowania, pojedyncze rolki Instagram/TikTok/YouTube Shorts)
  hook.jpg      9 klatek z pierwszych 2 sekund (co 0,25 s), siatka 3x3
  ujecia.jpg    jedna klatka ze środka każdego ujęcia (max 24), siatka 6 x n
  okladka.jpg   pierwsza klatka (miniatura w Studiu)
  analiza.json  {zrodlo, dlugosc, ujecia: [czasy cięć], sr_ujecia, ciecia_2s, bpm, mowa: tekst, statystyki: {...}, podpis, autor, data}
"""
import argparse, json, pathlib, re, shutil, subprocess, sys

p = argparse.ArgumentParser()
p.add_argument("zrodlo"); p.add_argument("wyjscie")
p.add_argument("--bez-mowy", action="store_true")
a = p.parse_args()
W = pathlib.Path(a.wyjscie); W.mkdir(parents=True, exist_ok=True)
TU = pathlib.Path(__file__).resolve().parent


def ff(*arg, **kw):
    return subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, arg)], capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


# ---- 1. plik
plik, info = W / "rolka.mp4", {}
if re.match(r"https?://", a.zrodlo):
    print("Pobieram rolkę...", flush=True)
    cmd = ["-m", "yt_dlp"] if subprocess.run([sys.executable, "-m", "yt_dlp", "--version"], capture_output=True).returncode == 0 else None
    exe = [sys.executable, *cmd] if cmd else [shutil.which("yt-dlp") or "yt-dlp"]
    r = subprocess.run([*exe, "--no-playlist", "--write-info-json", "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b", "--merge-output-format", "mp4",
                        "-o", str(W / "rolka.%(ext)s"), a.zrodlo], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode or not plik.exists():
        ost = (r.stderr or r.stdout).strip().splitlines()[-1:] or ["?"]
        sys.exit("Nie udało się pobrać rolki (" + ost[0][:200] + "). Instagram czasem wymaga logowania: zapisz rolkę na dysk i podaj ścieżkę do pliku.")
    info = json.loads((W / "rolka.info.json").read_text(encoding="utf-8")) if (W / "rolka.info.json").exists() else {}
else:
    src = pathlib.Path(a.zrodlo)
    if not src.exists():
        sys.exit(f"Nie ma pliku {src}")
    if src.resolve() != plik.resolve():
        shutil.copyfile(src, plik)

pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate", "-of", "json", str(plik)],
                               capture_output=True, text=True).stdout or "{}")
dl = float(pr.get("format", {}).get("duration") or info.get("duration") or 0)
wid = next((s for s in pr.get("streams", []) if s.get("codec_type") == "video"), {})
ma_dzwiek = any(s.get("codec_type") == "audio" for s in pr.get("streams", []))
print(f"Długość {dl:.1f} s, {wid.get('width')}x{wid.get('height')}", flush=True)

# ---- 2. cięcia: różnica obrazu co 4 klatki (łapie też przenikania), szczyt wyraźnie ponad otoczeniem
print("Szukam cięć...", flush=True)
import numpy as np
FPS, CW, CH, K = 30, 72, 128, 4
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(plik), "-an", "-vf", f"fps={FPS},scale={CW}:{CH},format=gray", "-f", "rawvideo", "-"],
                     capture_output=True).stdout
kl = np.frombuffer(raw, np.uint8)[: len(raw) // (CW * CH) * CW * CH].reshape(-1, CH, CW).astype(np.int16)
d4, d1 = np.zeros(len(kl)), np.zeros(len(kl))
if len(kl) > K:
    d4[K:] = np.abs(kl[K:] - kl[:-K]).mean((1, 2)); d1[1:] = np.abs(kl[1:] - kl[:-1]).mean((1, 2))
ciecia = []
for t in range(K, len(kl) - K):
    otocz = d4[max(0, t - 15): t + 16]
    if d4[t] >= otocz.max() and d4[t] > max(10, 2.5 * np.median(otocz) + 3):
        tt = t - K + 1 + int(np.argmax(d1[t - K + 1: t + 1]))  # chwila cięcia: największa zmiana klatka do klatki
        if not ciecia or tt / FPS - ciecia[-1] > 0.3:
            ciecia.append(round(tt / FPS, 2))
del kl
granice = [0.0, *ciecia, dl]
dlugosci = [round(b - a_, 2) for a_, b in zip(granice, granice[1:]) if b - a_ > 0.05]

# ---- 3. arkusze klatek
def arkusz(czasy, kolumny, cel, szer=240):
    tmp = W / "_k"; tmp.mkdir(exist_ok=True)
    for i, t in enumerate(czasy):
        ff("-ss", f"{max(0, t):.3f}", "-i", plik, "-frames:v", "1", "-vf",
           f"scale={szer}:-2,drawtext=text='{t:.2f}s':x=6:y=6:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.6", tmp / f"{i:03d}.jpg")
    n = len(list(tmp.glob("*.jpg")))
    if n:
        wiersze = (n + kolumny - 1) // kolumny
        ff("-framerate", 1, "-i", tmp / "%03d.jpg", "-vf", f"tile={kolumny}x{wiersze}:padding=4:color=white", "-frames:v", 1, "-q:v", 3, cel)
    shutil.rmtree(tmp, ignore_errors=True)

print("Arkusze klatek...", flush=True)
arkusz([i * 0.25 for i in range(9) if i * 0.25 < dl - 0.05], 3, W / "hook.jpg", 300)
srodki = [round((a_ + b) / 2, 2) for a_, b in zip(granice, granice[1:]) if b - a_ > 0.05]
if len(srodki) > 24:
    srodki = [srodki[round(i * (len(srodki) - 1) / 23)] for i in range(24)]
arkusz(srodki, 6, W / "ujecia.jpg", 200)
ff("-ss", "0.1", "-i", plik, "-frames:v", 1, "-vf", "scale=360:-2", W / "okladka.jpg")

# ---- 4. muzyka i mowa
bpm, mowa = None, ""
if ma_dzwiek:
    ff("-i", plik, "-vn", "-ac", 1, "-ar", 22050, W / "_audio.wav")
    try:
        r = subprocess.run([sys.executable, str(TU / "rytm.py"), str(W / "_audio.wav"), "--json", str(W / "_rytm.json")], capture_output=True, text=True)
        bpm = json.loads((W / "_rytm.json").read_text()).get("bpm") if (W / "_rytm.json").exists() else None
    except Exception:
        pass
    if not a.bez_mowy:
        print("Słucham, co mówi...", flush=True)
        try:
            from faster_whisper import WhisperModel
            seg, inf = WhisperModel("small", device="auto", compute_type="int8").transcribe(str(W / "_audio.wav"), vad_filter=True)
            mowa = " ".join(s.text.strip() for s in seg).strip()
            if inf.language_probability < 0.5 or len(mowa.split()) < 4:
                mowa = ""  # sama muzyka: Whisper zmyśla słowa
        except Exception as ex:
            print("  bez transkrypcji:", ex, flush=True)
    for f in ("_audio.wav", "_rytm.json"):
        (W / f).unlink(missing_ok=True)

# ---- 5. wynik
st = {k: info.get(k) for k in ("view_count", "like_count", "comment_count", "repost_count", "channel_follower_count") if info.get(k) is not None}
wynik = {
    "zrodlo": a.zrodlo, "dlugosc": round(dl, 2), "ujecia": ciecia, "liczba_ujec": len(dlugosci),
    "sr_ujecia": round(sum(dlugosci) / len(dlugosci), 2) if dlugosci else None,
    "ciecia_2s": sum(1 for c in ciecia if c < 2.0), "bpm": bpm, "mowa": mowa, "dzwiek": ma_dzwiek,
    "statystyki": st, "podpis": (info.get("description") or "")[:2200],
    "autor": info.get("uploader") or info.get("channel") or "", "konto": info.get("uploader_id") or info.get("channel_id") or "",
    "data": info.get("upload_date") or "", "rozdzielczosc": [wid.get("width"), wid.get("height")],
    "muzyka": " – ".join(x for x in (info.get("artist"), info.get("track")) if x),
}
(W / "analiza.json").write_text(json.dumps(wynik, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"Gotowe: {len(dlugosci)} ujęć, średnio {wynik['sr_ujecia']} s, BPM {bpm}, mowa: {len(mowa.split())} słów", flush=True)
