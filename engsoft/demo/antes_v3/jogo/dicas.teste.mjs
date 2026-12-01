// Testes das regras das dicas (jogo/dicas-regras.ts), sem navegador.
// Rodar em projeto/jogo/cliente:
//   node --experimental-strip-types --no-warnings --import ./src/mochila/testes/resolver.mjs --test src/jogo/dicas.teste.mjs
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  ALERTA_TIMER_S, dicaMochilaCheia, dicaTimer, dicasDoEstado, euEmJogo, lerMemoria, maisPerto,
} from "./dicas-regras.ts";

const EU = 7;
const SEM_PONTOS = { escadas: [], extracoes: [] };

function jogador(extra = {}) {
  return { id: EU, apelido: "eu", classe_id: 1, classe: "Guerreiro", x: 5, y: 5, vida: 100, escudo: 0, acoes: 2, passos: 4, pronto: false, ...extra };
}
function estado(extra = {}, eu = {}) {
  return {
    id: 1, regiao_id: 1, regiao: "Floresta", situacao: "EM_ANDAMENTO", rodada: 1, fase: "JOGADORES",
    jogadores: [jogador(eu)], inimigos: [], chao: [], baus: [], ...extra,
  };
}
function inimigo(extra = {}) {
  return { id: 50, tipo: 1, nome: "Goblin", x: 8, y: 5, vida: 10, vida_maxima: 10, dano: 3, ...extra };
}
const ids = (lista) => lista.map((d) => d.id);

describe("primeira partida: andar → usar item → terminar turno", () => {
  it("começa pelo andar, ancorado no próprio personagem", () => {
    const [d] = dicasDoEstado(estado(), EU, new Set(), SEM_PONTOS);
    assert.equal(d.id, "andar");
    assert.deepEqual(d.ancora, { tipo: "tile", tile: [5, 5], lado: "cima" });
  });

  it("depois de andar vem usar item (na barra) e então terminar turno (no botão)", () => {
    const usar = dicasDoEstado(estado(), EU, new Set(["andar"]), SEM_PONTOS)[0];
    assert.equal(usar.id, "usar_item");
    assert.equal(usar.ancora.seletor, "#hud-mao");
    const fim = dicasDoEstado(estado(), EU, new Set(["andar", "usar_item"]), SEM_PONTOS)[0];
    assert.equal(fim.id, "terminar_turno");
    assert.equal(fim.ancora.seletor, "#btn-pronto");
  });

  it("nada da sequência fora da minha vez, já pronto ou caído", () => {
    assert.deepEqual(ids(dicasDoEstado(estado({ fase: "INIMIGOS" }), EU, new Set(), SEM_PONTOS)), []);
    assert.deepEqual(ids(dicasDoEstado(estado({}, { pronto: true }), EU, new Set(), SEM_PONTOS)), []);
    assert.deepEqual(ids(dicasDoEstado(estado({}, { vida: 0 }), EU, new Set(), SEM_PONTOS)), []);
  });

  it("partida encerrada, jogador que extraiu ou que não está na partida: nenhuma dica", () => {
    assert.deepEqual(dicasDoEstado(estado({ situacao: "VITORIA" }), EU, new Set(), SEM_PONTOS), []);
    assert.deepEqual(dicasDoEstado(estado({}, { resultado: "EXTRAIU" }), EU, new Set(), SEM_PONTOS), []);
    assert.deepEqual(dicasDoEstado(estado(), 999, new Set(), SEM_PONTOS), []);
    assert.equal(euEmJogo(estado({}, { resultado: "MORREU" }), EU), null);
  });
});

