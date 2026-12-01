/** Liga os sons sintetizados à interface sem que cada tela precise lembrar disso.
 *
 *  - Interface: passar o mouse/foco por um botão faz "hover"; clicar faz "clique"
 *    (ou o som de data-som="…"; data-som="nenhum" cala).
 *  - Partida: a cena e o HUD (jogo/animacoes.ts, jogo/hud.ts, jogo/fim.ts…) chamam som.tocar(...)
 *    direto, junto do que aparece na tela — golpe, cura, escudo, passo, baú, moeda, alerta do
 *    timer, vitória/derrota. A heurística antiga (deduzir o som do texto do log) saiu. */
import { som, type NomeSom } from "../audio";

const INTERATIVO = 'button:not(:disabled), [role="radio"]:not([aria-disabled="true"]), .som-hover';

export function ligarSonsDaInterface(): void {
  let ultimo: Element | null = null;
  document.addEventListener("mouseover", (ev) => {
    const el = (ev.target as Element).closest?.(INTERATIVO) ?? null;
    if (el && el !== ultimo) som.tocar("hover");
    ultimo = el;
  });
  document.addEventListener("focusin", (ev) => {
    const el = ev.target as HTMLElement;
    if (el.matches?.(":focus-visible") && el.matches(INTERATIVO) && el !== ultimo) som.tocar("hover");
    ultimo = el;
  });
  document.addEventListener("click", (ev) => {
    const el = (ev.target as Element).closest?.<HTMLElement>("button, [role='radio']");
    if (!el || el.matches(":disabled")) return;
    const pedido = el.dataset.som;
    if (pedido === "nenhum") return;
    som.tocar((pedido as NomeSom | undefined) ?? "clique");
  });
}

/** Mantida para o roteador (main.ts) não mudar: os sons da partida saem direto dos eventos. */
export function ligarSonsDaPartida(): void {
  /* nada a observar */
}
