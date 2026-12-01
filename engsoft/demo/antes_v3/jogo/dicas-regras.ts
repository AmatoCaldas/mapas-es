/** Regras das dicas da partida (puras, sem DOM nem Phaser — testadas em dicas.teste.mjs).
 *  A partir do estado, do jogador e do que ele já viu, dizem QUAL dica cabe agora e ONDE ancorá-la.
 *  O balão (DOM) fica em dicas.ts. Ideia: quem nunca jogou aprende jogando, uma coisa por vez. */
import { esc } from "../html";
import type { Efeito, Estado, Inimigo, Jogador, Pos } from "../tipos";

export type IdDica =
  | "andar" | "usar_item" | "terminar_turno" | "item_chao" | "mochila_cheia" | "telegrafia" | "efeito"
  | "bau" | "escada" | "extracao" | "timer" | "chefe_vulneravel" | "pings";

/** Onde o balão aparece: sobre um tile do mapa, colado a um elemento do HUD ou no topo da tela. */
export type Ancora =
  | { tipo: "tile"; tile: Pos; lado: "cima" | "baixo"; tamanho?: number }
  | { tipo: "elemento"; seletor: string; lado: "cima" | "baixo" }
  | { tipo: "topo" };

export type Tom = "info" | "perigo" | "ouro";

export interface Dica {
  id: IdDica; titulo: string; texto: string; ancora: Ancora; tom: Tom;
  /** Quem tem prioridade maior toma o lugar de uma dica comum que está na tela (perigo primeiro). */
  prioridade: number;
}

/** Pontos da masmorra que a cena já conhece (terrenos 9 e 10 do mapa + campos do estado). */
export interface Pontos { escadas: Pos[]; extracoes: Pos[]; }

export const PRIORIDADE_URGENTE = 80;      // daqui para cima a dica interrompe a outra
export const ALERTA_TIMER_S = 10;          // igual ao relógio do HUD (pulsa em vermelho)
const PERTO = 7;                           // tiles: mais ou menos o que cabe na tela no zoom inicial

const distancia = (a: Pos, b: Pos) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]);
const mesmoTile = (a: Pos, b: Pos) => a[0] === b[0] && a[1] === b[1];

/** O mais próximo de `origem` (ou nada, se a lista estiver vazia ou tudo estiver longe). */
export function maisPerto<T>(origem: Pos, lista: T[], pos: (t: T) => Pos, limite = PERTO): T | null {
  let melhor: T | null = null;
  let menor = limite + 1;
  for (const t of lista) {
    const d = distancia(origem, pos(t));
    if (d < menor) { melhor = t; menor = d; }
  }
  return melhor;
}

const EFEITO_TEXTO: Record<Efeito, string> = {
  VENENO: "Você está <b>envenenado</b>: perde vida no começo de cada rodada.",
  QUEIMADURA: "Você está <b>queimando</b>: dano forte a cada rodada, mas passa logo.",
  LENTO: "Você está <b>lento</b>: anda menos passos por rodada.",
  CONGELADO: "Você está <b>congelado</b>: perde a vez enquanto durar.",
  ATORDOADO: "Você está <b>atordoado</b>: fica sem ações (dá para andar).",
  SANGRAMENTO: "Você está <b>sangrando</b>: perde vida a cada rodada.",
  // v3 (mecânicas na onda 2)
  PRESO: "Você está <b>preso</b> por raízes: não consegue andar, mas pode agir.",
  INVISIVEL: "Você está <b>invisível</b>: os inimigos não conseguem mirar em você.",
  ACELERADO: "Você está <b>acelerado</b>: mais uma ação e mais passos nesta rodada.",
  FORTE: "Você está <b>forte</b>: seus golpes causam mais dano.",
  REFLETIR: "Um <b>espelho</b> te protege: o próximo projétil ou magia volta para quem lançou.",
  MOLHADO: "Você está <b>molhado</b>: raios causam o dobro de dano.",
  ARMA_FOGO: "Sua arma está <b>em chamas</b>: os próximos golpes queimam.",
};

const rodadas = (n: number) => `${n} ${n === 1 ? "rodada" : "rodadas"}`;

/** O jogador local, se ainda está jogando esta partida (nem extraiu nem morreu). */
export function euEmJogo(e: Estado, eu: number): Jogador | null {
  const j = e.jogadores.find((x) => x.id === eu);
  if (!j || e.situacao !== "EM_ANDAMENTO") return null;
  if (j.resultado && j.resultado !== "EM_JOGO") return null;
  return j;
}

/** Ainda é a minha vez? Ausente posto pronto pelo servidor também joga (a 1ª ação o traz de volta). */
export function minhaVez(e: Estado, j: Jogador): boolean {
  return e.fase === "JOGADORES" && j.vida > 0 && (!j.pronto || !!j.ausente);
}

