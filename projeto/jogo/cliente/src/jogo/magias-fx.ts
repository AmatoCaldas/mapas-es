import { som } from "../audio";
import type { AlvoJogada, MsgJogada, Pos } from "../tipos";
import type { AnimadorGolpe } from "./golpes-fx";
import type { Unidade } from "./unidade";
import type { Ponto } from "./vfx";
import { ordemDosAlvos, pontaDoVoo, type EstiloJogada } from "./visual-golpe";

/** Efeito visual de cada magia (mensagem `jogada.magia` do contrato da onda 2): chamas, gelo,
 *  corrente encadeando, chuva de pedras caindo, cone gelado, muralha subindo, fumaça, tremor,
 *  teleporte (some e aparece), domo, bênção, canto, manto, espelho, revelar, ressurgir, raízes,
 *  invocação do lobo, poções e óleo. O dano/cura de cada alvo sai pelo `acertar` na hora certa. */

type Acertar = (a: AlvoJogada) => void;
type Animacao = (m: MsgJogada, e: EstiloJogada, u: Unidade | undefined, alvos: AlvoJogada[], acertar: Acertar) => Promise<void>;

const COR = {
  fogo: 0xff8a3c, gelo: 0xa8e3f5, raio: 0xfff27a, pedra: 0xb8a98f, cura: 0x8dffa9, escudo: 0x8fc8ff, ouro: 0xffd27a,
  sombra: 0xb9b0d8, raiz: 0x9bd16a, espirito: 0x7fd8ff, forca: 0xff9a3c, veloz: 0xffe066,
};
const QUEDA_PX = 110;
const ATRASO_CHUVA_MS = 150;

export class MagiasFx {
  private readonly tabela: Record<string, Animacao>;

  constructor(private g: AnimadorGolpe) {
    this.tabela = {
      chamas: (m, e, u, a, ac) => this.chamas(m, e, u, a, ac),
      gelo: (m, _e, u, a, ac) => this.gelo(m, u, a, ac),
      corrente: (m, _e, _u, a, ac) => this.g.corrente(m, a, ac),
      chuva: (m, _e, _u, a, ac) => this.chuva(m, a, ac),
      cone: (m, _e, u, a, ac) => this.cone(m, u, a, ac),
      muralha: (m) => this.muralha(m),
      fumaca: (m, e, u) => this.fumaca(m, e, u),
      tremor: (m, _e, u, a, ac) => this.tremor(m, u, a, ac),
      teleporte: (m, _e, u) => this.teleporte(m, u),
      domo: (m, _e, _u, a, ac) => this.domo(m, a, ac, COR.escudo, "Barreira!"),
      bencao: (m, _e, _u, a, ac) => this.bencao(m, a, ac),
      canto: (m, _e, u, a, ac) => this.canto(m, u, a, ac),
      manto: (_m, _e, u) => this.manto(u),
      espelho: (_m, _e, u) => this.espelho(u),
      revelar: (m, _e, u) => this.revelar(m, u),
      ressurgir: (m, _e, _u, a, ac) => this.ressurgir(m, a, ac),
      raizes: (m, _e, _u, a, ac) => this.raizes(m, a, ac),
      invocar: (m) => this.invocar(m),
      pocao: (m, _e, u) => this.pocao(m, u),
      oleo: (_m, _e, u) => this.oleo(u),
    };
  }

  private get fx() { return this.g.fx; }
  private get vfx() { return this.g.vfx; }
  private get cena() { return this.g.cena; }
  private c(p: Pos): Ponto { return this.g.centro(p); }

  /** Anima a magia da mensagem (`jogada.magia.tipo`); tipo desconhecido só mostra os números. */
  animar(m: MsgJogada, e: EstiloJogada, u: Unidade | undefined, acertar: Acertar): Promise<void> {
    const tipo = m.magia?.tipo ?? "";
    const f = this.tabela[tipo];
    const alvos = ordemDosAlvos(m.alvos ?? [], u ? [u.x, u.y] : null, e.padrao);
    if (!f) { for (const a of alvos) acertar(a); return Promise.resolve(); }
    return f(m, e, u, alvos, acertar);
  }

  private faixa(p: Ponto, texto: string, corTexto: string): void {
    void this.fx.faixa(p.x, p.y - 44, texto, corTexto, 9);
  }

  private tilesDa(m: MsgJogada): Pos[] { return m.magia?.tiles ?? m.tiles ?? [m.alvo]; }

