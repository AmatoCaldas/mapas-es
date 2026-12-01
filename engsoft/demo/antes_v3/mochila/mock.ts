import type { Categoria, Efeito, EstadoMochila, Item, ItemChao, LocalItem, Mochila, Raridade, TipoItem } from "../tipos";
import type { CartaItem, Catalogo } from "./catalogo";
import { celulasEm, formaBase, normalizarRotacao, rotacaoDe, type Rotacao } from "./forma";
import type { FonteAcampamento } from "./fonte";
import { cabe, espacoNaPilha, itemEm, primeiroEspaco, RECEITAS_PADRAO, receitaDe } from "./regras";

/** MOCK de desenvolvimento (só com ?mock na URL, em modo dev): catálogo da v3 (ARQUITETURA_V3.md §5,
 *  itens 1–75 com forma de Tetris, raridade e tipo) e um motor que imita as regras do servidor
 *  (RN19 célula ocupada, RN20 dentro da grade, RN22 pilha, 4 rotações, receitas, chão, baú) para
 *  desenvolver e testar a interface sem o servidor. Nunca entra no build de produção. */

const PRECO: Record<Raridade, number> = { COMUM: 10, INCOMUM: 30, RARO: 80, EPICO: 200, LENDARIO: 500 };
const CAT: Record<string, Categoria> = { ATQ: "ATAQUE", DEF: "DEFESA", SUP: "SUPORTE" };

// id, nome, tipo, cat, valor, alcance, área, forma (rotação 0), pilha, munição, raridade, ícone, efeito, descrição
type Linha = [number, string, TipoItem, string, number, number, number, string, number, string | null, Raridade, string,
  Efeito | null, string];
