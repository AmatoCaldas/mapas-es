import { esc } from "../html";
import type { Item, Mochila } from "../tipos";
import { intencaoMover, type Mao, type Organizador, type Soltura, type Zona } from "./arraste";
import { catalogo, combinacaoDaPilha } from "./catalogo";
import { abrirPainel, dicaAoPassar, esconderDica, mostrarDica, type AcaoPainel } from "./dica";
import { confirmar } from "./dialogo";
import { formaGirada, normalizarRotacao, rotacaoDe, rotacoesDistintas, tamanhoForma, type Rotacao } from "./forma";
import { avaliar, celulasDoItem, espacoNaPilha, girarNoLugar, itemEm, receitaDe, type CelulaAvaliada } from "./regras";
import { travarRolagemDuranteArraste } from "./toque";
import { CELULA, definirCelulaAtual, elPeca, pop, tremer } from "./visual";

/** Grade da mochila estilo RE4 (DOM): peças pela forma de Tetris, prévia célula a célula (verde/vermelho),
 *  4 rotações, cursor de teclado, toque (toque longo pega, toque simples abre o painel da carta)
 *  e célula proporcional à tela (cabe em 360 px de largura). */

const CELULA_MIN = 30;
/** O que sobra em volta da grade na tela estreita (molduras e respiros), para a célula caber. */
const RESERVA_LATERAL_PX = 76;
const ENCAIXE_MS = 380;

export interface OpcoesGrade {
  /** Itens que podem ser combinados aqui (na partida, só os que já estão na mochila). */
  podeCombinar?: (mao: Mao) => boolean;
  /** Tecla B / atalho para guardar no baú (só no Acampamento). */
  aoGuardar?: (item: Item, el: HTMLElement) => void;
  /** Toque simples numa peça abre o painel da carta com estas ações (sem a opção, o toque não abre nada). */
  acoesToque?: (item: Item, el: HTMLElement) => AcaoPainel[];
  /** Tamanho da célula (px) para a grade dada; o padrão cabe na largura da tela até 48 px. */
  celula?: (m: Mochila) => number;
}

/** Célula padrão: 48 px; na tela estreita, o que couber na largura (mínimo 30). */
export function celulaPadrao(m: Mochila): number {
  const util = Math.max(0, window.innerWidth - RESERVA_LATERAL_PX);
  return Math.max(CELULA_MIN, Math.min(CELULA, Math.floor(util / Math.max(1, m.largura))));
}

/** Chave visual: se mudar, a peça é redesenhada; se não, só desliza para a posição nova. */
const chaveVisual = (i: Item, cel: number) =>
  `${i.carta_id}|${i.forma ?? `${i.largura}x${i.altura}`}|${rotacaoDe(i)}|${i.quantidade}|${i.em_risco}|${i.nivel}|${i.raridade}|${cel}`;

export class GradeMochila implements Zona {
  readonly el: HTMLElement;
  private campo: HTMLElement;
  private camadaPrevia: HTMLElement;
  private camadaItens: HTMLElement;
  private cursorEl: HTMLElement;
  private locutor: HTMLElement;        // leitor de tela: o que está sob o cursor do teclado
  private mochila: Mochila = { largura: 6, altura: 4, itens: [] };
  private confirmada: Mochila = this.mochila;
  private pecas = new Map<number, { el: HTMLElement; chave: string }>();
  private alvoMarcado: HTMLElement | null = null;
  private cursor = { x: 0, y: 0 };
  private primeiraVez = true;
  private cel = CELULA;
  private montada = false;
  private aoRedimensionar = () => this.redimensionar();