  // ------------------------------------------------------------------ ataque e terreno
  private async chamas(m: MsgJogada, e: EstiloJogada, u: Unidade | undefined, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const c = this.c(m.alvo);
    if (u && e.longe) await this.vfx.voar("projetil_magico", u.centro(), c, { tint: COR.fogo, escala: 1.3 });
    const boom = this.vfx.tocar("explosao", c.x, c.y - 6, { escala: 2.2, profundidade: m.alvo[0] + m.alvo[1] + 0.9 });
    this.fx.tremer(0.009, 220);
    this.fx.clarao(m.tiles ?? [m.alvo], COR.fogo);
    for (const a of alvos) acertar(a);
    // o chão pega fogo (o estado seguinte deixa as chamas em loop pelas rodadas)
    for (const p of this.tilesDa(m)) void this.vfx.noTile("chamas_chao", p, { ms: 700, alpha: 0.95 });
    som.tocar("golpe");
    await boom;
  }

  private async gelo(m: MsgJogada, u: Unidade | undefined, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const fim = this.c(pontaDoVoo(m, "PROJETIL"));
    if (u) await this.vfx.voar("projetil_magico", u.centro(), alvos[0] ? this.c([alvos[0].x, alvos[0].y]) : fim,
      { tint: COR.gelo, escala: 1.2 });
    for (const a of alvos) acertar(a);
    for (const p of this.tilesDa(m)) {
      const s = this.vfx.fixo("gelo_chao", p, { alpha: 0 });
      if (s) this.cena.tweens.add({ targets: s, alpha: 0.95, duration: this.fx.d(200), yoyo: true, hold: this.fx.d(500),
        onComplete: () => s.destroy() });
      const q = this.c(p);
      this.fx.faiscas(q.x, q.y - 4, COR.gelo, 8, 12);
    }
    if (alvos[0]) this.faixa(this.c([alvos[0].x, alvos[0].y]), "Congelado!", "#a8e3f5");
    await this.fx.esperar(320);
  }

  private async chuva(m: MsgJogada, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const impactos = m.magia?.impactos ?? m.tiles ?? [m.alvo];
    const quedas = impactos.map((p, i) => this.pedra(p, i * ATRASO_CHUVA_MS).then(() => {
      for (const a of alvos.filter((x) => x.x === p[0] && x.y === p[1])) acertar(a);
    }));
    await Promise.all(quedas);
  }

  /** Uma pedra cai do céu no tile, com sombra crescendo antes de bater. */
  private async pedra(p: Pos, atraso: number): Promise<void> {
    await this.fx.esperar(atraso);
    const c = this.c(p);
    const sombra = this.cena.add.image(c.x, c.y, "sombra").setScale(0.3).setAlpha(0.4).setDepth(p[0] + p[1] + 0.3);
    const pedra = this.cena.add.image(c.x, c.y - QUEDA_PX, "pedra").setDepth(299).setScale(1.4).setAngle(Math.random() * 90);
    this.cena.tweens.add({ targets: sombra, scale: 1, alpha: 0.7, duration: this.fx.d(320) });
    await this.fx.tween({ targets: pedra, y: c.y - 6, angle: pedra.angle + 120, duration: 320, ease: "Cubic.in" });
    pedra.destroy(); sombra.destroy();
    void this.vfx.tocar("impacto", c.x, c.y - 6, { escala: 1.4, tint: 0xd8c8a8, profundidade: p[0] + p[1] + 0.8 });
    this.fx.puff(c.x, c.y, COR.pedra);
    this.fx.faiscas(c.x, c.y - 4, COR.pedra, 8, 14);
    this.fx.tremer(0.005, 110);
    som.tocar("golpe");
  }

  private async cone(m: MsgJogada, u: Unidade | undefined, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    await this.g.onda(m, u ? [u.x, u.y] : null, alvos, acertar, COR.gelo);
    for (const p of this.tilesDa(m)) { const q = this.c(p); this.fx.puff(q.x, q.y, 0xe8f6ff); }
    for (const a of alvos) this.faixa(this.c([a.x, a.y]), "Lento!", "#8fb8de");
  }

  private async muralha(m: MsgJogada): Promise<void> {
    const tiles = this.tilesDa(m);
    this.fx.tremer(0.006, 260);
    som.tocar("golpe");
    await this.cena.magias.erguer(tiles, m.magia?.rodadas ?? 3);
    this.faixa(this.c(m.alvo), "Muralha!", "#f1e3c8");
  }

  private async fumaca(m: MsgJogada, e: EstiloJogada, u: Unidade | undefined): Promise<void> {
    const c = this.c(m.alvo);
    if (u && e.longe) await this.vfx.voar("projetil_magico", u.centro(), c, { tint: 0x8a84a8 });
    this.fx.puff(c.x, c.y, 0xd8d2ec);
    this.cena.magias.soltarFumaca(this.tilesDa(m), m.magia?.rodadas ?? 2);
    this.faixa(c, "Fumaça!", "#d8d2ec");
    await this.fx.esperar(300);
  }

