"""Correções da revisão da onda 3 (servidor), contra o banco de desenvolvimento (PGDATABASE).

Cada teste reproduz um achado das revisões/playtests: quem saiu (extraiu/morreu) fica livre, a névoa
não vaza (mover, ação do Dragão, jogada em área, fim parcial, passar/pegar/baú), semente secreta,
fim individual na masmorra, contagem de loot e abates, XP de PvP, sala de espera do PvPvE, teto do
"sem limite", conexões repetidas, mensagens de banco legíveis, apelido sem maiúsculas, inventário v1
e retry de migração.
"""
from __future__ import annotations

import asyncio
import os
import random
import uuid

import bcrypt
import pytest
from fastapi.testclient import TestClient

import main
import migrar
from motor import contas, expedicao, grade, mercador, mochila, partidas, perfil, pvpve, salas, turno
from motor.banco import RegraErro, consultar, transacao
from testes import test_expedicao as te
from testes import test_pvpve as tx

_HASH = bcrypt.hashpw(b"sem-login", bcrypt.gensalt(4)).decode("ascii")
GUERREIRO, GUARDIAO, CLERIGO = 1, 2, 3


@pytest.fixture(autouse=True)
def _limpar():
    salas._pings.clear()
    yield
    tx._apagar()
    te._apagar()
    with transacao() as cur:
        cur.execute("""DELETE FROM partida WHERE criada_por IN
                       (SELECT usuario_id FROM jogador WHERE lower(apelido) LIKE 'teste\\_c%')""")
        cur.execute("""DELETE FROM usuario WHERE id IN
                       (SELECT usuario_id FROM jogador WHERE lower(apelido) LIKE 'teste\\_c%')""")


def _sql(sql: str, parametros=()) -> list[dict]:
    with transacao() as cur:
        cur.execute(sql, parametros)
        return [dict(r) for r in cur.fetchall()] if cur.description else []


def _extrair_na_masmorra() -> tuple[int, int, int]:
    """Masmorra com A e B no 2º andar; A extraiu, B segue no mapa."""
    pid, (a, b) = te._expedicao(n=2)
    te._descer_ate(pid, 2)
    te._sem_inimigos_comuns(pid)
    te._por(pid, a, tuple(partidas.estado(pid)["extracoes"][0]))
    expedicao.extrair(pid, a)
    return pid, a, b


# ================================================================== quem saiu fica livre (RN11, Mercador, Acampamento)
def test_quem_extraiu_na_masmorra_fica_livre_para_o_acampamento_e_outra_partida():
    pid, a, b = _extrair_na_masmorra()
    assert te._p(pid)["situacao"] == "EM_ANDAMENTO"
    assert partidas.partida_atual(a) is None and partidas.partida_atual(b) == pid
    assert mochila.ver(a)["em_partida"] is None
    assert mercador.ver(a)["em_partida"] is False and mercador.ver(b)["em_partida"] is True
    item = consultar("SELECT id FROM item WHERE jogador_id = %s AND local = 'BAU' LIMIT 1", (a,))[0]["id"]
    mochila.descartar_fora(a, item)                                   # o Acampamento atende
    nova = expedicao.criar(a, 1, GUERREIRO)                           # RN11 não prende mais
    assert partidas.partida_atual(a) == nova
    with pytest.raises(RegraErro) as erro:                            # quem ainda está no mapa, sim
        expedicao.criar(b, 1, GUERREIRO)
    assert str(erro.value) == f"RN11: você já está na partida #{pid} em andamento"   # sem o id do jogador


def test_quem_morreu_no_pvpve_fica_livre_e_a_sessao_segue():
    pid, a, b = tx._cena_dupla()
    c = tx._novo_jogador()
    partidas.entrar(c, pid, CLERIGO, 1)                               # A tem colega: a sessão continua
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    tx._fase(pid)
    assert tx._eu(pid, b)["resultado"] == "MORREU" and tx._p(pid)["situacao"] == "EM_ANDAMENTO"
    assert partidas.partida_atual(b) is None and mochila.ver(b)["em_partida"] is None
    assert pvpve.criar(b, 1, GUERREIRO)                               # pode abrir outra sessão


