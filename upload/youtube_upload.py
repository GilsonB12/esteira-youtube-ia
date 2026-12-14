#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
youtube_upload.py - envia vídeos para o YouTube pela API oficial (YouTube Data API v3).

Usa só a biblioteca padrão do Python: não precisa instalar nada.

Comandos:
  auth     autoriza este PC a usar o seu canal (abre o navegador uma vez)
  whoami   mostra qual canal está autorizado (confira antes de enviar)
  upload   envia um vídeo (o padrão é PRIVADO)
  status   mostra a situação de um vídeo já enviado (privacidade, processamento)

Arquivos de segredo (NUNCA compartilhe, nunca mande para a internet). Ficam FORA do repositório, na pasta
~/.esteira_youtube_segredos (ou na pasta indicada em ESTEIRA_SEGREDOS):
  youtube_client.json   cliente OAuth "App para computador" baixado do Google Cloud
  youtube_token.json    autorização salva pelo comando auth

Manual curto: docs/YOUTUBE_UPLOAD.md
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import json
import mimetypes
import os
import random
import re
import secrets
import socketserver
import ssl
import sys
import time
import urllib.parse
import webbrowser
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

# ---------------------------------------------------------------------------
# Endereços e pastas
# ---------------------------------------------------------------------------
PASTA_PROJETO = Path(__file__).resolve().parents[1]   # raiz do repositório (upload/ -> raiz)

# Modo de teste: SÓ para testar contra um servidor falso no próprio PC.
#   YTU_TESTE_URL_BASE=http://127.0.0.1:PORTA  troca os endereços do Google pelo servidor falso
#   YTU_PASTA_SEGREDOS=<pasta>                 pasta com segredos FALSOS (obrigatória no modo de teste)
# Só aceita endereço local, para que um token de verdade nunca vá para outro lugar.
_TESTE_BASE = os.environ.get("YTU_TESTE_URL_BASE", "").strip().rstrip("/")
MODO_TESTE = bool(_TESTE_BASE)
_ERRO_CONFIG = ""

URL_AUTORIZACAO = "https://accounts.google.com/o/oauth2/v2/auth"
if MODO_TESTE:
    _p = urllib.parse.urlsplit(_TESTE_BASE)
    if _p.scheme != "http" or _p.hostname not in ("127.0.0.1", "localhost"):
        _ERRO_CONFIG = "YTU_TESTE_URL_BASE só aceita http://127.0.0.1:PORTA (modo de teste)."
    if not os.environ.get("YTU_PASTA_SEGREDOS"):
        _ERRO_CONFIG = "No modo de teste, defina YTU_PASTA_SEGREDOS com uma pasta de segredos falsos."
    URL_TOKEN = _TESTE_BASE + "/token"
    URL_API = _TESTE_BASE + "/youtube/v3"
    URL_ENVIO = _TESTE_BASE + "/upload/youtube/v3"
    PASTA_SEGREDOS = Path(os.environ.get("YTU_PASTA_SEGREDOS") or "__sem_pasta__")
    FATOR_ESPERA = 0.01  # esperas 100x mais curtas no teste
else:
    URL_TOKEN = "https://oauth2.googleapis.com/token"
    URL_API = "https://www.googleapis.com/youtube/v3"
    URL_ENVIO = "https://www.googleapis.com/upload/youtube/v3"
    # os segredos moram FORA do repositório: um "git add" nunca os alcança
    PASTA_SEGREDOS = Path(os.environ.get("ESTEIRA_SEGREDOS") or (Path.home() / ".esteira_youtube_segredos"))
    FATOR_ESPERA = 1.0

ARQ_CLIENTE = PASTA_SEGREDOS / "youtube_client.json"
ARQ_TOKEN = PASTA_SEGREDOS / "youtube_token.json"
ARQ_ESTADO = PASTA_SEGREDOS / "youtube_envio_em_andamento.json"

# Vários canais: YT_PERFIL=<nome> usa um token separado, sem tocar no do canal principal.
_PERFIL = "".join(c for c in os.environ.get("YT_PERFIL", "") if c.isalnum())
if _PERFIL:
    ARQ_TOKEN = PASTA_SEGREDOS / f"youtube_token_{_PERFIL}.json"
    ARQ_ESTADO = PASTA_SEGREDOS / f"youtube_envio_em_andamento_{_PERFIL}.json"

# ---------------------------------------------------------------------------
# Permissões (escopos OAuth)
# ---------------------------------------------------------------------------
# youtube.upload   -> videos.insert e thumbnails.set aceitam este escopo (o mais estreito que envia).
# youtube.readonly -> só leitura: channels.list mine=true (whoami) e videos.list (conferir o envio).
# youtube          -> playlistItems.insert NÃO aceita youtube.upload; exige youtube, youtube.force-ssl
#                     ou youtubepartner (todos amplos). Por isso só é pedido com "auth --com-playlist".
ESCOPO_ENVIO = "https://www.googleapis.com/auth/youtube.upload"
ESCOPO_LEITURA = "https://www.googleapis.com/auth/youtube.readonly"
ESCOPO_CONTA = "https://www.googleapis.com/auth/youtube"
_FORCE_SSL = "https://www.googleapis.com/auth/youtube.force-ssl"
_PARTNER = "https://www.googleapis.com/auth/youtubepartner"
PODE_ENVIAR = {ESCOPO_ENVIO, ESCOPO_CONTA, _FORCE_SSL, _PARTNER}
PODE_LER = {ESCOPO_LEITURA, ESCOPO_CONTA, _FORCE_SSL, _PARTNER}
PODE_PLAYLIST = {ESCOPO_CONTA, _FORCE_SSL, _PARTNER}

# ---------------------------------------------------------------------------
# Limites
# ---------------------------------------------------------------------------
LIMITE_TITULO = 100                 # caracteres; sem < nem >
LIMITE_DESCRICAO = 5000             # bytes em UTF-8; sem < nem >
LIMITE_TAGS = 500                   # caracteres, contando vírgulas e aspas de tags com espaço
LIMITE_THUMB = 2 * 1024 * 1024      # 2 MB
LIMITE_VIDEO = 256 * 1024 ** 3      # 256 GB
UNIDADE_BLOCO = 256 * 1024          # blocos precisam ser múltiplos de 256 KB
PEDACO_LEITURA = 1024 * 1024        # lê o arquivo de 1 MB em 1 MB (nunca o arquivo inteiro)
MAX_FALHAS = 10                     # falhas seguidas sem progresso antes de desistir
TIMEOUT = 180                       # segundos sem resposta antes de considerar a conexão perdida
RETENTAVEIS = {500, 502, 503, 504}  # erros temporários do servidor (guia do envio retomável)
VALIDADE_SESSAO = 6 * 86400         # sessões de envio retomável duram cerca de uma semana

PRIVACIDADE_PT = {"private": "privado", "unlisted": "não listado", "public": "público"}

# ---------------------------------------------------------------------------
# Saída na tela, sempre sem segredos
# ---------------------------------------------------------------------------
_SEGREDOS: set = set()
_PADROES_SEGREDO = [
    (re.compile(r"ya29\.[0-9A-Za-z_\-\.]+"), "[escondido]"),           # access token do Google
    (re.compile(r"1//[0-9A-Za-z_\-]+"), "[escondido]"),                # refresh token do Google
    (re.compile(r"GOCSPX-[0-9A-Za-z_\-]+"), "[escondido]"),            # client secret
    (re.compile(r"\b4/[0-9A-Za-z_\-]{10,}"), "[escondido]"),           # código de autorização
    (re.compile(r"(?i)\b(bearer\s+)[^\s\"',;]+"), r"\1[escondido]"),   # cabeçalho Authorization
]
_PROGRESSO_ABERTO = False


def guardar_segredo(valor):
    """Registra um valor que nunca pode aparecer na tela."""
    if isinstance(valor, str) and len(valor) >= 6:
        _SEGREDOS.add(valor)


def censurar(texto) -> str:
    t = str(texto)
    for s in sorted(_SEGREDOS, key=len, reverse=True):
        t = t.replace(s, "[escondido]")
    for padrao, troca in _PADROES_SEGREDO:
        t = padrao.sub(troca, t)
    return t


