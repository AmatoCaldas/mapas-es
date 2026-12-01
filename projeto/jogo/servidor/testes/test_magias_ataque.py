"""Magias de ataque e terreno (v3, onda 2, pacote Ia) contra o banco de desenvolvimento (PGDATABASE).

Cada pergaminho faz o que diz: gelo que congela e cobre o chão, fogo que deixa chamas, raio que
dobra no molhado, chuva determinística, sopro em cone, muralha que bloqueia caminho e flecha e some
depois, teleporte só para tile vazio, tremor que empurra com impacto, fumaça que segura tiro e
esconde no PvPvE; bomba, pólvora e adagas pelo padrão. Nos 3 modos onde faz sentido.
"""
from __future__ import annotations

import pytest

from motor import chao, efeitos, expedicao, ia, magias, magias_ataque, mochila, padroes, partidas, pvpve
from motor.banco import RegraErro, transacao
from testes.test_golpes import _Arena, _limpar, _novo_jogador, _soma, _sql  # noqa: F401 (fixture autouse)

LANCA_GELO, BOLA_FOGO, RAIO, CHUVA, SOPRO, MURALHA = 1, 2, 6, 8, 9, 12
BOMBA, POLVORA, ADAGAS, TELEPORTE, TREMOR, FUMACA = 39, 40, 52, 55, 58, 61
ARCO, FLECHA, POCAO = 23, 24, 17
GOBLIN = 1
AGUA = 5


@pytest.fixture()
def arena():
    return _Arena.classica()


def _alvos(r: dict) -> dict:
    return {a["id"]: a["efeito"] for a in r["alvos"]}


def _perigos(pid: int, magia: bool = True) -> dict:
    return {(r["x"], r["y"], r["efeito"]): r["rodadas"] for r in _sql(
        "SELECT x, y, efeito, rodadas FROM tile_perigo WHERE partida_id = %s AND magia = %s", (pid, magia))}


def _obstaculos(pid: int) -> dict:
    return {(r["x"], r["y"], r["tipo"]): r["rodadas"] for r in _sql(
        "SELECT x, y, tipo, rodadas FROM obstaculo WHERE partida_id = %s", (pid,))}


def _fase(pid: int) -> dict:
    """Fecha a fase dos jogadores (inimigos agem, a rodada vira)."""
    r = partidas.fase_inimigos(pid)
    assert r is not None
    return r


def _congelar_todos(a: _Arena) -> None:
    """Inimigos parados (CONGELADO renovado) para a cena não andar durante as fases."""
    with transacao() as cur:
        for r in _sql("SELECT id FROM inimigo WHERE partida_id = %s AND vida_atual > 0", (a.pid,)):
            efeitos.aplicar(cur, a.pid, efeitos.INIMIGO, r["id"], "CONGELADO", 9)


# ------------------------------------------------------------------ 1 Lança de Gelo
def test_lanca_de_gelo_congela_o_primeiro_e_deixa_gelo(arena):
    o = arena.lugar([(1, 0), (2, 0), (3, 0)])
    primeiro, atras = arena.inimigo(_soma(o, (2, 0))), arena.inimigo(_soma(o, (3, 0)))
    r = arena.lancar(arena.dar(LANCA_GELO), _soma(o, (3, 0)))
    gelo = _soma(o, (2, 0))
    assert _alvos(r) == {primeiro: 4} and arena.vida(atras) == 30            # projétil para no 1º
    assert r["magia"] == {"tipo": "gelo", "tiles": [list(gelo)], "rodadas": 3}
    assert arena.efeitos("INIMIGO", primeiro) == {"CONGELADO": 1}             # contrato: congela o 1º
    assert r["efeito_aplicado"] == "CONGELADO"
    assert _perigos(arena.pid) == {(*gelo, "LENTO"): 3}
    estado = partidas.estado(arena.pid)
    assert {"efeito": "LENTO", "rodadas": 3, "tiles": [list(gelo)]} in estado["perigos"]
    with transacao() as cur:                                                 # parado em cima do gelo
        efeitos.aplicar(cur, arena.pid, efeitos.INIMIGO, primeiro, "CONGELADO", 3)
    fase = _fase(arena.pid)
    pegou = [a for a in fase["acoes"] if a.get("alvo_id") == primeiro and a.get("perigo")]
    assert [(a["efeito"], tuple(a["perigo"])) for a in pegou] == [("LENTO", gelo)]
    assert arena.efeitos("INIMIGO", primeiro)["LENTO"] == 1                  # renovado no gelo, gasta 1
    assert _perigos(arena.pid) == {(*gelo, "LENTO"): 2}


