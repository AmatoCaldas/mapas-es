import Phaser from "phaser";
import { alcancaveis, centroBloco, centroTile, chave, definirDimensoes, dentro, dimensoes, distancia, origemTile, tileDoPonto } from "../iso";
import { ZOOM_CSS, faixaZoom, passoZoom, zoomInteiro, zoomNaNovaResolucao, type EstadoZoom } from "../pixel-tela";
import {
  SPRITE_CLASSE, SPRITE_INIMIGO, TERRENO_BLOQUEIA,
  type Classe, type Estado, type Inimigo, type Item, type Jogador, type Pos,
} from "../tipos";
import { CamadaMagias } from "./camada-magias";
import { Entrada, type InfoToque } from "./entrada";
import { Fx } from "./fx";
import { CamadaObjetos } from "./objetos";
import { CamadaNevoa } from "./pvpve/nevoa";
import {
  RastroSacos, alvosJogadores, corGrupo, corGrupoNum, doMeuGrupo, ehPvpve, normalizarExtracoes, rodadaQueAbre, vereditoAlvo,
  type Veredito,
} from "./pvpve/regras";
import { carregarRecursos, criarAnimacoes, criarTexturas } from "./recursos";
import { desenharExtrasMira, empilharRotulos } from "./mira-desenho";
import type { Previa } from "./previa";
import { CamadaTelegrafia } from "./telegrafia";
import { Unidade } from "./unidade";

const COR = { mover: 0xfff1b8, alcance: 0x6fb8ff, alvo: 0xffa040, area: 0xff6a3c, hover: 0xffffff, bau: 0xffd27a, invalido: 0x6a1f2e,
  aliado: 0x8dffa9 };
const TELA_PEQUENA_PX = 560;           // menor lado da janela abaixo disso = celular
const INFO_TILE_MS = 2200;
const NOME_TERRENO: Record<number, string> = { 1: "Grama", 2: "Areia", 3: "Lama", 4: "Neve", 5: "Água (não passa)", 6: "Pedra (não passa)",
  7: "Piso", 8: "Parede (não passa)", 9: "Escada", 10: "Extração" };
const COR_ROTULO = { dano: "#ff8da0", derruba: "#ffd27a", cura: "#8dffa9", escudo: "#9fd0ff", nada: "#c9c3dd" };
const LIMITE_FILA_MS = 8000;
const PRIMEIRO_TERRENO_MASMORRA = 7;
const VIDA_BASE = 100;

/** Vida máxima do jogador: o nível dá mais vida (estado.jogadores[].vida_max); servidor antigo = 100. */
export function vidaMaxima(j: Jogador): number {
  const max = (j as Jogador & { vida_max?: number }).vida_max;
  return typeof max === "number" && max > 0 ? max : VIDA_BASE;
}

/** Saiu do mapa: extraiu, desistiu ou abandonou (o boneco some; o card fica com o selo). */
export function foraDoMapa(j: Jogador): boolean {
  return j.resultado === "EXTRAIU" || j.resultado === "DESISTIU" || j.resultado === "ABANDONOU";
}

/** Ainda pode agir nesta vez? Ausente que o servidor pôs pronto sozinho (turno.iniciar_fase) também
 *  pode: a 1ª ação dele zera o pronto (turno._voltou) e ele volta a jogar. */
export function aindaNaVez(j: Jogador): boolean {
  return !j.pronto || !!j.ausente;
}

export interface DadosCena {
  mapa: number[][]; eu: number; classes: Classe[]; regiao_id?: number;
  clicarTile: (p: Pos) => void;
  abrirBau: (bau: number) => void;
  /** Alt+clique, botão do meio ou toque longo num tile: abre o menu de ping (coordenadas da janela). */
  pedirPing: (p: Pos, clientX: number, clientY: number) => void;
  /** Modo tocar da mira (mira.ts): com uma carta escolhida, o toque no mapa é o alvo. true = usou o toque. */
  tocarAlvo?: (p: Pos) => boolean;
  /** Mouse passando com uma carta escolhida no modo tocar: a mira mostra a prévia. true = usou. */
  pairarAlvo?: (p: Pos | null) => boolean;
}

/** Rótulos da mira que se encostam sobem um acima do outro (empilharRotulos). */
function afastarRotulos(rotulos: Phaser.GameObjects.Text[]): void {
  if (rotulos.length < 2) return;
  const ys = empilharRotulos(rotulos.map((t) => ({ x: t.x, y: t.y, w: t.width, h: t.height })));
  rotulos.forEach((t, i) => t.setY(ys[i]));
}

/** Celular ou janela pequena: menos partículas e zoom inicial menor. */
export function telaPequena(): boolean {
  return Math.min(window.innerWidth, window.innerHeight) < TELA_PEQUENA_PX;
}

/** Fx com metade das partículas (celular): as explosões continuam lá, o aparelho respira. */
class FxEconomico extends Fx {
  override faiscas(x: number, y: number, corHex: number, n = 10, raio = 16, profundidade?: number): void {
    super.faiscas(x, y, corHex, Math.max(3, Math.ceil(n / 2)), raio, profundidade);
  }
}

