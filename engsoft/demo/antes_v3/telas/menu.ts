/** Menu principal: logo, lista estilo RPG (setas + Enter, cursor que desliza) e o cartão do jogador
 *  (retrato, nível, XP e ouro de GET /api/progresso; sem a rota, o bloco de progresso some). */
import { apiSessao, buscarPerfil, sessao } from "../api";
import "../estilos/menu.css";
import { esc } from "../html";
import { $, ligarImagens, logoHTML, retratoHTML, sessaoExpirada } from "../ui/componentes";
import { DICAS_MENU, indiceDica } from "../ui/dicas-menu";
import { mensagemJogador } from "../ui/erros";
import { iconeHTML, type NomeIcone } from "../ui/icones";
import { classeDoRetrato, lembrarClasse, mostrarProgresso, progressoHTML } from "../ui/jogador";
import { definirAtalhos, navegarComSetas } from "../ui/teclado";
import { fimDoBloqueio, relogioRestante } from "../ui/bloqueio";
import { abrirTela } from "../ui/tela";
import type { Sessao3 } from "../tipos";

export interface DestinosMenu {
  jogar(): void;
  continuar(partida: number): void;
  acampamento(): void;
  mercador(): void;
  perfil(): void;
  comoJogar(): void;
  configuracoes(): void;
  sair(): void;
  sessaoExpirada(): void;
}

/** Etiqueta do rodapé: atualizar a cada onda entregue (ONDAn_NOTAS.md). */
const VERSAO = "v3 · onda 2";

interface Item { acao: keyof DestinosMenu | "continuar"; rotulo: string; dica: string; icone: NomeIcone; tag?: string; destaque?: boolean; }

const ITENS: Item[] = [
  { acao: "jogar", rotulo: "Jogar", dica: "Masmorra, clássico ou Mapa do Chefe", icone: "espada", destaque: true },
  { acao: "acampamento", rotulo: "Acampamento", dica: "Encaixe as peças na mochila: o que leva, o que fica no baú", icone: "mochila" },
  { acao: "mercador", rotulo: "Mercador", dica: "O que vai levar, forasteiro?", icone: "ouro" },
  { acao: "perfil", rotulo: "Perfil", dica: "Estatísticas, histórico e abandonos", icone: "perfil" },
  { acao: "comoJogar", rotulo: "Como jogar", dica: "Golpes, magias, mochila de formas e o celular", icone: "xp" },
  { acao: "configuracoes", rotulo: "Configurações", dica: "Som, velocidade, mira e atalhos", icone: "config" },
  { acao: "sair", rotulo: "Sair", dica: "Trocar de conta", icone: "sair" },
];

function itemHTML(item: Item, i: number): string {
  return `<li style="--i:${i}"><button type="button" class="menu-item ${item.destaque ? "destaque" : ""}" data-acao="${item.acao}"
      ${item.acao === "sair" ? 'data-som="nenhum"' : ""}>
    <span class="cursor" aria-hidden="true"></span>
    <span class="rotulo">${iconeHTML(item.icone, 32)}${esc(item.rotulo)}${item.tag ? ` <span class="tag breve">${esc(item.tag)}</span>` : ""}</span>
    <span class="dica">${esc(item.dica)}</span></button></li>`;
}

function montar(raiz: HTMLElement, apelido: string): void {
  raiz.classList.add("tela-menu");
  raiz.innerHTML = `
  <div class="menu-coluna">
    ${logoHTML("logo-menu")}
    <p class="lema">expedições por turnos · desça, encha a mochila e volte vivo</p>
    <p class="menu-bloqueio moldura escura" role="status" hidden></p>
    <nav aria-label="Menu principal"><ul class="menu-lista">
      <li class="continuar-slot"></li>
      ${ITENS.map(itemHTML).join("")}
    </ul></nav>
    <aside class="menu-dica" aria-label="Dica">
      <span class="menu-dica-selo" aria-hidden="true">?</span><p class="js-dica" aria-live="polite"></p>
      <button type="button" class="fraco pequeno js-outra-dica" data-som="clique">Outra dica</button>
    </aside>
  </div>
  <aside class="moldura menu-jogador" aria-label="Seu aventureiro">
    <div class="menu-retrato">${retratoHTML(classeDoRetrato(), 64)}</div>
    <div class="menu-jogador-info">
      <b class="apelido">${esc(apelido)}</b>
      ${progressoHTML()}
    </div>
  </aside>
  <footer class="menu-rodape apagado">
    <span class="so-teclado"><kbd>↑</kbd><kbd>↓</kbd> navegar</span><span class="so-teclado"><kbd>Enter</kbd> escolher</span>
    <span class="so-teclado"><kbd>M</kbd> som</span><span class="so-teclado"><kbd>F</kbd> tela cheia</span><span class="versao">${VERSAO}</span>
  </footer>`;
  ligarImagens(raiz);
  ligarDica(raiz);
}