def test_rn11_ignora_a_carga_historica_sem_classe():
    dono, a = tx._novo_jogador(), tx._novo_jogador()
    velha = partidas.criar(dono, 1, GUERREIRO)
    with transacao() as cur:
        livres = partidas._transitaveis(cur, 1)
        cur.execute("""SELECT x, y FROM participacao WHERE partida_id = %(p)s
                       UNION SELECT x, y FROM inimigo WHERE partida_id = %(p)s""", {"p": velha})
        livres -= {(r["x"], r["y"]) for r in cur.fetchall()}
        x, y = min(livres)
        cur.execute("""INSERT INTO participacao (partida_id, jogador_id, x, y, passos)
                       VALUES (%s, %s, %s, %s, 3)""", (velha, a, x, y))      # como a carga do curso: sem classe
    assert partidas.partida_atual(a) is None
    assert pvpve.criar(a, 1, GUERREIRO)


# ================================================================== névoa do PvPvE
def test_mover_para_tile_de_monstro_na_nevoa_responde_como_tile_livre():
    pid, a, b = tx._cena_dupla()
    pb = (tx._eu(pid, b)["x"], tx._eu(pid, b)["y"])
    pa = (tx._eu(pid, a)["x"], tx._eu(pid, a)["y"])
    longe = tx._tile(pid, pb, 12, [pa], 7)
    livre = tx._tile(pid, pb, 12, [pa, longe], 7)
    with transacao() as cur:
        expedicao._inserir_inimigo(cur, pid, 1, longe[0], longe[1], 1.0)
    with pytest.raises(RegraErro) as monstro:
        partidas.mover(pid, b, longe)
    with pytest.raises(RegraErro) as vazio:
        partidas.mover(pid, b, livre)
    assert str(monstro.value) == str(vazio.value) and "Longe demais" in str(monstro.value)


def test_monstro_a_vista_continua_bloqueando_o_tile():
    pid, a, b = tx._cena_dupla()
    pb = (tx._eu(pid, b)["x"], tx._eu(pid, b)["y"])
    perto = tx._tile(pid, pb, 2)
    with transacao() as cur:
        expedicao._inserir_inimigo(cur, pid, 1, perto[0], perto[1], 1.0)
    with pytest.raises(RegraErro, match="Não dá para ficar nesse tile"):
        partidas.mover(pid, b, perto)


def _estado_dragao() -> dict:
    return {"modo": "PVPVE",
            "jogadores": [{"id": 1, "grupo": 1, "x": 5, "y": 20, "vida": 50, "resultado": "EM_JOGO"},
                          {"id": 2, "grupo": 2, "x": 11, "y": 23, "vida": 111, "resultado": "EM_JOGO"}],
            "inimigos": [{"id": 99, "chefe": True, "x": 15, "y": 15, "tamanho": 2}]}


def test_ataque_do_dragao_em_alvo_oculto_nao_traz_dados_do_alvo():
    acao = {"tipo": "atacar", "inimigo_id": 99, "jogador_id": 2, "ataca": 2, "dano": 15, "vida": 111,
            "escudo": 0, "distancia": 1, "efeito_aplicado": "QUEIMADURA", "caminho": []}
    msg = pvpve.filtrar({"tipo": "fase_inimigos", "acoes": [acao], "mortes": []}, _estado_dragao(), 1)
    visto = msg["acoes"][0]
    assert visto["inimigo_id"] == 99 and visto["ataca"] is None and visto["jogador_id"] is None
    assert not {"vida", "escudo", "distancia", "efeito_aplicado"} & set(visto)
    proprio = pvpve.filtrar({"tipo": "fase_inimigos", "acoes": [acao], "mortes": []}, _estado_dragao(), 2)
    assert proprio["acoes"][0]["vida"] == 111                          # quem levou o golpe vê tudo


def test_jogada_sentida_nao_lista_alvos_da_area_fora_da_visao():
    estado = {"modo": "PVPVE",
              "jogadores": [{"id": 1, "grupo": 1, "x": 5, "y": 5, "vida": 50, "resultado": "EM_JOGO"},
                            {"id": 2, "grupo": 2, "x": 12, "y": 5, "vida": 50, "resultado": "EM_JOGO"}],
              "inimigos": []}
    msg = {"tipo": "jogada", "jogador": 2, "alvo": [10, 5], "area_alvos": [[10, 5], [11, 6], [13, 5]],
           "mortes": [{"inimigo_id": 7, "x": 13, "y": 5, "jogador": 2, "drops": [], "novos": []}]}
    visto = pvpve.filtrar(msg, estado, 1)                               # (10, 5) está no raio 6 de (5, 5)
    assert visto is not None and visto["area_alvos"] == [[10, 5]] and visto["mortes"] == []


