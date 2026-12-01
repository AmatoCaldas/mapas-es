import type { Item, Mochila, Padrao, PadraoParams, TipoMagia } from "../tipos";

/** Catálogo v3 do lado do cliente (seção 5 do ARQUITETURA_V3.md): padrão e magia de cada carta.
 *  NÃO é a regra — quem decide é o servidor (carta.padrao/padrao_params). Serve para:
 *   - escolher o efeito visual de uma jogada de outra pessoa (a mensagem traz só o nome da carta);
 *   - a cena de teste montar itens com padrão sem servidor.
 *  Puro, sem DOM (testado em visual-golpe.teste.mjs). */

/** Como o golpe "se vê": corte de lâmina, flecha voando, magia voando ou só o impacto. */
export type Projetil = "flecha" | "magico" | null;

export interface FichaV3 {
  nome: string; padrao: Padrao; params?: PadraoParams & { flanco?: number }; alcance: number;
  projetil?: Projetil; magia?: TipoMagia;
}

export const FICHAS_V3: Record<number, FichaV3> = {
  // armas (onda 1)
  3: { nome: "Golpe de Espada", padrao: "VARREDURA", params: { largura: 3 }, alcance: 1 },
  7: { nome: "Adaga Rápida", padrao: "UNICO", params: { flanco: 1.5 }, alcance: 1 },
  31: { nome: "Lança", padrao: "ESTOCADA", params: { comprimento: 2 }, alcance: 2 },
  32: { nome: "Machado de Guerra", padrao: "GIRO", alcance: 1 },
  5: { nome: "Martelo Sísmico", padrao: "CRUZ", params: { empurra: 1 }, alcance: 1 },
  23: { nome: "Arco Curto", padrao: "PROJETIL", alcance: 4, projetil: "flecha" },
  27: { nome: "Besta", padrao: "PERFURANTE", alcance: 5, projetil: "flecha" },
  29: { nome: "Cajado Arcano", padrao: "RICOCHETE", params: { saltos: 2, distancia: 2 }, alcance: 4, projetil: "magico" },
  10: { nome: "Lâmina Sombria", padrao: "ESTOCADA", params: { comprimento: 2 }, alcance: 2 },
  34: { nome: "Lâmina do Rei", padrao: "VARREDURA", params: { largura: 5 }, alcance: 1 },
  43: { nome: "Garra do Dragão", padrao: "GIRO", alcance: 1 },
  48: { nome: "Mangual", padrao: "UNICO", params: { puxa: 1 }, alcance: 2 },
  49: { nome: "Chicote", padrao: "UNICO", params: { puxa: 1 }, alcance: 3 },
  50: { nome: "Foice", padrao: "VARREDURA", params: { largura: 5 }, alcance: 1 },
  51: { nome: "Arco Longo", padrao: "PROJETIL", alcance: 6, projetil: "flecha" },
  53: { nome: "Tridente", padrao: "CONE", params: { comprimento: 2, puxa: 1 }, alcance: 2 },
  54: { nome: "Maça Estrela", padrao: "UNICO", alcance: 1 },
  11: { nome: "Escudo de Carvalho", padrao: "PROPRIO", alcance: 0 },
  14: { nome: "Armadura de Ferro", padrao: "PROPRIO", alcance: 0 },
  33: { nome: "Escudo Torre", padrao: "PROPRIO", alcance: 0 },
  16: { nome: "Égide", padrao: "DOMO", params: { raio: 1 }, alcance: 0 },
  // pergaminhos e consumíveis de magia (onda 2)
  1: { nome: "Lança de Gelo", padrao: "PROJETIL", alcance: 4, projetil: "magico", magia: "gelo" },
  2: { nome: "Bola de Fogo", padrao: "AREA", params: { raio: 1 }, alcance: 4, projetil: "magico", magia: "chamas" },
  6: { nome: "Raio", padrao: "CORRENTE", params: { saltos: 2, distancia: 2 }, alcance: 3, magia: "corrente" },
  8: { nome: "Chuva de Pedras", padrao: "CHUVA", params: { impactos: 3 }, alcance: 3, magia: "chuva" },
  9: { nome: "Sopro Gélido", padrao: "CONE", params: { comprimento: 3 }, alcance: 0, magia: "cone" },
  12: { nome: "Muralha de Pedra", padrao: "MURALHA", params: { comprimento: 3 }, alcance: 3, magia: "muralha" },
  13: { nome: "Barreira Arcana", padrao: "DOMO", params: { raio: 1 }, alcance: 3, magia: "domo" },
  15: { nome: "Manto de Névoa", padrao: "PROPRIO", alcance: 0, magia: "manto" },
  18: { nome: "Bênção", padrao: "DOMO", params: { raio: 1 }, alcance: 2, magia: "bencao" },
  22: { nome: "Canto Revigorante", padrao: "DOMO", params: { raio: 2 }, alcance: 0, magia: "canto" },
  55: { nome: "Pergaminho de Teleporte", padrao: "PONTO", alcance: 4, magia: "teleporte" },
  56: { nome: "Pergaminho de Raízes", padrao: "AREA", params: { raio: 1 }, alcance: 3, magia: "raizes" },
  57: { nome: "Pergaminho do Lobo Espiritual", padrao: "PONTO", alcance: 1, magia: "invocar" },
  58: { nome: "Pergaminho do Tremor", padrao: "GIRO", params: { empurra: 1 }, alcance: 0, magia: "tremor" },
  59: { nome: "Pergaminho de Ressurgir", padrao: "UNICO", alcance: 1, magia: "ressurgir" },
  60: { nome: "Pergaminho de Revelar", padrao: "DOMO", params: { raio: 4 }, alcance: 0, magia: "revelar" },
  61: { nome: "Bomba de Fumaça", padrao: "AREA", params: { raio: 1 }, alcance: 3, magia: "fumaca" },
  62: { nome: "Pergaminho do Espelho", padrao: "PROPRIO", alcance: 0, magia: "espelho" },
  17: { nome: "Poção de Vida", padrao: "PROPRIO", alcance: 0 },
  21: { nome: "Elixir", padrao: "PROPRIO", alcance: 0 },
  39: { nome: "Bomba", padrao: "AREA", params: { raio: 1 }, alcance: 3 },
  40: { nome: "Pólvora", padrao: "UNICO", alcance: 2 },
  52: { nome: "Adagas de Arremesso", padrao: "PROJETIL", alcance: 3, projetil: "flecha" },
  63: { nome: "Poção de Velocidade", padrao: "PROPRIO", alcance: 0, magia: "pocao" },
  64: { nome: "Poção de Força", padrao: "PROPRIO", alcance: 0, magia: "pocao" },
  65: { nome: "Óleo de Fogo", padrao: "PROPRIO", alcance: 0, magia: "oleo" },
};