describe("perigo vem primeiro", () => {
  it("telegrafia sobre o meu tile: 'Saia da área!' apontando para mim, acima de tudo", () => {
    const e = estado({ inimigos: [inimigo({ telegrafia: { tiles: [[5, 5], [6, 5]], dano: 9, efeito: null } })] });
    const [d] = dicasDoEstado(e, EU, new Set(), SEM_PONTOS);
    assert.equal(d.id, "telegrafia");
    assert.equal(d.titulo, "Saia da área!");
    assert.equal(d.tom, "perigo");
    assert.deepEqual(d.ancora.tile, [5, 5]);
    assert.match(d.texto, /−9 de vida/);
  });

  it("telegrafia perto mas fora de mim: aponta para o tile marcado mais próximo", () => {
    const e = estado({ inimigos: [inimigo({ telegrafia: { tiles: [[9, 9], [7, 5]], dano: 4, efeito: null } })] });
    const [d] = dicasDoEstado(e, EU, new Set(), SEM_PONTOS);
    assert.equal(d.titulo, "Ataque marcado");
    assert.deepEqual(d.ancora, { tipo: "tile", tile: [7, 5], lado: "baixo" });
  });

  it("telegrafia muito longe ou de inimigo morto não incomoda", () => {
    const longe = estado({ inimigos: [inimigo({ telegrafia: { tiles: [[30, 30]], dano: 4, efeito: null } })] });
    assert.ok(!ids(dicasDoEstado(longe, EU, new Set(), SEM_PONTOS)).includes("telegrafia"));
    const morto = estado({ inimigos: [inimigo({ vida: 0, telegrafia: { tiles: [[5, 5]], dano: 4, efeito: null } })] });
    assert.ok(!ids(dicasDoEstado(morto, EU, new Set(), SEM_PONTOS)).includes("telegrafia"));
  });

  it("efeito de estado no meu personagem explica o efeito e quanto dura", () => {
    const e = estado({}, { efeitos: [{ efeito: "VENENO", rodadas: 3 }] });
    const d = dicasDoEstado(e, EU, new Set(), SEM_PONTOS).find((x) => x.id === "efeito");
    assert.match(d.texto, /envenenado/);
    assert.match(d.texto, /3 rodadas/);
    assert.equal(dicasDoEstado(e, EU, new Set(), SEM_PONTOS)[0].id, "efeito");   // acima do andar
  });

  it("chefe vulnerável: ancora no bloco 2×2 do chefe", () => {
    const chefe = inimigo({ id: 9, nome: "Rei Goblin", chefe: true, tamanho: 2, x: 6, y: 6, vida: 80, vulneravel: 1 });
    const [d] = dicasDoEstado(estado({ inimigos: [chefe] }), EU, new Set(), SEM_PONTOS);
    assert.equal(d.id, "chefe_vulneravel");
    assert.equal(d.ancora.tamanho, 2);
    assert.match(d.texto, /×1,5/);
    assert.match(d.texto, /1 rodada:/);
  });
});

describe("mundo: chão, baú, escada e extração", () => {
  const vistos = new Set(["andar", "usar_item", "terminar_turno"]);

  it("item no chão e baú fechado por perto; baú aberto não conta", () => {
    const e = estado({
      chao: [{ id: 1, carta_id: 24, nome: "Flecha", icone: "flecha", raridade: "COMUM", x: 6, y: 6, quantidade: 3 }],
      baus: [{ id: 2, x: 4, y: 4, aberto: false, raridade: "RARO" }, { id: 3, x: 5, y: 6, aberto: true, raridade: "COMUM" }],
    });
    const lista = dicasDoEstado(e, EU, vistos, SEM_PONTOS);
    assert.deepEqual(ids(lista), ["bau", "item_chao"]);
    assert.deepEqual(lista[0].ancora.tile, [4, 4]);
  });

  it("escada e extração só na masmorra e só quando estão perto", () => {
    const pontos = { escadas: [[7, 5]], extracoes: [[5, 9]] };
    assert.deepEqual(ids(dicasDoEstado(estado(), EU, vistos, pontos)), []);
    const m = estado({ modo: "MASMORRA" });
    assert.deepEqual(ids(dicasDoEstado(m, EU, vistos, pontos)), ["extracao", "escada"]);
    assert.deepEqual(ids(dicasDoEstado(m, EU, vistos, { escadas: [[15, 15]], extracoes: [] })), []);
  });

  it("extração do último andar avisa que só abre com o chefe derrotado", () => {
    const chefe = inimigo({ chefe: true, tamanho: 2, x: 12, y: 12, vida: 50 });
    const m = estado({ modo: "MASMORRA", extracao_apos_chefe: true, inimigos: [chefe] });
    const d = dicasDoEstado(m, EU, vistos, { escadas: [], extracoes: [[6, 6]] }).find((x) => x.id === "extracao");
    assert.match(d.texto, /só abre com o chefe derrotado/);
  });

  it("dica já vista não volta", () => {
    const e = estado({ baus: [{ id: 2, x: 4, y: 4, aberto: false, raridade: "RARO" }] });
    assert.deepEqual(ids(dicasDoEstado(e, EU, new Set([...vistos, "bau"]), SEM_PONTOS)), []);
  });

  it("pings só com grupo, a partir da 2ª rodada", () => {
    const outro = { ...jogador(), id: 8, apelido: "colega" };
    assert.ok(!ids(dicasDoEstado(estado({ rodada: 2 }), EU, vistos, SEM_PONTOS)).includes("pings"));
    const grupo = estado({ rodada: 2, jogadores: [jogador(), outro] });
    assert.deepEqual(ids(dicasDoEstado(grupo, EU, vistos, SEM_PONTOS)), ["pings"]);
  });
});