export class CenaJogo extends Phaser.Scene {
  dados!: DadosCena;
  estado?: Estado;
  fx!: Fx;
  objetos!: CamadaObjetos;
  telegrafia!: CamadaTelegrafia;
  nevoa!: CamadaNevoa;
  /** Muralhas, fumaça e invocados (v3 onda 2). */
  magias!: CamadaMagias;
  /** Onde cada jogador caiu (saco do loot), lembrado entre estados. */
  readonly sacos = new RastroSacos();
  /** Chamado a cada quadro (o HUD ancora botões e marcadores no mundo). */
  aoQuadro: (() => void) | null = null;
  private mapa: number[][] = [];
  private regiao = 1;
  private tiles: Phaser.GameObjects.Image[] = [];
  private unidades = new Map<string, Unidade>();
  private movimentos = new Map<string, number>();
  private realces: Phaser.GameObjects.Image[] = [];
  private hoverImg!: Phaser.GameObjects.Image;
  private vereditoTxt!: Phaser.GameObjects.Text;
  private arrastando: Item | null = null;
  /** A mira (mira.ts) está desenhando retícula e prévia: o realce de área antigo fica quieto. */
  private mirando = false;
  private entrada: Entrada | null = null;
  private realcesMira: Phaser.GameObjects.Image[] = [];
  private reticula!: Phaser.GameObjects.Graphics;
  private aneisMira!: Phaser.GameObjects.Graphics;
  /** Trajetória, ✕ do bloqueio e setas de empurrão/puxão da prévia (mira-desenho.ts). */
  private extrasMira!: Phaser.GameObjects.Graphics;
  private rotulosMira: Phaser.GameObjects.Text[] = [];
  private infoTxt!: Phaser.GameObjects.Text;
  private infoFim: Phaser.Time.TimerEvent | null = null;
  private liberar!: () => void;
  // a fila só anda depois do create(): mensagens que chegam antes esperam os sprites carregarem
  private fila: Promise<void> = new Promise((r) => { this.liberar = r; });
  private cameraCentrada = false;
  /** Px de CSS cobertos no topo pelo HUD (barra do chefe): a câmera mira o meio da área livre. */
  reservaTopo = 0;
  /** px do canvas por px de CSS (pixel-tela.ts), posto pela partida; 1 = canvas em px de CSS. */
  resolucao = 1;
  /** Zoom da câmera sempre inteiro (px do canvas por px da arte); `alvo` acumula a pinça. */
  private zoom: EstadoZoom = { n: 1, alvo: 1 };

  constructor() { super("jogo"); }

  init(dados: DadosCena): void { this.dados = dados; }

  preload(): void { carregarRecursos(this); }

  create(): void {
    criarTexturas(this);
    criarAnimacoes(this);
    this.fx = telaPequena() ? new FxEconomico(this) : new Fx(this);
    this.objetos = new CamadaObjetos(this);
    this.telegrafia = new CamadaTelegrafia(this, (id) => {
      const u = this.unidades.get(`i${id}`);
      return u ? { x: u.s.x, y: u.s.y, topo: u.alturaCabeca() } : null;
    });
    this.nevoa = new CamadaNevoa(this, () => this.tiles);
    this.magias = new CamadaMagias(this, this.fx);
    this.hoverImg = this.add.image(0, 0, "realce").setAlpha(0.35).setVisible(false);
    this.vereditoTxt = this.add.text(0, 0, "", { fontFamily: "Trebuchet MS, Segoe UI, sans-serif", fontSize: "8px", fontStyle: "bold",
      color: "#ffffff", stroke: "#1d1b2c", strokeThickness: 3 }).setOrigin(0.5, 1).setDepth(290).setResolution(4).setVisible(false);
    this.criarMira();
    this.construirMapa(this.dados.mapa, this.dados.regiao_id ?? 1);
    // tela pequena: zoom menor, mais mapa à vista (o tile ainda fica com ~64 px de CSS)
    const n = zoomInteiro(telaPequena() ? ZOOM_CSS.inicialCelular : ZOOM_CSS.inicial, this.escalaCanvas());
    this.zoom = { n, alvo: n };
    this.cameras.main.setZoom(n).setBackgroundColor("#1d1b2c");
    this.configurarEntrada();
    this.liberar();
  }

  update(): void {
    this.aoQuadro?.();
  }

  // ------------------------------------------------------------------ mapa
  /** Desenha o mapa (32×32 clássico ou 16×16 da masmorra). Terrenos 7–10 vêm de mundo/masmorra.png:
   *  quadro = (regiao_id − 1) * 4 + coluna (0 Piso, 1 Parede, 2 Escada, 3 Extração). */
  private construirMapa(mapa: number[][], regiao: number): void {
    for (const t of this.tiles) t.destroy();
    this.tiles = [];
    this.mapa = mapa;
    this.regiao = regiao;
    definirDimensoes(mapa[0]?.length ?? 0, mapa.length);
    for (let y = 0; y < mapa.length; y++) {
      for (let x = 0; x < mapa[y].length; x++) {
        const o = origemTile(x, y);
        const [folha, quadro] = this.quadroTerreno(mapa[y][x]);
        this.tiles.push(this.add.image(o.x, o.y, folha, quadro).setOrigin(0.5, 0).setDepth(x + y).setData("t", [x, y]));
      }
    }
    this.objetos.definirMapa(mapa);
    this.nevoa?.reiniciar();
    const { largura, altura } = dimensoes();
    this.cameras.main.setBounds(-altura * 16 - 96, -96, (largura + altura) * 16 + 192, (largura + altura) * 8 + 224);
  }

  private quadroTerreno(t: number): [string, number] {
    if (t >= PRIMEIRO_TERRENO_MASMORRA) return ["masmorra", (Math.min(4, Math.max(1, this.regiao)) - 1) * 4 + (t - PRIMEIRO_TERRENO_MASMORRA)];
    return ["terreno", t - 1];
  }

  /** A região só chega no estado: os tiles da masmorra trocam de paleta se ela mudou. */
  private definirRegiao(regiao: number): void {
    if (regiao === this.regiao) return;
    this.regiao = regiao;
    for (const img of this.tiles) {
      const [x, y] = img.getData("t") as Pos;
      const [folha, quadro] = this.quadroTerreno(this.mapa[y][x]);
      img.setTexture(folha, quadro);
    }
  }

