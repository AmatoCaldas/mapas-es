import "../estilos/turno.css";
import { som } from "../audio";
import { esc } from "../html";
import type { Modo, ResumoJogador, ResumoPartida } from "../tipos";
import { corGrupo } from "./pvpve/regras";

/** Tela de fim de partida (mensagem `fim` do servidor): estandarte de vitória/derrota, números
 *  do grupo, destaque do MVP e a tabela por jogador. Cria o próprio overlay (não depende do
 *  index.html) e devolve uma função que o remove. */

const TITULO: Record<string, string> = { VITORIA: "Vitória", DERROTA: "Derrota", ABANDONADA: "Abandonada" };
const RESULTADO: Record<ResumoJogador["resultado"], string> = { EXTRAIU: "de pé", MORREU: "caiu", EM_JOGO: "saiu", DESISTIU: "desistiu", ABANDONOU: "abandonou" };
const CORES_CONFETE = ["var(--ouro)", "var(--suporte)", "var(--defesa)", "var(--ataque)", "var(--texto)"];
const PARTICULAS = 46;

/** Modos de extração: cada um sai (ou cai) por conta própria; "EXTRAIU" é sair com o loot, não "ficar de pé". */
const ehExtracao = (modo?: Modo): boolean => modo === "MASMORRA" || modo === "PVPVE";

/** Todo mundo saiu por vontade própria (desistiu) ou caiu da conexão (abandonou)? */
const todosSairam = (r: ResumoPartida): boolean =>
  r.jogadores.length > 0 && r.jogadores.every((j) => j.resultado === "DESISTIU" || j.resultado === "ABANDONOU");

function frase(r: ResumoPartida, modo?: Modo): string {
  const rodadas = `${r.rodadas} rodada${r.rodadas === 1 ? "" : "s"}`;
  if (todosSairam(r)) return `A expedição foi encerrada depois de ${rodadas}: ninguém ficou no mapa.`;
  if (modo === "MASMORRA" && r.situacao !== "ABANDONADA") {
    const saiu = r.jogadores.filter((j) => j.resultado === "EXTRAIU").length;
    if (saiu) return `${saiu} de ${r.jogadores.length} extraíram com o loot em ${rodadas}.`;
    return `Ninguém saiu da masmorra: o grupo caiu depois de ${rodadas}.`;
  }
  if (modo === "PVPVE") {
    const saiu = r.jogadores.filter((j) => j.resultado === "EXTRAIU").length;
    return `O Mapa do Chefe fechou depois de ${rodadas}. ${saiu ? `${saiu} de ${r.jogadores.length} saíram com o loot.` : "Ninguém conseguiu sair."}`;
  }
  if (r.situacao === "VITORIA") return `O último inimigo caiu. O grupo venceu em ${rodadas}.`;
  if (r.situacao === "DERROTA") return `O grupo inteiro caiu depois de ${rodadas}. Os inimigos levaram essa.`;
  return `A partida ficou sem ninguém e foi encerrada depois de ${rodadas}.`;
}

/** Linha pessoal: no modo de extração a vitória do grupo não salva quem caiu. */
function meuResultado(r: ResumoPartida, eu: number, modo?: Modo): string {
  const meu = r.jogadores.find((j) => j.id === eu);
  if (meu?.resultado === "DESISTIU") return "Você desistiu: o loot em risco ficou num saco no chão; o que você trouxe continua seu.";
  if (meu?.resultado === "ABANDONOU") return "A partida acabou com você fora: o loot em risco se perdeu e contou 1 abandono.";
  if (!meu || (r.situacao !== "VITORIA" && !ehExtracao(modo))) return "";
  if (meu.resultado === "MORREU") return "Você caiu no caminho: o loot desta partida ficou para trás.";
  if (meu.resultado === "EXTRAIU") return "Você saiu com o loot da mochila garantido.";
  return "";
}

