"""Prévia da Fase 2 (ícones de chão): como o loot aparece no chão hoje (o sprite da mochila encolhido
para 13 px, objetos.ts LADO_ICONE) e com um ícone 16×16 desenhado, mostrado em 1× inteiro. Seis itens
de amostra, com as cores dos originais. Só gera imagens de revisão; não mexe nos assets do jogo.

Uso: python revisao/previa_icones.py   (de projeto/jogo/arte)
"""
from __future__ import annotations

import math
import os
import sys

from PIL import Image, ImageDraw

AQUI = os.path.dirname(os.path.abspath(__file__))
ARTE = os.path.dirname(AQUI)
sys.path.insert(0, ARTE)
from itens import ASSETS, C  # noqa: E402
from mundo import Q, masmorra  # noqa: E402
from pixel import contornar  # noqa: E402

LADO_ICONE_HOJE = 13          # objetos.ts
ZOOM = 3                      # zoom inteiro do jogo no desktop a 125% (px do canvas por px da arte)


def mapa(linhas: list[str], cores: dict[str, str], dy: int = 0) -> Image.Image:
    img = Image.new("RGBA", (16, 16))
    for y, linha in enumerate(linhas):
        for x, ch in enumerate(linha):
            if ch != ".":
                img.putpixel((x, y + dy), C[cores[ch]] + (255,))
    return contornar(img)


def diagonal(pixels: dict[tuple[int, int], str]) -> Image.Image:
    img = Image.new("RGBA", (16, 16))
    for (x, y), nome in pixels.items():
        img.putpixel((x, y), C[nome] + (255,))
    return contornar(img)


def espada() -> Image.Image:
    """Lâmina na diagonal (ponta em cima à direita): fio claro em cima, aço embaixo; guarda cruzada."""
    p = {}
    for x in range(7, 15):                                   # lâmina: x + y = 15 (fio) e 16 (aço)
        p[(x, 15 - x)] = "branco" if x > 7 else "aco_cl"
        if 16 - x <= 14 and x < 14:
            p[(x, 16 - x)] = "aco"
    for x, y, cor in ((4, 9, "aco_cl"), (5, 10, "aco"), (6, 11, "cinza"), (3, 8, "aco_cl"), (7, 12, "cinza")):
        p[(x, y)] = cor                                      # guarda curta, perpendicular à lâmina
    for x, y, cor in ((4, 11, "coral"), (3, 12, "ameixa"), (4, 12, "rosa"), (3, 13, "rosa")):   # empunhadura
        p[(x, y)] = cor
    p[(2, 13)], p[(2, 14)], p[(1, 14)] = "aco_cl", "aco", "aco"                                # pomo
    return diagonal(p)


def lanca() -> Image.Image:
    """Haste fina na diagonal com a ponta de aço em folha e a flâmula vermelha na base da ponta."""
    p = {}
    for x in range(1, 11):                                   # haste: x + y = 15
        p[(x, 15 - x)] = "coral" if x % 3 else "ameixa"
    for x, y, cor in ((14, 1, "branco"), (13, 2, "aco_cl"), (12, 3, "aco_cl"), (11, 4, "aco"),   # ponta
                      (12, 2, "branco"), (13, 3, "aco"), (11, 3, "aco_cl"), (12, 4, "cinza"), (10, 4, "aco_cl"),
                      (11, 5, "cinza")):
        p[(x, y)] = cor
    for x, y, cor in ((9, 5, "carmim"), (8, 5, "salmao"), (9, 4, "salmao"), (10, 6, "carmim")):   # flâmula
        p[(x, y)] = cor
    return diagonal(p)


MARTELO = mapa([
    "................",
    "..dddddbedddddd.",
    "..gggggbjggggf..",
    "..gggggbegggggf.",
    "..fffffeeffffff.",
    ".......no.......",
    ".......op.......",
    ".......no.......",
    ".......op.......",
    ".......no.......",
    ".......op.......",
    ".......dg.......",
], {"d": "aco_cl", "g": "aco", "f": "cinza", "b": "amarelo", "e": "ouro", "j": "azul_cl",
    "n": "coral", "o": "rosa", "p": "ameixa"}, dy=1)

ESCUDO = mapa([
    "...bbbbbbbbbb...",
    "..bhcccefddddb..",
    "..bhcccefddddb..",
    "..bhcccefddddb..",
    "..bheeejkeeeeb..",
    "..bhfffjjffffb..",
    "..bhcccefddddb..",
    "..bhcccefddddb..",
    "..bhcccefddddb..",
    "...bcccefdddb...",
    "....bbbefbbb....",
], {"b": "aco", "h": "aco_cl", "c": "violeta", "d": "purpura", "e": "amarelo", "f": "ouro",
    "j": "pink", "k": "branco"}, dy=2)