  /** Andar novo: escurece, troca tudo e clareia já centrado no grupo (o estado seguinte posiciona). */
  async trocarMapa(mapa: number[][], regiao: number): Promise<void> {
    const cam = this.cameras.main;
    await new Promise<void>((r) => { cam.fadeOut(this.fx.d(380), 10, 8, 18); cam.once("camerafadeoutcomplete", () => r()); });
    for (const u of this.unidades.values()) u.destruir();
    this.unidades.clear();
    this.telegrafia.limpar();
    this.magias.limpar();
    this.sacos.limpar();
    this.construirMapa(mapa, regiao);
    this.estado = undefined;
    this.cameraCentrada = false;
    this.movimentos = new Map();
    this.pintar([], 0);
    cam.fadeIn(this.fx.d(520), 10, 8, 18);
  }

  terreno(p: Pos): number | undefined { return this.mapa[p[1]]?.[p[0]]; }

  /** O mapa desenhado agora (para saber, ao reconectar, se o andar mudou). */
  mapaAtual(): number[][] { return this.mapa; }

  // ------------------------------------------------------------------ câmera e entrada
  /** Mouse, toque e pinça chegam pela camada de entrada (entrada.ts), não pelo input do Phaser. */
  private configurarEntrada(): void {
    this.entrada = new Entrada(this.game.canvas, {
      pairar: (x, y) => this.pairou(this.tileDoCliente(x, y)),
      arrastar: (dx, dy) => this.arrastarCamera(dx, dy),
      zoom: (f, x, y, degrau) => this.zoomEm(f, x, y, degrau),
      tocar: (x, y, info) => this.tocou(x, y, info),
      toqueLongo: (x, y) => this.tocouLongo(x, y),
      duploToque: () => this.centrarNoHeroi(),
    });
    const soltar = () => { this.entrada?.destruir(); this.entrada = null; };
    this.events.once(Phaser.Scenes.Events.SHUTDOWN, soltar);
    this.events.once(Phaser.Scenes.Events.DESTROY, soltar);
  }

  /** Px do cliente → px do canvas: a resolução guardada (medir no DOM tem ruído de 1/64 px e força
   *  layout a cada evento de ponteiro). */
  private escalaCanvas(): number {
    return this.resolucao;
  }

  private arrastarCamera(dx: number, dy: number): void {
    const cam = this.cameras.main;
    const k = this.escalaCanvas() / cam.zoom;
    cam.scrollX -= dx * k;
    cam.scrollY -= dy * k;
  }

  /** Zoom preso ao ponto (x, y) do cliente: o que está sob o dedo/cursor continua sob ele. Só em
   *  inteiros: a roda anda um por dente, a pinça troca de inteiro com histerese (pixel-tela.ts). */
  zoomEm(fator: number, clientX: number, clientY: number, degrau = false): void {
    const cam = this.cameras.main;
    const k = this.escalaCanvas();
    this.zoom = passoZoom(this.zoom, fator, degrau, faixaZoom(k));
    const z = this.zoom.n;
    if (z === cam.zoom) return;
    const r = this.game.canvas.getBoundingClientRect();
    const sx = (clientX - r.left) * k, sy = (clientY - r.top) * k;
    const ox = cam.width * cam.originX, oy = cam.height * cam.originY;
    const wx = (sx - ox) / cam.zoom + cam.scrollX + ox;
    const wy = (sy - oy) / cam.zoom + cam.scrollY + oy;
    cam.setZoom(z);
    cam.scrollX = wx - ox - (sx - ox) / z;
    cam.scrollY = wy - oy - (sy - oy) / z;
  }

  /** O canvas mudou de resolução (outro monitor, zoom do navegador): o mesmo tamanho na tela. */
  mudouResolucao(antes: number, depois: number): void {
    this.resolucao = depois;
    this.zoom = zoomNaNovaResolucao(this.zoom.n, antes, depois);
    this.cameras.main?.setZoom(this.zoom.n);
  }

  /** Altura da barra do chefe (px de CSS, medida no DOM) em px do mundo. */
  private topoReservado(): number {
    return (this.reservaTopo * this.escalaCanvas()) / this.cameras.main.zoom;
  }

  /** Duplo toque: a câmera volta para o herói. */
  centrarNoHeroi(): void {
    const eu = this.meu();
    if (!eu) return;
    const c = centroTile(eu.x, eu.y);
    this.cameras.main.pan(c.x, c.y - this.topoReservado() / 2, this.fx.d(260), "Sine.easeInOut");
  }

  private pairou(t: Pos | null): void {
    if (this.dados.pairarAlvo?.(t)) return;
    if (!this.mirando) this.marcarHover(t);
  }

  private tocou(x: number, y: number, info: InfoToque): void {
    const t = this.tileDoCliente(x, y);
    if (!t) return;
    if (info.botao === 1 || info.alt) { this.dados.pedirPing(t, x, y); return; }
    if (info.botao !== 0) return;
    if (this.dados.tocarAlvo?.(t)) return;
    if (info.tipo !== "mouse") this.marcarHover(t);          // no toque não há "passar por cima": mostra onde tocou
    const bau = this.bauAbrivel(t);
    if (bau !== null) this.dados.abrirBau(bau);
    else if (this.movimentos.has(chave(t))) this.dados.clicarTile(t);
  }

  /** Toque longo: o que tem no tile (nome, vida) e o menu de ping — o Alt+clique do celular. */
  private tocouLongo(x: number, y: number): void {
    const t = this.tileDoCliente(x, y);
    if (!t) return;
    this.mostrarInfo(t);
    navigator.vibrate?.(12);
    this.dados.pedirPing(t, x, y);
  }

