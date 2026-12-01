"""Golpes com padrão (v3, pacote N): a arma bate com formato — varredura, estocada, giro, cruz,
projétil, perfurante, ricochete… (motor/padroes.py).

Aqui o servidor lê o mapa e as unidades, calcula os alvos com padroes.py e grava, numa transação
só, a jogada (o banco valida posse, ações, fase, alcance até T e munição) e uma linha de
jogada_alvo por atingido (o gatilho do 21_golpes.sql aplica dano/cura/escudo × fator com escudo,
TANQUE, chefe, PvP ×2, efeito da carta e morto_por). Depois aplica o empurrão/puxão — o impacto
(+2) entra pelo mesmo gatilho. Consumíveis e pergaminhos seguem pela área da v2 (`retrato`/`alvos_v2`
só descrevem quem a área pegou, para a mensagem `jogada`).

v3 onda 2 (pacote Ia): o mapa do golpe tem os obstáculos temporários (muralha segura tudo; fumaça,
só projétil) e a magia ajusta os alvos antes de gravar (o Raio dobra no molhado) e mexe no mapa
depois do dano (motor/magias.py → motor/magias_ataque.py).
"""
from __future__ import annotations

from typing import Dict, List, Mapping, Optional, Tuple

from . import aliados, magias, magias_ataque, padroes
from .banco import RegraErro

BLOQUEIA_PROJETIL = (6, 8)        # Pedra e Parede (+ muralha/fumaça em magias_ataque.bloqueios)
PAREDE = 8                        # tile que falta no andar da masmorra é parede (expedicao.mapa_atual)
TAMANHO_CLASSICO = 32
Pos = Tuple[int, int]
Chave = Tuple[str, int]


# ------------------------------------------------------------------ leitura
def carta_lancada(cur, item_id: Optional[int], carta_id: Optional[int]) -> Optional[dict]:
    """A carta do item lançado (ou da carta, no cliente da v1). Posse e o resto quem confere é o banco."""
    cur.execute("""SELECT c.id, c.nome, c.categoria, c.alcance, c.area, c.tipo_item, c.padrao, c.padrao_params
                   FROM carta c WHERE c.id = coalesce((SELECT carta_id FROM item WHERE id = %s), %s)""",
                (item_id, carta_id))
    return cur.fetchone()


def tem_padrao(carta: Optional[Mapping]) -> bool:
    return bool(carta) and carta.get("padrao") is not None


def _partida(cur, partida_id: int) -> dict:
    cur.execute("SELECT id, modo, regiao_id, andar, rodada, situacao FROM partida WHERE id = %s", (partida_id,))
    p = cur.fetchone()
    if not p:
        raise RegraErro("Partida não encontrada.")
    return p


def _lancador(cur, partida_id: int, jogador_id: int) -> dict:
    cur.execute("""SELECT pa.jogador_id, pa.x, pa.y, pa.grupo, c.categoria_bonus, coalesce(c.bonus_alcance, 0) AS bonus_alcance
                   FROM participacao pa LEFT JOIN classe c ON c.id = pa.classe_id
                   WHERE pa.partida_id = %s AND pa.jogador_id = %s""", (partida_id, jogador_id))
    eu = cur.fetchone()
    if not eu:
        raise RegraErro("Você não está nesta partida.")
    return eu


def _alcance(carta: Mapping, eu: Mapping, amuleto: int = 0) -> int:
    """Alcance efetivo, o mesmo que o banco confere: RN18 (o Batedor alcança +1 nos ataques) e o
    amuleto (Pedra do Caçador: +1 em PROJETIL/PERFURANTE, fn_bonus_alcance do 24_magias_suporte.sql)."""
    bonus = eu["bonus_alcance"] if eu["categoria_bonus"] == carta["categoria"] else 0
    return carta["alcance"] + bonus + amuleto


def _bonus_amuleto(cur, jogador_id: int, padrao: Optional[str]) -> int:
    cur.execute("SELECT fn_bonus_alcance(%s, %s) AS b", (jogador_id, padrao))
    return int(cur.fetchone()["b"] or 0)


