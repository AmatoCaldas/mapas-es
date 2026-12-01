import type { Categoria, Classe, Estado, Inimigo, Item, Jogador, Mochila, Pos } from "../tipos";
import { FICHAS_V3, FRASE_MAGIA, SEM_ALVO } from "./catalogo-v3";
import { valorComFator, type Resultado } from "./padroes";
import { simularGolpe } from "./previa-golpe";

/** Prévia de uma carta (arma, poção, pergaminho) num tile: quais tiles ela pega, quem é atingido,
 *  quanto de dano/cura/escudo entra (com o fator do ricochete e o impacto do empurrão), para onde
 *  cada um é empurrado ou puxado e, se não pode, o motivo. Puro (sem Phaser nem DOM), testado em
 *  previa.teste.mjs. Carta com padrão (v3): a geometria vem do padroes.ts, espelho do servidor
 *  (previa-golpe.ts monta o mapa como golpes.py). Sem padrão: o losango de `area` da v2. Os números
 *  espelham o banco (21_golpes.sql: base × fator, escudo, TANQUE, chefe, PvP ×2); o servidor decide. */

export type TipoAlvo = "INIMIGO" | "JOGADOR";

export interface AtingidoPrevia {
  tipo: TipoAlvo; id: number; nome: string; x: number; y: number;
  /** Tiles que a unidade ocupa (chefe 2×2 ocupa 4). */
  corpo: Pos[];
  /** Dano que entra na vida (ataque), cura que entra (suporte) ou escudo ganho (defesa). */
  valor: number;
  derruba: boolean;
  /** Rótulo curto sobre a cabeça: "−6", "derruba!", "+12", "🛡+5", "imune", "−4 ·60%", "−6 +2💥". */
  texto: string;
  /** Fator do golpe (1 = cheio; ricochete 0,6 / 0,4; flanco da adaga 1,5). */
  fator: number;
  /** Dano extra de bater em algo ao ser empurrado/puxado (+2). */
  impacto: number;
}

/** Empurrão/puxão previsto (a cena desenha a seta de `de` até `para`). */
export interface MovimentoPrevia { tipo: TipoAlvo; id: number; de: Pos; para: Pos; impacto: number; puxao: boolean; }

export interface Previa {
  ok: boolean;
  /** Por que não pode (fora do alcance, sem munição, sem alvo…); null quando pode. */
  motivo: string | null;
  categoria: Categoria;
  origem: Pos; alvo: Pos;
  alcance: number; distancia: number;
  /** Tiles que o golpe/magia pega (desenhados na retícula). */
  tiles: Pos[];
  atingidos: AtingidoPrevia[];
  movimentos: MovimentoPrevia[];
  /** Onde o golpe parou sem acertar (pedra, aliado no caminho); a cena marca com um ✕. */
  bloqueio: Pos | null;
  /** Projétil/estocada: a linha do herói até onde o golpe chega (para desenhar a trajetória). */
  linha: boolean;
  /** Uma linha para o rótulo da mira: "−6 em Goblin", "derruba Goblin!", "+12 em Ana". */
  resumo: string;
}

export interface ContextoPrevia {
  eu: number;
  classes: Classe[];
  /** Mochila de quem usa: munição disponível (sem ela, a prévia não acusa "sem munição"). */
  mochila?: Mochila | null;
  /** Terreno do mapa (terreno_id por linha): pedra/parede seguram projétil. Sem ele, mapa aberto. */
  mapa?: number[][] | null;
}

