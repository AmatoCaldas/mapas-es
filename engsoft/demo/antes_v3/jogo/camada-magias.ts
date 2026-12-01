import Phaser from "phaser";
import { centroTile, chave } from "../iso";
import type { Estado, Invocado, Obstaculo, Pos } from "../tipos";
import type { Fx } from "./fx";
import type { Unidade } from "./unidade";
import { Vfx } from "./vfx";

/** O que as magias deixam no mapa e dura rodadas: MURALHA (bloco de pedra alto que sobe do chão e
 *  afunda quando acaba), FUMAÇA (nuvem em loop por cima das unidades) e os INVOCADOS (lobo
 *  espiritual: unidade aliada translúcida com anel azul e as rodadas que faltam). Reconcilia com o
 *  estado a cada mensagem; a animação da jogada pode criar antes (erguer/soltar) e o estado só confirma. */

const COR_INVOCADO = 0x7fd8ff;
const ALPHA_INVOCADO = 1;            // a arte do lobo já é translúcida
const ALPHA_FUMACA = 0.6;             // dá para ver o vulto de quem está dentro
const PROF_MURALHA = 1.2;
const ERGUER_MURALHA_PX = 8;

interface ObstaculoVisivel { tipo: string; partes: Phaser.GameObjects.GameObject[]; rotulo: Phaser.GameObjects.Text; }

/** O que a camada precisa da cena (sem importar a cena: evita ciclo). */
export interface CenaMagias {
  unidade(k: string, folha: string, tam: number, x: number, y: number): Unidade;
  un(k: string): Unidade | undefined;
}

export class CamadaMagias {
  private obstaculos = new Map<string, ObstaculoVisivel>();
  private invocados = new Set<number>();
  private readonly vfx: Vfx;

  constructor(private cena: Phaser.Scene & CenaMagias, private fx: Fx) {
    this.vfx = new Vfx(cena, () => fx);
  }

  atualizar(e: Estado): void {
    this.atualizarObstaculos(e.obstaculos ?? []);
    this.atualizarInvocados(e.invocados ?? []);
  }

  // ------------------------------------------------------------------ muralha e fumaça
  private atualizarObstaculos(lista: Obstaculo[]): void {
    const atuais = new Map(lista.map((o) => [chave([o.x, o.y]), o]));
    for (const [k, v] of this.obstaculos) {
      if (atuais.get(k)?.tipo !== v.tipo) { this.desfazer(v); this.obstaculos.delete(k); }
    }
    for (const [k, o] of atuais) {
      const v = this.obstaculos.get(k) ?? this.criar(o, false);
      v.rotulo.setText(o.rodadas > 0 ? String(o.rodadas) : "");
    }
  }

  /** Muralha nova subindo do chão (a animação da jogada chama antes do estado chegar). */
  erguer(tiles: Pos[], rodadas = 3): Promise<void> {
    const novos = tiles.filter((p) => !this.obstaculos.has(chave(p)));
    for (const p of novos) this.criar({ x: p[0], y: p[1], tipo: "MURALHA", rodadas }, true);
    return this.fx.esperar(novos.length ? 420 : 0);
  }

  /** Nuvem de fumaça nova (a jogada chama; o estado confirma). */
  soltarFumaca(tiles: Pos[], rodadas = 2): void {
    for (const p of tiles) if (!this.obstaculos.has(chave(p))) this.criar({ x: p[0], y: p[1], tipo: "FUMACA", rodadas }, true);
  }

