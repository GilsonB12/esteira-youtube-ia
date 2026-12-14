
function tubos(p) {
  const origens = p.origens;
  const destinos = p.destinos;
  const ys = destinos.map((_, i) => destinos.length === 1 ? 244 :
    70 + i * 348 / (destinos.length - 1));
  const rotas = ys.map((y,i) => {
    const inicio = origens ? y : 244;
    const d = 'M 342 '+inicio+' H 495 C 590 '+inicio+' 575 '+y+' 690 '+y+' H 878';
    return '<g class="tubo" data-destaque="'+(i === (p.destaque ?? destinos.length-1))+'">'+
      '<path class="tubo-casca" d="'+d+'"/><path class="tubo-miolo" d="'+d+'"/>'+
      '<path class="tubo-luz" d="'+d+'"/>'+Array.from({length:6},()=>
        '<circle class="viajante" r="6"/>').join("")+'</g>';
  }).join("");
  const caixa = (x,y,tipo,txt) => '<div class="no-tubo '+tipo+'" style="--nx:'+x+
    '%;--ny:'+(100*y/488)+'%"><i></i><b data-fit>'+esc(txt)+'</b></div>';
  return '<div class="circuito"><svg viewBox="0 0 1220 488" preserveAspectRatio="none" aria-hidden="true">'+
    rotas+(p.modo==="passagem"?'<g class="valvula"><circle cx="610" cy="244" r="34"/>'+
    '<path d="M610 225v38"/></g>':'')+'</svg>'+
    (origens ? ys.map((y,i)=>caixa(0,y,"entrada-tubo",origens[i])).join("") :
      caixa(0,244,"entrada-tubo",p.origem))+
    destinos.map((txt,i)=>caixa(72,ys[i],"saida-tubo",txt)).join("")+
    (p.modo==="passagem" ? '<div class="zero-tubo">Linha do zero</div>' : '')+'</div>';
}

function rede(p) {
  if (p.modo === "fita" || p.modo === "sequencia" || p.modo === "memoria") {
    return '<div class="fita '+p.modo+'">'+
      (p.modo==="memoria" ? '<div class="bandeja"></div>' : '<div class="fita-base"></div>')+
      '<div class="blocos">'+Array.from({length:p.modo==="memoria"?8:6},(_,i)=>
        '<div class="bloco" style="--i:'+i+'"><i></i><i></i><i></i></div>').join("")+
      '</div></div>';
  }
  if (p.modo === "faixas") {
    return '<div class="faixas-rede">'+Array.from({length:3},(_,i)=>
      '<div class="faixa-rede" style="--i:'+i+'"><span></span><span></span><span></span></div>').join("")+
      '<div class="chip-rede" aria-hidden="true"><i></i></div></div>';
  }
  return '<div class="rede"><div class="trilho-rede"><i></i></div>'+
    p.etapas.map((v,i)=>'<div class="etapa-rede focus"><div class="icone-rede i'+i+
      '" aria-hidden="true"><i></i><b></b></div><strong data-fit>'+esc(v)+'</strong></div>').join("")+'</div>';
}

function cartoes(p) {
  return '<div class="cartoes-3d-grade'+(p.virada?' virada':'')+'" style="--n:'+p.cartoes.length+'">'+p.cartoes.map(card=>
    '<article class="cartao-3d"><div class="glass folha-3d focus">'+
    label(card.rotulo)+card.linhas.map((v,j)=>'<p class="'+(j===0?'linha-primeira':'linha-detalhe')+
      '" data-fit>'+esc(v)+'</p>').join("")+'</div></article>').join("")+'</div>';
}

function trilho(p, papel=false) {
  return '<div class="trilho-anima'+(papel?' carne':'')+'" style="--n:'+p.marcos.length+'">'+
    '<div class="trilho-luz"><i></i></div>'+p.marcos.map((m,i)=>
      '<article class="marco" style="--i:'+i+'"><span></span><div class="glass marco-folha focus"><strong data-fit>'+
      esc(m.data)+'</strong>'+sub(m.texto)+'</div></article>').join("")+'</div>';
}

function contador(p) {
  return '<div class="contador"><div class="orbita"></div><div class="orbita"></div><div class="orbita"></div>'+
    Array.from({length:25},(_,i)=>'<i class="faisca" style="--angulo:'+i*137.508+
      'deg;--raio:'+(135+i%7*35)+'px;--atraso:'+((i*7)%17/17)+'"></i>').join("")+
    '<div class="glass visor-contador"><strong data-contador data-fit>'+esc(numeroFormatado(p,p.valor))+
    '</strong>'+label(p.unidade)+'</div></div>';
}

