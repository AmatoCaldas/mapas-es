// Testes das regras de encaixe e do mock da mochila (node:test, sem dependências).
// Rodar em projeto/jogo/cliente:
//   node --experimental-strip-types --no-warnings --import ./src/mochila/testes/resolver.mjs --test src/mochila/testes/
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  avaliar, cabe, celulas, dimensoes, espacoNaPilha, girarAncora, itemEm, municaoDisponivel, primeiroEspaco,
  RECEITAS_PADRAO, receitaDe, usaveis,
} from "../regras.ts";
import { CARTAS_MOCK, MockMochila } from "../mock.ts";
import { lerForma } from "../forma.ts";
import { motivoForaDoBolso } from "../bolso.ts";
import { faixaDaBorda, passoNaBorda } from "../toque.ts";

describe("rolagem na borda durante o arraste (toque)", () => {
  it("celular deitado: faixa menor e a 2ª linha da grade não rola (playtest 844×390)", () => {
    assert.equal(faixaDaBorda(844), 56);
    assert.ok(faixaDaBorda(390) < 56);
    // barra de toque de ~105 px reservada embaixo; a peça (não o dedo) em y=232, onde fica a 2ª linha
    assert.equal(passoNaBorda(232, 390, 105), 0);
    assert.ok(passoNaBorda(280, 390, 105) > 0);
  });
  it("em cima rola para cima, no meio não rola, e o passo tem teto", () => {
    assert.ok(passoNaBorda(5, 844) < 0);
    assert.equal(passoNaBorda(400, 844), 0);
    assert.ok(passoNaBorda(-300, 844) >= -14);
    assert.ok(passoNaBorda(2000, 844) <= 14);
  });
});
// formas de Tetris (v3) e o componente de quantidade: arquivos próprios, rodam junto
import "./forma.teste.mjs";
import "./quantidade.teste.mjs";

const item = (id, x, y, largura = 1, altura = 1, girado = false, extra = {}) => ({
  id, carta_id: 100 + id, nome: `i${id}`, largura, altura, girado, x, y, quantidade: 1, empilha: 1, tipo_item: "CONSUMIVEL",
  municao: null, ...extra,
});
const mochila = (itens, largura = 6, altura = 4) => ({ largura, altura, itens });

describe("regras de encaixe", () => {
  it("girar troca largura e altura", () => {
    assert.deepEqual(dimensoes({ largura: 1, altura: 3 }, true), { largura: 3, altura: 1 });
    assert.deepEqual(dimensoes({ largura: 2, altura: 3 }, false), { largura: 2, altura: 3 });
  });

  it("células ocupadas seguem o formato girado", () => {
    assert.deepEqual(celulas({ largura: 1, altura: 2 }, true, 3, 1), [[3, 1], [4, 1]]);
  });

  it("avalia livre, ocupada e fora da grade", () => {
    const m = mochila([item(1, 0, 0, 2, 2)]);
    const av = avaliar(m, { largura: 1, altura: 3 }, false, 1, 1);
    assert.equal(av.cabe, false);
    assert.deepEqual(av.celulas.map((c) => c.situacao), ["ocupada", "livre", "livre"]);
    assert.equal(avaliar(m, { largura: 1, altura: 3 }, false, 5, 2).celulas[2].situacao, "fora");
    assert.equal(cabe(m, { largura: 2, altura: 2 }, false, 2, 0), true);
  });

  it("ignora o próprio item (mover para perto de onde estava)", () => {
    const m = mochila([item(1, 0, 0, 2, 2)]);
    assert.equal(cabe(m, { largura: 2, altura: 2 }, false, 1, 0, 1), true);
    assert.equal(itemEm(m, 1, 1)?.id, 1);
    assert.equal(itemEm(m, 1, 1, 1), null);
  });

  it("primeiro espaço tenta girar quando a orientação pedida não cabe", () => {
    const m = mochila([item(1, 0, 1, 6, 1)], 6, 2);       // sobra só a linha de cima
    assert.deepEqual(primeiroEspaco(m, { largura: 1, altura: 2 }), { x: 0, y: 0, rotacao: 1, girado: true });
    assert.equal(primeiroEspaco(m, { largura: 2, altura: 2 }), null);
  });

  it("a célula segurada gira junto (90° horário)", () => {
    // espada 1×3 segurada pela ponta de baixo (0,2) → deitada, a mesma ponta vira (0,0)
    assert.deepEqual(girarAncora({ largura: 1, altura: 3 }, false, 0, 2), { ax: 0, ay: 0 });
    assert.deepEqual(girarAncora({ largura: 1, altura: 3 }, false, 0, 0), { ax: 2, ay: 0 });
  });

  it("pilha: só mesma carta, com espaço", () => {
    const alvo = { ...item(2, 0, 0), carta_id: 24, quantidade: 10, empilha: 12 };
    assert.equal(espacoNaPilha({ id: 9, carta_id: 24 }, alvo), 2);
    assert.equal(espacoNaPilha({ id: 9, carta_id: 25 }, alvo), 0);
    assert.equal(espacoNaPilha({ id: 2, carta_id: 24 }, alvo), 0);   // ele mesmo
  });

  it("receita é par não ordenado", () => {
    assert.equal(receitaDe(RECEITAS_PADRAO, 36, 35)?.resultado, 38);
    assert.equal(receitaDe(RECEITAS_PADRAO, 40, 24)?.resultado, 25);
    assert.equal(receitaDe(RECEITAS_PADRAO, 3, 23), null);
  });

  it("conta munição da família e ordena os usáveis (armas primeiro)", () => {
    const m = mochila([
      item(1, 0, 0, 1, 1, false, { tipo_item: "MUNICAO", municao: "FLECHA", quantidade: 7 }),
      item(2, 1, 0, 1, 1, false, { tipo_item: "MUNICAO", municao: "FLECHA", quantidade: 3 }),
      item(3, 2, 0, 1, 1, false, { tipo_item: "CONSUMIVEL" }),
      item(4, 3, 0, 1, 3, false, { tipo_item: "ARMA", municao: "FLECHA" }),
      item(5, 4, 0, 1, 1, false, { tipo_item: "TESOURO" }),
    ]);
    assert.equal(municaoDisponivel(m, "FLECHA"), 10);
    assert.equal(municaoDisponivel(m, "VIROTE"), 0);
    assert.deepEqual(usaveis(m).map((i) => i.id), [4, 3]);
  });
});