  constructor(private org: Organizador, private opcoes: OpcoesGrade = {}) {
    this.el = document.createElement("div");
    this.el.className = "mc-grade-moldura";
    this.campo = document.createElement("div");
    this.campo.className = "mc-grade";
    this.campo.tabIndex = 0;
    this.campo.setAttribute("role", "group");
    this.campo.setAttribute("aria-roledescription", "grade da mochila");
    this.campo.setAttribute("aria-keyshortcuts", "ArrowUp ArrowDown ArrowLeft ArrowRight Enter R C Delete");
    this.camadaPrevia = document.createElement("div");
    this.camadaPrevia.className = "mc-previa";
    this.camadaItens = document.createElement("div");
    this.camadaItens.className = "mc-itens";
    this.cursorEl = document.createElement("div");
    this.cursorEl.className = "mc-cursor";
    this.campo.append(this.camadaPrevia, this.camadaItens, this.cursorEl);
    this.locutor = document.createElement("span");
    this.locutor.className = "so-leitor";
    this.locutor.setAttribute("aria-live", "polite");
    this.el.append(this.campo, this.locutor);
    // cursor só aparece para quem está no teclado
    this.campo.addEventListener("keydown", (e) => { this.campo.classList.add("teclado"); this.tecla(e); });
    this.campo.addEventListener("pointerdown", () => this.campo.classList.remove("teclado"));
    this.campo.addEventListener("focus", () => this.desenharCursor(false));
    this.campo.addEventListener("blur", () => esconderDica());
    this.campo.addEventListener("contextmenu", (e) => e.preventDefault());
    travarRolagemDuranteArraste(this.el, () => org.segurandoPorToque());
    window.addEventListener("resize", this.aoRedimensionar);
  }

  get dados(): Mochila { return this.mochila; }
  /** Tamanho da célula em uso (px). */
  get celula(): number { return this.cel; }

  /** Estado confirmado pelo servidor (ou pelo mock). */
  definir(m: Mochila): void {
    this.confirmada = m;
    this.desenhar(m);
    conferirCelulas(m);
  }

  /** Mostra já o resultado de um movimento; `restaurar` desfaz se o servidor recusar.
   *  Aceita o `girado` boolean (telas da v2) ou a rotação 0–3. */
  simularMover(item: Item, x: number, y: number, rotacao: Rotacao | boolean): void {
    const r = normalizarRotacao(rotacao);
    const movido: Item = { ...item, local: "MOCHILA", x, y, rotacao: r, girado: r % 2 === 1, celulas: undefined };
    const itens = this.mochila.itens.filter((i) => i.id !== item.id).concat(movido);
    this.desenhar({ ...this.mochila, itens });
    this.encaixe(movido);
  }

  restaurar(): void { this.desenhar(this.confirmada); }

  peca(id: number): HTMLElement | null { return this.pecas.get(id)?.el ?? null; }

  /** Larga os eventos de janela (a tela que criou a grade saiu). */
  destruir(): void { window.removeEventListener("resize", this.aoRedimensionar); }

  // ------------------------------------------------------------------ desenho
  private redimensionar(): void {
    if (!this.el.isConnected) {
      if (this.montada) this.destruir();       // a tela saiu sem avisar (Mercador): larga o ouvinte
      return;
    }
    this.montada = true;
    const cel = (this.opcoes.celula ?? celulaPadrao)(this.mochila);
    if (cel !== this.cel) this.desenhar(this.mochila);
  }

  private desenhar(m: Mochila): void {
    const cel = (this.opcoes.celula ?? celulaPadrao)(m);
    const mudouTamanho = m.largura !== this.mochila.largura || m.altura !== this.mochila.altura || cel !== this.cel || this.primeiraVez;
    this.mochila = m;
    this.cel = cel;
    this.montada ||= this.el.isConnected;
    definirCelulaAtual(cel);
    if (mudouTamanho) this.desenharCelulas();
    const vivos = new Set<number>();
    for (const it of m.itens) {
      if (it.x === null || it.y === null) continue;
      vivos.add(it.id);
      this.desenharPeca(it, !mudouTamanho);
    }
    for (const [id, p] of this.pecas) if (!vivos.has(id)) { p.el.remove(); this.pecas.delete(id); }
    this.primeiraVez = false;
    const usadas = celulasOcupadas(m);
    this.campo.setAttribute("aria-label", `Mochila ${m.largura} por ${m.altura}, ${usadas} de ${m.largura * m.altura} células ocupadas`);
    this.el.dataset.ocupacao = `${usadas}/${m.largura * m.altura}`;
  }

  /** `animar`: peça nova ou mudada dá um "pop" (não quando a grade inteira foi refeita). */
  private desenharPeca(it: Item, animar: boolean): void {
    const chave = chaveVisual(it, this.cel);
    let p = this.pecas.get(it.id);
    if (!p || p.chave !== chave) {
      const el = this.novaPeca(it);
      if (p) p.el.replaceWith(el); else this.camadaItens.appendChild(el);
      if (animar) pop(el);
      p = { el, chave };
      this.pecas.set(it.id, p);
      this.org.reatarOrigem(it, el);
    }
    p.el.style.left = `${it.x! * this.cel}px`;
    p.el.style.top = `${it.y! * this.cel}px`;
  }