describe("relógio e mochila cheia", () => {
  it("timer só nos últimos segundos da minha vez", () => {
    const e = estado();
    assert.equal(dicaTimer(ALERTA_TIMER_S, e, EU).id, "timer");
    assert.equal(dicaTimer(ALERTA_TIMER_S + 1, e, EU), null);
    assert.equal(dicaTimer(0, e, EU), null);
    assert.equal(dicaTimer(null, e, EU), null);
    assert.equal(dicaTimer(5, estado({}, { pronto: true }), EU), null);
    assert.equal(dicaTimer(5, null, EU), null);
  });

  it("ausente posto pronto pelo servidor ainda está na vez (pode agir e voltar)", () => {
    assert.equal(dicaTimer(5, estado({}, { pronto: true, ausente: true }), EU).id, "timer");
  });

  it("no Mapa do Chefe a dica do relógio não oferece 'sem limite'", () => {
    const d = dicaTimer(5, estado({ modo: "PVPVE" }), EU);
    assert.ok(!d.texto.includes("sem limite"));
    assert.ok(d.texto.includes("30 s"));
    assert.ok(dicaTimer(5, estado({ modo: "MASMORRA" }), EU).texto.includes("sem limite"));
  });

  it("mochila cheia escapa o nome do item (vem do servidor)", () => {
    const d = dicaMochilaCheia("<img src=x>");
    assert.ok(!d.texto.includes("<img"));
    assert.equal(d.ancora.seletor, ".mc-sobreposto:not(.oculta) .mc-faixa-dica");
  });
});

describe("memória (localStorage)", () => {
  it("lê o formato salvo e descarta lixo", () => {
    assert.deepEqual(lerMemoria('{"vistas":["andar","bau","andar","xyz",3],"desligadas":true}'), { vistas: ["andar", "bau"], desligadas: true });
    assert.deepEqual(lerMemoria("{quebrado"), { vistas: [], desligadas: false });
    assert.deepEqual(lerMemoria(null), { vistas: [], desligadas: false });
    assert.deepEqual(lerMemoria('{"vistas":"andar","desligadas":"sim"}'), { vistas: [], desligadas: false });
  });

  it("maisPerto respeita o limite de distância", () => {
    assert.deepEqual(maisPerto([0, 0], [[3, 3], [1, 0]], (p) => p), [1, 0]);
    assert.equal(maisPerto([0, 0], [[9, 9]], (p) => p, 5), null);
  });
});

describe("toque (celular): sem mouse nem teclado", () => {
  const SEM_TECLADO = /mouse|<kbd>|clique|Alt\+/i;
  it("o passo a passo, baú, escada, extração e pings falam de tocar", () => {
    const vistas = [new Set(), new Set(["andar"]), new Set(["andar", "usar_item"])];
    for (const v of vistas) {
      const [d] = dicasDoEstado(estado(), EU, v, SEM_PONTOS, true);
      assert.doesNotMatch(d.texto, SEM_TECLADO, d.id);
    }
    const mundo = estado({ modo: "MASMORRA", rodada: 3, baus: [{ id: 1, x: 6, y: 5, aberto: false, raridade: "RARO" }],
      jogadores: [jogador(), jogador({ id: 8, apelido: "Bia", x: 9, y: 9 })] });
    const todas = dicasDoEstado(mundo, EU, new Set(["andar", "usar_item", "terminar_turno"]),
      { escadas: [[4, 5]], extracoes: [[5, 7]] }, true);
    assert.ok(todas.length >= 4);
    for (const d of todas) assert.doesNotMatch(d.texto, SEM_TECLADO, d.id);
    assert.doesNotMatch(dicaMochilaCheia("Pá", true).texto, SEM_TECLADO);
  });
  it("no PC o texto continua o de mouse e teclado", () => {
    assert.match(dicasDoEstado(estado(), EU, new Set(), SEM_PONTOS)[0].texto, /mouse/);
    assert.match(dicaMochilaCheia("Pá").texto, /<kbd>R<\/kbd>/);
  });
});
