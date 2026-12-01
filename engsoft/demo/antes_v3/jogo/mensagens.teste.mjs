// Testes dos textos de erro para o jogador (jogo/mensagens.ts), sem navegador.
// Rodar em projeto/jogo/cliente:
//   node --experimental-strip-types --no-warnings --import ./src/mochila/testes/resolver.mjs --test src/jogo/mensagens.teste.mjs
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { foraDoAlcance, textoDaJogada, textoParaJogador } from "./mensagens.ts";

describe("textoParaJogador", () => {
  it("tira o código da regra e começa em maiúscula", () => {
    assert.equal(textoParaJogador("RN13: não há inimigo vivo nesse tile"), "Não há inimigo vivo nesse tile");
    assert.equal(textoParaJogador("RN26: fique em cima da escada para descer."), "Fique em cima da escada para descer.");
  });

  it("corrige o plural de 1 tile", () => {
    assert.equal(textoParaJogador('RN13: o alvo está a 1 tiles; "Erva Verde" alcança 0'), 'O alvo está a 1 tile; "Erva Verde" alcança 0');
    assert.equal(textoParaJogador('RN13: o alvo está a 11 tiles; "Arco" alcança 4'), 'O alvo está a 11 tiles; "Arco" alcança 4');
  });

  it("mensagem sem código passa igual; vazia vira texto genérico", () => {
    assert.equal(textoParaJogador("Agora é a vez dos inimigos."), "Agora é a vez dos inimigos.");
    assert.equal(textoParaJogador("O banco recusou: RN11: já está"), "Já está");
    assert.equal(textoParaJogador(undefined), "Não deu para fazer isso agora.");
  });
});

describe("foraDoAlcance", () => {
  it("singular, plural e alcance 0", () => {
    assert.equal(foraDoAlcance("Golpe de Espada", 1, 5), "Fora do alcance: Golpe de Espada alcança 1 tile (o alvo está a 5 tiles).");
    assert.equal(foraDoAlcance("Arco", 4, 6), "Fora do alcance: Arco alcança 4 tiles (o alvo está a 6 tiles).");
    assert.equal(foraDoAlcance("Erva Verde", 0, 1), "Erva Verde só pode ser usado no seu próprio tile.");
  });
});

describe("textoDaJogada (registro)", () => {
  it("dano, cura e escudo com o sinal certo; efeito 0 sem número", () => {
    assert.equal(textoDaJogada("Ana", "Arco Curto", "ATAQUE", 6), "Ana usou Arco Curto (−6)");
    assert.equal(textoDaJogada("Bia", "Erva", "SUPORTE", 12), "Bia usou Erva (+12)");
    assert.equal(textoDaJogada("Bia", "Barreira Arcana", "DEFESA", 18), "Bia usou Barreira Arcana (🛡+18)");
    assert.equal(textoDaJogada("qa_bia", "Poção de Força", "SUPORTE", 0), "qa_bia usou Poção de Força");
    assert.equal(textoDaJogada("qa_bia", "Muralha de Pedra", "SUPORTE", 0), "qa_bia usou Muralha de Pedra");
  });
});
