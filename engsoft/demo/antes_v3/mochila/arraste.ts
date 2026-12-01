import { som, type NomeSom } from "../audio";
import { esc } from "../html";
import type { Item } from "../tipos";
import { mensagemJogador } from "../ui/erros";
import { bloquearDica } from "./dica";
import { confirmar, escolher } from "./dialogo";
import { formaGirada, girarPonto, normalizarRotacao, rotacaoDe, tamanhoForma, type Rotacao } from "./forma";
import {
  ACIMA_DO_DEDO_PX, conteinerRolavel, criarBarraToque, dicaBarraToque, ESPERA_BORDA_TOQUE_MS, esperarToqueLongo, passoNaBorda,
  rolarNaBorda, TOLERANCIA_PX, vibrar, type Ponto,
} from "./toque";
import { avisar, celulaNaTela, elPeca, pop, tremer } from "./visual";

/** Arrastar, girar e soltar itens entre zonas (grade da mochila, baú, chão).
 *  O mesmo fluxo serve ao mouse, ao toque e ao teclado: o "ponto" é onde a peça está —
 *  o ponteiro (mouse), um pouco acima do dedo (toque) ou o centro da célula do cursor (teclado). */

export type Intencao =
  | { tipo: "mover"; item: Item; x: number; y: number; rotacao: Rotacao; girado: boolean }
  | { tipo: "empilhar"; item: Item; alvo: Item }
  | { tipo: "combinar"; item: Item; alvo: Item }
  | { tipo: "guardar"; item: Item }
  | { tipo: "bolso"; item: Item }
  | { tipo: "descartar"; item: Item };

/** Intenção de mover; `girado` acompanha a rotação ímpar (servidores e telas da v2 só entendem ele). */
export function intencaoMover(item: Item, x: number, y: number, rotacao: number | boolean = 0): Intencao {
  const r = normalizarRotacao(rotacao);
  return { tipo: "mover", item, x, y, rotacao: r, girado: r % 2 === 1 };
}

export type Soltura =
  | { tipo: "posicao"; x: number; y: number; cabe: boolean; motivo?: string }
  | { tipo: "empilhar"; alvo: Item; quantidade: number }
  | { tipo: "combinar"; alvo: Item; resultado: string; tambemEmpilha: boolean }
  | { tipo: "guardar"; cabe: boolean }
  | { tipo: "bolso"; cabe: boolean; motivo?: string }
  | { tipo: "descartar" }
  | { tipo: "nada" };

/** O item na mão: rotação atual e o ponto de pega (ax, ay) em unidades de célula, na rotação atual. */
export interface Mao { item: Item; rotacao: Rotacao; ax: number; ay: number; origem: HTMLElement | null; }

export interface Zona {
  contem(cx: number, cy: number): boolean;
  previa(mao: Mao, cx: number, cy: number): Soltura;
  limpar(): void;
  /** Retângulo (na tela) onde a peça vai pousar, para o fantasma voar até lá. */
  pouso?(s: Soltura, mao: Mao): DOMRect | null;
}

export interface OpcoesOrganizador {
  raiz: HTMLElement;                                   // onde aparecem os avisos
  zonas: () => Zona[];
  executar: (i: Intencao) => Promise<void>;            // rejeita com a mensagem do servidor
  foraDaGrade: "descartar" | "nada";
  textoDescartar: (item: Item) => { titulo: string; texto: string; botao: string };
}

type Modo = "mouse" | "toque" | "teclado";

/** Cada ação da mochila soa com um efeito da mesa de som geral (audio.ts), no volume das Configurações. */
const SOM_DA_ACAO: Record<Intencao["tipo"], NomeSom> = {
  mover: "encaixar", empilhar: "encaixar", combinar: "combinar", guardar: "bau", bolso: "bau", descartar: "passo",
};

const LIMIAR_PX = 5;             // mouse: abaixo disso é clique, não arraste
const VOO_MS = 140;
const SUBIDA_MS = 130;           // toque: a peça sobe de sob o dedo até acima dele
const PARADO_NA_BORDA_PX = 8;    // toque: mexer mais que isto na faixa da borda recomeça a espera para rolar

