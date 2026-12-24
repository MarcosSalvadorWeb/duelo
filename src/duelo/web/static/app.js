"use strict";
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const pct = v => v == null ? "sem dados" : Math.round(v * 100) + "%";
const el = (tag, props = {}, ...filhos) => { const e = Object.assign(document.createElement(tag), props); e.append(...filhos); return e; };
async function api(rota, corpo) {
  const r = await fetch("/api/" + rota, corpo === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
  const dados = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof dados.detail === "string" ? dados.detail : "Algo deu errado.");
  return dados;
}
let I, E, papel = "ataca", ultimaRodada = null, rodando = false;
const mapaDe = c => I.mapas.find(m => m.chave === c);

/* --- desenho do mapa --- */
const COR = { "#": "#7d6a50", "%": "#5f4f3b", "=": "#8a5a3e", ".": "#ead9b4", ",": "#dccba6", i: "#c6b48f", A: "#e9c9a0", B: "#e9c9a0", c: "#b98a50", C: "#97683a", a: "#97683a", b: "#97683a", m: "#5a6d94", n: "#a5513c" };
function prepararTela(c, m, largura) {
  const w = largura || c.parentElement.clientWidth || 600, dpr = window.devicePixelRatio || 1, u = w / m.linhas[0].length;
  c.width = w * dpr; c.height = u * m.linhas.length * dpr;
  const x = c.getContext("2d"); x.scale(dpr, dpr);
  return { x, u };
}
function desenharMapa(x, m, u, nomes) {
  m.linhas.forEach((l, j) => [...l].forEach((c, i) => { x.fillStyle = COR[c]; x.fillRect(i * u, j * u, u + .6, u + .6); }));
  for (const l of "AB") {
    x.fillStyle = "rgb(181 64 42 / .8)"; x.font = `700 ${u * 2.4}px "Ubuntu Condensed", sans-serif`; x.textAlign = "center"; x.textBaseline = "middle";
    x.fillText(l, (m[l][0] + .5) * u, (m[l][1] + .6) * u);
  }
  if (nomes) rotulos(x, m, u);
}
function rotulos(x, m, u) {
  x.font = `600 ${Math.max(10, Math.min(13, u * .62))}px Ubuntu, "Segoe UI", sans-serif`; x.textAlign = "center"; x.textBaseline = "middle";
  const usados = [];
  for (const z of m.zonas) {
    if (/^Local/.test(z.nome)) continue;
    const w = x.measureText(z.nome).width + 8; let cx = Math.max(w / 2, Math.min(m.linhas[0].length * u - w / 2, (z.x + .5) * u)), cy = (z.y + .5) * u - u * .9;
    while (usados.some(r => Math.abs(r[0] - cx) < (r[2] + w) / 2 && Math.abs(r[1] - cy) < 16)) cy += 8;
    usados.push([cx, cy, w]);
    x.fillStyle = "rgb(248 239 221 / .86)"; x.fillRect(cx - w / 2, cy - 8, w, 16);
    x.fillStyle = css("--tinta"); x.fillText(z.nome, cx, cy);
  }
}
const naTela = (m, u, p) => [p[0] / m.lado * u, (m.linhas.length - p[1] / m.lado) * u];

