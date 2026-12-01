"""Pergaminhos, poções, amuletos, materiais e tesouros da v3, no FORMATO DA PEÇA (formas.py).

Mesmas regras de itens_armas.py: a tela tem o tamanho da caixa da forma e só aceita pixels
dentro das células '#'. Elixir, Cálice e Coroa mudaram de forma na v3 e foram redesenhados aqui.
"""
from __future__ import annotations

import math
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from itens import AZUL, C, GELO, MADEIRA, OURO, VERDE, VERMELHO, VIOLETA, Tela, rolo  # noqa: E402

PEDRA = (C["cinza_esc"], C["cinza"], C["aco"], C["aco_cl"])
JADE = (C["teal"], C["verde_esc"], C["verde"], C["verde_cl"])
FOGO = (C["vinho"], C["carmim"], C["laranja"], C["amarelo"])


def _gema(t: Tela, cx, cy, r, rampa) -> None:
    t.elipse(cx, cy, r, r, rampa)
    t.p(cx - r * 0.4, cy - r * 0.4, C["branco"])


# ---------------------------------------------------------------- pergaminhos novos (1×1)
SIMBOLOS_V3 = {
    "raizes": (["..g.g..", "...g...", "...r...", "..rrr..", ".r.r.r.", "r..r..r", ".r...r."],
               {"g": C["verde_cl"], "r": C["ameixa"]}, VERDE),
    "tremor": (["o..o..o", ".o.o.o.", ".......", "ddd.ddd", "lldylld", "dd.y.dd", "dddyddd"],
               {"o": C["laranja"], "d": C["ameixa"], "l": C["coral"], "y": C["amarelo"]}, MADEIRA),
    "revelar": (["y.....y", "..eee..", ".ebbbe.", "ebbkbbe", ".ebbbe.", "..eee..", "y.....y"],
                {"y": C["ouro"], "e": C["anil"], "b": C["azul_cl"], "k": C["noite"]}, OURO),
    "espelho": ([".ooooo.", "ogggwgo", "oggwggo", "ogwgggo", ".ooooo.", "...o...", "..ooo.."],
                {"o": C["ouro"], "g": C["aco_cl"], "w": C["branco"]}, AZUL),
}


def _espiral(t: Tela) -> None:
    """Redemoinho do teleporte: duas voltas de espiral do violeta (fora) ao rosa (dentro)."""
    for i in range(120):
        ang = i / 120 * 4 * math.pi
        r = 3.6 * (1 - i / 140)
        cor = C["purpura"] if i < 45 else C["violeta"] if i < 90 else C["pink"]
        t.p(7.5 + r * math.cos(ang), 7.5 + r * math.sin(ang), cor)
    t.p(7, 7, C["branco"])
    t.p(8, 7, C["pink"])


def pergaminho_v3(t: Tela, elemento: str) -> None:
    if elemento == "teleporte":
        rolo(t, [], {}, VIOLETA)
        _espiral(t)
        return
    rolo(t, *SIMBOLOS_V3[elemento])


def pergaminho_lobo(t: Tela) -> None:
    """#/# — pergaminho comprido com a cabeça do lobo espiritual sob a lua."""
    rolo(t, [], {}, AZUL)
    t.mapa(5, 5, [".yy", "y..", "y..", ".yy"], {"y": C["ouro"]})              # lua crescente
    t.mapa(4, 10, [
        "a......a", "aa....aa", "aba..aba", "abbaabba", "abbbbbba", "abwbbwba", "abbbbbba", ".abccba.",
        "..abba..", "...kk...",
    ], {"a": C["anil"], "b": C["azul_cl"], "w": C["branco"], "c": C["ciano"], "k": C["noite"]})
    t.mapa(4, 21, ["c..c..c.", ".c..c..c", "........", "..c..c.."], {"c": C["azul"]})   # névoa


def pergaminho_ressurgir(t: Tela) -> None:
    """#/# — pergaminho comprido com o ankh dourado e as asas da fênix."""
    rolo(t, [], {}, OURO)
    t.mapa(4, 4, [
        "...oo...", "..o..o..", "..o..o..", "...oo...", "oooooooo", "l..oo..l", "ll.oo.ll", "...oo...",
        "...oo...", "...oo...", "...oo...",
    ], {"o": C["ouro"], "l": C["laranja"]})
    t.mapa(4, 4, ["...y....", "..y.....", "........", "........", "yyyyyyy."], {"y": C["amarelo"]})
    t.mapa(4, 17, ["...m....", "..mom...", ".moyom..", ".myyym..", "..mmm..."],
           {"m": C["magenta"], "o": C["laranja"], "y": C["amarelo"]})              # chama renascendo