function numeroFormatado(p, n) {
  return (p.prefixo || "")+pt(n)+(p.sufixo || "");
}

function barrasVidro(c,p) {
  const pontos = p.pontos.map(({rotulo,valor})=>({x:rotulo,y:valor}));
  if (p.orientacao !== "vertical" || pontos.some(v=>v.y<0)) {
    return '<div class="barras-novas">'+bars(c,pontos)+'</div>';
  }
  const max = Math.max(...pontos.map(v=>v.y),0) || 1;
  return '<div class="glass barras-verticais">'+pontos.map((v,i)=>
    '<div class="coluna focus"><strong>'+esc(pt(v.y))+'</strong><div><i style="--altura:'+
    (100*v.y/max)+'%;--i:'+i+'"></i></div><p data-fit>'+esc(v.x)+'</p></div>').join("")+'</div>';
}

function pilhas(p) {
  return '<div class="pilhas">'+p.pilhas.map((rotulo,i)=>
    '<div class="pilha '+(i===p.esvaziar?'esvazia':'')+'"><div class="cilindro">'+
    Array.from({length:8},(_,k)=>'<i style="--i:'+k+'"></i>').join("")+'</div>'+label(rotulo)+'</div>').join("")+'</div>';
}

function cenaAnimada(c, fallback) {
  const a = c.animacao;
  const p = a?.parametros;
  const renderizadores = {
    fluxo_tubos:()=>tubos(p), pulso_rede:()=>rede(p), cartoes_3d:()=>cartoes(p),
    calendario_recuo:()=>trilho(p), contador_gigante:()=>contador(p), barras_vidro:()=>barrasVidro(c,p),
    carne_desdobra:()=>trilho(p,true), moedas_tubos:()=>pilhas(p), pilha:()=>pilhas(p)
  };
  const desenhar = a && Object.hasOwn(renderizadores,a.componente) && renderizadores[a.componente];
  const titulo = (p?.titulo || c.titulo).replace(/\s*[•·]\s*Reconstituição ilustrativa$/i,"");
  const origem = p?.fonte || c.fonte;
  const credito = origem ? '<small class="credito-cena" data-fit>'+esc(origem)+'</small>' : '';
  if (!desenhar) {
    if (c.clipe) {
      return '<div class="scene-inner photo-inner">'+glass("photo-copy",label("Reconstituição visual")+h(titulo))+
        '</div>'+credito;
    }
    return fallback(c)+(c.tipo==="manchete" ? '' : credito);
  }
  const barras = a.componente==="barras_vidro";
  const contexto = barras && /^base zero[.!]?$/i.test(p.contexto?.trim())
    ? "" : semRepetirTitulo(titulo,p.contexto);
  const detalhes = barras && !titulo.includes(p.unidade)
    ? [p.unidade,contexto].filter(Boolean).join(" • ") : contexto;
  const esquema = /^(fluxo_tubos|pulso_rede|carne_desdobra|moedas_tubos|pilha)$/.test(a.componente);
  const fundo = c.imagem && !c.clipe ? '<div class="photoplate foto-animada">'+img(c)+'</div>' : '';
  return fundo+'<div class="scene-inner composicao-animada '+a.componente+'"><div class="cabeca-anima">'+
    (p.ilustracao && esquema ? label("Ilustração") : '')+h(titulo)+sub(detalhes)+'</div>'+
    '<div class="palco-anima">'+desenhar()+'</div></div>'+credito;
}

function prepararTubos(cenas) {
  for (const cena of cenas) {
    const tubos = all(".tubo",cena);
    if (!tubos.length) continue;
    cena.classList.add("medindo");
    for (const tubo of tubos) {
      const caminho = q(".tubo-miolo",tubo);
      const comprimento = caminho.getTotalLength();
      tubo.pontos = Array.from({length:201},(_,i)=>caminho.getPointAtLength(comprimento*i/200));
    }
    cena.classList.remove("medindo");
  }
}

