/** Camada de entrada do mapa, separada da cena: mouse, caneta e toque viram os mesmos gestos.
 *  - um dedo (ou o mouse) arrasta a câmera; pinça e roda do mouse dão zoom;
 *  - toque/clique sem arrastar escolhe o tile; toque longo = ping/info do tile (Alt+clique no PC);
 *  - duplo toque centraliza no herói.
 *  O reconhecedor (ReconhecedorGestos) é puro — recebe eventos já traduzidos e um relógio — e é
 *  testado em entrada.teste.mjs; a classe Entrada só liga ele aos eventos do DOM do canvas.
 *  Coordenadas sempre do cliente (clientX/clientY): a cena converte para tile e câmera. */

export type TipoPonteiro = "mouse" | "touch" | "pen";

export interface EventoPonteiro {
  id: number; x: number; y: number; tipo: TipoPonteiro;
  /** 0 esquerdo/dedo, 1 meio, 2 direito. */
  botao: number;
  alt: boolean;
}

export interface InfoToque { botao: number; alt: boolean; tipo: TipoPonteiro; }

export interface OuvintesGestos {
  /** Mouse passando por cima, sem botão (realce do tile). */
  pairar(x: number, y: number): void;
  /** Câmera: quanto o dedo/mouse andou desde a última chamada (px do cliente). */
  arrastar(dx: number, dy: number): void;
  /** Zoom multiplicando o atual por `fator`, preso ao ponto (x, y). `degrau`: dente da roda do
   *  mouse (a cena anda um zoom inteiro); pinça e trackpad são contínuos. */
  zoom(fator: number, x: number, y: number, degrau?: boolean): void;
  tocar(x: number, y: number, info: InfoToque): void;
  toqueLongo(x: number, y: number): void;
  duploToque(x: number, y: number): void;
  /** Dedo parado no lugar: anel de "segurando" (começa e para). */
  pressionando?(x: number, y: number, ativo: boolean): void;
}

/** Agenda uma função e devolve como cancelar (os testes passam um relógio falso). */
export type Agendar = (fn: () => void, ms: number) => () => void;

/** Quanto o ponteiro anda antes de virar arrasto de câmera (o toque treme mais que o mouse). */
export const LIMIAR_ARRASTO: Record<TipoPonteiro, number> = { mouse: 6, touch: 10, pen: 8 };
export const TOQUE_LONGO_MS = 480;
/** Janela do duplo toque: o toque simples espera isso antes de valer (no toque; o mouse é na hora). */
export const DUPLO_TOQUE_MS = 260;
export const DUPLO_TOQUE_PX = 36;
/** Roda do mouse: um "dente" aproxima/afasta. Trackpad (ctrl+roda) é proporcional. */
export const ZOOM_RODA_MAIS = 1.18;
export const ZOOM_RODA_MENOS = 0.85;
/** Passo de roda em px a partir do qual é um dente (Chrome/Windows ≈ 100); trackpad manda passos pequenos. */
const DENTE_MIN_PX = 40;

/** É um dente de roda de mouse (a cena anda um zoom inteiro)? Linha/página (Firefox) ou passo grande
 *  em px; o deslize de dois dedos do trackpad e o ctrl+roda (pinça do trackpad) são contínuos. */
export function rodaEhDente(deltaY: number, deltaMode: number, ctrl: boolean): boolean {
  return !ctrl && (deltaMode !== 0 || Math.abs(deltaY) >= DENTE_MIN_PX);
}

interface Ativo { x: number; y: number; x0: number; y0: number; tipo: TipoPonteiro; botao: number; alt: boolean; }
type Modo = "nada" | "um" | "arrasto" | "pinca" | "longo";
interface Pendente { x: number; y: number; info: InfoToque; cancelar: () => void; }

const dist = (ax: number, ay: number, bx: number, by: number) => Math.hypot(ax - bx, ay - by);

export class ReconhecedorGestos {
  private ativos = new Map<number, Ativo>();
  private modo: Modo = "nada";
  private ultimo = { x: 0, y: 0 };
  private pinca = { d: 0, x: 0, y: 0 };
  private cancelarLongo: (() => void) | null = null;
  /** Toque simples esperando para ver se vira duplo. */
  private pendente: Pendente | null = null;
  /** O segundo toque começou perto do pendente: se soltar sem arrastar, é duplo. */
  private duploCandidato: Pendente | null = null;
  private readonly ouvir: OuvintesGestos;
  private readonly agendar: Agendar;

  // sem "parameter properties": o node --experimental-strip-types dos testes não aceita
  constructor(ouvir: OuvintesGestos, agendar: Agendar) {
    this.ouvir = ouvir;
    this.agendar = agendar;
  }

  /** Algum dedo/botão está em uso agora (arrastando, pinçando, segurando)? */
  get ocupado(): boolean { return this.ativos.size > 0; }

