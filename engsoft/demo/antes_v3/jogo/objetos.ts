import Phaser from "phaser";
import { centroTile, chave, origemTile } from "../iso";
import { TERRENO, type BauMapa, type Estado, type ItemChao, type Perigo, type Pos, type Raridade } from "../tipos";
import { normalizarExtracoes } from "./pvpve/regras";
import { COR_RARIDADE, OBJ, texturaItem } from "./recursos";

/** Coisas paradas no chão: baús, itens soltos (ícone real com a cor da raridade), poças e gelo,
 *  o brilho do portal sobre a Extração, o arco da Escada e o saco de quem caiu na masmorra.
 *  Tudo no mesmo encaixe de terreno.png: origem (0.5, 0) em origemTile, acima do tile. */

const ORDEM_RARIDADE: Raridade[] = ["COMUM", "INCOMUM", "RARO", "EPICO", "LENDARIO"];
const COR_PORTAL = 0xa8e3f5;
/** Marca forte do perigo, por cima do realce amarelo de movimento: o gelo some no piso claro da Tundra. */
const COR_PERIGO: Record<string, number> = { VENENO: 0x6fd13b, LENTO: 0x2f7bff, CONGELADO: 0x2f7bff, QUEIMADURA: 0xff6a2c };
const COR_PERIGO_PADRAO = 0x2f7bff;

interface PilhaChao { assinatura: string; partes: Phaser.GameObjects.GameObject[]; }
interface PerigoVisivel {
  efeito: string; img: Phaser.GameObjects.Image | Phaser.GameObjects.Sprite; marca: Phaser.GameObjects.Image; texto: Phaser.GameObjects.Text;
}
interface BauVisivel { img: Phaser.GameObjects.Image; brilho: Phaser.GameObjects.Image; aberto: boolean; dados: BauMapa; }
interface PortalVisivel {
  s: Phaser.GameObjects.Sprite; feixe: Phaser.GameObjects.Image | null; rotulo: Phaser.GameObjects.Text | null; aberta: boolean | null;
}

/** O que a cena decide e os objetos só desenham: qual portal está aberto, o que escrever nos
 *  fechados (PvPvE: "abre R16"), onde há saco de quem caiu e se os portais abertos ganham feixe. */
export interface OpcoesObjetos {
  aberta: (p: Pos) => boolean;
  rotuloFechada?: (p: Pos) => string | null;
  sacos?: Pos[];
  feixe?: boolean;
}

export class CamadaObjetos {
  private baus = new Map<number, BauVisivel>();
  private pilhas = new Map<string, PilhaChao>();
  private perigos = new Map<string, PerigoVisivel>();
  private sacos = new Map<string, Phaser.GameObjects.Image>();
  private tilesSaco = new Set<string>();
  private portais = new Map<string, PortalVisivel>();
  private decoracao: Phaser.GameObjects.GameObject[] = [];
  private extracoes: Pos[] = [];
  private escadas: Pos[] = [];

  constructor(private cena: Phaser.Scene) {}

  /** Mapa novo: portal sobre cada Extração e arco sobre cada Escada (o resto vem do estado). */
  definirMapa(mapa: number[][]): void {
    this.limpar();
    for (let y = 0; y < mapa.length; y++) {
      for (let x = 0; x < mapa[y].length; x++) {
        if (mapa[y][x] === TERRENO.EXTRACAO) this.extracoes.push([x, y]);
        if (mapa[y][x] === TERRENO.ESCADA) this.escadas.push([x, y]);
      }
    }
    for (const p of this.extracoes) this.portal(p);
    for (const [x, y] of this.escadas) {
      const o = origemTile(x, y);
      this.decoracao.push(this.cena.add.image(o.x, o.y, "objetos", OBJ.ESCADA).setOrigin(0.5, 0).setDepth(x + y + 0.3));
    }
  }

  /** Tiles de extração e de escada (do mapa e, se vierem, do estado). */
  pontos(e?: Estado): { extracoes: Pos[]; escadas: Pos[] } {
    const extra = normalizarExtracoes(e).map((x) => [x.x, x.y] as Pos)
      .filter((p) => !this.extracoes.some((q) => q[0] === p[0] && q[1] === p[1]));
    const escada = e?.escada && !this.escadas.some((q) => q[0] === e.escada![0] && q[1] === e.escada![1]) ? [e.escada] : [];
    return { extracoes: [...this.extracoes, ...extra], escadas: [...this.escadas, ...escada] };
  }