// ------------------------------------------------------------------ cada regra
/** `toque`: o toque é o ponteiro principal (celular/tablet): o texto fala de tocar, não de mouse e teclado. */
type Regra = (e: Estado, j: Jogador, vistas: ReadonlySet<IdDica>, pontos: Pontos, toque: boolean) => Dica | null;

/** Ataque telegrafado: tiles pulsando = golpe na vez dos inimigos. A dica mais importante do jogo. */
const telegrafia: Regra = (e, j) => {
  const aqui: Pos = [j.x, j.y];
  const ameacas = e.inimigos.filter((i) => i.vida > 0 && (i.telegrafia?.tiles?.length ?? 0) > 0);
  if (!ameacas.length || j.vida <= 0) return null;
  const naMira = ameacas.find((i) => i.telegrafia!.tiles.some((t) => mesmoTile(t, aqui)));
  const tiles = ameacas.flatMap((i) => i.telegrafia!.tiles);
  const alvo = naMira ? aqui : maisPerto(aqui, tiles, (t) => t);
  if (!alvo) return null;
  const dano = (naMira ?? ameacas[0]).telegrafia!.dano;
  return {
    id: "telegrafia", tom: "perigo", prioridade: 100,
    titulo: naMira ? "Saia da área!" : "Ataque marcado",
    texto: `Os tiles pulsando serão atingidos na <b>vez dos inimigos</b>${dano ? ` (−${dano} de vida)` : ""}. `
      + (naMira ? "Saia deles antes de terminar o turno — ou levante um <b>escudo</b>."
        : "Fique fora deles — e avise o grupo com um ping de <b>perigo</b>."),
    // fora da mira, o balão fica embaixo do tile marcado para não cobrir o próprio personagem
    ancora: { tipo: "tile", tile: alvo, lado: naMira ? "cima" : "baixo" },
  };
};

/** Chefe na janela vulnerável: dano ×1,5 (14_masmorra). */
const chefeVulneravel: Regra = (e) => {
  const chefe = e.inimigos.find((i: Inimigo) => (i.chefe || (i.tamanho ?? 1) > 1) && i.vida > 0 && (i.vulneravel ?? 0) > 0);
  if (!chefe) return null;
  return {
    id: "chefe_vulneravel", tom: "ouro", prioridade: 90,
    titulo: "Chefe vulnerável!",
    texto: `Depois do golpe forte ele fica exposto por ${rodadas(chefe.vulneravel!)}: todo dano vale <b>×1,5</b>. `
      + "É a hora de gastar o que tiver de melhor.",
    ancora: { tipo: "tile", tile: [chefe.x, chefe.y], lado: "cima", tamanho: chefe.tamanho ?? 2 },
  };
};

/** Primeiro efeito de estado no próprio personagem. */
const efeito: Regra = (_e, j) => {
  const ef = j.efeitos?.find((x) => EFEITO_TEXTO[x.efeito]);
  if (!ef) return null;
  return {
    id: "efeito", tom: "perigo", prioridade: 85,
    titulo: "Efeito de estado",
    texto: `${EFEITO_TEXTO[ef.efeito]} Dura ${rodadas(ef.rodadas)} — o ícone sobre a cabeça mostra. O <b>Antídoto</b> limpa tudo.`,
    ancora: { tipo: "tile", tile: [j.x, j.y], lado: "cima" },
  };
};

/** 1ª partida, passo 1: andar. */
const andar: Regra = (e, j, _v, _p, toque) => {
  if (!minhaVez(e, j) || j.passos <= 0) return null;
  return {
    id: "andar", tom: "info", prioridade: 70,
    titulo: "Bem-vindo! Comece andando",
    texto: toque
      ? "Toque num <b>tile iluminado</b> para andar até ele. Arraste o mapa com o dedo para olhar em volta; a <b>pinça</b> dá zoom."
      : "Clique num <b>tile iluminado</b> para andar até ele. Arraste o mapa para olhar em volta; a roda do mouse dá zoom.",
    ancora: { tipo: "tile", tile: [j.x, j.y], lado: "cima" },
  };
};

