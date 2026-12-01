import Phaser from "phaser";
import { centroBloco } from "../iso";
import type { EfeitoAtivo, Pos } from "../tipos";
import { CHEFES, PE_CHEFE, PE_COMUM, PERSONAGENS } from "./recursos";

/** Um boneco no mapa (jogador, inimigo ou chefe 2×2): sprite, sombra, barra de vida e os
 *  ícones de estado por cima. A posição (x, y) é o tile — no chefe, o canto superior esquerdo. */

const MAX_ICONES = 3;
const LARGURA_BARRA = 16;
const ESCALA_DESCONECTADO = 1.15;     // o selo de desconectado é o que o grupo mais precisa ver

/** PvPvE: grupo da unidade (anel no chão e etiqueta com o apelido). */
export interface MarcaGrupo { cor: number; corTexto: string; apelido: string; meu: boolean; eu: boolean; }

export class Unidade {
  readonly s: Phaser.GameObjects.Sprite;
  readonly tam: 1 | 2;
  readonly folha: string;
  readonly chefe: boolean;
  private sombra: Phaser.GameObjects.Image;
  private barra: Phaser.GameObjects.Graphics;
  private icones: Phaser.GameObjects.Image[] = [];
  private efeitosAtuais = "";
  private anel: Phaser.GameObjects.Graphics | null = null;
  private etiqueta: Phaser.GameObjects.Text | null = null;
  private marcaAtual = "";
  x = 0;
  y = 0;
  /** Escondido de propósito (chefe enterrado, quem extraiu): a barra e os ícones somem junto. */
  sumido = false;

  constructor(private cena: Phaser.Scene, folha: string, tam: 1 | 2) {
    this.chefe = CHEFES.includes(folha);
    this.folha = this.chefe || PERSONAGENS.includes(folha) ? folha : "goblin";
    this.tam = this.chefe ? 2 : tam;
    this.sombra = cena.add.image(0, 0, this.chefe ? "sombra-chefe" : "sombra");
    this.s = cena.add.sprite(0, 0, this.folha).setOrigin(0.5, this.chefe ? PE_CHEFE : PE_COMUM);
    this.s.play(`${this.folha}-parado`);
    this.barra = cena.add.graphics();
  }

  /** Centro (pés) do tile ou do bloco 2×2. */
  centro(x = this.x, y = this.y): { x: number; y: number } {
    return centroBloco(x, y, this.tam);
  }

  profundidade(x = this.x, y = this.y): number {
    return x + y + 2 * (this.tam - 1) + 0.5;
  }

  /** Coloca no tile na hora (estado do servidor). */
  posicionar(x: number, y: number): void {
    this.x = x;
    this.y = y;
    const c = this.centro();
    this.s.setPosition(c.x, c.y).setDepth(this.profundidade());
    this.acompanhar();
  }

  /** Sombra, barra e ícones seguem o sprite (chame depois de cada tween de posição). */
  acompanhar(): void {
    const { x, y } = this.s;
    this.sombra.setPosition(x, y - 1).setDepth(this.s.depth - 0.01).setVisible(this.s.visible && !this.sumido);
    this.barra.setPosition(x, y);
    this.icones.forEach((ic, i) => ic.setPosition(x - ((this.icones.length - 1) * 7) / 2 + i * 7, y - this.alturaCabeca() - 9));
    this.anel?.setPosition(x, y - 1).setDepth(this.s.depth - 0.005).setVisible(this.s.visible && !this.sumido);
    this.etiqueta?.setPosition(x, y - this.alturaCabeca() - (this.icones.length ? 17 : 6))
      .setVisible(this.s.visible && !this.sumido);
  }

  /** PvPvE: anel na cor do grupo sob os pés e o apelido em cima (o meu grupo pulsa e tem fundo).
   *  `null` tira a marca (clássico e masmorra). */
  marcarGrupo(m: MarcaGrupo | null): void {
    const assinatura = m ? `${m.cor}|${m.apelido}|${m.meu}|${m.eu}` : "";
    if (assinatura === this.marcaAtual) return;
    this.marcaAtual = assinatura;
    this.anel?.destroy(); this.etiqueta?.destroy();
    this.anel = null; this.etiqueta = null;
    if (!m) return;
    const g = this.cena.add.graphics();
    if (m.meu) g.fillStyle(m.cor, 0.28).fillEllipse(0, 0, 24, 11);
    g.lineStyle(m.meu ? 2 : 1.5, m.cor, 1).strokeEllipse(0, 0, 24, 11);
    if (m.eu) g.lineStyle(1, 0xffd27a, 0.95).strokeEllipse(0, 0, 30, 14);
    if (!m.meu) {                                   // rival: marcas de mira nos 4 lados
      g.fillStyle(m.cor, 1);
      for (const [dx, dy] of [[-15, 0], [15, 0], [0, -7], [0, 7]]) g.fillRect(dx - 1, dy - 1, 2, 2);
    }
    this.anel = g;
    if (m.meu) this.cena.tweens.add({ targets: g, alpha: 0.55, duration: 900, yoyo: true, repeat: -1, ease: "Sine.inOut" });
    if (m.eu) { this.acompanhar(); return; }      // você já tem o anel dourado: sem etiqueta tapando o vizinho
    // sem fundo: no iso as cabeças ficam umas sobre as outras e uma placa cobriria o boneco de trás
    this.etiqueta = this.cena.add.text(0, 0, m.meu ? m.apelido : `⚔ ${m.apelido}`, {
      fontFamily: "Trebuchet MS, Segoe UI, sans-serif", fontSize: "6px", fontStyle: "bold",
      color: m.corTexto, stroke: "#14111f", strokeThickness: 2.5,
    }).setOrigin(0.5, 1).setDepth(252).setResolution(4);
    this.acompanhar();
  }

