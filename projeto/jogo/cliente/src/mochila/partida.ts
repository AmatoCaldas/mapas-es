import { som } from "../audio";
import "../estilos/mochila.css";
import { esc } from "../html";
import type { CartaMao, Estado, Item, ItemChao, Mochila } from "../tipos";
import { intencaoMover, Organizador, type Intencao, type Mao, type Soltura } from "./arraste";
import { BarraItens } from "./barra";
import { BolsoSeguro, motivoForaDoBolso } from "./bolso";
import { carregarCatalogo, itemDoChao } from "./catalogo";
import { esconderDica, type AcaoPainel } from "./dica";
import { rotacaoDe, tamanhoForma } from "./forma";
import { GradeMochila } from "./grade";
import { ListaItens } from "./lista";
import { espacoNaPilha, primeiroEspaco } from "./regras";
import { avisar, tremer } from "./visual";

/** Mochila na partida: barra de itens no HUD + painel "organizar" por cima do jogo (Tab / I),
 *  modo mochila cheia (item flutuando) e o chão do próprio tile. Fala com o servidor pelo WebSocket. */

export interface AcoesMochilaPartida {
  enviar(msg: object): void;
  arrastando(item: Item | null): void;
  soltarNoMapa(item: Item, cx: number, cy: number): void;
}

const ESPERA_MS = 4000;          // sem resposta do servidor: dá a ação por aceita (o próximo estado corrige)

/** Bolso seguro no estado pessoal (pendência das ondas: `bolso`/`tem_bolso`). Pode vir como argumento de
 *  `atualizar` ou junto da própria mochila; servidor que não manda = sem casa do bolso no painel. */
export interface BolsoPartida { bolso?: Item | null; tem_bolso?: boolean; }
let instancia: MochilaPartida | null = null;

/** Item → formato de carta que a cena usa para acender o alcance. */
export function comoCarta(it: Item): CartaMao {
  return { carta_id: it.carta_id, carta: it.nome, categoria: it.categoria, valor: it.valor, efeito: "", alcance: it.alcance,
    quantidade: it.quantidade };
}

/** Servidor v1 (sem mochila): a mão vira itens 1×1 para a barra continuar funcionando até o merge. */
export function mochilaDaMao(mao: CartaMao[]): Mochila {
  const m: Mochila = { largura: 6, altura: 4, itens: [] };
  for (const c of mao) {
    const lugar = primeiroEspaco(m, { largura: 1, altura: 1 });
    m.itens.push({ id: c.carta_id, carta_id: c.carta_id, nome: c.carta, descricao: "", categoria: c.categoria, tipo_item: "CONSUMIVEL",
      raridade: "COMUM", icone: "", largura: 1, altura: 1, girado: false, local: "MOCHILA", x: lugar?.x ?? 0, y: lugar?.y ?? 0,
      quantidade: c.quantidade, empilha: 99, nivel: 0, valor: c.valor, alcance: c.alcance, area: 0, municao: null, efeito: null,
      preco: 0, em_risco: false });
  }
  return m;
}

export class MochilaPartida {
  private barra: BarraItens;
  private org: Organizador;
  private grade: GradeMochila;
  private chao: ListaItens;
  private bolso: BolsoSeguro;
  private bolsoItem: Item | null = null;
  private temBolso = false;
  private sobreposto: HTMLElement;
  private dica: HTMLElement;
  private mochila: Mochila = { largura: 6, altura: 4, itens: [] };
  private chaoAqui: ItemChao[] = [];
  private flutuante: ItemChao | null = null;
  private podeJogar = false;
  private podeOrganizar = false;                 // organizar só exige a vez do grupo (não gasta ação)
  private encaixando: number | null = null;      // "Encaixar automático" pedido para este item do chão
  private legado = false;
  private pendente: { ok: () => void; falha: (e: Error) => void; timer: number } | null = null;
  private teclas = (e: KeyboardEvent) => this.tecla(e);

