"""Pacote S1 (v3): desistir, desconexão, abandono, bloqueio (RN50), volta obrigatória e passar
com quantidade — nos 3 modos onde faz sentido. Contra o banco de desenvolvimento (PGDATABASE).

As regras são do banco (19_sessao.sql); o motor (motor/sessao.py) e a sala (motor/salas.py) são
exercitados direto e com WebSockets falsos num event loop próprio; as rotas pelo TestClient.
"""
from __future__ import annotations

import asyncio
import uuid

import bcrypt
import pytest
from fastapi.testclient import TestClient

import main
from motor import contas, expedicao, grade, mochila, partidas, pvpve, salas, sessao, turno
from motor.banco import RegraErro, transacao

PREFIXO = "teste_s1"
_HASH = bcrypt.hashpw(b"sem-login", bcrypt.gensalt(4)).decode("ascii")   # conta só para o motor (barata)
GUERREIRO, GUARDIAO, CLERIGO = 1, 2, 3
FLECHA, RUBI = 24, 45


# ------------------------------------------------------------------ apoio
def _novo_jogador() -> int:
    """Conta veterana (as regiões exigem nível): só o motor usa."""
    sufixo = uuid.uuid4().hex[:8]
    jogador = contas._inserir_conta(f"{PREFIXO}{sufixo}", f"{PREFIXO}{sufixo}@teste.dev", _HASH)
    _sql("""INSERT INTO progresso (jogador_id, xp) VALUES (%s, 1000000)
            ON CONFLICT (jogador_id) DO UPDATE SET xp = EXCLUDED.xp""", (jogador,))
    return jogador


def _sql(comando: str, parametros=()) -> list[dict]:
    with transacao() as cur:
        cur.execute(comando, parametros)
        return [dict(r) for r in cur.fetchall()] if cur.description else []


@pytest.fixture(autouse=True)
def _limpar():
    yield
    filtro = "(SELECT usuario_id FROM jogador WHERE apelido LIKE %s)"
    _sql(f"DELETE FROM partida WHERE criada_por IN {filtro}", (PREFIXO + "%",))
    _sql(f"DELETE FROM usuario WHERE id IN {filtro}", (PREFIXO + "%",))


def _p(pid: int) -> dict:
    return _sql("SELECT * FROM partida WHERE id = %s", (pid,))[0]


def _eu(pid: int, jogador: int) -> dict:
    return _sql("SELECT * FROM participacao WHERE partida_id = %s AND jogador_id = %s", (pid, jogador))[0]


def _partida(modo: str, n: int = 2) -> tuple[int, list[int]]:
    """Partida do modo com n jogadores (classes diferentes). No PvPvE todos no grupo 1."""
    jogadores = [_novo_jogador() for _ in range(n)]
    classes = (GUERREIRO, CLERIGO, GUARDIAO, 4)
    if modo == "MASMORRA":
        pid = expedicao.criar(jogadores[0], 1, classes[0], semente=2026)
    elif modo == "PVPVE":
        pid = pvpve.criar(jogadores[0], 1, classes[0], semente=2026)
    else:
        pid = partidas.criar(jogadores[0], 1, classes[0])
    for j, classe in zip(jogadores[1:], classes[1:]):
        partidas.entrar(j, pid, classe, 1 if modo == "PVPVE" else None)
    # sem inimigos comuns por perto; no clássico sobra um guarda (sem nenhum, a RN14 dá vitória)
    _sql("""UPDATE inimigo SET vida_atual = 0 WHERE partida_id = %s AND estado_chefe IS NULL
            AND (%s <> 'CLASSICO' OR id <> (SELECT min(id) FROM inimigo WHERE partida_id = %s))""", (pid, modo, pid))
    for j in jogadores:                    # todos abriram o WebSocket (quem entra começa fora da sala)
        sessao.marcar_conectado(pid, j)
    return pid, jogadores


def _caiu(pid: int, jogador: int, ha_s: int = sessao.TOLERANCIA_QUEDA_S + 40) -> None:
    """A conexão do jogador caiu há `ha_s` segundos (passou da tolerância do 19_sessao.sql)."""
    _sql("""UPDATE participacao SET desconectado_desde = now() - make_interval(secs => %s)
            WHERE partida_id = %s AND jogador_id = %s""", (ha_s, pid, jogador))


