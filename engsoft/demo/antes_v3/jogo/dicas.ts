import "../estilos/dicas.css";
import { centroBloco, centroTile } from "../iso";
import type { Estado } from "../tipos";
import type { CenaJogo } from "./cena";
import {
  PRIORIDADE_URGENTE, carregarMemoria, dicaMochilaCheia, dicaTimer, dicasDoEstado, salvarMemoria,
  type Ancora, type Dica, type IdDica, type Memoria, type Pontos,
} from "./dicas-regras";

/** Dicas contextuais da partida: um balão por vez, perto do que importa (o tile, o botão, o relógio),
 *  disparado pelas mensagens do servidor. Some sozinho quando a pessoa faz o que a dica pede, tem
 *  "Entendi" e "Não mostrar mais dicas" (localStorage). As regras (o quê e onde) ficam em dicas-regras.ts.
 *  Gancho em partida.ts: `observar(msg)` no fim de `receber` e `destruir()` ao sair. */

const LEITURA_MIN_MS = 6000;       // sumiu antes disso (o contexto acabou): a dica pode voltar outra vez
/** O passo a passo da 1ª partida só termina fazendo (ou com "Entendi"): o turno que vira sozinho não conta. */
const SO_FAZENDO: ReadonlySet<IdDica> = new Set(["andar", "usar_item", "terminar_turno"]);
const PAUSA_MS = 1400;             // fôlego entre uma dica e a próxima (urgentes não esperam)
const TIQUE_MS = 250;              // relógio e painel da mochila
const MARGEM_PX = 10;
const CAUDA_PX = 12;
const CABECA_PX = 30;              // px do mundo acima do centro do tile: o balão fica sobre a cabeça
const CABECA_CHEFE_PX = 62;
const TOPO_PX = 118;               // dica sem âncora: no canto de cima, embaixo do painel da partida (longe dos avisos do centro)
/** Dica comum que ficou esse tempo na tela conta como vista e sai: não fica tapando o jogo nem volta a cada rodada. */
const LEITURA_MAX_MS = 15000;
/** Quem acabou de entrar (no meio da rodada) não recebe "Tempo acabando!" como 1º balão. */
const CARENCIA_TIMER_MS = 15000;
/** O que o balão não pode cobrir: botões presos no mapa, barras do topo, barra de itens e "Terminar turno". */
const OBSTACULOS = [
  ".contexto-botao:not(.fora)", "#hud-chefe:not(.oculta)", "#hud-mare:not(.oculta)", "#hud-timer:not(.oculta)",
  "#hud-mao", "#btn-pronto", "#hud-partida",
];
const OBSTACULOS_MOCHILA = [".mc-sobreposto:not(.oculta) .mc-casa.flutuante", ".mc-sobreposto:not(.oculta) .mc-faixa-dica button"];
const RAIO_JOGADOR_PX = 14;        // px do mundo: largura do boneco para o balão não cobrir o próprio jogador
/** Mirando ou arrastando uma carta: o balão some até acabar (ele tapava o herói, a retícula e o painel). */
const OCUPADO = ".mira-fantasma, .mc-slot-fantasma, .mira-painel:not(.oculta)";
/** HUD e tamanho do balão medidos no máximo a cada tanto (ler layout a cada quadro custava caro no celular). */
const MEDIR_MS = 200;
const PESO_ALVO = 3;               // cobrir o que a dica explica (a barra, o botão) é pior que cobrir o resto
const FOLGA_PX = 4;

interface Caixa { left: number; top: number; right: number; bottom: number; peso?: number; }
interface Medidas { quando: number; dica: IdDica; w: number; h: number; obstaculos: Caixa[]; }
interface Lugar { left: number; top: number; cauda: "cima" | "baixo" | null; }
const SELO: Record<Dica["tom"], string> = { info: "?", perigo: "!", ouro: "✦" };

// eslint-disable-next-line @typescript-eslint/no-explicit-any -- mesmas mensagens JSON que partida.ts lê campo a campo
type Msg = any;

interface Atual { dica: Dica; desde: number; }

