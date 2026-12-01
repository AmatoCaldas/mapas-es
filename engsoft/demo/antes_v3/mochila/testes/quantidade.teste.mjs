// Partes puras do componente de quantidade (quantidade.ts), sem navegador.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { atalhosQuantidade, escolherQuantidade, limitarQuantidade } from "../quantidade.ts";

describe("quantidade de uma pilha", () => {
  it("limita ao intervalo e arredonda", () => {
    assert.equal(limitarQuantidade(7, 1, 5), 5);
    assert.equal(limitarQuantidade(0, 1, 5), 1);
    assert.equal(limitarQuantidade(2.6, 1, 5), 3);
    assert.equal(limitarQuantidade(Number.NaN, 1, 5), 1);
    assert.equal(limitarQuantidade(3, 2, 1), 2);          // máximo menor que o mínimo: fica no mínimo
  });

  it("atalhos: 1, metade e tudo, sem repetir", () => {
    assert.deepEqual(atalhosQuantidade(12).map((a) => a.valor), [1, 6, 12]);
    assert.deepEqual(atalhosQuantidade(3).map((a) => a.valor), [1, 3]);
    assert.deepEqual(atalhosQuantidade(2).map((a) => a.valor), [1, 2]);
    assert.deepEqual(atalhosQuantidade(1).map((a) => a.valor), [1]);
    assert.equal(atalhosQuantidade(12).at(-1).rotulo, "Tudo (12)");
  });

  it("pilha de 1: não abre diálogo, devolve direto", async () => {
    assert.equal(await escolherQuantidade({ titulo: "Passar", maximo: 1 }), 1);
    assert.equal(await escolherQuantidade({ titulo: "Passar", maximo: 0 }), null);
  });
});
