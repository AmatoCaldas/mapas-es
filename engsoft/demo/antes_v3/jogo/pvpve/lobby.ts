import "./lobby.css";
import { sessao } from "../../api";
import { esc } from "../../html";
import type { GrupoAberto, PartidaAberta } from "../../tipos";
import {
  COR_GRUPO, MAX_GRUPOS, NOME_COR, SEGUNDOS_MIN, capacidadeDoGrupo, corGrupo, corpoEntrada, infoSessao, membrosDoGrupo, vagasDoGrupo, type EscolhaGrupo,
} from "./regras";

/** Seção PvPvE do lobby (Mapa do Chefe): a linha de cada sessão aberta com os grupos, as vagas,
 *  a rodada e quanto falta para a entrada fechar, e as chamadas de criar/entrar. A telas/lobby.ts
 *  só pluga isto (o resto do lobby é de outro pacote). */

export type { EscolhaGrupo } from "./regras";

export interface NovaSessaoPvpve { regiao_id: number; classe_id: number; segundos_turno: number; }

// O api.ts não exporta o `pedir`; este é o mesmo, enxuto (pedido de contrato: levar para lá).
async function pedir<T>(caminho: string, corpo: unknown): Promise<T> {
  const s = sessao();
  const r = await fetch(caminho, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(s ? { Authorization: `Bearer ${s.token}` } : {}) },
    body: JSON.stringify(corpo),
  });
  const dados = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(dados.erro ?? dados.detail ?? `erro ${r.status}`);
  return dados as T;
}

/** Cria a sessão (você vira o grupo 1). O timer é obrigatório: no mínimo 30 s. */
export function criarSessaoPvpve(d: NovaSessaoPvpve): Promise<{ partida_id: number }> {
  return pedir("/api/partidas", { ...d, segundos_turno: Math.max(SEGUNDOS_MIN, d.segundos_turno), modo: "PVPVE" });
}

/** Entra num grupo com vaga (`grupo: N`) ou abre um grupo novo (`grupo: "novo"`). */
export function entrarPvpve(partida: number, classe_id: number, grupo: EscolhaGrupo): Promise<{ partida_id: number }> {
  return pedir(`/api/partidas/${partida}/entrar`, corpoEntrada(classe_id, grupo));
}

export const ehSessaoPvpve = (p: PartidaAberta): boolean => p.modo === "PVPVE";

function blocoGrupo(p: PartidaAberta, g: GrupoAberto, aberta: boolean): string {
  const quantos = membrosDoGrupo(g);
  const cap = capacidadeDoGrupo(g);
  const livres = vagasDoGrupo(g);
  const bolinhas = Array.from({ length: cap }, (_, i) => `<i class="${i < quantos ? "cheia" : ""}"></i>`).join("");
  const apelidos = g.jogadores.map((j) => j.apelido).filter(Boolean);
  const nomes = apelidos.length ? apelidos.map(esc).join(", ") : `${quantos} jogador${quantos === 1 ? "" : "es"}`;
  const pode = aberta && livres > 0;
  return `<div class="pv-grupo" style="--cor-grupo:${corGrupo(g.grupo)}">
      <span class="pv-selo">${g.grupo}</span>
      <span class="pv-info"><b>Grupo ${esc(NOME_COR[g.grupo] ?? String(g.grupo))}</b><small>${nomes}</small>
        <span class="vagas" title="${quantos} de ${cap}">${bolinhas}</span></span>
      <button type="button" class="pequeno ${pode ? "azul" : ""}" data-pvpve="${p.id}" data-grupo="${g.grupo}" ${pode ? "" : "disabled"}
        title="${pode ? `Entrar no grupo ${g.grupo} com a classe escolhida` : livres ? "A entrada fechou" : `Grupo cheio (${cap})`}">
        ${livres ? `Entrar no grupo ${g.grupo}` : "cheio"}</button></div>`;
}

/** Linha de uma sessão do Mapa do Chefe na lista de partidas abertas. */
export function linhaSessaoPvpve(p: PartidaAberta): string {
  const s = infoSessao(p);
  const prazo = s.faltam <= 0 ? "entrada fechada"
    : s.faltam === 1 ? "entrada fecha nesta rodada" : `entrada fecha em ${s.faltam} rodadas`;
  const proximaCor = [1, 2, 3, 4].find((g) => !s.grupos.some((x) => x.grupo === g));
  const novo = s.podeNovoGrupo
    ? `<button type="button" class="pequeno pv-novo" data-pvpve="${p.id}" data-grupo="novo"
        style="--cor-grupo:${proximaCor ? COR_GRUPO[proximaCor] : "var(--ouro)"}" title="Abre um grupo seu, que nasce numa borda longe dos outros">+ Novo grupo</button>`
    : `<small class="apagado">${s.grupos.length >= MAX_GRUPOS ? "4 grupos: sem grupo novo" : ""}</small>`;
  return `<li class="partida sessao-pvpve regiao-${p.regiao_id} ${s.aberta ? "" : "fechada"}">
    <div class="pv-cab"><span class="cab"><b>${esc(p.regiao)}</b> <span class="tag pvpve">mapa do chefe</span>
        <span class="numero apagado">#${p.id}</span></span>
      <small>de ${esc(p.criada_por)} · rodada ${p.rodada} · <span class="pv-prazo ${s.faltam <= 1 ? "urgente" : ""}">${prazo}</span></small>
      <small>${s.total}/${s.vagasTotal} jogadores · ${s.grupos.length}/${MAX_GRUPOS} grupos${p.rodadas_limite ? ` · maré ${p.rodadas_limite} rodadas` : ""}</small></div>
    <div class="pv-grupos">${s.grupos.map((g) => blocoGrupo(p, g, s.aberta)).join("")}${novo}</div></li>`;
}

/** Texto do resumo da barra de partir quando o Mapa do Chefe está escolhido. */
export function resumoPvpve(): string {
  return `<br><small class="apagado">Até 4 grupos de 3. Ataque só fere outro grupo; extraia antes da maré fechar o mapa.
    Você abre o grupo azul.</small>`;
}
