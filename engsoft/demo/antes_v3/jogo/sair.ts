import { som } from "../audio";
import { esc } from "../html";
import type { Estado, Mochila } from "../tipos";
import { fraseDesistir, itensEmRisco } from "./presenca";

/** Painel do "Sair" na partida (v3): deixa claras as duas saídas, que agora têm consequências
 *  diferentes, e o "continuar" fica à mão.
 *  - IR AO MENU: a expedição segue sem você (passa a vez sozinho) e você VOLTA DIRETO para ela ao
 *    entrar no jogo (volta obrigatória). Se a partida acabar com você fora, conta abandono.
 *  - DESISTIR: sai agora; o loot em risco cai num saco no seu tile para o grupo; o que você trouxe
 *    fica com você; sem penalidade. Pede a confirmação num segundo toque.
 *  Celular: folha presa embaixo, botões de 48 px. Esc fecha. */

export interface AcoesSair {
  menu(): void;
  desistir(): void;
}

const ARMADO_MS = 5000;

export class PainelSair {
  private el: HTMLElement | null = null;
  private armado = 0;
  private relogio = 0;
  private readonly teclas = (e: KeyboardEvent) => {
    if (e.key !== "Escape" || !this.el) return;
    e.preventDefault();
    e.stopPropagation();
    this.fechar();
  };

  constructor(private tela: HTMLElement, private acoes: AcoesSair) {}

  get aberto(): boolean { return this.el !== null; }

  /** Abre com o estado atual: Desistir só aparece se você ainda está na expedição. */
  abrir(e: Estado | undefined, eu: number, mochila: Mochila | null): void {
    this.fechar();
    const meu = e?.jogadores.find((j) => j.id === eu);
    const emJogo = !!e && e.situacao === "EM_ANDAMENTO" && !!meu && (meu.resultado ?? "EM_JOGO") === "EM_JOGO";
    const fundo = document.createElement("div");
    fundo.className = "sair-fundo";
    fundo.innerHTML = `<div class="sair-folha" role="dialog" aria-modal="true" aria-labelledby="sair-titulo">
      <h3 id="sair-titulo">Sair da partida?</h3>
      <button type="button" class="sair-opcao sair-menu">
        <b>Ir ao menu</b>
        <span>${emJogo ? "A expedição segue sem você: você passa a vez sozinho e <em>volta direto para ela</em> ao entrar no jogo. "
          + "Se ela acabar com você fora, conta 1 abandono e o loot em risco se perde." : "Volta ao menu."}</span>
      </button>
      ${emJogo ? `<button type="button" class="sair-opcao sair-desistir">
        <b>⚑ Desistir da expedição</b><span>${esc(fraseDesistir(itensEmRisco(mochila)))}</span>
      </button>` : ""}
      <button type="button" class="sair-continuar">Continuar jogando</button>
    </div>`;
    fundo.addEventListener("pointerdown", (ev) => { if (ev.target === fundo) this.fechar(); });
    fundo.querySelector<HTMLButtonElement>(".sair-menu")!.onclick = () => { this.fechar(); this.acoes.menu(); };
    fundo.querySelector<HTMLButtonElement>(".sair-continuar")!.onclick = () => { som.tocar("clique"); this.fechar(); };
    const desistir = fundo.querySelector<HTMLButtonElement>(".sair-desistir");
    if (desistir) desistir.onclick = () => this.pedirDesistir(desistir);
    this.tela.appendChild(fundo);
    this.el = fundo;
    window.addEventListener("keydown", this.teclas, true);
    som.tocar("alerta");
    setTimeout(() => fundo.querySelector<HTMLButtonElement>(".sair-continuar")?.focus({ preventScroll: true }), 50);
  }

  /** 1º toque arma ("Confirmar: desistir agora"); o 2º, dentro de 5 s, manda. */
  private pedirDesistir(b: HTMLButtonElement): void {
    if (this.armado > performance.now()) {
      this.fechar();
      som.tocar("turno");
      this.acoes.desistir();
      return;
    }
    this.armado = performance.now() + ARMADO_MS;
    som.tocar("alerta");
    b.classList.add("confirmando");
    b.querySelector("b")!.textContent = "Toque de novo para desistir";
    clearTimeout(this.relogio);
    this.relogio = window.setTimeout(() => {
      b.classList.remove("confirmando");
      b.querySelector("b")!.textContent = "⚑ Desistir da expedição";
    }, ARMADO_MS);
  }

  fechar(): void {
    clearTimeout(this.relogio);
    this.armado = 0;
    window.removeEventListener("keydown", this.teclas, true);
    this.el?.remove();
    this.el = null;
  }
}