const retangulo = (el: HTMLElement | null): DOMRect | null => (el?.isConnected ? el.getBoundingClientRect() : null);
const foraDoArraste = (alvo: EventTarget | null) =>
  !!(alvo as Element | null)?.closest?.(".mc-barra-toque, .mc-dialogo-fundo, .mc-painel");

/** Ponto de pega (em células) a partir de onde o ponteiro tocou a peça de origem (que pode estar reduzida). */
function ancora(item: Item, origem: HTMLElement, p: Ponto, centrar: boolean): { ax: number; ay: number } {
  // numa casa (baú, chão) a peça é menor que a casa: mede a peça, não a casa
  const peca = origem.classList.contains("mc-peca") ? origem : origem.querySelector<HTMLElement>(".mc-peca") ?? origem;
  const r = peca.getBoundingClientRect();
  const d = formaGirada(item, rotacaoDe(item));
  let ax = Math.max(0, Math.min(d.largura - 0.01, ((p.x - r.left) / Math.max(1, r.width)) * d.largura));
  let ay = Math.max(0, Math.min(d.altura - 0.01, ((p.y - r.top) / Math.max(1, r.height)) * d.altura));
  if (centrar) { ax = Math.floor(ax) + 0.5; ay = Math.floor(ay) + 0.5; }      // no toque, gira em volta da célula tocada
  return { ax, ay };
}

export class Organizador {
  private mao: Mao | null = null;
  private modo: Modo = "mouse";
  private fantasma: HTMLElement | null = null;
  private rotulo: HTMLElement | null = null;
  private barraToque: HTMLElement | null = null;
  private zonaAtual: Zona | null = null;
  private solturaAtual: Soltura = { tipo: "nada" };
  private ponto: Ponto = { x: 0, y: 0 };
  private dedo: (Ponto & { id: number; moveu: number }) | null = null;   // toque: o dedo que arrasta agora
  private parado = false;          // toque: peça na mão sem dedo na tela (girar/descartar com o mesmo dedo)
  private erguidoPx = 0;           // toque: quanto a peça subiu acima do dedo ao pegar (0 depois de arrastar)
  private naBordaDesde = 0;        // toque: desde quando a peça está parada na faixa da borda (rolar só depois de esperar)
  private naBordaY = 0;
  private rolavel: HTMLElement | null = null;
  private inclinacao = 0;
  private velocidade = 0;
  private direcaoY = 0;            // para onde a peça andou por último: a borda só rola nesse sentido
  private quadro = 0;
  private ocupado = false;
  private pausado = false;
  private limparEventos: (() => void)[] = [];
  private limparDedo: (() => void) | null = null;

  constructor(private o: OpcoesOrganizador) {}

  segurando(): boolean { return this.mao !== null; }
  emTeclado(): boolean { return this.modo === "teclado" && this.mao !== null; }
  /** Peça na mão pelo toque: as zonas travam a rolagem nativa enquanto isso. */
  segurandoPorToque(): boolean { return this.modo === "toque" && this.mao !== null; }
  itemNaMao(): Item | null { return this.mao?.item ?? null; }

  // ------------------------------------------------------------------ início
  /** pointerdown numa peça. Mouse: vira arraste depois de mexer alguns px (clique continua clique).
   *  Toque: toque longo pega; toque simples chama `aoTocar` (painel da carta). */
  pegar(ev: PointerEvent, item: Item, origem: HTMLElement, aoTocar?: () => void): void {
    if (this.mao || this.ocupado) return;
    if (ev.pointerType === "touch") {
      esperarToqueLongo(ev, origem, (p) => this.segurarComToque(ev.pointerId, p, item, origem), () => aoTocar?.());
      return;
    }
    if (ev.button !== 0) return;
    ev.preventDefault();
    const id = ev.pointerId;
    const inicio = { x: ev.clientX, y: ev.clientY };
    const { ax, ay } = ancora(item, origem, inicio, false);
    const mover = (e: PointerEvent) => {
      if (e.pointerId !== id) return;
      if (!this.mao) {
        if (Math.abs(e.clientX - inicio.x) + Math.abs(e.clientY - inicio.y) < LIMIAR_PX) return;
        this.comecar({ item, rotacao: rotacaoDe(item), ax, ay, origem }, "mouse");
      }
      if (this.modo === "mouse") this.moverPara(e.clientX, e.clientY);
    };
    const soltar = (e: PointerEvent) => {
      if (e.pointerId !== id) return;
      fim();
      if (this.mao && this.modo === "mouse") void this.soltar(e.clientX, e.clientY);
    };
    const cancelar = (e: PointerEvent) => { if (e.pointerId === id) { fim(); if (this.modo === "mouse") this.cancelar(); } };
    const fim = () => {
      window.removeEventListener("pointermove", mover);
      window.removeEventListener("pointerup", soltar);
      window.removeEventListener("pointercancel", cancelar);
    };
    window.addEventListener("pointermove", mover);
    window.addEventListener("pointerup", soltar);
    window.addEventListener("pointercancel", cancelar);
  }