  private desenharCelulas(): void {
    const { largura, altura } = this.mochila;
    this.campo.style.width = `${largura * this.cel}px`;
    this.campo.style.height = `${altura * this.cel}px`;
    this.campo.style.setProperty("--mc-cel", `${this.cel}px`);
    this.cursor = { x: Math.min(this.cursor.x, largura - 1), y: Math.min(this.cursor.y, altura - 1) };
    if (this.pecas.size) { for (const p of this.pecas.values()) p.el.remove(); this.pecas.clear(); }   // célula nova: peças novas
  }

  private novaPeca(it: Item): HTMLElement {
    const el = elPeca(it, this.cel, { alvos: true });
    el.classList.add("na-grade");
    el.dataset.item = String(it.id);
    el.setAttribute("aria-label", `${it.nome}${it.quantidade > 1 ? ` ×${it.quantidade}` : ""}`);
    const atual = () => this.itemAtual(it.id) ?? it;
    el.addEventListener("pointerdown", (ev) => {
      esconderDica();
      this.org.pegar(ev, atual(), el, this.opcoes.acoesToque ? () => this.tocou(atual(), el) : undefined);
    });
    dicaAoPassar(el, atual, () => this.mochila, () => !this.org.segurando());
    el.addEventListener("dblclick", () => void this.combinarPilha(atual()));
    el.addEventListener("contextmenu", (ev) => {
      ev.preventDefault();
      if (!this.org.segurando() && (ev as PointerEvent).pointerType !== "touch") void this.girarNoLugar(atual());
    });
    return el;
  }

  private tocou(it: Item, el: HTMLElement): void {
    const acoes = this.opcoes.acoesToque?.(it, el) ?? [];
    abrirPainel(it, el, this.mochila, acoes);
  }

  private itemAtual(id: number): Item | undefined { return this.mochila.itens.find((i) => i.id === id); }

  /** Ações comuns da peça na grade, para o painel de toque (cada tela acrescenta as dela). */
  acoesBasicas(it: Item): AcaoPainel[] {
    const lista: AcaoPainel[] = [];
    // quadrado e cruz ocupam o mesmo espaço em qualquer rotação: o botão só aparece quando girar muda algo
    if (rotacoesDistintas(it).length > 1) lista.push({ rotulo: "⟳ Girar", fazer: () => void this.girarNoLugar(it), principal: true });
    if (combinacaoDaPilha(it)) lista.push({ rotulo: "Combinar 2", fazer: () => void this.combinarPilha(it) });
    return lista;
  }

  /** Clique direito, R ou botão Girar sem segurar: gira o item onde está (se precisar, ajeita um pouco). */
  async girarNoLugar(it: Item): Promise<void> {
    if (it.x === null || it.y === null || tamanhoForma(it) === 1) return;
    const el = this.peca(it.id);
    const lugar = girarNoLugar(this.mochila, it);
    if (!lugar) { tremer(el); return; }
    await this.org.executar(intencaoMover(it, lugar.x, lugar.y, lugar.rotacao), el);
  }

  /** Duplo clique (ou C) numa pilha com receita própria: gasta 2 e cria o resultado (Erva Verde ×2 → Mistura Verde). */
  async combinarPilha(it: Item): Promise<void> {
    const resultado = combinacaoDaPilha(it);
    const el = this.peca(it.id);
    if (!resultado || this.org.segurando()) { tremer(el); return; }
    if (!(await confirmar(`Combinar 2 ${it.nome}?`, `Vira <b>${esc(resultado)}</b> no mesmo lugar.`, "Combinar", false))) return;
    await this.org.executar({ tipo: "combinar", item: it, alvo: it }, el);
  }

  // ------------------------------------------------------------------ zona
  contem(cx: number, cy: number): boolean {
    const r = this.campo.getBoundingClientRect();
    const folga = this.cel * 0.6;      // soltar um pouco fora da borda ainda conta como "na grade" (fica vermelho)
    return cx >= r.left - folga && cx <= r.right + folga && cy >= r.top - folga && cy <= r.bottom + folga;
  }

