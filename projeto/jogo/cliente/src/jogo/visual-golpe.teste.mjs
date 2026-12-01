// Testes do que decide COMO desenhar uma jogada (visual-golpe.ts), do catálogo v3 do cliente e do
// índice dos efeitos visuais (vfx-indice.ts contra public/assets/vfx/indice.json). Sem navegador.
// Rodar em projeto/jogo/cliente:
//   node --experimental-strip-types --no-warnings --import ./src/mochila/testes/resolver.mjs --test src/jogo/visual-golpe.teste.mjs
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { FICHAS_V3, SEM_ALVO, cartaPorNome, comPadrao, fichaDa } from "./catalogo-v3.ts";
import { empilharRotulos } from "./mira-desenho.ts";
import { VFX, direcaoMaisProxima } from "./vfx-indice.ts";
import { cadeiaDe, escalaVarredura, estiloDaJogada, ordemDosAlvos, pontaDoVoo, textoDoAlvo } from "./visual-golpe.ts";

const jogada = (extra = {}) => ({ tipo: "jogada", jogador: 1, carta: "Golpe de Espada", categoria: "ATAQUE", efeito: 0, alvo: [6, 5],
  situacao: "EM_ANDAMENTO", alvos: [], tiles: [], movimentos: [], ...extra });

describe("estilo da jogada", () => {
  it("o padrão vem da mensagem; sem ele, do nome da carta (catálogo v3)", () => {
    assert.equal(estiloDaJogada(jogada({ padrao: "GIRO" }), [5, 5]).padrao, "GIRO");
    assert.equal(estiloDaJogada(jogada(), [5, 5]).padrao, "VARREDURA");
    assert.equal(estiloDaJogada(jogada({ carta: "Besta" }), [5, 5]).projetil, "flecha");
    assert.equal(estiloDaJogada(jogada({ carta: "Cajado Arcano" }), [5, 5]).projetil, "magico");
  });
  it("direção pelo eixo dominante e 'longe' quando passa de 1 tile", () => {
    const e = estiloDaJogada(jogada({ alvo: [5, 8] }), [5, 5]);
    assert.deepEqual(e.d, [0, 1]);
    assert.equal(e.longe, true);
  });
  it("consumível da v2 lançado de longe vira projétil mágico; a magia vem da mensagem", () => {
    const e = estiloDaJogada(jogada({ carta: "Algo Antigo", alvo: [8, 5], magia: { tipo: "chamas" } }), [5, 5]);
    assert.equal(e.padrao, null);
    assert.equal(e.projetil, "magico");
    assert.equal(e.magia, "chamas");
  });
});

describe("ordem e ponta do golpe", () => {
  const a = (id, x, y) => ({ tipo: "INIMIGO", id, x, y, efeito: 3 });
  it("perfurante acerta do mais perto para o mais longe; ricochete segue o servidor", () => {
    const alvos = [a(1, 9, 5), a(2, 6, 5), a(3, 7, 5)];
    assert.deepEqual(ordemDosAlvos(alvos, [5, 5], "PERFURANTE").map((x) => x.id), [2, 3, 1]);
    assert.deepEqual(ordemDosAlvos(alvos, [5, 5], "RICOCHETE").map((x) => x.id), [1, 2, 3]);
  });
  it("o voo termina no fim da trajetória; no ricochete, no primeiro alvo", () => {
    assert.deepEqual(pontaDoVoo(jogada({ tiles: [[6, 5], [7, 5], [8, 5]] }), "PERFURANTE"), [8, 5]);
    assert.deepEqual(pontaDoVoo(jogada({ tiles: [[6, 5], [7, 5], [9, 6]], alvos: [a(1, 7, 5)] }), "RICOCHETE"), [7, 5]);
    assert.deepEqual(pontaDoVoo(jogada({ alvo: [6, 5] }), "CRUZ"), [6, 5]);
  });
  it("a corrente usa a cadeia da magia ou, sem ela, os alvos", () => {
    assert.deepEqual(cadeiaDe(jogada({ magia: { tipo: "corrente", cadeia: [[1, 1], [2, 2]] } })), [[1, 1], [2, 2]]);
    assert.deepEqual(cadeiaDe(jogada({ alvos: [a(1, 3, 3), a(2, 4, 4)] })), [[3, 3], [4, 4]]);
  });
  it("escala da varredura e texto do número", () => {
    assert.equal(escalaVarredura(3), 1);
    assert.ok(escalaVarredura(5) > 1.6);
    assert.equal(textoDoAlvo("ATAQUE", 6), "-6");
    assert.equal(textoDoAlvo("ATAQUE", 0), "bloqueou");
    assert.equal(textoDoAlvo("DEFESA", 4), "🛡+4");
    assert.equal(textoDoAlvo("SUPORTE", 0), "vida cheia");
  });
});

