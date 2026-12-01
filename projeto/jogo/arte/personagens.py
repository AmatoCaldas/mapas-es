"""Personagens do MAPAS desenhados em código (estilo A), na paleta do Tiny Tactics.

Cada personagem gera uma folha de 8 quadros de 32×32, voltada para SE:
    0–1 parado (respiração) · 2–5 andando · 6–7 ataque (preparo, golpe)
O cliente espelha horizontalmente para SO. Saída: cliente/public/assets/personagens/<nome>.png

Uso: python personagens.py   (gera tudo e uma prancha ampliada para conferência)
"""
from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass

from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from pixel import ampliar, contornar, folha  # noqa: E402

DESTINO = os.path.join(os.path.dirname(AQUI), "cliente", "public", "assets", "personagens")

# ---------------------------------------------------------------- paleta (só cores do pack)
C = {
    "contorno": (55, 41, 113), "roxo": (78, 24, 104), "ameixa": (125, 66, 110), "rosa": (175, 65, 125),
    "vinho": (168, 13, 112), "magenta": (201, 18, 110), "violeta": (177, 61, 255),
    "verde_esc": (0, 171, 86), "verde": (53, 205, 98), "verde_cl": (85, 220, 52), "lima": (169, 224, 48),
    "teal": (0, 117, 133), "ciano": (49, 223, 223), "azul_cl": (8, 195, 238), "azul": (67, 148, 214),
    "anil": (69, 94, 177), "cinza_esc": (78, 72, 131), "cinza": (107, 106, 156), "aco": (116, 145, 174),
    "aco_cl": (132, 189, 195), "gelo": (168, 227, 209), "creme": (250, 225, 170), "branco": (250, 241, 227),
    "amarelo": (250, 213, 47), "ouro": (245, 161, 58), "laranja": (242, 119, 70), "salmao": (242, 148, 133),
    "coral": (217, 85, 114), "menta": (215, 239, 198),
}
PELE_HUMANA = {"escura": C["coral"], "media": C["salmao"], "clara": C["creme"], "brilho": C["branco"]}
PELE_GOBLIN = {"escura": C["verde_esc"], "media": C["verde"], "clara": C["verde_cl"], "brilho": C["lima"]}
PELE_ORC = {"escura": C["teal"], "media": C["verde_esc"], "clara": C["verde"], "brilho": C["verde_cl"]}
OSSO = {"escura": C["aco"], "media": C["gelo"], "clara": C["branco"], "brilho": C["branco"]}
PELO_LOBO = {"escura": C["cinza_esc"], "media": C["cinza"], "clara": C["aco"], "brilho": C["aco_cl"]}
PELO_YETI = {"escura": C["aco_cl"], "media": C["gelo"], "clara": C["branco"], "brilho": C["branco"]}
SLIME = {"escura": C["teal"], "media": C["azul_cl"], "clara": C["ciano"], "brilho": C["menta"]}
CARAPACA = {"escura": C["vinho"], "media": C["coral"], "clara": C["laranja"], "brilho": C["ouro"]}


@dataclass(frozen=True)
class Pose:
    dy: int = 0            # corpo desce (respiração / passo)
    braco: int = 0         # balanço dos braços (+1 / -1)
    sobe_esq: int = 0      # perna esquerda levantada
    sobe_dir: int = 0
    golpe: int = 0         # 0 normal, 1 preparo, 2 golpe


POSES = [Pose(), Pose(dy=1),
         Pose(braco=1, sobe_dir=1), Pose(dy=1), Pose(braco=-1, sobe_esq=1), Pose(dy=1),
         Pose(golpe=1), Pose(golpe=2)]