def _livres(pid: int) -> set[tuple[int, int]]:
    with transacao() as cur:
        p = dict(_p(pid))
        livres = partidas._transitaveis_da_partida(cur, p)
        cur.execute("SELECT x, y FROM participacao WHERE partida_id = %s UNION SELECT x, y FROM inimigo "
                    "WHERE partida_id = %s UNION SELECT x, y FROM bau_mapa WHERE partida_id = %s", (pid, pid, pid))
        ocupados = {(r["x"], r["y"]) for r in cur.fetchall()}
    return livres - ocupados


def _lado_a_lado(pid: int, a: int, b: int) -> tuple[int, int]:
    """Põe B colado em A (num tile livre do mapa da partida). Devolve a posição de A."""
    livres = _livres(pid)
    for q in sorted(livres, key=lambda q: (q[1], q[0])):
        vizinho = next((v for v in grade.vizinhos(q) if v in livres), None)
        if vizinho and not (pvpve.e_pvpve(_p(pid)) and (pvpve.no_covil(q) or pvpve.no_covil(vizinho))):
            _por(pid, a, q)
            _por(pid, b, vizinho)
            return q
    raise AssertionError("sem dois tiles livres lado a lado")


def _por(pid: int, jogador: int, pos: tuple[int, int]) -> None:
    _sql("UPDATE participacao SET x = %s, y = %s WHERE partida_id = %s AND jogador_id = %s",
         (pos[0], pos[1], pid, jogador))


def _dar(jogador: int, carta: int, qtd: int = 1, pid: int | None = None) -> int:
    with transacao() as cur:
        mochila.garantir_kit(cur, jogador)
        tocados, resto = mochila.guardar(cur, jogador, carta, qtd, pid)
    assert resto == 0
    return tocados[0]


def _itens(jogador: int, carta: int | None = None) -> list[dict]:
    return _sql("""SELECT id, carta_id, local, quantidade, partida_id FROM item WHERE jogador_id = %s
                   AND (%s IS NULL OR carta_id = %s) ORDER BY id""", (jogador, carta, carta))


def _chao(pid: int) -> list[dict]:
    return _sql("SELECT id, carta_id, x, y, quantidade FROM item WHERE partida_id = %s AND local = 'CHAO' ORDER BY id",
                (pid,))


def _abandonos(jogador: int) -> int:
    return _sql("SELECT count(*) AS n FROM abandono WHERE jogador_id = %s", (jogador,))[0]["n"]


def _encerrar(pid: int, situacao: str) -> None:
    """O que a vitória/derrota/abandono da partida faz no banco (RN14, fim de fase, vigia do abandono)."""
    _sql("UPDATE partida SET situacao = %s, termino = greatest(now(), inicio) WHERE id = %s", (situacao, pid))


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


def _jogador_no_estado(ws: _WSFalso, jogador: int) -> dict:
    return next(j for j in ws.do_tipo("estado")[-1]["estado"]["jogadores"] if j["id"] == jogador)


# ================================================================== desistir
@pytest.mark.parametrize("modo", ["CLASSICO", "MASMORRA", "PVPVE"])
def test_desistir_solta_o_saco_sai_do_mapa_e_a_partida_segue(modo):
    pid, (a, b) = _partida(modo)
    lugar = _lado_a_lado(pid, a, b)
    rubi = _dar(a, RUBI, 1, pid)                              # loot em risco
    trouxe = {i["id"] for i in _itens(a) if i["partida_id"] is None}
    r = sessao.desistir(pid, a)
    assert r["situacao"] == "EM_ANDAMENTO" and r["itens_no_saco"] == 1 and (r["x"], r["y"]) == lugar
    eu = _eu(pid, a)
    assert eu["resultado"] == "DESISTIU" and (eu["x"], eu["y"]) != lugar and eu["pronto"] and eu["acoes"] == 0
    assert eu["itens_perdidos"] == 1
    # o saco fica no tile para o grupo; o que ele trouxe continua com ele
    # (o spawn do clássico pode ter soltado loot no mesmo tile: confere o rubi pelo id)
    assert (rubi, *lugar) in [(i["id"], i["x"], i["y"]) for i in _chao(pid)]
    assert {i["id"] for i in _itens(a)} == trouxe
    assert _p(pid)["situacao"] == "EM_ANDAMENTO" and partidas.partida_atual(a) is None
    assert _abandonos(a) == 0                                 # desistir não tem penalidade
    # o aliado pisa no tile e leva o saco
    _por(pid, b, lugar)
    mochila.pegar(pid, b, rubi)
    assert any(i["carta_id"] == RUBI and i["partida_id"] == pid for i in _itens(b))