const MULT_PVP = 2;                 // 12_itens.sql: c_mult_pvp
const MULT_VULNERAVEL = 1.5;        // 14_masmorra.sql: chefes.MULT_DANO_VULNERAVEL
const BONUS_FORTE = 3;              // Poção de Força: FORTE = +3 de dano (seção 5 do contrato v3)
const NOME_MUNICAO: Record<string, string> = { FLECHA: "flecha", VIROTE: "virote", MANA: "mana" };
const PADROES_LINHA = new Set(["PROJETIL", "PERFURANTE", "RICOCHETE", "ESTOCADA"]);
const PADROES_SEM_ALVO = new Set(["PONTO", "MURALHA"]);
const VIDA_RESSURGIR_PCT = 30;      // magias_suporte.VIDA_RESSURGIR_PCT (padrao_params.vida_pct)
/** Rótulo de quem recebe uma magia de suporte que não cura (espelho, poções, óleo, fumaça). */
const ROTULO_BUFF = "✦";

const manhattan = (a: Pos, b: Pos) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]);
const tiles = (n: number) => `${n} tile${n === 1 ? "" : "s"}`;
const mesmo = (a: Pos, b: Pos) => a[0] === b[0] && a[1] === b[1];

/** Bônus de classe na categoria da carta (RN18): efeito e alcance. */
export function bonusClasse(item: Pick<Item, "categoria">, classe: Classe | undefined): { efeito: number; alcance: number } {
  if (!classe || classe.categoria_bonus !== item.categoria) return { efeito: 0, alcance: 0 };
  return { efeito: classe.bonus_efeito, alcance: classe.bonus_alcance };
}

/** Alcance real: o da carta + o bônus da classe (+ Pedra do Caçador em projétil/perfurante). */
export function alcanceReal(item: Item, classe: Classe | undefined, eu?: Jogador): number {
  const amuleto = item.padrao === "PROJETIL" || item.padrao === "PERFURANTE" ? eu?.bonus?.alcance ?? 0 : 0;
  return item.alcance + bonusClasse(item, classe).alcance + amuleto;
}

/** Munição que o servidor escolhe (a de menor dano, depois a menor pilha) — RN21. */
export function municaoEscolhida(item: Item, mochila: Mochila | null | undefined): Item | null {
  if (!item.municao || !mochila) return null;
  const da = mochila.itens.filter((i) => i.tipo_item === "MUNICAO" && i.municao === item.municao && i.quantidade > 0);
  da.sort((a, b) => a.valor - b.valor || a.quantidade - b.quantidade || a.id - b.id);
  return da[0] ?? null;
}

/** Suporte que não cura (Espelho, poções de buff, Óleo, Fumaça, Revelar…): o servidor zera a base
 *  (24_magias_suporte.sql, fn_jogada_buffs: nem o Clérigo nem o Amuleto do Curandeiro somam). */
export const semCura = (item: Pick<Item, "categoria" | "valor">): boolean => item.categoria === "SUPORTE" && item.valor <= 0;

/** Valor do golpe/cura/escudo antes de quem recebe: carta + nível + classe + munição
 *  (+3 com FORTE no ataque, + Amuleto do Curandeiro na cura). Suporte sem cura: 0. */
export function valorBase(item: Item, classe: Classe | undefined, mochila?: Mochila | null, eu?: Jogador): number {
  if (semCura(item)) return 0;
  const forte = item.categoria === "ATAQUE" && eu?.efeitos?.some((e) => e.efeito === "FORTE") ? BONUS_FORTE : 0;
  const cura = item.categoria === "SUPORTE" ? eu?.bonus?.cura ?? 0 : 0;
  return item.valor + (item.nivel ?? 0) + bonusClasse(item, classe).efeito + (municaoEscolhida(item, mochila)?.valor ?? 0)
    + forte + cura;
}

/** Tiles que a carta SEM padrão pega com o alvo em `alvo` (v2: o tile, ou o losango de raio `area`). */
export function tilesAfetados(item: Pick<Item, "area">, _origem: Pos, alvo: Pos): Pos[] {
  const r = Math.max(0, item.area ?? 0);
  const lista: Pos[] = [];
  for (let dy = -r; dy <= r; dy++) {
    for (let dx = -r; dx <= r; dx++) {
      if (Math.abs(dx) + Math.abs(dy) <= r) lista.push([alvo[0] + dx, alvo[1] + dy]);
    }
  }
  return lista;
}

