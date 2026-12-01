/** Como jogar: um livro ilustrado com a arte do jogo (abas à esquerda, ← → para folhear; no celular as
 *  abas viram uma faixa que rola). Do primeiro passo ao Mapa do Chefe: turnos, golpes com formato, magias,
 *  mochila de formas, extração, masmorra, telegrafia, chefes, efeitos, Mercador, nível, PvPvE, grupo,
 *  sair e voltar, celular e atalhos (páginas da v3 em como-jogar-v3.ts). Ao pé, religa as dicas da partida. */
import "../estilos/config.css";
import "../estilos/mochila.css";   // selo de "em risco" igual ao da mochila
import "../estilos/dicas.css";     // ilustrações novas (pacote T) e o botão de religar as dicas
import { esc } from "../html";
import { dicasDesligadas, reiniciarDicas } from "../jogo/dicas-regras";
import { avisar } from "../ui/aviso";
import { $, ligarImagens, topoHTML } from "../ui/componentes";
import { iconeHTML, type NomeIcone } from "../ui/icones";
import { andaresTexto, chefeHTML, REGIOES_MASMORRA } from "../ui/regioes";
import {
  EFEITOS_V3, PAGINA_CELULAR, PAGINA_GOLPES, PAGINA_MAGIAS, PAGINA_MOCHILA, PAGINA_SAIR, type Pagina,
} from "./como-jogar-v3";
import { definirAtalhos } from "../ui/teclado";
import { abrirTela } from "../ui/tela";


const sprite = (nome: string, t = 64, estado = "") =>
  `<div class="retrato ${estado}" aria-hidden="true" style="--t:${t}px;--sprite:url(/assets/personagens/${nome}.png)"></div>`;

const img = (icone: string) => `<img src="/assets/itens/${icone}.png" alt="" draggable="false">`;

const EFEITOS: [string, string][] = [
  ["veneno", "perde vida a cada rodada"], ["queimadura", "dano forte por pouco tempo"],
  ["lento", "anda menos passos"], ["congelado", "perde a vez"],
  ["atordoado", "perde as ações"], ["sangramento", "sangra a cada rodada"],
  ...EFEITOS_V3,
];

const PINGS: [NomeIcone, string][] = [["ping-vir", "vem aqui"], ["ping-atacar", "ataca este"], ["ping-perigo", "perigo!"], ["ping-loot", "tem loot"]];

/** Nível mínimo de cada região (15_progressao.sql, RN31). */
const NIVEL_REGIAO: [number, string, number][] = [[1, "Floresta", 1], [2, "Pântano", 3], [3, "Deserto", 5], [4, "Tundra", 8]];

const ATALHOS: [string, string][] = [
  ["clique no tile", "andar (tiles iluminados)"],
  ["arrastar item", "usar no alvo: a retícula mostra o formato do golpe e o dano"],
  ["clicar na carta e no alvo", "mira no modo Tocar (Configurações → Mira)"],
  ["<kbd>Tab</kbd> ou <kbd>I</kbd>", "abrir/fechar a mochila (organizar não gasta ação)"],
  ["<kbd>R</kbd> ou botão direito", "girar o item que está segurando"],
  ["<kbd>C</kbd> ou duplo clique", "combinar 2 da mesma pilha"],
  ["<kbd>E</kbd>", "abrir baú · descer a escada · extrair (2× para confirmar)"],
  ["<kbd>Alt</kbd>+clique ou botão do meio", "ping: <kbd>1</kbd> vem · <kbd>2</kbd> ataca · <kbd>3</kbd> perigo · <kbd>4</kbd> loot"],
  ["arrastar o mapa · roda", "mover a câmera · zoom"],
  ["<kbd>M</kbd> · <kbd>F</kbd>", "som · tela cheia"],
];

// tiles da ilustração de telegrafia (grade 5×5): vermelho do chefe, laranja do inimigo comum, o herói saiu para o verde
const TELE_VERMELHO = [6, 7, 8, 11, 13, 16, 17, 18];
const TELE_LARANJA = [3, 4];
const TELE_SEGURO = 20;