/* --- jogar --- */
const NOMES = {
  agressividade: ["Agressividade", "avança e corre mais", 0, 100], paciencia: ["Paciência", "espera mais antes de se mexer", 0, 100],
  curiosidade: ["Curiosidade", "testa mais planos novos", 0, 100], memoria: ["Memória", "rodadas até um hábito seu perder metade do peso", 2, 60],
};
function opcoes(caixa, lista, chave, desenho) {
  caixa.replaceChildren(...lista.map(o => {
    const b = el("button", { className: "opcao", type: "button" }); b.setAttribute("role", "radio"); b.dataset.valor = o.chave;
    if (desenho) b.append(el("canvas"));
    b.append(el("b", { textContent: o.nome }), el("span", { textContent: o.descricao }));
    if (desenho) {
      const achadas = (I.reliquias[o.chave] || 0).toString(2).replace(/0/g, "").length;
      b.append(el("span", { textContent: `Relíquias achadas: ${achadas} de ${o.reliquias}` }));
    }
    b.onclick = () => { E[chave] = o.chave; if (chave === "atitude") { E.personalidade = { ...o.personalidade }; botoes(); } marcar(); };
    return b;
  }));
}
function marcar() {
  for (const [id, chave] of [["#mapas", "mapa"], ["#niveis", "nivel"], ["#atitudes", "atitude"]])
    $$(".opcao", $(id)).forEach(b => b.setAttribute("aria-checked", b.dataset.valor === E[chave]));
}
function botoes() {
  $("#botoes").replaceChildren(...Object.entries(NOMES).map(([k, [nome, texto, min, max]]) => {
    const saida = el("output", { textContent: E.personalidade[k] }), r = el("input", { type: "range", min, max, value: E.personalidade[k] });
    r.oninput = () => { E.personalidade[k] = +r.value; saida.textContent = r.value; };
    return el("label", { className: "botao" }, el("span", { textContent: nome }), saida, r, el("small", { textContent: texto }));
  }));
}
function desenharMapas() {
  $$("#mapas .opcao").forEach(b => { const m = mapaDe(b.dataset.valor), c = $("canvas", b), { x, u } = prepararTela(c, m, b.clientWidth - 30); desenharMapa(x, m, u); });
}
function telaJogar() {
  opcoes($("#mapas"), I.mapas, "mapa", true); opcoes($("#niveis"), I.niveis, "nivel"); opcoes($("#atitudes"), I.atitudes, "atitude");
  botoes(); marcar(); desenharMapas();
  $("#resolucao").replaceChildren(...I.resolucoes.map(r => el("option", { value: r, textContent: r.replace("X", " × ") })));
  for (const [id, chave] of [["#papel", "papel"], ["#rodadas-n", "rodadas"], ["#resolucao", "resolucao"]]) {
    $(id).value = E[chave]; $(id).onchange = () => { E[chave] = chave === "resolucao" ? $(id).value : +$(id).value; };
  }
  $("#tela-cheia").checked = E.tela_cheia; $("#tela-cheia").onchange = e => { E.tela_cheia = e.target.checked; };
  const s = $("#sensibilidade"); s.value = E.sensibilidade; $("#sens-valor").textContent = (+s.value).toFixed(1);
  s.oninput = () => { E.sensibilidade = +s.value; $("#sens-valor").textContent = (+s.value).toFixed(1); };
}
$("#entrar").onclick = async () => {
  if (rodando) { await api("parar", {}); return acompanhar(); }
  $("#estado-jogo").textContent = "Abrindo o jogo.";
  try { situacao(await api("jogar", E)); } catch (e) { $("#estado-jogo").textContent = e.message; }
};
function situacao(s) {
  const mudou = s.rodando !== rodando || (s.partida && `${s.partida.id}/${s.rodadas}` !== ultimaRodada);
  rodando = s.rodando; ultimaRodada = s.partida ? `${s.partida.id}/${s.rodadas}` : null;
  $("#entrar").textContent = rodando ? "Fechar o jogo" : "Entrar no jogo";
  const p = s.partida;
  let t = "";
  if (s.erro) t = `O jogo não abriu: ${s.erro}`;
  else if (rodando) t = p ? `Partida em andamento: você ${p.placar_jogador}, rival ${p.placar_rival}.` : "O jogo está abrindo em outra janela.";
  else if (p) t = `Última partida: você ${p.placar_jogador}, rival ${p.placar_rival}. Veja em Rodadas o que ele pensou.`;
  $("#estado-jogo").textContent = t;
  $("#aviso").textContent = rodando ? t : "";
  if (mudou && !$("#tela-jogar").checkVisibility()) mostrar();
}
async function acompanhar() { try { situacao(await api("situacao")); } catch { $("#aviso").textContent = "A central parou de responder."; } }

