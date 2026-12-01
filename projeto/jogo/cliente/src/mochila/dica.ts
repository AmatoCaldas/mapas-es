import { esc } from "../html";
import { iconeHTML } from "../ui/icones";
import type { Efeito, Item, Mochila } from "../tipos";
import { combinacaoDaPilha } from "./catalogo";
import { tamanhoForma } from "./forma";
import { municaoDisponivel } from "./regras";
import { miniForma, NOME_RARIDADE, NOME_TIPO } from "./visual";

/** Painel de carta: ao passar o mouse (dica que segue o ponteiro) e, no toque, um painel fixo com
 *  botões de ação (toque simples abre, tocar fora fecha). Tudo que importa para decidir o que levar. */

const NOME_EFEITO: Record<Efeito, string> = {
  VENENO: "Veneno", QUEIMADURA: "Queimadura", LENTO: "Lento", CONGELADO: "Congelado", ATORDOADO: "Atordoado", SANGRAMENTO: "Sangramento",
  PRESO: "Preso", INVISIVEL: "Invisível", ACELERADO: "Acelerado", FORTE: "Forte", REFLETIR: "Espelho", MOLHADO: "Molhado", ARMA_FOGO: "Arma em chamas",
};
const FAMILIA: Record<string, string> = { FLECHA: "flechas", VIROTE: "virotes", MANA: "cristais de mana" };
const ATRASO_MS = 220;
const FOLHA_ATE_PX = 560;        // telas estreitas: o painel vira uma folha presa embaixo

let painel: HTMLElement | null = null;
let timer = 0;
let bloqueada = false;

function el(): HTMLElement {
  if (!painel) {
    painel = document.createElement("div");
    painel.className = "mc-dica";
    painel.setAttribute("role", "tooltip");
    document.body.appendChild(painel);
  }
  return painel;
}

function linhaValor(it: Item): string {
  if (it.tipo_item === "TESOURO") return `<div class="mc-dica-valor ouro">Só serve para vender</div>`;
  if (it.tipo_item === "MATERIAL") return `<div class="mc-dica-valor ouro">Material de receita</div>`;
  if (it.tipo_item === "AMULETO") return `<div class="mc-dica-valor ouro">Vale enquanto está na mochila</div>`;
  if (it.tipo_item === "MUNICAO") return `<div class="mc-dica-valor ataque">+${it.valor} <small>de dano no disparo</small></div>`;
  if (it.categoria === "ATAQUE") return `<div class="mc-dica-valor ataque">${it.valor} <small>de dano</small></div>`;
  if (it.categoria === "DEFESA") return `<div class="mc-dica-valor defesa">${it.valor} <small>de bloqueio</small></div>`;
  return it.valor > 0 ? `<div class="mc-dica-valor suporte">${it.valor} <small>de cura</small></div>` : "";
}

const SEM_ALCANCE = new Set(["TESOURO", "MUNICAO", "MATERIAL", "AMULETO"]);

function atributos(it: Item, mochila: Mochila | null): string {
  const linhas: string[] = [];
  if (!SEM_ALCANCE.has(it.tipo_item)) {
    linhas.push(`<span>Alcance</span><b>${it.alcance === 0 ? "em você" : it.alcance === 1 ? "1 (corpo a corpo)" : it.alcance}</b>`);
  }
  if (it.area > 0) linhas.push(`<span>Área</span><b>raio ${it.area}</b>`);
  if (it.municao) {
    const familia = FAMILIA[it.municao] ?? it.municao.toLowerCase();
    if (it.tipo_item === "ARMA") {
      const tem = mochila ? municaoDisponivel(mochila, it.municao) : null;
      const cls = tem === 0 ? "falta" : "";
      linhas.push(`<span>Munição</span><b class="${cls}">${familia}${tem === null ? "" : ` · tem ${tem}`}</b>`);
    } else {
      linhas.push(`<span>Serve em</span><b>armas de ${familia}</b>`);
    }
  }
  if (it.efeito) {
    linhas.push(`<span>Efeito</span><b class="mc-efeito e-${it.efeito}"><img src="/assets/estados/${it.efeito.toLowerCase()}.png" alt=""
      width="12" height="12">${NOME_EFEITO[it.efeito]}</b>`);
  }
  if (it.empilha > 1) linhas.push(`<span>Pilha</span><b>${it.quantidade}/${it.empilha}</b>`);
  const mistura = it.local === "MOCHILA" || it.local === "BAU" ? combinacaoDaPilha(it) : null;
  // o duplo clique só combina na grade da mochila (no baú ele manda para a mochila); no toque, o botão do painel
  const atalho = it.local === "MOCHILA" ? ` <small class="so-teclado">(duplo clique)</small>` : "";
  if (mistura) linhas.push(`<span>Combinar</span><b class="mc-mistura">2 → ${esc(mistura)}${atalho}</b>`);
  const n = tamanhoForma(it);
  linhas.push(`<span>Espaço</span><b class="mc-dica-forma">${miniForma(it)}${n} ${n === 1 ? "célula" : "células"}</b>`);
  return `<div class="mc-dica-grade">${linhas.join("")}</div>`;
}

export function htmlDica(it: Item, mochila: Mochila | null): string {
  const nivel = it.nivel > 0 ? ` <span class="mc-nivel">+${it.nivel}</span>` : "";
  return `<div class="mc-dica-topo r-${it.raridade}"><b class="mc-dica-nome">${esc(it.nome)}${nivel}</b>
      <small>${NOME_RARIDADE[it.raridade]} · ${NOME_TIPO[it.tipo_item]}</small></div>
    ${linhaValor(it)}${atributos(it, mochila)}
    ${it.descricao ? `<p class="mc-dica-desc">${esc(it.descricao)}</p>` : ""}
    <div class="mc-dica-pe"><span class="mc-preco numero">${iconeHTML("ouro")}${it.preco}<span class="so-leitor"> de ouro</span></span>
      ${it.em_risco ? `<span class="mc-dica-risco">Em risco: perde se cair</span>` : ""}</div>`;
}

