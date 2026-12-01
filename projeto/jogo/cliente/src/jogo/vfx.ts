import Phaser from "phaser";
import { velocidadeAnimacao } from "../config";
import { centroTile } from "../iso";
import type { Pos } from "../tipos";
import type { Fx } from "./fx";
import { VFX, direcaoMaisProxima, type FaixaVfx } from "./vfx-indice";

/** Toca as faixas de assets/vfx/ (pacote R) no mundo: no centro do tile, giradas para a direção do
 *  golpe, voando de A até B ou esticadas entre dois pontos. Os direcionais são desenhados apontando
 *  para a direita; os "vistos de cima" (varredura, estocada) giram e depois achatam Y×0,5, o que os
 *  põe no chão isométrico. Os projéteis vêm pré-girados em 16 direções (`angulos` no índice): em vez
 *  de girar, o sprite usa o quadro da direção mais perto. Toda duração passa pela velocidade das
 *  animações do jogador. */

const PROFUNDIDADE = 300;
/** Lado de um tile visto de cima, em px, depois de girar 45° e achatar (32 de largura no iso / √2). */
export const TILE_TOPO = 32 / Math.SQRT2;
const MS_QUADRO_UNICO = 260;

export interface OpcoesVfx {
  escala?: number; tint?: number; alpha?: number; profundidade?: number;
  /** Ângulo na tela (rad), só nos direcionais: gira o sprite ou, nos pré-girados, escolhe o quadro. */
  angulo?: number;
  /** Loop: o sprite fica até `ms` e some com fade. */
  ms?: number;
  blend?: boolean;
}

export interface Ponto { x: number; y: number; }

/** Ângulo na tela de um passo no grid (dx, dy): o iso transforma (1,0) em (16, 8). */
export function anguloTela(d: Pos): number {
  return Math.atan2((d[0] + d[1]) * 8, (d[0] - d[1]) * 16);
}

/** Ângulo "visto de cima" para um sprite que depois é achatado (Y×0,5): direção do grid + 45°. */
export function anguloTopo(d: Pos): number {
  return Math.atan2(d[1], d[0]) + Math.PI / 4;
}

export class Vfx {
  /** `fx` é lido na hora: o animador nasce antes da cena criar o Fx (create()). */
  constructor(private cena: Phaser.Scene, private fxDe: () => Fx) {}

  private get fx(): Fx { return this.fxDe(); }

  existe(nome: string): boolean { return this.cena.textures.exists(`vfx-${nome}`); }

  private faixa(nome: string): FaixaVfx | null {
    return this.existe(nome) ? VFX[nome] ?? null : null;
  }

  private escalaTempo(): number { return velocidadeAnimacao() * this.fx.pressa; }

  /** Sprite da faixa já animando; `pivo` usa o ponto de origem dos direcionais em vez do centro.
   *  Pré-girados (projéteis) escolhem a direção desenhada mais perto de `angulo` e não giram. */
  criar(nome: string, x: number, y: number, op: OpcoesVfx = {}, pivo = false): Phaser.GameObjects.Sprite | null {
    const f = this.faixa(nome);
    if (!f) return null;
    const ancora = pivo && f.pivo ? f.pivo : f.centro;
    const d = f.angulos ? direcaoMaisProxima(op.angulo ?? 0, f.angulos) : 0;
    const s = this.cena.add.sprite(x, y, `vfx-${nome}`, d * f.quadros).setOrigin(ancora[0] / f.quadro, ancora[1] / f.quadro)
      .setDepth(op.profundidade ?? PROFUNDIDADE).setScale(op.escala ?? 1).setAlpha(op.alpha ?? 1)
      .setRotation(f.angulos ? 0 : (op.angulo ?? 0));
    if (op.tint !== undefined) s.setTint(op.tint);
    if (op.blend) s.setBlendMode(Phaser.BlendModes.ADD);
    if (f.quadros > 1) { s.play(f.angulos ? `vfx-${nome}-${d}` : `vfx-${nome}`); s.anims.timeScale = this.escalaTempo(); }
    return s;
  }

  /** Toca uma vez e some (loop: fica `ms` e some com fade). Resolve ao terminar. */
  tocar(nome: string, x: number, y: number, op: OpcoesVfx = {}, pivo = false): Promise<void> {
    const s = this.criar(nome, x, y, op, pivo);
    return s ? this.terminar(nome, s, op.ms) : Promise.resolve();
  }

