import { som } from "../audio";
import { centroTile } from "../iso";
import type { AlvoJogada, MovimentoJogada, MsgJogada, Pos } from "../tipos";
import type { Animador } from "./animacoes";
import { FICHAS_V3, cartaPorNome } from "./catalogo-v3";
import { MagiasFx } from "./magias-fx";
import { COR_EFEITO, COR_TEXTO, cor } from "./recursos";
import type { Unidade } from "./unidade";
import { Vfx, type Ponto } from "./vfx";
import { cadeiaDe, escalaVarredura, estiloDaJogada, ordemDosAlvos, pontaDoVoo, textoDoAlvo, type EstiloJogada } from "./visual-golpe";

/** Animação de uma jogada da v3 (mensagem com `alvos`, `tiles`, `movimentos` e, na onda 2, `magia`):
 *  o golpe com o formato da arma (varredura, giro, estocada, cruz, flecha, virote atravessando,
 *  ricochete saltando…), o número de cada alvo na hora em que o golpe chega nele, os empurrões e
 *  puxões deslizando a unidade (batida = faísca + tremor leve) e, por fim, as mortes. */

const COR_CATEGORIA: Record<string, number> = { ATAQUE: 0xff8fa3, DEFESA: 0x8fc8ff, SUPORTE: 0x8dffa9 };
const TINTA_PROJETIL = { flecha: 0xfff1b8, magico: 0xc9a8ff } as const;
const PASSO_EMPURRAO_MS = 90;
const ATRASO_ALVO_MS = 70;

/** Quem já levou o número desta jogada (cada alvo aparece uma vez, na hora certa). */
type Acertar = (a: AlvoJogada) => void;

export class AnimadorGolpe {
  readonly vfx: Vfx;
  readonly magias: MagiasFx;

  constructor(readonly a: Animador) {
    this.vfx = new Vfx(a.cena, () => a.fx);
    this.magias = new MagiasFx(this);
  }

  get fx() { return this.a.fx; }
  get cena() { return this.a.cena; }

  /** Unidade de um alvo/movimento da mensagem. */
  unidadeDe(tipo: string, id: number): Unidade | undefined {
    return tipo === "INIMIGO" ? this.a.inimigoU(id) : this.a.jogadorU(id);
  }

  centro(p: Pos): Ponto { return centroTile(p[0], p[1]); }

  async jogada(m: MsgJogada): Promise<void> {
    const u = this.a.jogadorU(m.jogador);
    const origem: Pos | null = u ? [u.x, u.y] : null;
    const estilo = estiloDaJogada(m, origem);
    const vistos = new Set<string>();
    const acertar: Acertar = (alvo) => {
      const k = `${alvo.tipo}:${alvo.id}`;
      if (vistos.has(k)) return;
      vistos.add(k);
      this.numero(m, alvo);
    };
    if (u && estilo.padrao !== "PROPRIO" && estilo.magia !== "teleporte") await this.a.golpear(u, this.centro(m.alvo));
    // só a mensagem `magia` do servidor liga o efeito da magia: sem ela (servidor antes da onda 2) a
    // carta ainda é o consumível da v2 e mostrar muralha/teleporte seria mentir
    if (estilo.magia) await this.magias.animar(m, estilo, u, acertar);
    else await this.formato(m, estilo, u, acertar);
    for (const alvo of m.alvos ?? []) acertar(alvo);                // quem o visual não "pegou" leva agora
    som.tocar(m.categoria === "ATAQUE" ? "golpe" : m.categoria === "DEFESA" ? "escudo" : "cura");
    if (m.movimentos?.length) await this.movimentos(m.movimentos);
    if (m.mortes?.length) await this.a.mortes(m.mortes);
  }

  /** Número e lampejo sobre um alvo (efeito real do servidor). */
  numero(m: MsgJogada, alvo: AlvoJogada): void {
    const u = this.unidadeDe(alvo.tipo, alvo.id);
    const ataque = m.categoria === "ATAQUE";
    const corN = ataque ? (m.efeito_aplicado ? COR_EFEITO[m.efeito_aplicado] ?? COR_TEXTO.dano : COR_TEXTO.dano)
      : m.categoria === "DEFESA" ? COR_TEXTO.escudo : COR_TEXTO.cura;
    const pos = u ? u.centro() : this.centro([alvo.x, alvo.y]);
    if (u) void this.fx.piscar(u.s, ataque ? 0xffffff : cor(corN));
    if (ataque) this.fx.faiscas(pos.x, pos.y - 12, cor(corN), 8, 14);
    else { this.fx.anel(pos.x, pos.y, cor(corN), 14); this.fx.faiscas(pos.x, pos.y - 14, cor(corN), 7, 10); }
    this.fx.numero(u ? u.centro() : [alvo.x, alvo.y], textoDoAlvo(m.categoria, alvo.efeito), corN, alvo.efeito >= 10);
    if (ataque && u === this.a.jogadorU(this.cena.dados.eu)) this.fx.tremer(0.005);
  }

