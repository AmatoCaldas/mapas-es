import "../estilos/mira.css";
import { som } from "../audio";
import { esc } from "../html";
import { dentro } from "../iso";
import { bloquearDica } from "../mochila/dica";
import type { Classe, Item, Jogador, Mochila, Pos } from "../tipos";
import type { CenaJogo } from "./cena";
import type { Passe } from "./passar";
import { aliadoEm } from "./presenca";
import { alvosValidos, calcularPrevia, imantar, municaoEscolhida, valorBase, type ContextoPrevia, type Previa } from "./previa";

/** Mira das cartas: escolher o alvo de uma arma/poção/pergaminho no PC e no celular.
 *  - ARRASTAR (padrão no PC): puxa a carta da barra; o fantasma vai menor e DESLOCADO do ponteiro
 *    (no toque o ponto de mira fica ~80 px acima do dedo, para o dedo não cobrir o alvo);
 *  - TOCAR (padrão no celular, opcional no PC): toca a carta → os alvos acendem → toca o tile →
 *    retícula com a prévia + Lançar/Cancelar (tocar de novo no mesmo alvo também lança).
 *  Nos dois, a cena desenha a retícula (cena.desenharMira) com a prévia de previa.ts, e o ÍMÃ gruda
 *  no alvo válido mais perto quando o tile mirado não serve. A barra (mochila/barra.ts) acha a mira
 *  por miraAtual(); sem ela, cai no arraste antigo.
 *  PASSAR (v3): soltar a carta no card de um aliado colado em você (ou nele, no mapa, quando a carta
 *  não acerta ninguém dali) passa o item; no modo tocar, o painel ganha "Passar para Fulano". */

export type ModoMira = "auto" | "tocar" | "arrastar";

const CHAVE_MODO = "mapas.mira";
/** No toque, o ponto de mira fica acima do dedo (px do cliente). */
export const DESLOCAMENTO_TOQUE_PX = 80;
/** Quanto o ponteiro anda na carta antes de virar arraste (toque treme mais). */
const LIMIAR_CARTA = { mouse: 5, pen: 6, touch: 9 };
const SEGURAR_CARTA_MS = 450;         // dedo parado na carta: mostra a dica do item
const IMA_RAIO = 1;                   // tiles em volta do mirado onde o ímã procura

export function modoMiraSalvo(): ModoMira {
  try {
    const v = localStorage.getItem(CHAVE_MODO);
    return v === "tocar" || v === "arrastar" ? v : "auto";
  } catch { return "auto"; }
}

export function salvarModoMira(m: ModoMira): void {
  try { localStorage.setItem(CHAVE_MODO, m); } catch { /* modo privado: vale só na sessão */ }
}

/** O toque é o ponteiro principal (celular, tablet)? */
export function toquePrincipal(): boolean {
  return typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches;
}

/** Tocar a carta escolhe (modo tocar)? "auto" = só quando o toque é o ponteiro principal. */
export function modoTocarAtivo(): boolean {
  const m = modoMiraSalvo();
  return m === "tocar" || (m === "auto" && toquePrincipal());
}

export interface LigacoesMira {
  cena(): CenaJogo | null;
  eu: number;
  classes: Classe[];
  mochila(): Mochila | null;
  /** É a minha vez e tenho ação? */
  podeJogar(): boolean;
  /** Por que não dá para usar carta agora ("Espere a vez do grupo", "Sem ações nesta rodada"). */
  motivoParado(): string;
  lancar(item: Item, alvo: Pos): void;
  avisar(texto: string): void;
  tela: HTMLElement;
  /** Passar item para um aliado colado (passar.ts); sem ele, a mira só lança. */
  passe?: () => Passe | null;
}

let atual: Mira | null = null;
/** A mira da partida em andamento (a barra de itens usa). */
export function miraAtual(): Mira | null { return atual; }

const maiuscula = (t: string) => (t ? t[0].toUpperCase() + t.slice(1) : t);

interface Arraste { item: Item; el: HTMLElement; fantasma: HTMLElement; toque: boolean; }

