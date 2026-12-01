/** Acampamento: mochila à esquerda, baú à direita (no celular, um embaixo do outro). Arraste entre os dois
 *  para montar a expedição: as peças têm forma de Tetris e giram em 4 direções. Itens no baú estão seguros;
 *  o que vai na mochila arrisca-se na partida. No toque: toque longo pega, toque simples abre a carta.
 *  Visual e teclado iguais às outras telas internas (topoHTML, molduras, Esc volta). */
import { esc } from "../html";
import "../estilos/acampamento.css";
import "../estilos/mochila.css";
import { intencaoMover, Organizador, type Intencao, type Mao, type Soltura } from "../mochila/arraste";
import { BolsoSeguro, motivoForaDoBolso } from "../mochila/bolso";
import { combinacaoDaPilha } from "../mochila/catalogo";
import { esconderDica, fecharPainel, type AcaoPainel } from "../mochila/dica";
import { rotacaoDe } from "../mochila/forma";
import { fonteAcampamento, usandoMock, type FonteAcampamento } from "../mochila/fonte";
import { celulasOcupadas, GradeMochila } from "../mochila/grade";
import { ListaItens } from "../mochila/lista";
import type { EstadoMochila, Item } from "../tipos";
import { $, retratoHTML, topoHTML } from "../ui/componentes";
import { mensagemJogador } from "../ui/erros";
import { iconeHTML } from "../ui/icones";
import { jogadorTopoHTML, mostrarProgresso } from "../ui/jogador";
import { definirAtalhos } from "../ui/teclado";
import { abrirTela } from "../ui/tela";

let limparTela: (() => void) | null = null;

const ATALHOS = `<span><kbd>arrastar</kbd> entre mochila e baú</span>
  <span><kbd>R</kbd> ou <kbd>botão direito</kbd> girar (4 direções)</span>
  <span>mesmo item = <b>empilhar</b> · receita = <b>combinar</b></span>
  <span><kbd>duplo clique</kbd> ou <kbd>C</kbd> numa pilha = combinar 2</span>
  <span><kbd>duplo clique</kbd> no baú = mandar para a mochila</span>
  <span><kbd>B</kbd> guardar no baú</span><span>item de 1 célula no <b>bolso seguro</b> não se perde</span>
  <span><kbd>Del</kbd> jogar fora</span><span><kbd>Esc</kbd> voltar</span>`;

/** No toque (celular, tablet) os atalhos de teclado dão lugar aos gestos. */
const GESTOS = `<span><b>toque longo</b> pega a peça e arrasta</span>
  <span><b>Girar</b> e <b>Cancelar</b> aparecem embaixo enquanto segura</span>
  <span><b>toque</b> numa peça mostra a carta e as ações</span>
  <span>raridade alta = peça <b>grande</b>: escolha o que leva</span>`;

/** `aoPartir` (opcional): botão "Partir em expedição", que leva ao lobby com a mochila pronta. */
export function abrirAcampamento(aoVoltar: () => void, aoPartir?: () => void): void {
  limparTela?.();
  abrirTela("tela-acampamento", (raiz) => montar(raiz, aoVoltar, aoPartir));
}

function esqueleto(raiz: HTMLElement, comPartir: boolean): void {
  raiz.classList.add("tela-interna", "tela-acampamento");
  raiz.innerHTML = `${topoHTML("Acampamento", jogadorTopoHTML())}
  <p class="acamp-lema">Monte a mochila da próxima expedição. O que fica no baú está <b>seguro</b>${usandoMock() ? " · <b class='perigo'>MOCK</b>" : ""}.</p>
  <div class="acamp-em-partida" role="status" hidden></div>
  <div class="acamp-palco" aria-busy="true">
    <div class="moldura carregando" role="status">${retratoHTML(4, 48, "andando")}Abrindo o baú…</div>
  </div>
  <footer class="acamp-rodape">
    <p class="acamp-atalhos apagado">${ATALHOS}</p>
    <p class="acamp-atalhos acamp-gestos apagado">${GESTOS}</p>
    ${comPartir ? `<button type="button" class="grande js-partir" data-som="carta">Partir em expedição</button>` : ""}
  </footer>`;
}

