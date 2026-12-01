"""Mecânicas próprias das magias e consumíveis da v3 (onda 2), por cima dos golpes.

O golpe (motor/golpes.py) calcula os tiles e aplica dano/cura/escudo pelos alvos; aqui entra o
que é ESPECÍFICO de cada carta: criar parede, teleportar, invocar, deixar chão em chamas, ficar
invisível… Cada pacote da onda 2 registra as suas em MECANICAS (carta_id → função):
  - motor/magias_ataque.py   (pacote I-a: fogo, gelo, raio, chuva, cone, muralha, fumaça, tremor, teleporte)
  - motor/magias_suporte.py  (pacote I-b: domo, bênção, canto, manto, espelho, revelar, ressurgir,
                              raízes, lobo espiritual, poções, óleo, amuletos)
A função recebe (cur, Contexto) dentro da transação da jogada e devolve campos extras para a
mensagem `jogada` (ex.: {"magia": {"tipo": "muralha", "tiles": [...]}}).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Mapping

from . import magias_ataque, magias_suporte

Mecanica = Callable[[Any, "Contexto"], Dict[str, Any]]


@dataclass
class Contexto:
    partida: Mapping             # linha da partida (id, modo, rodada, regiao_id…)
    lancador: Mapping            # participação de quem lançou (jogador_id, x, y, grupo…)
    carta: Mapping               # carta lançada (id, padrao, padrao_params, categoria…)
    golpe: Any                   # padroes.Golpe
    resultado: Any               # padroes.Resultado (tiles e atingidos)
    jogada: Mapping              # linha da jogada gravada (id, efeito…)
    efeitos: Dict[Any, int] = field(default_factory=dict)   # (tipo, id) → efeito real aplicado
    movimentos: list = field(default_factory=list)


MECANICAS: Dict[int, Mecanica] = {**magias_ataque.MECANICAS, **magias_suporte.MECANICAS}
# cartas que valem mesmo sem atingir ninguém (parede, teleporte, invocação, buff no próprio herói…)
SEM_ALVO = set(magias_ataque.SEM_ALVO) | set(magias_suporte.SEM_ALVO)


def dispensa_alvo(carta_id: int) -> bool:
    return carta_id in SEM_ALVO


def aplicar(cur, ctx: Contexto) -> Dict[str, Any]:
    """Roda a mecânica da carta (se houver) e devolve os campos extras da mensagem `jogada`."""
    mecanica = MECANICAS.get(int(ctx.carta["id"]))
    return mecanica(cur, ctx) if mecanica else {}