/** Tiles do corpo de um inimigo (chefe 2×2 ancorado no canto superior esquerdo). */
export function corpo(i: Pick<Inimigo, "x" | "y" | "tamanho">): Pos[] {
  if ((i.tamanho ?? 1) <= 1) return [[i.x, i.y]];
  return [[i.x, i.y], [i.x + 1, i.y], [i.x, i.y + 1], [i.x + 1, i.y + 1]];
}

const emJogo = (j: Jogador) => (j.resultado ?? "EM_JOGO") === "EM_JOGO";
const noMapa = (j: Jogador) => j.resultado !== "EXTRAIU" && j.resultado !== "DESISTIU" && j.resultado !== "ABANDONOU";
const doGrupo = (e: Estado, j: Jogador, eu: Jogador | undefined) =>
  (eu?.grupo ?? e.grupo) === undefined || j.grupo === undefined || j.grupo === (eu?.grupo ?? e.grupo);
const vidaMax = (j: Jogador) => Math.max(j.vida, j.vida_max ?? 100);

/** Dano que entra num inimigo (mesma ordem dos gatilhos: limite da vida, TANQUE, escudo, chefe). */
export function danoNoInimigo(base: number, ini: Inimigo, origem: Pos): number {
  if (ini.enterrado) return 0;                                   // debaixo da areia nada o alcança
  let d = Math.min(base, ini.vida);
  const f = ini.frente;
  if (ini.arquetipo === "TANQUE" && f && (origem[0] - ini.x) * f[0] + (origem[1] - ini.y) * f[1] > 0) {
    d -= Math.floor(d / 2);                                      // escudo frontal: metade, a favor do jogador
  }
  d -= Math.min(ini.escudo ?? 0, d);
  if ((ini.vulneravel ?? 0) > 0) d = Math.ceil(d * MULT_VULNERAVEL);
  return Math.max(0, Math.min(d, ini.vida));
}

/** Dano que entra num jogador de outro grupo (PvP ×2, o escudo absorve antes da vida). */
export function danoNoJogador(base: number, j: Jogador): number {
  return Math.max(0, Math.min(j.vida, base * MULT_PVP - (j.escudo ?? 0)));
}

function rotuloAtaque(valor: number, derruba: boolean, imune: boolean): string {
  if (derruba) return "derruba!";
  if (imune) return "imune";
  return valor > 0 ? `−${valor}` : "bloqueia";
}

/** "−4 ·60%" no ricochete, "−6 +2💥" quando o empurrão bate em algo. */
function detalhar(texto: string, fator: number, impacto: number): string {
  let t = texto;
  if (Math.abs(fator - 1) > 0.001 && t.startsWith("−")) t += ` ·${Math.round(fator * 100)}%`;
  if (impacto > 0 && t !== "derruba!") t += ` +${impacto}💥`;
  return t;
}

function ajuda(item: Item, ctx: ContextoPrevia, j: Jogador, valor: number, fator = 1): AtingidoPrevia {
  const buff = semCura(item);
  const v = buff ? 0 : item.categoria === "DEFESA" ? valor : Math.min(valor, Math.max(0, vidaMax(j) - j.vida));
  const texto = buff ? ROTULO_BUFF : item.categoria === "DEFESA" ? `🛡+${v}` : v > 0 ? `+${v}` : "vida cheia";
  return { tipo: "JOGADOR", id: j.id, nome: j.id === ctx.eu ? "você" : j.apelido, x: j.x, y: j.y, corpo: [[j.x, j.y]],
    valor: v, derruba: false, texto, fator, impacto: 0 };
}

