"""Ícones de chão (16×16) de todos os itens: como o loot aparece no mapa.

No chão o item era o sprite da mochila encolhido para 13 px (escala quebrada: a lança de 64 px perdia
metade das linhas). Agora cada item tem um ícone 16×16 mostrado em 1× inteiro:
- os itens que já são 16×16 na mochila usam o próprio sprite;
- os maiores ganham um ícone desenhado (fase 2 da revisão de arte, estilo "v2"): silhueta exagerada,
  sombra com hue shift (o brilho puxa para o quente, a sombra para o frio: anil/roxo), um detalhe que
  conta a história do item e o contorno roxo dos personagens (pixel.contornar).
Armas longas vão na diagonal (ponta em cima à direita), o resto de frente.

Saídas: cliente/public/assets/itens_chao/<item>.png e arte/prancha_itens_chao.png.
Uso: python itens_chao.py   (reexecutável; verifica tamanho, paleta e que todo item tem ícone)
"""
from __future__ import annotations

import glob
import os

from PIL import Image, ImageDraw

from itens import ASSETS, C, PALETA
from pixel import ampliar, contornar

AQUI = os.path.dirname(os.path.abspath(__file__))
ORIGEM = os.path.join(ASSETS, "itens")
DESTINO = os.path.join(ASSETS, "itens_chao")
LADO = 16


def mapa(linhas: list[str], cores: dict[str, str], dy: int = 0) -> Image.Image:
    """Preenchimento por letras (cada letra = um nome da paleta) e o contorno roxo por fora."""
    img = Image.new("RGBA", (LADO, LADO))
    for y, linha in enumerate(linhas):
        assert len(linha) == LADO, (linha, len(linha))
        for x, ch in enumerate(linha):
            if ch != ".":
                img.putpixel((x, y + dy), C[cores[ch]] + (255,))
    return contornar(img)


def pontos(pixels: dict[tuple[int, int], str]) -> Image.Image:
    """Preenchimento por coordenada (armas na diagonal) e o contorno roxo por fora."""
    img = Image.new("RGBA", (LADO, LADO))
    for (x, y), nome in pixels.items():
        img.putpixel((x, y), C[nome] + (255,))
    return contornar(img)


def faixa(p: dict, x0: int, x1: int, soma: int, cor) -> None:
    """Linha diagonal x + y = soma, de x0 a x1 (cor: nome ou função de x)."""
    for x in range(x0, x1 + 1):
        p[(x, soma - x)] = cor(x) if callable(cor) else cor


# ---------------------------------------------------------------- armas na diagonal
def espada() -> Image.Image:
    """Lâmina larga com fio claro, guarda dourada de quilhões curvos, cabo enrolado e gema no pomo."""
    p = {}
    faixa(p, 6, 12, 14, lambda x: "branco" if x > 8 else "gelo")
    faixa(p, 6, 14, 15, "aco_cl")
    faixa(p, 7, 13, 16, lambda x: "cinza" if x < 10 else "aco")
    p[(14, 1)] = "branco"
    p.update({(3, 8): "amarelo", (4, 9): "amarelo", (5, 10): "ouro", (6, 11): "laranja", (7, 12): "laranja",
              (3, 7): "creme", (8, 12): "coral"})
    p.update({(4, 11): "coral", (3, 12): "ameixa", (4, 12): "ameixa", (3, 13): "coral"})
    p.update({(1, 13): "salmao", (2, 13): "carmim", (1, 14): "carmim", (2, 14): "vinho"})
    return pontos(p)


def adaga() -> Image.Image:
    """Lâmina curta e larga, guarda em cruz e um rubi no pomo: arma de quem chega perto."""
    p = {}
    faixa(p, 9, 12, 14, "branco")
    faixa(p, 8, 13, 15, "aco_cl")
    faixa(p, 9, 12, 16, "cinza")
    p.update({(6, 7): "rosa", (7, 8): "ameixa", (8, 9): "rosa", (9, 10): "ameixa"})          # guarda
    p.update({(6, 9): "ameixa", (5, 10): "rosa", (4, 11): "ameixa"})                          # cabo
    p.update({(3, 12): "carmim", (2, 12): "salmao", (3, 13): "vinho"})                        # rubi
    return pontos(p)


