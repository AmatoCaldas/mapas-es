"""Pacote X: o Mapa do Chefe (PvPvE) de ponta a ponta, contra o banco de desenvolvimento (PGDATABASE).

Vagas e grupos, janela de entrada, timer mínimo, visão (estado e mensagens por jogador), PvP
permitido/proibido por grupo, cura até vida_max, saco na morte e loot de outro jogador, extrações
abrindo na metade, maré, fim por jogador e da sessão, Dragão (dorme, telegrafa, fica na arena),
rotas pela API/WebSocket e uma sessão inteira jogada por bots em 2 grupos.
"""
from __future__ import annotations

import asyncio
import uuid

import bcrypt
import pytest

from fastapi.testclient import TestClient

import main
from motor import chefes, contas, grade, mochila, partidas, pvpve, salas
from motor.banco import RegraErro, transacao

_HASH = bcrypt.hashpw(b"sem-login", bcrypt.gensalt(4)).decode("ascii")
ESPADA, ESCUDO, CHA, BENCAO, BOMBA, RUBI, ERVA = 3, 11, 19, 18, 39, 45, 35
GUERREIRO, GUARDIAO, CLERIGO, BATEDOR = 1, 2, 3, 4


# ------------------------------------------------------------------ apoio
def _novo_jogador() -> int:
    """Conta só para o motor, já veterana (vida_max 200): RN31 não atrapalha nenhuma região."""
    sufixo = uuid.uuid4().hex[:8]
    jogador = contas._inserir_conta(f"teste_x{sufixo}", f"teste_x{sufixo}@teste.dev", _HASH)
    with transacao() as cur:
        cur.execute("""INSERT INTO progresso (jogador_id, xp) VALUES (%s, 1000000)
                       ON CONFLICT (jogador_id) DO UPDATE SET xp = EXCLUDED.xp""", (jogador,))
    return jogador


def _apagar() -> None:
    with transacao() as cur:
        cur.execute("""DELETE FROM partida WHERE criada_por IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_x%' OR apelido LIKE 'teste\\_px%')""")
        cur.execute("""DELETE FROM usuario WHERE id IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_x%' OR apelido LIKE 'teste\\_px%')""")


@pytest.fixture(autouse=True)
def _limpar():
    salas._pings.clear()
    yield
    _apagar()


def _sessao(regiao: int = 1, semente: int = 2026) -> tuple[int, int]:
    dono = _novo_jogador()
    return pvpve.criar(dono, regiao, GUERREIRO, semente=semente), dono


def _sql(sql: str, parametros=()) -> list[dict]:
    with transacao() as cur:
        cur.execute(sql, parametros)
        return [dict(r) for r in cur.fetchall()] if cur.description else []


def _p(pid: int) -> dict:
    return _sql("SELECT * FROM partida WHERE id = %s", (pid,))[0]


def _eu(pid: int, jogador: int) -> dict:
    return _sql("SELECT * FROM participacao WHERE partida_id = %s AND jogador_id = %s", (pid, jogador))[0]


def _livres(pid: int) -> set[tuple[int, int]]:
    """Chão sem ninguém (jogador, inimigo vivo ou morto, baú) e fora do corpo do Dragão."""
    with transacao() as cur:
        p = dict(_p(pid))
        return pvpve.transitaveis(cur, p) - pvpve._ocupados(cur, pid)


def _por(pid: int, jogador: int, pos: tuple[int, int]) -> None:
    _sql("UPDATE participacao SET x = %s, y = %s WHERE partida_id = %s AND jogador_id = %s",
         (pos[0], pos[1], pid, jogador))


def _tile(pid: int, perto: tuple[int, int], dist: int, longe_de=(), minimo: int = 0) -> tuple[int, int]:
    """Um tile livre a exatamente `dist` de `perto` e a mais de `minimo` de cada ponto de `longe_de`."""
    for q in sorted(_livres(pid), key=lambda q: (q[1], q[0])):
        if grade.distancia(q, perto) == dist and all(grade.distancia(q, o) > minimo for o in longe_de):
            return q
    raise AssertionError(f"sem tile livre a {dist} de {perto}")


def _sem_inimigos_comuns(pid: int) -> None:
    _sql("""UPDATE inimigo SET vida_atual = 0, drop_feito = true WHERE partida_id = %s AND estado_chefe IS NULL""",
         (pid,))


def _fase(pid: int) -> dict:
    _sql("UPDATE participacao SET pronto = true WHERE partida_id = %s", (pid,))
    r = partidas.fase_inimigos(pid)
    assert r is not None
    return r


def _dar(jogador: int, carta: int, qtd: int = 1, pid: int | None = None) -> int:
    with transacao() as cur:
        mochila.garantir_kit(cur, jogador)
        tocados, resto = mochila.guardar(cur, jogador, carta, qtd, pid)
    assert resto == 0
    return tocados[0]


def _item(jogador: int, carta: int) -> int:
    return _sql("SELECT id FROM item WHERE jogador_id = %s AND local = 'MOCHILA' AND carta_id = %s ORDER BY id LIMIT 1",
                (jogador, carta))[0]["id"]


def _canto_livre_longe(pid: int, *pontos: tuple[int, int]) -> tuple[int, int]:
    """Tile livre fora do covil do Dragão, com os 4 vizinhos livres, o mais longe possível dos pontos."""
    livres = _livres(pid)
    return max((q for q in livres if not pvpve.no_covil(q) and all(v in livres for v in grade.vizinhos(q))
                and len(grade.vizinhos(q)) == 4),
               key=lambda q: (min(grade.distancia(q, p) for p in pontos), q))


def _cena_dupla(regiao: int = 1) -> tuple[int, int, int]:
    """Sessão com A (grupo 1) e B (grupo 2), sem inimigos comuns, longe do Dragão."""
    pid, a = _sessao(regiao)
    b = _novo_jogador()
    partidas.entrar(b, pid, GUERREIRO, "novo")
    _sem_inimigos_comuns(pid)
    return pid, a, b


# ================================================================== mapa da sessão
def test_criar_sessao_monta_o_mapa_do_chefe():
    pid, dono = _sessao(regiao=2)
    p = _p(pid)
    assert p["modo"] == "PVPVE" and p["rodadas_limite"] == pvpve.RODADAS_LIMITE and p["andar"] is None
    assert _eu(pid, dono)["grupo"] == 1
    dragao = _sql("SELECT * FROM inimigo WHERE partida_id = %s AND tipo_inimigo_id = 8", (pid,))
    assert len(dragao) == 1 and dragao[0]["estado_chefe"] is not None
    assert dragao[0]["vida_atual"] == chefes.vida_chefe(8, pvpve.VIDA_DRAGAO_JOGADORES)
    assert all(pvpve.na_arena(t) for t in chefes.corpo((dragao[0]["x"], dragao[0]["y"])))
    assert grade.distancia((dragao[0]["x"], dragao[0]["y"]), pvpve.CENTRO) <= 2
    ext = _sql("SELECT x, y, abre_rodada FROM extracao_pvpve WHERE partida_id = %s", (pid,))
    assert len(ext) == 4 and sorted(e["abre_rodada"] for e in ext) == [1, 1, 16, 16]
    estado = partidas.estado(pid)
    assert estado["modo"] == "PVPVE" and estado["rodadas_restantes"] == 30 and estado["tamanho"] == 32
    assert sum(e["aberta"] for e in estado["extracoes"]) == 2
    mapa = partidas.mapa(estado["regiao_id"], pid)
    assert all(mapa[e["y"]][e["x"]] == 10 for e in ext)               # portal desenhado no mapa da região
    assert len(estado["chao"]) >= 10 and len(estado["baus"]) == pvpve.QTD_BAUS
    assert sum(pvpve.na_arena((b["x"], b["y"])) for b in estado["baus"]) == pvpve.BAUS_NA_ARENA
    comuns = [i for i in estado["inimigos"] if not i["chefe"]]
    assert len(comuns) >= 10 and not any(pvpve.na_arena((i["x"], i["y"])) for i in comuns)


