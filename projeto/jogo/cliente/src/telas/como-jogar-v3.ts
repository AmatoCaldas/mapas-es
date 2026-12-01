/** Páginas da v3 no Como jogar: golpes com formato, magias, mochila de formas (com peças de verdade,
 *  desenhadas por mochila/visual.ts), sair e voltar (desistir, abandono, bloqueio) e o celular (gestos).
 *  Separadas de como-jogar.ts para cada arquivo ficar pequeno; o livro junta tudo. */
import { esc } from "../html";
import { elPeca } from "../mochila/visual";
import type { Item, Raridade, TipoItem } from "../tipos";

export interface Pagina {
  id: string; titulo: string; ilustracao: () => string; texto: string[];
  /** Depois de montar a página (peças da mochila precisam do DOM). */
  depois?: (pagina: HTMLElement) => void;
}

const img = (icone: string) => `<img src="/assets/itens/${icone}.png" alt="" draggable="false">`;

// ------------------------------------------------------------------ golpes: grade 5×5, herói no meio (12), alvo para cima
interface Golpe { icone: string; nome: string; padrao: string; tiles: number[]; extra?: string; }
const GOLPES: Golpe[] = [
  { icone: "espada", nome: "Espada", padrao: "varre 3", tiles: [6, 7, 8] },
  { icone: "lanca", nome: "Lança", padrao: "fura 2 em linha", tiles: [7, 2] },
  { icone: "machado", nome: "Machado", padrao: "gira: os 8 em volta", tiles: [6, 7, 8, 11, 13, 16, 17, 18] },
  { icone: "martelo", nome: "Martelo", padrao: "cruz que empurra", tiles: [2, 6, 7, 8], extra: "empurra" },
  { icone: "arco_curto", nome: "Arco", padrao: "para no 1º", tiles: [7], extra: "linha" },
  { icone: "tridente", nome: "Tridente", padrao: "cone que puxa", tiles: [1, 2, 3, 7], extra: "puxa" },
];

function golpeHTML(g: Golpe): string {
  const celulas = Array.from({ length: 25 }, (_, i) => {
    const classe = i === 12 ? "heroi" : g.tiles.includes(i) ? "atinge" : g.extra === "linha" && i === 2 ? "trilha" : "";
    return `<i class="${classe}"></i>`;
  }).join("");
  const seta = g.extra === "empurra" ? `<span class="golpe-seta" aria-hidden="true">↑ empurra</span>`
    : g.extra === "puxa" ? `<span class="golpe-seta" aria-hidden="true">↓ puxa</span>` : "";
  return `<li class="golpe-il"><div class="golpe-grade" aria-hidden="true">${celulas}</div>
    <span class="golpe-nome">${img(g.icone)}<b>${esc(g.nome)}</b></span><small>${esc(g.padrao)}</small>${seta}</li>`;
}

export const PAGINA_GOLPES: Pagina = {
  id: "armas", titulo: "Golpes",
  ilustracao: () => `<ul class="il-golpes">${GOLPES.map(golpeHTML).join("")}</ul>`,
  texto: [
    "Cada arma tem um <b>formato de golpe</b>: a direção vai do seu herói até o tile escolhido. Ao mirar, a <b>retícula</b> desenha a área e mostra o dano em cima de quem vai ser atingido.",
    "A <b>espada</b> varre 3 tiles, a <b>lança</b> fura 2 em linha, o <b>machado</b> gira nos 8 vizinhos. O <b>martelo empurra</b> e o <b>chicote puxa</b>: bater na parede ou em outro dá <b>+2 de dano</b>.",
    "Arco, besta e cajado gastam <b>1 munição</b> por disparo. A flecha para no primeiro; a besta atravessa a fila; o cajado <b>ricocheteia</b> em mais 2. A Adaga faz +50% pelo flanco.",
  ],
};

// ------------------------------------------------------------------ magias
const MAGIAS: [string, string, string][] = [
  ["pergaminho_fogo", "Bola de Fogo", "explode e deixa o chão em chamas"],
  ["pergaminho_gelo", "Lança de Gelo", "deixa o 1º lento e cria gelo no chão"],
  ["pergaminho_raio", "Raio", "salta entre inimigos; dobra no molhado"],
  ["pergaminho_muralha", "Muralha de Pedra", "ergue uma parede por 3 rodadas"],
  ["pergaminho_de_teleporte", "Teleporte", "você pisca até o tile"],
  ["pergaminho_do_lobo_espiritual", "Lobo Espiritual", "um lobo aliado luta por 3 rodadas"],
  ["pergaminho_barreira", "Barreira Arcana", "domo de escudo nos aliados"],
  ["manto", "Manto de Névoa", "some da mira inimiga por 1 rodada"],
];

