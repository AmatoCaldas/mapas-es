/** CENA DE TESTE da v3 (só em desenvolvimento): golpes com padrão, magias falsas pela mensagem
 *  `jogada.magia` do contrato da onda 2, obstáculos, invocados, desconectado, desistir e passar.
 *  O "servidor" falso usa o MESMO padroes.ts da prévia para calcular alvos e empurrões, então o que
 *  a mira mostra é o que acontece. Ligado em cena-teste.ts (botões "v3 ·"). */
import { catalogo } from "../mochila/catalogo";
import type { MockMochila } from "../mochila/mock";
import { primeiroEspaco } from "../mochila/regras";
import type { AlvoJogada, Inimigo, Item, MagiaJogada, Mochila, Morte, Pos } from "../tipos";
import { FICHAS_V3, comPadrao } from "./catalogo-v3";
import { inimigo, type Mundo } from "./cena-teste-mundo";
import { direcao, valorComFator, type Resultado } from "./padroes";
import { simularGolpe } from "./previa-golpe";

export interface LigacoesTesteV3 {
  mundo(): Mundo;
  mandar(msg: object): void;
  estado(): void;
  mochila: MockMochila;
  eu: number;
  ana: number;
  mapa(): number[][];
  centrar(): void;
}

const ARENA = { eu: [10, 8] as Pos, ana: [9, 8] as Pos, chefe: [12, 12] as Pos };
const GOBLINS: [number, Pos][] = [[60, [11, 8]], [61, [11, 7]], [62, [13, 8]], [63, [12, 10]]];
const VIDA_GOBLIN = 14;
/** Pergaminhos que a mochila de teste ganha (1 célula; o lobo é #/#). */
const KIT_V3 = [2, 1, 6, 8, 12, 55, 57, 61, 13];
const ID_INVOCADO = 900;

/** Mochila "como o servidor v3 manda": padrão e parâmetros em cada item (catálogo v3 do cliente). */
export function mochilaV3(m: Mochila): Mochila {
  return { ...m, itens: m.itens.map(comPadrao) };
}

/** Item de mentira de uma carta da ficha (para os botões de magia, sem precisar dela na mochila). */
function itemDaFicha(carta_id: number): Item {
  const c = catalogo().cartas.get(carta_id);
  const f = FICHAS_V3[carta_id];
  return comPadrao({
    id: -carta_id, carta_id, nome: f?.nome ?? c?.nome ?? "?", descricao: "", categoria: c?.categoria ?? "ATAQUE",
    tipo_item: c?.tipo_item ?? "CONSUMIVEL", raridade: c?.raridade ?? "COMUM", icone: c?.icone ?? "", largura: 1, altura: 1,
    girado: false, local: "MOCHILA", x: 0, y: 0, quantidade: 1, empilha: 1, nivel: 0, valor: c?.valor ?? 4, alcance: f?.alcance ?? 1,
    area: 0, municao: null, efeito: c?.efeito ?? null, preco: 0, em_risco: false,
  });
}

export class TesteV3 {
  private proximaJogada = 1;

  constructor(private lig: LigacoesTesteV3) {}

  private get m(): Mundo { return this.lig.mundo(); }
  private eu() { return this.m.jogadores.find((j) => j.id === this.lig.eu)!; }
  private ana() { return this.m.jogadores.find((j) => j.id === this.lig.ana)!; }