def test_loot_e_baus_melhoram_perto_do_centro():
    livres = {(x, y) for x in range(32) for y in range(32)}
    ordem = ("COMUM", "INCOMUM", "RARO", "EPICO", "LENDARIO")
    por_anel: dict[int, list[int]] = {}
    for semente in range(40):
        plano = pvpve.planejar(1, livres, semente)
        for raridade, pos in plano.baus:
            por_anel.setdefault(pvpve.anel(pos), []).append(ordem.index(raridade))
    media = {a: sum(v) / len(v) for a, v in por_anel.items()}
    assert media[5] > media[3] > media[1]
    assert pvpve.anel(pvpve.CENTRO) == 5 and pvpve.anel((0, 0)) == 1


# ================================================================== vagas e grupos
def test_grupos_de_3_ate_12_e_um_por_classe_em_cada_grupo():
    pid, dono = _sessao()
    a2, a3 = _novo_jogador(), _novo_jogador()
    partidas.entrar(a2, pid, CLERIGO, 1)
    partidas.entrar(a3, pid, BATEDOR)                       # sem escolha: completa o grupo 1
    assert {_eu(pid, j)["grupo"] for j in (dono, a2, a3)} == {1}
    with pytest.raises(RegraErro, match="RN42: o grupo 1 já tem 3 jogadores"):
        partidas.entrar(_novo_jogador(), pid, GUARDIAO, 1)
    b1 = _novo_jogador()
    partidas.entrar(b1, pid, GUERREIRO, "novo")              # mesma classe em outro grupo: ok
    assert _eu(pid, b1)["grupo"] == 2
    with pytest.raises(RegraErro, match="RN17: o grupo 2 já tem"):
        partidas.entrar(_novo_jogador(), pid, GUERREIRO, 2)
    assert pvpve.escolher_grupo({1: 3, 2: 1}, None, {1: {1, 3, 4}, 2: {1}}, 1) == 3   # sem escolha: grupo sem a classe
    # o grupo novo nasce longe dos outros
    base = _eu(pid, dono)
    longe = _eu(pid, b1)
    assert grade.distancia((base["x"], base["y"]), (longe["x"], longe["y"])) >= 25
    # quem completa um grupo nasce perto do colega
    b2 = _novo_jogador()
    partidas.entrar(b2, pid, CLERIGO, 2)
    assert grade.distancia((_eu(pid, b2)["x"], _eu(pid, b2)["y"]), (longe["x"], longe["y"])) <= 3
    for g, classes in ((2, [GUARDIAO]), (3, [1, 2, 3]), (4, [1, 2, 3])):
        for classe in classes:
            partidas.entrar(_novo_jogador(), pid, classe, g)
    assert len(partidas.estado(pid)["jogadores"]) == 12
    with pytest.raises(RegraErro, match="RN10: a partida .* já tem 12 jogadores"):
        partidas.entrar(_novo_jogador(), pid, BATEDOR, 4)


def test_quinto_grupo_e_grupo_fora_do_pvpve_sao_recusados():
    pid, _ = _sessao()
    for _ in range(3):
        partidas.entrar(_novo_jogador(), pid, GUERREIRO, "novo")
    with pytest.raises(RegraErro, match="RN42: a sessão já tem 4 grupos"):
        partidas.entrar(_novo_jogador(), pid, GUERREIRO, "novo")
    with pytest.raises(RegraErro, match="RN42: escolha um grupo de 1 a 4"):
        partidas.entrar(_novo_jogador(), pid, GUERREIRO, 7)
    classico = partidas.criar(_novo_jogador(), 1, GUERREIRO)
    with pytest.raises(RegraErro, match="RN42: grupos só existem no Mapa do Chefe"):
        partidas.entrar(_novo_jogador(), classico, CLERIGO, 1)
    with pytest.raises(RegraErro, match="RN42"):                    # o banco também barra
        _sql("""INSERT INTO participacao (partida_id, jogador_id, x, y, classe_id, grupo)
                VALUES (%s, %s, 0, 0, 3, 1)""", (classico, _novo_jogador()))


def test_entrada_so_nas_3_primeiras_rodadas_e_o_lobby_mostra_grupos():
    pid, _ = _sessao()
    partidas.entrar(_novo_jogador(), pid, CLERIGO, 1)
    sessao = next(s for s in pvpve.sessoes_abertas() if s["id"] == pid)
    assert sessao["vagas"] == 10 and sessao["grupo_novo"] and sessao["entrada_ate"] == 3
    assert sessao["grupos"] == [{"grupo": 1, "jogadores": sessao["grupos"][0]["jogadores"], "vagas": 1,
                                 "classes_ocupadas": [GUERREIRO, CLERIGO]}]
    _sql("UPDATE partida SET rodada = 3 WHERE id = %s", (pid,))
    partidas.entrar(_novo_jogador(), pid, GUERREIRO, "novo")       # rodada 3: ainda dá
    _sql("UPDATE partida SET rodada = 4 WHERE id = %s", (pid,))
    with pytest.raises(RegraErro, match="RN43: a entrada no Mapa do Chefe fecha depois da rodada 3"):
        partidas.entrar(_novo_jogador(), pid, CLERIGO, 2)
    assert pid not in {s["id"] for s in pvpve.sessoes_abertas()}
    assert pid not in {a["id"] for a in partidas.abertas() if a["modo"] != "PVPVE"}


def test_timer_do_mapa_do_chefe_tem_minimo_de_30s():
    pid, _ = _sessao()
    from motor import turno
    with pytest.raises(RegraErro, match="RN43: o Mapa do Chefe exige timer"):
        turno.definir_segundos(pid, 15)
    with pytest.raises(RegraErro, match="RN43"):
        turno.definir_segundos(pid, 0)
    turno.definir_segundos(pid, 30)
    assert _p(pid)["segundos_turno"] == 30