  constructor(barraEl: HTMLElement, private tela: HTMLElement, private acoes: AcoesMochilaPartida) {
    instancia?.destruir();                       // partida nova: a anterior larga os eventos
    instancia = this;
    void carregarCatalogo();
    this.barra = new BarraItens(barraEl, {
      arrastando: (it) => acoes.arrastando(it),
      soltar: (it, cx, cy) => acoes.soltarNoMapa(it, cx, cy),
      abrirMochila: () => this.abrir(),
      pegar: (ic) => void this.org.executar(intencaoMover(itemDoChao(ic), -1, -1)),
    });
    this.sobreposto = document.createElement("div");
    this.sobreposto.className = "mc-sobreposto oculta";
    this.org = new Organizador({
      raiz: this.sobreposto,
      zonas: () => (this.aberto() ? [this.grade, this.chao, ...(this.temBolso ? [this.bolso] : [])] : []),
      executar: (i) => this.executar(i),
      foraDaGrade: "descartar",
      textoDescartar: (it) => ({
        titulo: `Largar ${it.nome}${it.quantidade > 1 ? ` ×${it.quantidade}` : ""} no chão?`,
        texto: it.em_risco ? "Fica no seu tile: você ou um colega pode pegar de volta." : "Fica no seu tile: dá para pegar de volta.",
        botao: "Largar",
      }),
    });
    this.grade = new GradeMochila(this.org, {
      podeCombinar: (mao) => mao.item.local === "MOCHILA",
      acoesToque: (it, el): AcaoPainel[] => [
        ...this.grade.acoesBasicas(it),
        ...(this.temBolso && !motivoForaDoBolso(it, true, this.bolsoItem)
          ? [{ rotulo: "Para o bolso seguro", fazer: () => void this.org.executar({ tipo: "bolso", item: it }, el) }] : []),
        { rotulo: "Largar no chão", perigo: true, fazer: () => void this.org.descartar(it, el) },
      ],
    });
    // bolso seguro: o loot valioso vai para cá durante a expedição e não se perde se você cair
    this.bolso = new BolsoSeguro(this.org, {
      mochila: () => this.mochila,
      aoAtivar: (it, el) => void this.org.executar(intencaoMover(it, -1, -1), el),
      acoesToque: (it, el): AcaoPainel[] => [
        { rotulo: "Para a mochila", principal: true, fazer: () => void this.org.executar(intencaoMover(it, -1, -1), el) },
      ],
    });
    this.bolso.ligar();
    this.chao = new ListaItens(this.org, {
      classe: "mc-chao", titulo: "No chão, aqui", vazio: "Nada no chão. Solte um item aqui para largá-lo.",
      aceitar: (mao: Mao): Soltura => (mao.item.local === "MOCHILA" ? { tipo: "descartar" } : { tipo: "nada" }),
      aoAtivar: (it) => void this.org.executar(intencaoMover(it, -1, -1)),
      mochila: () => this.mochila,
      acoesToque: (it) => [{ rotulo: "Pegar", principal: true, fazer: () => void this.org.executar(intencaoMover(it, -1, -1)) }],
    });
    this.dica = document.createElement("div");
    this.montar();
    tela.appendChild(this.sobreposto);
    window.addEventListener("keydown", this.teclas);
  }

  private montar(): void {
    const cartao = document.createElement("div");
    cartao.className = "mc-cartao mc-organizar";
    cartao.setAttribute("role", "dialog");
    cartao.setAttribute("aria-label", "Mochila");
    const topo = document.createElement("header");
    topo.className = "mc-cartao-topo";
    topo.innerHTML = `<div><h2>Mochila</h2><span class="mc-sub"></span></div>`;
    const fechar = document.createElement("button");
    fechar.className = "fraco";
    fechar.innerHTML = "Fechar <kbd class='so-teclado'>Tab</kbd>";
    fechar.onclick = () => this.fechar();
    topo.appendChild(fechar);
    this.dica.className = "mc-faixa-dica";
    const corpo = document.createElement("div");
    corpo.className = "mc-cartao-corpo";
    const lado = document.createElement("div");
    lado.className = "mc-lado";
    this.bolso.el.hidden = true;                 // só aparece quando o estado diz que o bolso foi comprado
    lado.append(this.bolso.el, this.chao.el);
    corpo.append(this.grade.el, lado);
    const pe = document.createElement("footer");
    pe.className = "mc-atalhos";
    pe.innerHTML = `<span><kbd>arraste</kbd> mover</span><span><kbd>R</kbd>/<kbd>botão direito</kbd> girar</span>
      <span>mesmo item = empilhar · receita = combinar</span><span>soltar fora = largar no chão</span>
      <span><kbd>setas</kbd><kbd>Enter</kbd><kbd>Del</kbd> teclado</span>`;
    const peToque = document.createElement("footer");
    peToque.className = "mc-atalhos mc-atalhos-toque";
    peToque.innerHTML = `<span><b>toque longo</b> pega a peça</span><span><b>toque</b> mostra a carta</span>
      <span><b>Girar</b> aparece embaixo enquanto segura</span><span>soltar fora = largar no chão</span>`;
    cartao.append(topo, this.dica, corpo, pe, peToque);
    this.sobreposto.appendChild(cartao);
    this.sobreposto.addEventListener("pointerdown", (e) => { if (e.target === this.sobreposto && !this.flutuante) this.fechar(); });
  }