def _terreno(cur, p: Mapping) -> Tuple[int, int, Dict[Pos, Tuple[int, bool]]]:
    """(largura, altura, {tile: (terreno, transitável)}) do mapa onde a partida está."""
    if p["modo"] == "MASMORRA":
        cur.execute("SELECT largura, altura FROM andar WHERE partida_id = %s AND numero = %s", (p["id"], p["andar"]))
        andar = cur.fetchone()
        if andar:
            cur.execute("""SELECT t.x, t.y, t.terreno_id, te.transitavel FROM andar_tile t
                           JOIN terreno te ON te.id = t.terreno_id
                           WHERE t.partida_id = %s AND t.numero = %s""", (p["id"], p["andar"]))
            tiles = {(r["x"], r["y"]): (r["terreno_id"], r["transitavel"]) for r in cur.fetchall()}
            return andar["largura"], andar["altura"], tiles
    cur.execute("""SELECT t.x, t.y, t.terreno_id, te.transitavel FROM tile t JOIN terreno te ON te.id = t.terreno_id
                   WHERE t.regiao_id = %s""", (p["regiao_id"],))
    tiles = {(r["x"], r["y"]): (r["terreno_id"], r["transitavel"]) for r in cur.fetchall()}
    return TAMANHO_CLASSICO, TAMANHO_CLASSICO, tiles


def mapa_do_golpe(cur, p: Mapping, padrao: Optional[str] = None) -> padroes.Mapa:
    """Mapa para padroes.py: Pedra/Parede e a muralha seguram projétil (a fumaça também, se o golpe
    `padrao` voa); não transitável, corpo de inimigo morto, a vaga de quem já saiu e o invocado não
    recebem empurrão nem teleporte. Tile que falta no andar é parede."""
    largura, altura, tiles = _terreno(cur, p)
    bloqueia, intransitavel = set(magias_ataque.bloqueios(cur, p["id"], padrao)), set()
    padrao_vazio = (PAREDE, False) if p["modo"] == "MASMORRA" else (1, True)
    for y in range(altura):
        for x in range(largura):
            terreno, transitavel = tiles.get((x, y), padrao_vazio)
            if terreno in BLOQUEIA_PROJETIL:
                bloqueia.add((x, y))
            if not transitavel:
                intransitavel.add((x, y))
    cur.execute("SELECT x, y FROM inimigo WHERE partida_id = %s AND vida_atual = 0", (p["id"],))
    intransitavel |= {(r["x"], r["y"]) for r in cur.fetchall()}
    cur.execute("SELECT x, y FROM participacao WHERE partida_id = %s AND resultado <> 'EM_JOGO'", (p["id"],))
    intransitavel |= {(r["x"], r["y"]) for r in cur.fetchall()}
    intransitavel |= aliados.ocupados(cur, p["id"])     # o lobo: ninguém é empurrado nem teleporta para cima dele
    return padroes.Mapa(largura, altura, frozenset(bloqueia), frozenset(intransitavel))


def unidades_do_golpe(cur, p: Mapping, grupo) -> List[padroes.Unidade]:
    """Quem ocupa o mapa, do ponto de vista de quem golpeia: jogadores no mapa (no PvPvE, de outro
    grupo = INIMIGO) e inimigos vivos (o oculto também: a flecha acha a aranha de tocaia)."""
    pvp = p["modo"] == "PVPVE"
    cur.execute("""SELECT jogador_id, x, y, vida, grupo FROM participacao
                   WHERE partida_id = %s AND resultado = 'EM_JOGO' ORDER BY jogador_id""", (p["id"],))
    unidades = [padroes.Unidade("JOGADOR", r["jogador_id"], r["x"], r["y"],
                                padroes.INIMIGO if pvp and r["grupo"] != grupo else padroes.ALIADO,
                                caido=r["vida"] == 0)
                for r in cur.fetchall()]
    cur.execute("""SELECT i.id, i.x, i.y, t.tamanho, t.chefe FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                   WHERE i.partida_id = %s AND i.vida_atual > 0 ORDER BY i.id""", (p["id"],))
    unidades += [padroes.Unidade("INIMIGO", r["id"], r["x"], r["y"], padroes.INIMIGO, r["tamanho"],
                                 fixo=bool(r["chefe"]) or r["tamanho"] > 1)
                 for r in cur.fetchall()]
    return unidades


