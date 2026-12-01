// Testes das regras puras do Mapa do Chefe no cliente (node:test, sem navegador).
// Rodar em projeto/jogo/cliente:
//   node --experimental-strip-types --no-warnings --import ./src/mochila/testes/resolver.mjs --test src/jogo/pvpve/testes/pvpve.teste.mjs
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  RastroSacos, alvosJogadores, doMeuGrupo, infoSessao, limiteMare, luzDosTiles, luzNaDistancia, nivelMare, normalizarExtracoes,
  olhos, recemAbertas, rivais, rivaisCaidos, rodadaQueAbre, saidaMaisPerto, setaNaTela, vagasDoGrupo, vereditoAlvo, visivel, capacidadeDoGrupo, corpoEntrada,
} from "../regras.ts";

const jog = (id, grupo, x, y, extra = {}) => ({
  id, apelido: `j${id}`, classe_id: 1, classe: "Guerreiro", x, y, vida: 100, escudo: 0, acoes: 2, passos: 3, pronto: false,
  resultado: "EM_JOGO", grupo, ...extra,
});
const estado = (jogadores, extra = {}) => ({
  id: 1, regiao_id: 1, regiao: "Floresta", situacao: "EM_ANDAMENTO", rodada: 10, fase: "JOGADORES", modo: "PVPVE", grupo: 1,
  visao: 6, jogadores, inimigos: [], chao: [], ...extra,
});
const ATAQUE = { categoria: "ATAQUE" }, SUPORTE = { categoria: "SUPORTE" }, DEFESA = { categoria: "DEFESA" };

describe("grupos", () => {
  it("rival é quem tem outro grupo; sem o campo, é do meu", () => {
    const e = estado([jog(1, 1, 0, 0), jog(2, undefined, 1, 0), jog(3, 2, 2, 0)]);
    assert.equal(doMeuGrupo(e, e.jogadores[1]), true);
    assert.deepEqual(rivais(e).map((j) => j.id), [3]);
  });

  it("fora do PvPvE não existe rival", () => {
    const e = estado([jog(1, 1, 0, 0), jog(3, 2, 2, 0)], { modo: "MASMORRA" });
    assert.deepEqual(rivais(e), []);
  });
});

describe("névoa de guerra", () => {
  it("só membros vivos e em jogo do meu grupo enxergam", () => {
    const e = estado([jog(1, 1, 0, 0), jog(2, 1, 5, 5, { vida: 0 }), jog(3, 1, 9, 9, { resultado: "EXTRAIU" }), jog(4, 2, 3, 3)]);
    assert.deepEqual(olhos(e), [[0, 0]]);
  });

  it("raio 6 em Manhattan, com borda suave depois dele", () => {
    assert.equal(luzNaDistancia(0, 6), 1);
    assert.equal(luzNaDistancia(5, 6), 1);
    assert.ok(luzNaDistancia(6, 6) < 1 && luzNaDistancia(6, 6) > 0.5);       // ainda visto
    assert.ok(luzNaDistancia(7, 6) > luzNaDistancia(8, 6));                   // transição
    assert.ok(luzNaDistancia(8, 6) > 0);
    assert.equal(luzNaDistancia(9, 6), 0);
    assert.equal(luzNaDistancia(Infinity, 6), 0);
  });

  it("mapa de luz: o tile do olho é 1 e o canto longe é névoa", () => {
    const e = estado([jog(1, 1, 0, 0)]);
    const luz = luzDosTiles(e, 16, 16);
    assert.equal(luz[0], 1);
    assert.equal(luz[15 * 16 + 15], 0);
    assert.equal(visivel(e, [3, 3]), true);
    assert.equal(visivel(e, [4, 3]), false);
  });

  it("sem ninguém do grupo de pé, tudo é névoa", () => {
    const e = estado([jog(1, 1, 0, 0, { vida: 0 })]);
    assert.ok(luzDosTiles(e, 8, 8).every((l) => l === 0));
  });
});