/** Ressurgir: o caído volta com 30% da vida máxima (magias_suporte.ressurgir). */
function levantar(item: Item, j: Jogador): AtingidoPrevia {
  const pct = Number(item.padrao_params?.vida_pct ?? VIDA_RESSURGIR_PCT) || VIDA_RESSURGIR_PCT;
  const v = Math.max(1, Math.ceil((vidaMax(j) * pct) / 100));
  return { tipo: "JOGADOR", id: j.id, nome: j.apelido, x: j.x, y: j.y, corpo: [[j.x, j.y]], valor: v, derruba: false,
    texto: `+${v} (${pct}%)`, fator: 1, impacto: 0 };
}

const magiaDe = (item: Item): string | undefined => FICHAS_V3[item.carta_id]?.magia;

function golpeEmInimigo(ini: Inimigo, base: number, origem: Pos, fator: number, impacto: number): AtingidoPrevia {
  const valor = danoNoInimigo(base, ini, origem);
  const derruba = valor >= ini.vida;
  const extra = derruba ? 0 : Math.min(impacto, ini.vida - valor);
  return { tipo: "INIMIGO", id: ini.id, nome: ini.nome, x: ini.x, y: ini.y, corpo: corpo(ini), valor: valor + extra, derruba,
    texto: detalhar(rotuloAtaque(valor, derruba, !!ini.enterrado), fator, extra), fator, impacto: extra };
}

function golpeEmJogador(j: Jogador, base: number, fator: number, impacto: number): AtingidoPrevia {
  const valor = danoNoJogador(base, j);
  const derruba = valor >= j.vida;
  const extra = derruba ? 0 : Math.min(impacto, j.vida - valor);
  return { tipo: "JOGADOR", id: j.id, nome: j.apelido, x: j.x, y: j.y, corpo: [[j.x, j.y]], valor: valor + extra, derruba,
    texto: detalhar(rotuloAtaque(valor, derruba, false), fator, extra), fator, impacto: extra };
}

// ------------------------------------------------------------------ v2: área em losango (carta sem padrão)
function atingidosAtaqueV2(e: Estado, ctx: ContextoPrevia, base: number, origem: Pos, area: Pos[]): AtingidoPrevia[] {
  const naArea = (ps: Pos[]) => ps.some((p) => area.some((a) => mesmo(a, p)));
  const lista: AtingidoPrevia[] = [];
  for (const ini of e.inimigos) {
    if (ini.vida > 0 && naArea(corpo(ini))) lista.push(golpeEmInimigo(ini, base, origem, 1, 0));
  }
  if (e.modo === "PVPVE") {
    const eu = e.jogadores.find((j) => j.id === ctx.eu);
    for (const j of e.jogadores) {
      if (j.vida <= 0 || !emJogo(j) || doGrupo(e, j, eu) || !naArea([[j.x, j.y]])) continue;
      lista.push(golpeEmJogador(j, base, 1, 0));
    }
  }
  return lista;
}

function atingidosAjudaV2(e: Estado, ctx: ContextoPrevia, item: Item, base: number, area: Pos[]): AtingidoPrevia[] {
  const eu = e.jogadores.find((j) => j.id === ctx.eu);
  const pvp = e.modo === "PVPVE";
  return e.jogadores
    .filter((j) => noMapa(j) && area.some((a) => mesmo(a, [j.x, j.y])) && (!pvp || (emJogo(j) && doGrupo(e, j, eu))))
    .map((j) => ajuda(item, ctx, j, base));
}

// ------------------------------------------------------------------ v3: padrão (padroes.ts)
interface Golpeado { atingidos: AtingidoPrevia[]; movimentos: MovimentoPrevia[]; }

/** Atingidos e empurrões do padrão. Quem cai no golpe não anda (o servidor recalcula o empurrão
 *  depois do dano), então o movimento dele sai da prévia. */