  // ------------------------------------------------------------------ estado vindo do servidor
  atualizar(estado: Estado, eu: number, mochila: Mochila | null | undefined, mao: CartaMao[] | undefined, podeJogar: boolean,
    bolso?: BolsoPartida): void {
    this.legado = !mochila;
    this.mochila = mochila ?? mochilaDaMao(mao ?? []);
    this.lerBolso(bolso ?? (mochila as (Mochila & BolsoPartida) | null | undefined) ?? undefined);
    this.podeJogar = podeJogar;
    const meu = estado.jogadores.find((j) => j.id === eu);
    // espelha _participante (motor/mochila.py): vez do grupo, partida em andamento, de pé e ainda na expedição
    this.podeOrganizar = !!meu && estado.fase === "JOGADORES" && estado.situacao === "EM_ANDAMENTO" && meu.vida > 0
      && (meu.resultado ?? "EM_JOGO") === "EM_JOGO";
    this.chaoAqui = (estado.chao ?? []).filter((c) => meu && c.x === meu.x && c.y === meu.y);
    if (this.flutuante && !this.chaoAqui.some((c) => c.id === this.flutuante!.id)) {
      // o item flutuante foi para a mochila (ou outro pegou): sai do modo mochila cheia
      if (this.mochila.itens.some((i) => i.id === this.flutuante!.id)) som.tocar("encaixar");
      this.flutuante = null;
      this.encaixando = null;
    }
    this.barra.desenhar(this.mochila, podeJogar, this.chaoAqui);
    this.desenharPainel();
    this.resolverPendente();
  }

  /** `tem_bolso` liga a casa do bolso; sem o campo (servidor que ainda não manda), fica como estava. */
  private lerBolso(b: BolsoPartida | undefined): void {
    if (!b || b.tem_bolso === undefined) return;
    this.temBolso = !!b.tem_bolso;
    this.bolsoItem = this.temBolso ? b.bolso ?? null : null;
  }

  /** {tipo:'mochila_cheia', item}: abre o organizar com o item flutuando. */
  mochilaCheia(item: ItemChao): void {
    if (this.encaixando === item.id) this.semEspaco(itemDoChao(item));   // o servidor também não achou lugar
    this.encaixando = null;
    this.flutuante = item;
    if (!this.chaoAqui.some((c) => c.id === item.id)) this.chaoAqui = [item, ...this.chaoAqui];
    this.abrir();
    som.tocar("alerta");
  }

  /** Erro do servidor: se estávamos esperando uma ação da mochila, ela mostra aqui. */
  erro(mensagem: string): boolean {
    if (!this.pendente) return false;
    const p = this.pendente;
    this.pendente = null;
    clearTimeout(p.timer);
    p.falha(new Error(mensagem));
    if (!this.aberto()) avisar(this.tela, mensagem);
    return true;
  }

  private desenharPainel(): void {
    this.grade.definir(this.mochila);
    const itensChao = this.chaoAqui.map(itemDoChao);
    this.chao.definir(itensChao);
    this.chao.destacar(this.flutuante?.id ?? null);
    this.bolso.el.hidden = !this.temBolso;
    this.bolso.definir(this.bolsoItem, this.temBolso);
    const sub = this.sobreposto.querySelector(".mc-sub")!;
    sub.textContent = this.legado ? "Servidor antigo: a mochila de verdade chega com o servidor v2"
      : this.podeOrganizar ? "Sua vez: organizar é livre, não gasta ação" : "Fora da sua vez: o servidor pode recusar";
    this.desenharDica();
  }

  private desenharDica(): void {
    const f = this.flutuante;
    this.dica.classList.toggle("oculta", !f);
    if (!f) return;
    this.dica.innerHTML = `<b>Mochila cheia!</b> <span>${esc(f.nome)} não coube. Arraste para um espaço livre, largue outro item no chão
      para abrir espaço, ou deixe-o no chão.</span>`;
    const encaixar = document.createElement("button");
    encaixar.textContent = "Encaixar automático";
    encaixar.onclick = () => this.encaixar(f, encaixar);
    const deixar = document.createElement("button");
    deixar.className = "fraco";
    deixar.textContent = "Deixar no chão";
    deixar.onclick = () => { this.flutuante = null; this.fechar(); };
    this.dica.append(encaixar, deixar);
  }

  /** Pede ao servidor o 1º espaço livre; se nem a grade nem uma pilha comportam o item, avisa em vez de falhar calado. */
  private encaixar(f: ItemChao, botao: HTMLElement): void {
    const it = itemDoChao(f);
    const pilha = this.mochila.itens.some((m) => espacoNaPilha(it, m) > 0);
    if (!pilha && !primeiroEspaco(this.mochila, it)) { this.semEspaco(it, botao); return; }
    this.encaixando = f.id;
    void this.org.executar(intencaoMover(it, -1, -1));
  }

