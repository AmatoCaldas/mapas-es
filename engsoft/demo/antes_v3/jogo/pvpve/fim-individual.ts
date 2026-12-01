import { som } from "../../audio";
import { esc } from "../../html";
import type { Estado, Jogador, Pos, ResumoJogador } from "../../tipos";
import { corGrupo, meuGrupo, vivo } from "./regras";

/** Fim só seu no Mapa do Chefe: "Você extraiu!" ou "Você caiu". A partida segue para os outros,
 *  então dá para continuar assistindo o seu grupo (a câmera segue um membro vivo; ◀ ▶ troca)
 *  ou voltar ao lobby. Quando a partida inteira acaba, a tela de fim normal (fim.ts) aparece. */

export type MeuResultado = "EXTRAIU" | "MORREU" | "DESISTIU" | "ABANDONOU";

/** Ícone, título e frase de cada fim pessoal. */
function textoFim(r: MeuResultado, pelaMare: boolean, noSaco: number | null): { icone: string; titulo: string; sub: string } {
  if (r === "EXTRAIU") return { icone: "✦", titulo: "Você extraiu!", sub: "Saiu pelo portal: o loot da mochila está garantido." };
  if (r === "DESISTIU") {
    const qtd = noSaco ? ` (${noSaco} ${noSaco === 1 ? "item" : "itens"})` : "";
    return { icone: "⚑", titulo: "Você desistiu",
      sub: noSaco === 0 ? "Você saiu da expedição. Nada estava em risco, e o que você trouxe continua seu. Sem penalidade."
        : `Você saiu da expedição. O loot em risco${qtd} ficou num saco no seu tile para o grupo pegar. `
          + "O que você trouxe continua seu. Sem penalidade." };
  }
  if (r === "ABANDONOU") return { icone: "⏻", titulo: "Partida abandonada",
    sub: "A partida acabou com você fora: o loot em risco foi perdido e contou 1 abandono." };
  return { icone: "☠", titulo: "Você caiu",
    sub: pelaMare ? "A maré fechou o mapa: o loot desta partida ficou para trás. O que você trouxe continua seu."
      : "O loot desta partida ficou num saco no chão. O que você trouxe continua seu." };
}

export interface AcoesFim {
  focar(p: Pos): void;
  sair(): void;
}

export class FimIndividual {
  private cartao: HTMLElement | null = null;
  private faixa: HTMLElement | null = null;
  private resultado: MeuResultado | null = null;
  private seguindo: number | null = null;
  private estado: Estado | null = null;
  private teclas = (e: KeyboardEvent) => this.tecla(e);

  constructor(private tela: HTMLElement, private eu: number, private acoes: AcoesFim) {}

  get mostrado(): boolean { return this.resultado !== null; }
  get assistindo(): boolean { return this.faixa !== null; }

  /** Abre a tela pessoal (uma vez); chamadas seguintes só completam os números do resumo. */
  mostrar(resultado: MeuResultado, e: Estado | null, meu?: ResumoJogador, pelaMare = false, noSaco: number | null = null): void {
    if (e) this.estado = e;
    if (this.resultado) { if (meu && this.cartao) this.preencher(meu); return; }
    this.resultado = resultado;
    const extraiu = resultado === "EXTRAIU";
    const t = textoFim(resultado, pelaMare, noSaco);
    const el = document.createElement("div");
    el.id = "fim-individual";
    el.className = extraiu ? "extraiu" : resultado === "DESISTIU" ? "desistiu" : "caiu";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-modal", "true");
    el.setAttribute("aria-labelledby", "fim-individual-titulo");
    el.innerHTML = `<div class="fi-cartao" style="--cor-grupo:${corGrupo(e?.grupo)}">
      <div class="fi-icone" aria-hidden="true">${t.icone}</div>
      <h2 id="fim-individual-titulo">${esc(t.titulo)}</h2>
      <p class="fi-sub">${esc(t.sub)}</p>
      <div class="fi-numeros"></div>
      <p class="fi-grupo"></p>
      <div class="fi-acoes"><button type="button" class="fi-assistir">Assistir o grupo</button>
        <button type="button" class="fi-sair sec">Voltar ao lobby</button></div>
      <div class="fi-dica">Enter assiste · Esc volta ao lobby</div></div>`;
    this.tela.appendChild(el);
    this.cartao = el;
    el.querySelector<HTMLButtonElement>(".fi-assistir")!.onclick = () => this.assistir();
    el.querySelector<HTMLButtonElement>(".fi-sair")!.onclick = () => this.acoes.sair();
    window.addEventListener("keydown", this.teclas, true);
    som.tocar(extraiu ? "vitoria" : resultado === "DESISTIU" ? "turno" : "derrota");
    if (meu) this.preencher(meu);
    this.atualizarGrupo();
    setTimeout(() => el.querySelector<HTMLButtonElement>(".fi-assistir:not(:disabled), .fi-sair")?.focus({ preventScroll: true }), 600);
  }

