// Testes de presença da v3 (presenca.ts): "caiu há X", selos do card, quem pode receber um item
// e o texto do Desistir. Rodar em projeto/jogo/cliente:
//   node --experimental-strip-types --no-warnings --import ./src/mochila/testes/resolver.mjs --test src/jogo/presenca.teste.mjs
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { aliadoEm, fraseDesistir, fraseVoltaConexao, itensEmRisco, recebedores, seloDe, tempoFora } from "./presenca.ts";

const AGORA = Date.parse("2026-10-04T12:00:00Z");
const jogador = (extra = {}) => ({ id: 1, apelido: "você", classe_id: 1, classe: "Guerreiro", x: 5, y: 5, vida: 100, escudo: 0,
  acoes: 2, passos: 3, pronto: false, resultado: "EM_JOGO", ...extra });
const estado = (jogadores, extra = {}) => ({ id: 1, regiao_id: 1, regiao: "", situacao: "EM_ANDAMENTO", rodada: 1, fase: "JOGADORES",
  jogadores, inimigos: [], ...extra });

describe("tempo fora", () => {
  it("agora, minutos e horas", () => {
    assert.equal(tempoFora("2026-10-04T11:59:30Z", AGORA), "caiu agora");
    assert.equal(tempoFora("2026-10-04T11:57:00Z", AGORA), "caiu há 3 min");
    assert.equal(tempoFora("2026-10-04T10:55:00Z", AGORA), "caiu há 1 h 05");
  });
  it("sem data (ou data inválida) não mostra nada", () => {
    assert.equal(tempoFora(null, AGORA), null);
    assert.equal(tempoFora("ontem", AGORA), null);
  });
  it("relógio do cliente adiantado não dá tempo negativo", () => {
    assert.equal(tempoFora("2026-10-04T12:01:00Z", AGORA), "caiu agora");
  });
});

describe("selo do card", () => {
  it("cada resultado tem o seu", () => {
    assert.equal(seloDe(jogador({ resultado: "DESISTIU" })), "desistiu");
    assert.equal(seloDe(jogador({ resultado: "ABANDONOU" })), "abandonou");
    assert.equal(seloDe(jogador({ resultado: "EXTRAIU" })), "extraiu");
    assert.equal(seloDe(jogador({ resultado: "MORREU" })), "caiu");
    assert.equal(seloDe(jogador()), null);
  });
});

describe("quem pode receber um item", () => {
  const ana = (extra = {}) => jogador({ id: 2, apelido: "Ana", x: 6, y: 5, ...extra });
  it("só o aliado de pé, na expedição e colado (1 tile, sem diagonal)", () => {
    const e = estado([jogador(), ana(), jogador({ id: 3, apelido: "Bia", x: 6, y: 6 }), jogador({ id: 4, apelido: "Caio", x: 5, y: 4, vida: 0 }),
      jogador({ id: 5, apelido: "Duda", x: 4, y: 5, resultado: "DESISTIU" })]);
    assert.deepEqual(recebedores(e, 1).map((j) => j.apelido), ["Ana"]);
    assert.equal(aliadoEm(e, 1, [6, 5])?.apelido, "Ana");
    assert.equal(aliadoEm(e, 1, [6, 6]), undefined);
  });
  it("no PvPvE, rival colado não recebe", () => {
    const e = estado([jogador({ grupo: 1 }), ana({ grupo: 2 })], { modo: "PVPVE", grupo: 1 });
    assert.deepEqual(recebedores(e, 1), []);
  });
  it("caído não passa nada", () => {
    assert.deepEqual(recebedores(estado([jogador({ vida: 0 }), ana()]), 1), []);
  });
});

describe("Desistir", () => {
  it("conta o loot em risco e diz o que acontece", () => {
    const m = { largura: 6, altura: 4, itens: [{ em_risco: true }, { em_risco: false }, { em_risco: true }] };
    assert.equal(itensEmRisco(m), 2);
    assert.equal(itensEmRisco(null), 0);
    assert.match(fraseDesistir(2), /\(2 itens\) cai num saco no seu tile para o grupo/);
    assert.match(fraseDesistir(1), /\(1 item\)/);
    assert.match(fraseDesistir(0), /nada cai no chão/);
    assert.match(fraseDesistir(3), /Sem penalidade/);
  });
});

describe("conexão no registro", () => {
  it("a 1ª entrada do colega não é 'reconectou'", () => {
    assert.equal(fraseVoltaConexao("qa_bia", false), "qa_bia entrou na partida.");
    assert.equal(fraseVoltaConexao("qa_bia", true), "qa_bia reconectou.");
  });
});
