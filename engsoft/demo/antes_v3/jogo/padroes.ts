/** Padrões de golpe (v3) — espelho EXATO de servidor/motor/padroes.py, para a prévia da mira.
 *
 *  O servidor é a fonte de verdade; este arquivo existe para a prévia nunca discordar dele. Os dois
 *  passam os mesmos casos de servidor/testes/vetores_padroes.json (padroes.teste.mjs aqui e
 *  test_padroes.py lá). Mudou um lado? Mude o outro e regenere os vetores.
 *
 *  Convenções: O = herói, T = tile escolhido, d = eixo dominante de O→T (empate: eixo x); Manhattan;
 *  linhas por Bresenham; fator em porcentagem inteira (100 = ×1,0). Para montar o `Mapa` a partir da
 *  partida: `bloqueia` = Pedra (6), Parede (8) e obstáculos temporários; `intransitavel` = terreno não
 *  transitável (Água…) + tiles dos inimigos mortos (o corpo continua no tile). Puro, sem DOM. */
import type { Padrao, PadraoParams, Pos } from "../tipos";

export const INIMIGO = "INIMIGO";
export const ALIADO = "ALIADO";
export const IMPACTO = 2;
export const FATORES_RICOCHETE = [100, 60, 40] as const;
const SEMENTE_ZERO = 0x9e3779b9;

export type TipoUnidade = "INIMIGO" | "JOGADOR";
export type Lado = "INIMIGO" | "ALIADO";
export type CategoriaGolpe = "ATAQUE" | "DEFESA" | "SUPORTE";

/** Quem ocupa o mapa. `lado` é relativo a quem golpeia; `fixo` (chefe 2×2) não é empurrado;
 *  `caido` (jogador com vida 0) não é alvo de ataque nem segura projétil. */
export interface Unidade {
  tipo: TipoUnidade; id: number; x: number; y: number; lado: Lado;
  tamanho?: number; fixo?: boolean; caido?: boolean;
}
export interface Mapa { largura: number; altura: number; bloqueia?: Pos[]; intransitavel?: Pos[]; }
/** `flanco` (Adaga: 1.5) multiplica o fator se o alvo tem outro aliado colado nele. */
export interface ParamsGolpe extends PadraoParams { flanco?: number; }
export interface Golpe {
  padrao: Padrao | string; origem: Pos; alvo: Pos; categoria?: CategoriaGolpe | string;
  alcance?: number; params?: ParamsGolpe; semente?: number;
}
export interface Atingido { tipo: TipoUnidade; id: number; x: number; y: number; fator: number; }
export interface Movimento { tipo: TipoUnidade; id: number; de: Pos; para: Pos; impacto: number; }
export interface Resultado {
  tiles: Pos[]; atingidos: Atingido[]; movimentos: Movimento[];
  /** Onde o golpe parou sem acertar: pedra, aliado no caminho, PONTO ocupado. */
  bloqueio: Pos | null;
  direcao: Pos | null;
}

// ------------------------------------------------------------------ geometria básica
const chaveTile = (p: Pos): string => `${p[0]},${p[1]}`;
const chaveUnidade = (u: Unidade): string => `${u.tipo}:${u.id}`;
const tamanho = (u: Unidade): number => u.tamanho ?? 1;
const mesmo = (a: Pos, b: Pos): boolean => a[0] === b[0] && a[1] === b[1];

export const distancia = (a: Pos, b: Pos): number => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]);

/** Passo unitário no eixo dominante de origem→alvo (empate: eixo x); null se coincidem. */
export function direcao(origem: Pos, alvo: Pos): Pos | null {
  const dx = alvo[0] - origem[0], dy = alvo[1] - origem[1];
  if (dx === 0 && dy === 0) return null;
  return Math.abs(dx) >= Math.abs(dy) ? [Math.sign(dx), 0] : [0, Math.sign(dy)];
}

const perpendicular = (d: Pos): Pos => [-d[1] || 0, d[0]];
const soma = (p: Pos, d: Pos, k = 1): Pos => [p[0] + d[0] * k, p[1] + d[1] * k];

/** Tiles da linha de a até b, inclusive os dois (passos diagonais permitidos). */
export function bresenham(a: Pos, b: Pos): Pos[] {
  let [x, y] = a;
  const dx = Math.abs(b[0] - x), dy = -Math.abs(b[1] - y);
  const sx = x < b[0] ? 1 : -1, sy = y < b[1] ? 1 : -1;
  let erro = dx + dy;
  const linha: Pos[] = [[x, y]];
  while (x !== b[0] || y !== b[1]) {
    const e2 = 2 * erro;
    if (e2 >= dy) { erro += dy; x += sx; }
    if (e2 <= dx) { erro += dx; y += sy; }
    linha.push([x, y]);
  }
  return linha;
}

