"""Efeitos visuais da v3 (golpes e magias) e o lobo espiritual, em pixel art na paleta do pack.

Saídas:
- cliente/public/assets/vfx/<nome>.png — faixas horizontais de quadros (32×32 ou 64×64)
- cliente/public/assets/vfx/indice.json — para cada efeito: quadro, quadros, fps sugerido, loop,
  `centro` (pixel do quadro que vai em cima do centro do tile, no chão) e, nos direcionais,
  `pivo` (ponto de onde o efeito sai) — eles são desenhados apontando para a DIREITA (+x)
  e o cliente gira para a direção do golpe. Os projéteis vêm pré-girados (RotSprite) em 16
  direções limpas (`angulos`, graus no sentido horário da tela): o cliente escolhe o quadro em vez
  de girar o sprite, que serrilharia a pixel art.
- cliente/public/assets/personagens/lobo_espiritual.png — 256×32, 8 quadros (mesmas poses dos
  personagens: 0–1 parado, 2–5 andando, 6–7 ataque), translúcido azul.
- arte/prancha_v3_vfx.png — quadros ampliados e cada efeito sobre um trecho de masmorra isométrica.

Encaixe dos 32×32 = o dos objetos de mundo.py (losango do chão 32×16 centrado em (16, 16)).
Cores: só as 33 do pack; alfa dos efeitos em degraus (pixel.NIVEIS_ALFA), não em degradê. O lobo
espiritual é personagem e guarda a translucidez dele (que é a cara do espírito).
Uso: python vfx.py   (reexecutável; verifica tamanhos, quadros e paleta)
"""
from __future__ import annotations

import json
import math
import os
import random
import sys

from PIL import Image, ImageDraw

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import personagens  # noqa: E402
from itens import ASSETS, C, PALETA, Tela  # noqa: E402
from mundo import CUBO_PACK, _troca, tile_pack  # noqa: E402
from pixel import NIVEIS_ALFA, ampliar, contornar, girar_pixel, quantizar_alfa  # noqa: E402

DESTINO = os.path.join(ASSETS, "vfx")
LOBO = os.path.join(ASSETS, "personagens", "lobo_espiritual.png")
# 16 direções em inclinações que o pixel desenha limpo (0, ½, 1, 2 e vertical): contém as 8 do grid
# isométrico (0°, 26,57°, 90°, 153,43°…), as de quase todo tiro, e o erro máximo fica em ~13°.
_BASE = (0.0, math.degrees(math.atan(0.5)), 45.0, math.degrees(math.atan(2)))
ANGULOS = tuple(b + 90 * k for k in range(4) for b in _BASE)


# ---------------------------------------------------------------- pincéis com alfa
def disco(t: Tela, cx, cy, r, cor, alfa=255, achata=1.0) -> None:
    """Elipse cheia (achata = altura/largura; 0.5 = deitada no chão isométrico)."""
    ry = max(0.5, r * achata)
    for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
        for x in range(int(cx - r) - 1, int(cx + r) + 2):
            if ((x + 0.5 - cx) / r) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1:
                t.p(x, y, cor, alfa)


def anel(t: Tela, cx, cy, r, espessura, cor, alfa=255, achata=1.0) -> None:
    for y in range(int(cy - r) - 2, int(cy + r) + 3):
        for x in range(int(cx - r) - 2, int(cx + r) + 3):
            d = math.hypot(x + 0.5 - cx, (y + 0.5 - cy) / achata)
            if r - espessura < d <= r:
                t.p(x, y, cor, alfa)


def no_losango(x, y, cx, cy, escala=1.0) -> bool:
    return abs(x + 0.5 - cx) / (16 * escala) + abs(y + 0.5 - cy) / (8 * escala) <= 1


def estrela(t: Tela, x, y, raio, cor_meio, cor_ponta, alfa=255) -> None:
    """Brilho em cruz de raio `raio` (centro branco)."""
    for k in range(1, raio + 1):
        cor = cor_meio if k < raio else cor_ponta
        for dx, dy in ((k, 0), (-k, 0), (0, k), (0, -k)):
            t.p(x + dx, y + dy, cor, alfa)
    t.p(x, y, C["branco"], alfa)


def zigue(rng: random.Random, x0, y0, x1, y1, passos: int, desvio: float) -> list[tuple[float, float]]:
    """Pontos de um raio entre (x0, y0) e (x1, y1) com desvio lateral aleatório."""
    pts = [(x0, y0)]
    nx, ny = -(y1 - y0), x1 - x0
    norma = math.hypot(nx, ny) or 1
    for i in range(1, passos):
        f = i / passos
        d = rng.uniform(-desvio, desvio)
        pts.append((x0 + (x1 - x0) * f + nx / norma * d, y0 + (y1 - y0) * f + ny / norma * d))
    pts.append((x1, y1))
    return pts


