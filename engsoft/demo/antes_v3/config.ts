/** Configurações do jogador, guardadas no localStorage (valem para todas as abas deste navegador).
 *  A cena (onda 2) lê a velocidade das animações por velocidadeAnimacao(). */

export type Velocidade = 1 | 1.5 | 2;
export type SegundosTurno = 0 | 30 | 45 | 60;      // 0 = sem limite (contrato: partida.segundos_turno)
export type ModoLobby = "MASMORRA" | "CLASSICO" | "PVPVE";

export interface Config {
  volumeMusica: number;        // 0–1
  volumeEfeitos: number;       // 0–1
  mudo: boolean;
  velocidade: Velocidade;
  reduzirMovimento: boolean;
  segundosTurno: SegundosTurno; // último tempo de turno escolhido no lobby
  modoLobby: ModoLobby;         // últimos modo, classe e região escolhidos no lobby
  classeLobby: number | null;   // (null = o primeiro da lista; o lobby confere se ainda existem)
  regiaoLobby: number | null;
}

const CHAVE = "mapas.config";
const PADRAO: Config = {
  volumeMusica: 0.45, volumeEfeitos: 0.7, mudo: false, velocidade: 1, reduzirMovimento: false, segundosTurno: 45,
  modoLobby: "MASMORRA", classeLobby: null, regiaoLobby: null,
};
export const VELOCIDADES: readonly Velocidade[] = [1, 1.5, 2];
export const TEMPOS_TURNO: readonly SegundosTurno[] = [30, 45, 60, 0];
export const MODOS_LOBBY: readonly ModoLobby[] = ["MASMORRA", "CLASSICO", "PVPVE"];

const entre01 = (v: unknown, padrao: number) => (typeof v === "number" && v >= 0 && v <= 1 ? v : padrao);
const idOuNulo = (v: unknown): number | null => (typeof v === "number" && Number.isInteger(v) && v > 0 ? v : null);

type Ouvinte = (c: Readonly<Config>) => void;
const ouvintes = new Set<Ouvinte>();
let atual: Config = carregar();

/** Lê o que estiver salvo, descartando campos inválidos (o localStorage é editável pelo usuário). */
function carregar(): Config {
  let salvo: Partial<Config> = {};
  try { salvo = JSON.parse(localStorage.getItem(CHAVE) ?? "{}") ?? {}; } catch { /* JSON quebrado: volta ao padrão */ }
  return {
    volumeMusica: entre01(salvo.volumeMusica, PADRAO.volumeMusica),
    volumeEfeitos: entre01(salvo.volumeEfeitos, PADRAO.volumeEfeitos),
    mudo: typeof salvo.mudo === "boolean" ? salvo.mudo : PADRAO.mudo,
    velocidade: VELOCIDADES.includes(salvo.velocidade as Velocidade) ? (salvo.velocidade as Velocidade) : PADRAO.velocidade,
    reduzirMovimento: typeof salvo.reduzirMovimento === "boolean" ? salvo.reduzirMovimento : PADRAO.reduzirMovimento,
    segundosTurno: TEMPOS_TURNO.includes(salvo.segundosTurno as SegundosTurno)
      ? (salvo.segundosTurno as SegundosTurno) : PADRAO.segundosTurno,
    modoLobby: MODOS_LOBBY.includes(salvo.modoLobby as ModoLobby) ? (salvo.modoLobby as ModoLobby) : PADRAO.modoLobby,
    classeLobby: idOuNulo(salvo.classeLobby),
    regiaoLobby: idOuNulo(salvo.regiaoLobby),
  };
}

export function config(): Readonly<Config> {
  return atual;
}

export function salvarConfig(mudancas: Partial<Config>): void {
  atual = { ...atual, ...mudancas };
  try { localStorage.setItem(CHAVE, JSON.stringify(atual)); } catch { /* modo privado sem storage: vale só na sessão */ }
  for (const f of ouvintes) f(atual);
}

/** Avisa quando algo muda; devolve a função que cancela o aviso. */
export function aoMudarConfig(f: Ouvinte): () => void {
  ouvintes.add(f);
  return () => ouvintes.delete(f);
}

/** Multiplicador de velocidade das animações da cena (1, 1.5 ou 2): duração = base / velocidade. */
export function velocidadeAnimacao(): number {
  return atual.velocidade;
}

/** O jogador pediu menos movimento (aqui ou no sistema operacional). */
export function menosMovimento(): boolean {
  return atual.reduzirMovimento || matchMedia("(prefers-reduced-motion: reduce)").matches;
}
