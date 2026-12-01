"""Fase 0 (pacote A): timer de turno, auto-pronto, ausentes, desconectados, abandono e resumo do fim.

As regras são testadas direto no motor (turno.expirar faz o que o timer faz ao vencer, sem esperar)
e a sala é exercitada com WebSockets falsos num event loop próprio. Requer o banco de desenvolvimento.
"""
from __future__ import annotations

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient

import main
from motor import contas, efeitos, mochila, partidas, salas, turno
from motor.banco import RegraErro, consultar, transacao

PREFIXO = "teste_tu"


# ------------------------------------------------------------------ apoio
def _jogador() -> dict:
    sufixo = uuid.uuid4().hex[:8]
    return contas.cadastrar(f"{PREFIXO}{sufixo}", f"{PREFIXO}{sufixo}@teste.dev", "segredo123")["jogador"]


def _sql(comando: str, parametros=()) -> None:
    with transacao() as cur:
        cur.execute(comando, parametros)


def _participacao(pid: int, jid: int) -> dict:
    return consultar("""SELECT pronto, ausente, rodadas_inativas, rodada_ativa, vida
                        FROM participacao WHERE partida_id = %s AND jogador_id = %s""", (pid, jid))[0]


def _partida(pid: int) -> dict:
    return consultar("SELECT * FROM partida WHERE id = %s", (pid,))[0]


def _vencer_prazo(pid: int) -> None:
    _sql("UPDATE partida SET prazo_fase = now() - interval '1 second' WHERE id = %s", (pid,))


ESPADA, CHA, BOMBA, RUBI = 3, 19, 39, 45


def _item(jogador_id: int, carta_id: int) -> int:
    """Id da instância da carta na mochila (o kit inicial traz espada, arco, escudo, ervas e bomba)."""
    return consultar("""SELECT id FROM item WHERE jogador_id = %s AND local = 'MOCHILA' AND carta_id = %s
                        ORDER BY id LIMIT 1""", (jogador_id, carta_id))[0]["id"]


def _dar(jogador_id: int, carta_id: int) -> int:
    with transacao() as cur:
        tocados, resto = mochila.guardar(cur, jogador_id, carta_id, 1, None)
    assert resto == 0
    return tocados[-1]


def _rodada_dos_inimigos_sem_dano(pid: int) -> None:
    """Vira a rodada e devolve a vida de todos (o teste é do turno, não da IA dos inimigos)."""
    assert partidas.fase_inimigos(pid)["situacao"] == "EM_ANDAMENTO"
    _sql("UPDATE participacao SET vida = 100 WHERE partida_id = %s", (pid,))


@pytest.fixture()
def dupla():
    a, b = _jogador(), _jogador()
    pid = partidas.criar(a["id"], 1, 1)
    partidas.entrar(b["id"], pid, 3)
    yield pid, a["id"], b["id"]
    with transacao() as cur:
        cur.execute("""DELETE FROM partida WHERE criada_por IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE %s)""", (PREFIXO + "%",))
        cur.execute("""DELETE FROM usuario WHERE id IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE %s)""", (PREFIXO + "%",))


# ------------------------------------------------------------------ configuração e relógio
def test_partida_nova_tem_45s_e_o_relogio_comeca_na_primeira_conexao(dupla):
    pid, *_ = dupla
    assert _partida(pid)["segundos_turno"] == 45 and _partida(pid)["prazo_fase"] is None
    rel = turno.garantir_prazo(pid)
    assert 44 <= rel["restante"] <= 45 and rel["prazo_fase"].endswith("Z") and rel["segundos"] == 45
    assert turno.garantir_prazo(pid)["prazo_fase"] == rel["prazo_fase"]      # não reinicia a cada conexão


