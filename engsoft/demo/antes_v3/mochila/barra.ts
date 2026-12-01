import { som } from "../audio";
import { esc } from "../html";
import { miraAtual, modoTocarAtivo, salvarModoMira } from "../jogo/mira";
import type { Item, ItemChao, Mochila } from "../tipos";
import { itemDoChao } from "./catalogo";
import { bloquearDica, esconderDica, mostrarDica } from "./dica";
import { celulasOcupadas } from "./grade";
import { municaoDisponivel, usaveis } from "./regras";
import { elIcone, tremer } from "./visual";

/** Barra de itens usáveis no HUD da partida (substitui a mão de cartas da v1): armas e consumíveis
 *  da mochila. A mira (jogo/mira.ts) cuida de arrastar até o mapa ou, no modo tocar, de escolher a
 *  carta e depois o alvo; sem mira (página de teste), o arraste antigo continua valendo.
 *  No celular a barra rola na horizontal: o arraste da carta é para cima (touch-action: pan-x).
 *  v3: arrastar a carta até um aliado colado (no mapa ou no card dele) passa o item (jogo/passar.ts). */

const ICONE_PX = 40;
const ICONE_CHAO_PX = 24;
const SIMBOLO: Record<string, string> = { ATAQUE: "⚔", DEFESA: "⛨", SUPORTE: "✚" };

export interface AcoesBarra {
  arrastando(item: Item | null): void;
  soltar(item: Item, cx: number, cy: number): void;
  abrirMochila(): void;
  pegar(item: ItemChao): void;
}

export class BarraItens {
  private ativa = false;

  constructor(private el: HTMLElement, private acoes: AcoesBarra) {
    el.classList.add("mc-barra-raiz");
  }

  desenhar(m: Mochila, podeJogar: boolean, chaoAqui: ItemChao[]): void {
    this.ativa = podeJogar;
    const itens = usaveis(m);
    const casas = itens.map((it) => this.casa(it, m));
    if (!itens.length) {
      const v = document.createElement("div");
      v.className = "mc-barra-vazia";
      v.textContent = "Nenhuma arma ou consumível na mochila";
      casas.push(v);
    }
    const ocupadas = celulasOcupadas(m);           // formas de Tetris: conta célula, não a caixa
    const total = m.largura * m.altura;
    const botao = document.createElement("button");
    botao.className = "mc-barra-mochila";
    botao.title = "Abrir a mochila para organizar (Tab ou I)";
    botao.innerHTML = `<span class="mc-barra-mochila-nome">Mochila <kbd>Tab</kbd></span>
      <span class="mc-medidor"><span style="width:${Math.round((100 * ocupadas) / total)}%"></span></span>
      <small>${ocupadas}/${total}</small>`;
    botao.onclick = () => this.acoes.abrirMochila();
    const partes: HTMLElement[] = [...casas, botao];
    if (miraAtual()) partes.push(this.botaoModoMira());
    if (chaoAqui.length) partes.push(this.chao(chaoAqui));
    this.el.replaceChildren(...partes);
  }