  // ------------------------------------------------------------------ formato do golpe (armas)
  private async formato(m: MsgJogada, e: EstiloJogada, u: Unidade | undefined, acertar: Acertar): Promise<void> {
    const o: Pos | null = u ? [u.x, u.y] : null;
    const alvos = ordemDosAlvos(m.alvos ?? [], o, e.padrao);
    const params = FICHAS_V3[fichaDaId(m)]?.params ?? {};
    switch (e.padrao) {
      case "VARREDURA": return this.varredura(m, e, o, alvos, acertar, escalaVarredura(params.largura));
      case "GIRO": return this.giro(m, o, alvos, acertar);
      case "ESTOCADA": return this.estocada(m, e, o, alvos, acertar, params.comprimento ?? 2);
      case "CRUZ": return this.cruz(m, alvos, acertar);
      case "PROJETIL": case "PERFURANTE": return this.voo(m, e, o, alvos, acertar);
      case "RICOCHETE": return this.ricochete(m, e, o, alvos, acertar);
      case "CORRENTE": return this.corrente(m, alvos, acertar);
      case "CONE": return this.onda(m, o, alvos, acertar, 0xffd27a);
      case "AREA": return this.area(m, e, o, alvos, acertar);
      case "DOMO": return this.domo(m, alvos, acertar, params.raio ?? 1);
      case "PROPRIO": return this.proprio(m, u, alvos, acertar);
      default: return this.unico(m, e, o, alvos, acertar);
    }
  }

  private async varredura(m: MsgJogada, e: EstiloJogada, o: Pos | null, alvos: AlvoJogada[], acertar: Acertar, escala: number): Promise<void> {
    if (!o || !e.d) return this.unico(m, e, o, alvos, acertar);
    const meio = this.centro([o[0] + e.d[0], o[1] + e.d[1]]);
    som.tocar("golpe");
    const anim = this.vfx.noChao("varredura", meio.x, meio.y - 4, e.d, { escala: escala * 1.1 });
    await this.fx.esperar(90);
    this.fx.clarao(m.tiles ?? [], 0xfff1b8);
    for (const a of alvos) acertar(a);
    await anim;
  }

  private async giro(m: MsgJogada, o: Pos | null, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const c = o ? this.centro(o) : this.centro(m.alvo);
    const anim = this.vfx.tocar("giro", c.x, c.y - 2, { escala: 1.5, profundidade: 299 });
    this.fx.clarao(m.tiles ?? [], 0xfff1b8);
    // os 8 vizinhos levam o golpe em sequência, como a lâmina passando
    for (const a of alvos) { acertar(a); await this.fx.esperar(ATRASO_ALVO_MS / 2); }
    await anim;
  }

  private async estocada(m: MsgJogada, e: EstiloJogada, o: Pos | null, alvos: AlvoJogada[], acertar: Acertar, n: number): Promise<void> {
    if (!o || !e.d) return this.unico(m, e, o, alvos, acertar);
    const c = this.centro(o);
    const anim = this.vfx.noChao("estocada", c.x, c.y - 6, e.d, { comprimento: n + 0.6 });
    await this.fx.esperar(70);
    for (const a of alvos) { acertar(a); await this.fx.esperar(ATRASO_ALVO_MS); }
    await anim;
  }

  private async cruz(m: MsgJogada, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const c = this.centro(m.alvo);
    await this.fx.esperar(60);
    const anim = this.vfx.tocar("impacto", c.x, c.y, { escala: 2, profundidade: m.alvo[0] + m.alvo[1] + 0.7 });
    this.fx.anel(c.x, c.y, 0xffd27a, 34);
    this.fx.clarao(m.tiles ?? [m.alvo], 0xffc070);
    this.fx.tremer(0.009, 200);
    for (const a of alvos) acertar(a);
    await anim;
  }

