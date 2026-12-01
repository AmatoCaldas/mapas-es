import type { Estado, Extracao, GrupoAberto, Item, ItemChao, Jogador, PartidaAberta, Pos } from "../../tipos";

/** Regras puras do Mapa do Chefe (PvPvE) no cliente: grupos, névoa, alvo PvP, maré, extrações e
 *  sacos. Sem Phaser nem DOM, para dar para testar com node:test (testes/pvpve.teste.mjs).
 *  O servidor é o árbitro: aqui é só o que a tela precisa para mostrar e avisar antes. */

export const RAIO_VISAO = 6;              // contrato: 6 tiles de qualquer membro vivo do grupo
export const BORDA_NEVOA = 2;             // tiles de transição suave depois do raio
export const MARE_ALERTA = 5;             // últimas rodadas: alerta forte
export const MARE_SUBINDO = 10;
export const ENTRADA_ATE = 3;             // entrada aberta só nas 3 primeiras rodadas
export const MAX_POR_GRUPO = 3;
export const MAX_GRUPOS = 4;
export const MAX_JOGADORES = 12;
export const SEGUNDOS_MIN = 30;           // timer obrigatório no PvPvE
export const SEGUNDOS_PADRAO = 45;

/** Cores dos grupos 1..4 (as mesmas no anel, na etiqueta, no lobby e no marcador lateral). */
export const COR_GRUPO: Record<number, string> = { 1: "#4b9be0", 2: "#e5566f", 3: "#3fd06c", 4: "#f5a13a" };
export const NOME_COR: Record<number, string> = { 1: "azul", 2: "vermelho", 3: "verde", 4: "dourado" };
export const corGrupo = (g?: number | null): string => COR_GRUPO[g ?? 0] ?? "#aaa4c4";
export const corGrupoNum = (g?: number | null): number => Number.parseInt(corGrupo(g).slice(1), 16);

export const ehPvpve = (e?: Estado | null): boolean => e?.modo === "PVPVE";
export const emJogo = (j: Jogador): boolean => (j.resultado ?? "EM_JOGO") === "EM_JOGO";
export const vivo = (j: Jogador): boolean => j.vida > 0 && emJogo(j);
const mesmo = (a: Pos, b: Pos) => a[0] === b[0] && a[1] === b[1];
const manhattan = (a: Pos, b: Pos) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]);

/** É do meu grupo? Jogador de outro grupo sempre vem com `grupo`; sem o campo, é dos meus. */
export function doMeuGrupo(e: Estado, j: Jogador): boolean {
  return e.grupo === undefined || j.grupo === undefined || j.grupo === e.grupo;
}
export const meuGrupo = (e: Estado): Jogador[] => e.jogadores.filter((j) => doMeuGrupo(e, j));
export const rivais = (e: Estado): Jogador[] => (ehPvpve(e) ? e.jogadores.filter((j) => !doMeuGrupo(e, j) && vivo(j)) : []);

// ------------------------------------------------------------------ névoa de guerra
/** Quem enxerga pelo grupo: membros vivos que ainda estão no mapa. */
export const olhos = (e: Estado): Pos[] => meuGrupo(e).filter(vivo).map((j) => [j.x, j.y] as Pos);

/** Luz de cada tile (1 = visto, 0 = névoa cheia), com borda suave depois do raio. Mesma métrica
 *  (Manhattan) do alcance das cartas. Sem ninguém do grupo de pé, tudo fica na névoa. */
export function luzDosTiles(e: Estado, largura: number, altura: number): number[] {
  const luz = new Array<number>(largura * altura).fill(0);
  const fontes = olhos(e);
  const raio = e.visao ?? RAIO_VISAO;
  for (let y = 0; y < altura; y++) {
    for (let x = 0; x < largura; x++) {
      let d = Infinity;
      for (const o of fontes) d = Math.min(d, manhattan(o, [x, y]));
      luz[y * largura + x] = luzNaDistancia(d, raio);
    }
  }
  return luz;
}