def traco(t: Tela, pts, cor, alfa=255, grosso=1) -> None:
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        n = int(max(abs(xb - xa), abs(yb - ya))) or 1
        for i in range(n + 1):
            x, y = xa + (xb - xa) * i / n, ya + (yb - ya) * i / n
            for k in range(grosso):
                t.p(x, y + k, cor, alfa)


def raio_eletrico(t: Tela, pts, nucleo=C["branco"], brilho_=C["azul_cl"], halo=C["azul"], alfa=255) -> None:
    """Raio com halo: halo em volta (alfa baixo), brilho e núcleo branco por cima."""
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        traco(t, [(x + dx, y + dy) for x, y in pts], halo, int(alfa * 0.45))
    traco(t, [(x + 1, y) for x, y in pts], brilho_, alfa)
    traco(t, pts, nucleo, alfa)


# ---------------------------------------------------------------- efeitos de 32×32
def explosao(i: int) -> Tela:
    """Bola de fogo estourando (8): núcleo branco → bola laranja → fumaça que some."""
    t = Tela(32, 32)
    rng = random.Random(40 + i)
    cx, cy = 16, 15
    raios = (3, 6, 9, 11, 12, 12, 13, 14)
    r = raios[i]

    def borda(ang):                                           # contorno irregular da bola
        return r * (1 + 0.14 * math.sin(5 * ang + i) + 0.08 * math.sin(9 * ang - i))

    if i <= 4:
        for y in range(32):
            for x in range(32):
                dx, dy = x + 0.5 - cx, (y + 0.5 - cy) * 1.1
                d = math.hypot(dx, dy) / borda(math.atan2(dy, dx))
                if d > 1:
                    continue
                quente = d + i * 0.05
                cor = (C["branco"] if quente < 0.35 else C["amarelo"] if quente < 0.6 else C["laranja"] if quente < 0.85
                       else C["carmim"] if quente < 1.05 else C["vinho"])
                t.p(x, y, cor, 255 if i < 4 else 220)
    if i >= 4:                                                # fumaça
        alfa = (0, 0, 0, 0, 170, 200, 140, 70)[i]
        for k in range(7):
            a = k / 7 * 2 * math.pi + i * 0.2
            px_, py_ = cx + math.cos(a) * (r - 3), cy + math.sin(a) * (r - 3) * 0.8 - (i - 4)
            disco(t, px_, py_, 3.5 + (i - 3) * 0.4, C["cinza"] if k % 2 else C["aco"], alfa)
        if i >= 5:
            disco(t, cx, cy - (i - 4), 5, C["cinza_esc"], alfa)
    for _ in range(4 + i):                                    # brasas voando
        a, dist = rng.uniform(0, 2 * math.pi), r + rng.uniform(0, 4) + i
        t.p(cx + math.cos(a) * dist, cy + math.sin(a) * dist * 0.8, C["amarelo"] if i < 5 else C["laranja"],
            255 if i < 6 else 160)
    return t


def chamas_chao(i: int) -> Tela:
    """Chão em chamas (4, loop): brilho laranja no losango e línguas de fogo dançando."""
    t = Tela(32, 32)
    for y in range(32):
        for x in range(32):
            if no_losango(x, y, 16, 16, 0.9):
                t.p(x, y, C["laranja"], 70 + 20 * ((x + y + i) % 2))
    rng = random.Random(7)
    focos = [(rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6), rng.uniform(0, 4)) for _ in range(9)]
    for a, b, fase in sorted(focos, key=lambda f: f[0] + f[1]):   # de trás para a frente
        x0, y0 = 16 + (a - b) * 13, 16 + (a + b) * 6.5
        altura = 5 + 3 * math.sin((i + fase) * math.pi / 2)
        for k in range(int(altura) + 1):
            f = k / max(1, altura)
            meia = (1.8 * (1 - f) + 0.3)
            balanco = math.sin((i + fase + k * 0.6) * math.pi / 2) * f * 1.2
            for dx in range(-2, 3):
                if abs(dx) > meia:
                    continue
                cor = (C["magenta"] if f < 0.2 and abs(dx) >= 1 else C["laranja"] if f < 0.55 or abs(dx) >= 1
                       else C["amarelo"])
                t.p(x0 + dx + balanco, y0 - k, cor, 235)
        t.p(x0 + math.sin(i + fase) * 2, y0 - altura - 2, C["amarelo"], 180)   # faísca
    return t