  /** Flecha/virote: voa pela trajetória e acerta cada alvo quando passa por ele (perfurante atravessa). */
  private async voo(m: MsgJogada, e: EstiloJogada, o: Pos | null, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const ponta = pontaDoVoo(m, e.padrao);
    const nome = e.projetil === "magico" ? "projetil_magico" : "projetil_flecha";
    const tinta = e.projetil === "magico" ? TINTA_PROJETIL.magico : undefined;
    let de = o ? this.centro(o) : this.centro(m.alvo);
    for (const a of alvos) {
      const para = this.centro([a.x, a.y]);
      await this.vfx.voar(nome, de, para, { tint: tinta });
      acertar(a);
      void this.vfx.tocar("impacto", para.x, para.y - 10, { escala: 0.8 });
      de = para;
    }
    const fim = this.centro(ponta);
    if (Math.abs(fim.x - de.x) + Math.abs(fim.y - de.y) > 2) await this.vfx.voar(nome, de, fim, { tint: tinta });
    if (!alvos.length) { this.fx.faiscas(fim.x, fim.y - 12, 0xc9c3dd, 6, 10); som.tocar("erro"); }
  }

  /** Ricochete: voa até o primeiro e salta (cada vez menor) para os próximos na ordem do servidor. */
  private async ricochete(m: MsgJogada, e: EstiloJogada, o: Pos | null, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const nome = e.projetil === "flecha" ? "projetil_flecha" : "projetil_magico";
    let de = o ? this.centro(o) : this.centro(m.alvo);
    for (const [i, a] of alvos.entries()) {
      const para = this.centro([a.x, a.y]);
      await this.vfx.voar(nome, de, para, { tint: TINTA_PROJETIL.magico, escala: 1 - i * 0.2, altura: 14 - i * 2 });
      acertar(a);
      this.fx.anel(para.x, para.y - 10, 0xc9a8ff, 10 + 4 * (2 - i));
      som.tocar("golpe");
      de = para;
    }
    if (!alvos.length) await this.vfx.voar(nome, de, this.centro(pontaDoVoo(m, e.padrao)), { tint: TINTA_PROJETIL.magico });
  }

  /** Corrente: raio no primeiro, faixa elétrica esticada até o próximo, raio de novo. */
  async corrente(m: MsgJogada, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const elos = cadeiaDe(m);
    for (let i = 0; i < elos.length; i++) {
      const p = this.centro(elos[i]);
      if (i > 0) await this.vfx.esticar("corrente", { x: this.centro(elos[i - 1]).x, y: this.centro(elos[i - 1]).y - 10 },
        { x: p.x, y: p.y - 10 }, { ms: 260 });
      void this.vfx.tocar("raio", p.x, p.y, { profundidade: elos[i][0] + elos[i][1] + 0.8, blend: true });
      const alvo = alvos.find((a) => a.x === elos[i][0] && a.y === elos[i][1]);
      if (alvo) acertar(alvo);
      this.fx.tremer(0.003, 90);
      som.tocar("golpe");
      await this.fx.esperar(110);
    }
  }

  /** Cone/onda: os tiles acendem em anéis do herói para fora. */
  async onda(m: MsgJogada, o: Pos | null, alvos: AlvoJogada[], acertar: Acertar, corHex: number): Promise<void> {
    const tiles = m.tiles ?? [m.alvo];
    const dist = (p: Pos) => (o ? Math.abs(p[0] - o[0]) + Math.abs(p[1] - o[1]) : 1);
    const maior = Math.max(1, ...tiles.map(dist));
    for (let k = 1; k <= maior; k++) {
      const anel = tiles.filter((p) => dist(p) === k);
      this.fx.clarao(anel, corHex);
      for (const p of anel) { const c = this.centro(p); this.fx.faiscas(c.x, c.y - 6, corHex, 4, 10); }
      for (const a of alvos.filter((x) => dist([x.x, x.y]) === k)) acertar(a);
      await this.fx.esperar(80);
    }
  }

  private async area(m: MsgJogada, e: EstiloJogada, o: Pos | null, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const c = this.centro(m.alvo);
    if (o && e.longe) await this.vfx.voar("projetil_magico", this.centro(o), c, { tint: 0xffb070 });
    const anim = this.vfx.tocar("explosao", c.x, c.y - 4, { escala: 1.8, profundidade: m.alvo[0] + m.alvo[1] + 0.9 });
    this.fx.clarao(m.tiles ?? [m.alvo], 0xff9a3c);
    this.fx.tremer(0.007, 180);
    for (const a of alvos) acertar(a);
    await anim;
  }

  private async domo(m: MsgJogada, alvos: AlvoJogada[], acertar: Acertar, raio: number): Promise<void> {
    const c = this.centro(m.alvo);
    const anim = this.vfx.tocar("domo", c.x, c.y, { escala: 0.9 + 0.45 * raio, alpha: 0.9, profundidade: 299 });
    await this.fx.esperar(160);
    for (const a of alvos) acertar(a);
    await anim;
  }

