import "../estilos/turno.css";
import "../estilos/celular.css";
import "./partida-v3.css";
import { som, type NomeSom } from "../audio";
import { esc } from "../html";
import { MochilaPartida } from "../mochila/partida";
import { aindaNaVez, telaPequena, vidaMaxima } from "./cena";
import type { CartaMao, Classe, Estado, Item, Jogador, Mochila, Modo } from "../tipos";
import { fraseVoltaConexao, recebedores, seloDe, tempoFora } from "./presenca";
import { NOME_COR, corGrupo, doMeuGrupo, ehPvpve, meuGrupo, rivais } from "./pvpve/regras";
import { PainelSair } from "./sair";

export interface AcoesHud {
  pronto(): void;
  arrastando(item: Item | null): void;
  soltar(item: Item, clientX: number, clientY: number): void;
  enviar(msg: object): void;         // ações da mochila (mochila_mover, pegar, descartar…)
  voltar(): void;
  /** Desistir da expedição (já confirmado no painel do Sair). */
  desistir(): void;
  /** Tocou o card de um jogador do grupo (com uma carta escolhida, é passar para ele). */
  cardTocado(jogador: number): void;
  /** Botão ⇄ no card de quem está colado em você: escolher o que passar. */
  passarPara(jogador: number): void;
}

const $ = (id: string) => document.getElementById(id)!;
const NOME_MODO: Record<Modo, string> = { CLASSICO: "Clássico", MASMORRA: "Masmorra", PVPVE: "Mapa do Chefe" };
const ANUNCIO_MS = 2600;
const TOAST_MS = 4200;
const TEMPO_FORA_MS = 20_000;          // "caiu há X min" no card se atualiza sozinho

/** Modo e andar da expedição (vêm do `inicio`, da mensagem `mapa` e do estado, o que chegar). */
export interface InfoExpedicao { modo?: Modo; andar?: number; andares?: number; }

export class Hud {
  private estado?: Estado;
  private podeJogar = false;
  private info: InfoExpedicao = {};
  readonly relogio = new RelogioTurno();
  /** Barra de itens (no lugar da mão de cartas) e o painel da mochila. */
  readonly mochila: MochilaPartida;
  private readonly btnSair: HTMLButtonElement;
  private readonly painelSair: PainelSair;
  /** Celular/tablet: o painel do grupo recolhe (só o seu card) e este botão abre os outros. */
  private readonly btnGrupo: HTMLButtonElement;
  private mochilaAtual: Mochila | null = null;
  /** Quem já esteve conectado nesta sessão: a 1ª entrada de alguém não é "reconectou". */
  private readonly jaConectados = new Set<number>();
  private readonly relogioFora: number;
  /** Clique/toque nos cards do grupo: ⇄ abre o passar; o card com uma carta escolhida passa ela. */
  private readonly cliqueGrupo = (ev: MouseEvent): void => {
    const el = (ev.target as HTMLElement).closest<HTMLElement>(".membro[data-jogador]");
    if (!el) return;
    const id = Number(el.dataset.jogador);
    if ((ev.target as HTMLElement).closest(".membro-passar")) { ev.stopPropagation(); this.acoes.passarPara(id); return; }
    this.acoes.cardTocado(id);
  };
  /** Roda do mouse sobre a barra de itens: rola na horizontal (com a mochila cheia ela passa da tela). */
  private readonly rolarBarra = (ev: WheelEvent): void => {
    const barra = ev.currentTarget as HTMLElement;
    if (barra.scrollWidth <= barra.clientWidth || Math.abs(ev.deltaX) > Math.abs(ev.deltaY)) return;
    ev.preventDefault();
    barra.scrollLeft += ev.deltaY;
  };