function doPadrao(r: Resultado, e: Estado, ctx: ContextoPrevia, item: Item, base: number, origem: Pos): Golpeado {
  const puxao = (item.padrao_params?.puxa ?? 0) > 0;
  const impactoDe = (tipo: string, id: number) => r.movimentos.find((m) => m.tipo === tipo && m.id === id)?.impacto ?? 0;
  const atingidos: AtingidoPrevia[] = [];
  for (const a of r.atingidos) {
    const valor = valorComFator(base, a.fator);
    if (a.tipo === "INIMIGO") {
      const ini = e.inimigos.find((i) => i.id === a.id);
      if (ini) atingidos.push(golpeEmInimigo(ini, valor, origem, a.fator, impactoDe(a.tipo, a.id)));
      continue;
    }
    const j = e.jogadores.find((x) => x.id === a.id);
    if (!j) continue;
    if (magiaDe(item) === "ressurgir") { if (j.vida <= 0) atingidos.push(levantar(item, j)); continue; }
    atingidos.push(item.categoria === "ATAQUE" ? golpeEmJogador(j, valor, a.fator, impactoDe(a.tipo, a.id))
      : ajuda(item, ctx, j, valor, a.fator));
  }
  const caem = new Set(atingidos.filter((a) => a.derruba).map((a) => `${a.tipo}:${a.id}`));
  const movimentos = r.movimentos.filter((m) => !caem.has(`${m.tipo}:${m.id}`))
    .map((m) => ({ tipo: m.tipo, id: m.id, de: m.de, para: m.para, impacto: m.impacto, puxao }));
  return { atingidos, movimentos };
}

/** Sem ninguém atingido: o motivo que o jogador entende (o servidor recusaria com RN13/RN40/RN41). */
function motivoSemAlvo(e: Estado, ctx: ContextoPrevia, item: Item, area: Pos[]): string {
  const naArea = (j: Jogador) => j.vida > 0 && emJogo(j) && area.some((a) => mesmo(a, [j.x, j.y]));
  const eu = e.jogadores.find((j) => j.id === ctx.eu);
  const amplo = item.area > 0 || (!!item.padrao && item.padrao !== "UNICO");
  if (e.modo === "PVPVE") {
    if (item.categoria === "ATAQUE" && e.jogadores.some((j) => j.id !== ctx.eu && naArea(j) && doGrupo(e, j, eu))) {
      return "é do seu grupo: sem fogo amigo";
    }
    if (item.categoria !== "ATAQUE" && e.jogadores.some((j) => naArea(j) && !doGrupo(e, j, eu))) return "é de outro grupo: só no seu";
  }
  if (item.categoria === "ATAQUE") return amplo ? "nenhum inimigo no golpe" : "sem alvo: nenhum inimigo aqui";
  return amplo ? "nenhum aliado na área" : "sem alvo: nenhum aliado aqui";
}

/** O golpe parou antes de acertar: aliado na frente ou pedra/parede/muralha. */
function motivoBloqueio(e: Estado, bloqueio: Pos): string {
  const alguem = e.jogadores.some((j) => mesmo([j.x, j.y], bloqueio) && emJogo(j));
  return alguem ? "tem um aliado na linha de tiro" : "atrás da parede: o golpe para ali";
}

function frase(item: Item): string {
  const magia = FICHAS_V3[item.carta_id]?.magia;
  return magia ? FRASE_MAGIA[magia] ?? "" : "";
}

/** " · empurra 2", " · puxa" (só quem sai do lugar) e " · 💥 bate" quando alguém só bate em algo. */
function textoMovimentos(movimentos: MovimentoPrevia[]): string {
  const andam = movimentos.filter((m) => !mesmo(m.de, m.para));
  const batem = movimentos.some((m) => mesmo(m.de, m.para) && m.impacto > 0);
  const mexe = andam.length ? ` · ${andam[0].puxao ? "puxa" : "empurra"}${andam.length > 1 ? ` ${andam.length}` : ""}` : "";
  return `${mexe}${batem ? " · 💥 bate" : ""}`;
}