# ================================================================== visão (névoa de guerra)
def test_visao_mostra_so_o_raio_de_quem_esta_vivo_no_grupo():
    pid, a, b = _cena_dupla()
    a2 = _novo_jogador()
    partidas.entrar(a2, pid, CLERIGO, 1)
    pa = (_eu(pid, a)["x"], _eu(pid, a)["y"])
    # o colega bem longe continua no estado (o próprio grupo sempre aparece)
    _por(pid, a2, _canto_livre_longe(pid, pa))
    _por(pid, b, _tile(pid, pa, pvpve.RAIO_VISAO + 1, [(_eu(pid, a2)["x"], _eu(pid, a2)["y"])], pvpve.RAIO_VISAO))
    estado = partidas.estado(pid)
    de_a = pvpve.visao(estado, a)
    assert {j["id"] for j in de_a["jogadores"]} == {a, a2} and de_a["grupo"] == 1
    assert {j["id"] for j in pvpve.visao(estado, b)["jogadores"]} == {b}      # simétrico
    # a 6 tiles: aparece, com o grupo dele
    _por(pid, b, _tile(pid, pa, pvpve.RAIO_VISAO, [(_eu(pid, a2)["x"], _eu(pid, a2)["y"])], pvpve.RAIO_VISAO))
    de_a = pvpve.visao(partidas.estado(pid), a)
    visto = next(j for j in de_a["jogadores"] if j["id"] == b)
    assert visto["grupo"] == 2
    # caído não enxerga: com A no chão, o grupo 1 só vê pelo A2 (longe)
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, a))
    assert b not in {j["id"] for j in pvpve.visao(partidas.estado(pid), a)["jogadores"]}


def test_visao_filtra_inimigos_chao_e_baus_mas_o_dragao_e_sempre_visto():
    pid, dono = _sessao()
    estado = partidas.estado(pid)
    eu = next(j for j in estado["jogadores"] if j["id"] == dono)
    perto = lambda u: grade.distancia((u["x"], u["y"]), (eu["x"], eu["y"])) <= pvpve.RAIO_VISAO   # noqa: E731
    visto = pvpve.visao(estado, dono)
    assert any(i["chefe"] for i in visto["inimigos"])                      # o Dragão, do outro lado do mapa
    assert all(i["chefe"] or perto(i) for i in visto["inimigos"])
    assert all(perto(c) for c in visto["chao"]) and all(perto(c) for c in visto["baus"])
    assert len(visto["chao"]) < len(estado["chao"]) and len(visto["baus"]) < len(estado["baus"])
    # chega perto de um baú: ele aparece
    bau = estado["baus"][0]
    _por(pid, dono, _tile(pid, (bau["x"], bau["y"]), 2))
    assert bau["id"] in {b["id"] for b in pvpve.visao(partidas.estado(pid), dono)["baus"]}


def test_outros_modos_recebem_o_estado_inteiro():
    classico = partidas.criar(_novo_jogador(), 1, GUERREIRO)
    estado = partidas.estado(classico)
    assert pvpve.visao(estado, estado["jogadores"][0]["id"]) is estado
    assert pvpve.filtrar({"tipo": "movimento", "jogador": 1, "caminho": []}, estado, 1) is not None


def test_mover_na_nevoa_tromba_em_quem_nao_se_ve(monkeypatch):
    pid, a, b = _cena_dupla()
    livres = _livres(pid)
    # uma reta de 4 tiles livres, longe de todos, sem o grupo 2 por perto
    pb = (_eu(pid, b)["x"], _eu(pid, b)["y"])
    reta = next([(x + k, y) for k in range(4)] for (x, y) in sorted(livres)
                if all((x + k, y) in livres for k in range(4)) and not pvpve.no_covil((x, y))
                and grade.distancia((x, y), pb) > 12)
    _por(pid, a, reta[0])
    outro = _novo_jogador()
    partidas.entrar(outro, pid, CLERIGO, 3)
    _por(pid, outro, reta[2])
    _sql("UPDATE participacao SET passos = 5 WHERE partida_id = %s", (pid,))
    # com raio 6 quem está no caminho (a ≤ 5 passos) sempre se vê; com a visão curta (raio 1) o
    # grupo 3 a 2 tiles fica na névoa: a rota não desvia dele e vira emboscada
    monkeypatch.setattr(pvpve, "RAIO_VISAO", 1)
    r = partidas.mover(pid, a, reta[3])
    assert r["emboscada"]["jogador_id"] == outro and r["caminho"] == [list(reta[1])]
    assert _eu(pid, a)["passos"] == 0