def test_quem_desistiu_nao_age_mais_e_nao_desiste_de_novo():
    pid, (a, b) = _partida("CLASSICO")
    _lado_a_lado(pid, a, b)
    espada = _sql("SELECT id FROM item WHERE jogador_id = %s AND carta_id = 3", (a,))[0]["id"]
    sessao.desistir(pid, a)
    with pytest.raises(RegraErro, match="RN25"):
        partidas.lancar(pid, a, espada, *[_eu(pid, b)[k] for k in ("x", "y")])
    with pytest.raises(RegraErro, match="RN25"):
        mochila.descartar_na_partida(pid, a, espada)
    with pytest.raises(RegraErro, match="já saiu"):
        sessao.desistir(pid, a)
    with pytest.raises(RegraErro, match="não está nesta partida"):
        sessao.desistir(pid, _novo_jogador())


@pytest.mark.parametrize("modo", ["CLASSICO", "MASMORRA"])
def test_desistir_sendo_o_ultimo_encerra_em_derrota_sem_credito(modo):
    pid, (a,) = _partida(modo, 1)
    _dar(a, RUBI, 1, pid)
    r = sessao.desistir(pid, a)
    assert r["situacao"] == "DERROTA" and _p(pid)["situacao"] == "DERROTA"
    assert _chao(pid) == [] and not any(i["partida_id"] for i in _itens(a))       # nada fica em risco
    assert _sql("SELECT count(*) AS n FROM progresso_evento WHERE partida_id = %s", (pid,))[0]["n"] == 0
    assert _abandonos(a) == 0
    assert turno.resumo(pid)["jogadores"][0]["resultado"] == "DESISTIU"


@pytest.mark.parametrize("modo", ["CLASSICO", "MASMORRA"])
def test_desistir_deixando_so_caidos_encerra_a_partida(modo):
    pid, (a, b) = _partida(modo)
    _lado_a_lado(pid, a, b)
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    assert sessao.desistir(pid, a)["situacao"] == "DERROTA"
    assert _eu(pid, b)["resultado"] == ("MORREU" if modo == "MASMORRA" else "EM_JOGO")


def test_desistir_no_pvpve_com_alguem_extraido_e_vitoria():
    pid, (a, b) = _partida("PVPVE")
    aberta = next(e for e in partidas.estado(pid)["extracoes"] if e["aberta"])
    _por(pid, a, (aberta["x"], aberta["y"]))
    pvpve.extrair(pid, a)
    assert sessao.desistir(pid, b)["situacao"] == "VITORIA"
    assert {j["id"]: j["resultado"] for j in turno.resumo(pid)["jogadores"]} == {a: "EXTRAIU", b: "DESISTIU"}


def test_classico_segue_para_os_outros_e_derrota_ignora_quem_desistiu():
    """No clássico quem desistiu (de pé, fora do mapa) não segura a derrota de quem ficou."""
    pid, (a, b) = _partida("CLASSICO")
    _lado_a_lado(pid, a, b)
    sessao.desistir(pid, a)
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    _sql("UPDATE participacao SET pronto = true WHERE partida_id = %s", (pid,))
    assert partidas.fase_inimigos(pid)["situacao"] == "DERROTA"


