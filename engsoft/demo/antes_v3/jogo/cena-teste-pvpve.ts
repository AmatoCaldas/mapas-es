/** CENA DE TESTE DO MAPA DO CHEFE (só em desenvolvimento, fora do build): o PvPvE inteiro com um
 *  "servidor" falso que segue o contrato (estado por jogador filtrado pela visão do grupo, grupos,
 *  maré, extrações abertas/fechadas, saco, fim individual) e roteiros para cada situação.
 *  Abra http://localhost:<vite>/src/jogo/cena-teste-pvpve.html */
import "../estilo.css";
import { definirCatalogo } from "../mochila/catalogo";
import { MockMochila, catalogoMock } from "../mochila/mock";
import type { AcaoInimigo, Item, Jogador, Pos, ResumoJogador } from "../tipos";
import { ligarSonsDaInterface } from "../ui/sons";
import { iniciarTeclado } from "../ui/teclado";
import { CLASSES } from "./cena-teste-mundo";
import { DRAGAO_ID, EU, MAPA_PVPVE, MEU_GRUPO, type MundoPvpve, estadoPvpve, mundoPvpve } from "./cena-teste-pvpve-mundo";
import { ClientePartida } from "./partida";

const TODAS_CLASSES = [...CLASSES,
  { id: 2, nome: "Guardião", descricao: "", passos: 3, categoria_bonus: "DEFESA" as const, bonus_efeito: 1, bonus_alcance: 0 },
  { id: 4, nome: "Batedor", descricao: "", passos: 4, categoria_bonus: "ATAQUE" as const, bonus_efeito: 0, bonus_alcance: 1 }];

definirCatalogo(catalogoMock());
const mochila = new MockMochila();
mochila.criar(18, "MOCHILA", 1, 5, 1);                       // Bênção (suporte com alcance 2): testa cura no rival
let mundo: MundoPvpve = mundoPvpve();
let versao = 0;
const cliente = new ClientePartida({ enviar: (m) => servidor(m as Record<string, unknown>), sair: () => location.reload() });
(window as unknown as Record<string, unknown>).__teste = { cliente, mundo: () => mundo, item: (id: number) => itemDaMochila(id) };

const mandar = (msg: object) => cliente.receber(msg);
const estado = () => mandar({ tipo: "estado", versao: ++versao, estado: estadoPvpve(mundo), mochila: mochila.mochila() });
const jog = (id: number): Jogador => mundo.jogadores.find((j) => j.id === id)!;
const eu = () => jog(EU);
const noTile = (p: Pos) => mundo.jogadores.find((j) => j.x === p[0] && j.y === p[1] && j.vida > 0 && j.resultado === "EM_JOGO");
const itemDaMochila = (id: number): Item | undefined => mochila.mochila().itens.find((i) => i.id === id);
const itemDaCarta = (carta: number): Item | undefined => mochila.mochila().itens.find((i) => i.carta_id === carta);

// ------------------------------------------------------------------ "servidor"
function servidor(m: Record<string, unknown>): void {
  setTimeout(() => {
    switch (m.acao) {
      case "mover": return mover([Number(m.x), Number(m.y)]);
      case "ping": return mandar({ tipo: "ping", jogador: EU, x: m.x, y: m.y, ping: m.tipo });
      case "lancar": return lancar(Number(m.item), [Number(m.x), Number(m.y)]);
      case "pronto": return virarRodada();
      case "extrair": return extrair(EU);
      case "abrir_bau": return abrirBau(Number(m.bau));
      default: return estado();
    }
  }, 60);
}

function caminho(de: Pos, para: Pos): Pos[] {
  const c: Pos[] = [];
  let [x, y] = de;
  while (x !== para[0]) { x += Math.sign(para[0] - x); c.push([x, y]); }
  while (y !== para[1]) { y += Math.sign(para[1] - y); c.push([x, y]); }
  return c;
}

function mover(destino: Pos): void {
  const j = eu();
  const passos = caminho([j.x, j.y], destino);
  j.x = destino[0]; j.y = destino[1]; j.passos = Math.max(0, j.passos - passos.length);
  const pegou = mundo.chao.filter((c) => c.x === j.x && c.y === j.y);
  mundo.chao = mundo.chao.filter((c) => !(c.x === j.x && c.y === j.y));
  mandar({ tipo: "movimento", jogador: EU, caminho: passos, coletas: pegou.map((c) => ({ item: { nome: c.nome, icone: c.icone } })) });
  estado();
}

