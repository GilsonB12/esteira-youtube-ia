# youtube_upload.py: enviar vídeos ao YouTube pela API oficial

Usa só o Python, sem instalar nada. Rode os comandos a partir da raiz do repositório.

## Arquivos de segredo (pasta `~/.esteira_youtube_segredos`, fora do repositório, nunca compartilhe)

| Arquivo | O que é |
|---|---|
| `youtube_client.json` | Cliente OAuth do tipo "App para computador", baixado do Google Cloud (o seu projeto). |
| `youtube_token.json` | Criado pelo `auth`. Quem tem este arquivo consegue enviar vídeos para o canal. |
| `youtube_envio_em_andamento.json` | Só existe enquanto um envio está pela metade. Some sozinho no fim. |

O programa nunca mostra o client secret, os tokens nem o código de autorização.

## 1. `auth`: autorizar, uma vez só

```
python upload/youtube_upload.py auth
```

- Abre o navegador. Escolha a conta e o canal.
- Se aparecer "O Google não verificou este app", clique em "Avançado" e depois em continuar.
- Marque todas as caixas de permissão.
- Permissões pedidas:
  - **enviar vídeos** (`youtube.upload`), que também vale para a thumbnail;
  - **ver o canal** (`youtube.readonly`).
- Para também adicionar vídeos a playlists, use `auth --com-playlist`. Isso pede a permissão ampla "Gerenciar sua conta do YouTube", porque a API de playlist não aceita a permissão de envio.
- No Google Cloud, deixe o app **"Em produção"**. Em "Teste", a autorização vence em 7 dias.

## 2. `whoami`: conferir o canal antes de enviar

```
python upload/youtube_upload.py whoami
```

Mostra o nome e o id do canal, e se ele pode enviar vídeos com mais de 15 minutos.

## 3. `upload`: enviar

Rode sempre primeiro com `--dry-run`. Ele valida tudo e mostra o que seria enviado, sem enviar nada.

| Opção | Padrão | Observação |
|---|---|---|
| `--file` | (obrigatório) | O vídeo. Vai em blocos de 32 MB e nunca é carregado inteiro na memória. |
| `--title` | (obrigatório) | Até 100 caracteres, sem `<` nem `>`. |
| `--description-file` | sem descrição | `.txt` em UTF-8 **só com o texto da descrição**, até 5000 bytes. |
| `--tags` | nenhuma | Separadas por vírgula, até 500 caracteres no total. |
| `--privacy` | `private` | `private`, `unlisted` (não listado) ou `public`. |
| `--publish-at` | não agenda | Ex.: `2026-11-20T18:00:00-03:00`. Exige `--privacy private`. |
| `--thumbnail` | nenhuma | `.jpg` ou `.png` de até 2 MB. Exige o canal verificado por telefone. |
| `--playlist` | nenhuma | O id (`PL...`) ou o link com `list=`. Exige `auth --com-playlist`. |
| `--category` | `22` | Pessoas e blogs. |
| `--language` | `pt-BR` | Idioma do título, da descrição e do áudio. |
| `--made-for-kids` | não | Marca o vídeo como feito para crianças. |
| `--synthetic` | não | Marca "conteúdo alterado ou sintético" (o rótulo de IA). |

No fim, o programa mostra o id, o link e o `privacyStatus` **que o servidor devolveu**. Se você pediu "unlisted" ou "public" e voltou "private", aparece um aviso de ATENÇÃO. Pode ser a trava de "bloqueado como privado".

Se o envio cair no meio, rode **o mesmo comando** de novo. Ele continua de onde parou.

### Exemplo: vlog 3 como "não listado"

O arquivo `03_prontos\vlogs\vlog3_semana_do_desafio\vlog3_v2_descricao_youtube.txt` mistura títulos, descrição, capítulos e tags. O `--description-file` manda o arquivo inteiro para o YouTube, então ele precisa de um arquivo só com a descrição e os capítulos.

Para isso existe `03_prontos\vlogs\vlog3_semana_do_desafio\vlog3_v2_descricao_so_texto.txt`, com as partes DESCRIÇÃO e CAPÍTULOS copiadas sem mudança. O título é a opção 1, passado em `--title`, e as tags vão em `--tags`.

```
python upload/youtube_upload.py upload --file 03_prontos\vlogs\vlog3_semana_do_desafio\vlog3_v2.mp4 --title "A SEMANA DO DESAFIO | Sebrae, entrevista técnica e treino pros 5 km" --description-file 03_prontos\vlogs\vlog3_semana_do_desafio\vlog3_v2_descricao_so_texto.txt --tags "vlog, rotina, corrida, treino intervalado, desafio 5km, empreendedorismo, startup, UPersonal, personal trainer, Sebrae, mestrado, entrevista técnica" --privacy unlisted
```

Coloque `--dry-run` no fim para só conferir. O vídeo tem uns 25 minutos, então o canal precisa poder enviar vídeos com mais de 15 minutos. O `whoami` mostra isso.

## Extra: `status`

```
python upload/youtube_upload.py status --id ID_DO_VIDEO
```

Mostra a privacidade e o processamento de um vídeo já enviado, pela própria API.

## Códigos de saída

| Código | Significado |
|---|---|
| 0 | Deu tudo certo. |
| 1 | Problema nos dados ou na autorização. Nada foi enviado. |
| 2 | O YouTube recusou ou o envio parou. Rode o mesmo comando para continuar. |
| 3 | O vídeo foi enviado, mas a thumbnail ou a playlist falhou. |

## Cota da API

- Envios: 100 por dia por projeto.
- Thumbnail: cerca de 50 unidades. Playlist: 50 unidades. Consultas: 1 unidade.
- O limite total é de 10.000 unidades por dia.
