// Testes do reconhecedor de gestos (jogo/entrada.ts), sem navegador: relógio falso e eventos à mão.
// Rodar em projeto/jogo/cliente:
//   node --experimental-strip-types --no-warnings --import ./src/mochila/testes/resolver.mjs --test src/jogo/entrada.teste.mjs
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { DUPLO_TOQUE_MS, ReconhecedorGestos, TOQUE_LONGO_MS, rodaEhDente } from "./entrada.ts";

/** Relógio falso: agendar guarda, avancar(ms) dispara o que venceu. */
function relogio() {
  let agora = 0;
  let fila = [];
  return {
    agendar(fn, ms) {
      const t = { quando: agora + ms, fn, vivo: true };
      fila.push(t);
      return () => { t.vivo = false; };
    },
    avancar(ms) {
      agora += ms;
      const vencidos = fila.filter((t) => t.vivo && t.quando <= agora);
      fila = fila.filter((t) => !vencidos.includes(t));
      for (const t of vencidos) { t.vivo = false; t.fn(); }
    },
  };
}

function montar() {
  const r = relogio();
  const log = [];
  const g = new ReconhecedorGestos({
    pairar: (x, y) => log.push(["pairar", x, y]),
    arrastar: (dx, dy) => log.push(["arrastar", dx, dy]),
    zoom: (f, x, y) => log.push(["zoom", Number(f.toFixed(2)), x, y]),
    tocar: (x, y, info) => log.push(["tocar", x, y, info.botao, info.alt]),
    toqueLongo: (x, y) => log.push(["longo", x, y]),
    duploToque: (x, y) => log.push(["duplo", x, y]),
  }, r.agendar);
  return { g, r, log, nomes: () => log.map((l) => l[0]) };
}

const ev = (id, x, y, tipo = "touch", extra = {}) => ({ id, x, y, tipo, botao: 0, alt: false, ...extra });

describe("mouse", () => {
  it("clique sem arrastar vira toque na hora", () => {
    const { g, log } = montar();
    g.baixar(ev(1, 100, 100, "mouse"));
    g.soltar(ev(1, 102, 101, "mouse"));
    assert.deepEqual(log, [["tocar", 102, 101, 0, false]]);
  });
  it("arrastar além do limiar move a câmera e não vira clique", () => {
    const { g, log, nomes } = montar();
    g.baixar(ev(1, 100, 100, "mouse"));
    g.mover(ev(1, 120, 100, "mouse"));
    g.mover(ev(1, 130, 90, "mouse"));
    g.soltar(ev(1, 130, 90, "mouse"));
    assert.deepEqual(log, [["arrastar", 20, 0], ["arrastar", 10, -10]]);
    assert.ok(!nomes().includes("tocar"));
  });
  it("Alt+clique e botão do meio chegam com a informação (a cena abre o ping)", () => {
    const { g, log } = montar();
    g.baixar(ev(1, 5, 5, "mouse", { alt: true }));
    g.soltar(ev(1, 5, 5, "mouse", { alt: true }));
    g.baixar(ev(1, 6, 6, "mouse", { botao: 1 }));
    g.soltar(ev(1, 6, 6, "mouse", { botao: 1 }));
    assert.deepEqual(log, [["tocar", 5, 5, 0, true], ["tocar", 6, 6, 1, false]]);
  });
  it("mouse passando sem botão só realça; botão direito é ignorado", () => {
    const { g, log } = montar();
    g.mover(ev(1, 50, 60, "mouse"));
    g.baixar(ev(1, 50, 60, "mouse", { botao: 2 }));
    g.soltar(ev(1, 50, 60, "mouse", { botao: 2 }));
    assert.deepEqual(log, [["pairar", 50, 60]]);
  });
  it("roda: um dente aproxima ou afasta; ctrl+roda (trackpad) é proporcional", () => {
    const { g, log } = montar();
    g.roda(100, 10, 20, false);
    g.roda(-100, 10, 20, false);
    g.roda(-10, 10, 20, true);
    assert.deepEqual(log, [["zoom", 0.85, 10, 20], ["zoom", 1.18, 10, 20], ["zoom", 1.11, 10, 20]]);
  });
  it("roda: o dente avisa que é degrau (a cena anda um zoom inteiro); trackpad e pinça não", () => {
    const degraus = [];
    const g = new ReconhecedorGestos({
      pairar() {}, arrastar() {}, tocar() {}, toqueLongo() {}, duploToque() {},
      zoom: (_f, _x, _y, degrau) => degraus.push(degrau === true),
    }, relogio().agendar);
    g.roda(100, 10, 20, false);
    g.roda(-10, 10, 20, true);
    assert.deepEqual(degraus, [true, false]);
  });
  it("dente de roda: modo linha/página ou passo grande; trackpad e ctrl+roda são contínuos", () => {
    assert.equal(rodaEhDente(100, 0, false), true);    // roda no Chrome/Windows (px)
    assert.equal(rodaEhDente(-3, 1, false), true);     // roda no Firefox (linhas)
    assert.equal(rodaEhDente(4, 0, false), false);     // deslize de dois dedos no trackpad
    assert.equal(rodaEhDente(-12, 0, false), false);
    assert.equal(rodaEhDente(120, 0, true), false);    // ctrl+roda = pinça do trackpad
  });
});

