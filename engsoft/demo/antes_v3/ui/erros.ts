/** Mensagens de erro para o jogador (pendência da v2): o servidor responde com o texto da regra
 *  ("RN11: você já está na partida #2028 em andamento"), útil no log e nos testes, mas o jogador
 *  não precisa ver o número da regra nem ids internos. Aqui o texto vira uma frase de jogo.
 *  Puro (sem DOM): testado em ui/testes/ui.teste.mjs. */

type Traducao = [RegExp, string | ((m: RegExpMatchArray) => string)];

/** Casos que pedem outra frase (a do banco fala de ids ou de regra). A ordem importa: o 1º que casar vale. */
const TRADUCOES: Traducao[] = [
  [/^RN11: (você|o jogador \d+) já está na partida/i, "Você já está numa expedição — volte para ela ou desista."],
  [/^RN11: a expedição .* já desceu/i, "Essa expedição já desceu do 1º andar: só dá para entrar no começo."],
  [/^RN11: a partida .* está encerrada/i, "Essa partida já acabou. Escolha outra ou crie a sua."],
  [/^RN10: a partida .* já tem/i, "Essa partida está cheia. Escolha outra ou crie a sua."],
  [/^RN17/i, "Sua classe já está nessa partida: escolha outra classe para entrar."],
  [/^RN42: o grupo \d+ já tem/i, "Esse grupo está cheio: entre em outro ou crie um grupo novo."],
  [/^RN43: a entrada no Mapa do Chefe fecha/i, "A entrada nesse Mapa do Chefe já fechou. Crie uma sessão nova."],
  [/^RN13: o jogador \d+ não participa/i, "Você não está nessa partida."],
  [/^RN13: a partida \d+ não está em andamento/i, "Essa partida já acabou."],
  [/^RN30: ouro insuficiente: custa (\d+), você tem (\d+)/i, (m) => `Ouro insuficiente: custa ${m[1]} e você tem ${m[2]}.`],
  [/^RN32/i, "O Mercador só atende no acampamento: volte quando a expedição acabar."],
  [/^RN20: o baú do jogador \d+ está no limite/i, "O baú chegou ao limite: venda ou jogue fora algo antes."],
  [/^RN20: você ainda não tem o bolso seguro/i, "Você ainda não tem o bolso seguro: o Mercador vende (aba Ampliar)."],
  [/^Você está numa partida em andamento: organize a mochila por lá/i,
    "Sua mochila está na expedição: organize por lá (ou desista para voltar ao acampamento)."],
  [/^Sessão/i, "Sua sessão expirou: entre de novo."],
  [/^(Failed to fetch|NetworkError|Load failed)/i, "Sem conexão com o servidor. Confira a internet e tente de novo."],
  [/^\[object Object\]$|^erro 422$/i, "Pedido inválido. Atualize a página e tente de novo."],
  [/^erro 5\d\d$/i, "O servidor tropeçou. Tente de novo em instantes."],
  [/^erro 429$/i, "Muitas tentativas seguidas. Espere um pouco e tente de novo."],
];

/** "RN20: o baú está cheio" → "O baú está cheio." (sem o código da regra, com maiúscula e ponto). */
function semCodigo(texto: string): string {
  const limpo = texto.replace(/^RN\d+\s*[:\-–]\s*/i, "").trim();
  if (!limpo) return "Não deu certo. Tente de novo.";
  const frase = limpo[0].toUpperCase() + limpo.slice(1);
  return /[.!?…]$/.test(frase) ? frase : `${frase}.`;
}

/** Texto do erro pronto para a tela. Aceita Error, string ou qualquer coisa (nunca devolve vazio). */
export function mensagemJogador(erro: unknown): string {
  const bruto = erro instanceof Error ? erro.message : typeof erro === "string" ? erro : String(erro ?? "");
  const texto = bruto.trim();
  for (const [padrao, saida] of TRADUCOES) {
    const m = texto.match(padrao);
    if (m) return typeof saida === "string" ? saida : saida(m);
  }
  return semCodigo(texto);
}

/** Código da regra (RN30, RN32…) para a tela reagir sem ler o texto, ou null. */
export function codigoRegra(erro: unknown): string | null {
  const texto = erro instanceof Error ? erro.message : String(erro ?? "");
  return texto.match(/^(RN\d+)/i)?.[1].toUpperCase() ?? null;
}