  /** Etiqueta curta sobre o tile: quem está nele (vida) ou o terreno. */
  mostrarInfo(t: Pos): void {
    const c = centroTile(t[0], t[1]);
    // abaixo do tile: o menu de ping abre em cima e dos lados dele
    this.infoTxt.setText(this.descreverTile(t)).setPosition(c.x, c.y + 44).setVisible(true);
    this.infoFim?.remove();
    this.infoFim = this.time.delayedCall(INFO_TILE_MS, () => this.infoTxt.setVisible(false));
  }

  private descreverTile(t: Pos): string {
    const e = this.estado;
    const aqui = (x: number, y: number) => x === t[0] && y === t[1];
    const ini = e?.inimigos.find((i) => i.vida > 0 && !i.enterrado
      && ((i.tamanho ?? 1) > 1 ? t[0] >= i.x && t[0] <= i.x + 1 && t[1] >= i.y && t[1] <= i.y + 1 : aqui(i.x, i.y)));
    if (ini) return `${ini.nome} ❤ ${ini.vida}/${ini.vida_maxima}${ini.escudo ? ` 🛡${ini.escudo}` : ""}`;
    const j = e?.jogadores.find((x) => aqui(x.x, x.y) && !foraDoMapa(x));
    if (j) return `${j.id === this.dados.eu ? "Você" : j.apelido} ❤ ${j.vida}/${vidaMaxima(j)}${j.escudo ? ` 🛡${j.escudo}` : ""}`;
    const inv = e?.invocados?.find((v) => aqui(v.x, v.y) && v.vida > 0);
    if (inv) return `Lobo espiritual ❤ ${inv.vida}/${inv.vida_maxima} · ${inv.rodadas} rod.`;
    const obst = e?.obstaculos?.find((o) => aqui(o.x, o.y));
    if (obst) return `${obst.tipo === "MURALHA" ? "Muralha (não passa)" : "Fumaça (bloqueia tiros)"} · ${obst.rodadas} rod.`;
    const bau = this.objetos.bauEm(t);
    if (bau) return bau.aberto ? "Baú (aberto)" : "Baú fechado";
    const chao = e?.chao?.filter((c) => aqui(c.x, c.y)) ?? [];
    if (chao.length) return `No chão: ${chao.map((c) => c.nome).slice(0, 2).join(", ")}${chao.length > 2 ? "…" : ""}`;
    return NOME_TERRENO[this.terreno(t) ?? 0] ?? "?";
  }

  /** Coordenada de tela (relativa ao canvas) → tile. */
  tileDaTela(px: number, py: number): Pos | null {
    const w = this.cameras.main.getWorldPoint(px, py);
    return tileDoPonto(w.x, w.y);
  }

  /** Coordenada do documento (evento DOM) → tile, para o arraste dos itens. */
  tileDoCliente(clientX: number, clientY: number): Pos | null {
    const r = this.game.canvas.getBoundingClientRect();
    if (clientX < r.left || clientY < r.top || clientX > r.right || clientY > r.bottom) return null;
    const escala = this.escalaCanvas();
    return this.tileDaTela((clientX - r.left) * escala, (clientY - r.top) * escala);
  }

  /** Ponto do mundo → coordenada da janela (para ancorar botões DOM). */
  telaDoMundo(wx: number, wy: number): { x: number; y: number; visivel: boolean } {
    const cam = this.cameras.main;
    const r = this.game.canvas.getBoundingClientRect();
    const escala = 1 / this.escalaCanvas();
    const sx = (wx - cam.worldView.x) * cam.zoom * escala + r.left;
    const sy = (wy - cam.worldView.y) * cam.zoom * escala + r.top;
    return { x: sx, y: sy, visivel: sx > r.left && sy > r.top && sx < r.right && sy < r.bottom };
  }

  /** O ponto está bem dentro da tela? (senão a câmera vai até a ação) */
  naTela(wx: number, wy: number, margem = 0.22): boolean {
    const cam = this.cameras.main;
    const v = cam.worldView;
    const topo = this.topoReservado();               // o que está sob a barra do chefe não conta como visível
    return wx > v.x + v.width * margem && wx < v.right - v.width * margem
      && wy > v.y + topo + (v.height - topo) * margem && wy < v.bottom - v.height * margem;
  }

  focar(wx: number, wy: number, ms = 220): Promise<void> {
    if (this.naTela(wx, wy)) return Promise.resolve();
    const cam = this.cameras.main;
    // com a barra do chefe no topo, centra no meio da área livre (um pouco acima do ponto)
    cam.pan(wx, wy - this.topoReservado() / 2, this.fx.d(ms), "Sine.easeInOut");   // câmera usa os nomes "easeX"
    return this.fx.esperar(ms);
  }

  // ------------------------------------------------------------------ fila de animações
  /** Animações e estados entram numa fila: cada passo espera o anterior, mas nenhum pode travar
   *  o jogo — passado o limite, a fila segue mesmo que uma animação falhe. */
  enfileirar(acao: () => Promise<void> | void, limiteMs = LIMITE_FILA_MS): void {
    // o limite só começa a contar quando a tarefa COMEÇA (não ao entrar na fila): com backlog
    // (fase longa dos inimigos, aba escondida) ele venceria antes e a próxima rodaria em paralelo
    this.fila = this.fila
      .then(() => {
        let relogio = 0;
        const limite = new Promise<void>((r) => { relogio = window.setTimeout(r, limiteMs); });
        return Promise.race([Promise.resolve().then(acao), limite]).finally(() => clearTimeout(relogio));
      })
      .catch((e) => console.error(e));
  }

