import "../estilos/mochila.css";
import { abrirAcampamento } from "../telas/acampamento";
import type { Estado, ItemChao, Mochila } from "../tipos";
import { abrirTela } from "../ui/tela";
import { definirCatalogo } from "./catalogo";
import { catalogoMock, motorMock, servidorPartidaMock } from "./mock";
import { MochilaPartida } from "./partida";
import { escolherQuantidade } from "./quantidade";
import { avisar } from "./visual";

/** Bancada de testes da mochila (só dev, com o mock): Acampamento e o HUD/organizar da partida
 *  sem servidor nem Phaser. Abra /src/mochila/demo.html?mock no Vite. */

if (!new URLSearchParams(location.search).has("mock")) history.replaceState(null, "", `${location.pathname}?mock`);
definirCatalogo(catalogoMock());

const EU = 1;
const POS = { x: 5, y: 5 };

function navegacao(): void {
  const nav = document.createElement("nav");
  nav.className = "demo-nav";
  nav.innerHTML = `<b>MOCK</b>`;
  for (const [rotulo, abrir] of [["Acampamento", irAcampamento], ["Partida", irPartida], ["Quantidade", testarQuantidade]] as const) {
    const b = document.createElement("button");
    b.textContent = rotulo;
    b.onclick = abrir;
    nav.appendChild(b);
  }
  const estilo = document.createElement("style");
  estilo.textContent = `.demo-nav { position: fixed; top: 8px; left: 8px; z-index: 30; display: flex; gap: 6px; align-items: center;
    color: var(--perigo); } .demo-nav button { padding: 4px 10px; font-size: 12px; }
    @media (max-width: 720px) { .demo-nav { top: auto; bottom: 6px; left: 6px; opacity: .85; }
      .demo-acoes { flex-direction: row !important; flex-wrap: wrap; right: 8px; } .demo-mapa { top: 60%; } }
    #demo-jogo { display: block; background: repeating-conic-gradient(from 45deg, var(--fundo) 0 25%, var(--painel) 0 50%) 0 0 / 48px 24px; }
    .demo-mapa { position: absolute; left: 50%; top: 42%; transform: translate(-50%, -50%); color: var(--apagado); text-align: center; font-size: 14px; }
    .demo-mapa .alvo-mapa { width: 220px; height: 120px; margin: 12px auto; border: 3px dashed var(--borda); border-radius: 50%;
      display: grid; place-items: center; }
    .demo-acoes { position: absolute; top: 56px; left: 8px; display: flex; flex-direction: column; gap: 6px; }
    .demo-acoes button { font-size: 12px; padding: 5px 10px; }
    .demo-barra { position: absolute; bottom: 10px; left: 50%; transform: translateX(-50%); display: flex; gap: 8px; }`;
  document.head.appendChild(estilo);
  document.body.appendChild(nav);
}

function irAcampamento(): void { abrirAcampamento(irPartida); }

/** Componente de quantidade (onda 2: "passar" e vender) com a pilha de flechas da mochila. */
async function testarQuantidade(): Promise<void> {
  const flechas = motorMock().mochila().itens.find((i) => i.carta_id === 24);
  const n = await escolherQuantidade({
    titulo: "Passar flechas", texto: "Quantas vão para a mochila do Davi?", maximo: flechas?.quantidade ?? 12,
    inicial: 1, item: flechas, rotuloOk: "Passar", descrever: (q) => `Fica com ${(flechas?.quantidade ?? 12) - q}`,
  });
  avisar(document.querySelector<HTMLElement>(".tela:not(.oculta)") ?? document.body, n === null ? "Cancelou" : `Escolheu ${n}`, "info");
}

let partida: MochilaPartida | null = null;

function irPartida(): void {
  const motor = motorMock();
  const tela = abrirTela("demo-jogo", (raiz) => {
    raiz.innerHTML = `<div class="demo-mapa">Mapa de mentira<div class="alvo-mapa">solte um item aqui (lançar)</div>
      Tab ou I abre a mochila</div><div class="demo-acoes"></div><div class="demo-barra"></div>`;
  });
  const estado = (chao: ItemChao[]): Estado => ({
    id: 1, regiao_id: 1, regiao: "Floresta", situacao: "EM_ANDAMENTO", rodada: 1, fase: "JOGADORES", inimigos: [], loots: [],
    jogadores: [{ id: EU, apelido: "eu", classe_id: 1, classe: "Guerreiro", ...POS, vida: 100, escudo: 0, acoes: 2, passos: 3, pronto: false }],
    chao: chao.map((c) => ({ ...c, ...POS })),
  });
  const responder = (msg: Record<string, unknown>) => {
    if (msg.tipo === "estado") partida!.atualizar(estado(msg.chao as ItemChao[]), EU, msg.mochila as Mochila, undefined, true);
    else if (msg.tipo === "erro") { if (!partida!.erro(String(msg.mensagem))) avisar(tela, `O banco recusou: ${String(msg.mensagem)}`); }
    else if (msg.tipo === "mochila_cheia") partida!.mochilaCheia({ ...(msg.item as ItemChao), ...POS });
  };
  const servidor = servidorPartidaMock(responder);
  partida = new MochilaPartida(tela.querySelector<HTMLElement>(".demo-barra")!, tela, {
    enviar: (m) => servidor(m as Record<string, unknown>),
    arrastando: () => undefined,
    soltarNoMapa: (item, cx, cy) => {
      const alvo = tela.querySelector(".alvo-mapa")!.getBoundingClientRect();
      if (cx < alvo.left || cx > alvo.right || cy < alvo.top || cy > alvo.bottom) return;
      servidor({ acao: "lancar", item: item.id, x: 6, y: 5 });
      avisar(tela, `Usou ${item.nome}`, "info");
    },
  });
  const acoes = tela.querySelector<HTMLElement>(".demo-acoes")!;
  const botao = (rotulo: string, f: () => void) => {
    const b = document.createElement("button");
    b.textContent = rotulo;
    b.onclick = f;
    acoes.appendChild(b);
  };
  const pisar = (carta: number, qtd = 1) => { const it = motor.criar(carta, "CHAO", qtd, null, null, 0, true); servidor({ acao: "pegar", item: it.id }); };
  botao("Pisar: Coroa (U)", () => pisar(47));
  botao("Pisar: Lâmina do Rei (T de 5)", () => pisar(34));
  botao("Pisar: Escudo Torre (2×3)", () => pisar(33));
  botao("Pisar: Tapeçaria (I de 4)", () => pisar(74));
  botao("Pisar: Erva Vermelha", () => pisar(36));
  botao("Pisar: Flechas ×5", () => pisar(24, 5));
  botao("Encher a mochila (rubis)", () => { motor.encher(45); servidor({ acao: "sincronizar" }); });
  botao("Largar algo no chão", () => {
    const it = motor.mochila().itens[0];
    if (it) servidor({ acao: "descartar", item: it.id });
  });
  servidor({ acao: "sincronizar" });
}

navegacao();
irAcampamento();