def test_fim_parcial_nao_mostra_o_mvp_de_outro_grupo():
    base = {"situacao": "EM_ANDAMENTO", "mvp": None, "jogadores": []}
    pid, a, b = tx._cena_dupla()
    base = turno.resumo(pid)
    base["mvp"] = b
    assert pvpve.resumo(pid, base, para=a)["mvp"] is None
    assert pvpve.resumo(pid, base, para=b)["mvp"] == b


def test_passar_para_rival_vizinho_e_recusado_sem_revelar_o_estado_dele():
    pid, a, b = tx._cena_dupla()
    pos = tx._canto_livre_longe(pid, (tx._eu(pid, a)["x"], tx._eu(pid, a)["y"]))
    tx._por(pid, a, pos)
    vizinho = next(q for q in grade.vizinhos(pos) if q in tx._livres(pid))
    tx._por(pid, b, vizinho)
    rubi = tx._dar(a, tx.RUBI, 1, pid)
    with pytest.raises(RegraErro) as vivo:
        mochila.passar(pid, a, rubi, b)
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    with pytest.raises(RegraErro) as caido:
        mochila.passar(pid, a, rubi, b)
    assert str(vivo.value) == str(caido.value) == "Só dá para passar item para um aliado vizinho."
    assert consultar("SELECT jogador_id FROM item WHERE id = %s", (rubi,))[0]["jogador_id"] == a


def test_pegar_item_longe_ou_sumido_tem_a_mesma_resposta():
    pid, a, b = tx._cena_dupla()
    pa = (tx._eu(pid, a)["x"], tx._eu(pid, a)["y"])
    longe = tx._tile(pid, pa, 10)
    with transacao() as cur:
        chao_id = consultar_no(cur, pid, longe)
    with pytest.raises(RegraErro) as distante:
        mochila.pegar(pid, a, chao_id)
    _sql("DELETE FROM item WHERE id = %s", (chao_id,))
    with pytest.raises(RegraErro) as sumido:
        mochila.pegar(pid, a, chao_id)
    assert str(distante.value) == str(sumido.value)


def consultar_no(cur, pid: int, pos: tuple[int, int]) -> int:
    from motor import chao
    chao.soltar(cur, pid, tx.RUBI, 1, pos[0], pos[1])
    cur.execute("SELECT id FROM item WHERE partida_id = %s AND local = 'CHAO' AND x = %s AND y = %s ORDER BY id DESC",
                (pid, pos[0], pos[1]))
    return cur.fetchone()["id"]


def test_bau_aberto_longe_responde_chegue_ao_lado():
    pid, a, b = tx._cena_dupla()
    pa = (tx._eu(pid, a)["x"], tx._eu(pid, a)["y"])
    longe = tx._tile(pid, pa, 9)
    bau = _sql("INSERT INTO bau_mapa (partida_id, x, y, raridade, aberto) VALUES (%s, %s, %s, 'COMUM', true) RETURNING id",
               (pid, *longe))[0]["id"]
    with pytest.raises(RegraErro, match="RN23: chegue ao lado"):
        partidas.abrir_bau(pid, a, bau)


# ================================================================== semente secreta
def test_mapa_do_pvpve_e_baus_nao_saem_do_id_publico():
    dono = tx._novo_jogador()
    pid = pvpve.criar(dono, 1, GUERREIRO)
    semente = consultar("SELECT semente FROM partida WHERE id = %s", (pid,))[0]["semente"]
    assert semente is not None and semente != pid
    with transacao() as cur:
        livres = pvpve._chao_da_regiao(cur, 1)
        plano = pvpve.planejar(1, livres, pid, pvpve._elenco(cur, 1), pvpve._matilha(cur),
                               expedicao._tabela_raridade(cur))
    baus = {(r["x"], r["y"]) for r in consultar("SELECT x, y FROM bau_mapa WHERE partida_id = %s", (pid,))}
    assert baus != {p for _, p in plano.baus}                          # quem tem o código não acha os baús
    assert "semente" not in partidas.estado(pid) and "semente" not in pvpve.visao(partidas.estado(pid), dono)


