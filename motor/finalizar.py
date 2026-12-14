
"""Testa ou renderiza um episódio a partir da sua pasta."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from uuid import uuid4

from compose import FPS, amostras, compor, linha_do_tempo, publicar_descricao, quadro_amostra, saida_padrao
from som import sintetizar


def executar(*cmd, cwd=None, env=None, capturar=False):
    out = subprocess.run([str(arg) for arg in cmd], cwd=cwd, env=env,
                         capture_output=capturar, text=True, encoding="utf-8", errors="replace")
    if out.returncode:
        raise RuntimeError(f"{cmd[0]} saiu com código {out.returncode}.\n{(out.stderr or '')[-3500:]}")
    return out


def hyperframes(cache):
    env = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1",
           "HYPERFRAMES_NO_UPDATE_CHECK": "1", "HYPERFRAMES_NO_AUTO_INSTALL": "1",
           "HYPERFRAMES_EXTRACT_CACHE_DIR": str(cache)}
    env.setdefault("HYPERFRAMES_RENDER_LOCK_DIR", str(cache.parent / "hf-locks"))
    chrome = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe"
    flags = ("HYPERFRAMES_BROWSER_PATH", "PRODUCER_HEADLESS_SHELL_PATH", "PUPPETEER_EXECUTABLE_PATH")
    if chrome.is_file() and not any(env.get(nome) for nome in flags):
        env["HYPERFRAMES_BROWSER_PATH"] = str(chrome)
    padrao = Path(os.environ.get("APPDATA", "")) / "npm/node_modules/hyperframes/bin/hyperframes.mjs"
    cli = Path(os.environ.get("HYPERFRAMES_CLI") or padrao).expanduser()
    if cli.is_file() and shutil.which("node"):
        return ["node", str(cli.resolve())], env
    comando = shutil.which("hyperframes")
    if comando:
        return [comando], env
    raise FileNotFoundError("HyperFrames local indisponível. HYPERFRAMES_CLI aceita a entrada .mjs instalada.")


def probe(path, campos, stream):
    raw = executar("ffprobe", "-v", "error", "-select_streams", stream, "-show_entries",
                   "stream=" + campos, "-of", "json", path, capturar=True).stdout
    return json.loads(raw)["streams"][0]


def loudness(*args):
    out = executar("ffmpeg", "-hide_banner", "-nostats", *args, "-f", "null", "-", capturar=True)
    blocos = re.findall(r'\{\s*"input_i"[^{}]+\}', out.stderr)
    if not blocos:
        raise RuntimeError("Medição de loudness indisponível.")
    return json.loads(blocos[-1])


def mixar(voz, trilha, destino, inicio, duracao):
    FFMPEG = ["ffmpeg", "-y", "-hide_banner", "-nostats"]
    if voz:
        entradas = ["-ss", f"{inicio:.9f}", "-t", f"{duracao:.9f}", "-i", voz, "-i", trilha]
        prefixo = (
            "[0:a]aresample=48000,aformat=channel_layouts=stereo,highpass=f=60,"
            "acompressor=threshold=0.10:ratio=2:attack=10:release=140,apad,asplit[v][sc];"
            "[1:a]volume=0.28[bed];"
            "[bed][sc]sidechaincompress=threshold=0.018:ratio=6:attack=9:release=240[duck];"
            f"[v][duck]amix=inputs=2:duration=first:normalize=0,atrim=duration={duracao:.9f}[mix];"
        )
        origem = "[mix]"
        alvo = -14
    else:
        entradas, prefixo, origem, alvo = ["-i", trilha], "", "[0:a]", -19
    for pico in (-2.0, -2.7, -3.5):
        filtro = f"loudnorm=I={alvo}:TP={pico}:LRA=9"
        medir = prefixo + origem + filtro + ":print_format=json[out]"
        d = loudness(*entradas, "-filter_complex", medir, "-map", "[out]")
        medidos = ":".join(f"measured_{k.upper() if k != 'thresh' else k}={d['input_' + k]}"
                           for k in ("i", "tp", "lra", "thresh"))
        segundo = prefixo + origem + f"{filtro}:{medidos}:offset={d['target_offset']}:linear=true[out]"
        executar(*FFMPEG, *entradas, "-filter_complex", segundo, "-map", "[out]",
                 "-ar", "48000", "-c:a", "aac", "-b:a", "256k", destino, capturar=True)
        aferido = loudness("-i", destino, "-vn", "-af", filtro + ":print_format=json")
        lufs, tp = float(aferido["input_i"]), float(aferido["input_tp"])
        if abs(lufs-alvo) <= .5 and tp <= -1.5:
            print(f"Mix AAC: {lufs:.2f} LUFS, {tp:.2f} dBTP.", flush=True)
            return
    raise RuntimeError(f"Mix fora da meta: {lufs:.2f} LUFS, {tp:.2f} dBTP.")


@contextmanager
def exclusivo(pasta):
    """O sistema operacional libera o lock até em caso de interrupção."""
    pasta.mkdir(parents=True, exist_ok=True)
    with (pasta / "render.lock").open("a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Já há um render rodando para este episódio.") from exc
        yield


def renderizar(cli, env, pasta, destino, quadros):
    antes = time.perf_counter()
    executar(*cli, "render", ".", "-o", destino, "--fps", str(FPS), "--crf", "17",
             "--workers", "1", "--low-memory-mode", "--no-browser-gpu", "--no-best-effort",
             cwd=pasta, env=env)
    if quadros_video(destino) != quadros:
        raise RuntimeError(f"Render com quantidade incorreta de quadros: {destino}")
    levou = time.perf_counter() - antes
    print(f"Render de {quadros/FPS:.2f} s em {levou:.1f} s ({quadros/levou:.2f} fps).", flush=True)


def quadros_video(path):
    d = probe(path, "nb_frames,width,height,r_frame_rate,codec_name", "v:0")
    if (d["width"], d["height"], d["r_frame_rate"], d["codec_name"]) != (1920, 1080, "30/1", "h264"):
        raise ValueError(f"Formato de vídeo inesperado em {path}: {d}")
    return int(d["nb_frames"])


def chave(pasta, imagens):
    html = (pasta / "index.html").read_bytes()
    digest = sha256(html)
    midia = imagens | {m.decode("ascii") for m in re.findall(rb'src="assets/(clipe_[\da-f]+\.mp4)"', html)}
    arquivos = [p for p in (pasta / "assets").iterdir() if p.suffix not in {".jpg", ".mp4"} or p.name in midia]
    for p in sorted(arquivos):
        digest.update(p.name.encode("utf-8"))
        digest.update(p.read_bytes())
    digest.update(b"h264:1920x1080:30:crf17:v1")
    return digest.hexdigest()[:20]


def trecho_ato(ep, tempo, pasta, mont, cap, cli, env):
    inicio, fim = cap["inicio"], cap["fim"]
    ato = cap["ato"]
    cenas = [c for c in tempo["cenas"] if c["ato"] == ato]
    comp = compor(ep, tempo, mont / f"ato_{ato:02}", inicio, fim)
    ident = chave(comp, {c["imagem"] for c in cenas})
    parte = pasta / f"ato_{ato:02}_{ident}.mp4"
    if parte.is_file():
        try:
            valido = quadros_video(parte) == fim - inicio
        except (ValueError, RuntimeError, KeyError, IndexError):
            valido = False
        if valido:
            print(f"Ato {ato} reaproveitado.", flush=True)
            return parte
    parcial = parte.with_name(f"{parte.stem}.parcial-{uuid4().hex[:8]}.mp4")
    renderizar(cli, env, comp, parcial, fim-inicio)
    parcial.replace(parte)
    return parte


def mux(video, audio, destino, lista=False):
    entrada = ["-f", "concat", "-safe", "0"] if lista else []
    executar("ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *entrada, "-i", video, "-i", audio,
             "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-movflags", "+faststart", destino)


def conferir_quadros(ep, tempo, trabalho, mont, cli, env):
    pasta = compor(ep, tempo, mont / "conferencia", 0, tempo["total"])
    pontos = ",".join(f"{x/FPS:.5f}" for x in amostras(tempo))
    destino = trabalho / "quadros"
    executar(*cli, "snapshot", ".", "--at", pontos, "--no-end", "--keep",
             "--no-browser-gpu", "--output", destino, cwd=pasta, env=env)
    amostras_png = {round(float(p.stem[3:-1]) * FPS): p for p in destino.glob("at-*s.png")}
    for cena in tempo["cenas"]:
        if not cena.get("animacao"):
            continue
        origem = amostras_png[quadro_amostra(cena, tempo["misterio"])]
        componente = cena["animacao"]["componente"]
        pasta_animacoes = destino / "animacoes_revisadas"
        pasta_animacoes.mkdir(exist_ok=True)
        shutil.copyfile(origem, pasta_animacoes / f"cena_{cena['id']:03}_{componente}.png")


def previa(ep, tempo, trabalho, mont, voz, cli, env, inicio_seg):
    inicio = max(0, round(inicio_seg * FPS))
    fim = min(tempo["total"], inicio+20*FPS)
    if fim <= inicio:
        raise ValueError("Início da prévia fora do episódio.")
    pasta = compor(ep, tempo, mont / "previa", inicio, fim)
    mudo = trabalho / "previa_mudo.mp4"
    renderizar(cli, env, pasta, mudo, fim - inicio)
    trilha = sintetizar(tempo, trabalho / "previa_trilha.wav", inicio, fim)
    audio = trabalho / "previa_mix.m4a"
    mixar(voz if tempo["real"] else None, trilha, audio, inicio/FPS, (fim-inicio)/FPS)
    destino = trabalho / "previa_20s.mp4"
    mux(mudo, audio, destino)
    print(destino, flush=True)


def finalizar(ep, tempo, trabalho, mont, voz, saida, cli, env):
    duracao = tempo["total"] / FPS
    dur_voz = float(probe(voz, "duration", "a:0")["duration"])
    if abs(dur_voz - duracao) > .25:
        raise ValueError(f"Voz ({dur_voz:.2f} s) e tempos ({duracao:.2f} s) divergem.")
    faltam = [str(c["id"]) for c in tempo["cenas"]
              if c["espera_imagem"] and not (c["imagem"] or c.get("clipe"))]
    if faltam:
        raise FileNotFoundError("Faltam as imagens das cenas " + ", ".join(faltam))
    final = saida / f"{ep.name}.mp4"
    if final.exists():
        raise FileExistsError(f"A saída já existe: {final}. Use --saida para outra versão.")
    partes = [trecho_ato(ep, tempo, trabalho, mont, cap, cli, env) for cap in tempo["capitulos"]]
    arquivo = trabalho / "atos.ffconcat"
    linhas = ["ffconcat version 1.0"]
    for p, cap in zip(partes, tempo["capitulos"]):
        linhas.extend([f"file '{p.name}'", f"duration {(cap['fim']-cap['inicio'])/FPS:.9f}"])
    arquivo.write_text("\n".join(linhas)+"\n", encoding="utf-8")
    trilha = sintetizar(tempo, trabalho / "trilha_efeitos.wav")
    audio = trabalho / "mix.m4a"
    mixar(voz, trilha, audio, 0, duracao)
    parcial = final.with_name(f".{ep.name}.parcial-{uuid4().hex[:8]}.mp4")
    mux(arquivo, audio, parcial, lista=True)
    if quadros_video(parcial) != tempo["total"]:
        raise RuntimeError("A união dos atos diverge da linha do tempo.")
    if final.exists():
        raise FileExistsError(final)
    parcial.rename(final)
    print(final, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episodio", type=Path)
    parser.add_argument("--modo", choices=("quadros","previa","teste","render","descricao"), default="teste")
    parser.add_argument("--inicio", type=float, default=0, help="Início da prévia, em segundos.")
    parser.add_argument("--saida", type=Path)
    parser.add_argument("--clipes", type=Path, help="Pasta alternativa para clipes, inclusive os de teste.")
    args = parser.parse_args()
    ep = args.episodio.resolve()
    saida = args.saida.resolve() if args.saida else saida_padrao(ep)
    trabalho = ep / "video" / "trabalho"
    mont = ep / "video" / "montagem"
    voz = ep / "voz" / "voz_faixa.wav"
    tempo = linha_do_tempo(ep, exigir_voz=args.modo == "render", clipes=args.clipes)
    with exclusivo(trabalho):
        refs = publicar_descricao(tempo, saida)
        (trabalho / "fontes_roteiro.txt").write_text("\n".join(refs) + "\n", encoding="utf-8")
        print(f'{len(tempo["cenas"])} cenas / {tempo["total"]/FPS:.2f} s / voz: {tempo["real"]}', flush=True)
        if args.modo == "descricao":
            return
        cli, env = hyperframes(trabalho / "cache")
        if args.modo in ("quadros","teste"):
            conferir_quadros(ep, tempo, trabalho, mont, cli, env)
        if args.modo in ("previa","teste"):
            previa(ep, tempo, trabalho, mont, voz, cli, env, args.inicio)
        if args.modo == "render":
            finalizar(ep, tempo, trabalho, mont, voz, saida, cli, env)


if __name__ == "__main__":
    main()
