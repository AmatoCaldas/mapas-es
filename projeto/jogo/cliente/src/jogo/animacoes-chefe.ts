import { som } from "../audio";
import { centroBloco, centroTile } from "../iso";
import type { AcaoInimigo, Pos } from "../tipos";
import type { Animador } from "./animacoes";
import { COR_TEXTO } from "./recursos";
import type { Unidade } from "./unidade";

/** Ações dos chefes 2×2 (docstring de servidor/motor/chefes.py): o golpe forte telegrafado, o
 *  pulo/voo, enterrar e emergir, poças e gelo, troca de fase e a janela vulnerável. */

const NOME_ATAQUE: Record<string, string> = {
  cone: "Golpe em cone!", investida: "Investida!", cuspe_acido: "Cuspe ácido!", pisao: "Pisão!", sopro: "Sopro de fogo!",
  emergir: "Vai emergir!",
};
const PASSO_CHEFE_MS = 160;

export class AnimadorChefe {
  constructor(private a: Animador) {}

  private get fx() { return this.a.fx; }
  private get cena() { return this.a.cena; }

  /** Devolve false se a ação não é de chefe (o animador comum cuida). */
  async acao(u: Unidade, a: AcaoInimigo): Promise<boolean> {
    if (u.s.visible || a.tipo === "emergir") await this.cena.focar(u.s.x, u.s.y);
    switch (a.tipo) {
      case "mover": await this.a.andar(u, a.caminho ?? [], { ms: PASSO_CHEFE_MS, passos: true }); return true;
      case "telegrafar": await this.telegrafar(u, a); return true;
      case "executar": await this.executar(u, a); return true;
      case "emergir": await this.emergir(u, a); return true;
      case "pular": await this.pular(u, a); return true;
      case "enterrar": await this.enterrar(u); return true;
      case "invocar": await this.a.invocar(u, a); return true;
      case "poca": await this.chao(a.tiles ?? [], 0x7bd13b, "Poças de veneno!"); return true;
      case "gelo": await this.chao(a.tiles ?? [], 0xa8e3f5, "O chão congelou!"); return true;
      case "atacar": await this.atacar(u, a); return true;
      case "fase": await this.fase(u, a.fase ?? 2); return true;
      case "vulneravel": await this.vulneravel(u); return true;
      default: return false;
    }
  }

  private async telegrafar(u: Unidade, a: AcaoInimigo): Promise<void> {
    u.tocar("telegrafar");
    som.tocar("alerta");
    this.fx.tremer(0.003, 260);
    if (a.inimigo_id !== null) {
      this.cena.telegrafia.definir(a.inimigo_id,
        { tiles: a.tiles ?? [], linha: a.ataque === "investida", forte: true, destino: a.destino ?? null }, true);
    }
    await this.fx.faixa(u.s.x, u.s.y - 70, NOME_ATAQUE[a.ataque ?? ""] ?? "Prepara um golpe!", "#ff8a6a", 11);
  }

  private async executar(u: Unidade, a: AcaoInimigo): Promise<void> {
    if (a.inimigo_id !== null) this.cena.telegrafia.remover(a.inimigo_id);
    if (a.destino) {
      const c = centroBloco(a.destino[0], a.destino[1], 2);
      u.olharPara(c);
      const rastro = this.cena.time.addEvent({ delay: 40, loop: true, callback: () => this.fx.puff(u.s.x, u.s.y, 0xc9b38a) });
      await this.fx.tween({ targets: u.s, x: c.x, y: c.y, duration: 260, ease: "Cubic.in", onUpdate: () => u.acompanhar() });
      rastro.remove();
      u.posicionar(a.destino[0], a.destino[1]);
    } else {
      await this.a.golpear(u, this.centroDosTiles(a.tiles ?? []) ?? u.s);
    }
    this.fx.clarao(a.tiles ?? [], 0xff3b4f);
    this.fx.tremer(0.014, 260);
    som.tocar("golpe");
    this.acertos(a);
    u.tocar("parado");
    await this.fx.esperar(380);
  }

  private async emergir(u: Unidade, a: AcaoInimigo): Promise<void> {
    if (a.inimigo_id !== null) this.cena.telegrafia.remover(a.inimigo_id);
    if (a.pos) u.posicionar(a.pos[0], a.pos[1]);
    u.sumido = false;
    u.mostrar(true);
    const y = u.s.y;
    u.s.setY(y + 14).setAlpha(0);
    this.fx.puff(u.s.x, y, 0xc9b38a);
    await this.fx.tween({ targets: u.s, y, alpha: 1, duration: 260, ease: "Back.out", onUpdate: () => u.acompanhar() });
    u.tocar("ataque");
    this.fx.clarao(a.tiles ?? [], 0xff3b4f);
    this.fx.tremer(0.014, 280);
    som.tocar("golpe");
    this.acertos(a);
    await this.fx.esperar(380);
    u.tocar("parado");
  }

