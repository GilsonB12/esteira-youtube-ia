
const q = (s, el = document) => el.querySelector(s);
const all = (s, el = document) => [...el.querySelectorAll(s)];
const esc = x => String(x ?? "").replace(/[&<>"']/g, c => (
  {"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}[c]
));
const clamp = x => Math.min(1, Math.max(0, x));
const ease = x => 1 - (1 - clamp(x)) ** 3;
const pt = x => x.toLocaleString("pt-BR", {maximumFractionDigits: 12});
const num = x => typeof x === "number" && Number.isFinite(x);
const valor = x => Array.isArray(x) ? x.map(valor).join(" · ")
  : typeof x === "object" && x ? Object.entries(x).map(([k,v]) => rotulo(k) + " " + valor(v)).join(" · ")
  : num(x) ? pt(x) : String(x ?? "");
const rotulo = k => k.replace(/_/g, " ").replace(/^km (\d+)$/, (_, n) => pt(Number(n)) + " km");
const h = x => '<h1 data-fit>' + esc(x) + '</h1>';
const label = x => x ? '<p class="eyebrow">' + esc(x) + '</p>' : '';
const sub = x => x ? '<p class="sub" data-fit>' + esc(x) + '</p>' : '';
const glass = (cls, html) => '<div class="glass ' + cls + '">' + html + '</div>';
const img = c => c.imagem ? '<img src="assets/' + esc(c.imagem) + '" alt="">' : '';
const fonte = c => c.fonte ? '<small class="source">' + esc(c.fonte) + '</small>' : '';
const capitulo = c => R.capitulos.find(a => a.ato === c.ato);

function semRepetirTitulo(titulo, detalhe) {
  if (!detalhe) return "";
  const normalizar = texto => texto.toLocaleLowerCase("pt-BR").trim().replace(/[.!?]+$/, "")
    .split(/[^\p{L}\p{N}]+/u).filter(Boolean).join(" ");
  const texto = normalizar(detalhe);
  const principal = normalizar(titulo);
  return texto && (principal === texto || principal.startsWith(texto + " ")) ? "" : detalhe;
}
const detalheCena = (c, detalhe) => c.enquadramento == null ? detalhe : semRepetirTitulo(c.titulo, detalhe);

function foto(c, classe) {
  const extra = c.editorial;
  const contexto = extra.contexto || c.dados.local || c.dados.modelo || "";
  const lado = {esquerda:" foto-esquerda",direita:" foto-direita",topo:" foto-topo"}[extra.lado] || "";
  return '<div class="photoplate">' + img(c) + '</div>' +
    '<div class="scene-inner photo-inner'+lado+'">' +
    glass("photo-copy "+classe, label(c.imagem ? "Reconstituição visual" : "") + h(c.titulo) + sub(detalheCena(c,contexto))) +
    '</div>';
}

function numero(c) {
  const d = c.dados, e = c.editorial;
  const n = d[e.metrica || "valor"];
  if (!num(n)) return '<div class="scene-inner center">' + glass("quote", h(c.titulo)) + '</div>';
  const exibido = n / (e.divisor || 1);
  const texto = e.sem_milhar ? String(exibido) : pt(exibido);
  const prefixo = e.prefixo ?? ({USD:"US$ ", BRL:"R$ "}[d.moeda] || "");
  const unidade = e.unidade ?? d.unidade ?? "";
  const unido = unidade === "%" ? "%" : "";
  return '<div class="scene-inner center"><div class="anels"></div>' +
    glass("metric", '<div class="metric-value" data-fit>' + esc(prefixo + texto + unido) + '</div>' +
      (unido ? '' : label(unidade)) + h(c.titulo) + sub(detalheCena(c,e.contexto || d.qualificador || d.rotulo))) + '</div>';
}
function pares(d, ignorar = []) {
  return Object.entries(d).filter(([k,v]) => v != null && !["fonte","titulo",...ignorar].includes(k));
}
function cards(itens) {
  return '<div class="cards" style="--cols:'+Math.min(itens.length, 3)+'">' +
    itens.map(([k,v]) => glass("fact focus", label(k) + sub(valor(v)))).join("") + '</div>';
}
function tabela(c) {
  const itens = pares(c.dados).map(([k,v]) => [c.editorial.rotulos?.[k] || rotulo(k),v]);
  return '<div class="scene-inner tech"><div class="title-block">' + label("Ficha técnica") + h(c.titulo) +
    '</div>' + cards(itens) + '</div>';
}
function comparacao(c) {
  const itens = Object.values(c.dados).filter(x => x?.rotulo && x?.valor != null);
  return '<div class="scene-inner compare"><div class="title-block">' + h(c.titulo) + '</div><div class="compare-grid">' +
    itens.map(x => glass("compare-card focus", label(x.rotulo) + sub(valor(x.valor)))).join("") + '</div></div>';
}
function manchete(c) {
  const d = c.dados;
  const detalhe = d.subtitulo || d.mudanca || d.situacao || d.despacho || d.empresa;
  return '<div class="scene-inner press">' + glass("press-card",
    '<div class="press-source">' + fonte(c) + '</div><h1 data-fit><mark>' + esc(c.titulo) +
    '</mark></h1>' + sub(detalheCena(c,detalhe))) + '</div>';
}
function cronologia(c) {
  const marcos = c.dados.eventos || [];
  return '<div class="scene-inner history"><div class="title-block">' + h(c.titulo) +
    '</div><div class="time-rail">' + marcos.map(m => '<div class="time-node focus"><i></i>' +
      glass("milestone", '<strong data-fit>' + esc(m.ano) + '</strong>' + sub(m.fato)) +
      '</div>').join('') + '</div></div>';
}
function serie(c) {
  const d = c.dados;
  const ys = d.valores || d.eixo_y || [];
  const xs = d.rotulos || d.eixo_x || [];
  return ys.map((y,i) => ({y,x:xs[i]})).filter(p => num(p.y) && p.x != null);
}
function bars(c, pontos) {
  if (pontos.length === 1) {
    return glass("single focus", '<strong data-fit>' + esc(pt(pontos[0].y)) + '</strong>' +
      label(c.dados.unidade) + sub(pontos[0].x));
  }
  const lo = Math.min(0,...pontos.map(p=>p.y));
  const hi = Math.max(0,...pontos.map(p=>p.y));
  const escala = 100/(hi-lo || 1);
  return glass("bars", pontos.map(({x,y}) => '<div class="bar-row focus"><div class="bar-caption">' +
    '<p data-fit>' + esc(x) + '</p><strong>' + esc(pt(y)) + '</strong></div>' +
    '<div class="barra"><i style="--left:' + ((Math.min(0,y)-lo)*escala) + '%;--width:' +
    (Math.abs(y)*escala) + '%"></i></div></div>').join(""));
}
function linha(pontos, unidade) {
  const W = 1040, H = 390, L = 85, B = 321, D = 955;
  const vals = pontos.map(p => p.y);
  const menor = Math.min(...vals), maior = Math.max(...vals);
  const span = maior - menor || Math.max(Math.abs(maior)*.1, 1);
  const lo = menor-span*.24, hi = maior+span*.24;
  const xp = pontos.map(p=>p.x);
  const numerico = xp.every(num) && Math.min(...xp) !== Math.max(...xp);
  const x = (p,i) => L + (D-L)*(numerico ? (p.x-Math.min(...xp))/(Math.max(...xp)-Math.min(...xp)) : i/(pontos.length-1));
  const y = p => B - (B-36)*(p.y-lo)/(hi-lo);
  let ultimaX = -Infinity, nivel = 0;
  const coordenadas = pontos.map((p,i) => {
    const px = x(p,i);
    nivel = numerico && Math.abs(px-ultimaX) < 112 ? 1-nivel : 0;
    ultimaX = px;
    return [px, y(p), p, nivel];
  });
  return glass("line-chart", '<svg viewBox="0 0 '+W+' '+H+'" aria-label="Série de valores do roteiro">' +
    [74,149,224,299].map(v=>'<path class="chart-grid" d="M52 '+v+' H990"/>').join('') +
    '<polyline class="chart-line" pathLength="1" points="'+coordenadas.map(p=>p.slice(0,2).join(',')).join(' ')+'"/>' +
    coordenadas.map(([a,b,p,nivel])=>'<g class="chart-point"><circle cx="'+a+'" cy="'+b+'" r="10"/>' +
      '<text x="'+a+'" y="'+(b+(nivel ? 45 : -24))+'">'+esc(unidade === "ano" ? String(p.y) : pt(p.y))+'</text></g>').join('') + '</svg>' +
    '<div class="line-labels">' + coordenadas.map(([a,,p,nivel]) =>
      '<div style="--x:'+(a/W*100)+'%;--linha:'+nivel+'" class="line-label focus" '+(numerico?'':'data-cat')+'>'+esc(p.x)+'</div>').join('') + '</div>');
}
function grafico(c) {
  const pontos = serie(c);
  const desenharLinha = c.tipo === "grafico_linha" && pontos.length >= 3;
  const vis = desenharLinha ? linha(pontos, c.dados.unidade) : pontos.length ? bars(c, pontos) : "";
  return '<div class="scene-inner graph '+(desenharLinha?'line-layout':'bar-layout')+'"><div class="title-block">' +
    label(c.dados.unidade) + h(c.titulo) + sub(detalheCena(c,c.dados.titulo)) + '</div>' + vis + '</div>';
}
function mapaCena(c) {
  const p = (c.editorial.mapa || c.dados.mapa)?.pontos || [];
  const d = c.dados;
  const info = d.distancia_km ? pt(d.distancia_km) + " km" : d.duracao_anos ? pt(d.duracao_anos) + " anos" : "";
  return '<div class="scene-inner map-scene">' + mapa(c) + '<div class="map-copy">' +
    label("Mapa esquemático") + h(c.titulo) + sub(info) + '<div class="map-key">' +
    p.map((v,i) => '<p class="focus"><b>' + (i+1) + '</b>' + esc(v.rotulo) + '</p>').join("") + '</div></div></div>';
}
function quote(c) {
  const d = c.dados;
  return '<div class="scene-inner center"><div class="quote-rule"></div>' +
    glass("quote", h(c.titulo) + sub(detalheCena(c,d.contexto || d.subtitulo))) + '</div>';
}
function divisao(c) {
  const cap = capitulo(c);
  return '<div class="scene-inner act"><div class="act-art" aria-hidden="true">' +
    String(cap.ato).padStart(2,"0") + '</div><div class="act-title">' +
    label("Ato " + cap.ato) + h(cap.titulo) + sub(c.dados.ano ? String(c.dados.ano) : "") +
    '</div></div>';
}
function revelacao(c) {
  const m = R.misterio;
  if (!m || c.id !== m.cena_revelacao) {
    return '<div class="scene-inner center"><div class="anels"></div>' +
      glass("reveal", h(c.titulo) + sub(detalheCena(c,c.editorial.contexto))) + '</div>';
  }
  return '<div class="photoplate">' + img(c) + '</div><div class="scene-inner center">' +
    glass("reveal prereveal", h(m.antes)) + glass("reveal unlocked", h(c.titulo) +
      sub(m.explicacao) + label(c.editorial.contexto || c.dados.fonte_valor)) + '</div>';
}
function chamada(c) {
  return '<div class="scene-inner center"><div class="anels"></div>' +
    glass("closing", label(c.dados.canal || "Do Topo ao Zero") +
      h(c.titulo.split("•")[0].trim()) +
      '<svg viewBox="0 0 76 76" aria-hidden="true"><circle cx="38" cy="38" r="35"/><path d="m31 24 22 14-22 14Z"/></svg>') + '</div>';
}
const tipos = {
  gancho:c=>foto(c,"hook-copy"), foto:c=>foto(c,""), titulo_ato:divisao, numero_gigante:numero,
  grafico_barras:grafico, grafico_linha:grafico, linha_do_tempo:cronologia, mapa:mapaCena,
  ficha_tecnica:tabela, manchete, comparacao, frase:quote, revelacao, chamada
};
q("#arquivo").textContent = R.rotulo;
q("#caps").innerHTML = R.capitulos.map(c => '<span title="' + esc(c.titulo) +
  '" style="flex:'+(c.fim-c.inicio)+'"><i></i></span>').join("");
q("#cenas").innerHTML = R.cenas.map(c => '<section class="cena '+c.tipo+' variacao-'+
  (c.enquadramento ?? c.id%3)+(c.imagem?' com-foto':' sem-foto')+
  (c.clipe?' com-clipe':'')+'" data-cena="'+c.id+'">'+
  (c.enquadramento != null ? cenaAnimada(c, tipos[c.tipo]) : tipos[c.tipo](c))+'</section>').join("");
if (R.misterio) q("#misterio b").textContent = R.misterio.rotulo;

const cenasDOM = all(".cena");
if (R.cenas.some(c=>c.animacao)) prepararTubos(cenasDOM);
const nav = all("#caps span");
const ambiente = q(".ambiente");
const flash = q("#flash");
const legenda = q("#legenda");
const capsule = q("#misterio");
const blocks = new Map(R.cenas.map(c => [c.id,c.frases.flatMap(f => {
  const ps = [];
  let bloco = [], car = 0;
  function fechar() {
    if (bloco.length) ps.push({inicio:bloco[0].s,fim:Math.min(f.t1,bloco.at(-1).e) + .12,words:bloco});
    bloco = []; car = 0;
  }
  for (const p of f.palavras) {
    const gatilho = R.misterio && c.id === R.misterio.cena_revelacao &&
      Math.ceil(p.s * R.fps) === R.misterio.revela;
    if (bloco.length && (gatilho || car + p.w.length > 59 || bloco.length >= 9)) fechar();
    bloco.push(p); car += p.w.length + 1;
  }
  fechar();
  return ps;
})]));

function ajustar(el) {
  all("[data-fit]",el).forEach(no => {
    const limite = parseFloat(getComputedStyle(no).getPropertyValue("--max-h")) || 250;
    let tamanho = parseFloat(getComputedStyle(no).fontSize);
    while ((no.scrollHeight > limite || no.scrollWidth > no.clientWidth + 2) && tamanho > 19) {
      tamanho -= 2;
      no.style.fontSize = tamanho + "px";
    }
  });
}
let ativo = -1, blocoAtivo, palavraAtiva = -2;
function render(seg) {
  const frame = Math.min(R.offset + Math.round(seg*R.fps), R.total-1);
  let a = 0, b = R.cenas.length-1;
  while (a < b) {
    const i = (a+b+1)>>1;
    if (R.cenas[i].inicio <= frame) a = i;
    else b = i-1;
  }
  const c = R.cenas[a], el = cenasDOM[a];
  const idade = Math.max(0,(frame-c.inicio)/R.fps);
  const dur = (c.fim-c.inicio)/R.fps;
  const avancou = clamp(idade/dur);
  const periodo = [3.7,4.1,4.55][c.id%3];
  const fase = Math.floor(idade/periodo);
  const beat = idade%periodo;
  const flashBeat = fase ? Math.sin(Math.PI * clamp(beat/.82)) : 0;
  const entrada = ease(idade/.52);
  if (ativo !== a) {
    if (ativo >= 0) cenasDOM[ativo].classList.remove("ativa");
    el.classList.add("ativa");
    ativo = a;
  }
  const mostrar = !R.misterio || frame >= R.misterio.revela;
  el.classList.toggle("aberta", mostrar);
  el.style.setProperty("--entrada", entrada);
  el.style.setProperty("--brilho", (-140+280*clamp(beat/1.55))+"%");
  el.style.setProperty("--beat", flashBeat);
  el.classList.toggle("closeup", fase%2 === 1);
  ambiente.style.transform = 'translate('+(40*Math.sin(frame*.003))+'px,'+(30*Math.cos(frame*.004))+'px)';
  all("img",el).forEach(n=>{
    const prox = fase%2 ? .08 : 0;
    n.style.transform = 'scale('+(1.035+prox+ .055*avancou)+') translate('+
      ((c.id%2?1:-1)*(14*avancou + (fase%2?11:0)))+'px,0)';
  });
  const alvos = all(".focus", el);
  const foco = fase ? (fase-1)%alvos.length : -1;
  alvos.forEach((item,i)=>item.classList.toggle("hot", i===foco));
  all(".chart-line,.route",el).forEach(n=>n.style.strokeDashoffset = 1-ease(idade/1.8));
  all(".barra i",el).forEach((n,i)=>n.style.transform='scaleX('+ease((idade-i*.12)/1.5)+')');
  if (c.enquadramento != null) moverAnimacao(el, c, idade, dur, periodo, fase);
  const cap = capitulo(c);
  nav.forEach((n,i)=>{
    const p = R.capitulos[i];
    n.firstElementChild.style.transform = 'scaleX('+clamp((frame-p.inicio)/(p.fim-p.inicio))+')';
    n.classList.toggle("current", p.ato===c.ato);
  });
  q("#cap-label").textContent = 'ATO ' + cap.ato + ' · ' + cap.titulo;
  const diff = R.misterio ? (frame-R.misterio.revela)/R.fps : -1;
  capsule.hidden = !R.misterio || frame < R.misterio.abre || diff >= .45;
  capsule.classList.toggle("opened", diff >= 0);
  capsule.style.opacity = 1-ease(diff/.45);
  flash.style.opacity = diff >= 0 ? .47*(1-ease(diff/.63)) : 0;

  const t = frame / R.fps;
  const bloco = blocks.get(c.id).find(f=>t>=f.inicio && t<f.fim);
  if (bloco !== blocoAtivo) {
    legenda.style.visibility = bloco ? "visible" : "hidden";
    legenda.innerHTML = bloco ? '<div>' + bloco.words.map(p=>'<span>'+esc(p.w)+'</span>').join(' ')+'</div>' : '';
    blocoAtivo = bloco;
    palavraAtiva = -2;
  }
  if (bloco) {
    const i = bloco.words.findIndex(p=>t>=p.s && t<p.e);
    if (i !== palavraAtiva) {
      all("span",legenda).forEach((n,j)=>n.classList.toggle("atual",j===i));
      palavraAtiva = i;
    }
  }
}

const tl = gsap.timeline({paused:true,onUpdate:()=>render(tl.time())});
tl.to({v:0},{v:1,duration:R.dur,ease:"none"},0);
window.__timelines = {main:tl};
window.addEventListener("hf-seek",e=>render(e.detail.time));
document.fonts.ready.then(()=>{
  cenasDOM.forEach((el,i)=>{
    el.classList.add("medindo");
    const contador = q("[data-contador]",el);
    if (contador) {
      const p = R.cenas[i].animacao.parametros;
      contador.textContent = numeroFormatado(p,p.valor);
    }
    ajustar(el);
    el.classList.remove("medindo");
  });
  render(tl.time());
});
render(0);
