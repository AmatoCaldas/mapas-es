import type { Item, Mochila, Pos } from "../tipos";
import { celulasEm, formaGirada, normalizarRotacao, rotacaoDe, rotacoesDistintas, type Formato, type Rotacao } from "./forma";

/** Regras de encaixe da mochila no cliente — só para a prévia (verde/vermelho) e o mock.
 *  Quem decide de verdade é o banco (RN19 célula ocupada, RN20 limites, RN22 pilha).
 *  Desde a v3 as peças são formas de Tetris (forma.ts) e giram em 4 direções. */

export type { Formato, Rotacao } from "./forma";
export interface Receita { carta_a: number; carta_b: number; resultado: number; }

/** Receitas do contrato (v2 §4 + v3 §5). Fallback se o catálogo do servidor não mandar as dele. */
export const RECEITAS_PADRAO: Receita[] = [
  { carta_a: 35, carta_b: 35, resultado: 37 },   // Erva Verde + Erva Verde → Mistura Verde
  { carta_a: 35, carta_b: 36, resultado: 38 },   // Erva Verde + Erva Vermelha → Mistura Vermelha
  { carta_a: 36, carta_b: 37, resultado: 38 },   // Mistura Verde + Erva Vermelha → Mistura Vermelha
  { carta_a: 24, carta_b: 40, resultado: 25 },   // Flecha + Pólvora → Flecha de Fogo
  { carta_a: 40, carta_b: 40, resultado: 39 },   // Pólvora + Pólvora → Bomba
  { carta_a: 24, carta_b: 66, resultado: 67 },   // Flecha + Veneno de Aranha → Flecha Venenosa
  { carta_a: 17, carta_b: 36, resultado: 42 },   // Poção de Vida + Erva Vermelha → Poção Grande
];

/** Largura × altura da caixa na rotação dada (aceita o `girado` boolean da v2). */
export function dimensoes(f: Formato, rotacao: Rotacao | boolean | number = 0): { largura: number; altura: number } {
  const g = formaGirada(f, rotacao);
  return { largura: g.largura, altura: g.altura };
}

/** Células [x, y] que o item ocupa com a caixa começando em (x, y). */
export function celulas(f: Formato, rotacao: Rotacao | boolean | number, x: number, y: number): Pos[] {
  return celulasEm(f, rotacao, x, y);
}

/** Células que um item já posicionado ocupa (forma + rotação + origem). */
export function celulasDoItem(it: Item): Pos[] {
  return it.x === null || it.y === null ? [] : celulasEm(it, rotacaoDe(it), it.x, it.y);
}

const chaveCel = (x: number, y: number) => `${x},${y}`;

/** Mapa célula → item, só dos itens com posição (ignora um id: o próprio item sendo arrastado). */
export function ocupacao(m: Mochila, ignorar: number | null = null): Map<string, Item> {
  const mapa = new Map<string, Item>();
  for (const it of m.itens) {
    if (it.id === ignorar) continue;
    for (const [cx, cy] of celulasDoItem(it)) mapa.set(chaveCel(cx, cy), it);
  }
  return mapa;
}

export function itemEm(m: Mochila, x: number, y: number, ignorar: number | null = null): Item | null {
  return ocupacao(m, ignorar).get(chaveCel(x, y)) ?? null;
}

export type SituacaoCelula = "livre" | "ocupada" | "fora";
export interface CelulaAvaliada { x: number; y: number; situacao: SituacaoCelula; }

/** Prévia célula a célula: cabe só se todas estiverem livres. */
export function avaliar(m: Mochila, f: Formato, rotacao: Rotacao | boolean | number, x: number, y: number,
  ignorar: number | null = null): { cabe: boolean; celulas: CelulaAvaliada[] } {
  const ocup = ocupacao(m, ignorar);
  const lista = celulasEm(f, rotacao, x, y).map(([cx, cy]): CelulaAvaliada => {
    const fora = cx < 0 || cy < 0 || cx >= m.largura || cy >= m.altura;
    return { x: cx, y: cy, situacao: fora ? "fora" : ocup.has(chaveCel(cx, cy)) ? "ocupada" : "livre" };
  });
  return { cabe: lista.every((c) => c.situacao === "livre"), celulas: lista };
}

