import Phaser from "phaser";
import "./partida.css";
import { som } from "../audio";
import { centroTile, distancia } from "../iso";
import { mochilaDaMao } from "../mochila/partida";
import { LIMITE_PX_CANVAS, resolucaoCanvas, tamanhoCanvas, type TamanhoCanvas } from "../pixel-tela";
import { aoMudarDpr } from "../ui/dpr";
import type {
  Classe, Estado, Item, Mochila, MsgBauAberto, MsgDesistiu, MsgExtraido, MsgFaseInimigos, MsgFim, MsgInicio, MsgJogada, MsgMapa, MsgPing,
  Pos, ResumoPartida, TipoPing,
} from "../tipos";
import { Animador } from "./animacoes";
import { CenaJogo, telaPequena } from "./cena";
import { BarraChefe } from "./chefe-hud";
import { BotoesContexto } from "./contexto";
import { Dicas } from "./dicas";
import { mostrarFim } from "./fim";
import { Hud } from "./hud";
import { foraDoAlcance, textoDaJogada, textoParaJogador } from "./mensagens";
import { Mira } from "./mira";
import { completarPadroes } from "./catalogo-v3";
import { Passe } from "./passar";
import { MarcadoresPing, MenuPing, infoPing } from "./pings";
import { HudPvpve, fimEhIndividual } from "./pvpve/painel";
import { NOME_COR, doMeuGrupo, ehPvpve } from "./pvpve/regras";

/** Cliente de uma partida: recebe as mensagens do servidor (ou de um roteiro falso, na cena de
 *  teste) e as transforma em animação na cena (Phaser) e no HUD (DOM). */

const LIMITE_FASE_INIMIGOS_MS = 20000;
const NOME_RARIDADE: Record<string, string> = { COMUM: "comum", INCOMUM: "incomum", RARO: "raro", EPICO: "épico", LENDARIO: "lendário" };     // a fase dos inimigos pode ter muitas ações seguidas

export interface OpcoesCliente {
  enviar(msg: object): void;
  sair(): void;
}

/** Fechamentos do servidor que não adianta tentar de novo (main._autenticar_ws). */
const FECHA_SESSAO = 4401;           // token inválido ou expirado
const FECHA_FORA = 4403;             // você não está nesta partida
/** Espera entre as tentativas de reconectar (a última se repete). */
const ESPERAS_RECONECTAR_MS = [1000, 2000, 5000, 10000, 15000];
const AVISO_SEM_CONEXAO_MS = 2500;   // no máximo um toast de "sem conexão" a cada tanto
/** Aparelho fraco (poucos núcleos) em tela pequena: 30 quadros por segundo bastam num jogo por turnos. */
const FPS_ECONOMIA = 30;
const NUCLEOS_FRACO = 4;
/** Girou o celular: o Phaser relê o tamanho antes do layout novo e fica com o canvas antigo. Uma
 *  segunda leitura depois do layout (2 quadros) e outra de garantia um pouco depois. */
const REAJUSTE_TELA_MS = 250;

/** Como o aparelho é tratado, decidido uma vez ao abrir a partida (girar ou redimensionar a janela
 *  não troca de perfil no meio): fps, GPU e o teto de px do canvas. */
type Perfil = "normal" | "celular" | "economico";

/** Celular com poucos núcleos é econômico: 30 quadros e o menor teto de px do canvas. */
function perfilDoAparelho(): Perfil {
  if (!telaPequena()) return "normal";
  return (navigator.hardwareConcurrency ?? 8) <= NUCLEOS_FRACO ? "economico" : "celular";
}

/** Celular: menos quadros (se econômico) e GPU em modo econômico. */
function configDesempenho(perfil: Perfil): Pick<Phaser.Types.Core.GameConfig, "fps" | "render"> {
  if (perfil === "normal") return {};
  return { fps: perfil === "economico" ? { limit: FPS_ECONOMIA } : {}, render: { powerPreference: "low-power" } };
}

/** Canvas alinhado aos px físicos (pixel-tela.ts): cada px dele cai em k×k px do aparelho (k inteiro,
 *  1 se couber no teto do perfil) e o zoom inteiro da cena dá pixels da arte do mesmo tamanho em
 *  toda a tela, inclusive a 125% ou 2,625×. */
