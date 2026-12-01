/** Configurações: áudio, jogo (velocidade das animações, menos movimento, tela cheia) e atalhos. */
import { som } from "../audio";
import { aoMudarConfig, config, salvarConfig, VELOCIDADES, type Config, type Velocidade } from "../config";
import "../estilos/config.css";
import { modoMiraSalvo, salvarModoMira, toquePrincipal, type ModoMira } from "../jogo/mira";
import { $, topoHTML } from "../ui/componentes";
import { alternarTelaCheia, definirAtalhos, grupoEscolha } from "../ui/teclado";
import { abrirTela } from "../ui/tela";

const ATALHOS: [string, string, string][] = [
  ["Menus", "↑ ↓ ← →", "navegar entre opções"],
  ["Menus", "Enter / Espaço", "escolher"],
  ["Menus", "Esc", "voltar"],
  ["Geral", "M", "ligar/desligar o som"],
  ["Geral", "F", "tela cheia"],
  ["Partida", "clique no tile", "andar (tiles iluminados)"],
  ["Partida", "arrastar item da barra", "usar no alvo: a retícula mostra o formato do golpe e o dano"],
  ["Partida", "clique na carta e no alvo", "mira no modo Tocar (veja Mira, acima)"],
  ["Partida", "arrastar o mapa", "mover a câmera"],
  ["Partida", "roda do mouse", "zoom"],
  ["Partida", "Tab / I", "abrir e fechar a mochila (organizar não gasta ação)"],
  ["Partida", "E", "descer, extrair ou abrir o baú (o botão que aparece no mapa)"],
  ["Pings", "Alt + clique / botão do meio", "abrir o menu de ping no tile"],
  ["Pings", "1 2 3 4", "vir aqui · atacar · perigo · loot (com o menu aberto)"],
  ["Pings", "Esc", "fechar o menu de ping"],
  ["Mochila", "R / clique direito", "girar o item (na mão ou no lugar)"],
  ["Mochila", "setas + Enter", "mover o cursor, pegar e soltar pelo teclado"],
  ["Mochila", "Del", "jogar fora (no Acampamento) ou largar no chão (na partida)"],
  ["Mochila", "duplo clique / C", "combinar 2 da mesma pilha (Erva Verde ×2 → Mistura Verde)"],
  ["Acampamento", "B", "guardar no baú o item sob o cursor"],
  ["Acampamento", "duplo clique / Enter", "mandar o item do baú para a mochila"],
  ["Acampamento", "arrastar até o bolso", "guardar no bolso seguro (item de 1 célula, não se perde)"],
];

/** Gestos do celular e do tablet (v3): o que substitui o mouse e o teclado. */
const GESTOS: [string, string, string][] = [
  ["Partida", "toque no tile", "andar"],
  ["Partida", "toque na carta → toque no alvo", "mirar e ver a prévia; Lançar confirma (ou toque de novo no alvo)"],
  ["Partida", "arrastar a carta para cima", "mirar arrastando: a mira fica acima do dedo"],
  ["Partida", "um dedo · pinça", "mover a câmera · zoom"],
  ["Partida", "toque longo no mapa", "ping e informações do tile"],
  ["Partida", "duplo toque", "centralizar no seu herói"],
  ["Mochila", "toque longo", "pegar a peça (Girar e Cancelar aparecem embaixo)"],
  ["Mochila", "toque simples", "ver a carta e as ações (girar, combinar, guardar, jogar fora)"],
];

/** Mira das cartas (jogo/mira.ts): automático = tocar no celular, arrastar no PC. */
const MODOS_MIRA: [ModoMira, string][] = [["auto", "Automático"], ["tocar", "Tocar"], ["arrastar", "Arrastar"]];

function tabela(linhas: [string, string, string][]): string {
  return `<table><tbody>${linhas.map(([grupo, tecla, acao], i) => `<tr>
    <th scope="row" class="apagado">${i === 0 || linhas[i - 1][0] !== grupo ? grupo : ""}</th>
    <td>${tecla.split(" / ").map((t) => `<kbd>${t}</kbd>`).join(" ou ")}</td><td>${acao}</td></tr>`).join("")}</tbody></table>`;
}

function deslizante(campo: keyof Config, rotulo: string): string {
  const v = Math.round((config()[campo] as number) * 100);
  return `<label class="linha-config"><span>${rotulo}</span>
    <input type="range" min="0" max="100" step="5" value="${v}" data-campo="${campo}" style="--cheio:${v}%" aria-valuetext="${v}%">
    <output class="numero">${v}%</output></label>`;
}

function interruptor(campo: keyof Config | "telaCheia", rotulo: string, marcado: boolean, dica = ""): string {
  return `<div class="linha-config"><span>${rotulo}${dica ? `<small class="apagado">${dica}</small>` : ""}</span>
    <label class="interruptor"><input type="checkbox" role="switch" data-campo="${campo}" ${marcado ? "checked" : ""}>
    <span class="so-leitor">${rotulo}</span></label></div>`;
}