# ================================================================== desconexão e abandono
def test_sala_marca_a_desconexao_e_limpa_ao_voltar():
    pid, (a, b) = _partida("CLASSICO")

    async def roteiro():
        ws_a, ws_b = await _conectar(pid, a), await _conectar(pid, b)
        assert _jogador_no_estado(ws_a, b)["desconectado_desde"] is None
        salas.sair(pid, ws_b, b)                     # B fecha a aba
        await asyncio.sleep(0.3)
        desde = _eu(pid, b)["desconectado_desde"]
        assert desde is not None
        visto = _jogador_no_estado(ws_a, b)
        assert visto["desconectado_desde"].endswith("Z") and not visto["conectado"] and visto["resultado"] == "EM_JOGO"
        ws_b2 = await _conectar(pid, b)              # voltou: a marca some para todos
        assert _eu(pid, b)["desconectado_desde"] is None
        assert _jogador_no_estado(ws_a, b)["desconectado_desde"] is None
        salas.sair(pid, ws_a, a)
        salas.sair(pid, ws_b2, b)
        await asyncio.sleep(0.3)
    asyncio.run(roteiro())
    assert _eu(pid, a)["desconectado_desde"] is not None


def test_outra_janela_do_mesmo_jogador_nao_marca_desconexao():
    pid, (a, _) = _partida("CLASSICO")

    async def roteiro():
        ws1 = await _conectar(pid, a)
        ws2 = await _conectar(pid, a)                # a nova derruba a antiga, mas ele segue na sala
        salas.sair(pid, ws1, a)
        await asyncio.sleep(0.3)
        assert _eu(pid, a)["desconectado_desde"] is None
        salas.sair(pid, ws2, a)
        await asyncio.sleep(0.3)
    asyncio.run(roteiro())


def test_quem_ja_saiu_nao_e_marcado_desconectado():
    pid, (a, b) = _partida("CLASSICO")
    sessao.desistir(pid, a)
    sessao.marcar_desconectado(pid, a)
    assert _eu(pid, a)["desconectado_desde"] is None


@pytest.mark.parametrize("modo", ["CLASSICO", "PVPVE"])
def test_vitoria_com_desconectado_vira_abandono_e_o_loot_dele_se_perde(modo):
    pid, (a, b) = _partida(modo)
    _dar(a, RUBI, 1, pid)
    _dar(b, RUBI, 1, pid)
    trouxe_b = {i["id"] for i in _itens(b) if i["partida_id"] is None}
    _caiu(pid, b)
    if modo == "PVPVE":                              # A extrai; B segue no mapa até a sessão acabar
        aberta = next(e for e in partidas.estado(pid)["extracoes"] if e["aberta"])
        _por(pid, a, (aberta["x"], aberta["y"]))
        pvpve.extrair(pid, a)
    _encerrar(pid, "VITORIA")
    assert _eu(pid, b)["resultado"] == "ABANDONOU" and _abandonos(b) == 1 and _abandonos(a) == 0
    assert {i["id"] for i in _itens(b)} == trouxe_b                         # o loot em risco foi apagado
    assert any(i["carta_id"] == RUBI and i["partida_id"] is None for i in _itens(a))   # o de A, garantido
    resumo = {j["id"]: j for j in turno.resumo(pid)["jogadores"]}
    assert resumo[b]["resultado"] == "ABANDONOU" and resumo[b]["itens_perdidos"] == 1
    creditos = _sql("SELECT jogador_id, motivo FROM progresso_evento WHERE partida_id = %s", (pid,))
    assert not [c for c in creditos if c["jogador_id"] == b]                 # abandono não paga nada


def test_masmorra_abandonada_marca_abandono_de_todos_os_desconectados():
    pid, (a, b) = _partida("MASMORRA")
    for j in (a, b):
        _dar(j, RUBI, 1, pid)
        _caiu(pid, j)
    _sql("UPDATE partida SET ultima_atividade = now() - interval '1 hour' WHERE id = %s", (pid,))
    assert pid in turno.abandonar_inativas([])
    assert {_eu(pid, j)["resultado"] for j in (a, b)} == {"ABANDONOU"} and _abandonos(a) == _abandonos(b) == 1
    assert not [i for j in (a, b) for i in _itens(j, RUBI) if i["partida_id"] == pid]


def test_quem_esta_na_sala_quando_a_partida_acaba_nao_abandona():
    pid, (a, b) = _partida("CLASSICO")
    sessao.marcar_desconectado(pid, b)
    sessao.marcar_conectado(pid, b)
    _encerrar(pid, "DERROTA")
    assert _eu(pid, b)["resultado"] == "EM_JOGO" and _abandonos(b) == 0


