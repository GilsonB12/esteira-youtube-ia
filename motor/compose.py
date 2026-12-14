
"""Monta janelas de uma linha do tempo de documentário a 30 fps."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import re
import shutil
import subprocess
from uuid import uuid4
from urllib.parse import urlsplit

BASE = Path(__file__).resolve().parent
RAIZ = BASE.parents[1]   # raiz do repositório (motor/ -> raiz)
FPS = 30
TIPOS = set("""gancho titulo_ato numero_gigante grafico_barras grafico_linha
linha_do_tempo mapa ficha_tecnica manchete comparacao foto frase revelacao chamada""".split())
FONTES = {
    "folha.uol.com.br": "Folha de S.Paulo",
    "lexicarbrasil.com.br": "Lexicar Brasil",
    "fapesp.br": "Pesquisa FAPESP",
    "quatrorodas.abril.com.br": "Quatro Rodas",
    "gurgelclube.org.br": "Gurgel Clube",
    "gurgel800.com.br": "Acervo Gurgel 800",
    "gurgelbrasil.com": "Gurgel Brasil",
    "planalto.gov.br": "Presidência da República",
    "repositorio.unesp.br": "Repositório Unesp",
    "inpi.gov.br": "INPI",
    "bndes.gov.br": "BNDES",
    "istoedinheiro.com.br": "IstoÉ Dinheiro",
    "exame.com": "Exame",
    "itaipu.gov.br": "Itaipu Binacional",
}


def ler(caminho):
    return json.loads(caminho.read_text(encoding="utf-8-sig"))


def nome_fonte(url):
    dominio = urlsplit(url).hostname or url
    return next((nome for sufixo, nome in FONTES.items()
                 if dominio == sufixo or dominio.endswith("." + sufixo)), dominio.removeprefix("www."))


def estimar(cenas):
    frases = []
    cursor = 0.12
    for cena in cenas:
        for frase in cena["frases"]:
            palavras = frase.split()
            if not palavras:
                continue
            fim = cursor + len(palavras) / 2.4
            frases.append({"id": f"s{len(frases) + 1:03}", "cap": cena["id"], "tela": frase,
                           "t0": cursor, "t1": fim, "palavras": []})
            cursor = fim + .12
    return {"dur": cursor + .28, "fps": FPS, "frases": frases}


def palavras(frase, inicio, fim):
    lista = frase.get("palavras") or []
    if lista:
        return [{"w": str(p["w"]), "s": float(p["s"]), "e": float(p["e"])} for p in lista]
    texto = frase["tela"].split()
    passo = (fim - inicio) / max(1, len(texto))
    return [{"w": w, "s": inicio + i * passo, "e": inicio + (i + 1) * passo}
            for i, w in enumerate(texto)]


def foto_path(ep, id_cena):
    return ep / "video" / "imagens" / f"cena_{id_cena:03}.jpg"


def linha_do_tempo(ep, exigir_voz=False, clipes=None):
    final = ep / "roteiro_final.json"
    tem_final = final.is_file()
    roteiro = ler(final if tem_final else ep / "roteiro.json")
    cenas = roteiro["cenas"]
    mapa = ep / "video" / "animacoes.json"
    tem_mapa = mapa.is_file()
    animacoes = ler(mapa) if tem_mapa else {}
    variar = tem_mapa or not tem_final
    clipes = clipes if clipes is not None else ep / "video" / "clipes"
    config = ep / "video" / "editorial.json"
    editorial = ler(config) if config.is_file() else {}
    arquivo = ep / "voz" / "tempos.json"
    wav = ep / "voz" / "voz_faixa.wav"
    real = arquivo.is_file() and wav.is_file()
    if exigir_voz and not real:
        raise FileNotFoundError("Faltam: " + ", ".join(str(p) for p in (arquivo, wav) if not p.is_file()))
    tempos = ler(arquivo) if real else estimar(cenas)
    dur = float(tempos["dur"])
    if not math.isfinite(dur) or dur <= 0 or tempos["fps"] != FPS:
        raise ValueError("tempos.json deve ter duração positiva, finita, e fps=30.")
    total = math.ceil(dur * FPS - 1e-8)
    ids = [int(c["id"]) for c in cenas]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("O roteiro precisa de cenas com IDs únicos.")
    grupos = defaultdict(list)
    for f in sorted(tempos["frases"], key=lambda f: float(f["t0"])):
        inicio, fim = float(f["t0"]), float(f["t1"])
        if not 0 <= inicio < fim <= dur + .001:
            raise ValueError(f"Tempos inválidos na frase {f['id']}.")
        ps = palavras(f, inicio, fim)
        if any(not (0 <= p["s"] <= p["e"] <= dur + .1) for p in ps):
            raise ValueError(f"Palavras fora do áudio na frase {f['id']}.")
        grupos[int(f["cap"])].append({"t0": inicio, "t1": fim, "palavras": ps})
    if set(grupos) != set(ids):
        raise ValueError(f"IDs de cena divergentes entre roteiro e tempos: {sorted(set(grupos) ^ set(ids))}")
    cortes = [0, *(math.ceil(grupos[i][0]["t0"] * FPS - 1e-8) for i in ids[1:]), total]
    if any(b <= a for a, b in zip(cortes, cortes[1:])):
        raise ValueError("Cenas fora de ordem ou sem quadros.")
    caps_roteiro = {int(c["ato"]): c["titulo"] for c in roteiro["capitulos"]}
    capitulos = []
    lista = []
    for cena, id_cena, a, b in zip(cenas, ids, cortes, cortes[1:]):
        ato = int(cena["ato"])
        if not capitulos or capitulos[-1]["ato"] != ato:
            if ato not in caps_roteiro or any(c["ato"] == ato for c in capitulos):
                raise ValueError(f"Capítulo desconhecido ou cenas não contíguas: {ato}.")
            capitulos.append({"ato": ato, "titulo": caps_roteiro[ato], "inicio": a})
        capitulos[-1]["fim"] = b
        tipo = cena["tipo_visual"]
        if tipo not in TIPOS:
            raise ValueError(f"Tipo visual desconhecido na cena {id_cena}: {tipo}.")
        fonte = (cena.get("dados") or {}).get("fonte")
        fontes = cena.get("fontes") or []
        extra = editorial.get("cenas", {}).get(str(id_cena), {})
        foto = foto_path(ep, id_cena)
        clipe = clipes / f"cena_{id_cena:03}.mp4"
        tem_clipe = clipe.is_file()
        animacao = animacoes.get(str(id_cena))
        entrada = {
            "id": id_cena, "ato": ato, "tipo": tipo, "titulo": cena["texto_tela"],
            "dados": cena.get("dados") or {}, "inicio": a, "fim": b, "frases": grupos[id_cena],
            "fontes": fontes, "fonte": fonte or (nome_fonte(fontes[0]) if fontes else ""),
            "imagem": foto.name if foto.is_file() else None, "espera_imagem": bool(cena.get("prompt_imagem")),
            "editorial": extra,
        }
        if variar or tem_clipe:
            entrada["fonte"] = (cena.get("dados") or {}).get("fonte_tela") or entrada["fonte"]
            anterior = lista[-1].get("enquadramento") if lista else None
            entrada["enquadramento"] = ((anterior + 1) if anterior is not None else id_cena) % 3
        if animacao:
            entrada["animacao"] = animacao
        if tem_clipe:
            entrada["clipe"] = str(clipe.resolve())
        lista.append(entrada)
    misterio = editorial.get("misterio")
    if misterio:
        abre = next(c for c in lista if c["id"] == misterio["cena_abertura"])
        revela = next(c for c in lista if c["id"] == misterio["cena_revelacao"])
        gatilho = re.compile(misterio["gatilho"], re.IGNORECASE)
        palavra = next((p for f in revela["frases"] for p in f["palavras"] if gatilho.search(p["w"])), None)
        if palavra is None:
            raise ValueError("Gatilho da revelação não encontrado nos tempos.")
        momento = min(revela["fim"] - 1, max(revela["inicio"], math.ceil(palavra["s"] * FPS)))
        misterio = {**misterio, "abre": abre["inicio"], "revela": momento}
    return {"titulo": roteiro["titulo"], "rotulo": editorial.get("rotulo", roteiro["titulo"]),
            "descricao": editorial.get("descricao", roteiro["titulo"]), "capitulos": capitulos,
            "cenas": lista, "total": total, "real": real, "misterio": misterio, "fps": FPS}


def amostras(tempo):
    cenas = tempo["cenas"]
    exemplos = {}
    for c in cenas:
        exemplos.setdefault(c["tipo"], c)
        if c.get("animacao"):
            exemplos.setdefault(("animacao", c["animacao"]["componente"]), c)
        if c.get("clipe"):
            exemplos.setdefault("clipe", c)
    outros = [c for c in cenas if c not in exemplos.values()]
    selecionadas = [*exemplos.values(), *random.Random(850).sample(outros, min(10, len(outros))),
                    *(c for c in cenas if c.get("animacao"))]
    return sorted({quadro_amostra(c, tempo["misterio"]) for c in selecionadas})


def quadro_amostra(cena, misterio):
    inicio, fim = cena["inicio"], cena["fim"]
    parametros = cena.get("animacao", {}).get("parametros", {})
    quadro = inicio + round(.59 * (fim - inicio))
    gatilho = parametros.get("gatilho")
    if gatilho:
        palavra = next((p for f in cena["frases"] for p in f["palavras"]
                        if gatilho.casefold() in p["w"].casefold()), None)
        if palavra:
            quadro = max(quadro, math.ceil(palavra["s"] * FPS) + FPS)
    if misterio and cena["id"] == misterio["cena_revelacao"]:
        quadro = max(quadro, misterio["revela"] + FPS)
    return min(fim - 1, quadro)


def placa_video(origem, cache, quadros):
    """Prepara o clipe mudo uma vez, com grade e ida e volta em quadros inteiros."""
    stat = origem.stat()
    assinatura = sha256(f"{origem}:{stat.st_size}:{stat.st_mtime_ns}:{quadros}:v2".encode()).hexdigest()[:20]
    destino = cache / f"clipe_{assinatura}.mp4"
    if destino.is_file():
        return destino
    cache.mkdir(parents=True, exist_ok=True)
    parcial = cache / f"{destino.stem}_{uuid4().hex[:8]}.mp4"
    tratado = parcial.with_suffix(".grade.mp4")

    def ffmpeg(*args):
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", *map(str, args)], check=True)

    filtros = ("fps=30,scale='max(1280,720*dar)':'max(720,1280/dar)':flags=lanczos,"
               "crop=1280:720,setsar=1,eq=brightness=-0.045:saturation=0.81:contrast=1.05,"
               "colorbalance=rs=.026:bs=-.022,unsharp=5:5:.25,"
               "noise=alls=3:allf=t+u:all_seed=17,vignette=PI/5")
    encode = ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-g", "30",
              "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    ffmpeg("-i", origem, "-map", "0:v:0", "-vf", filtros, "-frames:v", min(300, quadros), *encode, tratado)
    info = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                    "-show_entries", "stream=nb_frames", "-of", "csv=p=0", str(tratado)], text=True)
    n = int(info.strip())
    if n >= quadros:
        tratado.replace(destino)
        return destino
    # Segura levemente a tomada nas pontas para suavizar a troca de direção.
    if n > 2:
        faixa = n - 1
        retime = f"settb=1/30000,setpts='(N+{faixa}*.09*sin(2*PI*N/{faixa}))*1000',fps=30"
        filtro = (f"[0:v]{retime},tpad=stop_mode=clone:stop=1,trim=end_frame={n},split[a][b];"
                  f"[b]reverse,trim=start_frame=1:end_frame={n-1},setpts=PTS-STARTPTS[r];"
                  f"[a][r]concat=n=2:v=1:a=0,loop=loop=-1:size={2*n-2}:start=0,setpts=N/(30*TB)")
    else:
        filtro = f"[0:v]loop=loop=-1:size={n}:start=0,setpts=N/(30*TB)"
    ffmpeg("-i", tratado, "-filter_complex", filtro, "-frames:v", quadros, *encode, parcial)
    parcial.replace(destino)
    return destino


def compor(ep, tempo, pasta, inicio, fim):
    assets = pasta / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    cenas = [c for c in tempo["cenas"] if c["inicio"] < fim and c["fim"] > inicio]
    for arquivo in (BASE / "assets").iterdir():
        destino = assets / arquivo.name
        if not destino.is_file() or destino.read_bytes() != arquivo.read_bytes():
            shutil.copyfile(arquivo, destino)
    for c in cenas:
        if c["imagem"]:
            origem = foto_path(ep, c["id"])
            destino = assets / origem.name
            if not destino.is_file() or destino.stat().st_mtime_ns != origem.stat().st_mtime_ns:
                shutil.copy2(origem, destino)
    videos = []
    for c in cenas:
        if not c.get("clipe"):
            continue
        origem = placa_video(Path(c["clipe"]), pasta.parent / "midia", c["fim"] - c["inicio"])
        destino = assets / origem.name
        if not destino.is_file():
            shutil.copyfile(origem, destino)
        a, b = max(inicio, c["inicio"]), min(fim, c["fim"])
        videos.append(f'<video class="clip cena-video" id="clipe-{c["id"]}" src="assets/{origem.name}" '
                      f'data-start="{(a-inicio)/FPS:.9f}" data-duration="{(b-a)/FPS:.9f}" '
                      f'data-media-start="{(a-c["inicio"])/FPS:.9f}" data-track-index="0" muted playsinline></video>')
    locais = [{**c, "clipe": True} if c.get("clipe") else c for c in cenas]
    dados = {**tempo, "cenas": locais, "offset": inicio, "dur": (fim - inicio) / FPS}
    modelo = (BASE / "modelo.html").read_text(encoding="utf-8")
    css = (BASE / "visual.css").read_text(encoding="utf-8")
    js = (BASE / "motion.js").read_text(encoding="utf-8")
    geo = (BASE / "mapa.js").read_text(encoding="utf-8")
    if any("enquadramento" in c for c in cenas):
        css += (BASE / "animacoes" / "componentes.css").read_text(encoding="utf-8")
        js += (BASE / "animacoes" / "componentes.js").read_text(encoding="utf-8")
    payload = json.dumps(dados, ensure_ascii=False).replace("<", "\\u003c")
    html = (modelo.replace("__DUR__", str(dados["dur"])).replace("__CSS__", css)
            .replace("__MAPA__", geo).replace("__MOTION__", js).replace("__DADOS__", payload)
            .replace("__VIDEOS__", "\n".join(videos)))
    (pasta / "index.html").write_text(html, encoding="utf-8")
    return pasta


def saida_padrao(ep):
    origem = RAIZ / "02_edicao"
    if ep.is_relative_to(origem):
        return RAIZ / "03_prontos" / ep.relative_to(origem)
    return ep / "saida"


def publicar_descricao(tempo, pasta):
    pasta.mkdir(parents=True, exist_ok=True)
    notas = [] if tempo["real"] else ["Tempos provisórios. O motor atualiza os capítulos com a faixa de voz.", ""]
    linhas = [tempo["descricao"], "", *notas, "Capítulos"]
    for cap in tempo["capitulos"]:
        seg = cap["inicio"] // FPS
        carimbo = f"{seg // 60:02d}:{seg % 60:02d}"
        if seg >= 3600:
            carimbo = f"{seg // 3600}:{seg // 60 % 60:02d}:{seg % 60:02d}"
        linhas.append(f"{carimbo} {cap['titulo']}")
    urls = list(dict.fromkeys(url for c in tempo["cenas"] for url in c["fontes"]))
    # A descrição do YouTube comporta 5.000 caracteres. A lista integral fica ao lado da montagem.
    linhas += ["", "Fontes selecionadas"]
    por_dominio = {}
    for url in urls:
        nome = nome_fonte(url)
        por_dominio.setdefault(nome, []).append(url)
    fonte_linhas = [f"{nome} — {refs[0]}" for nome, refs in por_dominio.items()]
    for linha in fonte_linhas:
        if len("\n".join(linhas)) + len(linha) + 1 <= 4900:
            linhas.append(linha)
    (pasta / "descricao_youtube.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return urls


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episodio", type=Path)
    args = parser.parse_args()
    ep = args.episodio.resolve()
    tempo = linha_do_tempo(ep)
    pasta = ep / "video" / "montagem" / "conferencia"
    compor(ep, tempo, pasta, 0, tempo["total"])
    print(f'{len(tempo["cenas"])} cenas, {tempo["total"] / FPS:.2f} s, voz real: {tempo["real"]}.')