def gelo_chao(_: int) -> Tela:
    """Placa de gelo no tile (1): lisa, com rachaduras, reflexos e lascas."""
    t = Tela(32, 32)
    for y in range(32):
        for x in range(32):
            if no_losango(x, y, 16, 16, 0.92):
                borda = not no_losango(x, y, 16, 16, 0.78)
                cor = C["branco"] if borda and y < 16 else C["aco_cl"] if borda else C["gelo"]
                t.p(x, y, cor, 225 if borda else 190)
    for pts in (((8, 15), (13, 16), (15, 19), (19, 19)), ((16, 11), (17, 14), (22, 15)), ((12, 19), (11, 21))):
        traco(t, pts, C["aco"], 230)
    for x, y in ((10, 13), (20, 12), (23, 17)):               # reflexos
        t.p(x, y, C["branco"])
        t.p(x + 1, y, C["branco"], 200)
    for x, y in ((6, 15), (25, 15), (16, 22)):                # lascas espetadas
        t.mapa(x, y - 3, [".a", "ab", "ab", "bb"], {"a": C["branco"], "b": C["azul_cl"]})
    return t


def raio(i: int) -> Tela:
    """Raio caindo do céu (6): aviso, golpe, clarão no chão, repique, faíscas, marca."""
    t = Tela(32, 32)
    rng = random.Random(11 + (i if i != 2 else 1))
    pe = (16, 26)
    if i in (1, 2, 3):
        pts = zigue(rng, 15 + rng.uniform(-2, 2), 0, *pe, 7, 3.2 if i != 3 else 2.4)
        raio_eletrico(t, pts, alfa=255 if i < 3 else 200)
        if i == 1:                                            # galho
            j = rng.randint(2, 4)
            raio_eletrico(t, zigue(rng, *pts[j], pts[j][0] + 7, pts[j][1] + 6, 3, 1.5), alfa=200)
    if i == 0:
        traco(t, zigue(rng, 16, 0, 16, 14, 4, 2), C["azul_cl"], 110)
    if i in (2, 3):                                           # clarão no chão
        anel(t, pe[0], pe[1], 9 if i == 2 else 12, 2, C["ciano"], 200 if i == 2 else 120, achata=0.5)
        disco(t, pe[0], pe[1], 3, C["branco"], 230 if i == 2 else 140, achata=0.5)
    if i >= 3:                                                # faíscas
        for k in range(8):
            a = k / 8 * 2 * math.pi + i
            d = 4 + (i - 2) * 3
            t.p(pe[0] + math.cos(a) * d, pe[1] + math.sin(a) * d * 0.5 - (i - 3), C["amarelo"] if k % 2 else C["ciano"],
                (255, 220, 120)[i - 3])
    if i >= 4:                                                # marca chamuscada
        disco(t, pe[0], pe[1], 4, C["noite"], 150 if i == 4 else 90, achata=0.5)
    return t


def corrente(i: int) -> Tela:
    """Arco elétrico entre dois alvos (4, loop): sai de x=0 e chega em x=31; o cliente estica e gira."""
    t = Tela(32, 32)
    rng = random.Random(90 + i)
    pts = zigue(rng, 0, 16, 31, 16, 6, 4)
    raio_eletrico(t, pts)
    j = rng.randint(1, 4)                                     # galhinho
    traco(t, zigue(rng, *pts[j], pts[j][0] + 5, pts[j][1] + rng.choice((-5, 5)), 2, 1), C["azul_cl"], 200)
    for x, y in (pts[0], pts[-1]):
        estrela(t, round(x), round(y), 2, C["ciano"], C["azul_cl"], 220)
    return t


def muralha(_: int) -> Tela:
    """Muralha de Pedra (1): cubo alto de rocha bruta (mesmo encaixe da Parede) com runas âmbar."""
    pedra = (C["aco_cl"], C["aco"], C["cinza"], C["gelo"], C["cinza_esc"])
    t = tile_pack(CUBO_PACK, _troca(pedra, (C["cinza_esc"], C["cinza"], C["aco"])))
    rng = random.Random(5)
    for _k in range(26):                                     # blocos e rachaduras
        x, y = rng.randint(2, 29), rng.randint(10, 30)
        if t.opaco(x, y) and t.opaco(x + 1, y):
            t.p(x, y, C["noite"])
            t.p(x + 1, y + 1, C["cinza_esc"])
    for x, y in ((7, 18), (24, 17), (12, 24), (20, 25)):     # runas acesas
        if t.opaco(x, y):
            t.mapa(x - 1, y - 1, [".o.", "oyo", ".o."], {"o": C["ouro"], "y": C["amarelo"]})
    for x, y in ((10, 6), (20, 9), (15, 4)):                 # pedrinhas no topo
        t.p(x, y, C["aco_cl"])
        t.p(x + 1, y, C["cinza"])
    img = contornar(t.img)
    t.img, t.px = img, img.load()
    return t


