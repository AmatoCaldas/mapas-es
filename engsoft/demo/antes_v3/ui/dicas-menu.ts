/** Dicas fora da partida (menu principal): uma por vez, com o que mudou na v3. Texto em HTML curto
 *  (só <b>), escrito aqui mesmo — nada vem do servidor. Puro: testado em ui/testes/ui.teste.mjs. */

export const DICAS_MENU: readonly string[] = [
  "A <b>raridade pesa no espaço</b>: épicos e lendários têm formas grandes e tortas. Para levar algo especial, largue outra coisa.",
  "Peças giram em <b>4 direções</b> (<b>R</b>, botão direito ou <b>Girar</b> no celular): um L encaixa no buraco de outro.",
  "Cada arma tem um <b>formato de golpe</b>: a espada varre 3 tiles, a lança fura 2 em linha, o machado gira em volta de você.",
  "O <b>martelo empurra</b> e o <b>chicote puxa</b>: jogar um inimigo na parede (ou em outro) dá +2 de dano.",
  "Pergaminhos são <b>magias de verdade</b>: Muralha ergue parede, Teleporte pisca até o tile, Bola de Fogo deixa o chão em chamas.",
  "O <b>Raio</b> salta entre inimigos e dobra em quem está <b>molhado</b>.",
  "O <b>bolso seguro</b> guarda 1 item de 1 célula que <b>não se perde</b> se você cair. Compre no Mercador.",
  "<b>Amuletos</b> só valem na <b>mochila</b>: no baú não fazem nada.",
  "Precisa sair? <b>Desista</b> pelo botão: o loot em risco cai num saco para o grupo e <b>não conta abandono</b>.",
  "Se a partida acabar com você desconectado, conta <b>abandono</b>: 3 em 24 h = 10 min sem jogar.",
  "No celular: <b>toque longo</b> pega a peça da mochila; na partida, <b>pinça</b> dá zoom e toque longo abre o ping.",
  "Prefere mirar tocando também no PC? Em <b>Configurações</b>, escolha a mira <b>Tocar</b>: toque a carta, depois o alvo.",
  "O estoque do <b>Mercador</b> muda à meia-noite, sempre com uma <b>oferta do dia</b> 25% mais barata.",
  "Loot com o selo <b>!</b> está <b>em risco</b>: só fica seu quando você extrai.",
];

/** Dica do dia (muda a cada dia, igual para todos) e as seguintes ao pedir "outra". */
export function indiceDica(data: Date, passo = 0): number {
  const dia = Math.floor(Date.UTC(data.getFullYear(), data.getMonth(), data.getDate()) / 86_400_000);
  const n = DICAS_MENU.length;
  return (((dia + passo) % n) + n) % n;
}
