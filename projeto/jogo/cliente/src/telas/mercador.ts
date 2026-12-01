/** O Mercador ("O que vai levar, forasteiro?"), pacote P. Abas Comprar / Vender / Melhorar / Ampliar,
 *  a mochila e o baú ao lado (os mesmos componentes do Acampamento) para escolher o que vender ou
 *  melhorar, ouro sempre à vista e moedas voando a cada negócio. Preços e regras são do servidor
 *  (15_progressao.sql): aqui só se mostra e se pede. */
import "../estilos/mochila.css";
import "../estilos/mercador.css";
import {
  apiMercador, apiMochila, type AmpliacaoMercador, type EstadoMercador, type OfertaMercador, type TipoAmpliacao,
} from "../api";
import { som } from "../audio";
import { menosMovimento } from "../config";
import { esc } from "../html";
import { Organizador, type Intencao, type Mao, type Soltura } from "../mochila/arraste";
import { BolsoSeguro } from "../mochila/bolso";
import { carregarCatalogo, catalogo } from "../mochila/catalogo";
import { confirmar } from "../mochila/dialogo";
import { esconderDica } from "../mochila/dica";
import { fonteRest } from "../mochila/fonte";
import { formaGirada, rotacaoDe, tamanhoForma } from "../mochila/forma";
import { GradeMochila } from "../mochila/grade";
import { ListaItens } from "../mochila/lista";
import { primeiroEspaco } from "../mochila/regras";
import { avisar, elIcone, miniForma, NOME_RARIDADE, NOME_TIPO, pop, tremer } from "../mochila/visual";
import type { EstadoMochila, Item } from "../tipos";
import { $, formatarNumero, ligarImagens, topoHTML } from "../ui/componentes";
import { codigoRegra, mensagemJogador } from "../ui/erros";
import { guardarProgresso } from "../ui/progresso";
import { definirAtalhos } from "../ui/teclado";
import { abrirTela } from "../ui/tela";

type Aba = "comprar" | "vender" | "melhorar" | "ampliar";
const ABAS: { id: Aba; rotulo: string }[] = [
  { id: "comprar", rotulo: "Comprar" }, { id: "vender", rotulo: "Vender" },
  { id: "melhorar", rotulo: "Melhorar" }, { id: "ampliar", rotulo: "Ampliar" },
];
const CARO = 100;               // a partir daqui o Mercador pergunta antes de fechar negócio
const NIVEL_MAX_ARMA = 5;
/** v3 (pacote U): o bolso seguro tem casa no Acampamento e aqui, então já pode ser vendido. */
const BOLSO_A_VENDA = true;
const FALAS = {
  chegada: ["O que vai levar, forasteiro?", "Heh heh heh… bem-vindo!", "Tenho coisas raras hoje, forasteiro."],
  compra: ["Heh heh heh… obrigado!", "Escolha excelente!", "Isso vai salvar sua pele lá embaixo."],
  venda: ["Vou pagar bem por isso.", "Negócio fechado, forasteiro!", "Heh heh… gostei disso."],
  tesouro: ["Ooh… isso vale uma fortuna!", "Que brilho! Pago o preço cheio."],
  olhar: ["Hmm… deixa eu ver isso.", "Interessante, forasteiro…"],
  melhoria: ["Ah, vai ficar afiado!", "Sinta o peso disso agora.", "Trabalho fino, se me permite dizer."],
  ampliacao: ["Mais espaço, hein? Heh heh.", "Agora cabe mais tesouro."],
  semOuro: ["Sem ouro, sem negócio, forasteiro.", "Volte quando tiver mais ouro."],
  partida: ["Volte quando sair da expedição, forasteiro."],
  erro: ["Hmm… isso não vai dar."],
};
const ROTULO_VALOR: Record<string, string> = { ATAQUE: "Dano", DEFESA: "Bloqueio", SUPORTE: "Cura" };
const NOME_EFEITO: Record<string, string> = {
  VENENO: "veneno", QUEIMADURA: "queimadura", LENTO: "lento", CONGELADO: "congela", ATORDOADO: "atordoa", SANGRAMENTO: "sangramento",
};

const sortear = <T,>(lista: readonly T[]): T => lista[Math.floor(Math.random() * lista.length)];
const moedaHTML = (valor: number | string, classe = ""): string =>
  `<span class="mer-preco ${classe}"><i class="mer-moeda-ico" aria-hidden="true"></i><b class="numero">${valor}</b></span>`;

/** Unidades que vêm numa compra / valem um "lote" na venda (munição: meia pilha). Espelha fn_lote. */
const lote = (it: Pick<Item, "tipo_item" | "empilha">): number => (it.tipo_item === "MUNICAO" ? Math.max(1, Math.floor(it.empilha / 2)) : 1);