  /** Arena aberta com 4 goblins em volta do herói, Ana colada (para passar) e o kit de pergaminhos. */
  arena(): void {
    const m = this.m;
    Object.assign(this.eu(), { x: ARENA.eu[0], y: ARENA.eu[1], acoes: 2, passos: 3, vida: 100, pronto: false, resultado: "EM_JOGO" });
    Object.assign(this.ana(), { x: ARENA.ana[0], y: ARENA.ana[1], vida: 70, resultado: "EM_JOGO", desconectado_desde: null });
    const chefe = m.inimigos.find((i) => i.chefe);
    if (chefe) Object.assign(chefe, { x: ARENA.chefe[0], y: ARENA.chefe[1], telegrafia: null });
    m.inimigos = m.inimigos.filter((i) => !GOBLINS.some(([id]) => id === i.id));
    for (const [id, p] of GOBLINS) m.inimigos.push(inimigo(id, 1, "Goblin", "goblin", p[0], p[1], VIDA_GOBLIN));
    m.perigos = m.perigos.filter((p) => p.efeito !== "QUEIMADURA");
    this.encherKit();
    this.lig.estado();
    this.lig.centrar();
  }

  private encherKit(): void {
    const mm = this.lig.mochila;
    for (const carta of KIT_V3) {
      if (mm.itens.some((i) => i.carta_id === carta && i.local === "MOCHILA")) continue;
      const lugar = primeiroEspaco(mm.mochila(), catalogo().cartas.get(carta) ?? { largura: 1, altura: 1 });
      if (lugar) mm.criar(carta, "MOCHILA", carta === 8 ? 2 : 1, lugar.x, lugar.y, lugar.rotacao, true);
    }
  }

  // ------------------------------------------------------------------ "servidor": lançar
  /** Ação `lancar` da mira: com padrão, calcula como o servidor; devolve false se não é da v3. */
  lancar(msg: Record<string, unknown>): boolean {
    const it = this.lig.mochila.itens.find((i) => i.id === Number(msg.item));
    if (!it) return false;
    const item = comPadrao(it);
    if (!item.padrao) return false;
    this.jogar(item, [Number(msg.x), Number(msg.y)]);
    try { this.lig.mochila.lancar(it.id); } catch { /* munição/arma: o mock decide */ }
    return true;
  }

  /** Calcula e manda a jogada (como golpes.golpear + magias.aplicar fariam) e aplica no mundo. */
  jogar(item: Item, alvo: Pos): void {
    const eu = this.eu();
    const r = simularGolpe(item, [eu.x, eu.y], alvo, this.estadoAtual(), this.lig.eu, item.alcance + 1, this.lig.mapa());
    if (!r) return;
    const base = item.valor + (item.categoria === "ATAQUE" ? 1 : 0);
    const alvos = this.aplicarAlvos(item, r, base);
    const mortes = this.mortes(alvos);
    this.aplicarMovimentos(r);
    const magia = this.magia(item, alvo, r, alvos);
    this.lig.mandar({
      tipo: "jogada", jogador: this.lig.eu, jogada_id: this.proximaJogada++, carta: item.nome, carta_id: item.carta_id,
      padrao: item.padrao, categoria: item.categoria, efeito: alvos.reduce((s, a) => s + a.efeito, 0), alvo, situacao: "EM_ANDAMENTO",
      alvos, tiles: r.tiles, movimentos: r.movimentos, area_alvos: alvos.map((a) => [a.x, a.y]), magia,
      efeito_aplicado: item.categoria === "ATAQUE" ? item.efeito : null, mortes,
    });
    eu.acoes = Math.max(0, eu.acoes - 1);
    this.lig.estado();
  }

  private estadoAtual() {
    const m = this.m;
    return { id: 1, regiao_id: m.regiao_id, regiao: "", situacao: "EM_ANDAMENTO", rodada: m.rodada, fase: m.fase, modo: "MASMORRA" as const,
      jogadores: m.jogadores, inimigos: m.inimigos, obstaculos: m.obstaculos ?? [], invocados: m.invocados ?? [] };
  }

