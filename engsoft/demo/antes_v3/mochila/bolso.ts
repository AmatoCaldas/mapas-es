import type { Item, Mochila } from "../tipos";
import type { Mao, Organizador, Soltura, Zona } from "./arraste";
import { abrirPainel, dicaAoPassar, esconderDica, type AcaoPainel } from "./dica";
import { tamanhoForma } from "./forma";
import { travarRolagemDuranteArraste } from "./toque";
import { elPeca, pop } from "./visual";

/** Bolso seguro (pendência da v2): uma casa 1×1 ao lado da mochila. O que está nele vai para a expedição
 *  e NÃO se perde ao cair. O banco é quem manda (RN20: só item de 1 célula, um item só, precisa ter
 *  comprado no Mercador); aqui só se mostra e se recusa antes, com o motivo. */

const LADO_PX = 52;

/** Motivo de não caber no bolso, ou null se cabe (puro: testado em mochila.teste.mjs). */
export function motivoForaDoBolso(item: Pick<Item, "id" | "largura" | "altura" | "forma">, liberado: boolean,
  ocupante: Pick<Item, "id"> | null): string | null {
  if (!liberado) return "Sem bolso: compre no Mercador";
  if (tamanhoForma(item) !== 1) return "No bolso só cabe item de 1 célula";
  if (ocupante && ocupante.id !== item.id) return "O bolso já está ocupado";
  return null;
}

export interface OpcoesBolso {
  /** Toque simples no item do bolso: painel da carta com estas ações. */
  acoesToque?: (item: Item, el: HTMLElement) => AcaoPainel[];
  /** Duplo clique / Enter no item do bolso. */
  aoAtivar?: (item: Item, el: HTMLElement) => void;
  mochila?: () => Mochila | null;
  /** Texto quando ainda não foi comprado (o Acampamento manda para o Mercador). */
  textoBloqueado?: string;
}

export class BolsoSeguro implements Zona {
  readonly el: HTMLElement;
  private casa: HTMLElement;
  private legenda: HTMLElement;
  private item: Item | null = null;
  private liberado = false;
  private readonly org: Organizador;
  private readonly o: OpcoesBolso;

  // sem "private" no parâmetro: o Node dos testes (strip-types) não aceita essa sintaxe
  constructor(org: Organizador, o: OpcoesBolso = {}) {
    this.org = org;
    this.o = o;
    this.el = document.createElement("div");
    this.el.className = "mc-bolso";
    this.casa = document.createElement("div");
    this.casa.className = "mc-bolso-casa";
    this.legenda = document.createElement("div");
    this.legenda.className = "mc-bolso-legenda";
    this.el.append(this.casa, this.legenda);
    travarRolagemDuranteArraste(this.el, () => org.segurandoPorToque());
  }

  /** Estado do servidor: o item do bolso (ou null) e se o bolso já foi comprado (`tem_bolso`). */
  definir(item: Item | null, liberado: boolean): void {
    const novo = item && item.id !== this.item?.id;
    this.item = item;
    this.liberado = liberado;
    this.desenhar();
    if (novo) pop(this.casa);
  }

  peca(id: number): HTMLElement | null { return this.item?.id === id ? this.casa : null; }

  private desenhar(): void {
    this.el.classList.toggle("bloqueado", !this.liberado);
    this.casa.replaceChildren();
    this.casa.removeAttribute("data-item");
    this.casa.tabIndex = -1;
    const it = this.item;
    if (it) {
      this.casa.dataset.item = String(it.id);
      this.casa.tabIndex = 0;
      this.casa.className = `mc-bolso-casa r-${it.raridade}`;
      this.casa.setAttribute("aria-label", `No bolso seguro: ${it.nome}${it.quantidade > 1 ? ` ×${it.quantidade}` : ""}`);
      this.casa.appendChild(elPeca(it, LADO_PX - 8));
    } else {
      this.casa.className = "mc-bolso-casa vazia";
      this.casa.setAttribute("aria-label", this.liberado ? "Bolso seguro vazio" : "Bolso seguro (ainda não comprado)");
    }
    this.legenda.innerHTML = this.liberado
      ? `<b>Bolso seguro</b><small>${it ? "não se perde se você cair" : "arraste um item de 1 célula: ele não se perde se você cair"}</small>`
      : `<b>Bolso seguro</b><small>${this.o.textoBloqueado ?? "compre no Mercador (aba Ampliar)"}</small>`;
  }

  /** Liga os eventos uma vez (a casa é a mesma; o item muda). */
  ligar(): void {
    const atual = () => this.item;
    this.casa.addEventListener("pointerdown", (ev) => {
      const it = atual();
      if (!it) return;
      esconderDica();
      const tocou = this.o.acoesToque ? () => abrirPainel(it, this.casa, this.o.mochila?.() ?? null, this.o.acoesToque!(it, this.casa)) : undefined;
      this.org.pegar(ev, it, this.casa, tocou);
    });
    dicaAoPassar(this.casa, () => atual() ?? undefined, () => this.o.mochila?.() ?? null, () => !this.org.segurando());
    this.casa.addEventListener("dblclick", () => { const it = atual(); if (it) this.o.aoAtivar?.(it, this.casa); });
    this.casa.addEventListener("keydown", (e) => {
      const it = atual();
      if (it && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); this.o.aoAtivar?.(it, this.casa); }
    });
  }

  // ------------------------------------------------------------------ zona
  contem(cx: number, cy: number): boolean {
    const r = this.el.getBoundingClientRect();
    return cx >= r.left && cx <= r.right && cy >= r.top && cy <= r.bottom;
  }

  previa(mao: Mao): Soltura {
    if (mao.item.local === "BOLSO") { this.limpar(); return { tipo: "nada" }; }
    // na partida, do chão para o bolso não é um passo só: o servidor só move entre mochila e bolso
    const motivo = mao.item.local === "CHAO" ? "Pegue para a mochila primeiro" : motivoForaDoBolso(mao.item, this.liberado, this.item);
    this.el.classList.toggle("alvo", !motivo);
    this.el.classList.toggle("recusa", !!motivo);
    return { tipo: "bolso", cabe: !motivo, motivo: motivo ?? undefined };
  }

  limpar(): void { this.el.classList.remove("alvo", "recusa"); }

  pouso(): DOMRect | null { return this.casa.getBoundingClientRect(); }
}