describe("toque", () => {
  it("toque simples espera a janela do duplo e então vale", () => {
    const { g, r, log } = montar();
    g.baixar(ev(1, 200, 300));
    g.soltar(ev(1, 203, 302));
    assert.deepEqual(log, []);
    r.avancar(DUPLO_TOQUE_MS);
    assert.deepEqual(log, [["tocar", 203, 302, 0, false]]);
  });
  it("dedo tremendo um pouco ainda é toque (limiar maior que o do mouse)", () => {
    const { g, r, nomes } = montar();
    g.baixar(ev(1, 200, 300));
    g.mover(ev(1, 207, 305));
    g.soltar(ev(1, 207, 305));
    r.avancar(DUPLO_TOQUE_MS);
    assert.deepEqual(nomes(), ["tocar"]);
  });
  it("duplo toque centraliza e o primeiro toque não vale sozinho", () => {
    const { g, r, log } = montar();
    g.baixar(ev(1, 200, 300));
    g.soltar(ev(1, 200, 300));
    r.avancar(100);
    g.baixar(ev(2, 210, 305));
    g.soltar(ev(2, 210, 305));
    r.avancar(1000);
    assert.deepEqual(log, [["duplo", 210, 305]]);
  });
  it("dois toques longe um do outro são dois toques", () => {
    const { g, r, nomes } = montar();
    g.baixar(ev(1, 50, 50));
    g.soltar(ev(1, 50, 50));
    r.avancar(100);
    g.baixar(ev(2, 300, 300));
    g.soltar(ev(2, 300, 300));
    r.avancar(1000);
    assert.deepEqual(nomes(), ["tocar", "tocar"]);
  });
  it("toque longo abre o ping e soltar depois não vira toque", () => {
    const { g, r, log } = montar();
    g.baixar(ev(1, 80, 90));
    r.avancar(TOQUE_LONGO_MS);
    g.soltar(ev(1, 80, 90));
    r.avancar(1000);
    assert.deepEqual(log, [["longo", 80, 90]]);
  });
  it("arrastar antes do toque longo cancela o toque longo", () => {
    const { g, r, nomes } = montar();
    g.baixar(ev(1, 80, 90));
    g.mover(ev(1, 80, 140));
    r.avancar(TOQUE_LONGO_MS * 2);
    g.soltar(ev(1, 80, 140));
    r.avancar(1000);
    assert.deepEqual(nomes(), ["arrastar"]);
  });
  it("pinça: afastar os dedos aproxima, o meio leva a câmera e soltar não vira toque", () => {
    const { g, r, log, nomes } = montar();
    g.baixar(ev(1, 100, 100));
    g.baixar(ev(2, 200, 100));
    g.mover(ev(2, 300, 100));                 // distância 100 → 200, meio 150 → 200
    g.soltar(ev(1, 100, 100));
    g.mover(ev(2, 310, 100));                 // o dedo que ficou continua arrastando
    g.soltar(ev(2, 310, 100));
    r.avancar(1000);
    assert.deepEqual(log[0], ["arrastar", 50, 0]);
    assert.deepEqual(log[1], ["zoom", 2, 200, 100]);
    assert.deepEqual(log[2], ["arrastar", 10, 0]);
    assert.ok(!nomes().includes("tocar") && !nomes().includes("longo"));
  });
  it("pointercancel (o navegador tomou o gesto) esquece tudo, sem toque", () => {
    const { g, r, log } = montar();
    g.baixar(ev(1, 10, 10));
    g.cancelar(1);
    r.avancar(1000);
    assert.deepEqual(log, []);
    assert.equal(g.ocupado, false);
  });
});