/** Dica do dia no pé do menu; "Outra dica" passa para a próxima. */
function ligarDica(raiz: HTMLElement): void {
  let passo = 0;
  const texto = $(raiz, ".js-dica");
  const mostrar = () => { texto.innerHTML = DICAS_MENU[indiceDica(new Date(), passo)]; };
  $<HTMLButtonElement>(raiz, ".js-outra-dica").onclick = () => { passo += 1; mostrar(); };
  mostrar();
}

/** Pede a sessão (partida em andamento, bloqueio), o progresso e o perfil (retrato da classe
 *  favorita) sem travar a tela. */
async function completar(raiz: HTMLElement, destinos: DestinosMenu): Promise<void> {
  void mostrarProgresso(raiz, true);    // fresco: pode ter voltado de uma expedição ou do Mercador
  try {
    const s = await apiSessao.ver();
    if (!raiz.isConnected) return;
    if (s.partida_atual) {
      const slot = $(raiz, ".continuar-slot");
      slot.innerHTML = `<button type="button" class="menu-item continuar" data-acao="continuar">
        <span class="cursor" aria-hidden="true"></span><span class="rotulo">Continuar</span>
        <span class="dica">Sua expedição ainda está em andamento</span></button>`;
      $<HTMLButtonElement>(slot, "button").onclick = () => destinos.continuar(s.partida_atual!);
      if (!raiz.classList.contains("oculta")) $<HTMLButtonElement>(slot, "button").focus();
    }
    mostrarBloqueio(raiz, s);
  } catch (e) {
    if (sessaoExpirada(e)) { destinos.sessaoExpirada(); return; }
  }
  try {
    const p = await buscarPerfil();
    if (p.classe_favorita && p.classe_favorita.id !== classeDoRetrato()) {
      lembrarClasse(p.classe_favorita.id);
      $(raiz, ".menu-retrato").innerHTML = retratoHTML(p.classe_favorita.id, 64);
    }
  } catch { /* servidor sem /api/perfil: o retrato fica no guerreiro */ }
}

export function abrirMenu(destinos: DestinosMenu): void {
  const s = sessao();
  if (!s) { destinos.sessaoExpirada(); return; }
  const raiz = abrirTela("tela-menu", (r) => montar(r, s.jogador.apelido));
  const lista = $(raiz, ".menu-lista");
  navegarComSetas(lista, ".menu-item", true);
  lista.addEventListener("click", (ev) => {
    const b = (ev.target as HTMLElement).closest<HTMLButtonElement>(".menu-item");
    const acao = b?.dataset.acao as keyof DestinosMenu | undefined;
    if (acao && acao !== "continuar") (destinos[acao] as () => void)();
  });
  definirAtalhos({});
  $<HTMLButtonElement>(raiz, ".menu-item").focus();
  void completar(raiz, destinos);
}

// ============================================================================================
// v3 · sessão (pacote S1): bloqueio por abandono (RN50) e a volta obrigatória
// ============================================================================================
const SEGUNDO_MS = 1000;
const ABANDONOS_PARA_BLOQUEIO = 3;     // espelho do 19_sessao.sql (3 em 24 h → 10 min)

export { relogioRestante };            // a contagem mora em ui/bloqueio.ts (pura, com teste)

/** Perto do bloqueio: avisa quantos abandonos já somou (desistir pelo botão não conta). */
function avisarAbandonos(aviso: HTMLElement, abandonos: number): void {
  const faltam = ABANDONOS_PARA_BLOQUEIO - abandonos;
  if (abandonos <= 0 || faltam <= 0) return;
  aviso.hidden = false;
  aviso.innerHTML = `<b>${abandonos} ${abandonos === 1 ? "partida abandonada" : "partidas abandonadas"} nas últimas 24 h.</b>
    <span class="apagado">Mais ${faltam} e você fica 10 min sem jogar. Desistir pelo botão não conta.</span>`;
}

