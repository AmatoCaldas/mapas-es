"""Magias de suporte, invocação e amuletos (v3, onda 2, pacote Ib).

O golpe (motor/golpes.py) já calculou os tiles e aplicou cura/escudo/dano pelo padrão da carta; aqui
entra o que é próprio de cada uma, registrado em MECANICAS (carta_id → função) e chamado por
magias.aplicar dentro da transação da jogada. Cada função devolve {"magia": {...}} para a mensagem
`jogada` (contrato da onda 2).

| id | Carta | Mecânica |
|---|---|---|
| 13 | Barreira Arcana | domo de escudo (o golpe DOMO já dá o escudo a todos dentro) |
| 15 | Manto de Névoa | INVISIVEL 1: inimigos não miram; no PvPvE os rivais não o veem |
| 18 | Bênção | cura em área + tira 1 efeito ruim de cada aliado curado |
| 22 | Canto Revigorante | cura em área + ACELERADO (+1 ação e +2 passos na próxima rodada) |
| 56 | Pergaminho de Raízes | PRESO 2 (inimigos pelo banco; jogadores aqui, e já perdem os passos) |
| 57 | Lobo Espiritual | invoca um lobo aliado (motor/aliados.py) |
| 59 | Ressurgir | levanta aliado CAÍDO com 30% da vida máxima (em quem está de pé é recusado) |
| 60 | Revelar | revela ocultos a até 4; no PvPvE +3 de visão nesta rodada e na próxima |
| 62 | Espelho | REFLETIR (carga): o próximo projétil/magia de dano volta (24_magias_suporte.sql) |
| 63 | Poção de Velocidade | ACELERADO |
| 64 | Poção de Força | FORTE 2: +3 de dano nos golpes (banco) |
| 65 | Óleo de Fogo | ARMA_FOGO 3 (cargas): os próximos 3 ataques queimam (banco) |

Amuletos (68–72): passivos só na MOCHILA, o mesmo amuleto não soma 2× (fn_bonus_amuletos no banco).
Passos e vida máxima entram na participação, cura e alcance na jogada (banco); a sorte sobe a raridade
dos drops (com_sorte); o estado de cada jogador traz `bonus` {passos, vida_max, cura, alcance, sorte}.

Duração: o efeito conta as fases dos inimigos que ele atravessa (efeitos.py). Buff que vale "na
próxima rodada" (ACELERADO) nasce com 1 a mais, para sobreviver à fase dos inimigos desta rodada.
"""
from __future__ import annotations

import math
import random
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from . import aliados, efeitos
from .banco import RegraErro, consultar

BONUS_FORTE = 3                   # espelha c_forte do fn_jogada_buffs
VISAO_EXTRA = 3                   # Revelar no PvPvE
RODADAS_VISAO = 2
VIDA_RESSURGIR_PCT = 30
RARIDADES = ("COMUM", "INCOMUM", "RARO", "EPICO", "LENDARIO")
BONUS_VAZIO = {"passos": 0, "vida_max": 0, "cura": 0, "alcance": 0, "sorte": 0}
Mecanica = Callable[[Any, Any], Dict[str, Any]]


# ------------------------------------------------------------------ apoio
def _jogador(cur, ctx) -> int:
    cur.execute("SELECT jogador_id FROM jogada WHERE id = %s", (ctx.jogada["id"],))
    return cur.fetchone()["jogador_id"]


def _efeito_da_carta(cur, carta_id: int) -> Tuple[Optional[str], int]:
    cur.execute("SELECT efeito, coalesce(efeito_duracao, 0) AS duracao FROM carta WHERE id = %s", (carta_id,))
    c = cur.fetchone()
    return (c["efeito"], c["duracao"]) if c else (None, 0)


def _tiles(ctx) -> List[List[int]]:
    return [list(t) for t in ctx.resultado.tiles]


def _jogadores_atingidos(cur, ctx, de_pe: bool = True) -> List[int]:
    """Jogadores que o golpe pegou (de pé, por padrão — buff em caído não serve para nada)."""
    ids = [a.id for a in ctx.resultado.atingidos if a.tipo == efeitos.JOGADOR]
    if not ids or not de_pe:
        return ids
    cur.execute("""SELECT jogador_id FROM participacao WHERE partida_id = %s AND jogador_id = ANY(%s)
                     AND vida > 0 AND resultado = 'EM_JOGO' ORDER BY jogador_id""", (ctx.partida["id"], ids))
    return [r["jogador_id"] for r in cur.fetchall()]