  constructor(private eu: number, private classes: Classe[], private acoes: AcoesHud) {
    this.mochila = new MochilaPartida($("hud-mao"), $("tela-jogo"), {
      enviar: (msg) => this.acoes.enviar(msg),
      arrastando: (item) => this.acoes.arrastando(item),
      soltarNoMapa: (item, cx, cy) => this.acoes.soltar(item, cx, cy),
    });
    $("btn-pronto").onclick = () => this.acoes.pronto();
    const voltar = document.getElementById("btn-voltar");     // painel de fim da v1 (o novo é o fim.ts)
    if (voltar) voltar.onclick = () => this.acoes.voltar();
    document.getElementById("fim")?.classList.add("oculta");
    $("hud-log").innerHTML = "";
    $("hud-mao").addEventListener("wheel", this.rolarBarra, { passive: false });
    this.painelSair = new PainelSair($("tela-jogo"), { menu: () => this.acoes.voltar(), desistir: () => this.acoes.desistir() });
    this.btnSair = this.criarBotaoSair();
    this.btnGrupo = this.criarBotaoGrupo();
    $("hud-grupo").addEventListener("click", this.cliqueGrupo);
    this.relogioFora = window.setInterval(() => this.atualizarTempoFora(), TEMPO_FORA_MS);
  }

  /** Posso usar carta agora? (minha vez, de pé, com ação) — a mira pergunta. */
  get podeAgir(): boolean { return this.podeJogar; }

  /** Por que a carta não vai agora: o toast da mira quando a barra está apagada. */
  motivoParado(): string {
    const e = this.estado;
    const eu = e?.jogadores.find((j) => j.id === this.eu);
    if (!e || !eu) return "Espere a sua vez.";
    if (e.situacao !== "EM_ANDAMENTO") return "A partida acabou.";
    if (eu.resultado === "EXTRAIU") return "Você já extraiu.";
    if (eu.resultado === "DESISTIU") return "Você desistiu desta expedição.";
    if (eu.vida <= 0) return "Você caiu: não dá para usar itens.";
    if (e.fase !== "JOGADORES") return "Espere: é a vez dos inimigos.";
    if (!aindaNaVez(eu)) return "Você já terminou o turno.";
    if (eu.acoes <= 0) return "Sem ações nesta rodada: termine o turno.";
    return "Agora não dá para usar itens.";
  }

  private criarBotaoGrupo(): HTMLButtonElement {
    document.getElementById("btn-grupo")?.remove();
    const b = document.createElement("button");
    b.id = "btn-grupo";
    b.type = "button";
    b.className = "fraco";
    b.setAttribute("aria-controls", "hud-grupo");
    b.setAttribute("aria-expanded", "false");
    b.onclick = () => {
      const aberto = $("tela-jogo").classList.toggle("grupo-aberto");
      b.setAttribute("aria-expanded", String(aberto));
      this.rotularGrupo();
    };
    $("hud-topo").insertBefore(b, $("hud-grupo"));
    return b;
  }

  private rotularGrupo(): void {
    const e = this.estado;
    const n = e ? (ehPvpve(e) ? meuGrupo(e) : e.jogadores).length : 0;
    const aberto = $("tela-jogo").classList.contains("grupo-aberto");
    this.btnGrupo.textContent = `Grupo ${n} ${aberto ? "▴" : "▾"}`;
    this.btnGrupo.title = aberto ? "Recolher o painel do grupo" : "Ver o grupo todo";
  }

  /** "Sair" no canto: abre o painel com as duas saídas (ir ao menu e voltar depois, ou desistir). */
  private criarBotaoSair(): HTMLButtonElement {
    document.getElementById("btn-sair-partida")?.remove();
    const b = document.createElement("button");
    b.id = "btn-sair-partida";
    b.type = "button";
    b.className = "fraco";
    b.textContent = "Sair";
    b.title = "Ir ao menu (você volta direto para a partida ao entrar) ou desistir da expedição";
    b.onclick = () => this.painelSair.abrir(this.estado, this.eu, this.mochilaAtual);
    $("tela-jogo").appendChild(b);
    return b;
  }