def fumaca(i: int) -> Tela:
    """Bomba de Fumaça (4, loop): nuvem densa e alta sobre o tile — tapa a visão."""
    t = Tela(32, 32)
    rng = random.Random(3)
    bolas = [(min(26, max(6, rng.gauss(16, 5))), min(24, max(6, rng.gauss(15, 4.5))), rng.uniform(4, 6.5),
              rng.uniform(0, 4)) for _ in range(13)]
    for cx, cy, r, fase in sorted(bolas, key=lambda b: b[1]):
        ang = (i + fase) * math.pi / 2
        x, y = cx + math.cos(ang) * 1.2, cy + math.sin(ang) * 0.8
        disco(t, x, y + 1, r, C["cinza"], 215)                # sombra embaixo
        disco(t, x - 0.6, y - 0.6, r - 0.8, C["aco"], 225)
        disco(t, x - 1.4, y - 1.4, max(1, r - 2.6), C["aco_cl"], 230)
    for k in range(3):                                        # fiapos soltos
        a = (i + k * 1.3) * math.pi / 2
        t.p(16 + math.cos(a) * 13, 6 + k * 7 + math.sin(a) * 2, C["gelo"], 150)
    return t


def teleporte(i: int) -> Tela:
    """Teleporte (8): coluna violeta suga o herói (0–3), clarão (4), faíscas se espalham (5–7)."""
    t = Tela(32, 32)
    rng = random.Random(21)
    pe = (16, 27)
    forca = (0.3, 0.6, 0.9, 1.0, 1.0, 0.7, 0.4, 0.15)[i]
    anel(t, pe[0], pe[1], 11 - (i if i < 4 else 0) * 1.5 + (i - 4 if i > 4 else 0) * 3, 2,
         C["violeta"], int(230 * forca), achata=0.5)
    if i <= 4:                                                # coluna de luz
        largura = (3, 5, 7, 8, 10)[i]
        for y in range(2, pe[1] + 1):
            for x in range(16 - largura, 17 + largura):
                perto = 1 - abs(x + 0.5 - 16.5) / (largura + 0.5)
                if perto <= 0:
                    continue
                cor = C["branco"] if perto > 0.75 else C["pink"] if perto > 0.45 else C["violeta"]
                t.p(x, y, cor, int(min(255, 90 + 160 * perto) * forca))
    for k in range(14):                                       # faíscas (sobem e depois se espalham)
        x0, y0 = rng.uniform(5, 27), rng.uniform(4, 26)
        if i < 4:
            x, y = 16 + (x0 - 16) * (1 - i / 4), y0 - i * 3
        else:
            x, y = 16 + (x0 - 16) * (1 + (i - 4) * 0.4), y0 - (i - 4) * 2
        t.p(x, y % 30, C["branco"] if k % 3 == 0 else C["pink"], int(255 * max(0.3, forca)))
    if i == 4:
        estrela(t, 16, 14, 6, C["pink"], C["violeta"])
    return t


def raizes(i: int) -> Tela:
    """Raízes (4): brotam do chão e enrolam até a cintura do alvo; o último quadro fica enquanto PRESO."""
    t = Tela(32, 32)
    rng = random.Random(13)
    altura = (3, 8, 14, 16)[i]
    for k in range(6):                                        # 6 raízes em volta do pé
        a = k / 6 * 2 * math.pi + 0.3
        bx, by = 16 + math.cos(a) * 9, 26 + math.sin(a) * 4.5
        alto = altura * (0.75 + 0.25 * ((k * 7) % 3) / 2)
        pts = []
        for s in range(int(alto) + 1):
            f = s / max(1, alto)
            pts.append((bx + (16 - bx) * f * 0.55 + math.sin(f * 5 + k) * 1.4, by - s))
        traco(t, pts, C["ameixa"], 255, 2)
        traco(t, [(x - 0.6, y) for x, y in pts], C["rosa"], 255)
        if i >= 2 and alto > 6:                               # folhinha na ponta
            x, y = pts[-1]
            t.mapa(round(x) - 1, round(y) - 2, [".v", "vg"], {"v": C["verde_cl"], "g": C["verde"]})
    for _ in range(3 + i * 2):                                # terra levantada
        x, y = 16 + rng.uniform(-11, 11), 26 + rng.uniform(-3, 3)
        t.p(x, y, C["ameixa"], 200)
    return t


def cura_area(i: int) -> Tela:
    """Cura em área (6): anel verde abre no chão e cruzes de luz sobem."""
    t = Tela(32, 32)
    rng = random.Random(17)
    forca = (0.6, 1, 1, 0.9, 0.6, 0.3)[i]
    anel(t, 16, 24, 6 + i * 2, 2, C["verde_cl"], int(230 * forca), achata=0.5)
    disco(t, 16, 24, 4 + i * 2, C["lima"], int(45 * forca), achata=0.5)
    for k in range(7):
        x = rng.uniform(6, 26)
        y = 26 - ((rng.uniform(0, 8) + i * 3.5) % 24)
        cor = C["branco"] if k % 3 == 0 else C["lima"] if k % 3 == 1 else C["amarelo"]
        estrela(t, round(x), round(y), 1 if k % 2 else 2, cor, C["verde_cl"], int(255 * forca))
    return t


