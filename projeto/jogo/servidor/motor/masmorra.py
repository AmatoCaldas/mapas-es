"""Gerador procedural dos andares da Masmorra (função pura, determinística pela semente).

Cada andar é uma grade 16×16 de terrenos (7 Piso, 8 Parede, 9 Escada, 10 Extração) com salas de
tamanhos variados ligadas por corredores. O último andar da região é uma arena 14×14 aberta com o
chefe. O módulo não toca no banco: a onda 2 grava o `Andar` (andar/andar_tile) e cria jogadores,
inimigos, baús e chefe a partir dele.

Visualização em texto:  python -m motor.masmorra <regiao> <andar> <semente> [jogadores]
"""
from __future__ import annotations

import random
import sys
from collections import deque
from dataclasses import dataclass
from typing import Iterable, Optional

from .grade import VIZINHOS, Posicao

TAMANHO = 16
PISO, PAREDE, ESCADA, EXTRACAO = 7, 8, 9, 10
TRANSITAVEIS = frozenset({PISO, ESCADA, EXTRACAO})

ANDARES_POR_REGIAO = {1: 3, 2: 4, 3: 4, 4: 5}
NOME_REGIAO = {1: "Floresta", 2: "Pântano", 3: "Deserto", 4: "Tundra"}
CHEFE_POR_REGIAO = {1: 16, 2: 17, 3: 18, 4: 19}
MAX_JOGADORES = 8

# elenco por região (seção 5 do contrato): (tipo_inimigo, peso, andar mínimo). Os mais perigosos
# só aparecem a partir do 2º/3º andar e ficam mais frequentes quanto mais fundo.
ELENCO: dict[int, tuple[tuple[int, int, int], ...]] = {
    1: ((1, 5, 1), (2, 4, 1), (12, 2, 1), (9, 2, 2), (11, 2, 2)),
    2: ((4, 4, 1), (3, 4, 1), (12, 2, 1), (14, 3, 2), (10, 2, 2)),
    3: ((11, 4, 1), (10, 3, 1), (6, 3, 2), (5, 3, 2)),
    4: ((2, 4, 1), (3, 3, 1), (13, 3, 2), (7, 2, 3)),
}

RARIDADES = ("COMUM", "INCOMUM", "RARO", "EPICO", "LENDARIO")
EXTRA_TESOURO = 0.3        # o baú da sala-beco sorteia como se estivesse ~1 andar mais fundo

# salas: lados de 3 a 6, separadas por pelo menos 1 tile de parede
SALA_MIN, SALA_MAX = 3, 6
SALAS_MIN, SALAS_MAX = 4, 7
AREA_MIN_SALAS = 72        # andar com pouca sala fica vazio demais: sorteia de novo
TENTATIVAS_SALA = 150
TENTATIVAS_ANDAR = 50
DIST_SEGURA = 5            # nenhum inimigo nasce a menos disso (Manhattan) das vagas de início
INIMIGOS_POR_AREA = 3      # no máximo 1 inimigo a cada 3 tiles de sala
ANDAR_TETO_QUANTIDADE = 3  # a quantidade para de crescer no 3º andar (só a Tundra tem um 4º andar comum)

# arena do chefe: 14×14 aberta, centrada (anel de parede na borda do 16×16)
CHEFE_ARENA = (7, 4)                               # canto superior esquerdo do 2×2
EXTRACAO_ARENA = ((7, 1), (8, 1), (7, 2), (8, 2))  # atrás do chefe, do lado oposto à entrada
ENTRADA_ARENA = (7, 13)
BAUS_ARENA = ((2, 2), (13, 2))
PILARES_ARENA = (                                  # padrões simétricos; um é sorteado
    ((4, 5), (11, 5), (4, 10), (11, 10)),
    ((5, 7), (10, 7), (5, 8), (10, 8), (3, 4), (12, 4)),
    ((4, 4), (11, 4), (3, 9), (12, 9), (6, 11), (9, 11)),
    ((3, 6), (12, 6), (6, 9), (9, 9)),
)


