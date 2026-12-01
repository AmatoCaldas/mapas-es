import Phaser from "phaser";
import { centroTile, dimensoes } from "../../iso";
import type { Estado, Pos } from "../../tipos";
import { ehPvpve, luzDosTiles } from "./regras";

/** Névoa de guerra do PvPvE. O servidor já não manda o que está fora da visão do grupo: a névoa é
 *  o feedback visual disso. O terreno é todo conhecido, então os tiles só escurecem (tinta azulada,
 *  que vale também para os blocos altos), com borda suave, e uns fiapos de névoa passam por cima. */

const COR_NEVOA = { r: 0x34, g: 0x36, b: 0x5e };        // multiplica a cor do tile
const TRANSICAO_MS = 320;
const FIAPOS = 22;
const ALFA_FIAPO = 0.16;

export class CamadaNevoa {
  private luzAtual: number[] = [];
  private ligada = false;
  private tween: Phaser.Tweens.Tween | null = null;
  private fiapos: Phaser.GameObjects.Image[] = [];

  constructor(private cena: Phaser.Scene, private tiles: () => Phaser.GameObjects.Image[]) {}

  /** Mapa novo: esquece a luz anterior (o próximo estado pinta do zero). */
  reiniciar(): void {
    this.tween?.stop();
    this.luzAtual = [];
    this.ligada = false;
    for (const f of this.fiapos) f.destroy();
    this.fiapos = [];
  }

  atualizar(e: Estado): void {
    if (!ehPvpve(e)) { if (this.ligada) this.desligar(); return; }
    const { largura, altura } = dimensoes();
    const alvo = luzDosTiles(e, largura, altura);
    const de = this.luzAtual.length === alvo.length ? this.luzAtual : new Array<number>(alvo.length).fill(this.ligada ? 0 : 1);
    this.ligada = true;
    this.tween?.stop();
    const t = { v: 0 };
    this.tween = this.cena.tweens.add({
      targets: t, v: 1, duration: TRANSICAO_MS, ease: "Sine.out",
      onUpdate: () => this.pintar(de, alvo, t.v),
      onComplete: () => this.pintar(de, alvo, 1),
    });
    this.luzAtual = alvo;
    this.espalharFiapos(alvo, largura, altura);
  }

  /** Luz atual de um tile (0 = névoa cheia), para quem desenha por cima decidir o que esmaecer. */
  luz(p: Pos): number {
    if (!this.ligada) return 1;
    const { largura } = dimensoes();
    return this.luzAtual[p[1] * largura + p[0]] ?? 1;
  }

  private pintar(de: number[], para: number[], t: number): void {
    const { largura } = dimensoes();
    for (const img of this.tiles()) {
      const [x, y] = img.getData("t") as Pos;
      const i = y * largura + x;
      const l = de[i] + (para[i] - de[i]) * t;
      img.setTint(l >= 0.999 ? 0xffffff : misturar(l));
    }
  }

  private desligar(): void {
    this.tween?.stop();
    for (const img of this.tiles()) img.clearTint();
    for (const f of this.fiapos) f.destroy();
    this.fiapos = [];
    this.luzAtual = [];
    this.ligada = false;
  }

  /** Fiapos de névoa vagando sobre os tiles escuros (reposicionados quando a visão muda). */
  private espalharFiapos(luz: number[], largura: number, altura: number): void {
    if (!this.cena.textures.exists("fiapo")) criarTexturaFiapo(this.cena);
    const escuros: Pos[] = [];
    for (let y = 0; y < altura; y++) for (let x = 0; x < largura; x++) if (luz[y * largura + x] === 0) escuros.push([x, y]);
    while (this.fiapos.length < FIAPOS) {
      const f = this.cena.add.image(0, 0, "fiapo").setAlpha(0).setBlendMode(Phaser.BlendModes.SCREEN);
      this.fiapos.push(f);
    }
    this.fiapos.forEach((f, i) => {
      this.cena.tweens.killTweensOf(f);
      const p = escuros.length ? escuros[(i * 97 + 13) % escuros.length] : null;
      if (!p) { f.setVisible(false); return; }
      const c = centroTile(p[0], p[1]);
      f.setVisible(true).setPosition(c.x, c.y - 6).setDepth(p[0] + p[1] + 0.9).setScale(1.4 + (i % 3) * 0.5, 0.8 + (i % 2) * 0.3);
      this.cena.tweens.add({ targets: f, alpha: ALFA_FIAPO, duration: 900, ease: "Sine.out" });
      this.cena.tweens.add({ targets: f, x: c.x + 18 - (i % 4) * 9, y: c.y - 10, duration: 5200 + i * 211, yoyo: true, repeat: -1, ease: "Sine.inOut" });
    });
  }
}

/** Cor da tinta para uma luz entre 0 (névoa) e 1 (branco, sem tinta). */
export function misturar(luz: number): number {
  const c = (n: number) => Math.round(n + (255 - n) * luz);
  return (c(COR_NEVOA.r) << 16) | (c(COR_NEVOA.g) << 8) | c(COR_NEVOA.b);
}

function criarTexturaFiapo(cena: Phaser.Scene): void {
  const tex = cena.textures.createCanvas("fiapo", 48, 20);
  if (!tex) return;
  const ctx = tex.getContext();
  ctx.scale(1, 0.45);                                   // elipse achatada, como o chão iso
  const g = ctx.createRadialGradient(24, 22, 1, 24, 22, 22);
  g.addColorStop(0, "rgba(190,196,240,0.9)");
  g.addColorStop(1, "rgba(190,196,240,0)");
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.arc(24, 22, 22, 0, Math.PI * 2);
  ctx.fill();
  tex.refresh();
}
