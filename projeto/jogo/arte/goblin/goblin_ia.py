"""Versão B: rascunho de IA (Pollinations/Sana, grátis, sem conta) convertido em pixel art
só com limpeza automática: remove o fundo, reduz para a escala do pack, aplica a paleta
de 33 cores, tira pixels órfãos e contorna. Nenhum retoque manual.

Gera goblin_B.png (folha 6×1: 2 quadros parado + os mesmos 2 repetidos como "andar",
porque um rascunho estático não traz animação de pernas) e uma prévia ampliada.
"""
from __future__ import annotations

import os
import sys
from collections import deque

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pixel import ampliar, aplicar_paleta, contornar, folha, no_quadro, paleta_do_pack, remover_orfaos  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
RASCUNHO = os.path.join(AQUI, "ia_bruto", "goblin_s11.jpg")
ALTURA_ALVO = 22          # goblin um pouco menor que os heróis do pack (~24 px)
TOLERANCIA_FUNDO = 38


def _dist(a, b) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def remover_fundo(img: Image.Image) -> Image.Image:
    """Inunda a partir das bordas tudo que for parecido com a cor do fundo."""
    img = img.convert("RGB")
    w, h = img.size
    px = img.load()
    cantos = [px[2, 2], px[w - 3, 2], px[2, h // 2], px[w - 3, h // 2]]
    fundo = tuple(sum(c[i] for c in cantos) // len(cantos) for i in range(3))
    visto = [[False] * w for _ in range(h)]
    fila = deque([(x, 0) for x in range(w)] + [(x, h - 1) for x in range(w)]
                 + [(0, y) for y in range(h)] + [(w - 1, y) for y in range(h)])
    while fila:
        x, y = fila.popleft()
        if not (0 <= x < w and 0 <= y < h) or visto[y][x]:
            continue
        r, g, b = px[x, y]
        saturacao = max(r, g, b) - min(r, g, b)
        # fundo ou sombra no chão (cinza, pouco saturado)
        if _dist((r, g, b), fundo) > TOLERANCIA_FUNDO and saturacao > 28:
            continue
        visto[y][x] = True
        fila.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    saida = Image.new("RGBA", (w, h))
    out = saida.load()
    for y in range(h):
        for x in range(w):
            if not visto[y][x]:
                out[x, y] = px[x, y] + (255,)
    return saida


def maior_componente(img: Image.Image) -> Image.Image:
    """Mantém só o maior pedaço opaco conectado: descarta ruído de JPEG e restos de marca d'água."""
    w, h = img.size
    px = img.load()
    rotulo = [[0] * w for _ in range(h)]
    maior, maior_id, atual = 0, 0, 0
    for y0 in range(h):
        for x0 in range(w):
            if px[x0, y0][3] == 0 or rotulo[y0][x0]:
                continue
            atual += 1
            tamanho, fila = 0, deque([(x0, y0)])
            rotulo[y0][x0] = atual
            while fila:
                x, y = fila.popleft()
                tamanho += 1
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h and px[nx, ny][3] and not rotulo[ny][nx]:
                        rotulo[ny][nx] = atual
                        fila.append((nx, ny))
            if tamanho > maior:
                maior, maior_id = tamanho, atual
    saida = Image.new("RGBA", (w, h))
    out = saida.load()
    for y in range(h):
        for x in range(w):
            if rotulo[y][x] == maior_id:
                out[x, y] = px[x, y]
    return saida


def reduzir(img: Image.Image, altura: int) -> Image.Image:
    img = img.crop(img.getbbox())
    largura = max(1, round(img.width * altura / img.height))
    cor = img.convert("RGB").resize((largura, altura), Image.BOX)
    alfa = img.getchannel("A").resize((largura, altura), Image.BOX).point(lambda a: 255 if a >= 128 else 0)
    cor.putalpha(alfa)
    return cor


def respirar(quadro: Image.Image) -> Image.Image:
    """Segundo quadro de 'parado': tudo acima das pernas desce 1 px."""
    caixa = quadro.getbbox()
    corte = caixa[3] - 4
    novo = quadro.copy()
    novo.paste((0, 0, 0, 0), (0, 0, 32, corte + 1))
    novo.alpha_composite(quadro.crop((0, 0, 32, corte)), (0, 1))
    return novo


def processar(rascunho: str) -> Image.Image:
    bruto = Image.open(rascunho).convert("RGB")
    bruto = bruto.crop((0, 0, bruto.width, int(bruto.height * 0.9)))   # corta a marca d'água
    sem_fundo = maior_componente(remover_fundo(bruto))
    pequeno = reduzir(sem_fundo, ALTURA_ALVO)
    limpo = remover_orfaos(aplicar_paleta(pequeno, paleta_do_pack(), saturacao=1.5))
    return no_quadro(contornar(limpo))


def main() -> None:
    base = processar(RASCUNHO)
    quadros = [base, respirar(base)] * 3
    sheet = folha(quadros, 6)
    sheet.save(os.path.join(AQUI, "goblin_B.png"))
    ampliar(sheet, 8).save(os.path.join(AQUI, "goblin_B_x8.png"))
    print("ok: goblin_B.png", sheet.size)


if __name__ == "__main__":
    main()