export function luzNaDistancia(d: number, raio: number): number {
  if (d <= raio - 1) return 1;
  if (d === raio) return 0.86;                         // ainda visto, já sentindo a borda
  const fora = d - raio;                               // 1..BORDA: transição
  return fora > BORDA_NEVOA ? 0 : 0.55 * (1 - (fora - 1) / BORDA_NEVOA);
}

export function visivel(e: Estado, p: Pos): boolean {
  const raio = e.visao ?? RAIO_VISAO;
  return olhos(e).some((o) => manhattan(o, p) <= raio);
}

// ------------------------------------------------------------------ alvo PvP
export type Veredito = { tipo: "valido" | "invalido" | "neutro"; motivo: string; jogador?: Jogador };

/** Soltar o item neste tile acerta um jogador? ATAQUE só em OUTRO grupo; DEFESA/SUPORTE só no seu. */
export function vereditoAlvo(e: Estado, eu: number, item: Pick<Item, "categoria">, tile: Pos): Veredito {
  if (!ehPvpve(e)) return { tipo: "neutro", motivo: "" };
  const alvo = e.jogadores.find((j) => mesmo([j.x, j.y], tile) && vivo(j));
  if (!alvo) return { tipo: "neutro", motivo: "" };
  const aliado = doMeuGrupo(e, alvo);
  if (item.categoria === "ATAQUE") {
    if (alvo.id === eu) return { tipo: "invalido", motivo: "Você não pode se atacar", jogador: alvo };
    return aliado ? { tipo: "invalido", motivo: `${alvo.apelido} é do seu grupo: sem fogo amigo`, jogador: alvo }
      : { tipo: "valido", motivo: `Atacar ${alvo.apelido} (grupo ${NOME_COR[alvo.grupo ?? 0] ?? alvo.grupo})`, jogador: alvo };
  }
  return aliado ? { tipo: "valido", motivo: alvo.id === eu ? "Em você" : `Em ${alvo.apelido}`, jogador: alvo }
    : { tipo: "invalido", motivo: `${alvo.apelido} é de outro grupo: defesa e cura só no seu`, jogador: alvo };
}

/** Jogadores que o item pode (válidos) e não pode (inválidos) mirar, entre os tiles do alcance. */
export function alvosJogadores(e: Estado, eu: number, item: Pick<Item, "categoria">, alcance: Pos[]): { validos: Pos[]; invalidos: Pos[] } {
  const validos: Pos[] = [], invalidos: Pos[] = [];
  for (const j of e.jogadores) {
    const p: Pos = [j.x, j.y];
    if (!vivo(j) || !alcance.some((a) => mesmo(a, p))) continue;
    const v = vereditoAlvo(e, eu, item, p);
    if (v.tipo === "valido") validos.push(p);
    else if (v.tipo === "invalido" && !(item.categoria === "ATAQUE" && j.id === eu)) invalidos.push(p);
  }
  return { validos, invalidos };
}

// ------------------------------------------------------------------ maré e extrações
/** Total de rodadas da maré: do estado, ou rodada atual + o que falta. */
export function limiteMare(e: Estado): number | null {
  if (e.rodadas_limite) return e.rodadas_limite;
  if (e.rodadas_restantes === undefined || e.rodadas_restantes === null) return null;
  return Math.max(1, e.rodada - 1 + e.rodadas_restantes);
}

export type NivelMare = "calma" | "subindo" | "alerta" | "fim";
export function nivelMare(restantes: number): NivelMare {
  if (restantes <= 0) return "fim";
  if (restantes <= MARE_ALERTA) return "alerta";
  return restantes <= MARE_SUBINDO ? "subindo" : "calma";
}

