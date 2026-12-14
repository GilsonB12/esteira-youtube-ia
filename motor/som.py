
"""Trilha original por síntese, em blocos de um segundo, com timbres por ato."""
import wave

import numpy as np

from compose import FPS

TAXA = 48_000
# Fundamental, BPM, graus da sequência, densidade de percussão.
ARRANJOS = [
    (36.71, 61, (0, 3, 7, 2), .64), (43.65, 77, (0, 5, 7, 12), .35),
    (41.20, 95, (0, 7, 3, 5), .86), (49.00, 82, (0, 2, 7, 9), .46),
    (55.00, 102, (0, 4, 7, 11), .72), (46.25, 73, (0, 1, 6, 3), .55),
    (38.89, 89, (0, 5, 1, 7), .84), (36.71, 54, (0, 3, 1, 7), .37),
    (43.65, 67, (0, 4, 7, 9), .23),
]


def seno(fase):
    return np.sin(2 * np.pi * fase)


def trecho(t, inicio_ato, fim_ato, arranjo):
    raiz, bpm, graus, impacto = arranjo
    x = t - inicio_ato
    passo = 60 / bpm
    nota = np.floor(x / (2 * passo)).astype(np.int64)
    freq = raiz * 4 * np.exp2(np.take(graus, nota, mode="wrap") / 12)
    fase = np.mod(x, 2 * passo)
    envelope = np.minimum(fase / .055, 1) * np.exp(-2.1 * fase)
    teclado = .013 * envelope * (seno(freq * fase) + .29 * seno(freq * 2.012 * fase))
    batida = np.mod(x, passo)
    ataque = np.minimum(batida/.024, 1)
    bumbo = .032 * impacto * ataque * seno(43*batida + 1.2*(1-np.exp(-18*batida))) * np.exp(-12*batida)
    contrafase = np.mod(x + passo*.5, passo)
    metal = seno((raiz*13+.2)*contrafase) * np.minimum(contrafase/.009,1) * np.exp(-32*contrafase)
    metal *= .005*impacto
    cama = .018*seno(raiz*x) + .011*seno(raiz*1.5*x) + .007*seno(2*raiz*x)*seno(.21*x)
    abertura = np.minimum(np.minimum(np.maximum(x, 0)/.8, np.maximum(fim_ato - t,0)/.55),1)
    pan = .17*seno(.31*x)
    troca = .019*seno(51*x + 1.8*(1-np.exp(-21*x))) * np.minimum(np.maximum(x,0)/.024,1) * np.exp(-3.8*x)
    return np.column_stack((abertura*(cama + bumbo + (teclado + metal)*(1-pan)) + troca,
                            abertura*(cama + bumbo + (teclado - metal)*(1+pan)) + troca))


def sintetizar(tempo, destino, inicio=0, fim=None):
    fim = tempo["total"] if fim is None else fim
    a0, a1 = inicio * TAXA // FPS, fim * TAXA // FPS
    atos = tempo["capitulos"]
    misterio = tempo["misterio"]
    janela = 0
    with wave.open(str(destino), "wb") as wav:
        wav.setparams((2, 2, TAXA, 0, "NONE", "not compressed"))
        for a in range(a0, a1, TAXA):
            t = np.arange(a, min(a+TAXA, a1), dtype=np.float64) / TAXA
            mix = np.zeros((len(t), 2))
            while janela + 1 < len(atos) and atos[janela]["fim"]/FPS <= t[0]:
                janela += 1
            for i in range(janela, len(atos)):
                cap = atos[i]
                comeco, final = cap["inicio"]/FPS, cap["fim"]/FPS
                if comeco > t[-1]:
                    break
                indice = (t >= comeco) & (t < final)
                mix[indice] = trecho(t[indice], comeco, final, ARRANJOS[i % len(ARRANJOS)])
            if misterio:
                x = t - misterio["revela"]/FPS
                pausa = np.where(x < 0, np.clip((-x-.18)/.63,.16,1), 1)
                mix *= pausa[:, None]
                p = np.maximum(x,0)
                ataque = np.minimum(p/.014,1) * np.exp(-4*p)
                resposta = (.11*seno(45*p + 1.45*(1-np.exp(-22*p))) +
                            .024*seno(588*p) + .015*seno(883*p)) * ataque
                mix += resposta[:, None]
            borda = np.minimum(np.clip((t-a0/TAXA)/.12,0,1), np.clip((a1/TAXA-t)/.26,0,1))
            mix *= borda[:, None]
            wav.writeframesraw((np.clip(mix,-.999,.999)*32767).astype("<i2").tobytes())
    return destino