function montar(raiz: HTMLElement): void {
  const c = config();
  raiz.classList.add("tela-interna", "tela-config");
  raiz.innerHTML = `${topoHTML("Configurações")}
  <div class="config-grade">
    <section class="moldura" aria-labelledby="t-audio"><h2 class="titulo-secao" id="t-audio">Áudio</h2>
      ${deslizante("volumeMusica", "Música")}
      ${deslizante("volumeEfeitos", "Efeitos")}
      ${interruptor("mudo", "Silenciar tudo", c.mudo, "atalho M")}
      <div class="testar-sons"><span class="apagado">Testar:</span>
        ${["golpe", "cura", "escudo", "moeda", "bau", "nivel"].map((n) => `<button type="button" class="sec pequeno" data-som="${n}">${n === "bau" ? "baú" : n === "nivel" ? "nível" : n}</button>`).join("")}
      </div>
    </section>
    <section class="moldura" aria-labelledby="t-jogo"><h2 class="titulo-secao" id="t-jogo">Jogo</h2>
      <div class="linha-config"><span id="t-vel">Velocidade das animações<small class="apagado">movimentos e golpes na partida</small></span>
        <div class="segmentado" role="radiogroup" aria-labelledby="t-vel">
          ${VELOCIDADES.map((v) => `<button type="button" role="radio" class="pequeno" data-valor="${v}" aria-checked="${v === c.velocidade}">${String(v).replace(".", ",")}×</button>`).join("")}
        </div></div>
      <div class="linha-config linha-mira"><span id="t-mira">Mira das cartas<small class="apagado js-mira-dica"></small></span>
        <div class="segmentado js-mira" role="radiogroup" aria-labelledby="t-mira">
          ${MODOS_MIRA.map(([v, r]) => `<button type="button" role="radio" class="pequeno" data-valor="${v}" aria-checked="${v === modoMiraSalvo()}">${r}</button>`).join("")}
        </div></div>
      ${interruptor("reduzirMovimento", "Menos movimento", c.reduzirMovimento, "para o fundo animado e as transições")}
      ${interruptor("telaCheia", "Tela cheia", !!document.fullscreenElement, "atalho F")}
    </section>
    <section class="moldura config-atalhos" aria-labelledby="t-atalhos"><h2 class="titulo-secao" id="t-atalhos">Atalhos e gestos</h2>
      <div class="config-gestos"><h3>No toque (celular e tablet)</h3>${tabela(GESTOS)}</div>
      <details class="config-teclas" ${toquePrincipal() ? "" : "open"}><summary><h3>Mouse e teclado</h3></summary>${tabela(ATALHOS)}</details>
    </section>
  </div>`;
}

let ouvindo = false;

/** F e M funcionam em qualquer tela: os interruptores acompanham (um ouvinte só, para sempre). */
function ouvirMudancasExternas(): void {
  if (ouvindo) return;
  ouvindo = true;
  const marcar = (campo: string, sim: boolean) => {
    const el = document.querySelector<HTMLInputElement>(`#tela-config [data-campo="${campo}"]`);
    if (el) el.checked = sim;
  };
  document.addEventListener("fullscreenchange", () => marcar("telaCheia", !!document.fullscreenElement));
  aoMudarConfig((c) => marcar("mudo", c.mudo));
}

export function abrirConfig(aoVoltar: () => void): void {
  const raiz = abrirTela("tela-config", montar);
  $(raiz, ".js-voltar").onclick = aoVoltar;
  definirAtalhos({ Escape: aoVoltar });

  for (const r of raiz.querySelectorAll<HTMLInputElement>('input[type="range"]')) {
    r.addEventListener("input", () => {
      const v = Number(r.value);
      r.style.setProperty("--cheio", `${v}%`);
      r.setAttribute("aria-valuetext", `${v}%`);
      r.nextElementSibling!.textContent = `${v}%`;
      salvarConfig({ [r.dataset.campo!]: v / 100 } as Partial<Config>);
    });
    r.addEventListener("change", () => som.tocar(r.dataset.campo === "volumeEfeitos" ? "moeda" : "clique"));
  }
  for (const ch of raiz.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')) {
    ch.addEventListener("change", () => {
      if (ch.dataset.campo === "telaCheia") alternarTelaCheia();
      else salvarConfig({ [ch.dataset.campo!]: ch.checked } as Partial<Config>);
      document.body.classList.toggle("sem-movimento", config().reduzirMovimento);
      som.tocar("clique");
    });
  }
  ouvirMudancasExternas();
  grupoEscolha($(raiz, ".segmentado"), (v) => salvarConfig({ velocidade: Number(v) as Velocidade }));
  const dicaMira = $(raiz, ".js-mira-dica");
  const explicarMira = (m: ModoMira) => {
    dicaMira.textContent = {
      auto: toquePrincipal() ? "agora: tocar (tela de toque)" : "agora: arrastar (mouse)",
      tocar: "toque a carta, depois o alvo; Lançar confirma",
      arrastar: "puxe a carta da barra até o alvo",
    }[m];
  };
  grupoEscolha($(raiz, ".js-mira"), (v) => { salvarModoMira(v as ModoMira); explicarMira(v as ModoMira); })(modoMiraSalvo());
  explicarMira(modoMiraSalvo());
  $<HTMLButtonElement>(raiz, ".js-voltar").focus();
}