export function corpo(u: Unidade): Pos[] {
  const t = tamanho(u), tiles: Pos[] = [];
  for (let j = 0; j < t; j++) for (let i = 0; i < t; i++) tiles.push([u.x + i, u.y + j]);
  return tiles;
}

export function distanciaCorpos(a: Unidade, b: Unidade): number {
  let menor = Infinity;
  for (const p of corpo(a)) for (const q of corpo(b)) menor = Math.min(menor, distancia(p, q));
  return menor;
}

export function xorshift32(estado: number): number {
  let x = estado >>> 0;
  x ^= x << 13; x >>>= 0;
  x ^= x >>> 17; x >>>= 0;
  x ^= x << 5; x >>>= 0;
  return x;
}

/** Semente da CHUVA: a mesma jogada (partida, rodada, quem, onde) sorteia os mesmos tiles do servidor. */
export const sementeJogada = (partida: number, rodada: number, jogador: number, alvo: Pos): number =>
  (partida * 1000003 + rodada * 7919 + jogador * 101 + alvo[0] * 32 + alvo[1]) >>> 0;

/** Valor de um alvo: base × fator arredondado para cima no meio (a mesma conta do servidor e do banco). */
export const valorComFator = (base: number, fator: number): number =>
  Math.floor((base * Math.round(fator * 100) + 50) / 100);

// ------------------------------------------------------------------ mapa
class MapaGolpe {
  readonly largura: number; readonly altura: number;
  private readonly bloqueia: Set<string>; private readonly intransitavel: Set<string>;
  constructor(m: Mapa) {
    this.largura = m.largura; this.altura = m.altura;
    this.bloqueia = new Set((m.bloqueia ?? []).map(chaveTile));
    this.intransitavel = new Set((m.intransitavel ?? []).map(chaveTile));
  }
  dentro(p: Pos): boolean { return p[0] >= 0 && p[0] < this.largura && p[1] >= 0 && p[1] < this.altura; }
  paraProjetil(p: Pos): boolean { return !this.dentro(p) || this.bloqueia.has(chaveTile(p)); }
  pisavel(p: Pos): boolean {
    return this.dentro(p) && !this.bloqueia.has(chaveTile(p)) && !this.intransitavel.has(chaveTile(p));
  }
}

export function losango(centro: Pos, raio: number, mapa: { dentro(p: Pos): boolean }): Pos[] {
  const tiles: Pos[] = [];
  for (let y = centro[1] - raio; y <= centro[1] + raio; y++) {
    for (let x = centro[0] - raio; x <= centro[0] + raio; x++) {
      if (Math.abs(x - centro[0]) + Math.abs(y - centro[1]) <= raio && mapa.dentro([x, y])) tiles.push([x, y]);
    }
  }
  return tiles;
}

// ------------------------------------------------------------------ cena
type Acerto = [Unidade, Pos, number];                       // unidade, tile do acerto, fator %
type Geometria = [Pos[], Acerto[], Pos | null];

class Cena {
  readonly porTile = new Map<string, Unidade[]>();
  readonly d: Pos | null;
  readonly golpe: Golpe; readonly mapa: MapaGolpe; readonly unidades: Unidade[];
  // sem "parameter properties": o node --experimental-strip-types (npm run testar) não as aceita
  constructor(golpe: Golpe, mapa: MapaGolpe, unidades: Unidade[]) {
    this.golpe = golpe; this.mapa = mapa; this.unidades = unidades;
    for (const u of unidades) {
      for (const p of corpo(u)) {
        const k = chaveTile(p);
        const lista = this.porTile.get(k);
        if (lista) lista.push(u); else this.porTile.set(k, [u]);
      }
    }
    this.d = direcao(golpe.origem, golpe.alvo);
  }
  param(nome: keyof ParamsGolpe, padrao = 0): number {
    const v = this.golpe.params?.[nome];
    return Math.trunc(Number(v ?? padrao) || 0);
  }
  em(p: Pos): Unidade[] { return this.porTile.get(chaveTile(p)) ?? []; }
  valido(u: Unidade): boolean {
    if (this.golpe.padrao === "DOMO" || (this.golpe.categoria ?? "ATAQUE") !== "ATAQUE") return u.lado === ALIADO;
    return u.lado === INIMIGO && !u.caido;
  }
}

