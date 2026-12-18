"""Wariant „Ty w kadrze”: wycina pauzy z nagrania do kamery (cięcia tylko w ciszy).
Użycie: python skrypty/tnij_cisze.py <nagranie.mp4> <pociete.mp4> [--prog -35] [--min 0.45] [--margines 0.12]
Wypisuje listę cięć i długość przed/po. Pomyłki i powtórzenia (cięcie po tekście) zaznacza Claude
na podstawie transkrypcji i podaje je jako --usun "12.3-15.8,40.1-41.0"."""
import argparse, re, subprocess

p = argparse.ArgumentParser()
p.add_argument("wejscie"); p.add_argument("wyjscie")
p.add_argument("--prog", type=float, default=-35, help="próg ciszy w dB")
p.add_argument("--min", type=float, default=0.45, help="najkrótsza pauza do wycięcia [s]")
p.add_argument("--margines", type=float, default=0.12, help="ile ciszy zostawić przy słowach [s]")
p.add_argument("--usun", default="", help="dodatkowe fragmenty do wycięcia, np. 12.3-15.8,40.1-41")
a = p.parse_args()

dlugosc = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", a.wejscie],
                               capture_output=True, text=True).stdout)
log = subprocess.run(["ffmpeg", "-i", a.wejscie, "-af", f"silencedetect=n={a.prog}dB:d={a.min}", "-f", "null", "-"],
                     capture_output=True, text=True).stderr
starty = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
konce = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
cisze = list(zip(starty, konce + [dlugosc] * (len(starty) - len(konce))))
wyciete = [(s + a.margines, e - a.margines) for s, e in cisze if e - s > 2 * a.margines]
for frag in filter(None, a.usun.split(",")):
    s, e = map(float, frag.split("-")); wyciete.append((s, e))
wyciete.sort()

zostaw, kursor = [], 0.0
for s, e in wyciete:
    if s > kursor: zostaw.append((kursor, s))
    kursor = max(kursor, e)
if kursor < dlugosc: zostaw.append((kursor, dlugosc))

for s, e in wyciete: print(f"  wycinam {s:7.2f}-{e:7.2f}  ({e - s:.2f} s)")
po = sum(e - s for s, e in zostaw)
print(f"długość: {dlugosc:.1f} s -> {po:.1f} s, fragmentów: {len(zostaw)}")

f = []
for i, (s, e) in enumerate(zostaw):
    f.append(f"[0:v]trim={s}:{e},setpts=PTS-STARTPTS[v{i}];[0:a]atrim={s}:{e},asetpts=PTS-STARTPTS,"
             f"afade=t=in:d=0.02,afade=t=out:st={max(0, e - s - 0.02)}:d=0.02[a{i}]")
f.append("".join(f"[v{i}][a{i}]" for i in range(len(zostaw))) + f"concat=n={len(zostaw)}:v=1:a=1[v][a]")
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", a.wejscie, "-filter_complex", ";".join(f), "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", a.wyjscie], check=True)
print("zapisano:", a.wyjscie)