@pytest.mark.parametrize("modo", ["MASMORRA", "PVPVE"])
def test_caido_desconectado_que_morre_abandona_sem_saco(modo):
    """Resolvido fora da sala (morreu desconectado) também é abandono: o loot some, não vira saco."""
    pid, (a, b) = _partida(modo)
    _lado_a_lado(pid, a, b)
    _dar(b, RUBI, 1, pid)
    _caiu(pid, b)
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    _sql("UPDATE participacao SET vida = 100 WHERE partida_id = %s AND jogador_id = %s", (pid, a))
    for _ in range(2):                               # caído uma fase sem ninguém levantar → morre
        if _eu(pid, b)["resultado"] != "EM_JOGO":
            break
        _sql("UPDATE participacao SET pronto = true WHERE partida_id = %s", (pid,))
        partidas.fase_inimigos(pid)
    assert _eu(pid, b)["resultado"] == "ABANDONOU" and _abandonos(b) == 1
    assert not [i for i in _chao(pid) if i["carta_id"] == RUBI]


# ================================================================== bloqueio (RN50)
def _abandonar_uma(jogador: int) -> int:
    pid = partidas.criar(jogador, 1, GUERREIRO)
    _caiu(pid, jogador)
    _encerrar(pid, "ABANDONADA")
    return pid


def test_tres_abandonos_em_24h_bloqueiam_por_10_min_e_depois_libera():
    eu, outro = _novo_jogador(), _novo_jogador()
    for _ in range(2):
        _abandonar_uma(eu)
    s = sessao.situacao(eu)
    assert (s["partida_atual"], s["bloqueado_ate"], s["abandonos_24h"]) == (None, None, 2) and s["agora"].endswith("Z")
    _abandonar_uma(eu)
    s = sessao.situacao(eu)
    assert s["abandonos_24h"] == 3 and s["bloqueado_ate"].endswith("Z")
    ate = _sql("SELECT fn_bloqueado_ate(%s) - now() AS resta", (eu,))[0]["resta"].total_seconds()
    assert 9 * 60 < ate <= 10 * 60
    with pytest.raises(RegraErro, match=r"RN50: .*espere (9 min|10 min)"):
        partidas.criar(eu, 1, GUERREIRO)
    with pytest.raises(RegraErro, match="RN50"):
        sessao.conferir_bloqueio(eu)
    pid = partidas.criar(outro, 1, GUERREIRO)
    with pytest.raises(RegraErro, match="RN50"):
        partidas.entrar(eu, pid, CLERIGO)
    with pytest.raises(RegraErro, match="RN50"):
        expedicao.criar(eu, 1, GUERREIRO, semente=7)
    # passados os 10 minutos, o bloqueio acaba (os abandonos seguem contando na janela de 24 h)
    _sql("UPDATE abandono SET em = em - interval '11 minutes' WHERE jogador_id = %s", (eu,))
    assert sessao.situacao(eu)["bloqueado_ate"] is None
    partidas.entrar(eu, pid, CLERIGO)


def test_abandono_antigo_fora_da_janela_nao_conta():
    eu = _novo_jogador()
    primeira = _abandonar_uma(eu)
    _sql("UPDATE abandono SET em = now() - interval '25 hours' WHERE partida_id = %s", (primeira,))
    _abandonar_uma(eu)
    _abandonar_uma(eu)
    assert sessao.situacao(eu)["bloqueado_ate"] is None and sessao.situacao(eu)["abandonos_24h"] == 2
    sessao.conferir_bloqueio(eu)


def test_tempo_do_bloqueio_em_texto():
    textos = _sql("SELECT fn_tempo_texto(581) AS a, fn_tempo_texto(600) AS b, fn_tempo_texto(41) AS c, "
                  "fn_tempo_texto(0) AS d")[0]
    assert textos == {"a": "9 min 41 s", "b": "10 min", "c": "41 s", "d": "1 s"}


