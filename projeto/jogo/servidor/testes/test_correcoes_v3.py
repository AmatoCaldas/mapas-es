"""Correções da v3 vindas das revisões, playtests e pendências (área servidor).

Cada teste reproduz um achado: o laço de criar e desistir, quem entra pela REST e nunca conecta, a
névoa do PvPvE (invocados, Manto, Revelar, amuletos, oráculo do mover), o F5 que virava a rodada,
chefes contra o Manto/Raízes/lobo, o lobo como obstáculo, a Pedra do Caçador na Besta, o Perfil de
quem desistiu, o bolso no estado, os buffs na escada, o lobby com o timer e as mensagens novas.
"""
from __future__ import annotations

import asyncio
import uuid
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

import main
from motor import aliados, chefes, efeitos, expedicao, mochila, partidas, perfil, pvpve, salas, sessao, turno
from motor.banco import RegraErro, transacao
from testes import test_expedicao as te
from testes import test_magias_suporte as ib
from testes import test_sessao as s1
from testes.test_chefes import chefe, de, situacao

GUERREIRO, GUARDIAO = 1, 2
BESTA, VIROTE, CACADOR = 27, 28, 71
TELEPORTE, LOBO = 55, 57
_sql = s1._sql


@pytest.fixture(autouse=True)
def _limpar():
    yield
    for prefixo in ("teste\\_ib%", s1.PREFIXO + "%", "teste\\_cv3%"):
        filtro = "(SELECT usuario_id FROM jogador WHERE apelido LIKE %s)"
        _sql(f"DELETE FROM partida WHERE criada_por IN {filtro}", (prefixo,))
        _sql(f"DELETE FROM usuario WHERE id IN {filtro}", (prefixo,))
    te._apagar()


def _conta_api(cliente: TestClient) -> dict:
    main.limite_cadastro._tentativas.clear()
    sufixo = uuid.uuid4().hex[:8]
    r = cliente.post("/api/cadastro", json={"apelido": f"teste_cv3{sufixo}", "email": f"teste_cv3{sufixo}@teste.dev",
                                            "senha": "segredo123"})
    assert r.status_code == 200, r.text
    conta = r.json()
    _sql("""INSERT INTO progresso (jogador_id, xp) VALUES (%s, 1000000)
            ON CONFLICT (jogador_id) DO UPDATE SET xp = EXCLUDED.xp""", (conta["jogador"]["id"],))
    return conta


def _cab(conta: dict) -> dict:
    return {"Authorization": f"Bearer {conta['token']}"}


# ================================================================== 1. criar e desistir em laço
def test_criar_partida_tem_limite_por_conta_e_desistir_tambem():
    cliente = TestClient(main.app)
    conta = _conta_api(cliente)
    eu = str(conta["jogador"]["id"])
    for limite in (main.limite_criar, main.limite_criar_hora, main.limite_desistir):
        limite._tentativas.pop(eu, None)
    for _ in range(main.limite_criar.maximo):
        r = cliente.post("/api/partidas", json={"regiao_id": 1, "classe_id": 1}, headers=_cab(conta))
        assert r.status_code == 200, r.text
        assert cliente.post(f"/api/partidas/{r.json()['partida_id']}/desistir", headers=_cab(conta)).status_code == 200
    r = cliente.post("/api/partidas", json={"regiao_id": 1, "classe_id": 1}, headers=_cab(conta))
    assert r.status_code == 429 and "Muitas tentativas" in r.json()["erro"]
    for _ in range(main.limite_desistir.maximo - main.limite_criar.maximo):
        cliente.post("/api/partidas/1/desistir", headers=_cab(conta))
    assert cliente.post("/api/partidas/1/desistir", headers=_cab(conta)).status_code == 429


