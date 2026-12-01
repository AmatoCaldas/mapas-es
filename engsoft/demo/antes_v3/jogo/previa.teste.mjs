// Testes da prévia das cartas (jogo/previa.ts), sem navegador. Os números espelham o banco da v2
// (fn_processar_jogada em 12_itens.sql, escudo/TANQUE em 13, chefe em 14).
// Rodar em projeto/jogo/cliente:
//   node --experimental-strip-types --no-warnings --import ./src/mochila/testes/resolver.mjs --test src/jogo/previa.teste.mjs
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { completarPadroes } from "./catalogo-v3.ts";
import {
  alcanceReal, alvosValidos, calcularPrevia, danoNoInimigo, imantar, municaoEscolhida, tilesAfetados, valorBase,
} from "./previa.ts";

const EU = 7;
const GUERREIRO = { id: 1, nome: "Guerreiro", descricao: "", passos: 3, categoria_bonus: "ATAQUE", bonus_efeito: 2, bonus_alcance: 0 };
const CLERIGO = { id: 3, nome: "Clérigo", descricao: "", passos: 4, categoria_bonus: "SUPORTE", bonus_efeito: 4, bonus_alcance: 0 };
const BATEDOR = { id: 4, nome: "Batedor", descricao: "", passos: 5, categoria_bonus: "ATAQUE", bonus_efeito: 0, bonus_alcance: 1 };
const CLASSES = [GUERREIRO, CLERIGO, BATEDOR];

function item(extra = {}) {
  return {
    id: 1, carta_id: 3, nome: "Golpe de Espada", descricao: "", categoria: "ATAQUE", tipo_item: "ARMA", raridade: "COMUM",
    icone: "", largura: 1, altura: 1, girado: false, local: "MOCHILA", x: 0, y: 0, quantidade: 1, empilha: 1, nivel: 0,
    valor: 5, alcance: 1, area: 0, municao: null, efeito: null, preco: 0, em_risco: false, ...extra,
  };
}
function jogador(extra = {}) {
  return { id: EU, apelido: "Ana", classe_id: 1, classe: "Guerreiro", x: 5, y: 5, vida: 100, escudo: 0, acoes: 2, passos: 3, pronto: false, ...extra };
}
function inimigo(extra = {}) {
  return { id: 50, tipo: 1, nome: "Goblin", x: 6, y: 5, vida: 20, vida_maxima: 20, dano: 3, ...extra };
}
function estado(extra = {}) {
  return { id: 1, regiao_id: 1, regiao: "Floresta", situacao: "EM_ANDAMENTO", rodada: 1, fase: "JOGADORES",
    jogadores: [jogador()], inimigos: [inimigo()], ...extra };
}
const ctx = (extra = {}) => ({ eu: EU, classes: CLASSES, mochila: null, ...extra });
const O = [5, 5];

describe("valor do golpe", () => {
  it("carta + nível + bônus da classe + munição de menor dano", () => {
    const arco = item({ nome: "Arco Curto", valor: 3, nivel: 2, alcance: 4, municao: "FLECHA" });
    const mochila = { largura: 6, altura: 4, itens: [
      item({ id: 9, tipo_item: "MUNICAO", municao: "FLECHA", valor: 3, quantidade: 5, nome: "Flecha de Fogo" }),
      item({ id: 8, tipo_item: "MUNICAO", municao: "FLECHA", valor: 1, quantidade: 10, nome: "Flecha" }),
    ] };
    assert.equal(municaoEscolhida(arco, mochila).id, 8);
    assert.equal(valorBase(arco, GUERREIRO, mochila), 3 + 2 + 2 + 1);
    assert.equal(valorBase(arco, CLERIGO, mochila), 3 + 2 + 1);   // bônus só na categoria da classe
  });
  it("alcance com o bônus da classe (Batedor +1 no ataque)", () => {
    assert.equal(alcanceReal(item({ alcance: 4 }), BATEDOR), 5);
    assert.equal(alcanceReal(item({ alcance: 4, categoria: "SUPORTE" }), BATEDOR), 4);
  });
});

