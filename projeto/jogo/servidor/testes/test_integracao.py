"""Onda 2 · pacote I: uma partida clássica curta, de ponta a ponta, com a mochila, os inimigos e o
turno funcionando juntos — dois jogadores em WebSockets reais contra o servidor de teste.

O cenário é montado direto no banco (numa arena só de grama) para a partida ser curta e
determinística; daí em diante tudo passa pelo protocolo: pegar loot ao andar, abrir baú, arco com
munição, combinar ervas, passar item, consumível, fase dos inimigos, golpe final com drop, fim com
resumo e o loot em risco virando garantido.
"""
from __future__ import annotations

import pytest

from motor.banco import consultar, transacao
from testes.test_partida import (_WS, _apagar_jogadores_de_teste, _novo_jogador,  # noqa: F401
                                 _sem_limite_de_tentativas, cliente)

ARENA = 98                     # região só de grama, criada aqui (a 99 é do test_inimigos)
ESPADA, ESCUDO, ARCO, FLECHA, ERVA_VERDE, BOMBA = 3, 11, 23, 24, 35, 39
MISTURA_VERDE, RUBI, GOBLIN = 37, 45, 1
A_INICIO, B_INICIO = (10, 10), (12, 10)
RUBI_EM, BAU_EM, GOBLIN_EM = (11, 10), (12, 11), (11, 13)
LIMITE_MENSAGENS = 300


# ------------------------------------------------------------------ apoio
def _sql(sql: str, parametros=()) -> list[dict]:
    with transacao() as cur:
        cur.execute(sql, parametros)
        return [dict(r) for r in cur.fetchall()] if cur.description else []


def _cab(jogador: dict) -> dict:
    return {"Authorization": f"Bearer {jogador['token']}"}


def _esperar(ws, tipo: str, cond=lambda m: True) -> dict:
    """Lê até chegar uma mensagem do tipo (e que satisfaça `cond`); as outras ficam para trás."""
    for _ in range(LIMITE_MENSAGENS):
        msg = ws.receive_json()
        assert msg["tipo"] != "erro" or tipo == "erro", msg
        if msg["tipo"] == tipo and cond(msg):
            return msg
    raise AssertionError(f"mensagem {tipo} não chegou")


def _da_carta(mochila: dict, carta: int) -> dict | None:
    return next((i for i in mochila["itens"] if i["carta_id"] == carta), None)


def _estado_em_que(ws, cond) -> dict:
    """Próximo estado em que a condição já vale (outros estados podem chegar antes: o do colega
    conectando, por exemplo, sai para todos)."""
    return _esperar(ws, "estado", cond)


@pytest.fixture(scope="module")
def arena():
    with transacao() as cur:
        cur.execute("""INSERT INTO regiao (id, nome, descricao) VALUES (%s, 'Arena de integração', 'só grama')
                       ON CONFLICT (id) DO NOTHING""", (ARENA,))
        cur.execute("""INSERT INTO tile (regiao_id, x, y, terreno_id)
                       SELECT %s, x, y, 1 FROM generate_series(0, 31) x, generate_series(0, 31) y
                       ON CONFLICT DO NOTHING""", (ARENA,))
    yield ARENA
    _apagar_jogadores_de_teste()
    with transacao() as cur:
        cur.execute("DELETE FROM partida WHERE regiao_id = %s", (ARENA,))
        cur.execute("DELETE FROM regiao WHERE id = %s", (ARENA,))


def _montar_cenario(pid: int, a: int, b: int) -> dict:
    """Os inimigos do spawn viram corpos na borda (contam para a conta de reforços), o chão e os
    baús do spawn somem; ficam um goblin fraco, um rubi no caminho do A e um baú comum ao lado do B."""
    do_spawn = _sql("DELETE FROM inimigo WHERE partida_id = %s RETURNING id", (pid,))
    goblin = _sql("""INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual)
                     VALUES (%s, %s, %s, %s, 7) RETURNING id""", (pid, GOBLIN, *GOBLIN_EM))[0]["id"]
    for k in range(len(do_spawn) + 1):          # corpos: 2 jogadores = 8 na conta, sem reforço
        _sql("""INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual, drop_feito)
                VALUES (%s, %s, %s, 0, 0, true)""", (pid, GOBLIN, k))
    _sql("DELETE FROM item WHERE partida_id = %s AND local = 'CHAO'", (pid,))
    _sql("DELETE FROM bau_mapa WHERE partida_id = %s", (pid,))
    _sql("INSERT INTO item (carta_id, local, x, y, quantidade, partida_id) VALUES (%s, 'CHAO', %s, %s, 1, %s)",
         (RUBI, *RUBI_EM, pid))
    bau = _sql("INSERT INTO bau_mapa (partida_id, x, y, raridade) VALUES (%s, %s, %s, 'COMUM') RETURNING id",
               (pid, *BAU_EM))[0]["id"]
    for jogador, (x, y), vida in ((a, A_INICIO, 100), (b, B_INICIO, 80)):
        _sql("UPDATE participacao SET x = %s, y = %s, vida = %s WHERE partida_id = %s AND jogador_id = %s",
             (x, y, vida, pid, jogador))
    return {"goblin": goblin, "bau": bau}


