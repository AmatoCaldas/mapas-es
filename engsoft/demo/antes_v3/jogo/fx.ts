import Phaser from "phaser";
import { menosMovimento, velocidadeAnimacao } from "../config";
import { centroTile } from "../iso";
import { LADO_ICONE_MUNDO } from "../pixel-tela";
import type { Pos } from "../tipos";

/** Efeitos visuais curtos da cena (números, faíscas, projéteis, tremida, faixas de texto).
 *  Toda duração passa por d(): a velocidade das animações da Configuração vale para tudo. */

const PROFUNDIDADE_FX = 300;     // acima das unidades e da telegrafia, abaixo de nada

export class Fx {
  /** Multiplicador extra (fase dos inimigos com muitas ações anda mais depressa). */
  pressa = 1;

  constructor(private cena: Phaser.Scene) {}

  /** Duração ajustada pela velocidade escolhida pelo jogador. */
  d(ms: number): number {
    return Math.max(16, ms / (velocidadeAnimacao() * this.pressa));
  }

  esperar(ms: number): Promise<void> {
    return new Promise((r) => this.cena.time.delayedCall(this.d(ms), r));
  }

  tween(cfg: Phaser.Types.Tweens.TweenBuilderConfig): Promise<void> {
    return new Promise((r) => {
      this.cena.tweens.add({ ...cfg, duration: this.d(Number(cfg.duration ?? 200)), onComplete: () => r() });
    });
  }

  /** Número que sobe e some (dano, cura, escudo); `grande` para golpes de chefe. */
  numero(alvo: Pos | { x: number; y: number }, texto: string, corTexto: string, grande = false): void {
    const c = Array.isArray(alvo) ? centroTile(alvo[0], alvo[1]) : alvo;
    const t = this.cena.add.text(c.x + Phaser.Math.Between(-4, 4), c.y - 30, texto, {
      fontFamily: "Trebuchet MS, Segoe UI, sans-serif", fontSize: grande ? "15px" : "11px", fontStyle: "bold",
      color: corTexto, stroke: "#1d1b2c", strokeThickness: 3,
    }).setOrigin(0.5).setDepth(PROFUNDIDADE_FX + 10).setResolution(4).setScale(0.6);
    this.cena.tweens.add({ targets: t, scale: 1, duration: this.d(120), ease: "Back.out" });
    this.cena.tweens.add({ targets: t, y: t.y - 16, alpha: 0, delay: this.d(350), duration: this.d(900), ease: "Cubic.in",
      onComplete: () => t.destroy() });
  }

  /** Faixa de texto sobre um ponto do mundo ("FASE 2!", "Congelado!"). */
  faixa(x: number, y: number, texto: string, corTexto: string, tamanho = 12): Promise<void> {
    const t = this.cena.add.text(x, y, texto, {
      fontFamily: "Palatino Linotype, Georgia, serif", fontSize: `${tamanho}px`, fontStyle: "bold", color: corTexto,
      stroke: "#1d1b2c", strokeThickness: 4,
    }).setOrigin(0.5).setDepth(PROFUNDIDADE_FX + 20).setResolution(4).setScale(0.2).setAlpha(0);
    return new Promise((fim) => {
      this.cena.tweens.chain({ targets: t, tweens: [
        { scale: 1, alpha: 1, duration: this.d(220), ease: "Back.out" },
        { y: y - 10, duration: this.d(650) },
        { alpha: 0, y: y - 16, duration: this.d(250), onComplete: () => { t.destroy(); fim(); } },
      ] });
    });
  }

  /** Estouro de faíscas a partir de um ponto. */
  faiscas(x: number, y: number, corHex: number, n = 10, raio = 16, profundidade = PROFUNDIDADE_FX): void {
    for (let i = 0; i < n; i++) {
      const a = (Math.PI * 2 * i) / n + Math.random() * 0.5;
      const r = raio * (0.5 + Math.random() * 0.6);
      const p = this.cena.add.image(x, y, "faisca").setTint(corHex).setDepth(profundidade).setScale(Math.random() < 0.3 ? 1 : 0.67);
      this.cena.tweens.add({ targets: p, x: x + Math.cos(a) * r, y: y + Math.sin(a) * r * 0.55 - 4, alpha: 0,
        duration: this.d(380 + Math.random() * 200), ease: "Cubic.out", onComplete: () => p.destroy() });
    }
  }

  /** Nuvenzinha de fumaça (alguém aparece ou some). */
  puff(x: number, y: number, corHex = 0xd8d2ec, profundidade = PROFUNDIDADE_FX): void {
    for (let i = 0; i < 7; i++) {
      const a = (Math.PI * 2 * i) / 7;
      const p = this.cena.add.image(x, y - 4, "faisca").setTint(corHex).setScale(2.2).setAlpha(0.85).setDepth(profundidade);
      this.cena.tweens.add({ targets: p, x: x + Math.cos(a) * 11, y: y - 4 + Math.sin(a) * 6 - 3, scale: 0.4, alpha: 0,
        duration: this.d(420), ease: "Sine.out", onComplete: () => p.destroy() });
    }
  }

