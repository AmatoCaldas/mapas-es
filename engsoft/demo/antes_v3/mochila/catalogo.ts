import { apiMochila } from "../api";
import type { Item, ItemChao } from "../tipos";
import { RECEITAS_PADRAO, receitaDe, type Receita } from "./regras";

/** Uma carta-item do catálogo: tudo do Item menos o que é da instância. */
export type CartaItem = Omit<Item, "id" | "girado" | "local" | "x" | "y" | "quantidade" | "nivel" | "em_risco" | "rotacao" | "celulas">;

export interface Catalogo { cartas: Map<number, CartaItem>; receitas: Receita[]; }

let cache: Promise<Catalogo> | null = null;
let atual: Catalogo = { cartas: new Map(), receitas: RECEITAS_PADRAO };

/** Normaliza o que vier de GET /api/catalogo/itens (aceita `id` ou `carta_id`). */
export function montarCatalogo(bruto: { cartas?: Record<string, unknown>[]; receitas?: Receita[] }): Catalogo {
  const cartas = new Map<number, CartaItem>();
  for (const c of bruto.cartas ?? []) {
    const carta = { ...c, carta_id: Number(c.carta_id ?? c.id) } as unknown as CartaItem;
    cartas.set(carta.carta_id, carta);
  }
  return { cartas, receitas: bruto.receitas?.length ? bruto.receitas : RECEITAS_PADRAO };
}

/** Carrega uma vez; se falhar, segue com o catálogo vazio (itens do chão viram 1×1). */
export function carregarCatalogo(fonte: () => Promise<Catalogo> = async () => montarCatalogo(await apiMochila.catalogo())):
  Promise<Catalogo> {
  if (!cache) {
    cache = fonte().then((c) => (atual = c)).catch((e) => {
      console.warn("catálogo de itens indisponível:", e);
      cache = null;
      return atual;
    });
  }
  return cache;
}

/** Catálogo já carregado (síncrono; pode estar vazio no primeiro instante). */
export function catalogo(): Catalogo { return atual; }

/** Receita que gasta 2 da mesma pilha (ex.: Erva Verde ×2 → Mistura Verde): nome do resultado, ou null. */
export function combinacaoDaPilha(it: Pick<Item, "carta_id" | "quantidade">): string | null {
  const r = it.quantidade >= 2 ? receitaDe(atual.receitas, it.carta_id, it.carta_id) : null;
  return r ? atual.cartas.get(r.resultado)?.nome ?? "item novo" : null;
}

/** Troca o catálogo inteiro (usado pelo mock). */
export function definirCatalogo(c: Catalogo): void { atual = c; cache = Promise.resolve(c); }

/** Item do chão → Item completo (formato, valores), para flutuar na grade. */
export function itemDoChao(ic: ItemChao): Item {
  const carta = atual.cartas.get(ic.carta_id);
  const base: CartaItem = carta ?? {
    carta_id: ic.carta_id, nome: ic.nome, descricao: "", categoria: "SUPORTE", tipo_item: "CONSUMIVEL",
    raridade: ic.raridade, icone: ic.icone, largura: 1, altura: 1, empilha: 1, valor: 0, alcance: 0, area: 0,
    municao: null, efeito: null, preco: 0,
  };
  return { ...base, id: ic.id, nome: ic.nome, icone: ic.icone, raridade: ic.raridade, girado: false, rotacao: 0, celulas: [],
    local: "CHAO", x: null, y: null, quantidade: ic.quantidade, nivel: 0, em_risco: true };
}
