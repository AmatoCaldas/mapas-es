"""Armas da v3 desenhadas no FORMATO DA PEÇA (formas.py): as que mudaram de forma e as novas.

Cada função recebe a tela do tamanho da caixa da forma (16 px por célula). A tela só aceita
pixels dentro das células '#' (itens_v3.TelaForma), então o desenho pode "transbordar" sem medo:
o que importa é que cada célula ocupada tenha um pedaço reconhecível do objeto.
Coordenadas comentadas como (coluna, linha) de célula: a peça 'T' do martelo é ###/.#.
"""
from __future__ import annotations

import math
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from itens import AZUL, C, METAL, OURO, VERDE, VIOLETA, Tela, cabo  # noqa: E402

COURO = (C["ameixa"], C["rosa"])


def _haste(t: Tela, x0, x1, y0, y1, cores=(C["coral"], C["rosa"], C["ameixa"])) -> None:
    """Cabo de madeira vertical: borda clara à esquerda, escura à direita."""
    t.ret(x0, y0, x1, y1, cores[1])
    t.ret(x0, y0, x0, y1, cores[0])
    t.ret(x1, y0, x1, y1, cores[2])


def _haste_h(t: Tela, x0, x1, y0, y1, cores=(C["coral"], C["rosa"], C["ameixa"])) -> None:
    """Cabo de madeira horizontal: luz em cima, sombra embaixo."""
    t.ret(x0, y0, x1, y1, cores[1])
    t.ret(x0, y0, x1, y0, cores[0])
    t.ret(x0, y1, x1, y1, cores[2])


def _gema(t: Tela, cx, cy, r, rampa) -> None:
    t.elipse(cx, cy, r, r, rampa)
    t.p(cx - r * 0.4, cy - r * 0.4, C["branco"])


# ---------------------------------------------------------------- martelo · T ###/.#.
def martelo(t: Tela) -> None:
    """Marreta sísmica: cabeça larga na linha de cima (3 células), cabo na célula de baixo."""
    _haste(t, 21, 26, 12, 27)
    for y in (16, 21):                                         # anéis de couro
        t.ret(21, y, 26, y + 1, C["ameixa"])
    t.ret(20, 27, 27, 30, C["aco"])                            # pomo
    t.ret(20, 27, 27, 27, C["aco_cl"])
    t.ret(20, 30, 27, 30, C["cinza"])
    t.ret(5, 2, 42, 13, C["aco"])                              # cabeça
    t.ret(5, 2, 42, 3, C["aco_cl"])
    t.ret(5, 2, 5, 13, C["branco"])
    t.ret(5, 12, 42, 13, C["cinza"])
    t.ret(42, 2, 42, 13, C["cinza"])
    for x0, x1, cor in ((1, 4, C["cinza"]), (43, 46, C["cinza_esc"])):   # faces de impacto
        t.ret(x0, 3, x1, 12, cor)
        t.ret(x0, 3, x1, 3, C["aco"])
    t.ret(1, 4, 1, 11, C["aco_cl"])
    t.ret(19, 1, 28, 14, C["ouro"])                            # cinta dourada
    t.ret(19, 1, 28, 1, C["amarelo"])
    t.ret(19, 14, 28, 14, C["laranja"])
    t.ret(19, 1, 19, 14, C["amarelo"])
    _gema(t, 23.5, 7.5, 2.6, AZUL)
    for lado in (-1, 1):                                       # runa sísmica: rachaduras de luz
        x = 23.5 + lado * 8
        t.mapa(int(x) - 3, 5, ["y..y...", ".yy.y.y", "......y"] if lado > 0 else ["...y..y", "y.y.yy.", "y......"],
               {"y": C["ciano"]})
    t.mapa(7, 9, ["..c.", "cc.c"], {"c": C["azul_cl"]})
    t.mapa(37, 9, [".c..", "c.cc"], {"c": C["azul_cl"]})


