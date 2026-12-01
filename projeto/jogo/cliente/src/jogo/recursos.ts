import Phaser from "phaser";
import type { Raridade } from "../tipos";
import { VFX } from "./vfx-indice";

/** Arte que a cena carrega (seção 7 do contrato) e as texturas geradas em código. */

export const PERSONAGENS = [
  "guerreiro", "guardiao", "clerigo", "batedor", "goblin", "lobo", "esqueleto", "slime", "orc", "escorpiao", "yeti",
  "goblin_xama", "esqueleto_arqueiro", "javali", "cogumelo", "orc_escudeiro", "aranha", "slime_pequeno",
  "lobo_espiritual",
];
export const CHEFES = ["rei_goblin", "matriarca_lodo", "escorpiao_imperador", "yeti_anciao", "dragao_ancestral"];
export const ICONES_ESTADO = ["veneno", "queimadura", "lento", "congelado", "atordoado", "sangramento", "escudo", "ausente",
  // v3: efeitos das magias e os selos de sessão (desconectado, desistiu)
  "preso", "invisivel", "acelerado", "forte", "refletir", "molhado", "arma_fogo", "desconectado", "desistiu"];

/** Quadros de mundo/objetos.png. */
export const OBJ = { BAU: 0, BAU_ABERTO: 1, SACO: 2, POCA: 3, GELO: 4, PORTAL: [5, 6, 7, 8], ESCADA: 9 } as const;
/** Quadros de ui/icones.png. */
export const ICONE = { OURO: 0, MOCHILA: 3, BAU: 4, VIR: 11, ATACAR: 12, PERIGO: 13, LOOT: 14, ESPADA: 15, ESCUDO: 16, CORACAO: 17 } as const;

/** Pé dos sprites dentro do quadro: 30.5/32 nos comuns, 61.5/64 nos chefes (instrução do F1). */
export const PE_COMUM = 30.5 / 32;
export const PE_CHEFE = 61.5 / 64;

export const COR_RARIDADE: Record<Raridade, number> = {
  COMUM: 0xaaa4c4, INCOMUM: 0x3fd06c, RARO: 0x4b9be0, EPICO: 0xb45fe8, LENDARIO: 0xf5a13a,
};
/** Cor de cada efeito (mesmos valores dos tokens --veneno… do CSS). */
export const COR_EFEITO: Record<string, string> = {
  VENENO: "#7bd13b", QUEIMADURA: "#f0663a", LENTO: "#8fb8de", CONGELADO: "#a8e3f5", ATORDOADO: "#fad52f",
  SANGRAMENTO: "#ff6b81", ESCUDO: "#8fc8ff",
  PRESO: "#c49a5a", INVISIVEL: "#d8d2ec", ACELERADO: "#ffe066", FORTE: "#ff9a3c", REFLETIR: "#b8f0ff", MOLHADO: "#5aa9ff",
  ARMA_FOGO: "#ff7a3c",
};
export const COR_TEXTO = { dano: "#ff8fa3", cura: "#8dffa9", escudo: "#8fc8ff", ouro: "#ffd27a", aviso: "#fff1a8" };
export const cor = (hex: string) => Number.parseInt(hex.slice(1), 16);

export function carregarRecursos(cena: Phaser.Scene): void {
  const q = { frameWidth: 32, frameHeight: 32 };
  cena.load.spritesheet("terreno", "/assets/terreno.png", q);
  cena.load.spritesheet("masmorra", "/assets/mundo/masmorra.png", q);
  cena.load.spritesheet("objetos", "/assets/mundo/objetos.png", q);
  cena.load.spritesheet("icones", "/assets/ui/icones.png", { frameWidth: 16, frameHeight: 16 });
  for (const p of PERSONAGENS) cena.load.spritesheet(p, `/assets/personagens/${p}.png`, q);
  for (const c of CHEFES) cena.load.spritesheet(c, `/assets/chefes/${c}.png`, { frameWidth: 64, frameHeight: 64 });
  for (const e of ICONES_ESTADO) cena.load.image(`estado-${e}`, `/assets/estados/${e}.png`);
  for (const [nome, f] of Object.entries(VFX)) {
    cena.load.spritesheet(`vfx-${nome}`, `/assets/vfx/${nome}.png`, { frameWidth: f.quadro, frameHeight: f.quadro });
  }
}