/** Bloqueado: "Jogar" fica desligado com a contagem regressiva até liberar. */
function mostrarBloqueio(raiz: HTMLElement, s: Sessao3): void {
  const aviso = $(raiz, ".menu-bloqueio");
  const fim = fimDoBloqueio(s);
  if (fim === null) { avisarAbandonos(aviso, s.abandonos_24h); return; }
  const jogar = raiz.querySelector<HTMLButtonElement>('.menu-item[data-acao="jogar"]');
  const dica = jogar?.querySelector<HTMLElement>(".dica");
  const dicaOriginal = dica?.textContent ?? "";
  aviso.hidden = false;
  const tique = () => {
    const resta = fim - Date.now();
    if (!raiz.isConnected || resta <= 0) {                 // passou (ou a tela foi trocada): libera
      window.clearInterval(relogio);
      aviso.hidden = true;
      if (jogar) jogar.disabled = false;
      if (dica) dica.textContent = dicaOriginal;
      return;
    }
    const texto = relogioRestante(resta);
    aviso.innerHTML = `<b>Bloqueado por abandono: ${ABANDONOS_PARA_BLOQUEIO} partidas em 24 h.</b>
      <span class="apagado">Você volta a jogar em <b class="numero texto">${texto}</b>. Acampamento e Mercador seguem abertos.</span>`;
    if (jogar) jogar.disabled = true;
    if (dica) dica.textContent = `Bloqueado · volta em ${texto}`;
  };
  const relogio = window.setInterval(tique, SEGUNDO_MS);
  tique();
}

export interface DestinosVolta {
  voltar(partida: number): void;
  desistiu(): void;
  sair(): void;
  sessaoExpirada(): void;
}

/** Sem o número da partida: é id interno; o jogador só precisa saber que há uma expedição. */
function voltaHTML(): string {
  return `<div class="volta">
    <div class="moldura volta-cartao">
      ${retratoHTML(classeDoRetrato(), 64, "andando")}
      <h2>Sua expedição está em andamento</h2>
      <p>O grupo conta com você. Enquanto ela durar, o caminho é <b>voltar</b> — ou <b>desistir</b>.</p>
      <ul class="volta-regras">
        <li><b>Voltar:</b> você continua de onde parou, com a mochila da expedição.</li>
        <li><b>Desistir:</b> sem penalidade — o loot em risco cai num saco para o grupo e o que você trouxe continua seu.</li>
        <li><b>Sumir:</b> se a partida acabar com você fora, o loot em risco se perde e conta 1 abandono (3 em 24 h = 10 min sem jogar).</li>
      </ul>
      <div class="volta-botoes">
        <button type="button" class="grande js-voltar-partida">Voltar à partida</button>
        <button type="button" class="perigo js-desistir">Desistir</button>
      </div>
      <div class="volta-confirmar" hidden>
        <p><b>Desistir desta expedição?</b> Você sai na hora e não volta mais para ela.</p>
        <div class="volta-botoes">
          <button type="button" class="perigo js-confirmar">Sim, desistir</button>
          <button type="button" class="sec js-cancelar">Cancelar</button>
        </div>
      </div>
      <p class="erro" role="alert"></p>
    </div>
    <button type="button" class="fraco pequeno js-sair">Trocar de conta</button>
  </div>`;
}

/** Tela da volta obrigatória: quem tem partida em andamento só sai daqui jogando ou desistindo. */
export function abrirPartidaEmAndamento(partida: number, destinos: DestinosVolta): void {
  const raiz = abrirTela("tela-volta", (r) => {
    r.classList.add("tela-interna", "tela-volta");
    r.innerHTML = voltaHTML();
  });
  const confirmar = $(raiz, ".volta-confirmar");
  const voltar = () => destinos.voltar(partida);
  $<HTMLButtonElement>(raiz, ".js-voltar-partida").onclick = voltar;
  $<HTMLButtonElement>(raiz, ".js-desistir").onclick = () => {
    confirmar.hidden = false;
    $<HTMLButtonElement>(raiz, ".js-cancelar").focus();
  };
  $<HTMLButtonElement>(raiz, ".js-cancelar").onclick = () => {
    confirmar.hidden = true;
    $<HTMLButtonElement>(raiz, ".js-voltar-partida").focus();
  };
  $<HTMLButtonElement>(raiz, ".js-sair").onclick = () => destinos.sair();
  $<HTMLButtonElement>(raiz, ".js-confirmar").onclick = (ev) => void desistir(raiz, partida, ev.currentTarget as HTMLButtonElement, destinos);
  definirAtalhos({ Escape: () => { confirmar.hidden = true; } });
  $<HTMLButtonElement>(raiz, ".js-voltar-partida").focus();
}

async function desistir(raiz: HTMLElement, partida: number, botao: HTMLButtonElement, destinos: DestinosVolta): Promise<void> {
  const erro = $(raiz, ".erro");
  botao.disabled = true;
  erro.textContent = "";
  try {
    await apiSessao.desistir(partida);
    destinos.desistiu();
  } catch (e) {
    if (sessaoExpirada(e)) { destinos.sessaoExpirada(); return; }
    erro.textContent = mensagemJogador(e);
    botao.disabled = false;
  }
}