def _buff(cur, ctx, alvos: Iterable[int], efeito: str, rodadas: int, intensidade: Optional[int] = None) -> List[int]:
    alvos = list(alvos)
    for j in alvos:
        efeitos.aplicar(cur, ctx.partida["id"], efeitos.JOGADOR, j, efeito, rodadas, intensidade)
    return alvos


def _magia(tipo: str, **campos) -> Dict[str, Any]:
    return {"magia": {"tipo": tipo, **{k: v for k, v in campos.items() if v is not None}}}


# ------------------------------------------------------------------ cartas
def barreira(cur, ctx) -> Dict[str, Any]:
    return _magia("domo", tiles=_tiles(ctx))


def manto(cur, ctx) -> Dict[str, Any]:
    efeito, duracao = _efeito_da_carta(cur, ctx.carta["id"])
    _buff(cur, ctx, [_jogador(cur, ctx)], efeito or "INVISIVEL", max(duracao, 1))
    return _magia("manto", rodadas=max(duracao, 1))


def bencao(cur, ctx) -> Dict[str, Any]:
    """Cada aliado na área perde o pior efeito ruim que tiver (congelado/atordoado/preso primeiro)."""
    todos = efeitos.por_alvo(efeitos.listar(cur, ctx.partida["id"]))
    removidos = []
    for j in _jogadores_atingidos(cur, ctx, de_pe=False):
        ruim = efeitos.negativo_a_tirar(todos.get((efeitos.JOGADOR, j), []))
        if ruim:
            cur.execute("DELETE FROM efeito_ativo WHERE id = %s", (ruim.id,))
            removidos.append({"id": j, "efeito": ruim.efeito})
    return _magia("bencao", tiles=_tiles(ctx), removidos=removidos)


def canto(cur, ctx) -> Dict[str, Any]:
    _, duracao = _efeito_da_carta(cur, ctx.carta["id"])
    acelerados = _buff(cur, ctx, _jogadores_atingidos(cur, ctx), "ACELERADO", max(duracao, 1) + 1)
    return _magia("canto", tiles=_tiles(ctx), rodadas=max(duracao, 1), acelerados=acelerados)


def raizes(cur, ctx) -> Dict[str, Any]:
    """Inimigos presos pelo banco (efeito da carta em quem tomou o golpe); jogadores de outro grupo
    presos aqui mesmo se o escudo segurou o dano — raiz não é ferida — e já perdem os passos."""
    efeito, duracao = _efeito_da_carta(cur, ctx.carta["id"])
    presos = _buff(cur, ctx, _jogadores_atingidos(cur, ctx), efeito or "PRESO", max(duracao, 1))
    if presos:
        cur.execute("UPDATE participacao SET passos = 0 WHERE partida_id = %s AND jogador_id = ANY(%s)",
                    (ctx.partida["id"], presos))
    return _magia("raizes", tiles=_tiles(ctx), rodadas=max(duracao, 1))


def lobo(cur, ctx) -> Dict[str, Any]:
    if not ctx.resultado.tiles:
        raise RegraErro("RN58: o lobo precisa de um tile livre ao seu lado")
    destino = tuple(ctx.resultado.tiles[0])
    dono = {"jogador_id": _jogador(cur, ctx), "grupo": ctx.lancador.get("grupo")}
    novo = aliados.invocar(cur, ctx.partida["id"], dono, destino, aliados.LOBO, ctx.carta.get("padrao_params"))
    return _magia("invocar", tiles=[list(destino)], para=list(destino), rodadas=novo["rodadas"], invocado=novo)