  previa(mao: Mao, cx: number, cy: number): Soltura {
    const r = this.campo.getBoundingClientRect();
    const px = (cx - r.left) / this.cel, py = (cy - r.top) / this.cel;
    const sob = itemEm(this.mochila, Math.floor(px), Math.floor(py), mao.item.id);
    const s = sob ? this.sobreItem(mao, sob) : null;
    if (s) {
      this.limparPrevia();
      this.marcarAlvo(sob!, s.tipo);
      return s;
    }
    this.marcarAlvo(null, "");
    const x = Math.round(px - mao.ax), y = Math.round(py - mao.ay);
    const av = avaliar(this.mochila, mao.item, mao.rotacao, x, y, mao.item.id);
    this.desenharPrevia(av.celulas, av.cabe);
    const motivo = av.celulas.some((c) => c.situacao === "fora") ? "Fora da mochila"
      : sob && sob.carta_id === mao.item.carta_id ? "Pilha cheia" : "Espaço ocupado";
    return { tipo: "posicao", x, y, cabe: av.cabe, motivo };
  }

  /** Soltar em cima de outro item: empilha (mesma carta com espaço) e/ou combina (receita). */
  private sobreItem(mao: Mao, sob: Item): Soltura | null {
    const espaco = espacoNaPilha(mao.item, sob);
    const cat = catalogo();
    const receita = receitaDe(cat.receitas, mao.item.carta_id, sob.carta_id);
    if (receita && (this.opcoes.podeCombinar?.(mao) ?? true)) {
      const resultado = cat.cartas.get(receita.resultado)?.nome ?? "item novo";
      return { tipo: "combinar", alvo: sob, resultado, tambemEmpilha: espaco > 0 };
    }
    if (espaco > 0) return { tipo: "empilhar", alvo: sob, quantidade: Math.min(espaco, mao.item.quantidade) };
    return null;
  }

  private celulaPrevia(c: { x: number; y: number }, classe: string): HTMLElement {
    const d = document.createElement("div");
    d.className = `mc-previa-cel ${classe}`;
    d.style.left = `${c.x * this.cel}px`;
    d.style.top = `${c.y * this.cel}px`;
    return d;
  }

  private desenharPrevia(lista: CelulaAvaliada[], ok: boolean): void {
    const { largura, altura } = this.mochila;
    this.camadaPrevia.replaceChildren(...lista
      .filter((c) => c.x >= 0 && c.y >= 0 && c.x < largura && c.y < altura)
      .map((c) => this.celulaPrevia(c, ok ? "ok" : c.situacao === "livre" ? "nao-livre" : "nao")));
  }

  /** Encaixe: as células onde a peça caiu piscam e a peça dá um "pop". */
  private encaixe(it: Item): void {
    const celulas = celulasDoItem(it).map(([x, y]) => this.celulaPrevia({ x, y }, "encaixe"));
    this.camadaPrevia.append(...celulas);
    setTimeout(() => { for (const c of celulas) c.remove(); }, ENCAIXE_MS);
    pop(this.peca(it.id));
  }

  private marcarAlvo(it: Item | null, tipo: string): void {
    const el = it ? this.peca(it.id) : null;
    if (this.alvoMarcado && this.alvoMarcado !== el) this.alvoMarcado.classList.remove("alvo-empilhar", "alvo-combinar");
    this.alvoMarcado = el;
    if (el) el.classList.add(tipo === "combinar" ? "alvo-combinar" : "alvo-empilhar");
  }

  private limparPrevia(): void {
    for (const c of [...this.camadaPrevia.children]) if (!c.classList.contains("encaixe")) c.remove();
  }

  limpar(): void {
    this.limparPrevia();
    this.marcarAlvo(null, "");
  }

  pouso(s: Soltura, mao: Mao): DOMRect | null {
    const r = this.campo.getBoundingClientRect();
    if (s.tipo === "posicao") {
      const d = formaGirada(mao.item, mao.rotacao);
      return new DOMRect(r.left + s.x * this.cel, r.top + s.y * this.cel, d.largura * this.cel, d.altura * this.cel);
    }
    if (s.tipo === "empilhar" || s.tipo === "combinar") return this.peca(s.alvo.id)?.getBoundingClientRect() ?? null;
    return null;
  }