function statsHTML(c: Pick<Item, "categoria" | "tipo_item" | "valor" | "alcance" | "area" | "efeito" | "municao">, nivel = 0): string {
  const partes: string[] = [];
  if (c.tipo_item === "MUNICAO") partes.push(`+${c.valor} de dano · ${String(c.municao ?? "").toLowerCase()}`);
  else if (c.tipo_item !== "TESOURO") partes.push(`${ROTULO_VALOR[c.categoria]} ${c.valor + nivel}`);
  if (c.alcance > 0 && c.tipo_item !== "MUNICAO") partes.push(`alcance ${c.alcance}`);
  if (c.area > 0) partes.push(`área ${c.area}`);
  if (c.tipo_item === "ARMA" && c.municao) partes.push(`usa ${c.municao.toLowerCase()}`);
  if (c.efeito) partes.push(`<span class="mer-efeito" style="color:var(--${c.efeito.toLowerCase()})">${NOME_EFEITO[c.efeito]}</span>`);
  if (c.tipo_item === "TESOURO") partes.push("tesouro: só se vende");
  return partes.join(" · ");
}

type Vitrine = OfertaMercador & { forma?: string };

/** A vitrine do servidor ainda não manda `forma` (motor/mercador.py): ela vem do catálogo pelo carta_id. */
const comForma = (o: OfertaMercador): Vitrine => ({ ...o, forma: catalogo().cartas.get(o.carta_id)?.forma ?? undefined });

/** Ícone do item enquadrado numa caixa de `lado` px, no formato da peça (itens grandes encolhem para caber). */
function iconeEm(caixa: HTMLElement, p: Pick<Item, "nome" | "icone" | "raridade" | "tipo_item" | "largura" | "altura" | "empilha">
  & Partial<Pick<Item, "forma" | "rotacao" | "girado">>, lado: number, quantidade = 1): void {
  const g = formaGirada(p, 0);
  const celula = Math.floor(Math.min(lado / g.largura, lado / g.altura, 48));
  caixa.replaceChildren(elIcone({ ...p, girado: false, rotacao: 0, quantidade }, celula));
}

/** "4 células" com o desenho miúdo da forma: o espaço é o preço escondido de cada item. */
const espacoHTML = (p: Pick<Item, "largura" | "altura" | "forma">): string => {
  const n = tamanhoForma(p);
  return `<span class="mer-espaco" title="Espaço na mochila">${miniForma(p, 6)}${n} ${n === 1 ? "célula" : "células"}</span>`;
};

let limparTela: (() => void) | null = null;

export function abrirMercador(aoVoltar: () => void): void {
  limparTela?.();
  abrirTela("tela-mercador", (raiz) => montar(raiz, aoVoltar));
}