# ---------------------------------------------------------------- besta · T ###/.#.
def besta(t: Tela) -> None:
    """Besta vista de cima: o arco de aço atravessa a linha de cima, a coronha desce no meio."""
    _haste(t, 21, 26, 6, 26)                                   # coronha
    t.ret(20, 22, 27, 30, C["rosa"])
    t.ret(20, 22, 20, 30, C["coral"])
    t.ret(27, 22, 27, 30, C["ameixa"])
    t.ret(20, 30, 27, 30, C["ameixa"])
    t.ret(27, 17, 29, 19, C["aco"])                            # gatilho
    for x in range(2, 46):                                     # arco (prod) curvado
        y = 4 + round(((x - 23.5) / 21.5) ** 2 * 6)
        t.p(x, y, C["aco_cl"])
        t.p(x, y + 1, C["aco"])
        t.p(x, y + 2, C["cinza"])
    t.ret(1, 9, 3, 12, C["ouro"])                              # pontas douradas
    t.ret(44, 9, 46, 12, C["ouro"])
    for pontos in (((3, 12), (17, 14), (22, 16)), ((44, 12), (30, 14), (25, 16))):   # corda puxada
        (xa, ya), (xb, yb), (xc, yc) = pontos                  # dobra antes da célula vazia
        t.linha(xa, ya, xb, yb, C["creme"])
        t.linha(xb, yb, xc, yc, C["creme"])
    t.ret(19, 4, 28, 7, C["cinza"])                            # trava do arco
    t.ret(19, 4, 28, 4, C["aco"])
    t.ret(23, 1, 24, 16, C["coral"])                           # virote engatilhado
    t.mapa(22, 1, [".ww.", "aaaa", ".aa."], {"w": C["branco"], "a": C["aco_cl"]})
    t.ret(22, 14, 25, 15, C["ouro"])
    t.p(23, 11, C["vinho"])


# ---------------------------------------------------------------- machado · L #./##
def machado(t: Tela) -> None:
    """Machado deitado: cabo na linha de baixo, cabeça à esquerda com a lâmina em leque subindo."""
    _haste_h(t, 8, 29, 21, 25)
    for x in (16, 23):
        t.ret(x, 20, x + 1, 26, C["ouro"])
    t.ret(28, 20, 30, 26, C["aco"])                            # ponteira
    t.ret(28, 20, 30, 20, C["aco_cl"])
    for y in range(1, 19):                                     # lâmina: pescoço estreito, fio largo e curvo
        meia = 6.6 if y <= 6 else 6.6 - (y - 6) * 0.33
        topo_fio = lambda x: 1 + round(((x + 0.5 - 7.5) / 6.6) ** 2 * 3)  # noqa: E731
        for x in range(int(7.5 - meia), int(7.5 + meia) + 1):
            if y < topo_fio(x):
                continue
            fio = y - topo_fio(x)
            cor = (C["branco"] if fio == 0 else C["gelo"] if fio == 1 else C["aco_cl"] if x < 7
                   else C["aco"] if x < 12 else C["cinza"])
            t.p(x, y, cor)
    t.linha(2, 9, 4, 15, C["cinza"])                           # chanfro do pescoço
    t.ret(4, 17, 11, 28, C["cinza"])                           # alvado
    t.ret(4, 17, 11, 18, C["aco"])
    t.ret(4, 17, 4, 28, C["aco_cl"])
    t.mapa(5, 27, ["aaaaaa", ".aaaa.", "..aa.."], {"a": C["cinza_esc"]})   # espora de baixo
    t.ret(6, 21, 8, 23, C["cinza_esc"])                        # rebite
    t.p(6, 21, C["aco_cl"])
    t.mapa(10, 4, ["c.", ".c", "cc"], {"c": C["carmim"]})      # sangue no fio


