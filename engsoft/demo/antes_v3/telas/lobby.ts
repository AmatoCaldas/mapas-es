/** Lobby: escolha de modo, classe e região, tempo de turno, e as partidas abertas ao lado.
 *  Na Masmorra, cada região mostra quantos andares tem e o chefe que espera no fim. */
import { api, buscarProgresso, criarPartida, sessao, type ModoNovaPartida, type RegiaoNivel } from "../api";
import { som } from "../audio";
import { config, salvarConfig, TEMPOS_TURNO, type ModoLobby, type SegundosTurno } from "../config";
import "../estilos/lobby.css";
import { esc } from "../html";
import { criarSessaoPvpve, ehSessaoPvpve, entrarPvpve, linhaSessaoPvpve, resumoPvpve } from "../jogo/pvpve/lobby";
import { SEGUNDOS_MIN, SEGUNDOS_PADRAO } from "../jogo/pvpve/regras";
import type { Classe, PartidaAberta, Regiao } from "../tipos";
import { $, ligarImagens, retratoHTML, sessaoExpirada, topoHTML } from "../ui/componentes";
import { mensagemJogador } from "../ui/erros";
import { iconeHTML } from "../ui/icones";
import { jogadorTopoHTML, mostrarProgresso } from "../ui/jogador";
import { andaresTexto, chefeHTML, REGIOES_MASMORRA } from "../ui/regioes";
import { desenharMiniatura } from "../ui/miniatura";
import { definirAtalhos, grupoEscolha } from "../ui/teclado";
import { abrirTela } from "../ui/tela";

interface DadosLobby { partidas: PartidaAberta[]; classes: Classe[]; regioes: Regiao[]; partida_atual: number | null; }
type Modo = ModoNovaPartida | "PVPVE";
/** Região → nível mínimo, só das bloqueadas para o jogador (RN31). Sem /api/progresso, vazio: o banco ainda recusa. */
type Travas = Map<number, number>;
type PartidaComModo = PartidaAberta & { modo?: string };    // o campo chega com a masmorra (pacote M)

const ATUALIZAR_MS = 5000;
const MAX_JOGADORES: Record<string, number> = { MASMORRA: 8, CLASSICO: 4, PVPVE: 12 };
const MODOS: { id: Modo; nome: string; texto: string; mascote: string; tag?: string }[] = [
  { id: "MASMORRA", nome: "Masmorra", texto: "Desça andares, vença o chefe e extraia. Até 8.", mascote: "esqueleto", tag: "novo" },
  { id: "CLASSICO", nome: "Clássico", texto: "Até 4: mapa aberto, vence quando o último inimigo cai.", mascote: "goblin" },
  { id: "PVPVE", nome: "Mapa do Chefe", texto: "Até 4 grupos, um dragão, a maré e poucas saídas. PvP!", mascote: "orc", tag: "pvp" },
];
let relogio = 0;                        // um só relógio de atualização, mesmo abrindo o lobby de novo
const ROTULO_TEMPO = (s: SegundosTurno) => (s === 0 ? "sem limite" : `${s} s`);

function cartaoModo(m: (typeof MODOS)[number]): string {
  return `<button type="button" role="radio" class="cartao-opcao cartao-modo" data-valor="${m.id}" aria-checked="false">
    <span class="mascote" style="--sprite:url(/assets/personagens/${m.mascote}.png)" aria-hidden="true"></span>
    <span class="cartao-texto"><span class="nome-modo"><b>${esc(m.nome)}</b>${m.tag ? `<span class="tag">${esc(m.tag)}</span>` : ""}</span>
      <small>${esc(m.texto)}</small></span></button>`;
}

function cartaoClasse(c: Classe): string {
  return `<button type="button" role="radio" class="cartao-opcao cartao-classe" data-valor="${c.id}" aria-checked="false">
    ${retratoHTML(c.id, 48)}<b>${esc(c.nome)}</b><small>${esc(c.descricao)}</small>
    <span class="passos numero" title="passos por rodada">${c.passos} passos</span></button>`;
}