const TABELA: Linha[] = [
  [1, "Lança de Gelo", "CONSUMIVEL", "ATQ", 4, 4, 0, "#", 1, null, "INCOMUM", "pergaminho_gelo", "CONGELADO", "Congela o primeiro e deixa gelo no chão."],
  [2, "Bola de Fogo", "CONSUMIVEL", "ATQ", 6, 4, 1, "#", 1, null, "RARO", "pergaminho_fogo", "QUEIMADURA", "Explode e deixa o chão em chamas."],
  [3, "Golpe de Espada", "ARMA", "ATQ", 3, 1, 0, "#/#/#", 1, null, "COMUM", "espada", null, "Varre os 3 tiles à frente."],
  [4, "Flecha Certeira", "MUNICAO", "ATQ", 2, 0, 0, "#", 12, "FLECHA", "INCOMUM", "flecha_certeira", null, "Ponta afiada: +2 de dano no arco."],
  [5, "Martelo Sísmico", "ARMA", "ATQ", 7, 1, 0, "###/.#.", 1, null, "RARO", "martelo", "ATORDOADO", "Impacto em cruz que empurra."],
  [6, "Raio", "CONSUMIVEL", "ATQ", 5, 3, 0, "#", 1, null, "RARO", "pergaminho_raio", "ATORDOADO", "Salta entre inimigos; dobra em quem está molhado."],
  [7, "Adaga Rápida", "ARMA", "ATQ", 2, 1, 0, "#/#", 1, null, "COMUM", "adaga", "SANGRAMENTO", "Corte veloz; +50% pelo flanco."],
  [8, "Chuva de Pedras", "CONSUMIVEL", "ATQ", 4, 3, 0, "#", 1, null, "INCOMUM", "pergaminho_pedras", null, "Três pedras caem em volta do alvo."],
  [9, "Sopro Gélido", "CONSUMIVEL", "ATQ", 3, 0, 0, "#", 1, null, "RARO", "pergaminho_vento", "LENTO", "Cone de vento frio."],
  [10, "Lâmina Sombria", "ARMA", "ATQ", 7, 2, 0, "#./##/#.", 1, null, "EPICO", "lamina_sombria", "VENENO", "Estocada envenenada."],
  [11, "Escudo de Carvalho", "ARMA", "DEF", 5, 0, 0, "##/##", 1, null, "COMUM", "escudo_carvalho", null, "Proteção de madeira."],
  [12, "Muralha de Pedra", "CONSUMIVEL", "DEF", 10, 3, 0, "#", 1, null, "INCOMUM", "pergaminho_muralha", null, "Ergue uma parede por 3 rodadas."],
  [13, "Barreira Arcana", "CONSUMIVEL", "DEF", 6, 3, 0, "#", 1, null, "RARO", "pergaminho_barreira", null, "Domo de escudo nos aliados."],
  [14, "Armadura de Ferro", "ARMA", "DEF", 8, 0, 0, "##/##/##", 1, null, "RARO", "armadura", null, "Armadura pesada."],
  [15, "Manto de Névoa", "CONSUMIVEL", "DEF", 4, 0, 0, "#/#", 1, null, "INCOMUM", "manto", "INVISIVEL", "Some da vista dos inimigos por 1 rodada."],
  [16, "Égide", "ARMA", "DEF", 12, 0, 0, ".#./###/.#.", 1, null, "LENDARIO", "egide", null, "O escudo mais forte do jogo; protege quem está ao lado."],
  [17, "Poção de Vida", "CONSUMIVEL", "SUP", 20, 0, 0, "#/#", 1, null, "INCOMUM", "pocao_vida", null, "Recupera muita vida de quem bebe."],
  [18, "Bênção", "CONSUMIVEL", "SUP", 15, 2, 0, "#", 1, null, "INCOMUM", "pergaminho_bencao", null, "Cura em área e tira 1 efeito ruim."],
  [19, "Chá de Ervas", "CONSUMIVEL", "SUP", 10, 1, 0, "#", 3, null, "COMUM", "cha", null, "Cura leve."],
  [20, "Orvalho Curativo", "CONSUMIVEL", "SUP", 12, 3, 0, "#", 2, null, "INCOMUM", "orvalho", null, "Cura à distância."],
  [21, "Elixir", "CONSUMIVEL", "SUP", 30, 0, 0, "##/#.", 1, null, "LENDARIO", "elixir", null, "Cura completa e rara."],
  [22, "Canto Revigorante", "CONSUMIVEL", "SUP", 8, 0, 0, "#", 1, null, "RARO", "pergaminho_canto", "ACELERADO", "Aliados perto ganham +1 ação e +2 passos."],
  [23, "Arco Curto", "ARMA", "ATQ", 3, 4, 0, "#/#/#", 1, "FLECHA", "COMUM", "arco_curto", null, "Leve e preciso. Gasta 1 flecha por disparo."],
  [24, "Flecha", "MUNICAO", "ATQ", 0, 0, 0, "#", 12, "FLECHA", "COMUM", "flecha", null, "Munição de arco."],
  [25, "Flecha de Fogo", "MUNICAO", "ATQ", 2, 0, 0, "#", 12, "FLECHA", "INCOMUM", "flecha_fogo", "QUEIMADURA", "Ponta embebida em pólvora."],
  [26, "Flecha de Gelo", "MUNICAO", "ATQ", 1, 0, 0, "#", 12, "FLECHA", "INCOMUM", "flecha_gelo", "LENTO", "Gela quem é atingido."],
  [27, "Besta", "ARMA", "ATQ", 6, 5, 0, "###/.#.", 1, "VIROTE", "RARO", "besta", null, "Atravessa todos na linha. Gasta 1 virote."],
  [28, "Virote", "MUNICAO", "ATQ", 0, 0, 0, "#", 8, "VIROTE", "COMUM", "virote", null, "Munição de besta."],
  [29, "Cajado Arcano", "ARMA", "ATQ", 5, 4, 0, "#/#/#/#", 1, "MANA", "RARO", "cajado", null, "A rajada ricocheteia em mais 2."],
  [30, "Cristal de Mana", "MUNICAO", "ATQ", 0, 0, 0, "#", 6, "MANA", "INCOMUM", "cristal_mana", null, "Alimenta o cajado."],
  [31, "Lança", "ARMA", "ATQ", 5, 2, 0, "#/#/#/#", 1, null, "INCOMUM", "lanca", null, "Estocada que alcança dois tiles."],
  [32, "Machado de Guerra", "ARMA", "ATQ", 6, 1, 0, "#./##", 1, null, "RARO", "machado", "SANGRAMENTO", "Giro: acerta os 8 em volta."],
  [33, "Escudo Torre", "ARMA", "DEF", 9, 0, 0, "##/##/##", 1, null, "EPICO", "escudo_torre", null, "Uma parede que se carrega."],
  [34, "Lâmina do Rei", "ARMA", "ATQ", 10, 1, 0, "###/.#./.#.", 1, null, "LENDARIO", "lamina_rei", "SANGRAMENTO", "Varre 5 tiles à frente."],
  [35, "Erva Verde", "CONSUMIVEL", "SUP", 12, 0, 0, "#", 3, null, "COMUM", "erva_verde", null, "Cura leve. Combine com outra erva."],
  [36, "Erva Vermelha", "CONSUMIVEL", "SUP", 3, 0, 0, "#", 3, null, "INCOMUM", "erva_vermelha", null, "Sozinha quase não cura; misturada, faz milagre."],
  [37, "Mistura Verde", "CONSUMIVEL", "SUP", 25, 0, 0, "#", 1, null, "INCOMUM", "mistura_verde", null, "Duas ervas verdes."],
  [38, "Mistura Vermelha", "CONSUMIVEL", "SUP", 45, 0, 0, "#", 1, null, "RARO", "mistura_vermelha", null, "Verde e vermelha: cura forte."],
  [39, "Bomba", "CONSUMIVEL", "ATQ", 9, 3, 1, "#", 2, null, "INCOMUM", "bomba", null, "Explode em área."],
  [40, "Pólvora", "CONSUMIVEL", "ATQ", 2, 2, 0, "#", 5, null, "COMUM", "polvora", null, "Ingrediente de bombas e flechas de fogo."],
  [41, "Antídoto", "CONSUMIVEL", "SUP", 0, 0, 0, "#", 2, null, "INCOMUM", "antidoto", null, "Limpa venenos e outros efeitos."],
  [42, "Poção Grande", "CONSUMIVEL", "SUP", 50, 0, 0, "#/#", 1, null, "RARO", "pocao_grande", null, "Cura muito."],
  [43, "Garra do Dragão", "ARMA", "ATQ", 12, 1, 0, "#.#/###", 1, null, "LENDARIO", "garra_dragao", "QUEIMADURA", "Ainda quente. Giro em volta."],
  [44, "Moedas Antigas", "TESOURO", "SUP", 0, 0, 0, "#", 10, null, "COMUM", "moedas", null, "Valem algo para o Mercador."],
  [45, "Rubi", "TESOURO", "SUP", 0, 0, 0, "#", 1, null, "RARO", "rubi", null, "Brilha no escuro."],
  [46, "Cálice de Ouro", "TESOURO", "SUP", 0, 0, 0, "###/.#.", 1, null, "EPICO", "calice", null, "Pesado, ornamentado, valioso."],
  [47, "Coroa do Rei Goblin", "TESOURO", "SUP", 0, 0, 0, "#.#/###", 1, null, "LENDARIO", "coroa_goblin", null, "Torta, mas de ouro maciço."],
  [48, "Mangual", "ARMA", "ATQ", 4, 2, 0, "#./##/.#", 1, null, "INCOMUM", "mangual", null, "Puxa o alvo 1 tile para perto."],
  [49, "Chicote", "ARMA", "ATQ", 2, 3, 0, "##/.#", 1, null, "COMUM", "chicote", "SANGRAMENTO", "Alcança longe e puxa 1 tile."],
  [50, "Foice", "ARMA", "ATQ", 5, 1, 0, "##/#./#.", 1, null, "RARO", "foice", null, "Varre 5 tiles à frente."],
  [51, "Arco Longo", "ARMA", "ATQ", 5, 6, 0, "#/#/#/#", 1, "FLECHA", "RARO", "arco_longo", null, "Alcance enorme. Gasta 1 flecha."],
  [52, "Adagas de Arremesso", "CONSUMIVEL", "ATQ", 3, 3, 0, "#", 4, null, "INCOMUM", "adagas_de_arremesso", null, "Projétil leve; vem em pilha."],
  [53, "Tridente", "ARMA", "ATQ", 7, 2, 0, "#.#/###/.#.", 1, null, "EPICO", "tridente", null, "Cone de 2 que puxa 1 tile."],
  [54, "Maça Estrela", "ARMA", "ATQ", 5, 1, 0, "##/.#", 1, null, "INCOMUM", "maca_estrela", "ATORDOADO", "Pancada que atordoa."],
  [55, "Pergaminho de Teleporte", "CONSUMIVEL", "SUP", 0, 4, 0, "#", 1, null, "RARO", "pergaminho_de_teleporte", null, "Pisca até o tile escolhido."],
  [56, "Pergaminho de Raízes", "CONSUMIVEL", "ATQ", 1, 3, 1, "#", 1, null, "INCOMUM", "pergaminho_de_raizes", "PRESO", "Raízes prendem quem está na área."],
  [57, "Pergaminho do Lobo Espiritual", "CONSUMIVEL", "SUP", 0, 1, 0, "#/#", 1, null, "EPICO", "pergaminho_do_lobo_espiritual", null, "Invoca um lobo aliado por 3 rodadas."],
  [58, "Pergaminho do Tremor", "CONSUMIVEL", "ATQ", 3, 0, 0, "#", 1, null, "INCOMUM", "pergaminho_do_tremor", null, "Empurra todos em volta 1 tile."],
  [59, "Pergaminho de Ressurgir", "CONSUMIVEL", "SUP", 30, 1, 0, "#/#", 1, null, "EPICO", "pergaminho_de_ressurgir", null, "Levanta um aliado caído."],
  [60, "Pergaminho de Revelar", "CONSUMIVEL", "SUP", 0, 0, 0, "#", 1, null, "COMUM", "pergaminho_de_revelar", null, "Revela o que está escondido por perto."],
  [61, "Bomba de Fumaça", "CONSUMIVEL", "DEF", 0, 3, 1, "#", 1, null, "INCOMUM", "bomba_de_fumaca", null, "Fumaça que bloqueia a visão por 2 rodadas."],
  [62, "Pergaminho do Espelho", "CONSUMIVEL", "DEF", 0, 0, 0, "#", 1, null, "RARO", "pergaminho_do_espelho", "REFLETIR", "Devolve o próximo projétil ou magia."],
  [63, "Poção de Velocidade", "CONSUMIVEL", "SUP", 0, 0, 0, "#/#", 1, null, "INCOMUM", "pocao_de_velocidade", "ACELERADO", "+1 ação e +2 passos na próxima rodada."],
  [64, "Poção de Força", "CONSUMIVEL", "SUP", 0, 0, 0, "#/#", 1, null, "RARO", "pocao_de_forca", "FORTE", "+3 de dano por 2 rodadas."],
  [65, "Óleo de Fogo", "CONSUMIVEL", "SUP", 0, 0, 0, "#", 1, null, "INCOMUM", "oleo_de_fogo", "ARMA_FOGO", "Os próximos 3 ataques queimam."],
  [66, "Veneno de Aranha", "MATERIAL", "SUP", 0, 0, 0, "#", 5, null, "COMUM", "veneno_de_aranha", null, "Para receitas: com flecha vira flecha venenosa."],
  [67, "Flecha Venenosa", "MUNICAO", "ATQ", 1, 0, 0, "#", 12, "FLECHA", "INCOMUM", "flecha_venenosa", "VENENO", "Envenena quem é atingido."],
  [68, "Amuleto do Vento", "AMULETO", "SUP", 0, 0, 0, "#", 1, null, "RARO", "amuleto_do_vento", null, "+1 passo enquanto estiver na mochila."],
  [69, "Anel da Vida", "AMULETO", "SUP", 0, 0, 0, "#", 1, null, "RARO", "anel_da_vida", null, "+15 de vida máxima enquanto estiver na mochila."],
  [70, "Amuleto do Curandeiro", "AMULETO", "SUP", 0, 0, 0, "#", 1, null, "INCOMUM", "amuleto_do_curandeiro", null, "+3 em toda cura que você faz."],
  [71, "Pedra do Caçador", "AMULETO", "SUP", 0, 0, 0, "##/.#", 1, null, "EPICO", "pedra_do_cacador", null, "+1 de alcance em projéteis."],
  [72, "Talismã da Sorte", "AMULETO", "SUP", 0, 0, 0, "#.#/.#.", 1, null, "LENDARIO", "talisma_da_sorte", null, "Às vezes o loot vem uma raridade acima."],
  [73, "Ídolo de Jade", "TESOURO", "SUP", 0, 0, 0, "#/#", 1, null, "RARO", "idolo_de_jade", null, "Frio ao toque."],
  [74, "Tapeçaria Antiga", "TESOURO", "SUP", 0, 0, 0, "####", 1, null, "EPICO", "tapecaria_antiga", null, "Comprida e difícil de dobrar."],
  [75, "Ovo de Dragão", "TESOURO", "SUP", 0, 0, 0, "##/##", 1, null, "LENDARIO", "ovo_de_dragao", null, "Ainda pulsa."],
];
const PRECO_TESOURO: Record<number, number> = { 44: 5, 45: 120, 46: 300, 47: 800, 73: 150, 74: 280, 75: 900 };

