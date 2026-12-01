/** O jogador no topo das telas (retrato, apelido, nível, XP e ouro) — o mesmo bloco no menu,
 *  no Acampamento e no lobby. Os números chegam depois (GET /api/progresso) e o bloco some se não vierem. */
import { sessao } from "../api";
import { esc } from "../html";
import { retratoHTML } from "./componentes";
import { iconeHTML } from "./icones";
import { buscarProgresso, fracaoXp, type Progresso } from "./progresso";

const CHAVE_CLASSE = "mapas.classe-retrato";

/** Classe do retrato (a favorita do perfil): guardada na aba para as outras telas não perguntarem de novo. */
export function classeDoRetrato(): number {
  return Number(sessionStorage.getItem(CHAVE_CLASSE)) || 1;
}
export function lembrarClasse(id: number | null | undefined): void {
  if (id) sessionStorage.setItem(CHAVE_CLASSE, String(id));
}

const fmt = (n: number) => n.toLocaleString("pt-BR");

/** Bloco de progresso (escondido até os números chegarem). `compacto` = versão do topo das telas internas. */
export function progressoHTML(compacto = false): string {
  return `<div class="progresso ${compacto ? "compacto" : ""}" data-progresso hidden>
    <span class="selo-nivel-mini numero" title="Nível"><span class="so-leitor">Nível </span><b class="js-nivel"></b></span>
    <span class="progresso-xp">
      <span class="barra-px barra-xp" role="progressbar" aria-label="Experiência até o próximo nível" aria-valuemin="0" aria-valuemax="100">
        <span style="width:0%"></span></span>
      ${compacto ? "" : `<small class="apagado numero js-xp-texto"></small>`}
    </span>
    <span class="ouro numero" title="Ouro">${iconeHTML("ouro", 16)}<b class="js-ouro"></b><span class="so-leitor"> de ouro</span></span>
  </div>`;
}

/** Chip do topo das telas internas: retrato, apelido e o progresso compacto. */
export function jogadorTopoHTML(): string {
  const apelido = sessao()?.jogador.apelido ?? "";
  return `<div class="chip jogador-topo" aria-label="Seu aventureiro">${retratoHTML(classeDoRetrato(), 32)}
    <b class="apelido">${esc(apelido)}</b>${progressoHTML(true)}</div>`;
}

function preencher(bloco: HTMLElement, p: Progresso): void {
  const pct = Math.round(fracaoXp(p) * 100);
  bloco.querySelector(".js-nivel")!.textContent = String(p.nivel);
  const barra = bloco.querySelector<HTMLElement>(".barra-xp")!;
  barra.setAttribute("aria-valuenow", String(pct));
  barra.title = `${fmt(p.xp_nivel)} / ${fmt(p.xp_proximo)} XP`;
  (barra.firstElementChild as HTMLElement).style.width = `${pct}%`;
  const texto = bloco.querySelector(".js-xp-texto");
  if (texto) texto.textContent = `${fmt(p.xp_nivel)} / ${fmt(p.xp_proximo)} XP`;
  bloco.querySelector(".js-ouro")!.textContent = fmt(p.ouro);
  bloco.hidden = false;
}

/** Preenche todos os blocos [data-progresso] dentro de `raiz`; sem progresso, eles continuam escondidos. */
export async function mostrarProgresso(raiz: ParentNode, novo = false): Promise<Progresso | null> {
  const p = await buscarProgresso(novo);
  for (const bloco of raiz.querySelectorAll<HTMLElement>("[data-progresso]")) {
    if (p) preencher(bloco, p);
    else bloco.hidden = true;
  }
  return p;
}