def test_conteudo_do_bau_usa_a_semente_secreta():
    assert partidas._sorteio("bau", {"id": 5, "semente": 123}, 9).random() == random.Random("bau:123:9").random()
    assert partidas._sorteio("bau", {"id": 5, "semente": None}, 9).random() == random.Random("bau:5:9").random()


# ================================================================== masmorra: fim individual, loot e abates
class _WSFalso(tx._WSFalso):
    def __init__(self):
        super().__init__()
        self.fechado: int | None = None

    async def close(self, code: int = 1000) -> None:
        self.fechado = code


async def _conectar(pid: int, jogador: int) -> _WSFalso:
    ws = _WSFalso()
    await salas.reservar(pid).conectar(ws, jogador, {"tipo": "inicio", "eu": jogador})
    return ws


def test_masmorra_manda_fim_individual_para_quem_extrai():
    pid, (a, b) = te._expedicao(n=2)
    te._descer_ate(pid, 2)
    te._sem_inimigos_comuns(pid)
    te._por(pid, a, tuple(partidas.estado(pid)["extracoes"][0]))

    async def roteiro():
        ws_a, ws_b = await _conectar(pid, a), await _conectar(pid, b)
        await salas._salas[pid].tratar(ws_a, a, {"acao": "extrair"})
        fim = ws_a.do_tipo("fim")[-1]
        assert fim["situacao"] == "EXTRAIU" and fim["parcial"] and fim["individual"]
        assert fim["resultado"] == "EXTRAIU" and fim["jogador"] == a
        assert not ws_b.do_tipo("fim")
        salas.sair(pid, ws_a)
        salas.sair(pid, ws_b)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())


def test_masmorra_manda_fim_individual_para_quem_morre():
    pid, (a, b) = te._expedicao(n=2)
    te._sem_inimigos_comuns(pid)
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))

    async def roteiro():
        ws_a, ws_b = await _conectar(pid, a), await _conectar(pid, b)
        sala = salas._salas[pid]
        await sala.tratar(ws_a, a, {"acao": "pronto"})               # b cai (tem uma fase para levantar)
        await sala.tratar(ws_a, a, {"acao": "pronto"})               # ninguém levantou: morre
        fim = ws_b.do_tipo("fim")[-1]
        assert fim["situacao"] == "MORREU" and fim["parcial"] and fim["individual"]
        assert not ws_a.do_tipo("fim")
        salas.sair(pid, ws_a)
        salas.sair(pid, ws_b)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())


def test_masmorra_conta_itens_garantidos_e_perdidos():
    pid, (a, b) = te._expedicao(n=2)
    te._descer_ate(pid, 2)
    te._sem_inimigos_comuns(pid)
    te._dar_loot(pid, a)
    te._dar_loot(pid, a, 35)
    te._dar_loot(pid, b)
    te._por(pid, a, tuple(partidas.estado(pid)["extracoes"][0]))
    assert expedicao.extrair(pid, a)["itens_garantidos"] == 2
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    te._fase(pid)
    linhas = {r["jogador_id"]: r for r in consultar(
        "SELECT jogador_id, itens_garantidos, itens_perdidos FROM participacao WHERE partida_id = %s", (pid,))}
    assert linhas[a]["itens_garantidos"] == 2 and linhas[b]["itens_perdidos"] == 1
    resumo = {j["id"]: j for j in turno.resumo(pid)["jogadores"]}
    assert resumo[a]["itens_garantidos"] == 2 and resumo[b]["itens_perdidos"] == 1


