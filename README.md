# Esteira de vídeos para o YouTube (com IA, por código)

Peças que usamos para fazer documentários curtos de história de empresas e enviar para o YouTube. Tudo roda no PC, em Python, Node e FFmpeg. Este repositório traz o **código**. Não traz vídeos, voz, fotos, chaves nem a conta de ninguém.

> **Importante:** o envio é sempre **privado** por padrão. Tornar público é uma decisão humana. Roteiro sobre empresas reais precisa de conferência humana dos fatos. Veja `docs/SEGURANCA.md` e `docs/REGRAS_DE_ROTEIRO.md`.

## O que tem aqui

| Pasta | O que faz | Estado |
|---|---|---|
| `upload/` | Envia vídeo, troca capa, título e descrição pela API oficial do YouTube (Data API v3). Só biblioteca padrão do Python. | Usado de verdade para enviar vídeos. A cópia deste repositório só foi compilada e teve o `--help` testado depois de limpa. |
| `motor/` | Lê um `roteiro.json`, a faixa de voz e as imagens e monta o vídeo com HyperFrames: gráficos, mapas, linhas do tempo e animações por código. | Usado em episódios reais. A cópia limpa só foi compilada, não foi renderizada de novo. |
| `voz/` | `montar_voz.py` junta a narração por ato e alinha cada frase do roteiro com as palavras que o Whisper ouviu. | Usado em episódios reais. Não foi rodado de novo depois da limpeza. |
| `scripts/` | `varredura_segredos.py`: procura chaves, e-mails e caminhos pessoais antes de cada commit. | Rodado antes de publicar. |
| `docs/` | `INTEGRACAO_YOUTUBE.md` (o que você precisa ter e fazer no Google/YouTube, passo a passo), `DIFICULDADES_E_SOLUCOES.md` (o que deu errado e como resolvemos), `YOUTUBE_UPLOAD.md` (todas as opções), `MOTOR_DE_VIDEO.md`, `REGRAS_DE_ROTEIRO.md` e `SEGURANCA.md`. | |

**O que NÃO está aqui:** a geração da voz (veja o repositório [voz-clonada-qwen3](https://github.com/GilsonB12/voz-clonada-qwen3)), a pesquisa e a escrita dos roteiros (feitas em conversa com IA), as fotos geradas, os clipes e os arquivos do canal.

## Como funciona, em palavras simples
1. Você escreve (ou gera com IA) um roteiro em JSON, cena por cena, com a fonte de cada fato.
2. Uma voz narra cada ato. `voz/montar_voz.py` mede quando cada frase é falada.
3. `motor/finalizar.py` desenha as cenas (números grandes, gráficos, mapas, fotos) no ritmo da voz e renderiza o MP4.
4. `upload/youtube_upload.py` envia o MP4 como **privado**. Você confere e só então torna público.

## Para quem é da área
- O motor usa HyperFrames (HTML renderizado em vídeo, 30 fps). Variáveis: `HYPERFRAMES_CLI` e `HYPERFRAMES_BROWSER_PATH`.
- O envio usa upload retomável, `youtube.upload` como escopo mínimo e `youtube.readonly` para conferir. Playlist exige o escopo amplo e só é pedido com `auth --com-playlist`.
- Os segredos ficam em `~/.esteira_youtube_segredos` (ou `ESTEIRA_SEGREDOS`), **fora do repositório**. Vários canais: `YT_PERFIL=<nome>`.
- Há um modo de teste contra um servidor falso local (`YTU_TESTE_URL_BASE`, só aceita `127.0.0.1`).

## Primeiros passos
```
python upload/youtube_upload.py --help
python scripts/varredura_segredos.py        # antes de qualquer commit seu
```
**Comece por `docs/INTEGRACAO_YOUTUBE.md`**: ele explica como criar o projeto no Google Cloud, ligar a API, criar o cliente OAuth do tipo "App para computador", autorizar o seu canal e enviar o primeiro vídeo. Os erros que encontramos no caminho estão em `docs/DIFICULDADES_E_SOLUCOES.md`.

## Aviso
Cada um é responsável pelo que publica: respeite os Termos de Serviço do YouTube, as regras de conteúdo sintético (marcar o vídeo como feito com IA quando for o caso), direitos autorais e a verdade dos fatos. O YouTube pode limitar a monetização de canais com conteúdo repetitivo ou produzido em massa. Confira as regras atuais da plataforma.

Licença MIT. Sem garantia.