describe("catálogo do mock (contrato v3 §5)", () => {
  const carta = (id) => CARTAS_MOCK.find((c) => c.carta_id === id);

  it("tem os itens 1–75 com ícones únicos, forma válida e caixa derivada da forma", () => {
    assert.equal(CARTAS_MOCK.length, 75);
    assert.deepEqual(CARTAS_MOCK.map((c) => c.carta_id), Array.from({ length: 75 }, (_, i) => i + 1));
    assert.equal(new Set(CARTAS_MOCK.map((c) => c.icone)).size, 75);
    for (const c of CARTAS_MOCK) {
      const cel = lerForma(c.forma);
      assert.ok(cel, `${c.nome}: forma ${c.forma}`);
      assert.equal(c.largura, Math.max(...cel.map(([x]) => x)) + 1, c.nome);
      assert.equal(c.altura, c.forma.split("/").length, c.nome);
    }
    assert.equal(carta(47).preco, 800);
    assert.equal(carta(33).preco, 200);
    assert.equal(carta(75).preco, 900);
  });

  it("formas do catálogo: Machado em L, Martelo em T, Lança em I, Coroa em U, Égide em cruz", () => {
    assert.equal(carta(32).forma, "#./##");
    assert.equal(carta(5).forma, "###/.#.");
    assert.equal(carta(31).forma, "#/#/#/#");
    assert.equal(carta(47).forma, "#.#/###");
    assert.equal(carta(16).forma, ".#./###/.#.");
    assert.equal(carta(74).forma, "####");
  });

  it("raridade pesa no espaço: lendários ocupam mais que comuns, em média", () => {
    const media = (r) => {
      const cs = CARTAS_MOCK.filter((c) => c.raridade === r && c.tipo_item !== "CONSUMIVEL" && c.tipo_item !== "MUNICAO");
      return cs.reduce((s, c) => s + lerForma(c.forma).length, 0) / cs.length;
    };
    assert.ok(media("LENDARIO") > media("COMUM"), `${media("LENDARIO")} > ${media("COMUM")}`);
  });

  it("tipos novos: amuletos e material", () => {
    assert.deepEqual(CARTAS_MOCK.filter((c) => c.tipo_item === "AMULETO").map((c) => c.carta_id), [68, 69, 70, 71, 72]);
    assert.equal(carta(66).tipo_item, "MATERIAL");
    assert.equal(carta(67).municao, "FLECHA");
  });
});

