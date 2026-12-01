"""Tiles de masmorra e objetos do mapa do MAPAS v2, no mesmo encaixe isométrico de terreno.png.

Saídas (cliente/public/assets/mundo/):
- masmorra.png — 128×128: 4 linhas (região 1 Floresta, 2 Pântano, 3 Deserto, 4 Tundra) ×
  4 colunas (0 Piso, 1 Parede, 2 Escada, 3 Extração). Quadro = (região-1)*4 + coluna.
- objetos.png — 320×32: 0 baú fechado, 1 baú aberto, 2 saco, 3 poça de veneno, 4 gelo,
  5–8 brilho do portal (animação), 9 escada para baixo (decoração).

Encaixe: igual a terreno.png — quadro 32×32 posto com origem (0.5, 0) em origemTile(x, y).
Placas baixas (Piso, Escada, Extração) têm o topo (losango 32×16) centrado em y=16 do quadro;
a Parede é um cubo alto (topo centrado em y=8), como a Pedra de terreno.png. Objetos usam o
mesmo quadro: o que fica "no chão" é desenhado sobre o losango centrado em y=16.
Base: placas do Tiny Tactics (89 pedra baixa, 88 cubo de pedra) recoloridas por região,
com tijolos, musgo, lodo, areia e gelo desenhados por cima.

Uso: python mundo.py   (reexecutável; gera também arte/prancha_v2_mundo.png)
"""
from __future__ import annotations

import math
import os
import random
import sys

from PIL import Image, ImageDraw

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from itens import ASSETS, C, PALETA, Tela  # noqa: E402
from pixel import ampliar, contornar, quantizar_alfa  # noqa: E402

TILESET = os.path.join(AQUI, "tinytactics", "20240420tinyTacticsTileset00.png")
DESTINO = os.path.join(ASSETS, "mundo")
Q = 32
PISO_PACK, CUBO_PACK = 89, 88

# Cores das placas de pedra do pack (topo A–E, laterais F–H), que cada região troca.
A, B, CC, D, E = (132, 189, 195), (116, 145, 174), (107, 106, 156), (168, 227, 209), (78, 72, 131)
F, G, H = (175, 65, 125), (242, 119, 70), (217, 85, 114)


def _troca(topo, lado):
    """topo = (principal, rachadura, rachadura escura, brilho, sombra); lado = (escuro, médio, claro)."""
    return {A: topo[0], B: topo[1], CC: topo[2], D: topo[3], E: topo[4], F: lado[0], H: lado[1], G: lado[2]}


# ---------------------------------------------------------------- regiões
REGIOES = {
    1: {  # Floresta — pedra musgosa
        "nome": "Floresta",
        "piso": _troca((C["aco_cl"], C["aco"], C["cinza"], C["gelo"], C["cinza_esc"]), (F, H, G)),
        "parede_topo": (C["verde"], C["verde_esc"], C["teal"], C["verde_cl"], C["teal"]),
        "tijolo": (C["cinza_esc"], C["cinza"], C["aco"], C["noite"]),
        "detalhe": (C["verde_esc"], C["verde"], C["verde_cl"]),
        "fundo": (C["teal"], C["verde_esc"]),
    },
    2: {  # Pântano — lodo e madeira podre
        "nome": "Pântano",
        "piso": _troca((C["cinza"], C["cinza_esc"], C["roxo"], C["aco"], C["noite"]),
                       (C["roxo"], C["ameixa"], C["rosa"])),
        "parede_topo": (C["teal"], C["verde_esc"], C["cinza_esc"], C["verde"], C["noite"]),
        "tijolo": (C["noite"], C["cinza_esc"], C["cinza"], C["roxo"]),
        "detalhe": (C["teal"], C["verde_esc"], C["lima"]),
        "fundo": (C["roxo"], C["teal"]),
    },
    3: {  # Deserto — arenito
        "nome": "Deserto",
        "piso": _troca((C["creme"], C["ouro"], C["laranja"], C["branco"], C["coral"]),
                       (C["coral"], C["laranja"], C["ouro"])),
        "parede_topo": (C["amarelo"], C["ouro"], C["laranja"], C["creme"], C["coral"]),
        "tijolo": (C["coral"], C["laranja"], C["ouro"], C["rosa"]),
        "detalhe": (C["ouro"], C["amarelo"], C["branco"]),
        "fundo": (C["laranja"], C["amarelo"]),
    },
    4: {  # Tundra — gelo e pedra azulada
        "nome": "Tundra",
        "piso": _troca((C["gelo"], C["aco_cl"], C["aco"], C["branco"], C["anil"]),
                       (C["anil"], C["azul"], C["aco_cl"])),
        "parede_topo": (C["branco"], C["menta"], C["gelo"], C["branco"], C["aco_cl"]),
        "tijolo": (C["anil"], C["azul"], C["aco_cl"], C["cinza_esc"]),
        "detalhe": (C["aco_cl"], C["gelo"], C["branco"]),
        "fundo": (C["anil"], C["azul_cl"]),
    },
}


