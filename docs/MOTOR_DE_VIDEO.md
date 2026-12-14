
# Motor de vídeo (documentário com gráficos animados)

Da raiz do repositório, passe a pasta do episódio a `python motor/finalizar.py EPISODIO --modo teste`. O motor usa Python com NumPy, Node com HyperFrames local, Chrome e FFmpeg/FFprobe no PATH. `HYPERFRAMES_CLI` e `HYPERFRAMES_BROWSER_PATH` podem apontar para instalações locais.

- `--modo teste` salva uma amostra de cada layout, cada cena animada, uma cena com clipe e até dez cenas sorteadas em `video/trabalho/quadros`. As cópias em `quadros/animacoes_revisadas` trazem o ID da cena e o componente no nome. Também salva `video/trabalho/previa_20s.mp4`. Use `--inicio SEGUNDOS` para variar a posição da prévia.
- `--modo quadros`, `--modo previa` e `--modo descricao` rodam essas etapas individualmente.
- `--modo render` exige a voz e as imagens do roteiro. Renderiza em série, reaproveita atos com a mesma assinatura e número de quadros e junta por cópia. O mix contínuo entra na mesma operação. A descrição é atualizada com os capítulos da voz. `--saida PASTA` permite gerar outra versão.

## Entradas

- `roteiro_final.json` ou `roteiro.json`, nessa ordem, com `titulo`, `capitulos` (campos `ato` e `titulo`) e `cenas` (campos `id`, `ato`, `frases`, `tipo_visual`, `texto_tela`, `dados`, `fontes` e, se houver, `prompt_imagem`).
- `voz/tempos.json` a 30 fps e `voz/voz_faixa.wav`. Testes sem o par completo usam 2,4 palavras/s e trilha sintética.
- Fotos em `video/imagens/cena_XXX.jpg`, com o ID da cena em três dígitos.
- `video/editorial.json` opcional. Personaliza o rótulo e a descrição, seleciona uma métrica existente em `dados`, fornece coordenadas para o mapa e define o gatilho de palavra do mistério.
- Barras usam `dados.rotulos` com `dados.valores`. Linhas usam `dados.eixo_x` e `dados.eixo_y`. Dados com dois pontos viram barras. Um ponto aparece como número. O mapa aceita `mapa.regiao` e `mapa.pontos` ({rotulo, lat, lon}) nos dados ou no editorial. Sem coordenadas, os locais aparecem em um diagrama esquemático.

A saída espelha o caminho em `03_prontos` para episódios dentro de `02_edicao` (pastas na raiz do repositório); fora disso a saída vai para `saida/` dentro do episódio. O motor guarda a lista integral de referências em `video/trabalho/fontes_roteiro.txt` e usa fontes selecionadas na descrição para respeitar o limite do YouTube.

## Animações por cena

O campo `animacao` do roteiro é a direção em texto. O motor lê a escolha executável em `video/animacoes.json`, usando o ID da cena como chave. Uma cena sem mapeamento usa o layout de `tipo_visual`. As animações compartilham o relógio da composição a 30 fps e usam a posição dentro do episódio, inclusive em prévias cortadas.

```json
{
  "48": {
    "componente": "fluxo_tubos",
    "parametros": {
      "origem": "Depósito do cliente",
      "destinos": ["Saldo registrado", "Trânsito dos fundos"],
      "modo": "paralelo",
      "ilustracao": true
    }
  }
}
```

| Componente | Parâmetros |
| --- | --- |
| `fluxo_tubos` | `origem` e `destinos`. Aceita `origens` para partir de caixas paralelas, `modo: "passagem"` para abrir a válvula, `revelar: true` para reservar a rota final e `destaque` para escolher a rota pelo índice a partir de zero. |
| `pulso_rede` | `modo` aceita `ida_volta`, `primeiro_token`, `fita`, `sequencia`, `memoria` e `faixas`. Os dois primeiros usam `etapas` com os rótulos dos pontos do trajeto. |
| `cartoes_3d` | `cartoes` com dois ou três objetos de `rotulo` e `linhas`. Use as linhas para registrar valor, escopo e base. Em uma dupla, `virada: true` reserva o cartão da direita para a revelação. |
| `calendario_recuo` | `marcos` com `data` e `texto`. `sentido` aceita `recuo` e `avanco`. |
| `contador_gigante` | `valor` numérico, com `prefixo`, `sufixo` e `unidade` opcionais. |
| `barras_vidro` | `pontos` com `rotulo` e `valor` numérico, `unidade` e `orientacao` horizontal ou vertical. Mantém a base zero. |
| `carne_desdobra` | `marcos` com `data` e `texto` para as parcelas, na ordem da apresentação. |
| `moedas_tubos` ou `pilha` | `pilhas` com rótulos e `esvaziar` opcional, pelo índice a partir de zero. Os discos são esquemáticos. |

Os parâmetros opcionais `contexto` e `titulo` aceitam texto confirmado. `ilustracao: true` liga o selo em tubos, redes, carnês e pilhas esquemáticas. `gatilho` sincroniza uma revelação com a palavra da narração, usando os tempos reais quando disponíveis. Os créditos vêm de `parametros.fonte`, `dados.fonte_tela`, `dados.fonte` ou `fontes` do roteiro.

## Clipes de fundo

Coloque o MP4 em `video/clipes/cena_XXX.mp4`, com o ID em três dígitos. `clipe_ia` documenta a direção do clipe no roteiro. Quando o arquivo aparece, o motor prepara uma placa 16:9 com corte central, correção de cor, vinheta, nitidez moderada e grão fino. Remove o áudio original e usa o vídeo por baixo do vidro. Cenas curtas cortam o clipe. Cenas longas usam ida e volta com zoom sutil. Sem MP4, o motor mantém o tratamento de foto do layout original.

Para testar com um clipe sintético separado, passe `--clipes PASTA` em `--modo teste`. O arquivo real continua resolvido em `video/clipes/` no uso padrão.


## Arquivos que você precisa pôr em `motor/assets/`
O repositório não traz `gsap.min.js` nem as fontes Inter (400, 700, 800 e 900, em `.woff2`). Baixe do site oficial de cada um, respeitando a licença, e salve com os mesmos nomes que `visual.css` e `modelo.html` usam.
