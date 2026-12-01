"""Invocados (v3, onda 2, pacote Ib): o Lobo Espiritual e quem mais vier lutar do lado dos jogadores.

| Regra | Detalhe |
|---|---|
| Nasce | Pergaminho do Lobo Espiritual (57) num tile livre a 1 do herói; 1 invocado por jogador (RN58) |
| Age | na fase dos inimigos, ANTES deles: anda até `passos` tiles até encostar no inimigo vivo e visível mais perto e morde (`dano`); sem inimigo a até PERCEPCAO, volta para perto do dono |
| Apanha | os inimigos o enxergam como um jogador (ia.Alvo com id negativo) e batem nele; vida 0 = some |
| Dura | `rodadas` fases dos inimigos; no fim da última ele some |
| Abate | o que o lobo derruba é do dono (XP, ouro, drop) |
| Masmorra | fica no andar onde nasceu: descer o deixa para trás |

Ações novas em `fase_inimigos.acoes[]` (inimigo_id null):
  {tipo: 'invocado', invocado_id, dono, caminho, alvo: inimigo_id | null, dano, vida (do inimigo depois)}
  {tipo: 'invocado_sumiu', invocado_id, dono, x, y, motivo: 'tempo'}
(no PvPvE, quem é de outro grupo recebe `dono: null` e só o que o lobo fez no raio dele)
Golpe de inimigo num invocado: a ação `atacar` vem com `ataca: null` e `invocado: id` (vida 0 = o
invocado caiu e sumiu); em `investida`/`explodir`, o atingido vem como {invocado, vida, escudo}.
O estado traz `invocados: [{id, tipo, sprite, x, y, vida, vida_maxima, dono, rodadas}]`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Mapping, Optional

from . import grade, ia
from .banco import RegraErro, consultar

LOBO = "LOBO_ESPIRITUAL"
SPRITE = {LOBO: "lobo_espiritual"}
LOBO_PADRAO = {"vida": 12, "dano": 4, "rodadas": 3, "passos": 4}
PERCEPCAO = 8                   # o lobo fareja inimigos a até isso (Manhattan)
Posicao = tuple[int, int]


@dataclass(frozen=True)
class Presa:
    """Inimigo que o invocado pode morder (corpo inteiro: o chefe 2×2 conta pelos 4 tiles)."""
    id: int
    pos: Posicao
    tamanho: int = 1

    def corpo(self) -> list[Posicao]:
        return [(self.pos[0] + i, self.pos[1] + j) for j in range(self.tamanho) for i in range(self.tamanho)]

    def distancia(self, p: Posicao) -> int:
        return min(grade.distancia(p, q) for q in self.corpo())


# ------------------------------------------------------------------ regras puras
def planejar(pos: Posicao, passos: int, presas: list[Presa], dono: Optional[Posicao],
             livre: Callable[[Posicao], bool], tamanho: int = grade.TAMANHO,
             parar: Optional[Callable[[Posicao], bool]] = None) -> tuple[list[Posicao], Optional[Presa]]:
    """(caminho, presa mordida) do invocado: a presa mais perto ao alcance do faro; encosta e morde.
    Sem presa, segue o dono (para ao lado dele). `livre` = por onde passa (o lobo fantasma atravessa
    os aliados — senão entala atrás do dono no corredor); `parar` = onde pode terminar."""
    parar = parar or livre
    perto = [p for p in presas if p.distancia(pos) <= PERCEPCAO]
    if not perto:
        return _seguir(pos, passos, dono, livre, parar, tamanho), None
    presa = min(perto, key=lambda p: (p.distancia(pos), p.id))
    if presa.distancia(pos) == 1:
        return [], presa
    vizinhos = {v for q in presa.corpo() for v in grade.vizinhos(q, tamanho)} - set(presa.corpo())
    rota = _rota(pos, [v for v in vizinhos if parar(v)], passos, livre, parar, tamanho)
    fim = rota[-1] if rota else pos
    mordida = next((p for p in sorted(perto, key=lambda p: (p.distancia(fim), p.id)) if p.distancia(fim) == 1), None)
    return rota, mordida


def _rota(pos: Posicao, destinos: list[Posicao], passos: int, livre: Callable[[Posicao], bool],
          parar: Callable[[Posicao], bool], tamanho: int) -> list[Posicao]:
    """Caminho cortado nos passos, recuando até um tile onde dá para parar."""
    rota = (grade.caminho(pos, destinos, livre, tamanho=tamanho) or [])[:passos]
    while rota and not parar(rota[-1]):
        rota.pop()
    return rota


def _seguir(pos: Posicao, passos: int, dono: Optional[Posicao], livre: Callable[[Posicao], bool],
            parar: Callable[[Posicao], bool], tamanho: int) -> list[Posicao]:
    if dono is None or grade.distancia(pos, dono) <= 1:
        return []
    return _rota(pos, [v for v in grade.vizinhos(dono, tamanho) if parar(v)], passos, livre, parar, tamanho)


# ------------------------------------------------------------------ banco
def _andar_atual(cur, partida_id: int) -> Optional[int]:
    cur.execute("SELECT modo, andar FROM partida WHERE id = %s", (partida_id,))
    p = cur.fetchone()
    return p["andar"] if p and p["modo"] == "MASMORRA" else None


def listar(cur, partida_id: int) -> list[dict]:
    """Invocados em campo (na masmorra, só os do andar atual; os esquecidos lá em cima somem)."""
    andar = _andar_atual(cur, partida_id)
    if andar is not None:
        cur.execute("DELETE FROM invocado WHERE partida_id = %s AND andar IS DISTINCT FROM %s", (partida_id, andar))
    cur.execute("""SELECT id, tipo, sprite, x, y, vida, vida_maxima, dano, passos, rodadas, dono_id, grupo
                   FROM invocado WHERE partida_id = %s AND vida > 0 ORDER BY id""", (partida_id,))
    return [dict(r) for r in cur.fetchall()]


def publico(i: Mapping) -> dict:
    """Formato do estado (contrato da onda 2)."""
    return {"id": i["id"], "tipo": i["tipo"], "sprite": i["sprite"], "x": i["x"], "y": i["y"], "vida": i["vida"],
            "vida_maxima": i["vida_maxima"], "dono": i["dono_id"], "rodadas": i["rodadas"]}


def estado(partida_id: int) -> list[dict]:
    linhas = consultar("""SELECT i.id, i.tipo, i.sprite, i.x, i.y, i.vida, i.vida_maxima, i.dono_id, i.rodadas
                          FROM invocado i JOIN partida p ON p.id = i.partida_id
                          WHERE i.partida_id = %s AND i.vida > 0
                            AND (p.modo <> 'MASMORRA' OR i.andar = p.andar) ORDER BY i.id""", (partida_id,))
    return [publico(i) for i in linhas]


def invocar(cur, partida_id: int, dono: Mapping, pos: Posicao, tipo: str = LOBO,
            params: Optional[Mapping] = None) -> dict:
    """Põe o invocado no tile (RN58 no banco: 1 por jogador e tile livre)."""
    numeros = {**LOBO_PADRAO, **{k: int(v) for k, v in (params or {}).items() if k in LOBO_PADRAO}}
    if any(pos == (i["x"], i["y"]) for i in listar(cur, partida_id)):
        raise RegraErro("RN58: já tem um invocado nesse tile")
    cur.execute("""INSERT INTO invocado (partida_id, dono_id, grupo, andar, tipo, sprite, x, y, vida, vida_maxima,
                                         dano, passos, rodadas)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   RETURNING id, tipo, sprite, x, y, vida, vida_maxima, dono_id, rodadas""",
                (partida_id, dono["jogador_id"], dono.get("grupo"), _andar_atual(cur, partida_id), tipo,
                 SPRITE[tipo], pos[0], pos[1], numeros["vida"], numeros["vida"], numeros["dano"],
                 numeros["passos"], numeros["rodadas"]))
    return publico(cur.fetchone())


def ocupados(cur, partida_id: int) -> set[Posicao]:
    return {(i["x"], i["y"]) for i in listar(cur, partida_id)}


def alvos(cur, partida_id: int) -> list[ia.Alvo]:
    """Os invocados como alvos da IA dos inimigos (id negativo)."""
    return [ia.Alvo(-i["id"], (i["x"], i["y"])) for i in listar(cur, partida_id)]


def ferir(cur, partida_id: int, invocado_id: int, dano: int) -> dict:
    """Golpe de inimigo num invocado; vida 0 = some do mapa."""
    cur.execute("""UPDATE invocado SET vida = greatest(vida - %s, 0)
                   WHERE partida_id = %s AND id = %s AND vida > 0 RETURNING vida""", (dano, partida_id, invocado_id))
    linha = cur.fetchone()
    vida = linha["vida"] if linha else 0
    if vida == 0:
        cur.execute("DELETE FROM invocado WHERE partida_id = %s AND id = %s", (partida_id, invocado_id))
    return {"invocado": invocado_id, "vida": vida, "escudo": 0}


def _presas(cur, partida_id: int) -> list[Presa]:
    cur.execute("""SELECT i.id, i.x, i.y, t.tamanho FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                   WHERE i.partida_id = %s AND i.vida_atual > 0 AND NOT i.oculto ORDER BY i.id""", (partida_id,))
    return [Presa(r["id"], (r["x"], r["y"]), r["tamanho"]) for r in cur.fetchall()]


def _ocupacao(cur, partida_id: int) -> tuple[set[Posicao], set[Posicao]]:
    """(tiles que bloqueiam: inimigos vivos e corpos, com o corpo inteiro, e invocados; tiles com
    jogador no mapa — dá para atravessar, não para parar)."""
    cur.execute("SELECT x, y FROM participacao WHERE partida_id = %s AND resultado = 'EM_JOGO'", (partida_id,))
    gente = {(r["x"], r["y"]) for r in cur.fetchall()}
    cur.execute("""SELECT i.x, i.y, t.tamanho FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                   WHERE i.partida_id = %s""", (partida_id,))
    bloqueio = set()
    for r in cur.fetchall():
        bloqueio |= set(Presa(0, (r["x"], r["y"]), r["tamanho"]).corpo())
    return bloqueio | ocupados(cur, partida_id), gente


def agir(cur, partida_id: int, livres: set[Posicao], tamanho: int = grade.TAMANHO) -> list[dict]:
    """Vez dos invocados (no começo da fase dos inimigos): andam e mordem. O abate é do dono."""
    relato = []
    for inv in listar(cur, partida_id):
        bloqueio, gente = _ocupacao(cur, partida_id)
        bloqueio.discard((inv["x"], inv["y"]))
        cur.execute("SELECT x, y FROM participacao WHERE partida_id = %s AND jogador_id = %s AND resultado = 'EM_JOGO'",
                    (partida_id, inv["dono_id"]))
        dono = cur.fetchone()
        rota, presa = planejar((inv["x"], inv["y"]), inv["passos"], _presas(cur, partida_id),
                               (dono["x"], dono["y"]) if dono else None,
                               lambda q: q in livres and q not in bloqueio, tamanho,  # noqa: B023 (planejar roda já, nesta volta)
                               parar=lambda q: q in livres and q not in bloqueio and q not in gente)  # noqa: B023
        if rota:
            cur.execute("UPDATE invocado SET x = %s, y = %s WHERE id = %s", (*rota[-1], inv["id"]))
        acao = {"tipo": "invocado", "inimigo_id": None, "invocado_id": inv["id"], "dono": inv["dono_id"],
                "caminho": [list(q) for q in rota], "alvo": None, "dano": 0}
        if presa:
            acao.update(alvo=presa.id, **_morder(cur, partida_id, inv, rota[-1] if rota else (inv["x"], inv["y"]), presa))
        if rota or presa:
            relato.append(acao)
    return relato


def _morder(cur, partida_id: int, inv: Mapping, de: Posicao, presa: Presa) -> dict:
    """Dano no inimigo pelos gatilhos de sempre (escudo, TANQUE de frente, chefe), em nome do dono."""
    cur.execute("SELECT fn_golpe_contexto(%s, %s, %s, false)", (inv["dono_id"], de[0], de[1]))
    cur.execute("""UPDATE inimigo SET vida_atual = vida_atual - least(%s, vida_atual), oculto = false
                   WHERE id = %s AND partida_id = %s AND vida_atual > 0
                   RETURNING vida_atual""", (inv["dano"], presa.id, partida_id))
    linha = cur.fetchone()
    cur.execute("SELECT fn_golpe_contexto(NULL, NULL, NULL, false)")
    return {"dano": inv["dano"], "vida": linha["vida_atual"] if linha else 0}


def expirar(cur, partida_id: int) -> list[dict]:
    """Fim da fase dos inimigos: cada invocado lutou mais uma; quem chegou a 0 rodadas some."""
    cur.execute("UPDATE invocado SET rodadas = greatest(rodadas - 1, 0) WHERE partida_id = %s", (partida_id,))
    cur.execute("DELETE FROM invocado WHERE partida_id = %s AND rodadas = 0 RETURNING id, x, y, dono_id",
                (partida_id,))
    return [{"tipo": "invocado_sumiu", "inimigo_id": None, "invocado_id": r["id"], "dono": r["dono_id"],
             "caminho": [], "x": r["x"], "y": r["y"], "motivo": "tempo"}
            for r in sorted(cur.fetchall(), key=lambda r: r["id"])]


def relato_do_alvo(alvo_id: Optional[int]) -> dict:
    """Ação de inimigo contra um invocado: `ataca` fica null e vai `invocado` (o cliente não confunde
    com um jogador)."""
    if alvo_id is not None and alvo_id < 0:
        return {"ataca": None, "invocado": -alvo_id}
    return {}
