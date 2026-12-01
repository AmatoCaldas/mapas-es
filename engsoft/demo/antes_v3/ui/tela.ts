/** Telas da interface: cada uma é um <section class="tela"> no <body>; só uma fica visível.
 *  Contrato da v2 (ARQUITETURA_V2.md): toda tela nova usa abrirTela, sem mexer no index.html. */
export function abrirTela(id: string, montar?: (raiz: HTMLElement) => void): HTMLElement {
  let raiz = document.getElementById(id);
  if (!raiz) {
    raiz = document.createElement("section");
    raiz.id = id;
    raiz.className = "tela";
    document.body.appendChild(raiz);
  }
  for (const t of document.querySelectorAll<HTMLElement>(".tela")) t.classList.toggle("oculta", t !== raiz);
  if (montar) {
    raiz.replaceChildren();
    montar(raiz);
  }
  return raiz;
}
