"""Geometria da grade: vizinhança, distância de Manhattan e caminho mais curto (BFS).

O mapa clássico é 32×32 (TAMANHO, o padrão); o andar da masmorra é 16×16 e passa `tamanho`.
Funções puras — não acessam banco nem rede — para serem testadas isoladamente.
"""
from __future__ import annotations

from collections import deque
from typing import Callable, Iterable, Optional

TAMANHO = 32
Posicao = tuple[int, int]
VIZINHOS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def dentro(p: Posicao, tamanho: int = TAMANHO) -> bool:
    return 0 <= p[0] < tamanho and 0 <= p[1] < tamanho


def distancia(a: Posicao, b: Posicao) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def vizinhos(p: Posicao, tamanho: int = TAMANHO) -> list[Posicao]:
    return [(p[0] + dx, p[1] + dy) for dx, dy in VIZINHOS if dentro((p[0] + dx, p[1] + dy), tamanho)]


def caminho(origem: Posicao, destinos: Iterable[Posicao], livre: Callable[[Posicao], bool],
            limite: Optional[int] = None, tamanho: int = TAMANHO) -> Optional[list[Posicao]]:
    """Menor caminho (sem a origem) até o destino alcançável mais próximo.

    `livre(p)` diz se dá para pisar em p. Os destinos não precisam passar em `livre`
    (permite chegar ao tile de um loot, por exemplo); o caminho intermediário precisa.
    Retorna None se nenhum destino for alcançável dentro do limite de passos.
    """
    alvos = set(destinos)
    if origem in alvos:
        return []
    anterior: dict[Posicao, Posicao] = {origem: origem}
    fila = deque([(origem, 0)])
    while fila:
        atual, passos = fila.popleft()
        if limite is not None and passos >= limite:
            continue
        for prox in vizinhos(atual, tamanho):
            if prox in anterior:
                continue
            if prox not in alvos and not livre(prox):
                continue
            anterior[prox] = atual
            if prox in alvos:
                rota = [prox]
                while anterior[rota[-1]] != origem:
                    rota.append(anterior[rota[-1]])
                return list(reversed(rota))
            fila.append((prox, passos + 1))
    return None


def ao_alcance(centro: Posicao, alcance: int, tamanho: int = TAMANHO) -> list[Posicao]:
    """Tiles a no máximo `alcance` passos (Manhattan) do centro, inclusive ele."""
    cx, cy = centro
    return [(x, y) for x in range(cx - alcance, cx + alcance + 1)
            for y in range(cy - alcance, cy + alcance + 1)
            if dentro((x, y), tamanho) and distancia(centro, (x, y)) <= alcance]