def test_perfil_conta_abates_de_andares_apagados():
    pid, (a,) = te._expedicao()
    inimigo = consultar("SELECT id FROM inimigo WHERE partida_id = %s AND estado_chefe IS NULL LIMIT 1", (pid,))[0]["id"]
    _sql("UPDATE inimigo SET ultimo_atacante = %s, vida_atual = 0 WHERE id = %s", (a, inimigo))
    assert consultar("""SELECT 1 FROM progresso_evento WHERE partida_id = %s AND motivo = 'ABATE'
                        AND inimigo_id = %s""", (pid, inimigo))
    _sql("DELETE FROM inimigo WHERE id = %s", (inimigo,))               # o andar de cima é apagado ao descer
    p = perfil.perfil(jogador_id=a)
    assert p["estatisticas"]["abates"] == 1
    assert next(h for h in p["historico"] if h["partida_id"] == pid)["abates"] == 1


# ================================================================== PvPvE: XP de PvP, MVP e virada
def test_resumo_soma_o_xp_de_pvp_e_o_mvp_conta_abates_de_jogador():
    pid, a, b = tx._cena_dupla()
    _sql("""INSERT INTO progresso_evento (jogador_id, partida_id, motivo, xp, detalhe)
            VALUES (%s, %s, 'PVP', 25, %s)""", (a, pid, f"vitima:{b}"))
    _sql("INSERT INTO abate_jogador (partida_id, vitima_id, autor_id, rodada) VALUES (%s, %s, %s, 1)", (pid, b, a))
    base = turno.resumo(pid)
    assert next(j for j in base["jogadores"] if j["id"] == a)["xp"] == 25
    assert pvpve.resumo(pid, base)["mvp"] == a


def test_pvpve_ultimo_pronto_que_extrai_vira_a_rodada_na_hora():
    pid, a = tx._sessao()
    a2, b = tx._novo_jogador(), tx._novo_jogador()
    partidas.entrar(a2, pid, CLERIGO, 1)
    partidas.entrar(b, pid, GUERREIRO, "novo")
    tx._sem_inimigos_comuns(pid)
    aberta = next(e for e in partidas.estado(pid)["extracoes"] if e["aberta"])
    tx._por(pid, a, (aberta["x"], aberta["y"]))

    async def roteiro():
        ws = {j: await _conectar(pid, j) for j in (a, a2, b)}
        sala = salas._salas[pid]
        await sala.tratar(ws[a2], a2, {"acao": "pronto"})
        await sala.tratar(ws[b], b, {"acao": "pronto"})
        assert not ws[b].do_tipo("fase_inimigos")
        await sala.tratar(ws[a], a, {"acao": "extrair"})
        assert ws[b].do_tipo("fase_inimigos")                           # não espera o timer
        for w in ws.values():
            salas.sair(pid, w)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())
    assert tx._p(pid)["rodada"] == 2


def test_pvpve_sozinho_na_sessao_nao_fecha_a_entrada_com_pronto():
    pid, a = tx._sessao()
    turno.definir_segundos(pid, 30)
    rel = turno.garantir_prazo(pid)
    assert rel["restante"] >= pvpve.ESPERA_ENTRADA_S - 2                # a 1ª rodada espera os outros grupos

    async def roteiro():
        ws = await _conectar(pid, a)
        for _ in range(3):
            await salas._salas[pid].tratar(ws, a, {"acao": "pronto"})
        assert tx._p(pid)["rodada"] == 1
        b = tx._novo_jogador()
        partidas.entrar(b, pid, GUERREIRO, "novo")                      # chegou outro grupo: pode começar
        ws_b = await _conectar(pid, b)
        await salas._salas[pid].tratar(ws_b, b, {"acao": "pronto"})
        assert tx._p(pid)["rodada"] == 2
        salas.sair(pid, ws)
        salas.sair(pid, ws_b)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())


def test_dragao_parado_sobre_o_saco_empurra_o_loot_para_fora_do_corpo():
    pid, a, b = tx._cena_dupla()
    dragao = consultar("SELECT x, y FROM inimigo WHERE partida_id = %s AND tipo_inimigo_id = %s",
                       (pid, pvpve.DRAGAO))[0]
    sob = (dragao["x"] + 1, dragao["y"] + 1)
    with transacao() as cur:
        from motor import chao
        chao.soltar(cur, pid, tx.RUBI, 1, *sob)
        pvpve.tirar_loot_do_corpo(cur, pid)
        livres = pvpve.transitaveis(cur, tx._p(pid))
    rubi = consultar("SELECT x, y FROM item WHERE partida_id = %s AND local = 'CHAO' AND carta_id = %s",
                     (pid, tx.RUBI))[0]
    pos = (rubi["x"], rubi["y"])
    assert pos in livres and grade.distancia(pos, sob) <= 3