/** Andares e chefe da região (só aparece com o modo Masmorra escolhido). */
function masmorraHTML(regiaoId: number): string {
  const m = REGIOES_MASMORRA[regiaoId];
  if (!m) return "";
  return `<span class="regiao-masmorra" title="Chefe: ${esc(m.chefe)}"><b class="numero">${andaresTexto(m.andares)}</b>${chefeHTML(m.sprite, 64)}
    <span class="so-leitor">, chefe ${esc(m.chefe)}</span></span>`;
}

function cartaoRegiao(r: Regiao, travas: Travas): string {
  const nivel = travas.get(r.id);
  const trava = nivel === undefined ? "" : ` aria-disabled="true" title="${esc(r.nome)} exige nível ${nivel}"`;
  return `<button type="button" role="radio" class="cartao-opcao cartao-regiao regiao-${r.id}" data-valor="${r.id}" aria-checked="false"${trava}>
    ${nivel === undefined ? "" : `<span class="tag breve regiao-trava"><span aria-hidden="true">🔒</span> Exige nível ${nivel}</span>`}
    <span class="miniatura"><img src="/assets/ui/regiao_${r.id}.png" alt="" draggable="false"><canvas data-regiao="${r.id}"></canvas>${masmorraHTML(r.id)}</span>
    <b>${esc(r.nome)}</b><small>${esc(r.descricao)}</small></button>`;
}

function montar(raiz: HTMLElement, d: DadosLobby, travas: Travas): void {
  raiz.classList.add("tela-interna", "tela-lobby");
  raiz.innerHTML = `
  ${topoHTML("Expedição", jogadorTopoHTML())}
  <div class="lobby-grade">
    <div class="lobby-principal">
      <div class="continuar-slot"></div>
      <section aria-labelledby="t-modo"><h2 class="titulo-secao" id="t-modo"><span class="passo">I</span> Modo</h2>
        <div class="grade-modos" role="radiogroup" aria-labelledby="t-modo">${MODOS.map(cartaoModo).join("")}</div></section>
      <button type="button" class="sec lobby-atalho-abertas" hidden></button>
      <section aria-labelledby="t-classe"><h2 class="titulo-secao" id="t-classe"><span class="passo">II</span> Classe</h2>
        <div class="grade-classes" role="radiogroup" aria-labelledby="t-classe">${d.classes.map(cartaoClasse).join("")}</div></section>
      <section aria-labelledby="t-regiao"><h2 class="titulo-secao" id="t-regiao"><span class="passo">III</span> Região</h2>
        <div class="grade-regioes" role="radiogroup" aria-labelledby="t-regiao">${d.regioes.map((r) => cartaoRegiao(r, travas)).join("")}</div></section>
    </div>
    <aside class="moldura escura lobby-abertas" aria-labelledby="t-abertas">
      <h2 class="titulo-secao" id="t-abertas">Partidas abertas <span class="ao-vivo" title="atualiza sozinho"></span></h2>
      <ul class="lista-partidas" aria-live="polite"></ul>
    </aside>
  </div>
  <div class="moldura lobby-partir">
    <div class="tempo"><span class="rotulo-campo" id="t-tempo">Tempo de turno</span>
      <div class="segmentado" role="radiogroup" aria-labelledby="t-tempo">
        ${TEMPOS_TURNO.map((s) => `<button type="button" role="radio" class="pequeno" data-valor="${s}" aria-checked="false">${ROTULO_TEMPO(s)}</button>`).join("")}
      </div></div>
    <p class="resumo" aria-live="polite"></p>
    <p class="erro" role="alert"></p>
    <button type="button" class="grande btn-partir" data-som="carta">Partir em expedição</button>
  </div>`;
  ligarImagens(raiz);
  for (const c of raiz.querySelectorAll<HTMLCanvasElement>("canvas[data-regiao]")) void desenharMiniatura(c, Number(c.dataset.regiao));
}