  /** Encerra o que roda sozinho (o relógio) e o que escuta a janela (a mochila); chame ao sair da partida. */
  destruir(): void {
    this.relogio.destruir();
    this.mochila.destruir();
    this.painelSair.fechar();
    clearInterval(this.relogioFora);
    document.getElementById("hud-grupo")?.removeEventListener("click", this.cliqueGrupo);
    this.btnSair.remove();
    this.btnGrupo.remove();
    document.getElementById("tela-jogo")?.classList.remove("grupo-aberto");
    document.getElementById("hud-mao")?.removeEventListener("wheel", this.rolarBarra);
  }

  atualizar(e: Estado, mochila?: Mochila, mao?: CartaMao[]): void {
    this.avisarPresenca(this.estado, e);
    for (const j of e.jogadores) if (j.conectado || j.desconectado_desde) this.jaConectados.add(j.id);
    if (mochila) this.mochilaAtual = mochila;
    this.estado = e;
    const eu = e.jogadores.find((j) => j.id === this.eu);
    // PvPvE: o painel e a contagem de prontos são só do seu grupo (os rivais vão no marcador lateral)
    const grupo = ehPvpve(e) ? meuGrupo(e) : e.jogadores;
    const vivos = grupo.filter((j) => j.vida > 0 && (j.resultado ?? "EM_JOGO") === "EM_JOGO");
    const prontos = vivos.filter((j) => j.pronto).length;
    const minhaVez = e.fase === "JOGADORES" && e.situacao === "EM_ANDAMENTO";
    this.expedicao({ modo: e.modo, andar: e.andar, andares: e.andares });
    $("hud-partida").innerHTML =
      `<b>${esc(e.regiao)}</b> · rodada ${e.rodada}${this.seloExpedicao()}<br>` +
      `<span class="fase">${minhaVez ? "Vez do grupo" : "Vez dos inimigos"}</span>` +
      `<span class="hud-prontos"> · prontos ${prontos}/${vivos.length}</span> · inimigos ${e.inimigos.filter((i) => i.vida > 0).length}` +
      (ehPvpve(e) ? ` · <span class="selo-rivais">rivais à vista ${rivais(e).length}</span>` : "");
    const recebe = new Set(recebedores(e, this.eu).map((j) => j.id));
    $("hud-grupo").innerHTML = grupo.map((j) => this.card(e, j, recebe.has(j.id))).join("");
    // ausente posto pronto pelo servidor ainda joga: a 1ª ação o traz de volta (turno._voltou)
    const naVez = !!eu && aindaNaVez(eu);
    this.podeJogar = !!eu && minhaVez && eu.vida > 0 && naVez && eu.acoes > 0;
    const btn = $("btn-pronto") as HTMLButtonElement;
    btn.disabled = !eu || !minhaVez || !naVez || eu.vida === 0 || (eu.resultado ?? "EM_JOGO") !== "EM_JOGO";
    btn.textContent = eu?.pronto && !eu.ausente && minhaVez ? "Esperando o grupo…" : "Terminar turno";
    this.relogio.estado(e, prontos, vivos.length, rotuloEu(eu));
    this.rotularGrupo();
    this.mochila.atualizar(e, this.eu, mochila, mao, this.podeJogar);
  }

