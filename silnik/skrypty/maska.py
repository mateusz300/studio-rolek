"""Wycinanie tła: maska osoby dla każdej klatki (MediaPipe, lokalnie, bez karty graficznej).
Użycie: python skrypty/maska.py <wideo.mp4> <maska.mkv>
Wynik: wideo w odcieniach szarości (biały = osoba), tej samej długości i liczby klatek co wejście.
Silnik używa maski do napisów i grafik „za Tobą” oraz do podmiany tła na ujęcia mieszkania."""
import subprocess, sys, json, pathlib
import numpy as np
import cv2
import mediapipe as mp

wej, wyj = sys.argv[1], sys.argv[2]
MODEL = pathlib.Path(__file__).resolve().parent.parent / "modele" / "selfie_multiclass_256x256.tflite"
info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height,r_frame_rate",
                                  "-of", "json", wej], capture_output=True, text=True).stdout)["streams"][0]
W, H = info["width"], info["height"]
w, h = W // 2, H // 2  # maska liczona w połowie rozdzielczości, potem skalowana
fps = info["r_frame_rate"]

opcje = mp.tasks.vision.ImageSegmenterOptions(
    base_options=mp.tasks.BaseOptions(model_asset_path=str(MODEL)),
    running_mode=mp.tasks.vision.RunningMode.VIDEO, output_confidence_masks=True)
seg = mp.tasks.vision.ImageSegmenter.create_from_options(opcje)

dek = subprocess.Popen(["ffmpeg", "-v", "error", "-i", wej, "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
enk = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{w}x{h}", "-r", fps, "-i", "-",
                        "-vf", f"scale={W}:{H}:flags=bicubic", "-c:v", "ffv1", "-pix_fmt", "gray", wyj], stdin=subprocess.PIPE)
poprz, i = None, 0
CO = int(__import__("os").environ.get("MASKA_CO", 2))
# MASKA_OKNA="0-2.5,10.2-12": maska tylko w tych przedziałach sekund (poza nimi czarna klatka, bez liczenia modelu)
OKNA = [tuple(map(float, o.split("-"))) for o in __import__("os").environ.get("MASKA_OKNA", "").split(",") if "-" in o]
FPSF = eval(fps)
pusta = np.zeros((h, w), np.uint8).tobytes()
while True:
    buf = dek.stdout.read(w * h * 3)
    if len(buf) < w * h * 3: break
    if OKNA and not any(a <= i / FPSF <= b for a, b in OKNA):
        enk.stdin.write(pusta); poprz = None; i += 1
        continue
    klatka = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    if i % CO == 0 or poprz is None:  # model co drugą klatkę (2x szybciej), pomiędzy wygładzenie w czasie
        wynik = seg.segment_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(klatka)), int(i * 1000 / FPSF))
        osoba = 1.0 - wynik.confidence_masks[0].numpy_view()  # klasa 0 = tło
        osoba = cv2.resize(osoba, (w, h), interpolation=cv2.INTER_LINEAR)
    # wygładzenie w czasie (mniej migotania krawędzi) i zmiękczenie brzegu
    poprz = osoba if poprz is None else 0.55 * osoba + 0.45 * poprz
    m = np.clip((poprz - 0.35) / 0.3, 0, 1)
    m = cv2.GaussianBlur(m, (0, 0), 1.2)
    enk.stdin.write((m * 255).astype(np.uint8).tobytes())
    i += 1
    if i % 150 == 0: print(f"\r  maska: {i} klatek", end="", flush=True)
seg.close()
enk.stdin.close(); enk.wait(); dek.wait()
print(f"\r  maska: {i} klatek -> {wyj}")
