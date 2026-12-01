/** Textos para o jogador a partir dos erros do servidor (puro, sem DOM — testado em mensagens.teste.mjs).
 *  As regras do banco chegam como "RN13: o alvo está a 5 tiles; …": o código da regra e o jargão
 *  ficam no log do servidor; na tela vai só a frase, começando em maiúscula e com o plural certo. */

const PREFIXO_REGRA = /^\s*(?:O banco recusou:\s*)?RN\d+[a-z]?\s*:\s*/i;

/** "RN13: o alvo está a 1 tiles; …" → "O alvo está a 1 tile; …". Mensagem sem código passa igual. */
export function textoParaJogador(mensagem: unknown): string {
  const bruto = typeof mensagem === "string" ? mensagem : "";
  const limpo = bruto.replace(PREFIXO_REGRA, "").replace(/\b1 tiles\b/g, "1 tile").trim();
  if (!limpo) return "Não deu para fazer isso agora.";
  return limpo[0].toUpperCase() + limpo.slice(1);
}

/** "1 tile" / "3 tiles". */
export const tiles = (n: number): string => `${n} tile${n === 1 ? "" : "s"}`;

/** Aviso de alvo fora do alcance, antes de mandar ao servidor. */
export function foraDoAlcance(nome: string, alcance: number, distancia: number): string {
  if (alcance <= 0) return `${nome} só pode ser usado no seu próprio tile.`;
  return `Fora do alcance: ${nome} alcança ${tiles(alcance)} (o alvo está a ${tiles(distancia)}).`;
}

/** Linha do registro para uma jogada: "Ana usou Arco (−6)", "Bia usou Barreira Arcana (🛡+18)".
 *  Efeito 0 (buff, magia sem alvo, golpe barrado) não mostra número. */
export function textoDaJogada(quem: string, carta: string, categoria: string, efeito: number): string {
  if (!(efeito > 0)) return `${quem} usou ${carta}`;
  const valor = categoria === "ATAQUE" ? `−${efeito}` : categoria === "DEFESA" ? `🛡+${efeito}` : `+${efeito}`;
  return `${quem} usou ${carta} (${valor})`;
}