describe("motivos de não poder", () => {
  it("fora do alcance diz a distância e o alcance", () => {
    const p = calcularPrevia(item(), O, [8, 5], estado(), ctx());
    assert.equal(p.ok, false);
    assert.equal(p.motivo, "fora do alcance (a 3 tiles; alcança 1)");
  });
  it("sem munição na mochila", () => {
    const arco = item({ nome: "Arco Curto", alcance: 4, municao: "FLECHA" });
    const p = calcularPrevia(arco, O, [6, 5], estado(), ctx({ mochila: { largura: 6, altura: 4, itens: [] } }));
    assert.equal(p.motivo, "sem flecha");
  });
  it("tile vazio: sem alvo", () => {
    const p = calcularPrevia(item(), O, [5, 6], estado(), ctx());
    assert.equal(p.ok, false);
    assert.equal(p.motivo, "sem alvo: nenhum inimigo aqui");
  });
  it("cura num tile sem aliado", () => {
    const pocao = item({ nome: "Poção", categoria: "SUPORTE", tipo_item: "CONSUMIVEL", valor: 20, alcance: 1 });
    assert.equal(calcularPrevia(pocao, O, [5, 6], estado(), ctx()).motivo, "sem alvo: nenhum aliado aqui");
  });
  it("item de alcance 0 só no próprio tile", () => {
    const escudo = item({ categoria: "DEFESA", valor: 4, alcance: 0 });
    assert.equal(calcularPrevia(escudo, O, [6, 5], estado(), ctx()).motivo, "só no seu próprio tile");
  });
});

describe("dano no inimigo", () => {
  it("golpe simples com bônus do Guerreiro", () => {
    const p = calcularPrevia(item(), O, [6, 5], estado(), ctx());
    assert.equal(p.ok, true);
    assert.deepEqual(p.atingidos.map((a) => [a.nome, a.valor, a.texto]), [["Goblin", 7, "−7"]]);
    assert.equal(p.resumo, "−7 em Goblin");
  });
  it("derruba quando o dano passa da vida", () => {
    const p = calcularPrevia(item(), O, [6, 5], estado({ inimigos: [inimigo({ vida: 6 })] }), ctx());
    assert.equal(p.atingidos[0].texto, "derruba!");
    assert.equal(p.resumo, "derruba Goblin!");
  });
  it("escudo absorve antes da vida; escudo maior que o golpe bloqueia", () => {
    assert.equal(danoNoInimigo(7, inimigo({ escudo: 3 }), O), 4);
    const p = calcularPrevia(item(), O, [6, 5], estado({ inimigos: [inimigo({ escudo: 10 })] }), ctx());
    assert.equal(p.atingidos[0].texto, "bloqueia");
  });
  it("TANQUE de frente perde metade (a favor do jogador); de costas, inteiro", () => {
    // tanque em (6,5) olhando para a esquerda (frente [-1,0]): o herói em (5,5) está na frente
    assert.equal(danoNoInimigo(7, inimigo({ arquetipo: "TANQUE", frente: [-1, 0] }), O), 4);
    assert.equal(danoNoInimigo(7, inimigo({ arquetipo: "TANQUE", frente: [1, 0] }), O), 7);
  });
  it("chefe vulnerável ×1,5 (arredonda para cima); enterrado é imune", () => {
    assert.equal(danoNoInimigo(7, inimigo({ vulneravel: 2 }), O), 11);
    const p = calcularPrevia(item(), O, [6, 5], estado({ inimigos: [inimigo({ enterrado: true })] }), ctx());
    assert.equal(p.atingidos[0].texto, "imune");
  });
  it("chefe 2×2 é atingido por qualquer tile do corpo", () => {
    const chefe = inimigo({ x: 5, y: 3, tamanho: 2, nome: "Rei Goblin", vida: 200, vida_maxima: 200 });
    const p = calcularPrevia(item(), O, [5, 4], estado({ inimigos: [chefe] }), ctx());
    assert.equal(p.ok, true);
    assert.equal(p.atingidos[0].corpo.length, 4);
  });
  it("área: todos os inimigos no losango, com resumo somado", () => {
    const bomba = item({ nome: "Bomba", tipo_item: "CONSUMIVEL", valor: 9, alcance: 3, area: 1 });
    const e = estado({ inimigos: [inimigo({ id: 1, x: 7, y: 5 }), inimigo({ id: 2, x: 8, y: 5, vida: 5 }), inimigo({ id: 3, x: 8, y: 7 })] });
    const p = calcularPrevia(bomba, O, [7, 5], e, ctx({ classes: [] }));
    assert.equal(tilesAfetados(bomba, O, [7, 5]).length, 5);
    assert.deepEqual(p.atingidos.map((a) => a.id), [1, 2]);
    assert.equal(p.resumo, "2 alvos · −14 · derruba 1");
  });
});

