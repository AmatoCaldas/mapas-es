"""Chefes do MAPAS (64×64) e o retrato do Mercador, desenhados em código na paleta do Tiny Tactics.

Cada chefe gera uma folha de 10 quadros de 64×64 (640×64), voltada para SE (o cliente espelha):
    0–1 parado · 2–5 andando · 6–7 ataque (preparo, golpe) · 8–9 preparando o ataque telegrafado
O chefe ocupa 2×2 tiles: os pés ficam na linha PE, perto da base do quadro.
Nos quadros 8–9 o corpo ganha uma aura pulsante (sem contorno) da cor do ataque.

Saída: cliente/public/assets/chefes/<sprite>.png e cliente/public/assets/ui/mercador.png,
mais a prancha de revisão arte/prancha_v2_chefes.png (ampliada ×4).

Uso: python chefes.py
"""
from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass

from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from pixel import CONTORNO, ampliar, contornar, cor_mais_proxima  # noqa: E402
from personagens import C, OSSO, PELE_GOBLIN, SLIME, Tela  # noqa: E402
from personagens import NOVOS as NOVOS_PERSONAGENS  # noqa: E402
from personagens import gerar as gerar_personagem  # noqa: E402

ASSETS = os.path.join(os.path.dirname(AQUI), "cliente", "public", "assets")
DESTINO = os.path.join(ASSETS, "chefes")
DESTINO_UI = os.path.join(ASSETS, "ui")
LADO = 64
PE = 61                      # linha dos pés dentro do quadro
PALETA = sorted(set(C.values()))

# ---------------------------------------------------------------- rampas (só cores do pack)
OURO = {"escura": C["laranja"], "media": C["ouro"], "clara": C["amarelo"], "brilho": C["branco"]}
ROUPA_REI = {"escura": C["roxo"], "media": C["ameixa"], "clara": C["rosa"], "brilho": C["salmao"]}
IMPERIAL = {"escura": C["roxo"], "media": C["vinho"], "clara": C["magenta"], "brilho": C["salmao"]}
PELO_ANCIAO = {"escura": C["aco"], "media": C["aco_cl"], "clara": C["gelo"], "brilho": C["branco"]}
ROSTO_YETI = {"escura": C["anil"], "media": C["azul"], "clara": C["azul_cl"], "brilho": C["ciano"]}
CHIFRE = {"escura": C["cinza_esc"], "media": C["cinza"], "clara": C["aco"], "brilho": C["aco_cl"]}
ESCAMA = {"escura": C["vinho"], "media": C["coral"], "clara": C["laranja"], "brilho": C["ouro"]}
VENTRE = {"escura": C["ouro"], "media": C["amarelo"], "clara": C["creme"], "brilho": C["branco"]}
ASA = {"escura": C["roxo"], "media": C["ameixa"], "clara": C["rosa"], "brilho": C["salmao"]}
CAPA_MERCADOR = {"escura": C["roxo"], "media": C["cinza_esc"], "clara": C["cinza"], "brilho": C["aco"]}
LENCO = {"escura": C["anil"], "media": C["azul"], "clara": C["azul_cl"], "brilho": C["ciano"]}
COURO = {"escura": C["vinho"], "media": C["laranja"], "clara": C["ouro"], "brilho": C["creme"]}


@dataclass(frozen=True)
class PoseChefe:
    dy: int = 0          # corpo desce (respiração / passo)
    passo: int = 0       # +1 levanta a perna da frente, -1 a de trás
    golpe: int = 0       # 0 normal, 1 preparo, 2 golpe
    carga: int = 0       # 1–2: preparando o ataque telegrafado (brilho pulsa)

    @property
    def sobe_dir(self) -> int:
        return 2 if self.passo > 0 else 0

    @property
    def sobe_esq(self) -> int:
        return 2 if self.passo < 0 else 0


POSES = [PoseChefe(), PoseChefe(dy=1),
         PoseChefe(passo=1), PoseChefe(dy=1), PoseChefe(passo=-1), PoseChefe(dy=1),
         PoseChefe(golpe=1), PoseChefe(golpe=2),
         PoseChefe(carga=1, dy=1), PoseChefe(carga=2, dy=2)]


class TelaG(Tela):
    """Tela 64×64 com primitivas a mais (disco, polígono, traço grosso, arco de anel)."""

    def __init__(self, lado: int = LADO):
        super().__init__(lado)

    def disco(self, cx, cy, r, cor, alfa: int = 255) -> None:
        for y in range(int(cy - r) - 1, int(cy + r) + 2):
            for x in range(int(cx - r) - 1, int(cx + r) + 2):
                if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= r * r:
                    self.p(x, y, cor, alfa)

    def poligono(self, pts, cor, alfa: int = 255) -> None:
        """Preenche pelo centro do pixel (regra par-ímpar)."""
        ys = [p[1] for p in pts]
        xs = [p[0] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            for x in range(int(min(xs)), int(max(xs)) + 1):
                if _dentro(x + 0.5, y + 0.5, pts):
                    self.p(x, y, cor, alfa)

    def traco(self, x0, y0, x1, y1, esp, cor, alfa: int = 255) -> None:
        n = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) or 1
        for i in range(n + 1):
            self.disco(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n, esp / 2, cor, alfa)

    def anel(self, cx, cy, r, cor, de=0.0, ate=360.0) -> None:
        """Arco de circunferência de 1 px (bolhas, brilhos, faixas)."""
        passos = max(8, int(r * 8))
        for i in range(passos + 1):
            a = math.radians(de + (ate - de) * i / passos)
            self.p(cx + math.cos(a) * r, cy + math.sin(a) * r, cor)


def _dentro(x, y, pts) -> bool:
    dentro = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            dentro = not dentro
        j = i
    return dentro


def polar(origem, angulo_graus, raio) -> tuple[float, float]:
    a = math.radians(angulo_graus)
    return origem[0] + math.cos(a) * raio, origem[1] + math.sin(a) * raio


def girar(pts, centro, angulo_graus, escala: float = 1.0) -> list[tuple[float, float]]:
    a = math.radians(angulo_graus)
    cx, cy = centro
    return [(cx + (x * math.cos(a) - y * math.sin(a)) * escala, cy + (x * math.sin(a) + y * math.cos(a)) * escala)
            for x, y in pts]


def embutir(t: TelaG, dentro: TelaG, peso: float) -> None:
    """Mistura o que foi desenhado em `dentro` com o corpo translúcido de `t` (coisas engolidas).
    A cor resultante volta para a paleta do pack."""
    for y in range(t.lado):
        for x in range(t.lado):
            r, g, b, a = dentro.px[x, y]
            if not a:
                continue
            fr, fg, fb, fa = t.px[x, y]
            if not fa:
                t.px[x, y] = (r, g, b, a)
                continue
            mix = tuple(int(c * peso + f * (1 - peso)) for c, f in zip((r, g, b), (fr, fg, fb)))
            t.px[x, y] = cor_mais_proxima(mix, PALETA) + (max(fa, 230),)