function montar(raiz: HTMLElement, aoVoltar: () => void): void {
  raiz.classList.add("tela-interna", "mer-tela");
  raiz.innerHTML = `${topoHTML("Mercador", `<div class="mer-carteira">
      <span class="chip mer-nivel" title="Seu nível">Nv <b class="numero js-nivel">–</b></span>
      <span class="chip mer-ouro" title="Seu ouro">${moedaHTML("–", "js-ouro")}</span></div>`)}
    <div class="mer-vistas segmentado" role="tablist" aria-label="O que ver">
      <button type="button" role="tab" class="pequeno" data-vista="banca" aria-selected="true">Banca</button>
      <button type="button" role="tab" class="pequeno" data-vista="mochila" aria-selected="false">Sua mochila e baú</button>
    </div>
    <div class="mer-corpo" data-vista="banca">
      <section class="moldura mer-banca" aria-label="Banca do Mercador">
        <div class="mer-cabeca">
          <div class="mer-retrato"><img src="/assets/ui/mercador.png" alt="O Mercador, encapuzado, de olhos brilhando" draggable="false">
            <span class="mer-capuz" aria-hidden="true"><i></i><i></i></span></div>
          <div class="mer-balao"><p class="mer-fala" aria-live="polite"></p>
            <small class="apagado mer-renova"></small></div>
        </div>
        <nav class="mer-abas" role="tablist">${ABAS.map((a, i) => `<button type="button" role="tab" class="sec mer-aba"
          data-aba="${a.id}" aria-selected="false"><kbd class="so-teclado">${i + 1}</kbd> ${a.rotulo}</button>`).join("")}</nav>
        <div class="mer-aviso-partida oculta" role="status">Você está numa expedição: o Mercador só atende no acampamento.</div>
        <div class="mer-painel" role="tabpanel"><div class="mer-carregando"><div class="mc-girador"></div>Abrindo a banca…</div></div>
      </section>
      <section class="moldura escura mer-mochila" aria-label="Sua mochila e baú">
        <h3 class="titulo-secao">Sua mochila <small class="apagado js-ocup"></small></h3>
        <div class="js-grade"></div>
        <div class="js-bolso"></div>
        <p class="mer-nota apagado"><span class="so-teclado">Clique num item para vender ou melhorar. Arraste para organizar.</span>
          <span class="so-toque">Toque num item para vender ou melhorar. Toque longo pega a peça para organizar.</span></p>
        <div class="js-bau"></div>
      </section>
    </div>`;
  ligarImagens(raiz);

  const painel = $(raiz, ".mer-painel");
  const falaEl = $(raiz, ".mer-fala");
  const ouroEl = $(raiz, ".js-ouro b");
  let est: EstadoMercador | null = null;
  let aba: Aba = "comprar";
  let sel: number | null = null;
  let qtdVenda = 1;
  let ocupado = false;
  let ouroMostrado = 0;
  let digitando = 0;
  let relogio = 0;

  // ------------------------------------------------------------------ mochila e baú (componentes do pacote C)
  const org = new Organizador({
    raiz: $(raiz, ".mer-mochila"), zonas: () => [grade, bau, bolso], executar: (i) => organizar(i), foraDaGrade: "nada",
    textoDescartar: () => ({ titulo: "", texto: "", botao: "" }),
  });
  const grade = new GradeMochila(org, { aoGuardar: (it, el) => void org.executar({ tipo: "guardar", item: it }, el) });
  const bau = new ListaItens(org, {
    classe: "mc-bau mer-bau", titulo: "Baú", vazio: "Baú vazio", capacidade: 40,
    aceitar: (mao: Mao): Soltura => (mao.item.local === "BAU" ? { tipo: "nada" } : { tipo: "guardar", cabe: true }),
    aoAtivar: (it) => selecionar(it.id),
    mochila: () => est?.mochila.mochila ?? null,
  });
  const bolso = new BolsoSeguro(org, { mochila: () => est?.mochila.mochila ?? null, aoAtivar: (it) => selecionar(it.id),
    textoBloqueado: "compre aqui, na aba Ampliar" });
  bolso.ligar();
  $(raiz, ".js-grade").appendChild(grade.el);
  $(raiz, ".js-bolso").appendChild(bolso.el);
  $(raiz, ".js-bau").appendChild(bau.el);
  for (const zona of [grade.el, bau.el, bolso.el]) {
    zona.addEventListener("click", (e) => {
      const alvo = (e.target as HTMLElement).closest<HTMLElement>("[data-item]");
      if (alvo && !org.segurando()) selecionar(Number(alvo.dataset.item));
    });
  }

  /** Organizar aqui = as mesmas rotas do Acampamento, com a rotação 0–3 da v3 (prévia e servidor batem). */
  async function organizar(i: Intencao): Promise<void> {
    const it = i.item;
    let r: EstadoMochila;
    if (i.tipo === "mover" && i.x >= 0) {
      grade.simularMover(it, i.x, i.y, i.rotacao);
      try { r = await fonteRest.mover(it.id, "MOCHILA", i.x, i.y, i.rotacao); } catch (e) { grade.restaurar(); throw e; }
    } else if (i.tipo === "mover") r = await fonteRest.mover(it.id, "MOCHILA");
    else if (i.tipo === "empilhar") r = await fonteRest.mover(it.id, "MOCHILA", i.alvo.x ?? 0, i.alvo.y ?? 0, rotacaoDe(i.alvo));
    else if (i.tipo === "combinar") r = await apiMochila.combinar(it.id, i.alvo.id);
    else if (i.tipo === "guardar") r = await fonteRest.mover(it.id, "BAU");
    else if (i.tipo === "bolso") r = await fonteRest.mover(it.id, "BOLSO");
    else return;                                   // descartar não existe aqui: quem compra lixo é o Mercador
    if (est) aplicar({ ...est, mochila: { ...est.mochila, ...r } });
    void recarregar();                              // itens combinados têm id novo: preços atualizados
  }

  const todosItens = (): Item[] => {
    if (!est) return [];
    const m = est.mochila;
    return [...m.mochila.itens, ...m.bau, ...(m.bolso ? [m.bolso] : [])];
  };
  const itemPorId = (id: number | null): Item | undefined => todosItens().find((i) => i.id === id);
  const precoDe = (id: number) => est?.precos.find((p) => p.item_id === id);

  // ------------------------------------------------------------------ fala, ouro e moedas
  function falar(texto: string): void {
    window.clearInterval(digitando);
    const retrato = $(raiz, ".mer-retrato");
    retrato.classList.remove("falando");
    void retrato.offsetWidth;
    retrato.classList.add("falando");
    if (menosMovimento()) { falaEl.textContent = `“${texto}”`; return; }
    let n = 0;
    digitando = window.setInterval(() => {
      n += 1;
      falaEl.textContent = `“${texto.slice(0, n)}${n < texto.length ? "" : "”"}`;
      if (n >= texto.length) window.clearInterval(digitando);
    }, 22);
  }

  function mostrarOuro(alvo: number, animar: boolean): void {
    const de = ouroMostrado;
    ouroMostrado = alvo;
    const pintar = (v: number) => { ouroEl.textContent = formatarNumero(Math.round(v)); };
    if (!animar || menosMovimento() || de === alvo) { pintar(alvo); return; }
    const inicio = performance.now(), dur = 650;
    const passo = (t: number) => {
      const k = Math.min(1, (t - inicio) / dur);
      pintar(de + (alvo - de) * (1 - (1 - k) ** 3));
      if (k < 1 && ouroMostrado === alvo) requestAnimationFrame(passo);
    };
    requestAnimationFrame(passo);
    const chip = $(raiz, ".mer-ouro");
    chip.classList.remove("ganhou", "gastou");
    void chip.offsetWidth;
    chip.classList.add(alvo > de ? "ganhou" : "gastou");
    const delta = document.createElement("span");
    delta.className = `mer-delta ${alvo > de ? "mais" : "menos"}`;
    delta.textContent = `${alvo > de ? "+" : "−"}${formatarNumero(Math.abs(alvo - de))}`;
    chip.appendChild(delta);
    setTimeout(() => delta.remove(), 1200);
  }

  /** Moedas em arco entre dois pontos da tela (compra: da bolsa para o item; venda: do item para a bolsa).
   *  Recebe retângulos medidos ANTES da resposta: o painel é redesenhado e os elementos antigos somem. */
  function voarMoedas(a: DOMRect | undefined, b: DOMRect | undefined, valor: number): void {
    if (!a || !b || menosMovimento()) return;
    const x0 = a.left + a.width / 2, y0 = a.top + a.height / 2, x1 = b.left + b.width / 2, y1 = b.top + b.height / 2;
    const quantas = Math.min(12, 3 + Math.floor(Math.log2(Math.max(1, valor))));
    for (let i = 0; i < quantas; i++) {
      const m = document.createElement("i");
      m.className = "mer-moeda-voando";
      document.body.appendChild(m);
      const mx = (x0 + x1) / 2 + (Math.random() - 0.5) * 140, my = Math.min(y0, y1) - 50 - Math.random() * 70;
      const anim = m.animate([
        { transform: `translate(${x0}px, ${y0}px) scale(.5)`, opacity: 0 },
        { transform: `translate(${mx}px, ${my}px) scale(1.15)`, opacity: 1, offset: 0.5 },
        { transform: `translate(${x1}px, ${y1}px) scale(.7)`, opacity: 0.9 },
      ], { duration: 560, delay: i * 45, easing: "cubic-bezier(.35,.6,.4,1)", fill: "both" });
      anim.onfinish = () => m.remove();
      if (i % 3 === 0) setTimeout(() => som.tocar("moeda"), 200 + i * 45);
    }
  }

  // ------------------------------------------------------------------ desenho
  function aplicar(e: EstadoMercador): void {
    est = e;
    guardarProgresso(e.progresso);            // menu e topo das outras telas já saem com o ouro novo
    $(raiz, ".js-nivel").textContent = String(e.progresso.nivel);
    grade.definir(e.mochila.mochila);
    bau.definirCapacidade(e.mochila.bau_capacidade);
    bau.definir(e.mochila.bau);
    bolso.definir(e.mochila.bolso, !!e.mochila.tem_bolso);
    const ocup = grade.el.dataset.ocupacao ?? "";
    $(raiz, ".js-ocup").textContent = `${e.mochila.mochila.largura}×${e.mochila.mochila.altura} · ${ocup}`;
    $(raiz, ".mer-aviso-partida").classList.toggle("oculta", !e.em_partida);
    if (sel !== null && !itemPorId(sel)) sel = null;
    marcarSelecao();
    desenharPainel();
    atualizarRelogio();
  }

  function marcarSelecao(): void {
    for (const el of raiz.querySelectorAll(".mer-sel")) el.classList.remove("mer-sel");
    if (sel === null) return;
    (grade.peca(sel) ?? bau.casa(sel) ?? bolso.peca(sel))?.classList.add("mer-sel");
  }

  function trocarAba(nova: Aba): void {
    aba = nova;
    for (const b of raiz.querySelectorAll<HTMLElement>(".mer-aba")) {
      const ativa = b.dataset.aba === nova;
      b.setAttribute("aria-selected", String(ativa));
      b.classList.toggle("sec", !ativa);
    }
    desenharPainel();
  }

  function selecionar(id: number): void {
    const it = itemPorId(id);
    if (!it) return;
    sel = id;
    qtdVenda = it.quantidade;
    verVista("banca");                               // no celular: escolheu na mochila, a banca mostra o preço
    if (aba === "comprar" || aba === "ampliar") aba = "vender";
    if (aba === "melhorar" && it.tipo_item !== "ARMA") aba = "vender";
    trocarAba(aba);
    marcarSelecao();
    if (it.tipo_item === "TESOURO") falar(sortear(FALAS.olhar));
  }

  function desenharPainel(): void {
    if (!est) return;
    const corpo = { comprar: painelComprar, vender: painelVender, melhorar: painelMelhorar, ampliar: painelAmpliar }[aba];
    painel.innerHTML = corpo(est);
    for (const caixa of painel.querySelectorAll<HTMLElement>("[data-icone-carta]")) {
      const o = est.estoque.find((x) => x.carta_id === Number(caixa.dataset.iconeCarta));
      if (o) iconeEm(caixa, comForma(o), Number(caixa.dataset.lado ?? 64), o.lote);
    }
    for (const caixa of painel.querySelectorAll<HTMLElement>("[data-icone-item]")) {
      const it = itemPorId(Number(caixa.dataset.iconeItem));
      if (it) iconeEm(caixa, it, Number(caixa.dataset.lado ?? 64), it.quantidade);
    }
    if (est.em_partida) for (const b of painel.querySelectorAll<HTMLButtonElement>("[data-acao]")) if (b.dataset.acao !== "selecionar") b.disabled = true;
  }

  function painelComprar(e: EstadoMercador): string {
    return `<div class="mer-vitrine">${e.estoque.map((o) => ofertaHTML(o, e.ouro)).join("")}</div>`;
  }

  /** A compra vai para a mochila se couber (pilha ou encaixe automático nas 4 rotações); senão, para o baú. */
  function cabeNaMochila(o: Vitrine): boolean {
    const m = est?.mochila.mochila;
    if (!m) return true;
    const pilha = m.itens.some((i) => i.carta_id === o.carta_id && i.quantidade + o.lote <= i.empilha);
    return pilha || primeiroEspaco(m, o) !== null;
  }

  function ofertaHTML(bruta: OfertaMercador, ouro: number): string {
    const o = comForma(bruta);
    const falta = o.preco - ouro;
    const destino = cabeNaMochila(o) ? ""
      : `<span class="mer-vai-bau" title="Não há espaço livre na mochila para essa forma">não cabe: vai para o baú</span>`;
    return `<article class="mer-oferta r-${o.raridade} ${o.oferta ? "em-oferta" : ""}">
      ${o.oferta ? `<span class="mer-fita">Oferta do dia −25%</span>` : ""}
      <div class="mer-icone" data-icone-carta="${o.carta_id}" data-lado="64"></div>
      <div class="mer-oferta-info">
        <h4>${esc(o.nome)}${o.lote > 1 ? ` <small class="numero">×${o.lote}</small>` : ""}</h4>
        <p class="mer-raridade">${NOME_RARIDADE[o.raridade]} · ${NOME_TIPO[o.tipo_item]}</p>
        <p class="mer-stats">${statsHTML(o)}</p>
        <p class="mer-forma">${espacoHTML(o)}${destino}</p>
      </div>
      <div class="mer-oferta-preco">${o.oferta ? `<s class="numero apagado">${o.preco_cheio}</s>` : ""}
        <button type="button" class="${falta > 0 ? "sec" : ""}" data-acao="comprar" data-carta="${o.carta_id}"
          aria-label="Comprar ${esc(o.nome)} por ${o.preco} de ouro"
          title="${falta > 0 ? `Faltam ${falta} de ouro` : `Comprar ${esc(o.nome)}`}">${moedaHTML(o.preco)}</button>
        ${falta > 0 ? `<small class="mer-falta numero">faltam ${falta}</small>` : ""}</div>
    </article>`;
  }

  function detalheHTML(it: Item, extra = ""): string {
    return `<div class="mer-detalhe r-${it.raridade}">
      <div class="mer-icone grande" data-icone-item="${it.id}" data-lado="96"></div>
      <div class="mer-detalhe-info">
        <h3>${esc(it.nome)}${it.nivel ? ` <span class="mer-mais">+${it.nivel}</span>` : ""}</h3>
        <p class="mer-raridade">${NOME_RARIDADE[it.raridade]} · ${NOME_TIPO[it.tipo_item]}${it.quantidade > 1 ? ` · ×${it.quantidade}` : ""}
          · ${it.local === "BAU" ? "no baú" : it.local === "BOLSO" ? "no bolso seguro" : "na mochila"}</p>
        <p class="mer-stats">${statsHTML(it, it.nivel)}</p>
        <p class="mer-forma">${espacoHTML(it)}</p>
        ${it.descricao ? `<p class="mer-desc apagado">${esc(it.descricao)}</p>` : ""}${extra}
      </div></div>`;
  }

  const vazioHTML = (texto: string): string => `<div class="mer-vazio"><span class="mer-seta" aria-hidden="true">➜</span><p>${texto}</p></div>`;

  /** Valor da venda de `q` unidades: a pilha inteira vem do servidor; parte dela segue a mesma conta (fn_valor_venda). */
  function valorVenda(it: Item, q: number): number {
    const servidor = precoDe(it.id)?.venda;
    if (q === it.quantidade && servidor !== undefined) return servidor;
    if (it.tipo_item === "TESOURO") return it.preco * q;
    return Math.max(1, Math.floor((it.preco * q) / (2 * lote(it))));
  }

  function painelVender(): string {
    const it = itemPorId(sel);
    const tesouros = todosItens().filter((i) => i.tipo_item === "TESOURO" && i.id !== sel);
    const atalhos = tesouros.length ? `<div class="mer-atalhos"><span class="apagado">Tesouros:</span>${tesouros.map((t) =>
      `<button type="button" class="sec pequeno" data-acao="selecionar" data-item="${t.id}">${esc(t.nome)}${t.quantidade > 1 ? ` ×${t.quantidade}` : ""}
        ${moedaHTML(valorVenda(t, t.quantidade))}</button>`).join("")}</div>` : "";
    if (!it) return vazioHTML("Escolha um item na mochila ou no baú: digo quanto pago por ele.") + atalhos;
    const q = Math.min(Math.max(1, qtdVenda), it.quantidade);
    const passo = it.tipo_item === "MUNICAO" ? lote(it) : 1;
    const seletor = it.quantidade > 1 ? `<div class="mer-qtd" role="group" aria-label="Quantidade">
      <button type="button" class="sec pequeno" data-acao="menos" data-passo="${passo}" aria-label="Menos">−</button>
      <output class="numero">${q}</output><span class="apagado">/ ${it.quantidade}</span>
      <button type="button" class="sec pequeno" data-acao="mais" data-passo="${passo}" aria-label="Mais">+</button>
      <button type="button" class="sec pequeno" data-acao="tudo">Tudo</button></div>` : "";
    const aviso = it.nivel > 0 ? `<p class="mer-alerta">Arma melhorada: devolvo metade do que você investiu.</p>` : "";
    return detalheHTML(it, seletor + aviso) + `<div class="mer-acao">
      <button type="button" class="grande" data-acao="vender">Vender ${q > 1 ? `${q} ` : ""}por ${moedaHTML(valorVenda(it, q))}</button></div>` + atalhos;
  }

  function painelMelhorar(): string {
    const armas = todosItens().filter((i) => i.tipo_item === "ARMA");
    const lista = `<div class="mer-atalhos"><span class="apagado">Suas armas:</span>${armas.map((a) =>
      `<button type="button" class="${a.id === sel ? "" : "sec "}pequeno" data-acao="selecionar" data-item="${a.id}">${esc(a.nome)}
        ${a.nivel ? `<b class="mer-mais">+${a.nivel}</b>` : ""}</button>`).join("") || " nenhuma"}</div>`;
    const it = itemPorId(sel);
    if (!it || it.tipo_item !== "ARMA") {
      return vazioHTML(it ? `${esc(it.nome)} não é arma. Melhoro armas e escudos: cada nível soma 1 no dano ou no bloqueio.`
        : "Escolha uma arma ou escudo: cada nível (até +5) soma 1 no dano ou no bloqueio.") + lista;
    }
    const pips = Array.from({ length: NIVEL_MAX_ARMA }, (_, i) => `<i class="${i < it.nivel ? "cheio" : ""}"></i>`).join("");
    const custo = precoDe(it.id)?.melhoria ?? null;
    const rotulo = ROTULO_VALOR[it.categoria];
    const ganho = it.nivel >= NIVEL_MAX_ARMA
      ? `<p class="mer-ganho">No máximo! <b>${rotulo} ${it.valor + it.nivel}</b></p>`
      : `<p class="mer-ganho">${rotulo} <b class="numero">${it.valor + it.nivel}</b> → <b class="numero sobe">${it.valor + it.nivel + 1}</b></p>`;
    const botao = custo === null ? "" : `<div class="mer-acao"><button type="button" class="grande ${custo > (est?.ouro ?? 0) ? "sec" : ""}" data-acao="melhorar">
      Melhorar para +${it.nivel + 1} · ${moedaHTML(custo)}</button>
      ${custo > (est?.ouro ?? 0) ? `<small class="mer-falta numero">faltam ${custo - (est?.ouro ?? 0)}</small>` : ""}</div>`;
    return detalheHTML(it, `<div class="mer-niveis" aria-label="Nível ${it.nivel} de ${NIVEL_MAX_ARMA}">${pips}</div>${ganho}`) + botao + lista;
  }

  function painelAmpliar(e: EstadoMercador): string {
    return `<div class="mer-ampliacoes">${e.ampliacoes.map((a) => ampliacaoHTML(a, e)).join("")}</div>`;
  }

  function ampliacaoHTML(a: AmpliacaoMercador, e: EstadoMercador): string {
    const titulo = { MOCHILA: "Mochila maior", BAU: "Baú maior", BOLSO: "Bolso seguro" }[a.tipo];
    const texto = {
      MOCHILA: "Mais células para carregar loot. Item grande e bom obriga a escolher — com espaço, a escolha fica mais fácil.",
      BAU: "Mais espaços no baú do acampamento para guardar o que não vai na expedição.",
      BOLSO: "Uma casa 1×1 ao lado da mochila que você não perde ao cair na expedição: guarde ali o item de 1 célula mais precioso."
        + (BOLSO_A_VENDA ? "" : " Chega em breve."),
    }[a.tipo];
    const comprado = a.proxima === null || a.custo === null;
    const de = a.tipo === "BOLSO" ? (comprado ? "bolso 1×1" : "sem bolso") : a.tipo === "BAU" ? `${a.atual} espaços` : a.atual;
    const para = comprado ? "" : a.tipo === "BOLSO" ? "bolso 1×1" : a.tipo === "BAU" ? `${a.proxima} espaços` : a.proxima;
    let pe: string;
    if (a.proxima === null || a.custo === null) pe = `<span class="tag vitoria">${a.tipo === "BOLSO" ? "liberado" : "no máximo"}</span>`;
    else if (a.tipo === "BOLSO" && !BOLSO_A_VENDA) pe = `<span class="tag breve" title="Ainda não há onde guardar o item do bolso">em breve</span>`;
    else if (!a.liberada) pe = `<button type="button" class="sec" disabled>Exige nível ${a.nivel_minimo}</button>`;
    else pe = `<button type="button" class="${a.custo > e.ouro ? "sec" : ""}" data-acao="ampliar" data-tipo="${a.tipo}"
      aria-label="Ampliar por ${a.custo} de ouro">${moedaHTML(a.custo)}</button>`;
    return `<article class="mer-ampliacao">
      <div class="mer-amp-figura">${figuraAmpliacao(a, e)}</div>
      <div><h4>${titulo}</h4><p class="mer-de-para numero">${esc(de)}${para ? ` → <b>${esc(para)}</b>` : ""}</p>
        <p class="apagado">${texto}</p></div>
      <div class="mer-amp-pe">${pe}</div></article>`;
  }

  /** Miniatura da mochila: células atuais e (em destaque) as que a ampliação acrescenta. */
  function figuraAmpliacao(a: AmpliacaoMercador, e: EstadoMercador): string {
    if (a.tipo !== "MOCHILA") return `<span class="mer-amp-ico mer-amp-${a.tipo.toLowerCase()}" aria-hidden="true"></span>`;
    const [lp, ap] = (a.proxima ?? a.atual).split("×").map(Number);
    const { largura, altura } = e.mochila.mochila;
    const cel = Array.from({ length: lp * ap }, (_, i) => `<i class="${i % lp < largura && Math.floor(i / lp) < altura ? "" : "nova"}"></i>`);
    return `<div class="mer-mini" style="--c:${lp}" aria-hidden="true">${cel.join("")}</div>`;
  }

  // ------------------------------------------------------------------ negócios
  async function negociar(pedido: () => Promise<EstadoMercador>, el: HTMLElement | null): Promise<EstadoMercador | null> {
    if (ocupado || !est) return null;
    ocupado = true;
    painel.classList.add("ocupado");
    try {
      return await pedido();
    } catch (erro) {
      const codigo = codigoRegra(erro);
      tremer(el);
      som.tocar("erro");
      falar(codigo === "RN30" ? sortear(FALAS.semOuro) : codigo === "RN32" ? sortear(FALAS.partida)
        : mensagemJogador(erro) || sortear(FALAS.erro));
      return null;
    } finally {
      ocupado = false;
      painel.classList.remove("ocupado");
    }
  }

  const medir = (el: Element | null | undefined): DOMRect | undefined => (el?.isConnected ? el.getBoundingClientRect() : undefined);
  const bolsa = () => medir(raiz.querySelector(".mer-ouro"));

  function concluir(r: EstadoMercador, de: DOMRect | undefined, para: DOMRect | undefined, fala: string): void {
    const antes = est?.ouro ?? r.ouro;
    aplicar(r);
    mostrarOuro(r.ouro, true);
    voarMoedas(de, para, Math.abs(r.ouro - antes));
    falar(fala);
  }

  async function comprar(carta: number, botao: HTMLElement): Promise<void> {
    const o = est?.estoque.find((x) => x.carta_id === carta);
    if (!o || !est) return;
    if (o.preco > est.ouro) { tremer(botao); som.tocar("erro"); falar(sortear(FALAS.semOuro)); return; }
    if (o.preco >= CARO && !(await confirmar(`Comprar ${o.nome}?`,
      `Custa <b>${o.preco}</b> de ouro (você tem ${est.ouro}).`, "Comprar", false))) return;
    const r = await negociar(() => apiMercador.comprar(carta), botao);
    if (!r) return;
    concluir(r, bolsa(), medir(botao) ?? medir(grade.el), sortear(FALAS.compra));
    const novo = r.mochila.mochila.itens.filter((i) => i.carta_id === carta).pop();
    if (novo) pop(grade.peca(novo.id));
    const destino = r.transacao?.destino;
    if (destino && destino !== "mochila") {         // o que não coube foi para o baú: avisa e mostra onde
      const texto = destino === "baú" ? `${o.nome} não coube na mochila: foi para o baú.` : `Parte de ${o.nome} não coube: o resto foi para o baú.`;
      falar(destino === "baú" ? "Sem espaço na mochila, forasteiro: guardei no seu baú." : "Não coube tudo: o resto foi para o baú.");
      avisar($(raiz, ".mer-mochila"), texto, "info");
      pop(bau.el);
    }
  }

  async function vender(): Promise<void> {
    const it = itemPorId(sel);
    if (!it || !est) return;
    const q = Math.min(Math.max(1, qtdVenda), it.quantidade);
    const valor = valorVenda(it, q);
    const valioso = it.nivel > 0 || (it.tipo_item !== "TESOURO" && (it.raridade === "EPICO" || it.raridade === "LENDARIO"));
    if ((valor >= CARO || valioso) && !(await confirmar(`Vender ${it.nome}${q > 1 ? ` ×${q}` : ""}?`,
      `Pago <b>${valor}</b> de ouro. Depois de vendido, não volta.`, "Vender", false))) return;
    const de = medir(grade.peca(it.id) ?? bau.casa(it.id) ?? painel.querySelector(".mer-detalhe .mer-icone"));
    const r = await negociar(() => apiMercador.vender(it.id, q), painel.querySelector<HTMLElement>("[data-acao=vender]"));
    if (!r) return;
    concluir(r, de, bolsa(), sortear(it.tipo_item === "TESOURO" ? FALAS.tesouro : FALAS.venda));
  }

  async function melhorar(botao: HTMLElement): Promise<void> {
    const it = itemPorId(sel);
    const custo = it ? precoDe(it.id)?.melhoria : null;
    if (!it || !est || custo == null) return;
    if (custo > est.ouro) { tremer(botao); som.tocar("erro"); falar(sortear(FALAS.semOuro)); return; }
    if (custo >= CARO * 2 && !(await confirmar(`Melhorar ${it.nome}?`,
      `Para +${it.nivel + 1} por <b>${custo}</b> de ouro (você tem ${est.ouro}).`, "Melhorar", false))) return;
    const icone = medir(painel.querySelector(".mer-detalhe .mer-icone"));
    const r = await negociar(() => apiMercador.melhorar(it.id), botao);
    if (!r) return;
    som.tocar("escudo");
    concluir(r, bolsa(), icone, sortear(FALAS.melhoria));
    const pecas = [grade.peca(it.id), bau.casa(it.id), painel.querySelector(".mer-niveis")];
    for (const p of pecas) { p?.classList.add("mer-brilho"); pop(p); }
  }

  async function ampliar(tipo: TipoAmpliacao, botao: HTMLElement): Promise<void> {
    const a = est?.ampliacoes.find((x) => x.tipo === tipo);
    if (!a || a.custo === null || !est) return;
    if (tipo === "BOLSO" && !BOLSO_A_VENDA) return;
    if (a.custo > est.ouro) { tremer(botao); som.tocar("erro"); falar(sortear(FALAS.semOuro)); return; }
    const nome = { MOCHILA: `a mochila para ${a.proxima}`, BAU: `o baú para ${a.proxima} espaços`, BOLSO: "o bolso seguro" }[tipo];
    if (!(await confirmar(`Ampliar ${nome}?`, `Custa <b>${a.custo}</b> de ouro (você tem ${est.ouro}).`, "Ampliar", false))) return;
    const r = await negociar(() => apiMercador.ampliar(tipo), botao);
    if (!r) return;
    som.tocar("bau");
    concluir(r, bolsa(), medir(tipo === "BAU" ? bau.el : grade.el), sortear(FALAS.ampliacao));
    pop(tipo === "BAU" ? bau.el : grade.el);
  }

  painel.addEventListener("click", (ev) => {
    const b = (ev.target as HTMLElement).closest<HTMLButtonElement>("button[data-acao]");
    if (!b || b.disabled) return;
    const it = itemPorId(sel);
    switch (b.dataset.acao) {
      case "comprar": void comprar(Number(b.dataset.carta), b); break;
      case "vender": void vender(); break;
      case "melhorar": void melhorar(b); break;
      case "ampliar": void ampliar(b.dataset.tipo as TipoAmpliacao, b); break;
      case "selecionar": selecionar(Number(b.dataset.item)); break;
      case "menos": qtdVenda = Math.max(1, Math.min(qtdVenda, it?.quantidade ?? 1) - Number(b.dataset.passo)); desenharPainel(); break;
      case "mais": qtdVenda = Math.min(it?.quantidade ?? 1, qtdVenda + Number(b.dataset.passo)); desenharPainel(); break;
      case "tudo": qtdVenda = it?.quantidade ?? 1; desenharPainel(); break;
    }
  });
  for (const b of raiz.querySelectorAll<HTMLElement>(".mer-aba")) b.onclick = () => trocarAba(b.dataset.aba as Aba);

  /** Celular: banca e mochila não cabem lado a lado; o seletor alterna (no desktop os dois ficam à vista). */
  function verVista(vista: "banca" | "mochila"): void {
    $(raiz, ".mer-corpo").dataset.vista = vista;
    for (const b of raiz.querySelectorAll<HTMLElement>("[role=tab][data-vista]")) b.setAttribute("aria-selected", String(b.dataset.vista === vista));
  }
  for (const b of raiz.querySelectorAll<HTMLElement>("[role=tab][data-vista]")) b.onclick = () => verVista(b.dataset.vista as "banca" | "mochila");

  // ------------------------------------------------------------------ relógio do estoque, carga e saída
  function atualizarRelogio(): void {
    if (!est) return;
    const falta = Date.parse(est.renova_em) - Date.now();
    if (falta <= 0) { void recarregar(); return; }
    const h = Math.floor(falta / 3_600_000), min = Math.floor((falta % 3_600_000) / 60_000);
    $(raiz, ".mer-renova").textContent = `Estoque novo em ${h ? `${h}h ` : ""}${min}min`;
  }

  async function recarregar(): Promise<void> {
    try {
      const r = await apiMercador.ver();
      if (raiz.isConnected) aplicar(r);
    } catch { /* a próxima ação mostra o erro */ }
  }

  async function carregar(): Promise<void> {
    try {
      const [r] = await Promise.all([apiMercador.ver(), carregarCatalogo()]);   // o catálogo traz a forma da vitrine
      if (!raiz.isConnected) return;
      aplicar(r);
      mostrarOuro(r.ouro, false);
      falar(r.em_partida ? sortear(FALAS.partida) : sortear(FALAS.chegada));
      $<HTMLButtonElement>(raiz, ".mer-aba[aria-selected=true]").focus();
    } catch (erro) {
      painel.innerHTML = `<p class="erro">A banca não abriu: ${esc(mensagemJogador(erro))}</p>
        <button type="button" class="js-tentar">Tentar de novo</button>`;
      $(painel, ".js-tentar").onclick = () => void carregar();
    }
  }

  const sair = () => { limparTela?.(); aoVoltar(); };
  const podeSair = () => !org.segurando() && !document.querySelector(".mc-dialogo-fundo");
  $(raiz, ".js-voltar").onclick = sair;
  definirAtalhos({
    Escape: () => { if (podeSair()) sair(); },
    ...Object.fromEntries(ABAS.map((a, i) => [String(i + 1), () => trocarAba(a.id)])),
  });
  relogio = window.setInterval(atualizarRelogio, 30_000);
  limparTela = () => {
    window.clearInterval(relogio);
    window.clearInterval(digitando);
    org.destruir();
    esconderDica();
    limparTela = null;
  };
  trocarAba("comprar");
  void carregar();
}