# ================================================================== PvP
def test_ataque_acerta_outro_grupo_com_dano_dobrado_e_nunca_o_proprio():
    pid, a, b = _cena_dupla()
    a2 = _novo_jogador()
    partidas.entrar(a2, pid, CLERIGO, 1)
    pos = _canto_livre_longe(pid, (_eu(pid, a)["x"], _eu(pid, a)["y"]))
    vizinhos = [q for q in grade.vizinhos(pos) if q in _livres(pid)]
    _por(pid, a, pos)
    _por(pid, b, vizinhos[0])
    _por(pid, a2, vizinhos[1])
    vida_b = _eu(pid, b)["vida"]
    r = partidas.lancar(pid, a, _dar(a, ESPADA), *vizinhos[0])
    dano = (3 + 2) * pvpve.MULT_PVP                                     # espada + guerreiro, ×2 no PvP
    assert r["efeito"] == dano and _eu(pid, b)["vida"] == vida_b - dano
    with pytest.raises(RegraErro, match="RN40: não dá para atacar o seu próprio grupo"):
        partidas.lancar(pid, a, _item(a, ESPADA), *vizinhos[1])
    # escudo absorve antes da vida
    _sql("UPDATE participacao SET escudo = 4 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    partidas.lancar(pid, a, _item(a, ESPADA), *vizinhos[0])
    assert _eu(pid, b)["vida"] == vida_b - dano - (dano - 4) and _eu(pid, b)["escudo"] == 0


def test_bomba_em_area_pega_o_outro_grupo_e_poupa_o_proprio():
    pid, a, b = _cena_dupla()
    a2 = _novo_jogador()
    partidas.entrar(a2, pid, CLERIGO, 1)
    livres = _livres(pid)
    centro = next(q for q in sorted(_livres(pid)) if not pvpve.no_covil(q)
                  and sum(v in livres for v in grade.vizinhos(q)) == 4 and q[0] > 3)
    _por(pid, b, (centro[0] + 1, centro[1]))
    _por(pid, a2, (centro[0] - 1, centro[1]))
    _por(pid, a, _tile(pid, centro, 3))
    vida_b, vida_a2 = _eu(pid, b)["vida"], _eu(pid, a2)["vida"]
    r = partidas.lancar(pid, a, _dar(a, BOMBA), *centro)
    assert _eu(pid, b)["vida"] == vida_b - (9 + 2) * pvpve.MULT_PVP and _eu(pid, a2)["vida"] == vida_a2
    assert r["efeito"] == (9 + 2) * pvpve.MULT_PVP


def test_defesa_e_suporte_so_no_proprio_grupo_e_cura_ate_vida_max():
    pid, a, b = _cena_dupla()
    a2 = _novo_jogador()
    partidas.entrar(a2, pid, CLERIGO, 1)
    pos = _canto_livre_longe(pid, (_eu(pid, a)["x"], _eu(pid, a)["y"]))
    vizinhos = [q for q in grade.vizinhos(pos) if q in _livres(pid)]
    _por(pid, a2, pos)
    _por(pid, b, vizinhos[0])
    _por(pid, a, vizinhos[1])
    with pytest.raises(RegraErro, match="RN41: suporte só vale no seu grupo"):
        partidas.lancar(pid, a2, _dar(a2, CHA), *vizinhos[0])
    # v3: a Muralha de Pedra virou padrão MURALHA (escudo só em aliado na linha): o rival nunca leva
    with pytest.raises(RegraErro, match="RN13: não há aliado no golpe"):
        partidas.lancar(pid, a2, _dar(a2, 12), *vizinhos[0])
    vida_max = _eu(pid, a)["vida_max"]
    assert vida_max > 100                                            # veterano: a cura passa de 100
    _sql("UPDATE participacao SET vida = %s WHERE partida_id = %s AND jogador_id = %s", (vida_max - 5, pid, a))
    r = partidas.lancar(pid, a2, _item(a2, CHA), *vizinhos[1])
    assert _eu(pid, a)["vida"] == vida_max and r["efeito"] == 5


def test_cura_ate_vida_max_vale_tambem_no_classico():
    a, b = _novo_jogador(), _novo_jogador()
    pid = partidas.criar(a, 1, GUERREIRO)
    partidas.entrar(b, pid, CLERIGO)
    pa = _eu(pid, a)
    _por(pid, b, next(q for q in grade.vizinhos((pa["x"], pa["y"])) if q in _livres_classico(pid)))
    _sql("UPDATE participacao SET vida = 150 WHERE partida_id = %s AND jogador_id = %s", (pid, a))
    r = partidas.lancar(pid, b, _dar(b, CHA), pa["x"], pa["y"])
    assert _eu(pid, a)["vida"] == 150 + 10 + 4 and r["efeito"] == 14   # chá + bônus do clérigo, acima de 100


def _livres_classico(pid: int) -> set:
    with transacao() as cur:
        livres = partidas._transitaveis(cur, _p(pid)["regiao_id"])
        cur.execute("""SELECT x, y FROM participacao WHERE partida_id = %(p)s
                       UNION SELECT x, y FROM inimigo WHERE partida_id = %(p)s""", {"p": pid})
        return livres - {(r["x"], r["y"]) for r in cur.fetchall()}


def test_derrubar_jogador_credita_xp_uma_vez_e_entra_no_resumo():
    pid, a, b = _cena_dupla()
    pos = _canto_livre_longe(pid, (_eu(pid, a)["x"], _eu(pid, a)["y"]))
    _por(pid, a, pos)
    vizinho = next(q for q in grade.vizinhos(pos) if q in _livres(pid))
    _por(pid, b, vizinho)
    xp_antes = _sql("SELECT xp FROM progresso WHERE jogador_id = %s", (a,))[0]["xp"]
    _sql("UPDATE participacao SET vida = 4 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    partidas.lancar(pid, a, _dar(a, ESPADA), *vizinho)
    assert _eu(pid, b)["vida"] == 0
    abates = _sql("SELECT vitima_id, autor_id FROM abate_jogador WHERE partida_id = %s", (pid,))
    assert abates == [{"vitima_id": b, "autor_id": a}]
    assert _sql("SELECT xp FROM progresso WHERE jogador_id = %s", (a,))[0]["xp"] == xp_antes + 25
    # caído não é alvo: o golpe seguinte nem acontece
    with pytest.raises(RegraErro, match="RN13: não há alvo de pé"):            # v3: "no golpe" (varredura)
        partidas.lancar(pid, a, _item(a, ESPADA), *vizinho)
    from motor import turno
    resumo = pvpve.resumo(pid, turno.resumo(pid))
    meu = next(j for j in resumo["jogadores"] if j["id"] == a)
    dele = next(j for j in resumo["jogadores"] if j["id"] == b)
    assert meu["abates_jogadores"] == 1 and dele["abatido_por"] == a and meu["grupo"] == 1 and dele["grupo"] == 2
    parcial = pvpve.resumo(pid, turno.resumo(pid), para=b)
    assert [j["id"] for j in parcial["jogadores"]] == [b]                # o fim parcial só mostra o grupo


# ================================================================== morte e saco
def test_morte_solta_o_saco_e_outro_grupo_pega_o_loot():
    pid, a, b = _cena_dupla()
    pos = _canto_livre_longe(pid, (_eu(pid, a)["x"], _eu(pid, a)["y"]))
    _por(pid, b, pos)
    rubi = _dar(b, RUBI, 1, pid)                                         # loot em risco
    trazido = _item(b, ESPADA) if _sql("SELECT 1 FROM item WHERE jogador_id = %s AND carta_id = %s AND local = 'MOCHILA'",
                                       (b, ESPADA)) else _dar(b, ESPADA)
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    r = _fase(pid)                                  # sozinho no grupo: morre na hora (ninguém para levantar)
    assert {"tipo": "morreu", "inimigo_id": None, "caminho": [], "jogador": b} in r["acoes"]
    assert _eu(pid, b)["resultado"] == "MORREU"
    saco = _sql("SELECT id, x, y, partida_id FROM item WHERE id = %s", (rubi,))[0]
    assert (saco["x"], saco["y"]) == pos and saco["partida_id"] == pid
    assert _sql("SELECT jogador_id, local FROM item WHERE id = %s", (trazido,))[0] == {"jogador_id": b, "local": "MOCHILA"}
    estado_b = _eu(pid, b)
    assert not grade.dentro((estado_b["x"], estado_b["y"])) or (estado_b["x"], estado_b["y"]) not in _livres(pid)
    # A (outro grupo) pisa no saco e leva o rubi, em risco para ele
    _por(pid, a, next(q for q in grade.vizinhos(pos) if q in _livres(pid)))
    m = partidas.mover(pid, a, pos)
    assert any(c["item"]["carta_id"] == RUBI for c in m["coletas"])
    assert _sql("SELECT partida_id FROM item WHERE jogador_id = %s AND carta_id = %s", (a, RUBI))[0]["partida_id"] == pid


def test_caido_tem_uma_fase_para_o_grupo_levantar():
    pid, a, b = _cena_dupla()
    b2 = _novo_jogador()
    partidas.entrar(b2, pid, CLERIGO, 2)
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    _fase(pid)
    assert _eu(pid, b)["resultado"] == "EM_JOGO" and next(
        j for j in partidas.estado(pid)["jogadores"] if j["id"] == b)["caido"]
    _fase(pid)
    assert _eu(pid, b)["resultado"] == "MORREU"


# ================================================================== extração, maré e fim
def test_extracoes_abrem_na_metade_do_tempo():
    pid, a, b = _cena_dupla()
    estado = partidas.estado(pid)
    aberta = next(e for e in estado["extracoes"] if e["aberta"])
    fechada = next(e for e in estado["extracoes"] if not e["aberta"])
    assert fechada["abre_rodada"] == pvpve.abre_na_metade(pvpve.RODADAS_LIMITE) == 16
    _por(pid, a, (fechada["x"], fechada["y"]))
    with pytest.raises(RegraErro, match="RN44: essa extração ainda está fechada; abre na rodada 16"):
        pvpve.extrair(pid, a)
    _por(pid, a, _tile(pid, (fechada["x"], fechada["y"]), 2))
    with pytest.raises(RegraErro, match="RN44: fique num ponto de extração"):
        pvpve.extrair(pid, a)
    # na rodada 16 abre (o estado e a mensagem da maré avisam)
    _sql("UPDATE partida SET rodada = 16 WHERE id = %s", (pid,))
    assert next(e for e in partidas.estado(pid)["extracoes"] if e["x"] == fechada["x"] and e["y"] == fechada["y"])["aberta"]
    mare = pvpve.mare(pid)
    assert mare["rodadas_restantes"] == 15 and [fechada["x"], fechada["y"]] in mare["abriram"]
    rubi = _dar(a, RUBI, 1, pid)
    _por(pid, a, (fechada["x"], fechada["y"]))
    r = pvpve.extrair(pid, a)
    assert r["situacao"] == "EM_ANDAMENTO" and r["itens_garantidos"] >= 1
    assert _sql("SELECT partida_id FROM item WHERE id = %s", (rubi,))[0]["partida_id"] is None    # garantido
    assert _eu(pid, a)["resultado"] == "EXTRAIU"
    _por(pid, b, (aberta["x"], aberta["y"]))
    assert pvpve.extrair(pid, b)["situacao"] == "VITORIA"                # o último saiu: acabou


def test_mare_leva_quem_nao_extraiu():
    pid, a, b = _cena_dupla()
    b2 = _novo_jogador()
    partidas.entrar(b2, pid, CLERIGO, 2)
    rubi = _dar(b, RUBI, 1, pid)
    aberta = next(e for e in partidas.estado(pid)["extracoes"] if e["aberta"])
    _por(pid, a, (aberta["x"], aberta["y"]))
    pvpve.extrair(pid, a)
    _sql("UPDATE partida SET rodada = rodadas_limite - 1 WHERE id = %s", (pid,))
    assert partidas.estado(pid)["rodadas_restantes"] == 2
    _fase(pid)
    assert _p(pid)["situacao"] == "EM_ANDAMENTO"                        # penúltima: nada ainda
    assert partidas.estado(pid)["rodadas_restantes"] == 1
    r = _fase(pid)
    mare = next(x for x in r["acoes"] if x["tipo"] == "mare")
    assert sorted(mare["jogadores"]) == sorted([b, b2])
    assert {x["jogador"] for x in r["acoes"] if x["tipo"] == "morreu"} == {b, b2}
    assert r["situacao"] == "VITORIA" and _p(pid)["situacao"] == "VITORIA"   # A extraiu
    assert _eu(pid, b)["resultado"] == _eu(pid, b2)["resultado"] == "MORREU"
    assert not _sql("SELECT 1 FROM item WHERE id = %s", (rubi,))          # o saco sumiu com o fim


def test_mare_sem_ninguem_extrair_e_derrota():
    pid, a, b = _cena_dupla()
    _sql("UPDATE partida SET rodada = rodadas_limite WHERE id = %s", (pid,))
    r = _fase(pid)
    assert r["situacao"] == "DERROTA" and _p(pid)["situacao"] == "DERROTA"


# ================================================================== o Dragão
def test_dragao_dorme_sem_ninguem_no_covil_e_telegrafa_o_sopro():
    pid, a, b = _cena_dupla()
    dragao = _sql("SELECT id, x, y FROM inimigo WHERE partida_id = %s AND tipo_inimigo_id = 8", (pid,))[0]
    r = _fase(pid)
    assert not [x for x in r["acoes"] if x.get("inimigo_id") == dragao["id"]]          # ninguém perto: dorme
    alvo = next(q for q in sorted(_livres(pid), key=lambda q: (q[1], q[0]))
                if q[1] == dragao["y"] and q[0] == dragao["x"] + 3)
    _por(pid, a, alvo)
    r = _fase(pid)
    meus = [x["tipo"] for x in r["acoes"] if x.get("inimigo_id") == dragao["id"]]
    assert "telegrafar" in meus
    estado = partidas.estado(pid)
    tel = next(i for i in estado["inimigos"] if i["id"] == dragao["id"])["telegrafia"]
    assert tel and list(alvo) in tel["tiles"]
    # B, do outro lado do mapa, vê o Dragão e o sopro chegando (e a ação na fase)
    longe = next(i for i in pvpve.visao(estado, b)["inimigos"] if i["id"] == dragao["id"])
    assert longe["telegrafia"] == tel and longe["vida_maxima"] == chefes.vida_chefe(8, 3)
    filtrada = pvpve.filtrar({"tipo": "fase_inimigos", **r}, estado, b)
    assert any(x.get("inimigo_id") == dragao["id"] for x in filtrada["acoes"])
    # quem fica no sopro leva
    vida = _eu(pid, a)["vida"]
    r = _fase(pid)
    assert any(x["tipo"] == "executar" for x in r["acoes"] if x.get("inimigo_id") == dragao["id"])
    assert _eu(pid, a)["vida"] < vida
    with pytest.raises(RegraErro, match="RN45: o Dragão não sai da arena"):
        _sql("UPDATE inimigo SET x = 2 WHERE id = %s", (dragao["id"],))


def test_xp_do_dragao_vai_so_para_o_grupo_de_quem_matou():
    pid, a, b = _cena_dupla()
    dragao = _sql("SELECT id, x, y FROM inimigo WHERE partida_id = %s AND tipo_inimigo_id = 8", (pid,))[0]
    _por(pid, a, next(q for q in _livres(pid) if chefes.dist_corpo((dragao["x"], dragao["y"]), q) == 1))
    _sql("UPDATE inimigo SET vida_atual = 1 WHERE id = %s", (dragao["id"],))
    r = partidas.lancar(pid, a, _dar(a, ESPADA), dragao["x"], dragao["y"])
    assert r["situacao"] == "EM_ANDAMENTO"                              # o Dragão cair não encerra a sessão
    creditos = {c["jogador_id"] for c in _sql(
        "SELECT jogador_id FROM progresso_evento WHERE partida_id = %s AND motivo = 'CHEFE'", (pid,))}
    assert creditos == {a}
    assert {d["carta_id"] for d in r["mortes"][0]["drops"]} >= {43, 21}  # Garra do Dragão e Elixir garantidos


# ================================================================== sala: estado e mensagens por jogador
class _WSFalso:
    def __init__(self):
        self.recebidas: list[dict] = []

    async def send_json(self, mensagem: dict) -> None:
        self.recebidas.append(mensagem)

    async def close(self, code: int = 1000) -> None:
        pass

    def do_tipo(self, tipo: str) -> list[dict]:
        return [m for m in self.recebidas if m["tipo"] == tipo]


async def _conectar(pid: int, jogador: int) -> _WSFalso:
    ws = _WSFalso()
    await salas.reservar(pid).conectar(ws, jogador, {"tipo": "inicio", "eu": jogador})
    return ws


def test_sala_manda_a_cada_um_so_o_que_ele_ve():
    pid, a, b = _cena_dupla()
    pa = (_eu(pid, a)["x"], _eu(pid, a)["y"])
    _sql("UPDATE participacao SET passos = 5 WHERE partida_id = %s", (pid,))
    longe = _tile(pid, pa, 14)

    async def roteiro():
        ws_a, ws_b = await _conectar(pid, a), await _conectar(pid, b)
        sala = salas._salas[pid]
        assert b not in {j["id"] for j in ws_a.do_tipo("estado")[-1]["estado"]["jogadores"]}
        _por(pid, b, longe)
        n = len(ws_a.recebidas)
        destino = next(q for q in grade.vizinhos(longe) if q in _livres(pid) and grade.distancia(q, pa) > 7)
        await sala.tratar(ws_b, b, {"acao": "mover", "x": destino[0], "y": destino[1]})
        await sala.tratar(ws_b, b, {"acao": "ping", "x": 3, "y": 3, "tipo": "VIR"})
        novas = ws_a.recebidas[n:]
        assert [m["tipo"] for m in novas] == ["estado", "estado"]               # nem o movimento nem o ping
        assert ws_b.do_tipo("movimento") and ws_b.do_tipo("ping")
        # B chega no raio de A: o movimento aparece (sem as coletas) e o estado traz B
        perto = _tile(pid, pa, 3)
        _por(pid, b, _tile(pid, perto, 2, [pa], 2))
        await sala.tratar(ws_b, b, {"acao": "mover", "x": perto[0], "y": perto[1]})
        mov = ws_a.do_tipo("movimento")[-1]
        assert mov["jogador"] == b and mov["coletas"] == [] and list(perto) == mov["caminho"][-1]
        assert b in {j["id"] for j in ws_a.do_tipo("estado")[-1]["estado"]["jogadores"]}
        salas.sair(pid, ws_a)
        salas.sair(pid, ws_b)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())


def test_sala_jogada_de_longe_chega_para_quem_leva_e_nao_para_quem_nao_ve():
    pid, a, b = _cena_dupla()
    c = _novo_jogador()
    partidas.entrar(c, pid, GUERREIRO, "novo")
    pos = _canto_livre_longe(pid, (_eu(pid, c)["x"], _eu(pid, c)["y"]))
    _por(pid, b, pos)
    _por(pid, a, _tile(pid, pos, 4))                                    # arco: alcança 4
    _sql("UPDATE participacao SET x = x WHERE partida_id = %s", (pid,))
    arco = _item(a, 23) if _sql("SELECT 1 FROM item WHERE jogador_id = %s AND carta_id = 23 AND local = 'MOCHILA'", (a,)) \
        else _dar(a, 23)
    if not _sql("SELECT 1 FROM item WHERE jogador_id = %s AND carta_id = 24 AND local = 'MOCHILA'", (a,)):
        _dar(a, 24, 5)

    async def roteiro():
        ws = {j: await _conectar(pid, j) for j in (a, b, c)}
        await salas._salas[pid].tratar(ws[a], a, {"acao": "lancar", "item": arco, "x": pos[0], "y": pos[1]})
        assert ws[a].do_tipo("jogada") and ws[b].do_tipo("jogada")      # quem leva sente o golpe
        assert not ws[c].do_tipo("jogada")                              # o grupo 3, longe, não sabe de nada
        for w in ws.values():
            salas.sair(pid, w)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())