def aura(img: Image.Image, cor, forca: int) -> Image.Image:
    """Brilho de carga por fora do contorno: 1 anel na força 1, anel cheio + pontilhado na força 2."""
    px = img.load()
    w, h = img.size
    saida = img.copy()
    ps = saida.load()
    for y in range(h):
        for x in range(w):
            if px[x, y][3]:
                continue
            d = _distancia_opaco(px, x, y, w, h, forca)
            if d == 1:
                ps[x, y] = cor + (150 if forca == 1 else 220,)
            elif d == 2 and (x + y) % 2 == 0:
                ps[x, y] = cor + (120,)
    return saida


def _distancia_opaco(px, x, y, w, h, alcance) -> int:
    for d in range(1, alcance + 1):
        for dy in range(-d, d + 1):
            for dx in range(-d, d + 1):
                if max(abs(dx), abs(dy)) == d and 0 <= x + dx < w and 0 <= y + dy < h and px[x + dx, y + dy][3] == 255:
                    return d
    return 0


def faiscas(fx: TelaG, pontos, cor, miolo=C["branco"]) -> None:
    """Estrelinhas de 5 px (cruz) usadas em brilho e impacto."""
    for x, y in pontos:
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            fx.p(x + dx, y + dy, miolo if (dx, dy) == (0, 0) else cor)


# ---------------------------------------------------------------- Rei Goblin
CETRO = {  # (mão, ângulo do cetro, comprimento acima da mão)
    "normal": ((47, 44), -82, 20), "preparo": ((44, 30), -118, 18),
    "golpe": ((46, 44), 6, 15), "carga": ((45, 30), -90, 20),
}


def rei_goblin(t: TelaG, fx: TelaG, pose: PoseChefe) -> None:
    """Goblin barrigudo de coroa, capa com gola de arminho e cetro de rubi."""
    y0 = pose.dy
    t.poligono([(20, 27 + y0), (44, 27 + y0), (50, 60), (14, 60)], C["vinho"])     # capa
    t.poligono([(21, 28 + y0), (29, 28 + y0), (23, 59), (16, 59)], C["magenta"])
    braco = -1 if pose.passo > 0 else (1 if pose.passo < 0 else 0)
    t.elipse(17, 41 + y0 + braco, 3.5, 6.5, PELE_GOBLIN)                           # braço de trás
    for x0, sobe in ((24, pose.sobe_esq), (35, pose.sobe_dir)):                      # pernas curtas
        t.ret(x0, 51 - sobe, x0 + 5, 57 - sobe, PELE_GOBLIN["media"])
        t.ret(x0, 51 - sobe, x0 + 1, 57 - sobe, PELE_GOBLIN["clara"])
        t.ret(x0 - 1, 58 - sobe, x0 + 6, PE - sobe, C["roxo"])
        t.ret(x0 - 1, 58 - sobe, x0 + 6, 58 - sobe, C["ameixa"])
        t.p(x0 + 7, 59 - sobe, C["roxo"])                                            # bico da bota
    t.elipse(31, 43 + y0, 13.5, 11, ROUPA_REI)                                       # túnica
    t.elipse(33, 46 + y0, 7.5, 6.5, PELE_GOBLIN)                                     # pança
    t.p(34, 47 + y0, PELE_GOBLIN["escura"])
    t.ret(24, 52 + y0, 39, 53 + y0, C["ouro"])                                       # cinto
    t.ret(30, 51 + y0, 33, 54 + y0, C["amarelo"])
    t.ret(31, 52 + y0, 32, 53 + y0, C["laranja"])
    for x in range(19, 45):                                                          # gola de arminho
        t.p(x, 31 + y0, C["branco"])
        t.p(x, 32 + y0, C["contorno"] if x % 4 == 1 else C["gelo"])
    _cabeca_rei(t, 34, 23 + y0)
    _cetro(t, fx, pose, y0)


def _cabeca_rei(t: TelaG, hx: int, hy: int) -> None:
    t.poligono([(hx - 8, hy - 2), (hx - 24, hy - 9), (hx - 20, hy - 3), (hx - 8, hy + 4)], PELE_GOBLIN["clara"])
    t.linha(hx - 9, hy, hx - 20, hy - 5, C["salmao"])                                # orelha de lá
    t.poligono([(hx + 8, hy - 2), (hx + 22, hy - 10), (hx + 19, hy - 4), (hx + 8, hy + 4)], PELE_GOBLIN["media"])
    t.linha(hx + 9, hy, hx + 19, hy - 6, PELE_GOBLIN["escura"])
    t.elipse(hx, hy, 10.5, 8.5, PELE_GOBLIN)
    for ox in (hx - 5, hx + 2):                                                      # olhos
        t.ret(ox, hy - 1, ox + 2, hy + 1, C["amarelo"])
        t.ret(ox + 2, hy, ox + 2, hy + 1, C["contorno"])
    t.linha(hx - 6, hy - 4, hx - 3, hy - 2, PELE_GOBLIN["escura"])                 # sobrancelhas bravas
    t.linha(hx + 1, hy - 2, hx + 5, hy - 4, PELE_GOBLIN["escura"])
    t.elipse(hx + 2, hy + 3, 2.6, 2, PELE_GOBLIN)                                    # narigão
    t.ret(hx - 5, hy + 5, hx + 6, hy + 6, C["roxo"])                                 # sorriso
    t.p(hx - 6, hy + 4, C["roxo"])
    t.p(hx + 7, hy + 4, C["roxo"])
    for x in (hx - 4, hx - 1, hx + 4):
        t.p(x, hy + 5, C["branco"])
    _coroa(t, hx, hy - 8)


def _coroa(t: TelaG, cx: int, base: int) -> None:
    for px in (cx - 8, cx - 3, cx + 2, cx + 7):
        t.poligono([(px - 0.5, base - 3), (px + 1, base - 9), (px + 2.5, base - 3)], C["ouro"])
        t.p(px + 1, base - 8, C["amarelo"])
    t.ret(cx - 9, base - 3, cx + 9, base, C["ouro"])
    t.ret(cx - 9, base - 3, cx + 9, base - 3, C["amarelo"])
    t.ret(cx - 9, base, cx + 9, base, C["laranja"])
    for gx, cor in ((cx - 6, C["coral"]), (cx, C["ciano"]), (cx + 5, C["coral"])):
        t.ret(gx, base - 2, gx + 1, base - 1, cor)


