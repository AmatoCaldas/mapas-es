/** Toque na mochila (celular e tablet): o toque longo pega a peça sem brigar com a rolagem da tela,
 *  a barra de ações aparece durante o arraste (Girar, Descartar, Cancelar) e a tela rola sozinha
 *  quando a peça chega perto da borda. O fluxo de arrastar em si fica no Organizador (arraste.ts). */

export const TOQUE_LONGO_MS = 300;
/** Mexer mais que isto antes do toque longo é rolagem (ou toque que escorregou): não pega a peça. */
export const TOLERANCIA_PX = 10;
/** No toque a peça vai acima do dedo, para enxergar onde ela cai. */
export const ACIMA_DO_DEDO_PX = 72;
const BORDA_ROLAGEM_PX = 56;
const FRACAO_FAIXA = 0.12;
const ROLAGEM_MAX_PX = 14;
/** No toque a peça precisa ficar este tempo na borda antes de rolar: passar pela faixa a caminho
 *  da 2ª linha da grade (celular deitado) não tira a mochila do lugar. */
export const ESPERA_BORDA_TOQUE_MS = 260;

export interface Ponto { x: number; y: number; }

const distancia = (a: Ponto, b: Ponto) => Math.abs(a.x - b.x) + Math.abs(a.y - b.y);

/** Espera o toque longo num elemento. Mexeu antes = rolagem (desiste); soltou antes = toque simples. */
export function esperarToqueLongo(ev: PointerEvent, alvo: HTMLElement, aoSegurar: (p: Ponto) => void, aoTocar: () => void): void {
  const id = ev.pointerId;
  const inicio = { x: ev.clientX, y: ev.clientY };
  let ultimo = inicio;
  alvo.classList.add("mc-pressionando");
  const fim = () => {
    clearTimeout(timer);
    window.removeEventListener("pointermove", mover);
    window.removeEventListener("pointerup", soltar);
    window.removeEventListener("pointercancel", cancelar);
    alvo.classList.remove("mc-pressionando");
  };
  const timer = window.setTimeout(() => { fim(); aoSegurar(ultimo); }, TOQUE_LONGO_MS);
  const mover = (e: PointerEvent) => {
    if (e.pointerId !== id) return;
    ultimo = { x: e.clientX, y: e.clientY };
    if (distancia(inicio, ultimo) > TOLERANCIA_PX) fim();
  };
  const soltar = (e: PointerEvent) => {
    if (e.pointerId !== id) return;
    fim();
    if (distancia(inicio, { x: e.clientX, y: e.clientY }) <= TOLERANCIA_PX) aoTocar();
  };
  const cancelar = (e: PointerEvent) => { if (e.pointerId === id) fim(); };     // o navegador começou a rolar
  window.addEventListener("pointermove", mover);
  window.addEventListener("pointerup", soltar);
  window.addEventListener("pointercancel", cancelar);
}

/** Bloqueia a rolagem nativa enquanto `segurando()`. O ouvinte fica ligado desde já (não passivo):
 *  o navegador só deixa cancelar o touchmove de um gesto que começou com ele registrado. */
export function travarRolagemDuranteArraste(el: HTMLElement, segurando: () => boolean): void {
  el.addEventListener("touchmove", (e) => { if (segurando() && e.cancelable) e.preventDefault(); }, { passive: false });
}

/** Vibração curta ao pegar (Android); em quem não tem, não faz nada. */
export function vibrar(ms = 12): void {
  try { navigator.vibrate?.(ms); } catch { /* sem vibração */ }
}

export interface AcoesBarraToque {
  girar(): void;
  descartar: { rotulo: string; fazer(): void } | null;
  cancelar(): void;
}

/** Barra presa embaixo da tela enquanto há uma peça na mão pelo toque (dá para usar com o mesmo dedo
 *  depois de soltar, ou com outro dedo durante o arraste). */
export function criarBarraToque(a: AcoesBarraToque): HTMLElement {
  const barra = document.createElement("div");
  barra.className = "mc-barra-toque";
  barra.setAttribute("role", "toolbar");
  barra.setAttribute("aria-label", "Peça na mão");
  const botao = (rotulo: string, classe: string, fazer: () => void) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = classe;
    b.innerHTML = rotulo;
    // pointerdown já basta: no arraste com dois dedos o clique pode nem chegar
    b.addEventListener("pointerdown", (e) => { e.preventDefault(); e.stopPropagation(); fazer(); });
    b.addEventListener("click", (e) => { if (e.detail === 0) fazer(); });        // teclado / leitor de tela
    return b;
  };
  barra.append(botao(`<span aria-hidden="true">⟳</span> Girar`, "mc-bt-girar", a.girar));
  if (a.descartar) barra.append(botao(`<span aria-hidden="true">✕</span> ${a.descartar.rotulo}`, "mc-bt-descartar mc-perigo", a.descartar.fazer));
  barra.append(botao("Cancelar", "mc-bt-cancelar fraco", a.cancelar));
  const dica = document.createElement("p");
  dica.className = "mc-barra-toque-dica";
  barra.prepend(dica);
  return barra;
}

export function dicaBarraToque(barra: HTMLElement | null, texto: string): void {
  const p = barra?.querySelector(".mc-barra-toque-dica");
  if (p) p.textContent = texto;
}

/** Contêiner que rola (a tela do Acampamento, o painel da partida no celular). */
export function conteinerRolavel(el: HTMLElement | null): HTMLElement | null {
  for (let at = el; at && at !== document.body; at = at.parentElement) {
    const s = getComputedStyle(at);
    if (/(auto|scroll)/.test(s.overflowY) && at.scrollHeight > at.clientHeight + 1) return at;
  }
  return null;
}

/** Faixa da borda que rola: 56 px, menos em tela baixa (celular deitado, 390 px de altura → 47 px),
 *  onde a faixa de 56 px em cima e embaixo (mais a barra de toque) comia metade da área útil. */
export function faixaDaBorda(alturaJanela: number): number {
  return Math.max(24, Math.min(BORDA_ROLAGEM_PX, Math.round(alturaJanela * FRACAO_FAIXA)));
}

/** Passo de rolagem (px, negativo sobe) para o ponto `y`: 0 fora das faixas. Puro (testado em mochila.teste.mjs). */
export function passoNaBorda(y: number, alturaJanela: number, reservaEmbaixo = 0): number {
  const faixa = faixaDaBorda(alturaJanela);
  const baixo = alturaJanela - reservaEmbaixo;
  let passo = 0;
  if (y < faixa) passo = -((faixa - y) / faixa) * ROLAGEM_MAX_PX;
  else if (y > baixo - faixa) passo = ((y - (baixo - faixa)) / faixa) * ROLAGEM_MAX_PX;
  return Math.max(-ROLAGEM_MAX_PX, Math.min(ROLAGEM_MAX_PX, passo));
}

/** Rola um pouco se o ponto está perto da borda de cima/baixo da tela, só no sentido em que a peça vinha
 *  andando (`direcao` −1 sobe, 1 desce): pegar algo perto da borda não sai rolando sozinho. Devolve se rolou. */
export function rolarNaBorda(conteiner: HTMLElement | null, y: number, reservaEmbaixo = 0, direcao = 0): boolean {
  if (!conteiner) return false;
  const passo = passoNaBorda(y, window.innerHeight, reservaEmbaixo);
  if (!passo || Math.sign(passo) !== direcao) return false;
  const antes = conteiner.scrollTop;
  conteiner.scrollTop = antes + passo;
  return conteiner.scrollTop !== antes;
}