function particulas(situacao: string): string {
  if (situacao === "ABANDONADA") return "";
  const vitoria = situacao === "VITORIA";
  let html = "";
  for (let i = 0; i < PARTICULAS; i++) {
    const cor = vitoria ? CORES_CONFETE[i % CORES_CONFETE.length] : i % 3 ? "var(--borda)" : "var(--ataque)";
    const estilo = [
      `left:${(Math.random() * 100).toFixed(1)}%`, `--c:${cor}`,
      `--t:${vitoria ? 4 + Math.round(Math.random() * 5) : 3 + Math.round(Math.random() * 3)}px`,
      `--d:${(vitoria ? 3 + Math.random() * 3 : 6 + Math.random() * 5).toFixed(2)}s`,
      `--atraso:${(Math.random() * (vitoria ? 3 : 6)).toFixed(2)}s`,
      `--vento:${Math.round((Math.random() - 0.5) * (vitoria ? 160 : 60))}px`,
      `--giro:${vitoria ? Math.round(360 + Math.random() * 540) : 90}deg`,
    ].join(";");
    html += `<i class="fim-particula" style="${estilo}"></i>`;
  }
  return html;
}

function numeros(r: ResumoPartida): string {
  const soma = (campo: "dano" | "cura" | "abates") => r.jogadores.reduce((t, j) => t + j[campo], 0);
  const itens: [string, string, number][] = [
    ["rodadas", "rodadas", r.rodadas], ["dano", "dano", soma("dano")],
    ["cura", "cura", soma("cura")], ["abates", "abates", soma("abates")],
  ];
  return itens.map(([classe, rotulo, valor], i) =>
    `<div class="fim-numero ${classe}" style="--i:${i}"><b data-contar="${valor}">0</b><small>${rotulo}</small></div>`).join("");
}

function mvp(r: ResumoPartida): string {
  const j = r.jogadores.find((x) => x.id === r.mvp);
  if (!j) return "";
  return `<div class="fim-mvp"><div class="fim-coroa" aria-hidden="true">♛</div><div>
      <small>MVP da partida</small><b>${esc(j.apelido)}</b>
      <span>${j.dano} de dano · ${j.cura} de cura · ${j.abates} abate${j.abates === 1 ? "" : "s"}</span></div></div>`;
}

/** PvPvE: o título é o SEU resultado (cada um extrai ou cai por conta própria). */
function titulo(r: ResumoPartida, eu: number, modo?: Modo): { texto: string; classe: string } {
  const meu = r.jogadores.find((j) => j.id === eu);
  if (modo === "PVPVE" && meu?.resultado === "EXTRAIU") return { texto: "Extraiu!", classe: "vitoria" };
  if (modo === "PVPVE" && meu?.resultado === "MORREU") return { texto: "Caiu", classe: "derrota" };
  if (todosSairam(r)) return { texto: "Encerrada", classe: "abandonada" };
  return { texto: TITULO[r.situacao] ?? r.situacao, classe: (r.situacao || "").toLowerCase() };
}

/** Bolinha na cor do grupo (PvPvE) ao lado do nome. */
const seloGrupo = (j: ResumoJogador) => (j.grupo ? `<i class="fim-grupo" style="--cor-grupo:${corGrupo(j.grupo)}" title="grupo ${j.grupo}"></i>` : "");

