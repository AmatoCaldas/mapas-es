import { som } from "../audio";
import { centroTile, distancia } from "../iso";
import type { Estado, Pos } from "../tipos";
import { aindaNaVez, type CenaJogo } from "./cena";

/** Botões que aparecem presos no mapa quando fazem sentido: "Descer" ao lado da escada,
 *  "Extrair" sobre o portal (pede confirmação: é sair da expedição com o loot) e "Abrir baú"
 *  ao lado de um baú fechado. A tecla E aciona o primeiro disponível. */

type Tipo = "descer" | "extrair" | "bau";
interface Opcao { tipo: Tipo; tile: Pos; texto: string; ativo: boolean; motivo: string; msg: object; }

const CONFIRMAR_MS = 3000;
const MARGEM_PX = 8;
const ROTULO: Record<Tipo, string> = { descer: "⬇ Descer", extrair: "✦ Extrair", bau: "Abrir baú" };

export class BotoesContexto {
  private raiz: HTMLElement;
  private opcoes: Opcao[] = [];
  private botoes = new Map<Tipo, HTMLButtonElement>();
  private armado = 0;               // até quando o "Extrair" espera a confirmação
  private teclas = (e: KeyboardEvent) => this.tecla(e);

  constructor(tela: HTMLElement, private cena: CenaJogo, private enviar: (msg: object) => void) {
    this.raiz = document.createElement("div");
    this.raiz.className = "contexto";
    tela.appendChild(this.raiz);
    window.addEventListener("keydown", this.teclas);
  }

  atualizar(e: Estado): void {
    this.opcoes = this.calcular(e);
    const vistos = new Set(this.opcoes.map((o) => o.tipo));
    for (const [t, b] of this.botoes) if (!vistos.has(t)) { b.remove(); this.botoes.delete(t); }
    for (const o of this.opcoes) this.desenhar(o);
    this.quadro();
  }

  private calcular(e: Estado): Opcao[] {
    const eu = this.cena.meu();
    if (!eu || eu.vida <= 0 || eu.resultado === "EXTRAIU" || e.situacao !== "EM_ANDAMENTO") return [];
    const aqui: Pos = [eu.x, eu.y];
    const minhaVez = e.fase === "JOGADORES" && aindaNaVez(eu);
    const foraDaVez = "Espere a vez do grupo";
    const { extracoes, escadas } = this.cena.objetos.pontos(e);
    const lista: Opcao[] = [];
    if (extracoes.some((p) => p[0] === eu.x && p[1] === eu.y)) {
      const aberta = this.cena.extracaoAberta();
      lista.push({ tipo: "extrair", tile: aqui, texto: ROTULO.extrair, ativo: aberta && minhaVez,
        motivo: !aberta ? "O portal só abre com o chefe derrotado" : minhaVez ? "Sair da expedição com o loot da mochila" : foraDaVez,
        msg: { acao: "extrair" } });
    }
    const escada = escadas.find((p) => distancia(p, aqui) <= 1);
    if (escada && distancia(escada, aqui) === 0) {          // o servidor só deixa descer EM CIMA da escada (RN26)
      lista.push({ tipo: "descer", tile: escada, texto: ROTULO.descer, ativo: minhaVez,
        motivo: minhaVez ? "Descer para o próximo andar (o grupo vivo precisa estar perto da escada)" : foraDaVez, msg: { acao: "descer" } });
    } else if (escada) {                                     // ao lado: o botão leva até ela
      const anda = minhaVez && this.cena.podeAndarAte(escada);
      lista.push({ tipo: "descer", tile: escada, texto: "⬇ Ir à escada", ativo: anda,
        motivo: !minhaVez ? foraDaVez : anda ? "Pise na escada para poder descer" : "Sem passos (ou a escada está ocupada)",
        msg: { acao: "mover", x: escada[0], y: escada[1] } });
    }
    const bau = this.cena.objetos.bausFechados().find((b) => distancia([b.x, b.y], aqui) <= 1);
    if (bau) {
      lista.push({ tipo: "bau", tile: [bau.x, bau.y], texto: ROTULO.bau, ativo: minhaVez && eu.acoes > 0,
        motivo: !minhaVez ? foraDaVez : eu.acoes > 0 ? "Gasta 1 ação" : "Sem ações nesta rodada", msg: { acao: "abrir_bau", bau: bau.id } });
    }
    return lista;
  }

  private desenhar(o: Opcao): void {
    let b = this.botoes.get(o.tipo);
    if (!b) {
      b = document.createElement("button");
      b.className = `contexto-botao contexto-${o.tipo}`;
      b.dataset.som = "nenhum";
      b.onclick = () => this.acionar(o.tipo);
      this.raiz.appendChild(b);
      this.botoes.set(o.tipo, b);
    }
    const confirmando = o.tipo === "extrair" && this.armado > performance.now();
    b.innerHTML = `${confirmando ? "Confirmar extração?" : o.texto}<kbd>E</kbd>`;
    b.disabled = !o.ativo;
    b.title = o.motivo;
    b.classList.toggle("confirmando", confirmando);
  }

  private acionar(tipo: Tipo): void {
    const o = this.opcoes.find((x) => x.tipo === tipo);
    if (!o || !o.ativo) { som.tocar("erro"); return; }
    if (tipo === "extrair" && this.armado < performance.now()) {
      this.armado = performance.now() + CONFIRMAR_MS;
      som.tocar("alerta");
      this.desenhar(o);
      setTimeout(() => { const atual = this.opcoes.find((x) => x.tipo === "extrair"); if (atual) this.desenhar(atual); }, CONFIRMAR_MS + 50);
      return;
    }
    this.armado = 0;
    som.tocar(tipo === "bau" ? "clique" : "turno");
    this.enviar(o.msg);
  }

  /** A cada quadro: cada botão fica sobre o seu tile. */
  quadro(): void {
    for (const o of this.opcoes) {
      const b = this.botoes.get(o.tipo);
      if (!b) continue;
      const c = centroTile(o.tile[0], o.tile[1]);
      const p = this.cena.telaDoMundo(c.x, c.y - (o.tipo === "extrair" ? 40 : 18));
      // preso na tela: o botão nunca some pela borda (meia largura + folga)
      const meia = b.offsetWidth / 2 + MARGEM_PX;
      const x = Math.min(window.innerWidth - meia, Math.max(meia, p.x));
      const y = Math.min(window.innerHeight - MARGEM_PX, Math.max(b.offsetHeight + MARGEM_PX, p.y));
      b.style.transform = `translate(-50%, -100%) translate(${Math.round(x)}px, ${Math.round(y)}px)`;
      b.classList.toggle("fora", !p.visivel);
    }
  }

  private tecla(e: KeyboardEvent): void {
    if (e.key !== "e" && e.key !== "E") return;
    const alvo = e.target as HTMLElement;
    if (alvo.tagName === "INPUT" || alvo.tagName === "TEXTAREA" || document.querySelector(".mc-sobreposto:not(.oculta)")) return;
    const o = this.opcoes.find((x) => x.ativo);
    if (!o) return;
    e.preventDefault();
    this.acionar(o.tipo);
  }

  destruir(): void {
    window.removeEventListener("keydown", this.teclas);
    this.raiz.remove();
  }
}