  // ------------------------------------------------------------------ teclado
  /** Centro da célula do cursor, em coordenadas de tela (o "ponteiro" do teclado). */
  private pontoDoCursor(): [number, number] {
    const r = this.campo.getBoundingClientRect();
    return [r.left + (this.cursor.x + 0.5) * this.cel, r.top + (this.cursor.y + 0.5) * this.cel];
  }

  /** Move o cursor; com `dica`, mostra o item sob ele (navegação por teclado). */
  private desenharCursor(dica = true): void {
    this.cursorEl.style.left = `${this.cursor.x * this.cel}px`;
    this.cursorEl.style.top = `${this.cursor.y * this.cel}px`;
    if (!dica) return;
    const na = this.org.itemNaMao();
    const it = itemEm(this.mochila, this.cursor.x, this.cursor.y, na?.id ?? null);
    const onde = `Coluna ${this.cursor.x + 1}, linha ${this.cursor.y + 1}`;
    this.locutor.textContent = na ? `${onde}: segurando ${na.nome}` : `${onde}: ${it ? `${it.nome}${it.quantidade > 1 ? ` ×${it.quantidade}` : ""}` : "vazio"}`;
    if (na) return;
    const el = it ? this.peca(it.id) : null;
    if (it && el && document.activeElement === this.campo) mostrarDica(it, el, this.mochila, true);
    else esconderDica();
  }

  /** Foca a grade com o cursor numa célula (usado ao pegar do baú/chão pelo teclado). */
  focar(): void { this.campo.focus({ preventScroll: true }); }

  pegarDeFora(item: Item, origem: HTMLElement | null): void {
    this.campo.focus();
    const [cx, cy] = this.pontoDoCursor();
    this.org.pegarTeclado(item, origem, 0, 0, cx, cy);
  }

  private tecla(e: KeyboardEvent): void {
    const passos: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
    const sob = itemEm(this.mochila, this.cursor.x, this.cursor.y);
    const livre = !this.org.segurando() && sob;
    if (passos[e.key]) {
      e.preventDefault();
      const [dx, dy] = passos[e.key];
      this.cursor = {
        x: Math.max(0, Math.min(this.mochila.largura - 1, this.cursor.x + dx)),
        y: Math.max(0, Math.min(this.mochila.altura - 1, this.cursor.y + dy)),
      };
      this.desenharCursor();
      if (this.org.emTeclado()) this.org.moverPara(...this.pontoDoCursor());
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (this.org.emTeclado()) void this.org.soltar(...this.pontoDoCursor());
      else if (sob && sob.x !== null && sob.y !== null) {
        this.org.pegarTeclado(sob, this.peca(sob.id), this.cursor.x - sob.x, this.cursor.y - sob.y, ...this.pontoDoCursor());
      }
    } else if ((e.key === "r" || e.key === "R") && livre) {
      e.preventDefault();
      void this.girarNoLugar(sob);
    } else if ((e.key === "Delete" || e.key === "Backspace") && livre) {
      e.preventDefault();
      void this.org.descartar(sob, this.peca(sob.id));
    } else if ((e.key === "c" || e.key === "C") && livre) {
      e.preventDefault();
      void this.combinarPilha(sob);
    } else if ((e.key === "b" || e.key === "B") && livre && this.opcoes.aoGuardar) {
      e.preventDefault();
      this.opcoes.aoGuardar(sob, this.peca(sob.id)!);
    }
  }
}

/** Células ocupadas (para quem só quer o número). */
export function celulasOcupadas(m: Mochila): number {
  return m.itens.reduce((s, i) => s + (i.x === null ? 0 : tamanhoForma(i)), 0);
}

/** Desenvolvimento: avisa no console se as `celulas` do servidor (S2) não batem com as calculadas aqui. */
function conferirCelulas(m: Mochila): void {
  if (!import.meta.env?.DEV) return;
  for (const it of m.itens) {
    if (!it.celulas?.length || it.x === null) continue;
    const aqui = celulasDoItem(it).map(([x, y]) => `${x},${y}`).sort().join(" ");
    const la = it.celulas.map(([x, y]) => `${x},${y}`).sort().join(" ");
    if (aqui !== la) console.warn(`mochila: células de ${it.nome} divergem (cliente ${aqui} · servidor ${la})`);
  }
}
