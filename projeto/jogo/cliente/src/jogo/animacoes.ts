import { som } from "../audio";
import { centroTile } from "../iso";
import { catalogo } from "../mochila/catalogo";
import type { AcaoInimigo, ItemSolto, Morte, MsgBauAberto, MsgFaseInimigos, MsgJogada, Pos } from "../tipos";
import { AnimadorChefe } from "./animacoes-chefe";
import { AnimadorGolpe } from "./golpes-fx";
import { vidaMaxima, type CenaJogo } from "./cena";
import { COR_EFEITO, COR_TEXTO, ICONE, cor, texturaItem } from "./recursos";
import type { Unidade } from "./unidade";

/** Animação de tudo que o servidor conta: passos, golpes, cada AcaoInimigo (ia.py e chefes.py),
 *  mortes com drops pulando para o chão e baú abrindo. Os sons saem daqui, junto do que se vê. */

const PASSO_MS = 110;
const PASSO_LONGE_MS = 35;        // inimigo fora da tela: anda depressa, ninguém está vendo
const PASSO_INVESTIDA_MS = 45;
const NOME_EFEITO: Record<string, string> = {
  VENENO: "Envenenado!", QUEIMADURA: "Queimando!", LENTO: "Lento!", CONGELADO: "Congelado!", ATORDOADO: "Atordoado!",
  SANGRAMENTO: "Sangrando!",
};
const COR_CATEGORIA: Record<string, number> = { ATAQUE: 0xff8fa3, DEFESA: 0x8fc8ff, SUPORTE: 0x8dffa9 };

export class Animador {
  readonly chefe: AnimadorChefe;
  /** v3: golpes com formato, magias, empurrões (mensagem com `alvos`). */
  readonly golpe: AnimadorGolpe;

  constructor(readonly cena: CenaJogo) {
    this.chefe = new AnimadorChefe(this);
    this.golpe = new AnimadorGolpe(this);
  }

  get fx() { return this.cena.fx; }

  // ------------------------------------------------------------------ apoio
  inimigoU(id: number | null | undefined): Unidade | undefined {
    return id === null || id === undefined ? undefined : this.cena.un(`i${id}`);
  }
  jogadorU(id: number | null | undefined): Unidade | undefined {
    return id === null || id === undefined ? undefined : this.cena.un(`j${id}`);
  }
  /** Invocado (lobo espiritual): a camada-magias cria a unidade com a chave `v<id>`. */
  invocadoU(id: number | null | undefined): Unidade | undefined {
    return id === null || id === undefined ? undefined : this.cena.un(`v${id}`);
  }

  /** Vida máxima de quem está na unidade: jogador cresce com o nível (vida_max), inimigo tem a dele. */
  private vidaMaxDe(u: Unidade): number {
    const e = this.cena.estado;
    const j = e?.jogadores.find((x) => this.jogadorU(x.id) === u);
    if (j) return vidaMaxima(j);
    const i = e?.inimigos.find((x) => this.inimigoU(x.id) === u);
    if (i) return Math.max(1, i.vida_maxima);
    const v = e?.invocados?.find((x) => this.invocadoU(x.id) === u);
    return Math.max(1, v?.vida_maxima ?? 100);
  }

  /** Caminha pelos tiles (no chefe, o canto 2×2). Fora da tela vai depressa e sem câmera. */
  async andar(u: Unidade, caminho: Pos[], opcoes: { ms?: number; passos?: boolean; anim?: boolean } = {}): Promise<void> {
    if (!caminho.length || !u.s.visible) {
      const fim = caminho[caminho.length - 1];
      if (fim) u.posicionar(fim[0], fim[1]);
      return;
    }
    const fim = caminho[caminho.length - 1];
    const destino = u.centro(fim[0], fim[1]);
    const visto = this.cena.naTela(u.s.x, u.s.y, 0) || this.cena.naTela(destino.x, destino.y, 0);
    const ms = visto ? opcoes.ms ?? PASSO_MS : PASSO_LONGE_MS;
    if (opcoes.anim !== false) u.tocar("andar");
    for (const [x, y] of caminho) {
      const c = u.centro(x, y);
      u.olharPara(c);
      u.s.setDepth(Math.max(u.s.depth, u.profundidade(x, y)));
      await this.fx.tween({ targets: u.s, x: c.x, y: c.y, duration: ms, onUpdate: () => u.acompanhar() });
      u.x = x; u.y = y;
      u.s.setDepth(u.profundidade(x, y));
      if (opcoes.passos && visto) som.tocar("passo");
    }
    u.tocar("parado");
  }

