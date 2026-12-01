// Testes do alinhamento da pixel art aos pixels físicos da tela (pixel-tela.ts). Sem navegador.
// Rodar em projeto/jogo/cliente:
//   node --experimental-strip-types --no-warnings --import ./src/mochila/testes/resolver.mjs --test src/pixel-tela.teste.mjs
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  GRADE_FONTE_PIXEL, LIMITE_PX_CANVAS, ZOOM_CSS, cobrirInteiro, tamanhoFontePixel, faixaZoom, passoZoom, resolucaoCanvas, tamanhoCanvas, zoomInteiro, zoomNaNovaResolucao,
} from "./pixel-tela.ts";

/** Igual a menos de erro de ponto flutuante (CSS fracionário × resolução volta ao px físico). */
const quase = (v, esperado) => assert.ok(Math.abs(v - esperado) < 1e-6, `${v} ≠ ${esperado}`);
const pxFisicoInteiro = (vCss, res) => quase(vCss * res, Math.round(vCss * res));

describe("resolucaoCanvas", () => {
  const L = LIMITE_PX_CANVAS;
  it("cabe no limite: a resolução do aparelho, inclusive fracionária", () => {
    assert.equal(resolucaoCanvas(1, 1280, 720, L.normal), 1);
    assert.equal(resolucaoCanvas(1.25, 1536, 864, L.normal), 1.25);          // 1920×1080 físicos
  });
  it("passou do limite: divide por um inteiro k (cada px do canvas = k×k px físicos, a arte segue certa)", () => {
    assert.equal(resolucaoCanvas(2.625, 412, 891, L.celular), 1.3125);       // 2,5 Mpx → k = 2
    assert.equal(resolucaoCanvas(3, 390, 844, L.celular), 1.5);              // 3,0 Mpx → k = 2
    assert.equal(resolucaoCanvas(2.625, 412, 891, L.economico), 0.875);      // aparelho fraco: k = 3
    assert.equal(resolucaoCanvas(1, 3840, 2160, L.normal), 0.5);             // 4K a 100%
  });
  it("valor inválido vira 1", () => {
    assert.equal(resolucaoCanvas(0, 800, 600, L.normal), 1);
    assert.equal(resolucaoCanvas(Number.NaN, 800, 600, L.normal), 1);
    assert.equal(resolucaoCanvas(-2, 800, 600, L.normal), 1);
  });
});

describe("tamanhoCanvas", () => {
  it("canvas em px físicos e CSS que faz 1 px do canvas cair em 1 px do aparelho", () => {
    assert.deepEqual(tamanhoCanvas(1280, 720, 1), { largura: 1280, altura: 720, larguraCss: 1280, alturaCss: 720 });
    assert.deepEqual(tamanhoCanvas(1536, 864, 1.25), { largura: 1920, altura: 1080, larguraCss: 1536, alturaCss: 864 });
  });
  it("arredonda o canvas e devolve o CSS exato (pode ter fração de px de CSS)", () => {
    const t = tamanhoCanvas(412, 891, 2.625);
    assert.equal(t.largura, 1082);                    // 412 × 2,625 = 1081,5
    assert.equal(t.altura, 2339);                     // 891 × 2,625 = 2338,875
    quase(t.larguraCss * 2.625, 1082);
    quase(t.alturaCss * 2.625, 2339);
  });
  it("nunca devolve zero (janela minimizada)", () => {
    assert.deepEqual(tamanhoCanvas(0, 0, 2), { largura: 1, altura: 1, larguraCss: 0.5, alturaCss: 0.5 });
  });
});

describe("faixaZoom e zoomInteiro", () => {
  it("o zoom é sempre inteiro: px do canvas por px da arte", () => {
    assert.deepEqual(faixaZoom(1), { min: 1, max: 5 });
    assert.deepEqual(faixaZoom(2), { min: 2, max: 10 });
    assert.deepEqual(faixaZoom(3), { min: 4, max: 15 });
  });
  it("o inicial é o inteiro mais perto do zoom de projeto em px de CSS", () => {
    assert.equal(zoomInteiro(ZOOM_CSS.inicial, 1), 2);              // 2,5 → 2 (empate desce: mais mapa à vista)
    assert.equal(zoomInteiro(ZOOM_CSS.inicial, 1.25), 3);           // 3,125 → 3 (2,4 px de CSS)
    assert.equal(zoomInteiro(ZOOM_CSS.inicial, 1.5), 4);            // 3,75 → 4
    assert.equal(zoomInteiro(ZOOM_CSS.inicialCelular, 1.3125), 3);  // 2,76 → 3 (celular a 2,625×, k = 2: 2,29 px de CSS)
    assert.equal(zoomInteiro(ZOOM_CSS.inicialCelular, 0.875), 2);   // 1,84 → 2 (fraco, k = 3: 2,29 px de CSS)
  });
  it("respeita a faixa", () => {
    assert.equal(zoomInteiro(0.2, 1), 1);
    assert.equal(zoomInteiro(40, 1), 5);
  });
});