def test_sala_fim_de_quem_sai_e_fim_da_sessao_para_todos():
    pid, a, b = _cena_dupla()
    aberta = next(e for e in partidas.estado(pid)["extracoes"] if e["aberta"])
    _por(pid, a, (aberta["x"], aberta["y"]))
    _dar(a, RUBI, 1, pid)

    async def roteiro():
        ws_a, ws_b = await _conectar(pid, a), await _conectar(pid, b)
        sala = salas._salas[pid]
        await sala.tratar(ws_a, a, {"acao": "extrair"})
        fim_a = ws_a.do_tipo("fim")[-1]
        assert fim_a["situacao"] == "EXTRAIU" and fim_a["parcial"] and fim_a["resumo"]["modo"] == "PVPVE"
        assert [j["id"] for j in fim_a["resumo"]["jogadores"]] == [a]
        ext_b = ws_b.do_tipo("extraido")[-1]
        assert ext_b == {"tipo": "extraido", "jogador": a, "situacao": "EM_ANDAMENTO"}   # sem itens nem posição
        assert ws_a.do_tipo("extraido")[-1]["itens_garantidos"] >= 1
        assert not ws_b.do_tipo("fim")
        # B cai sozinho: na virada ele morre, a sessão acaba e todos recebem o fim final
        _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
        await sala.tratar(ws_b, b, {"acao": "pronto"})
        final_b = ws_b.do_tipo("fim")[-1]
        assert final_b["situacao"] == "VITORIA" and "parcial" not in final_b
        assert {j["id"]: j["grupo"] for j in final_b["resumo"]["jogadores"]} == {a: 1, b: 2}
        assert {j["id"]: j["resultado"] for j in final_b["resumo"]["jogadores"]} == {a: "EXTRAIU", b: "MORREU"}
        assert ws_a.do_tipo("fim")[-1]["situacao"] == "VITORIA"
        salas.sair(pid, ws_a)
        salas.sair(pid, ws_b)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())