def diga(texto=""):
    global _PROGRESSO_ABERTO
    if _PROGRESSO_ABERTO:
        sys.stdout.write("\n")
        _PROGRESSO_ABERTO = False
    print(censurar(texto), flush=True)


def mb(n) -> str:
    """1762879581 -> '1.681,2 MB' (formato brasileiro)."""
    s = f"{n / 1048576:,.1f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".") + " MB"


def numero(n) -> str:
    return f"{n:,}".replace(",", ".")


# ---------------------------------------------------------------------------
# Erros
# ---------------------------------------------------------------------------
class ErroUsuario(Exception):
    """Problema que se resolve do lado de cá (arquivo, opção, autorização)."""


class ErroRede(Exception):
    """Conexão caiu, demorou demais ou não abriu."""


class SessaoExpirada(Exception):
    """O servidor esqueceu a sessão de envio (404/410): é preciso recomeçar do zero."""


class EnvioInterrompido(Exception):
    """Muitas falhas seguidas; o envio pode ser retomado rodando o mesmo comando."""


DICAS = {
    "uploadLimitExceeded": "O canal atingiu o limite diário de envios do YouTube. Espere 24 horas.",
    "quotaExceeded": "Acabou a cota diária da API deste projeto do Google Cloud. Ela zera à meia-noite "
                     "do horário do Pacífico (por volta de 4h-5h da manhã em Brasília).",
    "rateLimitExceeded": "Muitas chamadas em pouco tempo. Espere alguns minutos e tente de novo.",
    "insufficientPermissions": "A autorização salva não tem a permissão necessária. Rode auth de novo "
                               "e marque todas as caixas na tela do Google.",
    "ACCESS_TOKEN_SCOPE_INSUFFICIENT": "A autorização salva não tem a permissão necessária. Rode auth "
                                       "de novo e marque todas as caixas na tela do Google.",
    "youtubeSignupRequired": "Esta conta Google ainda não tem canal no YouTube. Crie o canal em "
                             "youtube.com e rode auth de novo.",
    "accessNotConfigured": "A YouTube Data API v3 não está ativada no projeto do Google Cloud.",
    "SERVICE_DISABLED": "A YouTube Data API v3 não está ativada no projeto do Google Cloud.",
    "invalidTitle": "O título foi recusado. Confira o tamanho (até 100) e tire < e >.",
    "invalidDescription": "A descrição foi recusada. Confira o tamanho (até 5000 bytes) e tire < e >.",
    "invalidTags": "As tags foram recusadas. Encurte a lista (até 500 caracteres no total).",
    "invalidCategoryId": "Categoria inexistente. 22 = Pessoas e blogs.",
    "invalidPublishAt": "Data de agendamento recusada. Use uma data futura com fuso, "
                        "ex.: 2026-11-20T18:00:00-03:00, e --privacy private.",
    "defaultLanguageNotSet": "Defina o idioma com --language (ex.: pt-BR).",
    "forbiddenPrivacySetting": "Essa privacidade não é permitida para este vídeo/canal.",
    "invalidImage": "A imagem da thumbnail é inválida. Use JPG ou PNG de até 2 MB.",
    "uploadRateLimitExceeded": "O canal trocou thumbnails demais nas últimas horas. Tente mais tarde.",
    "playlistNotFound": "Playlist não encontrada. Confira o id (é o trecho depois de list= no link).",
    "videoNotFound": "Vídeo não encontrado. Confira o id.",
    "invalid_grant": "A autorização salva não vale mais. Rode auth de novo.",
}


class ErroAPI(Exception):
    def __init__(self, resp, contexto, dicas_extra=None):
        self.status = resp.status
        mensagem, motivos = _ler_erro(resp)
        self.motivos = motivos
        partes = [f"O servidor recusou ao {contexto} (erro {resp.status})."]
        if mensagem:
            partes.append(f"Mensagem do servidor: {mensagem}")
        if motivos:
            partes.append("Motivo: " + ", ".join(motivos))
        for m in motivos:
            dica = (dicas_extra or {}).get(m) or DICAS.get(m)
            if dica:
                partes.append("O que fazer: " + dica)
                break
        super().__init__(censurar("\n".join(partes)))


def _ler_erro(resp):
    """Extrai mensagem e motivos do corpo de erro (API do YouTube ou servidor de token)."""
    j = resp.json()
    if isinstance(j, dict):
        err = j.get("error")
        if isinstance(err, dict):
            motivos = [e.get("reason") for e in err.get("errors") or [] if isinstance(e, dict) and e.get("reason")]
            for d in err.get("details") or []:
                if isinstance(d, dict) and d.get("reason") and d["reason"] not in motivos:
                    motivos.append(d["reason"])
            return str(err.get("message") or "")[:600], motivos
        if isinstance(err, str):
            return str(j.get("error_description") or err)[:600], [err]
    texto = resp.corpo[:600].decode("utf-8", "replace")
    texto = re.sub(r"<[^>]+>", " ", texto)
    return " ".join(texto.split())[:300], []


# ---------------------------------------------------------------------------
# HTTP (http.client: não segue redirecionamentos, então a resposta 308 chega intacta)
# ---------------------------------------------------------------------------
class Resposta:
    def __init__(self, status, cabecalhos, corpo):
        self.status = status
        self.cabecalhos = {k.lower(): v for k, v in cabecalhos}
        self.corpo = corpo or b""

    def json(self):
        try:
            return json.loads(self.corpo.decode("utf-8")) if self.corpo else {}
        except (ValueError, UnicodeDecodeError):
            return None


def _descrever_erro_rede(e) -> str:
    if isinstance(e, ssl.SSLCertVerificationError):
        return "o certificado HTTPS não foi aceito (antivírus ou proxy interceptando?)"
    if isinstance(e, TimeoutError):
        return "o servidor demorou demais para responder"
    if isinstance(e, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError,
                      http.client.RemoteDisconnected, http.client.IncompleteRead)):
        return "a conexão foi interrompida"
    if isinstance(e, ConnectionRefusedError):
        return "a conexão foi recusada"
    if e.__class__.__name__ == "gaierror":
        return "sem internet (não achei o servidor)"
    return f"falha de rede: {e.__class__.__name__}"


def _abrir_conexao(url, timeout=TIMEOUT):
    p = urllib.parse.urlsplit(url)
    if p.scheme == "https":
        conn = http.client.HTTPSConnection(p.hostname, p.port or 443, timeout=timeout,
                                           context=ssl.create_default_context())
    elif p.scheme == "http" and MODO_TESTE and p.hostname in ("127.0.0.1", "localhost"):
        conn = http.client.HTTPConnection(p.hostname, p.port or 80, timeout=timeout)
    else:
        raise ErroUsuario("Endereço inesperado: o programa só conversa com o Google por https.")
    caminho = (p.path or "/") + (("?" + p.query) if p.query else "")
    return conn, caminho


def requisicao(metodo, url, cabecalhos=None, corpo=None, timeout=TIMEOUT) -> Resposta:
    if isinstance(corpo, str):
        corpo = corpo.encode("utf-8")
    conn, caminho = _abrir_conexao(url, timeout)
    try:
        cab = dict(cabecalhos or {})
        if corpo is not None:
            cab.setdefault("Content-Length", str(len(corpo)))
        conn.request(metodo, caminho, body=corpo, headers=cab)
        r = conn.getresponse()
        return Resposta(r.status, r.getheaders(), r.read())
    except (OSError, http.client.HTTPException) as e:
        raise ErroRede(_descrever_erro_rede(e)) from None
    finally:
        conn.close()


def _ler_retry_after(resp):
    v = resp.cabecalhos.get("retry-after")
    try:
        return float(v) if v else None
    except ValueError:
        return None


def esperar(tentativa, motivo="", retry_after=None, maximo=MAX_FALHAS):
    """Espera crescente (1, 2, 4 ... 64 s) com um pouco de sorteio, como o Google recomenda."""
    s = min(64.0, 2.0 ** (tentativa - 1)) + random.uniform(0, 1)
    if retry_after:
        s = max(s, min(retry_after, 300))
    if motivo:
        diga(f"  {motivo}. Tentando de novo em {s:.0f} s (tentativa {tentativa} de {maximo})...")
    time.sleep(s * FATOR_ESPERA)