export const CARTAS_MOCK: CartaItem[] = TABELA.map(([id, nome, tipo, cat, valor, alcance, area, forma, pilha, municao, raridade, icone, efeito, descricao]) => {
  const caixa = formaBase({ largura: 1, altura: 1, forma });      // largura/altura derivados da forma (como o gatilho do S2)
  return { carta_id: id, nome, descricao, categoria: CAT[cat], tipo_item: tipo, raridade, icone, largura: caixa.largura,
    altura: caixa.altura, forma, empilha: pilha, valor, alcance, area, municao, efeito, preco: PRECO_TESOURO[id] ?? PRECO[raridade] };
});

export function catalogoMock(): Catalogo {
  return { cartas: new Map(CARTAS_MOCK.map((c) => [c.carta_id, c])), receitas: RECEITAS_PADRAO };
}

const erro = (msg: string) => new Error(msg);

/** Cópia para "o fio": como o servidor v3 manda, com as células absolutas já giradas (vazio fora da mochila). */
function paraFora(it: Item): Item {
  const celulas = it.local === "MOCHILA" && it.x !== null && it.y !== null ? celulasEm(it, rotacaoDe(it), it.x, it.y) : [];
  return { ...it, celulas };
}

/** Motor local: mesmas operações e mensagens (RNxx) que o servidor vai ter. */
export class MockMochila {
  largura = 6; altura = 4; bauCapacidade = 40;
  /** Bolso seguro comprado? No mock vem liberado, para dar o que testar (no servidor é `mochila.bolso`). */
  temBolso = true;
  itens: Item[] = [];        // MOCHILA e BAU
  chao: Item[] = [];         // itens no chão do tile do jogador (partida)
  private proximo = 1;
  private cartas = catalogoMock().cartas;