def test_sala_manda_a_mare_na_virada():
    pid, a, b = _cena_dupla()

    async def roteiro():
        ws_a, ws_b = await _conectar(pid, a), await _conectar(pid, b)
        sala = salas._salas[pid]
        await sala.tratar(ws_a, a, {"acao": "pronto"})
        await sala.tratar(ws_b, b, {"acao": "pronto"})
        mare = ws_a.do_tipo("mare")[-1]
        assert mare["rodada"] == 2 and mare["rodadas_restantes"] == 29 and mare["abriram"] == []
        salas.sair(pid, ws_a)
        salas.sair(pid, ws_b)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())


# ================================================================== API e WebSocket (app em processo)
def _cab(conta: dict) -> dict:
    return {"Authorization": f"Bearer {conta['token']}"}


def _conta_api(cliente: TestClient) -> dict:
    main.limite_cadastro._tentativas.clear()
    sufixo = uuid.uuid4().hex[:8]
    r = cliente.post("/api/cadastro", json={"apelido": f"teste_px{sufixo}", "email": f"teste_px{sufixo}@teste.dev",
                                            "senha": "segredo123"})
    assert r.status_code == 200, r.text
    return r.json()


def test_api_cria_sessao_entra_em_grupo_e_o_websocket_traz_o_grupo():
    cliente = TestClient(main.app)
    a, b = _conta_api(cliente), _conta_api(cliente)
    r = cliente.post("/api/partidas", json={"regiao_id": 1, "classe_id": 1, "modo": "PVPVE", "segundos_turno": 15},
                     headers=_cab(a))
    assert r.status_code == 400 and "RN43" in r.json()["erro"]
    pid = cliente.post("/api/partidas", json={"regiao_id": 1, "classe_id": 1, "modo": "PVPVE", "segundos_turno": 30},
                       headers=_cab(a)).json()["partida_id"]
    r = cliente.post(f"/api/partidas/{pid}/entrar", json={"classe_id": 1, "grupo": 9}, headers=_cab(b))
    assert r.status_code == 422
    r = cliente.post(f"/api/partidas/{pid}/entrar", json={"classe_id": 1, "grupo": "novo"}, headers=_cab(b))
    assert r.status_code == 200, r.text
    lobby = cliente.get("/api/lobby", headers=_cab(a)).json()
    sessao = next(s for s in lobby["pvpve"] if s["id"] == pid)
    assert [g["grupo"] for g in sessao["grupos"]] == [1, 2] and sessao["vagas"] == 10
    geral = next(p for p in lobby["partidas"] if p["id"] == pid)      # também na lista geral, já com grupos
    assert geral["modo"] == "PVPVE" and geral["grupos"] == sessao["grupos"] and geral["classes_ocupadas"] == []
    with cliente.websocket_connect(f"/ws/{pid}") as ws:
        ws.send_json({"token": b["token"]})
        inicio = ws.receive_json()
        assert inicio["tipo"] == "inicio" and inicio["modo"] == "PVPVE" and inicio["grupo"] == 2
        assert sum(linha.count(10) for linha in inicio["mapa"]) == 4
        estado = next(m for m in iter(ws.receive_json, None) if m["tipo"] == "estado")["estado"]
        ws.close()
        assert estado["grupo"] == 2 and {j["id"] for j in estado["jogadores"]} == {b["jogador"]["id"]}
        assert estado["rodadas_restantes"] == 30 and len(estado["extracoes"]) == 4


