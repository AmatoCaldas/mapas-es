"""Utilitários de pixel art do MAPAS: paleta do pack, contorno, limpeza e folhas de sprites.

Tudo trabalha em quadros de 32×32 (o tamanho dos personagens do Tiny Tactics) e na
paleta de 33 cores extraída do próprio pack, para que qualquer asset novo combine com ele.
"""
from __future__ import annotations

import glob
import os

from PIL import Image, ImageEnhance

AQUI = os.path.dirname(os.path.abspath(__file__))
PACK = os.path.join(AQUI, "tinytactics")
QUADRO = 32
CONTORNO = (55, 41, 113)          # roxo-escuro usado no contorno dos heróis do pack
VIZINHOS4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


def paleta_do_pack() -> list[tuple[int, int, int]]:
    cores = set()
    for arquivo in glob.glob(os.path.join(PACK, "*.png")):
        for r, g, b, a in Image.open(arquivo).convert("RGBA").getdata():
            if a > 0:
                cores.add((r, g, b))
    return sorted(cores)


def _lab(cor):
    """sRGB (0–255) → CIE Lab (D65). Distância em Lab respeita o matiz: um verde
    escuro continua verde, em vez de cair num roxo de luminância parecida."""
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in cor)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116  # noqa: E731
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def cor_mais_proxima(cor, paleta):
    alvo = _lab(cor)
    return min(paleta, key=lambda p: sum((a - b) ** 2 for a, b in zip(_lab(p), alvo)))


def aplicar_paleta(img: Image.Image, paleta, saturacao: float = 1.0) -> Image.Image:
    img = img.convert("RGBA")
    if saturacao != 1.0:
        alfa = img.getchannel("A")
        img = ImageEnhance.Color(img.convert("RGB")).enhance(saturacao).convert("RGBA")
        img.putalpha(alfa)
    cache, saida = {}, []
    for r, g, b, a in img.getdata():
        if a < 128:
            saida.append((0, 0, 0, 0))
            continue
        if (r, g, b) not in cache:
            cache[(r, g, b)] = cor_mais_proxima((r, g, b), paleta)
        saida.append(cache[(r, g, b)] + (255,))
    novo = Image.new("RGBA", img.size)
    novo.putdata(saida)
    return novo


def contornar(img: Image.Image, cor=CONTORNO) -> Image.Image:
    """Contorno de 1 px por fora da silhueta (vizinhança de 4), como no pack."""
    img = img.copy()
    px = img.load()
    w, h = img.size
    borda = [(x, y) for y in range(h) for x in range(w) if px[x, y][3] == 0 and any(
        0 <= x + dx < w and 0 <= y + dy < h and px[x + dx, y + dy][3] > 0 and px[x + dx, y + dy][:3] != cor
        for dx, dy in VIZINHOS4)]
    for x, y in borda:
        px[x, y] = cor + (255,)
    return img


def remover_orfaos(img: Image.Image) -> Image.Image:
    """Apaga pixels opacos sem nenhum vizinho opaco (ruído típico de imagem de IA reduzida)."""
    img = img.copy()
    px = img.load()
    w, h = img.size
    for y in range(h):
        for x in range(w):
            if px[x, y][3] and not any(0 <= x + dx < w and 0 <= y + dy < h and px[x + dx, y + dy][3]
                                       for dx, dy in VIZINHOS4):
                px[x, y] = (0, 0, 0, 0)
    return img


def no_quadro(sprite: Image.Image, pe_y: int = 30) -> Image.Image:
    """Centraliza o sprite num quadro 32×32 com os pés na linha pe_y."""
    caixa = sprite.getbbox()
    sprite = sprite.crop(caixa)
    quadro = Image.new("RGBA", (QUADRO, QUADRO))
    x = (QUADRO - sprite.width) // 2
    y = max(0, pe_y + 1 - sprite.height)
    quadro.alpha_composite(sprite, (x, y))
    return quadro


def folha(quadros: list[Image.Image], colunas: int) -> Image.Image:
    linhas = -(-len(quadros) // colunas)
    sheet = Image.new("RGBA", (colunas * QUADRO, linhas * QUADRO))
    for i, q in enumerate(quadros):
        sheet.alpha_composite(q, ((i % colunas) * QUADRO, (i // colunas) * QUADRO))
    return sheet


# Transparência em degraus, como em pixel art: o efeito some em faixas nítidas em vez de um degradê de
# 200 tons (que soma com o chão e vira borrão). 40 guarda os brilhos fracos (cura, espelho, domo).
NIVEIS_ALFA = (40, 100, 170, 255)
ALFA_MINIMO = 12                  # abaixo disso o pixel some


def quantizar_alfa(img: Image.Image) -> Image.Image:
    """Leva o alfa de cada pixel ao degrau mais perto de NIVEIS_ALFA (a cor fica como está)."""
    img = img.convert("RGBA").copy()
    px = img.load()
    w, h = img.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a == 0 or a in NIVEIS_ALFA:
                continue
            px[x, y] = (r, g, b, 0 if a < ALFA_MINIMO else min(NIVEIS_ALFA, key=lambda n: abs(n - a)))
    return img


def _scale2x(img: Image.Image) -> Image.Image:
    """Scale2x (EPX): dobra o tamanho completando as diagonais sem inventar cor nova."""
    w, h = img.size
    px = img.load()
    novo = Image.new("RGBA", (w * 2, h * 2))
    out = novo.load()
    for y in range(h):
        for x in range(w):
            e = px[x, y]
            b = px[x, y - 1] if y > 0 else e
            d = px[x - 1, y] if x > 0 else e
            f = px[x + 1, y] if x < w - 1 else e
            hh = px[x, y + 1] if y < h - 1 else e
            out[2 * x, 2 * y] = d if d == b and b != f and d != hh else e
            out[2 * x + 1, 2 * y] = f if b == f and b != d and f != hh else e
            out[2 * x, 2 * y + 1] = d if d == hh and d != b and hh != f else e
            out[2 * x + 1, 2 * y + 1] = f if hh == f and d != hh and b != f else e
    return novo


def girar_pixel(img: Image.Image, graus: float, centro: tuple[float, float]) -> Image.Image:
    """Gira pixel art sem serrilhar (RotSprite, o do Aseprite): Scale2x 3× (8×), gira no vizinho mais
    próximo e volta ao tamanho pegando o meio de cada bloco. `graus` no sentido horário da tela
    (y para baixo), em volta de `centro`. Múltiplos de 90° são exatos (transposição)."""
    img = img.convert("RGBA")
    quarto = round(graus / 90) % 4
    if abs(graus - 90 * round(graus / 90)) < 1e-9 and centro == (img.width / 2, img.height / 2):
        return img if quarto == 0 else img.transpose(
            (Image.Transpose.ROTATE_270, Image.Transpose.ROTATE_180, Image.Transpose.ROTATE_90)[quarto - 1])
    grande = _scale2x(_scale2x(_scale2x(img)))
    girada = grande.rotate(-graus, resample=Image.NEAREST, center=(centro[0] * 8, centro[1] * 8))
    return girada.resize(img.size, Image.NEAREST)


def ampliar(img: Image.Image, fator: int, fundo=(40, 40, 48, 255)) -> Image.Image:
    base = Image.new("RGBA", img.size, fundo)
    base.alpha_composite(img)
    return base.resize((img.width * fator, img.height * fator), Image.NEAREST)