function nosTiles(c: Cena, tiles: Pos[]): Acerto[] {
  const acertos: Acerto[] = [], vistos = new Set<string>();
  for (const p of tiles) {
    for (const u of c.em(p)) {
      if (c.valido(u) && !vistos.has(chaveUnidade(u))) { vistos.add(chaveUnidade(u)); acertos.push([u, p, 100]); }
    }
  }
  return acertos;
}

const area = (c: Cena, tiles: Pos[]): Geometria => [tiles, nosTiles(c, tiles), null];

function voo(c: Cena, caminho: Pos[], perfura: boolean): Geometria {
  const tiles: Pos[] = [], acertos: Acerto[] = [], vistos = new Set<string>();
  for (const p of caminho) {
    if (c.mapa.paraProjetil(p)) return [tiles, acertos, p];
    tiles.push(p);
    for (const u of c.em(p)) {
      if (u.caido) continue;
      if (c.valido(u)) {
        if (!vistos.has(chaveUnidade(u))) { vistos.add(chaveUnidade(u)); acertos.push([u, p, 100]); }
        if (!perfura) return [tiles, acertos, null];
      } else if (!perfura) {
        return [tiles, acertos, p];
      }
    }
  }
  return [tiles, acertos, null];
}

function compararChaves(a: (number | string)[], b: (number | string)[]): number {
  for (let i = 0; i < a.length; i++) {
    if (a[i] < b[i]) return -1;
    if (a[i] > b[i]) return 1;
  }
  return 0;
}

function maisPerto(c: Cena, de: Unidade, atingidos: Set<string>, alcance: number): Unidade | null {
  let melhor: Unidade | null = null, chaveMelhor: (number | string)[] = [];
  for (const u of c.unidades) {
    if (!c.valido(u) || u.caido || atingidos.has(chaveUnidade(u))) continue;
    const dist = distanciaCorpos(de, u);
    if (dist > alcance) continue;
    const chave = [dist, u.y, u.x, u.tipo, u.id];
    if (melhor === null || compararChaves(chave, chaveMelhor) < 0) { melhor = u; chaveMelhor = chave; }
  }
  return melhor;
}

function saltar(c: Cena, tiles: Pos[], acertos: Acerto[]): void {
  let atual = acertos[0][0];
  for (let k = 1; k <= c.param("saltos"); k++) {
    const prox = maisPerto(c, atual, new Set(acertos.map((a) => chaveUnidade(a[0]))), c.param("distancia"));
    if (prox === null) return;
    acertos.push([prox, [prox.x, prox.y], FATORES_RICOCHETE[Math.min(k, FATORES_RICOCHETE.length - 1)]]);
    tiles.push([prox.x, prox.y]);
    atual = prox;
  }
}

// ------------------------------------------------------------------ um padrão por função
function unico(c: Cena): Geometria {
  return area(c, c.mapa.dentro(c.golpe.alvo) ? [c.golpe.alvo] : []);
}

function varredura(c: Cena): Geometria {
  if (c.d === null) return [[], [], null];
  const centro = soma(c.golpe.origem, c.d), lado = perpendicular(c.d);
  const meia = Math.floor((c.param("largura", 3) - 1) / 2), tiles: Pos[] = [];
  for (let j = -meia; j <= meia; j++) {
    const p = soma(centro, lado, j);
    if (c.mapa.dentro(p)) tiles.push(p);
  }
  return area(c, tiles);
}

function estocada(c: Cena): Geometria {
  if (c.d === null) return [[], [], null];
  const tiles: Pos[] = [];
  for (let i = 1; i <= c.param("comprimento", 1); i++) {
    const p = soma(c.golpe.origem, c.d, i);
    if (c.mapa.paraProjetil(p)) return [tiles, nosTiles(c, tiles), p];
    tiles.push(p);
  }
  return area(c, tiles);
}

function giro(c: Cena): Geometria {
  const [ox, oy] = c.golpe.origem, tiles: Pos[] = [];
  for (const dy of [-1, 0, 1]) {
    for (const dx of [-1, 0, 1]) {
      if ((dx !== 0 || dy !== 0) && c.mapa.dentro([ox + dx, oy + dy])) tiles.push([ox + dx, oy + dy]);
    }
  }
  return area(c, tiles);
}