# ---------------------------------------------------------------- geometria do losango
def no_topo(x: int, y: int, yc: float, escala: float = 1.0) -> bool:
    """Pixel dentro do losango 32×16 (×escala) centrado em (16, yc) — mesma borda do pack."""
    return abs(x + 0.5 - 16) / (16 * escala) + abs(y + 0.5 - yc) / (8 * escala) <= 1


def coord_iso(x: int, y: int, yc: float) -> tuple[float, float]:
    """(a, b) do pixel no losango: a cresce para baixo-direita, b para baixo-esquerda; −1..1."""
    dx, dy = (x + 0.5 - 16) / 16, (y + 0.5 - yc) / 8
    return dx + dy, dy - dx


def profundidade_face(x: int, y: int, yc: float) -> float:
    """Quantos px abaixo da aresta inferior do topo o pixel está (face esquerda ou direita)."""
    borda = yc + (x + 0.5) / 2 if x < 16 else yc + 8 - (x + 0.5 - 16) / 2
    return y + 0.5 - borda


def tile_pack(indice: int, troca: dict) -> Tela:
    pack = Image.open(TILESET).convert("RGBA")
    c, r = indice % 16, indice // 16
    t = Tela(Q, Q)
    t.img = pack.crop((c * Q, r * Q, c * Q + Q, r * Q + Q))
    t.px = t.img.load()
    for y in range(Q):
        for x in range(Q):
            p = t.px[x, y]
            if p[3] and p[:3] in troca:
                t.px[x, y] = troca[p[:3]] + (255,)
    return t


# ---------------------------------------------------------------- piso por região
def _manchas(t: Tela, yc, sorteio, cores, n, raio=(1.2, 2.6), escala=0.86) -> None:
    """Manchas irregulares (musgo, lodo, areia) espalhadas no topo, sem passar da borda."""
    for _ in range(n):
        a, b = sorteio.uniform(-0.7, 0.7), sorteio.uniform(-0.7, 0.7)
        cx, cy = 16 + (a - b) * 8, yc + (a + b) * 4
        rx = sorteio.uniform(*raio)
        for y in range(int(cy - rx), int(cy + rx) + 1):
            for x in range(int(cx - 2 * rx), int(cx + 2 * rx) + 1):
                d = ((x + 0.5 - cx) / (2 * rx)) ** 2 + ((y + 0.5 - cy) / rx) ** 2
                if d <= 1 and no_topo(x, y, yc, escala) and sorteio.random() > 0.12:
                    t.p(x, y, cores[2] if d < 0.25 and y < cy else cores[1] if d < 0.7 else cores[0])


def piso(regiao: int) -> Tela:
    """Placa baixa da região. Detalhe discreto: o piso se repete muito e não pode virar ruído."""
    r = REGIOES[regiao]
    t = tile_pack(PISO_PACK, r["piso"])
    s = random.Random(regiao * 101)
    if regiao == 1:                                     # tufos de musgo nas juntas
        _manchas(t, 16, s, (C["verde_esc"], C["verde"], C["verde_cl"]), 2, (1.0, 1.8))
        for x in range(1, 31, 4):
            y = int(16 + (x + 0.5) / 2) if x < 16 else int(24 - (x + 0.5 - 16) / 2)
            t.p(x, y, C["verde"])
            t.p(x + 1, y + (1 if x < 16 else 0), C["verde_esc"])
    elif regiao == 2:                                   # uma tábua podre e uma poça de lodo
        for y in range(Q):
            for x in range(Q):
                a, b = coord_iso(x, y, 16)
                if no_topo(x, y, 16, 0.86) and -0.42 <= b <= -0.12 and -0.7 < a < 0.55:
                    t.p(x, y, C["ameixa"] if b < -0.36 or int((a + 1) * 7) % 3 == 0 else C["rosa"])
        _manchas(t, 16, random.Random(7), (C["teal"], C["verde_esc"], C["verde"]), 1, (1.6, 2.0), 0.7)
    elif regiao == 3:                                   # ondulações de areia
        for y in range(Q):
            for x in range(Q):
                a, b = coord_iso(x, y, 16)
                if no_topo(x, y, 16, 0.84) and abs(math.sin(a * 7 + b * 2)) < 0.12 and s.random() > 0.35:
                    t.p(x, y, C["amarelo"])
    else:                                               # gelo: brilhos e uma rachadura azul
        t.linha(9, 15, 13, 17, C["aco"])
        t.linha(13, 17, 17, 16, C["aco"])
        for _ in range(4):
            a, b = s.uniform(-0.7, 0.7), s.uniform(-0.7, 0.7)
            t.p(16 + (a - b) * 8, 16 + (a + b) * 4, C["branco"])
    return t


