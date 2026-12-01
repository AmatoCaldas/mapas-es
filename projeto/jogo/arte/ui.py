"""Peças de interface do MAPAS v2 em pixel art, na paleta do Tiny Tactics.

Saídas (cliente/public/assets/):
- estados/<efeito>.png — 12×12: veneno, queimadura, lento, congelado, atordoado, sangramento, escudo, ausente
- ui/logo.png — wordmark "MAPAS" 192×48 (exibido ×3), com a trilha de mapa do tesouro
- ui/fundo_menu.png — 480×270: diorama isométrico (heróis diante da entrada da masmorra)
- ui/regiao_<1..4>.png — 96×64: miniatura de cada região
- ui/icones.png — faixa 288×16 (18 ícones 16×16, na ordem de ICONES)
ui/mercador.png é do pacote F1 e não é tocado aqui.

Uso: python ui.py   (reexecutável; gera também arte/prancha_v2_ui.png)
"""
from __future__ import annotations

import math
import os
import random
import sys

from PIL import Image, ImageDraw

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from itens import ASSETS, C, ESCURO, METAL, OURO, PALETA, Tela  # noqa: E402
from mundo import TILESET, bau, parede  # noqa: E402
from mundo import piso as piso_masmorra  # noqa: E402
from pixel import ampliar, contornar  # noqa: E402

UI = os.path.join(ASSETS, "ui")
ESTADOS = os.path.join(ASSETS, "estados")
TERRENO = os.path.join(ASSETS, "terreno.png")
PERSONAGENS = os.path.join(ASSETS, "personagens")


def _contornado(t: Tela) -> Image.Image:
    return contornar(t.img)


# ---------------------------------------------------------------- ícones de estado (12×12)
def _estado(linhas, cores) -> Image.Image:
    t = Tela(12, 12)
    t.mapa(1, 1, linhas, cores)
    return _contornado(t)


ESTADO = {
    "veneno": (["...g...oo.", "...gg..oo.", "..glg.....", "..glgg..o.", ".glgggg...", ".glggggg..",
                "glgggggdg.", "gggggdddg.", ".ggggdgg..", "..gggg...."],
               {"g": C["verde"], "l": C["lima"], "d": C["verde_esc"], "o": C["lima"]}),
    "queimadura": (["....m.....", "...mo..m..", "...moo.mo.", "..mooo.mo.", ".mooyoomo.", ".moyyyoom.",
                    "mooyyyyoom", "mooyyyyoom", ".mooyyoom.", "..mmmmmm.."],
                   {"m": C["magenta"], "o": C["laranja"], "y": C["amarelo"]}),
    "lento": (["..........", "...rrrr...", "..rcccrr..", ".rcrrrcr..", ".rcrcrcr..", ".rcrrcr...",
               "..rcccr.ab", "aaarrraaab", "aaaaaaaaa.", ".bbbbbbb.."],
              {"r": C["rosa"], "c": C["salmao"], "a": C["aco_cl"], "b": C["aco"]}),
    "congelado": (["....a.....", ".a..b..a..", "..b.c.b...", "...bcb....", "abbcwcbba.", "...bcb....",
                   "..b.c.b...", ".a..b..a..", "....a.....", ".........."],
                  {"a": C["azul"], "b": C["azul_cl"], "c": C["gelo"], "w": C["branco"]}),
    "atordoado": (["...y......", "...y......", ".yyyyy....", "..yyy..o..", "..y.y.ooo.", "......o.o.",
                   ".o........", "ooo....y..", ".o....yyy.", ".......y.."],
                  {"y": C["amarelo"], "o": C["ouro"]}),
    "sangramento": (["...c......", "..ccc.....", ".ccscc....", ".csccc..c.", ".ccccc.ccc", "..ccc.cscc",
                     "......cccc", "...c...cc.", "..ccc.....", "...c......"],
                    {"c": C["carmim"], "s": C["salmao"]}),
    "escudo": (["oooooooooo", "obbbbaaaao", "obwbbaaaao", "obbbbaaaao", "obbbbaaaao", "obbbbaaaao",
                ".obbbaaao.", ".obbbaaao.", "..obbaao..", "...oooo..."],
               {"o": C["aco_cl"], "b": C["azul"], "a": C["anil"], "w": C["branco"]}),
    "ausente": (["....wwwww.", "......ww..", ".....ww...", "....wwwww.", "aaaa......", "..aa......",
                 ".aa.......", "aaaa......", "..........", ".........."],
                {"w": C["branco"], "a": C["aco_cl"]}),
}


