/** Ícones de interface do F2: ui/icones.png é uma faixa de 18 quadros 16×16 (ARQUITETURA_V2.md §7).
 *  Desenhados por CSS (background-position), sempre em múltiplos inteiros de 16 px para o pixel ficar nítido. */

export const ICONES = [
  "ouro", "xp", "nivel", "mochila", "bau", "perfil", "config", "som", "sem-som", "sair",
  "relogio", "ping-vir", "ping-atacar", "ping-perigo", "ping-loot", "espada", "escudo", "coracao",
] as const;
export type NomeIcone = (typeof ICONES)[number];

/** Posição do quadro na faixa (0–17). */
export const quadroIcone = (nome: NomeIcone): number => ICONES.indexOf(nome);

/** `<i>` com o ícone; `rotulo` vira texto para leitor de tela (sem ele, o ícone é decorativo). */
export function iconeHTML(nome: NomeIcone, tamanho: 16 | 32 | 48 = 16, rotulo = ""): string {
  const acessivel = rotulo ? `role="img" aria-label="${rotulo.replace(/"/g, "&quot;")}"` : 'aria-hidden="true"';
  return `<i class="icone-ui" ${acessivel} style="--t:${tamanho}px;--q:${quadroIcone(nome)}"></i>`;
}