/** Extrações nos dois formatos: `[x, y]` da masmorra (aberta) ou `{x, y, aberta}` do PvPvE. */
export function normalizarExtracoes(e?: Estado | null): Extracao[] {
  return (e?.extracoes ?? []).map((p) => (Array.isArray(p) ? { x: p[0], y: p[1], aberta: true } : { ...p }));
}

/** Rodada em que uma extração fechada abre: a do servidor, ou a metade da maré. */
export function rodadaQueAbre(ex: Extracao, e: Estado): number | null {
  if (ex.aberta) return null;
  if (ex.abre_rodada) return ex.abre_rodada;
  const limite = limiteMare(e);
  return limite ? Math.ceil(limite / 2) : null;
}

/** Extrações que abriram entre um estado e o outro (para o aviso). */
export function recemAbertas(antes: Estado | undefined, agora: Estado): Extracao[] {
  if (!antes) return [];
  const fechadas = normalizarExtracoes(antes).filter((x) => !x.aberta);
  return normalizarExtracoes(agora).filter((x) => x.aberta && fechadas.some((f) => f.x === x.x && f.y === x.y));
}

/** Saída aberta mais perto de um ponto (distância Manhattan, que é o que os passos gastam sem obstáculo). */
export function saidaMaisPerto(e: Estado, de: Pos): { ex: Extracao; dist: number } | null {
  let melhor: { ex: Extracao; dist: number } | null = null;
  for (const ex of normalizarExtracoes(e)) {
    if (!ex.aberta) continue;
    const dist = manhattan(de, [ex.x, ex.y]);
    if (!melhor || dist < melhor.dist) melhor = { ex, dist };
  }
  return melhor;
}

/** Seta de direção na TELA (a grade é isométrica: +x vai para baixo-direita, +y para baixo-esquerda). */
export function setaNaTela(de: Pos, para: Pos): string {
  const dx = para[0] - de[0], dy = para[1] - de[1];
  const sx = dx - dy, sy = dx + dy;                       // projeção iso (sem escala)
  if (sx === 0 && sy === 0) return "●";
  const ang = Math.atan2(sy, sx * 2);                     // losango 2:1
  const setas = ["→", "↘", "↓", "↙", "←", "↖", "↑", "↗"];
  return setas[(Math.round(ang / (Math.PI / 4)) + 8) % 8];
}

// ------------------------------------------------------------------ sacos de quem caiu
/** Lembra onde cada jogador caiu (a última posição viva) para desenhar o saco onde ficou o loot,
 *  mesmo que o servidor tire a pessoa do mapa depois. O saco some quando o chão do tile esvazia. */
export class RastroSacos {
  private ultimaViva = new Map<number, Pos>();
  private quedas = new Map<number, Pos>();

  observar(e: Estado): void {
    for (const j of e.jogadores) {
      if (vivo(j)) { this.ultimaViva.set(j.id, [j.x, j.y]); this.quedas.delete(j.id); continue; }
      const caiu = j.vida <= 0 || j.resultado === "MORREU";
      const onde = this.ultimaViva.get(j.id);
      if (caiu && onde && !this.quedas.has(j.id)) this.quedas.set(j.id, onde);
    }
  }

  /** Tiles com saco: quem caiu e ainda tem itens no chão do tile, itens marcados `saco`, e caídos à vista. */
  tiles(e: Estado): Pos[] {
    const chao = e.chao ?? [];
    const comItens = (p: Pos) => chao.some((c) => c.x === p[0] && c.y === p[1]);
    const lista: Pos[] = [];
    const add = (p: Pos) => { if (!lista.some((q) => mesmo(q, p))) lista.push(p); };
    for (const p of this.quedas.values()) if (comItens(p)) add(p);
    for (const c of chao) if (c.saco) add([c.x, c.y]);
    for (const j of e.jogadores) if (j.vida <= 0 && emJogo(j)) add([j.x, j.y]);      // caído ainda no mapa
    return lista;
  }

  limpar(): void { this.ultimaViva.clear(); this.quedas.clear(); }
}

