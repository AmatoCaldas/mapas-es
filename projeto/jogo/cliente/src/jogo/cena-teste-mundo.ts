import type { BauMapa, Classe, Estado, Inimigo, Invocado, ItemChao, Jogador, Obstaculo, Perigo, Pos, Telegrafia } from "../tipos";

/** Mundo FALSO para a cena de teste (só em desenvolvimento): um andar 16×16 de masmorra com
 *  chefe 2×2, inimigos de cada arquétipo, baús, itens no chão, poças, gelo, escada e portal. */

export const CLASSES: Classe[] = [
  { id: 1, nome: "Guerreiro", descricao: "", passos: 3, categoria_bonus: "ATAQUE", bonus_efeito: 1, bonus_alcance: 0 },
  { id: 3, nome: "Clérigo", descricao: "", passos: 3, categoria_bonus: "SUPORTE", bonus_efeito: 2, bonus_alcance: 1 },
];

// # parede  + pilar  . piso  > escada  X extração
const PLANTA_1 = [
  "################",
  "#......##......#",
  "#......##..XX..#",
  "#......##..XX..#",
  "#..............#",
  "###.####.......#",
  "#......#..+....#",
  "#..............#",
  "#......#.......#",
  "#..>...#...+...#",
  "#..............#",
  "#......#.......#",
  "####.###.......#",
  "#......#.......#",
  "#......#.......#",
  "################",
];
const PLANTA_ARENA = [
  "################",
  "#......XX......#",
  "#......XX......#",
  "#..............#",
  "#...+......+...#",
  "#..............#",
  "#..............#",
  "#..............#",
  "#..............#",
  "#...+......+...#",
  "#..............#",
  "#..............#",
  "#..............#",
  "#..............#",
  "#..............#",
  "################",
];
const TERRENO: Record<string, number> = { "#": 8, "+": 8, ".": 7, ">": 9, X: 10 };

export function mapaDe(planta: string[]): number[][] {
  return planta.map((linha) => [...linha].map((c) => TERRENO[c] ?? 7));
}
export const MAPA_1 = mapaDe(PLANTA_1);
export const MAPA_ARENA = mapaDe(PLANTA_ARENA);

const jogador = (id: number, apelido: string, classe_id: number, x: number, y: number): Jogador => ({
  id, apelido, classe_id, classe: classe_id === 1 ? "Guerreiro" : "Clérigo", x, y, vida: 100, escudo: 0, acoes: 2, passos: 3,
  pronto: false, efeitos: [], ausente: false, conectado: true, resultado: "EM_JOGO",
});

export function inimigo(id: number, tipo: number, nome: string, sprite: string, x: number, y: number, vida: number,
  extra: Partial<Inimigo> = {}): Inimigo {
  return { id, tipo, nome, sprite, x, y, vida, vida_maxima: vida, dano: 4, tamanho: 1, efeitos: [], telegrafia: null, fase: 1, ...extra };
}

const tg = (tiles: Pos[], extra: Partial<Telegrafia>): Telegrafia => ({ tiles, dano: 6, efeito: null, ...extra });

/** Cone do chefe para a esquerda do bloco 2×2 em (11, 7). */
export const CONE_CHEFE: Pos[] = [[10, 7], [10, 8], [9, 6], [9, 7], [9, 8], [9, 9], [8, 5], [8, 6], [8, 7], [8, 8], [8, 9], [8, 10]];
export const CHEFE_ID = 50;

export interface Mundo {
  rodada: number; fase: "JOGADORES" | "INIMIGOS"; andar: number; andares: number; regiao_id: number;
  jogadores: Jogador[]; inimigos: Inimigo[]; baus: BauMapa[]; chao: ItemChao[]; perigos: Perigo[]; extracao_apos_chefe: boolean;
  obstaculos?: Obstaculo[]; invocados?: Invocado[];
}