export class Mira {
  /** Carta escolhida no modo tocar (null = nenhuma). */
  private escolhidoItem: Item | null = null;
  private arraste: Arraste | null = null;
  private previa: Previa | null = null;
  /** Aliado que vai receber se soltar/confirmar agora (passar em vez de lançar). */
  private recebe: Jogador | null = null;
  private readonly lig: LigacoesMira;
  private readonly painel: HTMLElement;
  private readonly rotulo: HTMLElement;
  private readonly ponto: HTMLElement;
  private readonly teclas = (e: KeyboardEvent) => this.tecla(e);
  private readonly redimensionou = () => this.posicionarPainel();

  constructor(lig: LigacoesMira) {
    this.lig = lig;
    atual?.destruir();
    atual = this;
    this.painel = this.criarPainel();
    this.rotulo = document.createElement("div");
    this.rotulo.className = "mira-rotulo oculta";
    this.ponto = document.createElement("div");
    this.ponto.className = "mira-ponto oculta";
    this.ponto.setAttribute("aria-hidden", "true");
    document.body.append(this.rotulo, this.ponto);
    window.addEventListener("keydown", this.teclas, true);
    window.addEventListener("resize", this.redimensionou);
  }

  destruir(): void {
    this.limpar();
    this.painel.remove();
    this.rotulo.remove();
    this.ponto.remove();
    window.removeEventListener("keydown", this.teclas, true);
    window.removeEventListener("resize", this.redimensionou);
    if (atual === this) atual = null;
  }

  /** Id do item escolhido no modo tocar (a barra marca a carta). */
  escolhidoId(): number | null { return this.escolhidoItem?.id ?? null; }

  /** Item escolhido no modo tocar (tocar o card de um aliado passa ele). */
  escolhido(): Item | null { return this.escolhidoItem; }

  // ------------------------------------------------------------------ cartas da barra
  /** pointerdown numa carta: vira arraste se o ponteiro andar, toque/clique se soltar parado. */
  pegarCarta(ev: PointerEvent, el: HTMLElement, item: Item, aoSegurar?: () => void): void {
    if (ev.button !== 0) return;
    if (ev.pointerType === "mouse") ev.preventDefault();      // sem seleção de texto; o toque deixa a barra rolar
    const tipo = ev.pointerType === "touch" ? "touch" : ev.pointerType === "pen" ? "pen" : "mouse";
    const x0 = ev.clientX, y0 = ev.clientY, id = ev.pointerId;
    let segurou = false;
    const relogio = tipo === "mouse" || !aoSegurar ? 0
      : window.setTimeout(() => { segurou = true; aoSegurar(); }, SEGURAR_CARTA_MS);
    const fim = () => {
      clearTimeout(relogio);
      window.removeEventListener("pointermove", mover);
      window.removeEventListener("pointerup", soltar);
      window.removeEventListener("pointercancel", cancelar);
    };
    const mover = (e: PointerEvent) => {
      if (e.pointerId !== id) return;
      if (!this.arraste && Math.hypot(e.clientX - x0, e.clientY - y0) > LIMIAR_CARTA[tipo]) {
        clearTimeout(relogio);
        this.comecarArraste(item, el, tipo === "touch");
      }
      if (this.arraste) this.moverArraste(e.clientX, e.clientY);
    };
    const soltar = (e: PointerEvent) => {
      if (e.pointerId !== id) return;
      fim();
      if (this.arraste) { this.soltarArraste(e.clientX, e.clientY); return; }
      if (segurou) { bloquearDica(false); return; }            // segurou para ler a dica: não escolhe
      this.clicouCarta(item);
    };
    // o navegador tomou o gesto (a barra rolou na horizontal): nada acontece
    const cancelar = (e: PointerEvent) => { if (e.pointerId === id) { fim(); this.cancelarArraste(); } };
    window.addEventListener("pointermove", mover);
    window.addEventListener("pointerup", soltar);
    window.addEventListener("pointercancel", cancelar);
  }

