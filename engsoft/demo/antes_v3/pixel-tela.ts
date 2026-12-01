/** Pixel art alinhada aos pixels físicos da tela. Ampliar a arte por um fator quebrado (2,5×, ou o
 *  2× do jogo esticado de novo pelo navegador numa tela a 125%) faz uns pixels saírem com 2 px e
 *  outros com 3: o sprite entorta e tremula ao mover a câmera. Por isso cada px do canvas cai em k×k
 *  px físicos (k inteiro, 1 quando cabe no limite) e todo zoom é um inteiro de px do canvas por px
 *  da arte. Puro, sem DOM: testado em pixel-tela.teste.mjs. */

/** Zoom "de projeto" da câmera, em px de CSS por px da arte; o aplicado é o inteiro mais perto. */
export const ZOOM_CSS = { inicial: 2.5, inicialCelular: 2.1, min: 1.2, max: 5 } as const;

/** Teto de px do canvas (GPU de celular). Passou: cada px do canvas vira k×k px físicos, com k
 *  inteiro, e a arte continua com todos os pixels do mesmo tamanho. */
export const LIMITE_PX_CANVAS = { normal: 4_200_000, celular: 1_600_000, economico: 500_000 } as const;
const K_MAXIMO = 8;
/** Pinça e trackpad acumulam um zoom contínuo; só troca de inteiro a esta distância (sem pisca-pisca). */
const HISTERESE = 0.6;
/** Erro de ponto flutuante: 1920 / 480 tem que dar 4, não 4,000…1 (que subiria para 5). */
const EPSILON = 1e-9;

const prender = (v: number, min: number, max: number): number => Math.min(max, Math.max(min, v));
/** Inteiro mais perto; no empate desce (2,5 → 2: na dúvida, mais mapa à vista). */
const arredondar = (v: number): number => Math.ceil(v - 0.5);

/** px do canvas por px de CSS: o devicePixelRatio dividido pelo menor k inteiro que põe o canvas
 *  (larguraCss × alturaCss em px físicos / k²) dentro de `limitePx`. */
export function resolucaoCanvas(dpr: number, larguraCss: number, alturaCss: number, limitePx: number): number {
  const d = Number.isFinite(dpr) && dpr > 0 ? dpr : 1;
  const fisicos = Math.max(1, larguraCss * alturaCss) * d * d;
  let k = 1;
  while (fisicos / (k * k) > limitePx && k < K_MAXIMO) k++;
  return d / k;
}

export interface TamanhoCanvas { largura: number; altura: number; larguraCss: number; alturaCss: number; }

/** Canvas em px físicos e o tamanho de CSS em que cada px dele cai em exatamente 1 px do aparelho. */
export function tamanhoCanvas(larguraCss: number, alturaCss: number, res: number): TamanhoCanvas {
  const largura = Math.max(1, Math.round(larguraCss * res));
  const altura = Math.max(1, Math.round(alturaCss * res));
  return { largura, altura, larguraCss: largura / res, alturaCss: altura / res };
}

export interface FaixaZoom { min: number; max: number; }

/** Zooms permitidos (px do canvas por px da arte): dos inteiros mais perto de ZOOM_CSS.min e .max. */
export function faixaZoom(res: number): FaixaZoom {
  const min = Math.max(1, arredondar(ZOOM_CSS.min * res));
  return { min, max: Math.max(min, arredondar(ZOOM_CSS.max * res)) };
}

/** O inteiro mais perto de um zoom em px de CSS, dentro da faixa. */
export function zoomInteiro(zoomCss: number, res: number, faixa: FaixaZoom = faixaZoom(res)): number {
  return prender(arredondar(zoomCss * res), faixa.min, faixa.max);
}

/** `n` é o zoom aplicado (inteiro); `alvo` acumula a pinça e o trackpad, que são contínuos. */
export interface EstadoZoom { n: number; alvo: number; }

/** Um gesto de zoom. Degrau (dente da roda) anda um inteiro; o contínuo troca de inteiro com histerese. */
export function passoZoom(z: EstadoZoom, fator: number, degrau: boolean, faixa: FaixaZoom): EstadoZoom {
  if (!(fator > 0) || fator === 1) return z;
  if (degrau) {
    const n = prender(z.n + (fator > 1 ? 1 : -1), faixa.min, faixa.max);
    return { n, alvo: n };
  }
  const alvo = prender(z.alvo * fator, faixa.min, faixa.max);    // preso: voltar não exige desfazer excesso
  const n = Math.abs(alvo - z.n) >= HISTERESE ? arredondar(alvo) : z.n;
  return { n, alvo };
}

/** A resolução mudou (outro monitor, zoom do navegador): o mesmo tamanho na tela, em inteiro. */
export function zoomNaNovaResolucao(n: number, resAntes: number, resDepois: number): EstadoZoom {
  const faixa = faixaZoom(resDepois);
  const novo = prender(arredondar((n * resDepois) / resAntes), faixa.min, faixa.max);
  return { n: novo, alvo: novo };
}

export interface Enquadramento { escala: number; largura: number; altura: number; esquerda: number; topo: number; }

/** Imagem de L×A px cobrindo a tela num múltiplo inteiro de px físicos, centralizada (a sobra é
 *  cortada). Medidas em px de CSS; a posição cai num px físico inteiro. */
export function cobrirInteiro(larguraCss: number, alturaCss: number, res: number, l: number, a: number): Enquadramento {
  const larguraFisica = larguraCss * res, alturaFisica = alturaCss * res;
  const escala = Math.max(1, Math.ceil(Math.max(larguraFisica / l, alturaFisica / a) - EPSILON));
  return {
    escala,
    largura: (l * escala) / res,
    altura: (a * escala) / res,
    esquerda: Math.round((larguraFisica - l * escala) / 2) / res,
    topo: Math.round((alturaFisica - a * escala) / 2) / res,
  };
}

/** 1 em da fonte pixel dos títulos (Jersey 10) em px da grade dela: 1400 unidades por em, pixel de 75. */
export const GRADE_FONTE_PIXEL = 1400 / 75;

/** font-size (px de CSS) em que cada px da fonte pixel vira um inteiro de px físicos, o mais perto de
 *  `escala` px de CSS por px da fonte (nunca menos de 1 px físico). Fora disso o navegador borra a letra. */
export function tamanhoFontePixel(escala: number, dpr: number): number {
  const d = Number.isFinite(dpr) && dpr > 0 ? dpr : 1;
  return (GRADE_FONTE_PIXEL * Math.max(1, arredondar(escala * d))) / d;
}

/** Lado dos ícones de item no mundo (no chão, saltando, passando de mão): 16×16 em 1× inteiro
 *  (public/assets/itens_chao, arte/itens_chao.py). Encolher o sprite da mochila perdia pixels. */
export const LADO_ICONE_MUNDO = 16;