def test_vigia_apaga_partidas_encerradas_que_ninguem_jogou():
    vazia, (a,) = s1._partida("CLASSICO", 1)
    sessao.desistir(vazia, a)
    jogada, (b,) = s1._partida("CLASSICO", 1)
    cha = s1._dar(b, 19)                                      # chá: uma jogada de verdade
    eu_b = s1._eu(jogada, b)
    partidas.lancar(jogada, b, cha, eu_b["x"], eu_b["y"])
    sessao.desistir(jogada, b)
    abandonada, (c,) = s1._partida("CLASSICO", 1)
    s1._caiu(abandonada, c)
    s1._encerrar(abandonada, "ABANDONADA")                   # o abandono segura a RN50: fica
    _sql("""UPDATE partida SET inicio = now() - interval '3 hours', termino = now() - interval '2 hours'
            WHERE id = ANY(%s)""", ([vazia, jogada, abandonada],))
    assert sessao.limpar_partidas_vazias() >= 1
    restantes = {r["id"] for r in _sql("SELECT id FROM partida WHERE id = ANY(%s)", ([vazia, jogada, abandonada],))}
    assert restantes == {jogada, abandonada}


# ================================================================== 2. entrou pela REST e nunca conectou
def test_quem_entra_e_nunca_conecta_abandona_e_nao_leva_a_vitoria():
    pid, (a, b) = s1._partida("CLASSICO")
    c = s1._novo_jogador()
    partidas.entrar(c, pid, GUARDIAO)                       # só a REST: nunca abre o WebSocket
    assert s1._eu(pid, c)["desconectado_desde"] is not None
    _sql("""UPDATE participacao SET desconectado_desde = now() - interval '1 minute'
            WHERE partida_id = %s AND jogador_id = %s""", (pid, c))
    s1._encerrar(pid, "VITORIA")
    assert s1._eu(pid, c)["resultado"] == "ABANDONOU" and s1._abandonos(c) == 1
    creditos = {(r["jogador_id"], r["motivo"]) for r in _sql(
        "SELECT jogador_id, motivo FROM progresso_evento WHERE partida_id = %s", (pid,))}
    assert (a, "VITORIA") in creditos and not [x for x in creditos if x[0] == c]


def test_queda_curta_nao_e_abandono():
    pid, (a, b) = s1._partida("CLASSICO")
    s1._caiu(pid, b, ha_s=3)                                 # F5 / troca de rede: 3 s fora
    s1._encerrar(pid, "VITORIA")
    assert s1._eu(pid, b)["resultado"] == "EM_JOGO" and s1._abandonos(b) == 0
    assert (b, "VITORIA") in {(r["jogador_id"], r["motivo"]) for r in _sql(
        "SELECT jogador_id, motivo FROM progresso_evento WHERE partida_id = %s", (pid,))}


def test_primeira_conexao_limpa_a_marca_de_quem_entrou():
    pid, (a, b) = s1._partida("CLASSICO")
    c = s1._novo_jogador()
    partidas.entrar(c, pid, GUARDIAO)

    async def roteiro():
        ws = await s1._conectar(pid, c)
        assert s1._eu(pid, c)["desconectado_desde"] is None
        salas.sair(pid, ws, c)
        await asyncio.sleep(0.3)
    asyncio.run(roteiro())


# ================================================================== 12. F5 de quem joga com alguém assistindo
def test_f5_do_ultimo_que_joga_nao_vira_a_rodada_por_quem_so_assiste():
    pid, (a, b) = s1._partida("CLASSICO")

    async def roteiro():
        ws_a, ws_b = await s1._conectar(pid, a), await s1._conectar(pid, b)
        sala = salas._salas[pid]
        await sala.tratar(ws_b, b, {"acao": "desistir"})       # B desiste e fica assistindo
        assert s1._p(pid)["rodada"] == 1
        salas.sair(pid, ws_a, a)                                # A aperta F5 sem ter jogado
        await asyncio.sleep(0.3)
        assert s1._p(pid)["rodada"] == 1 and s1._eu(pid, a)["resultado"] == "EM_JOGO"
        ws_a2 = await s1._conectar(pid, a)
        assert not s1._eu(pid, a)["pronto"]                     # a vez dele continua lá
        salas.sair(pid, ws_a2, a)
        salas.sair(pid, ws_b, b)
        await asyncio.sleep(0.3)
    asyncio.run(roteiro())