const PAGINAS: Pagina[] = [
  {
    id: "comeco", titulo: "Começo",
    ilustracao: () => `<div class="il-passos">
      <div class="losangos" aria-hidden="true">${Array.from({ length: 25 }, (_, i) =>
        `<i class="${i === 12 ? "eu" : [7, 11, 13, 17, 6, 8, 16, 18].includes(i) ? "luz" : ""}"></i>`).join("")}</div>
      <div class="heroi">${sprite("guerreiro", 64, "andando")}</div>
      <div class="balao-il"><b>Bem-vindo!</b> Clique num tile iluminado para andar.</div></div>`,
    texto: [
      "MAPAS é um jogo de <b>extração</b> em grupo, por turnos: entre, lute, encha a mochila — e <b>saia vivo</b> para ficar com o que achou.",
      "Na sua vez: <b>clique (ou toque) num tile iluminado</b> para andar, <b>arraste um item</b> da barra até o alvo — ou toque a carta e depois o alvo — e aperte <b>Terminar turno</b>.",
      "Na primeira partida, <b>balões de dica</b> aparecem perto do que importa. Dá para fechar com <b>Entendi</b> ou desligar de vez.",
    ],
  },
  {
    id: "turnos", titulo: "Turnos",
    ilustracao: () => `<div class="il-turnos">
      <div class="fase-il grupo"><span class="rotulo-fase">Vez do grupo</span><div class="atores">${sprite("guerreiro")}${sprite("clerigo")}${sprite("batedor")}</div>
        <span class="relogio numero">${iconeHTML("relogio")} 0:45</span></div>
      <div class="seta-il" aria-hidden="true"></div>
      <div class="fase-il inimigos"><span class="rotulo-fase">Vez dos inimigos</span><div class="atores">${sprite("goblin", 64, "andando")}${sprite("lobo", 64, "andando")}</div></div></div>`,
    texto: [
      "O grupo joga <b>ao mesmo tempo</b>: cada um tem <b>2 ações</b> (usar itens) e os <b>passos</b> da sua classe. Depois, os inimigos andam e atacam.",
      "O <b>relógio</b> (30, 45, 60 s ou sem limite, escolhido no lobby) fica vermelho nos últimos 10 s; ao zerar, quem não terminou passa a vez sozinho.",
      "Duas rodadas sem agir e você vira <b>ausente</b>: o grupo segue sem esperar. Basta agir para voltar.",
    ],
  },
  PAGINA_GOLPES,
  PAGINA_MAGIAS,
  PAGINA_MOCHILA,
  {
    id: "extracao", titulo: "Extração",
    ilustracao: () => `<div class="il-extracao">
      <div class="andares">${["Andar 1", "Andar 2", "Andar 3", "Chefe"].map((a, i) => `<div class="andar a${i}"><span>${a}</span>${i === 1 || i === 3 ? '<i class="portal" title="extração"></i>' : ""}</div>`).join("")}</div>
      <p class="dilema">“Desço mais um andar com a mochila cheia, ou extraio agora?”</p></div>`,
    texto: [
      "Loot novo leva o selo <span class=\"mc-risco-selo\">!</span> (<b>em risco</b>). Ele só fica seu quando você <b>extrai</b> (ou vence a partida clássica de pé).",
      "<b>Caiu:</b> o loot em risco fica no chão, num <b>saco</b> que o grupo pode resgatar — para você, está perdido. O que você trouxe e não gastou continua seu.",
      "Pise no <b>portal</b> e aperte <kbd>E</kbd> duas vezes para extrair. Cada um decide sozinho; extrair rende <b>XP e ouro</b>.",
    ],
  },
  {
    id: "masmorra", titulo: "Masmorra",
    ilustracao: () => `<ul class="il-masmorra">${Object.entries(REGIOES_MASMORRA).map(([id, m]) => `<li class="regiao-il regiao-${id}">
      <img src="/assets/ui/regiao_${id}.png" alt="" draggable="false">${chefeHTML(m.sprite, 64)}
      <b class="numero">${andaresTexto(m.andares)}</b></li>`).join("")}</ul>`,
    texto: [
      "Escolha <b>Masmorra</b> no lobby: cada andar é sorteado — salas, corredores, inimigos e baús. Até <b>8 aventureiros</b>; os inimigos crescem com o grupo.",
      "Fique <b>em cima da escada</b> e aperte <kbd>E</kbd> para descer: o grupo de pé precisa estar a até 3 tiles. Portais de extração nos andares pares e depois do chefe.",
      "Quanto mais fundo, <b>melhores os baús</b> — e mais longa a volta. Floresta tem 3 andares, Pântano e Deserto 4, Tundra 5.",
    ],
  },
  {
    id: "perigo", titulo: "Telegrafia",
    ilustracao: () => `<div class="il-chefes il-telegrafia"><div class="arena">
      ${Array.from({ length: 25 }, (_, i) => `<i class="${TELE_VERMELHO.includes(i) ? "perigo" : TELE_LARANJA.includes(i) ? "laranja" : i === TELE_SEGURO ? "seguro" : ""}"></i>`).join("")}
      <div class="chefe-il">${chefeHTML("yeti_anciao", 96)}</div>
      <div class="heroi-il" style="left:5px;top:194px">${sprite("batedor", 48)}</div></div>
      <p class="legenda-il"><span><i class="laranja"></i>inimigo comum</span><span><i class="vermelho"></i>chefe</span><span><i class="seguro"></i>seguro</span></p></div>`,
    texto: [
      "Golpes perigosos são <b class=\"perigo\">avisados uma rodada antes</b>: os tiles pulsam no chão (laranja de inimigo comum, vermelho de chefe), com um <b>!</b> sobre quem vai bater.",
      "Na sua vez, <b>saia da área</b> antes de terminar o turno — ou levante um escudo. Investidas marcam uma linha; o Cogumelo-Bomba, um círculo.",
      "Ler o chão é a habilidade mais importante do jogo: quase todo dano grande pode ser evitado.",
    ],
  },
  {
    id: "chefes", titulo: "Chefes",
    ilustracao: () => `<div class="il-chefes"><div class="arena">
      ${Array.from({ length: 25 }, (_, i) => `<i class="${[7, 12, 17, 11, 13].includes(i) ? "perigo" : ""}"></i>`).join("")}
      <div class="chefe-il">${chefeHTML("rei_goblin", 128)}</div></div></div>`,
    texto: [
      "Cada região termina num chefe 2×2, com a barra de vida no topo. Com <b>66%</b> e <b>33%</b> de vida ele muda de fase e fica mais bravo.",
      "Depois do golpe forte vem a <b>janela vulnerável</b>: todo dano vale <b>×1,5</b>. Guarde a bomba e a melhor arma para essa hora.",
      Object.values(REGIOES_MASMORRA).map((m) => `<b>${esc(m.chefe)}</b>: ${esc(m.truque)}`).join(" · ") + ".",
    ],
  },
  {
    id: "efeitos", titulo: "Efeitos",
    ilustracao: () => `<ul class="il-efeitos">${EFEITOS.map(([e, t]) => `<li class="efeito-il ${e}">
      <span class="icone-efeito"><img src="/assets/estados/${e}.png" alt="" draggable="false"></span><b>${e}</b><small>${t}</small></li>`).join("")}</ul>`,
    texto: [
      "Alguns golpes deixam <b>efeitos</b> que duram algumas rodadas; o ícone aparece sobre o personagem.",
      "O <b>Antídoto</b> limpa os efeitos. Cuidado com as <b>poças de veneno</b> e o <b>gelo</b> que alguns chefes deixam no chão: pisar aplica o efeito.",
      "Inimigos também sofrem: a Adaga faz sangrar, o Martelo atordoa, o Sopro Gélido congela — congelar um bruto antes da investida salva o grupo.",
    ],
  },
  {
    id: "mercador", titulo: "Mercador",
    ilustracao: () => `<div class="il-mercador">
      <img class="retrato-mercador" src="/assets/ui/mercador.png" alt="" draggable="false">
      <div><p class="fala">“What're ya buyin'?”</p>
        <ul>${[["ouro", "Comprar"], ["moedas", "Vender"], ["espada", "Melhorar"], ["mochila", "Ampliar"]].map(([i, t]) =>
          `<li>${i === "moedas" ? `<img src="/assets/itens/moedas.png" alt="" width="16" height="16">` : iconeHTML(i as NomeIcone)}${t}</li>`).join("")}</ul></div></div>`,
    texto: [
      "No menu, o <b>Mercador</b> troca o seu ouro: o <b>estoque muda todo dia</b> (meia-noite), com uma oferta rara com desconto.",
      "<b>Vender</b> paga metade do preço (tesouros, o preço cheio). <b>Melhorar</b> leva uma arma de +1 a +5 (+1 de dano ou bloqueio por nível).",
      "<b>Ampliar</b>: mochila 7×5 → 8×6 → 9×7, baú maior e o <b>bolso seguro</b> (1 casa ao lado da mochila que você não perde ao cair). Ele não atende durante uma expedição.",
    ],
  },
  {
    id: "nivel", titulo: "Nível",
    ilustracao: () => `<div class="il-nivel">
      <div class="xp-il">${iconeHTML("nivel", 32)}<span class="numero">Nível 4</span><div class="xp-barra"><span></span></div>${iconeHTML("xp", 32)}</div>
      <ul>${NIVEL_REGIAO.map(([id, nome, n]) => `<li class="${n > 4 ? "trancada" : ""}"><img src="/assets/ui/regiao_${id}.png" alt="" draggable="false">
        ${n > 4 ? '<span class="cadeado" aria-hidden="true">🔒</span>' : ""}<b>${nome}</b><span>nível ${n}</span></li>`).join("")}</ul></div>`,
    texto: [
      "Você ganha <b>XP</b> por abate (o chefe paga o grupo todo), por vencer e, principalmente, por <b>extrair</b>: 100 XP + 40 por andar, mais ouro.",
      "Cada nível dá <b>+5 de vida máxima</b> em todas as partidas.",
      "Regiões abrem por nível: <b>Pântano 3</b>, <b>Deserto 5</b>, <b>Tundra 8</b>. Comece pela Floresta e suba com o grupo.",
    ],
  },
  {
    id: "pvpve", titulo: "Mapa do Chefe",
    ilustracao: () => `<div class="il-pvpve" aria-hidden="true">
      <div class="dragao">${chefeHTML("dragao_ancestral", 96)}</div>
      <span class="grupo-il g1">Grupo 1</span><span class="grupo-il g2">Grupo 2</span><span class="grupo-il g3">Grupo 3</span>
      <i class="portal-il" style="left:24px;top:100px"></i><i class="portal-il" style="right:30px;top:110px"></i>
      <i class="portal-il fechado" style="left:132px;top:16px"></i><i class="portal-il fechado" style="left:140px;bottom:14px"></i>
      <span class="mare numero">maré: 12 rodadas</span></div>`,
    texto: [
      "No <b>Mapa do Chefe</b> vários grupos (até 3 pessoas cada) dividem um mapa grande com o <b>Dragão Ancestral</b> no centro. Você só vê o que está a <b>6 tiles</b> do seu grupo.",
      "Ataques valem contra <b>outros grupos</b> — nunca contra o seu. Quem cai deixa o loot em risco no chão para quem chegar primeiro.",
      "Dois portais abrem desde o início e dois na metade do tempo. Quando a <b>maré</b> fecha o mapa, quem não extraiu cai.",
    ],
  },
  {
    id: "grupo", titulo: "Grupo",
    ilustracao: () => `<ul class="il-pings">${PINGS.map(([icone, texto]) => `<li class="ping-il ${icone}">${iconeHTML(icone, 48)}<b>${texto}</b></li>`).join("")}</ul>`,
    texto: [
      "Sem chat: <kbd>Alt</kbd>+clique (ou o botão do meio) num tile abre os <b>pings</b> — <b>vem aqui</b>, <b>ataca este</b>, <b>perigo</b> ou <b>tem loot</b> (teclas <kbd>1</kbd>–<kbd>4</kbd>).",
      "Item largado vira <b>loot no chão</b>: um colega pode pegar. Na masmorra, um aliado <b>caído</b> tem 1 rodada para ser curado antes de morrer.",
      "Quem extrai garante a própria mochila. Combinem quem desce e quem volta.",
    ],
  },
  PAGINA_SAIR,
  PAGINA_CELULAR,
  {
    id: "atalhos", titulo: "Atalhos",
    ilustracao: () => `<table class="il-atalhos"><tbody>${ATALHOS.map(([t, a]) => `<tr><td>${t}</td><td>${a}</td></tr>`).join("")}</tbody></table>`,
    texto: [
      "Tudo funciona com o mouse; o teclado só deixa mais rápido. A tabela completa, com os atalhos do Acampamento, fica em <b>Configurações</b>.",
      "A tecla <kbd>E</kbd> aciona o botão que aparece preso no mapa: <b>Abrir baú</b>, <b>Descer</b> ou <b>Extrair</b>.",
      "Prefere menos movimento na tela? Ligue em Configurações — as dicas e as animações respeitam.",
    ],
  },
];