  private async proprio(m: MsgJogada, u: Unidade | undefined, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const c = u ? u.centro() : this.centro(m.alvo);
    const corC = COR_CATEGORIA[m.categoria] ?? 0xffffff;
    this.fx.anel(c.x, c.y, corC, 18);
    this.fx.faiscas(c.x, c.y - 14, corC, 10, 12);
    if (u) await this.fx.tween({ targets: u.s, scaleX: 1.12, scaleY: 0.9, duration: 90, yoyo: true });
    for (const a of alvos) acertar(a);
  }

  /** Um alvo: corpo a corpo = faísca de impacto; de longe = algo voa até lá; chicote = lambada. */
  private async unico(m: MsgJogada, e: EstiloJogada, o: Pos | null, alvos: AlvoJogada[], acertar: Acertar): Promise<void> {
    const c = this.centro(m.alvo);
    if (o && e.longe && e.d && (m.movimentos?.length || e.padrao === "UNICO") && !e.projetil) {
      const dist = Math.abs(m.alvo[0] - o[0]) + Math.abs(m.alvo[1] - o[1]);
      void this.vfx.noChao("estocada", this.centro(o).x, this.centro(o).y - 6, e.d, { comprimento: dist + 0.4, tint: 0xd8b48a });
      await this.fx.esperar(90);
    } else if (o && e.longe) {
      await this.vfx.voar(e.projetil === "flecha" ? "projetil_flecha" : "projetil_magico", this.centro(o), c,
        { tint: e.projetil === "flecha" ? undefined : COR_CATEGORIA[m.categoria] });
    }
    const anim = m.categoria === "ATAQUE" ? this.vfx.tocar("impacto", c.x, c.y - 8, { profundidade: m.alvo[0] + m.alvo[1] + 0.8 })
      : Promise.resolve();
    if (!alvos.length && (m.area_alvos?.length ?? 0) > 1) this.fx.clarao(m.area_alvos!, 0xff9a3c);
    for (const a of alvos) acertar(a);
    await anim;
  }

  // ------------------------------------------------------------------ empurrões e puxões
  /** Todos deslizam juntos; quem bate em algo leva a faísca de impacto, o "+2" e um tremor leve. */
  async movimentos(lista: MovimentoJogada[]): Promise<void> {
    await Promise.all(lista.map((mv) => this.deslizar(mv)));
  }

  private async deslizar(mv: MovimentoJogada): Promise<void> {
    const u = this.unidadeDe(mv.tipo, mv.id);
    if (!u) return;
    const passos = Math.abs(mv.para[0] - mv.de[0]) + Math.abs(mv.para[1] - mv.de[1]);
    if (passos > 0) {
      const destino = u.centro(mv.para[0], mv.para[1]);
      u.s.setDepth(Math.max(u.s.depth, u.profundidade(mv.para[0], mv.para[1])));
      this.fx.puff(u.s.x, u.s.y, 0xc9b38a);
      await this.fx.tween({ targets: u.s, x: destino.x, y: destino.y, duration: PASSO_EMPURRAO_MS * passos + 60, ease: "Cubic.out",
        onUpdate: () => u.acompanhar() });
      u.x = mv.para[0]; u.y = mv.para[1];
      u.s.setDepth(u.profundidade());
    }
    if (mv.impacto > 0) await this.batida(u, mv);
  }

  private async batida(u: Unidade, mv: MovimentoJogada): Promise<void> {
    // a batida é na borda do tile, no sentido do movimento (ou na direção do empurrão, se não andou)
    const dx = Math.sign(mv.para[0] - mv.de[0]), dy = Math.sign(mv.para[1] - mv.de[1]);
    const c = u.centro();
    const meio = { x: c.x + (dx - dy) * 8, y: c.y + (dx + dy) * 4 };
    void this.vfx.tocar("impacto", meio.x, meio.y - 8, { escala: 1.2, profundidade: u.s.depth + 0.2 });
    this.fx.faiscas(meio.x, meio.y - 8, 0xffd27a, 8, 12);
    this.fx.tremer(0.006, 140);
    this.fx.numero(c, `+${mv.impacto} 💥`, "#ffb347");
    som.tocar("golpe");
    await this.fx.tween({ targets: u.s, x: u.s.x - (dx - dy) * 2, y: u.s.y - (dx + dy), duration: 70, yoyo: true,
      onUpdate: () => u.acompanhar() });
  }
}

/** Id da carta da jogada (mensagem ou nome). */
const fichaDaId = (m: MsgJogada): number => m.carta_id ?? cartaPorNome(m.carta) ?? -1;