export class Dicas {
  private eu = 0;
  private versao = 0;
  private estado: Estado | null = null;
  private memoria: Memoria = carregarMemoria();
  private vistas = new Set<IdDica>(this.memoria.vistas);
  private atual: Atual | null = null;
  private balao: HTMLElement | null = null;
  private pausaAte = 0;
  private espera = 0;
  private quadro = 0;
  private tique = 0;
  private prazo: number | null = null;     // ms no relógio do servidor
  private deslocamento = 0;                // servidor − cliente
  private parado = false;
  private inicioEm = 0;
  /** O balão está escondido (mochila aberta, mira ativa): o tempo de leitura não corre. */
  private coberto = false;
  private medidas: Medidas | null = null;
  private escrito = "";
  private readonly invalidar = (): void => { this.medidas = null; };
  /** "Terminar turno" clicado de verdade (o auto-pronto do relógio não ensina nada). */
  private readonly aoClicar = (ev: MouseEvent): void => {
    if ((ev.target as Element | null)?.closest?.("#btn-pronto")) this.concluir("terminar_turno");
  };

  constructor(private cena: () => CenaJogo | null) {
    if (this.memoria.desligadas) this.parado = true;
  }

  /** Recebe TODAS as mensagens do servidor (depois de partida.ts tratá-las). */
  observar(msg: Msg): void {
    if (this.parado || !msg) return;
    const meu = msg.jogador === this.eu;
    switch (msg.tipo) {
      case "inicio":
        this.eu = msg.eu;
        this.versao = 0;                         // reconexão: o servidor pode ter reiniciado a contagem
        if (this.tique) break;                   // reconexão: relógio e clique já estão ligados
        this.inicioEm = performance.now();
        this.tique = window.setInterval(() => this.aCadaTique(), TIQUE_MS);
        document.addEventListener("click", this.aoClicar, true);
        window.addEventListener("resize", this.invalidar);
        break;
      case "estado":
        if (msg.versao <= this.versao) return;
        this.versao = msg.versao;
        if (msg.estado?.prazo_fase !== undefined) this.definirPrazo(msg.estado.prazo_fase);
        this.naFila(() => this.aoEstado(msg.estado));
        break;
      case "timer":
        if (msg.agora) this.deslocamento = Date.parse(msg.agora) - Date.now();
        this.definirPrazo(msg.prazo_fase);
        break;
      case "movimento":
        if (meu) this.naFila(() => { this.concluir("andar"); if (msg.coletas?.length) this.concluir("item_chao"); });
        break;
      case "jogada": if (meu) this.naFila(() => this.concluir("usar_item")); break;
      case "bau_aberto": if (meu) this.naFila(() => this.concluir("bau")); break;
      case "mochila_cheia": this.naFila(() => this.mochilaCheia(msg.item?.nome ?? "O item")); break;
      case "fase_inimigos": this.naFila(() => { this.sumir("telegrafia"); this.sumir("timer"); }); break;
      case "mapa": this.naFila(() => this.concluir("escada")); break;
      case "extraido": if (meu) this.naFila(() => { this.concluir("extracao"); this.esconder(); }); break;
      case "fim": this.esconder(); break;
    }
  }

  destruir(): void {
    this.parado = true;
    clearInterval(this.tique);
    document.removeEventListener("click", this.aoClicar, true);
    window.removeEventListener("resize", this.invalidar);
    clearTimeout(this.espera);
    this.esconder();
  }

  /** Espera as animações da cena: a dica aparece junto com o que ela explica, não antes. */
  private naFila(f: () => void): void {
    const c = this.cena();
    if (c) c.enfileirar(() => { if (!this.parado) f(); });
    else f();
  }

  private definirPrazo(prazo: string | null): void {
    this.prazo = prazo ? Date.parse(prazo) : null;
  }

  // ------------------------------------------------------------------ escolher a dica
  private aoEstado(e: Estado): void {
    this.estado = e;
    const lista = dicasDoEstado(e, this.eu, this.vistas, this.pontos(e), toque());
    const a = this.atual;
    if (a && a.dica.id !== "mochila_cheia" && a.dica.id !== "timer") {
      const nova = lista.find((d) => d.id === a.dica.id);
      if (!nova) this.sumir(a.dica.id);                  // o contexto acabou (andou, abriu, saiu da área…)
      else if (nova.texto !== a.dica.texto || nova.titulo !== a.dica.titulo) this.mostrar(nova, a.desde);
      else this.atual = { ...a, dica: nova };           // mesma dica, âncora nova (o alvo andou)
    }
    this.escolher(lista);
  }

