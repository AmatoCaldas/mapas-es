import { esc } from "../html";
import type { Item, Mochila, TipoItem } from "../tipos";
import { iconeHTML, type NomeIcone } from "../ui/icones";
import type { Mao, Organizador, Soltura, Zona } from "./arraste";
import { abrirPainel, dicaAoPassar, esconderDica, mostrarDica, type AcaoPainel } from "./dica";
import { formaGirada, rotacaoDe } from "./forma";
import { travarRolagemDuranteArraste } from "./toque";
import { elPeca, NOME_TIPO, pop } from "./visual";

/** Lista de itens em casas (baú do Acampamento, chão do tile na partida). Também é zona de soltura.
 *  Cada casa mostra a peça inteira, na forma, reduzida para caber. */

const TELA_ESTREITA_PX = 480;
/** px úteis dentro da casa (a casa é 8 px maior); no celular a casa encolhe para caberem 5 por linha. */
const ladoCasa = () => (window.innerWidth <= TELA_ESTREITA_PX ? 44 : 56);
/** Item flutuando (mochila cheia): casa dupla, peça bem maior. */
const ladoDestaque = () => (window.innerWidth <= TELA_ESTREITA_PX ? 96 : 120);

export interface OpcoesLista {
  classe: string;
  titulo: string;
  icone?: NomeIcone;
  vazio: string;
  capacidade?: number;
  filtros?: boolean;
  /** O que acontece se soltar aqui o item na mão. */
  aceitar: (mao: Mao) => Soltura;
  /** Enter / duplo clique numa casa: ação rápida (ex.: mandar para a mochila). */
  aoAtivar?: (item: Item, el: HTMLElement) => void;
  mochila?: () => Mochila | null;
  /** Toque simples numa casa abre o painel da carta com estas ações (sem a opção, o toque não abre nada). */
  acoesToque?: (item: Item, el: HTMLElement) => AcaoPainel[];
}

type Filtro = TipoItem | "TODOS";

export class ListaItens implements Zona {
  readonly el: HTMLElement;
  private cabecalho: HTMLElement;
  private filtrosEl: HTMLElement;
  private casas: HTMLElement;
  private itens: Item[] = [];
  private filtro: Filtro = "TODOS";
  private destaque: number | null = null;
  private conhecidos = new Set<number>();
  private focoId: number | null = null;     // só uma casa entra no Tab (as setas andam entre elas)
  private focoIndice = 0;

  constructor(private org: Organizador, private o: OpcoesLista) {
    this.el = document.createElement("div");
    this.el.className = `mc-lista ${o.classe}`;
    this.cabecalho = document.createElement("div");
    this.cabecalho.className = "mc-lista-topo";
    this.filtrosEl = document.createElement("div");
    this.filtrosEl.className = "mc-filtros";
    this.casas = document.createElement("div");
    this.casas.className = "mc-casas";
    this.casas.setAttribute("role", "list");
    this.casas.setAttribute("aria-label", o.titulo);
    this.casas.addEventListener("keydown", (e) => this.navegar(e));
    this.el.append(this.cabecalho, this.filtrosEl, this.casas);
    travarRolagemDuranteArraste(this.el, () => org.segurandoPorToque());
  }

  definir(itens: Item[]): void {
    this.itens = itens;
    this.desenhar();
  }

  /** Item "flutuando" (mochila cheia): fica em evidência e em primeiro. */
  destacar(id: number | null): void {
    this.destaque = id;
    this.desenhar();
  }

  definirCapacidade(n: number): void { this.o.capacidade = n; }

  casa(id: number): HTMLElement | null { return this.casas.querySelector<HTMLElement>(`[data-item="${id}"]`); }

  private desenhar(): void {
    const cap = this.o.capacidade;
    const icone = this.o.icone ? iconeHTML(this.o.icone, 32) : "";
    this.cabecalho.innerHTML = `<h3 class="mc-lista-titulo">${icone}${esc(this.o.titulo)}</h3>${cap
      ? `<span class="mc-cap numero ${this.itens.length >= cap ? "cheio" : ""}" title="casas ocupadas">${this.itens.length}/${cap}</span>` : ""}`;
    if (this.o.filtros) this.desenharFiltros();
    const visiveis = this.itens
      .filter((i) => this.filtro === "TODOS" || i.tipo_item === this.filtro)
      .sort((a, b) => Number(b.id === this.destaque) - Number(a.id === this.destaque));
    const casas: HTMLElement[] = visiveis.map((it) => this.novaCasa(it));
    if (cap && this.filtro === "TODOS") for (let i = visiveis.length; i < cap; i++) casas.push(this.casaVazia());
    if (!visiveis.length) {
      const v = document.createElement("p");
      v.className = `mc-vazio ${cap ? "sobre" : ""}`;
      v.textContent = this.itens.length ? "Nenhum item desse tipo." : this.o.vazio;
      casas.unshift(v);
    }
    const tinhaFoco = this.casas.contains(document.activeElement);
    this.casas.replaceChildren(...casas);
    const atual = this.ajustarTab();
    if (tinhaFoco) atual?.focus();      // o item saiu (foi para a mochila): o foco fica no vizinho, não se perde
    this.conhecidos = new Set(this.itens.map((i) => i.id));
  }

