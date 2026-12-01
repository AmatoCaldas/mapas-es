import Phaser from "phaser";
import { som } from "../audio";
import { esc } from "../html";
import { escolherQuantidade } from "../mochila/quantidade";
import { elIcone } from "../mochila/visual";
import type { Estado, Item, Jogador, Mochila, Pos } from "../tipos";
import type { CenaJogo } from "./cena";
import { aliadoEm, recebedores } from "./presenca";
import { texturaItem } from "./recursos";

/** PASSAR ITEM para um aliado colado em você (mochila.passar no servidor: 1 ação, precisa caber).
 *  Três jeitos, todos com toque:
 *   - arrastar a carta da barra até o aliado no mapa ou até o card dele no painel do grupo;
 *   - com a carta escolhida no modo tocar, tocar o card do aliado (ou "Passar" no painel da mira);
 *   - o botão ⇄ no card de quem está colado em você abre a lista da mochila (qualquer item).
 *  Pilha: pergunta quanto (componente de quantidade da mochila). Quem pode receber fica destacado
 *  no mapa (anel verde com ⇄) e no card. O servidor confere tudo de novo. */

export interface LigacoesPasse {
  eu: number;
  tela: HTMLElement;
  cena(): CenaJogo | null;
  estado(): Estado | undefined;
  mochila(): Mochila | null;
  /** Minha vez, de pé, com ação (passar gasta 1). */
  podeAgir(): boolean;
  motivoParado(): string;
  enviar(msg: object): void;
  avisar(texto: string, tipo?: "erro" | "info"): void;
  log(texto: string): void;
}

interface Pendente { item: Item; para: Jogador; quantidade: number; }

const COR_RECEBE = 0x8dffa9;
let atual: Passe | null = null;
/** O passe da partida em andamento (a mira e, se quiser, o painel da mochila usam). */
export function passeAtual(): Passe | null { return atual; }

export class Passe {
  private pendente: Pendente | null = null;
  private marcas: Phaser.GameObjects.GameObject[] = [];
  private seletor: HTMLElement | null = null;
  /** Diálogo "quanto passar?" aberto (o componente da mochila monta no body e escuta a janela). */
  private dialogoQtd: HTMLElement | null = null;
  private destruido = false;

  constructor(private lig: LigacoesPasse) {
    atual?.destruir();
    atual = this;
  }

  destruir(): void {
    this.destruido = true;
    this.destacar(false);
    this.fecharSeletor();
    this.cancelarQuantidade();
    if (atual === this) atual = null;
  }

  /** A partida acabou (ou o jogador saiu) com o "quanto passar?" aberto: cancela pelo próprio botão do
   *  diálogo, que tira o fundo do body e o keydown da janela (escolherQuantidade não devolve um handle). */
  private cancelarQuantidade(): void {
    const d = this.dialogoQtd;
    this.dialogoQtd = null;
    if (!d?.isConnected) return;
    const cancelar = d.querySelector<HTMLButtonElement>(".mc-dialogo-botoes button.fraco");
    if (cancelar) cancelar.click(); else d.remove();
  }

  /** Quem pode receber agora. */
  recebedores(): Jogador[] { return recebedores(this.lig.estado(), this.lig.eu); }

  /** Liga/desliga o destaque de quem pode receber (no mapa e nos cards). */
  destacar(ligado: boolean): void {
    for (const m of this.marcas) m.destroy();
    this.marcas = [];
    const ids = ligado ? new Set(this.recebedores().map((j) => j.id)) : new Set<number>();
    for (const el of document.querySelectorAll<HTMLElement>(".membro[data-jogador]")) {
      el.classList.toggle("recebe", ids.has(Number(el.dataset.jogador)));
      el.classList.remove("alvo-passe");
    }
    const cena = this.lig.cena();
    if (!cena || !ids.size) return;
    for (const id of ids) {
      const u = cena.un(`j${id}`);
      if (!u) continue;
      const g = cena.add.graphics().setDepth(u.s.depth - 0.004);
      g.lineStyle(3, 0x1d1b2c, 0.6).strokeEllipse(u.s.x, u.s.y - 1, 28, 13);
      g.lineStyle(1.5, COR_RECEBE, 1).strokeEllipse(u.s.x, u.s.y - 1, 28, 13);
      const t = cena.add.text(u.s.x, u.s.y - u.alturaCabeca() - 8, "⇄", { fontFamily: "Trebuchet MS, sans-serif", fontSize: "10px",
        fontStyle: "bold", color: "#8dffa9", stroke: "#1d1b2c", strokeThickness: 3 }).setOrigin(0.5, 1).setDepth(293).setResolution(4);
      cena.tweens.add({ targets: [g, t], alpha: 0.45, duration: 520, yoyo: true, repeat: -1, ease: "Sine.inOut" });
      this.marcas.push(g, t);
    }
  }