def _cetro(t: TelaG, fx: TelaG, pose: PoseChefe, y0: int) -> None:
    chave = "carga" if pose.carga else {0: "normal", 1: "preparo", 2: "golpe"}[pose.golpe]
    (mx, my), ang, comp = CETRO[chave]
    braco = 1 if pose.passo > 0 else (-1 if pose.passo < 0 else 0)
    my += y0 - (braco if chave == "normal" else 0)
    topo = polar((mx, my), ang, comp)
    cabo = polar((mx, my), ang, -6)
    t.traco(41, 36 + y0, mx, my, 5, PELE_GOBLIN["media"])                          # braço da frente
    t.traco(cabo[0], cabo[1], topo[0], topo[1], 2, C["laranja"])
    t.disco(topo[0], topo[1], 3.6, C["ouro"])
    t.disco(topo[0], topo[1], 2.2, C["coral"])
    t.p(topo[0] - 1, topo[1] - 1, C["salmao"])
    t.elipse(mx, my, 2.8, 2.8, PELE_GOBLIN)                                          # punho
    if chave == "golpe":                                                             # impacto em cone
        faiscas(fx, [(int(topo[0]) - 1, int(topo[1]) - 6), (int(topo[0]) - 3, int(topo[1]) + 7)], C["amarelo"])
        for i in range(3):
            fx.anel(topo[0] - 8, topo[1], 9 + i * 3, C["creme"], -40, 40)
    if chave == "carga":
        fx.disco(topo[0], topo[1], 6, C["amarelo"], 90 + 60 * pose.carga)
        fx.disco(topo[0], topo[1], 2.5, C["branco"])
        faiscas(fx, [(int(topo[0]) + 6, int(topo[1]) - 4 + pose.carga * 2), (int(topo[0]) - 7, int(topo[1]) + 3)],
                C["amarelo"])


# ---------------------------------------------------------------- Matriarca do Lodo
FORMA_LODO = {  # (rx, ry, desvio x)
    "parado": (26, 18, 0), "respira": (27, 17, 0), "passo+": (24, 20, 2), "passo-": (28, 16, -1),
    "preparo": (21, 24, 0), "golpe": (30, 13, 2), "carga1": (25, 20, 0), "carga2": (27, 21, 0),
}


def _forma_lodo(pose: PoseChefe) -> tuple[float, float, int]:
    if pose.carga:
        return FORMA_LODO[f"carga{pose.carga}"]
    if pose.golpe:
        return FORMA_LODO["preparo" if pose.golpe == 1 else "golpe"]
    if pose.passo:
        return FORMA_LODO["passo+" if pose.passo > 0 else "passo-"]
    return FORMA_LODO["respira" if pose.dy else "parado"]


def matriarca_lodo(t: TelaG, fx: TelaG, pose: PoseChefe) -> None:
    """Montanha de gelatina translúcida com uma coroa afundando no topo e o que ela engoliu à mostra."""
    rx, ry, desvio = _forma_lodo(pose)
    cx, cy = 32 + desvio, PE + 0.5 - ry
    t.elipse(cx, PE - 0.5, rx + 3, 2.5, SLIME, luz=False, alfa=170)                # poça
    t.elipse(cx, cy, rx, ry, SLIME, alfa=205, ate_y=PE)                              # corpo translúcido
    dentro = TelaG()
    _engolidos(dentro, cx, cy, ry)
    embutir(t, dentro, 0.62)
    for a in range(198, 250, 6):                                                     # brilho molhado
        t.p(*_na_borda(cx, cy, rx * 0.84, ry * 0.84, a), C["menta"])
    t.p(*_na_borda(cx, cy, rx * 0.7, ry * 0.7, 220), C["branco"])
    _rosto_lodo(t, cx, cy, ry, pose)
    _coroa_afundando(t, cx - 4, cy - ry + 3)
    _gotas_lodo(t, fx, cx, cy, rx, ry, pose)


def _na_borda(cx, cy, rx, ry, angulo) -> tuple[float, float]:
    a = math.radians(angulo)
    return cx + math.cos(a) * rx, cy + math.sin(a) * ry


def _engolidos(d: TelaG, cx: float, cy: float, ry: float) -> None:
    base = cy + ry * 0.35
    d.elipse(cx - 11, base, 3.4, 3, OSSO)                                            # crânio
    d.ret(cx - 13, base - 1, cx - 12, base, C["contorno"])
    d.ret(cx - 10, base - 1, cx - 9, base, C["contorno"])
    d.traco(cx + 1, base + 7, cx + 9, base - 3, 1.5, C["aco_cl"])                   # espada engolida
    d.traco(cx - 1, base + 4, cx + 4, base + 8, 1.5, C["ouro"])
    for x, y in ((cx - 4, base + 6), (cx - 2, base + 7), (cx + 12, base + 4)):      # moedas
        d.ret(x, y, x + 1, y, C["amarelo"])
    for bx, by, r in ((cx - 4, cy - ry * 0.3, 1.6), (cx + 13, base - 6, 1.2), (cx - 16, base - 7, 1.0)):
        d.anel(bx, by, r, C["menta"])


def _rosto_lodo(t: TelaG, cx: float, cy: float, ry: float, pose: PoseChefe) -> None:
    oy = cy - ry * 0.25
    for ox in (cx + 6, cx + 15):                                                     # olhos grandes
        t.elipse(ox, oy, 3.4, 3.8, {"escura": C["gelo"], "media": C["branco"], "clara": C["branco"],
                                    "brilho": C["branco"]})
        t.ret(ox + 1, oy - 1, ox + 2, oy + 2, C["contorno"])
    boca_y = oy + 6
    if pose.golpe == 1 or pose.carga:
        t.elipse(cx + 11, boca_y + 1, 5, 2.5 + pose.carga, {"escura": C["roxo"], "media": C["roxo"],
                                                             "clara": C["teal"], "brilho": C["teal"]})
        t.ret(cx + 8, boca_y - 1, cx + 9, boca_y - 1, C["branco"])
    else:
        for i, x in enumerate(range(int(cx + 4), int(cx + 19))):
            t.p(x, boca_y + (1 if i % 5 in (2, 3) else 0), C["teal"])
    t.ret(cx + 14, boca_y + 1, cx + 14, boca_y + 3, C["lima"])                     # baba venenosa


def _coroa_afundando(t: TelaG, cx: float, base: float) -> None:
    pts = [(cx - 7, base), (cx - 7, base - 4), (cx - 4, base - 2), (cx - 1, base - 7), (cx + 2, base - 2),
           (cx + 5, base - 5), (cx + 6, base + 1)]
    t.poligono(pts, C["ouro"])
    t.linha(cx - 7, base - 4, cx - 4, base - 2, C["amarelo"])
    t.ret(cx - 1, base - 3, cx, base - 2, C["coral"])