# ------------------------------------------------------------------ o golpe
def golpear(cur, partida_id: int, jogador_id: int, carta: Mapping, item_id: Optional[int],
            carta_id: Optional[int], municao_id: Optional[int], x: int, y: int) -> dict:
    """Arma com padrão: jogada + alvos + empurrões na transação do chamador. Devolve os campos da
    mensagem `jogada` (sem mortes/situação, que o partidas.lancar completa)."""
    p = _partida(cur, partida_id)
    eu = _lancador(cur, partida_id, jogador_id)
    alcance = _alcance(carta, eu, _bonus_amuleto(cur, jogador_id, carta["padrao"]))
    golpe = padroes.Golpe(carta["padrao"], (eu["x"], eu["y"]), (x, y), carta["categoria"], alcance,
                          dict(carta["padrao_params"] or {}),
                          padroes.semente_jogada(partida_id, p["rodada"], jogador_id, (x, y)))
    mapa = mapa_do_golpe(cur, p, golpe.padrao)
    unidades = unidades_do_golpe(cur, p, eu["grupo"])
    resultado = magias_ataque.preparar(cur, p, carta, padroes.calcular(golpe, mapa, unidades))
    cur.execute("""INSERT INTO jogada (partida_id, jogador_id, carta_id, item_id, municao_id, alvo_x, alvo_y)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   RETURNING id, carta_id, item_id, municao_id, municao_carta_id""",
                (partida_id, jogador_id, carta_id, item_id, municao_id, x, y))
    jogada = cur.fetchone()                          # as regras de sempre já passaram (ou deram erro)
    if not resultado.atingidos and not magias.dispensa_alvo(int(carta["id"])):
        raise RegraErro(_sem_alvo(golpe, resultado, unidades, p["modo"] == "PVPVE"))
    efeitos = _gravar_alvos(cur, jogada["id"], resultado.atingidos)
    movimentos = _empurrar(cur, p, jogada["id"], golpe, resultado, efeitos, eu["grupo"])
    # v3 onda 2: a mecânica própria da magia (parede, teleporte, invocação…) depois do dano
    extra = magias.aplicar(cur, magias.Contexto(p, eu, carta, golpe, resultado, jogada, efeitos, movimentos))
    cur.execute("SELECT efeito FROM jogada WHERE id = %s", (jogada["id"],))
    jogada["efeito"] = cur.fetchone()["efeito"]
    alvos = [{"tipo": a.tipo, "id": a.id, "x": a.x, "y": a.y, "efeito": efeitos[(a.tipo, a.id)]}
             for a in resultado.atingidos]
    return {"jogada": jogada, "alvos": alvos, "tiles": [list(t) for t in resultado.tiles],
            "movimentos": movimentos, "area_alvos": [[a["x"], a["y"]] for a in alvos], **extra}


def _gravar_alvos(cur, jogada_id: int, atingidos) -> Dict[Chave, int]:
    efeitos: Dict[Chave, int] = {}
    for a in atingidos:
        cur.execute("""INSERT INTO jogada_alvo (jogada_id, alvo_tipo, alvo_id, x, y, fator)
                       VALUES (%s, %s, %s, %s, %s, %s) RETURNING efeito""",
                    (jogada_id, a.tipo, a.id, a.x, a.y, a.fator))
        efeitos[(a.tipo, a.id)] = cur.fetchone()["efeito"]
    return efeitos


def _sem_alvo(golpe: padroes.Golpe, r: padroes.Resultado, unidades, pvp: bool) -> str:
    """Por que o golpe não pegou ninguém — a jogada é desfeita e a ação não é gasta."""
    if golpe.padrao == "PROPRIO" or golpe.padrao == "DOMO" or golpe.categoria != padroes.ATAQUE:
        return f"RN13: não há aliado no golpe para receber a carta de {golpe.categoria.lower()}"
    if r.bloqueio is not None:
        if any(r.bloqueio in u.corpo() for u in unidades):
            return "RN13: tem um aliado na linha de tiro"
        return "RN13: o terreno bloqueia o golpe nessa direção"
    if pvp and any(u.lado == padroes.ALIADO and (u.x, u.y) in r.tiles and (u.x, u.y) != golpe.origem
                   for u in unidades):
        return "RN40: não dá para atacar o seu próprio grupo"
    return "RN13: não há {} {}".format("alvo de pé" if pvp else "inimigo vivo",
                                       "nesse tile" if golpe.padrao == "UNICO" else "no golpe")


# ------------------------------------------------------------------ empurrar e puxar
def _empurrar(cur, p: Mapping, jogada_id: int, golpe: padroes.Golpe, r: padroes.Resultado,
              efeitos: Dict[Chave, int], grupo) -> List[dict]:
    """Recalcula o empurrão com o mapa de agora (quem morreu no golpe não anda e o corpo fica no
    tile), move um por um (RN06 vale a cada UPDATE) e grava o impacto de quem bateu em algo."""
    if not r.movimentos:
        return []
    p = _partida(cur, p["id"])
    if p["situacao"] != "EM_ANDAMENTO":
        return []
    unidades = unidades_do_golpe(cur, p, grupo)
    de_pe = {u.chave: u for u in unidades if not u.caido}          # rival derrubado no golpe fica onde caiu
    alvos = [de_pe[(a.tipo, a.id)] for a in r.atingidos if (a.tipo, a.id) in de_pe]
    movimentos = padroes.resolver_movimentos(golpe, mapa_do_golpe(cur, p, golpe.padrao), unidades, alvos)
    saida = []
    for m in movimentos:
        if m.para != m.de:
            _mover(cur, p["id"], m)
        if m.impacto:
            cur.execute("""UPDATE jogada_alvo SET impacto = impacto + %s
                           WHERE jogada_id = %s AND alvo_tipo = %s AND alvo_id = %s RETURNING efeito""",
                        (m.impacto, jogada_id, m.tipo, m.id))
            efeitos[(m.tipo, m.id)] = cur.fetchone()["efeito"]
        saida.append({"tipo": m.tipo, "id": m.id, "de": list(m.de), "para": list(m.para), "impacto": m.impacto})
    return saida