/** Selo do modo no card da partida aberta (pendência da v2: o card não dizia o modo nem o timer). */
function seloModo(modo: string | undefined): string {
  const nome = MODOS.find((m) => m.id === modo)?.nome ?? "Clássico";
  return `<span class="tag selo-modo modo-${(modo ?? "CLASSICO").toLowerCase()}">${esc(nome)}</span>`;
}

/** Timer do turno, quando o servidor manda (`segundos_turno`; 0 = sem limite). */
function seloTimer(segundos: number | undefined): string {
  if (segundos === undefined || segundos === null) return "";
  return `<span class="tag breve selo-timer" title="Tempo de cada turno">${iconeHTML("relogio")}${segundos === 0 ? "sem limite" : `${segundos} s`}</span>`;
}

function linhaPartida(p: PartidaComModo, classe: number, travas: Travas): string {
  if (ehSessaoPvpve(p)) return linhaSessaoPvpve(p);         // PvPvE: grupos e vagas (jogo/pvpve/lobby.ts)
  const ocupada = p.classes_ocupadas.includes(classe);
  const nivel = travas.get(p.regiao_id);
  const masmorra = p.modo === "MASMORRA";
  const max = MAX_JOGADORES[masmorra ? "MASMORRA" : "CLASSICO"];
  const vagas = Array.from({ length: max }, (_, i) => `<i class="${i < p.jogadores ? "cheia" : ""}"></i>`).join("");
  return `<li class="partida regiao-${p.regiao_id}">
    <div><span class="cab"><b>${esc(p.regiao)}</b> <span class="numero apagado">#${p.id}</span></span>
      <span class="selos-partida">${seloModo(p.modo)}${seloTimer(p.segundos_turno)}</span>
      <small>de ${esc(p.criada_por)} · ${masmorra && (p as { andar?: number | null }).andar ? `andar ${(p as { andar?: number }).andar}` : `rodada ${p.rodada}`}</small>
      <span class="vagas" title="${p.jogadores} de ${max} jogadores"><span class="so-leitor">${p.jogadores} de ${max} jogadores</span>${vagas}</span></div>
    ${nivel !== undefined
      ? `<button type="button" class="pequeno" disabled title="${esc(p.regiao)} exige nível ${nivel} (RN31)">nível ${nivel}</button>`
      : `<button type="button" class="pequeno ${ocupada ? "" : "azul"}" data-entrar="${p.id}" ${ocupada ? "disabled" : ""}
      title="${ocupada ? "Sua classe já está nessa partida (RN17)" : "Entrar com a classe escolhida"}">${ocupada ? "classe ocupada" : "Entrar"}</button>`}</li>`;
}