def _gotas_lodo(t: TelaG, fx: TelaG, cx, cy, rx, ry, pose: PoseChefe) -> None:
    if pose.golpe == 2:                                                              # respingo do baque
        for gx, gy, r in ((cx - rx - 3, PE - 8, 2), (cx + rx + 1, PE - 9, 2), (cx - rx + 4, PE - 15, 1.5),
                          (cx + rx - 5, PE - 16, 1.5)):
            fx.disco(gx, gy, r, C["ciano"])
            fx.p(gx - 1, gy - 1, C["menta"])
    if pose.carga:                                                                   # bolhas tóxicas subindo
        for i, (bx, by) in enumerate(((cx - 8, cy - ry - 4), (cx + 3, cy - ry - 8), (cx + 12, cy - ry - 3))):
            sobe = 2 * pose.carga * (1 + i % 2)
            fx.anel(bx, by - sobe, 1.6 + (i == 1), C["lima"])
            fx.p(bx - 1, by - sobe - 1, C["menta"])


# ---------------------------------------------------------------- Escorpião-Imperador
CAUDA_ESC = {  # ângulos dos 6 segmentos (graus, y para baixo): arco alto por cima do corpo
    "normal": [-112, -96, -76, -50, -20, 16], "preparo": [-118, -104, -88, -68, -46, -20],
    "golpe": [-90, -60, -25, 0, 10, 0], "carga": [-122, -100, -68, -30, 10, 48],
}
COMP_CAUDA = [8, 8, 7.5, 7, 6.5, 6]
RAIO_CAUDA = [5.0, 4.7, 4.4, 4.1, 3.8, 3.4]
PINCA_ESCURA = {"escura": C["roxo"], "media": C["roxo"], "clara": C["vinho"], "brilho": C["magenta"]}


def escorpiao_imperador(t: TelaG, fx: TelaG, pose: PoseChefe) -> None:
    """Escorpião de carapaça púrpura e ouro, coroa na cabeça, pinças enormes e ferrão gigante."""
    baixa = pose.dy + pose.carga * 2
    abre = 0 if pose.carga else {0: 1, 1: 4, 2: 0}[pose.golpe]
    avanca = 2 if pose.golpe == 2 else 0
    _pinca(t, (38, 46 + baixa), (45 + avanca, 40 + baixa), abre, PINCA_ESCURA)      # pinça de lá
    _patas_escorpiao(t, pose, baixa)
    _cauda_escorpiao(t, fx, pose, baixa)
    t.elipse(25, 50 + baixa, 15, 7.5, IMPERIAL)                                      # tórax segmentado
    for x in (16, 22, 28, 34):
        t.linha(x, 44 + baixa, x - 1, 55 + baixa, IMPERIAL["escura"])
        t.ret(x - 1, 43 + baixa, x, 43 + baixa, C["ouro"])
    t.elipse(39, 50 + baixa, 7, 6, IMPERIAL)                                         # cabeça
    for px in (35, 38, 41):                                                          # coroa
        t.poligono([(px - 0.5, 45 + baixa), (px + 1, 39 + baixa), (px + 2.5, 45 + baixa)], C["ouro"])
        t.p(px + 1, 40 + baixa, C["amarelo"])
    t.ret(35, 44 + baixa, 43, 45 + baixa, C["ouro"])
    t.ret(38, 44 + baixa, 39, 44 + baixa, C["coral"])
    for ox in (41, 44):
        t.ret(ox, 48 + baixa, ox + 1, 49 + baixa, C["amarelo"])
    _pinca(t, (40, 53 + baixa), (46 + avanca, 51 + baixa), abre, IMPERIAL)          # pinça de cá
    if pose.carga:                                                                   # areia levantando
        for i in range(5 + pose.carga * 2):
            x = 6 + i * 7 + (pose.carga * 3) % 5
            fx.p(x, PE - (i * 3) % 5 - pose.carga, C["creme"])
            fx.p(x + 1, PE - (i * 3) % 5 - pose.carga, C["ouro"])


def _patas_escorpiao(t: TelaG, pose: PoseChefe, baixa: int) -> None:
    for desloc, cor in (((3, -2), IMPERIAL["escura"]), ((0, 0), IMPERIAL["media"])):
        for i, x in enumerate((13, 20, 27, 34)):
            sobe = pose.sobe_esq if i % 2 == 0 else pose.sobe_dir
            raiz = (x + desloc[0], 53 + baixa + desloc[1])
            joelho = (x - 3 + desloc[0], 50 + baixa + desloc[1] - sobe)
            pe = (x - 6 + desloc[0], PE - sobe)
            t.traco(raiz[0], raiz[1], joelho[0], joelho[1], 2.5, cor)
            t.traco(joelho[0], joelho[1], pe[0], pe[1], 2, cor)
            t.p(pe[0], pe[1], C["ouro"])


def _cauda_escorpiao(t: TelaG, fx: TelaG, pose: PoseChefe, baixa: int) -> None:
    chave = "carga" if pose.carga else {0: "normal", 1: "preparo", 2: "golpe"}[pose.golpe]
    angulos = list(CAUDA_ESC[chave])
    if pose.passo:
        angulos = [a + 4 * pose.passo * (i / 5) for i, a in enumerate(angulos)]
    ponto = (11, 47 + baixa)
    pontos = []
    for ang, comp in zip(angulos, COMP_CAUDA):
        ponto = polar(ponto, ang, comp)
        pontos.append(ponto)
    t.elipse(11, 47 + baixa, 5.4, 5.4, IMPERIAL)
    for (x, y), r in zip(pontos, RAIO_CAUDA):
        t.elipse(x, y, r, r, IMPERIAL)
        t.p(x - 1, y - r + 1, C["ouro"])
        t.p(x, y - r + 1, C["ouro"])
    ferrao = pontos[-1]
    ang = angulos[-1] + 40
    ponta = polar(ferrao, ang, 12)
    lado = polar(ferrao, ang - 90, 4)
    lado2 = polar(ferrao, ang + 90, 4)
    t.poligono([lado, ponta, lado2], C["amarelo"])                                   # ferrão
    t.poligono([lado, ponta, (ferrao[0], ferrao[1])], C["ouro"])
    t.p(ponta[0], ponta[1], C["branco"])
    if pose.golpe == 2 or pose.carga:                                                # gota de veneno
        fx.disco(ponta[0] + 1, ponta[1] + 3, 1.3, C["lima"])
        fx.p(ponta[0] + 1, ponta[1] + 5, C["verde_cl"])


