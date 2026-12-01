import { apiMochila } from "../api";
import type { EstadoMochila } from "../tipos";
import { carregarCatalogo, definirCatalogo } from "./catalogo";
import { normalizarRotacao, type Rotacao } from "./forma";

/** Onde um item pode ficar fora da partida (o bolso seguro só depois de comprado no Mercador). */
export type LocalFora = "MOCHILA" | "BAU" | "BOLSO";

/** De onde vem a mochila fora da partida: as rotas REST do servidor ou, em desenvolvimento
 *  com ?mock na URL, o motor local (mock.ts) — que nem entra no build de produção. */
export interface FonteAcampamento {
  estado(): Promise<EstadoMochila>;
  mover(item: number, local: LocalFora, x?: number, y?: number, rotacao?: Rotacao | boolean): Promise<EstadoMochila>;
  combinar(item: number, alvo: number): Promise<EstadoMochila>;
  descartar(item: number): Promise<EstadoMochila>;
}

export const fonteRest: FonteAcampamento = {
  estado: () => apiMochila.estado(),
  // a rotação da v3 (0–3) ou o `girado` da v2 viram 0–3; o api.ts manda `rotacao` e `girado` juntos
  mover: (item, local, x, y, rotacao) =>
    apiMochila.mover(item, local, x, y, rotacao === undefined ? undefined : normalizarRotacao(rotacao)),
  combinar: (item, alvo) => apiMochila.combinar(item, alvo),
  descartar: (item) => apiMochila.descartar(item),
};

export function usandoMock(): boolean {
  return import.meta.env.DEV && new URLSearchParams(location.search).has("mock");
}

export async function fonteAcampamento(): Promise<FonteAcampamento> {
  if (usandoMock()) {
    const mock = await import("./mock");
    definirCatalogo(mock.catalogoMock());
    return mock.fonteMock();
  }
  void carregarCatalogo();
  return fonteRest;
}
