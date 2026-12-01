"""Perfil do jogador: visões de 17_perfil.sql, motor/perfil.py e as rotas /api/perfil*.

As partidas são montadas direto no banco (session_replication_role = replica pula os
gatilhos de regra): aqui se testa a CONTA das estatísticas, não as regras da jogada,
que têm os próprios testes e mudam com outros pacotes da v2.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import main
from motor import contas, perfil
from motor.banco import transacao

T0 = datetime(2026, 9, 1, 12, 0, tzinfo=timezone.utc)
api = TestClient(main.app)


def _conta(base: str) -> dict:
    sufixo = uuid.uuid4().hex[:8]
    return contas.cadastrar(f"{base}{sufixo}", f"{base}{sufixo}@perfil.dev", "segredo123")


def _partida(cur, criador: int, situacao: str, inicio: datetime, rodada: int = 1) -> int:
    termino = None if situacao == "EM_ANDAMENTO" else inicio + timedelta(minutes=20)
    cur.execute("""INSERT INTO partida (regiao_id, criada_por, situacao, inicio, termino, rodada)
                   VALUES (1, %s, %s, %s, %s, %s) RETURNING id""", (criador, situacao, inicio, termino, rodada))
    return cur.fetchone()["id"]


def _participar(cur, partida: int, jogador: int, classe: int | None, x: int) -> None:
    cur.execute("""INSERT INTO participacao (partida_id, jogador_id, x, y, classe_id)
                   VALUES (%s, %s, %s, 0, %s)""", (partida, jogador, x, classe))


def _inimigo(cur, partida: int, x: int, y: int, vida: int) -> None:
    cur.execute("""INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual)
                   VALUES (%s, 1, %s, %s, %s)""", (partida, x, y, vida))


def _jogada(cur, partida: int, jogador: int, carta: int, alvo: tuple[int, int], efeito: int, minuto: int) -> None:
    cur.execute("""INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y, efeito, realizada_em)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (partida, jogador, carta, alvo[0], alvo[1], efeito, T0 + timedelta(minutes=minuto)))


@pytest.fixture(scope="module")
def dupla() -> dict:
    """A (Guerreiro) e B (Clérigo): uma vitória juntos e uma derrota só do A."""
    a, b = _conta("perfa"), _conta("perfb")
    ia, ib = a["jogador"]["id"], b["jogador"]["id"]
    with transacao() as cur:
        cur.execute("SET LOCAL session_replication_role = replica")
        vitoria = _partida(cur, ia, "VITORIA", T0, rodada=7)
        _participar(cur, vitoria, ia, 1, 0)
        _participar(cur, vitoria, ib, 3, 1)
        _inimigo(cur, vitoria, 5, 5, 0)          # A bate, B dá o golpe final → abate do B
        _inimigo(cur, vitoria, 7, 7, 0)          # A mata; a jogada de B depois tem efeito 0 → abate do A
        _inimigo(cur, vitoria, 9, 9, 4)          # vivo: ninguém leva
        _jogada(cur, vitoria, ia, 3, (5, 5), 5, 1)
        _jogada(cur, vitoria, ib, 3, (5, 5), 5, 2)
        _jogada(cur, vitoria, ia, 3, (7, 7), 4, 3)
        _jogada(cur, vitoria, ib, 4, (7, 7), 0, 4)
        _jogada(cur, vitoria, ia, 3, (9, 9), 6, 5)
        _jogada(cur, vitoria, ib, 19, (1, 0), 10, 6)
        _jogada(cur, vitoria, ia, 11, (0, 0), 5, 7)
        derrota = _partida(cur, ia, "DERROTA", T0 + timedelta(days=1), rodada=3)
        _participar(cur, derrota, ia, 1, 0)
        _jogada(cur, derrota, ia, 1, (3, 3), 4, 60 * 24 + 1)
        andamento = _partida(cur, ia, "EM_ANDAMENTO", T0 + timedelta(days=2))
        _participar(cur, andamento, ia, 2, 0)
    return {"a": a, "b": b, "vitoria": vitoria, "derrota": derrota, "andamento": andamento}


# ------------------------------------------------------------------ núcleo puro
@pytest.mark.parametrize("xp, nivel, no_nivel, proximo", [
    (0, 1, 0, 100), (99, 1, 99, 100), (100, 2, 0, 200), (299, 2, 199, 200), (300, 3, 0, 300),
])
def test_nivel_por_xp_segue_curva_triangular(xp, nivel, no_nivel, proximo):
    r = perfil.nivel_por_xp(xp)
    assert (r["nivel"], r["xp_nivel"], r["xp_proximo"], r["provisorio"]) == (nivel, no_nivel, proximo, True)


def test_xp_estimado_pesa_vitoria_abate_e_dano():
    est = {"partidas": 2, "vitorias": 1, "abates": 3, "dano": 47}
    assert perfil.xp_estimado(est) == 2 * 20 + 60 + 3 * 15 + 4


# ------------------------------------------------------------------ visões + motor
def test_totais_contam_resultado_dano_cura_e_taxa(dupla):
    est = perfil.perfil(jogador_id=dupla["a"]["jogador"]["id"])["estatisticas"]
    assert (est["partidas"], est["vitorias"], est["derrotas"], est["em_andamento"]) == (3, 1, 1, 1)
    assert est["taxa_vitoria"] == 50.0                       # em andamento não entra na taxa
    assert (est["dano"], est["bloqueio"], est["cura"], est["jogadas"]) == (5 + 4 + 6 + 4, 5, 0, 5)
    assert est["maior_rodada"] == 7


