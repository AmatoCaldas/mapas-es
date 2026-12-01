import { som } from "../../audio";
import { esc } from "../../html";
import type { Classe, Estado, Jogador, Pos } from "../../tipos";
import { NOME_COR, corGrupo, olhos, rivais } from "./regras";

/** Marcador lateral discreto com os jogadores de OUTROS grupos que estão à vista agora:
 *  cor e número do grupo, apelido, vida e a distância até o seu grupo. Clique leva a câmera até
 *  ele. Quem aparece perto (≤ 3 tiles) dá um aviso único. */

const PERTO = 3;
/** Vida em % (vida_max chega com o pacote Z; até lá, 100). */
const pctVida = (j: Jogador & { vida_max?: number }) => Math.max(0, Math.min(100, Math.round((100 * j.vida) / (j.vida_max || 100))));

export class MarcadorRivais {
  private el: HTMLElement;
  private lista: HTMLElement;
  private vistos = new Set<number>();

  constructor(tela: HTMLElement, private classes: Classe[], private focar: (p: Pos) => void,
    private avisar: (texto: string) => void, private log: (texto: string) => void) {
    this.el = document.createElement("aside");
    this.el.id = "hud-rivais";
    this.el.className = "oculta";
    this.el.setAttribute("aria-label", "Jogadores de outros grupos à vista");
    this.el.innerHTML = `<h3><span aria-hidden="true">⚔</span> À vista</h3><ul></ul>`;
    this.lista = this.el.querySelector("ul")!;
    this.lista.addEventListener("click", (ev) => {
      const b = (ev.target as HTMLElement).closest<HTMLElement>("[data-x]");
      if (b) this.focar([Number(b.dataset.x), Number(b.dataset.y)]);
    });
    tela.appendChild(this.el);
  }

  atualizar(e: Estado): void {
    const lista = rivais(e);
    const meus = olhos(e);
    const dist = (j: Jogador) => meus.length ? Math.min(...meus.map((o) => Math.abs(o[0] - j.x) + Math.abs(o[1] - j.y))) : Infinity;
    const ordenados = [...lista].sort((a, b) => dist(a) - dist(b));
    this.el.classList.toggle("oculta", ordenados.length === 0);
    const focado = document.activeElement instanceof HTMLElement && this.lista.contains(document.activeElement)
      ? document.activeElement.dataset.id : undefined;
    this.lista.innerHTML = ordenados.map((j) => this.linha(j, dist(j))).join("");
    if (focado) this.lista.querySelector<HTMLElement>(`[data-id="${focado}"]`)?.focus({ preventScroll: true });
    this.avisarNovos(ordenados, dist);
  }

  private linha(j: Jogador, d: number): string {
    const classe = this.classes.find((c) => c.id === j.classe_id)?.nome ?? j.classe ?? "";
    const novo = !this.vistos.has(j.id);
    return `<li><button type="button" class="rival ${novo ? "novo" : ""} ${d <= PERTO ? "perto" : ""}" data-id="${j.id}" data-x="${j.x}" data-y="${j.y}"
        style="--cor-grupo:${corGrupo(j.grupo)}" title="Grupo ${esc(NOME_COR[j.grupo ?? 0] ?? String(j.grupo ?? "?"))} · clique para ver">
      <span class="rival-grupo">${j.grupo ?? "?"}</span>
      <span class="rival-nome"><b>${esc(j.apelido)}</b><small>${esc(classe)}${Number.isFinite(d) ? ` · a ${d}` : ""}</small>
        <span class="rival-vida"><span style="width:${pctVida(j)}%"></span></span></span></button></li>`;
  }

  private avisarNovos(lista: Jogador[], dist: (j: Jogador) => number): void {
    const agora = new Set(lista.map((j) => j.id));
    for (const j of lista) {
      if (this.vistos.has(j.id)) continue;
      const cor = NOME_COR[j.grupo ?? 0] ?? `grupo ${j.grupo}`;
      this.log(`⚔ ${j.apelido} (${cor}) apareceu na sua visão.`);
      if (dist(j) <= PERTO) { this.avisar(`⚔ ${j.apelido} (${cor}) está perto!`); som.tocar("alerta"); }
    }
    this.vistos = agora;          // quem saiu da visão volta a avisar quando reaparecer
  }

  destruir(): void {
    this.el.remove();
  }
}
