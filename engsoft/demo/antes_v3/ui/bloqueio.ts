/** Contagem do bloqueio por abandono (RN50, 19_sessao.sql) no menu. Puro: testado em ui.teste.mjs. */
import type { Sessao3 } from "../tipos";

const SEGUNDO_MS = 1000;

/** "9:41" — minutos e segundos que faltam (arredonda para cima; nunca negativo). */
export function relogioRestante(ms: number): string {
  const total = Math.max(0, Math.ceil(ms / SEGUNDO_MS));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

/** Fim do bloqueio no relógio do aparelho: `agora` (relógio do servidor) corrige a diferença entre os dois.
 *  `agoraLocal` é o Date.now() do aparelho (parâmetro para os testes). Sem bloqueio (ou data inválida): null. */
export function fimDoBloqueio(s: Pick<Sessao3, "bloqueado_ate" | "agora">, agoraLocal: number = Date.now()): number | null {
  if (!s.bloqueado_ate) return null;
  const fim = Date.parse(s.bloqueado_ate);
  if (Number.isNaN(fim)) return null;
  const servidor = s.agora ? Date.parse(s.agora) : NaN;
  const desvio = Number.isNaN(servidor) ? 0 : agoraLocal - servidor;
  return fim + desvio;
}