describe("passoZoom", () => {
  const f = faixaZoom(1);
  it("roda do mouse (degrau): cada dente anda um inteiro", () => {
    assert.deepEqual(passoZoom({ n: 3, alvo: 3 }, 1.18, true, f), { n: 4, alvo: 4 });
    assert.deepEqual(passoZoom({ n: 3, alvo: 3 }, 0.85, true, f), { n: 2, alvo: 2 });
  });
  it("degrau não passa dos limites", () => {
    assert.deepEqual(passoZoom({ n: 5, alvo: 5 }, 1.18, true, f), { n: 5, alvo: 5 });
    assert.deepEqual(passoZoom({ n: 1, alvo: 1 }, 0.85, true, f), { n: 1, alvo: 1 });
  });
  it("pinça (contínua): acumula e só troca de inteiro depois da histerese", () => {
    let z = { n: 3, alvo: 3 };
    z = passoZoom(z, 1.1, false, f);                 // 3,3: ainda 3
    assert.equal(z.n, 3);
    z = passoZoom(z, 1.1, false, f);                 // 3,63: vira 4
    assert.equal(z.n, 4);
    z = passoZoom(z, 0.95, false, f);                // 3,45: fica 4 (sem pisca-pisca na fronteira)
    assert.equal(z.n, 4);
    z = passoZoom(z, 0.95, false, f);                // 3,28: volta a 3
    assert.equal(z.n, 3);
  });
  it("o alvo contínuo fica na faixa: no limite, o primeiro gesto de volta já responde", () => {
    let z = { n: 5, alvo: 5 };
    for (let i = 0; i < 20; i++) z = passoZoom(z, 1.5, false, f);
    assert.equal(z.alvo, 5);
    z = passoZoom(z, 0.85, false, f);                // 4,25
    assert.equal(z.n, 4);
    z = { n: 1, alvo: 1 };
    for (let i = 0; i < 20; i++) z = passoZoom(z, 0.5, false, f);
    assert.equal(z.alvo, 1);
    z = passoZoom(z, 1.65, false, f);                // 1,65
    assert.equal(z.n, 2);
  });
  it("fator 1 ou inválido não muda nada", () => {
    assert.deepEqual(passoZoom({ n: 3, alvo: 3.2 }, 1, false, f), { n: 3, alvo: 3.2 });
    assert.deepEqual(passoZoom({ n: 3, alvo: 3.2 }, 0, false, f), { n: 3, alvo: 3.2 });
    assert.deepEqual(passoZoom({ n: 3, alvo: 3.2 }, Number.NaN, true, f), { n: 3, alvo: 3.2 });
  });
});

describe("zoomNaNovaResolucao", () => {
  it("a janela foi para outro monitor: mantém o tamanho na tela, em inteiro", () => {
    assert.deepEqual(zoomNaNovaResolucao(3, 1, 2), { n: 6, alvo: 6 });
    assert.deepEqual(zoomNaNovaResolucao(6, 2, 1.25), { n: 4, alvo: 4 });   // 3,75 → 4
  });
});

describe("cobrirInteiro", () => {
  it("cobre a tela em múltiplo inteiro de px físicos e centraliza (a sobra é cortada)", () => {
    // 464×262 (fundo do menu) em 1280×720 a 1×: 2,76 → 3× = 1392×786
    assert.deepEqual(cobrirInteiro(1280, 720, 1, 464, 262), { escala: 3, largura: 1392, altura: 786, esquerda: -56, topo: -33 });
  });
  it("tela que é múltiplo exato não ganha um degrau a mais", () => {
    assert.equal(cobrirInteiro(1920, 1080, 1, 480, 270).escala, 4);
    assert.equal(cobrirInteiro(1536, 864, 1.25, 480, 270).escala, 4);   // 1920×1080 físicos
  });
  it("com resolução fracionária a conta é em px físicos e a posição cai em px físico inteiro", () => {
    const c = cobrirInteiro(412, 891, 2.625, 464, 262);
    assert.equal(c.escala, 9);                          // 2339 / 262 = 8,93 → 9
    quase(c.largura * 2.625, 464 * 9);
    quase(c.altura * 2.625, 262 * 9);
    pxFisicoInteiro(c.esquerda, 2.625);
    pxFisicoInteiro(c.topo, 2.625);
  });
});

describe("tamanhoFontePixel", () => {
  it("cada px da fonte vira um inteiro de px físicos (o mais perto da escala pedida)", () => {
    quase(tamanhoFontePixel(1, 1), GRADE_FONTE_PIXEL);               // 1 px da fonte = 1 px físico
    quase(tamanhoFontePixel(2, 1), GRADE_FONTE_PIXEL * 2);
    quase(tamanhoFontePixel(1, 1.25) * 1.25, GRADE_FONTE_PIXEL);     // 1,25 → 1 px físico por px da fonte
    quase(tamanhoFontePixel(2, 1.25) * 1.25, GRADE_FONTE_PIXEL * 2); // 2,5 empata e desce: 2
    quase(tamanhoFontePixel(3, 1.25) * 1.25, GRADE_FONTE_PIXEL * 4); // 3,75 → 4
    quase(tamanhoFontePixel(1, 2) * 2, GRADE_FONTE_PIXEL * 2);
  });
  it("nunca menos de 1 px físico por px da fonte", () => {
    quase(tamanhoFontePixel(1, 0.5) * 0.5, GRADE_FONTE_PIXEL);
  });
});