def ressurgir(cur, ctx) -> Dict[str, Any]:
    """Só em aliado caído (vida 0, ainda no mapa): volta com 30% da vida máxima."""
    caidos = [a for a in ctx.resultado.atingidos if a.tipo == efeitos.JOGADOR]
    cur.execute("""SELECT jogador_id, vida, vida_max FROM participacao WHERE partida_id = %s
                     AND jogador_id = ANY(%s) AND resultado = 'EM_JOGO' AND vida = 0""",
                (ctx.partida["id"], [a.id for a in caidos]))
    alvo = cur.fetchone()
    if not alvo:
        raise RegraErro("RN13: Ressurgir só levanta aliado caído")
    pct = int((ctx.carta.get("padrao_params") or {}).get("vida_pct", VIDA_RESSURGIR_PCT))
    vida = max(1, math.ceil(alvo["vida_max"] * pct / 100))
    cur.execute("UPDATE participacao SET vida = %s WHERE partida_id = %s AND jogador_id = %s",
                (vida, ctx.partida["id"], alvo["jogador_id"]))
    cur.execute("UPDATE jogada SET efeito = least(efeito + %s, 32767) WHERE id = %s", (vida, ctx.jogada["id"]))
    ctx.efeitos[(efeitos.JOGADOR, alvo["jogador_id"])] = vida
    atingido = next(a for a in caidos if a.id == alvo["jogador_id"])
    return _magia("ressurgir", para=[atingido.x, atingido.y], tiles=_tiles(ctx))


def revelar(cur, ctx) -> Dict[str, Any]:
    """Tira da tocaia quem está no raio (a partir do herói) e, no PvPvE, aumenta a visão."""
    raio = int((ctx.carta.get("padrao_params") or {}).get("raio", 4))
    ox, oy = ctx.golpe.origem
    cur.execute("""UPDATE inimigo SET oculto = false
                   WHERE partida_id = %s AND oculto AND vida_atual > 0 AND abs(x - %s) + abs(y - %s) <= %s
                   RETURNING id, x, y""", (ctx.partida["id"], ox, oy, raio))
    revelados = [dict(r) for r in sorted(cur.fetchall(), key=lambda r: r["id"])]
    rodadas = None
    if ctx.partida.get("modo") == "PVPVE":
        rodadas = RODADAS_VISAO
        cur.execute("UPDATE participacao SET visao_extra_ate = %s WHERE partida_id = %s AND jogador_id = %s",
                    (ctx.partida["rodada"] + RODADAS_VISAO - 1, ctx.partida["id"], _jogador(cur, ctx)))
    return _magia("revelar", tiles=_tiles(ctx), revelados=revelados, rodadas=rodadas)


def espelho(cur, ctx) -> Dict[str, Any]:
    _buff(cur, ctx, [_jogador(cur, ctx)], "REFLETIR", 1)
    return _magia("espelho")


def _pocao(efeito: str, mais_uma: bool = False, intensidade: Optional[int] = None) -> Mecanica:
    def beber(cur, ctx) -> Dict[str, Any]:
        _, duracao = _efeito_da_carta(cur, ctx.carta["id"])
        rodadas = max(duracao, 1)
        _buff(cur, ctx, [_jogador(cur, ctx)], efeito, rodadas + (1 if mais_uma else 0), intensidade)
        return _magia("oleo" if efeito == "ARMA_FOGO" else "pocao", efeito=efeito, rodadas=rodadas)
    return beber


MECANICAS: Dict[int, Mecanica] = {
    13: barreira, 15: manto, 18: bencao, 22: canto, 56: raizes, 57: lobo, 59: ressurgir, 60: revelar,
    62: espelho, 63: _pocao("ACELERADO", mais_uma=True), 64: _pocao("FORTE", intensidade=BONUS_FORTE),
    65: _pocao("ARMA_FOGO"),
}
# cartas que valem mesmo sem atingir ninguém: o lobo nasce num tile vazio
SEM_ALVO: Set[int] = {57}


# ------------------------------------------------------------------ Espelho contra inimigo
def refletir_ataque(cur, partida_id: int, jogador_id: int, inimigo_id: int, dano: int) -> Optional[dict]:
    """Projétil de inimigo (ataque a mais de 1 tile) em quem tem Espelho: gasta a carga e o dano
    volta no atirador (escudo e chefe pelos gatilhos de sempre; o abate é de quem refletiu)."""
    if jogador_id is None or jogador_id < 0:
        return None
    cur.execute("SELECT fn_gastar_carga(%s, 'JOGADOR', %s, 'REFLETIR') AS gastou", (partida_id, jogador_id))
    if not cur.fetchone()["gastou"]:
        return None
    cur.execute("SELECT x, y FROM participacao WHERE partida_id = %s AND jogador_id = %s", (partida_id, jogador_id))
    eu = cur.fetchone()
    cur.execute("SELECT fn_golpe_contexto(%s, %s, %s, false)", (jogador_id, eu["x"], eu["y"]))
    cur.execute("""UPDATE inimigo SET vida_atual = vida_atual - least(%s, vida_atual)
                   WHERE id = %s AND partida_id = %s AND vida_atual > 0 RETURNING vida_atual""",
                (dano, inimigo_id, partida_id))
    linha = cur.fetchone()
    cur.execute("SELECT fn_golpe_contexto(NULL, NULL, NULL, false)")
    return {"refletido": True, "vida_atirador": linha["vida_atual"] if linha else 0}