  private aplicarAlvos(item: Item, r: Resultado, base: number): AlvoJogada[] {
    const alvos: AlvoJogada[] = [];
    for (const a of r.atingidos) {
      const valor = valorComFator(base, a.fator);
      if (a.tipo === "INIMIGO") {
        const ini = this.m.inimigos.find((i) => i.id === a.id)!;
        const dano = Math.min(ini.vida, valor);
        ini.vida -= dano;
        if (item.efeito && dano > 0 && ini.vida > 0) ini.efeitos = [{ efeito: item.efeito, rodadas: 2 }];
        alvos.push({ tipo: "INIMIGO", id: a.id, x: a.x, y: a.y, efeito: dano });
        continue;
      }
      const j = this.m.jogadores.find((x) => x.id === a.id)!;
      const ganho = item.categoria === "DEFESA" ? valor : Math.min(valor, 100 - j.vida);
      if (item.categoria === "DEFESA") j.escudo += ganho; else j.vida += ganho;
      alvos.push({ tipo: "JOGADOR", id: a.id, x: a.x, y: a.y, efeito: ganho });
    }
    return alvos;
  }

  private mortes(alvos: AlvoJogada[]): Morte[] {
    return alvos.filter((a) => a.tipo === "INIMIGO" && (this.m.inimigos.find((i) => i.id === a.id)?.vida ?? 1) <= 0)
      .map((a) => ({ inimigo_id: a.id, x: a.x, y: a.y, drops: [], ouro: 3, novos: [] }));
  }

  private aplicarMovimentos(r: Resultado): void {
    for (const mv of r.movimentos) {
      const u: Inimigo | undefined = mv.tipo === "INIMIGO" ? this.m.inimigos.find((i) => i.id === mv.id) : undefined;
      if (u && u.vida > 0) { u.x = mv.para[0]; u.y = mv.para[1]; u.vida = Math.max(1, u.vida - mv.impacto); }
    }
  }

  /** O que a mecânica da magia devolveria (contrato da onda 2) e o rastro dela no mundo. */
  private magia(item: Item, alvo: Pos, r: Resultado, alvos: AlvoJogada[]): MagiaJogada | null {
    const tipo = FICHAS_V3[item.carta_id]?.magia;
    if (!tipo) return null;
    const m = this.m;
    const eu = this.eu();
    switch (tipo) {
      case "chamas":
        m.perigos.push({ tiles: r.tiles, efeito: "QUEIMADURA", rodadas: 2 });
        return { tipo, tiles: r.tiles, rodadas: 2 };
      case "gelo": {
        const t: Pos = alvos[0] ? [alvos[0].x, alvos[0].y] : r.tiles[r.tiles.length - 1] ?? alvo;
        m.perigos.push({ tiles: [t], efeito: "LENTO", rodadas: 3 });
        return { tipo, tiles: [t], rodadas: 3 };
      }
      case "corrente": return { tipo, cadeia: alvos.map((a) => [a.x, a.y] as Pos) };
      case "chuva": return { tipo, impactos: r.tiles };
      case "muralha":
        m.obstaculos = [...(m.obstaculos ?? []), ...r.tiles.map(([x, y]) => ({ x, y, tipo: "MURALHA" as const, rodadas: 3 }))];
        return { tipo, tiles: r.tiles, rodadas: 3 };
      case "fumaca":
        m.obstaculos = [...(m.obstaculos ?? []), ...r.tiles.map(([x, y]) => ({ x, y, tipo: "FUMACA" as const, rodadas: 2 }))];
        return { tipo, tiles: r.tiles, rodadas: 2 };
      case "teleporte": {
        const de: Pos = [eu.x, eu.y];
        eu.x = alvo[0]; eu.y = alvo[1];
        return { tipo, de, para: alvo };
      }
      case "invocar": {
        const invocado = { id: ID_INVOCADO, tipo: "LOBO_ESPIRITUAL", sprite: "lobo_espiritual", x: alvo[0], y: alvo[1], vida: 12,
          vida_maxima: 12, dono: this.lig.eu, rodadas: 3 };
        m.invocados = [...(m.invocados ?? []).filter((v) => v.id !== ID_INVOCADO), invocado];
        return { tipo, invocado, rodadas: 3 };
      }
      case "manto": eu.efeitos = [...(eu.efeitos ?? []), { efeito: "INVISIVEL", rodadas: 1 }]; return { tipo, rodadas: 1 };
      case "espelho": eu.efeitos = [...(eu.efeitos ?? []), { efeito: "REFLETIR", rodadas: 2 }]; return { tipo };
      case "raizes":
        for (const a of alvos) {
          const ini = m.inimigos.find((i) => i.id === a.id);
          if (ini) ini.efeitos = [{ efeito: "PRESO", rodadas: 2 }];
        }
        return { tipo, tiles: r.tiles, rodadas: 2 };
      default: return { tipo, tiles: r.tiles };
    }
  }