/* --- o que ele aprendeu --- */
function vazio(id, corpo, texto) { $(id).hidden = !texto; $(corpo).hidden = !!texto; if (texto) $(id).textContent = texto; return !!texto; }
async function telaAprendeu() {
  const chave = $("#a-mapa").value, d = await api("aprendido?mapa=" + chave), p = d.papeis[papel], m = mapaDe(chave);
  $$("#tela-aprendeu .par button").forEach(b => b.setAttribute("aria-checked", b.dataset.papel === papel));
  $("#lembrar").hidden = !d.esquecidas; $("#esquecer").disabled = !d.rodadas;
  if (vazio("#a-vazio", "#a-corpo", !d.rodadas && !d.esquecidas ? "Ele ainda não viu você jogar neste mapa. Depois da primeira partida, aparece aqui o que ele aprendeu." : "")) return;
  const { x, u } = prepararTela($("#a-tela"), m);
  desenharMapa(x, m, u);
  for (const [i, j, v] of p.calor) { x.fillStyle = `rgb(31 111 165 / ${.12 + .72 * Math.sqrt(v)})`; x.fillRect(i * u, j * u, u + .5, u + .5); }
  for (const s of p.setas) {
    const a = m.zonas[s.de], b = m.zonas[s.para]; if (s.chance < .4) continue;
    seta(x, (a.x + .5) * u, (a.y + .5) * u, (b.x + .5) * u, (b.y + .5) * u, 1 + 6 * (s.chance - .3));
  }
  rotulos(x, m, u);
  $("#frases").replaceChildren(...(p.frases.length ? p.frases : [`Só viu você ${papel === "ataca" ? "atacar" : "defender"} em ${p.rodadas} ${p.rodadas === 1 ? "rodada" : "rodadas"}. Precisa de pelo menos 2 para dizer algo.`]).map(t => el("li", { textContent: t })));
  $("#planos tbody").replaceChildren(...p.planos.map(q => {
    const barra = el("span", { className: "barra" }, el("i")); barra.firstChild.style.width = q.agora * 100 + "%";
    return el("tr", {}, el("td", { textContent: q.nome }), el("td", { className: "n", textContent: q.vezes }), el("td", { className: "n", textContent: q.vitorias }), el("td", { className: "n" }, barra, pct(q.agora)));
  }));
  $("#planos").hidden = !p.planos.length;
  $("#memoria-texto").textContent = `Ele usa ${d.rodadas} ${d.rodadas === 1 ? "rodada" : "rodadas"} deste mapa.` + (d.esquecidas ? ` Outras ${d.esquecidas} estão guardadas, mas ele não lembra delas.` : "");
}
function seta(x, x1, y1, x2, y2, w) {
  const a = Math.atan2(y2 - y1, x2 - x1), d = Math.hypot(x2 - x1, y2 - y1) - 6, ex = x1 + Math.cos(a) * d, ey = y1 + Math.sin(a) * d, p = 6 + w * 1.6;
  for (const [cor, g] of [["#f8efdd", w + 3], [css("--tinta"), w]]) {
    x.strokeStyle = x.fillStyle = cor; x.lineWidth = g; x.beginPath(); x.moveTo(x1, y1); x.lineTo(ex - Math.cos(a) * p * .8, ey - Math.sin(a) * p * .8); x.stroke();
    const q = p + (g - w) / 2; x.beginPath(); x.moveTo(ex, ey); x.lineTo(ex - Math.cos(a - .5) * q, ey - Math.sin(a - .5) * q); x.lineTo(ex - Math.cos(a + .5) * q, ey - Math.sin(a + .5) * q); x.fill();
  }
}
$$("#tela-aprendeu .par button").forEach(b => { b.onclick = () => { papel = b.dataset.papel; telaAprendeu(); }; });
$("#a-mapa").onchange = () => telaAprendeu();
$("#esquecer").onclick = async () => {
  if (!confirm("Ele vai jogar neste mapa como se nunca tivesse visto você. As rodadas continuam guardadas e dá para recuperar. Esquecer?")) return;
  await api("esquecer", { mapa: $("#a-mapa").value }); telaAprendeu();
};
$("#lembrar").onclick = async () => { await api("lembrar", { mapa: $("#a-mapa").value }); telaAprendeu(); };

