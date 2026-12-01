/** CENA DE TESTE (só em desenvolvimento, fora do build): monta um andar 16×16 de masmorra com
 *  chefe 2×2 e um "servidor" falso que responde às ações e toca roteiros de cada animação.
 *  Abra http://localhost:<vite>/src/jogo/cena-teste.html (?chefe=yeti_anciao para outro chefe). */
import "../estilo.css";
import { definirCatalogo } from "../mochila/catalogo";
import { MockMochila, catalogoMock } from "../mochila/mock";
import type { AcaoInimigo, Morte, Pos, TipoPing } from "../tipos";
import { ligarSonsDaInterface } from "../ui/sons";
import { iniciarTeclado } from "../ui/teclado";
import {
  CHEFE_ID, CLASSES, CONE_CHEFE, MAPA_1, MAPA_ARENA, type Mundo, achar, estadoDe, inimigo, mundoInicial,
} from "./cena-teste-mundo";
import { TesteV3, botoesV3, mochilaV3 } from "./cena-teste-v3";
import { ClientePartida } from "./partida";

const CHEFES: Record<string, { tipo: number; nome: string; regiao: number }> = {
  rei_goblin: { tipo: 16, nome: "Rei Goblin", regiao: 1 }, matriarca_lodo: { tipo: 17, nome: "Matriarca do Lodo", regiao: 2 },
  escorpiao_imperador: { tipo: 18, nome: "Escorpião-Imperador", regiao: 3 }, yeti_anciao: { tipo: 19, nome: "Yeti Ancião", regiao: 4 },
  dragao_ancestral: { tipo: 8, nome: "Dragão Ancestral", regiao: 1 },
};
const params = new URLSearchParams(location.search);
const sprite = CHEFES[params.get("chefe") ?? ""] ? params.get("chefe")! : "rei_goblin";
const ficha = CHEFES[sprite];
const EU = 1, ANA = 2;

definirCatalogo(catalogoMock());
const mochila = new MockMochila();
let mundo: Mundo = mundoInicial(Number(params.get("regiao")) || ficha.regiao, { sprite, ...ficha });
let versao = 0;
const cliente = new ClientePartida({ enviar: (m) => servidor(m as Record<string, unknown>), sair: () => location.reload() });
(window as unknown as Record<string, unknown>).__teste = { cliente, mundo: () => mundo };

const mandar = (msg: object) => cliente.receber(msg);
const estado = () => mandar({ tipo: "estado", versao: ++versao, estado: estadoDe(mundo), mochila: mochilaV3(mochila.mochila()) });
const eu = () => achar(mundo.jogadores, EU);
const v3 = new TesteV3({
  mundo: () => mundo, mandar, estado, mochila, eu: EU, ana: ANA, mapa: () => cliente.cena?.mapaAtual() ?? MAPA_1,
  centrar: () => setTimeout(() => cliente.cena?.centrarNoHeroi(), 120),
});

// ------------------------------------------------------------------ "servidor"
function servidor(m: Record<string, unknown>): void {
  setTimeout(() => {
    switch (m.acao) {
      case "mover": return mover([Number(m.x), Number(m.y)]);
      case "ping": return mandar({ tipo: "ping", jogador: EU, x: m.x, y: m.y, ping: m.tipo });
      case "abrir_bau": return bau(Number(m.bau));
      case "descer": return descer();
      case "extrair": return extrair(EU);
      case "pronto": return faseComuns();
      case "lancar": if (!v3.lancar(m)) jogada(Number(m.x), Number(m.y)); return;
      case "passar": return v3.passar(m);
      case "desistir": return v3.desistir();
      default: return estado();
    }
  }, 60);
}