def lamina_rei() -> Image.Image:
    """A espada do rei: lâmina larga, guarda de ouro com safira, cabo vinho e pomo em coroa."""
    p = {}
    faixa(p, 6, 12, 14, lambda x: "branco" if x > 8 else "gelo")
    faixa(p, 6, 14, 15, "aco_cl")
    faixa(p, 7, 13, 16, "aco")
    faixa(p, 8, 12, 17, "cinza")
    p[(14, 1)] = "branco"
    p.update({(2, 7): "creme", (3, 8): "amarelo", (4, 9): "amarelo", (5, 10): "azul_cl", (6, 11): "ouro",
              (7, 12): "laranja", (8, 13): "coral", (4, 10): "ouro", (6, 10): "ouro"})       # guarda larga
    p.update({(4, 11): "vinho", (3, 12): "carmim", (4, 12): "carmim"})                        # cabo
    p.update({(1, 13): "amarelo", (2, 13): "ouro", (1, 14): "ouro", (2, 14): "laranja", (3, 14): "amarelo",
              (1, 12): "amarelo"})                                                            # pomo
    return pontos(p)


def lamina_sombria() -> Image.Image:
    """Lâmina roxa com fio rosa que brilha, guarda espinhosa escura e uma gema rosa no pomo."""
    p = {}
    faixa(p, 6, 12, 14, lambda x: "pink" if x % 3 == 0 else "violeta")
    faixa(p, 6, 14, 15, "purpura")
    faixa(p, 7, 13, 16, "roxo")
    p[(14, 1)] = "pink"
    p.update({(3, 7): "cinza_esc", (4, 9): "cinza_esc", (2, 8): "noite", (5, 10): "noite",
              (6, 11): "cinza_esc", (7, 12): "noite", (8, 11): "cinza_esc"})                 # guarda com espinhos
    p.update({(4, 11): "noite", (3, 12): "cinza_esc", (4, 12): "noite"})
    p.update({(2, 13): "pink", (1, 14): "violeta", (2, 14): "purpura"})
    return pontos(p)


def lanca() -> Image.Image:
    """Ponta larga em folha, haste com amarras e uma flâmula vermelha em rabo de andorinha."""
    p = {}
    faixa(p, 2, 8, 15, lambda x: "ameixa" if x in (3, 6) else "coral")
    p[(1, 14)] = "aco_cl"
    p.update({(9, 6): "aco_cl", (10, 5): "aco_cl", (11, 4): "aco_cl", (12, 3): "aco_cl", (13, 2): "aco_cl",
              (14, 1): "branco", (9, 5): "gelo", (10, 4): "branco", (11, 3): "branco", (12, 2): "branco",
              (10, 3): "gelo", (10, 6): "aco", (11, 5): "aco", (12, 4): "aco", (13, 3): "cinza",
              (11, 6): "anil", (12, 5): "cinza"})
    p[(8, 7)] = "ouro"
    p.update({(8, 8): "salmao", (9, 8): "carmim", (10, 8): "carmim", (11, 8): "salmao",           # flâmula
              (8, 9): "carmim", (9, 9): "vinho", (10, 9): "carmim", (12, 9): "carmim",
              (8, 10): "vinho", (9, 10): "vinho", (12, 10): "vinho"})
    return pontos(p)


def tridente() -> Image.Image:
    """Haste de ouro na diagonal e três dentes de prata abertos em leque."""
    p = {}
    faixa(p, 1, 8, 15, lambda x: "amarelo" if x % 2 else "ouro")
    p.update({(9, 6): "laranja", (8, 6): "ouro", (9, 7): "ouro"})                             # base dos dentes
    faixa(p, 10, 13, 15, "aco_cl")                                                            # dente do meio
    p[(14, 1)] = "branco"
    p.update({(8, 5): "aco_cl", (8, 4): "aco_cl", (8, 3): "aco_cl", (7, 2): "branco", (7, 3): "aco"})    # dente de cima
    p.update({(10, 7): "aco_cl", (11, 7): "aco_cl", (12, 7): "aco_cl", (13, 8): "branco", (12, 8): "aco"})  # dente de baixo
    return pontos(p)