function moverAnimacao(el,c,t,dur,periodo,fase) {
  const p = c.animacao?.parametros;
  const palco = q(".palco-anima",el);
  const deslocar = Math.min(1,t/Math.min(5,dur));
  const tomada = ease((t%periodo)/.65);
  const angulo = [-1,0,1][c.enquadramento];
  const x = angulo*18*(1-deslocar)+((fase%2)?13:-13)*(fase ? tomada : 0);
  const escala = 1 + .018*deslocar + (fase%2 ? .024*tomada : 0);
  if (palco) gsap.set(palco,{x,scale:escala,rotationZ:angulo*.6*(1-deslocar)});
  if (!palco && !c.clipe && c.tipo !== "foto" && c.tipo !== "gancho") {
    gsap.set(q(".scene-inner",el),{x:angulo*38 + x,scale:escala});
  }
  if (c.clipe) {
    gsap.set(q("#clipe-"+c.id),{x:angulo*16+x*.35, y:angulo*10, scale:1.035+escala-1});
  }
  if (!p || !palco) return;
  const progress = delay => ease((t-delay)/1.45);
  const passagem = p.modo==="passagem" || p.revelar;
  const palavra = p.gatilho && c.frases.flatMap(f=>f.palavras).find(w=>
    w.w.toLowerCase().includes(p.gatilho.toLowerCase()));
  const revelacao = palavra ? palavra.s-c.inicio/R.fps : Math.min(4,dur*.38);
  const virada = ease((t-revelacao)/.85);
  palco.style.setProperty("--mov",progress(0));
  palco.style.setProperty("--onda",clamp((t%periodo)/periodo));
  palco.style.setProperty("--virada",virada);
  palco.style.setProperty("--brilho-cena",.5+.5*Math.sin(t*2.1));
  all(".tubo",palco).forEach((g,i)=>{
    const destaque = g.dataset.destaque==="true";
    const ordem = p.modo==="paralelo" ? 0 : i;
    const ativo = (passagem && destaque) ? virada : progress(ordem*.22);
    g.classList.toggle("aceso",destaque && t>=revelacao);
    gsap.set(q(".tubo-luz",g),{opacity:ativo});
    all(".viajante",g).forEach((n,j)=>{
      const f = ((t*.24-j*.105-ordem*.12)%1+1)%1;
      const indice = f*(g.pontos.length-1);
      const a = g.pontos[Math.floor(indice)], b = g.pontos[Math.ceil(indice)];
      const frac = indice%1;
      gsap.set(n,{attr:{cx:a.x+(b.x-a.x)*frac,cy:a.y+(b.y-a.y)*frac},opacity:ativo*Math.sin(Math.PI*f)});
    });
  });
  const pulso = q(".trilho-rede i",palco);
  if (pulso) {
    const volta = p.modo === "ida_volta";
    const f = clamp((t%periodo)/(periodo-.5));
    pulso.style.left = (100*(volta ? Math.sin(Math.PI*f) : f))+"%";
    pulso.style.opacity = Math.sin(Math.PI*f);
  }
  all(".cartao-3d",palco).forEach((n,i,cartoes)=>{
    const v = p.virada && i ? virada : progress(i*.24);
    const lado = Math.sign(i-(cartoes.length-1)/2);
    gsap.set(n,{x:lado*245*(1-v),y:32*(1-v),rotationY:lado*72*(1-v),
      opacity:v});
  });
  const marcos = all(".marco",palco);
  const ordem = marcos.map((_,i)=>p.sentido==="recuo" && marcos.length>2 ? marcos.length-1-i : i);
  const deslocamento = marcos.length === 1 ? 1 : .82;
  const indice = Math.min(marcos.length-1,Math.floor(t/deslocamento));
  marcos.forEach((n,i)=>{
    const v = progress(ordem[i]*deslocamento*.65);
    gsap.set(n,{y:(p.sentido==="recuo"?-1:1)*75*(1-v),rotationX:(c.animacao.componente==="carne_desdobra"?-88:-27)*(1-v),
      opacity:v});
    n.classList.toggle("marco-atual",i===ordem[indice]);
  });
  const metrica = q("[data-contador]",palco);
  if (metrica) {
    const f = ease(t/Math.min(3,dur*.6));
    const casas = (String(p.valor).split(".")[1] || "").length;
    const m = 10**casas;
    metrica.textContent = numeroFormatado(p,f===1 ? p.valor : Math.sign(p.valor)*Math.floor(Math.abs(p.valor)*f*m)/m);
  }
  all(".coluna i",palco).forEach((n,i)=>gsap.set(n,{scaleY:progress(i*.19)}));
  all(".pilha .cilindro i",palco).forEach(n=>{
    const i = Number(n.style.getPropertyValue("--i"));
    const v = progress(i*.17);
    const esvazia = n.closest(".esvazia");
    const sai = esvazia ? ease((t-Math.min(4,dur*.5)-(7-i)*.15)/1.2) : 0;
    gsap.set(n,{y:-95*(1-v)-130*sai,opacity:v*(1-sai)});
  });
}
