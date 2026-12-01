import { esc } from "../html";
import type { Item } from "../tipos";
import { elPeca } from "./visual";

/** Escolher quanto de uma pilha (passar para um aliado, vender, guardar parte…). Reutilizável:
 *  `SeletorQuantidade` é o controle (− / barra / + / atalhos 1 · metade · tudo) para pôr dentro de
 *  qualquer painel; `escolherQuantidade` abre um diálogo pronto com ele. Toque e teclado:
 *  botões de 44 px que repetem segurando, setas ±1, PageUp/PageDown ±5, Home/End mínimo/máximo. */

/** Limita a [minimo, maximo] e arredonda (NaN vira o mínimo). */
export function limitarQuantidade(n: number, minimo: number, maximo: number): number {
  const v = Number.isFinite(n) ? Math.round(n) : minimo;
  return Math.max(minimo, Math.min(Math.max(minimo, maximo), v));
}

/** Atalhos úteis para uma pilha: 1, metade e tudo (sem repetir, em ordem). */
export function atalhosQuantidade(maximo: number, minimo = 1): { rotulo: string; valor: number }[] {
  const lista = [
    { rotulo: String(minimo), valor: minimo },
    { rotulo: "Metade", valor: Math.max(minimo, Math.floor(maximo / 2)) },
    { rotulo: `Tudo (${maximo})`, valor: maximo },
  ];
  const vistos = new Set<number>();
  return lista.filter((a) => a.valor >= minimo && a.valor <= maximo && !vistos.has(a.valor) && vistos.add(a.valor));
}

export interface OpcoesSeletor {
  maximo: number;
  minimo?: number;
  inicial?: number;
  /** Texto embaixo do número para o valor atual (ex.: "Vende por 30 de ouro"). */
  descrever?: (n: number) => string;
  aoMudar?: (n: number) => void;
  rotulo?: string;                 // nome acessível do controle
}

const REPETE_APOS_MS = 380;
const REPETE_CADA_MS = 70;

export class SeletorQuantidade {
  readonly el: HTMLElement;
  private faixa: HTMLInputElement;
  private numero: HTMLElement;
  private detalhe: HTMLElement;
  private atalhos: HTMLElement;
  private minimo: number;
  private maximo: number;
  private atual: number;
  private o: OpcoesSeletor;

  constructor(o: OpcoesSeletor) {
    this.o = o;
    this.minimo = o.minimo ?? 1;
    this.maximo = Math.max(this.minimo, o.maximo);
    this.atual = limitarQuantidade(o.inicial ?? this.maximo, this.minimo, this.maximo);
    this.el = document.createElement("div");
    this.el.className = "mc-qtd-seletor";
    this.numero = document.createElement("output");
    this.numero.className = "mc-qtd-numero numero";
    this.faixa = document.createElement("input");
    this.faixa.type = "range";
    this.faixa.className = "mc-qtd-faixa";
    this.faixa.setAttribute("aria-label", o.rotulo ?? "Quantidade");
    this.faixa.addEventListener("input", () => this.definir(Number(this.faixa.value)));
    this.faixa.addEventListener("keydown", (e) => this.tecla(e));
    const linha = document.createElement("div");
    linha.className = "mc-qtd-linha";
    linha.append(this.botao("−", "Menos um", -1), this.faixa, this.botao("+", "Mais um", 1));
    this.detalhe = document.createElement("p");
    this.detalhe.className = "mc-qtd-detalhe";
    this.atalhos = document.createElement("div");
    this.atalhos.className = "mc-qtd-atalhos";
    this.el.append(this.numero, linha, this.atalhos, this.detalhe);
    this.desenharAtalhos();
    this.mostrar();
  }

  get valor(): number { return this.atual; }

  definir(n: number): void {
    const v = limitarQuantidade(n, this.minimo, this.maximo);
    if (v === this.atual && Number(this.faixa.value) === v) return;
    this.atual = v;
    this.mostrar();
    this.o.aoMudar?.(v);
  }

  /** A pilha mudou (chegou estado novo): ajusta o máximo e mantém o valor dentro. */
  definirMaximo(maximo: number): void {
    this.maximo = Math.max(this.minimo, maximo);
    this.desenharAtalhos();
    this.definir(this.atual);
    this.mostrar();
  }

  focar(): void { this.faixa.focus(); }

  private mostrar(): void {
    this.faixa.min = String(this.minimo);
    this.faixa.max = String(this.maximo);
    this.faixa.value = String(this.atual);
    this.faixa.disabled = this.minimo === this.maximo;
    this.faixa.setAttribute("aria-valuetext", `${this.atual} de ${this.maximo}`);
    this.numero.innerHTML = `<b>${this.atual}</b><small> / ${this.maximo}</small>`;
    this.detalhe.textContent = this.o.descrever?.(this.atual) ?? "";
    this.detalhe.hidden = !this.detalhe.textContent;
    for (const b of this.atalhos.querySelectorAll<HTMLButtonElement>("button")) {
      b.setAttribute("aria-pressed", String(Number(b.dataset.valor) === this.atual));
    }
    const pct = this.maximo === this.minimo ? 100 : ((this.atual - this.minimo) / (this.maximo - this.minimo)) * 100;
    this.faixa.style.setProperty("--cheio", `${pct}%`);
  }

