/** Roteador do cliente: liga as telas (telas/*.ts) entre si, a trilha sonora e o fundo animado.
 *  Volta obrigatória (v3): quem tem partida em andamento não vê menu, lobby, acampamento nem
 *  mercador — ao abrir o jogo ou logar vai direto para a partida; ao sair dela, cai na tela
 *  "sua expedição está em andamento" (voltar ou desistir). */
import "./estilo.css";
import { apiSessao, guardarSessao, sessao } from "./api";
import { som } from "./audio";
import { config, aoMudarConfig } from "./config";
import { iniciarPartida } from "./jogo/partida";
import { abrirAcampamento } from "./telas/acampamento";
import { abrirComoJogar } from "./telas/como-jogar";
import { abrirConfig } from "./telas/config";
import { abrirLobby } from "./telas/lobby";
import { abrirLogin } from "./telas/login";
import { abrirMenu, abrirPartidaEmAndamento } from "./telas/menu";
import { abrirMercador } from "./telas/mercador";
import { abrirPerfil } from "./telas/perfil";
import { sessaoExpirada } from "./ui/componentes";
import { ligarFontePixel } from "./ui/fonte-pixel";
import { mostrarFundo } from "./ui/fundo";
import { esquecerProgresso } from "./ui/progresso";
import { ligarSonsDaInterface, ligarSonsDaPartida } from "./ui/sons";
import { definirAtalhos, iniciarTeclado } from "./ui/teclado";
import { abrirTela } from "./ui/tela";

let encerrarPartida: (() => void) | null = null;

/** Sai da partida (se houver) e prepara o cenário das telas de menu. */
function telaDeMenu(): void {
  if (encerrarPartida) esquecerProgresso();     // voltou de uma partida: XP e ouro mudaram
  encerrarPartida?.();
  encerrarPartida = null;
  mostrarFundo(true);
  som.musica("menu");
}

function login(): void {
  telaDeMenu();
  guardarSessao(null);
  esquecerProgresso();
  abrirLogin(entrarNoJogo);
}

/** Partida em andamento do jogador (null sem nenhuma; undefined se a sessão expirou). Sem rede,
 *  segue como se não houvesse: o servidor ainda recusa criar/entrar em outra (RN11). */
async function partidaEmAndamento(): Promise<number | null | undefined> {
  try {
    return (await apiSessao.ver()).partida_atual;
  } catch (e) {
    return sessaoExpirada(e) ? undefined : null;
  }
}

/** Abriu o jogo ou acabou de logar: com partida em andamento, direto para ela. */
async function entrarNoJogo(): Promise<void> {
  const partida = await partidaEmAndamento();
  if (partida === undefined) return login();
  if (partida) jogar(partida);
  else menu();
}

/** Toda tela fora da partida passa por aqui: com partida em andamento, a volta é obrigatória. */
function foraDaPartida(abrir: () => void): void {
  telaDeMenu();
  void partidaEmAndamento().then((partida) => {
    if (partida === undefined) login();
    else if (partida) voltaObrigatoria(partida);
    else abrir();
  });
}

function voltaObrigatoria(partida: number): void {
  telaDeMenu();
  abrirPartidaEmAndamento(partida, { voltar: jogar, desistiu: menu, sair: login, sessaoExpirada: login });
}

function menu(): void {
  foraDaPartida(() => abrirMenu({
    jogar: lobby,
    continuar: jogar,
    acampamento: () => interna(() => abrirAcampamento(menu, lobby)),
    mercador: () => interna(() => abrirMercador(menu)),
    perfil: () => interna(() => void abrirPerfil(menu, login)),
    comoJogar: () => interna(() => abrirComoJogar(menu)),
    configuracoes: () => interna(() => abrirConfig(menu)),
    sair: login,
    sessaoExpirada: login,
  }));
}

/** Telas internas: Esc volta ao menu mesmo nas que não definem atalhos (ex.: o Mercador do pacote P). */
function interna(abrir: () => void): void {
  foraDaPartida(() => {
    definirAtalhos({ Escape: menu });
    abrir();
  });
}

function lobby(): void {
  foraDaPartida(() => void abrirLobby(jogar, menu, login));
}

function jogar(partida: number): void {
  const s = sessao();
  if (!s) return login();
  encerrarPartida?.();
  mostrarFundo(false);
  definirAtalhos({});
  som.musica("jogo");
  abrirTela("tela-jogo");
  encerrarPartida = iniciarPartida(partida, s.token, lobby);
}

function iniciar(): void {
  if (import.meta.env.DEV) (window as unknown as Record<string, unknown>).__som = som;   // depuração no console
  iniciarTeclado();
  ligarFontePixel();
  ligarSonsDaInterface();
  ligarSonsDaPartida();
  const aplicarMovimento = () => document.body.classList.toggle("sem-movimento", config().reduzirMovimento);
  aplicarMovimento();
  aoMudarConfig(aplicarMovimento);
  if (sessao()) void entrarNoJogo();
  else login();
}

iniciar();