  /** Toque longo confirmado: a peça sobe para cima do dedo e passa a seguir o movimento dele. */
  private segurarComToque(id: number, p: Ponto, item: Item, origem: HTMLElement): void {
    if (this.mao || this.ocupado || !origem.isConnected) return;
    const { ax, ay } = ancora(item, origem, p, true);
    this.comecar({ item, rotacao: rotacaoDe(item), ax, ay, origem }, "toque");
    vibrar();
    this.moverPara(p.x, p.y);
    this.acompanharDedo(id, p);
    this.erguer(ACIMA_DO_DEDO_PX);
  }

  /** Toque: a peça sobe `px` (animada) para ficar acima do dedo e dar para ver onde ela cai. */
  private erguer(px: number): void {
    if (!this.fantasma || px <= 0) return;
    this.fantasma.classList.add("subindo");
    requestAnimationFrame(() => { this.moverPara(this.ponto.x, this.ponto.y - px); this.direcaoY = 0; });
    setTimeout(() => this.fantasma?.classList.remove("subindo"), SUBIDA_MS);
    this.erguidoPx = px;
  }

  /** Teclado: pega o item segurando pela célula (ax, ay) dele; o ponteiro passa a ser o cursor da grade. */
  pegarTeclado(item: Item, origem: HTMLElement | null, ax: number, ay: number, cx: number, cy: number): void {
    if (this.mao || this.ocupado) return;
    this.comecar({ item, rotacao: rotacaoDe(item), ax: ax + 0.5, ay: ay + 0.5, origem }, "teclado");
    this.moverPara(cx, cy);
  }

  private comecar(mao: Mao, modo: Modo): void {
    this.mao = mao;
    this.modo = modo;
    this.parado = false;
    this.direcaoY = 0;
    bloquearDica(true);
    mao.origem?.classList.add("levantada");
    document.body.classList.add("mc-arrastando");
    document.body.classList.toggle("mc-arrastando-toque", modo === "toque");
    this.fantasma = document.createElement("div");
    this.fantasma.className = "mc-fantasma";
    this.rotulo = document.createElement("div");
    this.rotulo.className = "mc-fantasma-rotulo";
    this.desenharFantasma();
    document.body.append(this.fantasma, this.rotulo);
    if (modo === "toque") this.montarBarraToque();
    this.rolavel = modo === "teclado" ? null : conteinerRolavel(this.o.raiz);
    this.ligarEventos();
    this.quadro = requestAnimationFrame(() => this.balancar());
    som.tocar("pegar");
  }