/** Regras do PvP (o servidor real faz no fn_processar_jogada): ataque só em outro grupo, suporte só no seu. */
function lancar(itemId: number, alvo: Pos): void {
  const item = itemDaMochila(itemId);
  if (!item) return mandar({ tipo: "erro", mensagem: "RN21: item não está na sua mochila" });
  const j = noTile(alvo);
  const meu = j && j.grupo === MEU_GRUPO;
  if (j && item.categoria === "ATAQUE" && meu) return mandar({ tipo: "erro", mensagem: "RN41: não dá para atacar o próprio grupo" });
  if (j && item.categoria !== "ATAQUE" && !meu) return mandar({ tipo: "erro", mensagem: "RN42: defesa e cura só no próprio grupo" });
  const valor = item.categoria === "ATAQUE" ? Math.max(6, item.valor) : 12;
  mandar({ tipo: "jogada", jogador: EU, carta: item.nome, categoria: item.categoria, efeito: valor, alvo, situacao: "EM_ANDAMENTO", item_id: item.id });
  if (j && item.categoria === "ATAQUE") {
    j.vida = Math.max(0, j.vida - valor);
    if (j.vida === 0) derrubar(j);
  } else if (j) j.vida = Math.min(100, j.vida + valor);
  eu().acoes = Math.max(0, eu().acoes - 1);
  estado();
}

/** Quem cai: o loot em risco vira saco no tile (contrato: "Morte"). */
function derrubar(j: Jogador): void {
  j.vida = 0;
  j.resultado = "MORREU";
  mundo.chao.push(
    { id: 600 + j.id * 3, carta_id: 46, nome: "Cálice de Ouro", icone: "calice", raridade: "EPICO", x: j.x, y: j.y, quantidade: 1, saco: true },
    { id: 601 + j.id * 3, carta_id: 28, nome: "Virote", icone: "virote", raridade: "COMUM", x: j.x, y: j.y, quantidade: 5, saco: true },
  );
}

function virarRodada(): void {
  const acoes: AcaoInimigo[] = [];
  const ze = jog(21);
  if (ze.resultado === "EM_JOGO" && ze.vida > 0 && ze.x > 9) {        // o rival encosta, de olho no seu grupo
    acoes.push({ tipo: "mover", inimigo_id: null, caminho: [] });
    ze.x -= 1;
  }
  mandar({ tipo: "fase_inimigos", acoes, mortes: [], situacao: "EM_ANDAMENTO", rodada: mundo.rodada + 1 });
  avancar(1);
}

function avancar(rodadas: number): void {
  mundo.rodada = Math.min(mundo.rodadas_limite + 1, mundo.rodada + rodadas);
  for (const ex of mundo.extracoes) if (!ex.aberta && mundo.rodada >= Math.ceil(mundo.rodadas_limite / 2)) ex.aberta = true;
  for (const j of mundo.jogadores) Object.assign(j, { acoes: 2, passos: j.classe_id === 4 ? 4 : 3, pronto: false });
  if (mundo.rodada > mundo.rodadas_limite) {          // a maré fechou: quem não extraiu morre
    for (const j of mundo.jogadores) if (j.resultado === "EM_JOGO") derrubar(j);
  }
  estado();
}

function extrair(id: number): void {
  const j = jog(id);
  const ex = mundo.extracoes.find((x) => x.x === j.x && x.y === j.y);
  if (!ex?.aberta) return mandar({ tipo: "erro", mensagem: "RN25: extrair só de pé numa extração aberta" });
  j.resultado = "EXTRAIU";
  mandar({ tipo: "extraido", jogador: id, grupo: j.grupo, itens_garantidos: 4 });
  estado();
  if (id === EU) fimIndividual("EXTRAIU");
}

function abrirBau(id: number): void {
  const b = mundo.baus.find((x) => x.id === id)!;
  b.aberto = true;
  const itens = [{ carta_id: 43, nome: "Garra do Dragão", quantidade: 1, icone: "garra_dragao", raridade: "LENDARIO" as const }];
  mandar({ tipo: "bau_aberto", jogador: EU, bau: id, x: b.x, y: b.y, raridade: b.raridade, itens });
  mundo.chao.push({ id: 700 + id, carta_id: 43, nome: "Garra do Dragão", icone: "garra_dragao", raridade: "LENDARIO", x: b.x, y: b.y, quantidade: 1 });
  estado();
}

const linhaResumo = (j: Jogador, extra: Partial<ResumoJogador> = {}): ResumoJogador => ({
  id: j.id, apelido: j.apelido, grupo: j.grupo, dano: 20 + j.id, cura: j.classe_id === 3 ? 30 : 0, abates: j.id % 3,
  resultado: j.resultado ?? "EM_JOGO", xp: j.resultado === "EXTRAIU" ? 120 : 20, ouro: j.resultado === "EXTRAIU" ? 45 : 0,
  itens_garantidos: j.resultado === "EXTRAIU" ? 4 : 0, itens_perdidos: j.resultado === "MORREU" ? 3 : 0, ...extra,
});

/** Contrato: `fim` só para mim ao extrair/morrer (a partida segue). */
function fimIndividual(resultado: "EXTRAIU" | "MORREU"): void {
  mandar({ tipo: "fim", individual: true, jogador: EU, resultado, situacao: "EM_ANDAMENTO",
    resumo: { situacao: "EM_ANDAMENTO", rodadas: mundo.rodada, mvp: null, jogadores: [linhaResumo(eu())] } });
}