  private acertos(a: AcaoInimigo): void {
    // a vida nova chega no estado seguinte (o escudo pode ter absorvido parte do golpe)
    for (const ac of a.acertos ?? []) this.a.ferir(this.a.jogadorU(ac.jogador_id), ac.dano, a.efeito, undefined, true);
  }

  /** Pulo (Rei Goblin a 50%) ou voo (Dragão): arco alto, pouso que treme o chão. */
  private async pular(u: Unidade, a: AcaoInimigo): Promise<void> {
    if (!a.para) return;
    const de = u.centro(), para = u.centro(a.para[0], a.para[1]);
    const altura = a.motivo === "voo" ? 90 : 55;
    u.tocar(a.motivo === "voo" ? "andar" : "ataque");
    u.olharPara(para);
    this.fx.puff(de.x, de.y, 0xc9b38a);
    const t = { v: 0 };
    await this.fx.tween({ targets: t, v: 1, duration: a.motivo === "voo" ? 720 : 520, ease: "Sine.inOut", onUpdate: () => {
      u.s.setPosition(de.x + (para.x - de.x) * t.v, de.y + (para.y - de.y) * t.v - Math.sin(Math.PI * t.v) * altura);
      u.acompanhar();
    } });
    u.posicionar(a.para[0], a.para[1]);
    this.fx.anel(para.x, para.y, 0xfff1a8, 30);
    this.fx.puff(para.x, para.y, 0xc9b38a);
    this.fx.tremer(0.016, 240);
    som.tocar("golpe");
    u.tocar("parado");
    await this.fx.esperar(240);
  }

  private async enterrar(u: Unidade): Promise<void> {
    const rastro = this.cena.time.addEvent({ delay: 60, loop: true, callback: () => this.fx.puff(u.s.x, u.s.y, 0xc9b38a) });
    await this.fx.tween({ targets: u.s, y: u.s.y + 14, alpha: 0.1, duration: 420, ease: "Cubic.in", onUpdate: () => u.acompanhar() });
    rastro.remove();
    u.sumido = true;
    u.mostrar(false);
    u.s.setAlpha(1);
    u.posicionar(u.x, u.y);
    await this.fx.faixa(u.s.x, u.s.y - 30, "Enterrou-se!", "#e6c58a", 10);
  }

  private async chao(tiles: Pos[], corHex: number, texto: string): Promise<void> {
    this.fx.clarao(tiles, corHex);
    for (const [x, y] of tiles.slice(0, 12)) {
      const c = centroTile(x, y);
      this.fx.faiscas(c.x, c.y - 2, corHex, 4, 8);
    }
    const meio = this.centroDosTiles(tiles);
    if (meio) await this.fx.faixa(meio.x, meio.y - 24, texto, corHex === 0x7bd13b ? "#7bd13b" : "#a8e3f5", 9);
  }

  private async atacar(u: Unidade, a: AcaoInimigo): Promise<void> {
    const alvo = this.a.jogadorU(a.jogador_id ?? a.ataca);
    if (!alvo) return;
    await this.a.golpear(u, alvo.s);
    this.a.ferir(alvo, a.dano ?? 0, a.efeito, { vida: a.vida, escudo: a.escudo });
  }

  private async fase(u: Unidade, fase: number): Promise<void> {
    u.s.setTint(0xff3b4f);
    this.fx.tremer(0.012, 420);
    som.tocar("alerta");
    this.fx.faiscas(u.s.x, u.s.y - 30, 0xff3b4f, 18, 34);
    await this.fx.faixa(u.s.x, u.s.y - 76, `FASE ${fase}!`, "#ff6a6a", 16);
    u.s.clearTint();
  }

  private async vulneravel(u: Unidade): Promise<void> {
    this.fx.faiscas(u.s.x, u.s.y - 56, 0xfad52f, 10, 14);
    await this.fx.faixa(u.s.x, u.s.y - 76, "VULNERÁVEL!", COR_TEXTO.aviso, 13);
  }

  private centroDosTiles(tiles: Pos[]): { x: number; y: number } | null {
    if (!tiles.length) return null;
    const cs = tiles.map(([x, y]) => centroTile(x, y));
    return { x: cs.reduce((s, c) => s + c.x, 0) / cs.length, y: cs.reduce((s, c) => s + c.y, 0) / cs.length };
  }
}
