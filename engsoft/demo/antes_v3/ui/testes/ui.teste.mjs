// Testes das peças puras da interface (progresso, regiões, ícones e a receita da pilha), sem navegador.
// Rodar em projeto/jogo/cliente:
//   node --experimental-strip-types --no-warnings --import ./src/mochila/testes/resolver.mjs --test src/ui/testes/ui.teste.mjs
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { fracaoXp, normalizarProgresso } from "../progresso.ts";
import { andaresTexto, REGIOES_MASMORRA } from "../regioes.ts";
import { ICONES, iconeHTML, quadroIcone } from "../icones.ts";
import { combinacaoDaPilha, definirCatalogo, montarCatalogo } from "../../mochila/catalogo.ts";
import { codigoRegra, mensagemJogador } from "../erros.ts";
import { DICAS_MENU, indiceDica } from "../dicas-menu.ts";
import { fimDoBloqueio, relogioRestante } from "../bloqueio.ts";

describe("bloqueio por abandono (RN50) no menu", () => {
  it("relógio em m:ss, arredondando para cima e sem negativo", () => {
    assert.equal(relogioRestante(10 * 60 * 1000), "10:00");
    assert.equal(relogioRestante(519_001), "8:40");
    assert.equal(relogioRestante(519_000), "8:39");
    assert.equal(relogioRestante(1), "0:01");
    assert.equal(relogioRestante(0), "0:00");
    assert.equal(relogioRestante(-5000), "0:00");
  });
  it("o 'agora' do servidor corrige o relógio adiantado ou atrasado do aparelho", () => {
    const servidor = "2026-10-04T12:00:00Z", ate = "2026-10-04T12:10:00Z";
    const certo = Date.parse(servidor);
    assert.equal(fimDoBloqueio({ bloqueado_ate: ate, agora: servidor }, certo), Date.parse(ate));
    // aparelho 3 min adiantado: o fim anda junto, e faltam os mesmos 10 min no relógio dele
    const adiantado = certo + 3 * 60_000;
    assert.equal(fimDoBloqueio({ bloqueado_ate: ate, agora: servidor }, adiantado) - adiantado, 10 * 60_000);
    // aparelho atrasado
    const atrasado = certo - 90_000;
    assert.equal(relogioRestante(fimDoBloqueio({ bloqueado_ate: ate, agora: servidor }, atrasado) - atrasado), "10:00");
  });
  it("sem bloqueio, sem 'agora' ou com data ruim", () => {
    assert.equal(fimDoBloqueio({ bloqueado_ate: null }), null);
    assert.equal(fimDoBloqueio({ bloqueado_ate: "lixo" }), null);
    assert.equal(fimDoBloqueio({ bloqueado_ate: "2026-10-04T12:10:00Z" }, 0), Date.parse("2026-10-04T12:10:00Z"));
    assert.equal(fimDoBloqueio({ bloqueado_ate: "2026-10-04T12:10:00Z", agora: "lixo" }, 5), Date.parse("2026-10-04T12:10:00Z"));
  });
});

describe("dicas do menu (v3)", () => {
  it("a dica do dia é a mesma o dia todo e 'outra dica' anda em volta", () => {
    const manha = new Date(2026, 9, 4, 8), noite = new Date(2026, 9, 4, 23);
    assert.equal(indiceDica(manha), indiceDica(noite));
    assert.equal(indiceDica(manha, DICAS_MENU.length), indiceDica(manha));
    assert.notEqual(indiceDica(manha, 1), indiceDica(manha));
  });
  it("cobre o que mudou na v3 e não tem HTML além de <b>", () => {
    const tudo = DICAS_MENU.join(" ");
    for (const tema of [/formas/, /golpe/, /magias/, /bolso seguro/, /Desista/, /abandono/, /celular/, /Tocar/]) assert.match(tudo, tema);
    for (const d of DICAS_MENU) assert.doesNotMatch(d.replace(/<\/?b>/g, ""), /[<>]/);
  });
});

describe("progresso (GET /api/progresso)", () => {
  it("aceita o formato do contrato", () => {
    assert.deepEqual(normalizarProgresso({ nivel: 3, xp: 450, xp_nivel: 150, xp_proximo: 300, ouro: 1200 }),
      { nivel: 3, xp: 450, xp_nivel: 150, xp_proximo: 300, ouro: 1200 });
  });

  it("recusa resposta incompleta, negativa ou de outro formato (o bloco some em vez de mentir)", () => {
    assert.equal(normalizarProgresso(null), null);
    assert.equal(normalizarProgresso({ detail: "Not Found" }), null);
    assert.equal(normalizarProgresso({ nivel: 2, xp: 10, xp_nivel: 10, xp_proximo: 100 }), null);       // sem ouro
    assert.equal(normalizarProgresso({ nivel: 2, xp: 10, xp_nivel: 10, xp_proximo: 100, ouro: -5 }), null);
    assert.equal(normalizarProgresso({ nivel: 0, xp: 0, xp_nivel: 0, xp_proximo: 100, ouro: 0 }), null);
    assert.equal(normalizarProgresso({ nivel: "3", xp: 0, xp_nivel: 0, xp_proximo: 100, ouro: 0 }), null);
  });

  it("barra de XP fica entre 0 e 1, mesmo com xp_proximo zero", () => {
    assert.equal(fracaoXp({ nivel: 1, xp: 50, xp_nivel: 50, xp_proximo: 100, ouro: 0 }), 0.5);
    assert.equal(fracaoXp({ nivel: 1, xp: 50, xp_nivel: 500, xp_proximo: 100, ouro: 0 }), 1);
    assert.equal(fracaoXp({ nivel: 9, xp: 50, xp_nivel: 0, xp_proximo: 0, ouro: 0 }), 1);
  });
});