function montar(raiz: HTMLElement): void {
  raiz.classList.add("tela-interna", "tela-como-jogar");
  raiz.innerHTML = `${topoHTML("Como jogar")}
  <div class="livro">
    <div class="abas-livro" role="tablist" aria-label="Capítulos" aria-orientation="vertical">
      ${PAGINAS.map((p, i) => `<button type="button" role="tab" id="aba-${p.id}" aria-controls="pag-livro" class="sec"
        aria-selected="false" data-pagina="${i}"><span class="numero">${i + 1}</span> ${esc(p.titulo)}</button>`).join("")}
    </div>
    <article class="moldura pergaminho pagina" id="pag-livro" role="tabpanel" tabindex="0"></article>
  </div>
  <nav class="paginacao" aria-label="Folhear">
    <button type="button" class="sec js-anterior" aria-label="Página anterior">◀</button>
    <span class="pontos" aria-hidden="true">${PAGINAS.map(() => "<i></i>").join("")}</span>
    <button type="button" class="js-proxima">Próxima ▶</button>
  </nav>
  <p class="religar-dicas"><span class="js-estado-dicas"></span>
    <button type="button" class="sec js-religar">Mostrar as dicas de novo</button></p>`;
}

/** Ao pé do livro: estado das dicas da partida e o botão que as religa do zero. */
function ligarDicas(raiz: HTMLElement): void {
  const estado = $(raiz, ".js-estado-dicas");
  const pintar = () => {
    estado.textContent = dicasDesligadas() ? "As dicas da partida estão desligadas." : "As dicas aparecem na partida até você vê-las uma vez.";
  };
  pintar();
  $(raiz, ".js-religar").onclick = () => { reiniciarDicas(); pintar(); avisar("Dicas religadas: elas voltam na próxima partida."); };
}