def test_abate_vai_para_quem_deu_o_ultimo_golpe_com_efeito(dupla):
    pa = perfil.perfil(jogador_id=dupla["a"]["jogador"]["id"])
    pb = perfil.perfil(jogador_id=dupla["b"]["jogador"]["id"])
    assert pa["estatisticas"]["abates"] == 1
    assert pb["estatisticas"]["abates"] == 1
    assert (pb["estatisticas"]["cura"], pb["estatisticas"]["taxa_vitoria"]) == (10, 100.0)


def test_favoritas_e_historico_mais_recente_primeiro(dupla):
    p = perfil.perfil(jogador_id=dupla["a"]["jogador"]["id"])
    assert p["carta_favorita"]["nome"] == "Golpe de Espada" and p["carta_favorita"]["usos"] == 3
    assert (p["classe_favorita"]["nome"], p["classe_favorita"]["partidas"]) == ("Guerreiro", 2)
    assert p["classe_favorita"]["estimada"] is False
    ids = [h["partida_id"] for h in p["historico"]]
    assert ids == [dupla["andamento"], dupla["derrota"], dupla["vitoria"]]
    primeira = p["historico"][2]
    assert (primeira["situacao"], primeira["regiao"], primeira["abates"], primeira["rodadas"]) == ("VITORIA", "Floresta", 1, 7)
    assert primeira["inicio"].startswith("2026-09-01") and primeira["termino"]
    assert p["historico"][0]["termino"] is None


def test_abate_gravado_na_morte_vale_mais_que_a_estimativa():
    """Partida da v2 (inimigo.morto_por gravado): o abate é exato — em área e por veneno contam
    para quem causou, mesmo que outro tenha batido por último no tile."""
    a, b = _conta("perfx"), _conta("perfy")
    ia, ib = a["jogador"]["id"], b["jogador"]["id"]
    with transacao() as cur:
        cur.execute("SET LOCAL session_replication_role = replica")
        partida = _partida(cur, ia, "VITORIA", T0, rodada=4)
        _participar(cur, partida, ia, 1, 0)
        _participar(cur, partida, ib, 3, 1)
        for x, autor in ((5, ia), (6, ia), (7, ib)):              # dois na bomba do A, um no veneno do B
            cur.execute("""INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual, morto_por)
                           VALUES (%s, 1, %s, 5, 0, %s)""", (partida, x, autor))
        _jogada(cur, partida, ib, 3, (5, 5), 2, 1)               # a estimativa daria este ao B
        _jogada(cur, partida, ia, 39, (5, 5), 9, 2)
        _jogada(cur, partida, ia, 3, (7, 5), 4, 3)               # e este ao A
    pa, pb = perfil.perfil(jogador_id=ia), perfil.perfil(jogador_id=ib)
    assert (pa["estatisticas"]["abates"], pb["estatisticas"]["abates"]) == (2, 1)
    assert (pa["historico"][0]["abates"], pb["historico"][0]["abates"]) == (2, 1)


def test_historico_limita_as_ultimas_10():
    c = _conta("perfh")
    jid = c["jogador"]["id"]
    with transacao() as cur:
        cur.execute("SET LOCAL session_replication_role = replica")
        for i in range(12):
            _participar(cur, _partida(cur, jid, "DERROTA", T0 + timedelta(hours=i)), jid, 4, 0)
    p = perfil.perfil(jogador_id=jid)
    assert p["estatisticas"]["partidas"] == 12 and len(p["historico"]) == 10
    assert p["estatisticas"]["taxa_vitoria"] == 0.0


def test_jogador_sem_partidas_tem_zeros_e_nivel_1():
    c = _conta("perfz")
    p = perfil.perfil(apelido=c["jogador"]["apelido"].upper())          # apelido sem diferenciar maiúsculas
    assert p["jogador"]["id"] == c["jogador"]["id"] and p["jogador"]["desde"]
    assert p["estatisticas"]["partidas"] == 0 and p["estatisticas"]["taxa_vitoria"] == 0.0
    assert p["classe_favorita"] is None and p["carta_favorita"] is None and p["historico"] == []
    assert p["progresso"]["nivel"] == 1


def test_classe_estimada_para_quem_so_tem_historico_sem_classe():
    c = _conta("perfe")
    jid = c["jogador"]["id"]
    with transacao() as cur:
        cur.execute("SET LOCAL session_replication_role = replica")
        partida = _partida(cur, jid, "VITORIA", T0)
        _participar(cur, partida, jid, None, 0)
        _jogada(cur, partida, jid, 19, (0, 0), 8, 1)
    classe = perfil.perfil(jogador_id=jid)["classe_favorita"]
    assert (classe["nome"], classe["estimada"]) == ("Clérigo", True)


def test_perfil_inexistente_e_none():
    assert perfil.perfil(apelido="ninguem-" + uuid.uuid4().hex[:6]) is None


# ------------------------------------------------------------------ rotas
def test_rota_meu_perfil_exige_sessao(dupla):
    assert api.get("/api/perfil").status_code == 400
    r = api.get("/api/perfil", headers={"Authorization": f"Bearer {dupla['a']['token']}"})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["jogador"]["apelido"] == dupla["a"]["jogador"]["apelido"]
    assert set(corpo) == {"jogador", "classe_favorita", "progresso", "estatisticas", "carta_favorita", "historico"}


def test_rota_perfil_de_outro_jogador_e_404(dupla):
    auth = {"Authorization": f"Bearer {dupla['a']['token']}"}
    r = api.get(f"/api/perfil/{dupla['b']['jogador']['apelido']}", headers=auth)
    assert r.status_code == 200 and r.json()["estatisticas"]["abates"] == 1
    assert api.get("/api/perfil/naoexiste" + uuid.uuid4().hex[:6], headers=auth).status_code == 404
    assert api.get("/api/perfil/" + "x" * 31, headers=auth).status_code == 422