# ---------------------------------------------------------------- ícones de UI (16×16)
def _icone(linhas, cores, x0=1, y0=1) -> Image.Image:
    t = Tela(16, 16)
    t.mapa(x0, y0, linhas, cores)
    return _contornado(t)


def icone_ouro() -> Image.Image:
    t = Tela(16, 16)
    t.elipse(7.5, 7.5, 6.5, 6.5, OURO)
    t.elipse(7.5, 7.5, 4, 4, (C["ouro"], C["ouro"], C["amarelo"], C["amarelo"]), luz=False)
    t.mapa(6, 4, [".ll", "l..", ".l.", "..l", "ll."], {"l": C["laranja"]})
    t.ret(7, 3, 7, 11, C["laranja"])
    t.p(4, 4, C["branco"])
    return _contornado(t)


def icone_engrenagem() -> Image.Image:
    t = Tela(16, 16)
    for ang in range(0, 360, 45):                       # dentes
        cx, cy = 7.5 + 5.6 * math.cos(math.radians(ang)), 7.5 + 5.6 * math.sin(math.radians(ang))
        t.ret(cx - 1, cy - 1, cx + 1, cy + 1, C["aco"])
    t.elipse(7.5, 7.5, 5, 5, METAL)
    t.elipse(7.5, 7.5, 2, 2, ESCURO, luz=False)
    return _contornado(t)


def icone_relogio() -> Image.Image:
    t = Tela(16, 16)
    t.elipse(7.5, 8.5, 6.5, 6.5, OURO)
    t.elipse(7.5, 8.5, 5, 5, (C["creme"], C["branco"], C["branco"], C["branco"]), luz=False)
    t.ret(7, 5, 7, 9, C["contorno"])
    t.ret(8, 9, 10, 9, C["contorno"])
    t.ret(6, 0, 9, 1, C["ouro"])
    return _contornado(t)


