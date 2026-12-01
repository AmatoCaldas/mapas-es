"""Versão C: rascunho de IA + retoque. Parte do resultado automático da versão B (que dá a
pose: braço erguido com a adaga, pernas abertas) e corrige o que a IA errou, como um
artista faria no Aseprite:
  - sombreamento refeito com a mesma luz do pack (de cima, à esquerda);
  - orelhas de goblin, rosto legível (olhos amarelos com pupila, boca com dente);
  - tanga com cinto, botas e uma adaga nítida;
  - pernas separadas em duas metades para gerar a caminhada.
Gera goblin_C.png (2 quadros parado + 4 andando) e uma prévia ampliada.
"""
from __future__ import annotations

import os
import sys

from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
sys.path.insert(0, AQUI)
from pixel import CONTORNO, ampliar, contornar, folha  # noqa: E402
from goblin_ia import RASCUNHO, processar  # noqa: E402
from goblin_codigo import (BOCA, BOTA, BOTA_CLARA, CABO, CINTO, DENTE, LAMINA,  # noqa: E402
                           LAMINA_FIO, OLHO, PELE, PUPILA, TUNICA)

LINHA_PERNAS = 25          # na versão B, as pernas começam na linha 25
MEIO_PERNAS = 15           # coluna que separa a perna esquerda da direita


def mascara(base: Image.Image) -> set[tuple[int, int]]:
    """Pixels do corpo (opacos e que não são contorno) — a silhueta que a IA desenhou."""
    px = base.load()
    return {(x, y) for y in range(32) for x in range(32) if px[x, y][3] and px[x, y][:3] != CONTORNO}


def sombrear(img: Image.Image, corpo: set) -> None:
    """Rampa de 4 tons de pele pela forma: borda de cima/esquerda clara, de baixo/direita escura."""
    px = img.load()
    for x, y in corpo:
        claro = (x - 1, y) not in corpo or (x, y - 1) not in corpo
        escuro = (x + 1, y) not in corpo or (x, y + 1) not in corpo
        tom = "media"
        if claro and not escuro:
            tom = "brilho" if y < 13 else "clara"
        elif escuro and not claro:
            tom = "escura"
        px[x, y] = PELE[tom] + (255,)


def pintar(img: Image.Image, pontos, cor) -> None:
    px = img.load()
    for x, y in pontos:
        px[x, y] = cor + (255,)


def retocar(base: Image.Image) -> Image.Image:
    corpo = mascara(base)
    img = Image.new("RGBA", (32, 32))
    sombrear(img, corpo)
    # orelhas compridas (a IA não desenhou)
    pintar(img, [(8, 12), (7, 12), (6, 11), (5, 11), (8, 13), (7, 13)], PELE["clara"])
    pintar(img, [(4, 10), (6, 13)], PELE["media"])
    pintar(img, [(20, 13), (21, 13), (22, 12), (23, 12), (20, 14), (21, 14)], PELE["media"])
    pintar(img, [(24, 11), (22, 14)], PELE["escura"])
    # rosto voltado para SE
    for ox in (11, 15):
        pintar(img, [(ox, 12), (ox + 1, 12)], PELE["escura"])                 # sobrancelhas
        pintar(img, [(ox, 13), (ox + 1, 13), (ox, 14)], OLHO)
        pintar(img, [(ox + 1, 14)], PUPILA)
    pintar(img, [(14, 15)], PELE["escura"])                                    # nariz
    pintar(img, [(12, 16), (13, 16), (14, 16), (15, 16)], BOCA)
    pintar(img, [(14, 16)], DENTE)
    # tanga com cinto (linhas 21–24, dentro da silhueta)
    for x, y in corpo:
        if y == 21:
            pintar(img, [(x, y)], CINTO)
        elif 22 <= y <= 24:
            tom = "clara" if (x - 1, y) not in corpo else ("escura" if (x + 1, y) not in corpo or y == 24 else "media")
            pintar(img, [(x, y)], TUNICA[tom])
    pintar(img, [(14, 21)], (250, 213, 47))                                    # fivela
    # botas nas duas últimas linhas das pernas
    for x, y in corpo:
        if y >= 29:
            pintar(img, [(x, y)], BOTA_CLARA if (x - 1, y) not in corpo else BOTA)
    # adaga na mão erguida
    pintar(img, [(22, 10)], CABO)
    pintar(img, [(23, 9), (24, 8), (25, 7)], LAMINA)
    pintar(img, [(23, 10), (24, 9), (25, 8)], LAMINA_FIO)
    return img


def mover_pernas(img: Image.Image, sobe_esq: int, sobe_dir: int, dy_corpo: int) -> Image.Image:
    """Recompõe o quadro: o tronco desce dy_corpo px; cada perna pode subir 1 px."""
    novo = Image.new("RGBA", (32, 32))
    tronco = img.crop((0, 0, 32, LINHA_PERNAS))
    novo.alpha_composite(tronco, (0, dy_corpo))
    for x0, x1, sobe in ((0, MEIO_PERNAS, sobe_esq), (MEIO_PERNAS, 32, sobe_dir)):
        perna = img.crop((x0, LINHA_PERNAS, x1, 32))
        novo.alpha_composite(perna, (x0, LINHA_PERNAS - sobe))
    return contornar(novo)


def main() -> None:
    retocado = retocar(processar(RASCUNHO))
    parado = [mover_pernas(retocado, 0, 0, 0), mover_pernas(retocado, 0, 0, 1)]
    andando = [mover_pernas(retocado, 0, 1, 0), mover_pernas(retocado, 0, 0, 1),
               mover_pernas(retocado, 1, 0, 0), mover_pernas(retocado, 0, 0, 1)]
    sheet = folha(parado + andando, 6)
    sheet.save(os.path.join(AQUI, "goblin_C.png"))
    ampliar(sheet, 8).save(os.path.join(AQUI, "goblin_C_x8.png"))
    print("ok: goblin_C.png", sheet.size)


if __name__ == "__main__":
    main()