class Tela:
    def __init__(self, lado: int = 32):
        self.lado = lado
        self.img = Image.new("RGBA", (lado, lado))
        self.px = self.img.load()

    def p(self, x, y, cor, alfa: int = 255) -> None:
        x, y = int(round(x)), int(round(y))
        if 0 <= x < self.lado and 0 <= y < self.lado:
            self.px[x, y] = cor + (alfa,)

    def ret(self, x0, y0, x1, y1, cor) -> None:
        for y in range(int(y0), int(y1) + 1):
            for x in range(int(x0), int(x1) + 1):
                self.p(x, y, cor)

    def elipse(self, cx, cy, rx, ry, rampa, luz=True, alfa: int = 255, ate_y: float = 1e9) -> None:
        """Elipse preenchida e sombreada com luz de cima-esquerda (como o pack).
        ate_y corta a parte de baixo (meia elipse, ex.: chapéu de cogumelo)."""
        for y in range(max(0, min(self.lado, int(ate_y) + 1))):
            for x in range(self.lado):
                nx, ny = (x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry
                d = nx * nx + ny * ny
                if d > 1:
                    continue
                if not luz:
                    tom = "media"
                else:
                    l = -0.6 * nx - 0.8 * ny
                    tom = ("escura" if d > 0.65 and l < -0.1 else "brilho" if l > 0.55 and d > 0.2
                           else "clara" if l > 0.05 else "media")
                self.p(x, y, rampa[tom], alfa)

    def linha(self, x0, y0, x1, y1, cor) -> None:
        n = int(max(abs(x1 - x0), abs(y1 - y0))) or 1
        for i in range(n + 1):
            self.p(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n, cor)


# ---------------------------------------------------------------- peças reutilizáveis
def pernas(t: Tela, pose: Pose, x_esq: int, x_dir: int, topo: int, cor, bota, largura: int = 3) -> None:
    for x0, sobe in ((x_esq, pose.sobe_esq), (x_dir, pose.sobe_dir)):
        t.ret(x0, topo - sobe, x0 + largura - 1, 28 - sobe, cor)
        t.ret(x0, 29 - sobe, x0 + largura - 1, 30 - sobe, bota)


def olhos(t: Tela, xs, y, cor=C["contorno"], brilho=None) -> None:
    for x in xs:
        t.ret(x, y, x, y + 1, cor)
        if brilho:
            t.p(x, y, brilho)


def arma_lamina(t: Tela, mao, pose: Pose, comprimento=5, cor=C["gelo"], fio=C["aco_cl"], cabo=C["ouro"]) -> None:
    """Espada/adaga na mão; no golpe, a lâmina gira para a frente."""
    mx, my = mao
    angulos = {0: -60, 1: -110, 2: -15}
    a = math.radians(angulos[pose.golpe])
    t.p(mx, my, cabo)
    for i in range(1, comprimento + 1):
        t.p(mx + math.cos(a) * i, my + math.sin(a) * i, cor if i < comprimento else fio)


# ---------------------------------------------------------------- heróis
def humano(t: Tela, pose: Pose, roupa: dict, cabelo, capa=None) -> tuple[int, int]:
    """Corpo humano padrão. Devolve a posição da mão direita (para a arma)."""
    dy = pose.dy
    if capa:
        t.ret(10, 20 + dy, 20, 27 + dy, capa)
    pernas(t, pose, 12, 17, 26, roupa["escura"], C["cinza_esc"])
    t.ret(11, 20 + dy, 20, 26 + dy, roupa["media"])            # tronco
    t.ret(11, 20 + dy, 12, 26 + dy, roupa["clara"])
    t.ret(19, 20 + dy, 20, 26 + dy, roupa["escura"])
    t.ret(11, 25 + dy, 20, 25 + dy, roupa.get("cinto", C["ouro"]))
    bx = pose.braco
    t.ret(9, 21 + dy + bx, 10, 25 + dy + bx, roupa["clara"])   # braço esquerdo
    t.p(9, 26 + dy + bx, PELE_HUMANA["media"])
    mao = (22, 25 + dy - bx) if pose.golpe == 0 else ((22, 21 + dy) if pose.golpe == 1 else (24, 23 + dy))
    t.linha(21, 21 + dy, mao[0], mao[1], roupa["escura"])       # braço direito
    t.p(mao[0], mao[1], PELE_HUMANA["media"])
    t.elipse(15.5, 15 + dy, 5.2, 4.8, PELE_HUMANA)               # cabeça
    t.ret(11, 10 + dy, 20, 12 + dy, cabelo["media"])           # cabelo
    t.ret(10, 12 + dy, 11, 15 + dy, cabelo["escura"])
    t.ret(12, 10 + dy, 15, 10 + dy, cabelo["clara"])
    olhos(t, (15, 18), 15 + dy)
    t.p(17, 18 + dy, PELE_HUMANA["escura"])
    return mao


def guerreiro(t: Tela, pose: Pose) -> None:
    armadura = {"escura": C["cinza_esc"], "media": C["aco"], "clara": C["aco_cl"], "cinto": C["coral"]}
    mao = humano(t, pose, armadura, {"escura": C["coral"], "media": C["laranja"], "clara": C["ouro"]},
                 capa=C["magenta"])
    t.ret(13, 21 + pose.dy, 18, 22 + pose.dy, C["gelo"])        # brasão no peito
    arma_lamina(t, mao, pose, comprimento=7)


def guardiao(t: Tela, pose: Pose) -> None:
    armadura = {"escura": C["anil"], "media": C["azul"], "clara": C["azul_cl"], "cinto": C["ouro"]}
    mao = humano(t, pose, armadura, {"escura": C["roxo"], "media": C["ameixa"], "clara": C["rosa"]})
    dy = pose.dy
    t.ret(10, 9 + dy, 21, 11 + dy, C["aco"])                    # elmo
    t.ret(10, 9 + dy, 21, 9 + dy, C["aco_cl"])
    t.p(15, 8 + dy, C["ouro"])
    t.ret(6, 19 + dy, 11, 27 + dy, C["anil"])                   # escudo grande à esquerda
    t.ret(7, 20 + dy, 10, 26 + dy, C["azul"])
    t.ret(8, 22 + dy, 9, 24 + dy, C["ouro"])
    t.ret(6, 19 + dy, 11, 19 + dy, C["ouro"])
    arma_lamina(t, mao, pose, comprimento=4, cor=C["aco_cl"], fio=C["aco"], cabo=C["laranja"])


def clerigo(t: Tela, pose: Pose) -> None:
    manto = {"escura": C["gelo"], "media": C["branco"], "clara": C["branco"], "cinto": C["ouro"]}
    dy = pose.dy
    mao = humano(t, pose, manto, {"escura": C["ouro"], "media": C["amarelo"], "clara": C["creme"]})
    t.ret(11, 26 + dy, 20, 28 + dy, C["branco"])                # barra do manto
    t.ret(15, 21 + dy, 16, 24 + dy, C["ouro"])                  # símbolo
    t.ret(14, 22 + dy, 17, 22 + dy, C["ouro"])
    topo = {0: (23, 13), 1: (22, 11), 2: (25, 14)}[pose.golpe]   # cajado com orbe
    t.linha(mao[0], mao[1] + 3, topo[0], topo[1] + dy, C["laranja"])
    t.ret(topo[0] - 1, topo[1] - 2 + dy, topo[0] + 1, topo[1] + dy, C["amarelo"])
    t.p(topo[0] - 1, topo[1] - 2 + dy, C["branco"])


def batedor(t: Tela, pose: Pose) -> None:
    roupa = {"escura": C["teal"], "media": C["verde_esc"], "clara": C["verde"], "cinto": C["laranja"]}
    dy = pose.dy
    mao = humano(t, pose, roupa, {"escura": C["teal"], "media": C["verde_esc"], "clara": C["verde"]})
    t.ret(10, 9 + dy, 21, 11 + dy, C["verde_esc"])              # capuz
    t.ret(9, 11 + dy, 10, 16 + dy, C["teal"])
    t.ret(20, 11 + dy, 21, 14 + dy, C["teal"])
    t.p(21, 8 + dy, C["verde_esc"])
    arco(t, mao, pose)


def arco(t: Tela, mao, pose: Pose, madeira=C["laranja"], corda=C["creme"], flecha=C["branco"]) -> None:
    """Arco curvo na mão da frente; no preparo a corda recua, no golpe a flecha sai."""
    ax, ay = mao
    for i in range(-5, 6):
        x = ax + 2 + int(round(2 * math.cos(i / 5 * math.pi / 2)))
        t.p(x, ay + i - 2, madeira)
    t.linha(ax + 2, ay - 7, ax + 2 - (2 if pose.golpe == 1 else 0), ay - 2, corda)
    t.linha(ax + 2 - (2 if pose.golpe == 1 else 0), ay - 2, ax + 2, ay + 3, corda)
    if pose.golpe == 2:
        t.linha(ax + 3, ay - 2, ax + 8, ay - 3, flecha)          # flecha saindo


# ---------------------------------------------------------------- inimigos
def cabeca_goblin(t: Tela, dy: int, olho=C["amarelo"]) -> None:
    t.elipse(15.5, 16 + dy, 6.3, 5.2, PELE_GOBLIN)
    for i, x in enumerate(range(9, 3, -1)):                     # orelhas
        t.ret(x, 14 - i // 2 + dy, x, 17 - i + dy, PELE_GOBLIN["clara" if i < 3 else "media"])
    for i, x in enumerate(range(22, 28)):
        t.ret(x, 14 - i // 2 + dy, x, 17 - i + dy, PELE_GOBLIN["media" if i < 3 else "escura"])
    for ox in (14, 18):
        t.ret(ox, 16 + dy, ox + 1, 17 + dy, olho)
        t.p(ox + 1, 17 + dy, C["contorno"])
        t.p(ox, 15 + dy, PELE_GOBLIN["escura"])
    t.ret(15, 19 + dy, 19, 19 + dy, C["roxo"])
    t.p(17, 19 + dy, C["branco"])


def goblin(t: Tela, pose: Pose) -> None:
    dy = pose.dy
    pernas(t, pose, 12, 17, 27, PELE_GOBLIN["media"], C["cinza_esc"])
    t.ret(11, 22 + dy, 20, 25 + dy, C["ameixa"])
    t.ret(11, 22 + dy, 12, 25 + dy, C["rosa"])
    t.ret(19, 22 + dy, 20, 25 + dy, C["roxo"])
    t.ret(11, 24 + dy, 20, 24 + dy, C["ouro"])
    t.ret(9, 22 + dy + pose.braco, 10, 25 + dy + pose.braco, PELE_GOBLIN["clara"])
    mao = (22, 24 + dy - pose.braco) if pose.golpe == 0 else ((22, 20 + dy) if pose.golpe == 1 else (24, 23 + dy))
    t.linha(21, 22 + dy, mao[0], mao[1], PELE_GOBLIN["media"])
    cabeca_goblin(t, dy)
    arma_lamina(t, mao, pose, comprimento=4)


def orc(t: Tela, pose: Pose) -> None:
    dy = pose.dy
    pernas(t, pose, 11, 18, 25, C["cinza_esc"], C["roxo"], largura=4)
    t.ret(9, 18 + dy, 22, 25 + dy, C["ameixa"])                 # tronco largo
    t.ret(9, 18 + dy, 11, 25 + dy, C["rosa"])
    t.ret(20, 18 + dy, 22, 25 + dy, C["roxo"])
    t.ret(9, 23 + dy, 22, 23 + dy, C["cinza"])
    t.ret(6, 18 + dy + pose.braco, 8, 24 + dy + pose.braco, PELE_ORC["clara"])
    mao = (24, 23 + dy - pose.braco) if pose.golpe == 0 else ((24, 17 + dy) if pose.golpe == 1 else (26, 22 + dy))
    t.ret(23, 18 + dy, 24, 21 + dy, PELE_ORC["media"])
    t.p(mao[0], mao[1], PELE_ORC["media"])
    t.elipse(15.5, 13 + dy, 6.5, 5.5, PELE_ORC)
    for ox in (13, 18):
        t.ret(ox, 12 + dy, ox + 1, 12 + dy, C["coral"])          # olhos vermelhos
    t.ret(13, 16 + dy, 18, 16 + dy, C["roxo"])
    t.p(13, 15 + dy, C["branco"])                               # presas
    t.p(18, 15 + dy, C["branco"])
    a = math.radians({0: -70, 1: -120, 2: -20}[pose.golpe])     # machado
    for i in range(1, 7):
        t.p(mao[0] + math.cos(a) * i, mao[1] + math.sin(a) * i, C["laranja"])
    hx, hy = mao[0] + math.cos(a) * 6, mao[1] + math.sin(a) * 6
    t.ret(hx - 1, hy - 1, hx + 1, hy + 1, C["aco_cl"])


def esqueleto(t: Tela, pose: Pose) -> None:
    dy = pose.dy
    pernas(t, pose, 13, 17, 25, OSSO["media"], C["aco"], largura=2)
    for y in range(19, 25, 2):                                  # costelas
        t.ret(12, y + dy, 19, y + dy, OSSO["media"])
    t.ret(15, 18 + dy, 16, 25 + dy, OSSO["clara"])               # coluna
    t.ret(10, 19 + dy + pose.braco, 10, 24 + dy + pose.braco, OSSO["media"])
    mao = (21, 24 + dy - pose.braco) if pose.golpe == 0 else ((21, 19 + dy) if pose.golpe == 1 else (23, 22 + dy))
    t.linha(20, 19 + dy, mao[0], mao[1], OSSO["media"])
    t.elipse(15.5, 13 + dy, 5.0, 4.6, OSSO)
    t.ret(13, 12 + dy, 14, 13 + dy, C["contorno"])               # órbitas
    t.ret(17, 12 + dy, 18, 13 + dy, C["contorno"])
    t.p(14, 12 + dy, C["coral"])
    t.p(18, 12 + dy, C["coral"])
    for x in range(13, 19, 2):
        t.p(x, 16 + dy, C["contorno"])
    arma_lamina(t, mao, pose, comprimento=6, cor=C["ouro"], fio=C["laranja"], cabo=C["cinza_esc"])


def yeti(t: Tela, pose: Pose) -> None:
    dy = pose.dy
    pernas(t, pose, 10, 18, 24, PELO_YETI["media"], C["aco"], largura=4)
    t.elipse(15.5, 19 + dy, 8, 6.5, PELO_YETI)                   # corpo peludo
    t.ret(5, 15 + dy + pose.braco, 7, 23 + dy + pose.braco, PELO_YETI["clara"])
    braco_y = {0: 15 - pose.braco, 1: 10, 2: 17}[pose.golpe]
    t.ret(24, braco_y + dy, 26, braco_y + 8 + dy, PELO_YETI["media"])
    t.ret(24, braco_y + 7 + dy, 26, braco_y + 8 + dy, C["azul"])  # punho
    t.elipse(15.5, 10 + dy, 5.5, 4.5, PELO_YETI)
    t.ret(12, 9 + dy, 19, 13 + dy, C["azul"])                    # rosto azul
    t.ret(13, 10 + dy, 14, 10 + dy, C["contorno"])
    t.ret(17, 10 + dy, 18, 10 + dy, C["contorno"])
    t.ret(14, 12 + dy, 17, 12 + dy, C["anil"])
    t.p(10, 6 + dy, C["branco"])                                 # chifres
    t.p(21, 6 + dy, C["branco"])
    t.p(11, 7 + dy, C["gelo"])
    t.p(20, 7 + dy, C["gelo"])


def slime(t: Tela, pose: Pose) -> None:
    achata = {0: 0, 1: 1}.get(pose.dy, 0) + (1 if pose.sobe_esq or pose.sobe_dir else 0)
    estica = 2 if pose.golpe == 1 else 0
    pulo = -3 if pose.golpe == 2 else (-1 if pose.sobe_dir else 0)
    rx, ry = 7.5 + achata, 5.5 - achata * 0.6 + estica
    cy = 30 - ry + pulo
    t.elipse(15.5, cy, rx, ry, SLIME)
    t.ret(int(15.5 - rx) + 1, 29 + pulo, int(15.5 + rx) - 1, 29 + pulo, SLIME["escura"])
    t.p(12, int(cy - ry * 0.4), SLIME["brilho"])                  # brilho
    t.p(13, int(cy - ry * 0.5), SLIME["brilho"])
    olhos(t, (15, 18), int(cy) - 1, brilho=C["branco"])


def lobo(t: Tela, pose: Pose) -> None:
    dy = pose.dy
    patas = [(9, pose.sobe_esq), (12, pose.sobe_dir), (18, pose.sobe_esq), (21, pose.sobe_dir)]
    for x, sobe in patas:
        t.ret(x, 24 - sobe, x + 1, 29 - sobe, PELO_LOBO["media"])
        t.p(x, 30 - sobe, C["cinza_esc"])
        t.p(x + 1, 30 - sobe, C["cinza_esc"])
    t.elipse(15, 21 + dy, 8.5, 4.5, PELO_LOBO)                   # corpo
    t.linha(6, 20 + dy, 3, 16 + dy, PELO_LOBO["clara"])           # cauda
    t.p(3, 15 + dy, PELO_LOBO["brilho"])
    avanca = {0: 0, 1: -1, 2: 2}[pose.golpe]
    t.elipse(23 + avanca, 16 + dy, 4.2, 3.6, PELO_LOBO)          # cabeça
    t.ret(26 + avanca, 17 + dy, 28 + avanca, 18 + dy, PELO_LOBO["clara"])  # focinho
    t.p(28 + avanca, 17 + dy, C["contorno"])
    t.p(21 + avanca, 12 + dy, PELO_LOBO["media"])                 # orelhas
    t.p(21 + avanca, 11 + dy, PELO_LOBO["escura"])
    t.p(24 + avanca, 12 + dy, PELO_LOBO["media"])
    t.p(24 + avanca, 11 + dy, PELO_LOBO["escura"])
    t.p(24 + avanca, 15 + dy, C["amarelo"])
    if pose.golpe == 2:
        t.ret(26 + avanca, 19 + dy, 28 + avanca, 19 + dy, C["branco"])  # dentes


def escorpiao(t: Tela, pose: Pose) -> None:
    dy = pose.dy
    for i, x in enumerate((9, 12, 18, 21)):                       # patas
        sobe = pose.sobe_esq if i % 2 == 0 else pose.sobe_dir
        t.linha(x + 1, 25 + dy, x, 29 - sobe, CARAPACA["escura"])
    t.elipse(15.5, 24 + dy, 7.5, 3.5, CARAPACA)                   # corpo
    golpe = {0: 0, 1: -2, 2: 3}[pose.golpe]
    cauda = [(9, 22), (7, 19), (7, 15), (9, 12), (12, 11)]
    for (x0, y0), (x1, y1) in zip(cauda, cauda[1:]):
        t.linha(x0, y0 + dy, x1 + (golpe if x1 > 9 else 0), y1 + dy + (golpe if x1 > 9 else 0), CARAPACA["media"])
    t.ret(12 + golpe, 11 + dy + golpe, 13 + golpe, 12 + dy + golpe, C["amarelo"])  # ferrão
    for py in (20, 26):                                            # pinças
        t.ret(23, py + dy, 26, py + 1 + dy, CARAPACA["clara"])
        t.p(27, py + dy, CARAPACA["escura"])
        t.p(27, py + 1 + dy + (1 if pose.golpe == 2 else 0), CARAPACA["escura"])
    olhos(t, (18, 20), 21 + dy, cor=C["contorno"])


# ---------------------------------------------------------------- inimigos da v2
MANTO_XAMA = {"escura": C["anil"], "media": C["azul"], "clara": C["azul_cl"], "brilho": C["ciano"]}
JAVALI = {"escura": C["roxo"], "media": C["ameixa"], "clara": C["rosa"], "brilho": C["salmao"]}
CHAPEU = {"escura": C["vinho"], "media": C["magenta"], "clara": C["coral"], "brilho": C["salmao"]}
CAULE = {"escura": C["salmao"], "media": C["creme"], "clara": C["branco"], "brilho": C["branco"]}
ARANHA = {"escura": C["roxo"], "media": C["cinza_esc"], "clara": C["cinza"], "brilho": C["aco"]}


def mao_frente(pose: Pose, dy: int, base=(22, 24), preparo=(22, 21), golpe=(23, 22)) -> tuple[int, int]:
    """Posição da mão da frente em cada pose (balanço no andar, recuo no preparo)."""
    if pose.golpe == 1:
        return preparo[0], preparo[1] + dy
    if pose.golpe == 2:
        return golpe[0], golpe[1] + dy
    return base[0], base[1] + dy - pose.braco


def goblin_xama(t: Tela, pose: Pose) -> None:
    """Goblin de manto azul, cocar de penas e cajado com orbe: silhueta mais alta que o goblin."""
    dy = pose.dy
    pernas(t, pose, 12, 17, 27, PELE_GOBLIN["media"], C["cinza_esc"])
    t.ret(11, 21 + dy, 20, 27 + dy, MANTO_XAMA["media"])          # manto até as canelas
    t.ret(11, 21 + dy, 12, 27 + dy, MANTO_XAMA["clara"])
    t.ret(19, 21 + dy, 20, 27 + dy, MANTO_XAMA["escura"])
    t.ret(11, 27 + dy, 20, 27 + dy, C["violeta"])
    for x, y in ((13, 21), (14, 22), (16, 22), (17, 22), (18, 21)):  # colar de ossos
        t.p(x, y + dy, C["branco"])
    t.p(15, 23 + dy, C["coral"])
    t.ret(9, 22 + dy + pose.braco, 10, 25 + dy + pose.braco, PELE_GOBLIN["clara"])
    mao = mao_frente(pose, dy, preparo=(22, 20), golpe=(23, 21))
    t.linha(21, 22 + dy, mao[0], mao[1], PELE_GOBLIN["media"])
    cabeca_goblin(t, dy, olho=C["ciano"])
    for x, cor, alto in ((12, C["coral"], 3), (14, C["amarelo"], 5), (16, C["azul_cl"], 4), (18, C["coral"], 2)):
        t.ret(x, 11 - alto + dy, x, 11 + dy, cor)                  # cocar de penas
    t.ret(12, 11 + dy, 19, 11 + dy, C["laranja"])
    topo = {0: (23, 10), 1: (23, 6), 2: (27, 9)}[pose.golpe]       # cajado com orbe
    t.linha(mao[0], mao[1] + 5, topo[0], topo[1] + dy, C["laranja"])
    orbe = C["magenta"] if pose.golpe == 2 else C["violeta"]
    t.ret(topo[0] - 1, topo[1] - 3 + dy, topo[0] + 1, topo[1] - 1 + dy, orbe)
    t.p(topo[0] - 1, topo[1] - 3 + dy, C["branco"])
    if pose.golpe == 2:                                              # faíscas do feitiço
        for x, y in ((30, 5), (29, 12), (25, 4)):
            t.p(x, y + dy, C["lima"])


def esqueleto_arqueiro(t: Tela, pose: Pose) -> None:
    """Esqueleto de capuz esfarrapado, aljava nas costas e arco de osso."""
    dy = pose.dy
    t.ret(8, 16 + dy, 9, 23 + dy, C["laranja"])                    # aljava
    t.ret(8, 16 + dy, 8, 23 + dy, C["ouro"])
    for x, cor in ((7, C["branco"]), (8, C["coral"]), (9, C["branco"])):
        t.p(x, 15 + dy, cor)
    pernas(t, pose, 13, 17, 25, OSSO["media"], C["aco"], largura=2)
    for y in range(19, 25, 2):
        t.ret(12, y + dy, 19, y + dy, OSSO["media"])
    t.ret(15, 18 + dy, 16, 25 + dy, OSSO["clara"])
    t.ret(10, 19 + dy + pose.braco, 10, 24 + dy + pose.braco, OSSO["media"])
    mao = (20, 23 + dy) if pose.golpe == 0 else (20, 22 + dy)
    t.linha(19, 19 + dy, mao[0], mao[1], OSSO["media"])
    t.elipse(15.5, 13 + dy, 5.0, 4.6, OSSO)
    for y, x0, x1 in ((7, 12, 18), (8, 11, 19), (9, 10, 20), (10, 10, 20)):  # capuz arredondado
        t.ret(x0, y + dy, x1, y + dy, C["cinza"])
    t.ret(12, 7 + dy, 15, 7 + dy, C["aco"])
    t.ret(11, 8 + dy, 12, 8 + dy, C["aco"])
    t.ret(19, 9 + dy, 20, 10 + dy, C["cinza_esc"])
    t.ret(10, 6 + dy, 11, 6 + dy, C["cinza"])                      # ponta caída para trás
    t.p(9, 7 + dy, C["cinza"])
    t.ret(9, 9 + dy, 11, 16 + dy, C["cinza_esc"])                  # pano esfarrapado nas costas
    for x, y in ((9, 17), (11, 17), (10, 18)):
        t.p(x, y + dy, C["cinza_esc"])
    t.ret(14, 12 + dy, 15, 13 + dy, C["contorno"])
    t.ret(17, 12 + dy, 18, 13 + dy, C["contorno"])
    t.p(15, 12 + dy, C["ciano"])
    t.p(18, 12 + dy, C["ciano"])
    for x in range(14, 19, 2):
        t.p(x, 16 + dy, C["contorno"])
    if pose.golpe == 1:                                              # flecha encaixada
        t.linha(mao[0] - 1, mao[1] - 2, mao[0] + 5, mao[1] - 2, C["branco"])
    arco(t, mao, pose, madeira=C["aco"], corda=C["gelo"], flecha=C["ciano"])


def javali(t: Tela, pose: Pose) -> None:
    """Javali baixo e largo, crina laranja e presas: a investida inclina o corpo para a frente."""
    dy = pose.dy
    av = {0: 0, 1: -2, 2: 2}[pose.golpe]
    baixa = 1 if pose.golpe == 1 else 0
    for x, sobe in ((8, pose.sobe_esq), (11, pose.sobe_dir), (17, pose.sobe_esq), (20, pose.sobe_dir)):
        t.ret(x + av, 25 - sobe, x + 1 + av, 29 - sobe, JAVALI["escura"])
        t.ret(x + av, 30 - sobe, x + 1 + av, 30 - sobe, C["cinza_esc"])
    cx, cy = 13 + av, 21 + dy + baixa
    t.linha(5 + av, cy - 1, 4 + av, cy - 4, JAVALI["clara"])        # rabo
    t.elipse(cx, cy, 8.5, 5.5, JAVALI)
    t.ret(cx - 6, cy + 3, cx + 6, cy + 4, JAVALI["escura"])          # barriga na sombra
    for x in range(cx - 3, cx + 7):                                  # crina eriçada no lombo
        nx = (x + 0.5 - cx) / 8.5
        topo = int(cy - 5.5 * math.sqrt(max(0.0, 1 - nx * nx)))
        t.p(x, topo, C["laranja"])
        if x % 2 == 0:
            t.p(x, topo - 1, C["ouro"] if x % 4 else C["laranja"])
    hx, hy = 21 + av, 22 + dy + baixa * 2
    t.elipse(hx, hy, 4.5, 4.2, JAVALI)
    t.ret(hx - 2, hy - 6, hx - 1, hy - 4, JAVALI["escura"])          # orelha pontuda
    t.p(hx - 1, hy - 7, JAVALI["escura"])
    t.ret(hx + 3, hy - 1, hx + 6, hy + 2, C["salmao"])              # focinho largo
    t.ret(hx + 6, hy - 1, hx + 6, hy + 2, C["coral"])
    t.p(hx + 6, hy, C["contorno"])
    t.p(hx + 6, hy + 1, C["vinho"])
    ergue = 1 if pose.golpe == 2 else 0
    for x, y in ((hx + 2, hy + 3), (hx + 3, hy + 3), (hx + 4, hy + 2), (hx + 4, hy + 1 - ergue)):
        t.p(x, y, C["branco"])                                       # presa curvada para cima
    t.p(hx + 1, hy - 2, C["coral"])                                  # olho bravo
    t.p(hx + 2, hy - 2, C["contorno"])
    t.p(hx + 1, hy - 3, C["contorno"])
    if pose.golpe == 2:                                              # poeira da arrancada
        for x, y in ((3, 28), (5, 29), (2, 25)):
            t.p(x, y, C["creme"])


def cogumelo(t: Tela, pose: Pose) -> None:
    """Cogumelo-bomba: chapéu de pintas; no preparo incha e as pintas acendem, no golpe solta esporos."""
    dy = pose.dy
    incha = {0: 0, 1: 1, 2: -1}[pose.golpe]
    for x0, sobe in ((12, pose.sobe_esq), (17, pose.sobe_dir)):
        t.ret(x0, 29 - sobe, x0 + 2, 30 - sobe, CAULE["escura"])
    t.ret(12, 21 + dy, 19, 28, CAULE["media"])
    t.ret(12, 21 + dy, 13, 28, CAULE["clara"])
    t.ret(18, 21 + dy, 19, 28, CAULE["escura"])
    olhos(t, (14, 17), 23 + dy)
    if pose.golpe:
        t.p(13, 22 + dy, C["contorno"])                              # cara de bravo
        t.p(18, 22 + dy, C["contorno"])
    t.ret(15, 26, 16, 26, C["roxo"])
    cy = 19 + dy - (1 if pose.golpe == 1 else 0)
    rx, ry = 9.5 + incha, 7 + incha
    t.elipse(15.5, cy, rx, ry, CHAPEU, ate_y=cy + 0.5)
    t.ret(int(15.5 - rx) + 1, int(cy) + 1, int(15.5 + rx) - 1, int(cy) + 1, C["vinho"])  # lamelas
    pinta = C["amarelo"] if pose.golpe == 1 else C["branco"]
    sobe = 1 if pose.golpe == 1 else 0
    for x, y in ((10, 15), (11, 15), (10, 16), (16, 13), (17, 13), (16, 14), (17, 14), (21, 16), (22, 16), (14, 17)):
        t.p(x, y + dy - sobe, pinta)
    if pose.golpe == 2:                                              # nuvem de esporos
        for x, y in ((4, 13), (7, 8), (15, 6), (24, 8), (27, 13), (3, 20), (28, 20), (11, 5), (20, 4)):
            t.p(x, y, C["lima"] if (x + y) % 2 else C["verde_cl"])


def orc_escudeiro(t: Tela, pose: Pose) -> None:
    """Orc de elmo com escudo-torre na frente e lança por cima: lê como parede."""
    dy = pose.dy
    sx = 20 + {0: 0, 1: -1, 2: 2}[pose.golpe]
    pernas(t, pose, 11, 16, 25, C["cinza_esc"], C["roxo"], largura=4)
    t.ret(9, 18 + dy, 20, 25 + dy, C["cinza"])                     # cota de malha
    t.ret(9, 18 + dy, 11, 25 + dy, C["aco"])
    t.ret(9, 23 + dy, 20, 23 + dy, C["laranja"])
    # lança na mão de trás: em pé no descanso, inclinada no preparo, estocada por cima do escudo
    base, ponta = {0: ((7, 27), (7, 4)), 1: ((9, 26), (3, 6)), 2: ((6, 17), (28, 12))}[pose.golpe]
    t.linha(base[0], base[1] + dy, ponta[0], ponta[1] + dy, C["laranja"])
    t.ret(ponta[0] - 1, ponta[1] - 1 + dy, ponta[0], ponta[1] + dy, C["aco_cl"])
    if pose.golpe == 0:
        t.ret(5, 6 + dy, 6, 7 + dy, C["coral"])                      # flâmula
    mao_y = 21 + dy + (pose.braco if pose.golpe == 0 else 0)
    t.ret(6, 18 + dy, 8, mao_y, PELE_ORC["clara"])
    t.elipse(15.5, 13 + dy, 6.5, 5.5, PELE_ORC)
    t.ret(9, 7 + dy, 22, 10 + dy, C["aco"])                        # elmo com chifres
    t.ret(10, 7 + dy, 21, 7 + dy, C["aco_cl"])
    t.ret(15, 10 + dy, 16, 13 + dy, C["aco"])
    for x, y in ((8, 6), (7, 5), (23, 6), (24, 5)):
        t.p(x, y + dy, C["creme"])
    t.ret(12, 12 + dy, 13, 12 + dy, C["coral"])
    t.ret(18, 12 + dy, 19, 12 + dy, C["coral"])
    t.ret(13, 16 + dy, 18, 16 + dy, C["roxo"])
    t.p(13, 15 + dy, C["branco"])
    t.p(18, 15 + dy, C["branco"])
    t.ret(sx, 14 + dy, sx + 5, 28, C["aco"])                       # escudo-torre
    t.ret(sx + 1, 15 + dy, sx + 4, 27, C["vinho"])
    t.ret(sx + 1, 15 + dy, sx + 1, 27, C["magenta"])
    t.ret(sx + 2, 19 + dy, sx + 3, 21 + dy, C["ouro"])
    t.p(sx + 2, 19 + dy, C["amarelo"])
    for y in (14 + dy, 28):
        t.p(sx, y, C["aco_cl"])
        t.p(sx + 5, y, C["aco_cl"])


def aranha(t: Tela, pose: Pose) -> None:
    """Aranha da névoa: abdômen grande atrás, 8 patas finas, olhos vermelhos; ergue as patas no bote."""
    dy = pose.dy
    bote = 2 if pose.golpe == 2 else 0
    # (raiz, joelho, pé, grupo do passo): duas patas para trás, duas para a frente, abertas em leque
    patas = [((14, 22), (3, 15), (1, 29), 0), ((16, 23), (8, 12), (7, 29), 1),
             ((20, 24), (22, 17), (22, 29), 0), ((21, 23), (26, 14), (29, 28), 1)]

    def pata(i: int, cor, ox: int, oy: int) -> None:
        raiz, joelho, pe, grupo = patas[i]
        sobe = pose.sobe_esq if grupo == 0 else pose.sobe_dir
        px, py = pe[0], pe[1] - sobe
        if i >= 2:
            px += bote
            if pose.golpe == 1:                                      # ergue as patas da frente
                px, py = pe[0] + 1 - (i - 2) * 2, 8 + (3 - i) * 4
        t.linha(raiz[0] + ox + bote, raiz[1] + oy + dy, joelho[0] + ox + bote, joelho[1] + oy + dy, cor)
        t.linha(joelho[0] + ox + bote, joelho[1] + oy + dy, px + ox, py + oy, cor)

    for i in (0, 3):                                                 # lado de lá: só as pontas aparecem
        pata(i, ARANHA["clara"], 2, -2)
    for i in (0, 1):
        pata(i, ARANHA["brilho"], 0, 0)
    t.elipse(11, 21 + dy, 6.5, 5.2, ARANHA)                          # abdômen por cima das patas de trás
    for i in (2, 3):
        pata(i, ARANHA["brilho"], 0, 0)
    for x, y in ((9, 19), (10, 19), (11, 19), (10, 20), (10, 21), (9, 22), (10, 22), (11, 22)):
        t.p(x, y + dy, C["violeta"])                                 # ampulheta nas costas
    t.elipse(19 + bote, 22 + dy, 3.6, 3, ARANHA)                     # cabeça
    for x, y in ((20, 21), (21, 21), (22, 22), (21, 20)):
        t.p(x + bote, y + dy, C["magenta"] if y == 20 else C["coral"])
    t.p(21 + bote, 25 + dy, C["creme"])                              # presas
    t.p(22 + bote, 24 + dy + (1 if pose.golpe == 2 else 0), C["creme"])


def slime_pequeno(t: Tela, pose: Pose) -> None:
    """Filhote do Slime (nasce da divisão): metade do tamanho, quica mais."""
    achata = {0: 0, 1: 1}.get(pose.dy, 0)
    estica = 1 if pose.golpe == 1 else 0
    pulo = -4 if pose.golpe == 2 else (-2 if pose.sobe_dir or pose.sobe_esq else 0)
    rx, ry = 4.6 + achata * 0.6, 3.6 - achata * 0.5 + estica
    cy = 30 - ry + pulo
    t.elipse(15.5, cy, rx, ry, SLIME)
    t.ret(int(15.5 - rx) + 1, 29 + pulo, int(15.5 + rx) - 1, 29 + pulo, SLIME["escura"])
    t.p(13, int(cy - ry * 0.4), SLIME["brilho"])
    t.p(16, int(cy) - 1, C["contorno"])
    t.p(18, int(cy) - 1, C["contorno"])


PERSONAGENS = {
    "guerreiro": guerreiro, "guardiao": guardiao, "clerigo": clerigo, "batedor": batedor,
    "goblin": goblin, "lobo": lobo, "esqueleto": esqueleto, "slime": slime,
    "orc": orc, "escorpiao": escorpiao, "yeti": yeti,
}


# Inimigos da v2 (ARQUITETURA_V2.md, seção 5): ganham prancha própria para revisão.
NOVOS = {
    "goblin_xama": goblin_xama, "esqueleto_arqueiro": esqueleto_arqueiro, "javali": javali,
    "cogumelo": cogumelo, "orc_escudeiro": orc_escudeiro, "aranha": aranha, "slime_pequeno": slime_pequeno,
}
TODOS = {**PERSONAGENS, **NOVOS}


def gerar(nome: str) -> Image.Image:
    quadros = []
    for pose in POSES:
        t = Tela()
        TODOS[nome](t, pose)
        quadros.append(contornar(t.img))
    return folha(quadros, len(quadros))


def gerar_grupo(grupo: dict, prancha: str) -> int:
    folhas = []
    for nome in grupo:
        sheet = gerar(nome)
        sheet.save(os.path.join(DESTINO, f"{nome}.png"))
        folhas.append(sheet)
    junta = Image.new("RGBA", (folhas[0].width, 32 * len(folhas)))
    for i, f in enumerate(folhas):
        junta.alpha_composite(f, (0, 32 * i))
    ampliar(junta, 4).save(os.path.join(AQUI, prancha))
    return len(folhas)


def main() -> None:
    os.makedirs(DESTINO, exist_ok=True)
    n = gerar_grupo(PERSONAGENS, "prancha_personagens.png")
    n += gerar_grupo(NOVOS, "prancha_v2_personagens.png")
    print(f"ok: {n} personagens em {DESTINO}")


if __name__ == "__main__":
    main()