  /** Carta que não pode ser usada agora: diz por quê (sem munição, fora da vez, sem ações). */
  recusarCarta(item: Item): void {
    som.tocar("erro");
    const m = this.lig.mochila();
    if (this.lig.podeJogar() && item.municao && m && !municaoEscolhida(item, m)) {
      this.lig.avisar(`${item.nome}: sem ${item.municao.toLowerCase()} na mochila.`);
      return;
    }
    this.lig.avisar(this.lig.motivoParado());
  }

  private clicouCarta(item: Item): void {
    if (!modoTocarAtivo()) return;                             // modo arrastar: o clique só mostra a dica
    if (this.escolhidoItem?.id === item.id) { this.limpar(); return; }
    this.escolher(item);
  }

  // ------------------------------------------------------------------ modo arrastar
  private comecarArraste(item: Item, el: HTMLElement, toque: boolean): void {
    this.limpar();
    bloquearDica(true);
    const fantasma = el.cloneNode(true) as HTMLElement;
    fantasma.classList.remove("levantada", "selecionada");
    fantasma.classList.add("mira-fantasma");
    fantasma.removeAttribute("data-item");
    document.body.appendChild(fantasma);
    el.classList.add("levantada");
    this.arraste = { item, el, fantasma, toque };
    this.ponto.classList.toggle("oculta", !toque);
    this.lig.cena()?.mostrarAlcance(item);
    this.lig.passe?.()?.destacar(true);
    som.tocar("carta");
  }

  /** Ponto de mira: no mouse é o cursor; no toque, acima do dedo. */
  private pontoDeMira(x: number, y: number): { x: number; y: number } {
    return this.arraste?.toque ? { x, y: y - DESLOCAMENTO_TOQUE_PX } : { x, y };
  }

  private moverArraste(x: number, y: number): void {
    const a = this.arraste;
    if (!a) return;
    const m = this.pontoDeMira(x, y);
    if (a.toque) {
      // o fantasma vai para o lado do dedo (o que tiver mais espaço), entre o dedo e o ponto de mira
      const lado = x > window.innerWidth - 110 ? -62 : 62;
      a.fantasma.style.left = `${x + lado}px`;
      a.fantasma.style.top = `${y - 44}px`;
      this.ponto.style.left = `${m.x}px`;
      this.ponto.style.top = `${m.y}px`;
    } else {
      // à direita e abaixo do cursor (de onde a carta veio): o alvo e os números sobre ele ficam livres
      a.fantasma.style.left = `${x + 84}px`;
      a.fantasma.style.top = `${y + 34}px`;
    }
    const t = this.lig.cena()?.tileDoCliente(m.x, m.y) ?? null;
    if (this.mirarPasse(a.item, x, y, t)) { this.mostrarRotuloPasse(m.x, m.y + (a.toque ? 24 : 20)); return; }
    if (!t) { this.mirarEm(null); this.mostrarRotulo(null, m.x, m.y); return; }
    this.mirarEm(t);
    this.mostrarRotulo(this.previa, m.x, m.y + (a.toque ? 24 : 20));
  }

  /** Arrastando sobre o card de um aliado colado (sempre) ou sobre ele no mapa quando a carta não
   *  acerta ninguém dali (sem ímã): vira passar. A Foice varrendo na direção do aliado, o Martelo ou
   *  a Bomba centrados no tile dele golpeiam; a poção que o cura, cura. Devolve true se o passe tomou conta. */
  private mirarPasse(item: Item, x: number, y: number, t: Pos | null): boolean {
    const passe = this.lig.passe?.();
    if (!passe) return false;
    const noCard = passe.sobreCard(x, y);
    let alvo = noCard ? passe.alvoEm(x, y, null) : null;
    if (!noCard && t) {
      const j = passe.alvoEm(x, y, t);
      const p = j ? this.exata(item, t) : null;
      if (j && !(p?.ok && p.atingidos.length > 0)) alvo = j;
    }
    this.recebe = alvo;
    passe.marcarAlvo(alvo);
    if (!alvo) return false;
    this.previa = null;
    this.lig.cena()?.desenharMira(null);
    return true;
  }

