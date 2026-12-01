import Phaser from "phaser";
import { som } from "../audio";
import { esc } from "../html";
import { centroTile } from "../iso";
import type { MsgPing, Pos, TipoPing } from "../tipos";
import type { CenaJogo } from "./cena";
import { ICONE } from "./recursos";

/** Pings: Alt+clique (ou botão do meio) num tile abre um menu radial VIR / ATACAR / PERIGO / LOOT;
 *  todos veem um marcador animado com ícone por ~4 s — e uma seta na borda se ele estiver fora da tela. */

export const PINGS: { tipo: TipoPing; rotulo: string; frase: string; cor: string; quadro: number; som: "turno" | "carta" | "alerta" | "moeda" }[] = [
  { tipo: "VIR", rotulo: "Vem aqui", frase: "vem aqui!", cor: "#4b9be0", quadro: ICONE.VIR, som: "turno" },
  { tipo: "ATACAR", rotulo: "Atacar", frase: "ataca aqui!", cor: "#e5566f", quadro: ICONE.ATACAR, som: "carta" },
  { tipo: "PERIGO", rotulo: "Perigo", frase: "perigo aqui!", cor: "#fad52f", quadro: ICONE.PERIGO, som: "alerta" },
  { tipo: "LOOT", rotulo: "Loot", frase: "loot aqui!", cor: "#3fd06c", quadro: ICONE.LOOT, som: "moeda" },
];
const DURACAO_MS = 4000;
const PROFUNDIDADE = 280;
const MARGEM_SETA = 28;

export function infoPing(tipo: TipoPing) {
  return PINGS.find((p) => p.tipo === tipo) ?? PINGS[0];
}

// ------------------------------------------------------------------ menu radial (DOM)
export class MenuPing {
  private el: HTMLElement;
  private tile: Pos | null = null;
  private teclas = (e: KeyboardEvent) => this.tecla(e);
  private fora = (e: PointerEvent) => { if (!this.el.contains(e.target as Node)) this.fechar(); };

  constructor(tela: HTMLElement, private escolher: (tile: Pos, tipo: TipoPing) => void) {
    this.el = document.createElement("div");
    this.el.className = "ping-menu oculta";
    this.el.setAttribute("role", "menu");
    this.el.setAttribute("aria-label", "Ping no mapa");
    this.el.innerHTML = `<span class="ping-centro" aria-hidden="true"></span>` + PINGS.map((p, i) =>
      `<button class="ping-opcao ping-${p.tipo.toLowerCase()}" role="menuitem" data-tipo="${p.tipo}" data-som="nenhum" style="--cor-ping:${p.cor}">
        <span class="ping-icone" style="--quadro:${p.quadro}"></span><span>${esc(p.rotulo)}</span><kbd>${i + 1}</kbd></button>`).join("");
    this.el.querySelectorAll<HTMLButtonElement>(".ping-opcao").forEach((b) => {
      b.onclick = () => this.confirmar(b.dataset.tipo as TipoPing);
    });
    tela.appendChild(this.el);
  }

  aberto(): boolean { return !this.el.classList.contains("oculta"); }

  abrir(tile: Pos, cx: number, cy: number): void {
    this.tile = tile;
    const meia = 70;
    this.el.style.left = `${Math.min(window.innerWidth - meia, Math.max(meia, cx))}px`;
    this.el.style.top = `${Math.min(window.innerHeight - meia, Math.max(meia, cy))}px`;
    this.el.classList.remove("oculta");
    som.tocar("hover");
    window.addEventListener("keydown", this.teclas, true);
    setTimeout(() => window.addEventListener("pointerdown", this.fora, true));
    this.el.querySelector<HTMLButtonElement>(".ping-opcao")?.focus({ preventScroll: true });
  }

  fechar(): void {
    this.el.classList.add("oculta");
    this.tile = null;
    window.removeEventListener("keydown", this.teclas, true);
    window.removeEventListener("pointerdown", this.fora, true);
  }

  private confirmar(tipo: TipoPing): void {
    const t = this.tile;
    this.fechar();
    if (t) this.escolher(t, tipo);
  }