  /** Toca no centro do tile. */
  noTile(nome: string, p: Pos, op: OpcoesVfx = {}): Promise<void> {
    const c = centroTile(p[0], p[1]);
    return this.tocar(nome, c.x, c.y, { profundidade: p[0] + p[1] + 0.7, ...op });
  }

  private terminar(nome: string, s: Phaser.GameObjects.Sprite, ms?: number): Promise<void> {
    const f = VFX[nome];
    return new Promise((fim) => {
      const sumir = () => {
        this.cena.tweens.add({ targets: s, alpha: 0, duration: this.fx.d(160), onComplete: () => { s.destroy(); fim(); } });
      };
      if (f.loop || f.quadros <= 1) { this.cena.time.delayedCall(this.fx.d(ms ?? MS_QUADRO_UNICO), sumir); return; }
      s.once(Phaser.Animations.Events.ANIMATION_COMPLETE, () => { s.destroy(); fim(); });
      this.cena.time.delayedCall(this.fx.d(3000), () => { if (s.active) { s.destroy(); fim(); } });   // nunca trava a fila
    });
  }

  /** Golpe "visto de cima" no chão iso (varredura, estocada): gira para a direção do grid e achata. */
  noChao(nome: string, x: number, y: number, d: Pos, op: OpcoesVfx & { comprimento?: number } = {}): Promise<void> {
    const f = this.faixa(nome);
    if (!f) return Promise.resolve();
    const caixa = this.cena.add.container(x, y).setDepth(op.profundidade ?? PROFUNDIDADE).setScale(1, 0.5);
    const s = this.criar(nome, 0, 0, { ...op, profundidade: 0, angulo: anguloTopo(d) }, true)!;
    if (op.comprimento) s.setScale((op.comprimento * TILE_TOPO) / f.quadro, op.escala ?? 1);
    caixa.add(s);
    return this.terminar(nome, s, op.ms).then(() => { caixa.destroy(); });
  }

  /** Projétil voando de A até B (na direção do voo: pré-girado, ou girado), com rastro de faíscas. */
  voar(nome: string, de: Ponto, para: Ponto, op: OpcoesVfx & { ms?: number; altura?: number } = {}): Promise<void> {
    const alt = op.altura ?? 14;
    const ang = Math.atan2(para.y - de.y, para.x - de.x);
    const s = this.criar(nome, de.x, de.y - alt, { ...op, angulo: ang }, true);
    if (!s) return this.fx.projetil(de, para, op.tint ?? 0xffffff);
    const dist = Phaser.Math.Distance.Between(de.x, de.y, para.x, para.y);
    const rastro = this.cena.time.addEvent({ delay: 30, loop: true, callback: () => {
      const r = this.cena.add.image(s.x, s.y, "faisca").setTint(op.tint ?? 0xfff1b8).setAlpha(0.55).setDepth(s.depth - 0.01);
      this.cena.tweens.add({ targets: r, alpha: 0, scale: 0.3, duration: 220, onComplete: () => r.destroy() });
    } });
    return this.fx.tween({ targets: s, x: para.x, y: para.y - alt, duration: op.ms ?? 110 + dist * 1.8, ease: "Sine.in" })
      .then(() => { rastro.remove(); s.destroy(); });
  }

  /** Faixa esticada de A até B (corrente elétrica entre dois inimigos). */
  esticar(nome: string, de: Ponto, para: Ponto, op: OpcoesVfx = {}): Promise<void> {
    const f = this.faixa(nome);
    if (!f) return Promise.resolve();
    const ang = Math.atan2(para.y - de.y, para.x - de.x);
    const dist = Phaser.Math.Distance.Between(de.x, de.y, para.x, para.y);
    const s = this.criar(nome, de.x, de.y, { blend: true, ...op, angulo: ang }, true)!;
    s.setScale(dist / f.quadro, op.escala ?? 1);
    return this.terminar(nome, s, op.ms ?? 420);
  }

  /** Sprite que fica no mundo até alguém destruí-lo (chamas no chão, fumaça, muralha). */
  fixo(nome: string, p: Pos, op: OpcoesVfx = {}): Phaser.GameObjects.Sprite | null {
    const c = centroTile(p[0], p[1]);
    return this.criar(nome, c.x, c.y, { profundidade: p[0] + p[1] + 0.09, ...op });
  }
}