function mover(destino: Pos): void {
  const j = eu();
  const caminho: Pos[] = [];
  let [x, y] = [j.x, j.y];
  while (x !== destino[0]) { x += Math.sign(destino[0] - x); caminho.push([x, y]); }
  while (y !== destino[1]) { y += Math.sign(destino[1] - y); caminho.push([x, y]); }
  j.x = destino[0]; j.y = destino[1]; j.passos = Math.max(0, j.passos - caminho.length);
  const coletas = mundo.chao.filter((c) => c.x === j.x && c.y === j.y).map((c) => ({ item: { nome: c.nome } }));
  mundo.chao = mundo.chao.filter((c) => !(c.x === j.x && c.y === j.y));
  mandar({ tipo: "movimento", jogador: EU, caminho, coletas });
  estado();
}

function jogada(x: number, y: number): void {
  const area: Pos[] = [[x, y], [x + 1, y], [x, y + 1]];
  mandar({ tipo: "jogada", jogador: EU, carta: "Bola de Fogo", categoria: "ATAQUE", efeito: 6, alvo: [x, y], situacao: "EM_ANDAMENTO",
    area_alvos: area, efeito_aplicado: "QUEIMADURA" });
  for (const i of mundo.inimigos) {
    if (area.some((p) => p[0] === i.x && p[1] === i.y) && i.vida > 0) {
      i.vida = Math.max(0, i.vida - 6);
      i.efeitos = [{ efeito: "QUEIMADURA", rodadas: 2 }];
    }
  }
  eu().acoes = Math.max(0, eu().acoes - 1);
  estado();
}

// ------------------------------------------------------------------ roteiros
function faseComuns(): void {
  const acoes: AcaoInimigo[] = [
    { tipo: "efeito", inimigo_id: null, alvo_tipo: "JOGADOR", alvo_id: EU, efeito: "VENENO", dano: 2, vida: 98 },
    { tipo: "efeito", inimigo_id: null, alvo_tipo: "INIMIGO", alvo_id: 18, efeito: "VENENO", dano: 2, vida: 9 },
    { tipo: "atacar", inimigo_id: 11, caminho: [[5, 9], [5, 10]], ataca: ANA, dano: 3, distancia: 1, vida: 95, escudo: 0 },
    { tipo: "atacar", inimigo_id: 12, caminho: [], ataca: ANA, dano: 3, distancia: 2, vida: 92, escudo: 0 },
    { tipo: "investida", inimigo_id: 13, caminho: [[3, 8], [3, 9]], tiles: [[3, 8], [3, 9], [3, 10], [3, 11]], dano: 9,
      atingidos: [{ jogador: EU, vida: 89, escudo: 0 }] },
    { tipo: "explodir", inimigo_id: 14, tiles: [[4, 12], [4, 11], [4, 13]], dano: 10, efeito: "VENENO",
      atingidos: [{ jogador: ANA, vida: 82, escudo: 0 }], inimigos_atingidos: [] },
    { tipo: "curar", inimigo_id: 15, caminho: [[6, 7]], aliado: 11, valor: 4, vida: 10 },
    { tipo: "efeito", inimigo_id: 15, efeito: "ESCUDO", aliado: 16, valor: 3, escudo: 6 },
    { tipo: "efeito", inimigo_id: 16, efeito: "CONGELADO", telegrafia_cancelada: false },
    { tipo: "atacar", inimigo_id: 18, caminho: [[2, 5], [3, 6]], ataca: EU, dano: 6, distancia: 1, vida: 83, escudo: 0, revelado: true,
      efeito: "VENENO", efeito_duracao: 2 },
    { tipo: "invocar", inimigo_id: null, caminho: [], novos: [{ id: 31, tipo: 2, nome: "Lobo", x: 13, y: 13 }, { id: 32, tipo: 2, nome: "Lobo", x: 14, y: 13 }] },
    { tipo: "telegrafar", inimigo_id: 11, caminho: [], ataque: "investida", tiles: [[4, 10], [3, 10]], dano: 4 },
  ];
  const mortes: Morte[] = [
    { inimigo_id: 17, x: 6, y: 9, drops: [{ carta_id: 35, nome: "Erva Verde", quantidade: 2 }], ouro: 4,
      novos: [{ id: 33, tipo: 15, nome: "Slime Pequeno", x: 6, y: 10 }, { id: 34, tipo: 15, nome: "Slime Pequeno", x: 5, y: 9 }] },
  ];
  acoes.splice(2, 0, { tipo: "dividir", inimigo_id: 17, caminho: [], novos: mortes[0].novos });
  mandar({ tipo: "fase_inimigos", acoes, mortes, situacao: "EM_ANDAMENTO", rodada: mundo.rodada + 1 });
  aplicarFaseComuns();
  estado();
}