  private semEspaco(it: Item, el: HTMLElement | null = this.dica.querySelector("button")): void {
    const n = tamanhoForma(it);
    avisar(this.sobreposto, `${it.nome} (${n} ${n === 1 ? "célula" : "células"}) não cabe em nenhuma posição, nem girando: `
      + "largue algo no chão ou reorganize a mochila.");
    tremer(el);
    som.tocar("erro");
  }

  // ------------------------------------------------------------------ ações → WebSocket
  /** Converte a intenção em mensagem do contrato e espera o próximo estado (ou o erro). */
  private executar(i: Intencao): Promise<void> {
    if (this.legado) return Promise.reject(new Error("Organizar a mochila precisa do servidor v2"));
    const msg = this.mensagem(i);
    if (i.tipo === "mover" && i.x >= 0) this.grade.simularMover(i.item, i.x, i.y, i.rotacao);
    return new Promise<void>((ok, falha) => {
      this.resolverPendente();
      const timer = window.setTimeout(() => this.resolverPendente(), ESPERA_MS);
      this.pendente = { ok, falha: (e) => { this.grade.restaurar(); falha(e); }, timer };
      this.acoes.enviar(msg);
    });
  }

  private mensagem(i: Intencao): object {
    const it = i.item;
    const doChao = it.local === "CHAO";
    switch (i.tipo) {
      case "mover":
        // sem posição: o servidor acha espaço (do chão = pegar; do bolso = mover para a mochila)
        if (i.x < 0) return doChao ? { acao: "pegar", item: it.id } : { acao: "mochila_mover", item: it.id, local: "MOCHILA" };
        // `rotacao` é da v3 (S2); `girado` segue junto para o servidor da v2
        return doChao ? { acao: "pegar", item: it.id, x: i.x, y: i.y, rotacao: i.rotacao, girado: i.girado }
          : { acao: "mochila_mover", item: it.id, local: "MOCHILA", x: i.x, y: i.y, rotacao: i.rotacao, girado: i.girado };
      case "empilhar": {
        const { x, y } = i.alvo;   // soltar sobre a mesma carta = mover para a origem da pilha
        const rotacao = rotacaoDe(i.alvo), girado = rotacao % 2 === 1;
        return doChao ? { acao: "pegar", item: it.id, x, y, rotacao, girado }
          : { acao: "mochila_mover", item: it.id, local: "MOCHILA", x, y, rotacao, girado };
      }
      case "combinar": return { acao: "mochila_combinar", item: it.id, alvo: i.alvo.id };
      case "descartar": return { acao: "descartar", item: it.id };
      case "guardar":                                             // na partida não há baú; só o bolso
      case "bolso": return { acao: "mochila_mover", item: it.id, local: "BOLSO" };
    }
  }

  private resolverPendente(): void {
    if (!this.pendente) return;
    clearTimeout(this.pendente.timer);
    const ok = this.pendente.ok;
    this.pendente = null;
    ok();
  }

  // ------------------------------------------------------------------ abrir / fechar
  aberto(): boolean { return !this.sobreposto.classList.contains("oculta"); }

  abrir(): void {
    if (this.aberto()) { this.desenharPainel(); return; }
    this.desenharPainel();
    this.sobreposto.classList.remove("oculta");
    this.sobreposto.classList.add("entrando");
    setTimeout(() => this.sobreposto.classList.remove("entrando"), 200);
    this.grade.focar();
  }

  fechar(): void {
    if (this.org.segurando()) this.org.cancelar();
    esconderDica();
    this.flutuante = null;
    this.sobreposto.classList.add("oculta");
  }

  alternar(): void { if (this.aberto()) this.fechar(); else this.abrir(); }

  private tecla(e: KeyboardEvent): void {
    if (this.tela.classList.contains("oculta") || document.querySelector(".mc-dialogo-fundo")) return;
    const alvo = e.target as HTMLElement;
    if (alvo.tagName === "INPUT" || alvo.tagName === "TEXTAREA") return;
    if (e.key === "Tab" || e.key === "i" || e.key === "I") {
      if (this.org.segurando()) return;
      e.preventDefault();
      this.alternar();
    } else if (e.key === "Escape" && this.aberto() && !this.org.segurando()) {
      e.preventDefault();
      this.fechar();
    }
  }

  destruir(): void {
    window.removeEventListener("keydown", this.teclas);
    this.org.destruir();
    this.grade.destruir();
    this.sobreposto.remove();
    esconderDica();
    if (instancia === this) instancia = null;
  }
}
