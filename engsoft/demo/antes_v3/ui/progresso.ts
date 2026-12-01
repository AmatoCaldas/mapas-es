/** Progressão do jogador (nível, XP, ouro) vinda de GET /api/progresso (pacote P, onda 2).
 *  Servidor sem a rota (404), fora do ar ou com resposta estranha: devolve null e a interface
 *  esconde o bloco — nunca mostra número inventado. */
import { sessao } from "../api";

export interface Progresso { nivel: number; xp: number; xp_nivel: number; xp_proximo: number; ouro: number; }

const VALIDADE_MS = 15_000;            // menu ↔ acampamento ↔ lobby não repetem a chamada a cada troca de tela
let cache: { quando: number; token: string; valor: Promise<Progresso | null> } | null = null;

const inteiro = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) && v >= 0 ? Math.floor(v) : null);

/** Aceita só o formato do contrato; qualquer campo faltando ou negativo → null. */
export function normalizarProgresso(bruto: unknown): Progresso | null {
  if (!bruto || typeof bruto !== "object") return null;
  const b = bruto as Record<string, unknown>;
  const p = { nivel: inteiro(b.nivel), xp: inteiro(b.xp), xp_nivel: inteiro(b.xp_nivel), xp_proximo: inteiro(b.xp_proximo), ouro: inteiro(b.ouro) };
  if (Object.values(p).some((v) => v === null) || p.nivel! < 1) return null;
  return p as Progresso;
}

/** Fração da barra de XP (0–1), à prova de xp_proximo zero. */
export function fracaoXp(p: Progresso): number {
  return p.xp_proximo > 0 ? Math.min(1, p.xp_nivel / p.xp_proximo) : 1;
}

async function pedir(token: string): Promise<Progresso | null> {
  try {
    const r = await fetch("/api/progresso", { headers: { Authorization: `Bearer ${token}` } });
    if (!r.ok) return null;
    return normalizarProgresso(await r.json());
  } catch {
    return null;
  }
}

/** Progresso do jogador logado (com cache curto); `novo` ignora o cache (ex.: voltou de uma partida). */
export function buscarProgresso(novo = false): Promise<Progresso | null> {
  const s = sessao();
  if (!s) return Promise.resolve(null);
  const agora = Date.now();
  if (novo || !cache || cache.token !== s.token || agora - cache.quando > VALIDADE_MS) {
    cache = { quando: agora, token: s.token, valor: pedir(s.token) };
  }
  return cache.valor;
}

/** Esquece o cache (saiu da conta, terminou uma partida). */
export function esquecerProgresso(): void {
  cache = null;
}

/** Guarda um progresso que já chegou por outra rota (o Mercador devolve o novo a cada negócio):
 *  o menu e o topo das telas mostram o ouro certo na hora, sem esperar o cache vencer. */
export function guardarProgresso(bruto: unknown): void {
  const s = sessao();
  const p = normalizarProgresso(bruto);
  cache = s && p ? { quando: Date.now(), token: s.token, valor: Promise.resolve(p) } : null;
}