/** 1ª partida, passo 2: usar um item da barra. */
const usarItem: Regra = (e, j, vistas, _p, toque) => {
  if (!vistas.has("andar") || !minhaVez(e, j) || j.acoes <= 0) return null;
  return {
    id: "usar_item", tom: "info", prioridade: 68,
    titulo: "Use um item",
    texto: (toque
      ? "Toque num item da barra e depois num <b class=\"d-laranja\">alvo aceso</b> no mapa (<b class=\"d-azul\">azul</b> é o alcance). "
      : "Arraste um item da barra até o mapa: <b class=\"d-azul\">azul</b> é o alcance, <b class=\"d-laranja\">laranja</b> um alvo válido. ")
      + "Você tem <b>2 ações</b> por rodada. Armas ficam; poções e ervas somem. "
      + (toque ? "O botão <b>Mochila</b> abre a mochila." : "<kbd>Tab</kbd> abre a mochila."),
    ancora: { tipo: "elemento", seletor: "#hud-mao", lado: "cima" },
  };
};

/** 1ª partida, passo 3: terminar o turno. */
const terminarTurno: Regra = (e, j, vistas) => {
  if (!vistas.has("usar_item") || !minhaVez(e, j)) return null;
  return {
    id: "terminar_turno", tom: "info", prioridade: 66,
    titulo: "Terminou? Passe a vez",
    texto: "Aperte <b>Terminar turno</b>. Quando todo o grupo termina, os inimigos andam e atacam — e volta a ser a sua vez.",
    ancora: { tipo: "elemento", seletor: "#btn-pronto", lado: "cima" },
  };
};

const bau: Regra = (e, j, _v, _p, toque) => {
  const b = maisPerto([j.x, j.y], (e.baus ?? []).filter((x) => !x.aberto), (x) => [x.x, x.y]);
  if (!b) return null;
  return {
    id: "bau", tom: "ouro", prioridade: 60,
    titulo: "Um baú!",
    texto: (toque ? "Fique <b>ao lado</b> e toque em <b>Abrir baú</b> (ou no baú) para abrir: gasta 1 ação. "
      : "Fique <b>ao lado</b> e aperte <kbd>E</kbd> (ou clique nele) para abrir: gasta 1 ação. ")
      + "O brilho mostra a <b>raridade</b> do que tem dentro.",
    ancora: { tipo: "tile", tile: [b.x, b.y], lado: "baixo" },
  };
};

const itemChao: Regra = (e, j) => {
  const it = maisPerto([j.x, j.y], e.chao ?? [], (x) => [x.x, x.y]);
  if (!it) return null;
  return {
    id: "item_chao", tom: "ouro", prioridade: 55,
    titulo: "Loot no chão",
    texto: "<b>Pise no tile</b> para pegar. Tudo que você acha fica <b>em risco</b> <span class=\"d-risco\">!</span> até sair vivo: "
      + "cair na partida é perder o loot.",
    ancora: { tipo: "tile", tile: [it.x, it.y], lado: "baixo" },
  };
};

const escada: Regra = (e, j, _v, pontos, toque) => {
  if (e.modo !== "MASMORRA") return null;
  const p = maisPerto([j.x, j.y], pontos.escadas, (x) => x);
  if (!p) return null;
  return {
    id: "escada", tom: "info", prioridade: 52,
    titulo: "Escada para baixo",
    texto: (toque ? "Fique <b>em cima</b> dela e toque em <b>Descer</b>. " : "Fique <b>em cima</b> dela e aperte <kbd>E</kbd> para <b>descer</b>. ")
      + "O grupo de pé precisa estar a até 3 tiles da escada. "
      + "Mais fundo = baús melhores — e a volta fica mais longe.",
    ancora: { tipo: "tile", tile: p, lado: "cima" },
  };
};

const extracao: Regra = (e, j, _v, pontos, toque) => {
  if (e.modo !== "MASMORRA") return null;
  const p = maisPerto([j.x, j.y], pontos.extracoes, (x) => x);
  if (!p) return null;
  const fechada = !!e.extracao_apos_chefe && e.inimigos.some((i) => (i.chefe || (i.tamanho ?? 1) > 1) && i.vida > 0);
  return {
    id: "extracao", tom: "ouro", prioridade: 54,
    titulo: "Portal de extração",
    texto: (fechada ? "Ele <b>só abre com o chefe derrotado</b>. " : "")
      + (toque ? "Pise no portal e toque em <b>Extrair</b>: o loot da mochila fica garantido. "
        : "Pise no portal e aperte <kbd>E</kbd> para <b>extrair</b>: o loot da mochila fica garantido. ")
      + "Cada um decide sozinho — desce mais um andar ou volta agora?",
    ancora: { tipo: "tile", tile: p, lado: "cima" },
  };
};

const pings: Regra = (e, j, _v, _p, toque) => {
  if (!minhaVez(e, j) || e.rodada < 2 || e.jogadores.filter((x) => x.vida > 0).length < 2) return null;
  return {
    id: "pings", tom: "info", prioridade: 20,
    titulo: "Fale com o grupo",
    texto: (toque ? "<b>Toque longo</b> num tile" : "<kbd>Alt</kbd>+clique (ou o botão do meio) num tile")
      + " abre os <b>pings</b>: vem aqui, ataca, perigo, loot.",
    ancora: { tipo: "topo" },
  };
};

