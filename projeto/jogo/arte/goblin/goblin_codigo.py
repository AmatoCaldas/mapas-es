"""Versão A: goblin desenhado em código, voltado para sudeste (SE), na paleta do Tiny Tactics.

Gera goblin_A.png (folha 6×1: 2 quadros parado + 4 quadros andando) e uma prévia ampliada.
"""
from __future__ import annotations

import os
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pixel import ampliar, contornar, folha  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))

# cores — todas existem na paleta de 33 cores do pack
PELE = {"escura": (0, 171, 86), "media": (53, 205, 98), "clara": (85, 220, 52), "brilho": (169, 224, 48)}
OLHO, PUPILA = (250, 213, 47), (55, 41, 113)
BOCA, DENTE = (78, 24, 104), (250, 241, 227)
TUNICA = {"escura": (78, 24, 104), "media": (125, 66, 110), "clara": (175, 65, 125)}
CINTO, FIVELA = (245, 161, 58), (250, 213, 47)
BOTA, BOTA_CLARA = (78, 72, 131), (107, 106, 156)
LAMINA, LAMINA_FIO, CABO = (168, 227, 209), (132, 189, 195), (242, 119, 70)


class Tela:
    def __init__(self):
        self.img = Image.new("RGBA", (32, 32))
        self.px = self.img.load()

    def p(self, x: int, y: int, cor) -> None:
        if 0 <= x < 32 and 0 <= y < 32:
            self.px[x, y] = cor + (255,)

    def ret(self, x0, y0, x1, y1, cor) -> None:
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.p(x, y, cor)


def cabeca(t: Tela, dy: int) -> None:
    cx, cy, rx, ry = 15.5, 16 + dy, 6.3, 5.2
    for y in range(32):
        for x in range(32):
            nx, ny = (x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry
            d = nx * nx + ny * ny
            if d > 1:
                continue
            luz = -0.6 * nx - 0.8 * ny          # luz vindo de cima, à esquerda
            if d > 0.7 and luz < -0.15:
                tom = "escura"
            elif luz > 0.55 and d > 0.25:
                tom = "brilho"
            elif luz > 0.05:
                tom = "clara"
            else:
                tom = "media"
            t.p(x, y, PELE[tom])
    # orelhas compridas, apontando para fora e um pouco para cima
    for i, (x, y0, y1) in enumerate([(9, 14, 17), (8, 14, 16), (7, 13, 15), (6, 13, 14), (5, 12, 13), (4, 12, 12)]):
        t.ret(x, y0 + dy, x, y1 + dy, PELE["clara"] if i < 3 else PELE["media"])
        t.p(x, y1 + dy, PELE["escura"])
    for i, (x, y0, y1) in enumerate([(22, 14, 17), (23, 14, 16), (24, 13, 15), (25, 13, 14), (26, 12, 13), (27, 12, 12)]):
        t.ret(x, y0 + dy, x, y1 + dy, PELE["media"] if i < 3 else PELE["escura"])
        t.p(x, y1 + dy, PELE["escura"])
    # rosto voltado para SE: olhos deslocados para a direita, pupilas olhando para baixo-direita
    for ox in (14, 18):
        t.p(ox - 1, 15 + dy, PELE["escura"])            # sobrancelha franzida
        t.p(ox, 15 + dy, PELE["escura"])
        t.ret(ox, 16 + dy, ox + 1, 17 + dy, OLHO)
        t.p(ox + 1, 17 + dy, PUPILA)
    t.p(17, 18 + dy, PELE["escura"])                   # nariz
    t.ret(15, 19 + dy, 19, 19 + dy, BOCA)              # boca com um dente
    t.p(17, 19 + dy, DENTE)
    t.p(19, 20 + dy, PELE["escura"])


def corpo(t: Tela, dy: int, braco: int) -> None:
    t.ret(12, 21 + dy, 19, 21 + dy, TUNICA["escura"])  # sombra do queixo
    t.ret(11, 22 + dy, 20, 25 + dy, TUNICA["media"])
    t.ret(11, 22 + dy, 12, 25 + dy, TUNICA["clara"])
    t.ret(19, 22 + dy, 20, 25 + dy, TUNICA["escura"])
    t.ret(11, 24 + dy, 20, 24 + dy, CINTO)
    t.p(17, 24 + dy, FIVELA)
    t.ret(12, 26 + dy, 19, 26 + dy, TUNICA["escura"])
    # braços (balançam em oposição às pernas) e a adaga na mão direita
    t.ret(9, 22 + dy + braco, 10, 25 + dy + braco, PELE["clara"])
    t.p(9, 25 + dy + braco, PELE["media"])
    t.ret(21, 22 + dy - braco, 22, 25 + dy - braco, PELE["media"])
    t.p(22, 25 + dy - braco, PELE["escura"])
    hy = 24 + dy - braco
    t.p(23, hy, CABO)
    for i in range(1, 5):
        t.p(23 + i, hy - i, LAMINA if i < 4 else LAMINA_FIO)
        t.p(23 + i, hy - i + 1, LAMINA_FIO)


def pernas(t: Tela, sobe_esq: int, sobe_dir: int) -> None:
    for x0, sobe in ((12, sobe_esq), (17, sobe_dir)):
        t.ret(x0, 27 - sobe, x0 + 2, 28 - sobe, PELE["media"])
        t.ret(x0, 29 - sobe, x0 + 2, 30 - sobe, BOTA)
        t.p(x0, 29 - sobe, BOTA_CLARA)


def quadro(dy: int, braco: int, sobe_esq: int, sobe_dir: int) -> Image.Image:
    t = Tela()
    pernas(t, sobe_esq, sobe_dir)
    corpo(t, dy, braco)
    cabeca(t, dy)
    return contornar(t.img)


def main() -> None:
    parado = [quadro(0, 0, 0, 0), quadro(1, 0, 0, 0)]
    andando = [quadro(0, 1, 0, 1), quadro(1, 0, 0, 0), quadro(0, -1, 1, 0), quadro(1, 0, 0, 0)]
    sheet = folha(parado + andando, 6)
    sheet.save(os.path.join(AQUI, "goblin_A.png"))
    ampliar(sheet, 8).save(os.path.join(AQUI, "goblin_A_x8.png"))
    print("ok: goblin_A.png", sheet.size)


if __name__ == "__main__":
    main()