def test_gelo_nao_pega_o_proprio_grupo(arena):
    o = arena.lugar([(1, 0), (2, 0)])
    alvo = arena.inimigo(_soma(o, (2, 0)))
    arena.lancar(arena.dar(LANCA_GELO), _soma(o, (2, 0)))
    _sql("DELETE FROM inimigo WHERE id = %s", (alvo,))
    arena.por(arena.aliados[0], _soma(o, (2, 0)))                           # o aliado pisa no gelo
    assert arena.efeitos("JOGADOR", arena.aliados[0]) == {}


# ------------------------------------------------------------------ 2 Bola de Fogo
def test_bola_de_fogo_deixa_chao_em_chamas_que_queima_quem_entra(arena):
    area = [(3, 0), (2, 0), (4, 0), (3, -1), (3, 1)]
    o = arena.lugar(area + [(5, 0), (1, 0)])
    centro = arena.inimigo(_soma(o, (3, 0)))
    fora = arena.inimigo(_soma(o, (5, 0)))
    r = arena.lancar(arena.dar(BOLA_FOGO), _soma(o, (3, 0)))
    assert _alvos(r) == {centro: 6} and arena.efeitos("INIMIGO", centro) == {"QUEIMADURA": 2}
    chamas = sorted(tuple(t) for t in r["magia"]["tiles"])
    assert r["magia"]["tipo"] == "chamas" and r["magia"]["rodadas"] == 2
    assert chamas == sorted(_soma(o, t) for t in area)
    _sql("UPDATE inimigo SET x = %s, y = %s WHERE id = %s", (*_soma(o, (4, 0)), fora))   # entra no fogo
    assert arena.efeitos("INIMIGO", fora) == {"QUEIMADURA": 1}
    dono = _sql("SELECT aplicado_por FROM efeito_ativo WHERE alvo_tipo = 'INIMIGO' AND alvo_id = %s", (fora,))
    assert dono == [{"aplicado_por": arena.heroi}]                          # o abate da queimadura é de quem lançou
    partidas.mover(arena.pid, arena.heroi, _soma(o, (2, 0)))                # o herói atravessa o próprio fogo
    assert arena.efeitos("JOGADOR", arena.heroi) == {}


def test_chamas_queimam_quem_fica_e_apagam_em_duas_fases(arena):
    o = arena.lugar([(2, 0), (3, 0), (4, 0), (3, -1), (3, 1)])
    alvo = arena.inimigo(_soma(o, (3, 0)), vida=60)
    arena.lancar(arena.dar(BOLA_FOGO), _soma(o, (3, 0)))
    _congelar_todos(arena)
    vida = arena.vida(alvo)
    _fase(arena.pid)
    assert arena.vida(alvo) == vida - 3 and len(_perigos(arena.pid)) == 5
    _fase(arena.pid)
    assert arena.vida(alvo) == vida - 6 and _perigos(arena.pid) == {}         # chão apagou
    assert partidas.estado(arena.pid)["perigos"] == []


# ------------------------------------------------------------------ 6 Raio
def test_raio_dobra_no_molhado_da_poca(arena):
    o = arena.lugar([(1, 0), (2, 0), (3, 0)])
    molhado, seco = arena.inimigo(_soma(o, (2, 0))), arena.inimigo(_soma(o, (3, 0)))
    _sql("INSERT INTO tile_perigo (partida_id, x, y, efeito, rodadas) VALUES (%s, %s, %s, 'VENENO', 3)",
         (arena.pid, *_soma(o, (2, 0))))                                     # poça do chefe
    r = arena.lancar(arena.dar(RAIO), _soma(o, (2, 0)))
    assert _alvos(r) == {molhado: 10, seco: 3}                               # 5 × 2 e 5 × 0,6
    assert r["magia"] == {"tipo": "corrente", "cadeia": [list(_soma(o, (2, 0))), list(_soma(o, (3, 0)))],
                          "molhados": [list(_soma(o, (2, 0)))]}
    fatores = _sql("SELECT alvo_id, fator FROM jogada_alvo WHERE jogada_id = %s ORDER BY fator DESC",
                   (r["jogada_id"],))
    assert [float(f["fator"]) for f in fatores] == [2.0, 0.6]