describe("cura e escudo", () => {
  it("cura até a vida máxima, com bônus do Clérigo", () => {
    const pocao = item({ nome: "Poção", categoria: "SUPORTE", tipo_item: "CONSUMIVEL", valor: 20, alcance: 1 });
    const e = estado({ jogadores: [jogador({ classe_id: 3 }), jogador({ id: 8, apelido: "Bia", x: 5, y: 6, vida: 90 })] });
    const p = calcularPrevia(pocao, O, [5, 6], e, ctx());
    assert.deepEqual(p.atingidos.map((a) => [a.nome, a.texto]), [["Bia", "+10"]]);
    assert.equal(calcularPrevia(pocao, O, [5, 5], e, ctx()).atingidos[0].texto, "vida cheia");
  });
  it("escudo no próprio tile", () => {
    const escudo = item({ categoria: "DEFESA", valor: 4, alcance: 0 });
    const p = calcularPrevia(escudo, O, O, estado(), ctx());
    assert.equal(p.ok, true);
    assert.equal(p.atingidos[0].texto, "🛡+4");
    assert.equal(p.atingidos[0].nome, "você");
  });
});

describe("PvPvE", () => {
  const rival = (extra = {}) => jogador({ id: 9, apelido: "Caio", x: 6, y: 5, grupo: 2, vida: 50, ...extra });
  const pvp = (jogadores) => estado({ modo: "PVPVE", grupo: 1, inimigos: [], jogadores });
  it("ataque em rival dobra e o escudo absorve", () => {
    const p = calcularPrevia(item(), O, [6, 5], pvp([jogador({ grupo: 1 }), rival({ escudo: 4 })]), ctx());
    assert.deepEqual(p.atingidos.map((a) => [a.nome, a.valor]), [["Caio", 7 * 2 - 4]]);
  });
  it("sem fogo amigo e sem cura no rival", () => {
    const amigo = jogador({ id: 8, apelido: "Bia", x: 6, y: 5, grupo: 1 });
    assert.equal(calcularPrevia(item(), O, [6, 5], pvp([jogador({ grupo: 1 }), amigo]), ctx()).motivo, "é do seu grupo: sem fogo amigo");
    const pocao = item({ categoria: "SUPORTE", tipo_item: "CONSUMIVEL", valor: 10 });
    assert.equal(calcularPrevia(pocao, O, [6, 5], pvp([jogador({ grupo: 1 }), rival()]), ctx()).motivo, "é de outro grupo: só no seu");
  });
});

describe("ímã e alvos que acendem", () => {
  it("mirar no tile vazio ao lado gruda no inimigo", () => {
    const lanca = item({ alcance: 2 });
    const p = imantar(lanca, O, [6, 6], estado(), ctx());
    assert.equal(p.ok, true);
    assert.deepEqual(p.alvo, [6, 5]);
  });
  it("sem alvo perto, fica no tile mirado com o motivo", () => {
    const p = imantar(item(), O, [3, 3], estado(), ctx());
    assert.equal(p.ok, false);
    assert.deepEqual(p.alvo, [3, 3]);
  });
  it("o ímã não puxa para fora do alcance", () => {
    const p = imantar(item(), O, [7, 6], estado({ inimigos: [inimigo({ x: 7, y: 5 })] }), ctx());
    assert.equal(p.ok, false);
  });
  it("alvos válidos: só os tiles com inimigo dentro do alcance", () => {
    const e = estado({ inimigos: [inimigo({ id: 1, x: 6, y: 5 }), inimigo({ id: 2, x: 5, y: 7 }), inimigo({ id: 3, x: 9, y: 9 })] });
    const lista = alvosValidos(item({ alcance: 2 }), O, e, ctx(), () => true);
    assert.deepEqual(lista.sort(), [[5, 7], [6, 5]]);
  });
});