  /** Quadros de ataque do sprite (com um tranco na direção do alvo). */
  async golpear(u: Unidade, alvo: { x: number; y: number }): Promise<void> {
    u.olharPara(alvo);
    u.tocar("ataque");
    const dx = Math.sign(alvo.x - u.s.x) * 3, dy = Math.sign(alvo.y - u.s.y) * 2;
    const ida = this.fx.tween({ targets: u.s, x: u.s.x + dx, y: u.s.y + dy, duration: 90, yoyo: true, onUpdate: () => u.acompanhar() });
    await Promise.race([new Promise((r) => u.s.once("animationcomplete", r)), this.fx.esperar(420)]);
    await ida;
    u.tocar("parado");
  }

  /** Alguém levou dano: lampejo, faíscas, número; atualiza a barra se veio a vida nova. */
  ferir(u: Unidade | undefined, dano: number, efeito?: string | null, depois?: { vida?: number; escudo?: number }, grande = false): void {
    if (!u) return;
    const corN = efeito ? COR_EFEITO[efeito] ?? COR_TEXTO.dano : COR_TEXTO.dano;
    void this.fx.piscar(u.s, 0xffffff);
    this.fx.faiscas(u.s.x, u.s.y - 12, cor(corN), grande ? 14 : 8, grande ? 20 : 14);
    this.fx.numero(u.centro(), dano > 0 ? `-${dano}` : "bloqueou", dano > 0 ? corN : COR_TEXTO.escudo, grande);
    if (efeito && NOME_EFEITO[efeito] && dano > 0) void this.fx.faixa(u.s.x, u.s.y - u.alturaCabeca() - 14, NOME_EFEITO[efeito], corN, 8);
    if (depois?.vida !== undefined) u.vida(depois.vida / this.vidaMaxDe(u), depois.escudo ?? 0);
    if (u === this.jogadorU(this.cena.dados.eu)) this.fx.tremer(grande ? 0.012 : 0.005);
    som.tocar("golpe");
  }

  /** Inimigo aparece (reforço, invocação, divisão): círculo no chão e fumaça. */
  surgir(p: Pos, corHex = 0xb45fe8): void {
    const c = centroTile(p[0], p[1]);
    this.fx.anel(c.x, c.y, corHex, 16);
    this.fx.puff(c.x, c.y, corHex);
  }

  // ------------------------------------------------------------------ jogadores
  async movimento(jogador: number, caminho: Pos[], coletas: { item?: { nome: string; icone?: string } ; carta?: string }[]): Promise<void> {
    const u = this.jogadorU(jogador);
    if (!u) return;
    await this.andar(u, caminho, { passos: true });
    if (jogador === this.cena.dados.eu) void this.cena.focar(u.s.x, u.s.y, 300);   // a câmera acompanha quem joga
    for (const [i, c] of coletas.entries()) {
      const nome = c.item?.nome ?? c.carta ?? "item";
      void this.fx.faixa(u.s.x, u.s.y - 40 - i * 9, `+ ${nome}`, COR_TEXTO.ouro, 7);
      som.tocar("moeda");
    }
  }

  async jogada(m: MsgJogada): Promise<void> {
    if (m.alvos || m.magia) { await this.golpe.jogada(m); return; }   // servidor v3: alvos, tiles, movimentos, magia
    const u = this.jogadorU(m.jogador);
    const alvo = centroTile(m.alvo[0], m.alvo[1]);
    if (u) {
      const longe = Math.abs(m.alvo[0] - u.x) + Math.abs(m.alvo[1] - u.y) > 1;
      await this.golpear(u, alvo);
      if (longe) await this.fx.projetil(u.s, alvo, COR_CATEGORIA[m.categoria] ?? 0xffffff);
    }
    const alvos: Pos[] = m.area_alvos?.length ? m.area_alvos : [m.alvo];
    if ((m.area_alvos?.length ?? 0) > 1) { this.fx.clarao(alvos, 0xff9a3c); this.fx.tremer(0.006); }
    for (const p of alvos) this.efeitoDaJogada(m, p);
    som.tocar(m.categoria === "ATAQUE" ? "golpe" : m.categoria === "DEFESA" ? "escudo" : "cura");
    if (m.mortes?.length) await this.mortes(m.mortes);
  }