export async function abrirLobby(aoJogar: (partida: number) => void, aoVoltar: () => void, aoSessaoExpirada: () => void): Promise<void> {
  const s = sessao();
  if (!s) { aoSessaoExpirada(); return; }
  let d: DadosLobby;
  // regiões por nível (RN31) chegam junto; se a rota falhar, nada fica travado aqui e o banco é quem recusa
  const progresso = buscarProgresso().catch(() => null);
  try { d = await api.lobby(); } catch (e) {
    if (sessaoExpirada(e)) { aoSessaoExpirada(); return; }
    abrirTela("tela-lobby", (r) => {
      r.classList.add("tela-interna", "tela-lobby");
      r.innerHTML = `${topoHTML("Expedição")}<div class="moldura aviso-servidor"><b>O servidor não respondeu.</b>
        <p class="apagado">${esc(mensagemJogador(e))} Tentando de novo em instantes…</p></div>`;
      $(r, ".js-voltar").onclick = aoVoltar;
    });
    definirAtalhos({ Escape: aoVoltar });
    setTimeout(() => { if (sessao() && !document.getElementById("tela-lobby")!.classList.contains("oculta")) void abrirLobby(aoJogar, aoVoltar, aoSessaoExpirada); }, 3000);
    return;
  }

  const travas = travasDeRegiao((await progresso)?.regioes);
  const raiz = abrirTela("tela-lobby", (r) => montar(r, d, travas));
  void mostrarProgresso(raiz);
  const erro = $(raiz, ".erro");
  // volta com o que o jogador escolheu da última vez (se ainda existir e estiver liberado)
  const salvo = config();
  let modo: Modo = MODOS.some((m) => m.id === salvo.modoLobby) ? salvo.modoLobby : "MASMORRA";
  let classe = d.classes.find((c) => c.id === salvo.classeLobby)?.id ?? d.classes[0]?.id ?? 1;
  let regiao = [salvo.regiaoLobby, ...d.regioes.map((r) => r.id)]
    .find((id) => id !== null && d.regioes.some((r) => r.id === id) && !travas.has(id)) ?? d.regioes[0]?.id ?? 1;
  let segundos: SegundosTurno = config().segundosTurno;
  const visivel = () => raiz.isConnected && !raiz.classList.contains("oculta");

  const partir = $<HTMLButtonElement>(raiz, ".btn-partir");
  const tentar = async (fazer: () => Promise<{ partida_id: number }>) => {
    if (partir.disabled) return;                      // clique duplo não cria duas partidas
    erro.textContent = "";
    partir.disabled = true;
    partir.textContent = "Preparando a expedição…";
    try { aoJogar((await fazer()).partida_id); } catch (e) {
      if (sessaoExpirada(e)) { aoSessaoExpirada(); return; }
      erro.textContent = mensagemJogador(e);
      som.tocar("erro");
    } finally {
      partir.disabled = false;
      partir.textContent = "Partir em expedição";
    }
  };

  const resumir = () => {
    const nomeRegiao = d.regioes.find((r) => r.id === regiao)?.nome ?? "";
    const nomeClasse = d.classes.find((c) => c.id === classe)?.nome ?? "";
    const m = REGIOES_MASMORRA[regiao];
    const fundo = modo === "MASMORRA" && m ? ` · ${andaresTexto(m.andares)} · chefe ${esc(m.chefe)}` : "";
    raiz.dataset.modo = modo;
    $(raiz, ".resumo").innerHTML = `<b>${esc(MODOS.find((x) => x.id === modo)!.nome)}</b> · ${esc(nomeRegiao)}${fundo} · ${esc(nomeClasse)} · turno ${ROTULO_TEMPO(segundos)}` +
      (modo === "MASMORRA" ? `<br><small class="apagado">Extraia nos portais para garantir o loot. Cair = perder o que achou nesta expedição.</small>` : "") +
      (modo === "PVPVE" ? resumoPvpve() : "");
  };

  const desenharPartidas = () => {
    const lista = $(raiz, ".lista-partidas");
    lista.innerHTML = d.partidas.length ? d.partidas.map((p) => linhaPartida(p, classe, travas)).join("")
      : `<li class="vazio">${retratoHTML(null, 48)}<span>Nenhuma expedição aberta.<br><b>Crie a sua</b> e chame o grupo.</span></li>`;
    const vazio = lista.querySelector(".vazio .retrato") as HTMLElement | null;
    if (vazio) vazio.style.setProperty("--sprite", "url(/assets/personagens/slime.png)");
    // em coluna (tablet/celular) as partidas abertas ficam lá embaixo: atalho logo depois do modo
    const atalho = $<HTMLButtonElement>(raiz, ".lobby-atalho-abertas");
    const n = d.partidas.length;
    atalho.hidden = n === 0;
    atalho.textContent = `${n} ${n === 1 ? "partida aberta" : "partidas abertas"} para entrar ↓`;
  };
  $<HTMLButtonElement>(raiz, ".lobby-atalho-abertas").onclick = () => {
    const alvo = $(raiz, ".lobby-abertas");
    alvo.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  };

  $(raiz, ".lista-partidas").addEventListener("click", (ev) => {
    const b = (ev.target as HTMLElement).closest<HTMLButtonElement>("[data-entrar]");
    if (b && !b.disabled) void tentar(() => api.entrar(Number(b.dataset.entrar), classe));
    const g = (ev.target as HTMLElement).closest<HTMLButtonElement>("[data-pvpve]");
    if (g && !g.disabled) {
      const grupo = g.dataset.grupo === "novo" ? "novo" : Number(g.dataset.grupo);
      void tentar(() => entrarPvpve(Number(g.dataset.pvpve), classe, grupo));
    }
  });

  // Mapa do Chefe: timer obrigatório (mín. 30 s) — "sem limite" volta para o padrão
  const timerObrigatorio = () => {
    if (modo !== "PVPVE" || segundos >= SEGUNDOS_MIN) return false;
    segundos = SEGUNDOS_PADRAO;
    escolherTempo(String(segundos));
    return true;
  };
  grupoEscolha($(raiz, ".grade-modos"), (v) => {
    modo = v as Modo;
    salvarConfig({ modoLobby: modo as ModoLobby });
    timerObrigatorio();
    resumir();
  })(modo);
  grupoEscolha($(raiz, ".grade-classes"), (v) => {
    classe = Number(v);
    salvarConfig({ classeLobby: classe });
    for (const r of raiz.querySelectorAll(".cartao-classe .retrato")) r.classList.toggle("andando", r.closest<HTMLElement>("[data-valor]")!.dataset.valor === v);
    desenharPartidas();
    resumir();
  })(String(classe));
  raiz.querySelector(`.cartao-classe[data-valor="${classe}"] .retrato`)?.classList.add("andando");
  grupoEscolha($(raiz, ".grade-regioes"), (v) => { regiao = Number(v); salvarConfig({ regiaoLobby: regiao }); resumir(); })(String(regiao));
  const escolherTempo = grupoEscolha($(raiz, ".segmentado"), (v) => {
    segundos = Number(v) as SegundosTurno;
    if (timerObrigatorio()) erro.textContent = "O Mapa do Chefe precisa de timer: no mínimo 30 s por turno.";
    else salvarConfig({ segundosTurno: segundos });
    resumir();
  });
  escolherTempo(String(segundos));
  timerObrigatorio();                       // voltou com o Mapa do Chefe escolhido e o tempo salvo era "sem limite"

  if (d.partida_atual) {
    const slot = $(raiz, ".continuar-slot");
    slot.innerHTML = `<div class="moldura pergaminho lobby-continuar"><span>Sua expedição ainda está em andamento.</span>
      <button type="button">Continuar</button></div>`;
    $<HTMLButtonElement>(slot, "button").onclick = () => aoJogar(d.partida_atual!);
  }
  partir.onclick = () => void tentar(() => modo === "PVPVE"
    ? criarSessaoPvpve({ regiao_id: regiao, classe_id: classe, segundos_turno: segundos })
    : criarPartida({ regiao_id: regiao, classe_id: classe, segundos_turno: segundos, modo }));
  $(raiz, ".js-voltar").onclick = aoVoltar;
  definirAtalhos({ Escape: aoVoltar });
  desenharPartidas();
  resumir();
  $<HTMLElement>(raiz, '.grade-modos [aria-checked="true"]').focus();

  // a lista de partidas abertas se atualiza sozinha enquanto a tela está à vista
  window.clearInterval(relogio);
  relogio = window.setInterval(async () => {
    if (!visivel()) { window.clearInterval(relogio); return; }
    try {
      const novo = await api.lobby();
      if (!visivel()) return;
      d = { ...d, partidas: novo.partidas };
      if (!raiz.querySelector(".lista-partidas")!.contains(document.activeElement)) desenharPartidas();
    } catch (e) {
      // sessão vencida (7 dias) ou servidor reiniciado sem segredo fixo: volta ao login em vez de insistir
      if (sessaoExpirada(e)) { window.clearInterval(relogio); if (visivel()) aoSessaoExpirada(); }
      /* outra falha é passageira: tenta no próximo ciclo */
    }
  }, ATUALIZAR_MS);
}

function travasDeRegiao(regioes: RegiaoNivel[] | undefined): Travas {
  return new Map((regioes ?? []).filter((r) => !r.liberada).map((r) => [r.id, r.nivel_minimo]));
}