/** Cartas que valem sem atingir ninguém (parede, teleporte, invocação, fumaça): a prévia não
 *  pede alvo. O servidor tem a lista dele (magias.SEM_ALVO); esta é só para a mira. */
export const SEM_ALVO = new Set([12, 55, 57, 61]);

/** O que a magia faz além do dano, em poucas palavras (rótulo da mira). */
export const FRASE_MAGIA: Record<string, string> = {
  chamas: "chão em chamas", gelo: "deixa gelo", corrente: "salta entre inimigos", chuva: "pedras caem",
  cone: "deixa lento", muralha: "ergue uma muralha", fumaca: "nuvem de fumaça", tremor: "empurra ao redor",
  teleporte: "pisca até aqui", domo: "escudo em área", bencao: "cura e limpa 1 efeito", canto: "+1 ação e +2 passos",
  manto: "fica invisível", espelho: "reflete o próximo", revelar: "revela ocultos", ressurgir: "levanta o aliado",
  raizes: "prende no chão", invocar: "invoca o lobo espiritual", pocao: "efeito da poção", oleo: "arma em chamas",
};

const semAcento = (t: string): string => [...t.normalize("NFD")]
  .filter((c) => c.charCodeAt(0) < 0x300 || c.charCodeAt(0) > 0x36f).join("").toLowerCase().trim();
const POR_NOME = new Map(Object.entries(FICHAS_V3).map(([id, f]) => [semAcento(f.nome), Number(id)]));

/** Id da carta pelo nome (a mensagem `jogada` dos outros traz só o nome). */
export function cartaPorNome(nome: string | undefined | null): number | null {
  return nome ? POR_NOME.get(semAcento(nome)) ?? null : null;
}

/** Ficha de uma jogada: pelo id (se vier) ou pelo nome. */
export function fichaDa(carta_id: number | null | undefined, nome?: string | null): FichaV3 | null {
  const id = carta_id ?? cartaPorNome(nome);
  return id !== null && id !== undefined ? FICHAS_V3[id] ?? null : null;
}

/** Item com o padrão da ficha (cena de teste): o que o servidor da v3 manda no JSON do Item. */
export function comPadrao(it: Item): Item {
  if (it.padrao) return it;
  const f = FICHAS_V3[it.carta_id];
  if (!f) return it;
  return { ...it, padrao: f.padrao, padrao_params: f.params ?? {}, alcance: f.alcance };
}

/** Item sem `padrao` no JSON (o mochila.py ainda não manda c.padrao/c.padrao_params no Item: pedido
 *  de contrato aberto desde a onda 1): arma E consumível. No servidor os dois já passam pelo padrão
 *  (golpes.tem_padrao → padroes.py; 22_itens_v3.sql dá padrão a Lança de Gelo, Bola de Fogo, Raio,
 *  Chuva, Sopro, Muralha, Barreira…), então a prévia usa a ficha. O alcance continua o do servidor. */
export function completarPadroes(m: Mochila): Mochila {
  const falta = (i: Item): boolean => !i.padrao && (i.tipo_item === "ARMA" || i.tipo_item === "CONSUMIVEL") && !!FICHAS_V3[i.carta_id];
  if (!m.itens.some(falta)) return m;
  return { ...m, itens: m.itens.map((i) => {
    const f = FICHAS_V3[i.carta_id];
    return falta(i) ? { ...i, padrao: f.padrao, padrao_params: f.params ?? {} } : i;
  }) };
}