  constructor(kit = true) { if (kit) this.kitInicial(); }

  criar(carta_id: number, local: LocalItem, quantidade = 1, x: number | null = null, y: number | null = null,
    rotacao: Rotacao | boolean = 0, em_risco = false): Item {
    const c = this.cartas.get(carta_id);
    if (!c) throw erro(`carta ${carta_id} não existe`);
    const r = normalizarRotacao(rotacao);
    const it: Item = { ...c, id: this.proximo++, rotacao: r, girado: r % 2 === 1, local, x, y, quantidade, nivel: 0, em_risco };
    if (local === "CHAO") this.chao.push(it); else this.itens.push(it);
    return it;
  }

  /** Kit inicial do contrato + um baú recheado (formas de todo tipo) para dar o que testar. */
  kitInicial(): void {
    this.criar(3, "MOCHILA", 1, 0, 0);
    this.criar(23, "MOCHILA", 1, 1, 0);
    this.criar(11, "MOCHILA", 1, 2, 0);
    this.criar(24, "MOCHILA", 10, 4, 0);
    this.criar(35, "MOCHILA", 2, 5, 0);
    this.criar(39, "MOCHILA", 1, 4, 1);
    for (const [carta, qtd] of [[17, 1], [7, 1], [36, 2], [40, 3], [24, 6], [45, 1], [47, 1], [27, 1], [28, 8], [5, 1],
      [21, 1], [34, 1], [2, 1], [14, 1], [44, 7], [29, 1], [30, 4], [46, 1], [32, 1], [10, 1], [16, 1], [43, 1], [48, 1],
      [49, 1], [53, 1], [66, 3], [71, 1], [72, 1], [74, 1], [75, 1], [63, 1], [52, 4]]) this.criar(carta, "BAU", qtd);
  }