  private efeitoDaJogada(m: MsgJogada, p: Pos): void {
    const c = centroTile(p[0], p[1]);
    if (m.categoria === "ATAQUE") {
      const ini = this.cena.estado?.inimigos.find((i) => i.vida > 0 && p[0] >= i.x && p[1] >= i.y
        && p[0] < i.x + (i.tamanho ?? 1) && p[1] < i.y + (i.tamanho ?? 1));
      const u = this.inimigoU(ini?.id);
      if (u) void this.fx.piscar(u.s, 0xffffff);
      this.fx.faiscas(c.x, c.y - 12, 0xff8fa3, 9, 14);
      const corN = m.efeito_aplicado ? COR_EFEITO[m.efeito_aplicado] ?? COR_TEXTO.dano : COR_TEXTO.dano;
      this.fx.numero(p, `-${m.efeito}`, corN, m.efeito >= 10);
      return;
    }
    const azul = m.categoria === "DEFESA";
    this.fx.anel(c.x, c.y, azul ? 0x8fc8ff : 0x8dffa9, 14);
    this.fx.faiscas(c.x, c.y - 14, azul ? 0x8fc8ff : 0x8dffa9, 8, 10);
    this.fx.numero(p, `+${m.efeito}`, azul ? COR_TEXTO.escudo : COR_TEXTO.cura);
  }

  /** Alguém extraiu: sobe num feixe de luz e some do mapa. */
  async extraido(jogador: number): Promise<void> {
    const u = this.jogadorU(jogador);
    if (!u || !u.s.visible) return;
    await this.cena.focar(u.s.x, u.s.y);
    som.tocar("nivel");
    const feixe = this.cena.add.image(u.s.x, u.s.y + 2, "feixe").setOrigin(0.5, 1).setTint(0xa8e3f5).setDepth(u.s.depth + 0.1)
      .setScale(0.5, 0.2).setAlpha(0.9);
    await this.fx.tween({ targets: feixe, scaleX: 9, scaleY: 1.4, duration: 260, ease: "Cubic.out" });
    this.fx.faiscas(u.s.x, u.s.y - 10, 0xa8e3f5, 14, 18);
    await this.fx.tween({ targets: u.s, y: u.s.y - 26, alpha: 0, duration: 520, ease: "Cubic.in", onUpdate: () => u.acompanhar() });
    await this.fx.tween({ targets: feixe, alpha: 0, scaleX: 1, duration: 300 });
    feixe.destroy();
    u.sumido = true;
    u.mostrar(false);
    u.s.setAlpha(1);
  }

  /** Alguém desistiu: bandeira sobre a cabeça, some num puff cinza (o saco fica no tile). */
  async desistiu(jogador: number): Promise<void> {
    const u = this.jogadorU(jogador);
    if (!u || !u.s.visible) return;
    await this.cena.focar(u.s.x, u.s.y);
    som.tocar("alerta");
    void this.fx.faixa(u.s.x, u.s.y - u.alturaCabeca() - 12, "⚑ desistiu", "#d8d2ec", 9);
    await this.fx.esperar(380);
    this.fx.puff(u.s.x, u.s.y, 0x8a84a8);
    await this.fx.tween({ targets: u.s, alpha: 0, scaleX: 0.6, scaleY: 1.2, duration: 320, ease: "Cubic.in", onUpdate: () => u.acompanhar() });
    u.sumido = true;
    u.mostrar(false);
    u.s.setAlpha(1).setScale(1);
  }