def test_segundos_zero_e_sem_limite_com_teto(dupla):
    """"Sem limite" é folgado, não infinito: um ocioso conectado não trava a partida para sempre."""
    pid, *_ = dupla
    turno.definir_segundos(pid, 0)
    assert _partida(pid)["segundos_turno"] == 0
    rel = turno.garantir_prazo(pid)
    assert turno.TETO_SEM_LIMITE_S - 2 <= rel["restante"] <= turno.TETO_SEM_LIMITE_S
    assert rel["segundos"] == turno.TETO_SEM_LIMITE_S and rel["prazo_fase"].endswith("Z")


@pytest.mark.parametrize("segundos", [1, 14, 301])
def test_segundos_fora_da_faixa_sao_recusados_pelo_banco(dupla, segundos):
    pid, *_ = dupla
    with pytest.raises(RegraErro) as erro:
        _sql("UPDATE partida SET segundos_turno = %s WHERE id = %s", (segundos, pid))
    assert erro.value.restricao == "ck_partida_segundos_turno"


def test_rota_de_criar_partida_aceita_segundos_turno():
    eu = _jogador()
    token = contas._abrir_sessao(eu)["token"]
    http = TestClient(main.app)
    cab = {"Authorization": f"Bearer {token}"}
    try:
        r = http.post("/api/partidas", json={"regiao_id": 1, "classe_id": 2, "segundos_turno": 10}, headers=cab)
        assert r.status_code == 400 and "Tempo de turno" in r.json()["erro"]
        assert partidas.partida_atual(eu["id"]) is None                  # nada criado pela metade
        r = http.post("/api/partidas", json={"regiao_id": 1, "classe_id": 2, "segundos_turno": 0}, headers=cab)
        assert r.status_code == 200, r.text
        assert _partida(r.json()["partida_id"])["segundos_turno"] == 0
    finally:
        _sql("DELETE FROM partida WHERE criada_por = %s", (eu["id"],))
        _sql("DELETE FROM usuario WHERE id = %s", (eu["id"],))


def test_expirar_antes_do_prazo_nao_faz_nada(dupla):
    pid, a, b = dupla
    turno.garantir_prazo(pid)
    assert turno.expirar(pid) is None
    assert not _participacao(pid, a)["pronto"] and not _participacao(pid, b)["pronto"]


# ------------------------------------------------------------------ auto-pronto e ausente
def test_auto_pronto_ao_vencer_e_so_quem_nao_agiu_soma_inatividade(dupla):
    pid, a, b = dupla
    turno.garantir_prazo(pid)
    turno.registrar_atividade(pid, a)              # A agiu nesta rodada; B ficou parado
    _vencer_prazo(pid)
    r = turno.expirar(pid)
    assert sorted(r["auto_pronto"]) == sorted([a, b]) and r["ausentes"] == []
    pa, pb = _participacao(pid, a), _participacao(pid, b)
    assert pa["pronto"] and pa["rodadas_inativas"] == 0
    assert pb["pronto"] and pb["rodadas_inativas"] == 1 and not pb["ausente"]
    assert _partida(pid)["prazo_fase"] is None
    assert turno.expirar(pid) is None              # vencer de novo não conta duas vezes


def test_ausente_depois_de_duas_rodadas_paradas(dupla):
    pid, a, b = dupla
    for rodada in (1, 2):
        turno.iniciar_fase(pid, {a, b})
        turno.registrar_atividade(pid, a)
        _vencer_prazo(pid)
        r = turno.expirar(pid)
        assert (b in r["ausentes"]) == (rodada == 2)
        _rodada_dos_inimigos_sem_dano(pid)
    pb = _participacao(pid, b)
    assert pb["ausente"] and pb["rodadas_inativas"] == 2
    assert not _participacao(pid, a)["ausente"]


def test_ausente_fica_pronto_sozinho_e_nao_bloqueia(dupla):
    pid, a, b = dupla
    _sql("UPDATE participacao SET ausente = true, rodadas_inativas = 2 WHERE partida_id = %s AND jogador_id = %s",
         (pid, b))
    turno.iniciar_fase(pid, {a, b})                 # B conectado mas AFK (aba aberta)
    assert _participacao(pid, b)["pronto"] and not _participacao(pid, a)["pronto"]
    assert partidas.marcar_pronto(pid, a, {a, b}) is True


