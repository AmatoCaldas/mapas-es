/** Perfil: cabeçalho (retrato da classe favorita, nível/XP provisório), cartões de estatística
 *  e as últimas 10 partidas. Também abre o perfil de outro jogador pelo apelido. */
import { buscarPerfil, sessao, type Perfil } from "../api";
import "../estilos/perfil.css";
import { esc } from "../html";
import { $, formatarData, formatarDataHora, formatarNumero, retratoHTML, sessaoExpirada, topoHTML } from "../ui/componentes";
import { mensagemJogador } from "../ui/erros";
import { iconeHTML } from "../ui/icones";
import { lembrarClasse } from "../ui/jogador";
import { buscarProgresso } from "../ui/progresso";
import { definirAtalhos } from "../ui/teclado";
import { abrirTela } from "../ui/tela";

const SITUACAO: Record<string, [string, string]> = {
  VITORIA: ["vitória", "vitoria"], DERROTA: ["derrota", "derrota"],
  ABANDONADA: ["abandonada", "abandonada"], EM_ANDAMENTO: ["em andamento", "andamento"],
};
const CATEGORIA: Record<string, string> = { ATAQUE: "ataque", DEFESA: "defesa", SUPORTE: "suporte" };

function cartao(rotulo: string, valor: string, detalhe = "", classe = ""): string {
  return `<div class="moldura cartao-estat ${classe}"><span class="rotulo">${esc(rotulo)}</span>
    <b class="valor numero">${valor}</b>${detalhe ? `<small>${detalhe}</small>` : ""}</div>`;
}

function cabecalhoHTML(p: Perfil): string {
  const pr = p.progresso;
  const classe = p.classe_favorita;
  const pct = Math.round((100 * pr.xp_nivel) / pr.xp_proximo);
  return `<div class="moldura perfil-cabecalho">
    <div class="perfil-retrato">${retratoHTML(classe?.id ?? 1, 128, "andando")}</div>
    <div class="perfil-nome">
      <h2>${esc(p.jogador.apelido)}</h2>
      <p class="apagado">aventureiro desde ${formatarData(p.jogador.desde)}${classe
        ? ` · ${classe.estimada ? "estilo de" : "classe favorita:"} <b class="texto">${esc(classe.nome)}</b>` : ""}</p>
      <div class="xp"><span class="selo-nivel numero" title="Nível">${pr.nivel}</span>
        <div class="xp-barra"><div class="barra-px"><span style="width:${pct}%"></span></div>
        <small class="apagado numero">${formatarNumero(pr.xp_nivel)} / ${formatarNumero(pr.xp_proximo)} XP${pr.provisorio
          ? ' <span class="tag breve" title="Calculado das estatísticas até a progressão de verdade chegar">prévia</span>' : ""}</small></div>
        <span class="perfil-ouro numero" title="Ouro" hidden>${iconeHTML("ouro", 32)}<b></b><span class="so-leitor"> de ouro</span></span></div>
    </div></div>`;
}

/** Taxa de abandono (v3): partidas que acabaram com você fora, sobre as que já acabaram para você.
 *  Cartão próprio: é o número que o grupo olha antes de confiar em alguém. */
function abandonoHTML(e: Perfil["estatisticas"]): string {
  if (e.taxa_abandono === undefined) return "";            // servidor sem o 19_sessao.sql
  const n = e.abandonos ?? 0, d = e.desistencias ?? 0;
  const dica = "Abandono: a partida acabou com você desconectado (perde o loot em risco). "
    + "3 em 24 h = 10 min sem jogar. Desistir pelo botão não conta.";
  const detalhe = `${n ? `${n} ${n === 1 ? "partida abandonada" : "partidas abandonadas"}` : "nenhuma partida abandonada"}`
    + (d ? ` · ${d} ${d === 1 ? "desistência" : "desistências"}` : "");
  const faixa = e.taxa_abandono >= 20 ? "ruim" : e.taxa_abandono > 0 ? "atencao" : "otima";
  return `<div class="moldura cartao-estat c-abandono ${faixa}" title="${esc(dica)}"><span class="rotulo">Abandono</span>
    <b class="valor numero">${e.taxa_abandono.toLocaleString("pt-BR")}%</b><small>${detalhe}</small>
    <small class="apagado">desistir pelo botão não conta</small></div>`;
}

/** Na linha do histórico: o que aconteceu com VOCÊ quando não foi o fim normal da partida. */
const SAIDA: Record<string, [string, string]> = { DESISTIU: ["desistiu", "abandonada"], ABANDONOU: ["abandonou", "derrota"] };