function montar(raiz: HTMLElement, aoVoltar: () => void, aoPartir?: () => void): void {
  esqueleto(raiz, !!aoPartir);
  const palco = $(raiz, ".acamp-palco");
  let estado: EstadoMochila | null = null;
  let fonte: FonteAcampamento;

  const org = new Organizador({
    raiz: palco,
    zonas: () => [grade, bau, bolso],
    executar: (i) => executar(i),
    foraDaGrade: "descartar",
    // pilha: diz quantas unidades somem (o servidor apaga a pilha inteira; não há descarte parcial)
    textoDescartar: (it) => ({
      titulo: `Jogar fora ${it.nome}${it.quantidade > 1 ? ` ×${it.quantidade}` : ""}?`,
      texto: `${it.quantidade > 1 ? `As <b>${it.quantidade} unidades</b> somem` : "Some"} para sempre. `
        + "Itens que você não quer levar podem ficar no baú.",
      botao: it.quantidade > 1 ? `Jogar fora ×${it.quantidade}` : "Jogar fora",
    }),
  });
  const guardar = (it: Item, el: HTMLElement | null) => void org.executar({ tipo: "guardar", item: it }, el);
  const noBolso = (it: Item, el: HTMLElement | null) => void org.executar({ tipo: "bolso", item: it }, el);
  /** Botão "Para o bolso" só quando cabe (bolso comprado, livre e item de 1 célula). */
  const acaoBolso = (it: Item, el: HTMLElement): AcaoPainel[] =>
    estado && !motivoForaDoBolso(it, !!estado.tem_bolso, estado.bolso) ? [{ rotulo: "Para o bolso seguro", fazer: () => noBolso(it, el) }] : [];
  /** Pilha com receita no baú (ex.: Erva Verde ×2): no toque o botão combina ali mesmo (o resultado fica no baú). */
  const acaoCombinar = (it: Item, el: HTMLElement): AcaoPainel[] => {
    const resultado = combinacaoDaPilha(it);
    return resultado ? [{ rotulo: `Combinar 2 → ${resultado}`, fazer: () => void org.executar({ tipo: "combinar", item: it, alvo: it }, el) }] : [];
  };
  const grade = new GradeMochila(org, {
    aoGuardar: guardar,
    acoesToque: (it, el): AcaoPainel[] => [
      ...grade.acoesBasicas(it),
      { rotulo: "Guardar no baú", fazer: () => guardar(it, el) },
      ...acaoBolso(it, el),
      { rotulo: "Jogar fora", perigo: true, fazer: () => void org.descartar(it, el) },
    ],
  });
  const bau = new ListaItens(org, {
    classe: "mc-bau", titulo: "Baú", icone: "bau", vazio: "Baú vazio. Arraste para cá o que não vai na expedição.",
    filtros: true, capacidade: 40,
    aceitar: (mao: Mao): Soltura => (mao.item.local === "BAU" ? { tipo: "nada" } : { tipo: "guardar", cabe: cabeNoBau(mao) }),
    aoAtivar: (it, el) => void org.executar(intencaoMover(it, -1, -1), el),
    mochila: () => estado?.mochila ?? null,
    acoesToque: (it, el): AcaoPainel[] => [
      { rotulo: "Para a mochila", principal: true, fazer: () => void org.executar(intencaoMover(it, -1, -1), el) },
      ...acaoCombinar(it, el),
      ...acaoBolso(it, el),
      { rotulo: "Jogar fora", perigo: true, fazer: () => void org.descartar(it, el) },
    ],
  });
  const bolso = new BolsoSeguro(org, {
    mochila: () => estado?.mochila ?? null,
    aoAtivar: (it, el) => void org.executar(intencaoMover(it, -1, -1), el),
    acoesToque: (it, el): AcaoPainel[] => [
      { rotulo: "Para a mochila", principal: true, fazer: () => void org.executar(intencaoMover(it, -1, -1), el) },
      { rotulo: "Guardar no baú", fazer: () => guardar(it, el) },
      { rotulo: "Jogar fora", perigo: true, fazer: () => void org.descartar(it, el) },
    ],
  });
  bolso.ligar();

  // como o servidor: no baú cada pilha ocupa uma casa (não junta sozinha com outra igual)
  const cabeNoBau = (mao: Mao): boolean => !!estado && (mao.item.local === "BAU" || estado.bau.length < estado.bau_capacidade);

  const aplicar = (e: EstadoMochila) => {
    estado = e;
    grade.definir(e.mochila);
    bau.definirCapacidade(e.bau_capacidade);
    bau.definir(e.bau);
    bolso.definir(e.bolso, !!e.tem_bolso);
    resumirMochila(raiz, e);
  };

  async function executar(i: Intencao): Promise<void> {
    const it = i.item;
    let r: EstadoMochila;
    switch (i.tipo) {
      case "mover":
        if (i.x < 0) { r = await fonte.mover(it.id, "MOCHILA"); break; }
        grade.simularMover(it, i.x, i.y, i.rotacao);
        try { r = await fonte.mover(it.id, "MOCHILA", i.x, i.y, i.rotacao); } catch (e) { grade.restaurar(); throw e; }
        break;
      case "empilhar": r = await fonte.mover(it.id, "MOCHILA", i.alvo.x ?? 0, i.alvo.y ?? 0, rotacaoDe(i.alvo)); break;
      case "combinar": r = await fonte.combinar(it.id, i.alvo.id); break;
      case "guardar": r = await fonte.mover(it.id, "BAU"); break;
      case "bolso": r = await fonte.mover(it.id, "BOLSO"); break;
      case "descartar": r = await fonte.descartar(it.id); break;     // apaga de onde estiver (mochila, baú ou bolso)
    }
    aplicar(r);
  }

  const desenharCorpo = () => {
    const colMochila = document.createElement("section");
    colMochila.className = "moldura acamp-mochila";
    colMochila.setAttribute("aria-labelledby", "t-acamp-mochila");
    colMochila.innerHTML = `<h2 class="titulo-secao" id="t-acamp-mochila">${iconeHTML("mochila", 32)}Mochila
      <span class="acamp-ocupacao numero"></span></h2>`;
    colMochila.appendChild(grade.el);
    colMochila.insertAdjacentHTML("beforeend", `<div class="acamp-medidor" aria-hidden="true"><span></span></div>
      <div class="acamp-pe-mochila"><p class="acamp-nota">Vai com você. Loot novo fica <b class="mc-risco-txt">em risco</b>
      (selo <span class="mc-risco-selo">!</span>) até você extrair: se cair, perde.</p></div>`);
    $(colMochila, ".acamp-pe-mochila").prepend(bolso.el);
    const colBau = document.createElement("section");
    colBau.className = "moldura escura acamp-bau";
    colBau.appendChild(bau.el);
    palco.replaceChildren(colMochila, colBau);
    palco.removeAttribute("aria-busy");
  };

  const falhar = (e: unknown) => {
    palco.removeAttribute("aria-busy");
    palco.innerHTML = `<div class="moldura aviso-servidor" role="alert"><b>Não deu para abrir a mochila.</b>
      <p class="apagado">${esc(mensagemJogador(e))}</p><button type="button" class="js-de-novo">Tentar de novo</button></div>`;
    const b = $<HTMLButtonElement>(palco, ".js-de-novo");
    b.onclick = () => {
      palco.setAttribute("aria-busy", "true");
      palco.innerHTML = `<div class="moldura carregando" role="status">${retratoHTML(4, 48, "andando")}Abrindo o baú…</div>`;
      void carregar();
    };
    b.focus();
  };

  const carregar = async () => {
    try {
      fonte = await fonteAcampamento();
      // GET /api/mochila diz em que partida a mochila está (em_partida): sem perguntar ao lobby
      const e: EstadoMochila & { em_partida?: number | null } = await fonte.estado();
      if (!palco.isConnected || raiz.classList.contains("oculta")) return;
      desenharCorpo();
      aplicar(e);
      avisarPartida(raiz, e.em_partida ?? null);
      grade.focar();
    } catch (e) {
      if (palco.isConnected) falhar(e);
    }
  };

  const sair = (depois: () => void) => () => { limparTela?.(); depois(); };
  $(raiz, ".js-voltar").onclick = sair(aoVoltar);
  if (aoPartir) $(raiz, ".js-partir").onclick = sair(aoPartir);
  // Esc com item na mão ou diálogo aberto é deles (capturam antes); aqui, só volta
  definirAtalhos({ Escape: sair(aoVoltar) });
  limparTela = () => { org.destruir(); grade.destruir(); esconderDica(); fecharPainel(); limparTela = null; };
  void mostrarProgresso(raiz);
  void carregar();
}

