import { som } from "../../audio";
import type { Estado, Pos } from "../../tipos";
import { MARE_ALERTA, limiteMare, nivelMare, normalizarExtracoes, olhos, saidaMaisPerto, setaNaTela, type NivelMare } from "./regras";

/** Barra da maré (PvPvE): quantas rodadas faltam até o mapa fechar, em gomos (os 5 últimos em
 *  vermelho), e a saída aberta mais perto. Nas últimas 5 rodadas: painel vermelho que treme,
 *  vinheta pulsando na tela, som de alerta a cada rodada e um anúncio grande ao entrar no alerta. */

const MAX_GOMOS = 40;            // acima disso a barra vira contínua
const ANUNCIO_MS = 2800;

export class BarraMare {
  private el: HTMLElement;
  private vinheta: HTMLElement;
  private ultima: number | null = null;

  constructor(private tela: HTMLElement) {
    this.el = document.createElement("div");
    this.el.id = "hud-mare";
    this.el.className = "oculta";
    this.el.setAttribute("role", "status");
    this.el.innerHTML = `<div class="mare-topo"><span class="mare-onda" aria-hidden="true"></span><span class="mare-rotulo">Maré</span>
        <b class="mare-num">–</b><small class="mare-txt">rodadas</small></div>
      <div class="mare-barra"></div><div class="mare-saida"></div>`;
    this.vinheta = document.createElement("div");
    this.vinheta.className = "mare-vinheta oculta";
    tela.append(this.el, this.vinheta);
  }

  atualizar(e: Estado, eu?: Pos): void {
    const restantes = e.rodadas_restantes;
    if (restantes === undefined || restantes === null) { this.el.classList.add("oculta"); return; }
    const limite = limiteMare(e) ?? restantes;
    const nivel = nivelMare(restantes);
    this.el.classList.remove("oculta");
    for (const n of ["calma", "subindo", "alerta", "fim"] as NivelMare[]) this.el.classList.toggle(n, n === nivel);
    this.el.querySelector(".mare-num")!.textContent = String(Math.max(0, restantes));
    this.el.querySelector(".mare-txt")!.textContent = restantes === 1 ? "rodada!" : "rodadas";
    this.desenharBarra(restantes, limite);
    this.desenharSaida(e, eu);
    const vin = this.vinheta;
    vin.classList.toggle("oculta", nivel !== "alerta" && nivel !== "fim");
    vin.style.setProperty("--forca", String(Math.min(1, (MARE_ALERTA + 1 - Math.max(0, restantes)) / MARE_ALERTA)));
    this.avisarMudanca(restantes);
    this.ultima = restantes;
  }

  private desenharBarra(restantes: number, limite: number): void {
    const barra = this.el.querySelector<HTMLElement>(".mare-barra")!;
    if (limite > MAX_GOMOS) {
      barra.classList.add("continua");
      barra.innerHTML = `<span style="width:${Math.max(0, Math.min(100, (100 * restantes) / limite)).toFixed(1)}%"></span>`;
      return;
    }
    barra.classList.remove("continua");
    // gomo i (da esquerda) = rodada que ainda falta; os da direita são os últimos antes do fim
    barra.innerHTML = Array.from({ length: limite }, (_, i) => {
      const cheio = i < restantes;
      const final = i < MARE_ALERTA;
      return `<i class="${cheio ? "cheio" : ""} ${final ? "final" : ""}"></i>`;
    }).reverse().join("");
  }

  private desenharSaida(e: Estado, eu?: Pos): void {
    const el = this.el.querySelector<HTMLElement>(".mare-saida")!;
    const de = eu ?? olhos(e)[0];
    const s = de ? saidaMaisPerto(e, de) : null;
    if (!s) {
      // sem origem (caído e sem ninguém do grupo de pé) não é o mesmo que "nenhuma aberta"
      const abertas = normalizarExtracoes(e).filter((x) => x.aberta).length;
      el.innerHTML = abertas ? `<span>${abertas} saída${abertas === 1 ? " aberta" : "s abertas"}</span>`
        : e.extracoes?.length ? "<span>Nenhuma saída aberta ainda</span>" : "";
      return;
    }
    el.innerHTML = s.dist === 0 ? "<b>Você está numa saída!</b> Aperte E para extrair"
      : `Saída aberta a <b>${s.dist}</b> passo${s.dist === 1 ? "" : "s"} <span class="mare-seta">${setaNaTela(de!, [s.ex.x, s.ex.y])}</span>`;
  }

  /** Som e anúncio quando a rodada muda dentro do alerta. */
  private avisarMudanca(restantes: number): void {
    if (this.ultima === null || restantes >= this.ultima) return;
    if (restantes <= MARE_ALERTA && restantes > 0) {
      som.tocar("alerta");
      this.el.classList.remove("treme");
      void this.el.offsetWidth;
      this.el.classList.add("treme");
    }
    if (this.ultima > MARE_ALERTA && restantes <= MARE_ALERTA) this.anunciar("A maré está subindo!", `${restantes} rodadas para extrair`);
    else if (restantes === 1) this.anunciar("Última rodada!", "Quem não extrair agora fica para trás");
    else if (restantes <= 0 && this.ultima > 0) this.anunciar("A maré fechou o mapa", "Quem não saiu perdeu o loot");
  }

  anunciar(titulo: string, sub: string): void {
    this.tela.querySelector(".mare-anuncio")?.remove();
    const el = document.createElement("div");
    el.className = "mare-anuncio";
    el.innerHTML = `<b></b><small></small>`;
    el.querySelector("b")!.textContent = titulo;
    el.querySelector("small")!.textContent = sub;
    this.tela.appendChild(el);
    som.tocar("derrota");
    setTimeout(() => el.remove(), ANUNCIO_MS);
  }

  destruir(): void {
    this.el.remove();
    this.vinheta.remove();
    this.tela.querySelector(".mare-anuncio")?.remove();
  }
}