# ---------------------------------------------------------------- lâmina sombria · #./##/#.
def lamina_sombria(t: Tela) -> None:
    """Lâmina ondulada na coluna da esquerda e uma asa de morcego saindo do dorso (célula 1,1)."""
    t.poligono([(13, 20), (22, 16), (30, 17), (27, 22), (30, 26), (24, 25), (26, 30), (18, 27), (12, 28)],
               C["purpura"])                                   # asa
    t.poligono([(13, 20), (22, 16), (30, 17), (24, 20)], C["violeta"])
    for a, b in (((14, 22), (29, 18)), ((14, 24), (28, 26)), ((14, 26), (25, 30))):
        t.linha(*a, *b, C["roxo"])                             # varetas da asa
    t.p(29, 17, C["pink"])
    for y in range(2, 34):                                     # lâmina ondulada
        dx = round(math.sin(y / 3.2) * 1.2)
        largura = 1 if y < 4 else 2 if y < 6 else 4
        for i in range(largura + 1):
            x = 5 + dx + i
            cor = (C["pink"] if i == 0 else C["violeta"] if i == 1 else C["purpura"] if i < largura
                   else C["roxo"])
            t.p(x, y, cor)
    for y in (10, 18, 26):                                     # gotas de veneno
        t.p(9 + round(math.sin(y / 3.2) * 1.2), y, C["lima"])
    t.mapa(1, 33, [".rr.....rr.", "rppr.v.rppr", ".rrpvwvprr.", "...rpvpr..."],
           {"r": C["roxo"], "p": C["purpura"], "v": C["violeta"], "w": C["branco"]})   # guarda
    cabo(t, 5, 8, 37, 43, (C["noite"], C["cinza_esc"]))
    t.elipse(6.5, 45, 2.5, 2, VIOLETA)
    t.p(4, 31, C["lima"])


# ---------------------------------------------------------------- égide · cruz .#./###/.#.
def egide(t: Tela) -> None:
    """Escudo sagrado em cruz: braços de ouro com esmalte azul e um sol no centro."""
    for vertical in (True, False):
        for i in range(2, 46):                                 # braços que alargam nas pontas
            meia = 6 + (1 if i < 6 or i > 41 else 0)
            a, b = 23.5 - meia, 23.5 + meia
            for j in range(int(a), int(b) + 1):
                x, y = (j, i) if vertical else (i, j)
                borda = j in (int(a), int(b)) or i in (2, 45)
                t.p(x, y, C["laranja"] if borda and (j == int(b) or i == 45) else C["amarelo"] if borda
                    else C["ouro"])
    for vertical in (True, False):                             # esmalte azul
        for i in range(5, 43):
            for j in range(20, 28):
                x, y = (j, i) if vertical else (i, j)
                t.p(x, y, C["azul"] if j < 24 else C["anil"])
    for a in range(0, 360, 30):                                # sol com raios
        r = 11 if a % 90 == 0 else 8.5
        t.linha(23.5, 23.5, 23.5 + r * math.cos(math.radians(a)), 23.5 + r * math.sin(math.radians(a)),
                C["amarelo"])
    t.elipse(23.5, 23.5, 5.5, 5.5, OURO)
    t.ret(21, 21, 22, 22, C["branco"])
    for cx, cy, rampa in ((23.5, 5, (C["vinho"], C["carmim"], C["salmao"], C["branco"])), (5, 23.5, AZUL),
                          (42, 23.5, AZUL), (23.5, 42, (C["vinho"], C["carmim"], C["salmao"], C["branco"]))):
        _gema(t, cx, cy, 2.4, rampa)                           # gemas nas pontas


# ---------------------------------------------------------------- cajado e lança · I de 4
def cajado(t: Tela) -> None:
    for y in range(13, 63):                                    # haste torta
        x = 7 + round(math.sin(y / 6) * 0.8)
        t.p(x, y, C["coral"])
        t.p(x + 1, y, C["rosa"])
    for y in (24, 40, 52):
        t.ret(6, y, 9, y, C["ameixa"])
    t.ret(6, 31, 9, 34, C["ouro"])                             # anel dourado com runa
    t.p(7, 32, C["ciano"])
    t.mapa(9, 35, ["v.", "vv", ".v"], {"v": C["verde"]})       # folhinha
    t.mapa(2, 1, [                                             # garra de madeira com cristal
        "..r......r..", ".rc..ww..cr.", ".rc.wcvv.cr.", "rc..wcvvp.cr", "rc.wcvvvpp.cr", "rc..cvvpp.cr",
        ".rc..vpp.cr.", ".rcc.pp.ccr.", "..rcccccccr.", "...rrccccr..", ".....rcr....", ".....rcr....",
    ], {"r": C["rosa"], "c": C["coral"], "w": C["branco"], "v": C["violeta"], "p": C["purpura"]})
    t.p(4, 1, C["ciano"])
    t.p(11, 1, C["ciano"])
    t.ret(7, 61, 8, 62, C["aco"])


