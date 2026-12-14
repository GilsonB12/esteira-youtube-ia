# Dificuldades que passamos e as soluções que achamos

Tudo aqui aconteceu de verdade durante a montagem da esteira. Está no formato **problema → causa → solução**, para você não perder tempo no mesmo lugar.

## A. Integração com o YouTube

### "Vídeo enviado pela API fica travado como privado" (isso estava errado)
- **Problema:** achávamos que um projeto novo, não verificado, só conseguia enviar vídeo privado.
- **Causa:** a página de ajuda do Google ainda citava a regra antiga.
- **Solução:** o histórico de revisões da própria YouTube Data API (developers.google.com/youtube/v3/revision_history) dizia que, a partir de 02/11/2026, vídeos enviados por projetos não verificados deixaram de ser restritos ao modo privado. O primeiro envio de teste (como "não listado") voltou como `unlisted`.
- **Consequência importante:** se você **não** mandar `privacyStatus`, o vídeo pode sair **público**. O script manda `private` por padrão.
- **Lição:** conferir a documentação mais nova antes de afirmar que algo "não funciona".

### Título e descrição dão erro 403 (`insufficientPermissions`)
- **Causa:** a autorização padrão só tem o escopo `youtube.upload`. Ele serve para enviar e para trocar a capa, mas não para editar título, descrição, apagar ou mudar a privacidade.
- **Solução:** `python upload/youtube_upload.py auth --com-playlist` pede o escopo amplo `youtube` (a pessoa clica "Permitir" de novo). Sem isso, mude à mão no YouTube Studio.

### A autorização vence em 7 dias
- **Causa:** app em modo **Teste** no Google Cloud.
- **Solução:** passar o app para **Em produção**. O Google exige página inicial e política de privacidade; publicamos duas páginas simples e autorizamos o domínio. Continua aparecendo "app não verificado" (normal em uso pessoal): Avançado > Acessar.

### Enviar o vídeo pelo navegador (automação do Chrome) não serve
- **Causa:** a ferramenta de upload da extensão tinha teto de 10 MB, e os Termos do YouTube proíbem acesso por meio automatizado à interface.
- **Solução:** usar a **API oficial**. Um vídeo de 1,76 GB subiu em cerca de 23 minutos (uns 1,2 MB/s). Planos B e C: um serviço de postagem de terceiros, ou arrastar o arquivo no YouTube Studio e deixar o programa só escrever título, descrição e capa.

### Envio que cai no meio
- **Solução:** o envio é retomável. Rode **o mesmo comando** de novo; ele continua de onde parou (vale por alguns dias).

### Capa personalizada e vídeos com mais de 15 minutos
- **Causa:** o YouTube só libera para canais **verificados por telefone**.
- **Solução:** verificar o canal em youtube.com/verify. O `whoami` mostra se o canal já pode enviar vídeos longos.

### A descrição saiu com lixo
- **Causa:** `--description-file` manda o arquivo **inteiro**. Se o arquivo tinha títulos, tags e notas misturados, tudo foi para a descrição.
- **Solução:** usar um `.txt` só com a descrição e os capítulos.

### Acentos quebrados no terminal do Windows
- **Solução:** definir `PYTHONIOENCODING=utf-8` antes de rodar.

### Cota
- Cerca de 100 envios por dia por projeto, e 10.000 unidades de cota por dia no total (capa e playlist gastam cerca de 50 cada). Confira os números atuais na documentação oficial.

## B. Produção do vídeo

### Render lento e que "some"
- **Problema:** o render do HyperFrames levou cerca de 7 vezes a duração do vídeo, e em alguns casos foi cancelado sozinho.
- **Causa:** o render era disparado de um terminal que terminava logo depois; ao fechar o processo pai, o render era cancelado ("render_cancelled_parent_exited").
- **Solução:** manter o processo pai vivo (rodar em segundo plano com um processo que espera) e rodar **um render pesado de cada vez**.

### `drawtext` do FFmpeg quebra
- **Causa:** o FFmpeg que usamos no Windows não tem fontconfig.
- **Solução:** gerar o texto como imagem (Pillow) ou como HTML renderizado, e juntar depois.

### Voz sintética lenta e que gasta memória
- **Problema:** a voz clonada local rodava por volta de 4 vezes mais devagar que o tempo real, só no processador, e precisava de uns 3 GB de memória livre.
- **Solução:** gerar uma frase por vez, conferir a memória antes, nunca rodar junto com o render, e escolher a melhor tomada por transcrição automática (Whisper) em vez de ouvir tudo.

### O Whisper termina cada palavra um pouco cedo
- **Problema:** cortes feitos pelos tempos do Whisper pegavam o final da palavra cortado (cerca de 0,2 s).
- **Solução:** alinhar a borda pela energia do áudio, não só pelo tempo do Whisper.

### Números e siglas lidos errado pela voz
- **Solução:** escrever números por extenso na narração e usar grafia fonética **só no texto que vai para a voz** (a legenda na tela mantém a grafia certa).

## C. Conteúdo

- **Fatos sobre empresas reais:** um dado errado pode virar difamação. Cada fato do roteiro precisa de fonte aberta e conferida por uma pessoa antes de publicar. Não acuse ninguém de crime sem decisão judicial documentada.
- **Monetização:** o YouTube pode limitar a monetização de canais com vídeos repetitivos ou produzidos em massa. Varie estrutura, gráficos e imagens de um episódio para o outro e confira as regras atuais.
- **Música e imagens:** só use o que não tem direitos autorais (ou que você mesmo gerou). Música de catálogo pode cair no Content ID.
- **Rótulo de IA:** marque o vídeo com `--synthetic` quando for o caso.