def _mover(cur, partida_id: int, m: padroes.Movimento) -> None:
    if m.tipo == "INIMIGO":
        cur.execute("UPDATE inimigo SET x = %s, y = %s WHERE id = %s AND partida_id = %s",
                    (m.para[0], m.para[1], m.id, partida_id))
    else:                       # o gatilho de sangramento conta os tiles; o de perigo pega a poça
        cur.execute("UPDATE participacao SET x = %s, y = %s WHERE partida_id = %s AND jogador_id = %s",
                    (m.para[0], m.para[1], partida_id, m.id))


# ------------------------------------------------------------------ v2 (consumíveis): quem a área pegou
def retrato(cur, partida_id: int, carta: Mapping, x: int, y: int) -> Dict[Chave, dict]:
    """Antes/depois da jogada da v2: vida (ataque e cura) ou escudo (defesa) de quem está na área."""
    raio = carta["area"]
    if carta["categoria"] == "ATAQUE":
        cur.execute("""SELECT i.id, i.x, i.y, i.vida_atual AS valor FROM inimigo i
                       JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                       WHERE i.partida_id = %s AND i.vida_atual > 0
                         AND abs(least(greatest(%s, i.x), i.x + t.tamanho - 1) - %s)
                           + abs(least(greatest(%s, i.y), i.y + t.tamanho - 1) - %s) <= %s ORDER BY i.id""",
                    (partida_id, x, x, y, y, raio))
        fotos = {("INIMIGO", r["id"]): dict(r) for r in cur.fetchall()}
        campo = "vida"
    else:
        fotos = {}
        campo = "escudo" if carta["categoria"] == "DEFESA" else "vida"
    cur.execute(f"""SELECT jogador_id AS id, x, y, {campo} AS valor FROM participacao
                    WHERE partida_id = %s AND resultado = 'EM_JOGO' AND abs(x - %s) + abs(y - %s) <= %s
                    ORDER BY jogador_id""", (partida_id, x, y, raio))
    fotos.update({("JOGADOR", r["id"]): dict(r) for r in cur.fetchall()})
    return fotos


def alvos_v2(cur, partida_id: int, carta: Mapping, antes: Dict[Chave, dict]) -> List[dict]:
    """Quem mudou com a jogada da v2 e quanto (dano tirado, escudo ou cura dados)."""
    alvos = []
    for (tipo, id_), foto in antes.items():
        if tipo == "INIMIGO":
            cur.execute("SELECT vida_atual AS valor FROM inimigo WHERE id = %s", (id_,))
        else:
            campo = "escudo" if carta["categoria"] == "DEFESA" else "vida"
            cur.execute(f"SELECT {campo} AS valor FROM participacao WHERE partida_id = %s AND jogador_id = %s",
                        (partida_id, id_))
        agora = cur.fetchone()
        if agora is None:
            continue
        diferenca = (foto["valor"] - agora["valor"]) if carta["categoria"] == "ATAQUE" else (agora["valor"] - foto["valor"])
        if diferenca > 0:
            alvos.append({"tipo": tipo, "id": id_, "x": foto["x"], "y": foto["y"], "efeito": diferenca})
    return alvos


def tiles_v2(cur, partida_id: int, carta: Mapping, x: int, y: int) -> List[List[int]]:
    p = _partida(cur, partida_id)
    largura = altura = TAMANHO_CLASSICO
    if p["modo"] == "MASMORRA":
        cur.execute("SELECT largura, altura FROM andar WHERE partida_id = %s AND numero = %s", (p["id"], p["andar"]))
        andar = cur.fetchone()
        if andar:
            largura, altura = andar["largura"], andar["altura"]
    return [list(t) for t in padroes.losango((x, y), carta["area"], padroes.Mapa(largura, altura))]