ICONES = [
    ("ouro", icone_ouro),
    ("xp", lambda: _icone([
        "......v......", ".....vlv.....", ".....vlv.....", "....vllgv....", "vvvvvlllgvvvv", ".vglllllllgv.",
        "..vgllwllgv..", "...vglllgv...", "...vgllggv...", "..vglgvgggv..", "..vgv...vgv..", ".vv.......vv.",
    ], {"v": C["verde_esc"], "l": C["lima"], "g": C["verde_cl"], "w": C["branco"]}, 1, 2)),
    ("nivel", lambda: _icone([
        "oooooooooooo", "oyyyyyyyyyyo", "oyyyywyyyyyo", "oyyywwwyyyyo", "oyywwwwwyyyo", "oywwwywwwyyo",
        "oyyyywyyyyyo", "oyyywwwyyyyo", ".oywwwwwyyo.", "..oyyyyyyo..", "...oyyyyo...", "....oooo....",
    ], {"o": C["laranja"], "y": C["ouro"], "w": C["branco"]}, 2, 2)),
    ("mochila", lambda: _icone([
        "....dddd......", "...d....d.....", "..ddddddddd...", ".dllllllllld..", ".dlrrrrrrrld..", ".drrrryyrrrd..",
        ".dllllyylllld.", "dllooooooolld.", "dlloccccooold.", "dlloccccooold.", "dllooooooolld.", ".dlllllllld...",
        "..dddddddd....",
    ], {"d": C["ameixa"], "l": C["coral"], "r": C["rosa"], "y": C["amarelo"], "o": C["ouro"], "c": C["laranja"]}, 2, 1)),
    ("bau", lambda: _icone([
        "..llllllllll..", ".llccccccccll.", "lccccccccccccl", "oooooooooooooo", "lrrrrrrrrrrrrl",
        "orrrrryyrrrrro", "lrrrrrykrrrrrl", "orrrrryyrrrrro", "lrrrrrrrrrrrrl", "oooooooooooooo",
    ], {"l": C["rosa"], "c": C["laranja"], "o": C["ouro"], "r": C["coral"], "y": C["amarelo"],
        "k": C["contorno"]}, 1, 3)),
    ("perfil", lambda: _icone([
        "....aaaaa....", "...accccca...", "...acwcccca..", "...acccccca..", "...acccccca..", "....accccaa..",
        ".....aaaa....", "..bbbbbbbbb..", ".bllllbbbbbb.", "bllbbbbbbbbbb", "blbbbbbbbbbbb", "bbbbbbbbbbbbb",
    ], {"a": C["coral"], "c": C["salmao"], "w": C["creme"], "b": C["azul"], "l": C["azul_cl"]}, 1, 2)),
    ("config", icone_engrenagem),
    ("som", lambda: _icone([
        ".....a........", "....aa...w....", "...aba....w...", "aaabba..w..w..", "abbbba...w.w..", "abbbba...w.w..",
        "abbbba...w.w..", "aaabba..w..w..", "...aba....w...", "....aa...w....", ".....a........",
    ], {"a": C["aco"], "b": C["aco_cl"], "w": C["branco"]}, 1, 2)),
    ("sem_som", lambda: _icone([
        ".....a........", "....aa........", "...aba........", "aaabba..r...r.", "abbbba...r.r..", "abbbba....r...",
        "abbbba...r.r..", "aaabba..r...r.", "...aba........", "....aa........", ".....a........",
    ], {"a": C["aco"], "b": C["aco_cl"], "r": C["carmim"]}, 1, 2)),
    ("sair", lambda: _icone([
        "rrrrrrrr......", "rmmmmmmr......", "rmmmmmmr...y..", "rmmmmmmr...yy.", "rmmmmmyyyyyyyy", "rmmmmmmr...yy.",
        "rmmmmmmr...y..", "rmmmmmmr......", "rmmmmmmr......", "rmmmmmmr......", "rrrrrrrr......",
    ], {"r": C["rosa"], "m": C["ameixa"], "y": C["amarelo"]}, 1, 2)),
    ("relogio", icone_relogio),
    ("ping_vir", lambda: _icone([
        "...vvvvvv...", "..vllllllv..", ".vllwwwlllv.", ".vlwwwwwllv.", ".vlwwwwwllv.", ".vllwwwlllv.",
        "..vllllllv..", "...vllllv...", "....vllv....", ".....vv.....", "....aaaa....", "..aaaaaaaa..",
    ], {"v": C["verde_esc"], "l": C["verde_cl"], "w": C["branco"], "a": C["teal"]}, 2, 2)),
    ("ping_atacar", lambda: _icone([
        "w...........w.", "aw.........wa.", ".aw.......wa..", "..aw.....wa...", "...aw...wa....", "....awwwa.....",
        ".....awa......", "....awaaw.....", "...rr...rr....", "..rr.....rr...", ".rr.......rr..", "rr.........rr.",
    ], {"w": C["branco"], "a": C["aco_cl"], "r": C["carmim"]}, 1, 2)),
    ("ping_perigo", lambda: _icone([
        "......o.......", ".....oyo......", ".....oyo......", "....oykyo.....", "....oykyo.....", "...oyykyyo....",
        "...oyykyyo....", "..oyyykyyyo...", "..oyyyyyyyo...", ".oyyyykyyyyo..", ".oyyyyyyyyyo..", "oooooooooooooo",
    ], {"o": C["laranja"], "y": C["amarelo"], "k": C["contorno"]}, 1, 2)),
    ("ping_loot", lambda: _icone([
        ".....w......", "....www.....", ".....w..cc..", "...cttc.....", "....oo......", "..oooooo....",
        ".oyyoooool..", "oyyoooooool.", "oyoooooooool", "oooooooooool", ".oooooooooll", "..lllllllll.",
    ], {"w": C["branco"], "c": C["creme"], "t": C["coral"], "o": C["ouro"], "y": C["amarelo"],
        "l": C["laranja"]}, 2, 2)),
    ("espada", lambda: _icone([
        "...........ww", "..........wga", ".........wga.", "........wga..", ".......wga...", "......wga....",
        ".o...wga.....", "..o.wga......", "...oga.......", "...roo.......", "..rr..o......", ".rr...........",
        "ny...........",
    ], {"w": C["branco"], "g": C["aco_cl"], "a": C["aco"], "o": C["ouro"], "r": C["ameixa"], "n": C["ouro"],
        "y": C["amarelo"]}, 1, 1)),
    ("escudo", lambda: _icone([
        "oooooooooooo", "obbbbbaaaaao", "obwbbbaaaaao", "obbbbbaaaaao", "obbbyyyyaaao", "obbbyyyyaaao",
        "obbbbbaaaaao", ".obbbbaaaao.", ".obbbbaaaao.", "..obbbaaao..", "...obbaao...", "....oooo....",
    ], {"o": C["aco_cl"], "b": C["azul"], "a": C["anil"], "w": C["branco"], "y": C["amarelo"]}, 2, 2)),
    ("coracao", lambda: _icone([
        ".rrr...rrr..", "rssrr.rrrrm.", "rswrrrrrrrm.", "rsrrrrrrrrm.", "rrrrrrrrrrm.", ".rrrrrrrrm..",
        "..rrrrrrm...", "...rrrrm....", "....rrm.....", ".....m......",
    ], {"r": C["carmim"], "s": C["salmao"], "w": C["branco"], "m": C["vinho"]}, 2, 3)),
]