def lanca(t: Tela) -> None:
    for y in range(1, 15):                                     # ponta em folha
        meia = round(3.4 * math.sin(math.pi * (y - 0.5) / 15))
        for x in range(8 - meia, 8 + meia + 1):
            cor = (C["branco"] if x == 8 - meia else C["aco_cl"] if x < 8 else C["aco"] if x < 8 + meia
                   else C["cinza"])
            t.p(x, y, cor)
    t.ret(8, 4, 8, 12, C["cinza"])                             # nervura
    t.ret(6, 15, 9, 18, C["cinza"])                            # alvado
    t.ret(6, 15, 9, 15, C["aco"])
    t.ret(7, 19, 8, 62, C["rosa"])                             # haste
    t.ret(7, 19, 7, 62, C["coral"])
    for y in (34, 44):
        t.ret(7, y, 8, y + 2, C["ameixa"])
    t.ret(6, 60, 9, 62, C["aco"])
    t.mapa(3, 17, ["...cc", "..cs.", ".cs..", "cs...", "sc...", "c.s..", "s....", ".s..."],
           {"c": C["carmim"], "s": C["salmao"]})            # fita


# ---------------------------------------------------------------- lâmina do rei · T ###/.#./.#.
def lamina_rei(t: Tela) -> None:
    """Espada real com a ponta para baixo: guarda em asas de ouro na linha de cima, lâmina larga
    descendo pela coluna do meio."""
    lamina_baixo(t, 18, 29, 13, 46, METAL)
    t.ret(22, 15, 25, 42, C["ouro"])                           # sulco dourado
    t.ret(22, 15, 22, 42, C["amarelo"])
    t.mapa(2, 4, [                                             # guarda em asas
        "yy....................................yy..",
        "oyy..................................yyo.",
        "ooyyy..............................yyyoo.",
        ".oooyyyyyy....................yyyyyyooo..",
        "..oooooooooyyyyyyyyyyyyyyyyyyooooooooo...",
        "...lloooooooooooooooooooooooooooooooll...",
        ".....llllloooooooorrrroooooooolllll......",
        "..........lllllllllllllllllllllll........",
    ], {"y": C["amarelo"], "o": C["ouro"], "l": C["laranja"], "r": C["carmim"]})
    _gema(t, 6, 9, 1.8, AZUL)
    _gema(t, 41, 9, 1.8, AZUL)
    cabo(t, 21, 26, 1, 7, (C["vinho"], C["carmim"]))           # empunhadura acima da guarda
    t.ret(21, 4, 26, 4, C["ouro"])
    _gema(t, 23.5, 12, 2.2, (C["vinho"], C["carmim"], C["salmao"], C["branco"]))


def lamina_baixo(t: Tela, x0, x1, topo, base, rampa) -> None:
    """Lâmina vertical com a ponta embaixo (fio claro à esquerda)."""
    for y in range(topo, base + 1):
        recuo = max(0, y - (base - 4))
        a, b = x0 + recuo, x1 - recuo
        if a > b:
            break
        for x in range(a, b + 1):
            frac = (x - x0) / max(1, x1 - x0)
            t.p(x, y, rampa[3] if x == a else rampa[2] if frac < 0.5 else rampa[1] if x < b else rampa[0])