def espelho(i: int) -> Tela:
    """Espelho (4, loop): casca de vidro facetada em volta do herói com um reflexo que passa."""
    t = Tela(32, 32)
    cx, cy, rx, ry = 16, 16, 12, 14
    faces = 6
    pts = [(cx + rx * math.cos(2 * math.pi * k / faces - math.pi / 2),
            cy + ry * math.sin(2 * math.pi * k / faces - math.pi / 2)) for k in range(faces + 1)]
    for y in range(32):                                       # vidro bem leve por dentro
        for x in range(32):
            if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 0.8:
                t.p(x, y, C["gelo"], 45)
    traco(t, pts, C["aco_cl"], 220)
    traco(t, [(x - 1 if x < cx else x + 1, y) for x, y in pts], C["branco"], 110)
    faixa = -12 + i * 8                                       # reflexo diagonal varrendo
    for y in range(32):
        for x in range(32):
            if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 0.9 and 0 <= (x + y - 32) - faixa < 3:
                t.p(x, y, C["branco"], 170)
    estrela(t, round(pts[i % faces][0]), round(pts[i % faces][1]), 2, C["branco"], C["aco_cl"], 230)
    return t


def impacto(i: int) -> Tela:
    """Acerto (4): estrela branca → explosão de raios amarelos → anel → poeira."""
    t = Tela(32, 32)
    if i == 0:
        estrela(t, 16, 16, 4, C["branco"], C["amarelo"])
    if i in (1, 2):
        for k in range(8):
            a = k / 8 * 2 * math.pi + (0.2 if i == 2 else 0)
            r0, r1 = (3, 11) if i == 1 else (8, 14)
            traco(t, [(16 + math.cos(a) * r0, 16 + math.sin(a) * r0), (16 + math.cos(a) * r1, 16 + math.sin(a) * r1)],
                  C["amarelo"] if k % 2 else C["branco"], 255 if i == 1 else 190)
        if i == 1:
            disco(t, 16, 16, 3, C["branco"])
        else:
            anel(t, 16, 16, 7, 1, C["ouro"], 200)
    if i == 3:
        for k in range(10):
            a = k / 10 * 2 * math.pi
            t.p(16 + math.cos(a) * 13, 16 + math.sin(a) * 11, C["ouro"] if k % 2 else C["creme"], 140)
    return t