def foice() -> Image.Image:
    return mapa([
        "................",
        "....cccccc......",
        "..ccbbbbbbccm...",
        ".cbbaaaaww.m....",
        ".baw......m.....",
        ".w.......m......",
        "........m.......",
        ".......n........",
        "......m.........",
        ".....m..........",
        "....m...........",
        "...n............",
        "..m.............",
    ], {"c": "cinza", "b": "aco", "a": "aco_cl", "w": "branco", "m": "ameixa", "n": "noite"}, dy=1)


def machado() -> Image.Image:
    return mapa([
        "................",
        ".....cbb........",
        "....cbaab.......",
        "...cbaaaww......",
        "...cbaaaawo.....",
        "....cbaaw.r.....",
        ".....cbb.r......",
        "........r.......",
        ".......o........",
        "......r.........",
        ".....r..........",
        "....m...........",
        "...m............",
    ], {"c": "cinza", "b": "aco", "a": "aco_cl", "w": "branco", "o": "ouro", "r": "rosa", "m": "ameixa"}, dy=1)


def maca_estrela() -> Image.Image:
    return mapa([
        "......w.........",
        "...w.cbbc.w.....",
        "....cbaabbc.....",
        "...wbaawbbbw....",
        "....cbbbbbc.....",
        "...w.cooccw.....",
        "......r.........",
        ".....r..........",
        "....r...........",
        "...m............",
        "..m.............",
    ], {"w": "branco", "c": "cinza", "b": "aco", "a": "aco_cl", "o": "ouro", "r": "rosa", "m": "ameixa"}, dy=2)


def mangual() -> Image.Image:
    return mapa([
        "........w.......",
        ".......cbc.w....",
        "......cbabbc....",
        ".....wbaawbbw...",
        "......cbbbbc....",
        ".......cc.......",
        "......i.........",
        ".....i..........",
        "....i...........",
        "....o...........",
        "...r............",
        "..r.............",
        ".m..............",
    ], {"w": "branco", "c": "cinza", "b": "aco", "a": "aco_cl", "i": "aco_cl", "o": "ouro", "r": "rosa",
        "m": "ameixa"}, dy=1)


def cajado() -> Image.Image:
    return mapa([
        "..........o.o...",
        ".........ovvo...",
        "........ovwpvo..",
        ".........vpup...",
        "..........ouo...",
        ".........r......",
        "........r.......",
        ".......o........",
        "......r.........",
        ".....r..........",
        "....r...........",
        "...m............",
        "..m.............",
    ], {"o": "ouro", "v": "violeta", "w": "branco", "p": "purpura", "u": "roxo", "r": "coral", "m": "ameixa"}, dy=1)


# ---------------------------------------------------------------- arcos e besta
def arco_curto() -> Image.Image:
    return mapa([
        "......o.........",
        ".....rsk........",
        "....rs.k........",
        "...rs..k........",
        "...rs..k........",
        "..rs..fk........",
        "..hhffhkllllpw..",
        "..hh..fk........",
        "..rs...k........",
        "...rs..k........",
        "...rs..k........",
        "....rs.k........",
        ".....rsk........",
        "......o.........",
    ], {"o": "ouro", "r": "coral", "s": "rosa", "k": "creme", "h": "laranja", "f": "salmao", "l": "laranja",
        "p": "aco_cl", "w": "branco"}, dy=1)


def arco_longo() -> Image.Image:
    return mapa([
        "......oo........",
        ".....mn.k.......",
        "....mn..k.......",
        "...mn...k.......",
        "...mn...k.......",
        "..mn....k.......",
        "..gg....k.......",
        "..gg....k.......",
        "..mn....k.......",
        "...mn...k.......",
        "...mn...k.......",
        "....mn..k.......",
        ".....mn.k.......",
        "......oo........",
    ], {"o": "ouro", "m": "ameixa", "n": "noite", "k": "creme", "g": "verde_esc"}, dy=1)