/* --- evolução --- */
const NS = "http://www.w3.org/2000/svg";
const S = (t, a, texto) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); if (texto != null) e.textContent = texto; return e; };
function grafico(alvo, pontos, series, dica, marcas) {
  const W = Math.max(320, alvo.clientWidth - 20), H = 250, L = 46, R = 110, T = 14, B = 30, n = pontos.length;
  const px = i => L + (n === 1 ? .5 : i / (n - 1)) * (W - L - R), py = v => T + (1 - v) * (H - T - B);
  const s = S("svg", { viewBox: `0 0 ${W} ${H}`, role: "img" });
  for (const v of [0, .25, .5, .75, 1]) s.append(S("line", { x1: L, x2: W - R, y1: py(v), y2: py(v), stroke: css("--risco"), "stroke-width": 1 }), S("text", { x: L - 8, y: py(v) + 4, "text-anchor": "end" }, Math.round(v * 100) + "%"));
  const passo = Math.max(1, Math.ceil(n / 8));
  for (let i = 0; i < n; i += passo) s.append(S("text", { x: px(i), y: H - 8, "text-anchor": "middle" }, i ? pontos[i].n : "rodada " + pontos[i].n));
  const fins = [];
  for (const q of series) {
    let d = "", solto = true, ultimo = null;
    pontos.forEach((p, i) => { const v = p[q.campo]; if (v == null) { solto = true; return; } d += `${solto ? "M" : "L"}${px(i).toFixed(1)} ${py(v).toFixed(1)}`; solto = false; ultimo = [i, v]; });
    if (!ultimo) continue;
    s.append(S("path", { d, fill: "none", stroke: q.cor, "stroke-width": 2, "stroke-linejoin": "round", ...(q.tracejado ? { "stroke-dasharray": "5 4" } : {}) }), S("circle", { cx: px(ultimo[0]), cy: py(ultimo[1]), r: 4, fill: q.cor }));
    fins.push([py(ultimo[1]), q.nome]);
  }
  fins.sort((a, b) => a[0] - b[0]).forEach((f, i) => { if (i && f[0] - fins[i - 1][0] < 16) f[0] = fins[i - 1][0] + 16; s.append(S("text", { x: W - R + 10, y: f[0] + 4, class: "nome" }, f[1])); });
  if (marcas) pontos.forEach((p, i) => { if (p.teste) s.append(S("path", { d: `M${px(i)} ${H - B - 9}l4 4l-4 4l-4 -4z`, fill: css("--ouro") })); });
  const guia = S("line", { y1: T, y2: H - B, stroke: css("--leve"), "stroke-width": 1, visibility: "hidden" }); s.append(guia);
  const area = S("rect", { x: L, y: 0, width: W - L - R, height: H, fill: "transparent" }); s.append(area);
  area.onpointermove = e => {
    const r = s.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left) / r.width * W - L) / (W - L - R) * (n - 1))));
    guia.setAttribute("x1", px(i)); guia.setAttribute("x2", px(i)); guia.setAttribute("visibility", "visible");
    const t = $("#dica"); t.textContent = dica(pontos[i]); t.hidden = false;
    t.style.left = Math.min(innerWidth - t.offsetWidth - 8, e.clientX + 14) + "px"; t.style.top = e.clientY + 14 + "px";
  };
  area.onpointerleave = () => { $("#dica").hidden = true; guia.setAttribute("visibility", "hidden"); };
  alvo.replaceChildren(s);
}
async function telaEvolucao() {
  const c = $("#e-mapa").value, { pontos } = await api("evolucao" + (c ? "?mapa=" + c : ""));
  if (vazio("#e-vazio", "#e-corpo", pontos.length < 2 ? "As curvas aparecem depois de duas rodadas jogadas." : "")) return;
  const f = pontos.at(-1), testes = pontos.filter(p => p.teste).length;
  $("#numeros").replaceChildren(...[[pct(f.acerto), `dos seus passos ele acertou nas últimas rodadas (chutando, seria ${pct(f.acaso)})`], [pct(f.vitorias), "das últimas 10 rodadas ele venceu"], [testes, `rodadas em que ele testou um plano novo, de ${pontos.length}`]]
    .map(([n, t]) => el("div", {}, el("b", { textContent: n }), el("span", { textContent: t }))));
  const quem = p => `Rodada ${p.n}, ${mapaDe(p.mapa).nome}, você ${p.papel}.`;
  grafico($("#g-previsao"), pontos, [{ campo: "acerto", nome: "ele acerta", cor: css("--voce") }, { campo: "acaso", nome: "no chute", cor: "#8d7b64", tracejado: true }], p => `${quem(p)} Acerta ${pct(p.acerto)}, no chute seria ${pct(p.acaso)}.`);
  grafico($("#g-vitorias"), pontos, [{ campo: "vitorias", nome: "rival vence", cor: css("--rival") }], p => `${quem(p)} Plano: ${p.plano}${p.teste ? " (teste)" : ""}. ${p.venceu ? "Você venceu" : "Ele venceu"}. Média dele: ${pct(p.vitorias)}.`, true);
  $("#e-tabela tbody").replaceChildren(...pontos.slice().reverse().map(p => el("tr", {}, ...[p.n, mapaDe(p.mapa).nome, p.papel, p.plano + (p.teste ? " (teste)" : ""), `${p.venceu ? "sua" : "dele"}, ${p.motivo}`, pct(p.acerto), pct(p.acaso)].map(t => el("td", { textContent: t })))));
}
$("#e-mapa").onchange = telaEvolucao;