  private criar(o: Obstaculo, animar: boolean): ObstaculoVisivel {
    const p: Pos = [o.x, o.y];
    const c = centroTile(o.x, o.y);
    const partes: Phaser.GameObjects.GameObject[] = [];
    if (o.tipo === "MURALHA") {
      // o cubo fica EM PÉ sobre o piso (a base dele no vértice de baixo do losango) e na frente
      // dos pisos vizinhos da frente; unidades da frente (x+y+1.5) continuam por cima
      const s = this.vfx.fixo("muralha", p, { profundidade: o.x + o.y + PROF_MURALHA });
      if (s) {
        s.setY(s.y - ERGUER_MURALHA_PX);
        partes.push(s);
        if (animar) {
          s.setY(s.y + 14).setAlpha(0.2).setScale(1, 0.4);
          this.cena.tweens.add({ targets: s, y: s.y - 14, alpha: 1, scaleY: 1, duration: this.fx.d(380), ease: "Back.out" });
          this.fx.puff(c.x, c.y, 0xb8a98f);
        }
      }
    } else {
      for (const [dx, dy, k] of [[-4, -2, 1], [5, 1, 0.85]] as const) {
        const s = this.vfx.fixo("fumaca", p, { profundidade: o.x + o.y + 0.62, alpha: animar ? 0 : ALPHA_FUMACA, escala: k * 1.3 });
        if (!s) continue;
        s.setPosition(s.x + dx, s.y + dy - 6);
        if (s.anims.currentAnim) s.anims.setProgress(Math.random());
        if (animar) this.cena.tweens.add({ targets: s, alpha: ALPHA_FUMACA, duration: this.fx.d(320) });
        partes.push(s);
      }
    }
    const rotulo = this.cena.add.text(c.x + 9, c.y + 2, o.rodadas > 0 ? String(o.rodadas) : "", { fontFamily: "Consolas, monospace",
      fontSize: "6px", fontStyle: "bold", color: o.tipo === "MURALHA" ? "#f1e3c8" : "#e8e4f4", stroke: "#1d1b2c", strokeThickness: 2 })
      .setOrigin(0.5).setDepth(o.x + o.y + PROF_MURALHA + 0.01).setResolution(4);
    const v = { tipo: o.tipo, partes, rotulo };
    this.obstaculos.set(chave(p), v);
    return v;
  }

  /** Acabou: a muralha afunda, a fumaça se dissipa. */
  private desfazer(v: ObstaculoVisivel): void {
    v.rotulo.destroy();
    for (const s of v.partes) {
      const alvo = s as Phaser.GameObjects.Sprite;
      this.cena.tweens.add({ targets: alvo, alpha: 0, y: alvo.y + (v.tipo === "MURALHA" ? 12 : -6), scaleY: v.tipo === "MURALHA" ? 0.4 : 1.2,
        duration: this.fx.d(420), ease: "Cubic.in", onComplete: () => alvo.destroy() });
    }
  }

  /** Há obstáculo neste tile? (a info do toque longo e a prévia usam o estado; isto é só o desenho) */
  em(p: Pos): string | null { return this.obstaculos.get(chave(p))?.tipo ?? null; }

  // ------------------------------------------------------------------ invocados
  private atualizarInvocados(lista: Invocado[]): void {
    const vivos = new Set<number>();
    for (const v of lista) {
      if (v.vida <= 0) continue;
      vivos.add(v.id);
      const novo = !this.invocados.has(v.id);
      const u = this.cena.unidade(`v${v.id}`, v.sprite || "lobo_espiritual", 1, v.x, v.y);
      u.sumido = false;
      u.mostrar(true);
      u.s.setAlpha(ALPHA_INVOCADO);
      u.vida(v.vida / Math.max(1, v.vida_maxima), 0);
      u.marcarGrupo({ cor: COR_INVOCADO, corTexto: "#9fe6ff", apelido: `lobo · ${v.rodadas}`, meu: true, eu: false });
      if (novo) this.surgir(u);
      this.invocados.add(v.id);
    }
    for (const id of [...this.invocados]) {
      if (vivos.has(id)) continue;
      this.invocados.delete(id);
      const u = this.cena.un(`v${id}`);
      if (u) this.sumir(u);
    }
  }

  private surgir(u: Unidade): void {
    const { x, y } = u.s;
    this.fx.anel(x, y, COR_INVOCADO, 18);
    this.fx.faiscas(x, y - 10, COR_INVOCADO, 10, 14);
    u.s.setScale(0.3);
    this.cena.tweens.add({ targets: u.s, scale: 1, duration: this.fx.d(320), ease: "Back.out" });
  }

  private sumir(u: Unidade): void {
    u.marcarGrupo(null);
    if (!u.s.visible) return;                    // a fase dos inimigos já mostrou o puff (invocado_sumiu)
    this.fx.puff(u.s.x, u.s.y, COR_INVOCADO);
    this.cena.tweens.add({ targets: u.s, alpha: 0, y: u.s.y - 8, duration: this.fx.d(380), onComplete: () => {
      u.mostrar(false); u.s.setAlpha(ALPHA_INVOCADO);
    } });
  }

  limpar(): void {
    for (const v of this.obstaculos.values()) { v.rotulo.destroy(); v.partes.forEach((p) => p.destroy()); }
    this.obstaculos.clear();
    this.invocados.clear();
  }
}