function cruz(c: Cena): Geometria {
  const [tx, ty] = c.golpe.alvo;
  const tiles = ([[tx, ty], [tx, ty - 1], [tx - 1, ty], [tx + 1, ty], [tx, ty + 1]] as Pos[])
    .filter((p) => c.mapa.dentro(p));
  return area(c, tiles);
}

const projetil = (c: Cena): Geometria => voo(c, bresenham(c.golpe.origem, c.golpe.alvo).slice(1), false);

function perfurante(c: Cena): Geometria {
  const o = c.golpe.origem, t = c.golpe.alvo, alcance = c.golpe.alcance ?? 1;
  if (c.d === null || alcance <= 0) return [[], [], null];
  const fim: Pos = [o[0] + (t[0] - o[0]) * alcance, o[1] + (t[1] - o[1]) * alcance];
  const caminho: Pos[] = [];
  for (const p of bresenham(o, fim).slice(1)) {
    if (distancia(o, p) > alcance) break;
    caminho.push(p);
  }
  return voo(c, caminho, true);
}

function ricochete(c: Cena): Geometria {
  const [tiles, acertos, bloqueio] = projetil(c);
  if (acertos.length) saltar(c, tiles, acertos);
  return [tiles, acertos, bloqueio];
}

function corrente(c: Cena): Geometria {
  const t = c.golpe.alvo;
  if (!c.mapa.dentro(t)) return [[], [], null];
  const tiles: Pos[] = [t];
  const primeiro = c.em(t).find((u) => c.valido(u));
  if (!primeiro) return [tiles, [], null];
  const acertos: Acerto[] = [[primeiro, t, 100]];
  saltar(c, tiles, acertos);
  return [tiles, acertos, null];
}

function cone(c: Cena): Geometria {
  if (c.d === null) return [[], [], null];
  const lado = perpendicular(c.d), tiles: Pos[] = [];
  for (let i = 1; i <= c.param("comprimento", 1); i++) {
    const eixo = soma(c.golpe.origem, c.d, i);
    for (let j = -(i - 1); j < i; j++) {
      const p = soma(eixo, lado, j);
      if (c.mapa.dentro(p)) tiles.push(p);
    }
  }
  return area(c, tiles);
}

const emLosango = (c: Cena): Geometria => area(c, losango(c.golpe.alvo, c.param("raio"), c.mapa));
const proprio = (c: Cena): Geometria => area(c, [c.golpe.origem]);

function ponto(c: Cena): Geometria {
  const t = c.golpe.alvo;
  if (c.mapa.pisavel(t) && c.em(t).length === 0) return [[t], [], null];
  return [[], [], t];
}

function muralha(c: Cena): Geometria {
  if (c.d === null) return [[], [], null];
  const lado = perpendicular(c.d), n = c.param("comprimento", 1), tiles: Pos[] = [];
  for (let k = 0; k < n; k++) {
    const p = soma(c.golpe.alvo, lado, k - Math.floor((n - 1) / 2));
    if (c.mapa.dentro(p)) tiles.push(p);
  }
  return [tiles, [], null];
}

function chuva(c: Cena): Geometria {
  const [tx, ty] = c.golpe.alvo, vagas: Pos[] = [];
  for (const y of [ty - 1, ty, ty + 1]) for (const x of [tx - 1, tx, tx + 1]) if (c.mapa.dentro([x, y])) vagas.push([x, y]);
  const k = Math.min(c.param("impactos", 1), vagas.length);
  let estado = (c.golpe.semente ?? 0) >>> 0 || SEMENTE_ZERO;
  for (let i = 0; i < k; i++) {                                  // Fisher–Yates parcial
    estado = xorshift32(estado);
    const j = i + (estado % (vagas.length - i));
    [vagas[i], vagas[j]] = [vagas[j], vagas[i]];
  }
  return area(c, vagas.slice(0, k));
}

const GEOMETRIA: Record<string, (c: Cena) => Geometria> = {
  UNICO: unico, VARREDURA: varredura, ESTOCADA: estocada, GIRO: giro, CRUZ: cruz,
  PROJETIL: projetil, PERFURANTE: perfurante, RICOCHETE: ricochete, CORRENTE: corrente,
  CONE: cone, AREA: emLosango, DOMO: emLosango, PROPRIO: proprio, PONTO: ponto,
  MURALHA: muralha, CHUVA: chuva,
};

