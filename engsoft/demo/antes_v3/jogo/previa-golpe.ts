import type { Estado, Item, Jogador, Pos } from "../tipos";
import { ALIADO, INIMIGO, calcular, sementeJogada, type Golpe, type Mapa, type Resultado, type Unidade } from "./padroes";

/** Ponte entre o estado da partida e o padroes.ts: monta o Mapa e as Unidades EXATAMENTE como o
 *  servidor monta para o golpe (motor/golpes.py: mapa_do_golpe e unidades_do_golpe), para a prévia
 *  da mira nunca discordar do que vai acontecer. Puro, sem DOM. */

/** Pedra (6) e Parede (8) seguram projétil (golpes.BLOQUEIA_PROJETIL); Água (5) não. */
const BLOQUEIA_PROJETIL = new Set([6, 8]);
/** terreno.transitavel = false: Água, Pedra e Parede. */
const NAO_TRANSITAVEL = new Set([5, 6, 8]);
const PAREDE = 8;
const TAMANHO_PADRAO = 32;

const emJogo = (j: Jogador): boolean => (j.resultado ?? "EM_JOGO") === "EM_JOGO";

/** Golpes que voam: só eles param na fumaça (magias_ataque.PROJETEIS). */
const PROJETEIS = new Set(["PROJETIL", "PERFURANTE", "RICOCHETE"]);

/** Mapa do golpe: terreno + corpos de inimigos mortos + vaga de quem saiu + obstáculos. A muralha
 *  segura tudo e não deixa ninguém ser empurrado para dentro; a fumaça só segura o que voa
 *  (magias_ataque.bloqueios(padrao)): lança, martelo e empurrões passam por ela. Sem terreno: 32×32. */
export function mapaDoGolpe(e: Estado, terreno?: number[][] | null, padrao?: string | null): Mapa {
  const altura = terreno?.length || TAMANHO_PADRAO;
  const largura = terreno?.[0]?.length || TAMANHO_PADRAO;
  const bloqueia: Pos[] = [], intransitavel: Pos[] = [];
  if (terreno?.length) {
    for (let y = 0; y < altura; y++) {
      for (let x = 0; x < largura; x++) {
        const t = terreno[y]?.[x] ?? PAREDE;
        if (BLOQUEIA_PROJETIL.has(t)) bloqueia.push([x, y]);
        if (NAO_TRANSITAVEL.has(t)) intransitavel.push([x, y]);
      }
    }
  }
  for (const i of e.inimigos) if (i.vida <= 0) intransitavel.push([i.x, i.y]);
  for (const j of e.jogadores) if (!emJogo(j)) intransitavel.push([j.x, j.y]);
  const fumacaSegura = !!padrao && PROJETEIS.has(padrao);
  for (const o of e.obstaculos ?? []) {
    if (o.tipo === "MURALHA") { bloqueia.push([o.x, o.y]); intransitavel.push([o.x, o.y]); }
    else if (fumacaSegura) bloqueia.push([o.x, o.y]);
  }
  return { largura, altura, bloqueia, intransitavel };
}

/** Quem ocupa o mapa do ponto de vista de `eu`: jogadores na partida (PvPvE: outro grupo = INIMIGO;
 *  caído não segura flecha) e inimigos vivos (chefe e 2×2 não são empurrados). */
export function unidadesDoGolpe(e: Estado, eu: number): Unidade[] {
  const pvp = e.modo === "PVPVE";
  const meu = e.jogadores.find((j) => j.id === eu);
  const grupo = meu?.grupo ?? e.grupo;
  const jogadores: Unidade[] = e.jogadores.filter(emJogo).sort((a, b) => a.id - b.id).map((j) => ({
    tipo: "JOGADOR", id: j.id, x: j.x, y: j.y,
    lado: pvp && j.grupo !== undefined && j.grupo !== grupo ? INIMIGO : ALIADO,
    caido: j.vida <= 0,
  }));
  const inimigos: Unidade[] = e.inimigos.filter((i) => i.vida > 0).sort((a, b) => a.id - b.id).map((i) => ({
    tipo: "INIMIGO", id: i.id, x: i.x, y: i.y, lado: INIMIGO, tamanho: i.tamanho ?? 1,
    fixo: !!i.chefe || (i.tamanho ?? 1) > 1,
  }));
  return [...jogadores, ...inimigos];
}

/** O golpe de `item` lançado por `eu` (em `origem`) no tile `alvo`, com a semente da CHUVA do servidor. */
export function golpeDe(item: Item, origem: Pos, alvo: Pos, e: Estado, eu: number, alcance: number): Golpe {
  return {
    padrao: item.padrao ?? "UNICO", origem, alvo, categoria: item.categoria, alcance,
    params: { ...(item.padrao_params ?? {}) }, semente: sementeJogada(e.id, e.rodada, eu, alvo),
  };
}

/** Resultado do padrão no estado atual (null se a carta não tem padrão: segue a área da v2). */
export function simularGolpe(item: Item, origem: Pos, alvo: Pos, e: Estado, eu: number, alcance: number,
  terreno?: number[][] | null): Resultado | null {
  if (!item.padrao) return null;
  return calcular(golpeDe(item, origem, alvo, e, eu, alcance), mapaDoGolpe(e, terreno, item.padrao), unidadesDoGolpe(e, eu));
}
