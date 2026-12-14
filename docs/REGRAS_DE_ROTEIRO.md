# Regras de roteiro para documentário de história de empresa

Estas são as regras que usamos para escrever os roteiros que o motor (`motor/`) transforma em vídeo. Servem de ponto de partida. Adapte ao seu canal.

## Tensão: "agora vai... ainda não... agora vai"
- Primeiros 60 s: o contraste auge × queda, a pergunta central e a **promessa de uma revelação no fim, sem dizer qual**.
- **Micro-gancho** no fim de cada cena de transição e no fim de cada ato: abre o próximo ("mas antes...", "só que tinha um detalhe que ninguém contava").
- **Revelação atrasada:** a resposta da pergunta central só vem na parte final (últimos 90 s). No caminho, entregue respostas parciais que abrem perguntas novas.
- Uma virada a cada 2 ou 3 minutos. Frases curtas, faladas, algumas de 3 palavras. Alternar ritmo: frase curta, frase longa, pausa.
- Sem "olá, pessoal". Pedir inscrição uma vez só, no último minuto.
- Não repita a mesma fórmula de abertura de um episódio para o outro.

## Abertura que prende (os primeiros 30 s decidem se a pessoa fica)
A abertura pode ser chamativa, **mas tudo o que ela diz continua verdade e vindo do dossiê**.
- A **primeira frase** é um fato concreto e surpreendente (número, contraste, cena de impacto). Nada de apresentação, contexto ou "hoje vamos falar de".
- Em até **15 s** abre uma **pergunta que só se fecha lá na frente**, e o narrador diz que ela será respondida.
- **Primeiro quadro** já impressionante: animação grande, contador ou clipe em movimento. Mudança visual a cada 2 ou 3 s nos primeiros 30 s.
- **Retomada do gancho** por volta de 1 min e a cada 4 a 5 min.
- Escreva 3 versões de abertura e escolha a mais forte. Título e capa prometem só o que o vídeo entrega.
- Proibido prometer algo que o vídeo não mostra, acusar pessoa viva ou dar a entender mais do que a fonte diz.

## Variedade (o canal não pode parecer produzido em massa)
- Cada episódio tem **estrutura própria**. Não copie a ordem dos atos de outro episódio.
- Gráficos próprios, com dado real e fonte na tela. Gráfico de linha só com 3 ou mais pontos reais.
- Imagens geradas de **tipos diferentes** entre episódios (objeto em macro, ambiente vazio, maquete, vista aérea, documento, close de mão...). Sem logotipo, sem texto, sem rosto de pessoa real, sem marca de terceiros.
- Escolha poucas cenas para virar clipe de vídeo curto e algumas para uma animação por código.

## Verdade e prudência
- Tudo verdade e presente no dossiê, com o link que você abriu. Fato de uma fonte só: diga "segundo ...". Nunca invente fala, pensamento ou diálogo.
- Respeito com pessoas reais. Não acuse ninguém de crime sem decisão judicial documentada, e então diga "segundo a decisão de ...".
- Processo em andamento: diga em que fase está e que pode mudar.
- Números por extenso na narração (voz sintética). Não copie frases de outros vídeos ou matérias.
- Marque "reconstituição ilustrativa" quando a imagem não for documento real.
- Um humano confere os fatos antes de publicar. Roteiro sobre empresas reais publicado sem conferência pode difamar.

## Formato do `roteiro.json`
```
{"titulo": "...", "titulo_youtube_opcoes": ["...","...","..."],
 "capitulos": [{"ato": 1, "titulo": "curto"}],
 "cenas": [{"id": 1, "ato": 1, "frases": ["uma frase falada", "outra"],
   "tipo_visual": "gancho|titulo_ato|numero_gigante|grafico_barras|grafico_linha|linha_do_tempo|mapa|ficha_tecnica|manchete|comparacao|foto|frase|revelacao|chamada",
   "texto_tela": "poucas palavras", "dados": {"só valores confirmados"},
   "prompt_imagem": "em inglês, ... ou null",
   "clipe_ia": "prompt em inglês ou null", "animacao": "ideia curta ou null",
   "fontes": ["url"]}]}
```
