"""Variações de horário do terreno, guardadas para fases novas (as regiões do jogo continuam como estão).

Cada variação escurece o terreno das 4 regiões dentro da paleta do pack: as cores claras descem degraus
numa rampa da própria paleta e as escuras ficam. O contraste do cenário cai e as unidades se destacam.
- crepúsculo: um degrau (só as cores com luminância ≥ 120), o jogo ainda colorido;
- noite: dois degraus (≥ 100), clima de masmorra escura.
O Deserto é feito à mão: na rampa quente, escurecer satura (creme → amarelo → ouro) e a rachadura
cai na cor do chão; lá a areia vai para o salmão. O anel da extração não muda (é sinal de jogo).

Saídas (fora do jogo; nada aqui vai para cliente/public):
- arte/variacoes/masmorra_<variação>.png — mesmo formato de assets/mundo/masmorra.png (linha = região;
  colunas piso, parede, escada, extração). Uma fase nova usa uma linha dessas como a linha de uma
  região nova em mundo.masmorra() (quadro = (regiao_id − 1) * 4 + coluna, como hoje).
- arte/prancha_variacoes_terreno.png — a mesma sala com personagens em cada região: hoje e as variações.
Uso: python variacoes_terreno.py   (reexecutável; verifica a paleta)
"""
from __future__ import annotations

import os

from PIL import Image, ImageDraw

from itens import ASSETS, C, PALETA
from mundo import Q, REGIOES, masmorra

AQUI = os.path.dirname(os.path.abspath(__file__))
DESTINO = os.path.join(AQUI, "variacoes")
FUNDO = (29, 27, 44, 255)

# próximo degrau mais escuro de cada cor, dentro da família (rampas da paleta do pack)
MAIS_ESCURO = {
    "branco": "menta", "menta": "gelo", "gelo": "aco_cl", "aco_cl": "aco", "aco": "cinza", "cinza": "cinza_esc",
    "lima": "verde", "verde_cl": "verde", "verde": "verde_esc", "verde_esc": "teal",
    "azul": "anil",
}
INTOCAVEIS = {"ciano", "azul_cl"}                      # anel da extração e água
# nome → (degraus, a partir da luminância, Deserto à mão: piso = chão, escada e extração; parede = o cubo)
VARIACOES = {
    "crepusculo": (1, 120, {
        "piso": {"creme": "salmao", "ouro": "coral", "laranja": "rosa", "branco": "creme", "amarelo": "creme",
                 "coral": "rosa"},
        "parede": {"amarelo": "ouro", "creme": "amarelo", "ouro": "laranja", "branco": "creme"}}),
    "noite": (2, 100, {
        "piso": {"creme": "salmao", "ouro": "rosa", "laranja": "ameixa", "branco": "salmao", "amarelo": "coral",
                 "coral": "ameixa"},
        "parede": {"amarelo": "laranja", "creme": "ouro", "ouro": "coral", "branco": "amarelo", "laranja": "coral"}}),
}
DESERTO = 3

# prancha: sala 7×7 com paredes nas bordas de trás e um trecho de labirinto, como no jogo
PAREDES = {(x, 0) for x in range(7)} | {(0, y) for y in range(7)} | {(3, 1), (3, 2), (5, 4), (6, 4)}
ELENCO = {  # região → (sprite, tile) dos personagens na cena
    1: (("guerreiro", (2, 4)), ("clerigo", (1, 5)), ("goblin", (4, 3)), ("cogumelo", (5, 2)), ("goblin_xama", (4, 5))),
    2: (("guerreiro", (2, 4)), ("clerigo", (1, 5)), ("slime", (4, 3)), ("aranha", (5, 2)), ("orc", (4, 5))),
    3: (("guerreiro", (2, 4)), ("clerigo", (1, 5)), ("escorpiao", (4, 3)), ("esqueleto", (5, 2)),
        ("esqueleto_arqueiro", (4, 5))),
    4: (("guerreiro", (2, 4)), ("clerigo", (1, 5)), ("yeti", (4, 3)), ("lobo", (5, 2)), ("javali", (4, 5))),
}


def luminancia(cor) -> float:
    r, g, b = cor[:3]
    return 0.299 * r + 0.587 * g + 0.114 * b