# ---------------------------------------------------------------- consumíveis
def bomba_fumaca(t: Tela) -> None:
    t.elipse(6.5, 10, 5, 5, PEDRA)
    t.ret(5, 4, 8, 5, C["aco"])
    t.ret(5, 4, 8, 4, C["aco_cl"])
    for cx, cy, r in ((10, 4, 2.6), (12.5, 3, 2), (12, 6.5, 2.2), (8.5, 2.2, 1.6)):   # nuvem de fumaça
        t.elipse(cx, cy, r, r, (C["aco"], C["aco_cl"], C["gelo"], C["branco"]))
    t.p(3, 8, C["branco"])
    t.p(4, 8, C["aco_cl"])
    t.ret(4, 11, 9, 11, C["aco_cl"])                           # faixa clara
    t.p(6, 13, C["gelo"])


def _garrafa_alta(t: Tela, liquido, larga: bool) -> None:
    """Frasco de 16×32: rolha, gargalo e corpo (larga = garrafa quadrada; senão, tubo esguio)."""
    t.ret(6, 1, 9, 3, MADEIRA[2])
    t.ret(6, 3, 9, 3, MADEIRA[0])
    t.ret(6, 4, 9, 7, GELO[1])
    t.ret(6, 4, 6, 7, GELO[3])
    x0, x1 = (2, 13) if larga else (4, 11)
    t.ret(x0 + 1, 8, x1 - 1, 8, GELO[1])
    t.ret(x0, 9, x1, 29, GELO[1])
    t.ret(x0 + 1, 30, x1 - 1, 30, GELO[0])
    for y in range(11, 30):                                    # líquido com sombra à direita
        for x in range(x0 + 1, x1):
            t.p(x, y, liquido[2] if y == 11 else liquido[0] if x >= x1 - 2 else liquido[1])
    t.ret(x0, 9, x0, 28, C["branco"])                          # reflexo


def pocao_velocidade(t: Tela) -> None:
    _garrafa_alta(t, AZUL, larga=False)
    t.ret(5, 15, 10, 22, C["creme"])                           # rótulo com asa
    t.mapa(5, 16, ["w.....", "ww....", ".www..", "..wwww", "...aa."], {"w": C["branco"], "a": C["azul"]})
    t.mapa(5, 16, ["......", "..a...", "...a..", "....a.", "......"], {"a": C["aco_cl"]})
    for x, y in ((8, 25), (6, 27), (9, 13)):
        t.p(x, y, C["ciano"])


def pocao_forca(t: Tela) -> None:
    _garrafa_alta(t, FOGO, larga=True)
    t.ret(3, 15, 12, 23, C["creme"])                           # rótulo com espadas cruzadas
    t.ret(3, 23, 12, 23, C["ouro"])
    t.mapa(4, 16, ["w......w", ".w....w.", "..w..w..", "...ww...", "...ww...", "..o..o..", ".o....o."],
           {"w": C["aco"], "o": C["carmim"]})
    for x, y in ((10, 26), (5, 27), (11, 12)):
        t.p(x, y, C["amarelo"])


def oleo_fogo(t: Tela) -> None:
    """Moringa de barro com o bico em chamas."""
    t.elipse(7, 10.5, 5.5, 4.5, MADEIRA)
    t.ret(3, 13, 11, 14, C["ameixa"])
    t.ret(5, 5, 8, 6, C["coral"])                              # gargalo
    t.ret(4, 4, 9, 4, C["rosa"])
    t.linha(11, 9, 13, 7, C["coral"], 2)                       # bico
    t.mapa(11, 1, [".m..", ".mo.", "moym", ".my."], {"m": C["magenta"], "o": C["laranja"], "y": C["amarelo"]})
    t.ret(4, 9, 10, 10, C["ouro"])                             # faixa pintada
    t.p(6, 9, C["amarelo"])
    t.p(4, 8, C["salmao"])