  private ligarEventos(): void {
    const teclas = (e: KeyboardEvent) => {
      if (!this.mao || this.pausado) return;      // com diálogo aberto, as teclas são dele
      if (e.key === "r" || e.key === "R") { e.preventDefault(); e.stopPropagation(); this.girar(); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); this.cancelar(); }
    };
    // mouse: botão direito gira; toque: o toque longo do Android também dispara contextmenu, que só é ignorado
    const menu = (e: MouseEvent) => {
      if (!this.mao) return;
      e.preventDefault();
      if (this.modo === "mouse") this.girar();
    };
    const ouvir = <K extends keyof WindowEventMap>(tipo: K, f: (e: WindowEventMap[K]) => void, opcoes?: AddEventListenerOptions) => {
      window.addEventListener(tipo, f, opcoes);
      this.limparEventos.push(() => window.removeEventListener(tipo, f, opcoes));
    };
    ouvir("keydown", teclas, { capture: true });
    ouvir("contextmenu", menu, { capture: true });
    if (this.modo !== "toque") return;
    // peça na mão pelo toque: tocar em qualquer lugar (fora da barra) volta a arrastar; nada embaixo recebe clique
    ouvir("pointerdown", (e) => this.retomar(e), { capture: true });
    ouvir("click", (e) => { if (!foraDoArraste(e.target)) { e.preventDefault(); e.stopPropagation(); } }, { capture: true });
    ouvir("touchmove", (e) => { if (e.cancelable) e.preventDefault(); }, { passive: false, capture: true });
  }

  private montarBarraToque(): void {
    const t = this.o.textoDescartar(this.mao!.item);
    this.barraToque = criarBarraToque({
      girar: () => this.girar(),
      descartar: this.o.foraDaGrade === "descartar" ? { rotulo: esc(t.botao), fazer: () => void this.descartarNaMao() } : null,
      cancelar: () => this.cancelar(),
    });
    dicaBarraToque(this.barraToque, "Arraste e solte onde quer guardar");
    document.body.appendChild(this.barraToque);
  }

  private desenharFantasma(): void {
    const { item, rotacao, ax, ay } = this.mao!;
    const cel = celulaNaTela();
    const peca = elPeca({ ...item, rotacao, girado: rotacao % 2 === 1 }, cel);
    peca.classList.add("mc-fantasma-peca");
    peca.style.transformOrigin = `${ax * cel}px ${ay * cel}px`;     // o giro acontece em volta de onde a mão segura
    this.fantasma!.replaceChildren(peca);
    this.fantasma!.style.transformOrigin = `${ax * cel}px ${ay * cel}px`;
  }

  // ------------------------------------------------------------------ toque: o dedo que arrasta
  private acompanharDedo(id: number, p: Ponto): void {
    this.limparDedo?.();
    this.parado = false;
    this.dedo = { id, x: p.x, y: p.y, moveu: 0 };
    dicaBarraToque(this.barraToque, "Arraste e solte onde quer guardar");
    const mover = (e: PointerEvent) => {
      const d = this.dedo;
      if (!d || e.pointerId !== d.id || !this.mao) return;
      const dx = e.clientX - d.x, dy = e.clientY - d.y;
      this.dedo = { ...d, x: e.clientX, y: e.clientY, moveu: d.moveu + Math.abs(dx) + Math.abs(dy) };
      if (this.dedo.moveu >= TOLERANCIA_PX) this.erguidoPx = 0;
      this.moverPara(this.ponto.x + dx, this.ponto.y + dy);         // relativo: a peça segue o dedo, acima dele
    };
    const soltar = (e: PointerEvent) => {
      const d = this.dedo;
      if (!d || e.pointerId !== d.id) return;
      fim();
      if (d.moveu < TOLERANCIA_PX) { this.baixarParaOndeEstava(); this.ficarParado(); }
      else void this.soltarToque();
    };
    const cancelar = (e: PointerEvent) => { if (this.dedo && e.pointerId === this.dedo.id) { fim(); this.ficarParado(); } };
    const fim = () => {
      window.removeEventListener("pointermove", mover);
      window.removeEventListener("pointerup", soltar);
      window.removeEventListener("pointercancel", cancelar);
      this.dedo = null;
      this.limparDedo = null;
    };
    window.addEventListener("pointermove", mover);
    window.addEventListener("pointerup", soltar);
    window.addEventListener("pointercancel", cancelar);
    this.limparDedo = fim;
  }

  /** Toque longo e soltou sem arrastar: a peça desce de volta para baixo do dedo (gira e descarta ali mesmo). */
  private baixarParaOndeEstava(): void {
    if (!this.erguidoPx || !this.fantasma) return;
    const px = this.erguidoPx;
    this.erguidoPx = 0;
    this.fantasma.classList.add("subindo");
    this.moverPara(this.ponto.x, this.ponto.y + px);
    this.direcaoY = 0;
    setTimeout(() => this.fantasma?.classList.remove("subindo"), SUBIDA_MS);
  }

  /** Sem dedo na tela: a peça espera na mão (girar/descartar pela barra, tocar e arrastar para continuar). */
  private ficarParado(): void {
    if (!this.mao) return;
    this.parado = true;
    dicaBarraToque(this.barraToque, "Toque e arraste para mover · Girar e Cancelar aqui embaixo");
  }

  private retomar(e: PointerEvent): void {
    if (!this.mao || this.pausado || foraDoArraste(e.target)) return;
    e.preventDefault();
    e.stopPropagation();
    if (!this.parado) return;
    this.acompanharDedo(e.pointerId, { x: e.clientX, y: e.clientY });
    // tocou na peça de novo: ela volta para cima do dedo, como na 1ª pegada (uma peça 1×1 sumia sob ele)
    const sobDedo = Math.abs(this.ponto.x - e.clientX) < ACIMA_DO_DEDO_PX && Math.abs(this.ponto.y - e.clientY) < ACIMA_DO_DEDO_PX;
    if (sobDedo) this.erguer(this.ponto.y - (e.clientY - ACIMA_DO_DEDO_PX));
  }

  /** Dedo solto: onde dá, solta; onde não dá, a peça fica na mão (sem voltar para a origem) para tentar de novo. */
  private async soltarToque(): Promise<void> {
    const s = this.solturaAtual;
    const invalida = s.tipo === "nada" || ((s.tipo === "posicao" || s.tipo === "guardar" || s.tipo === "bolso") && !s.cabe);
    if (!invalida) { await this.soltar(); return; }
    tremer(this.fantasma?.firstElementChild);
    som.tocar("erro");
    this.ficarParado();
  }

  // ------------------------------------------------------------------ durante
  moverPara(cx: number, cy: number): void {
    if (!this.mao || !this.fantasma) return;
    const cel = celulaNaTela();
    this.velocidade += cx - this.ponto.x;
    if (Math.abs(cy - this.ponto.y) > 1) this.direcaoY = Math.sign(cy - this.ponto.y);
    this.ponto = { x: cx, y: cy };
    this.fantasma.style.left = `${cx - this.mao.ax * cel}px`;
    this.fantasma.style.top = `${cy - this.mao.ay * cel}px`;
    this.atualizarPrevia();
  }

  private atualizarPrevia(): void {
    const mao = this.mao!;
    const { x, y } = this.ponto;
    const zona = this.o.zonas().find((z) => z.contem(x, y)) ?? null;
    for (const z of this.o.zonas()) if (z !== zona) z.limpar();
    this.zonaAtual = zona;
    this.solturaAtual = zona ? zona.previa(mao, x, y) : this.o.foraDaGrade === "descartar" ? { tipo: "descartar" } : { tipo: "nada" };
    const [classe, texto] = this.descrever(this.solturaAtual, zona === null);
    this.fantasma!.dataset.estado = classe;
    this.rotulo!.dataset.estado = classe;
    this.rotulo!.innerHTML = texto;
    const cel = celulaNaTela();
    const topoPeca = y - mao.ay * cel;
    const altura = formaGirada(mao.item, mao.rotacao).altura * cel;
    const meia = this.rotulo!.offsetWidth / 2 + 6;      // o rótulo não sai da tela
    this.rotulo!.style.left = `${Math.max(meia, Math.min(window.innerWidth - meia, x))}px`;
    // no toque o dedo fica embaixo da peça: o rótulo vai em cima
    this.rotulo!.style.top = this.modo === "toque" ? `${Math.max(4, topoPeca - 34)}px` : `${topoPeca + altura + 8}px`;
  }

  private descrever(s: Soltura, fora: boolean): [string, string] {
    switch (s.tipo) {
      case "posicao": return s.cabe ? ["ok", ""] : ["nao", esc(s.motivo ?? "Não cabe")];
      case "empilhar": return ["empilhar", `Empilhar <b>+${s.quantidade}</b>`];
      case "combinar": return ["combinar", `Combinar → <b>${esc(s.resultado)}</b>`];
      case "guardar": return s.cabe ? ["ok", "Guardar no baú"] : ["nao", "Baú cheio"];
      case "bolso": return s.cabe ? ["ok", "Guardar no bolso seguro"] : ["nao", esc(s.motivo ?? "Não cabe no bolso")];
      case "descartar": return ["descartar", fora ? `Soltar aqui = ${esc(this.o.textoDescartar(this.mao!.item).botao.toLowerCase())}` : "Largar aqui"];
      default: return ["neutro", ""];
    }
  }

  /** Inclinação leve na direção do movimento (dá peso à peça) e rolagem quando a peça encosta na borda. */
  private balancar(): void {
    if (!this.fantasma) return;
    const alvo = Math.max(-12, Math.min(12, this.velocidade * 0.5));
    this.velocidade *= 0.6;
    this.inclinacao += (alvo - this.inclinacao) * 0.25;
    this.fantasma.style.setProperty("--inclinacao", `${this.inclinacao.toFixed(2)}deg`);
    // no toque quem rola é a PEÇA (onde ela vai cair), não o dedo 72 px abaixo dela, e só com o dedo na tela
    const toque = this.modo === "toque";
    const referencia = toque ? (this.dedo ? this.ponto.y : undefined) : this.modo === "mouse" ? this.ponto.y : undefined;
    const reserva = this.barraToque?.offsetHeight ?? 0;
    if (referencia !== undefined && !this.pausado && this.esperouNaBorda(referencia, reserva, toque)
      && rolarNaBorda(this.rolavel, referencia, reserva, this.direcaoY)) this.atualizarPrevia();
    this.quadro = requestAnimationFrame(() => this.balancar());
  }

  /** Toque: a peça precisa ficar PARADA um instante na borda antes de a tela rolar. Passar pela faixa, ou
   *  mirar uma linha da grade que cai nela (celular deitado), não rola; segurar ali, rola. */
  private esperouNaBorda(y: number, reserva: number, toque: boolean): boolean {
    if (!passoNaBorda(y, window.innerHeight, reserva)) { this.naBordaDesde = 0; return false; }
    if (!toque) return true;
    const agora = performance.now();
    if (!this.naBordaDesde || Math.abs(y - this.naBordaY) > PARADO_NA_BORDA_PX) { this.naBordaDesde = agora; this.naBordaY = y; }
    return agora - this.naBordaDesde >= ESPERA_BORDA_TOQUE_MS;
  }

  /** Gira 90° no sentido horário em volta do ponto segurado (R, clique direito, botão Girar). */
  girar(): void {
    const mao = this.mao;
    if (!mao || this.pausado) return;
    som.tocar("girar");
    if (tamanhoForma(mao.item) === 1) { tremer(this.fantasma?.firstElementChild); return; }    // 1 célula: nada muda
    const n = girarPonto(mao.ax, mao.ay, formaGirada(mao.item, mao.rotacao).altura);
    mao.rotacao = normalizarRotacao(mao.rotacao + 1);
    mao.ax = n.ax;
    mao.ay = n.ay;
    this.desenharFantasma();
    (this.fantasma!.firstElementChild as HTMLElement).classList.add("mc-girando");
    this.moverPara(this.ponto.x, this.ponto.y);
  }

  // ------------------------------------------------------------------ fim
  cancelar(): void {
    if (!this.mao) return;
    this.voarEFechar(retangulo(this.mao.origem));
  }

  /** A zona redesenhou a peça de origem durante o arraste (chegou estado novo): segue a nova. */
  reatarOrigem(item: Item, el: HTMLElement): void {
    if (this.mao?.item.id !== item.id) return;
    this.mao.origem = el;
    el.classList.add("levantada");
  }

  /** Solta no ponto (mouse), no ponto da peça (toque) ou no cursor (teclado). */
  async soltar(cx = this.ponto.x, cy = this.ponto.y): Promise<void> {
    const mao = this.mao;
    if (!mao) return;
    this.moverPara(cx, cy);
    const s = this.solturaAtual;
    const zona = this.zonaAtual;
    const intencao = await this.decidir(mao, s);
    if (this.mao !== mao) return;          // o arraste foi encerrado enquanto o diálogo perguntava
    if (!intencao) {
      if (s.tipo === "posicao" || ((s.tipo === "guardar" || s.tipo === "bolso") && !s.cabe)) { tremer(mao.origem); som.tocar("erro"); }
      this.voarEFechar(retangulo(mao.origem));
      return;
    }
    this.voarEFechar(zona?.pouso?.(s, mao) ?? null, false);
    await this.executar(intencao, mao.origem);
  }

  private async decidir(mao: Mao, s: Soltura): Promise<Intencao | null> {
    const item = mao.item;
    switch (s.tipo) {
      case "posicao": return s.cabe ? intencaoMover(item, s.x, s.y, mao.rotacao) : null;
      case "empilhar": return { tipo: "empilhar", item, alvo: s.alvo };
      case "guardar": return s.cabe ? { tipo: "guardar", item } : null;
      case "bolso": return s.cabe ? { tipo: "bolso", item } : null;
      case "combinar": {
        if (!s.tambemEmpilha) return { tipo: "combinar", item, alvo: s.alvo };
        this.pausar();
        const v = await escolher(`${item.nome} + ${s.alvo.nome}`, "Mesmo item: empilhar ou combinar?", [
          { valor: "empilhar", rotulo: "Empilhar" },
          { valor: "combinar", rotulo: `Combinar → ${s.resultado}`, principal: true },
        ]);
        return v === "combinar" ? { tipo: "combinar", item, alvo: s.alvo } : v === "empilhar" ? { tipo: "empilhar", item, alvo: s.alvo } : null;
      }
      case "descartar": {
        if (this.zonaAtual) return { tipo: "descartar", item };   // soltou na zona do chão: intenção clara
        this.pausar();
        const t = this.o.textoDescartar(item);
        return (await confirmar(t.titulo, t.texto, t.botao)) ? { tipo: "descartar", item } : null;
      }
      default: return null;
    }
  }

  /** Enquanto um diálogo pergunta, o fantasma fica parado e esmaecido. */
  private pausar(): void { this.pausado = true; this.fantasma?.classList.add("pausado"); this.rotulo?.classList.add("oculta"); }
  private despausar(): void { this.pausado = false; this.fantasma?.classList.remove("pausado"); this.rotulo?.classList.remove("oculta"); }

  /** Botão Descartar da barra de toque: pergunta e, se sim, descarta o que está na mão. */
  private async descartarNaMao(): Promise<void> {
    const mao = this.mao;
    if (!mao || this.pausado) return;
    this.limparDedo?.();
    this.pausar();
    const t = this.o.textoDescartar(mao.item);
    const sim = await confirmar(t.titulo, t.texto, t.botao);
    if (this.mao !== mao) return;
    if (!sim) { this.despausar(); this.ficarParado(); return; }
    this.voarEFechar(null, false);
    await this.executar({ tipo: "descartar", item: mao.item }, mao.origem);
  }

  /** Executa fora do arraste também (Del, clique direito, Enter no baú, botões do painel…). */
  async executar(i: Intencao, el: HTMLElement | null = null): Promise<boolean> {
    this.ocupado = true;
    el?.classList.add("pendente");
    try {
      await this.o.executar(i);
      som.tocar(SOM_DA_ACAO[i.tipo]);
      return true;
    } catch (e) {
      avisar(this.o.raiz, mensagemJogador(e));
      tremer(el);
      som.tocar("erro");
      return false;
    } finally {
      el?.classList.remove("pendente");
      this.ocupado = false;
    }
  }

  /** Descartar sem arrastar (tecla Del, botão do painel), sempre com confirmação. */
  async descartar(item: Item, el: HTMLElement | null): Promise<void> {
    const t = this.o.textoDescartar(item);
    if (await confirmar(t.titulo, t.texto, t.botao)) await this.executar({ tipo: "descartar", item }, el);
  }

  private voarEFechar(destino: DOMRect | null, recusou = true): void {
    const mao = this.mao!;
    const f = this.fantasma!;
    cancelAnimationFrame(this.quadro);
    for (const limpar of this.limparEventos) limpar();
    this.limparEventos = [];
    this.limparDedo?.();
    this.rotulo?.remove();
    this.barraToque?.remove();
    for (const z of this.o.zonas()) z.limpar();
    this.mao = null;
    this.modo = "mouse";
    this.parado = false;
    this.erguidoPx = 0;
    this.naBordaDesde = 0;
    this.pausado = false;
    this.fantasma = null;
    this.rotulo = null;
    this.barraToque = null;
    this.rolavel = null;
    bloquearDica(false);
    document.body.classList.remove("mc-arrastando", "mc-arrastando-toque");
    const terminar = () => {
      f.remove();
      mao.origem?.classList.remove("levantada");
      if (!recusou) pop(mao.origem);
    };
    if (!destino) { terminar(); return; }
    f.classList.add("voando");
    f.style.left = `${destino.left}px`;
    f.style.top = `${destino.top}px`;
    setTimeout(terminar, VOO_MS);
  }

  destruir(): void {
    if (this.mao) this.voarEFechar(null);
  }
}