  /** Card de um jogador do grupo: vida, ações, selos (desconectado há X, desistiu, abandonou) e,
   *  para quem está colado em você, o botão ⇄ de passar item. */
  private card(e: Estado, j: Jogador, recebe: boolean): string {
    const classe = this.classes.find((c) => c.id === j.classe_id);
    const cor = ehPvpve(e) ? ` style="--cor-grupo:${corGrupo(j.grupo ?? e.grupo)}"` : "";
    const selo = seloDe(j);
    const fora = tempoFora(j.desconectado_desde, this.relogio.agoraServidor());
    const classes = ["membro", cor ? "com-grupo" : "", j.id === this.eu ? "eu" : "", selo === "extraiu" ? "extraiu" : "",
      selo === "desistiu" || selo === "abandonou" ? "saiu" : "", j.ausente ? "ausente" : "",
      j.conectado === false || fora ? "offline" : "", recebe ? "pode-receber" : ""].filter(Boolean).join(" ");
    const passar = recebe ? `<button type="button" class="membro-passar" title="Passar um item para ${esc(j.apelido)} (gasta 1 ação)"
      aria-label="Passar item para ${esc(j.apelido)}">⇄</button>` : "";
    const tempo = fora ? ` · <span class="selo-offline tempo-fora" data-desde="${esc(j.desconectado_desde ?? "")}">${fora}</span>`
      : j.conectado === false ? ' · <span class="selo-offline">sem conexão</span>' : "";
    return `<div${cor} class="${classes}" data-jogador="${j.id}">${selos(j)}<b>${esc(j.apelido)}</b> <span class="classe">${esc(classe?.nome ?? "aventureiro")}</span>${passar}
        <div class="barra"><span style="width:${Math.round((100 * j.vida) / vidaMaxima(j))}%"></span></div>
        <div class="membro-vida">❤ ${j.vida}/${vidaMaxima(j)}${j.escudo ? ` · 🛡 ${j.escudo}` : ""}</div>
        <div class="membro-detalhe">${detalhe(j, selo)}${tempo}</div></div>`;
  }

  /** Atualiza o "caiu há X min" sem redesenhar os cards. */
  private atualizarTempoFora(): void {
    const agora = this.relogio.agoraServidor();
    for (const el of document.querySelectorAll<HTMLElement>("#hud-grupo .tempo-fora[data-desde]")) {
      el.textContent = tempoFora(el.dataset.desde, agora) ?? "";
    }
  }

  /** Guarda o que vier de novo sobre modo e andar (campos ausentes não apagam os anteriores). */
  expedicao(info: InfoExpedicao): void {
    this.info = { modo: info.modo ?? this.info.modo, andar: info.andar ?? this.info.andar, andares: info.andares ?? this.info.andares };
  }

  /** "Masmorra · Andar 2/4" ao lado da região; nada no clássico sem andares. PvPvE: o seu grupo. */
  private seloExpedicao(): string {
    const { modo, andar, andares } = this.info;
    const g = this.estado?.grupo;
    if (modo === "PVPVE") {
      return ` · <span class="selo-modo">${esc(NOME_MODO.PVPVE)}</span>` +
        (g ? ` · <span class="selo-grupo" style="--cor-grupo:${corGrupo(g)}">grupo ${esc(NOME_COR[g] ?? String(g))}</span>` : "");
    }
    if (!modo || (modo === "CLASSICO" && !andar)) return "";
    const andarTxt = andar ? ` · <span class="selo-andar">Andar ${andar}${andares ? `/${andares}` : ""}</span>` : "";
    return ` · <span class="selo-modo">${esc(NOME_MODO[modo] ?? modo)}</span>${andarTxt}`;
  }

  /** Cartão grande no meio da tela ao chegar num andar novo. */
  anunciarAndar(andar: number, andares: number): void {
    document.querySelector(".anuncio-andar")?.remove();
    const el = document.createElement("div");
    el.className = "anuncio-andar";
    const ultimo = andar >= andares;
    el.innerHTML = `<small>${ultimo ? "Último andar" : "Descendo…"}</small><b>Andar ${andar}<span>/${andares}</span></b>
      ${ultimo ? "<em>O chefe espera na arena</em>" : ""}`;
    $("tela-jogo").appendChild(el);
    som.tocar("turno");
    setTimeout(() => el.remove(), ANUNCIO_MS);
  }

