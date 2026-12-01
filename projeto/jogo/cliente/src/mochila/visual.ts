import type { Item, Raridade, TipoItem } from "../tipos";
import {
  bordas, celulaCentral, celulaFinal, celulaInicial, formaBase, formaGirada, rotacaoDe, type FormaGirada, type Rotacao,
} from "./forma";

/** Peças da mochila desenhadas pela forma (contrato v3 §2): contorno que segue o formato, células vazias
 *  transparentes, ícone no formato (assets/itens/<icone>.png, 16 px por célula) ou, enquanto a arte nova
 *  não chega, um ícone provisório hachurado célula a célula com as iniciais. */

/** Tamanho padrão da célula em px (o ícone é desenhado a 16 px por célula: ×3, nítido). */
export const CELULA = 48;

/** Célula da grade que está na tela (muda com a largura da tela): o fantasma da peça na mão usa a mesma. */
let celulaAtual = CELULA;
export function definirCelulaAtual(px: number): void { celulaAtual = px; }
export function celulaNaTela(): number { return celulaAtual; }

export const NOME_RARIDADE: Record<Raridade, string> = {
  COMUM: "Comum", INCOMUM: "Incomum", RARO: "Raro", EPICO: "Épico", LENDARIO: "Lendário",
};
export const NOME_TIPO: Record<TipoItem, string> = {
  ARMA: "Arma", CONSUMIVEL: "Consumível", MUNICAO: "Munição", TESOURO: "Tesouro", AMULETO: "Amuleto", MATERIAL: "Material",
};
const GLIFO: Record<TipoItem, string> = { ARMA: "⚔", CONSUMIVEL: "✚", MUNICAO: "➶", TESOURO: "◆", AMULETO: "✦", MATERIAL: "▲" };

type Peca = Pick<Item, "nome" | "icone" | "raridade" | "tipo_item" | "largura" | "altura" | "girado" | "quantidade" | "empilha">
  & Partial<Pick<Item, "em_risco" | "categoria" | "forma" | "rotacao">>;

const PALAVRAS_MIUDAS = new Set(["de", "da", "do", "das", "dos", "e"]);

/** "Golpe de Espada" → "GE"; "Raio" → "RA". */
export function iniciais(nome: string): string {
  const palavras = nome.split(/\s+/).filter((p) => p && !PALAVRAS_MIUDAS.has(p.toLowerCase()));
  if (palavras.length >= 2) return (palavras[0][0] + palavras[1][0]).toUpperCase();
  return (palavras[0] ?? "?").slice(0, 2).toUpperCase();
}

// ------------------------------------------------------------------ máscaras da forma
/** Máscara (SVG em data URI) da forma recuada `recuo` px das bordas expostas. O recuo usa traços de ponta
 *  quadrada sobre o contorno: cantos convexos e côncavos saem certos sem calcular polígono. */