# ------------------------------------------------------------------ a partida
def test_partida_classica_com_mochila_ate_a_vitoria(arena):
    ja, jb = _novo_jogador("teste_ia"), _novo_jogador("teste_ib")
    a, b = ja["jogador"]["id"], jb["jogador"]["id"]
    pid = cliente.post("/api/partidas", json={"regiao_id": arena, "classe_id": 1, "segundos_turno": 0},
                       headers=_cab(ja)).json()["partida_id"]
    assert cliente.post(f"/api/partidas/{pid}/entrar", json={"classe_id": 3}, headers=_cab(jb)).status_code == 200
    cena = _montar_cenario(pid, a, b)

    with _WS(f"/ws/{pid}", ja["token"]) as ws_a, _WS(f"/ws/{pid}", jb["token"]) as ws_b:
        _esperar(ws_a, "inicio")
        primeiro = _esperar(ws_a, "estado")
        kit = {i["carta_id"]: i["quantidade"] for i in primeiro["mochila"]["itens"]}
        assert kit == {ESCUDO: 1, ESPADA: 1, ARCO: 1, FLECHA: 10, ERVA_VERDE: 2, BOMBA: 1}   # kit inicial
        assert [i["carta_id"] for i in primeiro["estado"]["chao"]] == [RUBI]
        _esperar(ws_b, "estado")                     # B já está na sala antes de o A começar
        _rodada_1_do_a(ws_a, cena, b)
        _rodada_1_do_b(ws_b, cena, b)
        ws_a.send_json({"acao": "pronto"})
        ws_b.send_json({"acao": "pronto"})
        fase = _esperar(ws_a, "fase_inimigos")
        assert fase["situacao"] == "EM_ANDAMENTO" and fase["rodada"] == 2
        assert not any(a_["tipo"] == "invocar" for a_ in fase["acoes"])  # a conta de inimigos fechou
        estado = _esperar(ws_a, "estado", lambda m: m["estado"]["rodada"] == 2)
        assert all(j["escudo"] == 0 and j["acoes"] == 2 for j in estado["estado"]["jogadores"])
        _golpe_final(ws_a, estado, cena, a)
        fim_b = _esperar(ws_b, "fim")
    _conferir_fim(fim_b, pid, a, b, ja)


def _rodada_1_do_a(ws, cena: dict, b: int) -> None:
    """A pisa no rubi, flecha o goblin, combina as ervas e passa a bomba para o B."""
    ws.send_json({"acao": "mover", "x": RUBI_EM[0], "y": RUBI_EM[1]})
    mov = _esperar(ws, "movimento")
    assert mov["caminho"] == [list(RUBI_EM)] and mov["coletas"][0]["item"]["carta_id"] == RUBI
    estado = _estado_em_que(ws, lambda m: _da_carta(m["mochila"], RUBI))
    rubi = _da_carta(estado["mochila"], RUBI)
    assert rubi["em_risco"] and estado["estado"]["chao"] == []

    arco, flechas = _da_carta(estado["mochila"], ARCO), _da_carta(estado["mochila"], FLECHA)
    ws.send_json({"acao": "lancar", "item": arco["id"], "x": GOBLIN_EM[0], "y": GOBLIN_EM[1]})
    jogada = _esperar(ws, "jogada", lambda m: m["jogador"] != b)
    assert jogada["efeito"] == 3 + 0 + 2 and jogada["municao_id"] == flechas["id"] and jogada["mortes"] == []
    estado = _estado_em_que(ws, lambda m: _da_carta(m["mochila"], FLECHA)["quantidade"] < 10)
    assert _da_carta(estado["mochila"], FLECHA)["quantidade"] == 9 and _da_carta(estado["mochila"], ARCO)

    ervas = _da_carta(estado["mochila"], ERVA_VERDE)
    ws.send_json({"acao": "mochila_combinar", "item": ervas["id"], "alvo": ervas["id"]})   # a pilha consigo
    estado = _estado_em_que(ws, lambda m: _da_carta(m["mochila"], MISTURA_VERDE))
    assert not _da_carta(estado["mochila"], ERVA_VERDE)

    ws.send_json({"acao": "passar", "item": _da_carta(estado["mochila"], BOMBA)["id"], "para": b})
    estado = _estado_em_que(ws, lambda m: not _da_carta(m["mochila"], BOMBA))
    eu = next(j for j in estado["estado"]["jogadores"] if j["id"] != b)
    assert eu["acoes"] == 0                                                 # flecha + passar