  mochila(): Mochila {
    return { largura: this.largura, altura: this.altura, itens: this.itens.filter((i) => i.local === "MOCHILA").map(paraFora) };
  }

  estado(): EstadoMochila {
    const bolso = this.itens.find((i) => i.local === "BOLSO");
    return { mochila: this.mochila(), bau: this.itens.filter((i) => i.local === "BAU").map(paraFora),
      bau_capacidade: this.bauCapacidade, bolso: bolso ? paraFora(bolso) : null, tem_bolso: this.temBolso };
  }

  chaoAqui(): ItemChao[] {
    return this.chao.map((i) => ({ id: i.id, carta_id: i.carta_id, nome: i.nome, icone: i.icone, raridade: i.raridade,
      x: 5, y: 5, quantidade: i.quantidade }));
  }

  private achar(id: number): Item {
    const it = this.itens.find((i) => i.id === id) ?? this.chao.find((i) => i.id === id);
    if (!it) throw erro("RN12: esse item não é seu");
    return it;
  }

  private remover(it: Item): void {
    this.itens = this.itens.filter((i) => i !== it);
    this.chao = this.chao.filter((i) => i !== it);
  }

  /** Coloca na mochila: em cima da mesma carta (mesma origem) empilha; senão valida encaixe célula a célula. */
  private colocar(it: Item, x: number, y: number, rotacao: Rotacao | boolean): void {
    const r = normalizarRotacao(rotacao);
    const m = this.mochila();
    const alvo = itemEm(m, x, y, it.id);
    if (alvo && alvo.x === x && alvo.y === y && alvo.carta_id === it.carta_id) { this.empilhar(it, this.achar(alvo.id)); return; }
    if (!cabe(m, it, r, x, y, it.id)) {
      const fora = celulasEm(it, r, x, y).some(([cx, cy]) => cx < 0 || cy < 0 || cx >= this.largura || cy >= this.altura);
      throw erro(fora ? "RN20: o item não cabe dentro da mochila" : "RN19: já tem outro item nessa célula");
    }
    // do chão para a mochila = loot da partida: fica em risco até a vitória
    if (it.local === "CHAO") { this.chao = this.chao.filter((i) => i !== it); this.itens.push(it); it.em_risco = true; }
    Object.assign(it, { local: "MOCHILA", x, y, rotacao: r, girado: r % 2 === 1 });
  }