# ================================================================== turno sem limite
def test_sem_limite_tem_teto_para_o_ocioso_nao_travar_a_partida():
    a, b = tx._novo_jogador(), tx._novo_jogador()
    pid = partidas.criar(a, 1, GUERREIRO)
    partidas.entrar(b, pid, CLERIGO)
    turno.definir_segundos(pid, 0)
    rel = turno.garantir_prazo(pid)
    assert rel["restante"] is not None and turno.TETO_SEM_LIMITE_S - 2 <= rel["restante"] <= turno.TETO_SEM_LIMITE_S
    assert rel["segundos"] == turno.TETO_SEM_LIMITE_S


# ================================================================== conexões
def test_nova_conexao_do_mesmo_jogador_fecha_a_antiga():
    pid, a, b = tx._cena_dupla()

    async def roteiro():
        velho = await _conectar(pid, a)
        n = len(velho.recebidas)
        novo = await _conectar(pid, a)
        sala = salas._salas[pid]
        assert list(sala.conexoes.values()).count(a) == 1 and novo in sala.conexoes and velho not in sala.conexoes
        assert velho.fechado == salas.CODIGO_OUTRA_JANELA
        assert [m["tipo"] for m in velho.recebidas[n:]] == ["erro"]       # avisada; nada de estado depois
        salas.sair(pid, velho)
        salas.sair(pid, novo)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())


def test_estado_consulta_a_mochila_uma_vez_por_jogador(monkeypatch):
    pid, a, b = tx._cena_dupla()
    chamadas = []
    original = mochila.pessoal
    monkeypatch.setattr(mochila, "pessoal", lambda j: chamadas.append(j) or original(j))
    monkeypatch.setattr(salas, "MAX_CONEXOES_POR_JOGADOR", 3)

    async def roteiro():
        ws = [await _conectar(pid, a) for _ in range(3)]
        chamadas.clear()
        await salas._salas[pid].enviar_estado()
        assert chamadas == [a]
        for w in ws:
            salas.sair(pid, w)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())


def test_sala_vazia_e_descartada_mesmo_com_a_trava_ocupada():
    pid, a, b = tx._cena_dupla()

    async def roteiro():
        ws_a, ws_b = await _conectar(pid, a), await _conectar(pid, b)
        sala = salas._salas[pid]
        sala._armar({"restante": 60})
        salas.sair(pid, ws_a)
        await asyncio.sleep(0)                                          # depois_de_sair pega a trava
        salas.sair(pid, ws_b)
        await asyncio.sleep(1)
        assert pid not in salas._salas and sala.timer is None
    asyncio.run(roteiro())


def test_websocket_anonimo_alem_do_limite_e_recusado_na_hora(monkeypatch):
    monkeypatch.setattr(main, "MAX_WS_PENDENTES", 0)
    cliente = TestClient(main.app)
    with pytest.raises(Exception):  # noqa: B017 (o TestClient fecha com tipos diferentes por versão)
        with cliente.websocket_connect("/ws/1") as ws:
            ws.receive_json()
    assert main.ESPERA_TOKEN_WS_S <= 2


# ================================================================== mensagens do banco
def test_erro_de_banco_sem_regra_nao_vaza_o_esquema():
    a, b = tx._novo_jogador(), tx._novo_jogador()
    pid = partidas.criar(a, 1, GUERREIRO)
    with pytest.raises(RegraErro) as dup:
        partidas.entrar(a, pid, CLERIGO)                                # já está nela
    assert str(dup.value) == "Você já está nesta partida." and dup.value.restricao == "pk_participacao"
    with pytest.raises(RegraErro) as fk:
        with transacao() as cur:
            cur.execute("INSERT INTO partida (regiao_id, criada_por) VALUES (99, %s)", (a,))
    assert "fk_" not in str(fk.value) and "violates" not in str(fk.value)
    with pytest.raises(RegraErro) as rn17:
        partidas.entrar(b, pid, GUERREIRO)                              # classe ocupada (índice único)
    assert str(rn17.value).startswith("RN17") and "uq_" not in str(rn17.value)
    r = TestClient(main.app).post(f"/api/partidas/{pid}/entrar", json={"classe_id": CLERIGO},
                                  headers={"Authorization": f"Bearer {contas._abrir_sessao({'id': a, 'apelido': 'x'})['token']}"})
    assert r.status_code == 400 and "pk_" not in r.text and "duplicate" not in r.text


