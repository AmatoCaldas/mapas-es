// Testes dos ícones de chão (public/assets/itens_chao, gerados por arte/itens_chao.py). Sem navegador.
// Rodar em projeto/jogo/cliente:
//   node --experimental-strip-types --no-warnings --import ./src/mochila/testes/resolver.mjs --test src/jogo/itens-chao.teste.mjs
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { describe, it } from "node:test";
import { LADO_ICONE_MUNDO } from "../pixel-tela.ts";

const assets = new URL("../../public/assets/", import.meta.url);
const pngs = (pasta) => readdirSync(new URL(pasta, assets)).filter((n) => n.endsWith(".png")).sort();
const tamanho = (arquivo) => { const png = readFileSync(arquivo); return [png.readUInt32BE(16), png.readUInt32BE(20)]; };

describe("ícones de chão", () => {
  it("todo item da mochila tem ícone de chão, e nenhum sobra", () => {
    assert.deepEqual(pngs("itens_chao/"), pngs("itens/"));
  });
  it("todo ícone tem o lado do mundo (16×16), para aparecer em 1× inteiro", () => {
    for (const nome of pngs("itens_chao/")) {
      assert.deepEqual(tamanho(new URL(`itens_chao/${nome}`, assets)), [LADO_ICONE_MUNDO, LADO_ICONE_MUNDO], nome);
    }
  });
});
