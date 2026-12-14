#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Varredura de segredos: rode ANTES de cada commit e de cada push.

Uso (da raiz do repositório):
    python scripts/varredura_segredos.py            # olha todos os arquivos que o git rastreia ou vai rastrear
    python scripts/varredura_segredos.py --tudo     # olha todos os arquivos da pasta (ignora o .gitignore)

Sai com código 1 se achar algo parecido com chave, token, senha, e-mail ou caminho pessoal.
Nunca imprime o valor encontrado, só o arquivo, a linha e o tipo.
"""
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

PADROES = [
    ("chave de API do Google", re.compile(r"AIza[0-9A-Za-z_\-]{30,}")),
    ("client secret do Google", re.compile(r"GOCSPX-[0-9A-Za-z_\-]{10,}")),
    ("token OAuth do Google", re.compile(r"ya29\.[0-9A-Za-z_\-]{20,}")),
    ("refresh token do Google", re.compile(r"\b1//0[0-9A-Za-z_\-]{30,}")),
    ("cliente OAuth do Google", re.compile(r"\b\d{8,}-[0-9a-z]{20,}\.apps\.googleusercontent\.com")),
    ("chave sk-", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}")),
    ("token do GitHub", re.compile(r"\b(ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}")),
    ("token do npm", re.compile(r"\bnpm_[A-Za-z0-9]{30,}")),
    ("chave privada", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("token da Hugging Face", re.compile(r"\bhf_[A-Za-z0-9]{30,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("e-mail", re.compile(r"\b[A-Za-z0-9._%+\-]+@(?!users\.noreply\.github\.com)[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")),
    ("id de canal do YouTube", re.compile(r"\bUC[0-9A-Za-z_\-]{22}\b")),
    ("caminho pessoal do Windows", re.compile(r"\b[A-Za-z]:[\\/](Users|Projetos)[\\/]", re.I)),
    ("caminho pessoal do Linux/Mac", re.compile(r"/(home|Users)/[A-Za-z0-9_.\-]+/")),
    ("atribuição suspeita", re.compile(r"""(?i)\b(secret|token|password|senha|api[_-]?key)\b\s*[:=]\s*["'][^"'\s]{12,}["']""")),
]
EXTENSOES_PROIBIDAS = {".pem", ".key", ".p12", ".pfx", ".env", ".wav", ".mp3", ".mp4", ".mov", ".m4a"}
NOMES_PROIBIDOS = {"youtube_client.json", "youtube_token.json", "client_secret.json", "token.json", ".env"}


def arquivos(tudo):
    if not tudo:
        try:
            out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=RAIZ,
                                 capture_output=True, text=True, check=True).stdout.splitlines()
            return [RAIZ / x for x in out if x]
        except Exception:
            pass
    return [p for p in RAIZ.rglob("*") if p.is_file() and ".git" not in p.parts]


def main():
    tudo = "--tudo" in sys.argv
    achados = 0
    for p in arquivos(tudo):
        rel = p.relative_to(RAIZ).as_posix()
        if rel == "scripts/varredura_segredos.py":
            continue
        if p.suffix.lower() in EXTENSOES_PROIBIDAS or p.name.lower() in NOMES_PROIBIDOS or ".segredos" in p.parts:
            print(f"PROIBIDO  {rel}  (tipo de arquivo que não pode entrar no repositório)")
            achados += 1
            continue
        try:
            texto = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for n, linha in enumerate(texto.splitlines(), 1):
            for nome, pad in PADROES:
                if pad.search(linha):
                    print(f"ACHADO    {rel}:{n}  {nome}")
                    achados += 1
    print(f"\n{achados} achado(s).")
    sys.exit(1 if achados else 0)


if __name__ == "__main__":
    main()