// ------------------------------------------------------------------ flanco
function flanco(c: Cena, acertos: Acerto[]): Acerto[] {
  const f = c.golpe.params?.flanco;
  if (!f || (c.golpe.categoria ?? "ATAQUE") !== "ATAQUE") return acertos;
  const pctFlanco = Math.round(Number(f) * 100);
  const o = c.golpe.origem;
  const parceiros = c.unidades.filter((u) => u.lado === ALIADO && !u.caido && !corpo(u).some((p) => mesmo(p, o)));
  return acertos.map(([u, p, pct]) =>
    [u, p, parceiros.some((a) => distanciaCorpos(u, a) === 1) ? Math.floor((pct * pctFlanco) / 100) : pct]);
}

// ------------------------------------------------------------------ empurrar e puxar
function passoDe(golpe: Golpe, u: Unidade, puxa: boolean): Pos | null {
  const o = golpe.origem;
  if (puxa) return direcao([u.x, u.y], o);
  const centro = golpe.padrao === "CRUZ" ? golpe.alvo : o;
  return direcao(centro, [u.x, u.y]) ?? direcao(o, golpe.alvo);
}

function deslizar(golpe: Golpe, mapa: MapaGolpe, ocupado: Set<string>, u: Unidade, n: number, puxa: boolean): Movimento | null {
  const passo = passoDe(golpe, u, puxa);
  const de: Pos = [u.x, u.y];
  if (passo === null) return null;
  let pos = de, impacto = 0;
  ocupado.delete(chaveTile(de));
  for (let i = 0; i < n; i++) {
    const prox = soma(pos, passo);
    if (puxa && mesmo(prox, golpe.origem)) break;
    if (!mapa.pisavel(prox) || ocupado.has(chaveTile(prox))) { impacto = IMPACTO; break; }
    pos = prox;
  }
  ocupado.add(chaveTile(pos));
  return !mesmo(pos, de) || impacto ? { tipo: u.tipo, id: u.id, de, para: pos, impacto } : null;
}

/** Empurra (para longe de O; em GIRO/CRUZ, do centro) ou puxa (para O) os atingidos que podem se mover. */
export function resolverMovimentos(golpe: Golpe, mapa: Mapa | MapaGolpe, unidades: Unidade[], atingidos: Unidade[]): Movimento[] {
  const p = golpe.params ?? {};
  const empurra = Math.trunc(Number(p.empurra ?? 0) || 0), puxa = Math.trunc(Number(p.puxa ?? 0) || 0);
  if ((golpe.categoria ?? "ATAQUE") !== "ATAQUE" || (empurra <= 0 && puxa <= 0)) return [];
  const m = mapa instanceof MapaGolpe ? mapa : new MapaGolpe(mapa);
  const puxando = puxa > 0, n = puxando ? puxa : empurra;
  const centro = golpe.padrao === "CRUZ" ? golpe.alvo : golpe.origem;
  const ocupado = new Set<string>();
  for (const u of unidades) for (const q of corpo(u)) ocupado.add(chaveTile(q));
  const moveis = atingidos.filter((u) => !u.fixo && tamanho(u) === 1);
  const ordem = puxando
    ? [...moveis].sort((a, b) => distancia(golpe.origem, [a.x, a.y]) - distancia(golpe.origem, [b.x, b.y]))
    : [...moveis].sort((a, b) => distancia(centro, [b.x, b.y]) - distancia(centro, [a.x, a.y]));
  const movimentos: Movimento[] = [];
  for (const u of ordem) {
    const mov = deslizar(golpe, m, ocupado, u, n, puxando);
    if (mov) movimentos.push(mov);
  }
  return movimentos;
}

// ------------------------------------------------------------------ ponto de entrada
/** Tiles, atingidos (com fator) e movimentos do golpe. Padrão desconhecido não acerta nada. */
export function calcular(golpe: Golpe, mapa: Mapa, unidades: Unidade[]): Resultado {
  const m = new MapaGolpe(mapa);
  const cena = new Cena(golpe, m, unidades);
  const geometria = GEOMETRIA[golpe.padrao];
  if (!geometria) return { tiles: [], atingidos: [], movimentos: [], bloqueio: null, direcao: cena.d };
  const [tiles, brutos, bloqueio] = geometria(cena);
  const acertos = flanco(cena, brutos);
  const movimentos = resolverMovimentos(golpe, m, unidades, acertos.map((a) => a[0]));
  return {
    tiles,
    atingidos: acertos.map(([u, p, pct]) => ({ tipo: u.tipo, id: u.id, x: p[0], y: p[1], fator: pct / 100 })),
    movimentos, bloqueio, direcao: cena.d,
  };
}
