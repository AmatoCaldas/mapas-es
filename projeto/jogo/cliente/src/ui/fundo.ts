/** Fundo animado das telas de menu: uma cena em pixel art de 480×270 desenhada num canvas
 *  e ampliada (pixelated) num múltiplo inteiro de px físicos, cobrindo a tela (pixel-tela.ts).
 *  Usa ui/fundo_menu.png (pacote F2) quando existir; sem ela, pinta
 *  uma noite procedural — céu pontilhado, lua, montanhas, pinheiros e uma fogueira de acampamento.
 *  Por cima: vaga-lumes, brasas e névoa, com parallax leve seguindo o mouse. */
import { aoMudarConfig, menosMovimento } from "../config";
import { cobrirInteiro } from "../pixel-tela";
import { aoMudarDpr } from "./dpr";

const L = 480, A = 270;                 // resolução interna (16:9)
const MARGEM = 8;                        // folga lateral das camadas para o parallax
const QUADRO_MS = 1000 / 30;             // 30 qps bastam para pixel art e poupam a CPU
const FOGUEIRA = { x: 318, y: 240 };    // y é acertado pela altura do chão em pintarFrente
const COR = {
  ceu: ["#100d1b", "#151126", "#1b1531", "#221a3c", "#2b2047", "#352650", "#43294f"],
  lua: "#f3ead6", luaSombra: "#d6c39b", halo: "#3d2f5e",
  longe: "#2a2246", longeBorda: "#3a305e", meio: "#1d1830", meioBorda: "#28203f", perto: "#0f0c17",
  barraca: "#2b2140", barracaLuz: "#5a3a4a",
  chama: ["#fff3b0", "#ffd27a", "#f5a13a", "#ff7a3c", "#c0304a"],
};
// matriz de Bayer 4×4: transição pontilhada entre as faixas do céu, bem pixel art
const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((v) => (v + 0.5) / 16);

interface Particula { x: number; y: number; vx: number; vy: number; vida: number; max: number; fase: number; }