def besta() -> Image.Image:
    """De lado, apontando para a direita: coronha de madeira, arco de aço na frente e o virote armado."""
    return mapa([
        "...........ab...",
        "...........ab...",
        "...........ab...",
        "..ollllllllabw..",
        ".rrrrrrrrrrabn..",
        ".nrrrrrrrrrab...",
        "..nn..t....ab...",
        "...........ab...",
        "...........bb...",
    ], {"a": "aco_cl", "b": "aco", "o": "salmao", "l": "laranja", "w": "branco", "r": "rosa", "n": "coral",
        "t": "cinza"}, dy=3)


# ---------------------------------------------------------------- escudos e armadura
def escudo_torre() -> Image.Image:
    return mapa([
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


def escudo_carvalho() -> Image.Image:
    return mapa([
        ".....cccccc.....",
        "...ccsrrsrrcc...",
        "..csrrsrrsrrnc..",
        "..crrsrrsrrsnc..",
        ".csrrsawasrsrnc.",
        ".crrsaawaasrrnc.",
        ".crrsaaaaasrrnc.",
        ".csrrsaaasrrsnc.",
        "..crrsrrsrrsnc..",
        "..csrrsrrsrnnc..",
        "...ccnnnnnncc...",
        ".....cccccc.....",
    ], {"c": "cinza", "s": "ameixa", "r": "coral", "n": "rosa", "a": "aco_cl", "w": "branco"}, dy=2)


def egide() -> Image.Image:
    return mapa([
        ".....oooooo.....",
        "...ooaaaaaaoo...",
        "..oaannyynnaao..",
        "..oannyywynnao..",
        ".oaanyywwwynaao.",
        ".oanyywwwwwynao.",
        ".oaanyywwwynaao.",
        "..oannyywynnao..",
        "..oaannyynnaao..",
        "...ooaaaaaaoo...",
        ".....llllll.....",
    ], {"o": "ouro", "a": "azul", "n": "anil", "y": "amarelo", "w": "branco", "l": "laranja"}, dy=2)


def armadura() -> Image.Image:
    return mapa([
        "..bbb......bbb..",
        ".baaab....baaab.",
        ".baaabbbbbbaaab.",
        ".caawaaaaaaaaac.",
        "..caawaaaaaaac..",
        "...cawayyaaac...",
        "...caaayyaaac...",
        "...caaayyaaac...",
        "...ccaayyaacc...",
        "....ccayyacc....",
        "....nccccccn....",
        "....nnnnnnnn....",
    ], {"b": "aco_cl", "a": "aco", "c": "cinza", "w": "branco", "y": "amarelo", "n": "anil"}, dy=2)


def manto() -> Image.Image:
    return mapa([
        "......cccc......",
        ".....caaaac.....",
        "....caannaac....",
        "....canmmnac....",
        "....canmmnac....",
        "...caa.oo.aac...",
        "...caaa..aaac...",
        "..caaaa..aaaac..",
        "..caaag..gaaac..",
        ".caaaag..gaaaac.",
        ".caaaggggggaaac.",
        ".nnnnnnnnnnnnnn.",
    ], {"c": "cinza", "a": "aco", "n": "noite", "m": "menta", "o": "ouro", "g": "gelo"}, dy=2)


# ---------------------------------------------------------------- poções e frascos
def pocao_vida() -> Image.Image:
    return mapa([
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


def pocao_grande() -> Image.Image:
    """Mais gorda que a de vida e com uma cruz no lugar do coração."""
    return mapa([
        ".....eoooo......",
        ".....nnnnn......",
        ".....wggcc......",
        "...wgggggggc....",
        "..wsssssssssc...",
        ".wsrrrkkrrrrvc..",
        ".wrrrrkkrrbrvc..",
        ".wrkkkkkkkrrvc..",
        ".wrkkkkkkkrvvc..",
        ".wbrrrkkrrrvxc..",
        ".crrrrkkrrvvxc..",
        "..cvvvvvvvxxc...",
        "...ccccccccc....",
    ], {"e": "ouro", "o": "laranja", "n": "coral", "w": "branco", "g": "gelo", "c": "aco_cl", "s": "salmao",
        "r": "carmim", "v": "vinho", "x": "roxo", "k": "creme", "b": "branco"}, dy=1)


def pocao_de_forca() -> Image.Image:
    """Garrafa alta e quadrada, vermelho-escuro, com um punho cerrado no rótulo."""
    return mapa([
        "......oooo......",
        "......nnnn......",
        ".......cc.......",
        "......wccc......",
        "....wrrrrrrc....",
        "....wrkkkkrc....",
        "....wrkvkkrc....",
        "....wrkkkkrc....",
        "....wrrkkrrc....",
        "....wvrrrrvc....",
        "....cvvvvvvc....",
        ".....cccccc.....",
    ], {"o": "laranja", "n": "coral", "c": "aco_cl", "w": "branco", "r": "carmim", "k": "creme", "v": "vinho"}, dy=2)


def pocao_de_velocidade() -> Image.Image:
    """Frasco fino e azul com um raio creme: tudo nele aponta para cima."""
    return mapa([
        ".......nn.......",
        ".......oo.......",
        ".......cc.......",
        "......wcc.......",
        ".....wbbbc......",
        "....wbbkbbc.....",
        "....wbkkbbc.....",
        "....wbbkkac.....",
        "....wbbkaac.....",
        "....wbakaac.....",
        ".....waaac......",
        "......ccc.......",
    ], {"n": "coral", "o": "laranja", "c": "aco_cl", "w": "branco", "b": "azul", "a": "anil", "k": "creme"}, dy=2)


def elixir() -> Image.Image:
    """Frasco redondo de líquido dourado, com duas asinhas e um brilho: o item lendário dos frascos."""
    return mapa([
        "......ww........",
        ".......cc.......",
        "..w....gc....w..",
        ".wkw..wggc..wkw.",
        ".wkkw.wyyc.wkkw.",
        "..wkkwyyyycwkkw.",
        "...wkyyeyyykw...",
        "....wyeeyyyc....",
        "....wyyyyolc....",
        ".....cyyollc....",
        "......cccc......",
    ], {"w": "branco", "c": "aco_cl", "g": "gelo", "k": "creme", "y": "amarelo", "e": "branco", "o": "ouro",
        "l": "laranja"}, dy=2)


def calice() -> Image.Image:
    return mapa([
        "..yyyyyyyyyyyy..",
        "..ywvvvvvvvvoy..",
        "..yovvcvvvvvoo..",
        "...yoooooooo....",
        "....yooppooo....",
        ".....yoooo......",
        "......yoo.......",
        "......yoo.......",
        ".....yoool......",
        "....yooooll.....",
    ], {"y": "amarelo", "w": "branco", "v": "vinho", "c": "carmim", "o": "ouro", "p": "violeta", "l": "laranja"}, dy=3)


# ---------------------------------------------------------------- tesouros e curiosidades
def coroa_goblin() -> Image.Image:
    return mapa([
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


def garra_dragao() -> Image.Image:
    """Três garras de marfim saindo de uma pata vermelha escamada."""
    return mapa([
        "..k....k....k...",
        "..kw...kw...kw..",
        "..ka...ka...ka..",
        "..ka...ka...ka..",
        "..rrr..rrr..rrr.",
        "..crrrrcrrrrcrv.",
        "..rcrrcrrcrrrcv.",
        "...rrrrrrrrrrv..",
        "...vrcrrcrrcvv..",
        "....vvvvvvvvv...",
        "......oyyo......",
    ], {"k": "creme", "w": "branco", "a": "amarelo", "r": "carmim", "c": "salmao", "v": "vinho", "o": "ouro",
        "y": "amarelo"}, dy=2)


def ovo_de_dragao() -> Image.Image:
    return mapa([
        "......cccc......",
        ".....clyyoc.....",
        "....clyyooon....",
        "....lyyoyoon....",
        "...clyooooonn...",
        "...lyoayoooon...",
        "...lyooooayon...",
        "...lloyooooon...",
        "...lloooooonv...",
        "....llooonnv....",
        ".....vvvvvv.....",
        "...dddddddddd...",
    ], {"c": "salmao", "l": "laranja", "y": "amarelo", "o": "carmim", "n": "vinho", "a": "ouro", "v": "roxo",
        "d": "ouro"}, dy=2)


def idolo_de_jade() -> Image.Image:
    return mapa([
        ".....o.o.o......",
        ".....ooooo......",
        "....gvvvvvt.....",
        "....gvyvyvt.....",
        "....gvvvvvt.....",
        ".....gvvvt......",
        "...ggvvvvvtt....",
        "...gv.vvv.vt....",
        "....gvvvvvt.....",
        "....gv...vt.....",
        "...oooooooooo...",
    ], {"o": "ouro", "g": "verde_cl", "v": "verde", "t": "teal", "y": "amarelo"}, dy=2)


def pedra_do_cacador() -> Image.Image:
    """Uma pedra lisa com um olho de caçador entalhado e uma pena amarrada no cordão."""
    return mapa([
        ".....aaaaa......",
        "...aabbbbbac....",
        "..abbccccbbac...",
        "..abckwwkcbac...",
        "..abcwnnwcbac...",
        "..abckwwkcbac...",
        "...abbccbbac....",
        "....accccac.....",
        ".....cccc.f.....",
        "..........ff....",
        ".........fwf....",
        "..........f.....",
    ], {"a": "aco_cl", "b": "aco", "c": "cinza", "k": "cinza_esc", "w": "branco", "n": "noite", "f": "creme"}, dy=2)


def talisma_da_sorte() -> Image.Image:
    return mapa([
        ".......oo.......",
        "......o..o......",
        ".......oo.......",
        "......yyyy......",
        ".w...yggggy...w.",
        ".kw..yghhgy..wk.",
        "..kw.yghhgy.wk..",
        "...kwyggggywk...",
        "......yyyy......",
        ".......yy.......",
    ], {"o": "ouro", "y": "amarelo", "g": "verde_cl", "h": "verde", "w": "branco", "k": "creme"}, dy=3)


def tapecaria_antiga() -> Image.Image:
    return mapa([
        ".oooooooooooooo.",
        "..vvvvvvvvvvvv..",
        "..vttvccvcvttv..",
        "..vtyvvccvvytv..",
        "..vvvcyyyycvvv..",
        "..vttvccvcvttv..",
        "..vtyvvccvvytv..",
        "..vvvvvvvvvvvv..",
        "..r.r.r.r.r.r...",
    ], {"o": "ouro", "v": "vinho", "t": "teal", "c": "coral", "y": "ouro", "r": "rosa"}, dy=3)


def chicote() -> Image.Image:
    return mapa([
        "......rrrrr.....",
        "....rr.....rr...",
        "...r.........r..",
        "...r...rrr...r..",
        "...r..r...r..r..",
        "....r..rr.r.r...",
        ".....rr...rr....",
        "........yo......",
        ".......yo.......",
        "......mm........",
        ".....mm.........",
        "....s...........",
    ], {"r": "rosa", "y": "amarelo", "o": "ouro", "m": "ameixa", "s": "salmao"}, dy=2)


def pergaminho(simbolo: list[str], cores: dict[str, str]) -> Image.Image:
    """Mesmo molde dos pergaminhos de 16×16 da mochila: rolos nas pontas, papel creme e o lacre."""
    corpo = [
        ".rwwwwwwwwwwwwr.",
        ".rbbbbbbbbbbbbr.",
        "...wppppppppb...",
    ] + ["...w" + linha + "b..." for linha in simbolo] + [
        "...wppppppsslb..",
        ".rwwwwwwwsllllr.",
        ".rbbbbbbbbllllr.",
        "..........ll....",
    ]
    base = {"r": "coral", "w": "branco", "b": "ouro", "p": "creme", "s": "salmao", "l": "vinho"}
    return mapa(corpo, {**base, **cores}, dy=1)


def pergaminho_de_ressurgir() -> Image.Image:
    return pergaminho([
        "...mm...",
        "..m..m..",
        "...mm...",
        ".mmmmmm.",
        "...mm...",
        "...mm...",
    ], {"m": "magenta"})


def pergaminho_do_lobo_espiritual() -> Image.Image:
    return pergaminho([
        ".a....a.",
        ".aa..aa.",
        ".azzzza.",
        ".zwzzwz.",
        "..zzzz..",
        "...aa...",
    ], {"a": "anil", "z": "azul_cl", "w": "branco"})


def martelo() -> Image.Image:
    return mapa([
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



DESENHADOS = {
    "adaga": adaga, "arco_curto": arco_curto, "arco_longo": arco_longo, "armadura": armadura, "besta": besta,
    "cajado": cajado, "calice": calice, "chicote": chicote, "coroa_goblin": coroa_goblin, "egide": egide,
    "elixir": elixir, "escudo_carvalho": escudo_carvalho, "escudo_torre": escudo_torre, "espada": espada,
    "foice": foice, "garra_dragao": garra_dragao, "idolo_de_jade": idolo_de_jade, "lamina_rei": lamina_rei,
    "lamina_sombria": lamina_sombria, "lanca": lanca, "maca_estrela": maca_estrela, "machado": machado,
    "mangual": mangual, "manto": manto, "martelo": martelo, "ovo_de_dragao": ovo_de_dragao,
    "pedra_do_cacador": pedra_do_cacador, "pergaminho_de_ressurgir": pergaminho_de_ressurgir,
    "pergaminho_do_lobo_espiritual": pergaminho_do_lobo_espiritual, "pocao_de_forca": pocao_de_forca,
    "pocao_de_velocidade": pocao_de_velocidade, "pocao_grande": pocao_grande, "pocao_vida": pocao_vida,
    "talisma_da_sorte": talisma_da_sorte, "tapecaria_antiga": tapecaria_antiga, "tridente": tridente,
}




def icone(nome: str) -> Image.Image:
    """O ícone de chão do item: o desenhado ou, se o sprite da mochila já é 16×16, ele mesmo."""
    if nome in DESENHADOS:
        return DESENHADOS[nome]()
    sprite = Image.open(os.path.join(ORIGEM, f"{nome}.png")).convert("RGBA")
    assert sprite.size == (LADO, LADO), f"{nome}: {sprite.size} sem ícone desenhado"
    return sprite


def verificar(nome: str, img: Image.Image) -> None:
    assert img.size == (LADO, LADO), (nome, img.size)
    assert img.getbbox(), f"{nome}: vazio"
    for r, g, b, a in img.getdata():
        if a:
            assert a == 255, (nome, "alfa", a)
            assert (r, g, b) in PALETA, (nome, (r, g, b))


def prancha(icones: dict[str, Image.Image]) -> Image.Image:
    """Todos os ícones ampliados ×4, em ordem alfabética, os desenhados primeiro."""
    nomes = sorted(icones, key=lambda n: (n not in DESENHADOS, n))
    colunas, cel = 12, LADO * 4 + 12
    linhas = -(-len(nomes) // colunas)
    folha = Image.new("RGBA", (colunas * cel + 8, linhas * (cel + 12) + 8), (29, 27, 44, 255))
    d = ImageDraw.Draw(folha)
    for i, nome in enumerate(nomes):
        x, y = 8 + (i % colunas) * cel, 8 + (i // colunas) * (cel + 12)
        folha.alpha_composite(ampliar(icones[nome], 4, (42, 39, 64, 255)), (x, y))
        d.text((x, y + LADO * 4 + 1), nome[:11], fill=(200, 196, 220, 255))
    return folha


def main() -> None:
    os.makedirs(DESTINO, exist_ok=True)
    itens = sorted(os.path.basename(f)[:-4] for f in glob.glob(os.path.join(ORIGEM, "*.png")))
    faltando = sorted(set(DESENHADOS) - set(itens))
    assert not faltando, f"desenho de item que não existe: {faltando}"
    icones = {}
    for nome in itens:
        img = icone(nome)
        verificar(nome, img)
        img.save(os.path.join(DESTINO, f"{nome}.png"))
        icones[nome] = img
    prancha(icones).save(os.path.join(AQUI, "prancha_itens_chao.png"))
    print(f"ok: {len(icones)} ícones ({len(DESENHADOS)} desenhados) em {DESTINO}")


if __name__ == "__main__":
    main()