/* --- rodadas --- */
let R = [], r = null, mapaR = null, tocando = null;
async function telaRodadas() {
  const lista = await api("partidas");
  if (vazio("#r-vazio", "#r-corpo", lista.length ? "" : "Nenhuma rodada ainda. Jogue uma partida e volte para ver o caminho dos dois e o que ele pensou.")) { $("#r-partida").parentElement.hidden = true; return; }
  $("#r-partida").parentElement.hidden = false;
  const antes = $("#r-partida").value;
  $("#r-partida").replaceChildren(...lista.map(p => el("option", { value: p.id, textContent: `${new Date(p.quando * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}, ${mapaDe(p.mapa).nome}, ${p.placar_jogador} a ${p.placar_rival}` })));
  if (lista.some(p => String(p.id) === antes)) $("#r-partida").value = antes;
  await abrirPartida(lista);
}
async function abrirPartida(lista) {
  lista = lista || await api("partidas");
  const p = lista.find(q => String(q.id) === $("#r-partida").value); mapaR = mapaDe(p.mapa);
  R = await api("partidas/" + p.id);
  $("#r-lista").replaceChildren(...R.map(q => { const b = el("button", { textContent: q.n, className: q.venceu ? "ganhou" : "perdeu", title: q.venceu ? "Você venceu" : "Ele venceu" }); b.setAttribute("role", "radio"); b.onclick = () => abrirRodada(q); return b; }));
  abrirRodada(R.at(-1));
}
$("#r-partida").onchange = () => abrirPartida();
function abrirRodada(q) {
  parar(); r = q;
  $$("#r-lista button").forEach((b, i) => b.setAttribute("aria-checked", R[i] === q));
  $("#r-titulo").textContent = `Rodada ${q.n}: ${q.venceu ? "sua" : "dele"}, ${q.motivo}`;
  $("#r-resumo").textContent = `Você ${q.papel === "ataca" ? "atacou" : "defendeu"}. Plano dele: ${q.plano_nome}${q.teste ? ", um teste" : ""}.` + (q.medida.movimentos ? ` Ele previa ${pct(q.medida.acerto)} dos seus ${q.medida.movimentos} movimentos.` : "");
  $("#r-diario").replaceChildren(...q.diario.map(([t, texto]) => { const l = el("li", {}, el("span", { textContent: t.toFixed(1).replace(".", ",") + " s" }), el("div", { textContent: texto })); l.dataset.t = t; return l; }));
  $("#r-opcoes tbody").replaceChildren(...q.opcoes.slice().sort((a, b) => b.media - a.media).map(o => { const barra = el("span", { className: "barra" }, el("i")); barra.firstChild.style.width = o.media * 100 + "%"; return el("tr", {}, el("td", { textContent: o.nome }), el("td", { className: "n" }, barra, pct(o.media))); }));
  const s = $("#r-tempo"); s.max = Math.max(0, q.trilha.length - 1); s.value = s.max; quadro();
}
function quadro() {
  if (!r) return;
  const i = +$("#r-tempo").value, m = mapaR, { x, u } = prepararTela($("#r-tela"), m), t = i * r.passo;
  desenharMapa(x, m, u);
  const ponto = r.rival[i];
  if (ponto && ponto[4] >= 0 && !ponto[3]) { const z = m.zonas[ponto[4]]; x.fillStyle = "rgb(224 168 58 / .55)"; x.fillRect((z.x - 1.5) * u, (z.y - 1.5) * u, u * 4, u * 4); }
  rotulos(x, m, u);
  for (const [trilha, cor] of [[r.trilha, css("--voce")], [r.rival, css("--rival")]]) {
    if (!trilha.length) continue;
    x.strokeStyle = cor; x.lineWidth = 2.5; x.lineJoin = "round"; x.beginPath();
    trilha.slice(0, i + 1).forEach((p, k) => { const [a, b] = naTela(m, u, p); k ? x.lineTo(a, b) : x.moveTo(a, b); }); x.stroke();
    const [a, b] = naTela(m, u, trilha[i]); x.fillStyle = cor; x.beginPath(); x.arc(a, b, 7, 0, 7); x.fill(); x.strokeStyle = "#fff8ea"; x.lineWidth = 2; x.stroke();
  }
  $("#r-relogio").textContent = t.toFixed(1).replace(".", ",") + " s";
  let ativo = null; $$("#r-diario li").forEach(l => { l.classList.remove("agora"); if (+l.dataset.t <= t + .01) ativo = l; }); if (ativo) ativo.classList.add("agora");
}
function parar() { clearInterval(tocando); tocando = null; $("#r-tocar").textContent = "Tocar"; }
$("#r-tempo").oninput = () => { parar(); quadro(); };
$("#r-tocar").onclick = () => {
  if (tocando) return parar();
  const s = $("#r-tempo"); if (+s.value >= +s.max) s.value = 0;
  $("#r-tocar").textContent = "Pausar"; tocando = setInterval(() => { s.value = +s.value + 1; quadro(); if (+s.value >= +s.max) parar(); }, 125);
};