export function criarAnimacoes(cena: Phaser.Scene): void {
  const criar = (chave: string, folha: string, frames: number[], frameRate: number, repeat: number) => {
    if (!cena.anims.exists(chave)) cena.anims.create({ key: chave, frames: cena.anims.generateFrameNumbers(folha, { frames }), frameRate, repeat });
  };
  for (const p of [...PERSONAGENS, ...CHEFES]) {
    criar(`${p}-parado`, p, [0, 1], 2, -1);
    criar(`${p}-andar`, p, [2, 3, 4, 5], 9, -1);
    criar(`${p}-ataque`, p, [6, 7, 7], 9, 0);
  }
  for (const c of CHEFES) criar(`${c}-telegrafar`, c, [8, 9], 6, -1);
  criar("portal", "objetos", [...OBJ.PORTAL], 7, -1);
  for (const [nome, f] of Object.entries(VFX)) {
    if (f.quadros <= 1) continue;
    const seq = (d: number) => [...Array(f.quadros).keys()].map((i) => d * f.quadros + i);
    if (!f.angulos) { criar(`vfx-${nome}`, `vfx-${nome}`, seq(0), f.fps, f.loop ? -1 : 0); continue; }
    f.angulos.forEach((_, d) => criar(`vfx-${nome}-${d}`, `vfx-${nome}`, seq(d), f.fps, f.loop ? -1 : 0));
  }
}

/** Texturas pequenas desenhadas em código: realce de tile, padrões de perigo, faísca, sombra, losango de loot. */
export function criarTexturas(cena: Phaser.Scene): void {
  const g = cena.make.graphics({}, false);
  const losango = [{ x: 16, y: 1 }, { x: 31, y: 8 }, { x: 16, y: 15 }, { x: 1, y: 8 }];
  g.fillStyle(0xffffff).fillPoints(losango, true);
  g.generateTexture("realce", 32, 16);
  g.clear();
  // perigo em linha (investida): listras diagonais; em área (explosão, cone, sopro): xadrez de pontos.
  // O padrão lê sem depender da cor (daltonismo).
  padrao(cena, "perigo-listras", (ctx) => { for (let k = -16; k < 32; k += 6) { ctx.beginPath(); ctx.moveTo(k, 16); ctx.lineTo(k + 3, 16); ctx.lineTo(k + 19, 0); ctx.lineTo(k + 16, 0); ctx.fill(); } });
  padrao(cena, "perigo-pontos", (ctx) => { for (let y = 2; y < 16; y += 4) for (let x = y % 8 === 2 ? 2 : 6; x < 32; x += 8) ctx.fillRect(x, y, 3, 2); });
  g.lineStyle(1, 0xffffff, 1).strokePoints(losango, true, true);
  g.generateTexture("contorno", 32, 16);
  g.clear();
  g.fillStyle(0xffffff).fillRect(0, 0, 3, 3);
  g.generateTexture("faisca", 3, 3);
  g.clear();
  g.fillStyle(0x000000, 0.35).fillEllipse(12, 4, 24, 8);
  g.generateTexture("sombra", 24, 8);
  g.clear();
  g.fillStyle(0x000000, 0.35).fillEllipse(32, 8, 64, 16);
  g.generateTexture("sombra-chefe", 64, 16);
  g.clear();
  g.fillStyle(0x37296f).fillPoints([{ x: 5, y: 0 }, { x: 10, y: 5 }, { x: 5, y: 12 }, { x: 0, y: 5 }], true);
  g.fillStyle(0xf5a13a).fillPoints([{ x: 5, y: 1 }, { x: 9, y: 5 }, { x: 5, y: 11 }, { x: 1, y: 5 }], true);
  g.fillStyle(0xfaf1e3).fillRect(4, 3, 2, 2);
  g.generateTexture("loot", 11, 13);
  g.clear();
  g.fillStyle(0xffffff).fillRect(0, 0, 2, 40);
  g.generateTexture("feixe", 2, 40);
  g.clear();
  // pedra da Chuva de Pedras: bloco de 3 tons com contorno, lê bem caindo sobre qualquer chão
  g.fillStyle(0x2a2438).fillPoints([{ x: 3, y: 0 }, { x: 9, y: 0 }, { x: 12, y: 4 }, { x: 10, y: 10 }, { x: 2, y: 10 }, { x: 0, y: 5 }], true);
  g.fillStyle(0x8a7f74).fillPoints([{ x: 4, y: 1 }, { x: 8, y: 1 }, { x: 11, y: 4 }, { x: 9, y: 9 }, { x: 3, y: 9 }, { x: 1, y: 5 }], true);
  g.fillStyle(0xbdb2a2).fillRect(4, 2, 3, 2);
  g.fillStyle(0x5c5248).fillRect(6, 7, 3, 2);
  g.generateTexture("pedra", 12, 11);
  g.clear();
  // nota musical do Canto Revigorante
  g.fillStyle(0xffffff).fillRect(4, 0, 1, 7).fillRect(4, 0, 4, 1).fillRect(7, 0, 1, 2).fillEllipse(2.5, 7, 5, 3.5);
  g.generateTexture("nota", 8, 9);
  g.destroy();
}