def test_raio_dobra_na_beira_dagua_e_no_efeito_molhado(arena):
    agua = {p for p, (t, _) in arena.tiles.items() if t == AGUA}
    beira = next(p for p in sorted(arena.tiles, key=lambda p: (abs(p[0] - 16) + abs(p[1] - 16), p))
                 if arena.tiles[p][1] and 1 <= p[1] <= 30 and p not in arena.usados
                 and any(_soma(p, d) in agua for d in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                 and any(arena.tiles.get(_soma(p, d), (0, False))[1] and _soma(p, d) not in agua
                         for d in ((2, 0), (-2, 0), (0, 2), (0, -2))))
    heroi = next(_soma(beira, d) for d in ((2, 0), (-2, 0), (0, 2), (0, -2))
                 if arena.tiles.get(_soma(beira, d), (0, False))[1])
    arena.por(arena.heroi, heroi)
    alvo = arena.inimigo(beira)
    assert _alvos(arena.lancar(arena.dar(RAIO), beira)) == {alvo: 10}
    _sql("DELETE FROM inimigo WHERE id = %s", (alvo,))
    seco = arena.lugar([(2, 0)])
    outro = arena.inimigo(_soma(seco, (2, 0)))
    with transacao() as cur:
        efeitos.aplicar(cur, arena.pid, efeitos.INIMIGO, outro, "MOLHADO", 2)
    assert _alvos(arena.lancar(arena.dar(RAIO), _soma(seco, (2, 0)))) == {outro: 10}


def test_raio_seco_nao_dobra(arena):
    o = arena.lugar([(1, 0), (2, 0)])
    alvo = arena.inimigo(_soma(o, (2, 0)))
    r = arena.lancar(arena.dar(RAIO), _soma(o, (2, 0)))
    assert _alvos(r) == {alvo: 5} and r["magia"]["molhados"] == []


# ------------------------------------------------------------------ 8 Chuva de Pedras
def test_chuva_de_pedras_e_deterministica(arena):
    quadrado = [(dx, dy) for dy in (-1, 0, 1) for dx in (2, 3, 4)]
    o = arena.lugar(quadrado + [(1, 0)])
    ids = {_soma(o, q): arena.inimigo(_soma(o, q)) for q in quadrado}
    alvo = _soma(o, (3, 0))
    p = _sql("SELECT rodada FROM partida WHERE id = %s", (arena.pid,))[0]
    golpe = padroes.Golpe("CHUVA", o, alvo, params={"impactos": 3},
                          semente=padroes.semente_jogada(arena.pid, p["rodada"], arena.heroi, alvo))
    esperado = list(padroes.calcular(golpe, padroes.Mapa(32, 32), []).tiles)
    r1 = arena.lancar(arena.dar(CHUVA), alvo)
    assert [tuple(t) for t in r1["magia"]["impactos"]] == esperado and len(set(esperado)) == 3
    assert _alvos(r1) == {ids[t]: 4 for t in esperado}
    r2 = arena.lancar(arena.dar(CHUVA), alvo)                                # mesma jogada → mesmo sorteio
    assert r2["magia"]["impactos"] == r1["magia"]["impactos"]


# ------------------------------------------------------------------ 9 Sopro Gélido
def test_sopro_gelido_em_cone_deixa_lento(arena):
    o = arena.lugar([(1, 0), (2, -1), (2, 0), (3, 2), (3, 0), (4, 0)])
    dentro = [arena.inimigo(_soma(o, q)) for q in ((1, 0), (2, -1), (3, 2))]
    longe = arena.inimigo(_soma(o, (4, 0)))
    r = arena.lancar(arena.dar(SOPRO), _soma(o, (1, 0)))
    assert _alvos(r) == {i: 3 for i in dentro} and arena.vida(longe) == 30
    assert r["magia"]["tipo"] == "cone" and len(r["magia"]["tiles"]) == 9
    assert all(arena.efeitos("INIMIGO", i) == {"LENTO": 2} for i in dentro)   # contrato da v3 (na v2: CONGELADO)
    assert r["efeito_aplicado"] == "LENTO"


# ------------------------------------------------------------------ 12 Muralha de Pedra
def test_muralha_bloqueia_caminho_e_flecha_e_some_depois(arena):
    parede = [(2, -1), (2, 0), (2, 1)]
    o = arena.lugar(parede + [(1, 0), (3, 0), (4, 0), (1, -1), (1, 1), (3, -1), (3, 1)])
    alvo = arena.inimigo(_soma(o, (4, 0)), vida=60)
    _congelar_todos(arena)
    r = arena.lancar(arena.dar(MURALHA), _soma(o, (2, 0)))
    assert r["magia"] == {"tipo": "muralha", "tiles": [list(_soma(o, q)) for q in parede], "rodadas": 3}
    assert r["alvos"] == [] and arena.eu()["acoes"] == 1
    assert {(o_["x"], o_["y"]) for o_ in partidas.estado(arena.pid)["obstaculos"]} == {_soma(o, q) for q in parede}
    with pytest.raises(RegraErro, match="Não dá para ficar"):
        partidas.mover(arena.pid, arena.heroi, _soma(o, (2, 0)))
    with pytest.raises(RegraErro, match="Longe demais"):                     # contornar custa 7 passos
        partidas.mover(arena.pid, arena.heroi, _soma(o, (3, 0)))
    arena.dar(FLECHA, 5)
    arco = arena.dar(ARCO)
    with pytest.raises(RegraErro, match="bloqueia"):
        arena.lancar(arco, _soma(o, (4, 0)))
    assert arena.vida(alvo) == 60 and arena.eu()["acoes"] == 1 and arena.quantidade(FLECHA) == 5
    for restam in (2, 1):
        _fase(arena.pid)
        assert set(_obstaculos(arena.pid).values()) == {restam}
    _fase(arena.pid)
    assert _obstaculos(arena.pid) == {}                                      # 3 viradas: caiu
    arena.por(arena.heroi, o)
    _sql("DELETE FROM inimigo WHERE partida_id = %s AND id > %s", (arena.pid, alvo))   # reforços que chegaram
    _sql("UPDATE inimigo SET x = %s, y = %s WHERE id = %s", (*_soma(o, (4, 0)), alvo))
    assert _alvos(arena.lancar(arco, _soma(o, (4, 0)))) == {alvo: 3}


def test_muralha_nao_nasce_em_cima_de_unidade(arena):
    o = arena.lugar([(2, -1), (2, 0), (2, 1), (1, 0)])
    lado = arena.inimigo(_soma(o, (2, 1)))
    r = arena.lancar(arena.dar(MURALHA), _soma(o, (2, 0)))
    assert r["magia"]["tiles"] == [list(_soma(o, (2, -1))), list(_soma(o, (2, 0)))]
    assert arena.pos_inimigo(lado) == _soma(o, (2, 1))
    muralha = arena.dar(MURALHA)
    with pytest.raises(RegraErro, match="RN13: não há aliado no golpe"):     # mirar no inimigo: recusa de sempre
        arena.lancar(muralha, _soma(o, (2, 1)))
    arena.por(arena.aliados[0], _soma(o, (1, 0)))
    with pytest.raises(RegraErro, match="RN54"):
        arena.lancar(muralha, _soma(o, (1, 0)))
    with pytest.raises(RegraErro, match="RN54"):                             # o banco segura também
        _sql("INSERT INTO obstaculo (partida_id, x, y, tipo, rodadas) VALUES (%s, %s, %s, 'MURALHA', 3)",
             (arena.pid, *_soma(o, (2, 1))))


def test_muralha_sem_chao_livre_e_recusada_sem_gastar(arena):
    o = arena.lugar([(2, -1), (2, 0), (2, 1)])
    for q in ((2, -1), (2, 1)):
        arena.inimigo(_soma(o, q))
    _sql("INSERT INTO bau_mapa (partida_id, x, y) VALUES (%s, %s, %s)", (arena.pid, *_soma(o, (2, 0))))
    muralha = arena.dar(MURALHA)
    with pytest.raises(RegraErro, match="RN54"):
        arena.lancar(muralha, _soma(o, (2, 0)))
    assert arena.eu()["acoes"] == 2 and arena.quantidade(MURALHA) == 1


def test_inimigo_nao_atravessa_a_muralha(arena):
    parede = [(2, -2), (2, -1), (2, 0), (2, 1), (2, 2)]
    o = arena.lugar(parede + [(3, 0), (1, 0)])
    goblin = arena.inimigo(_soma(o, (3, 0)))
    arena.lancar(arena.dar(MURALHA), _soma(o, (2, -1)))
    arena.lancar(arena.dar(MURALHA), _soma(o, (2, 1)))                      # 2 muralhas: x = 2, y −2..2
    paredes = {(x, y) for x, y, _ in _obstaculos(arena.pid)}
    assert {_soma(o, q) for q in parede} <= paredes
    fase = _fase(arena.pid)
    andou = [tuple(t) for a in fase["acoes"] if a.get("inimigo_id") == goblin for t in a.get("caminho", [])]
    assert not set(andou) & paredes and arena.pos_inimigo(goblin) not in paredes


def test_flecha_do_inimigo_nao_passa_muralha_nem_fumaca():
    arqueiro = ia.Inimigo(1, (5, 0), 3, arquetipo="ATIRADOR", alcance=4, passos=0)
    alvo = [ia.Alvo(7, (1, 0))]
    livre = lambda p: 0 <= p[0] < 32 and 0 <= p[1] < 32          # noqa: E731
    assert ia.planejar([arqueiro], alvo, livre)[0].ataca == 7
    assert ia.planejar([arqueiro], alvo, livre, bloqueia_tiro=frozenset({(3, 0)})) == []
    colado = ia.Inimigo(2, (2, 0), 3, alcance=1, passos=0)              # corpo a corpo não liga para fumaça
    assert ia.planejar([colado], alvo, livre, bloqueia_tiro=frozenset({(1, 0)}))[0].ataca == 7


# ------------------------------------------------------------------ 55 Teleporte
def test_teleporte_vai_para_o_tile_vazio_e_pega_o_que_tem_la(arena):
    o = arena.lugar([(1, 0), (2, 0), (3, 0)])
    with transacao() as cur:
        chao.soltar(cur, arena.pid, POCAO, 1, *_soma(o, (3, 0)))
    r = arena.lancar(arena.dar(TELEPORTE), _soma(o, (3, 0)))
    assert r["magia"]["tipo"] == "teleporte"
    assert (r["magia"]["de"], r["magia"]["para"]) == (list(o), list(_soma(o, (3, 0))))
    assert [c["carta"] for c in r["magia"]["coletas"]] == ["Poção de Vida"]
    eu = arena.eu()
    assert (eu["x"], eu["y"]) == _soma(o, (3, 0)) and eu["acoes"] == 1 and eu["passos"] == 4
    assert arena.quantidade(TELEPORTE) == 0


def test_teleporte_nao_vai_para_tile_ocupado_parede_ou_agua(arena):
    o = arena.lugar([(1, 0), (2, 0), (3, 0), (2, -1), (2, 1)])
    arena.inimigo(_soma(o, (3, 0)))
    arena.por(arena.aliados[0], _soma(o, (1, 0)))
    teleporte = arena.dar(TELEPORTE)
    for ocupado in (_soma(o, (3, 0)), _soma(o, (1, 0))):
        with pytest.raises(RegraErro, match="tile vazio"):
            arena.lancar(teleporte, ocupado)
    arena.lancar(arena.dar(MURALHA), _soma(o, (2, 0)))
    with pytest.raises(RegraErro, match="tile vazio"):
        arena.lancar(teleporte, _soma(o, (2, 0)))
    agua = next(p for p, (t, _) in sorted(arena.tiles.items()) if t == AGUA)
    perto = next(p for p in sorted(arena.tiles) if arena.tiles[p][1] and padroes.distancia(p, agua) == 2
                 and not _sql("SELECT 1 FROM inimigo WHERE partida_id = %s AND x = %s AND y = %s", (arena.pid, *p)))
    arena.por(arena.heroi, perto)
    with pytest.raises(RegraErro, match="tile vazio"):
        arena.lancar(teleporte, agua)
    assert arena.quantidade(TELEPORTE) == 1


def test_teleporte_nao_abre_o_sangramento(arena):
    o = arena.lugar([(1, 0), (2, 0), (3, 0), (4, 0)])
    with transacao() as cur:
        efeitos.aplicar(cur, arena.pid, efeitos.JOGADOR, arena.heroi, "SANGRAMENTO", 3)
    vida = arena.eu()["vida"]
    arena.lancar(arena.dar(TELEPORTE), _soma(o, (4, 0)))
    assert arena.eu()["vida"] == vida
    partidas.mover(arena.pid, arena.heroi, _soma(o, (3, 0)))                # andar continua sangrando
    assert arena.eu()["vida"] == vida - 1


# ------------------------------------------------------------------ 58 Tremor
def test_tremor_empurra_todos_ao_redor_com_impacto(arena):
    o = arena.lugar([(1, 0), (2, 0), (-1, 0), (-2, 0), (0, 1), (0, 2), (1, 1), (2, 2)])
    direita, esquerda = arena.inimigo(_soma(o, (1, 0))), arena.inimigo(_soma(o, (-1, 0)))
    baixo, atras = arena.inimigo(_soma(o, (0, 1))), arena.inimigo(_soma(o, (0, 2)))
    r = arena.lancar(arena.dar(TREMOR), o)
    assert r["magia"] == {"tipo": "tremor", "tiles": r["tiles"]} and len(r["tiles"]) == 8
    assert arena.pos_inimigo(direita) == _soma(o, (2, 0)) and arena.pos_inimigo(esquerda) == _soma(o, (-2, 0))
    assert arena.pos_inimigo(baixo) == _soma(o, (0, 1))                       # bateu no de trás
    assert _alvos(r) == {direita: 3, esquerda: 3, baixo: 5} and arena.vida(atras) == 30


def test_tremor_empurra_para_dentro_do_fogo(arena):
    o = arena.lugar([(1, 0), (2, 0), (3, 0), (2, -1), (2, 1)])
    goblin = arena.inimigo(_soma(o, (1, 0)), vida=40)
    with transacao() as cur:
        cur.execute("""INSERT INTO tile_perigo (partida_id, x, y, efeito, rodadas, duracao, magia, aplicado_por)
                       VALUES (%s, %s, %s, 'QUEIMADURA', 2, 1, true, %s)""", (arena.pid, *_soma(o, (2, 0)), arena.heroi))
    arena.lancar(arena.dar(TREMOR), o)
    assert arena.pos_inimigo(goblin) == _soma(o, (2, 0)) and arena.efeitos("INIMIGO", goblin) == {"QUEIMADURA": 1}


# ------------------------------------------------------------------ 61 Bomba de Fumaça
def test_fumaca_segura_flecha_mas_deixa_andar(arena):
    nuvem = [(2, 0), (1, 0), (3, 0), (2, -1), (2, 1)]
    o = arena.lugar(nuvem + [(4, 0)])
    alvo = arena.inimigo(_soma(o, (4, 0)))
    aliado = arena.aliados[0]
    arena.por(aliado, _soma(o, (2, 1)))
    _sql("UPDATE participacao SET vida = 10 WHERE partida_id = %s AND jogador_id = %s", (arena.pid, aliado))
    r = arena.lancar(arena.dar(FUMACA), _soma(o, (2, 0)))
    assert r["magia"]["tipo"] == "fumaca" and r["magia"]["rodadas"] == 2
    assert r["alvos"] == [] and arena.eu(aliado)["vida"] == 10              # o +4 do Clérigo não cura na nuvem
    assert sorted(tuple(t) for t in r["magia"]["tiles"]) == sorted(_soma(o, q) for q in nuvem)
    arena.dar(FLECHA, 3)
    with pytest.raises(RegraErro, match="bloqueia"):
        arena.lancar(arena.dar(ARCO), _soma(o, (4, 0)))
    assert arena.vida(alvo) == 30
    partidas.mover(arena.pid, arena.heroi, _soma(o, (2, 0)))                # dentro da fumaça se anda
    _congelar_todos(arena)
    _fase(arena.pid)
    _fase(arena.pid)
    assert _obstaculos(arena.pid) == {}


def test_fumaca_esconde_no_pvpve():
    a = _Arena.pvpve()
    colega, rival = a.aliados
    o = a.lugar([(1, 0), (2, 0), (3, 0), (4, 0), (3, -1), (3, 1), (0, 1)])
    a.por(colega, _soma(o, (0, 1)))
    a.por(rival, _soma(o, (3, 0)))
    ve = lambda j: {x["id"] for x in pvpve.visao(partidas.estado(a.pid), j)["jogadores"]}   # noqa: E731
    assert rival in ve(a.heroi)
    r = a.lancar(a.dar(FUMACA), _soma(o, (3, 0)))
    assert r["magia"]["tipo"] == "fumaca"
    assert rival not in ve(a.heroi) and rival not in ve(colega)              # some dentro da nuvem
    assert a.heroi in ve(rival)                                              # de dentro ele vê fora
    a.por(a.heroi, _soma(o, (4, 0)))
    assert rival in ve(a.heroi)                                              # colado, vê
    estado = partidas.estado(a.pid)
    msg = {"tipo": "jogada", "jogador": rival, "alvo": list(_soma(o, (3, 0))), "area_alvos": [], "mortes": [],
           "alvos": [{"tipo": "JOGADOR", "id": a.heroi, "x": 0, "y": 0, "efeito": 1}], "tiles": [],
           "movimentos": [], "magia": {"tipo": "teleporte", "de": list(_soma(o, (3, 0))), "para": [0, 0]}}
    filtrada = pvpve.filtrar(msg, estado, colega)
    assert filtrada["magia"]["para"] is None and filtrada["alvos"] == []
    a.por(a.heroi, o)
    for _ in range(2):
        _sql("UPDATE partida SET rodada = rodada + 1 WHERE id = %s", (a.pid,))
    assert rival in ve(a.heroi)                                              # a fumaça baixou


# ------------------------------------------------------------------ PvPvE: chão mágico pega o outro grupo
def test_pvpve_fogo_pega_rival_e_poupa_o_colega():
    a = _Arena.pvpve()
    colega, rival = a.aliados
    o = a.lugar([(2, 0), (3, 0), (4, 0), (3, -1), (3, 1), (1, 0)])
    a.por(rival, _soma(o, (3, 0)))
    r = a.lancar(a.dar(BOLA_FOGO), _soma(o, (3, 0)))
    assert _alvos(r) == {rival: 12}                                          # 6 × 2 (PvP)
    a.por(colega, _soma(o, (4, 0)))                                          # colega pisa: nada
    assert a.efeitos("JOGADOR", colega) == {}
    a.por(rival, _soma(o, (3, 1)))                                           # rival pisa: queima
    assert a.efeitos("JOGADOR", rival)["QUEIMADURA"] >= 1
    with transacao() as cur:
        p = dict(_sql("SELECT * FROM partida WHERE id = %s", (a.pid,))[0])
        relato = magias_ataque.tique_perigos(cur, p)
    assert {(x["alvo_id"], x["efeito"]) for x in relato} == {(rival, "QUEIMADURA")}


# ------------------------------------------------------------------ Masmorra
def _masmorra() -> tuple[int, int, dict]:
    heroi = _novo_jogador()
    pid = expedicao.criar(heroi, 1, 3, semente=2026)
    _sql("DELETE FROM inimigo WHERE partida_id = %s", (pid,))
    _sql("DELETE FROM bau_mapa WHERE partida_id = %s", (pid,))
    p = _sql("SELECT * FROM partida WHERE id = %s", (pid,))[0]
    return pid, heroi, p


def _livres_masmorra(p: dict) -> set:
    with transacao() as cur:
        return expedicao.transitaveis(cur, p)


def test_masmorra_muralha_nao_tampa_a_escada_e_some_ao_descer():
    pid, heroi, p = _masmorra()
    with transacao() as cur:
        escada, _ = expedicao._especiais(cur, p)
    livres = _livres_masmorra(p)
    origem = None
    for d in ((2, 0), (-2, 0), (0, 2), (0, -2)):
        h = (escada[0] + d[0], escada[1] + d[1])
        meio = (escada[0] + d[0] // 2, escada[1] + d[1] // 2)
        if h in livres and meio in livres:
            origem = h
            break
    assert origem is not None
    _sql("UPDATE participacao SET x = %s, y = %s WHERE partida_id = %s AND jogador_id = %s", (*origem, pid, heroi))
    with transacao() as cur:
        tocados, _ = mochila.guardar(cur, heroi, MURALHA, 1, None)
    try:
        r = partidas.lancar(pid, heroi, tocados[0], *escada)
        assert list(escada) not in r["magia"]["tiles"]
    except RegraErro as erro:                                                 # escada num corredor estreito
        assert "RN54" in str(erro)
    _sql("INSERT INTO obstaculo (partida_id, x, y, tipo, rodadas) VALUES (%s, %s, %s, 'FUMACA', 2)", (pid, *origem))
    _sql("UPDATE participacao SET x = %s, y = %s WHERE partida_id = %s AND jogador_id = %s", (*escada, pid, heroi))
    expedicao.descer(pid, heroi)
    assert _obstaculos(pid) == {}


def test_masmorra_perigo_do_chefe_e_chao_magico_passam_uma_vez_por_fase():
    pid, heroi, p = _masmorra()
    livres = sorted(_livres_masmorra(p))
    pos = _sql("SELECT x, y FROM participacao WHERE partida_id = %s AND jogador_id = %s", (pid, heroi))[0]
    longe = [t for t in livres if padroes.distancia(t, (pos["x"], pos["y"])) > 3]
    chefe, magico = longe[0], longe[1]
    _sql("""INSERT INTO tile_perigo (partida_id, x, y, efeito, rodadas, duracao) VALUES (%s, %s, %s, 'LENTO', 3, 2)""",
         (pid, *chefe))
    _sql("""INSERT INTO tile_perigo (partida_id, x, y, efeito, rodadas, duracao, magia, aplicado_por)
            VALUES (%s, %s, %s, 'QUEIMADURA', 3, 1, true, %s)""", (pid, *magico, heroi))
    with transacao() as cur:
        goblin = partidas._inserir_inimigo(cur, pid, GOBLIN, *magico)["id"]
        efeitos.aplicar(cur, pid, efeitos.INIMIGO, goblin, "CONGELADO", 9)
    _fase(pid)
    assert _perigos(pid, magia=False) == {(*chefe, "LENTO"): 2}
    assert _perigos(pid, magia=True) == {(*magico, "QUEIMADURA"): 2}
    vida = _sql("SELECT vida_atual FROM inimigo WHERE id = %s", (goblin,))[0]["vida_atual"]
    assert vida == 10 - 3                                                    # queimou no começo da fase


def test_masmorra_raio_dobra_no_gelo():
    pid, heroi, p = _masmorra()
    eu = _sql("SELECT x, y FROM participacao WHERE partida_id = %s AND jogador_id = %s", (pid, heroi))[0]
    livres = _livres_masmorra(p)
    alvo = next(t for t in sorted(livres, key=lambda t: padroes.distancia(t, (eu["x"], eu["y"])))
                if 1 <= padroes.distancia(t, (eu["x"], eu["y"])) <= 3)
    with transacao() as cur:
        goblin = partidas._inserir_inimigo(cur, pid, GOBLIN, *alvo)["id"]
        cur.execute("UPDATE inimigo SET vida_atual = 30 WHERE id = %s", (goblin,))
        cur.execute("""INSERT INTO tile_perigo (partida_id, x, y, efeito, rodadas, duracao)
                       VALUES (%s, %s, %s, 'LENTO', 2, 2)""", (pid, *alvo))       # gelo do Yeti
        tocados, _ = mochila.guardar(cur, heroi, RAIO, 1, None)
    r = partidas.lancar(pid, heroi, tocados[0], *alvo)
    assert _alvos(r) == {goblin: 10}


# ------------------------------------------------------------------ 39, 40, 52: só o golpe
def test_polvora_e_adagas_pelo_padrao(arena):
    o = arena.lugar([(1, 0), (2, 0), (3, 0)])
    perto, longe = arena.inimigo(_soma(o, (2, 0))), arena.inimigo(_soma(o, (3, 0)))
    adagas = arena.dar(ADAGAS, 4)
    r = arena.lancar(adagas, _soma(o, (3, 0)))
    assert _alvos(r) == {perto: 3} and arena.vida(longe) == 30 and arena.quantidade(ADAGAS) == 3
    assert "magia" not in r
    r = arena.lancar(arena.dar(POLVORA, 5), _soma(o, (2, 0)))
    assert _alvos(r) == {perto: 2} and arena.quantidade(POLVORA) == 4


def test_bomba_explode_em_area(arena):
    o = arena.lugar([(2, 0), (3, 0), (4, 0), (3, 1)])
    ids = [arena.inimigo(_soma(o, q)) for q in ((3, 0), (4, 0), (3, 1))]
    r = arena.lancar(arena.dar(BOMBA), _soma(o, (3, 0)))
    assert _alvos(r) == {i: 9 for i in ids} and arena.quantidade(BOMBA) == 0


# ------------------------------------------------------------------ cadastro
def test_registro_das_mecanicas():
    assert set(magias_ataque.MECANICAS) == {1, 2, 6, 8, 9, 12, 55, 58, 61}
    assert magias_ataque.SEM_ALVO == {12, 55, 61}
    assert all(magias.dispensa_alvo(c) for c in (12, 55, 61)) and not magias.dispensa_alvo(1)