def test_apelido_que_so_muda_maiusculas_e_recusado():
    sufixo = uuid.uuid4().hex[:6]
    contas.cadastrar(f"teste_c{sufixo}", f"teste_c{sufixo}@teste.dev", "segredo123")
    with pytest.raises(RegraErro, match="apelido já está em uso"):
        contas.cadastrar(f"TESTE_C{sufixo}", f"outro{sufixo}@teste.dev", "segredo123")


# ================================================================== inventário da v1
def test_inventario_da_v1_vai_para_o_bau_na_primeira_mochila():
    sufixo = uuid.uuid4().hex[:8]
    with transacao() as cur:
        cur.execute("INSERT INTO usuario (email, senha_hash, tipo) VALUES (%s, %s, 'JOGADOR') RETURNING id",
                    (f"teste_cv1{sufixo}@teste.dev", _HASH))
        j = cur.fetchone()["id"]
        cur.execute("INSERT INTO jogador (usuario_id, apelido) VALUES (%s, %s)", (j, f"teste_cv1{sufixo}"))
        cur.execute("""INSERT INTO inventario (jogador_id, carta_id, quantidade)
                       VALUES (%s, 1, 1), (%s, 3, 3), (%s, 19, 2), (%s, 4, 0)""", (j, j, j, j))
        assert mochila.garantir_kit(cur, j)
        cur.execute("""SELECT carta_id, sum(quantidade)::int AS n FROM item WHERE jogador_id = %s
                       GROUP BY carta_id""", (j,))
        total = {r["carta_id"]: r["n"] for r in cur.fetchall()}
    kit = {c: q for c, q in mochila.KIT_MOCHILA + mochila.KIT_BAU}
    assert total[1] == 1 and total[3] == 3 + kit.get(3, 0) and total[19] == 2 and 4 not in total
    assert all(total.get(c, 0) >= q for c, q in kit.items())           # o kit novo vem junto
    with transacao() as cur:
        assert not mochila.garantir_kit(cur, j)                         # uma vez só


def test_inventario_grande_da_v1_cabe_no_bau():
    sufixo = uuid.uuid4().hex[:8]
    with transacao() as cur:
        cur.execute("INSERT INTO usuario (email, senha_hash, tipo) VALUES (%s, %s, 'JOGADOR') RETURNING id",
                    (f"teste_cv2{sufixo}@teste.dev", _HASH))
        j = cur.fetchone()["id"]
        cur.execute("INSERT INTO jogador (usuario_id, apelido) VALUES (%s, %s)", (j, f"teste_cv2{sufixo}"))
        cur.execute("""INSERT INTO inventario (jogador_id, carta_id, quantidade)
                       SELECT %s, c, 10 FROM generate_series(1, 22) c""", (j,))
        mochila.garantir_kit(cur, j)
        cur.execute("SELECT sum(quantidade)::int AS n FROM item WHERE jogador_id = %s AND carta_id <= 22", (j,))
        n = cur.fetchone()["n"]
    kit = sum(q for c, q in mochila.KIT_MOCHILA + mochila.KIT_BAU if c <= 22)
    assert n == 220 + kit


# ================================================================== migração
def test_migracao_idempotente_interrompida_e_reaplicada():
    nomes = {os.path.relpath(a, migrar.PROJETO).replace(os.sep, "/") for a in migrar.scripts()}
    do_jogo = sorted(n for n in nomes if "/servidor/" in n and not n.endswith("10_jogo.sql"))
    assert do_jogo and migrar.reaplicaveis(do_jogo) == set(do_jogo)
    assert "jogo/servidor/sql/18_correcoes.sql" in do_jogo
    for nao in ("sql/02_carga.sql", "jogo/servidor/sql/10_jogo.sql"):     # CREATE TABLE puro: não repete
        with pytest.raises(SystemExit, match="interrompido"):
            migrar.reaplicaveis([nao])