  alturaCabeca(): number {
    return this.chefe ? 56 : 30;
  }

  /** Barra pequena de vida e escudo sobre a cabeça (o chefe usa a barra grande do HUD). */
  vida(fracao: number, escudo: number): void {
    fracao = Math.min(1, Math.max(0, Number.isFinite(fracao) ? fracao : 0));     // nunca passa da moldura
    const g = this.barra.clear().setDepth(250);
    if (this.chefe) return;
    const x = -LARGURA_BARRA / 2, y = -this.alturaCabeca();
    g.fillStyle(0x16142a).fillRect(x - 1, y - 1, LARGURA_BARRA + 2, 4);
    g.fillStyle(fracao > 0.5 ? 0x35cd62 : fracao > 0.25 ? 0xf5a13a : 0xd9556f)
      .fillRect(x, y, Math.max(0, Math.round(LARGURA_BARRA * fracao)), 2);
    if (escudo > 0) g.fillStyle(0x4394d6).fillRect(x, y + 3, Math.min(LARGURA_BARRA, escudo), 1);
  }

  /** Ícones de estado (veneno, lento…, ausente) em fila sobre a cabeça. `selos` vêm primeiro
   *  (desconectado): é o que o grupo mais precisa ver. */
  efeitos(lista: EfeitoAtivo[] = [], ausente = false, selos: string[] = []): void {
    const nomes = [...selos, ...lista.map((e) => e.efeito.toLowerCase()), ...(ausente ? ["ausente"] : [])].slice(0, MAX_ICONES);
    const assinatura = nomes.join(",");
    if (assinatura === this.efeitosAtuais) return;
    this.efeitosAtuais = assinatura;
    this.icones.forEach((i) => i.destroy());
    this.icones = nomes.filter((n) => this.cena.textures.exists(`estado-${n}`))
      .map((n) => this.cena.add.image(0, 0, `estado-${n}`).setDepth(251).setScale(0.75));
    for (const ic of this.icones) {
      const fim = ic.texture.key === "estado-desconectado" ? ESCALA_DESCONECTADO : 0.75;
      this.cena.tweens.add({ targets: ic, scale: { from: fim + 0.65, to: fim }, duration: 220, ease: "Back.out" });
    }
    // desconectado pisca devagar: lê de longe sem roubar a atenção do turno
    this.icones.filter((ic) => ic.texture.key === "estado-desconectado").forEach((ic) =>
      this.cena.tweens.add({ targets: ic, alpha: 0.35, duration: 700, yoyo: true, repeat: -1, ease: "Sine.inOut" }));
    this.acompanhar();
  }

  mostrar(visivel: boolean): void {
    const v = visivel && !this.sumido;
    this.s.setVisible(v);
    this.barra.setVisible(v);
    for (const ic of this.icones) ic.setVisible(v);
    this.acompanhar();
  }

  tocar(anim: "parado" | "andar" | "ataque" | "telegrafar"): void {
    const chave = `${this.folha}-${anim}`;
    if (this.cena.anims.exists(chave)) this.s.play(chave, true);
  }

  /** Vira o sprite para o lado do alvo (os sprites olham para a direita). */
  olharPara(p: Pos | { x: number; y: number }): void {
    const alvoX = Array.isArray(p) ? centroBloco(p[0], p[1]).x : p.x;
    if (Math.abs(alvoX - this.s.x) > 0.5) this.s.setFlipX(alvoX < this.s.x);
  }

  destruir(): void {
    this.s.destroy();
    this.sombra.destroy();
    this.barra.destroy();
    this.icones.forEach((i) => i.destroy());
    this.anel?.destroy();
    this.etiqueta?.destroy();
  }
}