function aplicarFaseComuns(): void {
  const m = mundo;
  m.rodada += 1;
  Object.assign(achar(m.jogadores, EU), { x: 3, y: 10, vida: 83, efeitos: [{ efeito: "VENENO", rodadas: 2 }], acoes: 2, passos: 3, pronto: false });
  Object.assign(achar(m.jogadores, ANA), { vida: 82, efeitos: [{ efeito: "VENENO", rodadas: 1 }], pronto: false });
  Object.assign(achar(m.inimigos, 11), { x: 5, y: 10, telegrafia: { tiles: [[4, 10], [3, 10]], dano: 4, efeito: null, tipo: "investida" } });
  Object.assign(achar(m.inimigos, 13), { x: 3, y: 9, telegrafia: null });
  Object.assign(achar(m.inimigos, 14), { vida: 0, telegrafia: null });
  Object.assign(achar(m.inimigos, 15), { x: 6, y: 7 });
  Object.assign(achar(m.inimigos, 16), { escudo: 6, efeitos: [{ efeito: "CONGELADO", rodadas: 1 }] });
  Object.assign(achar(m.inimigos, 18), { x: 3, y: 6, vida: 9 });
  m.inimigos.push(inimigo(31, 2, "Lobo", "lobo", 13, 13, 8), inimigo(32, 2, "Lobo", "lobo", 14, 13, 8),
    inimigo(33, 15, "Slime Pequeno", "slime_pequeno", 6, 10, 3), inimigo(34, 15, "Slime Pequeno", "slime_pequeno", 5, 9, 3));
  m.chao.push({ id: 120, carta_id: 35, nome: "Erva Verde", icone: "erva_verde", raridade: "COMUM", x: 6, y: 9, quantidade: 2 });
}

