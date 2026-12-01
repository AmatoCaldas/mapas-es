import type { AlvoJogada, MsgJogada, Padrao, Pos } from "../tipos";
import { fichaDa, type Projetil } from "./catalogo-v3";
import { direcao } from "./padroes";

/** Decide COMO desenhar uma jogada (qual faixa de vfx, em que direção, em que ordem os alvos
 *  são atingidos) a partir só da mensagem. Puro, sem Phaser (testado em visual-golpe.teste.mjs);
 *  quem anima é golpes-fx.ts e magias-fx.ts. */

export interface EstiloJogada {
  padrao: Padrao | null;
  projetil: Projetil;
  /** Tipo da magia (mensagem `magia` do servidor ou, sem ela, a ficha da carta). */
  magia: string | null;
  /** Direção do golpe no grid (eixo dominante de herói → alvo). */
  d: Pos | null;
  /** Alcance > 1 sem padrão de linha: algo voa até o alvo. */
  longe: boolean;
}

const manhattan = (a: Pos, b: Pos) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]);
const LINHA = new Set<string>(["PROJETIL", "PERFURANTE", "RICOCHETE"]);

export function estiloDaJogada(m: MsgJogada, origem: Pos | null): EstiloJogada {
  const ficha = fichaDa(m.carta_id, m.carta);
  const padrao = (m.padrao ?? ficha?.padrao ?? null) as Padrao | null;
  const longe = !!origem && manhattan(origem, m.alvo) > 1;
  let projetil: Projetil = ficha?.projetil ?? null;
  if (!projetil && padrao && LINHA.has(padrao)) projetil = "flecha";
  if (!projetil && !padrao && longe) projetil = "magico";         // consumível da v2 lançado de longe
  return { padrao, projetil, magia: m.magia?.tipo ?? null, d: origem ? direcao(origem, m.alvo) : null, longe };
}

/** Alvos na ordem em que o golpe chega neles: perfurante/varredura pela distância do herói
 *  (estável); ricochete e corrente na ordem do servidor (é a ordem dos saltos). */
export function ordemDosAlvos(alvos: AlvoJogada[], origem: Pos | null, padrao: Padrao | null): AlvoJogada[] {
  if (!origem || padrao === "RICOCHETE" || padrao === "CORRENTE") return [...alvos];
  return alvos.map((a, i) => ({ a, i })).sort((p, q) => manhattan(origem, [p.a.x, p.a.y]) - manhattan(origem, [q.a.x, q.a.y]) || p.i - q.i)
    .map((p) => p.a);
}

/** Onde o voo termina: o último tile da trajetória (o servidor manda o caminho em `tiles`), ou o alvo. */
export function pontaDoVoo(m: MsgJogada, padrao: Padrao | null): Pos {
  if (padrao && LINHA.has(padrao) && m.tiles?.length) {
    if (padrao === "RICOCHETE") {                     // tiles = trajetória + um tile por salto: o voo vai até o 1º alvo
      const primeiro = m.alvos?.[0];
      return primeiro ? [primeiro.x, primeiro.y] : m.tiles[m.tiles.length - 1];
    }
    return m.tiles[m.tiles.length - 1];
  }
  return m.alvo;
}

/** Elos da corrente elétrica: a `cadeia` da magia ou, sem ela, os alvos na ordem dos saltos. */
export function cadeiaDe(m: MsgJogada): Pos[] {
  if (m.magia?.cadeia?.length) return m.magia.cadeia;
  if (m.alvos?.length) return m.alvos.map((a) => [a.x, a.y] as Pos);
  return [m.alvo];
}

/** Escala da varredura: a faixa (64 px) cobre ~3 tiles; largura 5 estica. */
export function escalaVarredura(largura: number | undefined): number {
  return Math.max(1, (largura ?? 3) / 3);
}

/** Texto do número sobre quem foi atingido (ataque −N, defesa 🛡+N, suporte +N). */
export function textoDoAlvo(categoria: string, efeito: number): string {
  if (categoria === "ATAQUE") return efeito > 0 ? `-${efeito}` : "bloqueou";
  if (categoria === "DEFESA") return `🛡+${efeito}`;
  return efeito > 0 ? `+${efeito}` : "vida cheia";
}
