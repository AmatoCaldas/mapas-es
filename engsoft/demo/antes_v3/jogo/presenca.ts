import type { Estado, Jogador, Mochila, Pos } from "../tipos";

/** Presença na partida (v3): há quanto tempo alguém caiu da conexão, o selo do card do grupo
 *  (desistiu/abandonou) e quem está colado em você para receber um item. Puro (presenca.teste.mjs). */

const MIN_MS = 60_000;

/** "caiu agora", "caiu há 3 min", "caiu há 1 h 05". `agoraMs` já no relógio do servidor. */
export function tempoFora(desde: string | null | undefined, agoraMs: number): string | null {
  if (!desde) return null;
  const ms = agoraMs - Date.parse(desde);
  if (!Number.isFinite(ms)) return null;
  const min = Math.max(0, Math.floor(ms / MIN_MS));
  if (min < 1) return "caiu agora";
  if (min < 60) return `caiu há ${min} min`;
  return `caiu há ${Math.floor(min / 60)} h ${String(min % 60).padStart(2, "0")}`;
}

/** Registro quando alguém aparece conectado: só é "reconectou" se já tinha estado nesta sessão. */
export function fraseVoltaConexao(apelido: string, jaEsteve: boolean): string {
  return jaEsteve ? `${apelido} reconectou.` : `${apelido} entrou na partida.`;
}

export type Selo = "desistiu" | "abandonou" | "extraiu" | "caiu" | null;

/** Selo do card pelo resultado. */
export function seloDe(j: Jogador): Selo {
  switch (j.resultado) {
    case "DESISTIU": return "desistiu";
    case "ABANDONOU": return "abandonou";
    case "EXTRAIU": return "extraiu";
    case "MORREU": return "caiu";
    default: return null;
  }
}

/** Aliados que podem receber um item agora (mochila.passar): do meu grupo, de pé, na expedição e
 *  a exatamente 1 tile (Manhattan) de mim. Eu mesmo não conto. */
export function recebedores(e: Estado | undefined, eu: number): Jogador[] {
  const meu = e?.jogadores.find((j) => j.id === eu);
  if (!e || !meu || meu.vida <= 0 || (meu.resultado ?? "EM_JOGO") !== "EM_JOGO") return [];
  const grupo = meu.grupo ?? e.grupo;
  return e.jogadores.filter((j) => j.id !== eu && j.vida > 0 && (j.resultado ?? "EM_JOGO") === "EM_JOGO"
    && (grupo === undefined || j.grupo === undefined || j.grupo === grupo)
    && Math.abs(j.x - meu.x) + Math.abs(j.y - meu.y) === 1);
}

/** Aliado de pé neste tile (para soltar um item em cima dele no mapa). */
export function aliadoEm(e: Estado | undefined, eu: number, p: Pos): Jogador | undefined {
  return recebedores(e, eu).find((j) => j.x === p[0] && j.y === p[1]);
}

/** Quantos itens da mochila são loot desta partida (em risco: caem no saco ao desistir). */
export function itensEmRisco(m: Mochila | null | undefined): number {
  return (m?.itens ?? []).filter((i) => i.em_risco).length;
}

/** Frase do Desistir com o número de itens do saco. */
export function fraseDesistir(emRisco: number): string {
  const saco = emRisco > 0 ? `O loot em risco (${emRisco} ${emRisco === 1 ? "item" : "itens"}) cai num saco no seu tile para o grupo pegar.`
    : "Você não tem loot em risco agora: nada cai no chão.";
  return `Você sai da expedição agora. ${saco} O que você trouxe continua seu. Sem penalidade.`;
}
