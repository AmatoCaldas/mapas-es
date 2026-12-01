// Teste estático do CSS: a fonte pixel dos títulos (Jersey 10) só é nítida em tamanhos da grade, então
// todo tamanho de quem usa var(--fonte-titulo) — inclusive em @media e nos filhos que herdam a fonte —
// tem que vir de var(--fpN) (ui/fonte-pixel.ts). Sem navegador.
// Rodar em projeto/jogo/cliente:
//   node --experimental-strip-types --no-warnings --import ./src/mochila/testes/resolver.mjs --test src/ui/fonte-pixel.teste.mjs
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { describe, it } from "node:test";

const src = new URL("../", import.meta.url);
/** Os de fora usam a fonte do título por herança e o tamanho deles vem das regras específicas. */
const SEM_TAMANHO_PROPRIO = new Set(["h1, h2, h3"]);

function arquivosCss(pasta = src) {
  return readdirSync(pasta, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? arquivosCss(new URL(`${e.name}/`, pasta)) : e.name.endsWith(".css") ? [new URL(e.name, pasta)] : []);
}

/** Blocos mais internos (os de dentro de @media também), sem comentários. */
function blocos() {
  return arquivosCss().flatMap((url) => {
    const css = readFileSync(url, "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
    return [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((m) => ({
      arquivo: url.pathname.split("/src/")[1], seletores: m[1].trim().split(",").map((s) => s.trim().replace(/\s+/g, " ")),
      corpo: m[2],
    }));
  });
}

const tamanho = (corpo) => /font-size\s*:\s*([^;]+)/.exec(corpo)?.[1] ?? /(?:^|;)\s*font\s*:\s*([^;]+)/.exec(corpo)?.[1];
/** A regra troca a família (font-family ou o font abreviado) por outra que não a do título. */
const outraFonte = (corpo) => (/font-family\s*:/.test(corpo) || /(?:^|;)\s*font\s*:/.test(corpo))
  && !/var\(--fonte-titulo\)/.test(corpo);
/** O seletor s mira um elemento com a fonte do título t: é ele (talvez mais específico à esquerda,
 *  ou com classe/pseudo a mais) ou um filho dele, que herda a fonte. */
const mira = (s, t) => s === t || s.endsWith(` ${t}`) || s.startsWith(`${t} `) || s.startsWith(`${t}.`) || s.startsWith(`${t}:`)
  || s.includes(` ${t} `);

describe("fonte pixel dos títulos", () => {
  const todos = blocos();
  const comTitulo = todos.filter((b) => /var\(--fonte-titulo\)/.test(b.corpo));
  const seletoresTitulo = new Set(comTitulo.flatMap((b) => b.seletores));

  it("quem declara a fonte do título declara também um tamanho da grade", () => {
    const sem = comTitulo.filter((b) => !SEM_TAMANHO_PROPRIO.has(b.seletores.join(", ")) && !/var\(--fp\d\)/.test(tamanho(b.corpo) ?? ""))
      .map((b) => `${b.arquivo}: ${b.seletores.join(", ")}`);
    assert.deepEqual(sem, []);
  });

  it("nenhuma outra regra (nem em @media, nem num filho que herda a fonte) muda esse tamanho para fora da grade", () => {
    const titulo = (s) => [...seletoresTitulo].some((t) => mira(s, t)) || /(^|\s)h[123]$/.test(s);
    const fora = todos.filter((b) => b.seletores.some(titulo) && tamanho(b.corpo) && !outraFonte(b.corpo)
      && !/var\(--fp\d\)/.test(tamanho(b.corpo)))
      .map((b) => `${b.arquivo}: ${b.seletores.join(", ")} → ${tamanho(b.corpo).trim()}`);
    assert.deepEqual(fora, []);
  });

  it("espaçamento entre letras nos títulos em px da fonte (var(--px-fonte)), não em em/px soltos", () => {
    const titulo = (s) => [...seletoresTitulo].some((t) => s === t || s.endsWith(` ${t}`) || s.startsWith(`${t}.`))
      || /(^|\s)h[123]$/.test(s);
    const soltos = todos.filter((b) => b.seletores.some(titulo) && !outraFonte(b.corpo))
      .flatMap((b) => [...b.corpo.matchAll(/letter-spacing\s*:\s*([^;]+)/g)].map((m) => [b, m[1].trim()]))
      .filter(([, v]) => v !== "0" && !/var\(--px-fonte\)/.test(v))
      .map(([b, v]) => `${b.arquivo}: ${b.seletores.join(", ")} → ${v}`);
    assert.deepEqual(soltos, []);
  });
});