function faseChefe(parte: number): void {
  const c = achar(mundo.inimigos, CHEFE_ID);
  const roteiros: Record<number, () => AcaoInimigo[]> = {
    1: () => {
      Object.assign(c, { telegrafia: null, vulneravel: 1, vida: 168 });
      return [{ tipo: "executar", inimigo_id: CHEFE_ID, ataque: "cone", tiles: CONE_CHEFE, dano: 16, efeito: null, acertos: [{ jogador_id: ANA, dano: 16 }] },
        { tipo: "vulneravel", inimigo_id: CHEFE_ID, rodadas: 1 }];
    },
    2: () => {
      Object.assign(c, { fase: 2, vulneravel: 0, x: 11, y: 3, vida: 150 });
      mundo.inimigos.push(inimigo(40, 1, "Goblin", "goblin", 10, 4, 10), inimigo(41, 1, "Goblin", "goblin", 13, 5, 10));
      mundo.perigos.push({ tiles: [[9, 4], [9, 5], [10, 5]], efeito: "VENENO", rodadas: 3 }, { tiles: [[13, 8], [14, 8], [14, 9]], efeito: "LENTO", rodadas: 3 });
      return [{ tipo: "fase", inimigo_id: CHEFE_ID, fase: 2 },
        { tipo: "pular", inimigo_id: CHEFE_ID, de: [11, 7], para: [11, 3], motivo: sprite === "dragao_ancestral" ? "voo" : "pulo" },
        { tipo: "invocar", inimigo_id: CHEFE_ID, tipo_inimigo: 1, posicoes: [[10, 4], [13, 5]] },
        { tipo: "poca", inimigo_id: CHEFE_ID, tiles: [[9, 4], [9, 5], [10, 5]], rodadas: 3, efeito: "VENENO", efeito_duracao: 2 },
        { tipo: "gelo", inimigo_id: CHEFE_ID, tiles: [[13, 8], [14, 8], [14, 9]], rodadas: 3, efeito: "LENTO" }];
    },
    3: () => {
      Object.assign(c, { enterrado: true, telegrafia: { tiles: [[5, 9], [6, 9], [5, 10], [6, 10], [4, 9], [4, 10]], dano: 20, efeito: "VENENO",
        ataque: "emergir", destino: [5, 9] } });
      return [{ tipo: "enterrar", inimigo_id: CHEFE_ID, pos: [11, 3] },
        { tipo: "telegrafar", inimigo_id: CHEFE_ID, ataque: "emergir", tiles: [[5, 9], [6, 9], [5, 10], [6, 10], [4, 9], [4, 10]], dano: 20,
          efeito: "VENENO", destino: [5, 9] }];
    },
    4: () => {
      const linha: Pos[] = [[4, 9], [4, 10], [3, 9], [3, 10], [2, 9], [2, 10], [1, 9], [1, 10]];
      Object.assign(c, { enterrado: false, x: 5, y: 9, fase: 3, vida: 70,
        telegrafia: { tiles: linha, dano: 22, efeito: null, ataque: "investida", destino: [1, 9] } });
      return [{ tipo: "emergir", inimigo_id: CHEFE_ID, pos: [5, 9], tiles: [[5, 9], [6, 9], [5, 10], [6, 10], [4, 9], [4, 10]], dano: 20,
          efeito: "VENENO", acertos: [{ jogador_id: EU, dano: 20 }] },
        { tipo: "fase", inimigo_id: CHEFE_ID, fase: 3 },
        { tipo: "atacar", inimigo_id: CHEFE_ID, jogador_id: ANA, dano: 8 },
        { tipo: "telegrafar", inimigo_id: CHEFE_ID, ataque: "investida", tiles: linha, dano: 22, destino: [1, 9] }];
    },
  };
  const acoes = roteiros[parte]();
  mandar({ tipo: "fase_inimigos", acoes, mortes: [], situacao: "EM_ANDAMENTO", rodada: ++mundo.rodada });
  estado();
}

function bau(id: number): void {
  const b = achar(mundo.baus, id);
  b.aberto = true;
  const itens = [{ carta_id: 45, nome: "Rubi", quantidade: 1 }, { carta_id: 17, nome: "Poção de Vida", quantidade: 1 },
    { carta_id: 24, nome: "Flecha", quantidade: 6 }];
  mandar({ tipo: "bau_aberto", jogador: EU, bau: id, x: b.x, y: b.y, raridade: b.raridade, itens });
  mundo.chao.push(...itens.map((it, i) => ({ id: 200 + id * 10 + i, carta_id: it.carta_id, nome: it.nome,
    icone: catalogoMock().cartas.get(it.carta_id)?.icone ?? "", raridade: catalogoMock().cartas.get(it.carta_id)?.raridade ?? "COMUM",
    x: b.x, y: b.y, quantidade: it.quantidade })));
  estado();
}

function descer(): void {
  const ultimo = mundo.andar + 1 >= mundo.andares;
  const proximo = mundoInicial(mundo.regiao_id, { sprite, ...ficha });
  Object.assign(proximo, { andar: mundo.andar + 1, rodada: mundo.rodada });
  if (ultimo) {
    proximo.inimigos = [inimigo(CHEFE_ID, ficha.tipo, ficha.nome, sprite, 7, 5, 260, { tamanho: 2, chefe: true, fase: 1 })];
    proximo.baus = [{ id: 7, x: 2, y: 2, aberto: false, raridade: "EPICO" }];
    proximo.chao = []; proximo.perigos = [];
    proximo.extracao_apos_chefe = true;
    proximo.jogadores.forEach((j, i) => { j.x = 7 + i; j.y = 13; });
  }
  mundo = proximo;
  mandar({ tipo: "mapa", mapa: ultimo ? MAPA_ARENA : MAPA_1, andar: mundo.andar, andares: mundo.andares, regiao_id: mundo.regiao_id, modo: "MASMORRA" });
  estado();
}