  atualizar(e: Estado, op: OpcoesObjetos): void {
    for (const p of this.pontos(e).extracoes) this.portal(p);
    for (const [k, v] of this.portais) {
      const p = k.split(",").map(Number) as Pos;
      this.estadoPortal(v, p, op.aberta(p), op.rotuloFechada?.(p) ?? null, !!op.feixe);
    }
    this.tilesSaco = new Set((op.sacos ?? []).map(chave));
    this.atualizarBaus(e.baus ?? []);
    this.atualizarChao(e.chao ?? []);
    this.atualizarPerigos(e.perigos ?? []);
    this.atualizarSacos(e.chao ?? []);
  }

  // ------------------------------------------------------------------ portais de extração
  private portal(p: Pos): PortalVisivel {
    const k = chave(p);
    const existe = this.portais.get(k);
    if (existe) return existe;
    const o = origemTile(p[0], p[1]);
    const s = this.cena.add.sprite(o.x, o.y, "objetos", OBJ.PORTAL[0]).setOrigin(0.5, 0).setDepth(p[0] + p[1] + 0.55)
      .play({ key: "portal", startFrame: (p[0] + p[1]) % 4 });
    const v: PortalVisivel = { s, feixe: null, rotulo: null, aberta: null };
    this.portais.set(k, v);
    return v;
  }

  /** Aberto: anima e (no PvPvE) solta um feixe de luz visível de longe. Fechado: apagado, parado,
   *  com a rodada em que abre escrita em cima. Ao abrir, dá um pulo para chamar a atenção. */
  private estadoPortal(v: PortalVisivel, p: Pos, aberta: boolean, rotulo: string | null, feixe: boolean): void {
    const abriuAgora = v.aberta === false && aberta;
    v.aberta = aberta;
    v.s.setAlpha(aberta ? 1 : 0.55).setTint(aberta ? 0xffffff : 0x8a8ab8);
    if (aberta && !v.s.anims.isPlaying) v.s.play({ key: "portal", startFrame: (p[0] + p[1]) % 4 });
    if (!aberta && v.s.anims.isPlaying) v.s.anims.pause();
    const c = centroTile(p[0], p[1]);
    if (aberta && feixe && !v.feixe) {
      v.feixe = this.cena.add.image(c.x, c.y + 2, "feixe").setOrigin(0.5, 1).setTint(COR_PORTAL).setDepth(p[0] + p[1] + 0.6)
        .setScale(5, 1.6).setAlpha(0.35).setBlendMode(Phaser.BlendModes.ADD);
      this.cena.tweens.add({ targets: v.feixe, alpha: 0.12, scaleX: 3, duration: 1300, yoyo: true, repeat: -1, ease: "Sine.inOut" });
    }
    if ((!aberta || !feixe) && v.feixe) { v.feixe.destroy(); v.feixe = null; }
    const texto = aberta ? null : rotulo;
    if (texto && !v.rotulo) {
      v.rotulo = this.cena.add.text(c.x, c.y - 22, "", { fontFamily: "Consolas, monospace", fontSize: "7px", fontStyle: "bold",
        color: "#c8c2e8", stroke: "#1d1b2c", strokeThickness: 3 }).setOrigin(0.5).setDepth(p[0] + p[1] + 0.62).setResolution(4);
    }
    if (v.rotulo) {
      if (texto) v.rotulo.setText(texto);
      else { v.rotulo.destroy(); v.rotulo = null; }
    }
    if (abriuAgora) {
      v.s.setScale(0.4);
      this.cena.tweens.add({ targets: v.s, scale: 1, duration: 520, ease: "Back.out" });
    }
  }

  // ------------------------------------------------------------------ baús
  private atualizarBaus(baus: BauMapa[]): void {
    const vivos = new Set(baus.map((b) => b.id));
    for (const [id, b] of this.baus) if (!vivos.has(id)) { b.img.destroy(); b.brilho.destroy(); this.baus.delete(id); }
    for (const b of baus) {
      let v = this.baus.get(b.id);
      if (v && (v.dados.x !== b.x || v.dados.y !== b.y)) { v.img.destroy(); v.brilho.destroy(); v = undefined; }
      if (!v) v = this.criarBau(b);
      v.dados = b;
      if (v.aberto !== b.aberto) this.fixarAberto(v, b.aberto);
    }
  }

