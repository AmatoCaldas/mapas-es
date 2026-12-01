/** Login e cadastro: um cartão com duas abas sobre o fundo animado. */
import { api, guardarSessao } from "../api";
import type { Sessao } from "../tipos";
import { som } from "../audio";
import "../estilos/menu.css";
import { $, ligarImagens, logoHTML } from "../ui/componentes";
import { mensagemJogador } from "../ui/erros";
import { definirAtalhos, grupoEscolha } from "../ui/teclado";
import { abrirTela } from "../ui/tela";

const CONTAS_TESTE = ["davi", "eva", "jogador009", "jogador010"];

function montar(raiz: HTMLElement): void {
  raiz.classList.add("tela-login");
  raiz.innerHTML = `
  <div class="login-palco">
    ${logoHTML("logo-login")}
    <p class="lema">itens, coordenadas e uma mochila que nunca tem espaço suficiente</p>
    <div class="moldura login-cartao">
      <div class="abas" role="radiogroup" aria-label="Entrar ou criar conta">
        <button type="button" role="radio" data-valor="entrar" aria-checked="true">Entrar</button>
        <button type="button" role="radio" data-valor="criar" aria-checked="false">Criar conta</button>
      </div>
      <form class="form-login" data-aba="entrar" novalidate>
        <label class="campo">E-mail<input name="email" type="email" autocomplete="username" maxlength="120" required></label>
        <label class="campo">Senha<input name="senha" type="password" autocomplete="current-password" maxlength="72" required></label>
        <button class="grande">Entrar na aventura</button>
      </form>
      <form class="form-cadastro oculta" data-aba="criar" novalidate>
        <label class="campo">Apelido <small class="apagado">3 a 20 letras, números, _ . -</small>
          <input name="apelido" minlength="3" maxlength="20" pattern="[A-Za-z0-9_.\\-À-ÿ]{3,20}" autocomplete="nickname" required></label>
        <label class="campo">E-mail<input name="email" type="email" autocomplete="email" maxlength="120" required></label>
        <label class="campo">Senha <small class="apagado">8 caracteres ou mais</small>
          <input name="senha" type="password" minlength="8" maxlength="72" autocomplete="new-password" required></label>
        <button class="grande">Criar conta e pegar o kit</button>
      </form>
      <p class="erro" role="alert"></p>
      <div class="demo"></div>
    </div>
  </div>`;
  ligarImagens(raiz);
}

export function abrirLogin(aoEntrar: () => void): void {
  const raiz = abrirTela("tela-login", montar);
  const erro = $(raiz, ".erro");
  const formEntrar = $<HTMLFormElement>(raiz, ".form-login");
  const formCriar = $<HTMLFormElement>(raiz, ".form-cadastro");
  definirAtalhos({});

  grupoEscolha($(raiz, ".abas"), (aba) => {
    formEntrar.classList.toggle("oculta", aba !== "entrar");
    formCriar.classList.toggle("oculta", aba !== "criar");
    erro.textContent = "";
    (aba === "entrar" ? formEntrar : formCriar).querySelector("input")!.focus();
  });

  const tentar = async (form: HTMLFormElement | null, fazer: () => Promise<Sessao>) => {
    erro.textContent = "";
    const botoes = raiz.querySelectorAll<HTMLButtonElement>("form button, .demo button");
    botoes.forEach((b) => (b.disabled = true));
    const principal = form?.querySelector<HTMLButtonElement>("button");
    const rotulo = principal?.textContent ?? "";
    if (principal) principal.textContent = form === formCriar ? "Criando a conta…" : "Entrando…";
    raiz.querySelector(".login-cartao")!.setAttribute("aria-busy", "true");
    try {
      guardarSessao(await fazer());
      som.tocar("moeda");
      aoEntrar();
    } catch (e) {
      erro.textContent = mensagemJogador(e);
      som.tocar("erro");
      form?.querySelector<HTMLInputElement>("input")?.focus();
    } finally {
      botoes.forEach((b) => (b.disabled = false));
      if (principal) principal.textContent = rotulo;
      raiz.querySelector(".login-cartao")?.removeAttribute("aria-busy");
    }
  };

  const validar = (form: HTMLFormElement): FormData | null => {
    const invalido = form.querySelector<HTMLInputElement>("input:invalid");
    if (!invalido) return new FormData(form);
    erro.textContent = invalido.validationMessage;
    invalido.focus();
    som.tocar("erro");
    return null;
  };

  formEntrar.onsubmit = (ev) => {
    ev.preventDefault();
    const f = validar(formEntrar);
    if (f) void tentar(formEntrar, () => api.login(String(f.get("email")), String(f.get("senha"))));
  };
  formCriar.onsubmit = (ev) => {
    ev.preventDefault();
    const f = validar(formCriar);
    if (f) void tentar(formCriar, () => api.cadastro(String(f.get("apelido")), String(f.get("email")), String(f.get("senha"))));
  };

  // contas da carga de dados têm senha conhecida: os atalhos só existem no modo de desenvolvimento
  if (import.meta.env.DEV) {
    const demo = $(raiz, ".demo");
    demo.innerHTML = `<span>contas de teste <small>(senha <code>mapas2026</code>)</small></span>` +
      CONTAS_TESTE.map((a) => `<button type="button" class="sec pequeno" data-email="${a}@mapas.dev">${a}</button>`).join("");
    for (const b of demo.querySelectorAll<HTMLButtonElement>("button")) {
      b.onclick = () => void tentar(null, () => api.login(b.dataset.email!, "mapas2026"));
    }
  }
  formEntrar.querySelector("input")!.focus();
}