function medirCanvas(pai: HTMLElement | null, perfil: Perfil): { res: number; tamanho: TamanhoCanvas } | null {
  const r = pai?.getBoundingClientRect();
  const largura = r && r.width > 0 ? r.width : window.innerWidth;
  const altura = r && r.height > 0 ? r.height : window.innerHeight;
  if (largura <= 0 || altura <= 0) return null;
  const res = resolucaoCanvas(window.devicePixelRatio, largura, altura, LIMITE_PX_CANVAS[perfil]);
  return { res, tamanho: tamanhoCanvas(largura, altura, res) };
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any -- o JSON do servidor é lido campo a campo em cada ramo
type Msg = any;

export class ClientePartida {
  jogo: Phaser.Game | null = null;
  cena: CenaJogo | null = null;
  hud: Hud | null = null;
  private mira: Mira | null = null;
  private passe: Passe | null = null;
  /** Itens que caíram no saco quando EU desisti (a tela do meu fim conta). */
  private meuSaco: number | null = null;
  private mochilaAtual: Mochila | null = null;
  private animador: Animador | null = null;
  private marcadores: MarcadoresPing | null = null;
  private menuPing: MenuPing | null = null;
  private contexto: BotoesContexto | null = null;
  private barraChefe: BarraChefe | null = null;
  private pvpve: HudPvpve | null = null;
  private classes: Classe[] = [];
  private versao = 0;
  private ultimoEstado: Estado | null = null;
  private temMochila = false;     // servidor v2 manda `mochila`; o v1 só a `mao` (lancar por carta)
  private eu = 0;
  private fecharFim: (() => void) | null = null;
  private encerrado = false;
  private terminou = false;            // chegou o fim da partida inteira: não há o que reconectar
  /** Erros que chegam antes do `inicio` (ex.: sessão expirada): quem liga o WebSocket decide o que fazer. */
  readonly errosAntesDoInicio: string[] = [];
  private dicas = new Dicas(() => this.cena);     // pacote T: balões de dica, observam as mensagens
  private quadroTela = 0;
  private esperaTela = 0;
  /** px do canvas por px de CSS (pixel-tela.ts): o devicePixelRatio ÷ k. */
  private resolucao = 1;
  private perfil: Perfil = "normal";
  private pararDpr: (() => void) | null = null;
  /** resize / orientationchange / dpr: acompanha a janela uma vez por quadro (arrastar a borda manda
   *  um resize por quadro) e confere de novo depois do layout novo (celular girado). */
  private readonly telaMudou = (): void => {
    if (!this.quadroTela) this.quadroTela = requestAnimationFrame(() => { this.quadroTela = 0; this.reajustarCanvas(); });
    clearTimeout(this.esperaTela);
    this.esperaTela = window.setTimeout(() => this.reajustarCanvas(), REAJUSTE_TELA_MS);
  };

  constructor(private op: OpcoesCliente) {}

  private get tela(): HTMLElement { return document.getElementById("tela-jogo") ?? document.body; }

  receber(msg: Msg): void {
    switch (msg.tipo) {
      case "inicio": this.iniciar(msg as MsgInicio); break;
      case "estado": this.estado(msg); break;
      case "movimento":
        this.fila(async () => {
          await this.animador!.movimento(msg.jogador, msg.caminho, msg.coletas ?? []);
          for (const c of msg.coletas ?? []) this.hud!.log(`${this.hud!.apelido(msg.jogador)} pegou ${c.item?.nome ?? `a carta ${c.carta}`}`);
        });
        break;
      case "jogada": this.jogada(msg as MsgJogada); break;
      case "fase_inimigos": this.faseInimigos(msg as MsgFaseInimigos); break;
      case "bau_aberto": this.bauAberto(msg as MsgBauAberto); break;
      case "mapa": this.mapa(msg as MsgMapa); break;
      case "extraido": this.extraido(msg as MsgExtraido); break;
      case "ping": this.ping(msg as MsgPing); break;
      case "timer":   // na hora (fora da fila): o prazo é absoluto e já desconta a animação dos inimigos
        this.hud?.relogio.sincronizar(msg);
        break;
      case "mochila_cheia": this.fila(() => this.hud!.mochila.mochilaCheia(msg.item)); break;
      case "fim": this.fim(msg); break;
      case "desistiu": this.desistiu(msg as MsgDesistiu); break;
      case "erro":
        // a regra do banco (RN13…) vira texto de jogador: sem código nem "O banco recusou"
        this.passe?.erro();
        if (this.hud) { if (!this.hud.mochila.erro(msg.mensagem)) this.hud.toast(textoParaJogador(msg.mensagem)); }
        else if (this.jogo === null) { this.errosAntesDoInicio.push(textoParaJogador(msg.mensagem)); }
        break;
    }
    this.dicas.observar(msg);
  }

  private fila(acao: () => Promise<void> | void, limiteMs?: number): void {
    this.cena?.enfileirar(acao, limiteMs);
  }

  /** A partida inteira acabou (o WebSocket pode cair sem reconectar). */
  get acabou(): boolean { return this.terminou || this.encerrado; }

  /** Já recebeu o `inicio` (a cena existe): uma queda daqui para frente é reconexão. */
  get iniciado(): boolean { return this.jogo !== null; }

  /** Conexão caiu ou voltou: o HUD bloqueia as ações e mostra a faixa (partida.css). */
  conexao(ok: boolean): void {
    this.tela.classList.toggle("sem-conexao", !ok);
  }

  // ------------------------------------------------------------------ início
  private iniciar(msg: MsgInicio): void {
    if (this.jogo) { this.reconectou(msg); return; }
    this.eu = msg.eu;
    const classes: Classe[] = msg.classes;
    this.classes = classes;
    const enviar = (m: object) => this.op.enviar(m);
    this.hud = new Hud(msg.eu, classes, {
      pronto: () => enviar({ acao: "pronto" }),
      arrastando: (item: Item | null) => this.cena?.mostrarAlcance(item),
      soltar: (item: Item, cx: number, cy: number) => this.lancar(item, cx, cy),
      enviar,
      voltar: () => { this.encerrar(); this.op.sair(); },
      desistir: () => enviar({ acao: "desistir" }),
      cardTocado: (id) => this.cardTocado(id),
      passarPara: (id) => { const j = this.ultimoEstado?.jogadores.find((x) => x.id === id); if (j) this.passe?.abrirSeletor(j); },
    });
    this.hud.expedicao({ modo: msg.modo, andar: msg.andar, andares: msg.andares });
    this.perfil = perfilDoAparelho();
    const medida = medirCanvas(document.getElementById("canvas"), this.perfil);
    this.resolucao = medida?.res ?? 1;
    this.jogo = new Phaser.Game({
      type: Phaser.AUTO, parent: "canvas", pixelArt: true, backgroundColor: "#1d1b2c",
      // NONE + zoom 1/res: o canvas tem os px físicos e o CSS o devolve ao tamanho da janela;
      // quem acompanha a janela é reajustarCanvas (resize, orientationchange)
      scale: {
        mode: Phaser.Scale.NONE, zoom: 1 / this.resolucao,
        width: medida?.tamanho.largura ?? window.innerWidth, height: medida?.tamanho.altura ?? window.innerHeight,
      },
      // mouse e toque vêm da camada de entrada (entrada.ts), não do input do Phaser
      input: { mouse: false, touch: false, keyboard: false, gamepad: false },
      ...configDesempenho(this.perfil),
      scene: [],
    });
    const cena = new CenaJogo();
    cena.resolucao = this.resolucao;
    this.cena = cena;
    this.animador = new Animador(cena);
    this.marcadores = new MarcadoresPing(cena, this.tela);
    this.menuPing = new MenuPing(this.tela, (t: Pos, tipo: TipoPing) => enviar({ acao: "ping", x: t[0], y: t[1], tipo }));
    this.contexto = new BotoesContexto(this.tela, cena, enviar);
    this.barraChefe = new BarraChefe(this.tela);
    this.passe = new Passe({
      eu: msg.eu, tela: this.tela, cena: () => this.cena, estado: () => this.ultimoEstado ?? undefined,
      mochila: () => this.mochilaAtual,
      podeAgir: () => this.hud?.podeAgir ?? false,
      motivoParado: () => this.hud?.motivoParado() ?? "Espere a sua vez.",
      enviar, avisar: (t, tipo) => this.hud?.toast(t, tipo), log: (t) => this.hud?.log(t),
    });
    this.mira = new Mira({
      cena: () => this.cena, eu: msg.eu, classes, tela: this.tela, passe: () => this.passe,
      mochila: () => this.mochilaAtual,
      podeJogar: () => this.hud?.podeAgir ?? false,
      motivoParado: () => this.hud?.motivoParado() ?? "Espere a sua vez.",
      lancar: (item, alvo) => this.enviarLancar(item, alvo),
      avisar: (t) => this.hud?.toast(t),
    });
    cena.aoQuadro = () => { this.contexto?.quadro(); this.marcadores?.atualizar(); };
    if (msg.modo === "PVPVE") this.ligarPvpve();
    window.addEventListener("resize", this.telaMudou);
    window.addEventListener("orientationchange", this.telaMudou);
    screen.orientation?.addEventListener?.("change", this.telaMudou);
    this.pararDpr = aoMudarDpr(this.telaMudou);
    if (import.meta.env.DEV) (window as unknown as Record<string, unknown>).__mapas = { jogo: this.jogo, cena, enviar, cliente: this };
    this.jogo.scene.add("jogo", cena, true, {
      mapa: msg.mapa, eu: msg.eu, classes, regiao_id: msg.regiao_id,
      clicarTile: (p: Pos) => enviar({ acao: "mover", x: p[0], y: p[1] }),
      abrirBau: (bau: number) => enviar({ acao: "abrir_bau", bau }),
      pedirPing: (p: Pos, cx: number, cy: number) => this.menuPing?.abrir(p, cx, cy),
      tocarAlvo: (p: Pos) => this.mira?.tocarTile(p) ?? false,
      pairarAlvo: (p: Pos | null) => this.mira?.pairarTile(p) ?? false,
    });
  }

  /** O canvas tem o tamanho (e a resolução) da tela? Se não (girou o celular, mudou de monitor ou o
   *  zoom do navegador), redimensiona e recentraliza a câmera no herói (o pedaço que sobrava ficava
   *  preto e sem toque). */
  private reajustarCanvas(): void {
    const jogo = this.jogo;
    if (!jogo || this.encerrado) return;
    const medida = medirCanvas(document.getElementById("canvas"), this.perfil);
    if (!medida) return;
    const { res, tamanho } = medida;
    const escala = jogo.scale;
    if (escala.width === tamanho.largura && escala.height === tamanho.altura && res === this.resolucao) return;
    const antes = this.resolucao;
    this.resolucao = res;
    escala.resize(tamanho.largura, tamanho.altura);
    if (res !== antes) escala.setZoom(1 / res);
    // o Phaser só escreve o estilo quando o zoom ≠ 1 ou acabou de mudar; aqui ele vale sempre
    jogo.canvas.style.width = `${tamanho.larguraCss}px`;
    jogo.canvas.style.height = `${tamanho.alturaCss}px`;
    escala.updateBounds();
    if (res !== antes) this.cena?.mudouResolucao(antes, res);
    const cena = this.cena;
    const eu = cena?.meu();
    if (cena?.cameras?.main && eu) { const c = centroTile(eu.x, eu.y); cena.cameras.main.centerOn(c.x, c.y); }
  }

  /** Reconectou (queda de rede, deploy): o servidor manda `inicio` e `estado` de novo. A cena e o HUD
   *  continuam; a contagem de versões recomeça (o servidor pode ter reiniciado) e, se o andar mudou
   *  enquanto estava fora, o mapa é trocado antes do estado novo. */
  private reconectou(msg: MsgInicio): void {
    this.versao = 0;
    this.hud?.expedicao({ modo: msg.modo, andar: msg.andar, andares: msg.andares });
    const cena = this.cena;
    if (!cena) return;
    this.fila(async () => {
      if (JSON.stringify(cena.mapaAtual()) !== JSON.stringify(msg.mapa)) {
        this.marcadores?.limpar();
        await cena.trocarMapa(msg.mapa, msg.regiao_id ?? 1);
      }
    });
  }

  /** Arraste sem a mira (servidor/página antiga): o tile sob o cursor. */
  private lancar(item: Item, cx: number, cy: number): void {
    const t = this.cena?.tileDoCliente(cx, cy);
    if (!t) return;
    const v = this.cena!.veredito(item, t);           // PvPvE: nada de fogo amigo nem cura no rival
    if (v.tipo === "invalido") { this.hud?.toast(v.motivo); return; }
    const eu = this.cena!.meu();
    if (eu) {                                          // fora do alcance: avisa aqui, sem ir ao servidor (RN13)
      const alcance = this.cena!.alcanceDe(item, eu);
      const d = distancia([eu.x, eu.y], t);
      if (d > alcance) { this.hud?.toast(foraDoAlcance(item.nome, alcance, d)); return; }
    }
    som.tocar("carta");
    this.enviarLancar(item, t);
  }

  /** Manda a jogada (a mira já conferiu alcance, munição e alvo; o banco confere de novo). */
  private enviarLancar(item: Item, t: Pos): void {
    this.op.enviar(this.temMochila ? { acao: "lancar", item: item.id, x: t[0], y: t[1] }
      : { acao: "lancar", carta: item.carta_id, x: t[0], y: t[1] });
  }

  // ------------------------------------------------------------------ mensagens
  private estado(msg: Msg): void {
    if (msg.versao <= this.versao) return;          // estado atrasado: descarta
    this.versao = msg.versao;
    const estado: Estado = msg.estado;
    this.temMochila = !!msg.mochila;
    this.ultimoEstado = estado;
    const bruta: Mochila | null = msg.mochila ?? (Array.isArray(msg.mao) ? mochilaDaMao(msg.mao) : null);
    // armas: padrão do golpe para a prévia; o bolso seguro vem ao lado da mochila na mensagem e o
    // painel da mochila o lê de dentro do objeto (MochilaPartida.lerBolso)
    const mochila = bruta ? { ...completarPadroes(bruta), bolso: msg.bolso ?? null, tem_bolso: !!msg.tem_bolso } as Mochila : null;
    this.fila(() => {
      this.cena!.aplicarEstado(estado);
      this.mochilaAtual = mochila;                   // antes do HUD: a barra pergunta o valor real à mira
      // a `mao` da v1 só vale para servidor antigo, sem `mochila`
      this.hud!.atualizar(estado, msg.mochila ? mochila ?? undefined : undefined, msg.mochila ? undefined : msg.mao);
      this.contexto!.atualizar(estado);
      this.barraChefe!.atualizar(this.cena!.chefeVivo());
      this.cena!.reservaTopo = this.barraChefe!.baseNaTela();
      this.mira?.estadoMudou();
      this.passe?.estadoMudou(mochila);
      if (ehPvpve(estado)) this.ligarPvpve().estado(estado);
      else this.pvpve?.acompanhar(estado);           // fim pessoal na masmorra/clássico (assistir o grupo)
    });
  }

  /** Peças do Mapa do Chefe (maré, rivais, fim individual), criadas na primeira vez que fazem falta.
   *  Fora do PvPvE (fim individual na masmorra/clássico) só o fim pessoal vale: sem o modo-pvpve, que
   *  desce a barra do chefe e os avisos para dar lugar à maré. */
  private ligarPvpve(pvpve = true): HudPvpve {
    if (!this.pvpve) {
      this.pvpve = new HudPvpve(this.tela, this.eu, this.classes, pvpve, {
        focar: (p) => this.focarTile(p),
        sair: () => { this.encerrar(); this.op.sair(); },
        toast: (t, tipo = "info") => this.hud?.toast(t, tipo),
        log: (t) => this.hud?.log(t),
        marcar: (p, rotulo) => this.marcadores?.mostrar({ tipo: "ping", jogador: 0, x: p[0], y: p[1], ping: "VIR" }, rotulo),
      });
    }
    return this.pvpve;
  }

  private focarTile(p: Pos): void {
    const c = this.cena;
    if (!c) return;
    const u = c.un(`j${c.estado?.jogadores.find((j) => j.x === p[0] && j.y === p[1])?.id}`);
    const alvo = u ? u.s : { x: (p[0] - p[1]) * 16, y: (p[0] + p[1]) * 8 + 16 };
    c.cameras.main.pan(alvo.x, alvo.y, c.fx.d(350), "Sine.easeInOut");
  }

  private jogada(msg: MsgJogada): void {
    this.fila(async () => {
      const errou = !!msg.alvos && !msg.alvos.length;           // v3: magia sem alvo (muralha) ou golpe barrado
      this.hud!.log(textoDaJogada(this.hud!.apelido(msg.jogador), msg.carta, msg.categoria, errou ? 0 : msg.efeito));
      await this.animador!.jogada(msg);
    });
  }

  private faseInimigos(msg: MsgFaseInimigos): void {
    this.fila(async () => {
      this.hud!.relogio.inimigos(true);
      this.hud!.log(`Os inimigos agiram${msg.acoes.length ? "" : " (ninguém por perto)"}.`);
      await this.animador!.faseInimigos(msg);
      this.hud!.relogio.inimigos(false);
      if (msg.situacao === "EM_ANDAMENTO") this.hud!.toast(`Rodada ${msg.rodada}: sua vez!`, "info");
    }, LIMITE_FASE_INIMIGOS_MS);
  }

  private bauAberto(msg: MsgBauAberto): void {
    this.fila(async () => {
      const itens = msg.itens.map((i) => (i.quantidade > 1 ? `${i.nome} ×${i.quantidade}` : i.nome)).join(", ");
      this.hud!.log(`${this.hud!.apelido(msg.jogador)} abriu um baú ${NOME_RARIDADE[msg.raridade] ?? ""}${itens ? `: ${itens}` : " (vazio)"}`);
      await this.animador!.bauAberto(msg);
    });
  }

  private mapa(msg: MsgMapa): void {
    this.fila(async () => {
      this.marcadores?.limpar();
      this.hud!.expedicao({ modo: msg.modo, andar: msg.andar, andares: msg.andares });
      this.hud!.anunciarAndar(msg.andar, msg.andares);
      await this.cena!.trocarMapa(msg.mapa, msg.regiao_id);
      // se o estado do andar novo chegou antes do `mapa`, ele foi apagado na troca: aplica de novo
      const e = this.ultimoEstado;
      if (e && e.andar === msg.andar) { this.cena!.aplicarEstado(e); this.contexto!.atualizar(e); }
    });
  }

  private extraido(msg: MsgExtraido): void {
    this.fila(async () => {
      const nome = msg.jogador === this.eu ? "Você" : this.hud!.apelido(msg.jogador);
      await this.animador!.extraido(msg.jogador);
      const e = this.ultimoEstado;
      const j = e?.jogadores.find((x) => x.id === msg.jogador);
      const rival = !!e && ehPvpve(e) && msg.jogador !== this.eu && (j ? !doMeuGrupo(e, j) : msg.grupo !== undefined && msg.grupo !== e.grupo);
      if (rival) {          // outro grupo escapou: só registra (o loot dele saiu do mapa)
        const cor = NOME_COR[msg.grupo ?? j?.grupo ?? 0];
        const quem = j ? `${j.apelido}${cor ? ` (${cor})` : ""}` : `Alguém do grupo ${cor ?? "rival"}`;
        this.hud!.log(`⚔ ${quem} escapou por uma saída.`);
        return;
      }
      this.hud!.toast(msg.jogador === this.eu ? "Você extraiu! O loot da mochila está garantido." : `${nome} extraiu com o loot!`, "info");
      this.hud!.log(`${nome} extraiu.`);
    });
  }

  /** Ping é comunicação: aparece na hora, sem esperar a fila de animações. */
  private ping(msg: MsgPing): void {
    if (!this.cena || !this.hud) return;
    const apelido = msg.jogador === this.eu ? "você" : this.hud.apelido(msg.jogador);
    this.marcadores?.mostrar(msg, apelido);
    this.hud.log(`${apelido}: ${infoPing(msg.ping).frase}`);
  }

  /** Toque no card de um aliado: com uma carta escolhida na mira (modo tocar), passa ela para ele. */
  private cardTocado(id: number): void {
    const item = this.mira?.escolhido();
    const j = this.ultimoEstado?.jogadores.find((x) => x.id === id);
    if (!item || !j || id === this.eu) return;
    this.mira?.limpar();
    void this.passe?.passar(item, j);
  }

  /** Alguém desistiu: o boneco some num puff, o saco aparece no tile (estado seguinte) e o grupo é avisado. */
  private desistiu(msg: MsgDesistiu): void {
    if (msg.jogador === this.eu) { this.meuSaco = msg.itens_no_saco; this.mira?.limpar(); }
    this.fila(async () => {
      await this.animador!.desistiu(msg.jogador);
      if (msg.jogador === this.eu) return;                 // o meu fim vem na mensagem `fim`
      const saco = msg.itens_no_saco > 0 ? ` O loot (${msg.itens_no_saco} ${msg.itens_no_saco === 1 ? "item" : "itens"}) ficou num saco no chão.` : "";
      this.hud!.toast(`${msg.apelido} desistiu da expedição.${saco}`, "info");
      this.hud!.log(`⚑ ${msg.apelido} desistiu.${saco}`);
      if (msg.itens_no_saco > 0) this.marcadores?.mostrar({ tipo: "ping", jogador: 0, x: msg.x, y: msg.y, ping: "LOOT" }, "saco");
    });
  }

  private fim(msg: MsgFim): void {
    if (fimEhIndividual(msg, this.ultimoEstado)) {     // PvPvE/masmorra/desistência: só eu saí; a partida segue
      this.fila(() => {
        const pvp = !!this.ultimoEstado && ehPvpve(this.ultimoEstado);
        const p = this.ligarPvpve(pvp);
        if (this.ultimoEstado && !pvp) p.acompanhar(this.ultimoEstado);
        p.fimIndividual(msg, msg.resultado === "DESISTIU" ? this.meuSaco : null);
      });
      return;
    }
    const resumo: ResumoPartida = msg.resumo ?? { situacao: msg.situacao, rodadas: 0, mvp: null, jogadores: [] };
    this.terminou = true;
    this.fila(() => {
      this.mira?.limpar();
      this.hud?.relogio.encerrar();
      this.pvpve?.fimDaPartida();
      this.fecharFim?.();
      this.fecharFim = mostrarFim(resumo, this.eu, () => { this.encerrar(); this.op.sair(); }, this.ultimoEstado?.modo);
    });
  }

  encerrar(): void {
    if (this.encerrado) return;
    this.encerrado = true;
    window.removeEventListener("resize", this.telaMudou);
    window.removeEventListener("orientationchange", this.telaMudou);
    screen.orientation?.removeEventListener?.("change", this.telaMudou);
    this.pararDpr?.();
    this.pararDpr = null;
    cancelAnimationFrame(this.quadroTela);
    this.quadroTela = 0;
    clearTimeout(this.esperaTela);
    this.dicas.destruir();
    this.mira?.destruir();
    this.passe?.destruir();
    this.fecharFim?.();
    this.hud?.destruir();
    this.menuPing?.destruir();
    this.contexto?.destruir();
    this.barraChefe?.destruir();
    this.pvpve?.destruir();
    this.marcadores?.limpar();
    this.jogo?.destroy(true);
  }
}

/** Faixa fixa enquanto a conexão está caída: diz o que está acontecendo e deixa tentar já ou sair. */
class AvisoConexao {
  private el: HTMLElement | null = null;

  constructor(private tela: HTMLElement, private acoes: { tentar(): void; sair(): void }) {}

  mostrar(texto: string, podeTentar: boolean): void {
    if (!this.el) {
      this.el = document.createElement("div");
      this.el.className = "aviso-conexao";
      this.el.setAttribute("role", "alert");
      this.el.innerHTML = `<span class="aviso-conexao-icone" aria-hidden="true"></span><span class="aviso-conexao-texto"></span>
        <button type="button" class="aviso-conexao-tentar">Reconectar agora</button>
        <button type="button" class="fraco aviso-conexao-sair">Voltar ao menu</button>`;
      this.el.querySelector<HTMLButtonElement>(".aviso-conexao-tentar")!.onclick = () => this.acoes.tentar();
      this.el.querySelector<HTMLButtonElement>(".aviso-conexao-sair")!.onclick = () => this.acoes.sair();
      this.tela.appendChild(this.el);
    }
    this.el.querySelector(".aviso-conexao-texto")!.textContent = texto;
    this.el.querySelector<HTMLElement>(".aviso-conexao-tentar")!.hidden = !podeTentar;
    this.el.classList.toggle("fatal", !podeTentar);
  }

  esconder(): void {
    this.el?.remove();
    this.el = null;
  }
}

/** Liga o WebSocket da partida ao cliente e o mantém vivo: se a conexão cai sem a partida ter
 *  acabado (rede, redeploy do servidor, 4408 lento, 4429 inundação), reconecta sozinho com espera
 *  crescente reenviando o token; o servidor manda `inicio` e `estado` de novo (salas.conectar) e a
 *  mesma ClientePartida continua. Token recusado (4401) ou fora da partida (4403): para e oferece
 *  voltar ao menu. Devolve uma função que encerra tudo. */
export function iniciarPartida(partidaId: number, token: string, aoSair: () => void): () => void {
  const protocolo = location.protocol === "https:" ? "wss" : "ws";
  const url = `${protocolo}://${location.host}/ws/${partidaId}`;
  let ws: WebSocket | null = null;
  let fechado = false;
  let tentativas = 0;
  let espera = 0;
  let ultimoAviso = 0;
  const tela = document.getElementById("tela-jogo") ?? document.body;
  const sair = () => { encerrar(); aoSair(); };
  const aviso = new AvisoConexao(tela, { tentar: () => conectar(), sair });
  const cliente = new ClientePartida({
    enviar: (msg) => {
      if (ws?.readyState === WebSocket.OPEN) { ws.send(JSON.stringify(msg)); return; }
      // nada some em silêncio: sem conexão, o clique avisa (o próximo estado repõe a tela)
      if (performance.now() - ultimoAviso > AVISO_SEM_CONEXAO_MS) {
        ultimoAviso = performance.now();
        cliente.hud?.toast("Sem conexão com o servidor: a ação não foi enviada. Reconectando…");
      }
    },
    sair: aoSair,
  });

  function conectar(): void {
    if (fechado) return;
    clearTimeout(espera);
    if (ws && ws.readyState <= WebSocket.OPEN) { ws.onclose = null; ws.close(); }
    const s = new WebSocket(url);
    ws = s;
    s.onopen = () => s.send(JSON.stringify({ token }));   // token na 1ª mensagem, fora da URL (e dos logs)
    s.onmessage = (ev) => {
      if (ws !== s) return;
      let msg: Msg;
      try { msg = JSON.parse(ev.data); } catch { return; }
      if (msg?.tipo === "inicio") {                        // autenticado: a conexão está de pé
        tentativas = 0;
        aviso.esconder();
        cliente.conexao(true);
      }
      cliente.receber(msg);
    };
    s.onclose = (ev) => { if (ws === s) caiu(ev.code); };
  }

  function caiu(codigo: number): void {
    if (fechado) return;
    cliente.conexao(false);
    if (codigo === FECHA_SESSAO || codigo === FECHA_FORA) {
      const motivo = cliente.errosAntesDoInicio.at(-1)
        ?? (codigo === FECHA_SESSAO ? "Sua sessão expirou: entre de novo." : "Você não está nesta partida.");
      if (!cliente.iniciado) { encerrar(); alert(motivo); aoSair(); return; }
      aviso.mostrar(`${motivo} Volte ao menu para continuar.`, false);
      return;
    }
    if (cliente.acabou) return;                            // o fim já está na tela: nada a reconectar
    const ms = ESPERAS_RECONECTAR_MS[Math.min(tentativas, ESPERAS_RECONECTAR_MS.length - 1)];
    tentativas++;
    aviso.mostrar(`Conexão com o servidor perdida. Reconectando em ${Math.round(ms / 1000)} s… (tentativa ${tentativas})`, true);
    espera = window.setTimeout(conectar, ms);
  }

  const voltouARede = () => { if (!fechado && ws?.readyState === WebSocket.CLOSED) conectar(); };
  window.addEventListener("online", voltouARede);

  function encerrar(): void {
    if (fechado) return;
    fechado = true;
    clearTimeout(espera);
    window.removeEventListener("online", voltouARede);
    aviso.esconder();
    cliente.conexao(true);
    if (ws) { ws.onclose = null; ws.close(); }
    cliente.encerrar();
  }

  conectar();
  return () => { encerrar(); };
}