export const PAGINA_MAGIAS: Pagina = {
  id: "magias", titulo: "Magias",
  ilustracao: () => `<ul class="il-magias">${MAGIAS.map(([i, n, t]) => `<li>${img(i)}<b>${esc(n)}</b><small>${esc(t)}</small></li>`).join("")}</ul>`,
  texto: [
    "Pergaminhos são <b>magias de verdade</b>, cada uma com seu efeito: paredes que bloqueiam caminho e flecha, chão em chamas, gelo que deixa lento, teleporte, invocação.",
    "Elementos conversam: o <b>Raio dobra</b> em quem está <b>molhado</b> (na água ou numa poça). Fumaça e muralha seguram projéteis — dos dois lados.",
    "Quase toda magia ocupa <b>1 célula</b> e some ao usar. Poções de <b>Velocidade</b> e de <b>Força</b> e o <b>Óleo de Fogo</b> na arma também entram na conta.",
  ],
};

// ------------------------------------------------------------------ mochila de formas (peças reais)
type PecaIl = Pick<Item, "nome" | "icone" | "raridade" | "tipo_item" | "forma" | "quantidade" | "empilha"> & { x: number; y: number; rotacao: 0 | 1 | 2 | 3 };
const peca = (nome: string, icone: string, raridade: Raridade, tipo: TipoItem, forma: string, x: number, y: number,
  rotacao: 0 | 1 | 2 | 3 = 0, quantidade = 1, empilha = 1): PecaIl =>
  ({ nome, icone, raridade, tipo_item: tipo, forma, x, y, rotacao, quantidade, empilha });

/** Mochila 6×4 cheia de formas encaixadas; a Coroa (lendária, em U) espera do lado de fora. */
const NA_MOCHILA: PecaIl[] = [
  peca("Escudo de Carvalho", "escudo_carvalho", "COMUM", "ARMA", "##/##", 0, 0),
  peca("Golpe de Espada", "espada", "COMUM", "ARMA", "#/#/#", 2, 0),
  peca("Machado de Guerra", "machado", "RARO", "ARMA", "#./##", 3, 0),
  peca("Flecha", "flecha", "COMUM", "MUNICAO", "#", 4, 0, 0, 10, 12),
  peca("Erva Verde", "erva_verde", "COMUM", "CONSUMIVEL", "#", 5, 0, 0, 2, 3),
  peca("Poção de Vida", "pocao_vida", "INCOMUM", "CONSUMIVEL", "#/#", 5, 1),
  peca("Martelo Sísmico", "martelo", "RARO", "ARMA", "###/.#.", 0, 2, 2),
];
const FORA = peca("Coroa do Rei Goblin", "coroa_goblin", "LENDARIO", "TESOURO", "#.#/###", 0, 0);
const CELULA_IL = 34;

function desenharMochila(pagina: HTMLElement): void {
  const grade = pagina.querySelector<HTMLElement>(".il-formas-grade");
  const fora = pagina.querySelector<HTMLElement>(".il-formas-fora");
  if (!grade || !fora) return;
  for (const p of NA_MOCHILA) {
    const el = elPeca({ ...p, largura: 1, altura: 1, girado: p.rotacao % 2 === 1 }, CELULA_IL);
    el.style.left = `${p.x * CELULA_IL}px`;
    el.style.top = `${p.y * CELULA_IL}px`;
    grade.appendChild(el);
  }
  fora.prepend(elPeca({ ...FORA, largura: 1, altura: 1, girado: false }, CELULA_IL));
}