export function abrirComoJogar(aoVoltar: () => void): void {
  const raiz = abrirTela("tela-como-jogar", montar);
  let atual = 0;
  const ir = (i: number, focarAba = false) => {
    atual = (i + PAGINAS.length) % PAGINAS.length;
    const p = PAGINAS[atual];
    const pagina = $(raiz, ".pagina");
    pagina.setAttribute("aria-labelledby", `aba-${p.id}`);
    pagina.innerHTML = `<div class="ilustracao">${p.ilustracao()}</div><div class="texto-pagina">
      <h2>${esc(p.titulo)}</h2>${p.texto.map((t) => `<p>${t}</p>`).join("")}
      <span class="folio numero">${atual + 1} / ${PAGINAS.length}</span></div>`;
    pagina.classList.remove("virando");
    void pagina.offsetWidth;                      // reinicia a animação de virar a página
    pagina.classList.add("virando");
    ligarImagens(pagina);
    p.depois?.(pagina);
    raiz.querySelectorAll<HTMLElement>("[role=tab]").forEach((aba, k) => {
      aba.setAttribute("aria-selected", String(k === atual));
      aba.tabIndex = k === atual ? 0 : -1;
      if (k === atual && focarAba) aba.focus();
      if (k === atual) aba.scrollIntoView({ block: "nearest", inline: "center" });   // no celular as abas rolam na horizontal
    });
    raiz.querySelectorAll(".pontos i").forEach((ponto, k) => ponto.classList.toggle("atual", k === atual));
    $(raiz, ".js-proxima").textContent = atual === PAGINAS.length - 1 ? "Recomeçar ▶" : "Próxima ▶";
  };
  $(raiz, ".abas-livro").addEventListener("click", (ev) => {
    const aba = (ev.target as HTMLElement).closest<HTMLElement>("[data-pagina]");
    if (aba) ir(Number(aba.dataset.pagina));
  });
  $(raiz, ".abas-livro").addEventListener("keydown", (ev) => {
    const passo = { ArrowDown: 1, ArrowUp: -1 }[ev.key];
    if (passo) { ev.preventDefault(); ir(atual + passo, true); }
  });
  $(raiz, ".js-anterior").onclick = () => ir(atual - 1);
  $(raiz, ".js-proxima").onclick = () => ir(atual + 1);
  $(raiz, ".js-voltar").onclick = aoVoltar;
  ligarDicas(raiz);
  const naAba = () => $(raiz, ".abas-livro").contains(document.activeElement);   // o foco acompanha a aba
  definirAtalhos({ Escape: aoVoltar, ArrowRight: () => ir(atual + 1, naAba()), ArrowLeft: () => ir(atual - 1, naAba()) });
  ir(0, true);
}