/* --- telas --- */
const TELAS = { jogar: telaJogar, aprendeu: telaAprendeu, evolucao: telaEvolucao, rodadas: telaRodadas };
function mostrar() {
  const qual = TELAS[location.hash.slice(1)] ? location.hash.slice(1) : "jogar";
  parar();
  $$(".tela").forEach(t => { t.hidden = t.id !== "tela-" + qual; });
  $$("nav a").forEach(a => a.getAttribute("href") === "#" + qual ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  TELAS[qual]();
}
let ajuste; addEventListener("resize", () => { clearTimeout(ajuste); ajuste = setTimeout(() => { const h = location.hash.slice(1); if (h === "aprendeu") telaAprendeu(); else if (h === "evolucao") telaEvolucao(); else if (h === "rodadas") quadro(); else desenharMapas(); }, 150); });
(async () => {
  I = await api("inicio"); E = I.escolha;
  for (const id of ["#a-mapa", "#e-mapa"]) $(id).replaceChildren(...(id === "#e-mapa" ? [el("option", { value: "", textContent: "Todos" })] : []), ...I.mapas.map(m => el("option", { value: m.chave, textContent: m.nome })));
  $("#a-mapa").value = E.mapa;
  situacao(I.situacao); addEventListener("hashchange", mostrar); mostrar(); setInterval(acompanhar, 2000);
})();