def veneno_aranha(t: Tela) -> None:
    """Frasquinho de veneno verde com o emblema da aranha e uma gota escorrendo."""
    t.ret(6, 1, 9, 2, C["noite"])
    t.ret(6, 3, 9, 4, GELO[1])
    t.elipse(7.5, 9.5, 5, 5, GELO)
    for y in range(7, 15):
        for x in range(3, 13):
            if (x + 0.5 - 7.5) ** 2 + (y + 0.5 - 9.5) ** 2 <= 4.2 ** 2:
                t.p(x, y, C["verde"] if y > 7 else C["lima"])
    t.mapa(5, 8, ["k...k", ".kkk.", "kkkkk", ".kkk.", "k...k"], {"k": C["noite"]})   # aranha
    t.p(7, 10, C["carmim"])
    t.p(4, 6, C["branco"])
    t.mapa(12, 11, ["l", "l", "g"], {"l": C["lima"], "g": C["verde_cl"]})


def ponta_veneno(t: Tela, x, y) -> None:
    """Ponta da Flecha Venenosa (usada pelo feixe de itens.py)."""
    t.mapa(x - 1, y - 2, ["..l", ".gv", "gg."], {"l": C["lima"], "g": C["verde_cl"], "v": C["verde_esc"]})
    t.p(x + 1, y + 1, C["lima"])


# ---------------------------------------------------------------- amuletos
def _cordao(t: Tela, alvo_y: int) -> None:
    t.linha(3, 1, 7, alvo_y, C["ameixa"])
    t.linha(12, 1, 8, alvo_y, C["ameixa"])
    t.linha(4, 1, 7, alvo_y - 1, C["rosa"])


def amuleto_vento(t: Tela) -> None:
    _cordao(t, 6)
    t.elipse(7.5, 10, 4.6, 4.6, (C["teal"], C["teal"], C["azul_cl"], C["ciano"]))
    t.mapa(5, 7, [".cc..", "c..c.", "..c.c", "cc..c", "...c."], {"c": C["branco"]})    # redemoinho
    t.ret(6, 4, 9, 5, C["ouro"])


def anel_vida(t: Tela) -> None:
    for y in range(4, 15):                                     # aro de ouro
        for x in range(1, 15):
            d = math.hypot((x + 0.5 - 7.5) / 5.6, (y + 0.5 - 9.5) / 4.6)
            if 0.62 < d <= 1:
                cor = C["amarelo"] if y < 8 and x < 8 else C["laranja"] if y > 11 else C["ouro"]
                t.p(x, y, cor)
    t.mapa(4, 1, [".rr.rr.", "rssrrrm", "rsrrrrm", ".rrrrm.", "..rrm..", "...m..."],
           {"r": C["carmim"], "s": C["salmao"], "m": C["vinho"]})        # coração de rubi
    t.p(5, 2, C["branco"])


def amuleto_curandeiro(t: Tela) -> None:
    _cordao(t, 5)
    t.elipse(7.5, 10, 5, 5, OURO)
    t.elipse(7.5, 10, 3.6, 3.6, (C["menta"], C["branco"], C["branco"], C["branco"]), luz=False)
    t.ret(7, 7, 8, 13, C["verde"])                             # cruz verde
    t.ret(5, 9, 10, 10, C["verde"])
    t.ret(7, 7, 7, 13, C["verde_cl"])


def pedra_cacador(t: Tela) -> None:
    """##/.# — pedra rúnica com olho de falcão na linha de cima; pena pendurada embaixo à direita."""
    t.linha(25, 12, 24, 18, C["ameixa"])                      # cordão
    t.poligono([(22, 17), (26, 16), (28.5, 22), (27, 29), (24, 30.5), (21, 24)], C["branco"])   # pena
    t.poligono([(24, 17), (26, 16), (28.5, 22), (27, 29), (25, 30)], C["creme"])
    t.linha(24, 17, 25, 30, C["ouro"])
    for y in (21, 24, 27):
        t.p(22, y, C["aco_cl"])
    t.ret(23, 28, 27, 30, C["teal"])                           # ponta tingida
    t.elipse(15, 7.5, 13.5, 6.2, PEDRA)                       # pedra
    t.elipse(15, 7.5, 5.2, 3.6, (C["noite"], C["noite"], C["noite"], C["noite"]), luz=False)
    t.elipse(15, 7.5, 4, 2.8, (C["verde_esc"], C["ouro"], C["amarelo"], C["branco"]))   # olho
    t.ret(14, 6, 15, 9, C["noite"])                            # pupila de falcão
    for x, y in ((5, 6), (6, 9), (24, 6), (25, 9)):            # runas entalhadas
        t.p(x, y, C["ciano"])
        t.p(x + 1, y, C["cinza_esc"])


