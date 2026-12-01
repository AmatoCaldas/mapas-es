import type { Pos } from "./tipos";

// Grade isométrica do Tiny Tactics: losango de topo 32×16; nas placas baixas o centro do
// topo fica 16 px abaixo da origem do quadro.
export const MEIA_L = 16;
export const MEIA_A = 8;
export const TOPO = 16;
/** Tamanho do mapa clássico. A masmorra usa 16×16: o tamanho atual vem de definirDimensoes(). */
export const TAMANHO = 32;

let largura = TAMANHO;
let altura = TAMANHO;

/** O mapa mudou de tamanho (andar novo da masmorra, ou partida clássica). */
export function definirDimensoes(l: number, a: number): void {
  largura = Math.max(1, Math.floor(l));
  altura = Math.max(1, Math.floor(a));
}
export function dimensoes(): { largura: number; altura: number } {
  return { largura, altura };
}
export function dentro(p: Pos): boolean {
  return p[0] >= 0 && p[1] >= 0 && p[0] < largura && p[1] < altura;
}

export function origemTile(x: number, y: number) {
  return { x: (x - y) * MEIA_L, y: (x + y) * MEIA_A };
}
export function centroTile(x: number, y: number) {
  const o = origemTile(x, y);
  return { x: o.x, y: o.y + TOPO };
}
/** Centro de um bloco tam×tam cujo canto superior esquerdo é (x, y) — chefes 2×2. */
export function centroBloco(x: number, y: number, tam = 1) {
  const a = centroTile(x, y), b = centroTile(x + tam - 1, y + tam - 1);
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
}
export function tileDoPonto(wx: number, wy: number): Pos | null {
  const a = wx / MEIA_L, b = (wy - TOPO) / MEIA_A;
  const p: Pos = [Math.round((a + b) / 2), Math.round((b - a) / 2)];
  return dentro(p) ? p : null;
}
export const chave = (p: Pos) => `${p[0]},${p[1]}`;
export const distancia = (a: Pos, b: Pos) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]);

/** Tiles alcançáveis a pé (BFS) com até `limite` passos — espelha o cálculo do servidor. */
export function alcancaveis(origem: Pos, limite: number, livre: (p: Pos) => boolean): Map<string, number> {
  const custo = new Map<string, number>([[chave(origem), 0]]);
  const fila: Pos[] = [origem];
  while (fila.length) {
    const atual = fila.shift()!;
    const c = custo.get(chave(atual))!;
    if (c >= limite) continue;
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const p: Pos = [atual[0] + dx, atual[1] + dy];
      if (!dentro(p) || custo.has(chave(p)) || !livre(p)) continue;
      custo.set(chave(p), c + 1);
      fila.push(p);
    }
  }
  custo.delete(chave(origem));
  return custo;
}