POCAO = mapa([
    "......bbbb......",
    "......cccc......",
    "......efff......",
    ".....efffff.....",
    "....egggggggf...",
    "...ehhhhhhhhif..",
    "...ehhjhjhhhif..",
    "...ehjjjjjhhif..",
    "...ehhjjjhhhif..",
    "...ehhhjhhhiif..",
    "....ehhhhhiif...",
    ".....fiiiiif....",
], {"b": "coral", "c": "ameixa", "e": "branco", "f": "aco_cl", "g": "salmao", "h": "carmim",
    "i": "vinho", "j": "creme"}, dy=2)

COROA = mapa([
    "..c....cc....d..",
    "..ce..ceed..ed..",
    "..ceeceeeedeed..",
    "..ceeeeeeeeeed..",
    "..bbbbbbbbbbbb..",
    "..eegeejjeegee..",
    "..eeieelleeiee..",
    "..eeeeeeeeeeee..",
    "..dddddddddddd..",
], {"c": "amarelo", "e": "ouro", "d": "laranja", "b": "branco", "g": "verde_cl", "i": "verde_esc",
    "j": "carmim", "l": "vinho"}, dy=3)

AMOSTRA = (("espada", espada()), ("lanca", lanca()), ("martelo", MARTELO), ("escudo_torre", ESCUDO),
           ("pocao_vida", POCAO), ("coroa_goblin", COROA))


# ---------------------------------------------------------------- versão 2: com personalidade
# Silhueta exagerada, sombra com hue shift (brilho puxa para o quente, sombra para o frio: anil/roxo)
# e um detalhe que conta história por item. O contorno roxo continua o dos personagens.

def espada2() -> Image.Image:
    """Lâmina larga na diagonal com fio claro, guarda dourada de pontas curvas, cabo enrolado e gema."""
    p = {}
    for x in range(6, 13):                                   # lâmina: três faixas paralelas ao eixo
        p[(x, 14 - x)] = "branco" if x > 8 else "gelo"
    for x in range(6, 15):
        p[(x, 15 - x)] = "aco_cl"
    for x in range(7, 14):
        p[(x, 16 - x)] = "cinza" if x < 10 else "aco"
    p[(14, 1)] = "branco"                                    # ponta
    for (x, y), cor in {(3, 8): "amarelo", (4, 9): "amarelo", (5, 10): "ouro", (6, 11): "laranja", (7, 12): "laranja",
                        (3, 7): "creme", (8, 12): "coral"}.items():     # guarda com quilhões curvos
        p[(x, y)] = cor
    for (x, y), cor in {(4, 11): "coral", (3, 12): "ameixa", (4, 12): "ameixa", (3, 13): "coral"}.items():
        p[(x, y)] = cor                                      # cabo enrolado
    for (x, y), cor in {(1, 13): "salmao", (2, 13): "carmim", (1, 14): "carmim", (2, 14): "vinho"}.items():
        p[(x, y)] = cor                                      # pomo: gema vermelha
    return diagonal(p)


def lanca2() -> Image.Image:
    """Ponta larga em folha, haste com amarras e uma flâmula vermelha tremulando, rabo de andorinha."""
    p = {}
    for x in range(2, 9):                                    # haste
        p[(x, 15 - x)] = "ameixa" if x in (3, 6) else "coral"
    p[(1, 14)] = "aco_cl"                                    # ponteira
    folha = {(9, 6): "aco_cl", (10, 5): "aco_cl", (11, 4): "aco_cl", (12, 3): "aco_cl", (13, 2): "aco_cl",
             (14, 1): "branco", (9, 5): "gelo", (10, 4): "branco", (11, 3): "branco", (12, 2): "branco",
             (10, 3): "gelo", (10, 6): "aco", (11, 5): "aco", (12, 4): "aco", (13, 3): "cinza", (11, 6): "anil",
             (12, 5): "cinza"}
    p.update(folha)
    p[(8, 7)], p[(9, 7)] = "ouro", "laranja"                 # colar dourado
    flamula = {(9, 8): "salmao", (10, 8): "carmim", (11, 8): "carmim", (12, 9): "salmao", (10, 9): "carmim",
               (11, 9): "vinho", (13, 10): "carmim", (11, 10): "vinho", (12, 10): "vinho", (13, 11): "vinho"}
    p.update(flamula)
    return diagonal(p)


MARTELO2 = mapa([
    "................",
    "..dhdddbedddd...",
    ".ggrgggbjgggrgg.",
    ".ggggggejgggggf.",
    ".ffffffoeffffff.",
    "..kkkkkookkkkk..",
    ".......eo.......",
    ".......np.......",
    ".......pn.......",
    ".......np.......",
    ".......pn.......",
    "......dggf......",
], {"h": "branco", "d": "aco_cl", "g": "aco", "f": "cinza", "k": "anil", "r": "creme", "b": "amarelo",
    "e": "ouro", "o": "laranja", "j": "azul_cl", "n": "coral", "p": "ameixa"}, dy=1)

