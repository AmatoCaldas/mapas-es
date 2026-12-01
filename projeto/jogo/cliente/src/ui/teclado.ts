/** Teclado: atalhos da tela atual (Esc, setas…), atalhos globais (M = som, F = tela cheia)
 *  e navegação por setas em listas e grupos de escolha. */
import { som } from "../audio";
import { avisar } from "./aviso";

export type Atalhos = Record<string, (ev: KeyboardEvent) => void>;

let atuais: Atalhos = {};
let iniciado = false;

/** Troca os atalhos da tela visível (cada tela chama ao abrir; {} na partida). */
export function definirAtalhos(atalhos: Atalhos): void {
  atuais = atalhos;
}

function digitando(alvo: EventTarget | null): boolean {
  if (!(alvo instanceof HTMLElement)) return false;
  if (alvo instanceof HTMLInputElement) return !["range", "checkbox", "radio", "button"].includes(alvo.type);
  return alvo instanceof HTMLTextAreaElement || alvo instanceof HTMLSelectElement || alvo.isContentEditable;
}

export function alternarTelaCheia(): void {
  if (document.fullscreenElement) void document.exitFullscreen();
  else void document.documentElement.requestFullscreen?.().catch(() => { /* recusado pelo navegador */ });
}

const GLOBAIS: Atalhos = {
  m: () => avisar(som.alternarMudo() ? "Som desligado" : "Som ligado"),
  f: () => alternarTelaCheia(),
};

export function iniciarTeclado(): void {
  if (iniciado) return;
  iniciado = true;
  window.addEventListener("keydown", (ev) => {
    if (ev.defaultPrevented || ev.ctrlKey || ev.metaKey || ev.altKey || ev.repeat && ev.key === "Escape") return;
    const tecla = ev.key.length === 1 ? ev.key.toLowerCase() : ev.key;
    if (digitando(ev.target) && tecla !== "Escape") return;
    const acao = atuais[tecla] ?? GLOBAIS[tecla];
    if (!acao) return;
    ev.preventDefault();
    acao(ev);
  });
}

const PROXIMO: Record<string, number> = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 };

/** Setas movem o foco entre os itens (com volta ao início); Home/End vão às pontas. */
export function navegarComSetas(container: HTMLElement, seletor: string, focarAoPassar = false): void {
  const itens = () => [...container.querySelectorAll<HTMLElement>(seletor)].filter((el) => !el.hasAttribute("disabled"));
  container.addEventListener("keydown", (ev) => {
    const lista = itens();
    const i = lista.indexOf(document.activeElement as HTMLElement);
    let destino: HTMLElement | undefined;
    if (ev.key in PROXIMO) destino = lista[(i + PROXIMO[ev.key] + lista.length) % lista.length];
    else if (ev.key === "Home") destino = lista[0];
    else if (ev.key === "End") destino = lista[lista.length - 1];
    if (!destino) return;
    ev.preventDefault();
    destino.focus();
  });
  if (focarAoPassar) {
    container.addEventListener("mouseover", (ev) => {
      const el = (ev.target as HTMLElement).closest<HTMLElement>(seletor);
      if (el && el !== document.activeElement && !el.hasAttribute("disabled")) el.focus({ preventScroll: true });
    });
  }
}

/** Grupo de escolha única (role="radiogroup" com filhos role="radio" data-valor):
 *  clique ou setas escolhem; só o marcado entra na ordem do Tab (roving tabindex). */
export function grupoEscolha(grupo: HTMLElement, aoEscolher: (valor: string) => void): (valor: string) => void {
  const opcoes = () => [...grupo.querySelectorAll<HTMLElement>('[role="radio"]')];
  const marcar = (valor: string, avisar: boolean) => {
    for (const o of opcoes()) {
      const sim = o.dataset.valor === valor;
      o.setAttribute("aria-checked", String(sim));
      o.tabIndex = sim ? 0 : -1;
    }
    if (avisar) aoEscolher(valor);
  };
  grupo.addEventListener("click", (ev) => {
    const o = (ev.target as HTMLElement).closest<HTMLElement>('[role="radio"]');
    if (o && grupo.contains(o) && o.getAttribute("aria-disabled") !== "true") marcar(o.dataset.valor!, true);
  });
  grupo.addEventListener("keydown", (ev) => {
    if (!(ev.key in PROXIMO)) return;
    const lista = opcoes().filter((o) => o.getAttribute("aria-disabled") !== "true");
    const i = lista.indexOf(document.activeElement as HTMLElement);
    const destino = lista[(i + PROXIMO[ev.key] + lista.length) % lista.length];
    ev.preventDefault();
    destino.focus();
    marcar(destino.dataset.valor!, true);
    som.tocar("hover");
  });
  const marcado = opcoes().find((o) => o.getAttribute("aria-checked") === "true") ?? opcoes()[0];
  if (marcado) marcar(marcado.dataset.valor!, false);
  return (valor) => marcar(valor, false);
}