describe("alvo PvP", () => {
  const e = estado([jog(1, 1, 5, 5), jog(2, 1, 6, 5), jog(3, 2, 5, 6), jog(4, 2, 9, 9, { vida: 0 })]);

  it("ataque em jogador de outro grupo é válido", () => {
    const v = vereditoAlvo(e, 1, ATAQUE, [5, 6]);
    assert.equal(v.tipo, "valido");
    assert.equal(v.jogador.id, 3);
  });

  it("ataque no próprio grupo (ou em si) é inválido", () => {
    assert.equal(vereditoAlvo(e, 1, ATAQUE, [6, 5]).tipo, "invalido");
    assert.equal(vereditoAlvo(e, 1, ATAQUE, [5, 5]).tipo, "invalido");
  });

  it("defesa e cura só no próprio grupo", () => {
    assert.equal(vereditoAlvo(e, 1, SUPORTE, [6, 5]).tipo, "valido");
    assert.equal(vereditoAlvo(e, 1, DEFESA, [5, 5]).tipo, "valido");
    assert.equal(vereditoAlvo(e, 1, SUPORTE, [5, 6]).tipo, "invalido");
  });

  it("tile vazio, jogador caído ou outro modo: neutro (a cena segue como antes)", () => {
    assert.equal(vereditoAlvo(e, 1, ATAQUE, [0, 0]).tipo, "neutro");
    assert.equal(vereditoAlvo(e, 1, ATAQUE, [9, 9]).tipo, "neutro");
    assert.equal(vereditoAlvo({ ...e, modo: "MASMORRA" }, 1, ATAQUE, [6, 5]).tipo, "neutro");
  });

  it("separa alvos válidos e inválidos no alcance (você mesmo não aparece como inválido no ataque)", () => {
    const alcance = [[5, 5], [6, 5], [5, 6]];
    assert.deepEqual(alvosJogadores(e, 1, ATAQUE, alcance), { validos: [[5, 6]], invalidos: [[6, 5]] });
    assert.deepEqual(alvosJogadores(e, 1, SUPORTE, alcance), { validos: [[5, 5], [6, 5]], invalidos: [[5, 6]] });
    assert.deepEqual(alvosJogadores(e, 1, ATAQUE, [[6, 5]]), { validos: [], invalidos: [[6, 5]] });
  });
});

describe("maré e extrações", () => {
  it("limite da maré: do estado ou deduzido de rodada + restantes", () => {
    assert.equal(limiteMare(estado([], { rodadas_limite: 30 })), 30);
    assert.equal(limiteMare(estado([], { rodada: 10, rodadas_restantes: 21 })), 30);
    assert.equal(limiteMare(estado([])), null);
  });

  it("níveis: calma, subindo (≤10), alerta (≤5) e fim", () => {
    assert.equal(nivelMare(20), "calma");
    assert.equal(nivelMare(10), "subindo");
    assert.equal(nivelMare(5), "alerta");
    assert.equal(nivelMare(1), "alerta");
    assert.equal(nivelMare(0), "fim");
  });

  it("aceita extrações da masmorra ([x, y]) e do PvPvE ({x, y, aberta})", () => {
    const e = estado([], { extracoes: [[1, 2], { x: 3, y: 4, aberta: false }] });
    assert.deepEqual(normalizarExtracoes(e), [{ x: 1, y: 2, aberta: true }, { x: 3, y: 4, aberta: false }]);
  });

  it("rodada em que a fechada abre: a do servidor ou a metade da maré", () => {
    const e = estado([], { rodadas_limite: 30 });
    assert.equal(rodadaQueAbre({ x: 0, y: 0, aberta: false, abre_rodada: 12 }, e), 12);
    assert.equal(rodadaQueAbre({ x: 0, y: 0, aberta: false }, e), 15);
    assert.equal(rodadaQueAbre({ x: 0, y: 0, aberta: true }, e), null);
  });

  it("avisa só as que abriram agora", () => {
    const antes = estado([], { extracoes: [{ x: 1, y: 1, aberta: true }, { x: 9, y: 9, aberta: false }] });
    const agora = estado([], { extracoes: [{ x: 1, y: 1, aberta: true }, { x: 9, y: 9, aberta: true }] });
    assert.deepEqual(recemAbertas(antes, agora), [{ x: 9, y: 9, aberta: true }]);
    assert.deepEqual(recemAbertas(agora, agora), []);
    assert.deepEqual(recemAbertas(undefined, agora), []);
  });

  it("saída aberta mais perto ignora as fechadas", () => {
    const e = estado([], { extracoes: [{ x: 1, y: 0, aberta: false }, { x: 5, y: 5, aberta: true }, { x: 9, y: 9, aberta: true }] });
    assert.deepEqual(saidaMaisPerto(e, [0, 0]), { ex: { x: 5, y: 5, aberta: true }, dist: 10 });
  });

  it("seta na tela segue a projeção isométrica", () => {
    assert.equal(setaNaTela([5, 5], [5, 5]), "●");
    assert.equal(setaNaTela([5, 5], [8, 2]), "→");     // +x −y: direita na tela
    assert.equal(setaNaTela([5, 5], [8, 8]), "↓");     // +x +y: para baixo
    assert.equal(setaNaTela([5, 5], [2, 2]), "↑");
  });
});

