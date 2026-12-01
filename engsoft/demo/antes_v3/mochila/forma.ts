import type { Pos } from "../tipos";

/** Formas de Tetris da mochila (contrato v3 §2). Notação: linhas de cima para baixo separadas por "/",
 *  "#" = célula ocupada, "." = vazia, sempre na rotação 0. Girar 90° no sentido horário leva a célula
 *  (x, y) de uma caixa L×A para (A−1−y, x), numa caixa A×L. Peça pura: sem DOM, testável no Node. */

export type Rotacao = 0 | 1 | 2 | 3;

/** O que basta para saber a forma: a string da v3 ou, num servidor antigo, só o retângulo. */
export interface Formato { largura: number; altura: number; forma?: string | null; }

/** A forma já girada: células relativas à caixa e o tamanho da caixa. */
export interface FormaGirada { celulas: Pos[]; largura: number; altura: number; }

/** Lado exposto de uma célula (vizinho vazio), em unidades de célula: segmento de (x1, y1) a (x2, y2). */
export interface Borda { x1: number; y1: number; x2: number; y2: number; }

/** Aceita boolean (o `girado` da v2: true = 1) e qualquer inteiro (volta para 0–3). */
export function normalizarRotacao(r: number | boolean | null | undefined): Rotacao {
  if (typeof r === "boolean") return r ? 1 : 0;
  const n = Math.round(Number(r) || 0);
  return (((n % 4) + 4) % 4) as Rotacao;
}

/** Rotação de um item: `rotacao` da v3 ou, sem ela, o `girado` da v2. */
export function rotacaoDe(it: { girado?: boolean; rotacao?: number | null }): Rotacao {
  return it.rotacao === undefined || it.rotacao === null ? (it.girado ? 1 : 0) : normalizarRotacao(it.rotacao);
}