  baixar(ev: EventoPonteiro): void {
    if (ev.tipo === "mouse" && ev.botao === 2) return;          // botão direito: nada (sem menu do navegador)
    if (this.ativos.size >= 2) return;                          // terceiro dedo: ignora
    this.ativos.set(ev.id, { x: ev.x, y: ev.y, x0: ev.x, y0: ev.y, tipo: ev.tipo, botao: ev.botao, alt: ev.alt });
    if (this.ativos.size === 2) { this.comecarPinca(); return; }
    this.modo = "um";
    this.ultimo = { x: ev.x, y: ev.y };
    const p = this.pendente;
    if (p && ev.tipo !== "mouse" && dist(p.x, p.y, ev.x, ev.y) <= DUPLO_TOQUE_PX) {
      p.cancelar();                                             // o 1º toque não vale sozinho: pode ser duplo
      this.pendente = null;
      this.duploCandidato = p;
    } else if (p) {
      this.soltarPendente();                                    // toque novo longe dele: o anterior vale já
    }
    if (ev.tipo !== "mouse") {
      this.ouvir.pressionando?.(ev.x, ev.y, true);
      this.cancelarLongo = this.agendar(() => this.longo(ev.id), TOQUE_LONGO_MS);
    }
  }

  mover(ev: EventoPonteiro): void {
    const a = this.ativos.get(ev.id);
    if (!a) {
      if (ev.tipo === "mouse" && !this.ativos.size) this.ouvir.pairar(ev.x, ev.y);
      return;
    }
    a.x = ev.x;
    a.y = ev.y;
    if (this.modo === "pinca") { this.moverPinca(); return; }
    if (this.modo === "um" && dist(a.x0, a.y0, ev.x, ev.y) > LIMIAR_ARRASTO[a.tipo]) {
      this.pararLongo();
      this.duploCandidato = null;
      this.modo = "arrasto";
    }
    if (this.modo === "arrasto") {
      this.ouvir.arrastar(ev.x - this.ultimo.x, ev.y - this.ultimo.y);
      this.ultimo = { x: ev.x, y: ev.y };
    }
  }

  soltar(ev: EventoPonteiro): void {
    const a = this.ativos.get(ev.id);
    if (!a) return;
    this.ativos.delete(ev.id);
    if (this.modo === "pinca") {
      // tirou um dedo da pinça: o outro continua arrastando (sem virar toque ao soltar)
      const resto = [...this.ativos.values()][0];
      if (resto) { this.modo = "arrasto"; this.ultimo = { x: resto.x, y: resto.y }; } else this.zerar();
      return;
    }
    if (this.ativos.size) return;
    const modo = this.modo;
    this.zerar();
    if (modo !== "um") return;                                  // arrasto ou toque longo: já foi gesto
    const info: InfoToque = { botao: a.botao, alt: a.alt, tipo: a.tipo };
    if (a.tipo === "mouse") { this.ouvir.tocar(ev.x, ev.y, info); return; }
    const duplo = this.duploCandidato;
    this.duploCandidato = null;
    if (duplo) { this.ouvir.duploToque(ev.x, ev.y); return; }
    this.soltarPendente();
    const p: Pendente = { x: ev.x, y: ev.y, info, cancelar: () => undefined };
    p.cancelar = this.agendar(() => { if (this.pendente === p) { this.pendente = null; this.ouvir.tocar(p.x, p.y, p.info); } }, DUPLO_TOQUE_MS);
    this.pendente = p;
  }

  /** O navegador tomou o gesto (pointercancel) ou a janela perdeu o foco: esquece tudo, sem toque. */
  cancelar(id?: number): void {
    if (id !== undefined) this.ativos.delete(id); else this.ativos.clear();
    if (!this.ativos.size) { this.zerar(); this.duploCandidato = null; }
  }

  /** Roda: dente do mouse (degrau) ou trackpad e ctrl+roda, proporcionais (rodaEhDente decide). */
  roda(deltaY: number, x: number, y: number, proporcional: boolean): void {
    if (!deltaY) return;
    const fator = proporcional ? Math.exp(-deltaY * 0.01) : deltaY > 0 ? ZOOM_RODA_MENOS : ZOOM_RODA_MAIS;
    this.ouvir.zoom(fator, x, y, !proporcional);
  }