# ---------------------------------------------------------------------------
# Credenciais (cliente OAuth + token salvo)
# ---------------------------------------------------------------------------
def _ler_json(caminho):
    with open(caminho, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def _gravar_json(caminho, dados):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_name(caminho.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(tmp, caminho)


def carregar_cliente():
    if not ARQ_CLIENTE.is_file():
        raise ErroUsuario(
            f"Não achei o arquivo do cliente OAuth em {ARQ_CLIENTE}.\n"
            "  No Google Cloud (seu projeto): APIs e serviços > Credenciais > "
            "ID do cliente OAuth do tipo 'App para computador' > baixar o JSON,\n"
            "  e salve com o nome youtube_client.json nessa pasta.")
    try:
        dados = _ler_json(ARQ_CLIENTE)
    except (OSError, ValueError):
        raise ErroUsuario(f"O arquivo {ARQ_CLIENTE.name} não é um JSON válido. Baixe de novo no Google Cloud.") from None
    if "installed" not in dados:
        if "web" in dados:
            raise ErroUsuario("Esse JSON é de um cliente do tipo 'Aplicativo da Web'. No Google Cloud, crie um "
                              "'ID do cliente OAuth' do tipo 'App para computador' e baixe o JSON dele.")
        raise ErroUsuario(f"O arquivo {ARQ_CLIENTE.name} não parece um cliente OAuth do Google (falta 'installed').")
    c = dados["installed"]
    cid, segredo = c.get("client_id"), c.get("client_secret")
    guardar_segredo(segredo)
    if not cid:
        raise ErroUsuario(f"O arquivo {ARQ_CLIENTE.name} não tem client_id. Baixe de novo no Google Cloud.")
    return {"client_id": cid, "client_secret": segredo}


class Credenciais:
    def __init__(self):
        self.cliente = carregar_cliente()
        if not ARQ_TOKEN.is_file():
            raise ErroUsuario("Este PC ainda não foi autorizado. Rode primeiro:  python upload/youtube_upload.py auth")
        try:
            self.dados = _ler_json(ARQ_TOKEN)
        except (OSError, ValueError):
            raise ErroUsuario("O arquivo de autorização está corrompido. Rode auth de novo.") from None
        guardar_segredo(self.dados.get("refresh_token"))
        guardar_segredo(self.dados.get("access_token"))
        if not self.dados.get("refresh_token"):
            raise ErroUsuario("A autorização salva está incompleta. Rode auth de novo.")
        if self.dados.get("client_id") and self.dados["client_id"] != self.cliente["client_id"]:
            raise ErroUsuario("A autorização salva foi feita com outro cliente OAuth (o youtube_client.json "
                              "mudou). Rode auth de novo.")

    @property
    def escopos(self) -> set:
        return set((self.dados.get("escopo") or "").split())

    def token_acesso(self) -> str:
        if not self.dados.get("access_token") or time.time() > float(self.dados.get("expira_em", 0)) - 300:
            self.renovar()
        return self.dados["access_token"]

    def renovar(self):
        """Pega um access token novo usando o refresh token (sem abrir o navegador)."""
        campos = {"client_id": self.cliente["client_id"], "grant_type": "refresh_token",
                  "refresh_token": self.dados["refresh_token"]}
        if self.cliente.get("client_secret"):
            campos["client_secret"] = self.cliente["client_secret"]
        corpo = urllib.parse.urlencode(campos)
        motivo = ""
        for n in range(1, 6):
            try:
                r = requisicao("POST", URL_TOKEN, {"Content-Type": "application/x-www-form-urlencoded"}, corpo, timeout=60)
            except ErroRede as e:
                motivo = f"Não consegui renovar a autorização ({e})"
            else:
                if r.status == 200:
                    break
                if r.status >= 500:
                    motivo = f"Erro {r.status} no servidor de autorização do Google"
                else:
                    j = r.json() or {}
                    if isinstance(j, dict) and j.get("error") == "invalid_grant":
                        raise ErroUsuario(
                            "A autorização salva não vale mais: foi revogada, ficou 6 meses sem uso ou o app "
                            "está em modo 'Teste' no Google Cloud (nesse modo vence em 7 dias).\n"
                            "  Rode de novo:  python upload/youtube_upload.py auth")
                    raise ErroAPI(r, "renovar a autorização")
            if n < 5:
                esperar(n, motivo, maximo=5)
        else:
            raise ErroUsuario(f"{motivo}. Confira a internet e tente de novo.")
        j = r.json() or {}
        token = j.get("access_token") if isinstance(j, dict) else None
        if not token:
            raise ErroUsuario("O Google não devolveu um token novo. Rode auth de novo.")
        guardar_segredo(token)
        self.dados["access_token"] = token
        self.dados["expira_em"] = time.time() + int(j.get("expires_in") or 3600)
        if j.get("scope"):
            self.dados["escopo"] = j["scope"]
        if j.get("refresh_token"):  # o Google pode trocar o refresh token
            guardar_segredo(j["refresh_token"])
            self.dados["refresh_token"] = j["refresh_token"]
        _gravar_json(ARQ_TOKEN, self.dados)


def chamar_api(cred, metodo, url, corpo=None, tipo=None, contexto="falar com o YouTube", tentativas=5):
    """Chamada comum com token, renovação em 401 e repetição em erro de rede/5xx."""
    renovou = False
    motivo = ""
    n = 0
    while n < tentativas:
        n += 1
        cab = {"Authorization": "Bearer " + cred.token_acesso()}
        if corpo is not None:
            cab["Content-Type"] = tipo or "application/json; charset=UTF-8"
        try:
            r = requisicao(metodo, url, cab, corpo)
        except ErroRede as e:
            motivo = f"Falha de conexão ({e})"
        else:
            if r.status == 401 and not renovou:
                cred.renovar()
                renovou = True
                n -= 1
                continue
            if r.status not in RETENTAVEIS:
                return r
            motivo = f"Erro {r.status} no servidor do YouTube"
        if n < tentativas:
            esperar(n, motivo, maximo=tentativas)
    raise ErroUsuario(f"Não consegui {contexto} depois de {tentativas} tentativas ({motivo}). "
                      "Confira a internet e tente de novo.")


# ---------------------------------------------------------------------------
# auth: fluxo OAuth de app instalado (redirecionamento local + PKCE)
# ---------------------------------------------------------------------------
def gerar_pkce():
    verificador = secrets.token_urlsafe(64)  # 86 caracteres de A-Z a-z 0-9 - _  (permitido: 43 a 128)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    return verificador, desafio


class _ServidorLocal(HTTPServer):
    def server_bind(self):
        # Pula o getfqdn() do HTTPServer, que pode demorar no Windows.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]


def fluxo_autorizacao(cliente, escopos, abrir=None, espera_max=300):
    """Abre o navegador, recebe o código em http://127.0.0.1:<porta>, troca por token e salva."""
    abrir = abrir or webbrowser.open
    verificador, desafio = gerar_pkce()
    estado = secrets.token_urlsafe(24)
    guardar_segredo(verificador)
    recebido = {}

    class Retorno(BaseHTTPRequestHandler):
        timeout = 10  # conexões paradas do navegador não travam o servidor

        def log_message(self, formato, *args):  # NUNCA registrar a URL: ela traz o código
            pass

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if q.get("state", [""])[0] != estado:
                self._pagina(404, "Página não encontrada.")
                return
            if q.get("code"):
                recebido["codigo"] = q["code"][0]
                guardar_segredo(recebido["codigo"])
                self._pagina(200, "Pronto! Autorização recebida. Pode fechar esta aba e voltar.")
            else:
                recebido["erro"] = q.get("error", ["desconhecido"])[0]
                self._pagina(200, "A autorização não foi concedida. Pode fechar esta aba.")

        def _pagina(self, status, texto):
            html = ("<!doctype html><html><head><meta charset='utf-8'><title>YouTube upload</title></head>"
                    "<body style='font-family:sans-serif;padding:40px'><h2>" + texto + "</h2></body></html>").encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(html)

    servidor = _ServidorLocal(("127.0.0.1", 0), Retorno)
    servidor.timeout = 1
    try:
        redirecionamento = f"http://127.0.0.1:{servidor.server_address[1]}"
        params = {
            "client_id": cliente["client_id"],
            "redirect_uri": redirecionamento,
            "response_type": "code",
            "scope": " ".join(escopos),
            "code_challenge": desafio,
            "code_challenge_method": "S256",
            "state": estado,
            "access_type": "offline",
            "prompt": "consent",
        }
        url = URL_AUTORIZACAO + "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        diga("Abrindo o navegador na tela de permissão do Google...")
        diga("  1. Escolha a conta Google do canal (se pedir, escolha o CANAL certo).")
        diga("  2. Se aparecer 'O Google não verificou este app', clique em 'Avançado' e depois em continuar.")
        diga("  3. Marque TODAS as caixas de permissão e clique em Continuar.")
        try:
            aberto = abrir(url)
        except Exception:
            aberto = False
        if not aberto:
            diga("Não consegui abrir o navegador sozinho.")
        diga("Se o navegador não abriu, copie e cole este endereço nele:")
        diga(url)
        diga(f"Esperando a resposta (até {max(1, espera_max // 60)} minutos)...")
        limite = time.monotonic() + espera_max
        while not recebido and time.monotonic() < limite:
            servidor.handle_request()
    finally:
        servidor.server_close()

    if not recebido:
        raise ErroUsuario(f"Passaram {max(1, espera_max // 60)} minutos sem resposta do navegador. Rode auth de novo.")
    if "erro" in recebido:
        if recebido["erro"] == "access_denied":
            raise ErroUsuario("A permissão foi recusada (ou a tela foi fechada). Rode auth de novo e clique em Continuar.")
        raise ErroUsuario(f"O Google devolveu o erro '{recebido['erro']}'. Rode auth de novo.")

    campos = {"client_id": cliente["client_id"], "code": recebido["codigo"], "code_verifier": verificador,
              "grant_type": "authorization_code", "redirect_uri": redirecionamento}
    if cliente.get("client_secret"):
        campos["client_secret"] = cliente["client_secret"]
    try:
        r = requisicao("POST", URL_TOKEN, {"Content-Type": "application/x-www-form-urlencoded"},
                       urllib.parse.urlencode(campos), timeout=60)
    except ErroRede as e:
        raise ErroUsuario(f"Não consegui falar com o Google para concluir a autorização ({e}).") from None
    if r.status != 200:
        raise ErroAPI(r, "concluir a autorização")
    j = r.json() or {}
    token, refresh = j.get("access_token"), j.get("refresh_token")
    guardar_segredo(token)
    guardar_segredo(refresh)
    if not token or not refresh:
        raise ErroUsuario("O Google não devolveu a autorização completa (sem refresh token). Remova o acesso "
                          "do app em myaccount.google.com/permissions e rode auth de novo.")
    dados = {
        "refresh_token": refresh,
        "access_token": token,
        "expira_em": time.time() + int(j.get("expires_in") or 3600),
        "escopo": j.get("scope") or " ".join(escopos),
        "client_id": cliente["client_id"],
        "autorizado_em": datetime.now().isoformat(timespec="seconds"),
    }
    _gravar_json(ARQ_TOKEN, dados)
    return dados


def cmd_auth(args):
    if MODO_TESTE:
        raise ErroUsuario("O comando auth não roda no modo de teste (ele abriria o navegador).")
    cliente = carregar_cliente()
    escopos = [ESCOPO_ENVIO, ESCOPO_LEITURA] + ([ESCOPO_CONTA] if args.com_playlist else [])
    if ARQ_TOKEN.is_file():
        diga("(Já existe uma autorização salva; ela será substituída pela nova.)")
    dados = fluxo_autorizacao(cliente, escopos)
    concedidos = set(dados["escopo"].split())
    diga(f"\nAutorização salva em {ARQ_TOKEN}")
    if not concedidos & PODE_ENVIAR:
        diga("ATENÇÃO: a caixa 'enviar vídeos' (youtube.upload) não foi marcada. Sem ela não dá para enviar.\n"
             "  Rode auth de novo e marque todas as caixas.")
    if args.com_playlist and not concedidos & PODE_PLAYLIST:
        diga("ATENÇÃO: a permissão de playlist não foi marcada. Enviar funciona, mas --playlist não.")
    if not concedidos & PODE_LER:
        diga("ATENÇÃO: a permissão de ver o canal não foi marcada; whoami e a conferência pós-envio não vão funcionar.")
        return 0
    diga("")
    cred = Credenciais()
    mostrar_canal(cred)
    return 0


# ---------------------------------------------------------------------------
# whoami e status
# ---------------------------------------------------------------------------
def _descrever_permissoes(esc):
    def sim(conj):
        return "sim" if esc & conj else "não"
    return (f"enviar vídeo e thumbnail: {sim(PODE_ENVIAR)} | ler o canal: {sim(PODE_LER)} | "
            f"pôr em playlist: {sim(PODE_PLAYLIST)}")


def mostrar_canal(cred):
    if cred.escopos and not cred.escopos & PODE_LER:
        raise ErroUsuario("A autorização não inclui a permissão de ver o canal. Rode auth de novo e marque todas as caixas.")
    url = URL_API + "/channels?" + urllib.parse.urlencode({"part": "snippet,status", "mine": "true"})
    r = chamar_api(cred, "GET", url, contexto="ler o seu canal")
    if r.status != 200:
        raise ErroAPI(r, "ler o seu canal")
    itens = (r.json() or {}).get("items") or []
    if not itens:
        raise ErroUsuario("A conta autorizada não tem canal do YouTube (ou foi escolhida a conta errada). "
                          "Rode auth de novo e escolha o canal certo.")
    longos = {"allowed": "permitido", "eligible": "ainda não (verifique o canal por telefone em youtube.com/verify)",
              "disallowed": "não permitido"}
    for c in itens:
        sn, st = c.get("snippet") or {}, c.get("status") or {}
        diga(f"Canal autorizado: {sn.get('title', '?')}")
        diga(f"  id do canal: {c.get('id', '?')}")
        if sn.get("customUrl"):
            diga(f"  endereço: https://www.youtube.com/{sn['customUrl']}")
        diga(f"  link: https://www.youtube.com/channel/{c.get('id', '')}")
        if st.get("longUploadsStatus"):
            diga("  vídeos com mais de 15 min: " + longos.get(st["longUploadsStatus"], st["longUploadsStatus"]))
    diga("Permissões salvas: " + _descrever_permissoes(cred.escopos))


def cmd_whoami(args):
    mostrar_canal(Credenciais())
    return 0


def consultar_video(cred, video_id):
    url = URL_API + "/videos?" + urllib.parse.urlencode({"part": "snippet,status,processingDetails", "id": video_id})
    r = chamar_api(cred, "GET", url, contexto="consultar o vídeo")
    if r.status != 200:
        raise ErroAPI(r, "consultar o vídeo")
    itens = (r.json() or {}).get("items") or []
    return itens[0] if itens else None


def mostrar_status_video(v):
    sn, st, pr = v.get("snippet") or {}, v.get("status") or {}, v.get("processingDetails") or {}
    priv = st.get("privacyStatus")
    diga(f"Vídeo: {sn.get('title', '?')}")
    diga(f"  id: {v.get('id')}   link: https://youtu.be/{v.get('id')}")
    diga(f"  privacyStatus (servidor): {priv} ({PRIVACIDADE_PT.get(priv, '?')})")
    if st.get("publishAt"):
        diga(f"  agendado para (UTC): {st['publishAt']}")
    diga(f"  uploadStatus: {st.get('uploadStatus', '?')}")
    if st.get("failureReason"):
        diga(f"  motivo da falha: {st['failureReason']}")
    if st.get("rejectionReason"):
        diga(f"  motivo da recusa: {st['rejectionReason']}")
    if pr.get("processingStatus"):
        diga(f"  processamento: {pr['processingStatus']}")
    if "containsSyntheticMedia" in st:
        diga(f"  rótulo de conteúdo sintético (IA): {'sim' if st['containsSyntheticMedia'] else 'não'}")
    if "selfDeclaredMadeForKids" in st:
        diga(f"  feito para crianças: {'sim' if st['selfDeclaredMadeForKids'] else 'não'}")


def cmd_status(args):
    cred = Credenciais()
    v = consultar_video(cred, args.id)
    if not v:
        raise ErroUsuario("Não achei esse vídeo. Confira o id (o trecho depois de youtu.be/).")
    mostrar_status_video(v)
    return 0


# ---------------------------------------------------------------------------
# upload: validação
# ---------------------------------------------------------------------------
@dataclass
class Plano:
    arquivo: Path
    tamanho: int
    mtime_ns: int
    mime: str
    bloco: int
    privacidade: str
    metadados: dict
    titulo: str
    descricao: str
    tags: list
    publish_at: str | None = None
    publish_at_original: str | None = None
    thumb: Path | None = None
    thumb_tipo: str | None = None
    thumb_tamanho: int = 0
    playlist: str | None = None
    avisos: list = field(default_factory=list)


def tamanho_tags(tags) -> int:
    """Regra do YouTube: vírgulas contam, e tag com espaço conta com as aspas."""
    return sum(len(t) + (2 if " " in t else 0) for t in tags) + max(0, len(tags) - 1)


def ler_data_publicacao(texto):
    t = texto.strip()
    if t[-1:] in ("Z", "z"):
        t = t[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(t)
    except ValueError:
        raise ValueError("data inválida") from None
    if dt.tzinfo is None:
        raise ValueError("falta o fuso horário")
    utc = dt.astimezone(timezone.utc)
    if utc <= datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError("a data já passou (ou é daqui a menos de 5 minutos)")
    return utc.strftime("%Y-%m-%dT%H:%M:%SZ")


def montar_plano(args) -> Plano:
    problemas, avisos = [], []

    # vídeo
    arq = Path(args.file).expanduser()
    tamanho = mtime = 0
    if not arq.is_file():
        problemas.append(f"Não achei o vídeo: {arq}")
    else:
        arq = arq.resolve()
        st = arq.stat()
        tamanho, mtime = st.st_size, st.st_mtime_ns
        if tamanho == 0:
            problemas.append("O arquivo de vídeo está vazio.")
        elif tamanho > LIMITE_VIDEO:
            problemas.append("O vídeo passa de 256 GB, o máximo do YouTube.")
        if arq.suffix.lower() not in (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".wmv", ".flv", ".mpg", ".mpeg", ".3gp"):
            avisos.append(f"A extensão {arq.suffix or '(nenhuma)'} não parece de vídeo.")
    tipo = mimetypes.guess_type(arq.name)[0] or ""
    mime = tipo if tipo.startswith("video/") else "application/octet-stream"

    # título
    titulo = (args.title or "").strip()
    if not titulo:
        problemas.append("O título está vazio.")
    elif len(titulo) > LIMITE_TITULO:
        problemas.append(f"O título tem {len(titulo)} caracteres; o máximo é {LIMITE_TITULO}.")
    if "<" in titulo or ">" in titulo:
        problemas.append("O título não pode ter os caracteres < ou >.")

    # descrição
    descricao = ""
    if args.description_file:
        p = Path(args.description_file).expanduser()
        if not p.is_file():
            problemas.append(f"Não achei o arquivo de descrição: {p}")
        else:
            try:
                descricao = p.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                problemas.append(f"O arquivo de descrição não está em UTF-8: {p} (salve como UTF-8).")
            descricao = re.sub(r"\r*\n|\r", "\n", descricao).strip()
            nb = len(descricao.encode("utf-8"))
            if nb > LIMITE_DESCRICAO:
                problemas.append(f"A descrição tem {numero(nb)} bytes; o máximo é {LIMITE_DESCRICAO} "
                                 "(letras com acento contam 2 bytes).")
            if "<" in descricao or ">" in descricao:
                problemas.append("A descrição não pode ter os caracteres < ou >.")

    # tags
    tags, vistas = [], set()
    for t in (args.tags or "").split(","):
        t = " ".join(t.split())
        if t and t.lower() not in vistas:
            vistas.add(t.lower())
            tags.append(t)
    if any("<" in t or ">" in t for t in tags):
        problemas.append("As tags não podem ter os caracteres < ou >.")
    if tamanho_tags(tags) > LIMITE_TAGS:
        problemas.append(f"As tags somam {tamanho_tags(tags)} caracteres; o máximo é {LIMITE_TAGS} "
                         "(vírgulas contam, e tag com espaço conta 2 a mais).")

    # privacidade e agendamento
    privacidade = args.privacy
    publish_at = None
    if args.publish_at:
        if privacidade != "private":
            problemas.append("--publish-at (agendamento) só funciona com --privacy private: o vídeo fica "
                             "privado e vira público sozinho na data.")
        try:
            publish_at = ler_data_publicacao(args.publish_at)
        except ValueError as e:
            problemas.append(f"--publish-at '{args.publish_at}': {e}. Use o formato 2026-11-20T18:00:00-03:00.")

    # categoria e idioma
    if not re.fullmatch(r"\d{1,3}", args.category or ""):
        problemas.append("--category precisa ser um número (22 = Pessoas e blogs).")
    if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", args.language or ""):
        problemas.append("--language precisa ser um código de idioma, como pt-BR.")

    # thumbnail
    thumb = thumb_tipo = None
    thumb_tamanho = 0
    if args.thumbnail:
        p = Path(args.thumbnail).expanduser()
        if not p.is_file():
            problemas.append(f"Não achei a thumbnail: {p}")
        else:
            thumb = p.resolve()
            thumb_tamanho = p.stat().st_size
            if p.suffix.lower() not in (".jpg", ".jpeg", ".png"):
                problemas.append("A thumbnail precisa ser .jpg ou .png.")
            if thumb_tamanho > LIMITE_THUMB:
                problemas.append(f"A thumbnail tem {mb(thumb_tamanho)}; o máximo é 2 MB.")
            with open(p, "rb") as f:
                cab = f.read(8)
            if cab.startswith(b"\xff\xd8\xff"):
                thumb_tipo = "image/jpeg"
            elif cab.startswith(b"\x89PNG\r\n\x1a\n"):
                thumb_tipo = "image/png"
            else:
                problemas.append("A thumbnail não parece ser uma imagem JPG ou PNG de verdade.")

    # playlist (aceita o id ou o link inteiro)
    playlist = None
    if args.playlist:
        v = args.playlist.strip()
        if "list=" in v:
            v = urllib.parse.parse_qs(urllib.parse.urlsplit(v).query).get("list", [""])[0]
        if re.fullmatch(r"[A-Za-z0-9_\-]{10,64}", v):
            playlist = v
        else:
            problemas.append("O id da playlist parece errado (é o trecho depois de list= no link, ex.: PL...).")

    # tamanho do bloco
    bloco = int(round((args.bloco_mb or 0) * 1024 * 1024))
    if bloco < UNIDADE_BLOCO or bloco % UNIDADE_BLOCO:
        problemas.append("--bloco-mb precisa ser múltiplo de 0,25 (ex.: 8, 16, 32).")

    if problemas:
        raise ErroUsuario("Nada foi enviado. Encontrei estes problemas:\n" + "\n".join(f"  - {x}" for x in problemas))

    snippet = {"title": titulo, "description": descricao, "categoryId": args.category,
               "defaultLanguage": args.language, "defaultAudioLanguage": args.language}
    if tags:
        snippet["tags"] = tags
    status = {"privacyStatus": privacidade, "selfDeclaredMadeForKids": bool(args.made_for_kids),
              "containsSyntheticMedia": bool(args.synthetic)}
    if publish_at:
        status["publishAt"] = publish_at
    return Plano(arquivo=arq, tamanho=tamanho, mtime_ns=mtime, mime=mime, bloco=bloco, privacidade=privacidade,
                 metadados={"snippet": snippet, "status": status}, titulo=titulo, descricao=descricao, tags=tags,
                 publish_at=publish_at, publish_at_original=args.publish_at, thumb=thumb, thumb_tipo=thumb_tipo,
                 thumb_tamanho=thumb_tamanho, playlist=playlist, avisos=avisos)


def mostrar_plano(pl: Plano, args):
    blocos = -(-pl.tamanho // pl.bloco)
    linhas_desc = pl.descricao.count("\n") + 1 if pl.descricao else 0
    inicio_desc = pl.descricao.split("\n", 1)[0][:70] if pl.descricao else ""
    diga("O que será enviado:")
    diga(f"  Arquivo:      {pl.arquivo}")
    diga(f"                {mb(pl.tamanho)} ({numero(pl.tamanho)} bytes), tipo {pl.mime}")
    diga(f"  Título:       {pl.titulo}  ({len(pl.titulo)} de {LIMITE_TITULO} caracteres)")
    if pl.descricao:
        diga(f"  Descrição:    {numero(len(pl.descricao.encode('utf-8')))} de {LIMITE_DESCRICAO} bytes, "
             f"{linhas_desc} linhas; começa com: \"{inicio_desc}\"")
    else:
        diga("  Descrição:    (vazia)")
    if pl.tags:
        diga(f"  Tags:         {len(pl.tags)} tags ({tamanho_tags(pl.tags)} de {LIMITE_TAGS} caracteres)")
    else:
        diga("  Tags:         (nenhuma)")
    diga(f"  Privacidade:  {pl.privacidade} ({PRIVACIDADE_PT[pl.privacidade]})")
    if pl.publish_at:
        diga(f"  Agendado:     {pl.publish_at_original}  (= {pl.publish_at} em UTC)")
    diga(f"  Categoria:    {args.category}    Idioma: {args.language}")
    diga(f"  Feito para crianças: {'sim' if args.made_for_kids else 'não'}    "
         f"Rótulo de conteúdo sintético (IA): {'sim' if args.synthetic else 'não'}")
    diga(f"  Thumbnail:    {pl.thumb} ({mb(pl.thumb_tamanho)}, {pl.thumb_tipo})" if pl.thumb else "  Thumbnail:    (nenhuma)")
    diga(f"  Playlist:     {pl.playlist}" if pl.playlist else "  Playlist:     (nenhuma)")
    diga(f"  Envio retomável em blocos de {mb(pl.bloco)} ({blocos} blocos)")
    for a in pl.avisos:
        diga(f"  ATENÇÃO: {a}")


def mostrar_situacao_credenciais(pl: Plano):
    diga("\nAutorização:")
    diga(f"  cliente OAuth ({ARQ_CLIENTE.name}): " + ("encontrado" if ARQ_CLIENTE.is_file() else "FALTA"))
    if not ARQ_TOKEN.is_file():
        diga("  ATENÇÃO: este PC ainda não foi autorizado. Antes do envio de verdade, rode:  "
             "python upload/youtube_upload.py auth" + (" --com-playlist" if pl.playlist else ""))
        return
    try:
        dados = _ler_json(ARQ_TOKEN)
    except (OSError, ValueError):
        diga("  ATENÇÃO: o arquivo de autorização está corrompido. Rode auth de novo.")
        return
    guardar_segredo(dados.get("refresh_token"))
    guardar_segredo(dados.get("access_token"))
    esc = set((dados.get("escopo") or "").split())
    diga("  autorização salva: sim; " + _descrever_permissoes(esc))
    if esc and not esc & PODE_ENVIAR:
        diga("  ATENÇÃO: falta a permissão de enviar vídeos. Rode auth de novo.")
    if pl.playlist and esc and not esc & PODE_PLAYLIST:
        diga("  ATENÇÃO: falta a permissão de playlist. Rode:  python upload/youtube_upload.py auth --com-playlist")


def checar_escopos(cred, pl: Plano):
    esc = cred.escopos
    if not esc:
        return
    if not esc & PODE_ENVIAR:
        raise ErroUsuario("A autorização salva não inclui a permissão de enviar vídeos. Rode auth de novo e "
                          "marque todas as caixas na tela do Google.")
    if pl.playlist and not esc & PODE_PLAYLIST:
        raise ErroUsuario("Nada foi enviado: para pôr na playlist é preciso a permissão ampla do YouTube.\n"
                          "  Rode:  python upload/youtube_upload.py auth --com-playlist   (ou envie sem --playlist)")


# ---------------------------------------------------------------------------
# upload: envio retomável
# ---------------------------------------------------------------------------
class Progresso:
    """Barra simples. No terminal atualiza a mesma linha; em saída capturada imprime a cada 5%."""

    def __init__(self, total, inicio):
        self.total = max(1, total)
        self.base, self.t0 = inicio, time.monotonic()
        self.tty = sys.stdout.isatty()
        self.ultimo_t = 0.0
        self.faixa = int(inicio * 20 / self.total)

    def _linha(self, enviado):
        pct = enviado * 100 / self.total
        cheio = int(pct * 30 / 100)
        dt = time.monotonic() - self.t0
        vel = (enviado - self.base) / dt if dt > 0.5 else 0
        pct_txt = f"{pct:5.1f}".replace(".", ",")
        texto = f"[{'#' * cheio}{'-' * (30 - cheio)}] {pct_txt}%  {mb(enviado)} de {mb(self.total)}"
        if vel > 0:
            falta = (self.total - enviado) / vel
            texto += f"  {mb(vel)}/s  falta ~{int(falta // 60)} min {int(falta % 60):02d} s"
        return texto

    def atualizar(self, enviado, forcar=False):
        global _PROGRESSO_ABERTO
        if self.tty:
            agora = time.monotonic()
            if forcar or agora - self.ultimo_t >= 0.5:
                self.ultimo_t = agora
                sys.stdout.write("\r" + self._linha(enviado) + "   ")
                sys.stdout.flush()
                _PROGRESSO_ABERTO = True
        else:
            faixa = int(enviado * 20 / self.total)
            if faixa > self.faixa or (forcar and faixa != self.faixa):
                self.faixa = faixa
                print(self._linha(enviado), flush=True)

    def posicionar(self, offset):
        self.faixa = min(self.faixa, int(offset * 20 / self.total))

    def concluir(self):
        global _PROGRESSO_ABERTO
        if _PROGRESSO_ABERTO:
            sys.stdout.write("\n")
            sys.stdout.flush()
            _PROGRESSO_ABERTO = False


def _url_sessao_segura(url) -> bool:
    """O token só vai para o Google (ou para o servidor falso local no modo de teste)."""
    p = urllib.parse.urlsplit(url or "")
    if MODO_TESTE:
        b = urllib.parse.urlsplit(_TESTE_BASE)
        return p.scheme == "http" and p.hostname == b.hostname and p.port == b.port
    return p.scheme == "https" and (p.hostname or "").endswith(".googleapis.com")


def _assinatura(pl: Plano) -> str:
    base = json.dumps(pl.metadados, sort_keys=True, ensure_ascii=False) + "|" + pl.mime + "|" + str(pl.tamanho)
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def ler_estado(pl: Plano):
    """Se um envio deste mesmo arquivo (com os mesmos dados) ficou pela metade, devolve a sessão dele."""
    if not ARQ_ESTADO.is_file():
        return None
    try:
        e = _ler_json(ARQ_ESTADO)
    except (OSError, ValueError):
        apagar_estado()
        return None
    ok = (e.get("arquivo") == str(pl.arquivo) and e.get("tamanho") == pl.tamanho
          and e.get("mtime_ns") == pl.mtime_ns and e.get("assinatura") == _assinatura(pl)
          and time.time() - float(e.get("criado_em", 0)) < VALIDADE_SESSAO
          and _url_sessao_segura(e.get("url_sessao")))
    if not ok:
        diga("(Havia um envio incompleto de outro vídeo, ou com outros dados; ele foi descartado.)")
        apagar_estado()
        return None
    guardar_segredo(e["url_sessao"])
    return e["url_sessao"]


def salvar_estado(pl: Plano, url):
    _gravar_json(ARQ_ESTADO, {"url_sessao": url, "arquivo": str(pl.arquivo), "tamanho": pl.tamanho,
                              "mtime_ns": pl.mtime_ns, "assinatura": _assinatura(pl), "criado_em": time.time()})


def apagar_estado():
    try:
        ARQ_ESTADO.unlink()
    except FileNotFoundError:
        pass


def _ler_range(resp) -> int:
    """'Range: bytes=0-999999' -> 1000000 (próximo byte a enviar). Sem Range: nada foi guardado."""
    v = resp.cabecalhos.get("range")
    if not v:
        return 0
    m = re.fullmatch(r"\s*bytes=(\d+)-(\d+)\s*", v)
    if not m:
        raise ErroUsuario(f"Resposta inesperada do servidor (Range: {v}).")
    return int(m.group(2)) + 1


def _video_json(resp):
    j = resp.json()
    if not isinstance(j, dict) or not j.get("id"):
        raise ErroUsuario("O envio terminou, mas a resposta do servidor veio num formato inesperado. "
                          "Confira no YouTube Studio antes de enviar de novo.")
    return j


def iniciar_sessao(cred, pl: Plano) -> str:
    url = URL_ENVIO + "/videos?" + urllib.parse.urlencode({"uploadType": "resumable", "part": "snippet,status"})
    corpo = json.dumps(pl.metadados, ensure_ascii=False).encode("utf-8")
    renovou = False
    motivo = ""
    n = 0
    while n < 5:
        n += 1
        cab = {"Authorization": "Bearer " + cred.token_acesso(),
               "Content-Type": "application/json; charset=UTF-8",
               "X-Upload-Content-Length": str(pl.tamanho),
               "X-Upload-Content-Type": pl.mime}
        try:
            r = requisicao("POST", url, cab, corpo, timeout=60)
        except ErroRede as e:
            motivo = f"Não consegui abrir a sessão de envio ({e})"
        else:
            if r.status == 200 and r.cabecalhos.get("location"):
                local = r.cabecalhos["location"]
                if not _url_sessao_segura(local):
                    raise ErroUsuario("O servidor devolveu um endereço de envio inesperado; parei por segurança.")
                guardar_segredo(local)
                return local
            if r.status == 401 and not renovou:
                cred.renovar()
                renovou = True
                n -= 1
                continue
            if r.status not in RETENTAVEIS:
                raise ErroAPI(r, "abrir a sessão de envio")
            motivo = f"Erro {r.status} no servidor do YouTube"
        if n < 5:
            esperar(n, motivo, maximo=5)
    raise ErroUsuario(f"{motivo}. Confira a internet e tente de novo.")


def consultar_status(cred, url, total):
    """Pergunta ao servidor quanto ele já guardou (PUT vazio com 'Content-Range: bytes */TOTAL').
    Devolve (próximo_byte, video_ou_None, retry_after)."""
    renovou = False
    motivo = ""
    n = 0
    while n < MAX_FALHAS:
        n += 1
        ra = None
        try:
            r = requisicao("PUT", url, {"Authorization": "Bearer " + cred.token_acesso(),
                                        "Content-Length": "0", "Content-Range": f"bytes */{total}"}, b"")
        except ErroRede as e:
            motivo = f"Não consegui consultar o servidor ({e})"
        else:
            if r.status == 308:
                return _ler_range(r), None, _ler_retry_after(r)
            if r.status in (200, 201):
                return total, _video_json(r), None
            if r.status == 401 and not renovou:
                cred.renovar()
                renovou = True
                n -= 1
                continue
            if r.status in (404, 410):
                raise SessaoExpirada()
            if r.status not in RETENTAVEIS:
                raise ErroAPI(r, "consultar o envio")
            motivo = f"Erro {r.status} no servidor do YouTube"
            ra = _ler_retry_after(r)
        if n < MAX_FALHAS:
            esperar(n, motivo, ra)
    raise EnvioInterrompido(motivo)


def put_bloco(cred, url, arq, inicio, fim, total, mime, prog) -> Resposta:
    """Envia os bytes inicio..fim lendo o arquivo de 1 MB em 1 MB (nunca o arquivo inteiro)."""
    tamanho = fim - inicio + 1
    token = cred.token_acesso()
    conn, caminho = _abrir_conexao(url)
    try:
        conn.putrequest("PUT", caminho, skip_accept_encoding=True)
        conn.putheader("Authorization", "Bearer " + token)
        conn.putheader("Content-Length", str(tamanho))
        conn.putheader("Content-Type", mime)
        conn.putheader("Content-Range", f"bytes {inicio}-{fim}/{total}")
        conn.endheaders()
        arq.seek(inicio)
        faltam, enviado = tamanho, inicio
        while faltam:
            pedaco = arq.read(min(PEDACO_LEITURA, faltam))
            if not pedaco:
                raise ErroUsuario("O arquivo de vídeo ficou menor durante o envio. Não mexa nele enquanto envia.")
            conn.send(pedaco)
            faltam -= len(pedaco)
            enviado += len(pedaco)
            prog.atualizar(enviado)
        r = conn.getresponse()
        return Resposta(r.status, r.getheaders(), r.read())
    except (OSError, http.client.HTTPException) as e:
        raise ErroRede(_descrever_erro_rede(e)) from None
    finally:
        conn.close()


def enviar_blocos(cred, url, pl: Plano, offset):
    total = pl.tamanho
    prog = Progresso(total, offset)
    falhas = renovacoes = 0
    with open(pl.arquivo, "rb") as arq:
        while True:
            if offset >= total:
                # O servidor já tem todos os bytes; falta só a resposta final.
                offset, video, ra = consultar_status(cred, url, total)
                if video:
                    prog.concluir()
                    return video
                falhas += 1
                if falhas > MAX_FALHAS:
                    raise EnvioInterrompido("o servidor não confirmou o fim do envio")
                esperar(falhas, "O servidor ainda não confirmou o fim do envio", ra)
                continue

            fim = min(offset + pl.bloco, total) - 1
            motivo, ra = "", None
            try:
                r = put_bloco(cred, url, arq, offset, fim, total, pl.mime, prog)
            except ErroRede as e:
                motivo = f"A conexão caiu ({e})"
            else:
                if r.status in (200, 201):
                    prog.atualizar(total, forcar=True)
                    prog.concluir()
                    return _video_json(r)
                if r.status == 308:
                    novo = _ler_range(r)
                    if novo > offset:
                        falhas = 0
                        offset = novo
                        prog.posicionar(offset)
                        ra = _ler_retry_after(r)
                        if ra:
                            time.sleep(min(ra, 300) * FATOR_ESPERA)
                        continue
                    motivo = "O servidor não guardou o último bloco"
                elif r.status == 401 and renovacoes < 3:
                    renovacoes += 1
                    cred.renovar()  # token venceu no meio do envio: renova e confere onde parou
                elif r.status in (404, 410):
                    raise SessaoExpirada()
                elif r.status in RETENTAVEIS:
                    motivo = f"Erro {r.status} no servidor do YouTube"
                    ra = _ler_retry_after(r)
                else:
                    raise ErroAPI(r, "enviar o vídeo")

            if motivo:
                falhas += 1
                if falhas > MAX_FALHAS:
                    raise EnvioInterrompido(motivo)
                esperar(falhas, motivo, ra)
            # Depois de qualquer falha: perguntar ao servidor até onde ele guardou e continuar dali.
            offset, video, _ = consultar_status(cred, url, total)
            if video:
                prog.concluir()
                return video
            prog.posicionar(offset)
            pct = f"{offset * 100 / total:.1f}".replace(".", ",")
            diga(f"  Continuando do byte {numero(offset)} ({pct}% já está no servidor).")


def enviar_video(cred, pl: Plano):
    url = ler_estado(pl)
    offset = 0
    if url:
        diga("Achei um envio deste mesmo arquivo que ficou pela metade. Perguntando ao servidor onde parou...")
        try:
            offset, video, _ = consultar_status(cred, url, pl.tamanho)
            if video:
                apagar_estado()
                return video
            pct = f"{offset * 100 / pl.tamanho:.1f}".replace(".", ",")
            diga(f"  Continuando de {pct}% ({mb(offset)} já estavam no servidor).")
        except (SessaoExpirada, ErroAPI):
            diga("  Não deu para continuar aquele envio (a sessão expirou). Começando do zero.")
            apagar_estado()
            url, offset = None, 0

    reinicios = 0
    while True:
        if not url:
            url = iniciar_sessao(cred, pl)
            offset = 0
            salvar_estado(pl, url)
            diga(f"Sessão de envio aberta. Enviando {mb(pl.tamanho)} em blocos de {mb(pl.bloco)}...")
        try:
            video = enviar_blocos(cred, url, pl, offset)
            apagar_estado()
            return video
        except SessaoExpirada:
            reinicios += 1
            apagar_estado()
            if reinicios > 2:
                raise ErroUsuario("A sessão de envio expirou várias vezes seguidas. Tente de novo mais tarde.") from None
            diga("  A sessão de envio expirou no servidor (erro 404). Começando de novo do zero.")
            url = None
        except ErroAPI:
            apagar_estado()
            raise


def _alerta_privacidade(pedido, recebido, origem):
    if recebido == pedido:
        return
    diga(f"ATENÇÃO: você pediu '{pedido}', mas {origem} devolveu '{recebido}'.")
    if recebido == "private":
        diga("  Pode ser a trava 'bloqueado como privado' de projetos não verificados (o Google diz que a "
             "removeu em 02/11/2026)\n  ou uma configuração da conta. Abra o YouTube Studio e veja se o vídeo "
             "mostra o aviso 'Bloqueado como privado'.")


def enviar_thumbnail(cred, video_id, pl: Plano):
    url = URL_ENVIO + "/thumbnails/set?" + urllib.parse.urlencode({"videoId": video_id, "uploadType": "media"})
    r = chamar_api(cred, "POST", url, pl.thumb.read_bytes(), pl.thumb_tipo, "enviar a thumbnail")
    if not 200 <= r.status < 300:
        raise ErroAPI(r, "definir a thumbnail", {
            "forbidden": "Thumbnail personalizada exige o canal verificado por telefone (youtube.com/verify)."})


def adicionar_playlist(cred, video_id, playlist_id):
    url = URL_API + "/playlistItems?" + urllib.parse.urlencode({"part": "snippet"})
    corpo = json.dumps({"snippet": {"playlistId": playlist_id,
                                    "resourceId": {"kind": "youtube#video", "videoId": video_id}}}).encode("utf-8")
    r = chamar_api(cred, "POST", url, corpo, None, "adicionar à playlist", tentativas=3)
    if not 200 <= r.status < 300:
        raise ErroAPI(r, "adicionar à playlist")


def cmd_upload(args):
    pl = montar_plano(args)
    mostrar_plano(pl, args)
    if args.dry_run:
        diga("\nDados (JSON) que iriam para a API (videos.insert, part=snippet,status):")
        diga(json.dumps(pl.metadados, ensure_ascii=False, indent=2))
        mostrar_situacao_credenciais(pl)
        diga("\nSimulação (--dry-run): nada foi enviado ao YouTube.")
        return 0

    cred = Credenciais()
    checar_escopos(cred, pl)
    cred.token_acesso()  # se a autorização não vale mais, avisa antes de começar
    diga("")
    video = enviar_video(cred, pl)

    vid = video["id"]
    st = video.get("status") or {}
    priv = st.get("privacyStatus")
    diga("")
    diga("=" * 64)
    diga("ENVIO CONCLUÍDO")
    diga(f"  id do vídeo:   {vid}")
    diga(f"  link:          https://youtu.be/{vid}")
    diga(f"  YouTube Studio: https://studio.youtube.com/video/{vid}/edit")
    diga(f"  privacyStatus devolvido pelo servidor: {priv} ({PRIVACIDADE_PT.get(priv, '?')})   "
         f"[você pediu: {pl.privacidade}]")
    if st.get("publishAt"):
        diga(f"  agendado para (UTC): {st['publishAt']}")
    if st.get("uploadStatus"):
        diga(f"  uploadStatus: {st['uploadStatus']}")
    diga("=" * 64)
    _alerta_privacidade(pl.privacidade, priv, "a resposta do envio")

    codigo = 0
    if not cred.escopos or cred.escopos & PODE_LER:
        try:
            v = consultar_video(cred, vid)
            if v:
                p2 = (v.get("status") or {}).get("privacyStatus")
                diga(f"Conferência (videos.list agora): privacyStatus = {p2}; "
                     f"processamento = {(v.get('processingDetails') or {}).get('processingStatus', '?')}")
                _alerta_privacidade(pl.privacidade, p2, "a consulta do vídeo")
        except (ErroAPI, ErroUsuario) as e:
            diga(f"(Não consegui conferir o vídeo agora: {e})")

    if pl.thumb:
        try:
            enviar_thumbnail(cred, vid, pl)
            diga("Thumbnail definida.")
        except (ErroAPI, ErroUsuario) as e:
            diga(f"ERRO na thumbnail (o vídeo já foi enviado): {e}")
            codigo = 3
    if pl.playlist:
        try:
            adicionar_playlist(cred, vid, pl.playlist)
            diga(f"Adicionado à playlist {pl.playlist}.")
        except (ErroAPI, ErroUsuario) as e:
            diga(f"ERRO na playlist (o vídeo já foi enviado): {e}")
            codigo = 3
    diga(f"Para conferir de novo depois do processamento:  python upload/youtube_upload.py status --id {vid}")
    return codigo


# ---------------------------------------------------------------------------
# Linha de comando
# ---------------------------------------------------------------------------
def criar_parser():
    p = argparse.ArgumentParser(
        prog="youtube_upload.py",
        description="Envia vídeos para o YouTube pela API oficial. Manual: docs/YOUTUBE_UPLOAD.md")
    sub = p.add_subparsers(dest="comando", metavar="comando")
    sub.required = True

    a = sub.add_parser("auth", help="autoriza este PC a usar o seu canal (abre o navegador uma vez)")
    a.add_argument("--com-playlist", action="store_true",
                   help="pede também a permissão ampla 'Gerenciar sua conta do YouTube', "
                        "necessária só para adicionar vídeos a playlists")
    a.set_defaults(func=cmd_auth)

    w = sub.add_parser("whoami", help="mostra nome e id do canal autorizado")
    w.set_defaults(func=cmd_whoami)

    u = sub.add_parser("upload", help="envia um vídeo (padrão: privado)")
    u.add_argument("--file", required=True, help="caminho do vídeo")
    u.add_argument("--title", required=True, help="título (até 100 caracteres, sem < >)")
    u.add_argument("--description-file", help="arquivo .txt UTF-8 só com a descrição (até 5000 bytes)")
    u.add_argument("--tags", default="", help="tags separadas por vírgula")
    u.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private",
                   help="private (padrão), unlisted (não listado) ou public")
    u.add_argument("--publish-at", help="agendar publicação, ex.: 2026-11-20T18:00:00-03:00 (exige private)")
    u.add_argument("--thumbnail", help="imagem .jpg ou .png de até 2 MB")
    u.add_argument("--playlist", help="id da playlist (ou o link com list=...)")
    u.add_argument("--category", default="22", help="categoria (padrão 22 = Pessoas e blogs)")
    u.add_argument("--language", default="pt-BR", help="idioma do título/descrição e do áudio (padrão pt-BR)")
    u.add_argument("--made-for-kids", action="store_true", help="marca como feito para crianças (padrão: não)")
    u.add_argument("--synthetic", action="store_true",
                   help="marca 'conteúdo alterado ou sintético' (containsSyntheticMedia; padrão: não)")
    u.add_argument("--dry-run", action="store_true", help="valida e mostra o que enviaria, sem chamar a API")
    u.add_argument("--bloco-mb", type=float, default=32, help="tamanho de cada bloco do envio em MB (padrão 32)")
    u.set_defaults(func=cmd_upload)

    s = sub.add_parser("status", help="mostra a situação de um vídeo já enviado")
    s.add_argument("--id", required=True, help="id do vídeo (o trecho depois de youtu.be/)")
    s.set_defaults(func=cmd_status)
    return p


def main(argv=None):
    try:
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    args = criar_parser().parse_args(argv)
    if _ERRO_CONFIG:
        diga("ERRO: " + _ERRO_CONFIG)
        return 1
    if MODO_TESTE:
        diga("[MODO DE TESTE: servidor falso local, segredos falsos]")
    try:
        return args.func(args)
    except ErroUsuario as e:
        diga(f"ERRO: {e}")
        return 1
    except ErroAPI as e:
        diga(f"ERRO: {e}")
        return 2
    except EnvioInterrompido as e:
        diga(f"ERRO: o envio parou depois de {MAX_FALHAS} tentativas seguidas sem progresso ({e}).\n"
             "  Rode EXATAMENTE o mesmo comando de novo: ele continua de onde parou (vale por alguns dias).")
        return 2
    except KeyboardInterrupt:
        diga("\nInterrompido. Rode o mesmo comando de novo para continuar de onde parou.")
        return 130
    except Exception as e:  # nunca mostrar segredos, nem em erro inesperado
        diga(f"ERRO inesperado: {e.__class__.__name__}: {censurar(e)}")
        if os.environ.get("YTU_DEPURAR"):
            import traceback
            diga(censurar(traceback.format_exc()))
        return 2


if __name__ == "__main__":
    sys.exit(main())