  // ------------------------------------------------------------------ estado
  aplicarEstado(e: Estado): void {
    const antes = this.estado;
    this.estado = e;
    this.definirRegiao(e.regiao_id);
    this.sacos.observar(e);
    this.aplicarJogadores(e, antes);
    this.marcarGrupos(e);
    this.aplicarInimigos(e, antes);
    this.objetos.atualizar(e, {
      aberta: (p) => this.extracaoAberta(p),
      rotuloFechada: (p) => this.rotuloExtracao(p),
      sacos: e.modo === "MASMORRA" || ehPvpve(e) ? this.sacos.tiles(e) : [],
      feixe: ehPvpve(e),
    });
    this.magias.atualizar(e);
    this.nevoa.atualizar(e);
    this.telegrafia.atualizar(e.inimigos);
    if (!this.cameraCentrada) {
      const eu = this.meu();
      if (eu) { const c = centroTile(eu.x, eu.y); this.cameras.main.centerOn(c.x, c.y); this.cameraCentrada = true; }
    }
    this.calcularMovimentos();
  }

  private aplicarJogadores(e: Estado, antes?: Estado): void {
    const vivos = new Set<string>();
    e.jogadores.forEach((j, i) => {
      const k = `j${j.id}`;
      vivos.add(k);
      const u = this.unidade(k, j.classe_id ? SPRITE_CLASSE[j.classe_id] : SPRITE_CLASSE[(i % 4) + 1], 1, j.x, j.y);
      const anterior = antes?.jogadores.find((a) => a.id === j.id);
      // quem extraiu, desistiu ou abandonou saiu do mapa (no clássico a "vaga fora" é um tile de água/pedra)
      u.sumido = foraDoMapa(j);
      const caiu = j.vida <= 0;
      const esconder = caiu && (e.modo === "MASMORRA" || ehPvpve(e));   // nos modos de extração fica só o saco
      const invisivel = j.efeitos?.some((x) => x.efeito === "INVISIVEL");
      u.s.setAlpha(caiu ? 0.45 : invisivel ? 0.4 : 1).setTint(caiu ? 0x8888aa : 0xffffff);
      if (caiu && anterior && anterior.vida > 0) void this.animarQueda(u).then(() => u.mostrar(!esconder));
      else u.mostrar(!esconder);
      u.vida(j.vida / vidaMaxima(j), j.escudo);
      u.efeitos(j.efeitos, j.ausente, j.desconectado_desde ? ["desconectado"] : []);
    });
    for (const [k, u] of this.unidades) if (k.startsWith("j") && !vivos.has(k)) u.mostrar(false);
  }

  /** PvPvE: anel e etiqueta na cor do grupo (o meu grupo em destaque); nos outros modos, nada. */
  private marcarGrupos(e: Estado): void {
    for (const j of e.jogadores) {
      const u = this.unidades.get(`j${j.id}`);
      if (!u) continue;
      if (!ehPvpve(e)) { u.marcarGrupo(null); continue; }
      const g = j.grupo ?? e.grupo;
      u.marcarGrupo({ cor: corGrupoNum(g), corTexto: corGrupo(g), apelido: j.id === this.dados.eu ? "você" : j.apelido,
        meu: doMeuGrupo(e, j), eu: j.id === this.dados.eu });
    }
  }

  private aplicarInimigos(e: Estado, antes?: Estado): void {
    const presentes = new Set<string>();
    for (const ini of e.inimigos) {
      const k = `i${ini.id}`;
      presentes.add(k);
      const u = this.unidade(k, ini.sprite ?? SPRITE_INIMIGO[ini.tipo] ?? "goblin", ini.tamanho ?? 1, ini.x, ini.y);
      const anterior = antes?.inimigos.find((a) => a.id === ini.id);
      if (ini.vida <= 0) {
        if (anterior && anterior.vida > 0 && u.s.visible) void this.animarMorte(u);
        else u.mostrar(false);
        continue;
      }
      u.sumido = !!ini.enterrado;
      u.mostrar(true);
      u.s.setAlpha(1);
      u.vida(ini.vida / ini.vida_maxima, ini.escudo ?? 0);
      u.efeitos(ini.efeitos);
      if (ini.telegrafia && u.chefe) u.tocar("telegrafar");
      else if (u.s.anims.currentAnim?.key.endsWith("-telegrafar")) u.tocar("parado");
    }
    // quem sumiu do estado (aranha que voltou à tocaia, corpo removido) sai da tela
    for (const [k, u] of this.unidades) if (k.startsWith("i") && !presentes.has(k)) u.mostrar(false);
  }

  private async animarMorte(u: Unidade): Promise<void> {
    const { x, y } = u.s;
    this.fx.faiscas(x, y - 10, 0xffffff, 8, 14);
    await this.fx.piscar(u.s, 0xffffff, 80);
    await this.fx.tween({ targets: u.s, alpha: 0, y: y + 3, scaleX: 1.2, scaleY: 0.6, duration: 260, ease: "Cubic.in" });
    u.s.setScale(1);
    this.fx.puff(x, y, 0x8a84a8);
    u.mostrar(false);
  }

  private async animarQueda(u: Unidade): Promise<void> {
    this.fx.faiscas(u.s.x, u.s.y - 10, 0xe5566f, 10, 16);
    await this.fx.tween({ targets: u.s, angle: u.s.flipX ? 80 : -80, duration: 260, ease: "Bounce.out" });
    await this.fx.esperar(300);
    u.s.setAngle(0);
  }