const mascaras = new Map<string, string>();
export function mascaraForma(g: FormaGirada, cel: number, recuo: number): string {
  const chave = `${g.largura}x${g.altura}:${g.celulas.join(";")}|${cel}|${recuo}`;
  let url = mascaras.get(chave);
  if (url) return url;
  const w = g.largura * cel, h = g.altura * cel;
  const cheio = g.celulas.map(([x, y]) => `M${x * cel} ${y * cel}h${cel}v${cel}h-${cel}z`).join("");
  const corte = recuo > 0 ? bordas(g).map((b) => `M${b.x1 * cel} ${b.y1 * cel}L${b.x2 * cel} ${b.y2 * cel}`).join("") : "";
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">`
    + `<defs><mask id="m" maskUnits="userSpaceOnUse" x="0" y="0" width="${w}" height="${h}">`
    + `<path d="${cheio}" fill="#fff"/>${corte ? `<path d="${corte}" fill="none" stroke="#000" stroke-width="${2 * recuo}" stroke-linecap="square"/>` : ""}`
    + `</mask></defs><path d="${cheio}" fill="#000" mask="url(#m)"/></svg>`;
  url = `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
  mascaras.set(chave, url);
  return url;
}

function mascarar(el: HTMLElement, url: string): void {
  el.style.maskImage = url;
  el.style.setProperty("-webkit-mask-image", url);
}

/** Caminho da forma (rotação 0) em px, para recortar a imagem do ícone (clip-path: path()). */
function caminhoForma(g: FormaGirada, cel: number): string {
  return g.celulas.map(([x, y]) => `M${x * cel} ${y * cel}h${cel}v${cel}h-${cel}z`).join("");
}

// ------------------------------------------------------------------ ícone no formato
/** O PNG serve se tiver a proporção da caixa da forma e as células vazias transparentes (arte nova).
 *  A arte retangular da v2 numa forma recortada (o machado num L) fica com o provisório até chegar a nova. */
const sondas = new Map<string, Promise<boolean>>();
const sondados = new Map<string, boolean>();

function confereIcone(img: HTMLImageElement, base: FormaGirada): boolean {
  const w = img.naturalWidth, h = img.naturalHeight;
  if (!w || !h || w * base.altura !== h * base.largura) return false;
  if (base.celulas.length === base.largura * base.altura) return true;
  try {
    const tela = document.createElement("canvas");
    tela.width = w; tela.height = h;
    const ctx = tela.getContext("2d", { willReadFrequently: true });
    if (!ctx) return false;
    ctx.drawImage(img, 0, 0);
    const lado = w / base.largura;
    const cheias = new Set(base.celulas.map(([x, y]) => `${x},${y}`));
    for (let y = 0; y < base.altura; y++) for (let x = 0; x < base.largura; x++) {
      if (cheias.has(`${x},${y}`)) continue;
      const dados = ctx.getImageData(Math.round(x * lado), Math.round(y * lado), Math.round(lado), Math.round(lado)).data;
      let opacos = 0;
      for (let i = 3; i < dados.length; i += 4) if (dados[i] > 24) opacos++;
      if (opacos > (dados.length / 4) * 0.04) return false;        // pixels na célula vazia: arte antiga
    }
    return true;
  } catch {
    return false;
  }
}

function sondar(icone: string, base: FormaGirada): Promise<boolean> {
  const chave = `${icone}|${base.largura}x${base.altura}:${base.celulas.join(";")}`;
  let p = sondas.get(chave);
  if (!p) {
    p = new Promise<boolean>((resolver) => {
      const img = new Image();
      img.onload = () => resolver(confereIcone(img, base));
      img.onerror = () => resolver(false);
      img.src = `/assets/itens/${icone}.png`;
    }).then((ok) => { sondados.set(chave, ok); return ok; });
    sondas.set(chave, p);
  }
  return p;
}
const jaSondado = (icone: string, base: FormaGirada) => sondados.get(`${icone}|${base.largura}x${base.altura}:${base.celulas.join(";")}`);

function imagemIcone(p: Peca, base: FormaGirada, rot: Rotacao, cel: number): HTMLElement {
  const img = document.createElement("img");
  img.className = "mc-icone";
  img.alt = "";
  img.draggable = false;
  img.src = `/assets/itens/${p.icone}.png`;
  img.style.width = `${base.largura * cel}px`;
  img.style.height = `${base.altura * cel}px`;
  img.style.clipPath = `path("${caminhoForma(base, cel)}")`;      // recorte na rotação 0, antes de girar
  img.style.setProperty("--rot", `${rot * 90}deg`);
  img.dataset.rot = String(rot);
  return img;
}

/** Ícone provisório célula a célula: hachura na cor da raridade pela forma, glifo do tipo e iniciais. */
function provisorio(p: Peca, g: FormaGirada, cel: number): HTMLElement {
  const el = document.createElement("div");
  el.className = "mc-placeholder";
  el.setAttribute("aria-hidden", "true");          // o nome já está no aria-label da peça/casa
  const hachura = document.createElement("div");
  hachura.className = "mc-hachura";
  mascarar(hachura, mascaraForma(g, cel, Math.max(2, Math.round(cel * 0.13))));
  const [mx, my] = celulaCentral(g);
  const nome = document.createElement("span");
  nome.className = "mc-iniciais";
  nome.textContent = iniciais(p.nome);
  Object.assign(nome.style, { left: `${mx * cel}px`, top: `${my * cel}px`, width: `${cel}px`, height: `${cel}px`,
    fontSize: `${Math.max(8, Math.round(cel * 0.36))}px` });
  const [gx, gy] = celulaInicial(g);
  const glifo = document.createElement("span");
  glifo.className = "mc-glifo";
  glifo.textContent = GLIFO[p.tipo_item];
  Object.assign(glifo.style, { left: `${gx * cel + Math.max(2, cel * 0.08)}px`, top: `${gy * cel}px`,
    fontSize: `${Math.max(7, Math.round(cel * 0.21))}px` });
  el.append(hachura, nome, glifo);
  return el;
}

/** Ícone na rotação certa, do tamanho da caixa da forma girada (centrado no contêiner). */
export function elIcone(p: Peca, celula = CELULA): HTMLElement {
  const rot = rotacaoDe(p);
  const base = formaBase(p), g = formaGirada(p, rot);
  const caixa = document.createElement("div");
  caixa.className = "mc-icone-forma";
  caixa.style.width = `${g.largura * celula}px`;
  caixa.style.height = `${g.altura * celula}px`;
  const ok = p.icone ? jaSondado(p.icone, base) : false;
  if (ok) { caixa.appendChild(imagemIcone(p, base, rot, celula)); return caixa; }
  caixa.appendChild(provisorio(p, g, celula));
  if (p.icone && ok === undefined) {
    void sondar(p.icone, base).then((serve) => {
      if (serve && caixa.isConnected) caixa.replaceChildren(imagemIcone(p, base, rot, celula));
    });
  }
  return caixa;
}

// ------------------------------------------------------------------ a peça
export interface OpcoesPeca {
  /** Células "clicáveis" da peça (na grade): só as ocupadas pegam o ponteiro, as vazias deixam passar. */
  alvos?: boolean;
}

/** A peça completa: contorno da raridade pela forma, ícone, pilha e selo de "em risco". */
export function elPeca(p: Peca, celula = CELULA, opcoes: OpcoesPeca = {}): HTMLElement {
  const g = formaGirada(p, rotacaoDe(p));
  const el = document.createElement("div");
  el.className = `mc-peca r-${p.raridade}`;
  el.style.width = `${g.largura * celula}px`;
  el.style.height = `${g.altura * celula}px`;
  el.dataset.celulas = String(g.celulas.length);
  const recuo = Math.max(2, Math.round(celula * 0.06));
  const forma = document.createElement("div");
  forma.className = "mc-peca-forma";
  const borda = document.createElement("div");
  borda.className = "mc-peca-borda";
  mascarar(borda, mascaraForma(g, celula, recuo));
  const fundo = document.createElement("div");
  fundo.className = "mc-peca-fundo";
  mascarar(fundo, mascaraForma(g, celula, recuo + 2));
  forma.append(borda, fundo);
  el.append(forma, elIcone(p, celula));
  if (p.raridade === "LENDARIO") {
    const brilho = document.createElement("div");
    brilho.className = "mc-peca-brilho";
    mascarar(brilho, mascaraForma(g, celula, recuo + 2));
    el.appendChild(brilho);
  }
  selos(el, p, g, celula);
  if (opcoes.alvos) el.appendChild(alvos(g, celula));
  return el;
}

function selos(el: HTMLElement, p: Peca, g: FormaGirada, cel: number): void {
  if (p.empilha > 1 || p.quantidade > 1) {
    const [fx, fy] = celulaFinal(g);
    const q = document.createElement("span");
    q.className = `mc-qtd ${p.quantidade >= p.empilha ? "cheia" : ""}`;
    q.textContent = `${p.quantidade}`;
    q.style.right = `${(g.largura - fx - 1) * cel + Math.max(3, cel * 0.12)}px`;
    q.style.bottom = `${(g.altura - fy - 1) * cel + Math.max(2, cel * 0.1)}px`;
    if (cel < 40) q.style.fontSize = `${Math.max(9, Math.round(cel * 0.3))}px`;
    el.appendChild(q);
  }
  if (p.em_risco) {
    const [ix, iy] = celulaInicial(g);
    const r = document.createElement("span");
    r.className = "mc-risco";
    r.title = "Em risco: ainda não é seu. Se você cair, perde.";
    r.textContent = "!";
    r.style.left = `${ix * cel + Math.max(2, cel * 0.1)}px`;
    r.style.top = `${iy * cel + Math.max(2, cel * 0.1)}px`;
    el.appendChild(r);
  }
}

function alvos(g: FormaGirada, cel: number): HTMLElement {
  const camada = document.createElement("div");
  camada.className = "mc-alvos";
  for (const [x, y] of g.celulas) {
    const c = document.createElement("div");
    c.className = "mc-alvo";
    Object.assign(c.style, { left: `${x * cel}px`, top: `${y * cel}px`, width: `${cel}px`, height: `${cel}px` });
    camada.appendChild(c);
  }
  return camada;
}

/** Desenho miúdo da forma (painel da carta, componente de quantidade): grade de quadradinhos. */
export function miniForma(p: Pick<Item, "largura" | "altura" | "forma">, lado = 8): string {
  const g = formaBase(p);
  const cheias = new Set(g.celulas.map(([x, y]) => `${x},${y}`));
  let html = "";
  for (let y = 0; y < g.altura; y++) for (let x = 0; x < g.largura; x++) html += `<i class="${cheias.has(`${x},${y}`) ? "c" : ""}"></i>`;
  return `<span class="mc-mini-forma" aria-hidden="true" style="grid-template-columns:repeat(${g.largura},${lado}px);`
    + `grid-auto-rows:${lado}px">${html}</span>`;
}