  private desenharAtalhos(): void {
    this.atalhos.replaceChildren(...atalhosQuantidade(this.maximo, this.minimo).map((a) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "mc-qtd-atalho";
      b.dataset.valor = String(a.valor);
      b.textContent = a.rotulo;
      b.onclick = () => this.definir(a.valor);
      return b;
    }));
  }

  /** − e +: um toque muda 1; segurando, repete (rápido para pilhas grandes). */
  private botao(texto: string, nome: string, passo: number): HTMLButtonElement {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "mc-qtd-passo";
    b.textContent = texto;
    b.setAttribute("aria-label", nome);
    let espera = 0, repete = 0;
    const parar = () => { clearTimeout(espera); clearInterval(repete); };
    b.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      this.definir(this.atual + passo);
      espera = window.setTimeout(() => { repete = window.setInterval(() => this.definir(this.atual + passo), REPETE_CADA_MS); }, REPETE_APOS_MS);
    });
    for (const fim of ["pointerup", "pointerleave", "pointercancel"]) b.addEventListener(fim, parar);
    b.addEventListener("click", (e) => { if (e.detail === 0) this.definir(this.atual + passo); });     // teclado
    return b;
  }

  private tecla(e: KeyboardEvent): void {
    const saltos: Record<string, number> = { PageUp: 5, PageDown: -5 };
    if (e.key in saltos) { e.preventDefault(); this.definir(this.atual + saltos[e.key]); }
  }
}

export interface OpcoesQuantidade extends Omit<OpcoesSeletor, "aoMudar"> {
  titulo: string;
  texto?: string;                  // HTML já escapado
  item?: Item;                     // mostra a peça ao lado do título
  rotuloOk?: string;
  /** Com máximo 1 (ou mínimo = máximo) não pergunta: devolve direto. Padrão: true. */
  pularSeUnico?: boolean;
}

/** Diálogo "quanto?": resolve com a quantidade escolhida, ou null se cancelar (Esc, fora, Cancelar). */
export function escolherQuantidade(o: OpcoesQuantidade): Promise<number | null> {
  const minimo = o.minimo ?? 1;
  if ((o.pularSeUnico ?? true) && o.maximo <= minimo) return Promise.resolve(o.maximo >= minimo ? minimo : null);
  return new Promise((resolver) => {
    const antes = document.activeElement as HTMLElement | null;
    const fundo = document.createElement("div");
    fundo.className = "mc-dialogo-fundo";
    const caixa = document.createElement("div");
    caixa.className = "mc-dialogo mc-dialogo-qtd";
    caixa.setAttribute("role", "dialog");
    caixa.setAttribute("aria-modal", "true");
    caixa.setAttribute("aria-label", o.titulo);
    const topo = document.createElement("div");
    topo.className = "mc-qtd-topo";
    if (o.item) {
      const icone = document.createElement("div");
      icone.className = "mc-qtd-icone";
      icone.appendChild(elPeca({ ...o.item, em_risco: false }, Math.floor(40 / Math.max(o.item.largura, o.item.altura, 1))));
      topo.appendChild(icone);
    }
    topo.insertAdjacentHTML("beforeend", `<div><h3>${esc(o.titulo)}</h3>${o.texto ? `<p>${o.texto}</p>` : ""}</div>`);
    const seletor = new SeletorQuantidade({ ...o, minimo });
    const botoes = document.createElement("div");
    botoes.className = "mc-dialogo-botoes";
    const cancelar = document.createElement("button");
    cancelar.type = "button";
    cancelar.className = "fraco";
    cancelar.textContent = "Cancelar";
    const ok = document.createElement("button");
    ok.type = "button";
    ok.textContent = o.rotuloOk ?? "Confirmar";
    botoes.append(cancelar, ok);
    caixa.append(topo, seletor.el, botoes);
    fundo.appendChild(caixa);
    const fechar = (valor: number | null) => {
      window.removeEventListener("keydown", tecla, true);
      fundo.classList.add("saindo");
      if (antes?.isConnected) antes.focus({ preventScroll: true });
      setTimeout(() => fundo.remove(), 120);
      resolver(valor);
    };
    const tecla = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); fechar(null); }
      else if (e.key === "Enter" && !(e.target as HTMLElement).closest("button")) { e.preventDefault(); fechar(seletor.valor); }
    };
    cancelar.onclick = () => fechar(null);
    ok.onclick = () => fechar(seletor.valor);
    fundo.addEventListener("pointerdown", (e) => { if (e.target === fundo) fechar(null); });
    window.addEventListener("keydown", tecla, true);
    document.body.appendChild(fundo);
    seletor.focar();
  });
}