function tabela(r: ResumoPartida, eu: number, modo?: Modo): string {
  const danoTotal = Math.max(1, r.jogadores.reduce((t, j) => t + j.dano, 0));
  const temProgresso = r.jogadores.some((j) => j.xp || j.ouro);   // xp/ouro chegam nas próximas ondas
  const extra = (j: ResumoJogador) => temProgresso ? `<td class="col-opcional">${j.xp}</td><td class="col-opcional">${j.ouro}</td>` : "";
  const linhas = r.jogadores.map((j, i) => `
    <tr class="${j.id === eu ? "eu" : ""}" style="--i:${i}">
      <td>${seloGrupo(j)}<span class="nome">${esc(j.apelido)}</span>${j.id === r.mvp ? '<span class="coroa-mini" title="MVP">♛</span>' : ""}
        ${j.id === eu ? ' <small style="color:var(--apagado)">(você)</small>' : ""}</td>
      <td><span class="resultado ${j.resultado}">${ehExtracao(modo) && j.resultado === "EXTRAIU" ? "extraiu" : RESULTADO[j.resultado] ?? j.resultado}</span></td>
      <td>${j.dano}<span class="parte" title="parte do dano do grupo"><i style="--p:${Math.round((100 * j.dano) / danoTotal)}%"></i></span></td>
      <td>${j.cura}</td><td>${j.abates}</td>${extra(j)}
    </tr>`).join("");
  const cabExtra = temProgresso ? '<th class="col-opcional">XP</th><th class="col-opcional">Ouro</th>' : "";
  return `<table><thead><tr><th>Jogador</th><th>Situação</th><th>Dano</th><th>Cura</th><th>Abates</th>${cabExtra}</tr></thead>
    <tbody>${linhas}</tbody></table>`;
}

/** Números sobem de 0 até o valor (em degraus, no ritmo da arte em pixel). */
function contar(raiz: HTMLElement): void {
  const alvos = [...raiz.querySelectorAll<HTMLElement>("[data-contar]")];
  const reduzir = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const inicio = performance.now() + 650;
  const duracao = 900;
  const passo = (agora: number) => {
    const t = Math.min(1, Math.max(0, (agora - inicio) / duracao));
    const f = reduzir ? 1 : 1 - (1 - t) ** 3;
    for (const el of alvos) el.textContent = String(Math.round(Number(el.dataset.contar) * f));
    if (t < 1 && raiz.isConnected && !reduzir) requestAnimationFrame(passo);
  };
  requestAnimationFrame(passo);
}

export function mostrarFim(resumo: ResumoPartida, eu: number, aoVoltar: () => void, modo?: Modo): () => void {
  document.getElementById("fim")?.classList.add("oculta");          // painel antigo da v1, se existir
  document.getElementById("fim-partida")?.remove();
  const raiz = document.createElement("div");
  raiz.id = "fim-partida";
  const t = titulo(resumo, eu, modo);
  raiz.className = t.classe;
  raiz.setAttribute("role", "dialog");
  raiz.setAttribute("aria-modal", "true");
  raiz.setAttribute("aria-labelledby", "fim-partida-titulo");
  raiz.innerHTML = `<div class="fim-raios"></div>${particulas(t.classe === "vitoria" ? "VITORIA" : t.classe === "derrota" ? "DERROTA" : resumo.situacao)}
    <div class="fim-cartao">
      <div class="fim-estandarte"><h2 id="fim-partida-titulo">${esc(t.texto)}</h2></div>
      <p class="fim-sub">${esc(frase(resumo, modo))}${meuResultado(resumo, eu, modo) ? `<br><b>${esc(meuResultado(resumo, eu, modo))}</b>` : ""}</p>
      <div class="fim-numeros">${numeros(resumo)}</div>
      ${mvp(resumo)}
      ${resumo.jogadores.length ? tabela(resumo, eu, modo) : ""}
      <div class="fim-acoes"><button type="button">Voltar ao lobby</button></div>
      <div class="fim-dica">Enter ou Esc também voltam</div>
    </div>`;
  (document.getElementById("tela-jogo") ?? document.body).appendChild(raiz);
  if (resumo.situacao !== "ABANDONADA") som.tocar(t.classe === "vitoria" ? "vitoria" : "derrota");

  const fechar = () => {
    window.removeEventListener("keydown", tecla);
    raiz.remove();
  };
  const voltar = () => { fechar(); aoVoltar(); };
  const tecla = (ev: KeyboardEvent) => { if (ev.key === "Enter" || ev.key === "Escape") { ev.preventDefault(); voltar(); } };
  const botao = raiz.querySelector("button")!;
  botao.onclick = voltar;
  window.addEventListener("keydown", tecla);
  setTimeout(() => botao.focus({ preventScroll: true }), 1400);   // depois que o botão aparece
  contar(raiz);
  return fechar;
}