  private desenharFiltros(): void {
    // só os tipos que existem aqui (amuleto e material aparecem quando houver)
    const presentes = new Set(this.itens.map((i) => i.tipo_item));
    if (this.filtro !== "TODOS" && !presentes.has(this.filtro)) this.filtro = "TODOS";
    const tipos: Filtro[] = ["TODOS", ...(["ARMA", "CONSUMIVEL", "MUNICAO", "AMULETO", "MATERIAL", "TESOURO"] as TipoItem[])
      .filter((t) => presentes.has(t))];
    this.filtrosEl.replaceChildren(...tipos.map((t) => {
      const n = t === "TODOS" ? this.itens.length : this.itens.filter((i) => i.tipo_item === t).length;
      const b = document.createElement("button");
      b.type = "button";
      b.className = `mc-filtro ${t === this.filtro ? "sel" : ""}`;
      b.setAttribute("aria-pressed", String(t === this.filtro));
      b.innerHTML = `${t === "TODOS" ? "Tudo" : NOME_TIPO[t]} <span class="numero">${n}</span>`;
      b.onclick = () => { this.filtro = t; this.desenhar(); };
      return b;
    }));
  }

  private casaVazia(): HTMLElement {
    const c = document.createElement("div");
    c.className = "mc-casa vazia";
    return c;
  }

  private novaCasa(it: Item): HTMLElement {
    const c = document.createElement("div");
    c.className = `mc-casa r-${it.raridade} ${it.id === this.destaque ? "flutuante" : ""}`;
    c.dataset.item = String(it.id);
    c.tabIndex = -1;
    c.setAttribute("role", "listitem");
    c.setAttribute("aria-label", `${it.nome}${it.quantidade > 1 ? ` ×${it.quantidade}` : ""}`);
    const d = formaGirada(it, rotacaoDe(it));
    const lado = it.id === this.destaque ? ladoDestaque() : ladoCasa();
    const peca = elPeca(it, Math.floor(Math.min(lado / d.largura, lado / d.altura)));
    c.appendChild(peca);
    if (it.id === this.destaque) c.insertAdjacentHTML("beforeend", `<span class="mc-novo">novo</span>`);
    if (this.conhecidos.size && !this.conhecidos.has(it.id)) pop(c);
    const tocou = this.o.acoesToque ? () => abrirPainel(it, c, this.o.mochila?.() ?? null, this.o.acoesToque!(it, c)) : undefined;
    // no toque o duplo toque não faz nada escondido: o toque simples abre o painel com as ações
    let porToque = false;
    c.addEventListener("pointerdown", (ev) => { porToque = ev.pointerType === "touch"; esconderDica(); this.org.pegar(ev, it, c, tocou); });
    dicaAoPassar(c, () => it, () => this.o.mochila?.() ?? null, () => !this.org.segurando());
    c.addEventListener("focus", () => { this.focoId = it.id; this.ajustarTab(); mostrarDica(it, c, this.o.mochila?.() ?? null, true); });
    c.addEventListener("blur", () => esconderDica());
    c.addEventListener("dblclick", () => { if (!porToque) this.o.aoAtivar?.(it, c); });
    c.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); this.o.aoAtivar?.(it, c); }
      else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); void this.org.descartar(it, c); }
    });
    return c;
  }

  /** Roving tabindex: a casa que tinha o foco (ou a primeira) fica no Tab; as outras, só pelas setas. */
  private ajustarTab(): HTMLElement | undefined {
    const lista = [...this.casas.querySelectorAll<HTMLElement>(".mc-casa[data-item]")];
    const atual = lista.find((c) => Number(c.dataset.item) === this.focoId) ?? lista[Math.min(this.focoIndice, lista.length - 1)];
    for (const c of lista) c.tabIndex = c === atual ? 0 : -1;
    if (atual) this.focoIndice = lista.indexOf(atual);
    return atual;
  }

  private navegar(e: KeyboardEvent): void {
    const colunas = getComputedStyle(this.casas).gridTemplateColumns.split(" ").length || 1;
    const passos: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -colunas, ArrowDown: colunas };
    const lista = [...this.casas.querySelectorAll<HTMLElement>(".mc-casa[data-item]")];
    const i = lista.indexOf(document.activeElement as HTMLElement);
    let destino: HTMLElement | undefined;
    if (e.key in passos) destino = lista[Math.max(0, Math.min(lista.length - 1, i + passos[e.key]))];
    else if (e.key === "Home") destino = lista[0];
    else if (e.key === "End") destino = lista[lista.length - 1];
    if (!destino || i < 0) return;
    e.preventDefault();
    destino.focus();
  }

  // ------------------------------------------------------------------ zona
  contem(cx: number, cy: number): boolean {
    const r = this.el.getBoundingClientRect();
    return cx >= r.left && cx <= r.right && cy >= r.top && cy <= r.bottom;
  }

  previa(mao: Mao): Soltura {
    const s = this.o.aceitar(mao);
    this.el.classList.toggle("alvo", s.tipo !== "nada");
    this.el.classList.toggle("recusa", s.tipo === "guardar" && !s.cabe);
    return s;
  }

  limpar(): void { this.el.classList.remove("alvo", "recusa"); }

  pouso(): DOMRect | null {
    const r = this.casas.getBoundingClientRect();
    return new DOMRect(r.left + 8, r.top + 8, 40, 40);
  }
}
