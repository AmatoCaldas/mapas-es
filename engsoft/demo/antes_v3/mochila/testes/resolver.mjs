// Deixa o Node (--experimental-strip-types) importar os .ts do cliente, que usam imports sem extensão
// como o Vite aceita. Só para os testes: node --import ./src/mochila/testes/resolver.mjs ...
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`
  export async function resolve(especificador, contexto, proximo) {
    if (/^\\.{1,2}\\//.test(especificador) && !/\\.[cm]?[jt]s$/.test(especificador)) {
      try { return await proximo(especificador + ".ts", contexto); } catch { /* segue o padrão */ }
    }
    return proximo(especificador, contexto);
  }
`), import.meta.url);
