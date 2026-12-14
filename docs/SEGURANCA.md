# Segurança: o que nunca vai para este repositório

Este repositório é **público**. Qualquer pessoa pode ler tudo que for enviado, inclusive o histórico antigo. Por isso:

## Nunca commitar
- Cliente OAuth do Google (`youtube_client.json`, "client secret"), tokens (`youtube_token*.json`, access token, refresh token) e chaves de API.
- Arquivos `.env`, chaves privadas (`.pem`, `.key`), senhas, tokens de qualquer serviço.
- E-mails, telefones, CPF, caminhos do seu computador (a pasta do seu usuário).
- Áudio da sua voz ou de qualquer pessoa (com um áudio qualquer um clona a voz), vídeos, fotos de pessoas reais.
- Logs de ferramentas (podem conter caminhos, trechos de conversa e chaves).

## Como o repositório se protege
1. **Segredos fora da pasta.** Os scripts leem e gravam os segredos em `~/.esteira_youtube_segredos` (ou na pasta de `ESTEIRA_SEGREDOS`). Um `git add .` não alcança essa pasta.
2. **`.gitignore` por lista de permissão.** Começa com `*` (ignora tudo) e libera só código e documentação. Mesmo assim, há uma segunda lista que bloqueia tokens, chaves, áudio, vídeo e logs.
3. **Varredura antes de cada commit.** `python scripts/varredura_segredos.py` procura padrões de chaves, tokens, e-mails, IDs de canal e caminhos pessoais, e recusa arquivos de áudio, vídeo e chaves. Sai com erro se achar algo. Não imprime o valor encontrado.
4. **Os scripts nunca imprimem segredos**, nem em caso de erro.
5. **Envio privado por padrão.** Com app OAuth não verificado, um envio sem privacidade explícita pode sair público; o script sempre manda `private` se você não escolher outra.

## Se um segredo vazou
1. Revogue na hora: Google Cloud (apague o cliente OAuth e crie outro) e a página de permissões da conta Google.
2. Apagar o commit **não basta**: o histórico fica no GitHub e em cópias. Considere o segredo queimado.
3. Só depois limpe o histórico.

## Boas práticas para quem for contribuir
- Rode `python scripts/varredura_segredos.py` antes de cada commit.
- Use o e-mail anônimo do GitHub (`ID+usuario@users.noreply.github.com`) nos commits.
- Ative no GitHub: "Push protection" e "Secret scanning" (Settings > Code security).
- Não publique tokens em issues nem em pull requests.