  /** Toasts quando alguém fica ausente, volta, cai, extrai ou perde a conexão (compara com o estado anterior). */
  private avisarPresenca(antes: Estado | undefined, agora: Estado): void {
    if (!antes) return;
    for (const j of agora.jogadores) {
      const a = antes.jogadores.find((x) => x.id === j.id);
      if (!a) continue;
      const rival = ehPvpve(agora) && !doMeuGrupo(agora, j);
      if (rival) continue;               // rivais: o aviso de queda é do pvpve/painel.ts; presença não é da sua conta
      if (a.vida > 0 && j.vida <= 0) {
        const perdeu = agora.modo === "MASMORRA" || ehPvpve(agora) ? " O loot da mochila ficou para trás." : "";
        this.toast(j.id === this.eu ? `Você caiu!${perdeu}` : `${j.apelido} caiu!${perdeu}`, "erro", "derrota");
        continue;
      }
      if (j.id === this.eu) {
        if (!a.ausente && j.ausente) this.toast("Você ficou 2 rodadas parado e está ausente: qualquer ação te traz de volta.");
        continue;
      }
      if (!a.ausente && j.ausente) this.toast(`${j.apelido} está ausente: passa a vez sozinho até voltar.`, "info");
      else if (a.ausente && !j.ausente) this.toast(`${j.apelido} voltou!`, "info");
      else if (!a.desconectado_desde && j.desconectado_desde) {
        this.toast(`${j.apelido} caiu da conexão: passa a vez sozinho até voltar.`, "info");
      } else if (a.desconectado_desde && !j.desconectado_desde && (j.resultado ?? "EM_JOGO") === "EM_JOGO") {
        this.toast(`${j.apelido} voltou para a partida!`, "info");
      } else if (a.conectado && j.conectado === false) this.log(`${j.apelido} caiu da conexão — o grupo não espera por ele.`);
      else if (a.conectado === false && j.conectado) this.log(fraseVoltaConexao(j.apelido, this.jaConectados.has(j.id)));
    }
  }

  toast(mensagem: string, tipo: "erro" | "info" = "erro", somNome: NomeSom = tipo === "info" ? "turno" : "erro"): void {
    som.tocar(somNome);
    const t = document.createElement("div");
    t.className = `toast ${tipo}`;
    t.textContent = mensagem;
    $("toasts").appendChild(t);
    setTimeout(() => t.remove(), TOAST_MS);
  }

  log(mensagem: string): void {
    const log = $("hud-log");
    const linha = document.createElement("div");
    linha.textContent = mensagem;
    log.appendChild(linha);
    while (log.children.length > 7) log.firstChild!.remove();
  }

  apelido(id: number): string {
    return this.estado?.jogadores.find((j) => j.id === id)?.apelido ?? "alguém";
  }
}

/** O que o relógio diz sobre mim: caído, morto, extraído, ausente ou já terminei (null = ainda jogando). */
function rotuloEu(eu: Jogador | undefined): string | null {
  if (!eu) return null;
  if (eu.resultado === "MORREU") return "Você morreu";
  if (eu.resultado === "EXTRAIU") return "Você extraiu";
  if (eu.resultado === "DESISTIU") return "Você desistiu";
  if (eu.vida <= 0) return "Você caiu: aguarde a cura";
  if (eu.ausente) return telaPequena() ? "Ausente: aja p/ voltar" : "Ausente: aja para voltar";
  return eu.pronto ? "Você terminou" : null;
}

/** Linha de detalhe do card: ações e passos, ou o selo de quem já saiu. */
function detalhe(j: Jogador, selo: ReturnType<typeof seloDe>): string {
  if (selo === "desistiu") return '<span class="selo-desistiu"><i class="ico-estado" style="--ico:url(/assets/estados/desistiu.png)"></i>desistiu</span>';
  if (selo === "abandonou") return '<span class="selo-desistiu">⏻ abandonou</span>';
  const acoes = `ações <span class="pips">${"●".repeat(j.acoes)}${"○".repeat(Math.max(0, 2 - j.acoes))}</span> · passos ${j.passos}`;
  if (selo === "extraiu") return `${acoes} · <span class="selo-extraiu">✦ extraiu</span>`;
  if (selo === "caiu") return `${acoes} · <b class="selo-morreu">☠ caiu</b>`;
  if (j.vida === 0) return `${acoes} · <b>caído</b>`;
  return j.pronto ? `${acoes} · <span class="pronto-ok">pronto</span>` : acoes;
}