  private criarBau(b: BauMapa): BauVisivel {
    const o = origemTile(b.x, b.y), c = centroTile(b.x, b.y);
    const brilho = this.cena.add.image(c.x, c.y, "realce").setTint(COR_RARIDADE[b.raridade] ?? 0xffffff)
      .setDepth(b.x + b.y + 0.12).setAlpha(0.5);
    this.cena.tweens.add({ targets: brilho, alpha: 0.15, duration: 900, yoyo: true, repeat: -1, ease: "Sine.inOut" });
    const img = this.cena.add.image(o.x, o.y, "objetos", OBJ.BAU).setOrigin(0.5, 0).setDepth(b.x + b.y + 0.45);
    const v = { img, brilho, aberto: false, dados: b };
    this.baus.set(b.id, v);
    return v;
  }

  private fixarAberto(v: BauVisivel, aberto: boolean): void {
    v.aberto = aberto;
    v.img.setFrame(aberto ? OBJ.BAU_ABERTO : OBJ.BAU);
    v.brilho.setVisible(!aberto);
  }

  /** Animação do baú abrindo (mensagem bau_aberto): estica, troca o quadro, assenta. */
  abrirBau(id: number, d: (ms: number) => number): Promise<void> {
    const v = this.baus.get(id);
    if (!v) return Promise.resolve();
    return new Promise((fim) => {
      this.cena.tweens.chain({ targets: v.img, tweens: [
        { scaleX: 1.15, scaleY: 0.85, duration: d(90) },
        { scaleX: 0.9, scaleY: 1.15, duration: d(90), onComplete: () => this.fixarAberto(v, true) },
        { scaleX: 1, scaleY: 1, duration: d(160), ease: "Back.out", onComplete: () => fim() },
      ] });
    });
  }

  /** Baú no tile (fechado ou aberto), para o clique e o botão de contexto. */
  bauEm(p: Pos): BauMapa | null {
    for (const v of this.baus.values()) if (v.dados.x === p[0] && v.dados.y === p[1]) return { ...v.dados, aberto: v.aberto };
    return null;
  }

  /** Baús ainda fechados (o botão "Abrir baú" procura um ao lado do jogador). */
  bausFechados(): BauMapa[] {
    return [...this.baus.values()].filter((v) => !v.aberto).map((v) => v.dados);
  }

  // ------------------------------------------------------------------ itens no chão
  private atualizarChao(itens: ItemChao[]): void {
    const porTile = new Map<string, ItemChao[]>();
    for (const it of itens) {
      const k = chave([it.x, it.y]);
      porTile.set(k, [...(porTile.get(k) ?? []), it]);
    }
    for (const [k, p] of this.pilhas) if (!porTile.has(k)) { p.partes.forEach((o) => o.destroy()); this.pilhas.delete(k); }
    for (const [k, lista] of porTile) {
      const saco = this.tilesSaco.has(k);
      const assinatura = lista.map((i) => `${i.id}:${i.quantidade}`).sort().join(",") + (saco ? "|saco" : "");
      const atual = this.pilhas.get(k);
      if (atual?.assinatura === assinatura) continue;
      atual?.partes.forEach((o) => o.destroy());
      this.pilhas.set(k, { assinatura, partes: saco ? this.desenharSaco(lista) : this.desenharPilha(lista) });
    }
  }