  private empilhar(origem: Item, alvo: Item): void {
    const cabeNaPilha = espacoNaPilha(origem, alvo);
    if (cabeNaPilha <= 0) throw erro(`RN22: a pilha de ${alvo.nome} já está cheia (${alvo.empilha})`);
    const passa = Math.min(cabeNaPilha, origem.quantidade);
    alvo.quantidade += passa;
    alvo.em_risco = alvo.em_risco || origem.em_risco;
    origem.quantidade -= passa;
    if (origem.quantidade === 0) this.remover(origem);
  }

  mover(id: number, local: "MOCHILA" | "BAU" | "BOLSO", x?: number, y?: number, rotacao?: Rotacao | boolean): void {
    const it = this.achar(id);
    if (local === "BOLSO") { this.guardarNoBolso(it); return; }
    if (local === "BAU") {
      // como o servidor: no baú cada pilha ocupa uma casa (não junta sozinha com outra igual)
      const ocupadas = this.itens.filter((i) => i.local === "BAU").length;
      if (it.local !== "BAU" && ocupadas >= this.bauCapacidade) throw erro(`RN20: o baú está cheio (${ocupadas} de ${this.bauCapacidade} espaços)`);
      Object.assign(it, { local: "BAU", x: null, y: null, rotacao: 0, girado: false, em_risco: false });
      return;
    }
    if (x === undefined || y === undefined) {
      const lugar = primeiroEspaco(this.mochila(), it, rotacaoDe(it));     // encaixe automático: as 4 rotações
      if (!lugar) throw erro("RN20: não há espaço na mochila");
      this.colocar(it, lugar.x, lugar.y, lugar.rotacao);
      return;
    }
    this.colocar(it, x, y, rotacao ?? 0);
  }

