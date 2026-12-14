# -*- coding: utf-8 -*-
"""Junta a narração por ato (<ep>/voz/atos/atoN.wav) e gera <ep>/voz/voz_faixa.wav + tempos.json.
Alinha cada frase de <ep>/roteiro_final.json com as palavras do Whisper e avisa trechos que a voz pulou.
Uso (da raiz do repositório): python voz/montar_voz.py <pasta_do_episodio>
"""
import difflib, json, math, re, subprocess, sys, unicodedata, wave
from pathlib import Path
import numpy as np

ep = Path(sys.argv[1]).resolve()
SR, FPS, INICIO, PAUSA, PAUSA_FINAL, CAUDA = 48000, 30, 0.5, 1.1, 1.8, 8.0
r = json.loads((ep / "roteiro_final.json").read_text(encoding="utf-8"))
cenas = r["cenas"]
atos = sorted({c["ato"] for c in cenas})

def norm(t):
    t = unicodedata.normalize("NFD", t.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(ch for ch in t if unicodedata.category(ch) != "Mn"))

def ler(p):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                          "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype="<f4")

from faster_whisper import WhisperModel
modelo = WhisperModel("mobiuslabsgmbh/faster-whisper-large-v3-turbo", device="cpu", compute_type="int8")

pedacos, frases, avisos, t, n = [], [], [], INICIO, 0
for k, ato in enumerate(atos):
    wav = ep / "voz" / "atos" / f"ato{ato}.wav"
    audio = ler(wav)
    dur = len(audio) / SR
    cache = wav.with_suffix(".palavras.json")
    if cache.exists():
        ouv = json.loads(cache.read_text(encoding="utf-8"))
    else:
        segs, _ = modelo.transcribe(str(wav), language="pt", word_timestamps=True, condition_on_previous_text=False)
        ouv = [{"w": w.word.strip(), "s": w.start, "e": w.end} for s in segs for w in s.words]
        cache.write_text(json.dumps(ouv, ensure_ascii=False), encoding="utf-8")
    blocos = [(c["id"], f) for c in cenas if c["ato"] == ato for f in c["frases"]]
    palavras = [(i, p) for i, (_, f) in enumerate(blocos) for p in f.split()]
    a = [norm(p) for _, p in palavras]
    b = [norm(w["w"]) for w in ouv]
    tempos = [None] * len(a)
    for i, j, tam in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for x in range(tam):
            tempos[i + x] = (ouv[j + x]["s"], ouv[j + x]["e"])
    ancoras = sum(x is not None for x in tempos)
    i = 0
    while i < len(a):                      # buracos (números, pronúncia): reparte o tempo entre as âncoras
        if tempos[i] is not None:
            i += 1
            continue
        j = i
        while j < len(a) and tempos[j] is None:
            j += 1
        ini = tempos[i - 1][1] if i else 0.0
        fim = tempos[j][0] if j < len(a) else dur
        pesos = [len(a[x]) + 1 for x in range(i, j)]
        acc = ini
        for x, p in zip(range(i, j), pesos):
            d = max(0.0, fim - ini) * p / sum(pesos)
            tempos[x] = (acc, acc + d)
            acc += d
        # fala curta demais para o número de palavras = provável trecho pulado
        if j - i >= 8 and (fim - ini) < (j - i) * 0.17:
            avisos.append(f"ato {ato}: possível trecho pulado -> {' '.join(p for _, p in palavras[i:j])}")
        i = j
    for bi, (cena, frase) in enumerate(blocos):
        idx = [x for x, (q, _) in enumerate(palavras) if q == bi]
        n += 1
        frases.append({"id": f"s{n:03d}", "cap": cena, "tela": frase,
                       "t0": round(t + tempos[idx[0]][0], 3), "t1": round(t + tempos[idx[-1]][1], 3),
                       "palavras": [{"w": palavras[x][1], "s": round(t + tempos[x][0], 3), "e": round(t + tempos[x][1], 3)} for x in idx]})
    print(f"ato {ato}: {dur:6.1f} s, {ancoras}/{len(a)} palavras reconhecidas", flush=True)
    pedacos.append((t, audio))
    t += dur + (PAUSA_FINAL if k + 2 == len(atos) else PAUSA)

total = math.ceil((t + CAUDA) * FPS) / FPS
faixa = np.zeros(int(round(total * SR)), dtype=np.float64)
for t0, x in pedacos:
    i = int(round(t0 * SR))
    faixa[i:i + len(x)] += x
with wave.open(str(ep / "voz" / "voz_faixa.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(np.round(np.clip(faixa, -1, 1) * 32767).astype("<i2").tobytes())
(ep / "voz" / "tempos.json").write_text(json.dumps({"fonte": "voz", "dur": total, "fps": FPS, "frases": frases}, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"faixa: {total/60:.1f} min, {len(frases)} frases")
print("AVISOS:", len(avisos))
for v in avisos:
    print(" -", v[:300])
