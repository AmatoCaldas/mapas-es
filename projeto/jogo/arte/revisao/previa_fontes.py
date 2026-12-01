"""Prévia da Fase 2 (fonte pixel): os textos de título e de número do jogo nas fontes de hoje (Palatino e
Consolas, suavizadas) e em duas fontes pixel com acentos (Google Fonts, licença OFL), sem
suavização e no tamanho exato da grade de cada uma (Jersey 10: 1 em = 18,67 px; Jacquard 12: 21 px —
medido nos contornos). A Pixelify Sans saiu: não tem grade e deforma sem suavização. Só gera a imagem.

Uso: python revisao/previa_fontes.py <pasta com os .ttf baixados>   (de projeto/jogo/arte)
"""
from __future__ import annotations

import glob
import os
import sys

from PIL import Image, ImageDraw, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
WINDOWS = r"C:\Windows\Fonts"
FUNDO, PAINEL = (20, 18, 30), (42, 39, 64)
OURO, CREME, CINZA = (245, 161, 58), (250, 225, 170), (201, 195, 221)
JERSEY, JACQUARD = 1400 / 75, 1260 / 60                   # 1 em em px na grade nativa (contornos)
FATOR = 2                                                    # como no jogo a 125%: ~2 px de tela por px da fonte

TITULOS = ["JOGAR", "ACAMPAMENTO", "EXPEDIÇÃO", "CONFIGURAÇÕES"]
TEXTO = "Partir em expedição · Pântano"
NUMEROS = "♥ 100/100   Andar 1/3   ⚑ 17   ◆ 250"


def fonte(padrao: str, tamanho: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(glob.glob(padrao)[0], tamanho)


def bloco(titulo: ImageFont.FreeTypeFont, numero: ImageFont.FreeTypeFont, pixel: bool, caixa_mista: bool = False) -> Image.Image:
    """Um cartão com os títulos, uma frase e a linha de números, desenhado em 1× e ampliado."""
    img = Image.new("RGB", (300, 128), PAINEL)
    d = ImageDraw.Draw(img)
    d.fontmode = "1" if pixel else "L"                       # pixel: sem suavização
    caixa = str.title if caixa_mista else (lambda t: t)
    y = 6
    for i, t in enumerate(TITULOS[:2]):
        d.text((8, y), caixa(t), font=titulo, fill=OURO if i == 0 else CREME)
        y += int(titulo.size) + 2
    d.text((8, y), caixa(TITULOS[2]) + "  " + TITULOS[3].title(), font=titulo, fill=CREME)
    y += int(titulo.size) + 6
    d.text((8, y), TEXTO, font=numero, fill=CINZA)
    y += int(numero.size) + 2
    d.text((8, y), NUMEROS, font=numero, fill=CREME)
    return img.resize((img.width * FATOR, img.height * FATOR), Image.NEAREST)


def main() -> None:
    pasta = sys.argv[1]
    opcoes = [
        ("hoje: Palatino + Consolas (suavizadas)",
         fonte(os.path.join(WINDOWS, "pala.ttf"), 14), fonte(os.path.join(WINDOWS, "consola.ttf"), 9), False),
        ("Jersey 10 em tudo (encorpada, legivel)",
         fonte(os.path.join(pasta, "Jersey10_*.ttf"), JERSEY), fonte(os.path.join(pasta, "Jersey10_*.ttf"), JERSEY), True, False),
        ("Jacquard 12 nos titulos (fantasia, caixa mista) + Jersey 10 no resto",
         fonte(os.path.join(pasta, "Jacquard12_*.ttf"), JACQUARD), fonte(os.path.join(pasta, "Jersey10_*.ttf"), JERSEY), True, True),
        ("Jacquard 12 em CAIXA ALTA (por que nao)",
         fonte(os.path.join(pasta, "Jacquard12_*.ttf"), JACQUARD), fonte(os.path.join(pasta, "Jersey10_*.ttf"), JERSEY), True, False),
    ]
    blocos = [(nome, bloco(t, n, p, *mista)) for nome, t, n, p, *mista in opcoes]
    w, h = blocos[0][1].size
    folha = Image.new("RGB", (2 * (w + 24) + 8, 2 * (h + 30) + 8), FUNDO)
    d = ImageDraw.Draw(folha)
    for i, (nome, img) in enumerate(blocos):
        x, y = 16 + (i % 2) * (w + 24), 8 + (i // 2) * (h + 30)
        d.text((x, y), nome, fill=(240, 238, 248))
        folha.paste(img, (x, y + 16))
    folha.save(os.path.join(AQUI, "fase2_fontes.png"))
    print("ok")


if __name__ == "__main__":
    main()