  /** Aliado sob o ponteiro: o card dele (coordenadas da janela) ou, no mapa, o tile `tile`. */
  alvoEm(clientX: number, clientY: number, tile: Pos | null): Jogador | null {
    const card = document.elementFromPoint(clientX, clientY)?.closest<HTMLElement>(".membro[data-jogador]");
    if (card) return this.recebedores().find((j) => j.id === Number(card.dataset.jogador)) ?? null;
    return tile ? aliadoEm(this.lig.estado(), this.lig.eu, tile) ?? null : null;
  }

  /** O card está sob o ponteiro? (aí soltar sempre passa, mesmo uma poção que curaria) */
  sobreCard(clientX: number, clientY: number): boolean {
    return !!document.elementFromPoint(clientX, clientY)?.closest(".membro[data-jogador]");
  }

  /** Realça o card de quem vai receber enquanto arrasta. */
  marcarAlvo(j: Jogador | null): void {
    for (const el of document.querySelectorAll<HTMLElement>(".membro[data-jogador]")) {
      el.classList.toggle("alvo-passe", j !== null && Number(el.dataset.jogador) === j.id);
    }
  }

  /** Passa `item` para `para`: confere a vez, pergunta a quantidade se for pilha e manda. */
  async passar(item: Item, para: Jogador): Promise<void> {
    if (!this.lig.podeAgir()) { som.tocar("erro"); this.lig.avisar(this.lig.motivoParado()); return; }
    if (!this.recebedores().some((j) => j.id === para.id)) {
      som.tocar("erro");
      this.lig.avisar(`${para.apelido} precisa estar colado em você para receber.`);
      return;
    }
    const antes = document.querySelectorAll(".mc-dialogo-fundo").length;
    const pergunta = escolherQuantidade({
      titulo: `Passar ${item.nome} para ${para.apelido}`, maximo: item.quantidade, item, rotuloOk: "Passar",
      texto: `Gasta 1 ação. Vai para a mochila de ${esc(para.apelido)} se couber.`,
      descrever: (n) => (n === item.quantidade ? "Passa a pilha toda" : `Fica com ${item.quantidade - n}`),
    });
    // o diálogo (se abriu) é o último fundo do body: guardado para fechar junto com a partida
    const fundos = document.querySelectorAll<HTMLElement>(".mc-dialogo-fundo");
    this.dialogoQtd = fundos.length > antes ? fundos[fundos.length - 1] : null;
    const quantidade = await pergunta;
    this.dialogoQtd = null;
    if (quantidade === null || this.destruido) return;          // cancelou, ou a partida acabou com ele aberto
    this.pendente = { item, para, quantidade };
    som.tocar("carta");
    this.lig.enviar(quantidade >= item.quantidade ? { acao: "passar", item: item.id, para: para.id }
      : { acao: "passar", item: item.id, para: para.id, quantidade });
  }

  /** Estado novo: se o passe pendente saiu da mochila, o item voa até o aliado e entra no registro. */
  estadoMudou(m: Mochila | null): void {
    const p = this.pendente;
    if (!p || !m) return;
    const agora = m.itens.find((i) => i.id === p.item.id)?.quantidade ?? 0;
    if (agora > p.item.quantidade - p.quantidade) return;      // ainda não refletiu (ou outro estado)
    this.pendente = null;
    const qtd = p.quantidade > 1 ? ` ×${p.quantidade}` : "";
    this.lig.log(`Você passou ${p.item.nome}${qtd} para ${p.para.apelido}.`);
    this.lig.avisar(`${p.item.nome}${qtd} foi para a mochila de ${p.para.apelido}.`, "info");
    this.voar(p);
  }

  /** O servidor recusou: o pendente cai (o toast do erro já explica). */
  erro(): void { this.pendente = null; }