  private casa(it: Item, m: Mochila): HTMLElement {
    const c = document.createElement("div");
    const semMunicao = it.tipo_item === "ARMA" && !!it.municao && municaoDisponivel(m, it.municao) === 0;
    const escolhida = miraAtual()?.escolhidoId() === it.id;
    c.className = `mc-slot r-${it.raridade} ${it.categoria} ${this.ativa && !semMunicao ? "" : "inativa"} ${escolhida ? "selecionada" : ""}`;
    c.dataset.item = String(it.id);
    // itens compridos deitam na barra para caber
    const deitado = it.altura > it.largura;
    const cel = Math.floor(ICONE_PX / Math.max(it.largura, it.altura));
    const icone = elIcone({ ...it, rotacao: deitado ? 1 : 0, girado: deitado }, cel);
    const caixa = document.createElement("div");
    caixa.className = "mc-slot-icone";
    caixa.appendChild(icone);
    c.appendChild(caixa);
    // o valor de verdade para quem joga (nível, bônus da classe, munição, FORTE): o mesmo da prévia
    const valor = miraAtual()?.valorDe(it) ?? it.valor;
    c.insertAdjacentHTML("beforeend", `<span class="mc-slot-valor"${valor !== it.valor ? ` title="${it.valor} da carta + bônus"` : ""}>${SIMBOLO[it.categoria]}${valor}</span>`);
    if (it.tipo_item === "ARMA" && it.municao) {
      const n = municaoDisponivel(m, it.municao);
      c.insertAdjacentHTML("beforeend", `<span class="mc-slot-mun ${n === 0 ? "falta" : ""}" title="munição">➶${n}</span>`);
    } else if (it.tipo_item === "CONSUMIVEL") {
      c.insertAdjacentHTML("beforeend", `<span class="mc-slot-qtd">×${it.quantidade}</span>`);
    }
    c.insertAdjacentHTML("beforeend", `<span class="mc-slot-nome">${esc(it.nome)}</span>`);
    // dica: o mouse passando; no toque, segurar a carta parada (o toque "passa por cima" ao encostar)
    c.addEventListener("pointerenter", (ev) => { if (ev.pointerType !== "touch") mostrarDica(it, c, m); });
    c.addEventListener("pointerleave", () => esconderDica());
    c.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0) return;
      const mira = miraAtual();
      if (!this.ativa || semMunicao) {
        tremer(c);
        if (mira) mira.recusarCarta(it); else if (semMunicao) som.tocar("erro");
        return;
      }
      if (mira) mira.pegarCarta(ev, c, it, () => { mostrarDica(it, c, m); bloquearDica(true); });
      else this.arrastar(ev, c, it);
    });
    return c;
  }

  private chao(itens: ItemChao[]): HTMLElement {
    const box = document.createElement("div");
    box.className = "mc-barra-chao";
    box.innerHTML = `<small>No chão</small>`;
    for (const ic of itens.slice(0, 4)) {
      const b = document.createElement("button");
      b.className = `mc-chao-item r-${ic.raridade}`;
      b.title = `Pegar ${ic.nome}${ic.quantidade > 1 ? ` ×${ic.quantidade}` : ""}`;
      // a forma vem do catálogo (o ItemChao não traz): a Armadura 2×3 encolhe na casa, deitada se for comprida
      const it = itemDoChao(ic);
      const deitado = it.altura > it.largura;
      b.appendChild(elIcone({ ...it, rotacao: deitado ? 1 : 0, girado: deitado },
        Math.floor(ICONE_CHAO_PX / Math.max(it.largura, it.altura, 1))));
      b.onclick = () => this.acoes.pegar(ic);
      box.appendChild(b);
    }
    return box;
  }

  /** Modo da mira no PC: arrastar (padrão) ou tocar (clica a carta, depois o alvo). */
  private botaoModoMira(): HTMLElement {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "fraco mc-barra-mira";
    const tocar = modoTocarAtivo();
    b.textContent = tocar ? "⌖ Tocar" : "✥ Arrastar";
    b.title = tocar ? "Mira: clique na carta e depois no alvo (clique para voltar a arrastar)"
      : "Mira: arraste a carta até o alvo (clique para mirar com dois cliques: carta, depois alvo)";
    b.setAttribute("aria-pressed", String(tocar));
    b.onclick = () => {
      salvarModoMira(tocar ? "arrastar" : "tocar");
      miraAtual()?.limpar();
      b.replaceWith(this.botaoModoMira());
    };
    return b;
  }

  /** Arrasto até o mapa sem a mira (página de teste): fantasma no cursor, alcance aceso pela cena. */
  private arrastar(ev: PointerEvent, el: HTMLElement, item: Item): void {
    ev.preventDefault();
    bloquearDica(true);
    const fantasma = el.cloneNode(true) as HTMLElement;
    fantasma.classList.add("mc-slot-fantasma");
    document.body.appendChild(fantasma);
    el.classList.add("levantada");
    const mover = (e: PointerEvent) => { fantasma.style.left = `${e.clientX}px`; fantasma.style.top = `${e.clientY}px`; };
    mover(ev);
    this.acoes.arrastando(item);
    som.tocar("carta");
    const fim = (e: PointerEvent | null) => {
      window.removeEventListener("pointermove", mover);
      window.removeEventListener("pointerup", soltar);
      window.removeEventListener("keydown", tecla, true);
      fantasma.remove();
      el.classList.remove("levantada");
      bloquearDica(false);
      this.acoes.arrastando(null);
      if (e) this.acoes.soltar(item, e.clientX, e.clientY);
    };
    const soltar = (e: PointerEvent) => fim(e);
    const tecla = (e: KeyboardEvent) => { if (e.key === "Escape") { e.preventDefault(); fim(null); } };
    window.addEventListener("pointermove", mover);
    window.addEventListener("pointerup", soltar);
    window.addEventListener("keydown", tecla, true);
  }
}