def _asa(t: Tela, raiz_x: int, lado: int) -> None:
    """Asa de penas que nasce em (raiz_x, 13) e abre para cima e para fora (lado = −1 esquerda)."""
    def px(x):                                                  # espelha em volta da raiz
        return raiz_x + lado * x

    silhueta = [(0, 13), (1, 7), (4, 3), (8, 1), (13, 1), (12, 3), (13, 5), (11, 6), (12, 8), (9, 9),
                (10, 11), (6, 11), (5, 13)]
    t.poligono([(px(x), y) for x, y in silhueta], C["creme"])
    t.poligono([(px(x), y) for x, y in [(0, 13), (1, 7), (4, 3), (8, 1), (13, 1), (12, 3), (6, 4), (3, 8),
                                        (2, 12)]], C["branco"])
    for (xa, ya), (xb, yb) in (((3, 9), (12, 3)), ((3, 11), (11, 6)), ((4, 12), (9, 9))):
        t.linha(px(xa), ya, px(xb), yb, C["ouro"])               # divisão das penas
    t.ret(min(px(0), px(2)), 11, max(px(0), px(2)), 13, C["ouro"])


def talisma_sorte(t: Tela) -> None:
    """#.#/.#. — trevo de quatro folhas num medalhão (embaixo) com asas de penas abertas (cantos)."""
    t.elipse(23.5, 23.5, 6.8, 6.8, OURO)
    for dx, dy in ((-2, -2), (2, -2), (-2, 2), (2, 2)):        # trevo
        t.elipse(23.5 + dx, 23.5 + dy, 2.4, 2.4, VERDE)
    t.p(23, 23, C["lima"])
    t.p(24, 24, C["verde_esc"])
    t.ret(23, 27, 23, 30, C["verde_esc"])
    t.p(20, 18, C["branco"])
    _asa(t, 13, -1)
    _asa(t, 34, 1)


# ---------------------------------------------------------------- tesouros e elixir
def elixir(t: Tela) -> None:
    """##/#. — frasco de losango dourado (coluna da esquerda) com uma asa saindo do gargalo."""
    for i, comp in enumerate((15, 13, 11, 9)):                 # asa de penas
        y = 3 + i * 3
        for k in range(comp):
            x = 12 + k
            yy = y - round(k * 0.25)
            t.p(x, yy, C["branco"] if i < 2 else C["creme"])
            t.p(x, yy + 1, C["creme"] if i < 2 else C["ouro"])
            t.p(x, yy + 2, C["ouro"] if k > comp - 3 else C["creme"])
    t.ret(12, 2, 14, 13, C["ouro"])
    t.mapa(5, 1, ["..w...", ".yoy..", "yoooy.", ".yoy.."], {"w": C["branco"], "y": C["amarelo"], "o": C["ouro"]})
    t.ret(6, 5, 9, 9, GELO[1])
    t.ret(6, 5, 6, 9, GELO[3])
    t.poligono([(8, 9), (14.5, 19), (8, 29.5), (1.5, 19)], C["gelo"])     # vidro em losango
    t.poligono([(8, 11.5), (12.6, 19), (8, 27.2), (3.4, 19)], C["ouro"])  # líquido dourado
    t.poligono([(8, 11.5), (5.7, 15.25), (8, 19), (10.3, 15.25)], C["amarelo"])
    t.poligono([(10.3, 22.75), (12.6, 19), (8, 27.2), (8, 25)], C["laranja"])
    t.ret(7, 18, 8, 19, C["branco"])
    t.p(5, 20, C["violeta"])
    t.p(10, 17, C["pink"])
    t.ret(2, 18, 2, 19, C["branco"])