  /** O item mais raro do tile por cima, sobre um losango da cor da raridade; épico e lendário ganham feixe de luz. */
  private desenharPilha(lista: ItemChao[]): Phaser.GameObjects.GameObject[] {
    const topo = [...lista].sort((a, b) => ORDEM_RARIDADE.indexOf(b.raridade) - ORDEM_RARIDADE.indexOf(a.raridade))[0];
    const { x, y } = topo;
    const c = centroTile(x, y);
    const corR = COR_RARIDADE[topo.raridade] ?? 0xffffff;
    const partes: Phaser.GameObjects.GameObject[] = [];
    const placa = this.cena.add.image(c.x, c.y, "realce").setTint(corR).setAlpha(0.55).setScale(0.62).setDepth(x + y + 0.11);
    partes.push(placa);
    if (topo.raridade === "EPICO" || topo.raridade === "LENDARIO") {
      const feixe = this.cena.add.image(c.x, c.y, "feixe").setOrigin(0.5, 1).setTint(corR).setAlpha(0.4).setDepth(x + y + 0.42);
      this.cena.tweens.add({ targets: feixe, alpha: 0.12, scaleX: 2, duration: 1100, yoyo: true, repeat: -1, ease: "Sine.inOut" });
      partes.push(feixe);
    }
    const icone = this.cena.add.image(c.x, c.y - 5, "loot").setDepth(x + y + 0.4);
    partes.push(icone);
    texturaItem(this.cena, topo.icone, (tex) => {
      if (!icone.active) return;
      icone.setTexture(tex);                          // ícone de chão 16×16, em 1× (pixel-tela.ts)
    });
    this.cena.tweens.add({ targets: icone, y: c.y - 8, duration: 700 + (x * 37 + y * 11) % 300, yoyo: true, repeat: -1, ease: "Sine.inOut" });
    if (lista.length > 1) {
      partes.push(this.cena.add.text(c.x + 7, c.y - 2, `${lista.length}`, { fontFamily: "Consolas, monospace", fontSize: "7px", fontStyle: "bold",
        color: "#fff1a8", stroke: "#1d1b2c", strokeThickness: 2 }).setOrigin(0.5).setDepth(x + y + 0.41).setResolution(4));
    }
    return partes;
  }

  /** Loot de quem caiu: o saco (objetos.png, quadro 2) com o brilho do item mais raro e quantos itens há. */
  private desenharSaco(lista: ItemChao[]): Phaser.GameObjects.GameObject[] {
    const topo = [...lista].sort((a, b) => ORDEM_RARIDADE.indexOf(b.raridade) - ORDEM_RARIDADE.indexOf(a.raridade))[0];
    const { x, y } = topo;
    const o = origemTile(x, y), c = centroTile(x, y);
    const corR = COR_RARIDADE[topo.raridade] ?? 0xffffff;
    const brilho = this.cena.add.image(c.x, c.y, "realce").setTint(corR).setAlpha(0.5).setScale(0.8).setDepth(x + y + 0.11);
    this.cena.tweens.add({ targets: brilho, alpha: 0.15, duration: 1000, yoyo: true, repeat: -1, ease: "Sine.inOut" });
    const saco = this.cena.add.image(o.x, o.y, "objetos", OBJ.SACO).setOrigin(0.5, 0).setDepth(x + y + 0.44);
    this.cena.tweens.add({ targets: saco, scaleY: 0.94, y: o.y + 0.6, duration: 800, yoyo: true, repeat: -1, ease: "Sine.inOut" });
    const qtd = lista.reduce((t, i) => t + i.quantidade, 0);
    const texto = this.cena.add.text(c.x + 8, c.y - 4, `${qtd}`, { fontFamily: "Consolas, monospace", fontSize: "7px", fontStyle: "bold",
      color: "#fff1a8", stroke: "#1d1b2c", strokeThickness: 2 }).setOrigin(0.5).setDepth(x + y + 0.46).setResolution(4);
    return [brilho, saco, texto];
  }

  // ------------------------------------------------------------------ poças, gelo e sacos
  private atualizarPerigos(perigos: Perigo[]): void {
    const atuais = new Map<string, { efeito: string; rodadas: number }>();
    for (const p of perigos) for (const t of tilesDoPerigo(p)) atuais.set(chave(t), { efeito: p.efeito, rodadas: p.rodadas });
    for (const [k, v] of this.perigos) if (atuais.get(k)?.efeito !== v.efeito) { destruirPerigo(v); this.perigos.delete(k); }
    for (const [k, { efeito, rodadas }] of atuais) {
      const atual = this.perigos.get(k);
      if (atual) { atual.texto.setText(rotuloRodadas(rodadas)); continue; }
      const [x, y] = k.split(",").map(Number);
      const c = centroTile(x, y);
      const img = this.imagemPerigo(efeito, x, y);
      this.cena.tweens.add({ targets: img, scale: 1, alpha: 0.95, duration: 260, ease: "Back.out" });
      // losango colorido pulsando ACIMA do realce de movimento (0.1): dá para ver o perigo antes de pisar
      const marca = this.cena.add.image(c.x, c.y, "realce").setTint(COR_PERIGO[efeito] ?? COR_PERIGO_PADRAO).setDepth(x + y + 0.12)
        .setAlpha(0.55);
      this.cena.tweens.add({ targets: marca, alpha: 0.25, duration: 900, yoyo: true, repeat: -1, ease: "Sine.inOut" });
      const texto = this.cena.add.text(c.x, c.y, rotuloRodadas(rodadas), { fontFamily: "Consolas, monospace", fontSize: "6px",
        fontStyle: "bold", color: "#ffffff", stroke: "#1d1b2c", strokeThickness: 2 }).setOrigin(0.5).setDepth(x + y + 0.13).setResolution(4);
      this.perigos.set(k, { efeito, img, marca, texto });
    }
  }