describe("motor do mock (imita o servidor)", () => {
  const novo = () => new MockMochila();
  const naMochila = (m, carta) => m.mochila().itens.find((i) => i.carta_id === carta);
  const noBau = (m, carta) => m.estado().bau.find((i) => i.carta_id === carta);

  it("kit inicial cabe na mochila 6×4", () => {
    const m = novo();
    assert.deepEqual(m.mochila().itens.map((i) => i.carta_id).sort((a, b) => a - b), [3, 11, 23, 24, 35, 39]);
  });

  it("recusa sobreposição (RN19) e saída da grade (RN20)", () => {
    const m = novo();
    const coroa = noBau(m, 47);                                  // U: #.#/###
    assert.throws(() => m.mover(coroa.id, "MOCHILA", 0, 0, 0), /RN19/);
    assert.throws(() => m.mover(coroa.id, "MOCHILA", 4, 2, 0), /RN20/);
    m.mover(coroa.id, "MOCHILA", 2, 2, 0);                       // embaixo do escudo
    assert.deepEqual([naMochila(m, 47).x, naMochila(m, 47).y], [2, 2]);
    assert.deepEqual(naMochila(m, 47).celulas, [[2, 2], [4, 2], [2, 3], [3, 3], [4, 3]]);
  });

  it("gira em 4 direções: o L de cabeça para baixo encaixa no buraco do outro", () => {
    const m = new MockMochila(false);
    const a = m.criar(32, "BAU");
    const b = m.criar(32, "BAU");
    m.mover(a.id, "MOCHILA", 0, 0, 0);                           // #. / ## → (0,0) (0,1) (1,1)
    m.mover(b.id, "MOCHILA", 1, 0, 2);                           // 180°: ## / .# → (1,0) (2,0) (2,1): as caixas se cruzam
    assert.deepEqual(m.mochila().itens.find((i) => i.id === b.id).celulas, [[1, 0], [2, 0], [2, 1]]);
    assert.throws(() => m.mover(m.criar(54, "BAU").id, "MOCHILA", 0, 0, 0), /RN19/);   // a 3ª peça já não entra
  });

  it("encaixe automático tenta as 4 rotações", () => {
    const m = new MockMochila(false);
    m.largura = 2; m.altura = 4;
    const tapecaria = m.criar(74, "BAU");                        // #### não cabe deitada numa mochila 2×4…
    m.mover(tapecaria.id, "MOCHILA");
    assert.equal(naMochila(m, 74).rotacao, 1);                   // …em pé, sim
    const t = new MockMochila(false);
    t.largura = 3; t.altura = 2;
    t.criar(45, "MOCHILA", 1, 0, 0);                             // um rubi no canto
    t.mover(t.criar(5, "BAU").id, "MOCHILA");                    // Martelo em T: só cabe de cabeça para baixo
    assert.deepEqual([naMochila(t, 5).rotacao, naMochila(t, 5).celulas], [2, [[1, 0], [0, 1], [1, 1], [2, 1]]]);
    assert.throws(() => t.mover(t.criar(46, "BAU").id, "MOCHILA"), /RN20/);
  });

  it("move do baú para a mochila e gira (rotação 1 = girado)", () => {
    const m = novo();
    const pocao = noBau(m, 17);
    m.mover(pocao.id, "MOCHILA", 0, 3, 1);                       // 1×2 deitada na última linha
    assert.deepEqual([naMochila(m, 17).x, naMochila(m, 17).y, naMochila(m, 17).rotacao, naMochila(m, 17).girado], [0, 3, 1, true]);
    m.mover(pocao.id, "MOCHILA", 0, 3, true);                    // `girado` da v2 ainda vale
    assert.equal(naMochila(m, 17).rotacao, 1);
  });

  it("empilha até o limite e deixa o resto (RN22)", () => {
    const m = novo();
    const flechas = noBau(m, 24);                                // ×6 no baú; ×10 na mochila (pilha 12)
    const pilha = naMochila(m, 24);
    m.mover(flechas.id, "MOCHILA", pilha.x, pilha.y, pilha.girado);
    assert.equal(naMochila(m, 24).quantidade, 12);
    assert.equal(noBau(m, 24).quantidade, 4);
    assert.throws(() => m.mover(noBau(m, 24).id, "MOCHILA", pilha.x, pilha.y, false), /RN22/);
  });

  it("combina ervas: verde + vermelha → mistura vermelha", () => {
    const m = novo();
    const vermelha = noBau(m, 36);
    m.combinar(vermelha.id, naMochila(m, 35).id);
    assert.equal(naMochila(m, 38)?.quantidade, 1);
    assert.equal(naMochila(m, 35).quantidade, 1);
    assert.equal(noBau(m, 36).quantidade, 1);
  });

  it("combina 2 unidades da mesma pilha (verde ×2 → mistura verde) no lugar dela", () => {
    const m = novo();
    const verde = naMochila(m, 35);
    m.combinar(verde.id, verde.id);
    assert.equal(naMochila(m, 35), undefined);
    assert.deepEqual([naMochila(m, 37).x, naMochila(m, 37).y], [verde.x, verde.y]);
  });

  it("recusa combinar o que não tem receita", () => {
    const m = novo();
    assert.throws(() => m.combinar(naMochila(m, 3).id, naMochila(m, 23).id), /não combina/);
  });

  it("mochila cheia: pegar sem espaço devolve false e o item fica no chão", () => {
    const m = novo();
    m.encher(45);
    const coroa = m.criar(47, "CHAO", 1);
    assert.equal(m.pegar(coroa.id), false);
    assert.equal(m.chaoAqui().length, 1);
    m.descartar(naMochila(m, 3).id, true);                       // larga a espada (1×3)…
    m.descartar(naMochila(m, 23).id, true);                      // …e o arco (1×3): abre 2×3
    assert.equal(m.pegar(coroa.id, 0, 0, 1), true);              // a coroa (U, 3×2) só cabe em pé: rotação 1
    assert.equal(naMochila(m, 47).em_risco, true);
  });

  it("arma à distância gasta munição (RN21); corpo a corpo não", () => {
    const m = novo();
    m.lancar(naMochila(m, 23).id);
    assert.equal(naMochila(m, 24).quantidade, 9);
    m.lancar(naMochila(m, 3).id);
    assert.ok(naMochila(m, 3));
  });

  it("sem munição da família, a arma é recusada", () => {
    const m = novo();
    const cajado = noBau(m, 29);
    m.descartar(naMochila(m, 3).id, true);
    m.mover(cajado.id, "MOCHILA", 0, 0, 0);                      // I de 4 em pé onde estava a espada

    assert.throws(() => m.lancar(cajado.id), /RN21/);
  });

  it("consumível perde 1 e some no fim; tesouro não se lança", () => {
    const m = novo();
    m.lancar(naMochila(m, 39).id);
    assert.equal(naMochila(m, 39), undefined);
    assert.throws(() => m.lancar(noBau(m, 45).id), /não pode ser lançado/);
  });

  it("no acampamento descarta da mochila ou do baú, direto (como o servidor)", () => {
    const m = novo();
    m.descartar(naMochila(m, 3).id, false);
    assert.equal(naMochila(m, 3), undefined);
    const rubi = noBau(m, 45);
    m.descartar(rubi.id, false);
    assert.equal(noBau(m, 45), undefined);
  });

  it("bolso seguro: só comprado, só 1 célula e um item só (RN20)", () => {
    const m = novo();
    m.temBolso = false;
    assert.throws(() => m.mover(noBau(m, 45).id, "BOLSO"), /ainda não tem o bolso/);
    m.temBolso = true;
    assert.throws(() => m.mover(noBau(m, 17).id, "BOLSO"), /1 célula/);           // Poção de Vida é #/#
    m.mover(noBau(m, 45).id, "BOLSO");
    assert.equal(m.estado().bolso?.carta_id, 45);
    assert.equal(m.estado().tem_bolso, true);
    assert.throws(() => m.mover(noBau(m, 36).id, "BOLSO"), /ocupado/);
    m.mover(m.estado().bolso.id, "MOCHILA");                                       // sai do bolso para a mochila
    assert.equal(m.estado().bolso, null);
  });

  it("baú: cada pilha ocupa uma casa e cheio recusa com o texto do servidor", () => {
    const m = novo();
    m.bauCapacidade = m.estado().bau.length;
    assert.throws(() => m.mover(naMochila(m, 24).id, "BAU"), /RN20: o baú está cheio/);
  });
});

describe("bolso seguro (prévia no cliente)", () => {
  const um = { id: 1, largura: 1, altura: 1, forma: "#" };
  it("cabe item de 1 célula num bolso comprado e vazio", () => {
    assert.equal(motivoForaDoBolso(um, true, null), null);
    assert.equal(motivoForaDoBolso(um, true, { id: 1 }), null);          // é ele mesmo
  });
  it("recusa com o motivo: sem bolso, forma grande, ocupado", () => {
    assert.match(motivoForaDoBolso(um, false, null), /Mercador/);
    assert.match(motivoForaDoBolso({ id: 2, largura: 1, altura: 2, forma: "#/#" }, true, null), /1 célula/);
    assert.match(motivoForaDoBolso(um, true, { id: 9 }), /ocupado/);
  });
});