  // ------------------------------------------------------------------ fase dos inimigos
  async faseInimigos(m: MsgFaseInimigos): Promise<void> {
    const mortes = m.mortes ?? [];
    // quem caiu na vez do grupo solta o loot primeiro; quem cai agora, depois das ações
    const jaCaidos = mortes.filter((x) => (this.cena.inimigo(x.inimigo_id)?.vida ?? 0) <= 0);
    const novas = mortes.filter((x) => !jaCaidos.includes(x));
    this.fx.pressa = m.acoes.length > 10 ? 1.7 : m.acoes.length > 6 ? 1.3 : 1;
    try {
      await this.mortes(jaCaidos);
      for (const a of m.acoes) {
        await this.acao(a);
        await this.fx.esperar(60);
      }
      await this.mortes(novas);
    } finally {
      this.fx.pressa = 1;
    }
  }

  private async acao(a: AcaoInimigo): Promise<void> {
    const u = this.inimigoU(a.inimigo_id);
    if (u?.chefe && await this.chefe.acao(u, a)) return;
    if (u && u.s.visible) await this.cena.focar(u.s.x, u.s.y);
    if (a.revelado && u) { u.sumido = false; u.mostrar(true); this.fx.puff(u.s.x, u.s.y, 0x6b5a8e); }
    switch (a.tipo) {
      case "mover": if (u) await this.andar(u, a.caminho ?? []); return;
      case "atacar": if (u) await this.atacar(u, a); return;
      case "telegrafar": if (u) await this.telegrafar(u, a); return;
      case "investida": if (u) await this.investida(u, a); return;
      case "explodir": if (u) await this.explodir(u, a); return;
      case "curar": if (u) await this.curar(u, a); return;
      case "efeito": await this.efeito(u, a); return;
      case "invocar": await this.invocar(u, a); return;
      case "dividir": for (const n of a.novos ?? []) this.surgir([n.x, n.y], 0x7bd13b); await this.fx.esperar(260); return;
      case "invocado": await this.loboAge(a); return;
      case "invocado_sumiu": await this.loboSome(a); return;
      default: return;
    }
  }

  private async atacar(u: Unidade, a: AcaoInimigo): Promise<void> {
    await this.andar(u, a.caminho ?? []);
    // contra o lobo espiritual o servidor manda `ataca` null e `invocado` (aliados.relato_do_alvo)
    const alvo = a.invocado !== undefined ? this.invocadoU(a.invocado) : this.jogadorU(a.ataca ?? a.jogador_id);
    if (!alvo) return;
    await this.golpear(u, alvo.s);
    if ((a.distancia ?? 1) > 1) await this.fx.projetil(u.s, alvo.s, 0xfff1a8);
    if (a.refletido) {                     // Espelho: o projétil volta e quem atirou é que sofre
      await this.fx.projetil(alvo.s, u.s, 0x9fe6ff);
      this.ferir(u, a.dano ?? 0, null, { vida: a.vida_atirador });
      return;
    }
    this.ferir(alvo, a.dano ?? 0, a.efeito, { vida: a.vida, escudo: a.escudo });
  }

  /** O lobo espiritual anda e morde (aliados.agir): mesma coreografia de um inimigo, contra eles. */
  private async loboAge(a: AcaoInimigo): Promise<void> {
    const lobo = this.invocadoU(a.invocado_id);
    if (!lobo) return;
    if (lobo.s.visible) await this.cena.focar(lobo.s.x, lobo.s.y);
    await this.andar(lobo, a.caminho ?? []);
    const presa = this.inimigoU(a.alvo);
    if (!presa) return;
    await this.golpear(lobo, presa.s);
    this.ferir(presa, a.dano ?? 0, null, { vida: a.vida });
  }

  /** Acabaram as rodadas do lobo: some num puff azul (o estado seguinte confirma). */
  private async loboSome(a: AcaoInimigo): Promise<void> {
    const lobo = this.invocadoU(a.invocado_id);
    const p: Pos | null = lobo ? [lobo.x, lobo.y] : a.x !== undefined && a.y !== undefined ? [a.x, a.y] : null;
    if (!p) return;
    const c = centroTile(p[0], p[1]);
    await this.cena.focar(c.x, c.y);
    this.fx.puff(c.x, c.y, 0x7fd8ff);
    if (lobo) await this.fx.tween({ targets: lobo.s, alpha: 0, y: lobo.s.y - 8, duration: 320, onUpdate: () => lobo.acompanhar() });
    lobo?.mostrar(false);
    lobo?.s.setAlpha(1);
  }

