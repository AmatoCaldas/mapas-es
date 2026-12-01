import Phaser from "phaser";
import { centroBloco, centroTile } from "../iso";
import type { Inimigo, Pos } from "../tipos";
import { ICONE } from "./recursos";

/** Ataques preparados: os tiles marcados pulsam (laranja para inimigos comuns, vermelho para
 *  chefes) com um PADRÃO além da cor — listras para ataque em linha, pontos para área — e uma
 *  seta mostra a investida. Um "!" balança sobre quem está preparando. */

export interface Marca { tiles: Pos[]; linha: boolean; forte: boolean; destino?: Pos | null; }
interface Desenho { assinatura: string; partes: Phaser.GameObjects.GameObject[]; }

const COR_COMUM = 0xff9a3c;
const COR_FORTE = 0xff3b4f;
const PROFUNDIDADE_SETA = 240;

/** Telegrafia do estado (inimigo comum: `tipo`; chefe: `ataque`) → marca desenhável. */
export function marcaDo(ini: Inimigo): Marca | null {
  const t = ini.telegrafia;
  if (!t || ini.vida <= 0 || !t.tiles?.length) return null;
  const forma = t.tipo ?? t.ataque ?? "";
  return { tiles: t.tiles, linha: forma === "investida", forte: !!ini.chefe || (ini.tamanho ?? 1) > 1, destino: t.destino ?? null };
}

export class CamadaTelegrafia {
  private desenhos = new Map<number, Desenho>();
  private pulso: Phaser.Tweens.Tween | null = null;
  private alvosPulso: Phaser.GameObjects.Image[] = [];

  /** `origem(id)` dá onde está o inimigo na tela (para a seta e o "!"). */
  constructor(private cena: Phaser.Scene, private origem: (id: number) => { x: number; y: number; topo: number } | null) {}

  /** Reconcilia com o estado: o que não está mais telegrafado some, o que é novo aparece. */
  atualizar(inimigos: Inimigo[]): void {
    const vistos = new Set<number>();
    for (const ini of inimigos) {
      const m = marcaDo(ini);
      if (!m) continue;
      vistos.add(ini.id);
      this.definir(ini.id, m);
    }
    for (const id of [...this.desenhos.keys()]) if (!vistos.has(id)) this.remover(id);
  }

  /** Marca (ou troca) a telegrafia de um inimigo; `entrando` faz os tiles surgirem um a um. */
  definir(id: number, m: Marca, entrando = false): void {
    const assinatura = JSON.stringify(m);
    if (this.desenhos.get(id)?.assinatura === assinatura) return;
    this.remover(id);
    const corM = m.forte ? COR_FORTE : COR_COMUM;
    const partes: Phaser.GameObjects.GameObject[] = [];
    m.tiles.forEach(([x, y], i) => {
      const c = centroTile(x, y);
      const base = this.cena.add.image(c.x, c.y, m.linha ? "perigo-listras" : "perigo-pontos").setTint(corM).setDepth(x + y + 0.14);
      const borda = this.cena.add.image(c.x, c.y, "contorno").setTint(corM).setDepth(x + y + 0.15).setAlpha(0.9);
      partes.push(base, borda);
      this.alvosPulso.push(base);
      if (entrando) {
        for (const p of [base, borda]) {
          p.setScale(0.1);
          this.cena.tweens.add({ targets: p, scale: 1, delay: i * 25, duration: 180, ease: "Back.out" });
        }
      }
    });
    const o = this.origem(id);
    if (o) {
      if (m.linha) partes.push(this.seta(o, m, corM));
      // chefe enterrado avisa onde vai sair, não onde estava
      const aviso = !m.linha && m.destino ? { ...centroBloco(m.destino[0], m.destino[1], 2), topo: 20 } : o;
      partes.push(this.exclamacao(aviso));
    }
    this.desenhos.set(id, { assinatura, partes });
    this.reiniciarPulso();
  }

  remover(id: number): void {
    const d = this.desenhos.get(id);
    if (!d) return;
    for (const p of d.partes) p.destroy();
    this.desenhos.delete(id);
    this.alvosPulso = this.alvosPulso.filter((a) => a.active);
    this.reiniciarPulso();
  }

  limpar(): void {
    for (const id of [...this.desenhos.keys()]) this.remover(id);
  }

  /** Seta grossa do inimigo até o fim da linha (no chefe, até o destino do bloco 2×2). */
  private seta(o: { x: number; y: number }, m: Marca, corM: number): Phaser.GameObjects.Graphics {
    const fim = m.destino ? centroBloco(m.destino[0], m.destino[1], 2) : centroTile(...m.tiles[m.tiles.length - 1]);
    const ang = Math.atan2(fim.y - o.y, fim.x - o.x);
    const ponta = 7;
    const g = this.cena.add.graphics().setDepth(PROFUNDIDADE_SETA);
    g.lineStyle(5, 0x1d1b2c, 0.8).lineBetween(o.x, o.y - 2, fim.x, fim.y - 2);
    g.lineStyle(3, corM, 1).lineBetween(o.x, o.y - 2, fim.x - Math.cos(ang) * 3, fim.y - 2 - Math.sin(ang) * 3);
    g.fillStyle(corM, 1).lineStyle(1, 0x1d1b2c, 1);
    const pts = [
      { x: fim.x + Math.cos(ang) * 3, y: fim.y - 2 + Math.sin(ang) * 3 },
      { x: fim.x - Math.cos(ang - 0.6) * ponta, y: fim.y - 2 - Math.sin(ang - 0.6) * ponta },
      { x: fim.x - Math.cos(ang + 0.6) * ponta, y: fim.y - 2 - Math.sin(ang + 0.6) * ponta },
    ];
    g.fillPoints(pts, true).strokePoints(pts, true, true);
    this.cena.tweens.add({ targets: g, alpha: 0.45, duration: 420, yoyo: true, repeat: -1, ease: "Sine.inOut" });
    return g;
  }

  private exclamacao(o: { x: number; y: number; topo: number }): Phaser.GameObjects.Image {
    const img = this.cena.add.image(o.x, o.y - o.topo - 10, "icones", ICONE.PERIGO).setDepth(PROFUNDIDADE_SETA + 1);
    this.cena.tweens.add({ targets: img, y: img.y - 4, duration: 300, yoyo: true, repeat: -1, ease: "Sine.inOut" });
    return img;
  }

  /** Um só tween pulsa todos os tiles marcados (ficam em fase, lê como "alerta"). */
  private reiniciarPulso(): void {
    this.pulso?.stop();
    this.pulso = null;
    this.alvosPulso = this.alvosPulso.filter((a) => a.active);
    if (!this.alvosPulso.length) return;
    for (const a of this.alvosPulso) a.setAlpha(0.85);
    this.pulso = this.cena.tweens.add({ targets: this.alvosPulso, alpha: 0.35, duration: 480, yoyo: true, repeat: -1, ease: "Sine.inOut" });
  }
}