/** Lê a notação "#./##"; devolve null se estiver malformada (linhas de tamanhos diferentes, outro caractere, vazia). */
export function lerForma(forma: string): Pos[] | null {
  const linhas = forma.trim().split("/");
  const largura = linhas[0]?.length ?? 0;
  if (!largura || linhas.some((l) => l.length !== largura || /[^#.]/.test(l))) return null;
  const celulas: Pos[] = [];
  linhas.forEach((l, y) => [...l].forEach((c, x) => { if (c === "#") celulas.push([x, y]); }));
  return celulas.length ? celulas : null;
}

/** Forma na rotação 0. Sem `forma` (servidor v2) ou com forma inválida, é o retângulo largura×altura. */
export function formaBase(f: Formato): FormaGirada {
  const lidas = f.forma ? lerForma(f.forma) : null;
  if (lidas) {
    return { celulas: lidas, largura: Math.max(...lidas.map(([x]) => x)) + 1, altura: Math.max(...lidas.map(([, y]) => y)) + 1 };
  }
  const largura = Math.max(1, f.largura | 0), altura = Math.max(1, f.altura | 0);
  const celulas: Pos[] = [];
  for (let y = 0; y < altura; y++) for (let x = 0; x < largura; x++) celulas.push([x, y]);
  return { celulas, largura, altura };
}

const ordem = (a: Pos, b: Pos) => a[1] - b[1] || a[0] - b[0];

/** Um passo de 90° no sentido horário. */
export function girar90(f: FormaGirada): FormaGirada {
  return {
    celulas: f.celulas.map(([x, y]): Pos => [f.altura - 1 - y, x]).sort(ordem),
    largura: f.altura,
    altura: f.largura,
  };
}

const cache = new Map<string, FormaGirada>();

/** Forma na rotação pedida (memorizada: a grade pergunta isso a cada movimento do ponteiro). */
export function formaGirada(f: Formato, rotacao: number | boolean = 0): FormaGirada {
  const r = normalizarRotacao(rotacao);
  const chave = `${f.forma ?? ""}|${f.largura}x${f.altura}|${r}`;
  let g = cache.get(chave);
  if (!g) {
    g = formaBase(f);
    g = { ...g, celulas: [...g.celulas].sort(ordem) };
    for (let i = 0; i < r; i++) g = girar90(g);
    cache.set(chave, g);
  }
  return g;
}

/** Células absolutas [x, y] ocupadas com a caixa da forma girada começando em (x, y). */
export function celulasEm(f: Formato, rotacao: number | boolean, x: number, y: number): Pos[] {
  return formaGirada(f, rotacao).celulas.map(([cx, cy]): Pos => [x + cx, y + cy]);
}

/** Quantas células a forma ocupa. */
export function tamanhoForma(f: Formato): number { return formaBase(f).celulas.length; }

/** Mesma ocupação (células e caixa)? Formas simétricas repetem em rotações diferentes. */
export function assinatura(g: FormaGirada): string {
  return `${g.largura}x${g.altura}:${g.celulas.map(([x, y]) => `${x},${y}`).join(";")}`;
}

/** As rotações que mudam a ocupação, começando pela preferida (o encaixe automático tenta só estas). */
export function rotacoesDistintas(f: Formato, preferida: number | boolean = 0): Rotacao[] {
  const inicio = normalizarRotacao(preferida);
  const vistas = new Set<string>();
  const lista: Rotacao[] = [];
  for (let i = 0; i < 4; i++) {
    const r = ((inicio + i) % 4) as Rotacao;
    const a = assinatura(formaGirada(f, r));
    if (!vistas.has(a)) { vistas.add(a); lista.push(r); }
  }
  return lista;
}

/** Ponto de pega (em unidades de célula, contínuo) depois de girar a caixa L×A 90° no horário. */
export function girarPonto(ax: number, ay: number, alturaAntes: number): { ax: number; ay: number } {
  return { ax: alturaAntes - ay, ay: ax };
}

const chave = (x: number, y: number) => `${x},${y}`;

/** Lados expostos (vizinho vazio) de cada célula: o contorno da peça, em unidades de célula. */
export function bordas(g: FormaGirada): Borda[] {
  const tem = new Set(g.celulas.map(([x, y]) => chave(x, y)));
  const lista: Borda[] = [];
  for (const [x, y] of g.celulas) {
    if (!tem.has(chave(x, y - 1))) lista.push({ x1: x, y1: y, x2: x + 1, y2: y });
    if (!tem.has(chave(x + 1, y))) lista.push({ x1: x + 1, y1: y, x2: x + 1, y2: y + 1 });
    if (!tem.has(chave(x, y + 1))) lista.push({ x1: x, y1: y + 1, x2: x + 1, y2: y + 1 });
    if (!tem.has(chave(x - 1, y))) lista.push({ x1: x, y1: y, x2: x, y2: y + 1 });
  }
  return lista;
}

/** A célula mais perto do centro da peça (onde vão as iniciais do ícone provisório). */
export function celulaCentral(g: FormaGirada): Pos {
  const cx = g.celulas.reduce((s, [x]) => s + x, 0) / g.celulas.length;
  const cy = g.celulas.reduce((s, [, y]) => s + y, 0) / g.celulas.length;
  const dist = ([x, y]: Pos) => (x - cx + 0.001) ** 2 + (y - cy) ** 2;
  return g.celulas.reduce((m, c) => (dist(c) < dist(m) ? c : m));
}

/** Primeira célula (cima-esquerda) e última (baixo-direita): onde ficam os selos de risco e de quantidade. */
export function celulaInicial(g: FormaGirada): Pos {
  return g.celulas.reduce((m, c) => (c[0] + c[1] < m[0] + m[1] || (c[0] + c[1] === m[0] + m[1] && c[1] < m[1]) ? c : m));
}
export function celulaFinal(g: FormaGirada): Pos {
  return g.celulas.reduce((m, c) => (c[0] + c[1] > m[0] + m[1] || (c[0] + c[1] === m[0] + m[1] && c[1] > m[1]) ? c : m));
}

/** Contém a célula (x, y) da caixa? (para saber em que célula da peça o ponteiro está). */
export function temCelula(g: FormaGirada, x: number, y: number): boolean {
  return g.celulas.some(([cx, cy]) => cx === x && cy === y);
}