// ------------------------------------------------------------------ v3: padrões (padroes.ts, espelho do servidor)
describe("prévia com padrão (v3)", () => {
  const espada = (extra = {}) => item({ padrao: "VARREDURA", padrao_params: { largura: 3 }, ...extra });
  const mapaAberto = (l = 12, a = 12, pedras = []) =>
    Array.from({ length: a }, (_, y) => Array.from({ length: l }, (_, x) => (pedras.some((p) => p[0] === x && p[1] === y) ? 6 : 7)));

  it("varredura pega o alvo e os dois do lado (perpendicular à direção)", () => {
    const e = estado({ inimigos: [inimigo({ id: 1, x: 6, y: 5 }), inimigo({ id: 2, x: 6, y: 4 }), inimigo({ id: 3, x: 6, y: 6 }),
      inimigo({ id: 4, x: 7, y: 5 })] });
    const p = calcularPrevia(espada(), O, [6, 5], e, ctx({ mapa: mapaAberto() }));
    assert.equal(p.ok, true);
    assert.deepEqual(p.atingidos.map((a) => a.id).sort(), [1, 2, 3]);
    assert.deepEqual(p.tiles.map((t) => t.join(",")).sort(), ["6,4", "6,5", "6,6"]);
    assert.equal(p.resumo, "3 alvos · −21");
  });

  it("ricochete mostra o fator de cada salto (100% / 60% / 40%)", () => {
    const cajado = item({ nome: "Cajado", padrao: "RICOCHETE", padrao_params: { saltos: 2, distancia: 2 }, alcance: 4, valor: 8 });
    const e = estado({ inimigos: [inimigo({ id: 1, x: 7, y: 5, vida: 30 }), inimigo({ id: 2, x: 8, y: 6, vida: 30 }),
      inimigo({ id: 3, x: 9, y: 7, vida: 30 })] });
    const p = calcularPrevia(cajado, O, [7, 5], e, ctx({ classes: [], mapa: mapaAberto() }));
    assert.deepEqual(p.atingidos.map((a) => [a.id, a.valor, a.fator]), [[1, 8, 1], [2, 5, 0.6], [3, 3, 0.4]]);
    assert.equal(p.atingidos[1].texto, "−5 ·60%");
    assert.equal(p.linha, true);
  });

  it("martelo em cruz empurra; batendo na pedra leva +2 e a seta aparece", () => {
    const martelo = item({ nome: "Martelo", padrao: "CRUZ", padrao_params: { empurra: 1 }, valor: 7 });
    const e = estado({ inimigos: [inimigo({ id: 1, x: 6, y: 5, vida: 30 }), inimigo({ id: 2, x: 6, y: 4, vida: 30 })] });
    const p = calcularPrevia(martelo, O, [6, 5], e, ctx({ classes: [], mapa: mapaAberto(12, 12, [[6, 3]]) }));
    const norte = p.movimentos.find((m) => m.id === 2);
    assert.deepEqual([norte.de, norte.para, norte.impacto, norte.puxao], [[6, 4], [6, 4], 2, false]);
    assert.equal(p.atingidos.find((a) => a.id === 2).texto, "−7 +2💥");
    assert.equal(p.atingidos.find((a) => a.id === 2).valor, 9);
    assert.match(p.resumo, /empurra/);
  });

  it("quem cai no golpe não é puxado (o servidor recalcula depois do dano)", () => {
    const chicote = item({ nome: "Chicote", padrao: "UNICO", padrao_params: { puxa: 1 }, alcance: 3, valor: 9 });
    const p = calcularPrevia(chicote, O, [8, 5], estado({ inimigos: [inimigo({ id: 1, x: 8, y: 5, vida: 5 })] }),
      ctx({ classes: [], mapa: mapaAberto() }));
    assert.equal(p.atingidos[0].derruba, true);
    assert.equal(p.movimentos.length, 0);
    const vivo = calcularPrevia(chicote, O, [8, 5], estado({ inimigos: [inimigo({ id: 1, x: 8, y: 5, vida: 50 })] }),
      ctx({ classes: [], mapa: mapaAberto() }));
    assert.deepEqual([vivo.movimentos[0].para, vivo.movimentos[0].puxao], [[7, 5], true]);
  });

  it("flecha atrás da pedra: o motivo diz por quê e marca onde parou", () => {
    const arco = item({ nome: "Arco", padrao: "PROJETIL", alcance: 4 });
    const p = calcularPrevia(arco, O, [8, 5], estado({ inimigos: [inimigo({ id: 1, x: 8, y: 5 })] }),
      ctx({ mapa: mapaAberto(12, 12, [[7, 5]]) }));
    assert.equal(p.ok, false);
    assert.equal(p.motivo, "atrás da parede: o golpe para ali");
    assert.deepEqual(p.bloqueio, [7, 5]);
  });

  it("flecha com aliado no caminho: tem um aliado na linha de tiro", () => {
    const arco = item({ nome: "Arco", padrao: "PROJETIL", alcance: 4 });
    const e = estado({ jogadores: [jogador(), jogador({ id: 8, apelido: "Bia", x: 6, y: 5 })], inimigos: [inimigo({ id: 1, x: 8, y: 5 })] });
    assert.equal(calcularPrevia(arco, O, [8, 5], e, ctx({ mapa: mapaAberto() })).motivo, "tem um aliado na linha de tiro");
  });

  it("fumaça (obstáculo da onda 2) também segura a flecha", () => {
    const arco = item({ nome: "Arco", padrao: "PROJETIL", alcance: 4 });
    const e = estado({ inimigos: [inimigo({ id: 1, x: 8, y: 5 })], obstaculos: [{ x: 7, y: 5, tipo: "FUMACA", rodadas: 2 }] });
    assert.equal(calcularPrevia(arco, O, [8, 5], e, ctx({ mapa: mapaAberto() })).ok, false);
  });

  it("muralha e teleporte valem sem alvo; o teleporte precisa de tile livre", () => {
    const muralha = item({ carta_id: 12, nome: "Muralha de Pedra", tipo_item: "CONSUMIVEL", padrao: "MURALHA",
      padrao_params: { comprimento: 3 }, alcance: 3, valor: 0 });
    const p = calcularPrevia(muralha, O, [7, 5], estado({ inimigos: [] }), ctx({ mapa: mapaAberto() }));
    assert.equal(p.ok, true);
    assert.equal(p.resumo, "ergue uma muralha");
    assert.equal(p.tiles.length, 3);
    const tp = item({ carta_id: 55, nome: "Teleporte", tipo_item: "CONSUMIVEL", padrao: "PONTO", alcance: 4, valor: 0 });
    assert.equal(calcularPrevia(tp, O, [6, 5], estado(), ctx({ mapa: mapaAberto() })).motivo, "precisa de um tile livre");
    assert.equal(calcularPrevia(tp, O, [5, 7], estado(), ctx({ mapa: mapaAberto() })).ok, true);
  });

  it("FORTE soma +3 no ataque; Pedra do Caçador dá +1 de alcance no projétil", () => {
    const eu = jogador({ efeitos: [{ efeito: "FORTE", rodadas: 2 }], bonus: { alcance: 1 } });
    assert.equal(valorBase(item(), GUERREIRO, null, eu), 5 + 2 + 3);
    assert.equal(alcanceReal(item({ padrao: "PROJETIL", alcance: 4 }), GUERREIRO, eu), 5);
    assert.equal(alcanceReal(item({ padrao: "UNICO", alcance: 4 }), GUERREIRO, eu), 4);
  });

  it("no modo tocar, a muralha acende todos os tiles livres do alcance", () => {
    const muralha = item({ carta_id: 12, nome: "Muralha", tipo_item: "CONSUMIVEL", padrao: "MURALHA", padrao_params: { comprimento: 3 },
      alcance: 1, valor: 0 });
    const lista = alvosValidos(muralha, O, estado({ inimigos: [] }), ctx({ mapa: mapaAberto() }), () => true);
    assert.equal(lista.length, 4);
  });
});