def _pinca(t: TelaG, ombro, pulso, abre: int, rampa: dict) -> None:
    """Braço grosso + palma + dois dedos curvos; `abre` afasta os dedos (preparo do golpe)."""
    t.traco(ombro[0], ombro[1], pulso[0], pulso[1], 4, rampa["media"])
    px, py = pulso
    t.elipse(px + 3, py, 5, 4, rampa)                                                # palma
    t.traco(px + 5, py - 2, px + 10, py - 4 - abre, 3.5, rampa["clara"])            # dedo de cima
    t.traco(px + 10, py - 4 - abre, px + 14, py - 1 - abre * 0.4, 2, rampa["clara"])
    t.traco(px + 6, py + 2, px + 10, py + 3 + abre * 0.5, 2.5, rampa["media"])      # dedo de baixo
    t.traco(px + 10, py + 3 + abre * 0.5, px + 12, py + 1 + abre * 0.2, 1.5, rampa["media"])
    t.p(px + 14, py - 1 - abre * 0.4, C["ouro"])
    t.p(px + 1, py - 2, rampa["brilho"])


# ---------------------------------------------------------------- Yeti Ancião
def yeti_anciao(t: TelaG, fx: TelaG, pose: PoseChefe) -> None:
    """Yeti curvado de pelo cinza-gelo, chifres de carneiro e barba de pingentes de gelo."""
    y0 = pose.dy
    braco_tras = (14, 12) if pose.carga else (12, 54 + y0 + (1 if pose.passo > 0 else 0))
    _braco_yeti(t, (19, 34 + y0), braco_tras, escuro=True)
    for x0, sobe in ((19, pose.sobe_esq), (34, pose.sobe_dir)):                      # pernas
        t.ret(x0, 50 - sobe, x0 + 8, 57 - sobe, PELO_ANCIAO["media"])
        t.ret(x0, 50 - sobe, x0 + 2, 57 - sobe, PELO_ANCIAO["clara"])
        t.ret(x0 - 1, 58 - sobe, x0 + 9, PE - sobe, ROSTO_YETI["media"])
        t.ret(x0 - 1, 58 - sobe, x0 + 9, 58 - sobe, ROSTO_YETI["clara"])
    t.elipse(29, 40 + y0, 17, 15, PELO_ANCIAO)                                       # corpo curvado
    t.elipse(33, 45 + y0, 8.5, 7.5, {"escura": C["gelo"], "media": C["gelo"], "clara": C["branco"],
                                     "brilho": C["branco"]})
    for x in range(14, 45, 3):                                                       # franja do pelo
        t.ret(x, 53 + y0, x + 1, 54 + y0, PELO_ANCIAO["media"])
    frente = {0: (54, 53 - (1 if pose.passo < 0 else 0) + y0), 1: (52, 7), 2: (56, 55)}[pose.golpe]
    erguido = pose.golpe == 1 or pose.carga
    if pose.carga:
        frente = (55, 9)
    if not erguido:                                                                  # braço caído fica atrás da barba
        _braco_yeti(t, (47, 35 + y0), frente, escuro=False)
    _cabeca_yeti(t, fx, 38, 21 + y0, pose)
    if erguido:
        _braco_yeti(t, (47, 35 + y0), frente, escuro=False)
    if pose.golpe == 2:
        _estilhacos(fx)


def _braco_yeti(t: TelaG, ombro, punho, escuro: bool) -> None:
    rampa = PELO_ANCIAO if not escuro else {"escura": C["aco"], "media": C["aco"], "clara": C["aco_cl"],
                                            "brilho": C["gelo"]}
    t.traco(ombro[0], ombro[1], punho[0], punho[1], 9, rampa["escura"])              # braço peludo
    t.traco(ombro[0] - 1, ombro[1] - 1, punho[0] - 1, punho[1] - 1, 6, rampa["media"])
    t.traco(ombro[0] - 2, ombro[1] - 1, punho[0] - 2, punho[1] - 2, 2, rampa["clara"])
    t.elipse(punho[0], punho[1], 5, 4.5, ROSTO_YETI)                                 # punho azul
    for dx in (-2, 1, 4):                                                            # nós de gelo
        t.p(punho[0] + dx, punho[1] - 4, C["branco"])
        t.p(punho[0] + dx, punho[1] - 5, C["ciano"])


def _cabeca_yeti(t: TelaG, fx: TelaG, hx: int, hy: int, pose: PoseChefe) -> None:
    _chifre(t, hx + 7, hy - 7, escuro=True)
    t.elipse(hx, hy, 10, 9, PELO_ANCIAO)
    t.elipse(hx + 3, hy + 1, 6.5, 5.5, ROSTO_YETI)
    t.ret(hx - 3, hy - 5, hx + 9, hy - 3, PELO_ANCIAO["clara"])                     # sobrancelha peluda
    t.ret(hx - 3, hy - 3, hx + 9, hy - 3, PELO_ANCIAO["media"])
    for ox in (hx + 1, hx + 6):                                                      # olhos de gelo
        t.ret(ox, hy - 1, ox + 1, hy - 1, C["ciano"])
        t.p(ox + 1, hy - 1, C["branco"])
    boca = 2 if (pose.carga or pose.golpe == 2) else 0
    t.ret(hx + 1, hy + 3, hx + 7, hy + 3 + boca, C["anil"])
    t.p(hx + 1, hy + 3, C["branco"])
    t.p(hx + 7, hy + 3, C["branco"])
    for x, comp in ((hx - 3, 8), (hx, 12), (hx + 3, 9), (hx + 6, 13), (hx + 9, 8)):  # barba de gelo
        t.poligono([(x - 1.5, hy + 5), (x + 2.5, hy + 5), (x + 0.5, hy + 5 + comp)], C["azul_cl"])
        t.linha(x + 1, hy + 5, x + 1, hy + 4 + comp * 0.7, C["anil"])               # sombra do pingente
        t.linha(x, hy + 5, x + 0.5, hy + 4 + comp * 0.6, C["ciano"])
        t.p(x, hy + 6, C["branco"])
        t.p(x + 0.5, hy + 4 + comp, C["branco"])
    _chifre(t, hx - 7, hy - 6, escuro=False)
    if pose.carga:                                                                   # bafo gelado
        for i in range(3 + pose.carga):
            fx.p(hx + 11 + i * 2, hy + 4 - (i % 2) * 2, C["branco"])
            fx.p(hx + 12 + i * 2, hy + 5 + (i % 2), C["gelo"])


def _chifre(t: TelaG, cx: float, cy: float, escuro: bool) -> None:
    """Chifre de carneiro em espiral: discos encolhendo ao redor de um centro."""
    rampa = CHIFRE if not escuro else {"escura": C["roxo"], "media": C["cinza_esc"], "clara": C["cinza"],
                                       "brilho": C["cinza"]}
    for i in range(12):
        ang = -60 - i * 28
        r = 5.5 - i * 0.28
        x, y = polar((cx, cy), ang, r)
        t.elipse(x, y, 2.6 - i * 0.08, 2.6 - i * 0.08, rampa)
    for i in range(0, 12, 3):                                                        # sulcos
        x, y = polar((cx, cy), -60 - i * 28, 5.5 - i * 0.28)
        t.p(x, y, rampa["escura"])