  meu(): Jogador | undefined { return this.estado?.jogadores.find((j) => j.id === this.dados.eu); }
  inimigo(id: number): Inimigo | undefined { return this.estado?.inimigos.find((i) => i.id === id); }
  jogador(id: number): Jogador | undefined { return this.estado?.jogadores.find((j) => j.id === id); }
  /** Unidade de um jogador (`j<id>`) ou inimigo (`i<id>`), se já existe. */
  un(k: string): Unidade | undefined { return this.unidades.get(k); }

  /** O chefe vivo da tela (para a barra grande e para fechar a extração do último andar). */
  chefeVivo(): Inimigo | undefined {
    return this.estado?.inimigos.find((i) => (i.chefe || (i.tamanho ?? 1) > 1) && i.vida > 0);
  }

  /** A extração (ou a do tile `p`) está aberta? Masmorra: só com o chefe morto no último andar.
   *  PvPvE: cada uma tem `aberta` (duas abrem na metade da maré). */
  extracaoAberta(p?: Pos): boolean {
    const e = this.estado;
    if (p && ehPvpve(e)) {
      const ex = normalizarExtracoes(e).find((x) => x.x === p[0] && x.y === p[1]);
      return ex ? ex.aberta : true;
    }
    return !(e?.extracao_apos_chefe && this.chefeVivo());
  }

  /** Texto sobre a extração fechada do PvPvE ("abre R16"). */
  rotuloExtracao(p: Pos): string | null {
    const e = this.estado;
    if (!e || !ehPvpve(e)) return null;
    const ex = normalizarExtracoes(e).find((x) => x.x === p[0] && x.y === p[1]);
    const r = ex ? rodadaQueAbre(ex, e) : null;
    return r ? `abre R${r}` : "fechada";
  }

  /** Cria a unidade na primeira vez; depois só reposiciona. */
  unidade(k: string, folha: string, tam: number, x: number, y: number): Unidade {
    let u = this.unidades.get(k);
    if (!u) {
      u = new Unidade(this, folha, tam > 1 ? 2 : 1);
      this.unidades.set(k, u);
    }
    u.posicionar(x, y);
    return u;
  }

  // ------------------------------------------------------------------ realces
  private ocupado(): Set<string> {
    const e = this.estado!;
    const vivos = e.inimigos.filter((i) => i.vida > 0);
    const corpo = (i: Inimigo) => (i.tamanho ?? 1) > 1 ? [[i.x, i.y], [i.x + 1, i.y], [i.x, i.y + 1], [i.x + 1, i.y + 1]] as Pos[] : [[i.x, i.y] as Pos];
    return new Set([...e.jogadores.filter((j) => !foraDoMapa(j)).map((j) => chave([j.x, j.y])),
      ...vivos.flatMap(corpo).map(chave), ...(e.invocados ?? []).filter((v) => v.vida > 0).map((v) => chave([v.x, v.y])),
      ...(e.obstaculos ?? []).filter((o) => o.tipo === "MURALHA").map((o) => chave([o.x, o.y]))]);
  }

  private calcularMovimentos(): void {
    const eu = this.meu();
    const e = this.estado;
    this.movimentos = new Map();
    if (eu && e && e.fase === "JOGADORES" && e.situacao === "EM_ANDAMENTO" && eu.vida > 0 && aindaNaVez(eu) && eu.passos > 0
        && !foraDoMapa(eu) && !eu.efeitos?.some((x) => x.efeito === "PRESO")) {
      const ocupado = this.ocupado();
      this.movimentos = alcancaveis([eu.x, eu.y], eu.passos,
        (p) => !TERRENO_BLOQUEIA.has(this.terreno(p) ?? 6) && !ocupado.has(chave(p)));
    }
    if (!this.arrastando) this.pintar([...this.movimentos.keys()].map((k) => k.split(",").map(Number) as Pos), COR.mover);
  }

  private pintar(tiles: Pos[], cor: number, destaque: Pos[] = [], corDestaque = COR.alvo, invalidos: Pos[] = []): void {
    const todos: [Pos, number, number][] = [...tiles.map((p) => [p, cor, 0.4] as [Pos, number, number]),
      ...destaque.map((p) => [p, corDestaque, 0.75] as [Pos, number, number]),
      ...invalidos.map((p) => [p, COR.invalido, 0.85] as [Pos, number, number])];
    todos.forEach(([[x, y], c, a], i) => {
      let img = this.realces[i];
      if (!img) { img = this.add.image(0, 0, "realce"); this.realces.push(img); }
      const centro = centroTile(x, y);
      img.setPosition(centro.x, centro.y).setDepth(x + y + 0.1).setTint(c).setAlpha(a).setVisible(true);
    });
    for (let i = todos.length; i < this.realces.length; i++) this.realces[i].setVisible(false);
  }

  /** Dá para andar até o tile nesta vez? (tile iluminado) */
  podeAndarAte(p: Pos): boolean { return this.movimentos.has(chave(p)); }

  /** Baú fechado no tile e eu a ≤1 dele, na minha vez: o clique abre em vez de andar. */
  bauAbrivel(t: Pos): number | null {
    const eu = this.meu();
    const bau = this.objetos.bauEm(t);
    if (!bau || bau.aberto || !eu || eu.vida <= 0 || distancia([eu.x, eu.y], t) > 1) return null;
    return this.estado?.fase === "JOGADORES" ? bau.id : null;
  }

  /** Realce do tile sob o cursor (público para a cena de teste simular o arraste). */
  marcarHover(t: Pos | null): void {
    if (!t) { this.hoverImg.setVisible(false); this.game.canvas.style.cursor = ""; return; }
    const centro = centroTile(t[0], t[1]);
    const bau = this.bauAbrivel(t) !== null;
    const podeAndar = this.movimentos.has(chave(t));
    this.hoverImg.setPosition(centro.x, centro.y).setDepth(t[0] + t[1] + 0.2)
      .setTint(bau ? COR.bau : podeAndar ? COR.mover : COR.hover).setAlpha(bau || podeAndar ? 0.8 : 0.25).setVisible(true);
    this.game.canvas.style.cursor = bau || podeAndar ? "pointer" : "";
    if (this.mirando) return;                               // a mira desenha a área e a prévia (desenharMira)
    if (this.arrastando && this.arrastando.area > 0) this.mostrarArea(t);
    this.mostrarVeredito(this.arrastando ? t : null);
  }