# ================================================================== sessão jogada por bots
# Bot guloso de PvPvE: cura (a si e ao caído do grupo), extrai quando o tempo aperta, quando já
# tem loot e passou de 2/3 do tempo ou quando está mal; ataca jogador de outro grupo que estiver à
# vista; luta com monstro que chegar perto; desafia o Dragão quando está inteiro e ainda há tempo;
# abre baú e pega loot à vista e, a partir da rodada RODADA_CENTRO, vai para o centro (onde o loot
# é melhor e os grupos se encontram). Tudo pelo que o próprio jogador vê (pvpve.visao).
VIDA_PARA_CURAR = 60
FOLGA_EXTRAIR = 3                       # rodadas de folga na volta para a extração
RODADA_CENTRO = 6                       # depois disso o loot de perto não segura mais o bot


def _armas(itens: list[dict], classe: int) -> list[tuple[int, int, int]]:
    from testes.test_expedicao import _armas as armas
    return armas(itens, classe)


def _curas(itens: list[dict]) -> list[tuple[int, int, int]]:
    from testes.test_expedicao import _curas as curas
    return curas(itens)


class _BotPvP:
    def __init__(self, pid: int, jogador: int, classe: int):
        self.pid, self.jogador, self.classe = pid, jogador, classe
        self.sem_espaco: set = set()
        self.extraiu = False
        self.viu_rival = 0                  # rodadas em que um rival estava à vista
        self.dano_pvp = 0
        self.recusas: list[str] = []

    def ler(self) -> bool:
        completo = partidas.estado(self.pid)
        self.estado = pvpve.visao(completo, self.jogador)
        self.eu = next(j for j in self.estado["jogadores"] if j["id"] == self.jogador)
        self.pos = (self.eu["x"], self.eu["y"])
        self.itens = mochila.pessoal(self.jogador)["mochila"]["itens"]
        return (self.estado["situacao"] == "EM_ANDAMENTO" and self.eu["resultado"] == "EM_JOGO"
                and self.eu["vida"] > 0)

    def livre(self) -> set:
        with transacao() as cur:
            chao_ = pvpve.transitaveis(cur, _p(self.pid))
        ocupado = {(j["x"], j["y"]) for j in self.estado["jogadores"] if j["id"] != self.jogador}
        ocupado |= {t for i in self.estado["inimigos"] if i["vida"] > 0 for t in pvpve._corpo(i)}
        return chao_ - ocupado

    def perigo(self) -> set:
        return {tuple(t) for i in self.estado["inimigos"] if i["vida"] > 0 and i.get("telegrafia")
                for t in i["telegrafia"]["tiles"]}

    def andar_para(self, destinos) -> bool:
        livre = self.livre()
        alvos = [d for d in destinos if d in livre or d == self.pos]
        if not alvos or self.pos in destinos or self.eu["passos"] == 0:
            return False
        rota = grade.caminho(self.pos, alvos, lambda q: q in livre)
        if rota is None:
            return False
        rota = rota[:self.eu["passos"]]
        while rota and rota[-1] in self.perigo():
            rota.pop()
        if not rota:
            return False
        try:
            partidas.mover(self.pid, self.jogador, rota[-1])
            return True
        except RegraErro:
            return False

    def usar(self, item: int, alvo, rival: bool = False) -> bool:
        try:
            r = partidas.lancar(self.pid, self.jogador, item, *alvo)
        except RegraErro as erro:
            self.recusas.append(str(erro)[:60])
            return False
        self.dano_pvp += r["efeito"] if rival else 0
        return True

    def cuidar(self) -> bool:
        feridos = sorted((j for j in self.estado["jogadores"] if j.get("grupo") == self.eu["grupo"]
                          and j["resultado"] == "EM_JOGO" and j["vida"] < VIDA_PARA_CURAR),
                         key=lambda j: (not j.get("caido"), j["vida"]))
        for j in feridos:
            d = grade.distancia(self.pos, (j["x"], j["y"]))
            for item, _, alcance in _curas(self.itens):
                if alcance >= d and self.usar(item, (j["x"], j["y"])):
                    return True
        return False

    def bater(self, alvo: dict) -> None:
        """Chega ao alcance e usa a melhor arma (até 2 vezes)."""
        armas = _armas(self.itens, self.classe)
        if not armas:
            return
        alcance = max(a for _, _, a in armas)
        dist = lambda p, u: min(grade.distancia(p, t) for t in pvpve._corpo(u))   # noqa: E731
        if dist(self.pos, alvo) > alcance:
            self.andar_para([t for t in self.livre() if dist(t, alvo) <= alcance])
        for _ in range(2):
            if not self.ler() or self.eu["acoes"] == 0:
                return
            atual = next((u for u in self.estado["jogadores"] + self.estado["inimigos"]
                          if u["id"] == alvo["id"] and ("tipo" in u) == ("tipo" in alvo)), None)
            if not atual or atual["vida"] == 0:
                return
            boas = [a for a in _armas(self.itens, self.classe) if a[2] >= dist(self.pos, atual)]
            if not boas:
                return
            tile = min(pvpve._corpo(atual), key=lambda t: grade.distancia(self.pos, t))
            if not self.usar(max(boas, key=lambda a: a[1])[0], tile, rival="tipo" not in atual):
                return

    def extracao_mais_perto(self):
        abertas = [(e["x"], e["y"]) for e in self.estado["extracoes"] if e["aberta"]]
        return min(abertas, key=lambda e: grade.distancia(self.pos, e), default=None)

    def hora_de_sair(self) -> bool:
        saida = self.extracao_mais_perto()
        if saida is None:
            return False
        rodadas = grade.distancia(self.pos, saida) / max(1, self.eu["passos"] or 3)
        com_loot = any(i["em_risco"] for i in self.itens)
        return (self.estado["rodadas_restantes"] <= rodadas + FOLGA_EXTRAIR
                or (com_loot and self.estado["rodadas_restantes"] <= pvpve.RODADAS_LIMITE // 3)
                or self.eu["vida"] < 40)

    def turno(self) -> None:
        if not self.ler():
            return
        if (self.eu["vida"] < VIDA_PARA_CURAR or any(j.get("caido") for j in self.estado["jogadores"]
                                                    if j.get("grupo") == self.eu["grupo"])):
            if self.cuidar() and not self.ler():
                return
        saida = self.extracao_mais_perto()
        if saida and self.hora_de_sair():
            if self.pos != saida:
                self.andar_para([saida])
            if self.ler() and self.pos == saida:
                pvpve.extrair(self.pid, self.jogador)
                self.extraiu = True
            return
        rivais = [j for j in self.estado["jogadores"] if j.get("grupo") != self.eu["grupo"]
                  and j["resultado"] == "EM_JOGO" and j["vida"] > 0]
        if rivais:
            self.viu_rival += 1
            self.bater(min(rivais, key=lambda j: (grade.distancia(self.pos, (j["x"], j["y"])), j["vida"])))
            return
        if rivais:
            self.viu_rival += 1
        monstros = [i for i in self.estado["inimigos"] if i["vida"] > 0 and not i["chefe"]
                    and grade.distancia(self.pos, (i["x"], i["y"])) <= 4]
        if monstros:
            self.bater(min(monstros, key=lambda i: grade.distancia(self.pos, (i["x"], i["y"]))))
            return
        dragao = next((i for i in self.estado["inimigos"] if i["chefe"] and i["vida"] > 0), None)
        if (dragao and pvpve.no_covil(self.pos) and self.eu["vida"] >= 2 * VIDA_PARA_CURAR
                and self.estado["rodadas_restantes"] > pvpve.RODADAS_LIMITE // 3):
            self.bater(dragao)
            return
        longe_do_centro = self.estado["rodada"] >= RODADA_CENTRO and not pvpve.no_covil(self.pos)
        if longe_do_centro or not self.lootear():
            self.andar_para([q for q in self.livre() if pvpve.no_covil(q) and not pvpve.na_arena(q)])

    def lootear(self) -> bool:
        fechados = [b for b in self.estado["baus"] if not b["aberto"]]
        if fechados:
            bau = min(fechados, key=lambda b: grade.distancia(self.pos, (b["x"], b["y"])))
            if grade.distancia(self.pos, (bau["x"], bau["y"])) > 1:
                self.andar_para(grade.vizinhos((bau["x"], bau["y"])))
            try:
                partidas.abrir_bau(self.pid, self.jogador, bau["id"])
                return True
            except RegraErro:
                return self.eu["passos"] > 0
        if self.pos in {(i["x"], i["y"]) for i in self.estado["chao"]}:
            self.sem_espaco.add(self.pos)
        no_chao = [(i["x"], i["y"]) for i in self.estado["chao"] if (i["x"], i["y"]) not in self.sem_espaco]
        return bool(no_chao) and self.andar_para(no_chao)


def jogar_sessao(regiao: int = 1, grupos: tuple[int, ...] = (2, 2), semente: int = 11) -> dict:
    """Uma sessão inteira com bots; devolve o relatório (rodadas, saídas, PvP, Dragão)."""
    dono = _novo_jogador()
    pid = pvpve.criar(dono, regiao, GUERREIRO, semente=semente)
    classes = (GUERREIRO, CLERIGO, BATEDOR)
    bots = [_BotPvP(pid, dono, GUERREIRO)]
    for g, n in enumerate(grupos, start=1):
        for k in range(n):
            if g == 1 and k == 0:
                continue
            j = _novo_jogador()
            partidas.entrar(j, pid, classes[k], g)
            bots.append(_BotPvP(pid, j, classes[k]))
    for _ in range(pvpve.RODADAS_LIMITE + 2):
        if _p(pid)["situacao"] != "EM_ANDAMENTO":
            break
        for bot in bots:
            if _p(pid)["situacao"] == "EM_ANDAMENTO":
                bot.turno()
        if _p(pid)["situacao"] == "EM_ANDAMENTO":
            _fase(pid)
    fim = _p(pid)
    gente = _sql("SELECT jogador_id, grupo, resultado, itens_garantidos FROM participacao WHERE partida_id = %s", (pid,))
    dragao = _sql("SELECT vida_atual, vida_max FROM inimigo WHERE partida_id = %s AND tipo_inimigo_id = 8", (pid,))[0]
    pvp = _sql("SELECT count(*) AS n FROM abate_jogador WHERE partida_id = %s", (pid,))[0]["n"]
    abatidos = _sql("""SELECT count(*) AS n FROM inimigo WHERE partida_id = %s AND vida_atual = 0
                       AND tipo_inimigo_id <> 8""", (pid,))[0]["n"]
    por_grupo: dict[int, dict] = {}
    for g in gente:
        linha = por_grupo.setdefault(g["grupo"], {"EXTRAIU": 0, "MORREU": 0, "EM_JOGO": 0, "itens": 0})
        linha[g["resultado"]] += 1
        linha["itens"] += g["itens_garantidos"]
    return {"regiao": regiao, "situacao": fim["situacao"], "rodadas": fim["rodada"], "grupos": por_grupo,
            "abates_pvp": pvp, "dano_pvp": sum(b.dano_pvp for b in bots),
            "rodadas_vendo_rival": sum(b.viu_rival for b in bots),
            "monstros_abatidos": abatidos, "dragao": (dragao["vida_atual"], dragao["vida_max"]),
            "mare": fim["rodada"] >= fim["rodadas_limite"]}


def test_sessao_inteira_com_dois_grupos_de_bots():
    r = jogar_sessao(regiao=1, grupos=(2, 2), semente=11)
    print("\nsessão PvPvE com bots:", r)
    assert r["situacao"] in ("VITORIA", "DERROTA")                    # a sessão termina (no máximo pela maré)
    assert r["rodadas"] <= pvpve.RODADAS_LIMITE
    assert sum(g["EM_JOGO"] for g in r["grupos"].values()) == 0
    assert sum(g["EXTRAIU"] + g["MORREU"] for g in r["grupos"].values()) == 4