def _estilhacos(fx: TelaG) -> None:
    for x, alto in ((44, 6), (49, 10), (54, 8), (59, 12), (62, 6)):
        fx.poligono([(x - 2, PE + 1), (x + 2, PE + 1), (x + 0.5, PE - alto)], C["ciano"])
        fx.linha(x, PE, x + 0.5, PE - alto + 2, C["branco"])
    faiscas(fx, [(47, 45), (60, 47)], C["gelo"])


# ---------------------------------------------------------------- Dragão Ancestral
ASA_FORMA = [(0, 0), (-8, -16), (-25, -27), (-23, -17), (-19, -15), (-17, -9), (-12, -8), (-9, -2), (-3, 1)]
OSSOS_ASA = [((0, 0), (-8, -16)), ((-8, -16), (-25, -27)), ((-8, -16), (-23, -17)), ((-8, -16), (-17, -9)),
             ((-8, -16), (-9, -2))]
ABERTURA_ASA = {"normal": 0, "baixa": 8, "alta": -10, "carga": -18, "golpe": 12}
CABECA_DRAGAO = {"normal": (46, 20), "preparo": (42, 14), "golpe": (43, 27), "carga": (45, 12)}
CORPO_DRAGAO = (25, 45, 13.5, 9.5)
ESCAMA_LA = {"escura": C["roxo"], "media": C["vinho"], "clara": C["vinho"], "brilho": C["coral"]}


def dragao_ancestral(t: TelaG, fx: TelaG, pose: PoseChefe) -> None:
    """Dragão vermelho de asas roxas, chifres de marfim e espinhos dourados; cospe fogo em cone."""
    y0 = pose.dy
    abertura = _abertura_asa(pose)
    _asa(t, (31, 33 + y0), abertura + 28, 0.8, escura=True)                          # asa de lá
    _cauda_dragao(t, y0, pose)
    _perna_dragao(t, (23, 48 + y0), pose.sobe_dir, ESCAMA_LA)                        # patas de lá
    _perna_dragao(t, (39, 48 + y0), pose.sobe_esq, ESCAMA_LA)
    _asa(t, (24, 35 + y0), abertura, 1.0, escura=False)                              # asa de cá
    _corpo_dragao(t, y0)
    _perna_dragao(t, (17, 50 + y0), pose.sobe_esq, ESCAMA)
    _perna_dragao(t, (34, 50 + y0), pose.sobe_dir, ESCAMA)
    chave = "carga" if pose.carga else {0: "normal", 1: "preparo", 2: "golpe"}[pose.golpe]
    hx, hy = CABECA_DRAGAO[chave]
    hy += y0 if chave == "normal" else 0
    base = (34, 41 + y0)
    for i, r in enumerate((6, 5.6, 5.2, 4.8, 4.5)):                                  # pescoço grosso
        k = (i + 1) / 6
        t.elipse(base[0] + (hx - 2 - base[0]) * k, base[1] + (hy + 3 - base[1]) * k, r, r, ESCAMA)
        t.p(base[0] + (hx - 2 - base[0]) * k - 2, base[1] + (hy + 3 - base[1]) * k - r + 1, C["ouro"])
    _cabeca_dragao(t, fx, hx, hy, pose, chave)