  private async tremor(m: MsgJogada, u: Unidade | undefined, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const c = u ? u.centro() : this.c(m.alvo);
    this.fx.tremer(0.016, 360);
    for (let i = 0; i < 3; i++) { this.fx.anel(c.x, c.y, COR.pedra, 22 + i * 14); await this.fx.esperar(70); }
    this.fx.clarao(m.tiles ?? [], COR.pedra);
    for (const p of m.tiles ?? []) { const q = this.c(p); this.fx.faiscas(q.x, q.y - 2, COR.pedra, 4, 8); }
    for (const a of alvos) acertar(a);
    som.tocar("golpe");
  }

  private async teleporte(m: MsgJogada, u: Unidade | undefined): Promise<void> {
    const de = m.magia?.de ?? (u ? [u.x, u.y] as Pos : m.alvo);
    const para = m.magia?.para ?? m.alvo;
    const a = this.c(de), b = this.c(para);
    void this.vfx.tocar("teleporte", a.x, a.y, { profundidade: 299 });
    if (u) await this.fx.tween({ targets: u.s, alpha: 0, scaleX: 0.2, scaleY: 1.6, duration: 260, ease: "Cubic.in" });
    await this.cena.focar(b.x, b.y, 200);
    if (u) { u.posicionar(para[0], para[1]); }
    const chegada = this.vfx.tocar("teleporte", b.x, b.y, { profundidade: 299 });
    if (u) await this.fx.tween({ targets: u.s, alpha: 1, scaleX: 1, scaleY: 1, duration: 260, ease: "Back.out" });
    this.fx.anel(b.x, b.y, COR.espirito, 16);
    await chegada;
  }

  // ------------------------------------------------------------------ suporte
  private async domo(m: MsgJogada, alvos: AlvoJogada[], acertar: Acertar, corHex: number, texto: string): Promise<void> {
    const c = this.c(m.alvo);
    const anim = this.vfx.tocar("domo", c.x, c.y, { escala: 1.4, alpha: 0.95, profundidade: 299 });
    this.fx.anel(c.x, c.y, corHex, 30);
    await this.fx.esperar(180);
    for (const a of alvos) acertar(a);
    this.faixa(c, texto, "#8fc8ff");
    await anim;
  }

  private async bencao(m: MsgJogada, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const tiles = m.tiles ?? [m.alvo];
    tiles.forEach((p, i) => { this.cena.time.delayedCall(this.fx.d(i * 40), () => void this.vfx.noTile("cura_area", p)); });
    for (const a of alvos) {
      const q = this.c([a.x, a.y]);
      const luz = this.cena.add.image(q.x, q.y + 2, "feixe").setOrigin(0.5, 1).setTint(0xfff1b8).setAlpha(0.8)
        .setDepth(a.x + a.y + 0.7).setScale(4, 0.2).setBlendMode("ADD");
      this.cena.tweens.add({ targets: luz, scaleY: 1.4, alpha: 0, duration: this.fx.d(700), ease: "Cubic.out", onComplete: () => luz.destroy() });
    }
    await this.fx.esperar(240);
    for (const a of alvos) acertar(a);
    this.faixa(this.c(m.alvo), "Bênção!", "#fff1b8");
    await this.fx.esperar(300);
  }

  private async canto(m: MsgJogada, u: Unidade | undefined, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const c = u ? u.centro() : this.c(m.alvo);
    for (let i = 0; i < 7; i++) this.nota(c, i);
    for (let i = 0; i < 2; i++) { this.fx.anel(c.x, c.y, COR.ouro, 30 + i * 18); await this.fx.esperar(120); }
    for (const a of alvos) {
      acertar(a);
      const q = this.c([a.x, a.y]);
      void this.fx.faixa(q.x, q.y - 40, "+1 ação!", "#ffe066", 8);
    }
    await this.fx.esperar(260);
  }

  private nota(c: Ponto, i: number): void {
    const n = this.cena.add.image(c.x + (Math.random() - 0.5) * 20, c.y - 18, "nota").setTint(i % 2 ? COR.ouro : 0xffffff).setDepth(301);
    this.cena.tweens.add({ targets: n, y: n.y - 26 - Math.random() * 12, x: n.x + (Math.random() - 0.5) * 18, alpha: 0,
      delay: this.fx.d(i * 70), duration: this.fx.d(900), ease: "Sine.out", onComplete: () => n.destroy() });
  }

  private async manto(u: Unidade | undefined): Promise<void> {
    if (!u) return;
    this.fx.puff(u.s.x, u.s.y, 0xd8d2ec);
    void this.vfx.tocar("fumaca", u.s.x, u.s.y - 8, { alpha: 0.8, escala: 1.4, ms: 500 });
    await this.fx.tween({ targets: u.s, alpha: 0.4, duration: 300 });
    this.faixa(u.centro(), "Invisível", "#d8d2ec");
  }

