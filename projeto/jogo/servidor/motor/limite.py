"""Limite de tentativas por chave (IP) numa janela deslizante, em memória.

Basta para um processo só (o container do jogo roda um worker). Protege login e
cadastro de força bruta e de criação de contas em massa.
"""
from __future__ import annotations

import time
from collections import deque

from .banco import RegraErro

MAX_CHAVES = 10_000


class MuitasTentativas(RegraErro):
    """Vira HTTP 429."""


class Limite:
    def __init__(self, maximo: int, janela_s: float):
        self.maximo = maximo
        self.janela_s = janela_s
        self._tentativas: dict[str, deque[float]] = {}

    def conferir(self, chave: str) -> None:
        """Recusa se a chave já esgotou as tentativas da janela (não conta esta)."""
        agora = time.monotonic()
        fila = self._tentativas.get(chave)
        while fila and agora - fila[0] > self.janela_s:
            fila.popleft()
        if fila is not None and len(fila) >= self.maximo:
            minutos = max(1, round((self.janela_s - (agora - fila[0])) / 60))
            raise MuitasTentativas(f"Muitas tentativas seguidas. Tente de novo em {minutos} min.")

    def registrar(self, chave: str) -> None:
        """Conta uma tentativa para a chave."""
        agora = time.monotonic()
        self._tentativas.setdefault(chave, deque()).append(agora)
        if len(self._tentativas) > MAX_CHAVES:      # não deixa o dicionário crescer sem fim
            self._esquecer_antigas(agora)

    def _esquecer_antigas(self, agora: float) -> None:
        vencidas = [c for c, f in self._tentativas.items() if not f or agora - f[-1] > self.janela_s]
        for chave in vencidas:
            del self._tentativas[chave]
        if len(self._tentativas) > MAX_CHAVES // 2:  # inundação de chaves: recomeça do zero
            self._tentativas.clear()


class Balde:
    """Balde de fichas de uma conexão: `taxa` mensagens/s, com rajada de até `capacidade`."""

    def __init__(self, taxa: float, capacidade: int):
        self.taxa = taxa
        self.capacidade = capacidade
        self._fichas = float(capacidade)
        self._ultimo = time.monotonic()

    def consumir(self) -> bool:
        agora = time.monotonic()
        self._fichas = min(self.capacidade, self._fichas + (agora - self._ultimo) * self.taxa)
        self._ultimo = agora
        if self._fichas < 1:
            return False
        self._fichas -= 1
        return True