  /** RN20 do bolso: comprado, item de 1 célula e um só. */
  private guardarNoBolso(it: Item): void {
    if (!this.temBolso) throw erro("RN20: você ainda não tem o bolso seguro");
    if (formaBase(it).celulas.length !== 1) throw erro("RN20: no bolso seguro só cabe item de 1 célula");
    if (this.itens.some((i) => i.local === "BOLSO" && i.id !== it.id)) throw erro("RN20: o bolso seguro já está ocupado.");
    Object.assign(it, { local: "BOLSO", x: null, y: null, rotacao: 0, girado: false });
  }

  combinar(id: number, alvoId: number): void {
    const it = this.achar(id);
    const alvo = this.achar(alvoId);
    // mesmo item: combina 2 unidades da própria pilha
    if (it === alvo && it.quantidade < 2) throw erro("precisa de 2 unidades para combinar a pilha com ela mesma");
    const receita = receitaDe(RECEITAS_PADRAO, it.carta_id, alvo.carta_id);
    if (!receita) {
      if (it.carta_id === alvo.carta_id) { this.empilhar(it, alvo); return; }
      throw erro(`${it.nome} não combina com ${alvo.nome}`);
    }
    const [x, y, rotacao, risco] = [alvo.x, alvo.y, rotacaoDe(alvo), it.em_risco || alvo.em_risco];
    for (const usado of it === alvo ? [it] : [it, alvo]) {
      usado.quantidade -= it === alvo ? 2 : 1;
      if (usado.quantidade <= 0) this.remover(usado);
    }
    const res = this.cartas.get(receita.resultado)!;
    const m = this.mochila();
    const lugar = x !== null && y !== null && cabe(m, res, rotacao, x, y) ? { x, y, rotacao } : primeiroEspaco(m, res);
    if (lugar) this.criar(res.carta_id, "MOCHILA", 1, lugar.x, lugar.y, lugar.rotacao, risco);
    else this.criar(res.carta_id, "CHAO", 1, null, null, 0, true);
  }

  /** Partida: vira chão no tile. Acampamento: some (da mochila, do baú ou do bolso, como o servidor). */
  descartar(id: number, naPartida: boolean): void {
    const it = this.achar(id);
    if (!naPartida) {
      if (it.local === "CHAO") throw erro("esse item não está com você");
      this.remover(it);
      return;
    }
    this.remover(it);
    this.chao.push(Object.assign(it, { local: "CHAO", x: null, y: null, rotacao: 0, girado: false }));
  }

  /** Pega do chão; sem posição procura espaço (pilha, depois as 4 rotações). Devolve false = mochila cheia. */
  pegar(id: number, x?: number, y?: number, rotacao?: Rotacao | boolean): boolean {
    const it = this.chao.find((i) => i.id === id);
    if (!it) throw erro("esse item não está no seu tile");
    if (x !== undefined && y !== undefined) { this.colocar(it, x, y, rotacao ?? 0); return true; }
    const pilha = this.itens.find((i) => i.local === "MOCHILA" && espacoNaPilha(it, i) >= it.quantidade);
    if (pilha) { this.empilhar(it, pilha); return true; }
    const lugar = primeiroEspaco(this.mochila(), it);
    if (!lugar) return false;
    this.colocar(it, lugar.x, lugar.y, lugar.rotacao);
    return true;
  }