function resumir(item: Item, atingidos: AtingidoPrevia[], movimentos: MovimentoPrevia[]): string {
  const extra = frase(item);
  if (!atingidos.length) return extra;
  const comExtra = extra ? ` · ${extra}` : "";
  if (atingidos.every((a) => a.texto === ROTULO_BUFF)) {        // suporte sem cura: só o que a magia faz
    const quem = atingidos.length === 1 ? atingidos[0].nome : `${atingidos.length} aliados`;
    return `${quem}: ${extra || "efeito da magia"}`;
  }
  const efeito = item.efeito && item.categoria === "ATAQUE" ? ` + ${item.efeito.toLowerCase()}` : "";
  const fim = `${efeito}${textoMovimentos(movimentos)}${comExtra}`;
  const sinal = item.categoria === "ATAQUE" ? "−" : item.categoria === "DEFESA" ? "🛡+" : "+";
  if (atingidos.length === 1) {
    const a = atingidos[0];
    if (a.derruba) return `derruba ${a.nome}!${comExtra}`;
    if (a.texto === "imune" || a.texto === "bloqueia" || a.texto === "vida cheia") return `${a.nome}: ${a.texto}${comExtra}`;
    return `${sinal}${a.valor} em ${a.nome}${fim}`;                // a.valor já tem o impacto do empurrão
  }
  const total = atingidos.reduce((s, a) => s + a.valor, 0);
  const caem = atingidos.filter((a) => a.derruba).length;
  return `${atingidos.length} alvos · ${sinal}${total}${caem ? ` · derruba ${caem}` : ""}${fim}`;
}

/** Prévia da carta `item` usada por quem está em `origem` mirando `alvo`. */
export function calcularPrevia(item: Item, origem: Pos, alvo: Pos, estado: Estado, ctx: ContextoPrevia): Previa {
  const eu = estado.jogadores.find((j) => j.id === ctx.eu);
  const classe = ctx.classes.find((c) => c.id === eu?.classe_id);
  const alcance = alcanceReal(item, classe, eu);
  const distancia = manhattan(origem, alvo);
  const r = simularGolpe(item, origem, alvo, estado, ctx.eu, alcance, ctx.mapa);
  const area = r ? r.tiles : tilesAfetados(item, origem, alvo);
  const base: Previa = { ok: false, motivo: null, categoria: item.categoria, origem, alvo, alcance, distancia, tiles: area,
    atingidos: [], movimentos: [], bloqueio: r?.bloqueio ?? null, linha: !!item.padrao && PADROES_LINHA.has(item.padrao), resumo: "" };
  const recusa = (motivo: string): Previa => ({ ...base, motivo, resumo: motivo });

  if (item.tipo_item === "TESOURO" || item.tipo_item === "MATERIAL" || item.tipo_item === "AMULETO") return recusa("não se usa: só se vende");
  if (item.tipo_item === "MUNICAO") return recusa(`é munição: dispare com uma arma de ${NOME_MUNICAO[item.municao ?? ""] ?? "tiro"}`);
  if (item.municao && ctx.mochila && !municaoEscolhida(item, ctx.mochila)) {
    return recusa(`sem ${NOME_MUNICAO[item.municao] ?? item.municao.toLowerCase()}`);
  }
  if (distancia > alcance) {
    return recusa(alcance <= 0 ? "só no seu próprio tile" : `fora do alcance (a ${tiles(distancia)}; alcança ${alcance})`);
  }
  const valor = valorBase(item, classe, ctx.mochila, eu);
  const g: Golpeado = r ? doPadrao(r, estado, ctx, item, valor, origem)
    : { atingidos: item.categoria === "ATAQUE" ? atingidosAtaqueV2(estado, ctx, valor, origem, area)
      : atingidosAjudaV2(estado, ctx, item, valor, area), movimentos: [] };
  if (!g.atingidos.length) {
    if (magiaDe(item) === "ressurgir" && r?.atingidos.some((a) => a.tipo === "JOGADOR")) return recusa("Ressurgir só levanta aliado caído");
    const semAlvo = SEM_ALVO.has(item.carta_id) || (!!item.padrao && PADROES_SEM_ALVO.has(item.padrao));
    if (item.padrao === "PONTO" && r?.bloqueio) return recusa("precisa de um tile livre");
    if (semAlvo && area.length) return { ...base, ok: true, resumo: frase(item) || "lança aqui" };
    if (r?.bloqueio) return recusa(motivoBloqueio(estado, r.bloqueio));
    return recusa(motivoSemAlvo(estado, ctx, item, area));
  }
  return { ...base, ok: true, atingidos: g.atingidos, movimentos: g.movimentos, resumo: resumir(item, g.atingidos, g.movimentos) };
}