# ================================================================== passar com quantidade
@pytest.mark.parametrize("modo", ["CLASSICO", "MASMORRA"])
def test_passar_divide_a_pilha(modo):
    pid, (a, b) = _partida(modo)
    _lado_a_lado(pid, a, b)
    _dar(b, RUBI)                                    # o kit dele nasce antes do teste
    flechas = next(i for i in _itens(a, FLECHA) if i["local"] == "MOCHILA")
    assert flechas["quantidade"] == 10
    r = mochila.passar(pid, a, flechas["id"], b, 4)
    assert r["quantidade"] == 4 and _eu(pid, a)["acoes"] == 1
    assert [i["quantidade"] for i in _itens(a, FLECHA)] == [6]
    assert [i["quantidade"] for i in _itens(b, FLECHA) if i["partida_id"] == pid] == [4]   # chega em risco
    mochila.passar(pid, a, flechas["id"], b)         # sem quantidade: o resto da pilha
    assert _itens(a, FLECHA) == [] and _eu(pid, a)["acoes"] == 0


def test_passar_quantidade_invalida_ou_que_nao_cabe_e_recusada():
    pid, (a, b) = _partida("CLASSICO")
    _lado_a_lado(pid, a, b)
    flechas = next(i for i in _itens(a, FLECHA) if i["local"] == "MOCHILA")
    for errada in (0, 11):
        with pytest.raises(RegraErro, match="Escolha de 1 a 10"):
            mochila.passar(pid, a, flechas["id"], b, errada)
    _sql("DELETE FROM item WHERE jogador_id = %s", (b,))
    while True:                                      # mochila do B lotada de rubis
        with transacao() as cur:
            if mochila.guardar(cur, b, RUBI, 1, None)[1]:
                break
    with pytest.raises(RegraErro, match="Não cabe na mochila de .*passe menos"):
        mochila.passar(pid, a, flechas["id"], b, 2)
    assert [i["quantidade"] for i in _itens(a, FLECHA)] == [10] and _eu(pid, a)["acoes"] == 2   # nada mudou


def test_passar_com_quantidade_pelo_websocket():
    pid, (a, b) = _partida("CLASSICO")
    _lado_a_lado(pid, a, b)
    flechas = next(i for i in _itens(a, FLECHA) if i["local"] == "MOCHILA")

    async def roteiro():
        ws = await _conectar(pid, a)
        sala = salas._salas[pid]
        await sala.tratar(ws, a, {"acao": "passar", "item": flechas["id"], "para": b, "quantidade": 3})
        assert not ws.do_tipo("erro")
        await sala.tratar(ws, a, {"acao": "passar", "item": flechas["id"], "para": b, "quantidade": "x"})
        assert ws.do_tipo("erro")[-1]["mensagem"] == "Mensagem inválida."
        salas.sair(pid, ws, a)
        await asyncio.sleep(0.3)
    asyncio.run(roteiro())
    assert [i["quantidade"] for i in _itens(a, FLECHA)] == [7]


# ================================================================== sala e rotas
def test_sala_desistir_avisa_o_grupo_e_o_ultimo_encerra_para_todos():
    pid, (a, b) = _partida("CLASSICO")
    _lado_a_lado(pid, a, b)
    _dar(a, RUBI, 1, pid)

    async def roteiro():
        ws_a, ws_b = await _conectar(pid, a), await _conectar(pid, b)
        sala = salas._salas[pid]
        await sala.tratar(ws_a, a, {"acao": "desistir"})
        aviso = ws_b.do_tipo("desistiu")[-1]
        assert aviso["jogador"] == a and aviso["itens_no_saco"] == 1 and aviso["situacao"] == "EM_ANDAMENTO"
        fim_a = ws_a.do_tipo("fim")[-1]
        assert fim_a["individual"] and fim_a["resultado"] == "DESISTIU" and not ws_b.do_tipo("fim")
        assert _jogador_no_estado(ws_b, a)["resultado"] == "DESISTIU"
        assert RUBI in [c["carta_id"] for c in ws_b.do_tipo("estado")[-1]["estado"]["chao"]]   # o saco
        ws_a2 = await _conectar(pid, a)              # voltou (outra janela) depois de desistir: o fim dele de novo
        assert ws_a2.do_tipo("fim")[-1]["resultado"] == "DESISTIU"
        await sala.tratar(ws_b, b, {"acao": "desistir"})
        assert ws_b.do_tipo("fim")[-1]["situacao"] == "DERROTA" and ws_a2.do_tipo("fim")[-1]["situacao"] == "DERROTA"
        for ws, j in ((ws_a, a), (ws_a2, a), (ws_b, b)):
            salas.sair(pid, ws, j)
        await asyncio.sleep(0.3)
    asyncio.run(roteiro())
    assert _abandonos(a) == _abandonos(b) == 0