def calice(t: Tela) -> None:
    """###/.#. — taça de duas alças: bojo e alças na linha de cima, haste e pé na célula de baixo."""
    for lado in (-1, 1):                                       # alças enroladas
        cx = 9 if lado < 0 else 38
        for a in range(0, 360, 8):
            r = 4.6
            x, y = cx + r * math.cos(math.radians(a)), 7 + r * 1.1 * math.sin(math.radians(a))
            if (lado < 0 and x > cx + 2) or (lado > 0 and x < cx - 2):
                continue
            t.p(x, y, C["ouro"])
            t.p(x - lado, y, C["ouro"])
            t.p(x + lado, y, C["amarelo"] if y < 7 else C["laranja"])
    t.mapa(12, 2, [
        "yyyyyyyyyyyyyyyyyyyyyyyy", "wyyyyyyyyyyyyyyyyyyyyyyo", "wyyooooooooooooooooooooo",
        ".yoooooooopvvvpoooooooo.", ".yoooooooppvwvppooooool.", "..yooooooopvvvpoooooll..",
        "...yoooooooopooooooll...", "....yyooooooooooolll....", "......yyoooooolll......",
        ".........yoooll.........", "..........yool..........", "..........yool..........",
    ], {"y": C["amarelo"], "o": C["ouro"], "w": C["branco"], "p": C["purpura"], "v": C["violeta"],
        "l": C["laranja"]})
    t.ret(13, 3, 34, 3, C["vinho"])                            # vinho na borda
    t.ret(14, 3, 20, 3, C["carmim"])
    t.ret(22, 14, 25, 23, C["ouro"])                           # haste
    t.ret(22, 14, 22, 23, C["amarelo"])
    t.ret(20, 18, 27, 20, C["ouro"])                           # nó com gemas
    t.ret(20, 18, 27, 18, C["amarelo"])
    t.p(21, 19, C["carmim"])
    t.p(26, 19, C["carmim"])
    t.ret(19, 24, 28, 25, C["ouro"])                           # pé
    t.ret(18, 26, 29, 29, C["ouro"])
    t.ret(18, 26, 29, 26, C["amarelo"])
    t.ret(18, 29, 29, 29, C["laranja"])
    t.p(21, 27, C["violeta"])
    t.p(26, 27, C["violeta"])


def coroa_goblin(t: Tela) -> None:
    """#.#/### — coroa torta: duas pontas altas nos cantos, aro largo na linha de baixo."""
    for x0, lado in ((3, 1), (34, -1)):                        # pontas altas
        t.poligono([(x0, 30), (x0, 6), (x0 + 5, 2), (x0 + 11, 10), (x0 + 11, 30)], C["ouro"])
        t.linha(x0, 6, x0 + 5, 2, C["amarelo"])
        t.ret(x0, 6, x0, 29, C["amarelo"])
        t.ret(x0 + 11, 10, x0 + 11, 29, C["laranja"])
        t.elipse(x0 + 5, 3, 1.8, 1.8, OURO)
        _gema(t, x0 + 5.5, 10, 2.2, VERDE)
    t.poligono([(14, 30), (14, 22), (18, 17.5), (23.5, 21), (29, 17.5), (33, 22), (33, 30)], C["ouro"])
    for x in (18, 29):                                         # pontinhas do meio
        t.elipse(x, 18, 1.5, 1.5, OURO)
    t.ret(2, 21, 45, 29, C["ouro"])                            # aro
    t.ret(2, 21, 45, 21, C["amarelo"])
    t.ret(2, 22, 45, 22, C["branco"])
    t.ret(2, 28, 45, 29, C["laranja"])
    for x in (8, 23.5, 39):
        _gema(t, x, 25, 2.4, VERDE)
    for x in (15.5, 31.5):
        _gema(t, x, 25, 1.8, VERMELHO)
    t.mapa(9, 13, ["l..", ".l.", "..l"], {"l": C["laranja"]})               # amassados
    t.mapa(37, 15, ["l.", "ll"], {"l": C["laranja"]})
    t.mapa(41, 26, ["..cc", ".cc.", "cc.."], {"c": C["creme"]})              # dente pendurado