# ---------------------------------------------------------------- logo
LETRAS = {
    "M": ["XXX....XXX", "XXXX..XXXX", "XXXXXXXXXX", "XXX.XX.XXX", "XXX....XXX",
          "XXX....XXX", "XXX....XXX", "XXX....XXX", "XXX....XXX", "XXX....XXX"],
    "A": ["...XXXX...", "..XXXXXX..", ".XXX..XXX.", "XXX....XXX", "XXX....XXX",
          "XXXXXXXXXX", "XXXXXXXXXX", "XXX....XXX", "XXX....XXX", "XXX....XXX"],
    "P": ["XXXXXXXX..", "XXXXXXXXX.", "XXX...XXXX", "XXX....XXX", "XXX...XXXX",
          "XXXXXXXXX.", "XXXXXXXX..", "XXX.......", "XXX.......", "XXX......."],
    "S": ["..XXXXXXX.", ".XXXXXXXXX", "XXXX......", "XXX.......", "XXXXXXXX..",
          ".XXXXXXXXX", ".......XXX", "......XXXX", "XXXXXXXXX.", ".XXXXXXX.."],
}


def logo() -> Image.Image:
    """'MAPAS' em blocos de 3 px: face dourada em degradê, chanfro claro, extrusão vinho,
    contorno duplo e a trilha pontilhada de mapa do tesouro terminando num X."""
    w, h, bloco, topo = 192, 48, 3, 4
    mascara = set()
    x0 = (w - (5 * 30 + 4 * 4)) // 2
    for i, letra in enumerate("MAPAS"):
        for ly, linha in enumerate(LETRAS[letra]):
            for lx, ch in enumerate(linha):
                if ch == "X":
                    for dy in range(bloco):
                        for dx in range(bloco):
                            mascara.add((x0 + i * 34 + lx * bloco + dx, topo + ly * bloco + dy))
    t = Tela(w, h)
    for d in range(4, 0, -1):                               # extrusão para baixo
        for x, y in mascara:
            t.p(x, y + d, C["vinho"] if d > 2 else C["magenta"])
    for x, y in mascara:
        v = (y - topo) / 30
        cor = C["amarelo"] if v < 0.38 else C["ouro"] if v < 0.75 else C["laranja"]
        if (x, y - 1) not in mascara:
            cor = C["branco"]                               # chanfro de cima
        elif (x - 1, y) not in mascara and v < 0.75:
            cor = C["creme"]                                # quina da esquerda
        elif (x, y + 1) not in mascara:
            cor = C["coral"]
        t.p(x, y, cor)
    img = contornar(contornar(t.img))
    t.img, t.px = img, img.load()
    for i, x in enumerate(range(x0 + 2, x0 + 150, 4)):       # trilha do mapa
        y = 42 + round(math.sin(i / 2.2) * 1.5)
        t.p(x, y, C["creme"])
        t.p(x + 1, y, C["creme"])
    xx, yy = x0 + 156, 41                                    # X vermelho
    for k in range(-2, 3):
        t.p(xx + k, yy + k, C["carmim"])
        t.p(xx + k, yy - k, C["carmim"])
        t.p(xx + k + 1, yy + k, C["vinho"])
        t.p(xx + k + 1, yy - k, C["vinho"])
    for x, y in ((x0 - 6, 8), (w - 10, 6)):                  # brilhinhos
        t.p(x, y, C["branco"])
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            t.p(x + dx, y + dy, C["amarelo"])
    return t.img


