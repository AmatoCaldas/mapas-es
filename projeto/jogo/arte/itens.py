"""Pincel e paleta dos ícones de item do MAPAS, desenhados em código na paleta do Tiny Tactics.

Aqui ficam a paleta (33 cores do pack), as rampas, a `Tela` com primitivas de pixel art e os
desenhos que não mudaram de forma da v2 para a v3 (pergaminhos, frascos, ervas, munição,
tesouros 1×1, espada, adaga, arco curto, manto e as defesas retangulares).
Os desenhos novos e os que ganharam forma de Tetris estão em itens_armas.py e itens_magia.py;
o gerador da v3 (máscara da forma, verificação e prancha) é itens_v3.py.

Uso: python itens.py   (= python itens_v3.py; também é o módulo de pincel de mundo.py e ui.py)
"""
from __future__ import annotations

import math
import os
import sys

from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from pixel import CONTORNO  # noqa: E402

ASSETS = os.path.join(os.path.dirname(AQUI), "cliente", "public", "assets")
DESTINO = os.path.join(ASSETS, "itens")
CELULA = 16

# ---------------------------------------------------------------- paleta (as 33 cores do pack)
C = {
    "teal": (0, 117, 133), "verde_esc": (0, 171, 86), "azul_cl": (8, 195, 238), "ciano": (49, 223, 223),
    "verde": (53, 205, 98), "contorno": CONTORNO, "azul": (67, 148, 214), "anil": (69, 94, 177),
    "noite": (71, 37, 93), "roxo": (78, 24, 104), "cinza_esc": (78, 72, 131), "verde_cl": (85, 220, 52),
    "cinza": (107, 106, 156), "aco": (116, 145, 174), "ameixa": (125, 66, 110), "aco_cl": (132, 189, 195),
    "purpura": (138, 12, 134), "vinho": (168, 13, 112), "gelo": (168, 227, 209), "lima": (169, 224, 48),
    "rosa": (175, 65, 125), "violeta": (177, 61, 255), "magenta": (201, 18, 110), "menta": (215, 239, 198),
    "pink": (217, 44, 190), "coral": (217, 85, 114), "carmim": (242, 24, 108), "laranja": (242, 119, 70),
    "salmao": (242, 148, 133), "ouro": (245, 161, 58), "amarelo": (250, 213, 47), "creme": (250, 225, 170),
    "branco": (250, 241, 227),
}
PALETA = frozenset(C.values())

# Rampas (escura, média, clara, brilho) — luz de cima-esquerda, como o pack.
METAL = (C["cinza"], C["aco"], C["aco_cl"], C["branco"])
OURO = (C["laranja"], C["ouro"], C["amarelo"], C["branco"])
MADEIRA = (C["ameixa"], C["rosa"], C["coral"], C["laranja"])
VERMELHO = (C["vinho"], C["carmim"], C["salmao"], C["branco"])
VERDE = (C["verde_esc"], C["verde"], C["verde_cl"], C["lima"])
AZUL = (C["anil"], C["azul"], C["azul_cl"], C["ciano"])
VIOLETA = (C["roxo"], C["purpura"], C["violeta"], C["pink"])
GELO = (C["aco"], C["aco_cl"], C["gelo"], C["branco"])
ESCURO = (C["noite"], C["cinza_esc"], C["cinza"], C["aco"])
PERGAMINHO = (C["ouro"], C["creme"], C["branco"], C["branco"])

RARIDADE_BRILHOS = {"COMUM": 0, "INCOMUM": 0, "RARO": 1, "EPICO": 2, "LENDARIO": 3}