ESCUDO2 = mapa([
    "...effffffffo...",
    "..ewvvvvpppppo..",
    "..evvvvefppppo..",
    "..evvvejjfpppo..",
    "..evvejwjjfppo..",
    "..evvvfjjoppro..",
    "..evvvvfoppppo..",
    "..evvvvvpppppo..",
    "..evvvvvppprro..",
    "...evvvvpprro...",
    "....evvpprro....",
    "......effo......",
], {"e": "amarelo", "f": "ouro", "o": "laranja", "v": "violeta", "p": "purpura", "r": "roxo",
    "w": "branco", "j": "pink"}, dy=2)

POCAO2 = mapa([
    "......eooo......",
    "......nnnn......",
    "......wgcc......",
    "....wgggggcc....",
    "...wsssssssc....",
    "..wsrkrkrrrvvc..",
    "..wskkkkkrbrvc..",
    "..wrrkkkrrrvvc..",
    "..wbrrkrrrvvxc..",
    "..crrrrrrvvxxc..",
    "...cvvvvvxxxc...",
    "....cccccccc....",
], {"e": "ouro", "o": "laranja", "n": "coral", "w": "branco", "g": "gelo", "c": "aco_cl", "s": "salmao",
    "r": "carmim", "v": "vinho", "x": "roxo", "k": "creme", "b": "branco"}, dy=2)

COROA2 = mapa([
    ".......k........",
    "..k....ky...y...",
    "..ky..kyye..ye..",
    "..kyy.kyyeo.yeo.",
    "..kyyykyyyeeyeo.",
    "..wwwwwwwwwwwww.",
    "..ygheerreehgeo.",
    "..etheevveehteo.",
    "..eeeeeeeeeeeeo.",
    "..onononononono.",
], {"k": "creme", "y": "amarelo", "e": "ouro", "o": "laranja", "n": "coral", "w": "branco", "g": "verde_cl",
    "h": "verde", "t": "teal", "r": "carmim", "v": "vinho"}, dy=2)

AMOSTRA_V2 = (("espada", espada2()), ("lanca", lanca2()), ("martelo", MARTELO2), ("escudo_torre", ESCUDO2),
              ("pocao_vida", POCAO2), ("coroa_goblin", COROA2))


def encolher_como_hoje(img: Image.Image) -> Image.Image:
    """objetos.ts: escala 13 / maior lado, desenhada no zoom da câmera (vizinho mais próximo)."""
    e = LADO_ICONE_HOJE / max(img.size) * ZOOM
    xs = [math.floor(i * e + 0.5) for i in range(img.width + 1)]
    ys = [math.floor(i * e + 0.5) for i in range(img.height + 1)]
    out = Image.new("RGBA", (xs[-1], ys[-1]))
    for j in range(img.height):
        for i in range(img.width):
            if xs[i + 1] > xs[i] and ys[j + 1] > ys[j]:
                out.paste(img.getpixel((i, j)), (xs[i], ys[j], xs[i + 1], ys[j + 1]))
    return out


def main() -> None:
    piso = masmorra().crop((0, 0, Q, Q)).resize((Q * ZOOM, Q * ZOOM), Image.NEAREST)
    cel = Q * ZOOM + 24
    folha = Image.new("RGBA", (len(AMOSTRA) * cel + 130, 3 * cel + 40), (20, 18, 30, 255))
    d = ImageDraw.Draw(folha)
    rotulos = ("na mochila (1x)", "no chao hoje", "icone 16x16 v2")
    for i, (nome, icone) in enumerate(AMOSTRA_V2):
        x = 130 + i * cel
        d.text((x, 6), nome, fill=(240, 238, 248, 255))
        orig = Image.open(os.path.join(ASSETS, "itens", f"{nome}.png")).convert("RGBA")
        for linha, img in enumerate((orig, encolher_como_hoje(orig), icone.resize((16 * ZOOM, 16 * ZOOM), Image.NEAREST))):
            y = 24 + linha * cel
            if linha == 0:
                folha.alpha_composite(orig, (x + (Q * ZOOM - orig.width) // 2, y + (Q * ZOOM - orig.height) // 2))
                continue
            folha.alpha_composite(piso, (x, y))
            folha.alpha_composite(img, (x + (Q * ZOOM - img.width) // 2, y + Q * ZOOM // 2 - img.height + 6))
    for linha, rotulo in enumerate(rotulos):
        d.text((8, 24 + linha * cel + cel // 2 - 10), rotulo, fill=(240, 238, 248, 255))
    folha.save(os.path.join(AQUI, "fase2_icones_chao.png"))
    detalhe = Image.new("RGBA", (len(AMOSTRA) * 136 + 8, 2 * 136 + 8), (42, 39, 64, 255))
    for linha, conjunto in enumerate((AMOSTRA, AMOSTRA_V2)):         # em cima a v1, embaixo a v2
        for i, (_, icone) in enumerate(conjunto):
            detalhe.alpha_composite(icone.resize((128, 128), Image.NEAREST), (8 + i * 136, 8 + linha * 136))
    detalhe.save(os.path.join(AQUI, "fase2_icones_detalhe.png"))
    print("ok")


if __name__ == "__main__":
    main()