export function mundoInicial(regiao: number, chefe: { sprite: string; nome: string; tipo: number }): Mundo {
  return {
    rodada: 3, fase: "JOGADORES", andar: 2, andares: 4, regiao_id: regiao, extracao_apos_chefe: false,
    jogadores: [jogador(1, "você", 1, 3, 10), jogador(2, "Ana", 3, 4, 11)],
    inimigos: [
      inimigo(11, 1, "Goblin", "goblin", 5, 8, 10),
      inimigo(12, 10, "Esqueleto Arqueiro", "esqueleto_arqueiro", 2, 13, 10),
      inimigo(13, 11, "Javali", "javali", 3, 7, 16, { telegrafia: tg([[3, 8], [3, 9], [3, 10], [3, 11]], { tipo: "investida", dano: 9 }) }),
      inimigo(14, 12, "Cogumelo-Bomba", "cogumelo", 4, 12, 6,
        { telegrafia: tg([[4, 12], [4, 11], [4, 13]], { tipo: "explodir", dano: 10, efeito: "VENENO" }) }),
      inimigo(15, 9, "Goblin Xamã", "goblin_xama", 6, 6, 9),
      inimigo(16, 13, "Orc Escudeiro", "orc_escudeiro", 1, 7, 24, { frente: [1, 0], escudo: 3 }),
      inimigo(17, 4, "Slime", "slime", 6, 9, 0),
      inimigo(18, 14, "Aranha da Névoa", "aranha", 2, 4, 11, { efeitos: [{ efeito: "VENENO", rodadas: 2 }] }),
      inimigo(CHEFE_ID, chefe.tipo, chefe.nome, chefe.sprite, 11, 7, 210, { tamanho: 2, chefe: true, vida_maxima: 260, fase: 1,
        telegrafia: tg(CONE_CHEFE, { ataque: "cone", dano: 16 }) }),
    ],
    baus: [{ id: 1, x: 2, y: 2, aberto: false, raridade: "RARO" }, { id: 2, x: 14, y: 14, aberto: false, raridade: "LENDARIO" },
      { id: 3, x: 6, y: 1, aberto: true, raridade: "COMUM" }],
    chao: [
      { id: 101, carta_id: 3, nome: "Golpe de Espada", icone: "espada", raridade: "COMUM", x: 4, y: 10, quantidade: 1 },
      { id: 102, carta_id: 45, nome: "Rubi", icone: "rubi", raridade: "RARO", x: 4, y: 10, quantidade: 1 },
      { id: 103, carta_id: 47, nome: "Coroa do Rei Goblin", icone: "coroa_goblin", raridade: "LENDARIO", x: 1, y: 10, quantidade: 1 },
      { id: 104, carta_id: 46, nome: "Cálice de Ouro", icone: "calice", raridade: "EPICO", x: 2, y: 8, quantidade: 1 },
      { id: 105, carta_id: 24, nome: "Flecha", icone: "flecha", raridade: "COMUM", x: 6, y: 13, quantidade: 6 },
    ],
    perigos: [{ tiles: [[9, 10], [10, 10], [10, 11]], efeito: "VENENO", rodadas: 3 }, { x: 13, y: 11, efeito: "LENTO", rodadas: 2 },
      { x: 13, y: 12, efeito: "LENTO", rodadas: 2 }],
  };
}

/** Estado no formato do servidor (cópia: a cena não pode guardar referência ao mundo mutável). */
export function estadoDe(m: Mundo): Estado {
  const e: Estado = {
    id: 1, regiao_id: m.regiao_id, regiao: ["Floresta", "Pântano", "Deserto", "Tundra"][m.regiao_id - 1] ?? "Floresta",
    situacao: "EM_ANDAMENTO", rodada: m.rodada, fase: m.fase, modo: "MASMORRA", andar: m.andar, andares: m.andares,
    jogadores: m.jogadores, inimigos: m.inimigos, baus: m.baus, chao: m.chao, perigos: m.perigos,
    extracao_apos_chefe: m.extracao_apos_chefe, prazo_fase: null, segundos_turno: 45,
    obstaculos: m.obstaculos ?? [], invocados: m.invocados ?? [],
  };
  return JSON.parse(JSON.stringify(e)) as Estado;
}

export function achar<T extends { id: number }>(lista: T[], id: number): T {
  const v = lista.find((x) => x.id === id);
  if (!v) throw new Error(`id ${id} não existe no mundo de teste`);
  return v;
}