// ------------------------------------------------------------------ animações curtas
/** Treme o elemento (item recusado). Reinicia a animação se já estiver tremendo. */
export function tremer(el: Element | null | undefined): void {
  if (!el) return;
  el.classList.remove("mc-treme");
  void (el as HTMLElement).offsetWidth;
  el.classList.add("mc-treme");
  setTimeout(() => el.classList.remove("mc-treme"), 450);
}

export function pop(el: Element | null | undefined): void {
  if (!el) return;
  el.classList.remove("mc-pop");
  void (el as HTMLElement).offsetWidth;
  el.classList.add("mc-pop");
  setTimeout(() => el.classList.remove("mc-pop"), 320);
}

/** Aviso curto dentro de um contêiner (sem depender do HUD da partida). */
export function avisar(onde: HTMLElement, mensagem: string, tipo: "erro" | "info" = "erro"): void {
  let caixa = onde.querySelector<HTMLElement>(":scope > .mc-avisos");
  if (!caixa) {
    caixa = document.createElement("div");
    caixa.className = "mc-avisos";
    caixa.setAttribute("role", "status");
    onde.appendChild(caixa);
  }
  const t = document.createElement("div");
  t.className = `mc-aviso ${tipo}`;
  t.textContent = mensagem;
  caixa.appendChild(t);
  setTimeout(() => t.remove(), 3800);
  while (caixa.children.length > 3) caixa.firstChild!.remove();
}
