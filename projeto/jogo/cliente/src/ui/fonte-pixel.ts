/** Tamanhos da fonte pixel dos títulos (--fp1 … --fp4 no :root): cada px da fonte cai num inteiro de px
 *  físicos (pixel-tela.ts), então a letra sai nítida a 100%, 125% ou 2,625×. O CSS usa var(--fp1) etc.
 *  no lugar do font-size; os valores do :root em base.css são os de 100%, até isto rodar. */
import { tamanhoFontePixel } from "../pixel-tela";
import { aoMudarDpr } from "./dpr";

/** --fp1 … --fp4: 1, 2, 3 e 4 px de CSS por px da fonte (antes de arredondar para o px físico). */
const ESCALAS = [1, 2, 3, 4];

function aplicar(): void {
  const raiz = document.documentElement.style;
  ESCALAS.forEach((escala, i) => raiz.setProperty(`--fp${i + 1}`, `${tamanhoFontePixel(escala, window.devicePixelRatio)}px`));
}

export function ligarFontePixel(): void {
  aplicar();
  aoMudarDpr(aplicar);
}