  // ------------------------------------------------------------------ botões
  /** Dispara a carta no melhor alvo da arena (sem passar pela mira): golpe ou magia falsa. */
  disparar(carta_id: number): void {
    const item = itemDaFicha(carta_id);
    this.jogar(item, this.alvoPara(item));
  }

  private alvoPara(item: Item): Pos {
    const eu = this.eu();
    const o: Pos = [eu.x, eu.y];
    const vivos = this.m.inimigos.filter((i) => i.vida > 0 && !i.chefe).sort((a, b) => dist(o, [a.x, a.y]) - dist(o, [b.x, b.y]));
    switch (item.padrao) {
      case "PROPRIO": case "GIRO": return o;
      case "PONTO": return carta(item) === 57 ? [o[0], o[1] + 1] : [o[0] + 2, o[1] + 2];
      case "MURALHA": return [o[0] + 2, o[1] + 1];
      case "DOMO": return item.alcance === 0 ? o : [this.ana().x, this.ana().y];
      case "UNICO": if (carta(item) === 59) return [this.ana().x, this.ana().y]; break;
      default: break;
    }
    const perto = vivos[0];
    if (!perto) return [o[0] + 1, o[1]];
    // corpo a corpo e cone: o tile colado na direção do inimigo mais perto
    if (item.alcance <= 1 || item.padrao === "VARREDURA" || item.padrao === "CONE") {
      const d = direcao(o, [perto.x, perto.y]) ?? [1, 0];
      return [o[0] + d[0], o[1] + d[1]];
    }
    return [perto.x, perto.y];
  }

  /** Ana cai da conexão há 3 min (ou volta). */
  alternarConexaoAna(): void {
    const ana = this.ana();
    ana.desconectado_desde = ana.desconectado_desde ? null : new Date(Date.now() - 3 * 60_000).toISOString();
    ana.conectado = !ana.desconectado_desde;
    this.lig.estado();
  }

  /** Ana desiste: o saco com o loot dela fica no tile e ela some. */
  anaDesiste(): void {
    const ana = this.ana();
    this.m.chao.push({ id: 700, carta_id: 45, nome: "Rubi", icone: "rubi", raridade: "RARO", x: ana.x, y: ana.y, quantidade: 1, saco: true },
      { id: 701, carta_id: 17, nome: "Poção de Vida", icone: "pocao_de_vida", raridade: "INCOMUM", x: ana.x, y: ana.y, quantidade: 2, saco: true });
    this.lig.mandar({ tipo: "desistiu", jogador: ana.id, apelido: ana.apelido, x: ana.x, y: ana.y, itens_no_saco: 2, situacao: "EM_ANDAMENTO" });
    ana.resultado = "DESISTIU";
    this.lig.estado();
  }

  /** Eu desisto (ação `desistir` do botão Sair): mensagem para o grupo e o meu fim individual. */
  desistir(): void {
    const eu = this.eu();
    const emRisco = this.lig.mochila.itens.filter((i) => i.local === "MOCHILA" && i.em_risco).length;
    this.lig.mandar({ tipo: "desistiu", jogador: eu.id, apelido: eu.apelido, x: eu.x, y: eu.y, itens_no_saco: emRisco, situacao: "EM_ANDAMENTO" });
    eu.resultado = "DESISTIU";
    this.lig.estado();
    this.lig.mandar({ tipo: "fim", situacao: "DESISTIU", individual: true, parcial: true, jogador: eu.id, resultado: "DESISTIU",
      resumo: { situacao: "EM_ANDAMENTO", rodadas: this.m.rodada, mvp: null, jogadores: [
        { id: eu.id, apelido: "você", dano: 32, cura: 0, abates: 2, resultado: "DESISTIU", xp: 0, ouro: 6, itens_garantidos: 4, itens_perdidos: emRisco },
      ] } });
  }

