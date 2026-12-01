"""Onde nascem jogadores, inimigos, loots e baús numa partida nova, e o sorteio do que cai
(drops e baús). Funções puras, determinísticas pela semente; o servidor grava no banco (RF05).
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional, Sequence

from .grade import TAMANHO, Posicao, distancia, vizinhos

# elenco padrão por região: (tipo_inimigo, peso). Espelha inimigo_regiao (13_inimigos.sql);
# o servidor usa o do banco, este fica para os testes e para quem chama sem banco.
ELENCO_PADRAO: dict[int, list[tuple[int, int]]] = {
    1: [(1, 4), (2, 3), (9, 2), (11, 2), (12, 2)],
    2: [(3, 3), (4, 3), (10, 2), (12, 2), (14, 2)],
    3: [(5, 3), (6, 3), (10, 2), (11, 2), (3, 1)],
    4: [(2, 3), (3, 2), (7, 3), (13, 2)],
}
QTD_INIMIGOS = {1: 6, 2: 7, 3: 8, 4: 9}        # com 1 jogador
INIMIGOS_POR_JOGADOR_EXTRA = 2
QTD_LOOTS = 8
# sem tabela do banco (testes puros): cartas mais comuns aparecem mais (pesos por id de carta, 1–22)
PESO_CARTA = {c: (4 if c <= 4 else 2 if c <= 10 else 2 if c in (11, 12, 17, 19) else 1) for c in range(1, 23)}
# loot no chão: a raridade sai da profundidade (região no clássico; andar na masmorra) e a carta, da
# tabela drop_raridade daquela raridade (a mesma dos baús, com munição, ervas, pólvora e tesouros).
# O chão é menos generoso que o baú: quase nada épico e lendário só bem fundo.
PESO_RARIDADE_CHAO = {
    1: (70, 25, 5, 0, 0),
    2: (60, 30, 9, 1, 0),
    3: (50, 33, 14, 3, 0),
    4: (42, 34, 18, 5, 1),
    5: (35, 35, 21, 7, 2),
}
DISTANCIA_MIN_INIMIGOS = 8
TAMANHO_BANDO = (1, 2, 2, 3)                   # sorteio do tamanho de cada bando
DISTANCIA_ENTRE_BANDOS = 6
MATILHA_PADRAO = (2,)                          # tipos que andam em bando do mesmo tipo (arquétipo MATILHA)

# baús: quantos por mapa, longe do início, e a raridade por região (pesos)
RARIDADES = ("COMUM", "INCOMUM", "RARO", "EPICO", "LENDARIO")
QTD_BAUS = 3
DISTANCIA_MIN_BAUS = 5
RARIDADE_BAU_POR_REGIAO = {
    1: (60, 30, 9, 1, 0),
    2: (45, 35, 15, 4, 1),
    3: (35, 35, 20, 8, 2),
    4: (25, 35, 25, 12, 3),
}
ITENS_POR_BAU = {"COMUM": (1, 2), "INCOMUM": (2, 2), "RARO": (2, 3), "EPICO": (3, 3), "LENDARIO": (3, 4)}


@dataclass(frozen=True)
class Plano:
    inicio: list[Posicao]
    inimigos: list[tuple[int, Posicao]]
    loots: list[tuple[int, Posicao]]
    baus: list[tuple[str, Posicao]] = field(default_factory=list)
    quantidades: dict[Posicao, int] = field(default_factory=dict)   # loot com tabela: quantas unidades


def elenco_padrao(regiao: int) -> list[tuple[int, int]]:
    return ELENCO_PADRAO.get(regiao, ELENCO_PADRAO[1])


def quantidade_inimigos(regiao: int, jogadores: int) -> int:
    """Inimigos do mapa: a base da região + 2 por jogador além do primeiro."""
    return QTD_INIMIGOS.get(regiao, 6) + INIMIGOS_POR_JOGADOR_EXTRA * max(0, jogadores - 1)


def area_inicial(transitavel: Callable[[Posicao], bool], vagas: int = 4) -> list[Posicao]:
    """Primeiro aglomerado de `vagas` tiles transitáveis, procurando a partir do canto SO."""
    for raio in range(TAMANHO):
        for x in range(raio + 1):
            semente = (2 + x, TAMANHO - 3 - (raio - x))
            if not (0 <= semente[0] < TAMANHO and 0 <= semente[1] < TAMANHO) or not transitavel(semente):
                continue
            grupo, fronteira = [semente], [semente]
            while fronteira and len(grupo) < vagas:
                atual = fronteira.pop(0)
                for v in vizinhos(atual):
                    if v not in grupo and transitavel(v) and len(grupo) < vagas:
                        grupo.append(v)
                        fronteira.append(v)
            if len(grupo) == vagas:
                return grupo
    raise ValueError("região sem espaço para os jogadores")


def _sortear_tipo(rnd: random.Random, elenco: Sequence[tuple[int, int]]) -> int:
    tipos, pesos = zip(*elenco)
    return rnd.choices(tipos, pesos)[0]


def _bandos(rnd: random.Random, livres: list[Posicao], inicio: list[Posicao], total: int,
            elenco: Sequence[tuple[int, int]], matilha: set[int]) -> list[tuple[int, Posicao]]:
    """Inimigos em bandos de 1–3 (lobos sempre em par ou trio, do mesmo tipo), bandos afastados entre si.
    Luta contra grupo é o que faz a matilha, o xamã e o slime renderem decisões."""
    livre = set(livres)
    centros: list[Posicao] = []
    inimigos: list[tuple[int, Posicao]] = []
    usados: set[Posicao] = set()

    def longe_do_inicio(p: Posicao) -> bool:
        return min(distancia(p, s) for s in inicio) >= DISTANCIA_MIN_INIMIGOS

    for centro in livres:
        if len(inimigos) == total:
            break
        if not longe_do_inicio(centro) or any(distancia(centro, c) < DISTANCIA_ENTRE_BANDOS for c in centros):
            continue
        lider = _sortear_tipo(rnd, elenco)
        tamanho = rnd.choice(TAMANHO_BANDO)
        if lider in matilha:
            tamanho = max(2, tamanho)
        vagas = sorted((p for p in livre if p not in usados and 1 <= distancia(p, centro) <= 2 and longe_do_inicio(p)),
                       key=lambda p: (distancia(p, centro), p))
        membros = [centro] + vagas[:min(tamanho, total - len(inimigos)) - 1]
        for k, p in enumerate(membros):
            tipo = lider if k == 0 or lider in matilha else _sortear_tipo(rnd, elenco)
            inimigos.append((tipo, p))
            usados.add(p)
        centros.append(centro)
    return inimigos


TabelaLoot = dict[str, Sequence[tuple[int, int, int, int]]]   # raridade → (carta, peso, qtd_min, qtd_max)


def planejar(regiao: int, transitavel: Callable[[Posicao], bool], semente: int, jogadores: int = 1,
             elenco: Optional[Sequence[tuple[int, int]]] = None, matilha: Iterable[int] = MATILHA_PADRAO,
             tabela_loot: Optional[TabelaLoot] = None, profundidade: Optional[int] = None) -> Plano:
    """Com `tabela_loot` (drop_raridade do banco), o loot do chão sai por raridade e profundidade
    (padrão: a região); sem ela, pelos pesos fixos das cartas 1–22."""
    rnd = random.Random(semente)
    elenco = elenco or elenco_padrao(regiao)
    inicio = area_inicial(transitavel)
    livres = [(x, y) for x in range(TAMANHO) for y in range(TAMANHO)
              if transitavel((x, y)) and (x, y) not in inicio]
    rnd.shuffle(livres)

    inimigos = _bandos(rnd, livres, inicio, quantidade_inimigos(regiao, jogadores), elenco, set(matilha))
    usados = {q for _, q in inimigos}
    cartas, pesos = zip(*PESO_CARTA.items())
    loots: list[tuple[int, Posicao]] = []
    quantidades: dict[Posicao, int] = {}
    for p in livres:
        if len(loots) == QTD_LOOTS:
            break
        if p in usados or min(distancia(p, s) for s in inicio) < 3 or any(distancia(p, q) < 3 for _, q in loots):
            continue
        if tabela_loot:
            carta, quantidades[p] = sortear_loot_chao(tabela_loot, profundidade or regiao, rnd)
        else:
            carta = rnd.choices(cartas, pesos)[0]
        loots.append((carta, p))
    usados |= {q for _, q in loots}
    return Plano(inicio, inimigos, loots, _baus(rnd, regiao, livres, inicio, usados, jogadores), quantidades)


def _baus(rnd: random.Random, regiao: int, livres: list[Posicao], inicio: list[Posicao],
          usados: set[Posicao], jogadores: int) -> list[tuple[str, Posicao]]:
    """Baús espalhados longe do início e uns dos outros; grupo grande ganha mais um."""
    quantos = QTD_BAUS + (1 if jogadores >= 3 else 0)
    pesos = RARIDADE_BAU_POR_REGIAO.get(regiao, RARIDADE_BAU_POR_REGIAO[1])
    baus: list[tuple[str, Posicao]] = []
    for p in livres:
        if len(baus) == quantos:
            break
        if p in usados or min(distancia(p, s) for s in inicio) < DISTANCIA_MIN_BAUS:
            continue
        if any(distancia(p, q) < 6 for _, q in baus) or any(distancia(p, q) < 2 for q in usados):
            continue
        baus.append((rnd.choices(RARIDADES, pesos)[0], p))
    return baus


def reforcos(quantidade: int, transitavel: Callable[[Posicao], bool], ocupado: Iterable[Posicao],
             jogadores: Iterable[Posicao], elenco: Sequence[tuple[int, int]],
             semente: int) -> list[tuple[int, Posicao]]:
    """Inimigos a mais quando o grupo cresce: nascem longe de todos os jogadores."""
    rnd = random.Random(semente)
    ocupado, jogadores = set(ocupado), list(jogadores)
    livres = [(x, y) for x in range(TAMANHO) for y in range(TAMANHO)
              if transitavel((x, y)) and (x, y) not in ocupado]
    rnd.shuffle(livres)
    novos: list[tuple[int, Posicao]] = []
    for p in livres:
        if len(novos) == quantidade:
            break
        if jogadores and min(distancia(p, j) for j in jogadores) < DISTANCIA_MIN_INIMIGOS:
            continue
        if any(distancia(p, q) < 3 for _, q in novos):
            continue
        novos.append((_sortear_tipo(rnd, elenco), p))
    return novos


# ------------------------------------------------------------------ loot
def sortear_drops(tabela: Iterable[tuple[int, float, int, int]], rnd: random.Random) -> list[tuple[int, int]]:
    """Cada linha (carta, chance, qtd_min, qtd_max) da tabela do inimigo é sorteada à parte."""
    drops = []
    for carta, chance, qmin, qmax in tabela:
        if rnd.random() < float(chance):
            drops.append((carta, rnd.randint(qmin, qmax)))
    return drops


def sortear_ouro(minimo: int, maximo: int, rnd: random.Random) -> int:
    return rnd.randint(minimo, maximo) if maximo > 0 else 0


def sortear_loot_chao(tabela: TabelaLoot, profundidade: int, rnd: random.Random) -> tuple[int, int]:
    """Um item do chão: (carta, quantidade). Raridade pela profundidade (1–5) entre as que têm linhas
    na tabela; carta e quantidade pelas linhas daquela raridade."""
    pesos = PESO_RARIDADE_CHAO[max(1, min(profundidade, max(PESO_RARIDADE_CHAO)))]
    opcoes = [(r, p) for r, p in zip(RARIDADES, pesos) if p > 0 and tabela.get(r)]
    if not opcoes:
        raise ValueError("tabela de loot vazia")
    raridade = rnd.choices([r for r, _ in opcoes], [p for _, p in opcoes])[0]
    linhas = tabela[raridade]
    carta, _, qmin, qmax = rnd.choices(linhas, [linha[1] for linha in linhas])[0]
    return carta, rnd.randint(qmin, qmax)


def sortear_bau(raridade: str, tabela: Sequence[tuple[int, int, int, int]],
                rnd: random.Random) -> list[tuple[int, int]]:
    """Itens de um baú: N sorteios ponderados (carta, peso, qtd_min, qtd_max), sem repetir carta."""
    restantes = list(tabela)
    minimo, maximo = ITENS_POR_BAU.get(raridade, (1, 1))
    itens = []
    for _ in range(rnd.randint(minimo, maximo)):
        if not restantes:
            break
        escolha = rnd.choices(restantes, [linha[1] for linha in restantes])[0]
        restantes.remove(escolha)
        carta, _, qmin, qmax = escolha
        itens.append((carta, rnd.randint(qmin, qmax)))
    return itens