/** Ímã: se o tile mirado não serve, o alvo válido mais perto dele (até `raio` tiles) — o dedo e o
 *  mouse não precisam acertar o tile exato. Empate: o de unidade no próprio tile, depois o mais perto
 *  do herói. Sem nenhum perto, devolve a prévia do próprio tile (com o motivo). */
export function imantar(item: Item, origem: Pos, mirado: Pos, estado: Estado, ctx: ContextoPrevia, raio = 1): Previa {
  const aqui = calcularPrevia(item, origem, mirado, estado, ctx);
  if (aqui.ok) return aqui;
  const candidatos: Pos[] = [];
  for (let dy = -raio; dy <= raio; dy++) {
    for (let dx = -raio; dx <= raio; dx++) {
      const d = Math.abs(dx) + Math.abs(dy);
      if (d > 0 && d <= raio) candidatos.push([mirado[0] + dx, mirado[1] + dy]);
    }
  }
  const temUnidade = (p: Pos) => estado.inimigos.some((i) => i.vida > 0 && corpo(i).some((c) => mesmo(c, p)))
    || estado.jogadores.some((j) => j.x === p[0] && j.y === p[1]);
  candidatos.sort((a, b) => manhattan(a, mirado) - manhattan(b, mirado)
    || Number(temUnidade(b)) - Number(temUnidade(a)) || manhattan(a, origem) - manhattan(b, origem));
  for (const p of candidatos) {
    const pv = calcularPrevia(item, origem, p, estado, ctx);
    if (pv.ok && (pv.atingidos.length || !semAlvoLivre(item))) return pv;
  }
  return aqui;
}

/** Magia que vale em qualquer tile (muralha, teleporte): o ímã não "gruda" nela. */
const semAlvoLivre = (item: Item): boolean => SEM_ALVO.has(item.carta_id) || (!!item.padrao && PADROES_SEM_ALVO.has(item.padrao));

/** Tiles do alcance em que a carta acerta alguém (os que acendem no modo tocar). Magia sem alvo
 *  (muralha, teleporte): todos os tiles em que ela pode ser lançada. */
export function alvosValidos(item: Item, origem: Pos, estado: Estado, ctx: ContextoPrevia, dentro: (p: Pos) => boolean): Pos[] {
  const eu = estado.jogadores.find((j) => j.id === ctx.eu);
  const alcance = alcanceReal(item, ctx.classes.find((c) => c.id === eu?.classe_id), eu);
  const livre = semAlvoLivre(item);
  const lista: Pos[] = [];
  for (let y = origem[1] - alcance; y <= origem[1] + alcance; y++) {
    for (let x = origem[0] - alcance; x <= origem[0] + alcance; x++) {
      const p: Pos = [x, y];
      if (!dentro(p) || manhattan(p, origem) > alcance) continue;
      const pv = calcularPrevia(item, origem, p, estado, ctx);
      if (!pv.ok) continue;
      if (pv.atingidos.some((a) => a.corpo.some((c) => c[0] === x && c[1] === y)) || (livre && !pv.atingidos.length)) lista.push(p);
    }
  }
  return lista;
}