# ------------------------------------------------------------------------------ tipos
@dataclass(frozen=True)
class Sala:
    id: int
    x: int
    y: int
    largura: int
    altura: int
    papel: str = "COMUM"   # ENTRADA | COMUM | ESCADA | EXTRACAO | TESOURO | ARENA

    @property
    def centro(self) -> Posicao:
        return (self.x + self.largura // 2, self.y + self.altura // 2)

    @property
    def area(self) -> int:
        return self.largura * self.altura

    def contem(self, p: Posicao) -> bool:
        return self.x <= p[0] < self.x + self.largura and self.y <= p[1] < self.y + self.altura

    def tiles(self) -> list[Posicao]:
        return [(x, y) for y in range(self.y, self.y + self.altura)
                for x in range(self.x, self.x + self.largura)]

    def interior(self) -> list[Posicao]:
        """Tiles que não estão na borda da sala (onde um pilar não fecha porta)."""
        return [p for p in self.tiles()
                if self.x < p[0] < self.x + self.largura - 1 and self.y < p[1] < self.y + self.altura - 1]

    def colide(self, outra: "Sala", margem: int = 1) -> bool:
        return not (self.x + self.largura + margem <= outra.x or outra.x + outra.largura + margem <= self.x
                    or self.y + self.altura + margem <= outra.y or outra.y + outra.altura + margem <= self.y)


@dataclass(frozen=True)
class InimigoPlano:
    tipo: int
    x: int
    y: int
    sala: int


@dataclass(frozen=True)
class BauPlano:
    x: int
    y: int
    raridade: str
    sala: int


@dataclass(frozen=True)
class ChefePlano:
    tipo: int
    x: int          # canto superior esquerdo do 2×2
    y: int
    tamanho: int = 2

    def tiles(self) -> list[Posicao]:
        return [(self.x + dx, self.y + dy) for dy in range(self.tamanho) for dx in range(self.tamanho)]


@dataclass(frozen=True)
class Andar:
    regiao_id: int
    numero: int
    total: int
    semente: int
    jogadores: int
    terreno: tuple[tuple[int, ...], ...]     # terreno[y][x]
    salas: tuple[Sala, ...]
    entrada: Posicao
    inicio: tuple[Posicao, ...]             # uma vaga por jogador, na sala de entrada
    escada: Optional[Posicao]
    extracao: tuple[Posicao, ...]
    inimigos: tuple[InimigoPlano, ...]
    baus: tuple[BauPlano, ...]
    chefe: Optional[ChefePlano]
    pilares: tuple[Posicao, ...]            # paredes soltas dentro das salas (cobertura tática)

    @property
    def final(self) -> bool:
        return self.numero == self.total

    @property
    def extracao_apos_chefe(self) -> bool:
        """No andar final o portal só abre quando o chefe morre (a onda 2 aplica)."""
        return self.final

    def terreno_em(self, p: Posicao) -> int:
        return self.terreno[p[1]][p[0]] if dentro(p) else PAREDE

    def transitavel(self, p: Posicao) -> bool:
        return self.terreno_em(p) in TRANSITAVEIS

    def tiles(self) -> list[tuple[int, int, int]]:
        """(x, y, terreno) de todos os 256 tiles, pronto para gravar em andar_tile."""
        return [(x, y, self.terreno[y][x]) for y in range(TAMANHO) for x in range(TAMANHO)]

    def para_dict(self) -> dict:
        return {
            "regiao_id": self.regiao_id, "numero": self.numero, "total": self.total,
            "semente": self.semente, "jogadores": self.jogadores, "tamanho": TAMANHO,
            "terreno": [list(linha) for linha in self.terreno],
            "salas": [{"id": s.id, "x": s.x, "y": s.y, "largura": s.largura, "altura": s.altura,
                       "papel": s.papel} for s in self.salas],
            "entrada": list(self.entrada), "inicio": [list(p) for p in self.inicio],
            "escada": list(self.escada) if self.escada else None,
            "extracoes": [list(p) for p in self.extracao],
            "extracao_apos_chefe": self.extracao_apos_chefe,
            "inimigos": [{"tipo": i.tipo, "x": i.x, "y": i.y, "sala": i.sala} for i in self.inimigos],
            "baus": [{"x": b.x, "y": b.y, "raridade": b.raridade, "sala": b.sala} for b in self.baus],
            "chefe": ({"tipo": self.chefe.tipo, "x": self.chefe.x, "y": self.chefe.y,
                       "tamanho": self.chefe.tamanho} if self.chefe else None),
            "pilares": [list(p) for p in self.pilares],
        }


# ------------------------------------------------------------------------------ utilidades
def dentro(p: Posicao) -> bool:
    return 0 <= p[0] < TAMANHO and 0 <= p[1] < TAMANHO


def vizinhos(p: Posicao) -> list[Posicao]:
    return [(p[0] + dx, p[1] + dy) for dx, dy in VIZINHOS if dentro((p[0] + dx, p[1] + dy))]


def distancia(a: Posicao, b: Posicao) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def total_andares(regiao_id: int) -> int:
    if regiao_id not in ANDARES_POR_REGIAO:
        raise ValueError(f"região desconhecida: {regiao_id}")
    return ANDARES_POR_REGIAO[regiao_id]


def tem_extracao(numero: int, total: int) -> bool:
    """Extração nos andares pares e no final (atrás do chefe)."""
    return numero % 2 == 0 or numero == total


def alcancaveis(terreno: Iterable[Iterable[int]], origem: Posicao) -> set[Posicao]:
    """BFS a partir da origem, só por tiles transitáveis."""
    linhas = [list(l) for l in terreno]
    livre = lambda p: linhas[p[1]][p[0]] in TRANSITAVEIS  # noqa: E731
    if not livre(origem):
        return set()
    vistos, fila = {origem}, deque([origem])
    while fila:
        atual = fila.popleft()
        for v in vizinhos(atual):
            if v not in vistos and livre(v):
                vistos.add(v)
                fila.append(v)
    return vistos


def _distancias(grade: list[list[int]], origem: Posicao) -> dict[Posicao, int]:
    dist, fila = {origem: 0}, deque([origem])
    while fila:
        atual = fila.popleft()
        for v in vizinhos(atual):
            if v not in dist and grade[v[1]][v[0]] in TRANSITAVEIS:
                dist[v] = dist[atual] + 1
                fila.append(v)
    return dist


def _conexo(grade: list[list[int]], origem: Posicao) -> bool:
    livres = sum(1 for linha in grade for t in linha if t in TRANSITAVEIS)
    return len(alcancaveis(grade, origem)) == livres


def _rng(semente: int, regiao_id: int, numero: int, tentativa: int) -> random.Random:
    # semente composta: o mesmo número de semente gera andares diferentes por região/andar
    return random.Random(f"masmorra:{semente}:{regiao_id}:{numero}:{tentativa}")


# ------------------------------------------------------------------------------ API
def gerar_andar(regiao_id: int, numero: int, total: int, semente: int, jogadores: int) -> Andar:
    if regiao_id not in ANDARES_POR_REGIAO:
        raise ValueError(f"região desconhecida: {regiao_id}")
    if not 1 <= numero <= total:
        raise ValueError(f"andar {numero} fora de 1..{total}")
    jogadores = max(1, min(MAX_JOGADORES, jogadores))
    if numero == total:
        return _gerar_arena(_rng(semente, regiao_id, numero, 0), regiao_id, numero, total, semente, jogadores)
    for tentativa in range(TENTATIVAS_ANDAR):
        andar = _gerar_salas(_rng(semente, regiao_id, numero, tentativa), regiao_id, numero, total,
                             semente, jogadores)
        if andar is not None:
            return andar
    raise RuntimeError("não consegui gerar um andar válido")  # não acontece na prática (ver testes)


# ------------------------------------------------------------------------------ andar comum
def _sortear_salas(rnd: random.Random) -> list[Sala]:
    alvo = rnd.randint(SALAS_MIN + 1, SALAS_MAX)
    salas: list[Sala] = []
    for _ in range(TENTATIVAS_SALA):
        if len(salas) == alvo:
            break
        larg, alt = rnd.randint(SALA_MIN, SALA_MAX), rnd.randint(SALA_MIN, SALA_MAX)
        nova = Sala(len(salas), rnd.randint(1, TAMANHO - 1 - larg), rnd.randint(1, TAMANHO - 1 - alt), larg, alt)
        if not any(nova.colide(s) for s in salas):
            salas.append(nova)
    return salas


def _ligacoes(rnd: random.Random, salas: list[Sala]) -> list[tuple[int, int]]:
    """Árvore geradora mínima (Prim) pelos centros + 1 atalho extra para criar um laço."""
    ligadas, arestas = {0}, []
    while len(ligadas) < len(salas):
        a, b = min(((a, b) for a in ligadas for b in range(len(salas)) if b not in ligadas),
                   key=lambda e: (distancia(salas[e[0]].centro, salas[e[1]].centro), e))
        arestas.append((a, b))
        ligadas.add(b)
    fora = [(a, b) for a in range(len(salas)) for b in range(a + 1, len(salas))
            if (a, b) not in arestas and (b, a) not in arestas]
    if fora and rnd.random() < 0.7:
        arestas.append(min(fora, key=lambda e: (distancia(salas[e[0]].centro, salas[e[1]].centro), e)))
    return arestas


def _cavar_corredor(rnd: random.Random, grade: list[list[int]], a: Posicao, b: Posicao) -> None:
    """Corredor em L entre dois centros (horizontal-vertical ou o contrário, sorteado)."""
    (x1, y1), (x2, y2) = a, b
    canto = (x2, y1) if rnd.random() < 0.5 else (x1, y2)
    for (xa, ya), (xb, yb) in ((a, canto), (canto, b)):
        for x in range(min(xa, xb), max(xa, xb) + 1):
            for y in range(min(ya, yb), max(ya, yb) + 1):
                grade[y][x] = PISO


def _grau(arestas: list[tuple[int, int]], sala: int) -> int:
    return sum(1 for a, b in arestas if sala in (a, b))


def _bloco_extracao(sala: Sala) -> list[Posicao]:
    x, y = sala.x + (sala.largura - 2) // 2, sala.y + (sala.altura - 2) // 2
    return [(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)]


def _portas(grade: list[list[int]], sala: Sala) -> set[Posicao]:
    """Tiles da sala que encostam num tile transitável de fora dela (entrada de corredor)."""
    return {p for p in sala.tiles() for v in vizinhos(p)
            if not sala.contem(v) and grade[v[1]][v[0]] in TRANSITAVEIS}


def _vagas_inicio(grade: list[list[int]], sala: Sala, entrada: Posicao, n: int) -> list[Posicao]:
    dist = _distancias(grade, entrada)
    na_sala = sorted((p for p in sala.tiles() if p in dist), key=lambda p: (dist[p], p[1], p[0]))
    return na_sala[:n]


def _gerar_salas(rnd: random.Random, regiao: int, numero: int, total: int, semente: int,
                 jogadores: int) -> Optional[Andar]:
    salas = _sortear_salas(rnd)
    if len(salas) < SALAS_MIN or sum(s.area for s in salas) < AREA_MIN_SALAS:
        return None
    grade = [[PAREDE] * TAMANHO for _ in range(TAMANHO)]
    for s in salas:
        for x, y in s.tiles():
            grade[y][x] = PISO
    arestas = _ligacoes(rnd, salas)
    for a, b in arestas:
        _cavar_corredor(rnd, grade, salas[a].centro, salas[b].centro)

    # papéis: entrada sorteada; escada na sala mais distante; extração na 2ª mais distante
    sala_entrada = rnd.choice(salas)
    entrada = sala_entrada.centro
    dist = _distancias(grade, entrada)
    longe = sorted((s for s in salas if s.id != sala_entrada.id), key=lambda s: (-dist[s.centro], s.id))
    papeis = {sala_entrada.id: "ENTRADA"}
    escada = None
    extracao: list[Posicao] = []
    papeis[longe[0].id] = "ESCADA"
    escada = longe[0].centro
    grade[escada[1]][escada[0]] = ESCADA
    if tem_extracao(numero, total):
        sala_ext = longe[1]
        papeis[sala_ext.id] = "EXTRACAO"
        extracao = _bloco_extracao(sala_ext)
        for x, y in extracao:
            grade[y][x] = EXTRACAO
    becos = [s for s in salas if s.id not in papeis and _grau(arestas, s.id) == 1]
    if becos:
        papeis[rnd.choice(becos).id] = "TESOURO"
    salas = [Sala(s.id, s.x, s.y, s.largura, s.altura, papeis.get(s.id, "COMUM")) for s in salas]

    inicio = _vagas_inicio(grade, salas[sala_entrada.id], entrada, jogadores)
    reservados = set(inicio) | set(extracao) | ({escada} if escada else set())
    pilares = _colocar_pilares(rnd, grade, salas, reservados, entrada)
    if not _conexo(grade, entrada):
        return None
    baus = _colocar_baus(rnd, grade, salas, reservados | set(pilares), regiao, numero, total, jogadores)
    ocupados = reservados | set(pilares) | {(b.x, b.y) for b in baus}
    inimigos = _colocar_inimigos(rnd, grade, salas, ocupados, inicio, regiao, numero, jogadores)
    return Andar(regiao, numero, total, semente, jogadores, tuple(tuple(l) for l in grade), tuple(salas),
                 entrada, tuple(inicio), escada, tuple(extracao), tuple(inimigos), tuple(baus), None,
                 tuple(pilares))


def _colocar_pilares(rnd: random.Random, grade: list[list[int]], salas: list[Sala],
                     reservados: set[Posicao], entrada: Posicao) -> list[Posicao]:
    """Pilares nas salas grandes: cobertura e linhas de visão quebradas, sem fechar caminho."""
    pilares: list[Posicao] = []
    for sala in salas:
        if sala.papel == "ENTRADA" or sala.largura < 5 or sala.altura < 5:
            continue
        candidatos = [p for p in sala.interior() if p not in reservados and p != sala.centro
                      and grade[p[1]][p[0]] == PISO]
        rnd.shuffle(candidatos)
        quantos = 2 if sala.area >= 30 else 1
        for p in candidatos:
            if quantos == 0:
                break
            if any(distancia(p, q) < 2 for q in pilares):
                continue
            grade[p[1]][p[0]] = PAREDE
            if _conexo(grade, entrada):
                pilares.append(p)
                quantos -= 1
            else:
                grade[p[1]][p[0]] = PISO
    return pilares


def raridade_bau(rnd: random.Random, regiao: int, numero: int, total: int, extra: float = 0.0) -> str:
    """Raridade sorteada: quanto mais fundo (e mais difícil a região), melhor a tabela.
    `extra` empurra a tabela como se o andar fosse mais fundo (sala do tesouro, arena)."""
    prof = min(1.2, (numero - 1) / max(1, total - 1) + (regiao - 1) * 0.08 + extra)
    pesos = (55 - 45 * prof, 30 - 5 * prof, 12 + 25 * prof, 3 + 17 * prof, 5 * prof)
    return RARIDADES[rnd.choices(range(len(RARIDADES)), pesos)[0]]


def _colocar_baus(rnd: random.Random, grade: list[list[int]], salas: list[Sala], ocupados: set[Posicao],
                  regiao: int, numero: int, total: int, jogadores: int) -> list[BauPlano]:
    quantos = 1 + numero // 2 + (1 if jogadores >= 5 else 0)
    candidatas = [s for s in salas if s.papel != "ENTRADA"]
    tesouro = [s for s in candidatas if s.papel == "TESOURO"]
    resto = [s for s in candidatas if s.papel != "TESOURO"]
    rnd.shuffle(resto)
    baus: list[BauPlano] = []
    for sala in (tesouro + resto)[:quantos]:
        portas = _portas(grade, sala)
        # encostado na parede e fora da passagem: baú não atrapalha quem só está atravessando
        lugares = [p for p in sala.tiles() if p not in ocupados and p not in portas
                   and grade[p[1]][p[0]] == PISO and any(grade[v[1]][v[0]] == PAREDE for v in vizinhos(p))]
        if not lugares:
            continue
        x, y = rnd.choice(sorted(lugares))
        extra = EXTRA_TESOURO if sala.papel == "TESOURO" else 0.0
        baus.append(BauPlano(x, y, raridade_bau(rnd, regiao, numero, total, extra), sala.id))
    return baus


def quantidade_inimigos(regiao: int, numero: int, jogadores: int) -> int:
    """Escala com a profundidade, com a região e com o tamanho do grupo."""
    # equilíbrio (onda 3): a partir do 3º andar fica mais forte pelo elenco, não por mais bichos
    base = 3 + min(numero, ANDAR_TETO_QUANTIDADE) + (regiao - 1) // 2
    return round(base * (1 + 0.3 * (max(1, jogadores) - 1)))


def sortear_tipo(rnd: random.Random, regiao: int, numero: int) -> int:
    """Um tipo do elenco da região para o andar (os reforços de quem entra no meio usam)."""
    return _sortear_tipo(rnd, regiao, numero)


def _sortear_tipo(rnd: random.Random, regiao: int, numero: int) -> int:
    elenco = [(t, p * (1 + 0.5 * (numero - m)) if m > 1 else p) for t, p, m in ELENCO[regiao] if m <= numero]
    tipos, pesos = zip(*elenco)
    return rnd.choices(tipos, pesos)[0]


def _colocar_inimigos(rnd: random.Random, grade: list[list[int]], salas: list[Sala], ocupados: set[Posicao],
                      inicio: list[Posicao], regiao: int, numero: int, jogadores: int) -> list[InimigoPlano]:
    livres: dict[int, list[Posicao]] = {}
    for sala in salas:
        if sala.papel == "ENTRADA":
            continue        # a sala de entrada é segura
        tiles = [p for p in sala.tiles() if grade[p[1]][p[0]] == PISO and p not in ocupados
                 and min(distancia(p, s) for s in inicio) >= DIST_SEGURA]
        limite = min(len(tiles), sala.area // INIMIGOS_POR_AREA)
        if limite:
            rnd.shuffle(tiles)
            livres[sala.id] = tiles[:limite]
    # salas com objetivo (escada, extração, tesouro) têm guarda reforçada
    peso = {sid: salas[sid].area * (1.5 if salas[sid].papel != "COMUM" else 1.0) for sid in livres}
    inimigos: list[InimigoPlano] = []
    for _ in range(quantidade_inimigos(regiao, numero, jogadores)):
        abertas = [sid for sid in sorted(livres) if livres[sid]]
        if not abertas:
            break
        sid = rnd.choices(abertas, [peso[s] for s in abertas])[0]
        x, y = livres[sid].pop()
        inimigos.append(InimigoPlano(_sortear_tipo(rnd, regiao, numero), x, y, sid))
    return inimigos


# ------------------------------------------------------------------------------ arena do chefe
def _gerar_arena(rnd: random.Random, regiao: int, numero: int, total: int, semente: int,
                 jogadores: int) -> Andar:
    grade = [[PAREDE] * TAMANHO for _ in range(TAMANHO)]
    arena = Sala(0, 1, 1, TAMANHO - 2, TAMANHO - 2, "ARENA")
    for x, y in arena.tiles():
        grade[y][x] = PISO
    for x, y in EXTRACAO_ARENA:
        grade[y][x] = EXTRACAO
    chefe = ChefePlano(CHEFE_POR_REGIAO[regiao], *CHEFE_ARENA)
    pilares = list(rnd.choice(PILARES_ARENA))
    for x, y in pilares:
        grade[y][x] = PAREDE
    inicio = _vagas_inicio(grade, arena, ENTRADA_ARENA, jogadores)
    # a arena vale o esforço: baús perto do portal, nunca abaixo de RARO
    sorteadas = [RARIDADES.index(raridade_bau(rnd, regiao, numero, total, EXTRA_TESOURO)) for _ in BAUS_ARENA]
    baus = [BauPlano(x, y, RARIDADES[max(RARIDADES.index("RARO"), r)], 0)
            for (x, y), r in zip(BAUS_ARENA, sorteadas)]
    return Andar(regiao, numero, total, semente, jogadores, tuple(tuple(l) for l in grade), (arena,),
                 ENTRADA_ARENA, tuple(inicio), None, EXTRACAO_ARENA, (), tuple(baus), chefe, tuple(pilares))


# ------------------------------------------------------------------------------ visualização
LETRA_INIMIGO = {1: "g", 2: "l", 3: "k", 4: "s", 5: "o", 6: "z", 7: "y", 9: "m", 10: "a",
                 11: "j", 12: "c", 13: "u", 14: "r", 15: "s"}
NOME_INIMIGO = {1: "Goblin", 2: "Lobo", 3: "Esqueleto", 4: "Slime", 5: "Orc", 6: "Escorpião Gigante",
                7: "Yeti", 9: "Goblin Xamã", 10: "Esqueleto Arqueiro", 11: "Javali", 12: "Cogumelo-Bomba",
                13: "Orc Escudeiro", 14: "Aranha da Névoa", 16: "Rei Goblin", 17: "Matriarca do Lodo",
                18: "Escorpião-Imperador", 19: "Yeti Ancião"}
SIMBOLO_TERRENO = {PISO: ".", PAREDE: "#", ESCADA: ">", EXTRACAO: "X"}


def desenhar(andar: Andar) -> str:
    """Mapa em ASCII com legenda (para depurar e para conferir o gerador a olho)."""
    tela = [[SIMBOLO_TERRENO[t] for t in linha] for linha in andar.terreno]
    for x, y in andar.pilares:
        tela[y][x] = "+"
    for b in andar.baus:
        tela[b.y][b.x] = "$"
    for i in andar.inimigos:
        tela[i.y][i.x] = LETRA_INIMIGO.get(i.tipo, "?")
    if andar.chefe:
        for x, y in andar.chefe.tiles():
            tela[y][x] = "C"
    for x, y in andar.inicio:
        tela[y][x] = "@"
    tela[andar.entrada[1]][andar.entrada[0]] = "E"
    titulo = (f"{NOME_REGIAO[andar.regiao_id]} · andar {andar.numero}/{andar.total} · semente {andar.semente}"
              f" · {andar.jogadores} jogador(es)")
    linhas = [titulo, "   " + "".join(f"{x % 10}" for x in range(TAMANHO))]
    linhas += [f"{y:2d} " + "".join(l) for y, l in enumerate(tela)]
    tipos = sorted({i.tipo for i in andar.inimigos})
    linhas.append("# parede  + pilar  . piso  > escada  X extração  E entrada  @ vaga  $ baú  C chefe")
    if tipos:
        linhas.append("inimigos: " + ", ".join(f"{LETRA_INIMIGO[t]} {NOME_INIMIGO[t]}" for t in tipos)
                      + f"  (total {len(andar.inimigos)})")
    if andar.chefe:
        linhas.append(f"chefe: {NOME_INIMIGO[andar.chefe.tipo]} (2×2 em {andar.chefe.x},{andar.chefe.y});"
                      " o portal abre quando ele cair")
    linhas.append("baús: " + (", ".join(f"{b.raridade} ({b.x},{b.y})" for b in andar.baus) or "nenhum"))
    linhas.append("salas: " + ", ".join(f"{s.papel.lower()} {s.largura}×{s.altura}" for s in andar.salas))
    return "\n".join(linhas)


def _principal(args: list[str]) -> int:
    if len(args) < 3:
        print("uso: python -m motor.masmorra <regiao 1-4> <andar> <semente> [jogadores=4]")
        return 2
    regiao, numero, semente = int(args[0]), int(args[1]), int(args[2])
    jogadores = int(args[3]) if len(args) > 3 else 4
    print(desenhar(gerar_andar(regiao, numero, total_andares(regiao), semente, jogadores)))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # console do Windows
    sys.exit(_principal(sys.argv[1:]))
