"""Interface da v3 em pixel art, na paleta do Tiny Tactics.

Saídas (cliente/public/assets/):
- estados/<efeito>.png — 12×12: preso, invisivel, acelerado, forte, refletir, molhado, arma_fogo,
  desconectado, desistiu (mesmo traço dos estados da v2 em ui.py)
- ui/botoes_toque.png — faixa 256×32 (8 ícones 32×32, na ordem de BOTOES): girar, lancar, cancelar,
  mochila, ping, centralizar, zoom_mais, zoom_menos. Fundo transparente; mostrar a 32 ou 64 px
  com `image-rendering: pixelated` dentro de um botão de pelo menos 44 px.
- pwa/icone_192.png, pwa/icone_512.png (quadrado arredondado) e pwa/icone_maskable_512.png
  (fundo cheio, desenho dentro do círculo seguro de 40% do lado)
- arte/prancha_v3_ui.png

Uso: python ui_v3.py   (reexecutável; verifica tamanhos, paleta e a zona segura do maskable)
"""
from __future__ import annotations

import math
import os
import sys

from PIL import Image, ImageDraw

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from itens import ASSETS, C, METAL, OURO, PALETA, Tela  # noqa: E402
from pixel import CONTORNO, ampliar, contornar  # noqa: E402
from ui import ESTADO, LETRAS, ceu, montanhas  # noqa: E402

UI = os.path.join(ASSETS, "ui")
ESTADOS = os.path.join(ASSETS, "estados")
PWA = os.path.join(ASSETS, "pwa")

# ---------------------------------------------------------------- ícones de estado (12×12)
ESTADO_V3 = {
    "preso": (["...aaaa...", "..a....a..", "..a....a..", ".oooooooo.", ".oyyyyyyo.", ".oyykkyyo.",
               ".oyykkyyo.", ".oyyykyyo.", "goyyyyyyog", "ggoooooogg"],
              {"a": C["aco_cl"], "o": C["ouro"], "y": C["amarelo"], "k": CONTORNO, "g": C["verde"]}),
    "invisivel": (["...w.ww...", "..w....w..", ".w......w.", "w..c..c..w", ".........w", "w.........",
                   ".........w", "w.........", ".w.w..w.w.", "..........", ],
                  {"w": C["aco_cl"], "c": C["ciano"]}),
    "acelerado": (["..........", "c...c.....", "cc..cc....", ".cc..cc...", "..cw..cw..", "..cw..cw..",
                   ".cc..cc...", "cc..cc....", "c...c.....", ".........."],
                  {"c": C["azul_cl"], "w": C["branco"]}),
    "forte": (["...w......", "..waa.....", "..waa.....", "..waa..r..", "..waa.rrr.", "..waa..r..",
               "oooooo....", "..rr......", "..rr......", "..oo......"],
              {"w": C["branco"], "a": C["aco_cl"], "o": C["ouro"], "r": C["carmim"]}),
    "refletir": ([".gggg.....", "gwaagg....", "gwaaag..y.", "gaaaag.yy.", ".gggg.yyyy", "..oo...yy.",
                  "..oo....y.", ".oooo.....", "..........", ".........."],
                 {"g": C["aco_cl"], "w": C["branco"], "a": C["gelo"], "o": C["ouro"], "y": C["amarelo"]}),
    "molhado": (["...a......", "..aba.....", "..aba...a.", ".abwba.aba", ".abbba.aba", "abwbbba.a.",
                 "abbbbba...", ".abbba....", "..aaa.....", ".........."],
                {"a": C["azul"], "b": C["azul_cl"], "w": C["branco"]}),
    "arma_fogo": (["......m...", ".....mo.m.", "....moyom.", "....moyyo.", "...wmyyo..", "..wa.oo...",
                   ".wa.......", "oa........", ".r........", "r.........", ],
                  {"m": C["magenta"], "o": C["laranja"], "y": C["amarelo"], "w": C["branco"],
                   "a": C["aco_cl"], "r": C["rosa"]}),
    "desconectado": (["..aaaaaa..", ".a......a.", "a..aaaa..a", "..a....a..", "....aa....", "....aa....",
                      "......r.r.", ".......r..", "......r.r.", ".........."],
                     {"a": C["aco_cl"], "r": C["carmim"]}),
    "desistiu": ([".p........", ".pwwwww...", ".pwwwwwwg.", ".pwwwwwwg.", ".pwwwwwg..", ".pggg.....",
                  ".p........", ".p........", ".p........", "ppp......."],
                 {"p": C["rosa"], "w": C["branco"], "g": C["gelo"]}),
}


