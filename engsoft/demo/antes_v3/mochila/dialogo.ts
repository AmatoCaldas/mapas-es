import { esc } from "../html";

/** Diálogos pequenos (confirmar descarte, empilhar ou combinar). Enter confirma, Esc cancela. */

export interface Opcao { valor: string; rotulo: string; perigo?: boolean; principal?: boolean; }

export function escolher(titulo: string, texto: string, opcoes: Opcao[]): Promise<string | null> {
  return new Promise((resolver) => {
    const antes = document.activeElement as HTMLElement | null;      // o foco volta para onde estava ao fechar
    const fundo = document.createElement("div");
    fundo.className = "mc-dialogo-fundo";
    fundo.innerHTML = `<div class="mc-dialogo" role="dialog" aria-modal="true" aria-label="${esc(titulo)}">
      <h3>${esc(titulo)}</h3>${texto ? `<p>${texto}</p>` : ""}<div class="mc-dialogo-botoes"></div></div>`;
    const botoes = fundo.querySelector(".mc-dialogo-botoes")!;
    const fechar = (valor: string | null) => {
      window.removeEventListener("keydown", tecla, true);
      fundo.classList.add("saindo");
      if (antes?.isConnected) antes.focus({ preventScroll: true });
      setTimeout(() => fundo.remove(), 120);
      resolver(valor);
    };
    const tecla = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); fechar(null); }
    };
    for (const o of [...opcoes, { valor: "", rotulo: "Cancelar" } as Opcao]) {
      const b = document.createElement("button");
      b.textContent = o.rotulo;
      b.className = o.valor === "" ? "fraco" : o.perigo ? "mc-perigo" : "";
      b.onclick = () => fechar(o.valor || null);
      botoes.appendChild(b);
    }
    fundo.addEventListener("pointerdown", (e) => { if (e.target === fundo) fechar(null); });
    window.addEventListener("keydown", tecla, true);
    document.body.appendChild(fundo);
    const foco = opcoes.findIndex((o) => o.principal);
    (botoes.children[Math.max(0, foco)] as HTMLButtonElement).focus();
  });
}

export async function confirmar(titulo: string, texto: string, rotuloOk: string, perigo = true): Promise<boolean> {
  return (await escolher(titulo, texto, [{ valor: "ok", rotulo: rotuloOk, perigo, principal: true }])) === "ok";
}
