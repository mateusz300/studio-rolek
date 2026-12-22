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
    r = None
    for exe in ([sys.executable, "-m", "yt_dlp"], ["py", "-m", "yt_dlp"], ["python", "-m", "yt_dlp"], ["yt-dlp"]):
        try:
            if subprocess.run([*exe, "--version"], capture_output=True).returncode:
                continue
        except (FileNotFoundError, OSError):
            continue
        r = subprocess.run([*exe, "--no-playlist", "--write-info-json", "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b", "--merge-output-format", "mp4",
                            "-o", str(W / "rolka.%(ext)s"), a.zrodlo], capture_output=True, text=True, encoding="utf-8", errors="replace")
        break
    if r is None:
        sys.exit("Brakuje programu yt-dlp (pobieranie rolek). Zainstaluj go albo zapisz rolkę na dysk i podaj ścieżkę do pliku.")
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
    """Siatka klatek z czasem w rogu (OpenCV zamiast drawtext: ffmpeg na Windows bez fontconfig potrafi się wywrócić)."""
    import cv2
    kl = []
    for t in czasy:
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", str(plik), "-frames:v", "1", "-vf", f"scale={szer}:-2",
                            "-f", "image2pipe", "-vcodec", "mjpeg", "-"], capture_output=True).stdout
        im = cv2.imdecode(np.frombuffer(r, np.uint8), cv2.IMREAD_COLOR) if r else None
        if im is None:
            continue
        cv2.rectangle(im, (0, 0), (70, 24), (0, 0, 0), -1)
        cv2.putText(im, f"{t:.2f}s", (5, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        kl.append(im)
    if not kl:
        print("  uwaga: nie udało się wyciąć klatek do", cel.name, flush=True)
        return
    h, w = max(k.shape[0] for k in kl), szer
    pad, wiersze = 4, (len(kl) + kolumny - 1) // kolumny
    plotno = np.full((wiersze * (h + pad) - pad, kolumny * (w + pad) - pad, 3), 255, np.uint8)
    for i, k in enumerate(kl):
        y, x = (i // kolumny) * (h + pad), (i % kolumny) * (w + pad)
        plotno[y:y + k.shape[0], x:x + k.shape[1]] = k
    cv2.imwrite(str(cel), plotno, [cv2.IMWRITE_JPEG_QUALITY, 85])

print("Arkusze klatek...", flush=True)
arkusz([i * 0.25 for i in range(9) if i * 0.25 < dl - 0.05], 3, W / "hook.jpg", 300)
srodki = [round((a_ + b) / 2, 2) for a_, b in zip(granice, granice[1:]) if b - a_ > 0.05]
if len(srodki) > 24:
    srodki = [srodki[round(i * (len(srodki) - 1) / 23)] for i in range(24)]
arkusz(srodki, 6, W / "ujecia.jpg", 200)
ff("-ss", "0.1", "-i", plik, "-frames:v", 1, "-vf", "scale=360:-2", W / "okladka.jpg")

# ---- 4. muzyka i mowa
bpm, mowa, glosnosc, mowa_pewna = None, "", None, False
if ma_dzwiek:
    ff("-i", plik, "-vn", "-ac", 1, "-ar", 22050, W / "_audio.wav")
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(plik), "-vn", "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr)
    glosnosc = float(m[-1]) if m else None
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
            seg = list(seg)
            mowa = " ".join(s.text.strip() for s in seg).strip()
            # mowa czy śpiew z muzyki: Whisper nie odróżnia; pewniej, gdy segmenty mają niskie no_speech_prob i nie ma powtórzeń
            slowa_ = mowa.lower().split()
            mowa_pewna = bool(seg) and sum(s.no_speech_prob for s in seg) / len(seg) < 0.3 and len(set(slowa_)) > 0.55 * len(slowa_)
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
    "ciecia_2s": sum(1 for c in ciecia if c < 2.0), "bpm": bpm, "mowa": mowa, "mowa_pewna": mowa_pewna, "glosnosc_lufs": glosnosc, "dzwiek": ma_dzwiek,
    "statystyki": st, "podpis": (info.get("description") or "")[:2200],
    "autor": info.get("uploader") or info.get("channel") or "", "url": info.get("webpage_url") or "", "konto": info.get("uploader_id") or info.get("channel_id") or "",
    "data": info.get("upload_date") or "", "rozdzielczosc": [wid.get("width"), wid.get("height")],
    "muzyka": " – ".join(x for x in (info.get("artist"), info.get("track")) if x),
}
(W / "analiza.json").write_text(json.dumps(wynik, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"Gotowe: {len(dlugosci)} ujęć, średnio {wynik['sr_ujecia']} s, BPM {bpm}, mowa: {len(mowa.split())} słów", flush=True)
