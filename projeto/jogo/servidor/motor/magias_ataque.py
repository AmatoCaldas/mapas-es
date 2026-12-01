"""Magias de ataque e terreno (v3, onda 2, pacote Ia): o que cada pergaminho faz além do golpe.

O golpe (tiles, alvos, dano × fator, empurrão) já saiu de motor/golpes.py com o padrão da carta;
aqui entra a mecânica própria, na mesma transação da jogada (motor/magias.py chama pelo id):

| Carta | Padrão | Mecânica | `magia` na mensagem `jogada` |
|---|---|---|---|
| 1 Lança de Gelo | PROJETIL | CONGELADO 1 no 1º (efeito da carta) + **gelo** no tile dele: LENTO 2 por 3 rodadas | gelo: tiles, rodadas |
| 2 Bola de Fogo | AREA 1 | QUEIMADURA 2 em quem pegou + **chão em chamas** na área por 2 rodadas | chamas: tiles, rodadas |
| 6 Raio | CORRENTE | **dobra** em quem está MOLHADO (efeito, colado na Água, em poça ou gelo) | corrente: cadeia, molhados |
| 8 Chuva de Pedras | CHUVA 3 | 3 impactos sorteados (semente da jogada: o mesmo lance cai igual) | chuva: impactos |
| 9 Sopro Gélido | CONE 3 | o efeito da carta (LENTO 2) em todos do cone | cone: tiles |
| 12 Muralha de Pedra | MURALHA 3 | **parede** por 3 rodadas: o tile mirado precisa estar livre; dos lados, só onde há chão livre (RN54). Bloqueia andar e projétil | muralha: tiles, rodadas |
| 55 Teleporte | PONTO | o herói **pisca** até o tile vazio (sem sangrar) e pega o que estiver nele; num tile com quem ele não vê (tocaia, névoa, Manto) é emboscada: gasta e fica | teleporte: de, para, coletas, emboscada? |
| 58 Tremor | GIRO + empurra 1 | acerta e empurra todos em volta; quem bate em algo leva +2 | tremor: tiles |
| 61 Bomba de Fumaça | AREA 1 | **fumaça** por 2 rodadas: bloqueia projétil e a visão no PvPvE; deixa andar | fumaca: tiles, rodadas |

Bomba (39), Pólvora (40) e Adagas de Arremesso (52) são só o golpe (AREA, UNICO, PROJETIL).
Os efeitos da Lança (CONGELADO 1) e do Sopro (LENTO 2) são os do contrato (22_itens_v3.sql).

Terreno temporário: `obstaculo` (muralha/fumaça; expira na virada da rodada, RN55) e o chão mágico
em `tile_perigo` (magia = true). O chão mágico pega inimigos e, no PvPvE, jogadores de OUTRO grupo
(RN56): quem pisa leva o efeito na hora (gatilhos do 23_magias_ataque.sql) e quem está em cima no
começo da fase dos inimigos leva de novo (`tique_perigos`). Quem respeita os obstáculos: andar
(partidas.mover), inimigos (ia.py e chefes), golpes (golpes.mapa_do_golpe), visão do PvPvE (pvpve.py).
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from . import efeitos, mochila
from .banco import RegraErro, consultar

Pos = Tuple[int, int]
Chave = Tuple[str, int]

LANCA_DE_GELO, BOLA_DE_FOGO, RAIO, CHUVA_DE_PEDRAS, SOPRO_GELIDO = 1, 2, 6, 8, 9
MURALHA_DE_PEDRA, TELEPORTE, TREMOR, BOMBA_DE_FUMACA = 12, 55, 58, 61
MURALHA, FUMACA = "MURALHA", "FUMACA"
RODADAS_OBSTACULO = {MURALHA: 3, FUMACA: 2}
RODADAS_CHAMAS, DURACAO_CHAMAS = 2, 1       # o chão queima 2 fases; quem pisa queima 1 (renova se ficar)
RODADAS_GELO, DURACAO_GELO = 3, 2           # gelo dura 3 fases; LENTO 2 vale também na rodada seguinte
AGUA = 5
MOLHAM = ("VENENO", "LENTO")                # poça (do chefe) e gelo molham quem está em cima
PROJETEIS = ("PROJETIL", "PERFURANTE", "RICOCHETE")   # a fumaça só segura o que voa
FATOR_MOLHADO, FATOR_MAXIMO = 2, 200        # ×2 no molhado; jogada_alvo aceita fator até 2,0
SO_TERRENO = (BOMBA_DE_FUMACA,)             # a área é só onde a nuvem fica: ninguém "recebe" a carta


# ------------------------------------------------------------------ leitura (estado, mapa do golpe, IA)
def obstaculos(cur, partida_id: int) -> List[dict]:
    cur.execute("SELECT x, y, tipo, rodadas FROM obstaculo WHERE partida_id = %s ORDER BY tipo, y, x",
                (partida_id,))
    return [dict(r) for r in cur.fetchall()]


def tiles_de(lista: Iterable[Mapping], *tipos: str) -> Set[Pos]:
    return {(o["x"], o["y"]) for o in lista if o["tipo"] in tipos}


def muralhas(cur, partida_id: int) -> Set[Pos]:
    return tiles_de(obstaculos(cur, partida_id), MURALHA)


def bloqueios(cur, partida_id: int, padrao: str | None) -> Set[Pos]:
    """Obstáculos que seguram o golpe: a muralha segura tudo (e ninguém é empurrado para dentro
    dela); a fumaça só segura projétil (PROJETIL, PERFURANTE, RICOCHETE)."""
    tipos = (MURALHA, FUMACA) if padrao in PROJETEIS else (MURALHA,)
    return tiles_de(obstaculos(cur, partida_id), *tipos)


def agrupar_perigos(linhas: Iterable[Mapping]) -> List[dict]:
    grupos: Dict[Tuple[str, int], list] = {}
    for r in linhas:
        grupos.setdefault((r["efeito"], r["rodadas"]), []).append([r["x"], r["y"]])
    return [{"efeito": e, "rodadas": n, "tiles": tiles} for (e, n), tiles in grupos.items()]


def para_estado(partida_id: int) -> dict:
    """`obstaculos` e `perigos` do estado (em todos os modos; a masmorra repete os perigos)."""
    obst = consultar("SELECT x, y, tipo, rodadas FROM obstaculo WHERE partida_id = %s ORDER BY tipo, y, x",
                     (partida_id,))
    perigos = consultar("""SELECT x, y, efeito, rodadas FROM tile_perigo WHERE partida_id = %s
                           ORDER BY efeito, rodadas, y, x""", (partida_id,))
    return {"obstaculos": obst, "perigos": agrupar_perigos(perigos)}


# ------------------------------------------------------------------ MOLHADO (Raio)
def _agua(cur, p: Mapping) -> Set[Pos]:
    if p["modo"] == "MASMORRA":
        cur.execute("SELECT x, y FROM andar_tile WHERE partida_id = %s AND numero = %s AND terreno_id = %s",
                    (p["id"], p["andar"], AGUA))
    else:
        cur.execute("SELECT x, y FROM tile WHERE regiao_id = %s AND terreno_id = %s", (p["regiao_id"], AGUA))
    return {(r["x"], r["y"]) for r in cur.fetchall()}


def molhados(cur, p: Mapping, atingidos: Iterable[Any]) -> Set[Chave]:
    """Quem do golpe está MOLHADO: efeito MOLHADO, colado (4 vizinhos) na Água ou em poça/gelo."""
    atingidos = list(atingidos)
    if not atingidos:
        return set()
    agua = _agua(cur, p)
    cur.execute("SELECT x, y FROM tile_perigo WHERE partida_id = %s AND efeito = ANY(%s)", (p["id"], list(MOLHAM)))
    poca = {(r["x"], r["y"]) for r in cur.fetchall()}
    por_alvo = efeitos.por_alvo(e for e in efeitos.listar(cur, p["id"]) if e.efeito == "MOLHADO")
    saida = set()
    for a in atingidos:
        beira = any((a.x + dx, a.y + dy) in agua for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        if efeitos.molhado(por_alvo.get((a.tipo, a.id), []), beira, (a.x, a.y) in poca):
            saida.add((a.tipo, a.id))
    return saida


def preparar(cur, p: Mapping, carta: Mapping, resultado):
    """Antes de gravar os alvos (golpes.golpear): o Raio dobra o fator de quem está molhado; magia que
    só mexe no mapa (fumaça) não aplica nada em quem está na área — senão o bônus de cura do
    Clérigo (RN18) viraria uma cura de graça nos aliados dentro da nuvem."""
    if int(carta["id"]) in SO_TERRENO:
        return replace(resultado, atingidos=(), movimentos=())
    if int(carta["id"]) != RAIO or not resultado.atingidos:
        return resultado
    agua = molhados(cur, p, resultado.atingidos)
    novos = tuple(replace(a, pct=min(FATOR_MAXIMO, a.pct * FATOR_MOLHADO)) if (a.tipo, a.id) in agua else a
                  for a in resultado.atingidos)
    return replace(resultado, atingidos=novos)


# ------------------------------------------------------------------ gravar terreno
def _lista(tiles: Iterable[Pos]) -> List[List[int]]:
    return [[int(t[0]), int(t[1])] for t in tiles]


def _chao_magico(cur, ctx, tiles: Iterable[Pos], efeito: str, rodadas: int, duracao: int) -> List[List[int]]:
    """Chão mágico (RN56) nos tiles que são chão e não têm muralha. Renova o que já existia."""
    tiles = list(tiles)
    if not tiles:
        return []
    pid = ctx.partida["id"]
    cur.execute("""
        INSERT INTO tile_perigo (partida_id, x, y, efeito, rodadas, duracao, magia, aplicado_por)
        SELECT %s, u.x, u.y, %s, %s, %s, true, %s FROM unnest(%s::smallint[], %s::smallint[]) AS u (x, y)
        WHERE fn_tile_transitavel(%s, u.x, u.y)
          AND NOT EXISTS (SELECT 1 FROM obstaculo o WHERE o.partida_id = %s AND o.x = u.x AND o.y = u.y
                            AND o.tipo = 'MURALHA')
        ON CONFLICT (partida_id, x, y, efeito) DO UPDATE
            SET rodadas = greatest(tile_perigo.rodadas, EXCLUDED.rodadas),
                duracao = greatest(tile_perigo.duracao, EXCLUDED.duracao),
                aplicado_por = CASE WHEN tile_perigo.magia THEN EXCLUDED.aplicado_por ELSE tile_perigo.aplicado_por END
        RETURNING x, y""",
                (pid, efeito, rodadas, duracao, ctx.lancador["jogador_id"],
                 [t[0] for t in tiles], [t[1] for t in tiles], pid, pid))
    feitos = {(r["x"], r["y"]) for r in cur.fetchall()}
    return _lista(t for t in tiles if tuple(t) in feitos)


def _obstaculo(cur, ctx, tiles: Iterable[Pos], tipo: str) -> List[List[int]]:
    tiles = list(tiles)
    if not tiles:
        return []
    cur.execute("""
        INSERT INTO obstaculo (partida_id, x, y, tipo, rodadas, criado_por, jogada_id)
        SELECT %s, u.x, u.y, %s, %s, %s, %s FROM unnest(%s::smallint[], %s::smallint[]) AS u (x, y)
        ON CONFLICT (partida_id, x, y, tipo) DO UPDATE
            SET rodadas = greatest(obstaculo.rodadas, EXCLUDED.rodadas),
                criado_por = EXCLUDED.criado_por, jogada_id = EXCLUDED.jogada_id""",
                (ctx.partida["id"], tipo, RODADAS_OBSTACULO[tipo], ctx.lancador["jogador_id"], ctx.jogada["id"],
                 [t[0] for t in tiles], [t[1] for t in tiles]))
    return _lista(tiles)


def _onde_cabe_muralha(cur, partida_id: int, tiles: List[Pos]) -> List[Pos]:
    """Os tiles da muralha onde ela pode nascer (RN54), na ordem do padrão."""
    if not tiles:
        return []
    cur.execute("""SELECT u.x, u.y FROM unnest(%s::smallint[], %s::smallint[]) AS u (x, y)
                   WHERE fn_muralha_cabe(%s, u.x, u.y)""",
                ([t[0] for t in tiles], [t[1] for t in tiles], partida_id))
    livres = {(r["x"], r["y"]) for r in cur.fetchall()}
    return [t for t in tiles if tuple(t) in livres]


# ------------------------------------------------------------------ uma mecânica por carta
def _lanca_de_gelo(cur, ctx) -> Dict[str, Any]:
    """O efeito da carta (CONGELADO 1) já pegou no alvo; o tile dele vira gelo (quem fica, segue lento)."""
    primeiro = ctx.resultado.atingidos[0]
    tiles = _chao_magico(cur, ctx, [(primeiro.x, primeiro.y)], "LENTO", RODADAS_GELO, DURACAO_GELO)
    return {"magia": {"tipo": "gelo", "tiles": tiles, "rodadas": RODADAS_GELO}}


def _bola_de_fogo(cur, ctx) -> Dict[str, Any]:
    tiles = _chao_magico(cur, ctx, ctx.resultado.tiles, "QUEIMADURA", RODADAS_CHAMAS, DURACAO_CHAMAS)
    return {"magia": {"tipo": "chamas", "tiles": tiles, "rodadas": RODADAS_CHAMAS}}


def _raio(cur, ctx) -> Dict[str, Any]:
    atingidos = ctx.resultado.atingidos
    agua = molhados(cur, ctx.partida, atingidos)
    return {"magia": {"tipo": "corrente", "cadeia": [[a.x, a.y] for a in atingidos],
                      "molhados": [[a.x, a.y] for a in atingidos if (a.tipo, a.id) in agua]}}


def _chuva(cur, ctx) -> Dict[str, Any]:
    return {"magia": {"tipo": "chuva", "impactos": _lista(ctx.resultado.tiles)}}


def _sopro(cur, ctx) -> Dict[str, Any]:
    return {"magia": {"tipo": "cone", "tiles": _lista(ctx.resultado.tiles)}}


def _muralha(cur, ctx) -> Dict[str, Any]:
    """Mira-se a muralha num tile livre; os lados que tiverem alguém (ou não forem chão) ficam de fora.
    Mirada em quem o lançador não vê (aranha de tocaia, rival na névoa ou com o Manto), é emboscada:
    a carta se gasta, a muralha sobe só onde cabe e a mensagem não diz quem estava lá."""
    escondido = _escondido(cur, ctx, tuple(ctx.golpe.alvo))
    if escondido is None:
        _centro_livre(cur, ctx)
    livres = _onde_cabe_muralha(cur, ctx.partida["id"], list(ctx.resultado.tiles))
    if not livres and escondido is None:
        raise RegraErro("RN54: a muralha só nasce em chão livre — escolha um lugar sem ninguém em cima")
    tiles = _obstaculo(cur, ctx, livres, MURALHA)
    magia = {"tipo": "muralha", "tiles": tiles, "rodadas": RODADAS_OBSTACULO[MURALHA]}
    return {"magia": {**magia, "emboscada": escondido} if escondido else magia}


def _escondido(cur, ctx, tile: Pos) -> Optional[dict]:
    """Quem ocupa o tile sem o lançador ver: a aranha de tocaia (em qualquer modo; fica revelada) e,
    no PvPvE, inimigo na névoa, rival na névoa ou com o Manto e o lobo de outro grupo na névoa.
    Mirar ali é a mesma emboscada do mover: a carta se gasta (sem isso, a recusa sondava a névoa
    de graça — "precisa de um tile vazio" contra "deu certo")."""
    pid, (x, y) = ctx.partida["id"], tile
    cur.execute("""SELECT i.id, i.x, i.y, i.oculto, t.nome, t.tamanho, t.chefe FROM inimigo i
                   JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                   WHERE i.partida_id = %s AND i.vida_atual > 0
                     AND %s BETWEEN i.x AND i.x + t.tamanho - 1 AND %s BETWEEN i.y AND i.y + t.tamanho - 1""",
                (pid, x, y))
    inimigo = cur.fetchone()
    if inimigo and inimigo["oculto"]:
        cur.execute("UPDATE inimigo SET oculto = false WHERE id = %s", (inimigo["id"],))
        return {"inimigo_id": inimigo["id"], "nome": inimigo["nome"], "x": x, "y": y}
    if ctx.partida.get("modo") != "PVPVE":
        return None
    from . import pvpve                          # (o pvpve importa este módulo)
    gente = pvpve.gente_vista_do_banco(cur, ctx.partida)
    v = pvpve.Visao.de({"jogadores": gente, "obstaculos": obstaculos(cur, pid)}, ctx.lancador["jogador_id"])
    if inimigo and not inimigo.get("chefe") and not v.ve_unidade(inimigo):
        return {"inimigo_id": None, "x": x, "y": y}
    rival = next((g for g in gente if (g["x"], g["y"]) == (x, y) and g["resultado"] == "EM_JOGO"), None)
    if rival is not None and not v.ve_jogador(rival):
        return {"inimigo_id": None, "x": x, "y": y}
    cur.execute("SELECT dono_id FROM invocado WHERE partida_id = %s AND x = %s AND y = %s AND vida > 0", (pid, x, y))
    lobo = cur.fetchone()
    if lobo is not None and not v.ve_invocado({"dono": lobo["dono_id"], "x": x, "y": y}):
        return {"inimigo_id": None, "x": x, "y": y}
    return None


def _centro_livre(cur, ctx) -> None:
    """Carta de defesa mirada em quem não é aliado é a recusa de sempre (RN13); em aliado, RN54."""
    pid, (x, y) = ctx.partida["id"], ctx.golpe.alvo
    cur.execute("""SELECT 1 FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                   WHERE i.partida_id = %s AND %s BETWEEN i.x AND i.x + t.tamanho - 1
                     AND %s BETWEEN i.y AND i.y + t.tamanho - 1""", (pid, x, y))
    inimigo = cur.fetchone() is not None
    cur.execute("""SELECT grupo FROM participacao WHERE partida_id = %s AND resultado = 'EM_JOGO'
                   AND x = %s AND y = %s""", (pid, x, y))
    jogador = cur.fetchone()
    rival = jogador is not None and ctx.partida["modo"] == "PVPVE" and jogador["grupo"] != ctx.lancador["grupo"]
    if inimigo or rival:
        raise RegraErro("RN13: não há aliado no golpe para receber a carta de defesa "
                        "(a muralha se ergue num tile livre)")
    if jogador is not None:
        raise RegraErro("RN54: a muralha só nasce em chão livre — mire num tile sem ninguém")


def _teleporte(cur, ctx) -> Dict[str, Any]:
    if not ctx.resultado.tiles:
        escondido = _escondido(cur, ctx, tuple(ctx.golpe.alvo))
        if escondido is not None:            # emboscada: o pergaminho se gasta e o herói fica onde estava
            return {"magia": {"tipo": "teleporte", "de": list(ctx.golpe.origem), "para": None, "coletas": [],
                              "emboscada": escondido}}
        raise RegraErro("RN13: o teleporte precisa de um tile vazio e de chão (sem muralha) no alcance")
    para = ctx.resultado.tiles[0]
    pid, jogador = ctx.partida["id"], ctx.lancador["jogador_id"]
    cur.execute("SELECT set_config('mapas.teleporte', '1', true)")     # não anda: não abre o sangramento
    cur.execute("UPDATE participacao SET x = %s, y = %s WHERE partida_id = %s AND jogador_id = %s",
                (para[0], para[1], pid, jogador))
    cur.execute("SELECT set_config('mapas.teleporte', '', true)")
    coletas, _ = mochila.coletar_tile(cur, pid, jogador, para[0], para[1])
    return {"magia": {"tipo": "teleporte", "de": list(ctx.golpe.origem), "para": list(para), "coletas": coletas}}


def _tremor(cur, ctx) -> Dict[str, Any]:
    return {"magia": {"tipo": "tremor", "tiles": _lista(ctx.resultado.tiles)}}


def _fumaca(cur, ctx) -> Dict[str, Any]:
    tiles = _obstaculo(cur, ctx, ctx.resultado.tiles, FUMACA)
    return {"magia": {"tipo": "fumaca", "tiles": tiles, "rodadas": RODADAS_OBSTACULO[FUMACA]}}


MECANICAS: Dict[int, Callable[..., Dict[str, Any]]] = {
    LANCA_DE_GELO: _lanca_de_gelo, BOLA_DE_FOGO: _bola_de_fogo, RAIO: _raio, CHUVA_DE_PEDRAS: _chuva,
    SOPRO_GELIDO: _sopro, MURALHA_DE_PEDRA: _muralha, TELEPORTE: _teleporte, TREMOR: _tremor,
    BOMBA_DE_FUMACA: _fumaca,
}
# valem sem atingir ninguém: parede, teleporte e fumaça mexem no mapa, não em alguém
SEM_ALVO: Set[int] = {MURALHA_DE_PEDRA, TELEPORTE, BOMBA_DE_FUMACA}


# ------------------------------------------------------------------ fase dos inimigos: chão mágico
def tique_perigos(cur, p: Mapping) -> List[dict]:
    """Começo da fase dos inimigos: quem está no chão mágico leva o efeito (inimigos; no PvPvE,
    jogadores de outro grupo — RN56) e cada chão gasta uma rodada. Antes do retrato dos efeitos:
    a queimadura já arde nesta fase. Devolve as ações `efeito` (com `perigo`) para o cliente."""
    cur.execute("""SELECT x, y, efeito, duracao, aplicado_por FROM tile_perigo
                   WHERE partida_id = %s AND magia ORDER BY y, x, efeito""", (p["id"],))
    chao = [dict(r) for r in cur.fetchall()]
    if not chao:
        return []
    relato = _queimar_inimigos(cur, p, chao) + _queimar_rivais(cur, p, chao)
    cur.execute("DELETE FROM tile_perigo WHERE partida_id = %s AND magia AND rodadas <= 1", (p["id"],))
    cur.execute("UPDATE tile_perigo SET rodadas = rodadas - 1 WHERE partida_id = %s AND magia", (p["id"],))
    return relato


def _acao_efeito(tipo: str, alvo_id: int, efeito: str, vida: int, tile: Pos) -> dict:
    """Ação `efeito` de tique (como a poça do chefe): quem sofre vem em alvo_tipo/alvo_id; inimigo_id
    fica nulo — não é o inimigo agindo (ele ainda age depois, na mesma fase)."""
    return {"tipo": "efeito", "inimigo_id": None, "caminho": [],
            "alvo_tipo": tipo, "alvo_id": alvo_id, "efeito": efeito, "dano": 0, "vida": vida,
            "perigo": [tile[0], tile[1]]}


def _queimar_inimigos(cur, p: Mapping, chao: List[dict]) -> List[dict]:
    cur.execute("""SELECT i.id, i.x, i.y, i.vida_atual, i.oculto, t.tamanho FROM inimigo i
                   JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                   WHERE i.partida_id = %s AND i.vida_atual > 0 ORDER BY i.id""", (p["id"],))
    relato = []
    for i in cur.fetchall():
        vistos = set()
        for c in chao:
            if c["efeito"] in vistos or not (i["x"] <= c["x"] < i["x"] + i["tamanho"]
                                             and i["y"] <= c["y"] < i["y"] + i["tamanho"]):
                continue
            vistos.add(c["efeito"])
            efeitos.aplicar(cur, p["id"], efeitos.INIMIGO, i["id"], c["efeito"], c["duracao"],
                            aplicado_por=c["aplicado_por"])
            if not i["oculto"]:                     # a aranha de tocaia queima calada
                relato.append(_acao_efeito(efeitos.INIMIGO, i["id"], c["efeito"], i["vida_atual"], (c["x"], c["y"])))
    return relato


def _queimar_rivais(cur, p: Mapping, chao: List[dict]) -> List[dict]:
    if p["modo"] != "PVPVE":
        return []
    cur.execute("""SELECT jogador_id, x, y, vida, grupo, resultado FROM participacao
                   WHERE partida_id = %s ORDER BY jogador_id""", (p["id"],))
    gente = [dict(r) for r in cur.fetchall()]
    grupo_de = {g["jogador_id"]: g["grupo"] for g in gente}     # quem lançou pode já ter saído
    relato = []
    for g in gente:
        if g["vida"] == 0 or g["resultado"] != "EM_JOGO":
            continue
        for c in chao:
            dono = c["aplicado_por"]
            if (c["x"], c["y"]) != (g["x"], g["y"]) or (dono is not None and grupo_de.get(dono) == g["grupo"]):
                continue
            efeitos.aplicar(cur, p["id"], efeitos.JOGADOR, g["jogador_id"], c["efeito"], c["duracao"],
                            aplicado_por=dono)
            relato.append(_acao_efeito(efeitos.JOGADOR, g["jogador_id"], c["efeito"], g["vida"], (c["x"], c["y"])))
    return relato
