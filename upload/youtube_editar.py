"""Muda título, descrição e/ou thumbnail de um vídeo que já está no canal.

uso (a partir da raiz do repositório):
  python upload/youtube_editar.py --id ID --thumbnail capa.jpg
  python upload/youtube_editar.py --id ID --title "Novo título" --description-file descricao.txt

A thumbnail só precisa da permissão de envio (a que já existe).
Título e descrição precisam da permissão ampla do canal (escopo "youtube"); sem ela o YouTube responde 403
e este programa avisa. Nada é impresso das credenciais.
"""
import argparse
import json
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import youtube_upload as Y


def erro_curto(r):
    try:
        e = (r.json() or {}).get("error") or {}
        motivos = ", ".join(x.get("reason", "?") for x in e.get("errors", []))
        return f"{r.status} {motivos}: {e.get('message', '')}"
    except Exception:
        return str(r.status)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--title")
    ap.add_argument("--description-file")
    ap.add_argument("--thumbnail")
    a = ap.parse_args()
    cred = Y.Credenciais()
    saida = 0

    if a.thumbnail:
        p = Path(a.thumbnail)
        tipo = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
        if p.stat().st_size > 2 * 1024 * 1024:
            print("Thumbnail maior que 2 MB: não enviada.")
            return 1
        url = Y.URL_ENVIO + "/thumbnails/set?" + urllib.parse.urlencode({"videoId": a.id, "uploadType": "media"})
        r = Y.chamar_api(cred, "POST", url, p.read_bytes(), tipo, "enviar a thumbnail")
        if 200 <= r.status < 300:
            print("Thumbnail trocada:", p.name)
        else:
            print("Thumbnail NÃO trocada:", erro_curto(r))
            saida = 3

    if a.title or a.description_file:
        v = Y.consultar_video(cred, a.id)
        if not v:
            print("Não achei o vídeo.")
            return 1
        sn = v["snippet"]
        novo = {"title": a.title or sn["title"],
                "description": Path(a.description_file).read_text(encoding="utf-8").strip() if a.description_file else sn.get("description", ""),
                "categoryId": sn["categoryId"]}
        for k in ("tags", "defaultLanguage", "defaultAudioLanguage"):
            if sn.get(k):
                novo[k] = sn[k]
        if len(novo["title"]) > 100 or "<" in novo["title"] or ">" in novo["title"]:
            print("Título inválido (mais de 100 caracteres ou com < >).")
            return 1
        url = Y.URL_API + "/videos?" + urllib.parse.urlencode({"part": "snippet"})
        corpo = json.dumps({"id": a.id, "snippet": novo}, ensure_ascii=False).encode("utf-8")
        r = Y.chamar_api(cred, "PUT", url, corpo, None, "mudar título/descrição", tentativas=3)
        if 200 <= r.status < 300:
            print("Título/descrição trocados. Título agora:", (r.json().get("snippet") or {}).get("title"))
        else:
            print("Título/descrição NÃO trocados:", erro_curto(r))
            saida = 2
    return saida


if __name__ == "__main__":
    sys.exit(main())