  private async telegrafar(u: Unidade, a: AcaoInimigo): Promise<void> {
    await this.andar(u, a.caminho ?? []);
    som.tocar("alerta");
    u.s.setTint(0xffa040);
    await this.fx.tween({ targets: u.s, scaleY: 0.82, scaleX: 1.12, duration: 140, yoyo: true });
    u.s.clearTint();
    if (a.inimigo_id !== null) {
      this.cena.telegrafia.definir(a.inimigo_id, { tiles: a.tiles ?? [], linha: a.ataque === "investida", forte: false }, true);
    }
    await this.fx.esperar(220);
  }

  private async investida(u: Unidade, a: AcaoInimigo): Promise<void> {
    if (a.inimigo_id !== null) this.cena.telegrafia.remover(a.inimigo_id);
    const rastro = this.cena.time.addEvent({ delay: 40, loop: true, callback: () => this.fx.puff(u.s.x, u.s.y, 0xc9b38a) });
    await this.andar(u, a.caminho ?? [], { ms: PASSO_INVESTIDA_MS });
    rastro.remove();
    this.fx.tremer(0.007);
    for (const at of a.atingidos ?? []) this.ferir(this.jogadorU(at.jogador), a.dano ?? 0, a.efeito, at);
    await this.fx.esperar(200);
  }

  private async explodir(u: Unidade, a: AcaoInimigo): Promise<void> {
    if (a.inimigo_id !== null) this.cena.telegrafia.remover(a.inimigo_id);
    for (let i = 0; i < 3; i++) {
      u.s.setTintFill(i % 2 ? 0xffffff : 0xff3b4f);
      await this.fx.tween({ targets: u.s, scale: 1 + 0.12 * (i + 1), duration: 90 });
    }
    this.fx.clarao(a.tiles ?? [], 0xff9a3c);
    this.fx.faiscas(u.s.x, u.s.y - 10, 0xff9a3c, 22, 30);
    this.fx.puff(u.s.x, u.s.y, 0x7bd13b);
    this.fx.tremer(0.012, 220);
    som.tocar("golpe");
    u.s.clearTint().setScale(1);
    u.mostrar(false);
    for (const at of a.atingidos ?? []) this.ferir(this.jogadorU(at.jogador), a.dano ?? 0, a.efeito, at);
    for (const ia of a.inimigos_atingidos ?? []) this.ferir(this.inimigoU(ia.inimigo), a.dano ?? 0, a.efeito);
    await this.fx.esperar(320);
  }

  private async curar(u: Unidade, a: AcaoInimigo): Promise<void> {
    await this.andar(u, a.caminho ?? []);
    const aliado = this.inimigoU(a.aliado);
    if (!aliado) return;
    await this.golpear(u, aliado.s);
    this.fx.faiscas(aliado.s.x, aliado.s.y - 12, 0x8dffa9, 10, 12);
    this.fx.numero(aliado.centro(), `+${a.valor ?? 0}`, COR_TEXTO.cura);
    som.tocar("cura");
    await this.fx.esperar(200);
  }

  private async efeito(u: Unidade | undefined, a: AcaoInimigo): Promise<void> {
    if (a.efeito === "ESCUDO") {
      const aliado = this.inimigoU(a.aliado);
      if (u && aliado) await this.golpear(u, aliado.s);
      if (aliado) {
        this.fx.anel(aliado.s.x, aliado.s.y, 0x8fc8ff, 14);
        this.fx.numero(aliado.centro(), `+${a.valor ?? 0} escudo`, COR_TEXTO.escudo);
      }
      som.tocar("escudo");
      return this.fx.esperar(200);
    }
    if (a.alvo_tipo) return this.tique(a);
    if (u && a.efeito) {          // impedido: congelado/atordoado perde a vez (e a telegrafia)
      if (a.telegrafia_cancelada && a.inimigo_id !== null) this.cena.telegrafia.remover(a.inimigo_id);
      await this.fx.faixa(u.s.x, u.s.y - u.alturaCabeca() - 12, NOME_EFEITO[a.efeito] ?? a.efeito, COR_EFEITO[a.efeito] ?? "#fff", 8);
    }
  }