  /** PvPvE: soltar o item aqui acerta um jogador? (o servidor decide; aqui é o aviso antes) */
  veredito(item: Item, t: Pos): Veredito {
    if (!this.estado) return { tipo: "neutro", motivo: "" };
    return vereditoAlvo(this.estado, this.dados.eu, item, t);
  }

  /** Durante o arraste, sobre um jogador: "✓ alvo" ou "✕ mesmo grupo" em cima da cabeça. */
  private mostrarVeredito(t: Pos | null): void {
    const v = t && this.arrastando ? this.veredito(this.arrastando, t) : null;
    if (!v || v.tipo === "neutro" || !v.jogador) { this.vereditoTxt.setVisible(false); return; }
    const u = this.unidades.get(`j${v.jogador.id}`);
    const c = u ? { x: u.s.x, y: u.s.y - u.alturaCabeca() - 14 } : centroTile(t![0], t![1]);
    const ok = v.tipo === "valido";
    this.vereditoTxt.setText(`${ok ? "✓" : "✕"} ${v.motivo}`).setColor(ok ? "#8dffa9" : "#ff8fa3").setPosition(c.x, c.y).setVisible(true);
    this.hoverImg.setTint(ok ? COR.alvo : COR.invalido).setAlpha(0.9);
    this.game.canvas.style.cursor = ok ? "crosshair" : "not-allowed";
  }

  /** Durante o arraste de um item: alcance em azul, alvos válidos em laranja. */
  mostrarAlcance(item: Item | null): void {
    this.arrastando = item;
    const eu = this.meu();
    if (!item || !eu || !this.estado) { this.vereditoTxt?.setVisible(false); this.calcularMovimentos(); return; }
    const area = this.tilesNoAlcance(item, eu);
    const noAlcance = new Set(area.map(chave));
    if (ehPvpve(this.estado)) {        // PvP: ataque mira outro grupo; defesa e cura só o seu
      const pvp = alvosJogadores(this.estado, this.dados.eu, item, area);
      const monstros = item.categoria === "ATAQUE" ? this.estado.inimigos.filter((i) => i.vida > 0).map((i) => [i.x, i.y] as Pos) : [];
      this.pintar(area, COR.alcance, [...monstros.filter((p) => noAlcance.has(chave(p))), ...pvp.validos],
        item.categoria === "ATAQUE" ? COR.alvo : COR.aliado, pvp.invalidos);
      return;
    }
    const alvos = item.categoria === "ATAQUE"
      ? this.estado.inimigos.filter((i) => i.vida > 0).map((i) => [i.x, i.y] as Pos)
      : this.estado.jogadores.map((j) => [j.x, j.y] as Pos);
    this.pintar(area, COR.alcance, alvos.filter((p) => noAlcance.has(chave(p))));
  }

  /** Alcance do item para o jogador: o da carta + o bônus da classe na categoria (RN18, 12_itens.sql). */
  alcanceDe(item: Item, eu: Jogador): number {
    const classe = this.dados.classes.find((c) => c.id === eu.classe_id);
    return item.alcance + (classe && classe.categoria_bonus === item.categoria ? classe.bonus_alcance : 0);
  }

  private tilesNoAlcance(item: Item, eu: Jogador): Pos[] {
    const alcance = this.alcanceDe(item, eu);
    const area: Pos[] = [];
    for (let x = eu.x - alcance; x <= eu.x + alcance; x++)
      for (let y = eu.y - alcance; y <= eu.y + alcance; y++)
        if (dentro([x, y]) && distancia([x, y], [eu.x, eu.y]) <= alcance) area.push([x, y]);
    return area;
  }

  /** Item de área (bomba, bola de fogo): mostra o raio em volta do tile sob o cursor. */
  private mostrarArea(t: Pos): void {
    const eu = this.meu();
    if (!eu || !this.arrastando) return;
    const raio = this.arrastando.area;
    const alcance = this.tilesNoAlcance(this.arrastando, eu);
    const noAlcance = alcance.some((p) => p[0] === t[0] && p[1] === t[1]);
    const area: Pos[] = [];
    for (let x = t[0] - raio; x <= t[0] + raio; x++)
      for (let y = t[1] - raio; y <= t[1] + raio; y++)
        if (dentro([x, y]) && distancia([x, y], t) <= raio) area.push([x, y]);
    this.pintar(alcance, COR.alcance, noAlcance ? area : [], COR.area);
  }

  // ------------------------------------------------------------------ mira: retícula e prévia (mira.ts calcula)
  private criarMira(): void {
    this.reticula = this.add.graphics().setDepth(286).setVisible(false);
    this.aneisMira = this.add.graphics().setDepth(284).setVisible(false);
    this.extrasMira = this.add.graphics().setDepth(285).setVisible(false);
    this.infoTxt = this.add.text(0, 0, "", { fontFamily: "Trebuchet MS, Segoe UI, sans-serif", fontSize: "8px", fontStyle: "bold",
      color: "#fff1b8", stroke: "#1d1b2c", strokeThickness: 3, backgroundColor: "#1d1b2ccc", padding: { x: 3, y: 1 } })
      .setOrigin(0.5, 0).setDepth(292).setResolution(4).setVisible(false);
    // a retícula "respira": chama o olho sem piscar demais
    this.tweens.add({ targets: this.reticula, scale: { from: 1, to: 1.14 }, alpha: { from: 1, to: 0.7 }, duration: 480, yoyo: true,
      repeat: -1, ease: "Sine.inOut" });
  }