def test_sala_desistir_de_quem_faltava_vira_a_rodada():
    pid, (a, b) = _partida("CLASSICO")

    async def roteiro():
        ws_a, ws_b = await _conectar(pid, a), await _conectar(pid, b)
        sala = salas._salas[pid]
        await sala.tratar(ws_a, a, {"acao": "pronto"})
        assert not ws_a.do_tipo("fase_inimigos")
        await sala.tratar(ws_b, b, {"acao": "desistir"})
        assert ws_a.do_tipo("fase_inimigos")
        salas.sair(pid, ws_a, a)
        salas.sair(pid, ws_b, b)
        await asyncio.sleep(0.3)
    asyncio.run(roteiro())
    assert _p(pid)["rodada"] == 2


def _conta_api(cliente: TestClient) -> dict:
    main.limite_cadastro._tentativas.clear()
    sufixo = uuid.uuid4().hex[:8]
    r = cliente.post("/api/cadastro", json={"apelido": f"{PREFIXO}{sufixo}", "email": f"{PREFIXO}{sufixo}@teste.dev",
                                            "senha": "segredo123"})
    assert r.status_code == 200, r.text
    return r.json()


def test_rotas_de_sessao_desistir_bloqueio_e_perfil():
    cliente = TestClient(main.app)
    conta = _conta_api(cliente)
    cab = {"Authorization": f"Bearer {conta['token']}"}
    eu = conta["jogador"]["id"]
    assert cliente.get("/api/sessao").status_code in (400, 401)
    pid = cliente.post("/api/partidas", json={"regiao_id": 1, "classe_id": 1}, headers=cab).json()["partida_id"]
    s = cliente.get("/api/sessao", headers=cab).json()
    assert (s["partida_atual"], s["bloqueado_ate"], s["abandonos_24h"]) == (pid, None, 0)
    r = cliente.post(f"/api/partidas/{pid}/desistir", headers=cab)
    assert r.status_code == 200 and r.json()["situacao"] == "DERROTA", r.text
    assert cliente.get("/api/sessao", headers=cab).json()["partida_atual"] is None
    r = cliente.post(f"/api/partidas/{pid}/desistir", headers=cab)
    assert r.status_code == 400 and "terminou" in r.json()["erro"]
    for _ in range(3):
        _abandonar_uma(eu)
    r = cliente.post("/api/partidas", json={"regiao_id": 1, "classe_id": 1}, headers=cab)
    assert r.status_code == 400 and r.json()["erro"].startswith("RN50")
    outra = partidas.criar(_novo_jogador(), 1, GUERREIRO)
    r = cliente.post(f"/api/partidas/{outra}/entrar", json={"classe_id": 3}, headers=cab)
    assert r.status_code == 400 and r.json()["erro"].startswith("RN50")
    assert cliente.get("/api/sessao", headers=cab).json()["bloqueado_ate"] is not None
    est = cliente.get("/api/perfil", headers=cab).json()["estatisticas"]
    assert est["abandonos"] == 3 and est["desistencias"] == 1 and est["taxa_abandono"] == 75.0
    historico = cliente.get("/api/perfil", headers=cab).json()["historico"]
    assert {h["resultado"] for h in historico} == {"ABANDONOU", "DESISTIU"}


def test_desistir_pela_rota_com_a_sala_aberta_avisa_quem_esta_nela():
    pid, (a, b) = _partida("CLASSICO")

    async def roteiro():
        ws_b = await _conectar(pid, b)
        r = await salas.desistir(pid, a)             # A desiste da tela "você está numa partida"
        assert r["situacao"] == "EM_ANDAMENTO"
        assert ws_b.do_tipo("desistiu")[-1]["jogador"] == a
        assert _jogador_no_estado(ws_b, a)["resultado"] == "DESISTIU"
        salas.sair(pid, ws_b, b)
        await asyncio.sleep(0.3)
    asyncio.run(roteiro())