/** Bolinha de conexão, ícone de desconectado e selo de ausente no card do grupo (campos opcionais). */
function selos(j: Jogador): string {
  const conexao = j.desconectado_desde
    ? '<i class="ico-estado ico-desconectado" style="--ico:url(/assets/estados/desconectado.png)" title="desconectado"></i>'
    : j.conectado === undefined ? ""
    : `<span class="conexao ${j.conectado ? "on" : "off"}" title="${j.conectado ? "conectado" : "sem conexão"}"></span>`;
  const ausente = j.ausente
    ? '<span class="selo-ausente" title="2 rodadas sem agir: passa a vez sozinho até voltar">zZ ausente</span>' : "";
  return conexao + ausente;
}

const ALERTA_S = 10;     // últimos segundos: pulsa em vermelho
const URGENTE_S = 5;     // e treme
const MEIO = 0.5;        // abaixo da metade do tempo a barra fica dourada
/** "Sem limite" no lobby: o servidor ainda vira a rodada em 10 min (teto do prazo). */
const TETO_SEM_LIMITE_S = 600;
const ULTIMO_MINUTO_S = 60;

/** Contador da vez do grupo. O prazo vem do servidor em ISO/UTC; o `agora` da mensagem `timer`
 *  corrige a diferença entre os relógios, então todos os jogadores veem o mesmo número. */
export class RelogioTurno {
  private readonly el: HTMLElement;
  private readonly num: HTMLElement;
  private readonly rotulo: HTMLElement;
  private readonly barra: HTMLElement;
  private prazo: number | null = null;      // ms no relógio do servidor
  private segundos = 0;
  private deslocamento = 0;                 // servidor − cliente, em ms
  private ativo = true;
  private vezDosInimigos = false;
  private texto = "Vez do grupo";
  private quadro = 0;
  private ultimoNum = -1;
  /** O que já está escrito no DOM: o tique (a cada quadro) só escreve o que mudou — escrever texto
   *  igual invalida o layout, e a dica, que lê posições no mesmo quadro, forçava um reflow. */
  private escrito = { rotulo: "", num: "", barra: "" };

  constructor() {
    document.getElementById("hud-timer")?.remove();
    this.el = document.createElement("div");
    this.el.id = "hud-timer";
    this.el.setAttribute("role", "timer");
    this.el.innerHTML = `<div class="timer-rotulo"></div>
      <div class="timer-linha"><span class="timer-num"></span><div class="timer-barra"><span></span></div></div>`;
    this.num = this.el.querySelector(".timer-num")!;
    this.rotulo = this.el.querySelector(".timer-rotulo")!;
    this.barra = this.el.querySelector(".timer-barra > span")!;
    (document.getElementById("tela-jogo") ?? document.body).appendChild(this.el);
    this.desenhar();
  }

  /** Agora no relógio do servidor (ms): o "caiu há X min" usa o mesmo relógio do `desconectado_desde`. */
  agoraServidor(): number { return Date.now() + this.deslocamento; }

  /** Mensagem `timer` do servidor (começo da vez do grupo, ou ao conectar). */
  sincronizar(msg: { prazo_fase: string | null; segundos: number; agora?: string }): void {
    if (msg.agora) this.deslocamento = Date.parse(msg.agora) - Date.now();
    this.definirPrazo(msg.prazo_fase, msg.segundos);
  }

  /** A cada estado: prazo, quantos estão prontos e a minha situação (`null` = ainda jogando). */
  estado(e: Estado, prontos: number, vivos: number, rotuloEu: string | null): void {
    this.ativo = e.situacao === "EM_ANDAMENTO";
    this.vezDosInimigos = e.fase === "INIMIGOS";
    if (e.prazo_fase !== undefined) this.definirPrazo(e.prazo_fase, e.segundos_turno ?? this.segundos);
    this.texto = `${rotuloEu ?? "Vez do grupo"} · ${prontos}/${vivos}`;
    this.desenhar();
  }