  /** Desenha a mira de uma carta: tiles que ela pega, retícula no alvo, anel em quem é atingido e o
   *  rótulo da prévia sobre cada um ("−6", "derruba!", "+12"); se não pode, o motivo. null apaga. */
  desenharMira(p: Previa | null): void {
    this.mirando = !!p;
    this.pintarAreaMira(p);
    this.desenharReticula(p);
    this.desenharAtingidos(p);
    desenharExtrasMira(this.extrasMira, p);
    if (!p) { this.vereditoTxt.setVisible(false); return; }
    const c = centroTile(p.alvo[0], p.alvo[1]);
    this.hoverImg.setPosition(c.x, c.y).setDepth(p.alvo[0] + p.alvo[1] + 0.2).setTint(p.ok ? COR.alvo : COR.invalido)
      .setAlpha(0.85).setVisible(true);
    if (p.ok || !p.motivo) { this.vereditoTxt.setVisible(false); return; }
    // no mapa só o essencial ("fora do alcance"); o detalhe vai no rótulo/painel da mira
    this.vereditoTxt.setText(`✕ ${p.motivo.replace(/\s*\(.*\)$/, "")}`).setColor("#ff8fa3").setPosition(c.x, c.y - 12).setVisible(true);
  }

  private pintarAreaMira(p: Previa | null): void {
    const area = p ? p.tiles.filter((t) => dentro(t) && !(t[0] === p.alvo[0] && t[1] === p.alvo[1])) : [];
    area.forEach(([x, y], i) => {
      let img = this.realcesMira[i];
      if (!img) { img = this.add.image(0, 0, "realce"); this.realcesMira.push(img); }
      const c = centroTile(x, y);
      img.setPosition(c.x, c.y).setDepth(x + y + 0.15).setTint(p!.ok ? COR.area : COR.invalido).setAlpha(0.6).setVisible(true);
    });
    for (let i = area.length; i < this.realcesMira.length; i++) this.realcesMira[i].setVisible(false);
  }

  private desenharReticula(p: Previa | null): void {
    const g = this.reticula.clear();
    if (!p) { g.setVisible(false); return; }
    const c = centroTile(p.alvo[0], p.alvo[1]);
    const cor = p.ok ? 0xffd27a : 0xff5a6a;
    const losango = (k: number) => [new Phaser.Math.Vector2(0, -8 * k), new Phaser.Math.Vector2(16 * k, 0),
      new Phaser.Math.Vector2(0, 8 * k), new Phaser.Math.Vector2(-16 * k, 0)];
    g.lineStyle(3, 0x1d1b2c, 0.8).strokePoints(losango(1), true);
    g.lineStyle(1.5, cor, 1).strokePoints(losango(1), true);
    g.lineStyle(1, 0xffffff, 0.75).strokePoints(losango(0.45), true);
    // mira de atirador: quatro tracinhos saindo dos cantos
    g.lineStyle(1.5, cor, 1);
    for (const [x, y, dx, dy] of [[0, -8, 0, -5], [16, 0, 6, 0], [0, 8, 0, 5], [-16, 0, -6, 0]]) g.lineBetween(x, y, x + dx, y + dy);
    g.setPosition(c.x, c.y).setVisible(true);
  }

  private desenharAtingidos(p: Previa | null): void {
    const g = this.aneisMira.clear();
    const lista = p?.atingidos ?? [];
    g.setVisible(lista.length > 0);
    lista.forEach((a, i) => {
      const tam = a.corpo.length > 1 ? 2 : 1;
      const c = centroBloco(a.x, a.y, tam);
      const cor = p!.categoria === "ATAQUE" ? (a.derruba ? 0xffd27a : 0xff5a6a) : p!.categoria === "DEFESA" ? 0x6fb8ff : 0x8dffa9;
      g.lineStyle(3, 0x1d1b2c, 0.7).strokeEllipse(c.x, c.y - 1, 24 * tam, 12 * tam);
      g.lineStyle(1.5, cor, 1).strokeEllipse(c.x, c.y - 1, 24 * tam, 12 * tam);
      const u = this.unidades.get(`${a.tipo === "INIMIGO" ? "i" : "j"}${a.id}`);
      const topo = u ? u.s.y - u.alturaCabeca() - 3 : c.y - 24;
      let t = this.rotulosMira[i];
      if (!t) {
        t = this.add.text(0, 0, "", { fontFamily: "Trebuchet MS, Segoe UI, sans-serif", fontSize: "10px", fontStyle: "bold",
          color: "#ffffff", stroke: "#1d1b2c", strokeThickness: 3 }).setOrigin(0.5, 1).setDepth(291).setResolution(4);
        this.rotulosMira.push(t);
      }
      t.setText(a.texto).setColor(this.corRotulo(p!, a.derruba, a.valor)).setPosition(u ? u.s.x : c.x, topo).setVisible(true);
    });
    for (let i = lista.length; i < this.rotulosMira.length; i++) this.rotulosMira[i].setVisible(false);
    afastarRotulos(this.rotulosMira.slice(0, lista.length));
  }

  private corRotulo(p: Previa, derruba: boolean, valor: number): string {
    if (valor <= 0) return COR_ROTULO.nada;
    if (p.categoria === "ATAQUE") return derruba ? COR_ROTULO.derruba : COR_ROTULO.dano;
    return p.categoria === "DEFESA" ? COR_ROTULO.escudo : COR_ROTULO.cura;
  }
}