  private pontos(e: Estado): Pontos {
    try { return this.cena()?.objetos?.pontos(e) ?? { escadas: [], extracoes: [] }; } catch { return { escadas: [], extracoes: [] }; }
  }

  /** Outro item não coube com o balão aberto: o texto passa a falar do item que está flutuando agora. */
  private mochilaCheia(nome: string): void {
    const d = dicaMochilaCheia(nome, toque());
    if (this.atual?.dica.id === "mochila_cheia") this.mostrar(d, this.atual.desde);
    else this.oferecer(d);
  }

  private oferecer(d: Dica | null): void {
    if (d && !this.vistas.has(d.id)) this.escolher([d]);
  }

  /** Mostra a melhor da lista se a tela está livre — ou se ela é urgente e a da tela não. */
  private escolher(lista: Dica[]): void {
    if (this.parado) return;
    const melhor = lista.find((d) => d.id !== this.atual?.dica.id);
    if (!melhor) return;
    const urgente = melhor.prioridade >= PRIORIDADE_URGENTE;
    if (this.atual) {
      if (urgente && melhor.prioridade > this.atual.dica.prioridade) this.mostrar(melhor);
      return;
    }
    const falta = this.pausaAte - performance.now();
    if (falta <= 0 || urgente) { this.mostrar(melhor); return; }
    this.reavaliarEm(falta);
  }

  /** Depois do fôlego, olha o estado mais recente de novo. */
  private reavaliarEm(ms: number): void {
    clearTimeout(this.espera);
    this.espera = window.setTimeout(() => { if (this.estado && !this.atual && !this.parado) this.aoEstado(this.estado); }, ms);
  }

  /** Relógio (a dica do tempo) e painel da mochila (a dica da mochila cheia some quando ele fecha). */
  private aCadaTique(): void {
    if (this.parado) return;
    const restante = this.prazo === null ? null : Math.ceil((this.prazo - (Date.now() + this.deslocamento)) / 1000);
    const recemChegou = performance.now() - this.inicioEm < CARENCIA_TIMER_MS;
    const timer = recemChegou ? null : dicaTimer(restante, this.estado, this.eu);
    if (timer) this.oferecer(timer);
    else if (this.atual?.dica.id === "timer") this.sumir("timer");
    const a = this.atual;
    if (a && this.coberto) { this.atual = { ...a, desde: a.desde + TIQUE_MS }; return; }   // escondido: a leitura não corre
    if (a && !SO_FAZENDO.has(a.dica.id) && a.dica.id !== "mochila_cheia" && performance.now() - a.desde > LEITURA_MAX_MS) {
      this.fechar(true);
      return;
    }
    if (this.atual?.dica.id === "mochila_cheia" && !this.mochilaAberta() && performance.now() - this.atual.desde > 600) {
      this.concluir("mochila_cheia");
    }
  }

  // ------------------------------------------------------------------ fim de uma dica
  /** A pessoa fez o que a dica pedia (ou clicou em Entendi): não volta mais. */
  private concluir(id: IdDica): void {
    if (this.atual?.dica.id === id) this.fechar(true);
    else this.marcarVista(id);
  }

  /** O contexto sumiu: só conta como vista se ficou tempo bastante na tela. */
  private sumir(id: IdDica): void {
    if (this.atual?.dica.id !== id) return;
    this.fechar(!SO_FAZENDO.has(id) && performance.now() - this.atual.desde >= LEITURA_MIN_MS);
  }

  private fechar(vista: boolean): void {
    if (!this.atual) return;
    if (vista) this.marcarVista(this.atual.dica.id);
    this.atual = null;
    this.pausaAte = performance.now() + PAUSA_MS;
    this.removerBalao(true);
    this.reavaliarEm(PAUSA_MS);
  }