def idolo_jade(t: Tela) -> None:
    """#/# — estatueta de jade cabeçuda com olhos de rubi, num pedestal de ouro."""
    t.ret(2, 26, 13, 30, C["ouro"])                            # pedestal
    t.ret(2, 26, 13, 26, C["amarelo"])
    t.ret(2, 30, 13, 30, C["laranja"])
    t.ret(4, 15, 11, 25, JADE[2])                              # corpo
    t.ret(4, 15, 4, 25, JADE[3])
    t.ret(10, 15, 11, 25, JADE[1])
    t.ret(2, 17, 3, 22, JADE[1])                               # braços
    t.ret(12, 17, 13, 22, JADE[0])
    t.ret(6, 22, 9, 25, JADE[0])                               # pernas cruzadas
    t.ret(6, 22, 9, 22, JADE[1])
    t.elipse(7.5, 8.5, 6.2, 6.5, JADE)                        # cabeça
    t.ret(4, 8, 6, 8, C["teal"])
    t.ret(9, 8, 11, 8, C["teal"])
    t.p(5, 9, C["carmim"])                                     # olhos de rubi
    t.p(10, 9, C["carmim"])
    t.ret(6, 12, 9, 12, C["teal"])                             # boca
    t.ret(5, 2, 10, 3, C["ouro"])                              # coroinha
    t.p(7, 1, C["amarelo"])
    t.p(8, 1, C["amarelo"])


def tapecaria(t: Tela) -> None:
    """#### — tapeçaria comprida pendurada no varão, com borda dourada e losangos."""
    t.ret(3, 3, 60, 12, C["vinho"])
    t.ret(3, 3, 60, 4, C["ouro"])                              # bordas
    t.ret(3, 11, 60, 12, C["ouro"])
    t.ret(3, 3, 4, 12, C["ouro"])
    t.ret(59, 3, 60, 12, C["ouro"])
    t.ret(5, 5, 58, 5, C["magenta"])
    for i, cx in enumerate(range(10, 58, 8)):                  # losangos alternados
        cor, miolo = (C["anil"], C["azul_cl"]) if i % 2 else (C["teal"], C["verde_cl"])
        t.poligono([(cx, 4.5), (cx + 3.5, 8), (cx, 11.5), (cx - 3.5, 8)], cor)
        t.p(cx - 0.5, 7.5, miolo)
        t.p(cx - 0.5, 8.5, miolo)
    t.elipse(31.5, 8, 3.2, 3.2, OURO)                          # medalhão central
    t.p(30, 7, C["branco"])
    t.ret(1, 1, 62, 2, C["rosa"])                              # varão
    t.ret(1, 1, 62, 1, C["coral"])
    for x in (1, 62):
        t.ret(x, 1, x, 3, C["ouro"])
    for x in range(4, 60, 2):                                  # franja
        t.p(x, 13, C["ouro"])
        t.p(x, 14, C["laranja"] if x % 4 else C["amarelo"])


def ovo_dragao(t: Tela) -> None:
    """##/## — ovo de escamas com rachaduras acesas, num ninho de brasas e moedas."""
    t.elipse(15.5, 13.5, 9.5, 12, FOGO)
    for y in range(4, 24, 3):                                  # escamas
        for x in range(8, 24, 4):
            xx = x + (2 if (y // 3) % 2 else 0)
            t.p(xx, y, C["vinho"])
            t.p(xx + 1, y + 1, C["vinho"])
    t.mapa(12, 8, ["y...", ".y..", ".yy.", "..y.", ".y..", "y..."], {"y": C["amarelo"]})   # rachadura
    t.mapa(19, 14, ["w.", ".y", "y."], {"w": C["branco"], "y": C["amarelo"]})
    t.ret(9, 6, 9, 9, C["salmao"])
    t.p(10, 5, C["branco"])
    t.elipse(15.5, 27, 13.5, 3.6, (C["ameixa"], C["rosa"], C["coral"], C["laranja"]), luz=False)  # ninho
    for x, cor in ((4, C["amarelo"]), (8, C["ouro"]), (23, C["amarelo"]), (27, C["ouro"]), (13, C["laranja"]),
                   (19, C["laranja"])):
        t.mapa(x - 1, 26, [".c.", "ccc", ".l."], {"c": cor, "l": C["laranja"]})
    for x, y in ((6, 24), (25, 23), (16, 29)):                 # brasas
        t.p(x, y, C["amarelo"])
        t.p(x, y - 1, C["laranja"])