def estado(nome: str) -> Image.Image:
    linhas, cores = ESTADO_V3[nome]
    t = Tela(12, 12)
    t.mapa(1, 1, linhas, cores)
    return contornar(t.img)


# ---------------------------------------------------------------- botões de toque (32×32)
def _seta_circular(t: Tela) -> None:
    """Girar: 3/4 de volta no sentido horário, com a ponta da seta (a mochila gira assim)."""
    for a in range(-60, 230, 2):
        r = math.radians(a)
        for k, cor in ((10, C["aco_cl"]), (9, C["branco"]), (8, C["branco"]), (7, C["aco"])):
            t.p(15.5 + math.cos(r) * k, 16.5 + math.sin(r) * k, cor)
    t.poligono([(17, 3), (25, 8.5), (17, 14)], C["branco"])  # ponta (topo, apontando à direita)
    t.linha(17, 3, 17, 14, C["aco_cl"])


def _lancar(t: Tela) -> None:
    """Lançar: estrela mágica dourada de 4 pontas com brilho."""
    for k in range(13):
        larg = max(0, 4 - k // 3)
        for d in range(-larg, larg + 1):
            for x, y in ((16 + d, 16 - k), (16 + d, 16 + k), (16 - k, 16 + d), (16 + k, 16 + d)):
                cor = C["branco"] if abs(d) == 0 and k < 6 else C["amarelo"] if abs(d) < 2 else C["ouro"]
                t.p(x, y, cor)
    t.elipse(16.5, 16.5, 4, 4, (C["ouro"], C["amarelo"], C["branco"], C["branco"]))
    for x, y in ((25, 6), (7, 25)):
        t.p(x, y, C["branco"])
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            t.p(x + dx, y + dy, C["amarelo"])


def _cancelar(t: Tela) -> None:
    for i in range(5, 27):
        for k in range(-2, 3):
            for x, y in ((i + k, i), (31 - i + k, i)):
                t.p(x, y, C["salmao"] if k == -2 else C["vinho"] if k == 2 else C["carmim"])


def _mochila(t: Tela) -> None:
    t.ret(7, 9, 24, 27, C["coral"])                           # corpo
    t.ret(7, 9, 7, 27, C["salmao"])
    t.ret(24, 9, 24, 27, C["rosa"])
    t.ret(8, 27, 23, 27, C["ameixa"])
    t.ret(11, 4, 20, 5, C["ameixa"])                          # alça
    t.ret(11, 4, 11, 9, C["ameixa"])
    t.ret(20, 4, 20, 9, C["ameixa"])
    t.ret(7, 9, 24, 16, C["rosa"])                            # aba
    t.ret(7, 9, 24, 9, C["coral"])
    t.ret(14, 14, 17, 18, C["ouro"])                          # fivela
    t.ret(15, 15, 16, 16, C["amarelo"])
    t.ret(10, 20, 21, 25, C["laranja"])                       # bolso
    t.ret(10, 20, 21, 20, C["ouro"])


def _ping(t: Tela) -> None:
    """Ping: alfinete de mapa com exclamação."""
    t.elipse(16, 12, 9, 9, OURO)
    t.poligono([(9, 16), (23, 16), (16, 29)], C["ouro"])
    t.linha(16, 29, 22, 17, C["laranja"])
    t.ret(15, 6, 17, 13, CONTORNO)
    t.ret(15, 15, 17, 17, CONTORNO)
    t.ret(11, 6, 12, 7, C["branco"])


def _centralizar(t: Tela) -> None:
    """Centralizar: cantos de mira em volta de um capacete de herói."""
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        cx, cy = 16 + sx * 12, 16 + sy * 12
        for k in range(6):
            for g in range(2):
                t.p(cx - sx * k, cy - sy * g, C["aco_cl"])
                t.p(cx - sx * g, cy - sy * k, C["aco_cl"])
    t.elipse(16, 16, 6.5, 6.5, METAL)                         # capacete
    t.ret(10, 16, 22, 17, C["cinza_esc"])                     # viseira
    t.ret(15, 9, 16, 22, C["ouro"])                           # crista
    t.ret(13, 11, 14, 12, C["branco"])


def _lupa(t: Tela, mais: bool) -> None:
    t.linha(19, 19, 27, 27, C["rosa"], 3)                     # cabo
    t.linha(20, 19, 27, 26, C["salmao"])
    for y in range(32):                                       # aro grosso
        for x in range(32):
            d = math.hypot(x + 0.5 - 13, y + 0.5 - 13)
            if 7 < d <= 10:
                t.p(x, y, C["aco_cl"] if x + y < 26 else C["aco"])
            elif d <= 7:
                t.p(x, y, C["azul"] if x + y > 26 else C["azul_cl"])
    t.ret(9, 12, 17, 14, C["branco"])                         # sinal
    if mais:
        t.ret(12, 9, 14, 17, C["branco"])
    t.p(9, 8, C["branco"])


BOTOES = [
    ("girar", _seta_circular), ("lancar", _lancar), ("cancelar", _cancelar), ("mochila", _mochila),
    ("ping", _ping), ("centralizar", _centralizar), ("zoom_mais", lambda t: _lupa(t, True)),
    ("zoom_menos", lambda t: _lupa(t, False)),
]


def botoes_toque() -> Image.Image:
    folha = Image.new("RGBA", (32 * len(BOTOES), 32))
    for i, (_, fn) in enumerate(BOTOES):
        t = Tela(32, 32)
        fn(t)
        folha.alpha_composite(contornar(contornar(t.img)), (32 * i, 0))   # contorno duplo: lê sobre qualquer HUD
    return folha


# ---------------------------------------------------------------- ícone do app (PWA)
def letra_m(bloco: int) -> Image.Image:
    """'M' do logo (blocos da fonte de ui.py): face dourada, chanfro claro, extrusão vinho e contorno duplo."""
    linhas = LETRAS["M"]
    w, h = len(linhas[0]) * bloco, len(linhas) * bloco
    mascara = {(lx * bloco + dx, ly * bloco + dy) for ly, linha in enumerate(linhas)
               for lx, ch in enumerate(linha) if ch == "X" for dx in range(bloco) for dy in range(bloco)}
    t = Tela(w + 4, h + 6)
    for d in range(3, 0, -1):
        for x, y in mascara:
            t.p(x + 2, y + 2 + d, C["vinho"] if d > 1 else C["magenta"])
    for x, y in mascara:
        v = y / h
        cor = C["amarelo"] if v < 0.38 else C["ouro"] if v < 0.75 else C["laranja"]
        if (x, y - 1) not in mascara:
            cor = C["branco"]
        elif (x - 1, y) not in mascara and v < 0.75:
            cor = C["creme"]
        t.p(x + 2, y + 2, cor)
    return contornar(contornar(t.img))


def _trilha(t: Tela, x0: int, x1: int, y: int, xx: int) -> None:
    """Trilha pontilhada do mapa do tesouro terminando no X vermelho em (xx, y)."""
    for i, x in enumerate(range(x0, x1, 3)):
        yy = y + round(math.sin(i / 1.6))
        t.p(x, yy, C["branco"])
        t.p(x + 1, yy, C["creme"])
    for k in range(-2, 3):
        for dx in (0, 1):
            t.p(xx + k + dx, y + k, C["carmim"])
            t.p(xx + k + dx, y - k, C["carmim"])


def arte_icone(bloco: int) -> Image.Image:
    """Quadro 64×64 de fundo cheio: céu de entardecer, montanhas, o M e a trilha com o X."""
    t = Tela(64, 64)
    ceu(t, [C["contorno"], C["noite"], C["roxo"], C["ameixa"], C["rosa"], C["coral"], C["laranja"]], 0, 64, 4,
        estrelas=14)
    montanhas(t, 50, 9, C["ameixa"], 3, 0.9)
    montanhas(t, 56, 7, C["roxo"], 5, 1.1)
    montanhas(t, 61, 4, C["noite"], 8, 0.8)
    m = letra_m(bloco)
    topo = 30 - m.height // 2 - (1 if bloco > 2 else 0)
    t.img.alpha_composite(m, ((64 - m.width) // 2, topo))
    t.px = t.img.load()
    largura = m.width
    _trilha(t, 32 - largura // 2 + 2, 32 + largura // 2 - 4, topo + m.height + 2, 32 + largura // 2)
    return t.img


def icone_arredondado(img: Image.Image, raio: int = 12) -> Image.Image:
    """Cantos transparentes (quadrado arredondado) e borda clara de 1 px."""
    saida = img.copy()
    px = saida.load()
    w, h = img.size
    for y in range(h):
        for x in range(w):
            cx = min(max(x, raio), w - 1 - raio)
            cy = min(max(y, raio), h - 1 - raio)
            d = math.hypot(x - cx, y - cy)
            if d > raio:
                px[x, y] = (0, 0, 0, 0)
            elif d > raio - 1 or x in (0, w - 1) and raio <= y < h - raio or y in (0, h - 1) and raio <= x < w - raio:
                px[x, y] = C["ouro"] + (255,)
    return saida


def caixa_do_desenho(img: Image.Image) -> tuple[int, int, int, int]:
    """Caixa do 'M' + trilha no maskable: pixels que não são céu/sol/montanha (os do contorno roxo)."""
    fundo = arte_icone_sem_letra()
    dif = [(x, y) for y in range(64) for x in range(64) if img.getpixel((x, y)) != fundo.getpixel((x, y))]
    xs, ys = [p[0] for p in dif], [p[1] for p in dif]
    return min(xs), min(ys), max(xs), max(ys)


def arte_icone_sem_letra() -> Image.Image:
    t = Tela(64, 64)
    ceu(t, [C["contorno"], C["noite"], C["roxo"], C["ameixa"], C["rosa"], C["coral"], C["laranja"]], 0, 64, 4,
        estrelas=14)
    montanhas(t, 50, 9, C["ameixa"], 3, 0.9)
    montanhas(t, 56, 7, C["roxo"], 5, 1.1)
    montanhas(t, 61, 4, C["noite"], 8, 0.8)
    return t.img


# ---------------------------------------------------------------- verificação e prancha
def verificar(img: Image.Image, tamanho, nome: str, opaco: bool = False) -> None:
    assert img.size == tamanho, (nome, img.size)
    assert img.getbbox(), f"{nome} saiu vazio"
    for r, g, b, a in img.getdata():
        if a:
            assert (r, g, b) in PALETA, (nome, (r, g, b))
        assert not opaco or a == 255, f"{nome}: precisa de fundo cheio"


def verificar_zona_segura(arte64: Image.Image) -> None:
    """Maskable: o desenho principal precisa caber no círculo de raio 0,4 × lado (padrão do W3C)."""
    x0, y0, x1, y1 = caixa_do_desenho(arte64)
    raio = 0.4 * 64
    for x, y in ((x0, y0), (x1 + 1, y0), (x0, y1 + 1), (x1 + 1, y1 + 1)):
        d = math.hypot(x - 32, y - 32)
        assert d <= raio, f"maskable: canto {(x, y)} fora da zona segura ({d:.1f} > {raio})"


def prancha(estados: dict[str, Image.Image], botoes: Image.Image, icones: dict[str, Image.Image]) -> Image.Image:
    folha = Image.new("RGBA", (1600, 1000), (29, 27, 44, 255))
    d = ImageDraw.Draw(folha)
    branco, cinza = (240, 238, 248, 255), (169, 165, 196, 255)
    d.text((16, 12), "estados/ (12x12, x6) - novos da v3, seguidos dos da v2 para comparar", fill=branco)
    for i, (nome, img) in enumerate(estados.items()):
        x = 16 + i * 90
        folha.alpha_composite(ampliar(img, 6, (42, 39, 64, 255)), (x, 32))
        d.text((x, 108), nome, fill=cinza)
    for i, nome in enumerate(ESTADO):
        img = Image.open(os.path.join(ESTADOS, f"{nome}.png")).convert("RGBA")
        x = 16 + i * 90
        folha.alpha_composite(ampliar(img, 6, (42, 39, 64, 255)), (x, 132))
        d.text((x, 208), f"v2 {nome}", fill=cinza)
    d.text((16, 240), "ui/botoes_toque.png (x2 sobre o HUD escuro e sobre fundo claro; e 1x)", fill=branco)
    for i, (nome, _) in enumerate(BOTOES):
        d.text((16 + i * 72, 404), nome, fill=cinza)
    folha.alpha_composite(ampliar(botoes, 2, (42, 39, 64, 255)), (16, 260))
    folha.alpha_composite(ampliar(botoes, 2, (240, 238, 248, 255)), (16, 332))
    for i in range(len(BOTOES)):                              # como fica num botão redondo de 64 px
        x = 620 + i * 72
        d.ellipse((x, 260, x + 64, 324), fill=(58, 54, 86, 255), outline=(120, 112, 170, 255), width=2)
        folha.alpha_composite(botoes.crop((i * 32, 0, i * 32 + 32, 32)).resize((48, 48), Image.NEAREST),
                              (x + 8, 268))
    folha.alpha_composite(botoes, (16, 420))
    d.text((16, 470), "pwa/ — icone_192 (1x), icone_512 (1/2), maskable_512 (1/2) com o circulo seguro e "
                      "recortado em circulo", fill=branco)
    y = 490
    folha.alpha_composite(icones["icone_192"], (16, y))
    folha.alpha_composite(icones["icone_512"].resize((256, 256), Image.NEAREST), (230, y))
    mask = icones["icone_maskable_512"].resize((256, 256), Image.NEAREST)
    folha.alpha_composite(mask, (510, y))
    d.ellipse((510 + 128 - 102, y + 128 - 102, 510 + 128 + 102, y + 128 + 102), outline=(255, 255, 255, 255))
    circulo = Image.new("L", (256, 256), 0)
    ImageDraw.Draw(circulo).ellipse((0, 0, 255, 255), fill=255)
    recorte = Image.new("RGBA", (256, 256))
    recorte.paste(mask, (0, 0), circulo)
    folha.alpha_composite(recorte, (790, y))
    pequeno = icones["icone_192"].resize((48, 48), Image.LANCZOS)          # como aparece na tela inicial
    folha.alpha_composite(pequeno, (1070, y))
    d.text((1070, y + 54), "48 px", fill=cinza)
    return folha.crop((0, 0, 1600, y + 272))


def main() -> None:
    for pasta in (UI, ESTADOS, PWA):
        os.makedirs(pasta, exist_ok=True)
    estados = {}
    for nome in ESTADO_V3:
        img = estado(nome)
        verificar(img, (12, 12), nome)
        img.save(os.path.join(ESTADOS, f"{nome}.png"))
        estados[nome] = img
    botoes = botoes_toque()
    verificar(botoes, (256, 32), "botoes_toque")
    botoes.save(os.path.join(UI, "botoes_toque.png"))
    arte = arte_icone(bloco=3)
    arte_mask = arte_icone(bloco=2)
    verificar_zona_segura(arte_mask)
    icones = {
        "icone_192": icone_arredondado(arte).resize((192, 192), Image.NEAREST),
        "icone_512": icone_arredondado(arte).resize((512, 512), Image.NEAREST),
        "icone_maskable_512": arte_mask.resize((512, 512), Image.NEAREST),
    }
    for nome, img in icones.items():
        lado = img.width
        verificar(img, (lado, lado), nome, opaco=nome.startswith("icone_maskable"))
        img.save(os.path.join(PWA, f"{nome}.png"))
    prancha(estados, botoes, icones).save(os.path.join(AQUI, "prancha_v3_ui.png"))
    print("ok:", ESTADOS, UI, PWA)


if __name__ == "__main__":
    main()