  /** Ação `passar`: tira da minha pilha (a Ana "recebe"). */
  passar(msg: Record<string, unknown>): void {
    const it = this.lig.mochila.itens.find((i) => i.id === Number(msg.item));
    if (!it) { this.lig.mandar({ tipo: "erro", mensagem: "RN12: esse item não é seu" }); return; }
    const qtd = msg.quantidade === undefined ? it.quantidade : Number(msg.quantidade);
    it.quantidade -= qtd;
    if (it.quantidade <= 0) this.lig.mochila.itens = this.lig.mochila.itens.filter((i) => i !== it);
    this.eu().acoes = Math.max(0, this.eu().acoes - 1);
    this.lig.estado();
  }

  /** Vira a rodada das magias: obstáculos, perigos e invocados perdem 1 rodada; o lobo morde. */
  rodada(): void {
    const m = this.m;
    m.obstaculos = (m.obstaculos ?? []).map((o) => ({ ...o, rodadas: o.rodadas - 1 })).filter((o) => o.rodadas > 0);
    m.perigos = m.perigos.map((p) => ({ ...p, rodadas: p.rodadas - 1 })).filter((p) => p.rodadas > 0);
    m.invocados = (m.invocados ?? []).map((v) => ({ ...v, rodadas: v.rodadas - 1, x: v.x + 1 })).filter((v) => v.rodadas > 0);
    for (const j of m.jogadores) j.efeitos = (j.efeitos ?? []).filter((e) => e.efeito !== "INVISIVEL");
    m.rodada += 1;
    this.eu().acoes = 2;
    this.lig.estado();
  }
}

const dist = (a: Pos, b: Pos) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]);
const carta = (it: Item) => it.carta_id;

/** Botões da v3 para o painel da cena de teste. */
export function botoesV3(t: TesteV3): [string, () => void][] {
  const golpes: [string, number][] = [
    ["Espada: varredura", 3], ["Machado: giro", 32], ["Lança: estocada", 31], ["Martelo: cruz + empurra", 5],
    ["Arco: flecha", 23], ["Besta: perfurante", 27], ["Cajado: ricochete", 29], ["Chicote: puxa", 49], ["Tridente: cone + puxa", 53],
  ];
  const magias: [string, number][] = [
    ["Bola de Fogo (chamas)", 2], ["Lança de Gelo", 1], ["Raio (corrente)", 6], ["Chuva de Pedras", 8], ["Sopro Gélido (cone)", 9],
    ["Muralha de Pedra", 12], ["Bomba de Fumaça", 61], ["Tremor", 58], ["Teleporte", 55], ["Barreira (domo)", 13], ["Bênção", 18],
    ["Canto Revigorante", 22], ["Manto de Névoa", 15], ["Espelho", 62], ["Revelar", 60], ["Ressurgir", 59], ["Raízes", 56],
    ["Lobo Espiritual", 57], ["Poção de Força", 64], ["Óleo de Fogo", 65],
  ];
  return [
    ["v3 · Arena (goblins em volta)", () => t.arena()],
    ...golpes.map(([r, id]) => [`v3 · ${r}`, () => t.disparar(id)] as [string, () => void]),
    ...magias.map(([r, id]) => [`v3 · ${r}`, () => t.disparar(id)] as [string, () => void]),
    ["v3 · Rodada das magias", () => t.rodada()],
    ["v3 · Ana cai/volta da conexão", () => t.alternarConexaoAna()],
    ["v3 · Ana desiste", () => t.anaDesiste()],
  ];
}