  private mostrarRotuloPasse(x: number, y: number): void {
    if (!this.recebe) return;
    this.rotulo.classList.remove("oculta");
    this.rotulo.textContent = `⇄ Passar para ${this.recebe.apelido}`;
    this.rotulo.dataset.ok = "passe";
    this.rotulo.style.left = `${x}px`;
    this.rotulo.style.top = `${y}px`;
  }

  private soltarArraste(x: number, y: number): void {
    const a = this.arraste;
    if (!a) return;
    const m = this.pontoDeMira(x, y);
    const t = this.lig.cena()?.tileDoCliente(m.x, m.y) ?? null;
    const recebe = this.recebe;
    const p = t && !recebe ? this.calcular(a.item, t) : null;
    this.cancelarArraste();
    if (recebe) { void this.lig.passe?.()?.passar(a.item, recebe); return; }
    if (!t || !p) return;                                      // soltou fora do mapa (na barra, no HUD): desiste
    if (p.ok) { this.lancar(a.item, p.alvo); return; }
    som.tocar("erro");
    this.lig.avisar(`${a.item.nome}: ${p.motivo ?? "não dá"}.`);
  }

  private cancelarArraste(): void {
    const a = this.arraste;
    if (!a) return;
    this.arraste = null;
    a.fantasma.remove();
    a.el.classList.remove("levantada");
    bloquearDica(false);
    this.ponto.classList.add("oculta");
    this.recebe = null;
    this.lig.passe?.()?.destacar(false);
    this.mostrarRotulo(null, 0, 0);
    this.lig.cena()?.mostrarAlcance(null);
    this.lig.cena()?.desenharMira(null);
    this.previa = null;
  }

  private mostrarRotulo(p: Previa | null, x: number, y: number): void {
    this.rotulo.classList.toggle("oculta", !p);
    if (!p) return;
    this.rotulo.textContent = p.ok ? maiuscula(p.resumo) : `✕ ${maiuscula(p.motivo ?? "não dá")}`;
    this.rotulo.dataset.ok = p.ok ? "sim" : "nao";
    this.rotulo.style.left = `${x}px`;
    this.rotulo.style.top = `${y}px`;
  }

  // ------------------------------------------------------------------ modo tocar
  /** Escolhe a carta: os alvos acendem e, se houver, a mira já começa no mais perto (ímã). */
  escolher(item: Item): void {
    if (!this.lig.podeJogar()) { this.recusarCarta(item); return; }
    this.limpar();
    this.escolhidoItem = item;
    this.marcarCarta();
    const cena = this.lig.cena();
    cena?.mostrarAlcance(item);
    this.lig.passe?.()?.destacar(true);
    som.tocar("carta");
    const eu = cena?.meu();
    const estado = cena?.estado;
    const alvos = eu && estado ? alvosValidos(item, [eu.x, eu.y], estado, this.contexto(), dentro) : [];
    if (alvos.length && eu) {
      alvos.sort((a, b) => Math.abs(a[0] - eu.x) + Math.abs(a[1] - eu.y) - (Math.abs(b[0] - eu.x) + Math.abs(b[1] - eu.y)));
      this.mirarEm(alvos[0]);
    }
    this.atualizarPainel();
  }

  /** Toque no mapa com uma carta escolhida: mira ali (ou lança, se tocou de novo no mesmo alvo). */
  tocarTile(t: Pos): boolean {
    const item = this.escolhidoItem;
    if (!item || this.arraste) return false;
    // tocou num aliado colado em que a carta não serve: é para PASSAR, não para o ímã levar a outro alvo
    if (this.mirarAliado(item, t)) { som.tocar("hover"); this.atualizarPainel(); return true; }
    const p = this.calcular(item, t);
    const mesmo = this.previa?.ok && p?.ok && this.previa.alvo[0] === p.alvo[0] && this.previa.alvo[1] === p.alvo[1];
    if (mesmo) { this.lancarEscolhido(); return true; }
    this.mirarEm(t);
    som.tocar("hover");
    this.atualizarPainel();
    return true;
  }