# ---------------------------------------------------------------- parede (cubo alto)
def parede(regiao: int) -> Tela:
    r = REGIOES[regiao]
    topo = r["parede_topo"]
    t = tile_pack(CUBO_PACK, _troca(topo, r["tijolo"][:3]))
    escura, media, clara, argamassa = r["tijolo"]
    for y in range(Q):                                  # tijolos nas duas faces
        for x in range(Q):
            if not t.opaco(x, y):
                continue
            v = profundidade_face(x, y, 8)
            if v <= 2:
                continue
            esquerda = x < 16
            curso = int((v - 2) // 4)
            dentro = (v - 2) % 4
            junta = (x + (4 if curso % 2 else 0)) % 8 == 0
            if dentro < 1 or junta:
                cor = argamassa
            elif dentro < 2:
                cor = media if esquerda else clara
            else:
                cor = escura if esquerda else media
            t.p(x, y, cor)
    s = random.Random(regiao * 77)
    detalhe_parede(t, regiao, s)
    return t


def detalhe_parede(t: Tela, regiao: int, s: random.Random) -> None:
    escuro, medio, claro = REGIOES[regiao]["detalhe"]
    if regiao in (1, 2):                                # musgo/lodo escorrendo da borda
        for x in range(1, 31):
            if s.random() < 0.55:
                y0 = int(8 + (x + 0.5) / 2) if x < 16 else int(16 - (x + 0.5 - 16) / 2)
                comp = s.randint(1, 5 if regiao == 2 else 3)
                for k in range(comp):
                    t.p(x, y0 + 1 + k, medio if k < comp - 1 else escuro)
        if regiao == 1:
            _manchas(t, 8, s, (C["verde_esc"], C["verde"], C["lima"]), 3, (1.0, 2.0))
    elif regiao == 3:                                   # entalhes no arenito
        t.mapa(6, 17, ["c.c", ".c.", "c.c"], {"c": C["rosa"]})
        t.mapa(22, 17, ["cc", "c.", "cc"], {"c": C["coral"]})
        _manchas(t, 8, s, (C["ouro"], C["amarelo"], C["branco"]), 2, (1.0, 1.6))
    else:                                               # pingentes de gelo
        for x in range(2, 31, 3):
            y0 = int(8 + (x + 0.5) / 2) if x < 16 else int(16 - (x + 0.5 - 16) / 2)
            comp = s.randint(2, 4)
            for k in range(comp):
                t.p(x, y0 + 1 + k, C["branco"] if k == 0 else C["gelo"])


# ---------------------------------------------------------------- escada (abertura que desce)
def escada(regiao: int) -> Tela:
    """Abertura no piso com degraus descendo para o fundo (canto de cima-esquerda).
    Estilizado para ler bem em 32 px: degraus em faixas que escurecem com a profundidade,
    quina de cada degrau acesa e a parede interna da direita crescendo conforme desce."""
    t = piso(regiao)
    borda = REGIOES[regiao]["piso"]
    abertura, n = 0.7, 4
    largura = 2 * abertura / n
    piso_degrau = (borda[A], borda[B], borda[CC], C["noite"])
    quina = (borda[D], borda[D], borda[A], borda[B])
    for y in range(Q):
        for x in range(Q):
            if not no_topo(x, y, 16, abertura):
                continue
            a, b = coord_iso(x, y, 16)
            k = min(n - 1, int((abertura - a) / largura))
            if b < -abertura + 0.14 * (k + 1):            # parede interna, mais alta lá no fundo
                t.p(x, y, C["contorno"] if k < 2 else C["noite"])
            elif (abertura - a) - k * largura < 0.1 and k > 0:
                t.p(x, y, quina[k])
            else:
                t.p(x, y, piso_degrau[k])
    for y in range(Q):                                    # moldura de pedra em volta
        for x in range(Q):
            if no_topo(x, y, 16, abertura + 0.1) and not no_topo(x, y, 16, abertura):
                t.p(x, y, borda[D] if y < 16 else borda[E])
    return t


# ---------------------------------------------------------------- extração (círculo de runas)
def extracao(regiao: int) -> Tela:
    t = piso(regiao)
    for y in range(Q):
        for x in range(Q):
            if not no_topo(x, y, 16, 0.82):
                continue
            a, b = coord_iso(x, y, 16)
            raio = math.hypot(a, b)
            if 0.62 < raio <= 0.8:
                t.p(x, y, C["ciano"] if raio < 0.72 else C["teal"])
            elif 0.3 < raio <= 0.4:
                t.p(x, y, C["menta"])
            elif raio <= 0.4:
                t.p(x, y, C["teal"])
            if raio <= 0.13:
                t.p(x, y, C["branco"])
    for ang in range(0, 360, 60):                       # runas no anel
        a, b = 0.53 * math.cos(math.radians(ang)), 0.53 * math.sin(math.radians(ang))
        t.p(16 + (a - b) * 8, 16 + (a + b) * 4, C["lima"])
    return t


# ---------------------------------------------------------------- objetos
def _caixa_iso(t: Tela, cx, cy, meia_l, altura, topo, esquerda, direita) -> None:
    """Caixa isométrica: base em losango centrado (cx, cy) com meia largura meia_l."""
    mh = meia_l / 2
    t.poligono([(cx - meia_l, cy - altura), (cx, cy + mh - altura), (cx, cy + mh), (cx - meia_l, cy)], esquerda)
    t.poligono([(cx, cy + mh - altura), (cx + meia_l, cy - altura), (cx + meia_l, cy), (cx, cy + mh)], direita)
    t.poligono([(cx, cy - mh - altura), (cx + meia_l, cy - altura), (cx, cy + mh - altura),
                (cx - meia_l, cy - altura)], topo)


def bau(aberto: bool) -> Tela:
    t = Tela(Q, Q)
    cx, cy = 16, 20
    _caixa_iso(t, cx, cy, 10, 6, C["coral"], C["rosa"], C["coral"])
    for x0, x1 in ((7, 8), (23, 24)):                       # cantoneiras douradas
        t.ret(x0, 15, x1, 22, C["ouro"])
    if aberto:
        t.poligono([(cx - 10, 14), (cx, 9), (cx + 10, 14), (cx, 19)], C["noite"])          # interior
        t.poligono([(cx - 7, 14), (cx, 10.5), (cx + 7, 14), (cx, 17.5)], C["ouro"])         # tesouro
        for x, y in ((13, 13), (17, 12), (19, 14), (15, 15)):
            t.p(x, y, C["amarelo"])
        t.p(16, 12, C["branco"])
        t.poligono([(cx - 10, 14), (cx, 9), (cx, 1), (cx - 10, 6)], C["rosa"])              # tampa aberta
        t.poligono([(cx, 9), (cx + 10, 14), (cx + 10, 6), (cx, 1)], C["ameixa"])
        t.linha(cx - 10, 6, cx, 1, C["ouro"])
        t.linha(cx, 1, cx + 10, 6, C["ouro"])
    else:
        _caixa_iso(t, cx, cy - 6, 10, 4, C["laranja"], C["coral"], C["laranja"])          # tampa
        t.linha(cx - 10, cy - 6, cx, cy - 1, C["ouro"])                                     # faixa
        t.linha(cx, cy - 1, cx + 10, cy - 6, C["ouro"])
        t.poligono([(cx - 1, cy - 7), (cx + 1, cy - 7), (cx + 1, cy - 1), (cx - 1, cy - 1)], C["amarelo"])
        t.ret(cx - 1, cy - 3, cx, cy - 2, C["contorno"])                                    # fechadura
        t.p(cx - 4, cy - 12, C["branco"])
    img = contornar(t.img)
    t.img, t.px = img, img.load()
    return t


def saco() -> Tela:
    t = Tela(Q, Q)
    t.mapa(8, 4, [
        ".....cc.......", "....cttc......", ".....dd.......", "...oooooo.....", "..occoooool...",
        ".occooooooll..", ".ocooooooooll.", "occoooowwooll.", "ocooooowwoooll", "oooooowwwwooll",
        "ooooooowwoooll", ".ooooooooooll.", "..ooooooolll..", "...llllllll...",
    ], {"c": C["creme"], "t": C["coral"], "d": C["noite"], "o": C["ouro"], "l": C["laranja"],
        "w": C["branco"]})
    t.mapa(14, 12, [".ww.", "wdwd", "wwww", ".w.w"], {"w": C["branco"], "d": C["noite"]})  # caveirinha
    img = contornar(t.img)
    t.img, t.px = img, img.load()
    return t


def poca(cores, semente: int, bolhas: bool) -> Tela:
    t = Tela(Q, Q)
    s = random.Random(semente)
    lobos = [(s.uniform(-0.25, 0.25), s.uniform(-0.25, 0.25), s.uniform(0.85, 1.0)) for _ in range(4)]
    for y in range(Q):
        for x in range(Q):
            if not no_topo(x, y, 16, 0.92):
                continue
            a, b = coord_iso(x, y, 16)
            d = min(math.hypot(a - la, b - lb) / r for la, lb, r in lobos)
            if d <= 1:
                t.p(x, y, cores[0] if d > 0.82 else cores[1] if d > 0.35 else cores[2])
    if bolhas:
        for x, y in ((12, 14), (19, 17), (16, 19)):
            t.p(x, y, cores[3])
            t.p(x + 1, y - 1, cores[2])
    else:
        for x, y in ((10, 15), (17, 13), (20, 18)):
            t.linha(x, y, x + 3, y - 1, cores[3])
    return t


def brilho_portal(quadro: int) -> Tela:
    """Coluna de luz da extração (4 quadros): anel pulsando e faíscas subindo; semitransparente
    para somar com o círculo de runas do tile de Extração embaixo."""
    t = Tela(Q, Q)
    pulso = (0, 1, 2, 1)[quadro]
    for y in range(0, 23):                                   # feixe que sobe do círculo
        for x in range(6, 26):
            dx = abs(x + 0.5 - 16)
            largura = 7 + pulso * 0.6 - (22 - y) * 0.1
            if dx >= largura:
                continue
            perto = 1 - dx / largura
            alfa = int((110 + 45 * pulso) * perto * min(1, (y + 2) / 9))
            if alfa > 24:
                cor = C["branco"] if perto > 0.8 else C["menta"] if perto > 0.55 else C["ciano"]
                t.p(x, y, cor, min(255, alfa))
    for y in range(Q):                                        # anel no chão
        for x in range(Q):
            fora, dentro = 0.62 + 0.07 * pulso, 0.52 + 0.07 * pulso
            if no_topo(x, y, 16, fora) and not no_topo(x, y, 16, dentro):
                t.p(x, y, C["branco"] if y < 16 else C["ciano"], 230)
    s = random.Random(9)
    for _ in range(8):                                        # faíscas sobem 3 px por quadro
        x, y0 = s.randint(8, 23), s.randint(0, 23)
        y = (y0 - quadro * 3) % 24
        t.p(x, y, C["branco"])
        if y + 1 < 24:
            t.p(x, y + 1, C["ciano"], 170)
    return t


def escada_decoracao() -> Tela:
    """Arco de pedra com a seta para baixo na pedra-chave: marca a escada do andar.
    Fica atrás da abertura (o vão é transparente e deixa ver o tile)."""
    t = Tela(Q, Q)
    for x0 in (4, 23):                                        # pilares
        t.ret(x0, 7, x0 + 4, 20, C["aco"])
        t.ret(x0, 7, x0, 20, C["aco_cl"])
        t.ret(x0 + 4, 7, x0 + 4, 20, C["cinza"])
        for y in (10, 14, 18):
            t.ret(x0, y, x0 + 4, y, C["cinza"])
        t.ret(x0 - 1, 20, x0 + 5, 21, C["cinza"])            # base
    for x in range(4, 28):                                    # arco
        topo = 2 + round(4 * ((x + 0.5 - 16) / 12) ** 2)
        for y in range(topo, topo + 5):
            cor = C["aco_cl"] if y == topo else C["aco"] if y < topo + 4 else C["cinza"]
            t.p(x, y, cor)
    t.ret(13, 1, 18, 7, C["aco"])                             # pedra-chave
    t.ret(13, 1, 18, 1, C["aco_cl"])
    t.mapa(13, 3, ["yyyyyy", ".yyyy.", "..oo.."], {"y": C["amarelo"], "o": C["ouro"]})
    for x, y in ((6, 12), (25, 16), (9, 4)):                  # musgo
        t.p(x, y, C["verde"])
        t.p(x + 1, y, C["verde_esc"])
    img = contornar(t.img)
    t.img, t.px = img, img.load()
    return t


def objetos() -> list[Image.Image]:
    veneno = (C["verde_esc"], C["verde"], C["lima"], C["menta"])
    gelo = (C["aco_cl"], C["gelo"], C["branco"], C["branco"])
    quadros = [bau(False), bau(True), saco(), poca(veneno, 3, True), poca(gelo, 5, False)]
    quadros += [brilho_portal(i) for i in range(4)] + [escada_decoracao()]
    return [q.img for q in quadros]


# ---------------------------------------------------------------- montagem e verificação
def masmorra() -> Image.Image:
    folha = Image.new("RGBA", (4 * Q, 4 * Q))
    for regiao in range(1, 5):
        for coluna, fn in enumerate((piso, parede, escada, extracao)):
            folha.alpha_composite(fn(regiao).img, (coluna * Q, (regiao - 1) * Q))
    return folha


def verificar(folha: Image.Image, tamanho, so_opaco: bool) -> None:
    assert folha.size == tamanho, folha.size
    for r, g, b, a in folha.getdata():
        if a:
            assert (r, g, b) in PALETA, (r, g, b)
            assert a == 255 or not so_opaco, a


def prancha(tiles: Image.Image, objs: Image.Image) -> Image.Image:
    """Tiles soltos, um trecho de masmorra montado por região e os objetos sobre o piso."""
    fator = 4
    folha = Image.new("RGBA", (1200, 980), (29, 27, 44, 255))
    folha.alpha_composite(ampliar(tiles, fator), (16, 16))
    d = ImageDraw.Draw(folha)
    for i in range(4):
        d.text((16 + i * Q * fator, 4), ("Piso", "Parede", "Escada", "Extração")[i], fill=(240, 238, 248, 255))
    for regiao in range(1, 5):                                   # mini-masmorra montada
        cena = montar_cena(tiles, regiao)
        x = 560 + ((regiao - 1) % 2) * 320
        y = 16 + ((regiao - 1) // 2) * 260
        folha.alpha_composite(cena.resize((cena.width * 2, cena.height * 2), Image.NEAREST), (x, y))
        d.text((x, y), REGIOES[regiao]["nome"], fill=(240, 238, 248, 255))
    base = Image.new("RGBA", (10 * Q, Q))                        # objetos sobre o tile de uso
    for i in range(10):
        coluna = 3 if 5 <= i <= 8 else 2 if i == 9 else 0
        base.alpha_composite(tiles.crop((coluna * Q, 0, coluna * Q + Q, Q)), (i * Q, 0))
    base.alpha_composite(objs)
    folha.alpha_composite(ampliar(base, 3), (16, 560))
    folha.alpha_composite(ampliar(objs, 3), (16, 680))
    return folha


def montar_cena(tiles: Image.Image, regiao: int) -> Image.Image:
    """Salinha 6×6 com paredes nas bordas de trás, escada e extração — confere o encaixe."""
    quadro = lambda c: tiles.crop((c * Q, (regiao - 1) * Q, c * Q + Q, regiao * Q))  # noqa: E731
    cena = Image.new("RGBA", (6 * Q + 8, 5 * Q), (29, 27, 44, 255))
    for x, y in sorted(((x, y) for x in range(6) for y in range(6)), key=lambda p: p[0] + p[1]):
        col = 1 if x == 0 or y == 0 else 2 if (x, y) == (3, 2) else 3 if (x, y) == (4, 4) else 0
        ox, oy = (x - y) * 16 + 3 * Q - 16 + 4, (x + y) * 8 + 12
        cena.alpha_composite(quadro(col), (ox, oy))
    return cena


def main() -> None:
    os.makedirs(DESTINO, exist_ok=True)
    tiles = masmorra()
    verificar(tiles, (4 * Q, 4 * Q), so_opaco=True)
    tiles.save(os.path.join(DESTINO, "masmorra.png"))
    objs = Image.new("RGBA", (10 * Q, Q))
    for i, q in enumerate(objetos()):
        objs.alpha_composite(q, (i * Q, 0))
    objs = quantizar_alfa(objs)                              # feixe da extração em degraus, não em degradê
    verificar(objs, (10 * Q, Q), so_opaco=False)
    objs.save(os.path.join(DESTINO, "objetos.png"))
    prancha(tiles, objs).save(os.path.join(AQUI, "prancha_v2_mundo.png"))
    print("ok:", DESTINO)


if __name__ == "__main__":
    main()