  private async espelho(u: Unidade | undefined): Promise<void> {
    if (!u) return;
    const anim = this.vfx.tocar("espelho", u.s.x, u.s.y, { ms: 900, profundidade: u.s.depth + 0.1, blend: true });
    this.faixa(u.centro(), "Reflete!", "#b8f0ff");
    await anim;
  }

  private async revelar(m: MsgJogada, u: Unidade | undefined): Promise<void> {
    const c = u ? u.centro() : this.c(m.alvo);
    for (let i = 0; i < 3; i++) { this.fx.anel(c.x, c.y, 0xfff1b8, 40 + i * 30); await this.fx.esperar(110); }
    this.fx.faiscas(c.x, c.y - 10, 0xfff1b8, 14, 40);
    this.faixa(c, "Revelado!", "#fff1b8");
  }

  private async ressurgir(m: MsgJogada, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const alvo = alvos[0];
    const p: Pos = alvo ? [alvo.x, alvo.y] : m.alvo;
    const q = this.c(p);
    const luz = this.cena.add.image(q.x, q.y + 2, "feixe").setOrigin(0.5, 1).setTint(0xfff1b8).setAlpha(0.9)
      .setDepth(p[0] + p[1] + 0.7).setScale(8, 0.2).setBlendMode("ADD");
    await this.fx.tween({ targets: luz, scaleY: 1.8, duration: 300, ease: "Cubic.out" });
    void this.vfx.noTile("cura_area", p, { escala: 1.4 });
    const u = alvo ? this.g.unidadeDe(alvo.tipo, alvo.id) : undefined;
    if (u) { u.s.setAngle(0).setAlpha(1).clearTint(); u.mostrar(true); }
    if (alvo) acertar(alvo);
    this.faixa(q, "De pé!", "#8dffa9");
    await this.fx.tween({ targets: luz, alpha: 0, scaleX: 2, duration: 400 });
    luz.destroy();
  }

  private async raizes(m: MsgJogada, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const tiles = m.tiles ?? [m.alvo];
    const anims = tiles.map((p) => this.vfx.noTile("raizes", p, { profundidade: p[0] + p[1] + 0.55 }));
    await this.fx.esperar(160);
    for (const a of alvos) { acertar(a); this.faixa(this.c([a.x, a.y]), "Preso!", "#c49a5a"); }
    await Promise.all(anims);
  }

  private async invocar(m: MsgJogada): Promise<void> {
    const p = m.magia?.invocado ? [m.magia.invocado.x, m.magia.invocado.y] as Pos : m.alvo;
    const c = this.c(p);
    await this.cena.focar(c.x, c.y, 200);
    const portal = this.vfx.tocar("teleporte", c.x, c.y, { tint: COR.espirito, profundidade: 299 });
    this.fx.anel(c.x, c.y, COR.espirito, 22);
    som.tocar("nivel");
    await portal;
    if (m.magia?.invocado) this.cena.magias.atualizar({ ...this.cena.estado!, invocados: [...(this.cena.estado?.invocados ?? []), m.magia.invocado] });
    this.faixa(c, "Lobo espiritual!", "#9fe6ff");
  }

  private async pocao(m: MsgJogada, u: Unidade | undefined): Promise<void> {
    if (!u) return;
    const forca = /for[cç]a/i.test(m.carta);
    const corP = forca ? COR.forca : COR.veloz;
    for (let i = 0; i < 6; i++) {
      const b = this.cena.add.image(u.s.x + (Math.random() - 0.5) * 14, u.s.y - 6, "faisca").setTint(corP).setScale(1.6).setDepth(301);
      this.cena.tweens.add({ targets: b, y: b.y - 24, alpha: 0, delay: this.fx.d(i * 60), duration: this.fx.d(600), onComplete: () => b.destroy() });
    }
    this.fx.anel(u.s.x, u.s.y, corP, 16);
    this.faixa(u.centro(), forca ? "Forte!" : "Acelerado!", forca ? "#ff9a3c" : "#ffe066");
    await this.fx.esperar(300);
  }

  private async oleo(u: Unidade | undefined): Promise<void> {
    if (!u) return;
    void this.vfx.tocar("chamas_chao", u.s.x + 6, u.s.y - 10, { escala: 0.6, ms: 700, profundidade: u.s.depth + 0.1 });
    this.fx.faiscas(u.s.x, u.s.y - 14, COR.fogo, 10, 12);
    this.faixa(u.centro(), "Arma em chamas!", "#ff7a3c");
    await this.fx.esperar(300);
  }
}