def _corpo_dragao(t: TelaG, y0: int) -> None:
    cx, cy, rx, ry = CORPO_DRAGAO
    cy += y0
    t.elipse(cx, cy, rx, ry, ESCAMA)
    for y in range(int(cy), int(cy + ry) + 1):                                       # ventre de placas
        for x in range(int(cx - rx), int(cx + rx) + 1):
            nx, ny = (x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry
            if nx * nx + ny * ny <= 0.8 and ny > 0.35 and nx > -0.6:
                t.p(x, y, VENTRE["escura"] if y % 2 else VENTRE["media"])
    for x in range(13, 36, 4):                                                       # espinhos do dorso
        topo = int(cy - ry) + 1 + abs(x - cx) // 4
        t.poligono([(x - 1.5, topo + 1), (x + 0.5, topo - 3), (x + 2, topo + 1)], C["ouro"])
        t.p(x + 0.5, topo - 2, C["amarelo"])


def _abertura_asa(pose: PoseChefe) -> int:
    if pose.carga:
        return ABERTURA_ASA["carga"] - 4 * pose.carga
    if pose.golpe:
        return ABERTURA_ASA["alta" if pose.golpe == 1 else "golpe"]
    if pose.passo:
        return ABERTURA_ASA["alta" if pose.passo > 0 else "baixa"]
    return ABERTURA_ASA["normal"] + 3 * pose.dy


def _asa(t: TelaG, ombro, angulo: float, escala: float, escura: bool) -> None:
    membrana = ASA["media"] if not escura else ASA["escura"]
    osso = ESCAMA["escura"] if escura else ESCAMA["media"]
    t.poligono(girar(ASA_FORMA, ombro, angulo, escala), membrana)
    if not escura:
        t.poligono(girar([(-8, -16), (-25, -27), (-23, -17)], ombro, angulo, escala), ASA["clara"])
    for a, b in OSSOS_ASA:
        (x0, y0), (x1, y1) = girar([a, b], ombro, angulo, escala)
        t.traco(x0, y0, x1, y1, 2 if a == (0, 0) else 1.2, osso)
    garra = girar([(-8, -16)], ombro, angulo, escala)[0]
    t.p(garra[0], garra[1] - 1, C["creme"])


def _cauda_dragao(t: TelaG, y0: int, pose: PoseChefe) -> None:
    balanco = pose.passo
    pontos = [(13, 48 + y0), (8, 52 + y0), (5, 56 + y0 - balanco), (3, 51 + y0 - balanco * 2)]
    for (x, y), r in zip(pontos, (5, 4, 3.2, 2.5)):
        t.elipse(x, y, r, r, ESCAMA)
    px, py = pontos[-1]
    t.poligono([(px - 3, py - 1), (px + 1, py - 7), (px + 3, py - 1), (px, py + 1)], C["ouro"])  # ponta em lança


def _perna_dragao(t: TelaG, quadril, sobe: int, rampa: dict) -> None:
    x, y = quadril
    t.elipse(x, y, 5, 5.5, rampa)                                                    # coxa
    t.ret(x - 1, y + 3, x + 2, PE - 1 - sobe, rampa["media"])
    t.ret(x - 1, y + 3, x - 1, PE - 1 - sobe, rampa["clara"])
    t.ret(x - 2, PE - sobe, x + 4, PE - sobe, rampa["escura"])
    for dx in (0, 2, 4):                                                             # garras
        t.p(x - 1 + dx, PE - sobe, C["creme"])


def _cabeca_dragao(t: TelaG, fx: TelaG, hx: int, hy: int, pose: PoseChefe, chave: str) -> None:
    t.traco(hx - 3, hy - 4, hx - 11, hy - 9, 2.2, C["creme"])                       # chifres
    t.p(hx - 12, hy - 10, C["branco"])
    t.traco(hx - 1, hy - 5, hx - 6, hy - 12, 2, C["gelo"])
    t.elipse(hx, hy, 6.5, 5, ESCAMA)
    aberta = chave in ("golpe", "carga")
    t.poligono([(hx + 2, hy - 3), (hx + 11, hy - 1), (hx + 11, hy + 2), (hx + 2, hy + 3)], ESCAMA["media"])
    t.linha(hx + 3, hy - 3, hx + 10, hy - 1, ESCAMA["clara"])
    if aberta:                                                                       # mandíbula aberta
        t.poligono([(hx + 1, hy + 3), (hx + 10, hy + 6), (hx + 9, hy + 8), (hx, hy + 5)], ESCAMA["escura"])
        t.ret(hx + 3, hy + 3, hx + 9, hy + 4, C["roxo"])
        for x in (hx + 4, hx + 7):
            t.p(x, hy + 3, C["branco"])
    else:
        t.ret(hx + 2, hy + 3, hx + 9, hy + 4, ESCAMA["escura"])
        t.p(hx + 9, hy + 2, C["branco"])
    t.ret(hx + 1, hy - 2, hx + 2, hy - 1, C["amarelo"])                             # olho
    t.p(hx + 2, hy - 2, C["contorno"])
    t.p(hx + 10, hy - 1, C["contorno"])                                              # narina
    boca = (hx + 11, hy + 4)
    if chave == "golpe":
        _sopro(fx, boca)
    elif chave == "carga":
        fx.disco(boca[0] - 1, boca[1], 2 + pose.carga, C["laranja"], 200)
        fx.disco(boca[0] - 1, boca[1], 1.2, C["amarelo"])
        for i in range(2 + pose.carga):
            fx.p(boca[0] - 8 + i * 5, boca[1] - 14 - (i * 7 + pose.carga * 3) % 6, C["laranja"])
    elif chave == "preparo":
        fx.disco(hx - 9, hy + 18, 3.5, C["laranja"], 160)                            # peito acendendo
    elif pose.dy:
        fx.p(boca[0] + 1, boca[1] - 7, C["cinza"])                                   # fumaça
        fx.p(boca[0] + 2, boca[1] - 9, C["cinza"])


def _sopro(fx: TelaG, boca) -> None:
    """Cone de fogo inclinado para o chão à frente: laranja por fora, amarelo, miolo branco."""
    bx, by = boca
    dx, dy = math.cos(math.radians(22)), math.sin(math.radians(22))
    for y in range(LADO):
        for x in range(bx - 1, LADO):
            ao_longo = (x - bx) * dx + (y - by) * dy
            lado = abs(-(x - bx) * dy + (y - by) * dx)
            abre = ao_longo * 0.5 + 1
            if ao_longo < 0 or ao_longo > 22 or lado > abre:
                continue
            frac = lado / abre
            if (x * 7 + y * 3) % 11 == 0 and frac > 0.6:
                continue                                                             # borda irregular
            cor = C["branco"] if frac < 0.25 else (C["amarelo"] if frac < 0.6 else C["laranja"])
            fx.p(x, y, cor)


# ---------------------------------------------------------------- Mercador (retrato 64×64)
def mercador(t: TelaG, fx: TelaG) -> None:
    """Mercador encapuzado (estilo RE4): mochila abarrotada, lenço no rosto e olhos brilhando."""
    _mochila_mercador(t, fx)
    t.poligono([(16, 46), (54, 44), (63, 64), (6, 64)], CAPA_MERCADOR["media"])      # ombros/capa
    t.poligono([(16, 46), (26, 45), (20, 64), (6, 64)], CAPA_MERCADOR["clara"])
    t.poligono([(48, 45), (54, 44), (63, 64), (56, 64)], CAPA_MERCADOR["escura"])
    t.traco(21, 46, 27, 63, 3, COURO["media"])                                       # alça da mochila
    t.traco(30, 50, 50, 63, 2.5, COURO["escura"])                                    # bandoleira
    for i, cor in enumerate((C["coral"], C["verde"], C["azul_cl"])):                  # frascos
        x, y = 34 + i * 5, 52 + i * 3
        t.ret(x, y - 3, x + 1, y, cor)
        t.p(x, y - 4, C["creme"])
    t.elipse(36, 29, 15, 17, CAPA_MERCADOR)                                          # capuz
    t.poligono([(25, 18), (17, 11), (29, 14)], CAPA_MERCADOR["media"])               # bico do capuz
    t.elipse(40, 31, 8.5, 10, {"escura": C["contorno"], "media": C["roxo"], "clara": C["roxo"],
                               "brilho": C["roxo"]}, luz=False)                       # rosto na sombra
    _lenco(t)
    for ox in (36, 43):                                                              # olhos
        t.ret(ox, 28, ox + 2, 28, C["amarelo"])
        t.p(ox + 1, 28, C["branco"])
        fx.disco(ox + 1.5, 28.5, 2.6, C["ouro"], 90)
    t.anel(36, 29, 15.5, CAPA_MERCADOR["brilho"], 200, 250)                          # luz na borda do capuz


def _mochila_mercador(t: TelaG, fx: TelaG) -> None:
    t.disco(5, 15, 4, C["cinza_esc"])                                                # frigideira pendurada
    t.disco(5, 15, 2.5, C["cinza"])
    t.traco(8, 17, 12, 21, 1.5, COURO["escura"])
    t.traco(11, 2, 11, 22, 2, C["aco_cl"])                                           # espada espetada
    t.p(11, 2, C["branco"])
    t.ret(8, 17, 14, 18, C["ouro"])
    t.ret(15, 9, 19, 22, C["creme"])                                                 # pergaminho
    t.ret(15, 9, 19, 10, C["branco"])
    t.ret(15, 14, 19, 14, C["coral"])
    t.ret(21, 12, 24, 22, C["verde"])                                                # garrafa
    t.ret(22, 9, 23, 11, C["laranja"])
    t.p(21, 13, C["lima"])
    t.elipse(15, 39, 13, 16, COURO)                                                  # mochila de couro
    t.elipse(15, 23, 13.5, 4, ASA)                                                   # cobertor enrolado
    for x in (6, 12, 18, 24):
        t.linha(x, 20, x - 1, 26, C["roxo"])
    for x in (8, 20):                                                                # tiras com fivela
        t.ret(x, 27, x + 1, 53, COURO["escura"])
        t.ret(x - 1, 33, x + 2, 34, C["amarelo"])
    t.ret(5, 38, 15, 46, COURO["clara"])                                             # bolso
    t.ret(5, 38, 15, 39, COURO["brilho"])
    t.ret(9, 40, 11, 41, C["amarelo"])
    t.ret(1, 44, 4, 50, C["amarelo"])                                                # lampião
    t.ret(1, 43, 4, 43, C["cinza_esc"])
    t.ret(1, 51, 4, 51, C["cinza_esc"])
    t.p(2, 46, C["branco"])
    fx.disco(2.5, 47, 4.5, C["amarelo"], 70)


def _lenco(t: TelaG) -> None:
    pts = [(30, 33), (49, 31), (51, 40), (45, 46), (31, 45)]
    t.poligono(pts, LENCO["media"])
    t.poligono([(30, 33), (49, 31), (49, 33), (31, 35)], LENCO["clara"])
    for y in (38, 42):
        t.linha(33, y, 47, y - 2, LENCO["escura"])
    t.poligono([(30, 40), (25, 52), (29, 53), (33, 43)], LENCO["media"])            # ponta do nó
    t.linha(30, 41, 27, 51, LENCO["escura"])


# ---------------------------------------------------------------- geração
CHEFES = {  # sprite → (desenho, cor da aura do ataque telegrafado)
    "rei_goblin": (rei_goblin, C["amarelo"]),
    "matriarca_lodo": (matriarca_lodo, C["lima"]),
    "escorpiao_imperador": (escorpiao_imperador, C["magenta"]),
    "yeti_anciao": (yeti_anciao, C["ciano"]),
    "dragao_ancestral": (dragao_ancestral, C["laranja"]),
}


def sobrepor(img: Image.Image, efeitos: Image.Image) -> Image.Image:
    """Cola a camada de efeitos (sem contorno). Brilho translúcido sobre o corpo vira a cor
    da paleta mais próxima da mistura; sobre o fundo continua translúcido."""
    saida = img.copy()
    ps, pe = saida.load(), efeitos.load()
    for y in range(img.height):
        for x in range(img.width):
            r, g, b, a = pe[x, y]
            if not a:
                continue
            fr, fg, fb, fa = ps[x, y]
            if a == 255 or not fa:
                ps[x, y] = (r, g, b, max(a, fa))
                continue
            k = a / 255
            mix = (int(r * k + fr * (1 - k)), int(g * k + fg * (1 - k)), int(b * k + fb * (1 - k)))
            ps[x, y] = cor_mais_proxima(mix, PALETA) + (fa,)
    return saida


def quadro(desenho, pose: PoseChefe, cor_aura) -> Image.Image:
    t, fx = TelaG(), TelaG()
    desenho(t, fx, pose)
    img = contornar(t.img)
    if pose.carga:
        img = aura(img, cor_aura, pose.carga)
    return sobrepor(img, fx.img)


def gerar_chefe(nome: str) -> Image.Image:
    desenho, cor = CHEFES[nome]
    sheet = Image.new("RGBA", (LADO * len(POSES), LADO))
    for i, pose in enumerate(POSES):
        sheet.alpha_composite(quadro(desenho, pose, cor), (i * LADO, 0))
    return sheet


def gerar_mercador() -> Image.Image:
    t, fx = TelaG(), TelaG()
    mercador(t, fx)
    return sobrepor(contornar(t.img), fx.img)


def verificar_folha(img: Image.Image, lado: int, quadros: int, nome: str) -> None:
    """Confere o formato do contrato: tamanho, quadros não vazios, pés embaixo, animação que muda."""
    assert img.size == (lado * quadros, lado), f"{nome}: tamanho {img.size}"
    vistos = set()
    for i in range(quadros):
        q = img.crop((i * lado, 0, (i + 1) * lado, lado))
        caixa = q.getbbox()
        assert caixa, f"{nome}: quadro {i} vazio"
        assert caixa[3] >= lado - 6, f"{nome}: quadro {i} com os pés em {caixa[3]} (longe da base)"
        vistos.add(q.tobytes())
    assert len(vistos) >= quadros - 3, f"{nome}: quadros repetidos demais ({len(vistos)} distintos)"
    cores_ok = set(PALETA) | {CONTORNO}
    fora = {px[:3] for px in img.getdata() if px[3] and px[:3] not in cores_ok}
    assert not fora, f"{nome}: cores fora da paleta {sorted(fora)[:5]}"


def prancha(folhas: dict, retrato: Image.Image) -> Image.Image:
    """Uma linha por chefe + linha de escala (losango 2×2 tiles com um herói de 32 px ao lado) e o Mercador."""
    largura = LADO * len(POSES)
    junta = Image.new("RGBA", (largura, LADO * (len(folhas) + 1)))
    for i, sheet in enumerate(folhas.values()):
        junta.alpha_composite(sheet, (0, i * LADO))
    y = LADO * len(folhas)
    heroi = gerar_personagem("guerreiro").crop((0, 0, 32, 32))
    for i, sheet in enumerate(folhas.values()):
        if i * 96 + 96 > largura - LADO:
            break
        celula = Image.new("RGBA", (96, LADO))
        _losango(celula, 32, PE - 15)
        celula.alpha_composite(sheet.crop((0, 0, LADO, LADO)), (0, 0))
        celula.alpha_composite(heroi, (62, LADO - 33))
        junta.alpha_composite(celula, (i * 96, y))
    junta.alpha_composite(retrato, (largura - LADO, y))
    return junta


def _losango(img: Image.Image, cx: int, cy: int) -> None:
    """Contorno do losango isométrico 2×2 (64×32) onde o chefe pisa, só na prancha de revisão."""
    px = img.load()
    for x in range(-32, 32):
        meia = 16 - abs(x + 0.5) / 2
        for y in (int(cy - meia), int(cy + meia)):
            if 0 <= cx + x < img.width and 0 <= y < img.height:
                px[cx + x, y] = (90, 200, 120, 255)


def main() -> None:
    os.makedirs(DESTINO, exist_ok=True)
    os.makedirs(DESTINO_UI, exist_ok=True)
    folhas = {}
    for nome in CHEFES:
        sheet = gerar_chefe(nome)
        verificar_folha(sheet, LADO, len(POSES), nome)
        sheet.save(os.path.join(DESTINO, f"{nome}.png"))
        folhas[nome] = sheet
    retrato = gerar_mercador()
    verificar_folha(retrato, LADO, 1, "mercador")
    retrato.save(os.path.join(DESTINO_UI, "mercador.png"))
    for nome in NOVOS_PERSONAGENS:                                                   # inimigos 32×32 da v2
        verificar_folha(gerar_personagem(nome), 32, 8, nome)
    ampliar(prancha(folhas, retrato), 4).save(os.path.join(AQUI, "prancha_v2_chefes.png"))
    print(f"ok: {len(folhas)} chefes em {DESTINO} + ui/mercador.png")


if __name__ == "__main__":
    main()
