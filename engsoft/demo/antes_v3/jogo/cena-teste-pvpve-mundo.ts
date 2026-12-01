import type { BauMapa, Estado, Extracao, Inimigo, ItemChao, Jogador, Pos } from "../tipos";
import { inimigo } from "./cena-teste-mundo";
import { RAIO_VISAO } from "./pvpve/regras";

/** Mundo FALSO do Mapa do Chefe (só em desenvolvimento): mapa 32×32 da Floresta com o Dragão
 *  Ancestral numa arena no centro, 4 extrações (2 abertas, 2 abrem na metade da maré), 3 grupos
 *  e um saco de quem caiu. O "servidor" falso filtra o estado pela visão do grupo, como o real. */

export const EU = 1;
export const DRAGAO_ID = 80;
export const MEU_GRUPO = 1;
export const LIMITE = 30;

// . grama  , lama  ~ água  # pedra  (o resto é grama)
const PLANTA = [
  "................................",
  "................................",
  "..........,,,...................",
  ".....~~...,,,.........#.........",
  ".....~~~...................,,...",
  "......~.............#.......,,..",
  "................................",
  "...#...........,,...............",
  "..........#.....,...............",
  "........................~~~.....",
  "...,,...................~~~~....",
  "...,,.....###.....###....~~.....",
  "..........#...........#.........",
  "..............,,..,,............",
  "..........#............#........",
  "...........,..........,.........",
  ".............................#..",
  "..........#............#........",
  "..............,,..,,............",
  "..........#...........#.........",
  "..~~......###.....###...........",
  "..~~~...........................",
  "...~.................,,.........",
  ".......#.............,,.....#...",
  "................................",
  "......,,.........#..............",
  ".......,,..............~~.......",
  "......................~~~.......",
  "....#...........................",
  "................................",
  "..................,,............",
  "................................",
];
const TERRENO: Record<string, number> = { ".": 1, ",": 3, "~": 5, "#": 6 };
export const MAPA_PVPVE: number[][] = PLANTA.map((l) => [...l].map((c) => TERRENO[c] ?? 1));

const jogador = (id: number, apelido: string, classe_id: number, grupo: number, x: number, y: number): Jogador => ({
  id, apelido, classe_id, classe: ["", "Guerreiro", "Guardião", "Clérigo", "Batedor"][classe_id], x, y, vida: 100, escudo: 0,
  acoes: 2, passos: 3, pronto: false, efeitos: [], ausente: false, conectado: true, resultado: "EM_JOGO", grupo,
});

export interface MundoPvpve {
  rodada: number; rodadas_limite: number; jogadores: Jogador[]; inimigos: Inimigo[]; baus: BauMapa[]; chao: ItemChao[];
  extracoes: Extracao[]; fase: "JOGADORES" | "INIMIGOS";
}

export function mundoPvpve(): MundoPvpve {
  return {
    rodada: 12, rodadas_limite: LIMITE, fase: "JOGADORES",
    jogadores: [
      jogador(EU, "você", 1, MEU_GRUPO, 6, 7), jogador(2, "Ana", 3, MEU_GRUPO, 7, 8), jogador(3, "Rui", 4, MEU_GRUPO, 5, 9),
      jogador(21, "Zé", 2, 2, 11, 8), jogador(22, "Bia", 4, 2, 13, 12),
      jogador(31, "Lu", 1, 3, 24, 22), { ...jogador(32, "Kai", 3, 3, 9, 4), vida: 0, resultado: "MORREU" },
    ],
    inimigos: [
      inimigo(DRAGAO_ID, 8, "Dragão Ancestral", "dragao_ancestral", 15, 15, 260, { tamanho: 2, chefe: true, vida_maxima: 320, fase: 1,
        telegrafia: { tiles: [[13, 15], [13, 16], [12, 14], [12, 15], [12, 16], [12, 17], [11, 15], [11, 16]], dano: 15, efeito: "QUEIMADURA",
          ataque: "sopro" } }),
      inimigo(81, 2, "Lobo", "lobo", 9, 11, 8),
      inimigo(82, 1, "Goblin", "goblin", 3, 4, 10),
      inimigo(83, 5, "Orc", "orc", 20, 9, 20),
    ],
    baus: [{ id: 1, x: 2, y: 11, aberto: false, raridade: "EPICO" }, { id: 2, x: 27, y: 6, aberto: false, raridade: "RARO" }],
    chao: [
      { id: 501, carta_id: 34, nome: "Lâmina do Rei", icone: "lamina_rei", raridade: "LENDARIO", x: 9, y: 4, quantidade: 1, saco: true },
      { id: 502, carta_id: 45, nome: "Rubi", icone: "rubi", raridade: "RARO", x: 9, y: 4, quantidade: 1, saco: true },
      { id: 503, carta_id: 24, nome: "Flecha", icone: "flecha", raridade: "COMUM", x: 9, y: 4, quantidade: 7, saco: true },
      { id: 504, carta_id: 17, nome: "Poção de Vida", icone: "pocao_vida", raridade: "INCOMUM", x: 4, y: 6, quantidade: 1 },
    ],
    extracoes: [
      { x: 2, y: 2, aberta: true }, { x: 29, y: 29, aberta: true },
      { x: 29, y: 2, aberta: false, abre_rodada: LIMITE / 2 }, { x: 2, y: 28, aberta: false },
    ],
  };
}

const dist = (a: Pos, b: Pos) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]);

/** O que o servidor manda para MIM: só unidades, itens e baús no raio de algum membro vivo do meu
 *  grupo; o dragão telegrafando sempre aparece (a telegrafia é sempre visível). */
export function estadoPvpve(m: MundoPvpve): Estado {
  const meu = m.jogadores.filter((j) => j.grupo === MEU_GRUPO);
  const olhos = meu.filter((j) => j.vida > 0 && j.resultado === "EM_JOGO").map((j) => [j.x, j.y] as Pos);
  const ve = (p: Pos) => olhos.some((o) => dist(o, p) <= RAIO_VISAO);
  const ocupa = (i: Inimigo): Pos[] => (i.tamanho ?? 1) > 1 ? [[i.x, i.y], [i.x + 1, i.y], [i.x, i.y + 1], [i.x + 1, i.y + 1]] : [[i.x, i.y]];
  const e: Estado = {
    id: 9, regiao_id: 1, regiao: "Floresta", situacao: "EM_ANDAMENTO", rodada: m.rodada, fase: m.fase, modo: "PVPVE",
    grupo: MEU_GRUPO, visao: RAIO_VISAO, rodadas_restantes: Math.max(0, m.rodadas_limite - m.rodada + 1), rodadas_limite: m.rodadas_limite,
    jogadores: m.jogadores.filter((j) => j.grupo === MEU_GRUPO || (j.resultado === "EM_JOGO" && ve([j.x, j.y]))),
    inimigos: m.inimigos.filter((i) => i.telegrafia || ocupa(i).some(ve)),
    baus: m.baus.filter((b) => ve([b.x, b.y])), chao: m.chao.filter((c) => ve([c.x, c.y])),
    extracoes: m.extracoes, prazo_fase: prazo(), segundos_turno: 45, perigos: [],
  };
  return JSON.parse(JSON.stringify(e)) as Estado;
}

/** O prazo da vez: 45 s a partir do estado que o renova (o falso não vira sozinho). */
let fimDoPrazo = 0;
function prazo(): string {
  if (fimDoPrazo < Date.now()) fimDoPrazo = Date.now() + 45000;
  return new Date(fimDoPrazo).toISOString();
}
