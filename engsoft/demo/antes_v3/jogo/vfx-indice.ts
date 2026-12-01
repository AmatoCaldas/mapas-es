/** Índice das faixas de efeito visual (public/assets/vfx/indice.json, gerado pela arte do pacote R).
 *  Copiado aqui para a cena carregar tudo no preload sem buscar o JSON; o teste node
 *  (visual-golpe.teste.mjs) confere que esta cópia bate com o arquivo. Puro, sem Phaser. */

export interface FaixaVfx {
  /** Lado do quadro em px (32 ou 64). */
  quadro: number;
  quadros: number;
  fps: number;
  loop: boolean;
  /** Pixel do quadro que vai no centro do tile. */
  centro: [number, number];
  /** Direcionais: ponto de origem do golpe (o sprite é desenhado apontando para a direita); nos
   *  pré-girados, também o centro do giro. */
  pivo?: [number, number];
  /** Desenhado para a direita: o cliente gira o sprite para a direção do golpe. */
  direcao?: "direita";
  /** Pré-girados (projéteis): uma sequência de `quadros` por ângulo (graus, horário na tela, 0 =
   *  direita), na ordem da lista. O cliente escolhe a mais perto em vez de girar (que serrilharia). */
  angulos?: number[];
}

/** 16 direções em inclinações limpas para o pixel (0, ½, 1, 2): as 8 do grid isométrico e as do meio. */
const ANGULOS_LIMPOS = [0, 26.57, 45, 63.43, 90, 116.57, 135, 153.43, 180, 206.57, 225, 243.43, 270, 296.57, 315, 333.43];

export const VFX: Record<string, FaixaVfx> = {
  explosao: { quadro: 32, quadros: 8, fps: 14, loop: false, centro: [16, 16] },
  chamas_chao: { quadro: 32, quadros: 4, fps: 8, loop: true, centro: [16, 16] },
  gelo_chao: { quadro: 32, quadros: 1, fps: 1, loop: false, centro: [16, 16] },
  raio: { quadro: 32, quadros: 6, fps: 14, loop: false, centro: [16, 26] },
  corrente: { quadro: 32, quadros: 4, fps: 16, loop: true, centro: [16, 16], pivo: [0, 16], direcao: "direita" },
  muralha: { quadro: 32, quadros: 1, fps: 1, loop: false, centro: [16, 16] },
  fumaca: { quadro: 32, quadros: 4, fps: 6, loop: true, centro: [16, 16] },
  domo: { quadro: 64, quadros: 6, fps: 10, loop: false, centro: [32, 44] },
  teleporte: { quadro: 32, quadros: 8, fps: 14, loop: false, centro: [16, 27] },
  raizes: { quadro: 32, quadros: 4, fps: 10, loop: false, centro: [16, 26] },
  cura_area: { quadro: 32, quadros: 6, fps: 10, loop: false, centro: [16, 24] },
  espelho: { quadro: 32, quadros: 4, fps: 8, loop: true, centro: [16, 26] },
  varredura: { quadro: 64, quadros: 5, fps: 18, loop: false, centro: [32, 32], pivo: [32, 32], direcao: "direita" },
  giro: { quadro: 64, quadros: 6, fps: 18, loop: false, centro: [32, 38] },
  impacto: { quadro: 32, quadros: 4, fps: 16, loop: false, centro: [16, 16] },
  estocada: { quadro: 32, quadros: 4, fps: 18, loop: false, centro: [16, 16], pivo: [0, 16], direcao: "direita" },
  projetil_flecha: { quadro: 32, quadros: 1, fps: 1, loop: false, centro: [16, 16], pivo: [16, 16], angulos: ANGULOS_LIMPOS },
  projetil_magico: { quadro: 32, quadros: 4, fps: 12, loop: true, centro: [16, 16], pivo: [16, 16], angulos: ANGULOS_LIMPOS },
};

/** Índice, em `angulos` (graus), da direção pré-desenhada mais perto de um ângulo da tela em rad (atan2). */
export function direcaoMaisProxima(anguloRad: number, angulos: readonly number[]): number {
  const graus = (((anguloRad * 180) / Math.PI) % 360 + 360) % 360;
  let melhor = 0, menor = Infinity;
  angulos.forEach((a, i) => {
    const d = Math.abs(graus - a), volta = Math.min(d, 360 - d);
    if (volta < menor) { menor = volta; melhor = i; }
  });
  return melhor;
}

export type NomeVfx = keyof typeof VFX;