  /** Anel que se abre no chão (iso: elipse 2:1). */
  anel(x: number, y: number, corHex: number, raio = 18, profundidade = PROFUNDIDADE_FX - 1): void {
    const g = this.cena.add.graphics().setDepth(profundidade);
    const estado = { r: 2, a: 1 };
    this.cena.tweens.add({ targets: estado, r: raio, a: 0, duration: this.d(450), ease: "Cubic.out",
      onUpdate: () => { g.clear().lineStyle(2, corHex, estado.a).strokeEllipse(x, y, estado.r * 2, estado.r); },
      onComplete: () => g.destroy() });
  }

  /** Tile que pisca (acerto de área). */
  clarao(tiles: Pos[], corHex: number): void {
    for (const [x, y] of tiles) {
      const c = centroTile(x, y);
      const img = this.cena.add.image(c.x, c.y, "realce").setTint(corHex).setAlpha(0.9).setDepth(x + y + 0.18);
      this.cena.tweens.add({ targets: img, alpha: 0, duration: this.d(500), ease: "Cubic.in", onComplete: () => img.destroy() });
    }
  }

  /** Projétil de A até B (flecha, magia, cuspe). */
  projetil(de: { x: number; y: number }, para: { x: number; y: number }, corHex: number): Promise<void> {
    const p = this.cena.add.image(de.x, de.y - 14, "faisca").setTint(corHex).setScale(2).setDepth(PROFUNDIDADE_FX);
    const rastro = this.cena.time.addEvent({ delay: 25, loop: true, callback: () => {
      const r = this.cena.add.image(p.x, p.y, "faisca").setTint(corHex).setAlpha(0.6).setDepth(PROFUNDIDADE_FX - 1);
      this.cena.tweens.add({ targets: r, alpha: 0, scale: 0.3, duration: 200, onComplete: () => r.destroy() });
    } });
    const dist = Phaser.Math.Distance.Between(de.x, de.y, para.x, para.y);
    return this.tween({ targets: p, x: para.x, y: para.y - 14, duration: 120 + dist * 2.2, ease: "Sine.in" }).then(() => {
      rastro.remove();
      p.destroy();
    });
  }

  /** Câmera treme (golpe forte); quem pediu menos movimento não recebe. */
  tremer(forca = 0.004, ms = 160): void {
    if (menosMovimento()) return;
    this.cena.cameras.main.shake(this.d(ms), forca);
  }

  /** Lampejo de cor no sprite (acerto, cura). */
  piscar(alvo: Phaser.GameObjects.Sprite, corHex: number, ms = 90): Promise<void> {
    alvo.setTintFill(corHex);
    return this.esperar(ms).then(() => { if (alvo.active) alvo.clearTint(); });
  }

  /** Item (ícone) saltando num arco de um ponto até um tile; devolve a imagem (quem chamou decide quando some). */
  saltar(textura: string, de: { x: number; y: number }, para: Pos, atraso = 0, quadro?: number): Promise<Phaser.GameObjects.Image> {
    const c = centroTile(para[0], para[1]);
    const img = this.cena.add.image(de.x, de.y - 10, textura, quadro).setDepth(PROFUNDIDADE_FX).setScale(0.2);
    const fonte = this.cena.textures.getFrame(textura, quadro);
    // termina em 1× (ícones de 16 px): escala quebrada no fim deixava pixels de tamanhos diferentes
    const escala = Math.min(1, LADO_ICONE_MUNDO / Math.max(fonte?.width ?? LADO_ICONE_MUNDO, fonte?.height ?? LADO_ICONE_MUNDO));
    const meio = { x: (de.x + c.x) / 2 + Phaser.Math.Between(-6, 6), y: Math.min(de.y, c.y) - 26 };
    const curva = new Phaser.Curves.QuadraticBezier(new Phaser.Math.Vector2(de.x, de.y - 10),
      new Phaser.Math.Vector2(meio.x, meio.y), new Phaser.Math.Vector2(c.x + Phaser.Math.Between(-5, 5), c.y - 4));
    const t = { v: 0 };
    return new Promise((fim) => {
      this.cena.tweens.add({ targets: t, v: 1, delay: this.d(atraso), duration: this.d(480), ease: "Sine.inOut",
        onUpdate: () => { const p = curva.getPoint(t.v); img.setPosition(p.x, p.y).setScale(escala * Math.min(1, 0.3 + t.v)); },
        onComplete: () => { this.faiscas(img.x, img.y, 0xfff1a8, 5, 8); fim(img); } });
    });
  }
}
