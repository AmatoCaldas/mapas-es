import type Phaser from "phaser";
import { centroTile } from "../iso";
import type { Pos } from "../tipos";
import type { Previa } from "./previa";

/** Desenhos extras da retícula da v3 (a cena chama a cada mira): a trajetória dos projéteis, o ✕ onde
 *  o golpe para (pedra, aliado no caminho) e a SETA de cada empurrão/puxão previsto, com uma estrela
 *  de batida quando a unidade vai bater em algo (+2). Só desenha num Graphics que a cena dá. */

const COR_SETA = 0xffd27a;
const COR_PUXAO = 0x9fe6ff;
const COR_BATIDA = 0xff8a3c;
const COR_LINHA = 0xfff1b8;
const COR_BLOQUEIO = 0xff5a6a;

export function desenharExtrasMira(g: Phaser.GameObjects.Graphics, p: Previa | null): void {
  g.clear();
  if (!p) { g.setVisible(false); return; }
  g.setVisible(true);
  if (p.linha) trajetoria(g, p);
  if (p.bloqueio) bloqueio(g, p.bloqueio);
  for (const m of p.movimentos) seta(g, m.de, m.para, m.puxao, m.impacto > 0);
}

/** Linha tracejada do herói até o fim do golpe (o último tile da trajetória). */
function trajetoria(g: Phaser.GameObjects.Graphics, p: Previa): void {
  const fim = p.bloqueio ?? p.tiles[p.tiles.length - 1] ?? p.alvo;
  const a = centroTile(p.origem[0], p.origem[1]), b = centroTile(fim[0], fim[1]);
  const passos = Math.max(1, Math.round(Math.hypot(b.x - a.x, b.y - a.y) / 6));
  g.lineStyle(1.5, p.ok ? COR_LINHA : COR_BLOQUEIO, 0.8);
  for (let i = 0; i < passos; i += 2) {
    const t0 = i / passos, t1 = Math.min(1, (i + 1) / passos);
    g.lineBetween(a.x + (b.x - a.x) * t0, a.y - 10 + (b.y - a.y) * t0, a.x + (b.x - a.x) * t1, a.y - 10 + (b.y - a.y) * t1);
  }
}

function bloqueio(g: Phaser.GameObjects.Graphics, t: Pos): void {
  const c = centroTile(t[0], t[1]);
  g.lineStyle(3, 0x1d1b2c, 0.8).lineBetween(c.x - 5, c.y - 3, c.x + 5, c.y + 3).lineBetween(c.x - 5, c.y + 3, c.x + 5, c.y - 3);
  g.lineStyle(1.5, COR_BLOQUEIO, 1).lineBetween(c.x - 5, c.y - 3, c.x + 5, c.y + 3).lineBetween(c.x - 5, c.y + 3, c.x + 5, c.y - 3);
}

/** Seta de `de` até `para` (no chão); sem andar (bateu na hora), uma setinha curta na direção. */
function seta(g: Phaser.GameObjects.Graphics, de: Pos, para: Pos, puxao: boolean, bate: boolean): void {
  const a = centroTile(de[0], de[1]);
  let b = centroTile(para[0], para[1]);
  const cor = puxao ? COR_PUXAO : COR_SETA;
  if (a.x === b.x && a.y === b.y) b = { x: a.x + 6, y: a.y + 3 };
  const ang = Math.atan2(b.y - a.y, b.x - a.x);
  const ponta = { x: b.x - Math.cos(ang) * 2, y: b.y - Math.sin(ang) * 2 };
  for (const [largura, c, alfa] of [[4, 0x1d1b2c, 0.7], [2, cor, 1]] as const) {
    g.lineStyle(largura, c, alfa).lineBetween(a.x, a.y, ponta.x, ponta.y);
    g.fillStyle(c, alfa).fillTriangle(
      b.x + Math.cos(ang) * (largura + 1), b.y + Math.sin(ang) * (largura + 1),
      b.x + Math.cos(ang + 2.5) * (5 + largura), b.y + Math.sin(ang + 2.5) * (5 + largura),
      b.x + Math.cos(ang - 2.5) * (5 + largura), b.y + Math.sin(ang - 2.5) * (5 + largura));
  }
  if (bate) estrela(g, b.x + Math.cos(ang) * 8, b.y + Math.sin(ang) * 8);
}

/** Estrelinha de batida (+2 de impacto). */
function estrela(g: Phaser.GameObjects.Graphics, x: number, y: number): void {
  const pontos: { x: number; y: number }[] = [];
  for (let i = 0; i < 10; i++) {
    const r = i % 2 ? 2.2 : 5;
    const ang = (Math.PI * i) / 5 - Math.PI / 2;
    pontos.push({ x: x + Math.cos(ang) * r, y: y + Math.sin(ang) * r * 0.8 });
  }
  g.fillStyle(0x1d1b2c, 0.8).fillPoints(pontos.map((q) => ({ x: q.x + 0.6, y: q.y + 0.6 })), true);
  g.fillStyle(COR_BATIDA, 1).fillPoints(pontos, true);
}

/** Caixa de um rótulo com origem embaixo no meio (x = centro, y = base). */
export interface CaixaRotulo { x: number; y: number; w: number; h: number; }

/** Rótulos da prévia sobre alvos vizinhos ("derruba!" em dois goblins colados) se sobrepõem no iso:
 *  o de baixo fica, os outros sobem até não encostar em nenhum já posto. Devolve o y novo de cada um
 *  (na ordem recebida). Puro (testado em visual-golpe.teste.mjs). */
export function empilharRotulos(caixas: CaixaRotulo[], folga = 1): number[] {
  const ys = caixas.map((c) => c.y);
  const ordem = caixas.map((_, i) => i).sort((a, b) => caixas[b].y - caixas[a].y || a - b);
  const postos: number[] = [];
  for (const i of ordem) {
    const c = caixas[i];
    let y = c.y, mexeu = true;
    while (mexeu) {
      mexeu = false;
      for (const j of postos) {
        const o = caixas[j], oy = ys[j];
        const cruzaX = Math.abs(c.x - o.x) < (c.w + o.w) / 2;
        const cruzaY = y > oy - o.h && y - c.h < oy;
        if (cruzaX && cruzaY) { y = oy - o.h - folga; mexeu = true; }
      }
    }
    ys[i] = y;
    postos.push(i);
  }
  return ys;
}