  private comecarPinca(): void {
    this.pararLongo();
    this.duploCandidato = null;
    this.pendente?.cancelar();
    this.pendente = null;
    this.modo = "pinca";
    const [a, b] = [...this.ativos.values()];
    this.pinca = { d: Math.max(1, dist(a.x, a.y, b.x, b.y)), x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
  }

  private moverPinca(): void {
    const [a, b] = [...this.ativos.values()];
    if (!a || !b) return;
    const d = Math.max(1, dist(a.x, a.y, b.x, b.y));
    const x = (a.x + b.x) / 2, y = (a.y + b.y) / 2;
    this.ouvir.arrastar(x - this.pinca.x, y - this.pinca.y);     // o meio da pinça também leva a câmera
    if (Math.abs(d - this.pinca.d) > 0.5) this.ouvir.zoom(d / this.pinca.d, x, y);
    this.pinca = { d, x, y };
  }

  /** O toque que esperava a janela do duplo vale agora. */
  private soltarPendente(): void {
    const p = this.pendente;
    if (!p) return;
    p.cancelar();
    this.pendente = null;
    this.ouvir.tocar(p.x, p.y, p.info);
  }

  private longo(id: number): void {
    this.cancelarLongo = null;
    const a = this.ativos.get(id);
    if (this.modo !== "um" || !a) return;
    this.modo = "longo";
    this.duploCandidato = null;
    this.ouvir.pressionando?.(a.x, a.y, false);
    this.ouvir.toqueLongo(a.x, a.y);
  }

  private pararLongo(): void {
    if (this.cancelarLongo) { this.cancelarLongo(); this.cancelarLongo = null; }
    const a = [...this.ativos.values()][0];
    this.ouvir.pressionando?.(a?.x ?? 0, a?.y ?? 0, false);
  }

  private zerar(): void {
    if (this.cancelarLongo) this.pararLongo();
    this.modo = "nada";
  }
}

const agendarNaJanela: Agendar = (fn, ms) => {
  const t = window.setTimeout(fn, ms);
  return () => window.clearTimeout(t);
};

function tipoDe(ev: PointerEvent): TipoPonteiro {
  return ev.pointerType === "touch" ? "touch" : ev.pointerType === "pen" ? "pen" : "mouse";
}

/** Liga o reconhecedor ao canvas: só o canvas deixa de ter os gestos do navegador (touch-action),
 *  o resto da página (barra de itens, painéis) continua rolando normalmente. */
export class Entrada {
  private readonly el: HTMLElement;
  private gestos: ReconhecedorGestos;
  private anel: HTMLElement;
  private readonly baixar = (ev: PointerEvent) => {
    if (ev.button === 1) ev.preventDefault();               // botão do meio: sem a rolagem automática do navegador
    this.gestos.baixar(this.traduzir(ev));
  };
  private readonly mover = (ev: PointerEvent) => {
    // sem nada apertado no canvas, só vale o mouse passando POR CIMA dele (realce)
    if (!this.gestos.ocupado && (ev.target !== this.el || ev.buttons !== 0)) return;
    this.gestos.mover(this.traduzir(ev));
  };
  private readonly soltar = (ev: PointerEvent) => this.gestos.soltar(this.traduzir(ev));
  private readonly cancelarEv = (ev: PointerEvent) => this.gestos.cancelar(ev.pointerId);
  private readonly perdeuFoco = () => this.gestos.cancelar();
  private readonly roda = (ev: WheelEvent) => {
    ev.preventDefault();
    this.gestos.roda(ev.deltaY, ev.clientX, ev.clientY, !rodaEhDente(ev.deltaY, ev.deltaMode, ev.ctrlKey));
  };
  private readonly semMenu = (ev: Event) => ev.preventDefault();

  constructor(el: HTMLElement, ouvintes: OuvintesGestos, agendar: Agendar = agendarNaJanela) {
    this.el = el;
    this.anel = document.createElement("div");
    this.anel.className = "toque-longo oculta";
    this.anel.setAttribute("aria-hidden", "true");
    (el.parentElement ?? document.body).appendChild(this.anel);
    this.gestos = new ReconhecedorGestos({
      ...ouvintes,
      pressionando: (x, y, ativo) => this.mostrarAnel(x, y, ativo),
    }, agendar);
    el.style.touchAction = "none";
    el.addEventListener("pointerdown", this.baixar);
    el.addEventListener("wheel", this.roda, { passive: false });
    el.addEventListener("contextmenu", this.semMenu);
    window.addEventListener("pointermove", this.mover);
    window.addEventListener("pointerup", this.soltar);
    window.addEventListener("pointercancel", this.cancelarEv);
    window.addEventListener("blur", this.perdeuFoco);
  }

  private traduzir(ev: PointerEvent): EventoPonteiro {
    return { id: ev.pointerId, x: ev.clientX, y: ev.clientY, tipo: tipoDe(ev), botao: ev.button < 0 ? 0 : ev.button, alt: ev.altKey };
  }

  private mostrarAnel(x: number, y: number, ativo: boolean): void {
    this.anel.classList.toggle("oculta", !ativo);
    if (ativo) { this.anel.style.left = `${x}px`; this.anel.style.top = `${y}px`; }
  }

  destruir(): void {
    this.el.removeEventListener("pointerdown", this.baixar);
    this.el.removeEventListener("wheel", this.roda);
    this.el.removeEventListener("contextmenu", this.semMenu);
    window.removeEventListener("pointermove", this.mover);
    window.removeEventListener("pointerup", this.soltar);
    window.removeEventListener("pointercancel", this.cancelarEv);
    window.removeEventListener("blur", this.perdeuFoco);
    this.anel.remove();
  }
}