def estocada(i: int) -> Tela:
    """Estocada (4): rastro reto que sai do herói (x=0) para a direita; o cliente gira e estica."""
    t = Tela(32, 32)
    fim = (12, 28, 30, 30)[i]
    alfa = (230, 255, 200, 110)[i]
    ini = (0, 2, 12, 20)[i]
    for x in range(ini, fim + 1):
        f = (x - ini) / max(1, fim - ini)
        t.p(x, 16, C["branco"], alfa)
        if f > 0.2:
            t.p(x, 15, C["aco_cl"], int(alfa * f))
            t.p(x, 17, C["aco_cl"], int(alfa * f))
    for y, x0 in ((12, 4), (20, 8), (13, 14), (19, 18)):     # linhas de velocidade
        if x0 >= ini - 4:
            for x in range(x0 + i, min(31, x0 + i + 6)):
                t.p(x, y, C["gelo"], alfa // 2)
    if i == 2:
        estrela(t, 29, 16, 3, C["branco"], C["amarelo"])
    return t


def projetil_flecha(_: int) -> Tela:
    """Flecha em voo (1), apontando para a direita. O contorno (para ler sobre qualquer chão) entra
    depois de girar, em faixa(): girar com contorno deixaria a linha dele torta."""
    t = Tela(32, 32)
    t.ret(7, 16, 25, 16, C["coral"])
    t.ret(7, 15, 25, 15, C["laranja"])
    t.mapa(24, 13, ["w...", "aw..", "aaab", "aab.", "a..."], {"w": C["branco"], "a": C["aco_cl"], "b": C["aco"]})
    t.mapa(3, 13, ["ww...", ".ww..", "..www", ".ww..", "ww..."], {"w": C["branco"]})
    return t


def projetil_magico(i: int) -> Tela:
    """Orbe mágico em voo (4, loop) para a direita: núcleo pulsando e rastro de faíscas."""
    t = Tela(32, 32)
    pulso = (0, 1, 2, 1)[i]
    for k in range(8):                                        # rastro
        x = 20 - k * 2.2
        y = 16 + math.sin(k * 1.3 + i * 1.6) * (1 + k * 0.3)
        t.p(x, y, C["pink"] if k < 4 else C["violeta"], 230 - k * 25)
    disco(t, 22, 16, 5.5 + pulso * 0.5, C["purpura"], 110)
    disco(t, 22, 16, 4 + pulso * 0.3, C["violeta"], 230)
    disco(t, 21.5, 15.5, 2.2, C["pink"])
    t.p(21, 15, C["branco"])
    t.p(22, 15, C["branco"])
    return t


# ---------------------------------------------------------------- efeitos de 64×64
def domo(i: int) -> Tela:
    """Domo arcano (6) cobrindo o raio 1 em volta do centro: cresce (0–3) e fica cintilando (4–5)."""
    t = Tela(64, 64)
    cx, cy = 32, 44
    r = (10, 20, 27, 31, 31, 31)[i]
    for y in range(64):                                       # casca: borda mais opaca que o miolo
        for x in range(64):
            dx, dy = (x + 0.5 - cx) / r, (y + 0.5 - cy) / (r * 0.95)
            if dy > 0:
                dy = (y + 0.5 - cy) / (r * 0.5)               # metade de baixo: elipse do chão
            d = dx * dx + dy * dy
            if d > 1:
                continue
            borda = d > 0.82
            cor = C["ciano"] if borda else C["azul_cl"] if d > 0.5 else C["azul"]
            t.p(x, y, cor, 200 if borda else int(40 + 50 * d))
    anel(t, cx, cy, r, 1.5, C["branco"], 170, achata=0.5)    # aro no chão
    for k in range(5):                                        # brilho de cima-esquerda
        a = math.radians(205 + k * 9)
        t.p(cx + math.cos(a) * (r - 4), cy + math.sin(a) * (r - 4) * 0.95, C["branco"], 230)
    if i >= 4:                                                # runas hexagonais cintilando
        rng = random.Random(i)
        for _ in range(9):
            a, d = rng.uniform(math.pi, 2 * math.pi), rng.uniform(0.3, 0.85)
            estrela(t, round(cx + math.cos(a) * r * d), round(cy + math.sin(a) * r * d * 0.95), 1,
                    C["branco"], C["ciano"], 220)
    return t


def _arco_corte(t: Tela, cx, cy, r, a0, a1, alfa=255, achata=1.0, grosso=4) -> None:
    """Meia-lua de corte entre os ângulos a0→a1 (graus): mais grossa no meio, fio branco por fora."""
    passos = max(8, int(abs(a1 - a0) * r / 25))
    for s in range(passos + 1):
        f = s / passos
        a = math.radians(a0 + (a1 - a0) * f)
        g = max(1, round(grosso * math.sin(math.pi * f)))
        for k in range(g + 1):
            rr = r - k
            cor = C["branco"] if k == 0 else C["gelo"] if k == 1 else C["aco_cl"] if k < g else C["azul_cl"]
            t.p(cx + math.cos(a) * rr, cy + math.sin(a) * rr * achata, cor, int(alfa * (0.55 + 0.45 * f)))


def varredura(i: int) -> Tela:
    """Varredura (5): arco de corte à frente (direita) do herói no centro; o cliente gira."""
    t = Tela(64, 64)
    a0, a1 = ((-75, -40), (-75, 10), (-70, 70), (-40, 75), (0, 75))[i]
    alfa = (220, 255, 255, 180, 90)[i]
    _arco_corte(t, 32, 32, 24, a0, a1, alfa, grosso=(3, 5, 7, 6, 3)[i])
    if i == 2:
        for a in (-50, 0, 50):                                # brilho nos 3 tiles atingidos
            estrela(t, round(32 + math.cos(math.radians(a)) * 24), round(32 + math.sin(math.radians(a)) * 24), 2,
                    C["branco"], C["amarelo"])
    return t


def giro(i: int) -> Tela:
    """Giro (6): corte circular em volta do herói (elipse do chão isométrico), sem direção."""
    t = Tela(64, 64)
    inicio = i * 75
    alfa = (255, 255, 255, 230, 160, 80)[i]
    comprimento = (120, 200, 260, 330, 330, 330)[i]
    _arco_corte(t, 32, 38, 28, inicio, inicio + comprimento, alfa, achata=0.5, grosso=6)
    if 2 <= i <= 3:
        for a in range(0, 360, 45):                           # faíscas nos 8 vizinhos
            if (a // 45 + i) % 2 == 0:
                estrela(t, round(32 + math.cos(math.radians(a)) * 28), round(38 + math.sin(math.radians(a)) * 14),
                        1, C["branco"], C["amarelo"])
    return t


# ---------------------------------------------------------------- lobo espiritual
ESPECTRO = {  # cor original do lobo → (cor fantasma, alfa): contorno aceso, corpo bem translúcido
    C["contorno"]: (C["ciano"], 215), C["cinza_esc"]: (C["azul"], 140), C["cinza"]: (C["azul_cl"], 140),
    C["aco"]: (C["ciano"], 150), C["aco_cl"]: (C["menta"], 170), C["amarelo"]: (C["branco"], 255),
    C["branco"]: (C["branco"], 255),
}


def lobo_espiritual() -> Image.Image:
    quadros = []
    for n, pose in enumerate(personagens.POSES):
        t = personagens.Tela()
        personagens.lobo(t, pose)
        img = contornar(t.img)
        px = img.load()
        for y in range(32):
            for x in range(32):
                r, g, b, a = px[x, y]
                if a:
                    cor, alfa = ESPECTRO.get((r, g, b), (C["azul_cl"], 140))
                    px[x, y] = cor + (alfa,)
        rng = random.Random(n)
        for k in range(5):                                    # fiapos de alma saindo da cauda
            x, y = 3 - k * 0.6 + rng.uniform(-1, 1), 15 + (n % 2) - k * 1.5 + rng.uniform(-1, 1)
            if 0 <= x < 32 and 0 <= y < 32:
                px[int(x), int(y)] = C["ciano"] + (200 - k * 30,)
        quadros.append(img)
    folha = Image.new("RGBA", (32 * len(quadros), 32))
    for n, q in enumerate(quadros):
        folha.alpha_composite(q, (32 * n, 0))
    return folha


# ---------------------------------------------------------------- catálogo, verificação e prancha
# nome → (função, quadros, lado, fps, loop, centro, pivô (só direcionais))
EFEITOS = {
    "explosao": (explosao, 8, 32, 14, False, (16, 16), None),
    "chamas_chao": (chamas_chao, 4, 32, 8, True, (16, 16), None),
    "gelo_chao": (gelo_chao, 1, 32, 1, False, (16, 16), None),
    "raio": (raio, 6, 32, 14, False, (16, 26), None),
    "corrente": (corrente, 4, 32, 16, True, (16, 16), (0, 16)),
    "muralha": (muralha, 1, 32, 1, False, (16, 16), None),
    "fumaca": (fumaca, 4, 32, 6, True, (16, 16), None),
    "domo": (domo, 6, 64, 10, False, (32, 44), None),
    "teleporte": (teleporte, 8, 32, 14, False, (16, 27), None),
    "raizes": (raizes, 4, 32, 10, False, (16, 26), None),
    "cura_area": (cura_area, 6, 32, 10, False, (16, 24), None),
    "espelho": (espelho, 4, 32, 8, True, (16, 26), None),
    "varredura": (varredura, 5, 64, 18, False, (32, 32), (32, 32)),
    "giro": (giro, 6, 64, 18, False, (32, 38), None),
    "impacto": (impacto, 4, 32, 16, False, (16, 16), None),
    "estocada": (estocada, 4, 32, 18, False, (16, 16), (0, 16)),
    "projetil_flecha": (projetil_flecha, 1, 32, 1, False, (16, 16), (16, 16)),
    "projetil_magico": (projetil_magico, 4, 32, 12, True, (16, 16), (16, 16)),
}


# projéteis pré-girados nas 16 direções (o pivô é o centro do giro); os que levam contorno depois de girar
PRE_GIRADOS = {"projetil_flecha", "projetil_magico"}
CONTORNO_DEPOIS = {"projetil_flecha"}


def direcoes(nome: str) -> tuple[float, ...]:
    return ANGULOS if nome in PRE_GIRADOS else (0.0,)


def faixa(nome: str) -> Image.Image:
    """Quadros lado a lado; nos pré-girados, direção por direção (quadro = direção × quadros + i)."""
    fn, n, lado, *_, pivo = EFEITOS[nome]
    angulos = direcoes(nome)
    folha = Image.new("RGBA", (lado * n * len(angulos), lado))
    for d, graus in enumerate(angulos):
        for i in range(n):
            q = fn(i).img
            assert q.size == (lado, lado), (nome, i, q.size)
            if nome in PRE_GIRADOS:
                q = girar_pixel(q, graus, pivo)
            if nome in CONTORNO_DEPOIS:
                q = contornar(q)
            folha.alpha_composite(q, ((d * n + i) * lado, 0))
    return quantizar_alfa(folha)


def verificar(nome: str, img: Image.Image, tamanho, degraus: bool = True) -> None:
    assert img.size == tamanho, (nome, img.size, tamanho)
    lado = tamanho[1]
    for i in range(tamanho[0] // lado):                       # nenhum quadro vazio
        assert img.crop((i * lado, 0, (i + 1) * lado, lado)).getbbox(), f"{nome}: quadro {i} vazio"
    for r, g, b, a in img.getdata():
        if a:
            assert (r, g, b) in PALETA, (nome, (r, g, b))
            assert not degraus or a in NIVEIS_ALFA, (nome, "alfa fora dos degraus", a)


CENTRO_CENA = (80, 40)       # centro do chão do tile (1, 1) na salinha 4×4 de _cena_fundo


def _cena_fundo(colunas: int, linhas: int) -> Image.Image:
    """Piso isométrico da Floresta (masmorra.png, quadro 0) para ver o efeito em cima do mapa."""
    tiles = Image.open(os.path.join(ASSETS, "mundo", "masmorra.png")).convert("RGBA")
    piso = tiles.crop((0, 0, 32, 32))
    cena = Image.new("RGBA", (colunas * 32 + 32, linhas * 16 + 48), (29, 27, 44, 255))
    for x in range(colunas):
        for y in range(linhas):
            cena.alpha_composite(piso, ((x - y) * 16 + (linhas - 1) * 16 + 16, (x + y) * 8 + 8))
    return cena


def prancha(faixas: dict[str, Image.Image], lobo: Image.Image) -> Image.Image:
    """Cada efeito: a faixa ampliada ×3 e, ao lado, o quadro do meio sobre a salinha isométrica ×3."""
    fator = 3
    fundo = _cena_fundo(4, 4)
    linhas = []
    for nome, f in faixas.items():
        _, n, lado, _, loop, centro, pivo = EFEITOS[nome]
        meio = (n - 1) // 2 if n > 1 else 0
        cena = fundo.copy()
        cx, cy = CENTRO_CENA                                  # centro do chão do tile (1, 1)
        cena.alpha_composite(f.crop((meio * lado, 0, (meio + 1) * lado, lado)), (cx - centro[0], cy - centro[1]))
        rotulo = f"{nome}  {n} quadros {lado}x{lado}{'  loop' if loop else ''}{'  direcional' if pivo else ''}"
        mostra = f
        if nome in PRE_GIRADOS:                               # 1º quadro de cada uma das 16 direções
            k = len(ANGULOS)
            mostra = Image.new("RGBA", (lado * k, lado))
            for d in range(k):
                mostra.alpha_composite(f.crop((d * n * lado, 0, (d * n + 1) * lado, lado)), (d * lado, 0))
            rotulo += f"  {k} direcoes pre-giradas"
        linhas.append((rotulo, ampliar(mostra, fator, (42, 39, 64, 255)), ampliar(cena, 2, (29, 27, 44, 255))))
    largura = max(a.width + c.width for _, a, c in linhas) + 56
    altura = sum(max(a.height, c.height) + 30 for _, a, c in linhas) + lobo.height * 4 + 60
    folha = Image.new("RGBA", (largura, altura), (29, 27, 44, 255))
    d = ImageDraw.Draw(folha)
    y = 16
    for rotulo, ampliada, cena in linhas:
        d.text((16, y), rotulo, fill=(240, 238, 248, 255))
        folha.alpha_composite(ampliada, (16, y + 14))
        folha.alpha_composite(cena, (16 + ampliada.width + 24, y + 14))
        y += max(ampliada.height, cena.height) + 30
    d.text((16, y), "personagens/lobo_espiritual.png (8 quadros, translucido)", fill=(240, 238, 248, 255))
    folha.alpha_composite(ampliar(lobo, 4, (42, 39, 64, 255)), (16, y + 14))
    return folha


def main() -> None:
    os.makedirs(DESTINO, exist_ok=True)
    faixas, indice = {}, {}
    for nome, (_, n, lado, fps, loop, centro, pivo) in EFEITOS.items():
        f = faixa(nome)
        verificar(nome, f, (n * lado * len(direcoes(nome)), lado))
        f.save(os.path.join(DESTINO, f"{nome}.png"))
        faixas[nome] = f
        indice[nome] = {"quadro": lado, "quadros": n, "fps": fps, "loop": loop, "centro": list(centro)}
        if pivo:
            indice[nome]["pivo"] = list(pivo)
            if nome in PRE_GIRADOS:
                indice[nome]["angulos"] = [round(a, 2) for a in ANGULOS]
            else:
                indice[nome]["direcao"] = "direita"
    with open(os.path.join(DESTINO, "indice.json"), "w", encoding="utf-8") as arq:
        json.dump(indice, arq, ensure_ascii=False, indent=1)
        arq.write("\n")
    lobo = lobo_espiritual()
    verificar("lobo_espiritual", lobo, (256, 32), degraus=False)
    lobo.save(LOBO)
    prancha(faixas, lobo).save(os.path.join(AQUI, "prancha_v3_vfx.png"))
    print(f"ok: {len(faixas)} efeitos em {DESTINO} + lobo espiritual")


if __name__ == "__main__":
    main()
