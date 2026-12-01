/** Aviso curto no canto da tela (ex.: "Som desligado" ao apertar M), fora do HUD da partida. */
const DURACAO_MS = 1600;
let relogio = 0;

export function avisar(texto: string): void {
  let el = document.getElementById("aviso-flutuante");
  if (!el) {
    el = document.createElement("div");
    el.id = "aviso-flutuante";
    el.setAttribute("role", "status");
    document.body.appendChild(el);
  }
  el.textContent = texto;
  el.classList.remove("some");
  void el.offsetWidth;                       // reinicia a animação de entrada
  el.classList.add("visivel");
  window.clearTimeout(relogio);
  relogio = window.setTimeout(() => el!.classList.replace("visivel", "some"), DURACAO_MS);
}
