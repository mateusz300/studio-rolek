"""Transkrypcja słowo po słowie, lokalnie i za darmo (faster-whisper).
Użycie: python skrypty/transkrybuj.py <nagranie.mp4|.m4a> <slowa.json> [--model small|medium|large-v3]
Wynik: lista [{"slowo": "Salon", "od": 1.23, "do": 1.61}, ...] dla napisów i dla listy cięć.
Pierwsze uruchomienie pobiera model (small ok. 0,5 GB, medium ok. 1,5 GB). Po polsku "medium" jest
wyraźnie lepszy od "small"; "large-v3" najlepszy, ale wolny bez karty graficznej."""
import argparse, json, sys

p = argparse.ArgumentParser()
p.add_argument("wejscie"); p.add_argument("wyjscie")
p.add_argument("--model", default="medium")
p.add_argument("--jezyk", default="pl")
a = p.parse_args()

from faster_whisper import WhisperModel

model = WhisperModel(a.model, device="auto", compute_type="int8")
segmenty, info = model.transcribe(a.wejscie, language=a.jezyk, word_timestamps=True, vad_filter=True,
                                  initial_prompt="Mieszkanie na sprzedaż, metraż, cena, pokoje, balkon.")
slowa = []
for s in segmenty:
    for w in s.words:
        tekst = w.word.strip()
        if tekst:
            slowa.append({"slowo": tekst, "od": round(w.start, 3), "do": round(w.end, 3)})
json.dump(slowa, open(a.wyjscie, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(" ".join(w["slowo"] for w in slowa))
print(f"\n{len(slowa)} słów -> {a.wyjscie}", file=sys.stderr)
