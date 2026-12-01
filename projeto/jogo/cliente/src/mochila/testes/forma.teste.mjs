// Formas de Tetris da mochila (contrato v3 §2) e regras de encaixe célula a célula (node:test).
// Roda junto com mochila.teste.mjs (npm run testar).
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  bordas, celulaCentral, celulaFinal, celulaInicial, celulasEm, formaBase, formaGirada, girar90, girarPonto, lerForma,
  normalizarRotacao, rotacaoDe, rotacoesDistintas, tamanhoForma,
} from "../forma.ts";
import { avaliar, cabe, celulasDoItem, girarAncora, girarNoLugar, itemEm, primeiroEspaco } from "../regras.ts";

const L = { largura: 2, altura: 2, forma: "#./##" };               // Machado
const T = { largura: 3, altura: 2, forma: "###/.#." };             // Martelo
const ordenar = (c) => [...c].sort((a, b) => a[1] - b[1] || a[0] - b[0]);
const peca = (id, forma, x, y, rotacao = 0, extra = {}) => {
  const base = formaBase({ largura: 1, altura: 1, forma });
  return { id, carta_id: 500 + id, nome: `p${id}`, forma, largura: base.largura, altura: base.altura, rotacao, girado: rotacao % 2 === 1,
    x, y, quantidade: 1, empilha: 1, tipo_item: "ARMA", municao: null, ...extra };
};

describe("forma: leitura e rotação", () => {
  it("lê a notação do contrato (# ocupada, . vazia, / quebra a linha)", () => {
    assert.deepEqual(lerForma("#./##"), [[0, 0], [0, 1], [1, 1]]);
    assert.deepEqual(lerForma("#/#/#/#"), [[0, 0], [0, 1], [0, 2], [0, 3]]);
    assert.deepEqual(formaBase(T), { celulas: [[0, 0], [1, 0], [2, 0], [1, 1]], largura: 3, altura: 2 });
  });

  it("recusa forma malformada e cai no retângulo da v2", () => {
    assert.equal(lerForma("##/#"), null);          // linhas de tamanhos diferentes
    assert.equal(lerForma("#x"), null);
    assert.equal(lerForma("../.."), null);         // nenhuma célula
    assert.deepEqual(formaBase({ largura: 2, altura: 1, forma: "zz" }).celulas, [[0, 0], [1, 0]]);
    assert.deepEqual(formaBase({ largura: 1, altura: 3 }).celulas, [[0, 0], [0, 1], [0, 2]]);
  });

  it("girar 90° horário: (x, y) numa caixa L×A vira (A−1−y, x)", () => {
    assert.deepEqual(girar90({ celulas: [[0, 0], [0, 1], [1, 1]], largura: 2, altura: 2 }),
      { celulas: [[0, 0], [1, 0], [0, 1]], largura: 2, altura: 2 });
    const t1 = formaGirada(T, 1);
    assert.deepEqual([t1.largura, t1.altura], [2, 3]);
    assert.deepEqual(t1.celulas, ordenar([[1, 0], [0, 1], [1, 1], [1, 2]]));     // T apontando para a esquerda
    assert.deepEqual(formaGirada(T, 2).celulas, ordenar([[1, 0], [0, 1], [1, 1], [2, 1]]));
  });

  it("4 rotações voltam ao começo; rotação aceita boolean e qualquer inteiro", () => {
    assert.deepEqual(formaGirada(T, 4), formaGirada(T, 0));
    assert.equal(normalizarRotacao(true), 1);
    assert.equal(normalizarRotacao(false), 0);
    assert.equal(normalizarRotacao(-1), 3);
    assert.equal(normalizarRotacao(6), 2);
    assert.equal(rotacaoDe({ girado: true }), 1);
    assert.equal(rotacaoDe({ girado: true, rotacao: 2 }), 2);      // a v3 manda
  });

  it("células absolutas e tamanho", () => {
    assert.deepEqual(celulasEm(L, 0, 3, 1), [[3, 1], [3, 2], [4, 2]]);
    assert.equal(tamanhoForma({ largura: 3, altura: 3, forma: "###/.#./.#." }), 5);
  });

  it("rotações distintas: quadrado e cruz só têm 1; I tem 2; L tem 4", () => {
    assert.deepEqual(rotacoesDistintas({ largura: 2, altura: 2, forma: "##/##" }), [0]);
    assert.deepEqual(rotacoesDistintas({ largura: 3, altura: 3, forma: ".#./###/.#." }), [0]);
    assert.deepEqual(rotacoesDistintas({ largura: 1, altura: 4, forma: "#/#/#/#" }, 1), [1, 2]);
    assert.deepEqual(rotacoesDistintas(L, 2), [2, 3, 0, 1]);
  });

  it("contorno: só os lados expostos (o L de 3 tem 8)", () => {
    assert.equal(bordas(formaBase(L)).length, 8);
    assert.equal(bordas(formaBase({ largura: 2, altura: 2, forma: "##/##" })).length, 8);
    assert.equal(bordas(formaBase({ largura: 1, altura: 1, forma: "#" })).length, 4);
  });

  it("onde vão as iniciais e os selos", () => {
    assert.deepEqual(celulaCentral(formaBase(T)), [1, 0]);
    assert.deepEqual(celulaInicial(formaBase({ largura: 3, altura: 2, forma: ".##/##." })), [1, 0]);
    assert.deepEqual(celulaFinal(formaBase({ largura: 2, altura: 3, forma: "#./##/#." })), [0, 2]);
  });

  it("ponto de pega gira junto com a peça", () => {
    // segurando a ponta de baixo da espada (0.5, 2.5) → deitada, a mesma ponta fica à esquerda
    assert.deepEqual(girarPonto(0.5, 2.5, 3), { ax: 0.5, ay: 0.5 });
    assert.deepEqual(girarAncora({ largura: 1, altura: 3 }, 0, 0, 2), { ax: 0, ay: 0 });
  });
});