/** Rivais que estavam de pé à vista e agora caíram: vêm caídos/MORREU, ou somem do estado deixando
 *  itens novos no chão do tile (o saco). Quem só saiu da visão não conta. */
export function rivaisCaidos(antes: Estado | undefined, agora: Estado): Jogador[] {
  if (!antes || !ehPvpve(agora)) return [];
  const chaoAntes = antes.chao ?? [], chaoAgora = agora.chao ?? [];
  return rivais(antes).filter((a) => {
    const j = agora.jogadores.find((x) => x.id === a.id);
    if (j) return !vivo(j) && j.resultado !== "EXTRAIU";
    const p: Pos = [a.x, a.y];
    return itensNoTile(chaoAgora, p).length > itensNoTile(chaoAntes, p).length;
  });
}

export const itensNoTile =(chao: ItemChao[], p: Pos) => chao.filter((c) => c.x === p[0] && c.y === p[1]);

// ------------------------------------------------------------------ lobby
export interface InfoSessao {
  grupos: GrupoAberto[]; total: number; vagasTotal: number; entradaAte: number; faltam: number;
  podeNovoGrupo: boolean; aberta: boolean;
}

/** Grupo escolhido ao entrar: um existente (1..4) ou "novo" (o servidor sorteia a borda mais longe). */
export type EscolhaGrupo = number | "novo";

/** Corpo do POST /api/partidas/{id}/entrar: `grupo` é o número de um grupo com vaga ou "novo" (main.Entrada).
 *  Campo com outro nome (ex.: `novo_grupo`) é descartado pelo servidor e o jogador cai no 1º grupo com vaga. */
export function corpoEntrada(classe_id: number, grupo: EscolhaGrupo): { classe_id: number; grupo: EscolhaGrupo } {
  return { classe_id, grupo };
}

/** Sessão PvPvE do lobby: grupos com vaga, quantas rodadas faltam para fechar a entrada.
 *  Contrato (pvpve.sessoes_abertas): `p.jogadores` = quantos já entraram, `p.vagas` = vagas LIVRES na
 *  sessão, `grupos[].jogadores` = lista de quem está, `grupos[].vagas` = vagas LIVRES no grupo. */
export function infoSessao(p: PartidaAberta): InfoSessao {
  const grupos = [...(p.grupos ?? [])].sort((a, b) => a.grupo - b.grupo);
  const total = grupos.length ? grupos.reduce((t, g) => t + membrosDoGrupo(g), 0) : p.jogadores;
  const entradaAte = p.entrada_ate ?? ENTRADA_ATE;
  const faltam = Math.max(0, entradaAte - p.rodada + 1);           // rodadas em que ainda dá para entrar (com a atual)
  const vagasTotal = typeof p.vagas === "number" ? Math.min(MAX_JOGADORES, total + Math.max(0, p.vagas)) : MAX_JOGADORES;
  const aberta = faltam > 0 && total < vagasTotal;
  const cabeGrupo = p.grupo_novo ?? grupos.length < MAX_GRUPOS;
  return { grupos, total, vagasTotal, entradaAte, faltam, aberta, podeNovoGrupo: aberta && cabeGrupo };
}

/** Quantos já estão no grupo (o servidor manda a lista de membros). */
export const membrosDoGrupo = (g: GrupoAberto): number => (Array.isArray(g.jogadores) ? g.jogadores.length : 0);

/** Vagas livres no grupo (o servidor já manda livres; sem o campo, a capacidade menos quem está). */
export const vagasDoGrupo = (g: GrupoAberto): number =>
  Math.max(0, typeof g.vagas === "number" ? g.vagas : MAX_POR_GRUPO - membrosDoGrupo(g));

/** Tamanho do grupo (bolinhas no lobby): quem está + quem ainda cabe. */
export const capacidadeDoGrupo = (g: GrupoAberto): number => membrosDoGrupo(g) + vagasDoGrupo(g);