function estatisticasHTML(p: Perfil): string {
  const e = p.estatisticas;
  const carta = p.carta_favorita;
  const encerradas = e.vitorias + e.derrotas + e.abandonadas;
  return `<div class="perfil-estatisticas">
    ${cartao("Partidas", formatarNumero(e.partidas), e.em_andamento ? `${e.em_andamento} em andamento` : `maior rodada: ${e.maior_rodada}`)}
    ${cartao("Vitórias", formatarNumero(e.vitorias), "", "c-vitoria")}
    ${cartao("Derrotas", formatarNumero(e.derrotas), e.abandonadas ? `+ ${e.abandonadas} abandonadas` : "", "c-derrota")}
    <div class="moldura cartao-estat c-taxa"><span class="rotulo">Taxa de vitória</span>
      <b class="valor numero">${e.taxa_vitoria.toLocaleString("pt-BR")}%</b>
      <div class="barra-px taxa" title="${e.vitorias} de ${encerradas} partidas encerradas"><span style="width:${e.taxa_vitoria}%"></span></div></div>
    ${abandonoHTML(e)}
    ${cartao("Dano causado", formatarNumero(e.dano), `${formatarNumero(e.bloqueio)} de escudo dado`, "c-dano")}
    ${cartao("Cura", formatarNumero(e.cura), "", "c-cura")}
    ${cartao("Abates", formatarNumero(e.abates), '<abbr title="Estimativa: o último golpe no tile do inimigo caído">estimativa</abbr>', "c-abates")}
    ${cartao("Item mais usado", carta ? esc(carta.nome) : "—", carta
      ? `<span class="categoria ${CATEGORIA[carta.categoria] ?? ""}">${CATEGORIA[carta.categoria] ?? ""}</span> · ${carta.usos} usos` : "nenhum ainda", "c-carta")}
  </div>`;
}

function historicoHTML(p: Perfil): string {
  if (!p.historico.length) {
    return `<div class="moldura escura perfil-historico vazio">${retratoHTML(null, 48)}
      <p>Nenhuma partida ainda. A primeira expedição espera por você.</p></div>`;
  }
  const linhas = p.historico.map((h) => {
    const [rotulo, classe] = (h.resultado && SAIDA[h.resultado])
      ?? SITUACAO[h.situacao] ?? [h.situacao.toLowerCase(), "abandonada"];
    return `<tr><td><span class="tag ${classe}">${rotulo}</span></td>
      <td><span class="ponto-regiao regiao-${h.regiao_id}"></span>${esc(h.regiao)} <span class="apagado numero">#${h.partida_id}</span></td>
      <td>${h.classe ? esc(h.classe) : '<span class="apagado">—</span>'}</td>
      <td class="numero">${h.rodadas}</td><td class="numero">${h.dano}</td><td class="numero">${h.cura}</td>
      <td class="numero">${h.abates}</td><td class="apagado numero">${formatarDataHora(h.inicio)}</td></tr>`;
  }).join("");
  return `<div class="moldura escura perfil-historico">
    <h2 class="titulo-secao">Últimas partidas</h2>
    <div class="tabela-rolagem"><table>
      <thead><tr><th>Resultado</th><th>Região</th><th>Classe</th><th>Rodadas</th><th>Dano</th><th>Cura</th><th>Abates</th><th>Quando</th></tr></thead>
      <tbody>${linhas}</tbody></table></div></div>`;
}

function buscaHTML(): string {
  return `<form class="busca-perfil" role="search"><label class="so-leitor" for="busca-apelido">Ver perfil de outro jogador</label>
    <input id="busca-apelido" name="apelido" placeholder="ver perfil de…" maxlength="30" autocomplete="off">
    <button class="sec pequeno">Buscar</button></form>`;
}

export async function abrirPerfil(aoVoltar: () => void, aoSessaoExpirada: () => void, apelido?: string): Promise<void> {
  if (!sessao()) { aoSessaoExpirada(); return; }
  const raiz = abrirTela("tela-perfil", (r) => {
    r.classList.add("tela-interna", "tela-perfil");
    r.innerHTML = `${topoHTML("Perfil", buscaHTML())}<div class="perfil-corpo" aria-busy="true">
      <div class="moldura carregando"><span class="retrato andando" style="--t:48px;--sprite:url(/assets/personagens/batedor.png)"></span>
      Abrindo o diário de bordo…</div></div>`;
  });
  $(raiz, ".js-voltar").onclick = aoVoltar;
  definirAtalhos({ Escape: aoVoltar });
  $<HTMLFormElement>(raiz, ".busca-perfil").onsubmit = (ev) => {
    ev.preventDefault();
    const nome = String(new FormData(ev.target as HTMLFormElement).get("apelido") ?? "").trim();
    void abrirPerfil(aoVoltar, aoSessaoExpirada, nome || undefined);
  };
  const corpo = $(raiz, ".perfil-corpo");
  try {
    const p = await buscarPerfil(apelido);
    if (!raiz.isConnected) return;
    corpo.innerHTML = `${cabecalhoHTML(p)}${estatisticasHTML(p)}${historicoHTML(p)}`;
    if (!apelido) {                                 // o próprio perfil: ouro de /api/progresso (some sem a rota)
      lembrarClasse(p.classe_favorita?.id);
      void buscarProgresso().then((pr) => {
        const ouro = corpo.querySelector<HTMLElement>(".perfil-ouro");
        if (!pr || !ouro) return;
        ouro.querySelector("b")!.textContent = formatarNumero(pr.ouro);
        ouro.hidden = false;
      });
    }
    const vazio = corpo.querySelector<HTMLElement>(".vazio .retrato");
    if (vazio) vazio.style.setProperty("--sprite", "url(/assets/personagens/slime.png)");
  } catch (e) {
    if (sessaoExpirada(e)) { aoSessaoExpirada(); return; }
    corpo.innerHTML = `<div class="moldura aviso-servidor"><b>${apelido ? `“${esc(apelido)}” não foi encontrado.` : "Não deu para abrir o perfil."}</b>
      <p class="apagado">${esc(mensagemJogador(e))}</p></div>`;
  }
  corpo.removeAttribute("aria-busy");
}