  private preencher(meu: ResumoJogador): void {
    const n = this.cartao?.querySelector(".fi-numeros");
    if (!n) return;
    const itens: [string, number][] = this.resultado === "EXTRAIU"
      ? [["itens garantidos", meu.itens_garantidos], ["xp", meu.xp], ["ouro", meu.ouro], ["abates", meu.abates]]
      : this.resultado === "DESISTIU" ? [["dano", meu.dano], ["cura", meu.cura], ["abates", meu.abates], ["ouro", meu.ouro]]
      : [["itens perdidos", meu.itens_perdidos], ["xp", meu.xp], ["dano", meu.dano], ["abates", meu.abates]];
    n.innerHTML = itens.map(([rotulo, v]) => `<div><b>${v ?? 0}</b><small>${esc(rotulo)}</small></div>`).join("");
  }

  /** A cada estado: quem do grupo segue de pé; a câmera acompanha quem está sendo assistido. */
  estadoNovo(e: Estado): void {
    this.estado = e;
    if (!this.resultado) return;
    this.atualizarGrupo();
    if (this.faixa) this.seguir();
  }

  private vivosDoGrupo(): Jogador[] {
    return this.estado ? meuGrupo(this.estado).filter((j) => j.id !== this.eu && vivo(j)) : [];
  }

  private atualizarGrupo(): void {
    const vivos = this.vivosDoGrupo();
    const txt = this.cartao?.querySelector(".fi-grupo");
    if (txt) txt.textContent = vivos.length ? `Seu grupo continua: ${vivos.map((j) => j.apelido).join(", ")}.` : "Ninguém do seu grupo segue no mapa.";
    const b = this.cartao?.querySelector<HTMLButtonElement>(".fi-assistir");
    if (b) b.disabled = vivos.length === 0;
    if (this.faixa && !vivos.length) this.faixa.querySelector(".fe-nome")!.textContent = "ninguém de pé";
  }

  private assistir(): void {
    if (!this.vivosDoGrupo().length) return;
    this.fecharCartao();
    this.tela.classList.add("espectador");
    const f = document.createElement("div");
    f.id = "faixa-espectador";
    f.innerHTML = `<span class="fe-olho" aria-hidden="true">◉</span><span>Assistindo o grupo</span>
      <button type="button" class="pequeno fe-ant" aria-label="Anterior">◀</button><b class="fe-nome"></b>
      <button type="button" class="pequeno fe-prox" aria-label="Próximo">▶</button>
      <button type="button" class="pequeno sec fe-sair">Voltar ao lobby</button>`;
    f.querySelector<HTMLButtonElement>(".fe-ant")!.onclick = () => this.trocar(-1);
    f.querySelector<HTMLButtonElement>(".fe-prox")!.onclick = () => this.trocar(1);
    f.querySelector<HTMLButtonElement>(".fe-sair")!.onclick = () => this.acoes.sair();
    this.tela.appendChild(f);
    this.faixa = f;
    this.seguindo = this.vivosDoGrupo()[0]?.id ?? null;
    this.seguir();
  }

  private trocar(passo: number): void {
    const vivos = this.vivosDoGrupo();
    if (!vivos.length) return;
    const i = vivos.findIndex((j) => j.id === this.seguindo);
    this.seguindo = vivos[(i + passo + vivos.length) % vivos.length].id;
    som.tocar("clique");
    this.seguir();
  }

  private seguir(): void {
    const vivos = this.vivosDoGrupo();
    const alvo = vivos.find((j) => j.id === this.seguindo) ?? vivos[0];
    if (!alvo || !this.faixa) return;
    this.seguindo = alvo.id;
    const nome = this.faixa.querySelector<HTMLElement>(".fe-nome")!;
    nome.textContent = alvo.apelido;
    nome.style.color = corGrupo(alvo.grupo ?? this.estado?.grupo);
    this.acoes.focar([alvo.x, alvo.y]);
  }

  private tecla(e: KeyboardEvent): void {
    if (this.cartao) {
      if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); this.assistir(); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); this.acoes.sair(); }
      return;
    }
    if (!this.faixa) return;
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); this.trocar(e.key === "ArrowLeft" ? -1 : 1); }
  }

  private fecharCartao(): void {
    this.cartao?.remove();
    this.cartao = null;
  }

  /** Fim da partida inteira (ou saída): tira tudo da tela. */
  destruir(): void {
    window.removeEventListener("keydown", this.teclas, true);
    this.fecharCartao();
    this.faixa?.remove();
    this.faixa = null;
    this.tela.classList.remove("espectador");
  }
}