# ---------------------------------------------------------------- garra do dragão · U #.#/###
def garra_dragao(t: Tela) -> None:
    """Manopla de escamas na linha de baixo com duas garras de marfim enormes subindo nos cantos,
    curvadas para dentro como quem vai agarrar."""
    t.ret(3, 18, 44, 28, C["carmim"])                          # dorso da mão
    t.ret(3, 18, 44, 18, C["salmao"])
    t.ret(3, 18, 3, 28, C["salmao"])
    t.ret(44, 18, 44, 28, C["vinho"])
    for x in range(5, 43, 3):                                  # escamas
        for y in (21, 25):
            t.p(x + (y // 2) % 2, y, C["vinho"])
            t.p(x + 1 + (y // 2) % 2, y + 1, C["vinho"])
    t.ret(3, 27, 44, 30, C["ouro"])                            # punho dourado
    t.ret(3, 27, 44, 27, C["amarelo"])
    t.ret(3, 30, 44, 30, C["laranja"])
    _gema(t, 23.5, 22.5, 3.4, VERDE)                           # olho de dragão
    t.ret(23, 20, 24, 25, C["noite"])
    for lado in (-1, 1):                                       # garras grossas, ponta curvada para dentro
        for i in range(18):
            y = 19 - i
            f = i / 17
            centro = (7.5 if lado < 0 else 39.5) + lado * 2 * math.sin(math.pi * f) - lado * 6 * f ** 2
            meia = 4.2 * (1 - f) + 0.4
            for x in range(int(centro - meia), int(centro + meia) + 1):
                rel = (x + 0.5 - (centro - meia)) / (2 * meia)
                cor = C["branco"] if rel < 0.3 else C["creme"] if rel < 0.75 else C["ouro"]
                t.p(x, y, cor)
        base = 7.5 if lado < 0 else 39.5
        t.ret(base - 4, 17, base + 4, 19, C["vinho"])         # dedo grosso onde a garra nasce
    for x in (15, 22, 29):                                     # garrinhas do meio
        t.mapa(x, 15, [".w.", "wwc", "wcc"], {"w": C["branco"], "c": C["creme"]})
    t.mapa(41, 22, ["..y", ".oy", "oyo", ".m."], {"y": C["amarelo"], "o": C["laranja"], "m": C["magenta"]})


# ---------------------------------------------------------------- novas armas
def mangual(t: Tela) -> None:
    """#./##/.# — cabo em cima à esquerda, corrente fazendo a curva no meio e a bola cravejada
    pendurada embaixo à direita."""
    _haste(t, 5, 9, 2, 17)
    for y in (6, 12):
        t.ret(5, y, 9, y + 1, C["ameixa"])
    t.ret(4, 16, 10, 21, C["aco"])                             # ponteira
    t.ret(4, 16, 10, 16, C["aco_cl"])
    t.ret(4, 21, 10, 21, C["cinza"])
    t.ret(4, 1, 10, 2, C["ouro"])
    elos = ((9, 21), (12, 23), (16, 24), (20, 24), (23, 25), (24, 28))
    for i, (x, y) in enumerate(elos):                          # elos alternando de frente e de lado
        if i % 2:
            t.mapa(x, y, [".a.", "a.a", "a.a", ".b."], {"a": C["aco_cl"], "b": C["aco"]})
        else:
            t.mapa(x, y, [".aa.", "a..b", ".bb."], {"a": C["aco_cl"], "b": C["aco"]})
    cx, cy = 24, 38.5
    for a in range(0, 360, 45):                                # espinhos
        dx, dy = math.cos(math.radians(a)), math.sin(math.radians(a))
        t.linha(cx + dx * 4, cy + dy * 4, cx + dx * 7.5, cy + dy * 7.5, C["aco_cl"])
        t.p(cx + dx * 7.5, cy + dy * 7.5, C["branco"])
    t.elipse(cx, cy, 5.8, 5.8, METAL)
    t.ret(19, 38, 29, 38, C["cinza"])
    t.ret(22, 31, 26, 33, C["cinza"])                          # argola da bola


def chicote(t: Tela) -> None:
    """##/.# — cabo na célula de baixo à direita; o laço sobe e se enrola na esquerda de cima."""
    _haste(t, 21, 25, 19, 28, (C["coral"], C["ameixa"], C["noite"]))
    for y in (21, 24, 27):
        t.ret(21, y, 25, y, C["rosa"])
    t.ret(20, 28, 26, 30, C["ouro"])                           # pomo
    t.ret(20, 28, 26, 28, C["amarelo"])
    t.ret(20, 17, 26, 18, C["ouro"])
    pontos = [(23, 17), (25, 13), (26, 8), (24, 4), (20, 2.5), (15, 3), (10, 5), (5, 4), (2.5, 7),
              (3, 11), (7, 12.5), (10, 10), (8, 7.5)]
    for i in range(len(pontos) - 1):                           # laço trançado afinando
        (xa, ya), (xb, yb) = pontos[i], pontos[i + 1]
        grosso = 2 if i < 10 else 1
        t.linha(xa, ya, xb, yb, C["rosa"], grosso)
        t.p(xa, ya, C["salmao"])
    t.linha(8, 7.5, 6, 8, C["creme"])                          # ponta estalando
    t.p(5, 8, C["creme"])
    t.mapa(11, 9, ["y.", ".y"], {"y": C["amarelo"]})
    t.mapa(28, 6, [".", "y"], {"y": C["amarelo"]})
    t.p(13, 13, C["carmim"])


def foice(t: Tela) -> None:
    """##/#./#. — cabo comprido na coluna da esquerda, lâmina curva atravessando a linha de cima."""
    _haste(t, 6, 9, 3, 45, (C["coral"], C["ameixa"], C["noite"]))
    t.ret(9, 25, 13, 27, C["rosa"])                            # manopla do meio
    t.ret(13, 24, 14, 28, C["ameixa"])
    for y in (14, 36):
        t.ret(6, y, 9, y + 1, C["ouro"])
    t.ret(5, 44, 10, 46, C["aco"])
    for x in range(8, 31):                                     # lâmina em arco
        f = (x - 8) / 22
        topo = 2 + round(2.5 * math.sin(math.pi * f) ** 0.7 * (1 - f) + f * 5.5)
        base = topo + max(1, round(8 * (1 - f) ** 0.8))
        for y in range(topo, base + 1):
            cor = (C["branco"] if y == base else C["gelo"] if y == base - 1 else C["aco"] if y > topo + 1
                   else C["cinza"])
            t.p(x, y, cor)
    t.ret(4, 1, 11, 5, C["cinza"])                             # encaixe
    t.ret(4, 1, 11, 1, C["aco"])
    t.p(5, 3, C["violeta"])
    t.p(9, 3, C["violeta"])
    for x, y in ((14, 11), (21, 11), (27, 11)):                # névoa roxa pingando do fio
        t.p(x, y + 1, C["violeta"])


def arco_longo(t: Tela) -> None:
    for y in range(2, 62):
        x = 11.5 - 7 * math.sin(math.pi * (y - 2) / 59)
        t.p(x, y, C["ameixa"])
        t.p(x + 1, y, C["noite"])
        t.p(x - 1, y, C["rosa"] if 12 < y < 50 else C["ameixa"])
    t.ret(12, 3, 12, 60, C["creme"])                           # corda
    t.ret(3, 27, 6, 36, C["verde_esc"])                        # empunhadura de couro verde
    for y in (28, 31, 34):
        t.ret(3, y, 6, y, C["verde"])
    t.ret(2, 26, 7, 26, C["ouro"])
    t.ret(2, 37, 7, 37, C["ouro"])
    t.mapa(10, 1, ["yoo", ".o.", ".v."], {"y": C["amarelo"], "o": C["ouro"], "v": C["verde_cl"]})
    t.mapa(10, 60, [".v.", ".o.", "yoo"], {"y": C["amarelo"], "o": C["ouro"], "v": C["verde_cl"]})
    t.mapa(7, 13, ["v.", "vv", ".v"], {"v": C["verde_cl"]})    # folhas entalhadas
    t.mapa(7, 47, [".v", "vv", "v."], {"v": C["verde_cl"]})


def adagas_de_arremesso(t: Tela) -> None:
    """Três facas de arremesso em leque, com argola no pomo."""
    for ang, (bx, by) in ((-35, (5, 13)), (0, (8, 13)), (35, (11, 13))):
        a = math.radians(ang - 90)
        dx, dy = math.cos(a), math.sin(a)
        for i in range(2, 11):                                 # lâmina
            x, y = bx + dx * i, by + dy * i
            t.p(x, y, C["aco_cl"] if i < 10 else C["branco"])
            t.p(x + (1 if ang <= 0 else -1) * abs(dy) * 0.9, y + abs(dx) * 0.9, C["aco"])
        t.p(bx + dx, by + dy, C["ameixa"])
        t.p(bx, by, C["ameixa"])
    t.ret(4, 12, 12, 12, C["cinza"])                           # amarra
    t.mapa(6, 13, ["ooooo", "o...o"], {"o": C["ouro"]})        # argolas


def tridente(t: Tela) -> None:
    """#.#/###/.#. — dentes de fora sobem nos cantos, travessa curva no meio, haste embaixo."""
    _haste(t, 22, 25, 28, 46, (C["aco_cl"], C["teal"], C["noite"]))
    for y in (34, 40):
        t.ret(22, y, 25, y + 1, C["ouro"])
    for x in range(4, 44):                                     # travessa em U
        y = 26 - round(((x - 23.5) / 19.5) ** 2 * 6)
        t.ret(x, y - 2, x, y + 1, C["ouro"])
        t.p(x, y - 2, C["amarelo"])
        t.p(x, y + 1, C["laranja"])
    for x0 in (5, 40):                                         # dentes de fora
        t.ret(x0, 3, x0 + 2, 20, C["aco_cl"])
        t.ret(x0, 3, x0, 20, C["branco"])
        t.ret(x0 + 2, 3, x0 + 2, 20, C["aco"])
        lado = -1 if x0 < 20 else 1                            # farpa voltada para fora
        t.mapa(x0 - 2 if lado < 0 else x0 + 2, 6, ["a.a", ".a."],
               {"a": C["aco_cl"]})
        t.mapa(x0, 1, [".w.", "waw"], {"w": C["branco"], "a": C["aco_cl"]})
    t.ret(22, 18, 25, 25, C["aco_cl"])                         # dente do meio (curto)
    t.ret(22, 18, 22, 25, C["branco"])
    t.mapa(22, 17, [".ww."], {"w": C["branco"]})
    _gema(t, 23.5, 27, 2.4, (C["teal"], C["azul_cl"], C["ciano"], C["menta"]))
    for x, y in ((9, 30), (36, 30), (13, 29)):                 # gotas do mar
        t.p(x, y, C["azul_cl"])


def maca_estrela(t: Tela) -> None:
    """##/.# — cabo na diagonal saindo da célula de baixo, bola de espinhos no alto à esquerda."""
    t.linha(27, 29, 17, 13, C["rosa"], 3)                      # cabo
    t.linha(26, 29, 16, 13, C["coral"])
    for (x, y) in ((24, 24), (21, 19)):
        t.mapa(x - 1, y - 1, ["oo.", "ooo", ".oo"], {"o": C["ouro"]})
    t.mapa(25, 27, ["aaa", "aaaa", ".aaa"], {"a": C["aco"]})    # pomo
    cx, cy = 12.5, 8.5
    for a in range(0, 360, 45):
        dx, dy = math.cos(math.radians(a + 22)), math.sin(math.radians(a + 22))
        t.linha(cx + dx * 4, cy + dy * 4, cx + dx * 7.5, cy + dy * 7.5, C["aco_cl"])
        t.p(cx + dx * 7.5, cy + dy * 7.5, C["branco"])
    t.elipse(cx, cy, 5, 5, METAL)
    t.ret(8, 9, 17, 9, C["ouro"])                              # cinta
    t.ret(8, 10, 17, 10, C["laranja"])
    t.mapa(23, 2, ["y.y", ".y.", "y.y"], {"y": C["amarelo"]})  # estrelinha de atordoar