describe("catálogo v3 do cliente", () => {
  it("acha a carta pelo nome com ou sem acento", () => {
    assert.equal(cartaPorNome("Lâmina do Rei"), 34);
    assert.equal(cartaPorNome("lamina do rei"), 34);
    assert.equal(cartaPorNome("Pergaminho do Lobo Espiritual"), 57);
    assert.equal(cartaPorNome("não existe"), null);
    assert.equal(fichaDa(null, "Raio")?.magia, "corrente");
  });
  it("as magias do contrato têm todas uma ficha, e as sem alvo são magias", () => {
    const magias = new Set(Object.values(FICHAS_V3).map((f) => f.magia).filter(Boolean));
    for (const m of ["chamas", "gelo", "corrente", "chuva", "cone", "muralha", "fumaca", "tremor", "teleporte", "domo", "bencao",
      "canto", "manto", "espelho", "revelar", "ressurgir", "raizes", "invocar", "pocao", "oleo"]) assert.ok(magias.has(m), m);
    for (const id of SEM_ALVO) assert.ok(FICHAS_V3[id]?.magia, String(id));
  });
  it("comPadrao completa o item sem padrão e respeita o que já veio do servidor", () => {
    const base = { carta_id: 31, alcance: 1 };
    assert.deepEqual([comPadrao(base).padrao, comPadrao(base).alcance], ["ESTOCADA", 2]);
    assert.equal(comPadrao({ carta_id: 31, padrao: "UNICO" }).padrao, "UNICO");
  });
});

describe("índice dos efeitos visuais", () => {
  const raiz = new URL("../../public/assets/vfx/", import.meta.url);
  it("bate com o indice.json da arte e todo arquivo existe", () => {
    const indice = JSON.parse(readFileSync(new URL("indice.json", raiz), "utf8"));
    assert.deepEqual(Object.keys(VFX).sort(), Object.keys(indice).sort());
    for (const [nome, f] of Object.entries(indice)) {
      assert.deepEqual(VFX[nome], f, nome);
      assert.ok(existsSync(new URL(`${nome}.png`, raiz)), `${nome}.png`);
    }
  });
  it("a largura de cada faixa = quadro × quadros (× direções, nos pré-desenhados)", () => {
    for (const [nome, f] of Object.entries(VFX)) {
      const png = readFileSync(new URL(`${nome}.png`, raiz));
      const largura = png.readUInt32BE(16), altura = png.readUInt32BE(20);   // IHDR
      assert.equal(largura, f.quadro * f.quadros * (f.angulos?.length ?? 1), nome);
      assert.equal(altura, f.quadro, nome);
    }
  });
  it("projéteis vêm pré-desenhados em 16 direções limpas, com as 8 do grid isométrico", () => {
    const grid = [[1, 0], [0, 1], [-1, 0], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1]]
      .map(([dx, dy]) => ((Math.atan2((dx + dy) * 8, (dx - dy) * 16) * 180) / Math.PI + 360) % 360);
    for (const nome of ["projetil_flecha", "projetil_magico"]) {
      const f = VFX[nome];
      assert.equal(f.angulos?.length, 16, nome);
      assert.equal(f.direcao, undefined, `${nome}: pré-desenhado não gira`);
      for (const a of grid) assert.ok(f.angulos.some((b) => Math.abs(b - a) < 0.01), `${nome} sem ${a}°`);
    }
  });
});

describe("direção pré-desenhada mais perto", () => {
  const angulos = VFX.projetil_flecha.angulos;
  const rad = (g) => (g * Math.PI) / 180;
  it("o ângulo do voo (rad, como o atan2 da tela) escolhe a direção mais perto", () => {
    assert.equal(angulos[direcaoMaisProxima(rad(0), angulos)], 0);
    assert.equal(angulos[direcaoMaisProxima(Math.atan2(8, 16), angulos)].toFixed(2), "26.57");
    assert.equal(angulos[direcaoMaisProxima(rad(50), angulos)], 45);
    assert.equal(angulos[direcaoMaisProxima(rad(100), angulos)], 90);
  });
  it("dá a volta no círculo: −10° fica com 0°, −30° com 333,43°", () => {
    assert.equal(angulos[direcaoMaisProxima(rad(-10), angulos)], 0);
    assert.equal(angulos[direcaoMaisProxima(rad(-30), angulos)].toFixed(2), "333.43");
    assert.equal(angulos[direcaoMaisProxima(rad(-180), angulos)], 180);
  });
});

describe("rótulos da mira em alvos vizinhos", () => {
  it("dois 'derruba!' quase no mesmo ponto: o de cima sobe acima do de baixo", () => {
    const ys = empilharRotulos([{ x: 16, y: 26, w: 40, h: 13 }, { x: 0, y: 34, w: 40, h: 13 }]);
    assert.equal(ys[1], 34);                     // o de baixo fica
    assert.ok(ys[0] <= 34 - 13 - 1);             // o outro não encosta
  });
  it("rótulos longe um do outro não mexem", () => {
    assert.deepEqual(empilharRotulos([{ x: 0, y: 10, w: 20, h: 12 }, { x: 80, y: 10, w: 20, h: 12 }]), [10, 10]);
  });
  it("três empilhados não se cruzam", () => {
    const c = [{ x: 0, y: 30, w: 30, h: 10 }, { x: 4, y: 30, w: 30, h: 10 }, { x: 8, y: 28, w: 30, h: 10 }];
    const ys = empilharRotulos(c);
    for (let i = 0; i < 3; i++) for (let j = i + 1; j < 3; j++) assert.ok(Math.abs(ys[i] - ys[j]) >= 10);
  });
});