/** Mostra a dica ao lado do elemento, depois de um pequeno atraso (passar rápido não pisca). */
export function mostrarDica(it: Item, alvo: HTMLElement, mochila: Mochila | null, imediata = false): void {
  clearTimeout(timer);
  if (bloqueada || painelAberto()) return;
  const abrir = () => {
    const p = el();
    p.innerHTML = htmlDica(it, mochila);
    p.classList.add("visivel");
    posicionar(p, alvo.getBoundingClientRect());
  };
  if (imediata) abrir(); else timer = window.setTimeout(abrir, ATRASO_MS);
}

/** Liga a dica de passar o mouse num elemento. No toque não: lá quem abre é o toque simples (painel). */
export function dicaAoPassar(alvo: HTMLElement, item: () => Item | undefined, mochila: () => Mochila | null,
  pode: () => boolean = () => true): void {
  alvo.addEventListener("pointerenter", (e) => {
    const it = item();
    if (e.pointerType !== "touch" && it && pode()) mostrarDica(it, alvo, mochila());
  });
  alvo.addEventListener("pointerleave", (e) => { if (e.pointerType !== "touch") esconderDica(); });
}

function posicionar(p: HTMLElement, r: DOMRect): void {
  const m = 10;
  const w = p.offsetWidth, h = p.offsetHeight;
  let x = r.right + m;
  if (x + w > window.innerWidth - m) x = r.left - w - m;
  if (x < m) x = Math.min(window.innerWidth - w - m, Math.max(m, r.left));
  let y = r.top;
  if (y + h > window.innerHeight - m) y = window.innerHeight - h - m;
  p.style.left = `${Math.max(m, x)}px`;
  p.style.top = `${Math.max(m, y)}px`;
}

export function esconderDica(): void {
  clearTimeout(timer);
  painel?.classList.remove("visivel");
}

/** Durante o arraste a dica some e não volta até soltar (o painel de toque também fecha). */
export function bloquearDica(sim: boolean): void {
  bloqueada = sim;
  if (sim) { esconderDica(); fecharPainel(); }
}

// ------------------------------------------------------------------ painel de toque
export interface AcaoPainel { rotulo: string; fazer: () => void; perigo?: boolean; principal?: boolean; }

let fixo: HTMLElement | null = null;
let soltarFixo: (() => void) | null = null;

export function painelAberto(): boolean { return !!fixo?.isConnected; }

/** Toque simples numa peça: painel da carta com as ações dela. Tocar fora, Esc ou uma ação fecham. */
export function abrirPainel(it: Item, alvo: HTMLElement, mochila: Mochila | null, acoes: AcaoPainel[]): void {
  fecharPainel();
  esconderDica();
  const p = document.createElement("div");
  p.className = "mc-dica mc-painel visivel";
  p.setAttribute("role", "dialog");
  p.setAttribute("aria-label", it.nome);
  p.tabIndex = -1;
  p.innerHTML = `<button type="button" class="mc-painel-fechar fraco" aria-label="Fechar">✕</button>${htmlDica(it, mochila)}`;
  const barra = document.createElement("div");
  barra.className = "mc-painel-acoes";
  for (const a of acoes) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = a.rotulo;
    b.className = a.perigo ? "mc-perigo" : a.principal ? "" : "fraco";
    b.onclick = () => { fecharPainel(); a.fazer(); };
    barra.appendChild(b);
  }
  if (acoes.length) p.appendChild(barra);
  p.querySelector<HTMLButtonElement>(".mc-painel-fechar")!.onclick = () => fecharPainel();
  document.body.appendChild(p);
  fixo = p;
  const folha = window.innerWidth <= FOLHA_ATE_PX;
  p.classList.toggle("folha", folha);
  if (!folha) posicionar(p, alvo.getBoundingClientRect());
  alvo.classList.add("mc-escolhida");
  ligarFechamento(p, alvo);
  p.focus({ preventScroll: true });
}

function ligarFechamento(p: HTMLElement, alvo: HTMLElement): void {
  const fora = (e: PointerEvent) => { if (!p.contains(e.target as Node)) fecharPainel(); };
  const tecla = (e: KeyboardEvent) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); fecharPainel(); } };
  const rolou = (e: Event) => { if (!p.contains(e.target as Node)) fecharPainel(); };
  // a peça saiu do lugar (moveu, combinou, sumiu): o painel mostraria um item que já não está ali
  const sumiu = new MutationObserver(() => { if (!alvo.isConnected) fecharPainel(); });
  sumiu.observe(document.body, { childList: true, subtree: true });
  // no próximo quadro: o próprio toque que abriu não pode fechar
  const quadro = requestAnimationFrame(() => {
    window.addEventListener("pointerdown", fora, true);
    window.addEventListener("scroll", rolou, true);
  });
  window.addEventListener("keydown", tecla, true);
  soltarFixo = () => {
    sumiu.disconnect();
    cancelAnimationFrame(quadro);
    window.removeEventListener("pointerdown", fora, true);
    window.removeEventListener("scroll", rolou, true);
    window.removeEventListener("keydown", tecla, true);
    alvo.classList.remove("mc-escolhida");
  };
}

export function fecharPainel(): void {
  soltarFixo?.();
  soltarFixo = null;
  fixo?.remove();
  fixo = null;
}