export function cabe(m: Mochila, f: Formato, rotacao: Rotacao | boolean | number, x: number, y: number,
  ignorar: number | null = null): boolean {
  return avaliar(m, f, rotacao, x, y, ignorar).cabe;
}

export interface Lugar { x: number; y: number; rotacao: Rotacao; girado: boolean; }

/** Primeiro espaço livre (linha a linha), tentando as 4 rotações a partir da preferida (contrato v3 §2). */
export function primeiroEspaco(m: Mochila, f: Formato, preferida: Rotacao | boolean | number = 0): Lugar | null {
  for (const rotacao of rotacoesDistintas(f, preferida)) {
    const d = formaGirada(f, rotacao);
    for (let y = 0; y + d.altura <= m.altura; y++)
      for (let x = 0; x + d.largura <= m.largura; x++)
        if (cabe(m, f, rotacao, x, y)) return { x, y, rotacao, girado: rotacao % 2 === 1 };
  }
  return null;
}

/** Girar no lugar: tenta a próxima rotação na mesma origem e, se não couber, empurrinhos em volta
 *  (a peça "se ajeita" junto da parede ou de outra peça em vez de recusar de cara). */
export function girarNoLugar(m: Mochila, it: Item): Lugar | null {
  if (it.x === null || it.y === null) return null;
  const rotacao = normalizarRotacao(rotacaoDe(it) + 1);
  const antes = formaGirada(it, rotacaoDe(it)), depois = formaGirada(it, rotacao);
  // mantém o centro da peça no lugar: a caixa girada nasce centrada na antiga
  const cx = it.x + Math.floor((antes.largura - depois.largura) / 2);
  const cy = it.y + Math.floor((antes.altura - depois.altura) / 2);
  const alcance = Math.max(depois.largura, depois.altura);
  const tentativas: Pos[] = [];
  for (let dy = -alcance; dy <= alcance; dy++) for (let dx = -alcance; dx <= alcance; dx++) tentativas.push([dx, dy]);
  tentativas.sort((a, b) => Math.abs(a[0]) + Math.abs(a[1]) - (Math.abs(b[0]) + Math.abs(b[1])));
  for (const [dx, dy] of tentativas) {
    if (cabe(m, it, rotacao, cx + dx, cy + dy, it.id)) return { x: cx + dx, y: cy + dy, rotacao, girado: rotacao % 2 === 1 };
  }
  return null;
}

/** Quantas unidades de `origem` cabem na pilha `alvo` (0 = não empilha). */
export function espacoNaPilha(origem: Pick<Item, "carta_id" | "id">, alvo: Item): number {
  if (origem.id === alvo.id || origem.carta_id !== alvo.carta_id) return 0;
  return Math.max(0, alvo.empilha - alvo.quantidade);
}

export function receitaDe(receitas: Receita[], a: number, b: number): Receita | null {
  const [x, y] = a <= b ? [a, b] : [b, a];
  return receitas.find((r) => r.carta_a === x && r.carta_b === y) ?? null;
}

/** Munição da família na mochila (para armas à distância). */
export function municaoDisponivel(m: Mochila, familia: string | null): number {
  if (!familia) return 0;
  return m.itens.filter((i) => i.tipo_item === "MUNICAO" && i.municao === familia).reduce((s, i) => s + i.quantidade, 0);
}

/** Ao girar com a mão no item, a célula onde ele foi pego gira junto (90° horário). */
export function girarAncora(f: Formato, rotacaoAntes: Rotacao | boolean | number, ax: number, ay: number): { ax: number; ay: number } {
  const d = formaGirada(f, rotacaoAntes);
  return { ax: d.altura - 1 - ay, ay: ax };
}

/** Itens usáveis na barra da partida: armas primeiro, depois consumíveis, na ordem da grade. */
export function usaveis(m: Mochila): Item[] {
  const ordem = (i: Item) => (i.tipo_item === "ARMA" ? 0 : 1) * 1000 + (i.y ?? 0) * 20 + (i.x ?? 0);
  return m.itens.filter((i) => i.tipo_item === "ARMA" || i.tipo_item === "CONSUMIVEL").sort((a, b) => ordem(a) - ordem(b));
}
