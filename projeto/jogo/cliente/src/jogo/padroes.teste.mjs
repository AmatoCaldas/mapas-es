// Espelho dos padrões de golpe (jogo/padroes.ts) contra os MESMOS vetores do servidor
// (servidor/testes/vetores_padroes.json, também rodados por testes/test_padroes.py).
// Rodar em projeto/jogo/cliente:
//   node --experimental-strip-types --no-warnings --import ./src/mochila/testes/resolver.mjs --test src/jogo/padroes.teste.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { bresenham, calcular, direcao, sementeJogada, valorComFator, xorshift32 } from "./padroes.ts";
// O `npm run testar` só lista ESTE arquivo da pasta jogo (o package.json não é do pacote da partida):
// os outros testes da partida entram por aqui e rodam no mesmo processo.
import "./previa.teste.mjs";
import "./visual-golpe.teste.mjs";
import "./presenca.teste.mjs";
import "./entrada.teste.mjs";
import "./mensagens.teste.mjs";
import "./dicas.teste.mjs";
import "./pvpve/testes/pvpve.teste.mjs";

const vetores = JSON.parse(readFileSync(new URL("../../../servidor/testes/vetores_padroes.json", import.meta.url), "utf8"));

describe("vetores compartilhados com o servidor", () => {
  it("existem e cobrem os 16 padrões", () => {
    const usados = new Set(vetores.map((v) => v.entrada.padrao));
    for (const p of ["UNICO", "VARREDURA", "ESTOCADA", "GIRO", "CRUZ", "PROJETIL", "PERFURANTE", "RICOCHETE",
      "CORRENTE", "CONE", "AREA", "DOMO", "PROPRIO", "PONTO", "MURALHA", "CHUVA"]) {
      assert.ok(usados.has(p), `falta vetor de ${p}`);
    }
  });
  for (const v of vetores) {
    it(v.nome, () => {
      const e = v.entrada;
      assert.deepStrictEqual(calcular(e, e.mapa, e.unidades), v.saida);
    });
  }
});

describe("peças básicas iguais às do Python", () => {
  it("direção pelo eixo dominante, empate no x", () => {
    assert.deepStrictEqual(direcao([5, 5], [8, 6]), [1, 0]);
    assert.deepStrictEqual(direcao([5, 5], [6, 2]), [0, -1]);
    assert.deepStrictEqual(direcao([5, 5], [4, 4]), [-1, 0]);
    assert.equal(direcao([5, 5], [5, 5]), null);
  });
  it("bresenham liga as pontas", () => {
    assert.deepStrictEqual(bresenham([0, 0], [3, 0]), [[0, 0], [1, 0], [2, 0], [3, 0]]);
  });
  it("xorshift32 de referência", () => {
    assert.equal(xorshift32(1), 270369);
    assert.equal(xorshift32(0xffffffff), xorshift32(-1));
  });
  it("semente da jogada igual à do servidor (test_padroes.py)", () => {
    assert.equal(sementeJogada(123456, 7, 89, [3, 4]), 3197350602);
    assert.equal(sementeJogada(9000000, 300, 99999, [31, 31]), 2082991502);
  });
  it("valor com fator arredonda como o banco", () => {
    assert.deepStrictEqual([1, 0.6, 0.4].map((f) => valorComFator(5, f)), [5, 3, 2]);
    assert.equal(valorComFator(3, 1.5), 5);
    assert.equal(valorComFator(2, 1.5), 3);
  });
});
