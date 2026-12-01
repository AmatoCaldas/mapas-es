/** Miniatura de região desenhada com os próprios tiles do jogo, para quando ui/regiao_<id>.png
 *  (pacote F2) ainda não existe: um recorte 4×4 isométrico do mapa da região e um morador. */
import { MEIA_A, MEIA_L } from "../iso";

const LADO = 4;
const BASE_REGIAO: Record<number, number> = { 1: 1, 2: 3, 3: 2, 4: 4 };   // Grama, Lama, Areia, Neve (02_carga.sql)
const MORADOR: Record<number, string> = { 1: "goblin", 2: "slime", 3: "escorpiao", 4: "yeti" };
const imagens = new Map<string, Promise<HTMLImageElement>>();

function carregar(src: string): Promise<HTMLImageElement> {
  if (!imagens.has(src)) {
    imagens.set(src, new Promise((ok, falha) => {
      const img = new Image();
      img.onload = () => ok(img);
      img.onerror = falha;
      img.src = src;
    }));
  }
  return imagens.get(src)!;
}

/** Mesma regra de obstáculos da carga do curso: água e pedra em posições pseudoaleatórias. */
function terreno(r: number, x: number, y: number): number {
  if ((x * x + 3 * y + 5 * r) % 17 === 0) return 5;
  if ((2 * x + y * y + 3 * r) % 19 === 0) return 6;
  return BASE_REGIAO[r] ?? 1;
}

export async function desenharMiniatura(canvas: HTMLCanvasElement, regiaoId: number): Promise<void> {
  const g = canvas.getContext("2d")!;
  canvas.width = 144;
  canvas.height = 96;
  g.imageSmoothingEnabled = false;
  try {
    const [tiles, morador] = await Promise.all([
      carregar("/assets/terreno.png"), carregar(`/assets/personagens/${MORADOR[regiaoId] ?? "goblin"}.png`)]);
    const ox = canvas.width / 2, oy = 14;
    for (let s = 0; s < LADO * 2 - 1; s++) {                  // de trás para a frente (profundidade x+y)
      for (let x = 0; x < LADO; x++) {
        const y = s - x;
        if (y < 0 || y >= LADO) continue;
        const t = terreno(regiaoId, x + 9, y + 6);
        g.drawImage(tiles, (t - 1) * 32, 0, 32, 32, ox + (x - y) * MEIA_L - 16, oy + (x + y) * MEIA_A, 32, 32);
      }
    }
    g.drawImage(morador, 0, 0, 32, 32, ox - 16, oy + 2 * MEIA_A * 2 - 18, 32, 32);
  } catch {
    canvas.classList.add("falhou");                         // nem os tiles: fica o degradê do CSS
  }
}