/** Com uma expedição em andamento a mochila está "em campo": o servidor recusa mexer daqui (dá para ver, não para organizar). */
function avisarPartida(raiz: HTMLElement, partida: number | null): void {
  const faixa = $(raiz, ".acamp-em-partida");
  faixa.hidden = partida === null;
  if (partida === null) return;
  faixa.innerHTML = `${iconeHTML("relogio", 32)}<span>Sua expedição ainda está em andamento: a mochila foi com você.
    Para organizar, volte para a partida — lá, o botão <b>Mochila</b><span class="so-teclado"> (ou <kbd>Tab</kbd>)</span> abre a mochila.</span>`;
}

/** Cabeçalho da mochila: tamanho, células ocupadas, medidor e quantos itens estão em risco. */
function resumirMochila(raiz: HTMLElement, e: EstadoMochila): void {
  const m = e.mochila;
  const total = m.largura * m.altura;
  const usadas = celulasOcupadas(m);
  const risco = m.itens.filter((i) => i.em_risco).length;
  $(raiz, ".acamp-ocupacao").textContent = `${m.largura}×${m.altura} · ${usadas}/${total}`;
  const medidor = $(raiz, ".acamp-medidor");
  medidor.classList.toggle("cheio", usadas >= total);
  $(medidor, "span").style.width = `${Math.round((100 * usadas) / total)}%`;
  $(raiz, ".acamp-nota").classList.toggle("com-risco", risco > 0);
}