# ---------------------------------------------------------------- pincel
class Tela:
    """Tela RGBA de qualquer tamanho com primitivas de pixel art (sem antisserrilhado)."""

    def __init__(self, largura: int, altura: int):
        self.img = Image.new("RGBA", (largura, altura))
        self.px = self.img.load()
        self.w, self.h = largura, altura

    def p(self, x, y, cor, alfa: int = 255) -> None:
        x, y = int(round(x)), int(round(y))
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[x, y] = tuple(cor[:3]) + (alfa,)

    def ret(self, x0, y0, x1, y1, cor) -> None:
        for y in range(int(y0), int(y1) + 1):
            for x in range(int(x0), int(x1) + 1):
                self.p(x, y, cor)

    def linha(self, x0, y0, x1, y1, cor, espessura: int = 1) -> None:
        n = int(max(abs(x1 - x0), abs(y1 - y0))) or 1
        for i in range(n + 1):
            x, y = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
            for k in range(espessura):
                self.p(x + (k if abs(y1 - y0) >= abs(x1 - x0) else 0),
                       y + (k if abs(y1 - y0) < abs(x1 - x0) else 0), cor)

    def poligono(self, pontos, cor) -> None:
        """Preenche pelo centro do pixel (regra par-ímpar)."""
        xs, ys = [p[0] for p in pontos], [p[1] for p in pontos]
        for y in range(max(0, int(min(ys))), min(self.h, int(max(ys)) + 1)):
            for x in range(max(0, int(min(xs))), min(self.w, int(max(xs)) + 1)):
                if _dentro(x + 0.5, y + 0.5, pontos):
                    self.p(x, y, cor)

    def elipse(self, cx, cy, rx, ry, rampa, luz: bool = True) -> None:
        """Elipse preenchida e sombreada com luz de cima-esquerda (mesma regra dos personagens)."""
        for y in range(max(0, int(cy - ry) - 1), min(self.h, int(cy + ry) + 2)):
            for x in range(max(0, int(cx - rx) - 1), min(self.w, int(cx + rx) + 2)):
                nx, ny = (x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry
                d = nx * nx + ny * ny
                if d > 1:
                    continue
                if not luz:
                    self.p(x, y, rampa[1])
                    continue
                l = -0.6 * nx - 0.8 * ny
                tom = 0 if d > 0.6 and l < -0.1 else 3 if l > 0.55 and d > 0.15 else 2 if l > 0.05 else 1
                self.p(x, y, rampa[tom])

    def mapa(self, x0, y0, linhas, cores) -> None:
        """Desenha um bitmap em texto: cada caractere é uma chave de `cores` ('.' = nada)."""
        for dy, linha in enumerate(linhas):
            for dx, ch in enumerate(linha):
                if ch in cores:
                    self.p(x0 + dx, y0 + dy, cores[ch])

    def opaco(self, x, y) -> bool:
        return 0 <= x < self.w and 0 <= y < self.h and self.px[x, y][3] > 0


def _dentro(x, y, pts) -> bool:
    dentro, j = False, len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            dentro = not dentro
        j = i
    return dentro


def brilho(t: Tela, x: int, y: int) -> None:
    """Estrelinha 3×3 (cruz) — desenhada depois do contorno, para cintilar sobre o fundo."""
    t.p(x, y, C["branco"])
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        t.p(x + dx, y + dy, C["amarelo"])


def faixa_vertical(t: Tela, x0, x1, y0, y1, rampa) -> None:
    """Retângulo sombreado em colunas: borda esquerda clara, direita escura (cilindro)."""
    for x in range(x0, x1 + 1):
        frac = (x - x0) / max(1, x1 - x0)
        cor = rampa[3] if frac == 0 and x1 - x0 >= 3 else rampa[2] if frac < 0.4 else rampa[1] if frac < 0.8 else rampa[0]
        t.ret(x, y0, x, y1, cor)


def faixa_horizontal(t: Tela, x0, x1, y0, y1, rampa) -> None:
    for y in range(y0, y1 + 1):
        frac = (y - y0) / max(1, y1 - y0)
        cor = rampa[2] if frac < 0.34 else rampa[1] if frac < 0.75 else rampa[0]
        t.ret(x0, y, x1, y, cor)


# ---------------------------------------------------------------- pergaminhos (1×1)
SIMBOLOS = {
    "gelo": (["...a...", ".a.b.a.", "..bcb..", "abcccba", "..bcb..", ".a.b.a.", "...a..."],
             {"a": C["azul"], "b": C["azul_cl"], "c": C["branco"]}, AZUL),
    "fogo": (["...m...", "..mo...", "..moom.", ".mooym.", ".moyyom", ".moyyom", "..mmmm."],
             {"m": C["magenta"], "o": C["laranja"], "y": C["amarelo"]}, VERMELHO),
    "raio": (["....kk.", "...kyk.", "..kyk..", ".kyyyk.", "..kyk..", ".kyk...", ".kk...."],
             {"k": C["ameixa"], "y": C["amarelo"]}, OURO),
    "pedras": (["..dd...", ".dlad..", ".dagd..", "..dd.dd", ".dd.dla", "dlad.dg", "dagd.dd"],
               {"d": C["cinza_esc"], "l": C["aco_cl"], "a": C["aco"], "g": C["cinza"]}, METAL),
    "vento": (["tttt...", "....t..", ".bbb.t.", "b...bt.", ".bb..b.", "...bb..", "ttttt.."],
              {"t": C["teal"], "b": C["azul_cl"]}, GELO),
    "muralha": (["ddddddd", "dlad.la", "ddddddd", "ad.ladd", "ddddddd", "dlad.la", "ddddddd"],
                {"d": C["cinza_esc"], "l": C["aco_cl"], "a": C["aco"]}, METAL),
    "barreira": (["..vvv..", ".v...v.", "v..w..v", "v.wpw.v", "v..w..v", ".v...v.", "..vvv.."],
                 {"v": C["violeta"], "w": C["branco"], "p": C["pink"]}, VIOLETA),
    "bencao": (["...y...", "..yoy..", "yyowoyy", ".owwwo.", "yyowoyy", "..yoy..", "...y..."],
               {"y": C["amarelo"], "o": C["ouro"], "w": C["branco"]}, OURO),
    "canto": (["...gggg", "...gvvg", "...g..g", "...g..g", ".ggg.gg", "gggvggg", ".g...g."],
              {"g": C["verde_esc"], "v": C["verde_cl"]}, VERDE),
}


def rolo(t: Tela, linhas, cores, fita, simbolo_y: int = 4) -> None:
    """Pergaminho aberto da altura da tela (16 ou 32 px) com o símbolo em `linhas` e selo de cera."""
    base = t.h - 4
    t.ret(3, 3, 12, base, C["creme"])                   # folha
    t.ret(3, 3, 3, base, C["branco"])
    t.ret(12, 3, 12, base, C["ouro"])
    for y0 in (1, base):                                # rolos de cima e de baixo
        t.ret(2, y0, 13, y0, C["branco"])
        t.ret(2, y0 + 1, 13, y0 + 1, C["ouro"])
        t.ret(1, y0, 1, y0 + 1, C["coral"])
        t.ret(14, y0, 14, y0 + 1, C["coral"])
    t.mapa(4, simbolo_y, linhas, cores)                 # símbolo do elemento
    t.ret(10, base + 1, 10, base + 3, fita[1])          # fita do selo
    t.ret(13, base + 1, 13, base + 3, fita[0])
    t.elipse(11.5, base + 0.5, 2.6, 2.6, fita)          # selo de cera
    t.p(11, base, fita[3])


def pergaminho(t: Tela, elemento: str) -> None:
    rolo(t, *SIMBOLOS[elemento])


# ---------------------------------------------------------------- frascos e ervas
def frasco_redondo(t: Tela, cx, cy, r, liquido, nivel: float, rolha=MADEIRA) -> None:
    """Frasco de vidro redondo com gargalo; `nivel` 0–1 é quanto do corpo tem líquido."""
    topo = cy - r
    t.ret(cx - 1.5, topo - 5, cx + 0.5, topo - 4, rolha[2])            # rolha
    t.ret(cx - 1.5, topo - 3, cx + 0.5, topo - 3, rolha[1])
    t.ret(cx - 1.5, topo - 2, cx + 0.5, topo, GELO[1])                 # gargalo
    t.elipse(cx, cy, r, r, GELO)                                       # vidro
    linha_liq = cy + r - 2 * r * nivel
    for y in range(int(cy - r), int(cy + r) + 1):
        for x in range(int(cx - r), int(cx + r) + 1):
            nx, ny = (x + 0.5 - cx) / (r - 0.6), (y + 0.5 - cy) / (r - 0.6)
            if nx * nx + ny * ny <= 1 and y >= linha_liq:
                tom = 2 if y < linha_liq + 1.5 else 0 if nx > 0.45 or ny > 0.65 else 1
                t.p(x, y, liquido[tom])
    t.p(cx - r * 0.45, cy - r * 0.45, C["branco"])                     # reflexo do vidro
    t.p(cx - r * 0.45, cy - r * 0.45 + 1, C["branco"])
    t.p(cx + r * 0.3, cy + r * 0.25, liquido[3])                       # bolha brilhando


def pocao_vida(t: Tela) -> None:
    t.ret(6, 2, 9, 4, MADEIRA[2])
    t.ret(6, 4, 9, 4, MADEIRA[0])
    t.ret(5, 5, 10, 5, GELO[2])
    t.ret(6, 6, 9, 10, GELO[1])
    t.ret(6, 6, 6, 10, GELO[3])
    t.elipse(7.5, 20.5, 6.5, 9, GELO, luz=False)                  # vidro
    liquido = (C["vinho"], C["carmim"], C["salmao"], C["salmao"])
    for y in range(14, 30):                                       # líquido até o ombro
        for x in range(1, 15):
            nx, ny = (x + 0.5 - 7.5) / 5.4, (y + 0.5 - 20.8) / 7.8
            if nx * nx + ny * ny <= 1:
                tom = 2 if y == 14 else 0 if nx > 0.5 or ny > 0.7 else 1
                t.p(x, y, liquido[tom])
    t.mapa(5, 18, [".c.c.", "cwccc", "ccccc", ".ccc.", "..c.."], {"c": C["creme"], "w": C["branco"]})
    t.ret(3, 15, 3, 20, C["branco"])                              # reflexo
    t.p(4, 13, C["branco"])
    for x, y in ((10, 25), (9, 27), (11, 22)):
        t.p(x, y, C["salmao"])


def pocao_grande(t: Tela) -> None:
    t.ret(5, 1, 10, 3, MADEIRA[2])
    t.ret(5, 3, 10, 3, MADEIRA[0])
    t.ret(6, 4, 9, 6, GELO[1])
    t.ret(6, 4, 6, 6, GELO[3])
    t.ret(2, 8, 13, 29, GELO[1])
    t.ret(3, 7, 12, 7, GELO[1])
    t.ret(3, 30, 12, 30, GELO[0])
    faixa_vertical(t, 3, 12, 10, 29, VERMELHO)
    t.ret(3, 10, 12, 10, C["salmao"])
    t.ret(3, 16, 12, 22, C["creme"])                       # rótulo
    t.ret(3, 22, 12, 22, C["ouro"])
    t.mapa(5, 17, ["..rr..", "rrrrrr", "rrrrrr", "..rr.."], {"r": C["carmim"]})
    t.ret(2, 8, 2, 14, C["branco"])
    t.ret(2, 24, 2, 28, C["branco"])
    for x, y in ((10, 12), (9, 26), (11, 27)):
        t.p(x, y, C["salmao"])


def mistura(t: Tela, liquido, folha_cor) -> None:
    frasco_redondo(t, 7.5, 10, 4.6, liquido, 0.8)
    t.mapa(9, 1, [".ff", "ff.", "f.."], {"f": folha_cor})                 # folhinha na rolha


def antidoto(t: Tela) -> None:
    t.ret(6, 1, 9, 2, MADEIRA[2])
    t.ret(6, 3, 9, 3, MADEIRA[0])
    t.ret(5, 4, 10, 13, GELO[1])
    t.ret(5, 14, 10, 14, GELO[0])
    faixa_vertical(t, 6, 9, 6, 13, (C["teal"], C["ciano"], C["menta"], C["branco"]))
    t.ret(6, 6, 9, 6, C["menta"])
    t.mapa(6, 8, [".ww.", "wwww", ".ww."], {"w": C["branco"]})            # cruz de cura
    t.ret(5, 4, 5, 12, C["branco"])


def orvalho(t: Tela) -> None:
    t.mapa(2, 1, [
        "....a....", "....a....", "...aba...", "...abba..", "..abbcba.", ".abbcccba",
        ".abwcccba", ".abwwcbba", ".abbbbbba", "..abbbba.", "...aaaa..",
    ], {"a": C["azul"], "b": C["azul_cl"], "c": C["ciano"], "w": C["branco"]})
    t.mapa(11, 10, [".a.", "aba", "aca", ".a."], {"a": C["azul"], "b": C["branco"], "c": C["azul_cl"]})
    t.mapa(2, 12, [".a", "ab"], {"a": C["azul"], "b": C["ciano"]})


def cha(t: Tela) -> None:
    t.mapa(4, 1, [".w..w", "w..w.", ".w..w", "..w.."], {"w": C["menta"]})   # vapor
    t.ret(2, 7, 11, 7, C["branco"])
    t.ret(3, 7, 10, 7, C["verde_cl"])
    t.ret(3, 8, 10, 8, C["verde"])
    t.ret(2, 8, 2, 12, C["branco"])
    t.ret(3, 9, 10, 12, C["creme"])
    t.ret(11, 8, 11, 12, C["ouro"])
    t.ret(3, 10, 10, 10, C["verde_esc"])                              # faixa pintada
    t.mapa(12, 8, ["aa", ".a", "aa"], {"a": C["creme"]})              # asa
    t.ret(3, 13, 10, 13, C["ouro"])
    t.ret(1, 14, 13, 14, C["creme"])                                  # pires
    t.ret(2, 15, 12, 15, C["ouro"])


def erva(t: Tela, rampa) -> None:
    escura, media, clara, brilho_ = rampa
    t.linha(8, 14, 8, 5, C["verde_esc"])                               # caule
    t.linha(8, 14, 6, 15, C["verde_esc"])
    for (x, y, lado) in ((8, 9, -1), (8, 11, 1), (8, 6, 1), (8, 12, -1)):
        if lado < 0:
            t.mapa(x - 6, y - 2, ["..mmm.", ".mccmm", "mcbcm.", "emme.."],
                   {"m": media, "c": clara, "b": brilho_, "e": escura})
        else:
            t.mapa(x + 1, y - 2, [".mmm..", "mmccm.", ".mcbcm", "..emme"],
                   {"m": media, "c": clara, "b": brilho_, "e": escura})
    t.mapa(6, 1, [".m.", "mcm", "mme"], {"m": media, "c": clara, "e": escura})


# ---------------------------------------------------------------- munição (feixes)
def feixe(t: Tela, ponta, pena, haste=C["coral"], curta: bool = False, grossa: bool = False) -> None:
    """Três projéteis diagonais amarrados; `ponta(t, x, y)` desenha a ponta no topo-direita."""
    comp = 6 if curta else 9
    for o in (-2, 0, 2):
        x0, y0 = 3 + o, 13 + o
        x1, y1 = x0 + comp, y0 - comp
        t.linha(x0, y0, x1, y1, haste)
        if grossa:
            t.linha(x0 + 1, y0, x1 + 1, y1, C["ameixa"])
        t.p(x0 - 1, y0, pena)                                          # penas
        t.p(x0, y0 + 1, pena)
        t.p(x0 - 1, y0 + 1, pena)
        ponta(t, x1, y1)
    meio = 3 + comp // 2
    t.linha(meio - 3, 13 - comp // 2 - 3, meio + 3, 13 - comp // 2 + 3, C["ouro"])   # amarra


def _ponta_aco(t, x, y):
    t.mapa(x - 1, y - 2, ["..w", ".ab", "aa."], {"w": C["branco"], "a": C["aco_cl"], "b": C["aco"]})


def _ponta_ouro(t, x, y):
    t.mapa(x - 1, y - 2, ["..w", ".ay", "aa."], {"w": C["branco"], "a": C["ouro"], "y": C["amarelo"]})


def _ponta_fogo(t, x, y):
    t.mapa(x - 1, y - 3, ["..m.", ".myo", "moy.", "oo.."],
           {"m": C["magenta"], "o": C["laranja"], "y": C["amarelo"]})


def _ponta_gelo(t, x, y):
    t.mapa(x - 1, y - 3, ["...w", ".cbc", "cbw.", "cc.."], {"w": C["branco"], "c": C["azul_cl"], "b": C["gelo"]})


def _ponta_virote(t, x, y):
    t.mapa(x - 1, y - 2, [".aw", "aab", "ab."], {"w": C["branco"], "a": C["aco_cl"], "b": C["cinza"]})


def cristal_mana(t: Tela) -> None:
    t.mapa(1, 1, [
        "......wv......", ".....wvpv.....", ".....wvpv.....", "..c..vvpv.....", ".ccc.vvpv..b..",
        ".cwc.vvpp.bbb.", ".cwcpvvpp.bwb.", "ccwcpvvpvbbwbb", "ccccpvvppbbbbb", "ccccpvvppbbbbb",
        ".tttproopptt..", "..ttprrrppt...", "....rrrrr.....",
    ], {"w": C["branco"], "v": C["violeta"], "p": C["purpura"], "c": C["ciano"], "t": C["teal"],
        "b": C["pink"], "r": C["roxo"], "o": C["noite"]})


# ---------------------------------------------------------------- bombas e tesouros (1×1)
def bomba(t: Tela) -> None:
    t.elipse(7, 10, 5.5, 5.5, ESCURO)
    t.ret(9, 3, 11, 5, METAL[1])
    t.ret(9, 3, 11, 3, METAL[2])
    t.mapa(11, 0, ["y.w", ".oy", "o.."], {"y": C["amarelo"], "o": C["laranja"], "w": C["branco"]})
    t.p(4, 7, C["branco"])
    t.p(5, 7, C["aco_cl"])


def polvora(t: Tela) -> None:
    t.mapa(1, 1, [
        "....cc.....", "...cttc....", "...cddc....", "..oooooo...", ".occoooool.", "occooooooll",
        "ocoooooooll", "ooooooooll.", "oooooooolll", ".ooooooll..", "..llllll...",
    ], {"c": C["creme"], "t": C["coral"], "o": C["ouro"], "l": C["laranja"], "d": C["noite"]})
    t.mapa(8, 11, ["....n...", "..nnsn..", ".nsnnnn.", "nnnnnnnn"],
           {"n": C["noite"], "s": C["cinza"]})                     # pólvora derramada


def moedas(t: Tela) -> None:
    ouro = {"y": C["amarelo"], "o": C["ouro"], "l": C["laranja"], "w": C["branco"]}
    t.mapa(1, 2, [".yyyyy.", "ywwyyyy", "ooooooo", "lllllll", "ooooooo", "lllllll",
                  "ooooooo", "lllllll", "ooooooo", "lllllll"], ouro)          # pilha
    t.mapa(7, 4, ["..yyyy..", ".ywwyyo.", "ywyyyyoo", "ywyollyo", "yyyolyoo", "yyyyoool",
                  ".ooooll.", "..llll.."], ouro)                               # moeda de frente
    t.mapa(2, 11, [".yyyyyy.", "ywwyyyyo", ".llllll."], ouro)                 # moeda deitada


def rubi(t: Tela) -> None:
    t.mapa(1, 2, [
        "...vvvvvvvv...", "..vsswssccmv..", ".vsswsscccmmv.", "vvvvvvvvvvvvvv", "vccsscccccmmmv",
        ".vccsccccmmmv.", "..vcccccmmmv..", "...vccccmmv...", "....vccmmv....", ".....vcmv.....",
        "......vv......",
    ], {"v": C["vinho"], "s": C["salmao"], "w": C["branco"], "c": C["carmim"], "m": C["magenta"]})


# ---------------------------------------------------------------- armas 1×2 e 1×3
def lamina(t: Tela, x0, x1, topo, base, rampa, ponta=2) -> None:
    """Lâmina vertical com fio claro à esquerda e ponta afinando nas `ponta` linhas de cima."""
    for y in range(topo, base + 1):
        recuo = max(0, ponta - (y - topo))
        a, b = x0 + recuo // 2 + (recuo % 2), x1 - recuo // 2
        if y == topo:
            a = b = (x0 + x1) // 2
        for x in range(a, b + 1):
            frac = (x - x0) / max(1, x1 - x0)
            cor = rampa[3] if x == a else rampa[2] if frac < 0.5 else rampa[1] if x < b else rampa[0]
            t.p(x, y, cor)


def cabo(t: Tela, x0, x1, y0, y1, cores=(C["ameixa"], C["rosa"])) -> None:
    for y in range(y0, y1 + 1):
        t.ret(x0, y, x1, y, cores[(y - y0) % 2])
        t.p(x0, y, cores[1] if (y - y0) % 2 else C["coral"])


def espada(t: Tela) -> None:
    lamina(t, 6, 9, 1, 33, METAL, ponta=3)
    t.ret(7, 7, 7, 30, C["aco"])                               # sulco
    t.ret(2, 34, 13, 36, C["aco"])                             # guarda
    t.ret(2, 34, 13, 34, C["aco_cl"])
    t.ret(2, 36, 13, 36, C["cinza"])
    cabo(t, 6, 9, 37, 43)
    t.elipse(7.5, 45, 2.6, 2, METAL)


def adaga(t: Tela) -> None:
    lamina(t, 6, 9, 2, 18, METAL, ponta=3)
    t.ret(9, 6, 9, 10, C["carmim"])                            # fio ensanguentado
    t.p(9, 12, C["carmim"])
    t.p(10, 13, C["vinho"])
    t.ret(3, 19, 12, 20, C["aco"])
    t.ret(3, 19, 12, 19, C["aco_cl"])
    t.p(3, 20, C["cinza"])
    t.p(12, 20, C["cinza"])
    cabo(t, 6, 9, 21, 27)
    t.elipse(7.5, 29, 2.3, 1.8, METAL)


def arco_curto(t: Tela) -> None:
    for y in range(2, 46):
        x = 11 - 6.5 * math.sin(math.pi * (y - 2) / 43)
        t.p(x, y, C["coral"])
        t.p(x + 1, y, C["rosa"])
        t.p(x - 1, y, C["laranja"] if 10 < y < 37 else C["coral"])
    t.ret(12, 3, 12, 44, C["creme"])                           # corda
    t.ret(3, 21, 6, 26, C["ameixa"])                           # empunhadura
    t.ret(3, 22, 6, 22, C["rosa"])
    t.ret(3, 24, 6, 24, C["rosa"])
    t.mapa(10, 1, ["ooo", ".o."], {"o": C["ouro"]})
    t.mapa(10, 45, [".o.", "ooo"], {"o": C["ouro"]})


def manto(t: Tela) -> None:
    t.poligono([(7.5, 1), (12.5, 5), (13, 11), (15, 30.5), (0.5, 30.5), (2.5, 11), (3, 5)], C["aco"])
    t.poligono([(7.5, 2), (11.5, 5.5), (12, 11), (8, 9)], C["aco_cl"])
    t.poligono([(7.5, 4), (10.5, 7), (10, 11), (5, 11), (4.5, 7)], C["noite"])  # rosto na sombra
    t.p(6, 8, C["ciano"])                                      # olhos na névoa
    t.p(9, 8, C["ciano"])
    for x in (4, 8, 11):                                       # dobras
        t.linha(x, 13, x - 1 if x < 8 else x + 1, 29, C["cinza"])
    t.ret(3, 12, 12, 12, C["gelo"])
    t.ret(7, 13, 8, 14, C["ouro"])                             # broche
    t.mapa(0, 25, ["m..m...mm..m..m.", "mmmmm.mmmmmmmmm.", ".mmmmmmmmmmmmmmm"], {"m": C["menta"]})


# ---------------------------------------------------------------- armas 2×2 e 2×3
def escudo_carvalho(t: Tela) -> None:
    t.elipse(15.5, 15.5, 14, 14, METAL)                         # aro
    t.elipse(15.5, 15.5, 11.6, 11.6, MADEIRA, luz=False)
    for x in (8, 12, 16, 20, 24):                               # tábuas
        for y in range(4, 28):
            if (x + 0.5 - 15.5) ** 2 + (y + 0.5 - 15.5) ** 2 < 11.6 ** 2:
                t.p(x, y, C["ameixa"])
                t.p(x + 1, y, C["coral"])
    t.elipse(15.5, 15.5, 4.2, 4.2, METAL)                       # umbo
    for a in range(0, 360, 45):                                 # rebites
        t.p(15.5 + 12.8 * math.cos(math.radians(a)), 15.5 + 12.8 * math.sin(math.radians(a)), C["cinza_esc"])


def escudo_torre(t: Tela) -> None:
    t.poligono([(2, 5), (8, 1.5), (23, 1.5), (29, 5), (29, 44), (16, 46.5), (2, 44)], C["aco"])
    t.poligono([(4, 6), (9, 3.5), (22, 3.5), (27, 6), (27, 42.5), (16, 44.5), (4, 42.5)], C["purpura"])
    t.poligono([(4, 6), (9, 3.5), (15, 3.5), (15, 44), (4, 42.5)], C["violeta"])
    t.ret(2, 5, 2, 43, C["aco_cl"])
    t.ret(14, 4, 17, 44, C["ouro"])                             # cruz dourada
    t.ret(4, 18, 27, 21, C["ouro"])
    t.ret(14, 4, 14, 44, C["amarelo"])
    t.ret(4, 18, 27, 18, C["amarelo"])
    t.ret(17, 4, 17, 44, C["laranja"])
    t.ret(4, 21, 27, 21, C["laranja"])
    t.elipse(15.5, 19.5, 3.3, 3.3, VIOLETA)
    t.p(14, 18, C["branco"])
    for x, y in ((6, 8), (25, 8), (6, 39), (25, 39), (6, 28), (25, 28)):
        t.p(x, y, C["aco_cl"])
        t.p(x + 1, y + 1, C["cinza_esc"])


def armadura(t: Tela) -> None:
    t.ret(9, 33, 22, 44, C["anil"])                             # saia de malha
    for y in range(34, 45, 2):
        for x in range(9 + (y // 2) % 2, 23, 2):
            t.p(x, y, C["azul"])
    for x0 in (8, 13, 18):                                      # tassets
        t.ret(x0, 33, x0 + 4, 40, C["aco"])
        t.ret(x0, 33, x0, 40, C["aco_cl"])
        t.ret(x0, 40, x0 + 4, 40, C["cinza"])
    t.poligono([(7, 5), (12, 4), (15.5, 8), (20, 4), (25, 5), (25, 22), (22, 31), (10, 31), (7, 22)], C["aco"])
    t.poligono([(7, 5), (12, 4), (15.5, 8), (15.5, 31), (10, 31), (7, 22)], C["aco_cl"])
    t.linha(15.5, 9, 15.5, 30, C["cinza"])                      # quilha
    t.linha(9, 13, 13, 15, C["branco"])
    t.ret(10, 24, 22, 24, C["cinza"])
    t.ret(10, 28, 22, 28, C["cinza"])
    t.poligono([(12, 4), (15.5, 8), (20, 4)], C["anil"])        # gola
    t.ret(8, 31, 24, 32, C["ouro"])                             # cinto
    t.ret(8, 31, 24, 31, C["amarelo"])
    t.ret(14, 31, 17, 32, C["laranja"])
    for cx in (5, 26.5):                                        # ombreiras
        t.elipse(cx, 9, 5, 5.5, METAL)
        t.ret(cx - 4, 13, cx + 4, 13, C["cinza"])
    t.p(4, 6, C["branco"])


if __name__ == "__main__":
    import itens_v3

    itens_v3.main()