  /** Veneno/queimadura no começo da fase: número na cor do efeito sobre quem sofreu. */
  private async tique(a: AcaoInimigo): Promise<void> {
    const u = a.alvo_tipo === "JOGADOR" ? this.jogadorU(a.alvo_id) : this.inimigoU(a.alvo_id);
    if (!u || !u.s.visible) return;
    const corE = COR_EFEITO[a.efeito ?? ""] ?? COR_TEXTO.dano;
    this.fx.faiscas(u.s.x, u.s.y - 10, cor(corE), 6, 10);
    this.fx.numero(u.centro(), `-${a.dano ?? 0}`, corE);
    if (a.alvo_tipo === "JOGADOR" && a.vida !== undefined) u.vida(a.vida / this.vidaMaxDe(u), a.escudo ?? 0);
    await this.fx.esperar(160);
  }

  async invocar(u: Unidade | undefined, a: AcaoInimigo): Promise<void> {
    if (u) await this.golpear(u, u.s);
    const lugares: Pos[] = a.novos?.map((n) => [n.x, n.y] as Pos) ?? a.posicoes ?? [];
    if (lugares[0]) { const c = centroTile(lugares[0][0], lugares[0][1]); await this.cena.focar(c.x, c.y); }
    for (const p of lugares) this.surgir(p);
    if (lugares.length && !u) {
      const c = centroTile(lugares[0][0], lugares[0][1]);
      void this.fx.faixa(c.x, c.y - 40, "Reforços!", "#ff8fa3", 9);
    }
    await this.fx.esperar(320);
  }

  // ------------------------------------------------------------------ loot
  /** Inimigos que caíram: os drops pulam do corpo para o chão e o ouro brilha. */
  async mortes(lista: Morte[]): Promise<void> {
    for (const m of lista) {
      const c = centroTile(m.x, m.y);
      const u = this.inimigoU(m.inimigo_id);
      const origem = u?.chefe ? u.centro() : c;
      if (m.drops.length || m.ouro) await this.cena.focar(c.x, c.y);
      await this.soltar(m.drops, origem, [m.x, m.y]);
      if (m.ouro > 0) {
        const moeda = await this.fx.saltar("icones", origem, [m.x, m.y], 0, ICONE.OURO);
        this.fx.numero([m.x, m.y], `+${m.ouro} ouro`, COR_TEXTO.ouro);
        som.tocar("moeda");
        this.cena.tweens.add({ targets: moeda, alpha: 0, y: moeda.y - 8, delay: this.fx.d(300), duration: 300, onComplete: () => moeda.destroy() });
      }
      for (const n of m.novos) this.surgir([n.x, n.y], 0x7bd13b);
    }
  }

  async bauAberto(m: MsgBauAberto): Promise<void> {
    const c = centroTile(m.x, m.y);
    await this.cena.focar(c.x, c.y);
    som.tocar("bau");
    await this.cena.objetos.abrirBau(m.bau, (ms) => this.fx.d(ms));
    this.fx.faiscas(c.x, c.y - 12, 0xffd27a, 12, 16);
    await this.soltar(m.itens, { x: c.x, y: c.y - 6 }, [m.x, m.y]);
  }

  /** Cada item sai num arco escalonado e some ao tocar o chão (o estado seguinte desenha o item de verdade). */
  private async soltar(itens: ItemSolto[], de: { x: number; y: number }, tile: Pos): Promise<void> {
    const voos = itens.map((it, i) => new Promise<void>((fim) => {
      const icone = it.icone ?? catalogo().cartas.get(it.carta_id)?.icone;
      texturaItem(this.cena, icone, (tex) => {
        void this.fx.saltar(tex, de, tile, i * 110).then((img) => {
          if (it.quantidade > 1) this.fx.numero(tile, `×${it.quantidade}`, COR_TEXTO.aviso);
          this.cena.tweens.add({ targets: img, alpha: 0, delay: this.fx.d(500), duration: 200, onComplete: () => img.destroy() });
          fim();
        });
      });
    }));
    await Promise.all(voos);
  }
}