def mapa_automatico(degraus: int, a_partir: float) -> dict[str, str]:
    """Cada cor com luminância ≥ a_partir (as claras) desce `degraus` na rampa; as escuras ficam."""
    mapa = {}
    for nome, cor in C.items():
        if luminancia(cor) < a_partir or nome in INTOCAVEIS:
            continue
        novo = nome
        for _ in range(degraus):
            novo = MAIS_ESCURO.get(novo, novo)
        mapa[nome] = novo
    return mapa


def recolorir(img: Image.Image, mapa: dict[str, str]) -> Image.Image:
    img = img.copy()
    px = img.load()
    trocas = {C[a]: C[b] for a, b in mapa.items()}
    for y in range(img.height):
        for x in range(img.width):
            r, g, b, a = px[x, y]
            if a and (r, g, b) in trocas:
                px[x, y] = trocas[(r, g, b)] + (a,)
    return img


def folha(variacao: str, base: Image.Image | None = None) -> Image.Image:
    """masmorra.png na variação (mesmo formato: linha = região, colunas piso, parede, escada, extração)."""
    base = base if base is not None else masmorra()
    degraus, a_partir, deserto = VARIACOES[variacao]
    auto = mapa_automatico(degraus, a_partir)
    saida = base.copy()
    for regiao in range(1, 5):
        for coluna in range(4):
            tipo = "parede" if coluna == 1 else "piso"
            caixa = (coluna * Q, (regiao - 1) * Q, coluna * Q + Q, regiao * Q)
            mapa = deserto[tipo] if regiao == DESERTO else auto
            saida.paste(recolorir(base.crop(caixa), mapa), caixa[:2])
    return saida


def verificar(img: Image.Image) -> None:
    for r, g, b, a in img.getdata():
        if a:
            assert (r, g, b) in PALETA, (r, g, b)


def _cena(tiles: Image.Image, regiao: int) -> Image.Image:
    quadro = lambda c: tiles.crop((c * Q, (regiao - 1) * Q, c * Q + Q, regiao * Q))  # noqa: E731
    img = Image.new("RGBA", (7 * Q + 16, 6 * Q + 24), FUNDO)
    elenco = {t: s for s, t in ELENCO[regiao]}
    for x, y in sorted(((x, y) for x in range(7) for y in range(7)), key=lambda p: (p[0] + p[1], p[0])):
        ox, oy = (x - y) * 16 + 7 * 16 - 16 + 8, (x + y) * 8 + 40
        img.alpha_composite(quadro(1 if (x, y) in PAREDES else 3 if (x, y) == (6, 6) else 0), (ox, oy))
        if (x, y) in elenco:
            sprite = Image.open(os.path.join(ASSETS, "personagens", f"{elenco[(x, y)]}.png")).convert("RGBA")
            img.alpha_composite(sprite.crop((0, 0, 32, 32)), (ox, oy - 14))
    return img


def prancha(colunas: list[tuple[str, Image.Image]]) -> Image.Image:
    fator = 2
    w, h = (7 * Q + 16) * fator, (6 * Q + 24) * fator
    img = Image.new("RGBA", (len(colunas) * (w + 16) + 100, 4 * (h + 16) + 30), (20, 18, 30, 255))
    d = ImageDraw.Draw(img)
    for c, (nome, tiles) in enumerate(colunas):
        d.text((100 + c * (w + 16), 8), nome, fill=(240, 238, 248, 255))
        for r in range(4):
            if c == 0:
                d.text((8, 30 + r * (h + 16) + h // 2), REGIOES[r + 1]["nome"], fill=(240, 238, 248, 255))
            cena = _cena(tiles, r + 1).resize((w, h), Image.NEAREST)
            img.alpha_composite(cena, (100 + c * (w + 16), 30 + r * (h + 16)))
    return img


def main() -> None:
    os.makedirs(DESTINO, exist_ok=True)
    base = masmorra()
    colunas = [("hoje (no jogo)", base)]
    for nome in VARIACOES:
        tiles = folha(nome, base)
        verificar(tiles)
        tiles.save(os.path.join(DESTINO, f"masmorra_{nome}.png"))
        colunas.append((nome, tiles))
    prancha(colunas).save(os.path.join(AQUI, "prancha_variacoes_terreno.png"))
    print(f"ok: {len(VARIACOES)} variações em {DESTINO}")


if __name__ == "__main__":
    main()