  /** Aliado colado no tile e a carta não serve NELE (sem ímã): a mira fica nele com o motivo e o
   *  painel oferece "Passar". */
  private mirarAliado(item: Item, t: Pos): boolean {
    const cena = this.lig.cena();
    const eu = cena?.meu();
    if (!cena?.estado || !eu || !this.lig.passe?.() || !aliadoEm(cena.estado, this.lig.eu, t)) return false;
    const exata = calcularPrevia(item, [eu.x, eu.y], t, cena.estado, this.contexto());
    if (exata.ok && exata.atingidos.length > 0) return false;      // golpeia/cura dali: é para lançar
    this.previa = exata;
    cena.desenharMira(exata);
    return true;
  }

  /** Mouse passando com uma carta escolhida (modo tocar no PC): a prévia segue o cursor. */
  pairarTile(t: Pos | null): boolean {
    if (!this.escolhidoItem || this.arraste) return false;
    if (t) { this.mirarEm(t); this.atualizarPainel(); }
    return true;
  }

  /** Estado novo (alguém andou, a vez acabou): refaz a prévia ou larga a carta. */
  estadoMudou(): void {
    const item = this.escolhidoItem;
    if (!item) return;
    const fresco = this.lig.mochila()?.itens.find((i) => i.id === item.id);
    if (!this.lig.podeJogar() || !fresco) { this.limpar(); return; }
    this.escolhidoItem = fresco;
    this.marcarCarta();
    this.lig.cena()?.mostrarAlcance(fresco);
    if (this.previa) this.mirarEm(this.previa.alvo);
    this.atualizarPainel();
  }

  /** Larga tudo: carta escolhida, arraste, retícula e painel. */
  limpar(): void {
    this.cancelarArraste();
    const tinha = this.escolhidoItem !== null;
    this.escolhidoItem = null;
    this.previa = null;
    this.marcarCarta();
    this.painel.classList.add("oculta");
    if (tinha) {
      this.lig.cena()?.mostrarAlcance(null);
      this.lig.cena()?.desenharMira(null);
      this.lig.passe?.()?.destacar(false);
    }
  }

  private lancarEscolhido(): void {
    const item = this.escolhidoItem, p = this.previa;
    if (!item) return;
    if (!p || !p.ok) { som.tocar("erro"); this.lig.avisar(p?.motivo ? `${item.nome}: ${p.motivo}.` : "Toque num alvo aceso."); return; }
    this.limpar();
    this.lancar(item, p.alvo);
  }

  /** Painel do modo tocar: passa a carta escolhida para o aliado mirado. */
  private passarEscolhido(): void {
    const item = this.escolhidoItem, p = this.previa;
    const j = p ? aliadoEm(this.lig.cena()?.estado, this.lig.eu, p.alvo) : undefined;
    if (!item || !j) return;
    this.limpar();
    void this.lig.passe?.()?.passar(item, j);
  }

  // ------------------------------------------------------------------ comum
  private contexto(): ContextoPrevia {
    return { eu: this.lig.eu, classes: this.lig.classes, mochila: this.lig.mochila(), mapa: this.lig.cena()?.mapaAtual() ?? null };
  }

  /** Prévia exata no tile (sem ímã) a partir do herói. */
  private exata(item: Item, t: Pos): Previa | null {
    const cena = this.lig.cena();
    const eu = cena?.meu();
    if (!cena?.estado || !eu) return null;
    return calcularPrevia(item, [eu.x, eu.y], t, cena.estado, this.contexto());
  }

  /** Valor real da carta para quem joga (nível, bônus da classe, munição, FORTE, amuleto): a barra mostra. */
  valorDe(item: Item): number {
    const estado = this.lig.cena()?.estado;
    const eu = estado?.jogadores.find((j) => j.id === this.lig.eu);
    const classe = this.lig.classes.find((c) => c.id === eu?.classe_id);
    return valorBase(item, classe, this.lig.mochila(), eu);
  }

  /** Prévia com ímã a partir do herói (null sem estado ou sem herói). */
  private calcular(item: Item, t: Pos): Previa | null {
    const cena = this.lig.cena();
    const eu = cena?.meu();
    if (!cena?.estado || !eu) return null;
    return imantar(item, [eu.x, eu.y], t, cena.estado, this.contexto(), IMA_RAIO);
  }