function aleatorio(semente: number): () => number {                // mulberry32: cena igual a cada carga
  return () => {
    semente = (semente + 0x6d2b79f5) | 0;
    let t = Math.imul(semente ^ (semente >>> 15), 1 | semente);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function camada(largura = L + MARGEM * 2, altura = A): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const c = document.createElement("canvas");
  c.width = largura;
  c.height = altura;
  return [c, c.getContext("2d")!];
}

function pintarCeu(rnd: () => number): HTMLCanvasElement {
  const [c, g] = camada();
  const faixas = COR.ceu.length - 1;
  for (let y = 0; y < A; y++) {
    const t = (y / (A * 0.78)) * faixas;
    for (let x = 0; x < c.width; x++) {
      const i = Math.min(faixas, Math.floor(t) + ((t % 1) > BAYER[(y % 4) * 4 + (x % 4)] ? 1 : 0));
      g.fillStyle = COR.ceu[i];
      g.fillRect(x, y, 1, 1);
    }
  }
  for (let i = 0; i < 110; i++) {                        // estrelas fixas
    const x = Math.floor(rnd() * c.width), y = Math.floor(rnd() * A * 0.55);
    g.fillStyle = rnd() < 0.2 ? "#f3eee2" : "#8a84b0";
    g.fillRect(x, y, 1, 1);
  }
  const lx = 330, ly = 44;                               // lua com halo pontilhado e crateras
  for (let dy = -30; dy <= 30; dy++) for (let dx = -30; dx <= 30; dx++) {
    const d = Math.hypot(dx, dy);
    if (d > 17 && d < 28 && ((dx + dy) & 1) === 0 && rnd() < 0.55 - (d - 17) / 24) {
      g.fillStyle = COR.halo; g.fillRect(lx + dx + MARGEM, ly + dy, 1, 1);
    }
    if (d <= 15) {
      g.fillStyle = dx + dy > 9 ? COR.luaSombra : COR.lua;
      g.fillRect(lx + dx + MARGEM, ly + dy, 1, 1);
    }
  }
  g.fillStyle = COR.luaSombra;
  for (const [cx, cy, r] of [[-5, -4, 3], [4, 3, 2], [-2, 7, 2], [6, -6, 1]]) g.fillRect(lx + cx + MARGEM, ly + cy, r, r);
  return c;
}

/** Perfil de serra: soma de senoides com degraus de 1 px (contorno pixelado, nada de anti-alias). */
function serra(c: HTMLCanvasElement, g: CanvasRenderingContext2D, base: number, amp: number, freqs: number[], cor: string, borda: string): number[] {
  const alturas: number[] = [];
  for (let x = 0; x < c.width; x++) {
    const y = Math.round(base + freqs.reduce((s, f, i) => s + Math.sin(x * f + i * 1.7) * amp / (i + 1), 0));
    alturas.push(y);
    g.fillStyle = borda; g.fillRect(x, y, 1, 1);
    g.fillStyle = cor; g.fillRect(x, y + 1, 1, A - y);
  }
  return alturas;
}

function pinheiro(g: CanvasRenderingContext2D, x: number, chao: number, alt: number, cor: string): void {
  g.fillStyle = cor;
  for (let i = 0; i < alt; i++) {
    const meia = Math.floor(((i % Math.max(3, Math.floor(alt / 3))) + i * 0.35) / 1.6);   // camadas em degrau
    g.fillRect(x - meia, chao - alt + i, meia * 2 + 1, 1);
  }
  g.fillRect(x, chao, 1, 2);
}

function pintarMontanhas(): HTMLCanvasElement {
  const [c, g] = camada();
  serra(c, g, 168, 16, [0.013, 0.031, 0.07], COR.longe, COR.longeBorda);
  return c;
}

function pintarColinas(rnd: () => number): HTMLCanvasElement {
  const [c, g] = camada();
  const chao = serra(c, g, 204, 9, [0.021, 0.05], COR.meio, COR.meioBorda);
  for (let x = 4; x < c.width; x += 5 + Math.floor(rnd() * 9)) {
    if (rnd() < 0.72) pinheiro(g, x, chao[x] + 2, 10 + Math.floor(rnd() * 14), COR.meio);
  }
  return c;
}

function pintarFrente(rnd: () => number): HTMLCanvasElement {
  const [c, g] = camada();
  const chao = serra(c, g, 244, 4, [0.03, 0.08], COR.perto, COR.perto);
  FOGUEIRA.y = chao[FOGUEIRA.x + MARGEM] - 1;
  for (const x of [6, 22, 40, 58, 448, 470, 492]) pinheiro(g, x, chao[x] + 4, 46 + Math.floor(rnd() * 26), COR.perto);
  const bx = FOGUEIRA.x + MARGEM - 46, by = chao[FOGUEIRA.x + MARGEM - 46] + 1;   // barraca
  for (let i = 0; i < 22; i++) {
    g.fillStyle = COR.barraca; g.fillRect(bx - i, by - 22 + i, i * 2 + 1, 1);
    g.fillStyle = COR.barracaLuz; g.fillRect(bx + i, by - 22 + i, 1, 1);        // lado iluminado pela fogueira
  }
  g.fillStyle = "#08060d"; g.fillRect(bx - 3, by - 9, 7, 9);
  return c;
}

class Cena {
  private canvas = document.createElement("canvas");
  private g = this.canvas.getContext("2d")!;
  private camadas: { img: CanvasImageSource; fator: number }[] = [];
  private imagem: HTMLImageElement | null = null;
  private brasas: Particula[] = [];
  private vagalumes: Particula[] = [];
  private estrelas: { x: number; y: number; fase: number }[] = [];
  private mouse = { x: 0, y: 0, alvoX: 0, alvoY: 0 };
  private t = 0;
  private ultimo = 0;
  private rodando = false;
  private visivel = true;
  private procedural = true;

  constructor(private raiz: HTMLElement) {
    this.canvas.width = L;
    this.canvas.height = A;
    this.canvas.setAttribute("aria-hidden", "true");
    raiz.appendChild(this.canvas);
    this.enquadrar();
    window.addEventListener("resize", () => this.enquadrar(), { passive: true });
    aoMudarDpr(() => this.enquadrar());                      // outro monitor: mesmo tamanho, outro dpr
    const rnd = aleatorio(2026);
    this.camadas = [
      { img: pintarCeu(rnd), fator: 1 }, { img: pintarMontanhas(), fator: 3 },
      { img: pintarColinas(rnd), fator: 5 }, { img: pintarFrente(rnd), fator: 8 },
    ];
    for (let i = 0; i < 14; i++) this.estrelas.push({ x: Math.floor(rnd() * L), y: Math.floor(rnd() * A * 0.5), fase: rnd() * 6 });
    for (let i = 0; i < 26; i++) this.vagalumes.push(this.novoVagalume(rnd));
    this.carregarImagem();
    window.addEventListener("pointermove", (e) => {
      this.mouse.alvoX = (e.clientX / innerWidth) * 2 - 1;
      this.mouse.alvoY = (e.clientY / innerHeight) * 2 - 1;
    }, { passive: true });
    document.addEventListener("visibilitychange", () => this.retomar());
    aoMudarConfig(() => this.retomar());
  }

  /** Arte do F2: com ela a cena procedural sai e ficam só as partículas por cima. */
  private carregarImagem(): void {
    const img = new Image();
    img.onload = () => {
      this.imagem = img;
      this.procedural = false;
      this.canvas.width = img.naturalWidth - MARGEM * 2;
      this.canvas.height = img.naturalHeight - MARGEM;
      this.enquadrar();
      this.desenhar();
    };
    img.src = "/assets/ui/fundo_menu.png";
  }

  /** Cobre a janela com a cena ampliada num inteiro de px físicos (cortando a sobra), em vez do
   *  object-fit: cover, que ampliava 2,67× em 1280×720 e deixava pixels de tamanhos diferentes. */
  private enquadrar(): void {
    const e = cobrirInteiro(innerWidth, innerHeight, devicePixelRatio || 1, this.canvas.width, this.canvas.height);
    const s = this.canvas.style;
    s.width = `${e.largura}px`;
    s.height = `${e.altura}px`;
    s.left = `${e.esquerda}px`;
    s.top = `${e.topo}px`;
  }

  mostrar(sim: boolean): void {
    this.visivel = sim;
    this.raiz.classList.toggle("oculta", !sim);
    this.retomar();
  }

  private retomar(): void {
    if (this.rodando || !this.visivel || document.hidden) return;
    if (menosMovimento()) { this.desenhar(); return; }   // um quadro parado e pronto
    this.rodando = true;
    requestAnimationFrame((t) => this.quadro(t));
  }

  private quadro(agora: number): void {
    if (!this.visivel || document.hidden || menosMovimento()) { this.rodando = false; return; }
    requestAnimationFrame((t) => this.quadro(t));
    if (agora - this.ultimo < QUADRO_MS) return;
    this.ultimo = agora;
    this.t += 1;
    this.mouse.x += (this.mouse.alvoX - this.mouse.x) * 0.06;     // o parallax persegue o mouse com calma
    this.mouse.y += (this.mouse.alvoY - this.mouse.y) * 0.06;
    this.atualizarParticulas();
    this.desenhar();
  }

  private desenhar(): void {
    const g = this.g;
    g.imageSmoothingEnabled = false;
    const { width: w, height: h } = this.canvas;
    if (this.imagem) {
      g.drawImage(this.imagem, Math.round(-MARGEM - this.mouse.x * 6), Math.round(-MARGEM / 2 - this.mouse.y * 3));
    } else {
      for (const c of this.camadas) {
        g.drawImage(c.img, Math.round(-MARGEM - this.mouse.x * c.fator), Math.round(-this.mouse.y * c.fator * 0.3));
        if (c.fator === 1) this.desenharEstrelas();
        if (c.fator === 5) this.desenharNevoa(w, 206, 0.04);
      }
      this.desenharFogueira();
    }
    for (const v of this.vagalumes) this.ponto(v, "#e4f58a", 0.5 + 0.5 * Math.sin(this.t * 0.12 + v.fase), true);
    for (const b of this.brasas) this.ponto(b, b.vida / b.max > 0.5 ? "#ffd27a" : "#ff7a3c", b.vida / b.max, false);
    this.desenharNevoa(w, h - 30, 0.03);
  }

  private desenharEstrelas(): void {
    for (const e of this.estrelas) {
      const brilho = Math.sin(this.t * 0.05 + e.fase);
      if (brilho < 0.2) continue;
      this.g.fillStyle = "#fff6d8";
      this.g.globalAlpha = brilho;
      this.g.fillRect(e.x, e.y, 1, 1);
      if (brilho > 0.85) { this.g.fillRect(e.x - 1, e.y, 3, 1); this.g.fillRect(e.x, e.y - 1, 1, 3); }
    }
    this.g.globalAlpha = 1;
  }

  private desenharNevoa(w: number, y: number, alfa: number): void {
    const g = this.g;
    g.fillStyle = "#b9a8e0";
    for (let i = 0; i < 3; i++) {
      const x = ((this.t * (0.15 + i * 0.07) + i * 170) % (w + 220)) - 220;
      g.globalAlpha = alfa;
      g.fillRect(Math.round(x), y + i * 6, 200 - i * 30, 4);
      g.fillRect(Math.round(x) + 20, y + i * 6 + 4, 150 - i * 30, 3);
    }
    g.globalAlpha = 1;
  }

  private desenharFogueira(): void {
    const g = this.g;
    const fx = FOGUEIRA.x - Math.round(this.mouse.x * 8), fy = FOGUEIRA.y;
    const pulso = 0.8 + 0.2 * Math.sin(this.t * 0.4) * Math.sin(this.t * 0.13);
    g.fillStyle = "#f5a13a";                                            // luz no chão: elipse pontilhada (Bayer)
    for (let dy = -10; dy <= 6; dy++) for (let dx = -44; dx <= 44; dx++) {
      const d = Math.hypot(dx / 44, dy / 10);
      if (d < 1 && (1 - d) * 0.75 * pulso > BAYER[((dy + 16) % 4) * 4 + ((dx + 48) % 4)]) {
        g.globalAlpha = 0.1 + 0.18 * (1 - d);
        g.fillRect(fx + dx, fy + dy, 1, 1);
      }
    }
    g.globalAlpha = 1;
    g.fillStyle = "#3b2414"; g.fillRect(fx - 7, fy + 1, 14, 2);        // lenha
    const alturas = [4, 8, 11, 8, 4];
    alturas.forEach((alt, i) => {
      const a = alt + ((this.t + i * 3) % 6 < 3 ? 1 : 0) + (i === 2 && this.t % 9 < 4 ? 2 : 0);
      for (let k = 0; k < a; k++) {
        g.fillStyle = COR.chama[Math.min(COR.chama.length - 1, Math.floor((k / a) * 4) + (i === 0 || i === 4 ? 1 : 0))];
        g.fillRect(fx - 5 + i * 2, fy - k, 2, 1);
      }
    });
  }

  private ponto(p: Particula, cor: string, alfa: number, brilho: boolean): void {
    const g = this.g;
    const x = Math.round(p.x - this.mouse.x * 6), y = Math.round(p.y);
    g.fillStyle = cor;
    if (brilho && alfa > 0.6) { g.globalAlpha = alfa * 0.25; g.fillRect(x - 1, y - 1, 3, 3); }
    g.globalAlpha = Math.max(0, Math.min(1, alfa));
    g.fillRect(x, y, 1, 1);
    g.globalAlpha = 1;
  }

  private novoVagalume(rnd: () => number = Math.random): Particula {
    return { x: rnd() * L, y: 150 + rnd() * 100, vx: (rnd() - 0.5) * 0.3, vy: (rnd() - 0.5) * 0.2, vida: 0, max: 0, fase: rnd() * 6 };
  }

  private atualizarParticulas(): void {
    for (const v of this.vagalumes) {
      v.vx += (Math.random() - 0.5) * 0.04;
      v.vy += (Math.random() - 0.5) * 0.04;
      v.vx = Math.max(-0.35, Math.min(0.35, v.vx));
      v.vy = Math.max(-0.25, Math.min(0.25, v.vy));
      v.x = (v.x + v.vx + L) % L;
      v.y = Math.max(120, Math.min(A - 8, v.y + v.vy));
    }
    if (this.procedural && this.brasas.length < 22 && Math.random() < 0.35) {
      this.brasas.push({ x: FOGUEIRA.x + (Math.random() - 0.5) * 4, y: FOGUEIRA.y - 6, vx: (Math.random() - 0.5) * 0.2,
        vy: -0.35 - Math.random() * 0.45, vida: 0, max: 50 + Math.random() * 60, fase: Math.random() * 6 });
    }
    for (const b of this.brasas) {
      b.vida += 1;
      b.x += b.vx + Math.sin((this.t + b.fase * 10) * 0.08) * 0.15;
      b.y += b.vy;
    }
    this.brasas = this.brasas.filter((b) => b.vida < b.max);
  }
}

let cena: Cena | null = null;

/** Cria o fundo (uma vez só) atrás de todas as telas. */
export function montarFundo(): void {
  if (cena) return;
  const raiz = document.createElement("div");
  raiz.id = "fundo";
  document.body.prepend(raiz);
  cena = new Cena(raiz);
}

/** O fundo some (e para de animar) durante a partida. */
export function mostrarFundo(visivel: boolean): void {
  montarFundo();
  cena!.mostrar(visivel);
}