const REGRAS: Regra[] = [telegrafia, chefeVulneravel, efeito, andar, usarItem, terminarTurno, bau, extracao, itemChao, escada, pings];

/** Todas as dicas que cabem agora e ainda não foram vistas, da mais importante para a menos. */
export function dicasDoEstado(e: Estado, eu: number, vistas: ReadonlySet<IdDica>, pontos: Pontos, toque = false): Dica[] {
  const j = euEmJogo(e, eu);
  if (!j) return [];
  const lista: Dica[] = [];
  for (const regra of REGRAS) {
    const d = regra(e, j, vistas, pontos, toque);
    if (d && !vistas.has(d.id)) lista.push(d);
  }
  return lista.sort((a, b) => b.prioridade - a.prioridade);
}

/** Dica do relógio: só na minha vez, quando o tempo entra nos últimos segundos. */
export function dicaTimer(restanteS: number | null, e: Estado | null, eu: number): Dica | null {
  if (restanteS === null || restanteS <= 0 || restanteS > ALERTA_TIMER_S || !e) return null;
  const j = euEmJogo(e, eu);
  if (!j || !minhaVez(e, j)) return null;
  return {
    id: "timer", tom: "perigo", prioridade: 95,
    titulo: "Tempo acabando!",
    texto: "Quando o relógio zerar, você <b>passa a vez</b> sozinho. " + (e.modo === "PVPVE"
      ? "No Mapa do Chefe o relógio é obrigatório: no mínimo 30 s por rodada."
      : "Sem pressa? No lobby dá para escolher 60 s ou sem limite."),
    ancora: { tipo: "elemento", seletor: "#hud-timer", lado: "baixo" },
  };
}

/** Mochila cheia: o painel de organizar já abre com o item flutuando; a dica explica o quebra-cabeça. */
export function dicaMochilaCheia(nome: string, toque = false): Dica {
  return {
    id: "mochila_cheia", tom: "ouro", prioridade: 92,
    titulo: "Hora do quebra-cabeça",
    texto: `Para caber <b>${esc(nome)}</b>: arraste as peças, ${toque ? "o botão <b>Girar</b>" : "<kbd>R</kbd>"} gira, item igual <b>empilha</b>, receita <b>combina</b>. `
      + "Ou largue algo menos valioso — decidir o que levar é o jogo.",
    // embaixo da faixa vermelha do painel (mochila/partida.ts), sem cobrir o aviso nem os botões dela
    ancora: { tipo: "elemento", seletor: ".mc-sobreposto:not(.oculta) .mc-faixa-dica", lado: "baixo" },
  };
}

// ------------------------------------------------------------------ memória (localStorage)
export interface Memoria { vistas: IdDica[]; desligadas: boolean; }

export const CHAVE_MEMORIA = "mapas.dicas";
const IDS: readonly IdDica[] = [
  "andar", "usar_item", "terminar_turno", "item_chao", "mochila_cheia", "telegrafia", "efeito",
  "bau", "escada", "extracao", "timer", "chefe_vulneravel", "pings",
];

/** Lê o que foi salvo descartando lixo (o localStorage é editável pelo usuário). */
export function lerMemoria(texto: string | null): Memoria {
  let bruto: unknown = null;
  try { bruto = JSON.parse(texto ?? "null"); } catch { /* JSON quebrado: começa do zero */ }
  const obj = (bruto && typeof bruto === "object" ? bruto : {}) as Partial<Record<keyof Memoria, unknown>>;
  const vistas = Array.isArray(obj.vistas) ? obj.vistas.filter((v): v is IdDica => IDS.includes(v as IdDica)) : [];
  return { vistas: [...new Set(vistas)], desligadas: obj.desligadas === true };
}

/** localStorage pode faltar (modo privado, testes no Node): sem ele, as dicas valem só nesta sessão. */
export function carregarMemoria(): Memoria {
  try { return lerMemoria(localStorage.getItem(CHAVE_MEMORIA)); } catch { return lerMemoria(null); }
}

export function salvarMemoria(m: Memoria): void {
  try { localStorage.setItem(CHAVE_MEMORIA, JSON.stringify(m)); } catch { /* sem storage: só nesta sessão */ }
}

/** "Mostrar as dicas de novo" (Como jogar): religa e esquece o que já foi visto. */
export function reiniciarDicas(): void {
  salvarMemoria({ vistas: [], desligadas: false });
}

export const dicasDesligadas = (): boolean => carregarMemoria().desligadas;