def refletidos(cur, jogada_id: int) -> List[dict]:
    """O que o Espelho devolveu numa jogada (para a mensagem `jogada`)."""
    cur.execute("SELECT refletor_id, autor_id, dano FROM reflexo WHERE jogada_id = %s ORDER BY refletor_id",
                (jogada_id,))
    return [{"refletor": r["refletor_id"], "autor": r["autor_id"], "dano": r["dano"]} for r in cur.fetchall()]


# ------------------------------------------------------------------ amuletos
def bonus(cur, jogador_id: int) -> Dict[str, int]:
    cur.execute("SELECT fn_bonus_amuletos(%s) AS b", (jogador_id,))
    return {**BONUS_VAZIO, **(cur.fetchone()["b"] or {})}


def bonus_da_partida(partida_id: int) -> Dict[int, Dict[str, Any]]:
    """{jogador: {bonus, visao_extra}} de quem está na partida (estado)."""
    linhas = consultar("""SELECT pa.jogador_id, fn_bonus_amuletos(pa.jogador_id) AS bonus,
                                 CASE WHEN pa.visao_extra_ate >= p.rodada THEN %s ELSE 0 END AS visao_extra
                          FROM participacao pa JOIN partida p ON p.id = pa.partida_id
                          WHERE pa.partida_id = %s""", (VISAO_EXTRA, partida_id))
    return {r["jogador_id"]: {"bonus": {**BONUS_VAZIO, **(r["bonus"] or {})}, "visao_extra": r["visao_extra"]}
            for r in linhas}


def subir_raridade(itens: List[Tuple[int, int]], raridade_de: Mapping[int, str],
                   tabela: Mapping[str, List[Tuple[int, int, int, int]]], sorte: int,
                   rnd: random.Random) -> List[Tuple[int, int]]:
    """Talismã da Sorte: cada item tem `sorte`% de virar um sorteado da raridade de cima
    (drop_raridade: carta, peso, qtd_min, qtd_max). Lendário fica como está. Puro."""
    if sorte <= 0:
        return list(itens)
    saida = []
    for carta, qtd in itens:
        atual = raridade_de.get(carta)
        acima = RARIDADES[RARIDADES.index(atual) + 1] if atual in RARIDADES[:-1] else None
        opcoes = tabela.get(acima, []) if acima else []
        if opcoes and rnd.random() * 100 < sorte:
            nova, _, minimo, maximo = rnd.choices(opcoes, weights=[o[1] for o in opcoes])[0]
            saida.append((nova, rnd.randint(minimo, maximo)))
        else:
            saida.append((carta, qtd))
    return saida


def com_sorte(cur, itens: List[Tuple[int, int]], jogador_id: Optional[int], rnd: random.Random) -> List[Tuple[int, int]]:
    """Drop/baú de quem tem o Talismã da Sorte na mochila (sem dono ou sem talismã, igual)."""
    if not itens or jogador_id is None:
        return list(itens)
    sorte = bonus(cur, jogador_id)["sorte"]
    if sorte <= 0:
        return list(itens)
    cur.execute("SELECT id, raridade FROM carta WHERE id = ANY(%s)", ([c for c, _ in itens],))
    raridade_de = {r["id"]: r["raridade"] for r in cur.fetchall()}
    cur.execute("SELECT raridade, carta_id, peso, qtd_min, qtd_max FROM drop_raridade ORDER BY raridade, carta_id")
    tabela: Dict[str, List[Tuple[int, int, int, int]]] = {}
    for r in cur.fetchall():
        tabela.setdefault(r["raridade"], []).append((r["carta_id"], r["peso"], r["qtd_min"], r["qtd_max"]))
    return subir_raridade(itens, raridade_de, tabela, sorte, rnd)
