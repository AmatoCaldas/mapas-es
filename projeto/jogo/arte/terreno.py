"""Tiles de terreno do MAPAS a partir do Tiny Tactics, recolorindo o que o pack não tem.

Saída: cliente/public/assets/terreno.png — uma faixa com um tile 32×32 por tipo de terreno,
na ordem dos ids da tabela TERRENO: 1 Grama, 2 Areia, 3 Lama, 4 Neve, 5 Água, 6 Pedra.
A recoloração troca cada tom de uma família (verdes ou laranjas) pelo tom de mesma
posição na rampa nova, ordenada por luminância — mantém o sombreamento do original.
"""
from __future__ import annotations

import colorsys
import os
import sys

from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from pixel import ampliar  # noqa: E402

TILESET = os.path.join(AQUI, "tinytactics", "20240420tinyTacticsTileset00.png")
DESTINO = os.path.join(os.path.dirname(AQUI), "cliente", "public", "assets", "terreno.png")
GRAMA, TERRA, AGUA, PEDRA_CUBO = 1, 12, 33, 88

RAMPA_AREIA = [(245, 161, 58), (250, 213, 47), (250, 225, 170), (250, 241, 227)]
RAMPA_LAMA = [(78, 24, 104), (125, 66, 110), (107, 106, 156), (175, 65, 125)]
RAMPA_NEVE = [(132, 189, 195), (168, 227, 209), (215, 239, 198), (250, 241, 227)]


def quadro(tiles: Image.Image, indice: int) -> Image.Image:
    c, r = indice % 16, indice // 16
    return tiles.crop((c * 32, r * 32, c * 32 + 32, r * 32 + 32))


def _luminancia(cor) -> float:
    return 0.2126 * cor[0] + 0.7152 * cor[1] + 0.0722 * cor[2]


def _matiz(cor) -> float:
    return colorsys.rgb_to_hsv(*(c / 255 for c in cor))[0] * 360


def recolorir(tile: Image.Image, familia, rampa) -> Image.Image:
    """Troca as cores da família (função matiz → bool) pela rampa, preservando a ordem de luz."""
    cores = sorted({p[:3] for p in tile.getdata() if p[3] and familia(_matiz(p[:3]))}, key=_luminancia)
    mapa = {cor: rampa[min(len(rampa) - 1, i * len(rampa) // max(len(cores), 1))] for i, cor in enumerate(cores)}
    novo = tile.copy()
    novo.putdata([mapa[p[:3]] + (p[3],) if p[3] and p[:3] in mapa else p for p in tile.getdata()])
    return novo


def main() -> None:
    tiles = Image.open(TILESET).convert("RGBA")
    verdes = lambda h: 60 <= h <= 170          # noqa: E731
    laranjas = lambda h: h <= 45 or h >= 330   # noqa: E731
    faixa = [
        quadro(tiles, GRAMA),
        recolorir(quadro(tiles, TERRA), laranjas, RAMPA_AREIA),
        recolorir(quadro(tiles, TERRA), laranjas, RAMPA_LAMA),
        recolorir(quadro(tiles, GRAMA), verdes, RAMPA_NEVE),
        quadro(tiles, AGUA),
        quadro(tiles, PEDRA_CUBO),
    ]
    saida = Image.new("RGBA", (32 * len(faixa), 32))
    for i, t in enumerate(faixa):
        saida.alpha_composite(t, (32 * i, 0))
    os.makedirs(os.path.dirname(DESTINO), exist_ok=True)
    saida.save(DESTINO)
    ampliar(saida, 4).save(os.path.join(AQUI, "prancha_terreno.png"))
    print("ok:", DESTINO)


if __name__ == "__main__":
    main()