  private mirarEm(t: Pos | null): void {
    const item = this.arraste?.item ?? this.escolhidoItem;
    const p = item && t ? this.calcular(item, t) : null;
    const mudou = !!p?.ok && (!this.previa?.ok || this.previa.alvo[0] !== p.alvo[0] || this.previa.alvo[1] !== p.alvo[1]);
    this.previa = p;
    this.lig.cena()?.desenharMira(p);
    if (mudou && this.arraste) som.tocar("hover");           // o ímã "estala" ao grudar num alvo novo
  }

  private lancar(item: Item, alvo: Pos): void {
    som.tocar("carta");
    this.lig.lancar(item, alvo);
  }

  /** A carta escolhida fica marcada na barra (a barra se redesenha a cada estado: marca de novo). */
  private marcarCarta(): void {
    const id = this.escolhidoItem?.id ?? null;
    for (const el of document.querySelectorAll<HTMLElement>(".mc-slot[data-item]")) {
      el.classList.toggle("selecionada", id !== null && el.dataset.item === String(id));
    }
  }

  private criarPainel(): HTMLElement {
    const el = document.createElement("div");
    el.className = "mira-painel oculta";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-label", "Mira da carta");
    el.innerHTML = `<div class="mira-info"><b class="mira-nome"></b><span class="mira-resumo" aria-live="polite"></span></div>
      <div class="mira-botoes"><button type="button" class="fraco mira-cancelar">Cancelar</button>
      <button type="button" class="sec mira-passar oculta">⇄ Passar</button>
      <button type="button" class="mira-lancar">Lançar</button></div>`;
    el.querySelector<HTMLButtonElement>(".mira-cancelar")!.onclick = () => { som.tocar("clique"); this.limpar(); };
    el.querySelector<HTMLButtonElement>(".mira-lancar")!.onclick = () => this.lancarEscolhido();
    el.querySelector<HTMLButtonElement>(".mira-passar")!.onclick = () => this.passarEscolhido();
    this.lig.tela.appendChild(el);
    return el;
  }

  private atualizarPainel(): void {
    const item = this.escolhidoItem;
    if (!item) { this.painel.classList.add("oculta"); return; }
    const p = this.previa;
    this.painel.querySelector(".mira-nome")!.innerHTML = esc(item.nome);
    const resumo = this.painel.querySelector<HTMLElement>(".mira-resumo")!;
    resumo.textContent = !p ? "Toque num alvo aceso no mapa" : p.ok ? maiuscula(p.resumo) : `✕ ${maiuscula(p.motivo ?? "não dá")}`;
    resumo.dataset.ok = !p ? "" : p.ok ? "sim" : "nao";
    const lancar = this.painel.querySelector<HTMLButtonElement>(".mira-lancar")!;
    lancar.disabled = !p?.ok;
    // mirando um aliado colado: dá para passar a carta para ele (a poção que curaria também)
    const j = p ? aliadoEm(this.lig.cena()?.estado, this.lig.eu, p.alvo) : undefined;
    const passar = this.painel.querySelector<HTMLButtonElement>(".mira-passar")!;
    passar.classList.toggle("oculta", !j || !this.lig.passe?.());
    if (j) passar.textContent = `⇄ Passar para ${j.apelido}`;
    if (j && !p?.ok) resumo.textContent = `Toque em Passar para dar a ${j.apelido}`;
    if (j && !p?.ok) resumo.dataset.ok = "passe";
    this.painel.classList.remove("oculta");
    this.posicionarPainel();
  }

  /** O painel fica logo acima da barra de itens (que muda de altura no celular). */
  private posicionarPainel(): void {
    if (this.painel.classList.contains("oculta")) return;
    const barra = document.getElementById("hud-mao")?.getBoundingClientRect();
    const base = barra && barra.height > 0 ? window.innerHeight - barra.top + 10 : 120;
    this.painel.style.bottom = `${Math.round(base)}px`;
  }

  private tecla(e: KeyboardEvent): void {
    if (e.key !== "Escape" || (!this.arraste && !this.escolhidoItem)) return;
    e.preventDefault();
    e.stopPropagation();
    this.limpar();
  }
}
