/** O que cada região guarda na Masmorra: nº de andares e o chefe do fim (ARQUITETURA_V2.md §5 e §6).
 *  O servidor (pacote M) é quem gera os andares; aqui é só a vitrine do lobby e do Como jogar. */

export interface RegiaoMasmorra { andares: number; chefe: string; sprite: string; truque: string; }

export const REGIOES_MASMORRA: Record<number, RegiaoMasmorra> = {
  1: { andares: 3, chefe: "Rei Goblin", sprite: "rei_goblin", truque: "invoca goblins e salta pela arena" },
  2: { andares: 4, chefe: "Matriarca do Lodo", sprite: "matriarca_lodo", truque: "divide-se e deixa poças de veneno" },
  3: { andares: 4, chefe: "Escorpião-Imperador", sprite: "escorpiao_imperador", truque: "investe em linha e se enterra" },
  4: { andares: 5, chefe: "Yeti Ancião", sprite: "yeti_anciao", truque: "pisão em cone que congela" },
};

export const andaresTexto = (n: number): string => `${n} ${n === 1 ? "andar" : "andares"}`;

/** Chefe parado (quadros 0–1 da folha 640×64 de assets/chefes). Decorativo: o nome vai no texto ao lado. */
export function chefeHTML(sprite: string, tamanho = 64): string {
  return `<span class="chefe-sprite" aria-hidden="true" style="--t:${tamanho}px;--sprite:url(/assets/chefes/${sprite}.png)"></span>`;
}