  private marcarVista(id: IdDica): void {
    if (this.vistas.has(id)) return;
    this.vistas.add(id);
    this.memoria = { ...this.memoria, vistas: [...this.vistas] };
    salvarMemoria(this.memoria);
  }

  private desligar(): void {
    this.memoria = { ...this.memoria, desligadas: true };
    salvarMemoria(this.memoria);
    this.destruir();
  }

  private esconder(): void {
    this.atual = null;
    this.removerBalao(false);
  }

  // ------------------------------------------------------------------ o balão (DOM)
  private mostrar(d: Dica, desde = performance.now()): void {
    const trocou = this.atual?.dica.id !== d.id;
    this.atual = { dica: d, desde };
    if (trocou) this.removerBalao(false);
    if (!this.balao) this.balao = this.criarBalao();
    const b = this.balao;
    b.className = `dica-balao tom-${d.tom}${trocou ? " entrando" : ""}`;
    b.dataset.dica = d.id;
    b.querySelector(".dica-selo")!.textContent = SELO[d.tom];
    b.querySelector(".dica-titulo")!.textContent = d.titulo;
    b.querySelector(".dica-texto")!.innerHTML = d.texto;      // texto fixo de dicas-regras.ts (nome de item já escapado)
    this.medidas = null;
    this.escrito = "";
    this.posicionar();
    cancelAnimationFrame(this.quadro);
    this.quadro = requestAnimationFrame(this.aCadaQuadro);
  }

  private criarBalao(): HTMLElement {
    const b = document.createElement("aside");
    b.setAttribute("role", "status");
    b.setAttribute("aria-live", "polite");
    b.innerHTML = `<div class="dica-corpo">
      <header class="dica-cabeca"><span class="dica-selo" aria-hidden="true"></span><b class="dica-titulo"></b></header>
      <p class="dica-texto"></p>
      <footer class="dica-botoes">
        <button type="button" class="dica-ok" data-som="nenhum">Entendi</button>
        <button type="button" class="dica-desligar" data-som="nenhum">Não mostrar mais dicas</button>
      </footer></div><span class="dica-cauda" aria-hidden="true"></span>`;
    b.querySelector<HTMLButtonElement>(".dica-ok")!.onclick = () => this.fechar(true);
    b.querySelector<HTMLButtonElement>(".dica-desligar")!.onclick = () => this.desligar();
    (document.getElementById("tela-jogo") ?? document.body).appendChild(b);
    return b;
  }

  private removerBalao(saindo: boolean): void {
    cancelAnimationFrame(this.quadro);
    const b = this.balao;
    this.balao = null;
    this.medidas = null;
    this.escrito = "";
    this.coberto = false;
    if (!b) return;
    if (!saindo) { b.remove(); return; }
    b.classList.add("saindo");                          // a saída é CSS; com menos movimento dura 1 ms
    b.style.pointerEvents = "none";
    window.setTimeout(() => b.remove(), 200);
  }

  private readonly aCadaQuadro = (): void => {
    if (!this.balao || !this.atual) return;
    this.posicionar();
    this.quadro = requestAnimationFrame(this.aCadaQuadro);
  };