describe("prévia = servidor (correções da v3)", () => {
  const mapa = (l = 14, a = 14) => Array.from({ length: a }, () => Array.from({ length: l }, () => 7));
  /** Consumível exatamente como o mochila.py manda hoje: sem padrao/padrao_params. */
  const doServidor = (extra) => completarPadroes({ largura: 6, altura: 4, itens: [item({ tipo_item: "CONSUMIVEL", ...extra })] }).itens[0];
  const dois = () => estado({ inimigos: [inimigo({ id: 10, x: 6, y: 5, vida: 30 }), inimigo({ id: 11, nome: "Lobo", x: 7, y: 5, vida: 30 })] });

  it("consumível sem padrão no JSON ganha o da ficha (arma também); o alcance continua o do servidor", () => {
    const sopro = doServidor({ carta_id: 9, nome: "Sopro Gélido", alcance: 2, valor: 4 });
    assert.deepEqual([sopro.padrao, sopro.padrao_params, sopro.alcance], ["CONE", { comprimento: 3 }, 2]);
    const cha = doServidor({ carta_id: 19, nome: "Chá", categoria: "SUPORTE" });
    assert.equal(cha.padrao, undefined);                                   // sem ficha: área da v2
    assert.equal(doServidor({ carta_id: 6, padrao: "UNICO" }).padrao, "UNICO");   // o servidor manda: vale o dele
  });

  it("Sopro Gélido (cone 3) num tile vazio pega os dois inimigos do cone", () => {
    const sopro = doServidor({ carta_id: 9, nome: "Sopro Gélido", alcance: 2, valor: 4 });
    const p = calcularPrevia(sopro, O, [7, 5], dois(), ctx({ classes: [], mapa: mapa() }));
    assert.equal(p.ok, true);
    assert.deepEqual(p.atingidos.map((a) => a.id).sort(), [10, 11]);
    const vazio = calcularPrevia(sopro, O, [6, 6], estado({ inimigos: [inimigo({ id: 10, x: 7, y: 6 })] }), ctx({ classes: [], mapa: mapa() }));
    assert.equal(vazio.ok, true);
  });

  it("Raio (corrente) salta para o vizinho a 60%; Lança de Gelo (projétil) para no primeiro", () => {
    const raio = doServidor({ carta_id: 6, nome: "Raio", alcance: 3, valor: 10 });
    const p = calcularPrevia(raio, O, [6, 5], dois(), ctx({ classes: [], mapa: mapa() }));
    assert.deepEqual(p.atingidos.map((a) => [a.id, a.fator]), [[10, 1], [11, 0.6]]);
    const lanca = doServidor({ carta_id: 1, nome: "Lança de Gelo", alcance: 4, valor: 6 });
    const q = calcularPrevia(lanca, O, [7, 5], dois(), ctx({ classes: [], mapa: mapa() }));
    assert.deepEqual(q.atingidos.map((a) => a.id), [10]);
  });

  it("Adagas de Arremesso com a Pedra do Caçador alcançam 4 (projétil)", () => {
    const adagas = doServidor({ carta_id: 52, nome: "Adagas de Arremesso", alcance: 3, valor: 3 });
    const e = estado({ jogadores: [jogador({ bonus: { alcance: 1 } })], inimigos: [inimigo({ id: 1, x: 9, y: 5 })] });
    assert.equal(calcularPrevia(adagas, O, [9, 5], e, ctx({ classes: [], mapa: mapa() })).ok, true);
  });

  it("fumaça só segura o que voa: a estocada da Lança passa e acerta", () => {
    const lanca = item({ nome: "Lança", padrao: "ESTOCADA", padrao_params: { comprimento: 2 }, alcance: 2 });
    const e = estado({ inimigos: [inimigo({ id: 1, x: 7, y: 5 })], obstaculos: [{ x: 6, y: 5, tipo: "FUMACA", rodadas: 2 }] });
    const p = calcularPrevia(lanca, O, [7, 5], e, ctx({ mapa: mapa() }));
    assert.equal(p.ok, true);
    assert.deepEqual(p.atingidos.map((a) => a.id), [1]);
    assert.equal(p.bloqueio, null);
  });

  it("o martelo empurra para dentro da fumaça sem impacto; a muralha continua barrando", () => {
    const martelo = item({ nome: "Martelo", padrao: "CRUZ", padrao_params: { empurra: 1 }, valor: 7 });
    const e = (tipo) => estado({ inimigos: [inimigo({ id: 1, x: 6, y: 5, vida: 30 })], obstaculos: [{ x: 7, y: 5, tipo, rodadas: 2 }] });
    const fumaca = calcularPrevia(martelo, O, [6, 5], e("FUMACA"), ctx({ classes: [], mapa: mapa() }));
    assert.deepEqual([fumaca.movimentos[0].para, fumaca.movimentos[0].impacto], [[7, 5], 0]);
    assert.equal(fumaca.atingidos[0].valor, 7);
    const muralha = calcularPrevia(martelo, O, [6, 5], e("MURALHA"), ctx({ classes: [], mapa: mapa() }));
    assert.deepEqual([muralha.movimentos[0].para, muralha.movimentos[0].impacto], [[6, 5], 2]);
  });

  it("resumo de um alvo traz o impacto e diz 'bate' quando ninguém sai do lugar", () => {
    const mangual = item({ nome: "Mangual", padrao: "UNICO", padrao_params: { puxa: 1 }, alcance: 2, valor: 4 });
    const e = estado({ jogadores: [jogador(), jogador({ id: 8, apelido: "Bia", x: 6, y: 5 })], inimigos: [inimigo({ id: 1, nome: "Lobo", x: 7, y: 5, vida: 30 })] });
    const p = calcularPrevia(mangual, O, [7, 5], e, ctx({ classes: [], mapa: mapa() }));
    assert.equal(p.atingidos[0].texto, "−4 +2💥");
    assert.equal(p.resumo, "−6 em Lobo · 💥 bate");
  });

  it("Ressurgir: só em aliado caído (+30% da vida máxima); de pé, o motivo do servidor", () => {
    const ressurgir = doServidor({ carta_id: 59, nome: "Pergaminho de Ressurgir", categoria: "SUPORTE", alcance: 1, valor: 0 });
    const caido = estado({ jogadores: [jogador({ classe_id: 3 }), jogador({ id: 8, apelido: "Caio", x: 6, y: 5, vida: 0, vida_max: 200 })], inimigos: [] });
    const p = calcularPrevia(ressurgir, O, [6, 5], caido, ctx({ mapa: mapa() }));
    assert.equal(p.ok, true);
    assert.equal(p.atingidos[0].texto, "+60 (30%)");
    assert.match(p.resumo, /^\+60 em Caio/);
    const dePe = estado({ jogadores: [jogador(), jogador({ id: 8, apelido: "Ana", x: 6, y: 5, vida: 80 })], inimigos: [] });
    const q = calcularPrevia(ressurgir, O, [6, 5], dePe, ctx({ mapa: mapa() }));
    assert.equal(q.ok, false);
    assert.equal(q.motivo, "Ressurgir só levanta aliado caído");
  });

  it("suporte que não cura: sem Clérigo nem Amuleto do Curandeiro e sem 'vida cheia'", () => {
    const fumaca = doServidor({ carta_id: 61, nome: "Bomba de Fumaça", categoria: "SUPORTE", alcance: 3, valor: 0 });
    const eu = jogador({ classe_id: 3, bonus: { cura: 3 } });
    assert.equal(valorBase(fumaca, CLERIGO, null, eu), 0);
    const e = estado({ jogadores: [eu, jogador({ id: 8, apelido: "Caio", x: 7, y: 5, vida: 68 })], inimigos: [] });
    const p = calcularPrevia(fumaca, O, [7, 5], e, ctx({ mapa: mapa() }));
    assert.equal(p.ok, true);
    assert.ok(p.atingidos.every((a) => a.valor === 0 && !a.texto.startsWith("+")));
    const espelho = doServidor({ carta_id: 62, nome: "Pergaminho do Espelho", categoria: "SUPORTE", alcance: 0, valor: 0 });
    const q = calcularPrevia(espelho, O, O, estado({ jogadores: [eu], inimigos: [] }), ctx({ mapa: mapa() }));
    assert.equal(q.resumo, "você: reflete o próximo");
  });
});