  private voar(p: Pendente): void {
    const cena = this.lig.cena();
    const de = cena?.un(`j${this.lig.eu}`), para = cena?.un(`j${p.para.id}`);
    if (!cena || !de || !para) return;
    texturaItem(cena, p.item.icone, (tex) => {
      void cena.fx.saltar(tex, { x: de.s.x, y: de.s.y - 16 }, [para.x, para.y]).then((img) => {
        som.tocar("encaixar");
        cena.fx.anel(para.s.x, para.s.y, COR_RECEBE, 14);
        cena.tweens.add({ targets: img, alpha: 0, duration: 260, onComplete: () => img.destroy() });
      });
    });
  }

  // ------------------------------------------------------------------ lista da mochila (⇄ no card)
  /** Abre a lista de itens da mochila para escolher o que passar a `para`. */
  abrirSeletor(para: Jogador): void {
    if (!this.lig.podeAgir()) { som.tocar("erro"); this.lig.avisar(this.lig.motivoParado()); return; }
    const itens = (this.lig.mochila()?.itens ?? []).filter((i) => i.quantidade > 0);
    if (!itens.length) { this.lig.avisar("Sua mochila está vazia."); return; }
    this.fecharSeletor();
    const fundo = document.createElement("div");
    fundo.className = "passe-fundo";
    fundo.innerHTML = `<div class="passe-folha" role="dialog" aria-modal="true" aria-label="Passar item para ${esc(para.apelido)}">
      <header><h3>Passar para ${esc(para.apelido)}</h3><small>Gasta 1 ação · vai para a mochila de ${esc(para.apelido)} se couber</small></header>
      <div class="passe-lista"></div>
      <button type="button" class="fraco passe-cancelar">Cancelar</button></div>`;
    const lista = fundo.querySelector(".passe-lista")!;
    for (const it of itens) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = `passe-item r-${it.raridade}`;
      b.title = `${it.nome}${it.quantidade > 1 ? ` ×${it.quantidade}` : ""}`;
      const caixa = document.createElement("span");
      caixa.className = "passe-icone";
      caixa.appendChild(elIcone({ ...it, rotacao: 0, girado: false }, Math.floor(36 / Math.max(it.largura, it.altura, 1))));
      b.append(caixa);
      b.insertAdjacentHTML("beforeend", `<span class="passe-nome">${esc(it.nome)}</span>${it.quantidade > 1 ? `<span class="passe-qtd">×${it.quantidade}</span>` : ""}`
        + (it.em_risco ? '<span class="passe-risco" title="loot desta partida">em risco</span>' : ""));
      b.onclick = () => { this.fecharSeletor(); void this.passar(it, para); };
      lista.appendChild(b);
    }
    fundo.querySelector<HTMLButtonElement>(".passe-cancelar")!.onclick = () => this.fecharSeletor();
    fundo.addEventListener("pointerdown", (ev) => { if (ev.target === fundo) this.fecharSeletor(); });
    fundo.addEventListener("keydown", (ev) => { if (ev.key === "Escape") { ev.stopPropagation(); this.fecharSeletor(); } });
    this.lig.tela.appendChild(fundo);
    this.seletor = fundo;
    som.tocar("clique");
    fundo.querySelector<HTMLButtonElement>(".passe-item")?.focus({ preventScroll: true });
  }

  /** Item escolhido por fora (painel da mochila): um recebedor só = direto; vários = escolhe quem. */
  abrirPara(item: Item): void {
    const quem = this.recebedores();
    if (!quem.length) { som.tocar("erro"); this.lig.avisar("Ninguém do grupo está colado em você para receber."); return; }
    if (quem.length === 1) { void this.passar(item, quem[0]); return; }
    this.fecharSeletor();
    const fundo = document.createElement("div");
    fundo.className = "passe-fundo";
    fundo.innerHTML = `<div class="passe-folha" role="dialog" aria-modal="true" aria-label="Para quem?">
      <header><h3>Passar ${esc(item.nome)} para quem?</h3></header><div class="passe-lista"></div>
      <button type="button" class="fraco passe-cancelar">Cancelar</button></div>`;
    for (const j of quem) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "passe-item passe-quem";
      b.textContent = j.apelido;
      b.onclick = () => { this.fecharSeletor(); void this.passar(item, j); };
      fundo.querySelector(".passe-lista")!.appendChild(b);
    }
    fundo.querySelector<HTMLButtonElement>(".passe-cancelar")!.onclick = () => this.fecharSeletor();
    fundo.addEventListener("pointerdown", (ev) => { if (ev.target === fundo) this.fecharSeletor(); });
    this.lig.tela.appendChild(fundo);
    this.seletor = fundo;
  }

  private fecharSeletor(): void {
    this.seletor?.remove();
    this.seletor = null;
  }
}