  /** Preso ao alvo a cada quadro (a câmera anda); nunca sai da tela nem cobre o que explica:
   *  tenta o lado pedido, o oposto, à esquerda e à direita do alvo, e fica com o que menos cobre
   *  (se ainda cobre algo, sobe/desce/desvia do que cobre). O HUD é medido no máximo a cada
   *  MEDIR_MS e o DOM só é escrito quando a posição muda. */
  private posicionar(): void {
    const b = this.balao, a = this.atual;
    if (!b || !a) return;
    const coberto = (this.mochilaAberta() && a.dica.id !== "mochila_cheia") || !!document.getElementById("fim-partida")
      || (a.dica.id !== "mochila_cheia" && !!document.querySelector(OCUPADO));
    if (coberto !== this.coberto) { this.coberto = coberto; b.classList.toggle("escondida", coberto); this.escrito = ""; }
    if (coberto) return;
    const m = this.medir(b, a.dica);
    const alvo = this.pontoDaAncora(a.dica.ancora);
    const { w, h } = m;
    const caixa = (l: Lugar): Caixa => ({ left: l.left, top: l.top, right: l.left + w, bottom: l.top + h });
    const lugares = this.lugares(alvo, w, h);
    let melhor = lugares[0], menor = Infinity;
    for (const l of lugares) {
      const area = sobreposicao(caixa(l), m.obstaculos);
      if (area < menor) { melhor = l; menor = area; }
      if (area === 0) break;
    }
    if (menor > 0) {
      for (const l of this.desvios(caixa(melhor), m.obstaculos, w, h)) {
        const area = sobreposicao(caixa(l), m.obstaculos);
        if (area < menor) { melhor = l; menor = area; }
      }
    }
    const apontando = alvo.cauda && alvo.visivel && melhor.cauda !== null;
    const caudaX = Math.round(Math.min(w - 18, Math.max(18, alvo.x - melhor.left)));
    const assinatura = `${Math.round(melhor.left)},${Math.round(melhor.top)},${caudaX},${melhor.cauda},${apontando}`;
    if (assinatura === this.escrito) return;
    this.escrito = assinatura;
    b.style.transform = `translate(${Math.round(melhor.left)}px, ${Math.round(melhor.top)}px)`;
    b.style.setProperty("--cauda-x", `${caudaX}px`);
    b.classList.toggle("cauda-cima", melhor.cauda === "baixo");
    b.classList.toggle("sem-cauda", !apontando);
  }

  /** Tamanho do balão e caixas do HUD, guardados por MEDIR_MS (ou até o resize / a próxima dica). */
  private medir(b: HTMLElement, d: Dica): Medidas {
    const agora = performance.now();
    const m = this.medidas;
    if (m && m.dica === d.id && agora - m.quando < MEDIR_MS) return m;
    this.medidas = { quando: agora, dica: d.id, w: b.offsetWidth, h: b.offsetHeight, obstaculos: this.obstaculos(d) };
    return this.medidas;
  }

  /** Ainda cobrindo algo: logo acima/abaixo/ao lado de cada obstáculo que o balão pega. */
  private desvios(c: Caixa, obstaculos: Caixa[], w: number, h: number): Lugar[] {
    const prender = (left: number, top: number): Lugar => ({
      left: Math.min(window.innerWidth - w - MARGEM_PX, Math.max(MARGEM_PX, left)),
      top: Math.min(window.innerHeight - h - MARGEM_PX, Math.max(MARGEM_PX, top)), cauda: null,
    });
    const lista: Lugar[] = [];
    for (const o of obstaculos) {
      if (sobreposicao(c, [o]) === 0) continue;
      lista.push(prender(c.left, o.top - h - FOLGA_PX), prender(c.left, o.bottom + FOLGA_PX),
        prender(o.left - w - FOLGA_PX, c.top), prender(o.right + FOLGA_PX, c.top));
    }
    return lista;
  }

  /** Posições candidatas (já presas na tela), da preferida para a última opção. */
  private lugares(alvo: { x: number; y: number; lado: "cima" | "baixo" }, w: number, h: number): Lugar[] {
    const prender = (left: number, top: number, cauda: Lugar["cauda"]): Lugar => {
      const l = Math.min(window.innerWidth - w - MARGEM_PX, Math.max(MARGEM_PX, left));
      const t = Math.min(window.innerHeight - h - MARGEM_PX, Math.max(MARGEM_PX, top));
      // a cauda só aponta se o balão ficou onde devia (não foi empurrado pela borda)
      return { left: l, top: t, cauda: cauda && Math.abs(t - top) < 1 ? cauda : null };
    };
    const acima = prender(alvo.x - w / 2, alvo.y - h - CAUDA_PX, "cima");
    const abaixo = prender(alvo.x - w / 2, alvo.y + CAUDA_PX, "baixo");
    const lados = [prender(alvo.x - w - CAUDA_PX * 2, alvo.y - h / 2, null), prender(alvo.x + CAUDA_PX * 2, alvo.y - h / 2, null)];
    return alvo.lado === "cima" ? [acima, abaixo, ...lados] : [abaixo, acima, ...lados];
  }