  /** Enquanto a fase dos inimigos é animada, o contador mostra a vez deles. */
  inimigos(agindo: boolean): void {
    this.vezDosInimigos = agindo;
    this.desenhar();
  }

  encerrar(): void {
    this.ativo = false;
    this.desenhar();
  }

  destruir(): void {
    cancelAnimationFrame(this.quadro);
    this.el.remove();
  }

  private definirPrazo(prazo: string | null, segundos: number): void {
    this.prazo = prazo ? Date.parse(prazo) : null;
    this.segundos = segundos;
    this.ultimoNum = -1;
  }

  private modo(nome: "contando" | "livre" | "inimigos"): void {
    for (const m of ["livre", "inimigos"]) this.el.classList.toggle(m, m === nome);
    if (nome !== "contando") for (const c of ["meio", "alerta", "urgente", "esgotado"]) this.el.classList.remove(c);
  }

  private desenhar(): void {
    cancelAnimationFrame(this.quadro);
    this.el.classList.toggle("oculta", !this.ativo);
    this.el.classList.toggle("pronto-eu", this.texto.startsWith("Você"));
    if (!this.ativo) return;
    if (this.vezDosInimigos) {
      this.modo("inimigos");
      this.escrever("rotulo", "Vez dos inimigos");
      this.escrever("num", "⚔");
    } else if (this.prazo === null) {
      this.modo("livre");
      this.escrever("rotulo", this.segundos === 0 ? `${this.texto} · sem limite` : this.texto);
      this.escrever("num", "∞");
    } else {
      this.modo("contando");
      this.tique();
    }
  }

  private escrever(onde: "rotulo" | "num", texto: string): void {
    if (this.escrito[onde] === texto) return;
    this.escrito[onde] = texto;
    (onde === "rotulo" ? this.rotulo : this.num).textContent = texto;
  }

  private readonly tique = (): void => {
    if (this.prazo === null) return;
    const restanteMs = this.prazo - (Date.now() + this.deslocamento);
    const s = Math.max(0, Math.ceil(restanteMs / 1000));
    // "sem limite" (segundos_turno 0) ainda tem o teto de 10 min do servidor: a barra mede contra ele
    const semLimite = this.segundos <= 0;
    const total = semLimite ? TETO_SEM_LIMITE_S : this.segundos;
    const fracao = Math.min(1, Math.max(0, restanteMs / (total * 1000)));
    const barra = `scaleX(${fracao.toFixed(3)})`;
    if (barra !== this.escrito.barra) { this.escrito.barra = barra; this.barra.style.transform = barra; }
    this.el.classList.toggle("meio", fracao < MEIO);
    this.el.classList.toggle("alerta", s > 0 && s <= ALERTA_S);
    this.el.classList.toggle("urgente", s > 0 && s <= URGENTE_S);
    this.el.classList.toggle("esgotado", s === 0);
    this.escrever("rotulo", s === 0 ? "Tempo esgotado!" : semLimite ? `${this.texto} · até 10 min` : this.texto);
    if (s !== this.ultimoNum) {
      if (s > 0 && s <= URGENTE_S && this.ultimoNum !== -1 && !this.texto.startsWith("Você")) som.tocar("alerta");
      this.ultimoNum = s;
      this.escrever("num", semLimite && s > ULTIMO_MINUTO_S ? "∞" : String(s));
      if (s <= ALERTA_S) {                     // reinicia o "bater" no início de cada segundo
        this.num.style.animation = "none";
        void this.num.offsetWidth;
        this.num.style.animation = "";
      }
    }
    if (restanteMs > -2000) this.quadro = requestAnimationFrame(this.tique);
  };
}