  /** Chão do perigo: poça de veneno (objetos.png), gelo (v3: vfx/gelo_chao) e chamas em loop
   *  (v3: vfx/chamas_chao, Bola de Fogo). Sem a arte nova, o gelo antigo. */
  private imagemPerigo(efeito: string, x: number, y: number): Phaser.GameObjects.Image | Phaser.GameObjects.Sprite {
    const o = origemTile(x, y), c = centroTile(x, y);
    if (efeito === "QUEIMADURA" && this.cena.textures.exists("vfx-chamas_chao")) {
      const s = this.cena.add.sprite(c.x, c.y - 4, "vfx-chamas_chao").setDepth(x + y + 0.14).setScale(0.2).setAlpha(0);
      s.play({ key: "vfx-chamas_chao", startFrame: (x * 3 + y) % 4 });
      return s;
    }
    if ((efeito === "LENTO" || efeito === "CONGELADO") && this.cena.textures.exists("vfx-gelo_chao")) {
      return this.cena.add.image(c.x, c.y, "vfx-gelo_chao").setDepth(x + y + 0.08).setScale(0.2).setAlpha(0);
    }
    const quadro = efeito === "VENENO" ? OBJ.POCA : OBJ.GELO;
    return this.cena.add.image(o.x, o.y, "objetos", quadro).setOrigin(0.5, 0).setDepth(x + y + 0.08).setScale(0.2).setAlpha(0);
  }

  /** Saco sozinho onde alguém caiu e o chão ainda não tem itens à vista (os com itens viram pilha-saco). */
  private atualizarSacos(chao: ItemChao[]): void {
    const comItens = new Set(chao.map((c) => chave([c.x, c.y])));
    const ks = new Set([...this.tilesSaco].filter((k) => !comItens.has(k)));
    for (const [k, img] of this.sacos) if (!ks.has(k)) { img.destroy(); this.sacos.delete(k); }
    for (const k of ks) {
      if (this.sacos.has(k)) continue;
      const [x, y] = k.split(",").map(Number);
      const o = origemTile(x, y);
      this.sacos.set(k, this.cena.add.image(o.x, o.y, "objetos", OBJ.SACO).setOrigin(0.5, 0).setDepth(x + y + 0.44));
    }
  }

  limpar(): void {
    for (const b of this.baus.values()) { b.img.destroy(); b.brilho.destroy(); }
    for (const p of this.pilhas.values()) p.partes.forEach((o) => o.destroy());
    for (const v of this.portais.values()) { v.s.destroy(); v.feixe?.destroy(); v.rotulo?.destroy(); }
    for (const v of this.perigos.values()) destruirPerigo(v);
    for (const o of [...this.sacos.values(), ...this.decoracao]) o.destroy();
    this.baus.clear(); this.pilhas.clear(); this.perigos.clear(); this.sacos.clear(); this.portais.clear(); this.tilesSaco.clear();
    this.decoracao = []; this.extracoes = []; this.escadas = [];
  }
}

function destruirPerigo(v: PerigoVisivel): void {
  v.img.destroy(); v.marca.destroy(); v.texto.destroy();
}

/** Rodadas que o perigo ainda dura, escrito no tile ("3"); sem o número, nada. */
const rotuloRodadas = (n: number): string => (Number.isFinite(n) && n > 0 ? String(n) : "");

/** Poça/gelo em qualquer das duas formas (agrupada com `tiles` ou uma linha por tile com x, y). */
export function tilesDoPerigo(p: Perigo): Pos[] {
  if (p.tiles?.length) return p.tiles;
  return p.x !== undefined && p.y !== undefined ? [[p.x, p.y]] : [];
}