describe("regiões da masmorra", () => {
  it("andares por região seguem o contrato (Floresta 3, Pântano 4, Deserto 4, Tundra 5)", () => {
    assert.deepEqual(Object.values(REGIOES_MASMORRA).map((r) => r.andares), [3, 4, 4, 5]);
    assert.deepEqual(Object.values(REGIOES_MASMORRA).map((r) => r.sprite),
      ["rei_goblin", "matriarca_lodo", "escorpiao_imperador", "yeti_anciao"]);
  });

  it("singular e plural", () => {
    assert.equal(andaresTexto(1), "1 andar");
    assert.equal(andaresTexto(4), "4 andares");
  });
});

describe("ícones de UI", () => {
  it("18 quadros na ordem da faixa do F2", () => {
    assert.equal(ICONES.length, 18);
    assert.equal(quadroIcone("ouro"), 0);
    assert.equal(quadroIcone("ping-loot"), 14);
    assert.equal(quadroIcone("coracao"), 17);
  });

  it("decorativo sem rótulo; com rótulo vira imagem acessível", () => {
    assert.match(iconeHTML("ouro"), /aria-hidden="true"/);
    assert.match(iconeHTML("ouro", 32, 'Ouro "x"'), /role="img" aria-label="Ouro &quot;x&quot;"/);
    assert.match(iconeHTML("xp", 32), /--t:32px;--q:1/);
  });
});

describe("combinar a própria pilha", () => {
  definirCatalogo(montarCatalogo({
    cartas: [{ id: 35, nome: "Erva Verde" }, { id: 37, nome: "Mistura Verde" }, { id: 24, nome: "Flecha" }],
  }));

  it("Erva Verde ×2 vira Mistura Verde (receita do contrato)", () => {
    assert.equal(combinacaoDaPilha({ carta_id: 35, quantidade: 2 }), "Mistura Verde");
  });

  it("precisa de 2 e de receita com a mesma carta", () => {
    assert.equal(combinacaoDaPilha({ carta_id: 35, quantidade: 1 }), null);
    assert.equal(combinacaoDaPilha({ carta_id: 24, quantidade: 12 }), null);
  });
});

describe("mensagens de erro para o jogador (sem ids internos)", () => {
  it("RN11 no lobby vira o convite para voltar ou desistir, sem o número da partida", () => {
    const texto = mensagemJogador(new Error("RN11: você já está na partida #2028 em andamento"));
    assert.equal(texto, "Você já está numa expedição — volte para ela ou desista.");
    assert.doesNotMatch(texto, /2028|RN/);
    assert.equal(mensagemJogador("RN11: o jogador 45 já está na partida 12 em andamento"), texto);
  });

  it("tira o código da regra, põe maiúscula e ponto", () => {
    assert.equal(mensagemJogador("RN20: o baú está cheio (40 de 40 espaços)"), "O baú está cheio (40 de 40 espaços).");
    assert.equal(mensagemJogador("RN19: esse espaço da mochila já está ocupado."), "Esse espaço da mochila já está ocupado.");
    assert.equal(mensagemJogador("RN50: você abandonou 3 partidas em 24 h; espere 9 min 41 s para jogar de novo"),
      "Você abandonou 3 partidas em 24 h; espere 9 min 41 s para jogar de novo.");
  });

  it("frases próprias para ids internos, ouro, Mercador e rede", () => {
    assert.equal(mensagemJogador("RN10: a partida 2030 já tem 4 jogadores"), "Essa partida está cheia. Escolha outra ou crie a sua.");
    assert.equal(mensagemJogador("RN30: ouro insuficiente: custa 60, você tem 50"), "Ouro insuficiente: custa 60 e você tem 50.");
    assert.match(mensagemJogador("RN32: o Mercador não atende no meio da expedição; volte ao acampamento"), /^O Mercador só atende/);
    assert.match(mensagemJogador(new TypeError("Failed to fetch")), /^Sem conexão/);
    assert.match(mensagemJogador("[object Object]"), /^Pedido inválido/);
    assert.match(mensagemJogador("erro 502"), /^O servidor tropeçou/);
  });

  it("nunca devolve vazio e mantém textos que já são de jogo", () => {
    assert.equal(mensagemJogador(""), "Não deu certo. Tente de novo.");
    assert.equal(mensagemJogador(null), "Não deu certo. Tente de novo.");
    assert.equal(mensagemJogador("Flecha e Rubi não combinam."), "Flecha e Rubi não combinam.");
  });

  it("código da regra para a tela reagir", () => {
    assert.equal(codigoRegra(new Error("RN30: ouro insuficiente")), "RN30");
    assert.equal(codigoRegra("sem código"), null);
  });
});