  /** Retângulos (na janela) que o balão deve evitar: HUD, botões e o próprio jogador. O elemento que
   *  a dica explica (a barra, o Terminar turno) entra com peso maior: o balão aponta para ele, não o tapa. */
  private obstaculos(d: Dica): Caixa[] {
    const seletores = d.id === "mochila_cheia" ? OBSTACULOS_MOCHILA : OBSTACULOS;
    const alvoEl = d.ancora.tipo === "elemento" ? document.querySelector(d.ancora.seletor) : null;
    const caixas: Caixa[] = [];
    for (const sel of seletores) {
      for (const el of document.querySelectorAll<HTMLElement>(sel)) {
        const r = el.getBoundingClientRect();
        if (r.width > 0 && r.height > 0) {
          caixas.push({ left: r.left, top: r.top, right: r.right, bottom: r.bottom, peso: el === alvoEl ? PESO_ALVO : 1 });
        }
      }
    }
    const eu = this.caixaDoJogador(d);
    if (eu) caixas.push(eu);
    return caixas;
  }

  /** O boneco do jogador local na tela (se a dica não é sobre ele mesmo, o balão não pode cobri-lo). */
  private caixaDoJogador(d: Dica): Caixa | null {
    const cena = this.cena();
    const meu = this.estado?.jogadores.find((j) => j.id === this.eu);
    if (!cena?.cameras?.main || !meu || d.id === "mochila_cheia") return null;
    if (d.ancora.tipo === "tile" && d.ancora.tile[0] === meu.x && d.ancora.tile[1] === meu.y) return null;
    const u = cena.un(`j${this.eu}`);
    if (!u || !u.s.visible) return null;
    const a = cena.telaDoMundo(u.s.x - RAIO_JOGADOR_PX, u.s.y - u.alturaCabeca() - RAIO_JOGADOR_PX);
    const z = cena.telaDoMundo(u.s.x + RAIO_JOGADOR_PX, u.s.y + 4);
    return { left: a.x, top: a.y, right: z.x, bottom: z.y };
  }

  private pontoDaAncora(an: Ancora): { x: number; y: number; lado: "cima" | "baixo"; visivel: boolean; cauda: boolean } {
    const topo = { x: 0, y: TOPO_PX, lado: "baixo" as const, visivel: true, cauda: false };   // x 0: preso na margem esquerda
    if (an.tipo === "topo") return topo;
    if (an.tipo === "elemento") {
      const el = document.querySelector<HTMLElement>(an.seletor);
      const r = el?.getBoundingClientRect();
      if (!r || r.width === 0) return topo;              // elemento escondido: vai para o topo
      return { x: r.left + r.width / 2, y: an.lado === "cima" ? r.top - 4 : r.bottom + 4, lado: an.lado, visivel: true, cauda: true };
    }
    const cena = this.cena();
    if (!cena?.cameras?.main) return topo;
    const tam = an.tamanho ?? 1;
    const c = tam > 1 ? centroBloco(an.tile[0], an.tile[1], tam) : centroTile(an.tile[0], an.tile[1]);
    const dy = an.lado === "cima" ? -(tam > 1 ? CABECA_CHEFE_PX : CABECA_PX) : 6;
    const p = cena.telaDoMundo(c.x, c.y + dy);
    return { x: p.x, y: p.y, lado: an.lado, visivel: p.visivel, cauda: true };
  }

  private mochilaAberta(): boolean {
    return !!document.querySelector(".mc-sobreposto:not(.oculta)");
  }
}

/** O toque é o ponteiro principal (celular/tablet): dicas sem mouse e teclado (como mochila/dica.ts). */
function toque(): boolean {
  return typeof matchMedia === "function" && matchMedia("(hover: none) and (pointer: coarse)").matches;
}

/** Área do balão que cai sobre os obstáculos (0 = livre), com o peso de cada um. */
function sobreposicao(c: Caixa, obstaculos: Caixa[]): number {
  let total = 0;
  for (const o of obstaculos) {
    const w = Math.min(c.right, o.right) - Math.max(c.left, o.left);
    const h = Math.min(c.bottom, o.bottom) - Math.max(c.top, o.top);
    if (w > 0 && h > 0) total += w * h * (o.peso ?? 1);
  }
  return total;
}