/** Losango 32×16 com fundo translúcido e um padrão opaco por cima, recortado no formato do tile. */
function padrao(cena: Phaser.Scene, chave: string, desenhar: (ctx: CanvasRenderingContext2D) => void): void {
  const tex = cena.textures.createCanvas(chave, 32, 16);
  if (!tex) return;
  const ctx = tex.getContext();
  ctx.beginPath();
  ctx.moveTo(16, 0.5); ctx.lineTo(31.5, 8); ctx.lineTo(16, 15.5); ctx.lineTo(0.5, 8);
  ctx.closePath();
  ctx.clip();
  ctx.fillStyle = "rgba(255,255,255,0.35)";
  ctx.fillRect(0, 0, 32, 16);
  ctx.fillStyle = "#ffffff";
  desenhar(ctx);
  tex.refresh();
}

// ------------------------------------------------------------------ ícones de item sob demanda
const esperando = new Map<string, ((ok: boolean) => void)[]>();
const falhos = new Set<string>();

/** Chave da textura do ícone de chão (assets/itens_chao/<icone>.png, 16×16 para mostrar em 1×), carregada na
 *  primeira vez que aparece. A mochila (DOM) continua com o sprite de assets/itens. */
export function texturaItem(cena: Phaser.Scene, icone: string | undefined, pronto: (chave: string) => void): void {
  if (!icone || falhos.has(icone)) { pronto("loot"); return; }
  const chave = `chao-${icone}`;
  if (cena.textures.exists(chave)) { pronto(chave); return; }
  const fila = esperando.get(chave);
  const aviso = (ok: boolean) => pronto(ok ? chave : "loot");
  if (fila) { fila.push(aviso); return; }
  esperando.set(chave, [aviso]);
  const terminar = (ok: boolean) => {
    if (!ok) falhos.add(icone);
    for (const f of esperando.get(chave) ?? []) f(ok);
    esperando.delete(chave);
  };
  cena.load.image(chave, `/assets/itens_chao/${icone}.png`);
  cena.load.once(`filecomplete-image-${chave}`, () => terminar(true));
  const erro = (arquivo: Phaser.Loader.File) => {
    if (arquivo.key !== chave) return;
    cena.load.off(Phaser.Loader.Events.FILE_LOAD_ERROR, erro);
    terminar(false);
  };
  cena.load.on(Phaser.Loader.Events.FILE_LOAD_ERROR, erro);
  if (!cena.load.isLoading()) cena.load.start();
}
