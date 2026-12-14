# Integração com o YouTube: o que você precisa ter e fazer

Este guia leva uma pessoa que nunca usou a API do YouTube até o primeiro vídeo enviado. É o caminho que seguimos, com as partes que só você (a pessoa dona do canal) pode fazer marcadas com **[você]**. Os nomes dos menus do Google mudam de tempos em tempos: se um nome não bater, procure pelo equivalente.

## 0. O que você precisa antes de começar

| Item | Para quê | Custo |
|---|---|---|
| Uma conta Google que é **dona de um canal do YouTube** | O vídeo vai para esse canal | Grátis |
| Um **projeto no Google Cloud** (na mesma conta) | É ele que recebe a permissão de enviar vídeos | Grátis (a API do YouTube tem cota gratuita) |
| **Python 3.10+** | O `upload/youtube_upload.py` usa só a biblioteca padrão, não precisa instalar pacotes | Grátis |
| Um navegador no mesmo computador | A autorização abre uma página do Google uma vez | Grátis |
| (Opcional) Um site com **página inicial** e **política de privacidade** | Só se você quiser tirar o app do "modo de teste" (veja o passo 4) | Pode ser uma página simples e grátis |
| (Opcional) **Canal verificado por telefone** | Capa personalizada e vídeos com mais de 15 minutos exigem | Grátis |

Você **não** precisa de cartão de crédito para usar a API do YouTube dentro da cota gratuita. Confira a cota atual na documentação oficial: nós usamos o limite de 100 envios por dia por projeto, que valia na época em que escrevemos.

## 1. Criar o projeto e ligar a API **[você]**
1. Entre no Google Cloud Console com a conta dona do canal.
2. Crie um projeto novo (dê um nome que você reconheça).
3. Vá em **APIs e serviços > Biblioteca**, procure **YouTube Data API v3** e clique em **Ativar**.

## 2. Configurar a tela de consentimento **[você]**
É a tela que o Google mostra quando você autoriza o seu próprio programa.
1. Em **APIs e serviços > Tela de consentimento OAuth** (ou "Google Auth Platform"), escolha o tipo **Externo**.
2. Preencha o nome do app (ex.: "Meu postador de vídeos") e o seu e-mail de suporte.
3. Enquanto o app estiver em **Teste**, adicione a **sua própria conta** em "Usuários de teste". Sem isso o Google recusa o login.
4. Escopos que o programa pede (você não precisa cadastrá-los à mão, ele pede na hora):
   - `youtube.upload`: enviar vídeos e trocar a capa (o menor escopo que serve para enviar);
   - `youtube.readonly`: só leitura, usado pelo `whoami` e para conferir o envio;
   - `youtube` (amplo): só com `auth --com-playlist`, para pôr vídeo em playlist, mudar título/descrição, apagar ou pôr como privado depois de enviado.

## 3. Criar o cliente OAuth e guardar o arquivo **[você]**
1. Em **Credenciais > Criar credenciais > ID do cliente OAuth**, escolha o tipo **App para computador** (Desktop).
2. Baixe o JSON.
3. Salve com o nome **`youtube_client.json`** na pasta de segredos: `~/.esteira_youtube_segredos/` (ou a pasta indicada em `ESTEIRA_SEGREDOS`). **Nunca** dentro do repositório, nunca em e-mail, nunca em chat.

## 4. Modo de teste × em produção (a pegadinha dos 7 dias)
- Enquanto o app está em **Teste**, o Google **vence a autorização em 7 dias**. O envio para de funcionar e você precisa rodar `auth` de novo.
- Para a autorização não vencer, o app precisa ir para **Em produção**. O Google pede uma **página inicial** do app e um link para a **política de privacidade** (e o domínio dessas páginas como "domínio autorizado"). Uma página simples basta. Nós resolvemos publicando duas páginas estáticas no próprio site.
- Mesmo em produção, para uso pessoal o app continua **não verificado**: o Google mostra o aviso "O Google não verificou este app". É normal para uso próprio. Clique em **Avançado** e depois em **Acessar (nome do app)**.

## 5. Autorizar o computador **[você]**
```
python upload/youtube_upload.py auth
```
- Abre o navegador. Escolha a conta e, se pedir, o **canal certo**.
- Marque todas as permissões que aparecerem.
- No fim o programa guarda o token em `youtube_token.json` (na mesma pasta de segredos). **Esse arquivo dá acesso ao canal: trate como senha.**
- Confira: `python upload/youtube_upload.py whoami` mostra o nome do canal autorizado.

## 6. Enviar o primeiro vídeo
```
python upload/youtube_upload.py upload --file video.mp4 --title "Teste" --dry-run
python upload/youtube_upload.py upload --file video.mp4 --title "Teste"
```
- O padrão é **privado**. Confira no YouTube Studio e só então torne público.
- Todas as opções (capa, tags, playlist, agendamento, rótulo de IA) estão em `YOUTUBE_UPLOAD.md`.

## 7. Vários canais
`YT_PERFIL=nome python upload/youtube_upload.py ...` usa um token separado (`youtube_token_nome.json`) sem tocar no do canal principal. Rode `auth` uma vez para cada canal, escolhendo o canal certo na tela do Google.

## 8. Marcar conteúdo gerado por IA
Use `--synthetic` no `upload` quando o vídeo tiver imagem, voz ou vídeo gerados por IA que pareçam reais. É a caixa "conteúdo alterado ou sintético" do YouTube. (Nós não marcamos quando só clonamos a **própria** voz; a regra do YouTube muda, confira a atual.)

## 9. Segurança em uma linha
O que dá acesso ao canal são `youtube_client.json` e `youtube_token.json`. Eles ficam **fora** do repositório. Veja `SEGURANCA.md`.
