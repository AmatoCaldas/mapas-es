import { esc } from "../html";
import type { Inimigo } from "../tipos";

/** Barra de vida do chefe no topo da tela: nome, fase (marcas em 66% e 33%), um rastro que
 *  mostra o dano recém-tomado e selos de "vulnerável" e "enterrado". */

const MARCAS = [66, 33];
const ANIMACAO_MS = 900;

export class BarraChefe {
  private el: HTMLElement;
  private vida: HTMLElement;
  private atraso: HTMLElement;
  private atual: { id: number; vida: number; fase: number } | null = null;

  constructor(tela: HTMLElement) {
    this.el = document.createElement("div");
    this.el.id = "hud-chefe";
    this.el.className = "oculta";
    this.el.setAttribute("role", "status");
    this.el.innerHTML = `<div class="chefe-topo"><span class="chefe-caveira" aria-hidden="true">☠</span><b class="chefe-nome"></b>
        <span class="chefe-fase"></span><span class="chefe-selo vulneravel">Vulnerável ×1,5</span><span class="chefe-selo enterrado">Enterrado</span></div>
      <div class="chefe-barra"><span class="chefe-atraso"></span><span class="chefe-vida"></span>
        ${MARCAS.map((m) => `<i style="left:${m}%"></i>`).join("")}</div>
      <div class="chefe-num"></div>`;
    this.vida = this.el.querySelector(".chefe-vida")!;
    this.atraso = this.el.querySelector(".chefe-atraso")!;
    tela.appendChild(this.el);
  }

  atualizar(chefe: Inimigo | undefined): void {
    if (!chefe) { this.el.classList.add("oculta"); this.atual = null; return; }
    const fase = chefe.fase ?? 1;
    const pct = Math.max(0, Math.min(100, (100 * chefe.vida) / Math.max(1, chefe.vida_maxima)));
    const antes = this.atual?.id === chefe.id ? this.atual : null;
    this.el.classList.remove("oculta");
    this.el.querySelector(".chefe-nome")!.innerHTML = esc(chefe.nome);
    this.el.querySelector(".chefe-fase")!.textContent = `Fase ${fase}/3`;
    this.el.querySelector(".chefe-num")!.textContent = `${chefe.vida} / ${chefe.vida_maxima}`;
    this.el.classList.toggle("vulneravel", (chefe.vulneravel ?? 0) > 0);
    this.el.classList.toggle("enterrado", !!chefe.enterrado);
    this.el.classList.toggle("telegrafando", !!chefe.telegrafia);
    this.vida.style.width = `${pct}%`;
    // o rastro claro fica onde estava e desce devagar: dá para ver o tamanho do golpe
    window.setTimeout(() => { this.atraso.style.width = `${pct}%`; }, antes ? 350 : 0);
    if (antes && chefe.vida < antes.vida) this.pulsar("ferido");
    if (antes && fase > antes.fase) this.pulsar("fase-nova");
    this.atual = { id: chefe.id, vida: chefe.vida, fase };
  }

  private pulsar(classe: string): void {
    this.el.classList.remove(classe);
    void this.el.offsetWidth;          // reinicia a animação CSS
    this.el.classList.add(classe);
    window.setTimeout(() => this.el.classList.remove(classe), ANIMACAO_MS);
  }

  /** Até onde (px da janela, de cima) a barra cobre o mapa; 0 se escondida. A câmera centra abaixo disso. */
  baseNaTela(): number {
    if (this.el.classList.contains("oculta")) return 0;
    return Math.max(0, Math.round(this.el.getBoundingClientRect().bottom));
  }

  destruir(): void {
    this.el.remove();
  }
}