  private tecla(e: KeyboardEvent): void {
    const n = Number(e.key);
    if (n >= 1 && n <= PINGS.length) { e.preventDefault(); e.stopPropagation(); this.confirmar(PINGS[n - 1].tipo); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); this.fechar(); }
  }

  destruir(): void {
    this.fechar();
    this.el.remove();
  }
}

// ------------------------------------------------------------------ marcadores no mundo (Phaser)
interface Marcador { partes: Phaser.GameObjects.GameObject[]; x: number; y: number; seta: HTMLElement; fim: number; }

export class MarcadoresPing {
  private ativos: Marcador[] = [];

  constructor(private cena: CenaJogo, private tela: HTMLElement) {}

  mostrar(m: MsgPing, apelido: string): void {
    const info = infoPing(m.ping);
    const c = centroTile(m.x, m.y);
    const corN = Number.parseInt(info.cor.slice(1), 16);
    const icone = this.cena.add.image(c.x, c.y - 22, "icones", info.quadro).setDepth(PROFUNDIDADE + 1).setScale(0.2);
    const nome = this.cena.add.text(c.x, c.y - 34, apelido, { fontFamily: "Trebuchet MS, sans-serif", fontSize: "7px", fontStyle: "bold",
      color: info.cor, stroke: "#1d1b2c", strokeThickness: 3 }).setOrigin(0.5).setDepth(PROFUNDIDADE + 1).setResolution(4);
    const base = this.cena.add.image(c.x, c.y, "contorno").setTint(corN).setDepth(m.x + m.y + 0.16);
    const aneis = this.cena.time.addEvent({ delay: 650, repeat: Math.floor(DURACAO_MS / 650) - 1, startAt: 640,
      callback: () => this.cena.fx.anel(c.x, c.y, corN, 20, PROFUNDIDADE) });
    this.cena.tweens.add({ targets: icone, scale: 1, duration: 260, ease: "Back.out" });
    this.cena.tweens.add({ targets: icone, y: c.y - 26, duration: 380, yoyo: true, repeat: -1, ease: "Sine.inOut", delay: 260 });
    const seta = document.createElement("div");
    seta.className = "ping-seta oculta";
    seta.style.setProperty("--cor-ping", info.cor);
    seta.innerHTML = `<span class="ping-icone" style="--quadro:${info.quadro}"></span>`;
    this.tela.appendChild(seta);
    const marcador: Marcador = { partes: [icone, nome, base], x: c.x, y: c.y - 20, seta, fim: performance.now() + DURACAO_MS };
    this.ativos.push(marcador);
    som.tocar(info.som);
    this.cena.time.delayedCall(DURACAO_MS, () => {
      aneis.remove();
      this.cena.tweens.add({ targets: [icone, nome, base], alpha: 0, duration: 300, onComplete: () => this.remover(marcador) });
    });
  }

  /** A cada quadro: marcador fora da tela vira uma seta presa na borda, apontando para ele. */
  atualizar(): void {
    for (const m of this.ativos) {
      const p = this.cena.telaDoMundo(m.x, m.y);
      m.seta.classList.toggle("oculta", p.visivel);
      if (p.visivel) continue;
      const cx = window.innerWidth / 2, cy = window.innerHeight / 2;
      const ang = Math.atan2(p.y - cy, p.x - cx);
      const x = Math.min(window.innerWidth - MARGEM_SETA, Math.max(MARGEM_SETA, p.x));
      const y = Math.min(window.innerHeight - MARGEM_SETA, Math.max(MARGEM_SETA, p.y));
      m.seta.style.transform = `translate(${x}px, ${y}px)`;
      m.seta.style.setProperty("--ang", `${ang}rad`);
    }
  }

  private remover(m: Marcador): void {
    for (const p of m.partes) p.destroy();
    m.seta.remove();
    this.ativos = this.ativos.filter((x) => x !== m);
  }

  limpar(): void {
    for (const m of [...this.ativos]) this.remover(m);
  }
}