describe("sacos e quedas", () => {
  it("lembra onde o jogador caiu e mostra o saco enquanto houver itens lá", () => {
    const r = new RastroSacos();
    r.observar(estado([jog(3, 2, 4, 4)]));
    const caido = estado([jog(3, 2, 20, 31, { vida: 0, resultado: "MORREU" })], { chao: [{ id: 1, carta_id: 1, nome: "x", icone: "", raridade: "RARO", x: 4, y: 4, quantidade: 1 }] });
    r.observar(caido);
    assert.deepEqual(r.tiles(caido), [[4, 4]]);
    const vazio = { ...caido, chao: [] };
    assert.deepEqual(r.tiles(vazio), []);
  });

  it("itens marcados como saco e caídos ainda no mapa também contam", () => {
    const r = new RastroSacos();
    const e = estado([jog(1, 1, 2, 2, { vida: 0 })], { chao: [{ id: 1, carta_id: 1, nome: "x", icone: "", raridade: "RARO", x: 7, y: 7, quantidade: 1, saco: true }] });
    r.observar(e);
    assert.deepEqual(r.tiles(e), [[7, 7], [2, 2]]);
  });

  it("rival caído: vem MORREU ou some deixando itens no tile; quem só saiu da visão não conta", () => {
    const antes = estado([jog(1, 1, 0, 0), jog(3, 2, 4, 4), jog(4, 2, 5, 5)]);
    const agora = estado([jog(1, 1, 0, 0)], { chao: [{ id: 9, carta_id: 1, nome: "x", icone: "", raridade: "COMUM", x: 4, y: 4, quantidade: 1 }] });
    assert.deepEqual(rivaisCaidos(antes, agora).map((j) => j.id), [3]);
    const morto = estado([jog(1, 1, 0, 0), jog(4, 2, 5, 5, { vida: 0, resultado: "MORREU" })]);
    assert.deepEqual(rivaisCaidos(antes, morto).map((j) => j.id), [4]);
  });
});

describe("lobby", () => {
  // formato real do GET /api/lobby (servidor motor/pvpve.sessoes_abertas): grupos[].jogadores é a lista
  // de membros, grupos[].vagas são as vagas LIVRES do grupo e p.vagas as LIVRES na sessão (12 − jogadores)
  const membros = (n, g) => Array.from({ length: n }, (_, i) => ({ apelido: `g${g}j${i}`, classe_id: i + 1 }));
  const grupo = (g, n) => ({ grupo: g, jogadores: membros(n, g), vagas: 3 - n, classes_ocupadas: membros(n, g).map((m) => m.classe_id) });
  const sessao = (extra = {}) => {
    const grupos = extra.grupos ?? [grupo(2, 2), grupo(1, 3)];
    const jogadores = grupos.reduce((t, g) => t + g.jogadores.length, 0);
    return { id: 2028, regiao_id: 1, regiao: "Floresta", criada_por: "qa_ana", rodada: 1, rodadas_limite: 30, segundos_turno: 60,
      jogadores, modo: "PVPVE", vagas: 12 - jogadores, entrada_ate: 3, grupos, grupo_novo: grupos.length < 4,
      classes_ocupadas: [], ...extra };
  };

  it("payload real: grupos ordenados, total numérico e vagas da sessão", () => {
    const s = infoSessao(sessao());
    assert.deepEqual(s.grupos.map((g) => g.grupo), [1, 2]);
    assert.equal(s.total, 5);
    assert.equal(s.vagasTotal, 12);
    assert.equal(s.faltam, 3);
    assert.equal(s.aberta, true);
    assert.equal(s.podeNovoGrupo, true);
  });

  it("sessão recém-criada (1 jogador no grupo azul) aceita entrar no grupo e grupo novo", () => {
    const s = infoSessao(sessao({ grupos: [grupo(1, 1)] }));
    assert.equal(s.total, 1);
    assert.equal(s.vagasTotal, 12);
    assert.equal(s.aberta, true);
    assert.equal(s.podeNovoGrupo, true);
    assert.equal(vagasDoGrupo(s.grupos[0]), 2);
    assert.equal(capacidadeDoGrupo(s.grupos[0]), 3);
  });

  it("entrada fecha depois da 3ª rodada", () => {
    assert.equal(infoSessao(sessao({ rodada: 3 })).faltam, 1);
    const s = infoSessao(sessao({ rodada: 4 }));
    assert.equal(s.aberta, false);
    assert.equal(s.podeNovoGrupo, false);
  });

  it("4 grupos: sem grupo novo; 12 jogadores: fechada", () => {
    const quatro = [1, 2, 3, 4].map((g) => grupo(g, 2));
    assert.equal(infoSessao(sessao({ grupos: quatro })).podeNovoGrupo, false);
    const cheia = [1, 2, 3, 4].map((g) => grupo(g, 3));
    assert.equal(infoSessao(sessao({ grupos: cheia })).aberta, false);
  });

  it("vagas do grupo: o servidor manda as livres", () => {
    assert.equal(vagasDoGrupo(grupo(1, 2)), 1);
    assert.equal(vagasDoGrupo(grupo(1, 3)), 0);
    assert.equal(capacidadeDoGrupo(grupo(1, 3)), 3);
  });

  it("'+ Novo grupo' manda grupo: 'novo' (o servidor ignora campos desconhecidos)", () => {
    assert.deepEqual(corpoEntrada(4, "novo"), { classe_id: 4, grupo: "novo" });
    assert.deepEqual(corpoEntrada(1, 2), { classe_id: 1, grupo: 2 });
  });
});
