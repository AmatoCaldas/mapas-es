/** Pedaços de interface repetidos entre as telas (HTML em texto, no estilo do resto do cliente). */
import { esc } from "../html";
import { SPRITE_CLASSE } from "../tipos";

export const $ = <T extends HTMLElement = HTMLElement>(raiz: ParentNode, seletor: string): T => raiz.querySelector<T>(seletor)!;

/** Retrato animado de uma classe (folha 8×32 px do pacote de personagens). */
export function retratoHTML(classeId: number | null | undefined, tamanho = 64, estado: "" | "andando" | "atacando" = ""): string {
  const sprite = SPRITE_CLASSE[classeId ?? 1] ?? "guerreiro";
  return `<div class="retrato ${estado}" aria-hidden="true"
    style="--t:${tamanho}px;--sprite:url(/assets/personagens/${sprite}.png)"></div>`;
}

/** Cabeçalho das telas internas: voltar, título e um espaço para extras à direita. */
export function topoHTML(titulo: string, extras = ""): string {
  return `<header class="topo-tela">
    <button type="button" class="sec btn-voltar js-voltar" title="Voltar (Esc)">Voltar</button>
    <h1>${esc(titulo)}</h1><span class="espaco"></span>${extras}</header>`;
}

/** Logo em pixel art (F2); se a imagem não carregar, vira o letreiro em texto. */
export function logoHTML(classe = ""): string {
  return `<div class="logo ${classe}">
    <img class="logo-img" src="/assets/ui/logo.png" alt="" draggable="false">
    <h1 class="logo-texto">MAPAS</h1></div>`;
}

/** Imagens com alternativa: sem o arquivo (arte ainda não entregue), o pai ganha .sem-imagem. */
export function ligarImagens(raiz: ParentNode): void {
  for (const img of raiz.querySelectorAll<HTMLImageElement>("img")) {
    const falhar = () => img.parentElement?.classList.add("sem-imagem");
    if (img.complete && img.naturalWidth === 0) falhar();
    else img.addEventListener("error", falhar, { once: true });
  }
}

const DATA = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "short", year: "numeric" });
const DATA_HORA = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

export const formatarData = (iso: string | null | undefined): string => (iso ? DATA.format(new Date(iso)) : "—");
export const formatarDataHora = (iso: string | null | undefined): string => (iso ? DATA_HORA.format(new Date(iso)) : "—");
export const formatarNumero = (n: number): string => n.toLocaleString("pt-BR");

/** A sessão caiu (token vencido ou servidor reiniciado sem segredo fixo). */
export const sessaoExpirada = (erro: unknown): boolean => (erro as Error)?.message?.startsWith("Sessão") ?? false;