export const PAGINA_MOCHILA: Pagina = {
  id: "mochila", titulo: "Mochila",
  ilustracao: () => `<div class="il-formas">
    <div class="il-formas-grade" style="--c:${CELULA_IL}px" aria-hidden="true"></div>
    <div class="il-formas-fora" aria-hidden="true"><small>Lendária, em U: <b>não cabe</b>. Largar o martelo?</small></div>
    <div class="il-bolso-mini" aria-hidden="true"><span class="mc-bolso-casa">${img("rubi")}</span><small><b>bolso seguro</b><br>não se perde</small></div></div>`,
  texto: [
    "Cada item é uma <b>peça de Tetris</b>: L, T, I, quadrados, cantos. Gire em <b>4 direções</b> (<kbd>R</kbd>, botão direito ou <b>Girar</b> no celular) — o L encaixa no buraco do outro.",
    "<b>A raridade pesa no espaço</b>: comuns são compactos; épicos e lendários são <b>grandes e tortos</b>. Para levar algo especial, alguma coisa fica para trás. Na partida, <kbd>Tab</kbd> abre a mochila (organizar não gasta ação).",
    "Solte sobre a <b>mesma carta</b> para empilhar e sobre outra para <b>combinar</b> (Erva + Erva = Mistura). O <b>bolso seguro</b> (Mercador) guarda 1 item de 1 célula que não se perde se você cair.",
  ],
  depois: desenharMochila,
};

// ------------------------------------------------------------------ sair e voltar
export const PAGINA_SAIR: Pagina = {
  id: "sair", titulo: "Sair e voltar",
  ilustracao: () => `<ul class="il-sair">
    <li class="ok"><img src="/assets/estados/desistiu.png" alt="" draggable="false"><b>Desistir</b><small>sai na hora · sem penalidade · loot em risco vira saco para o grupo</small></li>
    <li class="atencao"><img src="/assets/estados/desconectado.png" alt="" draggable="false"><b>Caiu a conexão</b><small>o boneco fica no mapa · volte e jogue de onde parou</small></li>
    <li class="ruim"><span class="il-relogio numero">10:00</span><b>Abandono</b><small>a partida acabou sem você · perde o loot em risco · 3 em 24 h = 10 min sem jogar</small></li></ul>`,
  texto: [
    "Precisa ir embora? Use <b>Desistir</b> (com confirmação): você sai na hora, o <b>loot em risco cai num saco</b> para o grupo e o que você trouxe continua seu. Não conta abandono.",
    "Se a conexão cair, o boneco <b>fica no mapa</b> com o ícone de desconectado e passa a vez sozinho. Ao abrir o jogo de novo você vai <b>direto para a partida</b>.",
    "Se a partida acabar com você fora, é <b>abandono</b>: perde o loot em risco e conta no seu perfil. <b>3 abandonos em 24 h</b> = 10 minutos sem entrar em partidas.",
  ],
};

// ------------------------------------------------------------------ celular
/** Quadros de ui/botoes_toque.png (32×32): girar, lançar, cancelar, mochila, ping, centralizar, zoom+, zoom−. */
const GESTOS: [number, string, string][] = [
  [1, "toque a carta, depois o alvo", "a prévia aparece; <b>Lançar</b> confirma"],
  [4, "toque longo no mapa", "ping e informações do tile"],
  [6, "pinça · um dedo", "zoom · mover a câmera"],
  [5, "duplo toque", "volta para o seu herói"],
  [3, "toque longo na mochila", "pega a peça para arrastar"],
  [0, "Girar", "gira a peça que está na mão"],
];

export const PAGINA_CELULAR: Pagina = {
  id: "celular", titulo: "Celular",
  ilustracao: () => `<ul class="il-gestos">${GESTOS.map(([q, g, t]) =>
    `<li><span class="toque-ico" style="--q:${q}" aria-hidden="true"></span><b>${esc(g)}</b><small>${t}</small></li>`).join("")}</ul>`,
  texto: [
    "MAPAS funciona no celular e no tablet, em pé ou deitado. <b>Adicione à tela inicial</b> para abrir em tela cheia, como um app.",
    "Mirar: <b>toque a carta</b> (os alvos acendem), <b>toque o alvo</b> para ver a prévia e confirme com <b>Lançar</b>. Arrastar a carta para cima também mira, com o ponto <b>acima do dedo</b>.",
    "No PC também dá para mirar tocando: em <b>Configurações → Mira</b>, escolha <b>Tocar</b>. Na mochila, <b>toque longo</b> pega a peça e o <b>toque simples</b> mostra a carta com as ações.",
  ],
};

/** Efeitos novos da v3 (ícones em assets/estados). */
export const EFEITOS_V3: [string, string][] = [
  ["preso", "não anda (raízes)"], ["invisivel", "inimigos não miram"], ["acelerado", "+1 ação e +2 passos"],
  ["forte", "+3 de dano"], ["refletir", "devolve o próximo projétil"], ["molhado", "o raio dobra"], ["arma_fogo", "os ataques queimam"],
];