# ---------------------------------------------------------------- cenas isométricas
def _pack(indice: int) -> Image.Image:
    pack = Image.open(TILESET).convert("RGBA")
    c, r = indice % 16, indice // 16
    return pack.crop((c * 32, r * 32, c * 32 + 32, r * 32 + 32))


def _terreno(indice: int) -> Image.Image:
    folha = Image.open(TERRENO).convert("RGBA")
    return folha.crop((indice * 32, 0, indice * 32 + 32, 32))


def _heroi(nome: str, espelhar: bool = False) -> Image.Image:
    q = Image.open(os.path.join(PERSONAGENS, f"{nome}.png")).convert("RGBA").crop((0, 0, 32, 32))
    return q.transpose(Image.FLIP_LEFT_RIGHT) if espelhar else q


def ceu(t: Tela, faixas, y0: int, y1: int, semente: int, estrelas: int = 0) -> None:
    """Degradê em faixas da paleta com pontilhado Bayer entre elas (sem cores fora do pack)."""
    bayer = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
    for y in range(y0, y1):
        pos = (y - y0) / max(1, y1 - y0 - 1) * (len(faixas) - 1)
        i, frac = int(pos), pos - int(pos)
        for x in range(t.w):
            usa_proxima = i + 1 < len(faixas) and frac * 16 > bayer[y % 4][x % 4]
            t.p(x, y, faixas[i + 1] if usa_proxima else faixas[i])
    s = random.Random(semente)
    for _ in range(estrelas):
        x, y = s.randrange(t.w), s.randrange(y0, y0 + (y1 - y0) // 2)
        t.p(x, y, C["branco"] if s.random() < 0.4 else C["creme"])


def montanhas(t: Tela, base: int, altura: int, cor, semente: int, rugosidade: float = 1.0) -> None:
    s = random.Random(semente)
    y = base - altura * s.random()
    for x in range(t.w):
        y += s.uniform(-1.4, 1.4) * rugosidade
        y = min(base, max(base - altura, y))
        for yy in range(int(y), t.h):
            t.p(x, yy, cor)


def colar(t: Tela, img: Image.Image, x: int, y: int) -> None:
    """alpha_composite que aceita posição negativa (recorta o que sai da tela)."""
    x, y = int(x), int(y)
    caixa = (max(0, -x), max(0, -y), img.width, img.height)
    t.img.alpha_composite(img.crop(caixa), (max(0, x), max(0, y)))
    t.px = t.img.load()


def iso(ox: int, oy: int, gx: float, gy: float, nivel: int = 0) -> tuple[int, int]:
    """Canto do quadro 32×32 do tile (gx, gy) numa cena com origem (ox, oy); nivel sobe 16 px."""
    return ox + int((gx - gy) * 16) - 16, oy + int((gx + gy) * 8) - 16 * nivel


def tocha(t: Tela, x: int, y: int) -> None:
    t.ret(x, y, x, y + 7, C["ameixa"])
    t.ret(x + 1, y, x + 1, y + 7, C["rosa"])
    t.mapa(x - 1, y - 5, [".m..", ".om.", "moom", "oyyo", ".yy."],
           {"m": C["magenta"], "o": C["laranja"], "y": C["amarelo"]})


def fogueira(t: Tela, x: int, y: int) -> None:
    t.mapa(x - 7, y - 9, [
        ".......m.......", "......mo.......", ".....moom......", "....moyyom.....", "...moyyyyom....",
        "...oywwwyo.....", "..rrooyyoorr...", ".rr.rrrrr..rr..", ".ggg.....ggg...", "ggaag...gaagg..",
    ], {"m": C["magenta"], "o": C["laranja"], "y": C["amarelo"], "w": C["branco"], "r": C["rosa"],
        "g": C["cinza"], "a": C["aco"]})


def fundo_menu() -> Image.Image:
    w, h = 480, 270
    t = Tela(w, h)
    ceu(t, [C["contorno"], C["noite"], C["roxo"], C["ameixa"], C["rosa"], C["coral"], C["laranja"], C["ouro"]],
        0, 200, 11, estrelas=70)
    t.elipse(360, 150, 30, 30, (C["amarelo"], C["creme"], C["creme"], C["branco"]), luz=False)   # sol poente
    for i, y in enumerate(range(150, 182, 5)):                                                     # listras retrô
        t.ret(326, y, 394, y + min(2, i // 2), C["laranja"])
    montanhas(t, 170, 50, C["ameixa"], 3, 1.2)
    montanhas(t, 188, 40, C["roxo"], 5, 1.4)
    montanhas(t, 206, 28, C["noite"], 8, 1.0)
    s = random.Random(21)
    for _ in range(26):                                                                            # pinheiros ao longe
        x = s.randrange(w)
        yb = 206 + s.randrange(10)
        for k in range(10):
            t.ret(x - k // 3, yb - 10 + k, x + k // 3, yb - 10 + k, C["contorno"])
    ilha = Tela(w, h)
    _diorama(ilha, 240, 118)
    base_da_ilha(t, ilha)
    colar(t, ilha.img, 0, 0)
    for _ in range(18):                                                                            # vaga-lumes
        x, y = s.randrange(60, 420), s.randrange(110, 250)
        t.p(x, y, C["lima"] if s.random() < 0.6 else C["amarelo"])
    return t.img


def base_da_ilha(t: Tela, ilha: Tela) -> None:
    """Rocha pendurada sob a ilha (ilha flutuante): afina para as pontas, com estratos e raízes."""
    colunas = {}
    for x in range(ilha.w):
        ys = [y for y in range(ilha.h - 1, 100, -1) if ilha.opaco(x, y)]
        if ys:
            colunas[x] = ys[0]
    if not colunas:
        return
    x0, x1 = min(colunas), max(colunas)
    meio, s = (x0 + x1) / 2, random.Random(17)
    for x, y_fundo in colunas.items():
        perto = 1 - abs(x - meio) / ((x1 - x0) / 2)
        fundo = y_fundo + int(48 * perto ** 1.4) + s.randint(0, 3)
        esquerda = x < meio
        for y in range(y_fundo - 2, min(t.h, fundo)):
            estrato = int((y - y_fundo + 3 * math.sin(x / 7)) // 7) % 3
            tons = (C["ameixa"], C["roxo"], C["noite"]) if esquerda else (C["rosa"], C["ameixa"], C["coral"])
            cor = tons[estrato] if estrato < 2 or (x + y) % 2 else tons[0]
            t.p(x, y, C["contorno"] if y >= fundo - 2 else cor)
        if s.random() < 0.08:                                  # raízes penduradas
            for k in range(s.randint(3, 9)):
                t.p(x, fundo + k, C["verde_esc"] if k % 3 else C["teal"])
    for _ in range(5):                                          # pedrinhas soltas caindo
        x = s.randint(x0 + 30, x1 - 30)
        y = colunas.get(x, 200) + 50 + s.randint(0, 14)
        t.ret(x, y, x + s.randint(1, 3), y + s.randint(1, 2), C["ameixa"])


def _diorama(t: Tela, ox: int, oy: int) -> None:
    """Ilha 7×7 de grama com a muralha da masmorra no fundo, a porta escura com olhos
    espiando, a trilha de pedra até ela e os heróis em volta da fogueira."""
    grama, parede_, trilha = _terreno(0), parede(1).img, piso_masmorra(1).img
    n, porta = 7, 3
    pecas = []                                                     # (profundidade, img, x, y)
    for gx in range(n):
        for gy in range(n):
            if (gx, gy) in ((0, 0), (n - 1, n - 1), (0, n - 1), (n - 1, 0)):
                continue                                           # cantos arredondados da ilha
            x, y = iso(ox, oy, gx, gy)
            pecas.append(((gx + gy) * 10, trilha if gx == porta and 1 <= gy <= 2 else grama, x, y))
    for gx in (1, 2, 4, 5):                                        # muralha da masmorra
        for nivel in (1, 2):
            x, y = iso(ox, oy, gx, 0, nivel)
            pecas.append((gx * 10 + nivel, parede_, x, y))
    for gx in (2, 4):
        x, y = iso(ox, oy, gx, 0, 3)
        pecas.append((gx * 10 + 3, parede_, x, y))
    x, y = iso(ox, oy, porta, 0, 2)
    pecas.append((porta * 10 + 2, _porta(), x, y))
    decor = [((0, 2), 49), ((0, 3), 48), ((1, 6), 49), ((5, 6), 64), ((6, 3), 49), ((6, 4), 80),
             ((0, 5), 81), ((6, 1), 48)]
    for (gx, gy), idx in decor:
        x, y = iso(ox, oy, gx, gy)
        pecas.append(((gx + gy) * 10 + 5, _pack(idx), x, y - 6))
    herois = [("guerreiro", (2, 3)), ("guardiao", (1, 4)), ("batedor", (3, 4)), ("clerigo", (2, 5))]
    for nome, (gx, gy) in herois:
        x, y = iso(ox, oy, gx, gy)
        pecas.append(((gx + gy) * 10 + 6, _heroi(nome), x, y - 10))
    bx, by = iso(ox, oy, 5, 2)
    pecas.append((7 * 10 + 6, _bau_pequeno(), bx, by - 6))
    for _, img, x, y in sorted(pecas, key=lambda p: p[0]):
        colar(t, img, x, y)
    fx, fy = iso(ox, oy, 3.6, 3.4)                                 # fogueira entre os heróis
    fogueira(t, fx + 16, fy + 16)
    px_, py_ = iso(ox, oy, porta, 0, 2)                            # tochas dos dois lados da porta
    tocha(t, px_ + 1, py_ + 22)
    tocha(t, px_ + 14, py_ + 28)


def _porta() -> Image.Image:
    """Dois cubos de muralha empilhados (32×48) com um arco escuro na face da esquerda."""
    cubo = parede(1).img
    t = Tela(32, 48)
    t.img.alpha_composite(cubo, (0, 16))
    t.img.alpha_composite(cubo, (0, 0))
    t.px = t.img.load()
    for y in range(48):
        for x in range(2, 15):
            v = y + 0.5 - (8 + (x + 0.5) / 2)                       # profundidade na face esquerda
            arco = 13 + 7 * ((x + 0.5 - 8.5) / 5.5) ** 2
            if 3 <= x <= 13 and arco <= v <= 31:
                t.p(x, y, C["noite"] if x > 4 and v > arco + 1 else C["contorno"])
            elif 2 <= x <= 14 and arco - 1.5 <= v <= 31 and t.opaco(x, y):
                t.p(x, y, C["aco_cl"])                              # aduelas em volta
    for x in (7, 10):                                               # olhos espiando no escuro
        t.p(x, int(8 + (x + 0.5) / 2 + 23), C["amarelo"])
    return t.img


def _bau_pequeno() -> Image.Image:
    return bau(False).img


def miniatura(regiao: int) -> Image.Image:
    w, h = 96, 64
    t = Tela(w, h)
    ceus = {1: [C["azul"], C["azul_cl"], C["ciano"], C["menta"]], 2: [C["noite"], C["roxo"], C["ameixa"], C["cinza"]],
            3: [C["coral"], C["laranja"], C["ouro"], C["amarelo"]], 4: [C["contorno"], C["anil"], C["azul"], C["aco_cl"]]}
    ceu(t, ceus[regiao], 0, h, regiao, estrelas=10 if regiao in (2, 4) else 0)
    if regiao == 4:                                                # aurora
        for x in range(w):
            y = 12 + round(math.sin(x / 9) * 3)
            t.p(x, y, C["verde_cl"] if x % 3 else C["ciano"])
            if x % 2:
                t.p(x, y + 2, C["teal"])
    montanhas(t, 34, 14, {1: C["verde_esc"], 2: C["roxo"], 3: C["coral"], 4: C["anil"]}[regiao], regiao * 3, 0.9)
    if regiao == 1:                                                # pinheiros ao fundo
        s = random.Random(1)
        for _ in range(9):
            x, yb = s.randrange(w), 30 + s.randrange(6)
            for k in range(9):
                t.ret(x - k // 3, yb - 9 + k, x + k // 3, yb - 9 + k, C["teal"])
    chao = {1: _terreno(0), 2: _terreno(2), 3: _terreno(1), 4: _terreno(3)}[regiao]
    especial = {1: _terreno(0), 2: _terreno(4), 3: _terreno(5), 4: _terreno(4)}[regiao]
    ox, oy = 48, 22
    pecas = []
    for gx in range(3):
        for gy in range(3):
            img = especial if (gx, gy) == (2, 0) else chao
            if (gx, gy) == (0, 0):
                img = parede(regiao).img
            pecas.append(((gx + gy) * 10, img, *iso(ox, oy, gx, gy)))
    props = {1: [((0, 2), 49), ((2, 2), 48)], 2: [((0, 2), 96), ((2, 2), 81)],
             3: [((0, 2), 64), ((2, 2), 80)], 4: [((0, 2), 80), ((2, 2), 64)]}[regiao]
    for (gx, gy), idx in props:
        x, y = iso(ox, oy, gx, gy)
        pecas.append(((gx + gy) * 10 + 5, _pack(idx), x, y - 6))
    inimigo = {1: "goblin", 2: "slime", 3: "escorpiao", 4: "yeti"}[regiao]
    x, y = iso(ox, oy, 1, 1)
    pecas.append((25, _heroi(inimigo, espelhar=True), x, y - 10))
    for _, img, x, y in sorted(pecas, key=lambda p: p[0]):
        colar(t, img, x, y)
    if regiao == 4:                                                # neve caindo
        s = random.Random(4)
        for _ in range(30):
            t.p(s.randrange(w), s.randrange(h), C["branco"])
    if regiao == 2:                                                # névoa baixa
        for x in range(0, w, 2):
            t.p(x, 52 + (x // 6) % 2, C["cinza"])
    return t.img


# ---------------------------------------------------------------- verificação e prancha
def verificar(img: Image.Image, tamanho, nome: str) -> None:
    assert img.size == tamanho, (nome, img.size)
    assert img.getbbox(), f"{nome} saiu vazio"
    for r, g, b, a in img.getdata():
        if a:
            assert (r, g, b) in PALETA, (nome, (r, g, b))


def prancha(estados, logo_, fundo, mini, icones) -> Image.Image:
    folha = Image.new("RGBA", (1460, 1200), (29, 27, 44, 255))
    d = ImageDraw.Draw(folha)
    folha.alpha_composite(ampliar(fundo, 2, (29, 27, 44, 255)), (16, 16))
    folha.alpha_composite(logo_.resize((logo_.width * 3, logo_.height * 3), Image.NEAREST), (16 + 480 - 288, 40))
    d.text((16, 560), "fundo_menu x2 + logo x3 (como o menu vai compor)", fill=(240, 238, 248, 255))
    for i, img in enumerate(mini):
        folha.alpha_composite(ampliar(img, 3), (1000, 16 + i * 200))
        d.text((1000, 16 + i * 200 + 194), f"regiao_{i + 1}", fill=(240, 238, 248, 255))
    folha.alpha_composite(ampliar(icones, 3), (16, 600))
    for i, (nome, _) in enumerate(ICONES):
        d.text((16 + i * 48, 652), nome[:7], fill=(169, 165, 196, 255))
    for i, (nome, img) in enumerate(estados.items()):
        folha.alpha_composite(ampliar(img, 6), (16 + i * 90, 700))
        d.text((16 + i * 90, 776), nome, fill=(169, 165, 196, 255))
    folha.alpha_composite(ampliar(logo_, 2), (16, 820))
    escuro = Image.new("RGBA", (192, 48), (240, 238, 248, 255))
    escuro.alpha_composite(logo_)
    folha.alpha_composite(escuro.resize((384, 96), Image.NEAREST), (420, 820))
    return folha


def main() -> None:
    os.makedirs(UI, exist_ok=True)
    os.makedirs(ESTADOS, exist_ok=True)
    estados = {}
    for nome, (linhas, cores) in ESTADO.items():
        img = _estado(linhas, cores)
        verificar(img, (12, 12), nome)
        img.save(os.path.join(ESTADOS, f"{nome}.png"))
        estados[nome] = img
    faixa = Image.new("RGBA", (16 * len(ICONES), 16))
    for i, (nome, fn) in enumerate(ICONES):
        img = fn()
        verificar(img, (16, 16), nome)
        faixa.alpha_composite(img, (16 * i, 0))
    faixa.save(os.path.join(UI, "icones.png"))
    logo_ = logo()
    verificar(logo_, (192, 48), "logo")
    logo_.save(os.path.join(UI, "logo.png"))
    fundo = fundo_menu()
    verificar(fundo, (480, 270), "fundo_menu")
    fundo.save(os.path.join(UI, "fundo_menu.png"))
    mini = []
    for regiao in range(1, 5):
        img = miniatura(regiao)
        verificar(img, (96, 64), f"regiao_{regiao}")
        img.save(os.path.join(UI, f"regiao_{regiao}.png"))
        mini.append(img)
    prancha(estados, logo_, fundo, mini, faixa).save(os.path.join(AQUI, "prancha_v2_ui.png"))
    print("ok:", UI, ESTADOS)


if __name__ == "__main__":
    main()