function fimDaPartida(): void {
  for (const j of mundo.jogadores) if (j.resultado === "EM_JOGO") j.resultado = j.grupo === 3 ? "MORREU" : "EXTRAIU";
  mandar({ tipo: "fim", situacao: "VITORIA", resumo: { situacao: "VITORIA", rodadas: mundo.rodada, mvp: 21,
    jogadores: mundo.jogadores.map((j) => linhaResumo(j)) } });
}

// ------------------------------------------------------------------ roteiros
const roteiros: [string, () => void][] = [
  ["Rival aparece perto (Bia)", () => { Object.assign(jog(22), { x: 8, y: 10 }); estado(); }],
  ["Mirar: Arco sobre Zé (válido)", () => simularArraste(23, [jog(21).x, jog(21).y])],
  ["Mirar: Espada sobre Ana (inválido)", () => simularArraste(3, [jog(2).x, jog(2).y])],
  ["Mirar: Bênção sobre Zé (inválido)", () => simularArraste(18, [jog(21).x, jog(21).y])],
  ["Soltar o arraste", () => simularArraste(null, null)],
  ["Atacar Zé com o arco (PvP)", () => lancar(itemDaCarta(23)!.id, [jog(21).x, jog(21).y])],
  ["Zé cai (vira saco)", () => { derrubar(jog(21)); estado(); }],
  ["Ana cai (saco do grupo)", () => { derrubar(jog(2)); estado(); }],
  ["Rui extrai", () => { Object.assign(jog(3), { x: 2, y: 2 }); extrair(3); }],
  ["Rival extrai (Lu)", () => { Object.assign(jog(31), { x: 29, y: 29 }); extrair(31); }],
  ["Terminar turno (rodada vira)", virarRodada],
  ["Maré: pular para a metade (abre saídas)", () => avancar(Math.ceil(mundo.rodadas_limite / 2) - mundo.rodada)],
  ["Maré: pular para faltar 5", () => avancar(mundo.rodadas_limite - 4 - mundo.rodada)],
  ["Maré: última rodada", () => avancar(mundo.rodadas_limite - mundo.rodada)],
  ["Ir para a saída aberta", () => { Object.assign(eu(), { x: 2, y: 2 }); estado(); }],
  ["Eu extraio", () => extrair(EU)],
  ["Eu caio (fim individual)", () => { derrubar(eu()); estado(); fimIndividual("MORREU"); }],
  ["Dragão: sopro", sopro],
  ["Timer: 7 s", () => mandar({ tipo: "timer", prazo_fase: new Date(Date.now() + 7000).toISOString(), segundos: 45, agora: new Date().toISOString() })],
  ["Fim da partida", fimDaPartida],
  ["Recomeçar", () => location.reload()],
];

function sopro(): void {
  const d = mundo.inimigos.find((i) => i.id === DRAGAO_ID)!;
  const tiles = d.telegrafia?.tiles ?? [];
  mandar({ tipo: "fase_inimigos", acoes: [
    { tipo: "executar", inimigo_id: DRAGAO_ID, ataque: "sopro", tiles, dano: 15, efeito: "QUEIMADURA", acertos: [] },
    { tipo: "telegrafar", inimigo_id: DRAGAO_ID, ataque: "sopro", tiles: [[17, 14], [18, 14], [18, 13], [19, 13], [19, 14], [19, 15]], dano: 15 },
  ], mortes: [], situacao: "EM_ANDAMENTO", rodada: mundo.rodada + 1 });
  d.telegrafia = { tiles: [[17, 14], [18, 14], [18, 13], [19, 13], [19, 14], [19, 15]], dano: 15, efeito: "QUEIMADURA", ataque: "sopro" };
  avancar(1);
}

/** Arraste de um item da barra sobre um tile (sem mouse): acende o alcance e o veredito do alvo. */
function simularArraste(carta: number | null, tile: Pos | null): void {
  const cena = cliente.cena!;
  const item = carta ? itemDaCarta(carta) ?? null : null;
  cena.mostrarAlcance(item);
  if (tile) cena.marcarHover(tile);
}

function painel(): void {
  const el = document.createElement("div");
  el.id = "painel-teste";
  el.innerHTML = `<b>Cena de teste · Mapa do Chefe</b><small>Você é do grupo azul. Arraste itens da barra sobre os jogadores.</small>`;
  for (const [rotulo, f] of roteiros) {
    const b = document.createElement("button");
    b.textContent = rotulo;
    b.onclick = f;
    el.appendChild(b);
  }
  document.body.appendChild(el);
}

iniciarTeclado();
ligarSonsDaInterface();
painel();
mandar({ tipo: "inicio", eu: EU, mapa: MAPA_PVPVE, classes: TODAS_CLASSES, modo: "PVPVE", regiao_id: 1 });
estado();
mandar({ tipo: "timer", prazo_fase: new Date(Date.now() + 45000).toISOString(), segundos: 45, agora: new Date().toISOString() });