def test_todos_ausentes_nao_viram_a_rodada_sozinhos(dupla):
    """Sem ninguém presente, adiantar os ausentes viraria as rodadas em sequência: quem decide é o timer."""
    pid, a, b = dupla
    _sql("UPDATE participacao SET ausente = true WHERE partida_id = %s", (pid,))
    turno.iniciar_fase(pid, {a, b})
    assert not _participacao(pid, a)["pronto"] and not _participacao(pid, b)["pronto"]


def test_ausente_que_age_volta_a_jogar_na_mesma_rodada(dupla):
    pid, a, b = dupla
    _sql("UPDATE participacao SET ausente = true, rodadas_inativas = 3 WHERE partida_id = %s AND jogador_id = %s",
         (pid, b))
    turno.iniciar_fase(pid, {a, b})
    turno.registrar_atividade(pid, b)
    pb = _participacao(pid, b)
    assert not pb["ausente"] and pb["rodadas_inativas"] == 0 and not pb["pronto"]
    assert pb["rodada_ativa"] == _partida(pid)["rodada"]


def test_reconectar_tira_o_ausente_sem_contar_como_acao(dupla):
    pid, a, b = dupla
    _sql("UPDATE participacao SET ausente = true, rodadas_inativas = 2, pronto = true "
         "WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    turno.reconectar(pid, b)
    pb = _participacao(pid, b)
    assert not pb["ausente"] and pb["rodadas_inativas"] == 0 and not pb["pronto"] and pb["rodada_ativa"] == 0


def test_desconectado_nao_bloqueia_e_conta_a_rodada_inativa(dupla):
    pid, a, b = dupla
    assert partidas.marcar_pronto(pid, a) is False               # sem a lista: todos contam (v1)
    assert partidas.marcar_pronto(pid, a, {a}) is True           # B caiu da conexão: não trava
    assert partidas.marcar_pronto(pid, a, set()) is False        # sala vazia não vira rodada
    r = turno.fechar_rodada(pid)
    assert r["auto_pronto"] == [b]
    assert _participacao(pid, b)["pronto"] and _participacao(pid, b)["rodadas_inativas"] == 1


def test_complementar_estado_tem_prazo_ausente_e_conexao(dupla):
    pid, a, b = dupla
    turno.garantir_prazo(pid)
    _sql("UPDATE participacao SET ausente = true WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    e = turno.complementar(partidas.estado(pid), {a})
    assert e["segundos_turno"] == 45 and e["prazo_fase"].endswith("Z")
    por_id = {j["id"]: j for j in e["jogadores"]}
    assert por_id[a]["conectado"] and not por_id[a]["ausente"]
    assert not por_id[b]["conectado"] and por_id[b]["ausente"]


# ------------------------------------------------------------------ abandono
def test_partida_sem_ninguem_ha_15_min_e_abandonada(dupla):
    pid, a, _ = dupla
    assert pid not in turno.abandonar_inativas([])
    _sql("UPDATE partida SET ultima_atividade = now() - interval '16 minutes' WHERE id = %s", (pid,))
    assert pid not in turno.abandonar_inativas([pid])           # alguém conectado: não abandona
    assert pid in turno.abandonar_inativas([])
    p = _partida(pid)
    assert p["situacao"] == "ABANDONADA" and p["termino"] is not None
    assert partidas.partida_atual(a) is None                    # o jogador fica livre para outra (RN11)


def test_atividade_renova_o_relogio_do_abandono(dupla):
    pid, a, _ = dupla
    _sql("UPDATE partida SET ultima_atividade = now() - interval '16 minutes' WHERE id = %s", (pid,))
    turno.registrar_atividade(pid, a)
    assert pid not in turno.abandonar_inativas([])


# ------------------------------------------------------------------ resumo do fim
def _vizinhos(x: int, y: int) -> list[tuple[int, int]]:
    return [(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)) if 0 <= x + dx < 32 and 0 <= y + dy < 32]


def _preparar_combate(pid: int, a: int, b: int) -> int:
    """Põe um inimigo com 2 de vida colado em A e B colado em A (para curar). Devolve o id do inimigo."""
    e = partidas.estado(pid)
    eu = next(j for j in e["jogadores"] if j["id"] == a)
    inimigos = {(i["x"], i["y"]) for i in e["inimigos"]}
    outros = {(j["x"], j["y"]) for j in e["jogadores"] if j["id"] not in (a, b)}
    alvo, lugar_b = [p for p in _vizinhos(eu["x"], eu["y"]) if p not in inimigos | outros][:2]
    _sql("UPDATE participacao SET x = 0, y = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))  # libera o tile
    inimigo = e["inimigos"][0]["id"]
    _sql("UPDATE inimigo SET x = %s, y = %s, vida_atual = 2 WHERE id = %s", (*alvo, inimigo))
    _sql("UPDATE participacao SET x = %s, y = %s WHERE partida_id = %s AND jogador_id = %s", (*lugar_b, pid, b))
    _sql("UPDATE participacao SET vida = 90 WHERE partida_id = %s AND jogador_id = %s", (pid, a))
    return inimigo


def test_resumo_conta_dano_cura_abates_e_escolhe_o_mvp(dupla):
    pid, a, b = dupla
    inimigo = _preparar_combate(pid, a, b)
    i = consultar("SELECT x, y FROM inimigo WHERE id = %s", (inimigo,))[0]
    eu = next(j for j in partidas.estado(pid)["jogadores"] if j["id"] == a)
    espada, cha = _item(a, ESPADA), _dar(b, CHA)
    assert partidas.lancar(pid, a, espada, i["x"], i["y"])["efeito"] == 2   # abate: a espada tira só a vida que resta
    assert partidas.lancar(pid, b, cha, eu["x"], eu["y"])["efeito"] == 10   # cura até o máximo
    r = turno.resumo(pid)
    assert r["situacao"] == "EM_ANDAMENTO" and r["rodadas"] == 1
    por_id = {j["id"]: j for j in r["jogadores"]}
    assert por_id[a]["dano"] == 2 and por_id[a]["abates"] == 1 and por_id[a]["cura"] == 0
    assert por_id[b]["cura"] == 10 and por_id[b]["dano"] == 0 and por_id[b]["abates"] == 0
    assert all(j["resultado"] == "EM_JOGO" for j in r["jogadores"])
    assert por_id[a]["xp"] > 0 and por_id[b]["xp"] == 0         # o abate credita XP a quem matou (15_progressao)
    assert r["mvp"] == b                    # 10 de cura > 2 de dano + 5 do abate


def test_abate_em_area_e_por_veneno_vai_para_quem_causou(dupla):
    """Abate exato (inimigo.morto_por): a bomba derruba dois fora do tile-alvo e o veneno mata na
    vez dos inimigos — cada um conta para quem lançou/envenenou, não para o último golpe no tile."""
    pid, a, b = dupla
    e = partidas.estado(pid)
    eu = next(j for j in e["jogadores"] if j["id"] == a)
    lado = 1 if eu["x"] <= 26 else -1
    centro, vizinho = (eu["x"] + 2 * lado, eu["y"]), (eu["x"] + 3 * lado, eu["y"])
    ids = [i["id"] for i in e["inimigos"]]
    for k, inimigo in enumerate(ids):                      # todos longe, cada um no seu tile (RN06)
        _sql("UPDATE inimigo SET x = %s, y = 0 WHERE id = %s", (31 - k, inimigo))
    _sql("UPDATE inimigo SET x = %s, y = %s, vida_atual = 2 WHERE id = %s", (*centro, ids[0]))
    _sql("UPDATE inimigo SET x = %s, y = %s, vida_atual = 2 WHERE id = %s", (*vizinho, ids[1]))
    _sql("UPDATE inimigo SET vida_atual = 2 WHERE id = %s", (ids[2],))
    r = partidas.lancar(pid, a, _item(a, BOMBA), *centro)                  # raio 1: os dois caem
    assert sorted(m["inimigo_id"] for m in r["mortes"]) == sorted(ids[:2])
    assert all(m["jogador"] == a for m in r["mortes"])
    with transacao() as cur:
        efeitos.aplicar(cur, pid, "INIMIGO", ids[2], "VENENO", 2, aplicado_por=b)
    _sql("UPDATE participacao SET pronto = true WHERE partida_id = %s", (pid,))
    fase = partidas.fase_inimigos(pid)
    assert [m["jogador"] for m in fase["mortes"] if m["inimigo_id"] == ids[2]] == [b]
    por_id = {j["id"]: j for j in turno.resumo(pid)["jogadores"]}
    assert por_id[a]["abates"] == 2 and por_id[b]["abates"] == 1


def test_resumo_sem_ninguem_jogar_nao_tem_mvp(dupla):
    pid, a, b = dupla
    r = turno.resumo(pid)
    assert r["mvp"] is None and [j["id"] for j in r["jogadores"]] == [a, b]


# ------------------------------------------------------------------ sala (timer e mensagens de verdade)
class _WSFalso:
    """Faz o papel do WebSocket do Starlette para a sala: guarda o que recebeu."""

    def __init__(self):
        self.recebidas: list[dict] = []

    async def send_json(self, mensagem: dict) -> None:
        self.recebidas.append(mensagem)

    async def close(self, code: int = 1000) -> None:
        pass

    def tipos(self) -> list[str]:
        return [m["tipo"] for m in self.recebidas]

    def ultima(self, tipo: str) -> dict:
        return [m for m in self.recebidas if m["tipo"] == tipo][-1]


async def _conectar(pid: int, jogador_id: int) -> _WSFalso:
    ws = _WSFalso()
    await salas.reservar(pid).conectar(ws, jogador_id, {"tipo": "inicio", "eu": jogador_id})
    return ws


def test_sala_manda_timer_ao_conectar_e_o_estado_traz_a_conexao(dupla):
    pid, a, b = dupla

    async def roteiro():
        ws = await _conectar(pid, a)
        assert ws.tipos()[:3] == ["inicio", "timer", "estado"]
        timer = ws.ultima("timer")
        assert timer["segundos"] == 45 and timer["prazo_fase"].endswith("Z") and timer["agora"].endswith("Z")
        jogadores = {j["id"]: j for j in ws.ultima("estado")["estado"]["jogadores"]}
        assert jogadores[a]["conectado"] and not jogadores[b]["conectado"]
        salas.sair(pid, ws)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())


def test_sala_timer_vence_sozinho_e_vira_a_rodada(dupla):
    pid, a, b = dupla
    _sql("UPDATE partida SET prazo_fase = now() + interval '300 milliseconds' WHERE id = %s", (pid,))

    async def roteiro():
        ws = await _conectar(pid, a)                 # B nem conectou: não trava ninguém
        await asyncio.sleep(1.5)
        assert "fase_inimigos" in ws.tipos()
        novo = ws.ultima("timer")
        assert novo["prazo_fase"] and novo is not ws.recebidas[1]
        salas.sair(pid, ws)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())
    p = _partida(pid)
    assert p["rodada"] == 2 and p["fase"] == "JOGADORES" and p["prazo_fase"] is not None
    assert _participacao(pid, b)["rodadas_inativas"] == 1 and _participacao(pid, a)["rodadas_inativas"] == 1


