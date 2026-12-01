import "./pvpve.css";
import type { Classe, Estado, MsgFim, Pos } from "../../tipos";
import { FimIndividual } from "./fim-individual";
import { BarraMare } from "./mare";
import { NOME_COR, ehPvpve, normalizarExtracoes, recemAbertas, rivaisCaidos } from "./regras";
import { MarcadorRivais } from "./rivais";

/** Peças de HUD que só existem no Mapa do Chefe: maré, rivais à vista, aviso de extração que
 *  abriu e o fim individual (com o modo de assistir o grupo). A partida.ts cria uma vez e repassa
 *  cada estado; fora do PvPvE nada disso aparece. */

export interface AcoesPvpve {
  focar(p: Pos): void;
  sair(): void;
  toast(texto: string, tipo?: "erro" | "info"): void;
  log(texto: string): void;
  /** Marcador com seta na borda (o mesmo do ping) para chamar a atenção a um ponto. */
  marcar(p: Pos, rotulo: string): void;
}

export class HudPvpve {
  private mare: BarraMare;
  private rivais: MarcadorRivais;
  private fimEu: FimIndividual;
  private antes: Estado | undefined;
  /** A partida inteira acabou (fim final na tela): estados e fins atrasados não reabrem o cartão pessoal. */
  private encerrado = false;

  /** `pvpve` false: masmorra/clássico, só o fim pessoal (a classe modo-pvpve desce a barra do chefe). */
  constructor(private tela: HTMLElement, private eu: number, classes: Classe[], pvpve: boolean, private acoes: AcoesPvpve) {
    if (pvpve) this.tela.classList.add("modo-pvpve");
    this.mare = new BarraMare(tela);
    this.rivais = new MarcadorRivais(tela, classes, acoes.focar, (t) => acoes.toast(t, "info"), acoes.log);
    this.fimEu = new FimIndividual(tela, eu, { focar: acoes.focar, sair: acoes.sair });
  }

  estado(e: Estado): void {
    if (!ehPvpve(e) || this.encerrado) return;
    this.tela.classList.add("modo-pvpve");
    const eu = e.jogadores.find((j) => j.id === this.eu);
    this.mare.atualizar(e, eu && eu.vida > 0 && (eu.resultado ?? "EM_JOGO") === "EM_JOGO" ? [eu.x, eu.y] : undefined);
    this.rivais.atualizar(e);
    this.avisarExtracoes(e);
    this.avisarRivaisCaidos(e);
    this.detectarMeuFim(e);
    this.fimEu.estadoNovo(e);
    this.antes = e;
  }

  /** Fora do PvPvE (masmorra/clássico: quem extraiu ou desistiu assiste o grupo): só acompanha o
   *  estado para o fim pessoal saber quem segue de pé e a câmera seguir alguém. */
  acompanhar(e: Estado): void {
    if (this.encerrado) return;
    this.antes = e;
    this.fimEu.estadoNovo(e);
  }

  /** Duas saídas abriram na metade da maré: aviso, registro e um marcador em cada uma. */
  private avisarExtracoes(e: Estado): void {
    const novas = recemAbertas(this.antes, e);
    if (!novas.length) return;
    const abertas = normalizarExtracoes(e).filter((x) => x.aberta).length;
    this.acoes.toast(novas.length > 1 ? `${novas.length} saídas novas abriram! (${abertas} abertas)` : "Uma saída nova abriu!", "info");
    this.acoes.log("✦ Extrações novas abriram: siga a luz dos portais.");
    this.mare.anunciar("Novas saídas abertas!", "Os portais apagados acenderam");
    for (const x of novas) this.acoes.marcar([x.x, x.y], "saída aberta");
  }

  /** Rival derrubado à vista: o servidor pode mandá-lo caído ou simplesmente parar de mandar (morto
   *  não é mais "unidade"); nos dois casos o saco aparece no tile dele. */
  private avisarRivaisCaidos(e: Estado): void {
    for (const j of rivaisCaidos(this.antes, e)) {
      this.acoes.toast(`⚔ ${j.apelido} (${NOME_COR[j.grupo ?? 0] ?? "outro grupo"}) caiu! O saco dele ficou no chão.`, "info");
      this.acoes.log(`⚔ ${j.apelido} caiu. O loot dele está no saco.`);
    }
  }

  /** O estado mostra que eu saí (extraí ou morri): abre a tela pessoal mesmo sem a mensagem `fim`. */
  private detectarMeuFim(e: Estado): void {
    const eu = e.jogadores.find((j) => j.id === this.eu);
    const antes = this.antes?.jogadores.find((j) => j.id === this.eu);
    // partida já encerrada: a tela de fim normal (fim.ts) é que mostra o resultado
    if (!eu || this.fimEu.mostrado || e.situacao !== "EM_ANDAMENTO") return;
    const saiuAgora = (antes?.resultado ?? "EM_JOGO") === "EM_JOGO";
    if (eu.resultado === "EXTRAIU" && saiuAgora) this.fimEu.mostrar("EXTRAIU", e);
    else if (eu.resultado === "MORREU" && saiuAgora) this.fimEu.mostrar("MORREU", e, undefined, pelaMare(e));
  }

  /** Mensagem `fim` só minha (contrato: por jogador ao extrair/morrer). */
  fimIndividual(msg: MsgFim, noSaco: number | null = null): void {
    if (this.encerrado) return;
    const meu = msg.resumo?.jogadores.find((j) => j.id === this.eu);
    const resultado = msg.resultado ?? (meu?.resultado === "EXTRAIU" || meu?.resultado === "DESISTIU" ? meu.resultado : "MORREU");
    this.fimEu.mostrar(resultado, this.antes ?? null, meu, !!this.antes && pelaMare(this.antes), noSaco);
  }

  /** O fim da partida inteira chegou: some o modo de assistir (a tela de fim normal cobre tudo). */
  fimDaPartida(): void {
    this.encerrado = true;
    this.fimEu.destruir();
  }

  destruir(): void {
    this.tela.classList.remove("modo-pvpve");
    this.mare.destruir();
    this.rivais.destruir();
    this.fimEu.destruir();
  }
}

/** Morte na última rodada: quem não extraiu é levado pela maré (pvpve._mare), não fica saco para pegar. */
const pelaMare = (e: Estado): boolean => typeof e.rodadas_restantes === "number" && e.rodadas_restantes <= 1;

/** A mensagem `fim` é só minha (PvPvE, a partida segue) ou da partida inteira? */
export function fimEhIndividual(msg: MsgFim, e?: Estado | null): boolean {
  if (msg.individual) return true;
  if (msg.individual === false) return false;
  return ehPvpve(e) && (msg.situacao === "EM_ANDAMENTO" || msg.situacao === "EXTRAIU" || msg.situacao === "MORREU"
    || msg.situacao === "DESISTIU");
}