describe("encaixe célula a célula (RN19 nova)", () => {
  it("as caixas podem se cruzar; as células, não", () => {
    const m = { largura: 3, altura: 2, itens: [peca(1, "#./##", 0, 0)] };       // (0,0) (0,1) (1,1)
    assert.equal(cabe(m, { largura: 2, altura: 2, forma: "#./##" }, 2, 1, 0), true);    // ## / .# em (1,0)
    assert.equal(cabe(m, { largura: 2, altura: 2, forma: "#./##" }, 0, 1, 0), false);
    assert.equal(itemEm(m, 1, 0), null);                                         // buraco do L é livre
    assert.equal(itemEm(m, 1, 1)?.id, 1);
  });

  it("prévia marca cada célula: livre, ocupada ou fora", () => {
    const m = { largura: 3, altura: 2, itens: [peca(1, "#", 1, 1)] };
    const av = avaliar(m, T, 0, 0, 0);
    assert.equal(av.cabe, false);
    assert.deepEqual(av.celulas.map((c) => c.situacao), ["livre", "livre", "livre", "ocupada"]);
    assert.equal(avaliar(m, T, 0, 1, 1).celulas.filter((c) => c.situacao === "fora").length, 2);   // (3,1) e (2,2)
  });

  it("células do item usam a rotação (ou o girado da v2)", () => {
    assert.deepEqual(celulasDoItem(peca(1, "###/.#.", 0, 0, 2)), ordenar([[1, 0], [0, 1], [1, 1], [2, 1]]));
    assert.deepEqual(celulasDoItem({ ...peca(2, "#/#", 0, 0), forma: undefined, largura: 1, altura: 2, rotacao: undefined, girado: true }),
      [[0, 0], [1, 0]]);
    assert.deepEqual(celulasDoItem({ ...peca(3, "#", null, null) }), []);
  });

  it("encaixe automático passa pelas 4 rotações", () => {
    const m = { largura: 3, altura: 2, itens: [peca(1, "#", 0, 0)] };
    assert.deepEqual(primeiroEspaco(m, T), { x: 0, y: 0, rotacao: 2, girado: false });
  });

  it("girar no lugar: próxima rotação, ajeitando para dentro da grade", () => {
    const m = { largura: 4, altura: 4, itens: [peca(1, "#/#/#", 0, 0)] };       // espada em pé no canto
    assert.deepEqual(girarNoLugar(m, m.itens[0]), { x: 0, y: 1, rotacao: 1, girado: true });
    const cheia = { largura: 1, altura: 3, itens: [peca(1, "#/#/#", 0, 0)] };
    assert.equal(girarNoLugar(cheia, cheia.itens[0]), null);                    // deitada não cabe numa coluna
  });
});