def test_sala_vazia_nao_joga_por_ninguem(dupla):
    pid, a, _ = dupla
    _vencer_prazo(pid)

    async def roteiro():
        sala = salas.Sala(pid)
        assert await sala.vencer_prazo() is False
    asyncio.run(roteiro())
    assert _partida(pid)["rodada"] == 1 and not _participacao(pid, a)["pronto"]


def test_sala_quem_sai_nao_trava_quem_ficou(dupla):
    pid, a, b = dupla

    async def roteiro():
        ws_a, ws_b = await _conectar(pid, a), await _conectar(pid, b)
        await salas._salas[pid].tratar(ws_a, a, {"acao": "pronto"})
        assert "fase_inimigos" not in ws_a.tipos()   # B ainda está jogando
        salas.sair(pid, ws_b)                        # B fecha a aba
        await asyncio.sleep(0.5)
        assert "fase_inimigos" in ws_a.tipos()
        jogadores = {j["id"]: j for j in ws_a.ultima("estado")["estado"]["jogadores"]}
        assert not jogadores[b]["conectado"]
        salas.sair(pid, ws_a)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())
    assert _partida(pid)["rodada"] == 2


def test_sala_manda_fim_com_resumo_e_desarma_o_timer(dupla):
    pid, a, b = dupla
    inimigo = _preparar_combate(pid, a, b)
    _sql("UPDATE inimigo SET vida_atual = 0 WHERE partida_id = %s AND id <> %s", (pid, inimigo))
    i = consultar("SELECT x, y FROM inimigo WHERE id = %s", (inimigo,))[0]
    with transacao() as cur:                        # loot em risco: A está de pé, B caiu antes do fim
        mochila.guardar(cur, a, RUBI, 1, pid)
        mochila.guardar(cur, b, RUBI, 1, pid)
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))

    async def roteiro():
        ws = await _conectar(pid, a)
        sala = salas._salas[pid]
        assert sala.timer is not None
        await sala.tratar(ws, a, {"acao": "lancar", "item": _item(a, ESPADA), "x": i["x"], "y": i["y"]})
        assert ws.ultima("jogada")["mortes"][0]["inimigo_id"] == inimigo
        fim = ws.ultima("fim")
        assert fim["situacao"] == "VITORIA" and fim["resumo"]["situacao"] == "VITORIA"
        meu = next(j for j in fim["resumo"]["jogadores"] if j["id"] == a)
        dele = next(j for j in fim["resumo"]["jogadores"] if j["id"] == b)
        assert meu["resultado"] == "EXTRAIU" and meu["abates"] == 1 and fim["resumo"]["mvp"] == a
        assert (meu["itens_garantidos"], meu["itens_perdidos"]) == (1, 0)
        assert (dele["resultado"], dele["itens_garantidos"], dele["itens_perdidos"]) == ("MORREU", 0, 1)
        assert sala.timer is None
        ws2 = await _conectar(pid, b)                # quem entra depois do fim recebe o resumo
        assert ws2.tipos()[-1] == "fim" and "timer" not in ws2.tipos()
        salas.sair(pid, ws)
        salas.sair(pid, ws2)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())


def test_folga_da_animacao_dos_inimigos_entra_no_prazo(dupla):
    pid, a, _ = dupla
    acoes = [{"inimigo_id": 1, "caminho": [[1, 1], [1, 2]], "ataca": a}, {"inimigo_id": 2, "caminho": []}]
    esperado = 2 * turno.FOLGA_POR_ACAO_S + 2 * turno.FOLGA_POR_PASSO_S + turno.FOLGA_POR_ATAQUE_S
    assert turno.folga_animacao(acoes) == round(esperado, 2)
    assert turno.folga_animacao([{"caminho": [[0, 0]] * 500}] * 50) == turno.FOLGA_MAX_S
    rel = turno.iniciar_fase(pid, {a}, folga_s=3)
    assert 47 <= rel["restante"] <= 48 and rel["segundos"] == 45