def _rodada_1_do_b(ws, cena: dict, b: int) -> None:
    """B abre o baú ao lado, pisa nele para pegar o que couber e come uma erva."""
    ws.send_json({"acao": "abrir_bau", "bau": cena["bau"]})
    aberto = _esperar(ws, "bau_aberto")
    assert aberto["raridade"] == "COMUM" and aberto["itens"]
    ws.send_json({"acao": "mover", "x": BAU_EM[0], "y": BAU_EM[1]})
    mov = _esperar(ws, "movimento", lambda m: m["jogador"] == b)    # o do A também passou por aqui
    pegos = sum(c["item"]["quantidade"] for c in mov["coletas"])
    estado = _esperar(ws, "estado", lambda m: any(j["x"] == BAU_EM[0] and j["y"] == BAU_EM[1]
                                                  for j in m["estado"]["jogadores"]))
    sobrou = sum(i["quantidade"] for i in estado["estado"]["chao"])
    assert pegos + sobrou == sum(i["quantidade"] for i in aberto["itens"])  # nada some: ou mochila, ou chão
    assert any(i["carta_id"] == BOMBA and i["em_risco"] for i in estado["mochila"]["itens"])   # a do A
    erva = _da_carta(estado["mochila"], ERVA_VERDE)
    ws.send_json({"acao": "lancar", "item": erva["id"], "x": BAU_EM[0], "y": BAU_EM[1]})
    assert _esperar(ws, "jogada", lambda m: m["jogador"] == b)["efeito"] == 12 + 4                     # Clérigo: +4 de cura


def _golpe_final(ws, estado: dict, cena: dict, a: int) -> None:
    """O goblin (2 de vida) veio para cima; a segunda flechada o derruba e encerra a partida."""
    goblin = next(i for i in estado["estado"]["inimigos"] if i["id"] == cena["goblin"])
    eu = next(j for j in estado["estado"]["jogadores"] if j["id"] == a)
    assert goblin["vida"] == 2 and abs(goblin["x"] - eu["x"]) + abs(goblin["y"] - eu["y"]) <= 4
    ws.send_json({"acao": "lancar", "item": _da_carta(estado["mochila"], ARCO)["id"],
                  "x": goblin["x"], "y": goblin["y"]})
    jogada = _esperar(ws, "jogada", lambda m: m["jogador"] == a)
    assert jogada["situacao"] == "VITORIA" and jogada["efeito"] == 2       # dano real: só a vida que restava
    morte = jogada["mortes"][0]
    assert morte["inimigo_id"] == cena["goblin"] and morte["jogador"] == a
    assert all("guardado" in d for d in morte["drops"])                    # drop final vai direto para a mochila


def _conferir_fim(fim: dict, pid: int, a: int, b: int, ja: dict) -> None:
    resumo = fim["resumo"]
    assert fim["situacao"] == resumo["situacao"] == "VITORIA"
    assert resumo["mvp"] == b                                     # 16 de cura > 7 de dano + 5 do abate
    por_id = {j["id"]: j for j in resumo["jogadores"]}
    assert por_id[a]["abates"] == 1 and por_id[a]["resultado"] == "EXTRAIU" and por_id[a]["dano"] == 5 + 2
    assert por_id[a]["itens_garantidos"] == 1 and por_id[a]["itens_perdidos"] == 0          # o rubi
    assert por_id[b]["itens_garantidos"] >= 2 and por_id[b]["cura"] == 16                    # bomba + baú
    assert consultar("SELECT 1 FROM item WHERE partida_id = %s", (pid,)) == []             # nada em risco/no chão
    mochila_a = cliente.get("/api/mochila", headers=_cab(ja)).json()["mochila"]
    rubi = _da_carta(mochila_a, RUBI)
    assert rubi and not rubi["em_risco"]                                                  # agora é dele