function extrair(jogador: number): void {
  achar(mundo.jogadores, jogador).resultado = "EXTRAIU";
  mandar({ tipo: "extraido", jogador });
  estado();
}

function ping(tipo: TipoPing, x: number, y: number, jogador = ANA): void {
  mandar({ tipo: "ping", jogador, x, y, ping: tipo });
}

function cairAna(): void {
  Object.assign(achar(mundo.jogadores, ANA), { vida: 0, resultado: "MORREU" });
  estado();
}

function irParaExtracao(): void {
  Object.assign(eu(), { x: 11, y: 2 });
  estado();
}

function fim(): void {
  mandar({ tipo: "fim", situacao: "VITORIA", resumo: { situacao: "VITORIA", rodadas: mundo.rodada, mvp: EU, jogadores: [
    { id: EU, apelido: "você", dano: 84, cura: 0, abates: 6, resultado: "EXTRAIU", xp: 120, ouro: 37, itens_garantidos: 5, itens_perdidos: 0 },
    { id: ANA, apelido: "Ana", dano: 22, cura: 40, abates: 1, resultado: "MORREU", xp: 30, ouro: 4, itens_garantidos: 0, itens_perdidos: 3 },
  ] } });
}

// ------------------------------------------------------------------ painel
const BOTOES: [string, () => void][] = [
  ["Inimigos comuns (fase)", faseComuns],
  ["Chefe 1: golpe + vulnerável", () => faseChefe(1)],
  ["Chefe 2: fase 2, pulo, invoca, poça, gelo", () => faseChefe(2)],
  ["Chefe 3: enterra + telegrafa emergir", () => faseChefe(3)],
  ["Chefe 4: emerge, fase 3, investida", () => faseChefe(4)],
  ["Abrir baú raro", () => bau(1)],
  ["Bola de fogo no goblin", () => { const g = achar(mundo.inimigos, 11); jogada(g.x, g.y); }],
  ["Ping VIR (Ana)", () => ping("VIR", 5, 4)],
  ["Ping PERIGO (fora da tela)", () => ping("PERIGO", 14, 14)],
  ["Ping LOOT", () => ping("LOOT", 1, 10)],
  ["Ana cai", cairAna],
  ["Ana extrai", () => extrair(ANA)],
  ["Ir para a extração", irParaExtracao],
  ["Descer (mensagem mapa)", descer],
  ["Timer: 7 s", () => mandar({ tipo: "timer", prazo_fase: new Date(Date.now() + 7000).toISOString(), segundos: 45, agora: new Date().toISOString() })],
  ["Fim (vitória)", fim],
  ...botoesV3(v3),
];

function painel(): void {
  const el = document.createElement("div");
  el.id = "painel-teste";
  el.innerHTML = `<b>Cena de teste · ${ficha.nome}</b><small>Alt+clique ou botão do meio: ping · E: contexto</small>`;
  // no celular o painel cobre o mapa: recolhe num botão
  const recolher = document.createElement("button");
  recolher.className = "painel-teste-recolher";
  recolher.textContent = "Teste ▾";
  recolher.onclick = () => { el.classList.toggle("recolhido"); recolher.textContent = el.classList.contains("recolhido") ? "Teste ▸" : "Teste ▾"; };
  el.prepend(recolher);
  if (params.get("painel") === "0" || Math.min(innerWidth, innerHeight) < 560) recolher.click();
  for (const [rotulo, f] of BOTOES) {
    const b = document.createElement("button");
    b.textContent = rotulo;
    b.onclick = f;
    el.appendChild(b);
  }
  document.body.appendChild(el);
}

iniciarTeclado();
ligarSonsDaInterface();
painel();
mandar({ tipo: "inicio", eu: EU, mapa: MAPA_1, classes: CLASSES, modo: "MASMORRA", regiao_id: mundo.regiao_id, andar: mundo.andar, andares: mundo.andares });
estado();