def test_so_caidos_no_mapa_ainda_viram_a_rodada():
    pid, (a, b) = s1._partida("MASMORRA")
    _sql("UPDATE participacao SET vida = 0, pronto = true WHERE partida_id = %s", (pid,))
    with transacao() as cur:
        assert turno.todos_prontos(cur, pid, [a])              # só caídos no mapa e um deles na sala: vira
    _sql("UPDATE participacao SET vida = 50 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    with transacao() as cur:
        assert not turno.todos_prontos(cur, pid, [a])          # B de pé e fora da sala: espera o timer


# ================================================================== 8. desistir alheio não pega a trava
def test_desistir_de_partida_alheia_e_recusado_sem_esperar_a_trava():
    pid, (a, b) = s1._partida("CLASSICO")
    estranho = s1._novo_jogador()

    async def roteiro():
        ws_a = await s1._conectar(pid, a)
        sala = salas._salas[pid]
        async with sala.trava:                                   # a sala ocupada com uma ação longa
            with pytest.raises(RegraErro, match="não está nesta partida"):
                await asyncio.wait_for(salas.desistir(pid, estranho), 2)
        salas.sair(pid, ws_a, a)
        await asyncio.sleep(0.3)
    asyncio.run(roteiro())


# ================================================================== névoa do PvPvE (pura)
def _j(id_, x, y, grupo, **extra):
    return {"id": id_, "x": x, "y": y, "vida": 50, "grupo": grupo, "resultado": "EM_JOGO", "efeitos": [],
            "bonus": {"alcance": 1, "sorte": 25, "vida_max": 15, "passos": 0, "cura": 0}, "visao_extra": 0, **extra}


def _estado(jogadores, invocados=()):
    return {"id": 1, "modo": "PVPVE", "jogadores": list(jogadores), "inimigos": [], "chao": [], "loots": [],
            "baus": [], "obstaculos": [], "perigos": [], "invocados": list(invocados)}


def _lobo(id_, x, y, dono):
    return {"id": id_, "tipo": "LOBO_ESPIRITUAL", "sprite": "lobo_espiritual", "x": x, "y": y, "vida": 12,
            "vida_maxima": 12, "dono": dono, "rodadas": 3}


def test_invocados_passam_pela_visao():
    est = _estado([_j(1, 5, 5, 1), _j(2, 25, 25, 2), _j(3, 6, 5, 2)],
                  [_lobo(10, 21, 20, 2), _lobo(11, 7, 5, 3), _lobo(12, 30, 30, 1)])
    de_1 = pvpve.visao(est, 1)
    assert {i["id"]: i["dono"] for i in de_1["invocados"]} == {11: None, 12: 1}    # o do grupo sempre; o rival
    assert {i["id"] for i in pvpve.visao(est, 2)["invocados"]} == {10, 11}       # no raio, sem dono


def test_manto_esconde_do_rival_e_o_grupo_continua_vendo():
    manto = [{"efeito": "INVISIVEL", "rodadas": 1}]
    est = _estado([_j(1, 5, 5, 1), _j(2, 8, 5, 2, efeitos=manto), _j(3, 9, 5, 2), _j(4, 6, 5, 1, efeitos=manto)])
    assert {j["id"] for j in pvpve.visao(est, 1)["jogadores"]} == {1, 3, 4}
    assert {j["id"] for j in pvpve.visao(est, 3)["jogadores"]} == {1, 2, 3}     # o colega invisível, sim
    mov = {"tipo": "movimento", "jogador": 2, "caminho": [[8, 4], [7, 4]], "coletas": []}
    assert pvpve.filtrar(mov, est, 1) is None and pvpve.filtrar(mov, est, 3) == mov
    manto_jogada = {"tipo": "jogada", "jogador": 2, "alvo": [8, 5], "alvos": [{"tipo": "JOGADOR", "id": 2, "x": 8,
                                                                                 "y": 5, "efeito": 0}],
                    "area_alvos": [[8, 5]], "mortes": [], "magia": {"tipo": "manto", "rodadas": 1}}
    assert pvpve.filtrar(manto_jogada, est, 1) is None
    golpe = {**manto_jogada, "alvo": [5, 5], "alvos": [{"tipo": "JOGADOR", "id": 1, "x": 5, "y": 5, "efeito": 6}],
             "area_alvos": [[5, 5]], "magia": None}
    assert pvpve.filtrar(golpe, est, 1)["alvos"] == golpe["alvos"]        # quem leva o golpe fica sabendo


def test_revelar_amplia_a_visao_de_quem_lancou():
    est = _estado([_j(1, 5, 5, 1, visao_extra=3), _j(2, 5, 13, 2), _j(3, 20, 20, 1), _j(4, 20, 29, 2)])
    assert 2 in {j["id"] for j in pvpve.visao(est, 1)["jogadores"]}        # a 8: só com o +3
    assert 2 in {j["id"] for j in pvpve.visao(est, 3)["jogadores"]}        # a visão é do grupo
    est2 = _estado([_j(1, 5, 5, 1), _j(2, 5, 13, 2)])
    assert 2 not in {j["id"] for j in pvpve.visao(est2, 1)["jogadores"]}


def test_amuletos_e_revelar_do_rival_nao_saem():
    est = _estado([_j(1, 5, 5, 1), _j(2, 7, 5, 2), _j(3, 6, 5, 1)])
    vistos = {j["id"]: j for j in pvpve.visao(est, 1)["jogadores"]}
    assert "bonus" not in vistos[2] and "visao_extra" not in vistos[2]
    assert vistos[3]["bonus"]["sorte"] == 25 and vistos[1]["visao_extra"] == 0


def test_acoes_do_lobo_chegam_ao_grupo_do_dono_e_ao_rival_so_no_raio():
    est = _estado([_j(1, 5, 5, 1), _j(2, 25, 25, 2)], [_lobo(10, 6, 6, 1)])
    mordida = {"tipo": "invocado", "inimigo_id": None, "invocado_id": 10, "dono": 1, "caminho": [[6, 6]],
               "alvo": 99, "dano": 4, "vida": 3}
    sumiu = {"tipo": "invocado_sumiu", "inimigo_id": None, "invocado_id": 10, "dono": 1, "caminho": [],
             "x": 6, "y": 6, "motivo": "tempo"}
    fase = {"tipo": "fase_inimigos", "acoes": [mordida, sumiu], "mortes": [], "situacao": "EM_ANDAMENTO"}
    assert pvpve.filtrar(fase, est, 1)["acoes"] == [mordida, sumiu]
    assert pvpve.filtrar(fase, est, 2)["acoes"] == []
    perto = _estado([_j(1, 5, 5, 1), _j(2, 9, 6, 2)], [_lobo(10, 6, 6, 1)])
    assert [a["dono"] for a in pvpve.filtrar(fase, perto, 2)["acoes"]] == [None, None]


def test_revelar_e_lobo_na_jogada_so_no_raio():
    est = _estado([_j(1, 5, 5, 1), _j(2, 25, 25, 2), _j(3, 10, 5, 2)])      # B vê o herói, não a aranha
    revelar = {"tipo": "jogada", "jogador": 1, "alvo": [5, 5], "alvos": [], "area_alvos": [], "mortes": [],
               "magia": {"tipo": "revelar", "tiles": [], "revelados": [{"id": 7, "x": 5, "y": 9}], "rodadas": 2}}
    assert pvpve.filtrar(revelar, est, 3)["magia"]["revelados"] == []          # a aranha a 10 de B não sai
    invocar = {"tipo": "jogada", "jogador": 1, "alvo": [6, 5], "alvos": [], "area_alvos": [], "mortes": [],
               "magia": {"tipo": "invocar", "tiles": [[6, 5]], "para": [6, 5], "rodadas": 3,
                         "invocado": _lobo(10, 6, 5, 1)}}
    est_longe = _estado([_j(1, 5, 5, 1), _j(3, 15, 5, 2)])
    assert pvpve.filtrar(invocar, est_longe, 3) is None                        # de longe: nada
    meio = _estado([_j(1, 5, 5, 1), _j(3, 11, 9, 2)])                          # vê o alvo (6,5)? a 9: não
    assert pvpve.filtrar({**invocar, "alvo": [10, 9]}, meio, 3)["magia"]["invocado"] is None
    perto = pvpve.filtrar(invocar, _estado([_j(1, 5, 5, 1), _j(3, 9, 5, 2)]), 3)
    assert perto["magia"]["invocado"]["dono"] is None and perto["magia"]["invocado"]["x"] == 6


# ================================================================== névoa do PvPvE (banco)
def test_mover_na_nevoa_nao_entrega_o_lobo_nem_o_invisivel():
    cena = ib._Cena.pvpve()
    colega, rival = cena.aliados
    o = cena.lugar([(1, 0), (2, 0), (3, 0)])
    lobo = cena.lancar(LOBO, ib._soma(o, (1, 0)))["magia"]["invocado"]
    cena.por(colega, ib._soma(o, (3, 0)))
    longe = next(p for p in sorted(cena.tiles, key=lambda p: -abs(p[0] - o[0]) - abs(p[1] - o[1]))
                 if cena.tiles[p] and p not in cena.usados)
    cena.por(rival, longe)
    with transacao() as cur:
        p = dict(_sql("SELECT * FROM partida WHERE id = %s", (cena.pid,))[0])
        ocupado, ocultos = partidas._obstaculos(cur, cena.pid, rival)
        assert (lobo["x"], lobo["y"]) in ocupado
        ocupado, ocultos = pvpve.na_nevoa(cur, p, rival, ocupado, ocultos)
    assert (lobo["x"], lobo["y"]) not in ocupado and ocultos[(lobo["x"], lobo["y"])]["invocado_id"] == lobo["id"]
    # o colega com o Manto ao lado do rival: some do "ocupado" dele também
    cena.por(rival, ib._soma(o, (4, 0)))
    cena.efeito("JOGADOR", colega, "INVISIVEL", 1)
    with transacao() as cur:
        ocupado, ocultos = pvpve.na_nevoa(cur, p, rival, *partidas._obstaculos(cur, cena.pid, rival))
    assert ib._soma(o, (3, 0)) not in ocupado and ocultos[ib._soma(o, (3, 0))]["jogador_id"] == colega


# ================================================================== chefes: Manto, Raízes e lobo
def test_chefe_nao_mira_quem_esta_com_o_manto():
    sumido = chefes.JogadorAlvo(1, (7, 7), invisivel=True)
    for tipo in (16, 17, 18, 19, 8):
        plano = chefes.planejar(situacao(chefe(tipo), [sumido]))
        assert not de(plano, chefes.Telegrafar) and not de(plano, chefes.Atacar) and not de(plano, chefes.Mover)
    visivel = chefes.JogadorAlvo(2, (12, 12))
    plano = chefes.planejar(situacao(chefe(16), [sumido, visivel]))
    tel = de(plano, chefes.Telegrafar)
    assert not tel or sumido.pos not in tel[0].tiles or visivel.pos in tel[0].tiles


def test_area_marcada_pega_quem_ficou_mesmo_invisivel():
    tel = chefes.Telegrafia("golpe_cone", ((7, 6), (7, 7)), 20)
    plano = chefes.planejar(situacao(chefe(16, telegrafia=tel), [chefes.JogadorAlvo(1, (7, 7), invisivel=True)]))
    assert [a.jogador_id for a in de(plano, chefes.Executar)[0].acertos] == [1]


def test_chefe_preso_nao_anda_nem_pula_mas_bate():
    longe = chefes.JogadorAlvo(1, (7, 12))
    solto = chefes.planejar(situacao(replace_cd(chefe(16)), [longe]))
    assert de(solto, chefes.Mover)
    preso = chefes.planejar(situacao(replace_cd(chefe(16)), [longe], preso=True))
    assert not de(preso, chefes.Mover) and not de(preso, chefes.Pular)
    colado = chefes.planejar(situacao(replace_cd(chefe(16)), [chefes.JogadorAlvo(1, (7, 6))], preso=True))
    assert de(colado, chefes.Atacar)
    pulo = chefes.planejar(situacao(replace_cd(chefe(16, vida_pct=40, fase=2)), [longe], preso=True))
    assert not de(pulo, chefes.Pular)
    investida = chefes.planejar(situacao(chefe(18), [chefes.JogadorAlvo(1, (7, 9))], preso=True))
    assert not de(investida, chefes.Telegrafar)


def replace_cd(ch):
    """Chefe com o ataque forte em recarga (só anda e bate)."""
    return replace(ch, cooldowns={"forte": 9})


def test_dragao_ve_o_manto_as_raizes_e_o_lobo():
    cena = ib._Cena.pvpve()
    colega, rival = cena.aliados
    with transacao() as cur:
        p = dict(_sql("SELECT * FROM partida WHERE id = %s", (cena.pid,))[0])
        dragao = _sql("""SELECT id, x, y, vida_atual, estado_chefe FROM inimigo WHERE partida_id = %s
                         AND estado_chefe IS NOT NULL""", (cena.pid,))[0]
    perto = (dragao["x"] - 2, dragao["y"])
    cena.por(cena.heroi, perto)
    cena.efeito("JOGADOR", cena.heroi, "INVISIVEL", 1)
    cena.efeito("INIMIGO", dragao["id"], "PRESO", 2)
    with transacao() as cur:
        lobo = aliados.invocar(cur, cena.pid, {"jogador_id": colega, "grupo": 1}, (perto[0], perto[1] + 1))
        arena = frozenset(t for t in pvpve._chao_da_regiao(cur, p["regiao_id"]) if pvpve.na_arena(t))
        sit = pvpve._situacao_dragao(cur, p, dragao, arena)
    assert sit.preso and (lobo["x"], lobo["y"]) in sit.ocupados
    assert [(a.id, a.invisivel) for a in sit.jogadores] == [(cena.heroi, True)]


# ================================================================== lobo como obstáculo e dono que sai
def test_teleporte_e_muralha_nao_vao_para_o_tile_do_lobo():
    cena = ib._Cena.classica()
    o = cena.lugar([(1, 0), (2, 0), (0, 1)])
    lobo = cena.lancar(LOBO, ib._soma(o, (1, 0)))["magia"]["invocado"]
    with pytest.raises(RegraErro, match="RN13"):
        cena.lancar(TELEPORTE, (lobo["x"], lobo["y"]))
    assert (cena.eu()["x"], cena.eu()["y"]) == o
    assert _sql("SELECT fn_muralha_cabe(%s, %s, %s) AS ok", (cena.pid, lobo["x"], lobo["y"]))[0]["ok"] is False
    assert _sql("SELECT fn_muralha_cabe(%s, %s, %s) AS ok", (cena.pid, *ib._soma(o, (2, 0))))[0]["ok"] is True


def test_lobo_sai_do_mapa_quando_o_dono_desiste():
    cena = ib._Cena.classica()
    o = cena.lugar([(1, 0)])
    cena.lancar(LOBO, ib._soma(o, (1, 0)))
    assert len(cena.invocados()) == 1
    sessao.desistir(cena.pid, cena.heroi)
    assert cena.invocados() == [] and partidas.estado(cena.pid)["invocados"] == []


def test_entrar_no_classico_nao_nasce_em_cima_do_lobo():
    cena = ib._Cena.classica(n_aliados=0)
    o = cena.lugar([(1, 0), (-1, 0), (0, 1), (0, -1)])
    cena.lancar(LOBO, ib._soma(o, (1, 0)))
    for vizinho in ((-1, 0), (0, 1), (0, -1)):                 # só sobra o tile do lobo colado no herói
        cena.inimigo(ib._soma(o, vizinho), vida=99)
    novo = ib._novo_jogador()
    partidas.entrar(novo, cena.pid, GUERREIRO)
    assert (cena.eu(novo)["x"], cena.eu(novo)["y"]) != ib._soma(o, (1, 0))


# ================================================================== 10/28. Pedra do Caçador na Besta
def test_pedra_do_cacador_vale_na_geometria_da_besta():
    cena = ib._Cena.classica()
    o = cena.lugar([(k, 0) for k in range(1, 7)])
    goblin = cena.inimigo(ib._soma(o, (6, 0)), vida=50)
    ib._dar(cena.heroi, VIROTE, 5)
    besta = ib._dar(cena.heroi, BESTA)
    with pytest.raises(RegraErro, match="RN13"):
        partidas.lancar(cena.pid, cena.heroi, besta, o[0] + 6, o[1])
    ib._dar(cena.heroi, CACADOR)
    r = partidas.lancar(cena.pid, cena.heroi, besta, o[0] + 6, o[1])
    assert [a["id"] for a in r["alvos"]] == [goblin] and cena.ini(goblin)["vida_atual"] < 50


# ================================================================== 11. Perfil de quem desistiu
def test_perfil_nao_conta_vitoria_de_quem_desistiu_ou_abandonou():
    pid, (a, b) = s1._partida("CLASSICO")
    c = s1._novo_jogador()
    partidas.entrar(c, pid, GUARDIAO)
    sessao.marcar_conectado(pid, c)
    sessao.desistir(pid, b)
    s1._caiu(pid, c)
    s1._encerrar(pid, "VITORIA")
    for jogador, vitorias in ((a, 1), (b, 0), (c, 0)):
        est = perfil.perfil(jogador_id=jogador)["estatisticas"]
        assert est["vitorias"] == vitorias and est["taxa_vitoria"] == 100.0 * vitorias
    assert [cl["vitorias"] for cl in _sql("SELECT vitorias FROM vw_perfil_classe WHERE jogador_id = %s", (b,))] == [0]


# ================================================================== 22/27. Item com padrão e o bolso na partida
def test_item_traz_o_padrao_e_o_estado_pessoal_traz_o_bolso():
    jogador = s1._novo_jogador()
    with transacao() as cur:
        mochila.garantir_kit(cur, jogador)
        tremor = mochila.guardar(cur, jogador, 58, 1, None)[0][-1]
        cur.execute("UPDATE mochila SET bolso = true WHERE jogador_id = %s", (jogador,))
    item = next(i for i in mochila.ver(jogador)["mochila"]["itens"] if i["id"] == tremor)
    assert item["padrao"] == "GIRO" and item["padrao_params"] == {"empurra": 1}
    assert next(c for c in mochila.catalogo()["cartas"] if c["id"] == 9)["padrao"] == "CONE"
    assert mochila.pessoal(jogador)["tem_bolso"] is True and mochila.pessoal(jogador)["bolso"] is None
    pocao = next(i for i in mochila.ver(jogador)["mochila"]["itens"] if i["nome"] == "Poção de Vida") \
        if any(i["nome"] == "Poção de Vida" for i in mochila.ver(jogador)["mochila"]["itens"]) else None
    pequeno = pocao or next(i for i in mochila.ver(jogador)["mochila"]["itens"] if len(i["celulas"]) == 1)
    mochila.mover_fora(jogador, pequeno["id"], "BOLSO", None, None, 0)
    assert mochila.pessoal(jogador)["bolso"]["id"] == pequeno["id"]


# ================================================================== 29/21/37. Escada: buffs, desconectado, aviso
def _na_escada(pid: int, jogador: int) -> tuple[int, int]:
    escada = tuple(partidas.estado(pid)["escada"])
    te._por(pid, jogador, escada)
    return escada


def test_descer_mantem_os_buffs_e_tira_os_efeitos_ruins():
    pid, (a,) = te._expedicao(n=1)
    _na_escada(pid, a)
    with transacao() as cur:
        efeitos.aplicar(cur, pid, efeitos.JOGADOR, a, "FORTE", 2, 3)
        efeitos.aplicar(cur, pid, efeitos.JOGADOR, a, "ARMA_FOGO", 3)
        efeitos.aplicar(cur, pid, efeitos.JOGADOR, a, "VENENO", 2)
    expedicao.descer(pid, a)
    ativos = {r["efeito"] for r in _sql("SELECT efeito FROM efeito_ativo WHERE partida_id = %s", (pid,))}
    assert ativos == {"FORTE", "ARMA_FOGO"}


def test_descer_leva_quem_caiu_da_conexao_e_avisa_quem_segura_o_grupo():
    pid, (a, b, c) = te._expedicao(n=3)
    escada = _na_escada(pid, a)
    dist = lambda q: abs(q[0] - escada[0]) + abs(q[1] - escada[1])     # noqa: E731
    longe = sorted((q for q in te._chao_livre(pid) if dist(q) > expedicao.RAIO_DESCER), key=dist, reverse=True)
    te._por(pid, b, longe[0])
    te._por(pid, c, longe[1])

    async def roteiro():
        ws_a, ws_b = await s1._conectar(pid, a), await s1._conectar(pid, b)
        sessao.marcar_desconectado(pid, c)                     # C caiu (sala não conectou)
        sala = salas._salas[pid]
        await sala.tratar(ws_a, a, {"acao": "descer"})
        assert "falta chegar" in ws_a.do_tipo("erro")[-1]["mensagem"]
        aviso = ws_b.do_tipo("aviso")[-1]
        assert aviso["jogador"] == a and "falta chegar" in aviso["texto"]
        apelido_c = _sql("SELECT apelido FROM jogador WHERE usuario_id = %s", (c,))[0]["apelido"]
        assert apelido_c not in aviso["texto"]                 # desconectado não segura a descida
        salas.sair(pid, ws_a, a)
        salas.sair(pid, ws_b, b)
        await asyncio.sleep(0.3)
    asyncio.run(roteiro())
    te._por(pid, a, next(q for q in te._chao_livre(pid) if dist(q) == 1))
    te._por(pid, b, escada)
    expedicao.descer(pid, b)
    assert _sql("SELECT andar FROM partida WHERE id = %s", (pid,))[0]["andar"] == 2
    assert s1._eu(pid, c)["resultado"] == "EM_JOGO"           # foi junto


# ================================================================== 31/34/30. Lobby, preso e realocados
def test_lobby_traz_o_timer_da_partida():
    pid, (a, b) = s1._partida("CLASSICO")
    turno.definir_segundos(pid, 0)
    assert next(p for p in partidas.abertas() if p["id"] == pid)["segundos_turno"] == 0


def test_preso_que_tenta_andar_sabe_que_esta_preso():
    cena = ib._Cena.classica()
    o = cena.lugar([(1, 0)])
    cena.efeito("JOGADOR", cena.heroi, "PRESO", 2)
    with pytest.raises(RegraErro, match="preso por raízes"):
        partidas.mover(cena.pid, cena.heroi, ib._soma(o, (1, 0)))


def test_sessao_avisa_os_itens_realocados_ate_o_jogador_ver():
    cliente = TestClient(main.app)
    conta = _conta_api(cliente)
    eu = conta["jogador"]["id"]
    _sql("""INSERT INTO item_realocado (item_id, jogador_id, carta_id, de, para) VALUES (1, %s, 45, 'MOCHILA', 'BAU')""",
         (eu,))
    s = cliente.get("/api/sessao", headers=_cab(conta)).json()
    assert [(r["carta_id"], r["para"]) for r in s["realocados"]] == [(45, "BAU")] and s["realocados"][0]["nome"]
    r = cliente.post("/api/sessao/realocados/vistos", headers={**_cab(conta), "Content-Length": "0"})
    assert r.status_code == 200 and r.json() == {"vistos": 1}
    assert cliente.get("/api/sessao", headers=_cab(conta)).json()["realocados"] == []
    _sql("DELETE FROM item_realocado WHERE jogador_id = %s", (eu,))


# ================================================================== 32. Teleporte e Muralha não sondam a névoa
def test_teleporte_na_aranha_de_tocaia_e_emboscada_e_gasta_o_pergaminho():
    cena = ib._Cena.classica()
    o = cena.lugar([(2, 0), (3, 0), (3, -1), (3, 1)])
    aranha = cena.inimigo(ib._soma(o, (2, 0)), oculto=True)
    pergaminho = ib._dar(cena.heroi, TELEPORTE)
    r = partidas.lancar(cena.pid, cena.heroi, pergaminho, *ib._soma(o, (2, 0)))
    assert r["magia"]["para"] is None and r["magia"]["emboscada"]["inimigo_id"] == aranha
    assert (cena.eu()["x"], cena.eu()["y"]) == o and not cena.ini(aranha)["oculto"]
    assert _sql("SELECT 1 FROM item WHERE id = %s", (pergaminho,)) == [] and cena.eu()["acoes"] == 1
    tocaia = cena.inimigo(ib._soma(o, (3, 0)), oculto=True)          # Muralha: sobe só nos lados livres
    muralha = partidas.lancar(cena.pid, cena.heroi, ib._dar(cena.heroi, 12), *ib._soma(o, (3, 0)))
    assert muralha["magia"]["emboscada"]["inimigo_id"] == tocaia
    assert sorted(map(tuple, muralha["magia"]["tiles"])) == sorted([ib._soma(o, (3, -1)), ib._soma(o, (3, 1))])


def test_teleporte_no_rival_com_manto_e_emboscada_e_no_visivel_e_recusa():
    cena = ib._Cena.pvpve()
    colega, rival = cena.aliados
    o = cena.lugar([(2, 0), (0, 2)])
    cena.por(rival, ib._soma(o, (2, 0)))
    with pytest.raises(RegraErro, match="RN13: o teleporte precisa"):
        cena.lancar(TELEPORTE, ib._soma(o, (2, 0)))
    cena.efeito("JOGADOR", rival, "INVISIVEL", 1)
    r = cena.lancar(TELEPORTE, ib._soma(o, (2, 0)))
    assert r["magia"]["para"] is None and r["magia"]["emboscada"] == {"inimigo_id": None, "x": o[0] + 2, "y": o[1]}
    assert (cena.eu()["x"], cena.eu()["y"]) == o