  /** Enche os espaços livres com uma carta (bancada de testes: mochila cheia). */
  encher(carta_id: number): void {
    const c = this.cartas.get(carta_id)!;
    for (let lugar = primeiroEspaco(this.mochila(), c); lugar; lugar = primeiroEspaco(this.mochila(), c)) {
      this.criar(carta_id, "MOCHILA", 1, lugar.x, lugar.y, lugar.rotacao, true);
    }
  }

  /** Lançar: arma fica (gasta munição se tiver família), consumível perde 1. */
  lancar(id: number): void {
    const it = this.achar(id);
    if (it.tipo_item !== "ARMA" && it.tipo_item !== "CONSUMIVEL") throw erro("esse item não pode ser lançado direto");
    if (it.tipo_item === "ARMA") {
      if (!it.municao) return;
      const mun = this.itens.find((i) => i.local === "MOCHILA" && i.tipo_item === "MUNICAO" && i.municao === it.municao);
      if (!mun) throw erro(`RN21: ${it.nome} precisa de munição (${it.municao.toLowerCase()})`);
      mun.quantidade -= 1;
      if (mun.quantidade === 0) this.remover(mun);
      return;
    }
    it.quantidade -= 1;
    if (it.quantidade === 0) this.remover(it);
  }
}

// ------------------------------------------------------------------ adaptadores do mock
const LATENCIA_MS = 90;     // um pouco de atraso, para ver a interface otimista funcionando
const atraso = () => new Promise((r) => setTimeout(r, LATENCIA_MS));

let compartilhado: MockMochila | null = null;
/** Um motor só por aba: Acampamento e demo da partida enxergam a mesma mochila. */
export function motorMock(): MockMochila { return (compartilhado ??= new MockMochila()); }

/** Mesma interface das rotas REST (FonteAcampamento), com as recusas do "servidor". */
export function fonteMock(): FonteAcampamento {
  const m = motorMock();
  const rodar = async (f: () => void): Promise<EstadoMochila> => { await atraso(); f(); return m.estado(); };
  return {
    estado: () => rodar(() => undefined),
    mover: (item, local, x, y, rotacao) => rodar(() => m.mover(item, local, x, y, rotacao)),
    combinar: (item, alvo) => rodar(() => m.combinar(item, alvo)),
    descartar: (item) => rodar(() => m.descartar(item, false)),
  };
}

/** Rotação de uma mensagem do WebSocket: `rotacao` da v3 ou `girado` da v2 (contrato v3 §2). */
const rotacaoDaMensagem = (msg: Record<string, unknown>): Rotacao | undefined =>
  msg.rotacao !== undefined ? normalizarRotacao(msg.rotacao as number) : msg.girado !== undefined ? normalizarRotacao(!!msg.girado) : undefined;

/** "Servidor" da partida: recebe as mensagens do WebSocket e responde estado / erro / mochila_cheia. */
export function servidorPartidaMock(responder: (msg: Record<string, unknown>) => void): (msg: Record<string, unknown>) => void {
  const m = motorMock();
  return (msg) => {
    setTimeout(() => {
      try {
        const id = Number(msg.item);
        const x = msg.x as number | undefined, y = msg.y as number | undefined, rotacao = rotacaoDaMensagem(msg);
        switch (msg.acao) {
          case "mochila_mover": m.mover(id, msg.local as "MOCHILA", x, y, rotacao); break;
          case "mochila_combinar": m.combinar(id, Number(msg.alvo)); break;
          case "descartar": m.descartar(id, true); break;
          case "lancar": m.lancar(id); break;
          case "sincronizar": break;                          // só pede o estado (bancada de testes)
          case "pegar":
            if (!m.pegar(id, x, y, rotacao)) {
              responder({ tipo: "mochila_cheia", item: m.chaoAqui().find((c) => c.id === id) });
              return;
            }
            break;
          default: throw erro(`ação desconhecida: ${String(msg.acao)}`);
        }
        responder({ tipo: "estado", mochila: m.mochila(), chao: m.chaoAqui() });
      } catch (e) {
        responder({ tipo: "erro", mensagem: (e as Error).message });
      }
    }, LATENCIA_MS);
  };
}
