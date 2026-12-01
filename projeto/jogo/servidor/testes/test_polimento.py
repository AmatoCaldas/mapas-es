"""Pacote Z (onda 3): pedidos de contrato da onda 2 que fecham as partidas clássica e masmorra.

Estado com vida_max e sem a v1 (mao/loots/cartas), `inicio` completo, chefe com tudo que a cena
usa, lobby com modo, mochila com em_partida, mochila_cheia ao pegar, rodada que vira sozinha com
todos congelados, abates/ouro coerentes com o crédito (explosão do cogumelo, andares de cima) e o
resultado da masmorra no resumo.
"""
from __future__ import annotations

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient

import main
from motor import chao, contas, efeitos, expedicao, ia, masmorra, mochila, partidas, salas, turno
from motor.banco import RegraErro, consultar, transacao
from testes.test_expedicao import _apagar as _apagar_masmorra
from testes.test_expedicao import _arena, _descer_ate, _expedicao, _fase, _p, _por
from testes.test_inimigos import arena, cena  # noqa: F401 — fixtures da arena de grama do pacote D

PREFIXO = "teste_z"
ADAGA, ESPADA = 7, 3
api = TestClient(main.app)


def _conta(xp: int = 0) -> dict:
    sufixo = uuid.uuid4().hex[:8]
    sessao = contas.cadastrar(f"{PREFIXO}{sufixo}", f"{PREFIXO}{sufixo}@teste.dev", "segredo123")
    if xp:
        with transacao() as cur:
            cur.execute("""INSERT INTO progresso (jogador_id, xp) VALUES (%s, %s)
                           ON CONFLICT (jogador_id) DO UPDATE SET xp = EXCLUDED.xp""", (sessao["jogador"]["id"], xp))
    return sessao


def _sql(comando: str, parametros=()) -> None:
    with transacao() as cur:
        cur.execute(comando, parametros)


@pytest.fixture(autouse=True)
def _limpar():
    main.limite_cadastro._tentativas.clear()
    yield
    _apagar_masmorra()
    _sql("""DELETE FROM partida WHERE criada_por IN (SELECT usuario_id FROM jogador WHERE apelido LIKE %s)""",
         (PREFIXO + "%",))
    _sql("""DELETE FROM usuario WHERE id IN (SELECT usuario_id FROM jogador WHERE apelido LIKE %s)""",
         (PREFIXO + "%",))


class _WSFalso:
    def __init__(self):
        self.recebidas: list[dict] = []

    async def send_json(self, mensagem: dict) -> None:
        self.recebidas.append(mensagem)

    async def close(self, code: int = 1000) -> None:
        pass

    def do_tipo(self, tipo: str) -> list[dict]:
        return [m for m in self.recebidas if m["tipo"] == tipo]


async def _conectar(pid: int, jogador_id: int) -> _WSFalso:
    ws = _WSFalso()
    await salas.reservar(pid).conectar(ws, jogador_id, {"tipo": "inicio", "eu": jogador_id})
    return ws


# ================================================================== estado, inicio, lobby e mochila
def test_estado_traz_vida_max_do_nivel_e_nao_traz_mais_a_v1():
    veterano, novato = _conta(xp=300), _conta()                  # nível 3 e nível 1
    pid = partidas.criar(veterano["jogador"]["id"], 1, 1)
    partidas.entrar(novato["jogador"]["id"], pid, 3)
    estado = partidas.estado(pid)
    vidas = {j["id"]: (j["vida"], j["vida_max"]) for j in estado["jogadores"]}
    esperado = consultar("SELECT fn_vida_maxima(3) AS v")[0]["v"]
    assert esperado > 100 and vidas[veterano["jogador"]["id"]] == (esperado, esperado)
    assert vidas[novato["jogador"]["id"]] == (100, 100)
    assert "loots" not in estado and estado["chao"]                # o chão é ItemChao, sem a lista da v1
    assert set(estado["chao"][0]) == {"id", "carta_id", "nome", "icone", "raridade", "x", "y", "quantidade"}
    assert set(mochila.pessoal(novato["jogador"]["id"])) == {"mochila", "bolso", "tem_bolso"}     # sem a `mao`


def test_inicio_pelo_websocket_traz_regiao_modo_e_mapa_sem_as_cartas_da_v1():
    eu = _conta(xp=1000)
    cab = {"Authorization": f"Bearer {eu['token']}"}
    pid = api.post("/api/partidas", json={"regiao_id": 2, "classe_id": 1, "modo": "MASMORRA"},
                   headers=cab).json()["partida_id"]
    with api.websocket_connect(f"/ws/{pid}") as ws:
        ws.send_json({"token": eu["token"]})
        inicio = ws.receive_json()
        assert inicio["tipo"] == "inicio" and "cartas" not in inicio
        assert (inicio["regiao_id"], inicio["modo"], inicio["andar"], inicio["andares"]) == (2, "MASMORRA", 1, 4)
        assert inicio["mapa"] == partidas.mapa(2, pid) and len(inicio["mapa"]) == 16
        estado = next(m for m in iter(ws.receive_json, None) if m["tipo"] == "estado")
        assert "mao" not in estado and estado["mochila"]["itens"]


def test_lobby_mostra_o_modo_de_cada_partida_aberta():
    eu, outro = _conta(), _conta()
    classico = partidas.criar(eu["jogador"]["id"], 1, 1)
    masmorra = partidas.criar(outro["jogador"]["id"], 1, 1, expedicao.MASMORRA)
    abertas = {p["id"]: p for p in api.get("/api/lobby", headers={"Authorization": f"Bearer {eu['token']}"})
               .json()["partidas"]}
    assert (abertas[classico]["modo"], abertas[classico]["vagas"]) == ("CLASSICO", 4)
    assert (abertas[masmorra]["modo"], abertas[masmorra]["vagas"]) == ("MASMORRA", 8)
    # 1 Guerreiro na masmorra (2 vagas por classe): nenhuma classe cheia é lista vazia, não null
    assert abertas[masmorra]["classes_ocupadas"] == [] and abertas[classico]["classes_ocupadas"] == [1]


def test_mochila_do_acampamento_diz_em_que_partida_ela_esta():
    eu = _conta()
    cab = {"Authorization": f"Bearer {eu['token']}"}
    assert api.get("/api/mochila", headers=cab).json()["em_partida"] is None
    pid = partidas.criar(eu["jogador"]["id"], 1, 1)
    r = api.get("/api/mochila", headers=cab).json()
    assert r["em_partida"] == pid and r["mochila"]["itens"]
    _sql("UPDATE partida SET situacao = 'ABANDONADA', termino = now() WHERE id = %s", (pid,))
    assert api.get("/api/mochila", headers=cab).json()["em_partida"] is None


def test_quem_saiu_da_expedicao_nao_mexe_mais_na_mochila():
    pid, (a, b) = _expedicao(n=2)
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, a))
    _sql("UPDATE participacao SET resultado = 'MORREU' WHERE partida_id = %s AND jogador_id = %s", (pid, a))
    bolso = consultar("SELECT id FROM item WHERE jogador_id = %s AND local = 'MOCHILA' LIMIT 1", (a,))[0]["id"]
    with pytest.raises(RegraErro, match="RN25"):
        mochila.descartar_na_partida(pid, a, bolso)
    assert _p(pid)["situacao"] == "EM_ANDAMENTO"                  # o B segue na expedição


# ================================================================== chefe no estado
def test_chefe_no_estado_tem_o_que_a_barra_e_a_telegrafia_usam():
    pid, (a, b), chefe = _arena(n=2)
    ini = next(i for i in partidas.estado(pid)["inimigos"] if i["id"] == chefe["id"])
    assert (ini["tamanho"], ini["chefe"], ini["sprite"], ini["fase"]) == (2, True, "rei_goblin", 1)
    assert ini["vida_maxima"] == chefe["vida_max"] > 90                   # escalada para 2 jogadores
    assert ini["vulneravel"] == 0 and ini["enterrado"] is False and (ini["x"], ini["y"]) == (chefe["x"], chefe["y"])
    _por(pid, a, (chefe["x"], chefe["y"] + 2))
    _fase(pid)                                                            # telegrafa o golpe forte
    ini = next(i for i in partidas.estado(pid)["inimigos"] if i["id"] == chefe["id"])
    tg = ini["telegrafia"]
    assert tg and tg["ataque"] == ini["ataque"] and tg["tiles"] and "destino" in tg and tg["dano"] > 0


# ================================================================== pegar sem espaço e a rodada que vira sozinha
def test_pegar_sem_espaco_manda_mochila_cheia_so_para_quem_pediu(cena):
    eu = cena.jogador
    while True:
        with transacao() as cur:
            if mochila.guardar(cur, eu, 45, 1, None)[1]:             # lota a mochila de rubis
                break
    x, y = cena.pos((0, 0))
    with transacao() as cur:
        chao.soltar(cur, cena.pid, 46, 1, x, y)                       # cálice (1×2) aos pés
    item = partidas.estado(cena.pid)["chao"]
    # o do tile (o loot do spawn, empurrado para a borda, também pode ter um cálice)
    calice = next(i for i in item if i["carta_id"] == 46 and (i["x"], i["y"]) == (x, y))
    assert mochila.pegar(cena.pid, eu, calice["id"]) == calice
    assert partidas.estado(cena.pid)["chao"] == item                  # nada mudou


def test_rodada_vira_sozinha_quando_todos_os_conectados_estao_congelados():
    a, b = _conta(), _conta()
    pid = partidas.criar(a["jogador"]["id"], 1, 1)
    partidas.entrar(b["jogador"]["id"], pid, 3)
    turno.definir_segundos(pid, 0)                                    # sem timer: antes travava
    ia_ = a["jogador"]["id"]
    with transacao() as cur:
        efeitos.aplicar(cur, pid, efeitos.JOGADOR, ia_, "CONGELADO", 2)

    async def roteiro():
        ws = await _conectar(pid, ia_)                                # B nem conectou
        await salas._salas[pid].tratar(ws, ia_, {"acao": "pronto"})
        fases = ws.do_tipo("fase_inimigos")
        assert [f["rodada"] for f in fases] == [2, 3]                 # a rodada 2 (congelado) virou sozinha
        salas.sair(pid, ws)
        await asyncio.sleep(0.2)
    asyncio.run(roteiro())
    p = _p(pid)
    assert p["rodada"] == 3 and p["fase"] == "JOGADORES"
    assert not consultar("SELECT pronto FROM participacao WHERE partida_id = %s AND jogador_id = %s",
                         (pid, ia_))[0]["pronto"]                     # o gelo passou: a vez é dele


def test_quem_so_assiste_nao_faz_a_rodada_girar():
    pid, (a, b) = _expedicao(n=2)
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, a))
    _sql("UPDATE participacao SET resultado = 'MORREU' WHERE partida_id = %s AND jogador_id = %s", (pid, a))
    assert turno.ninguem_para_jogar(pid, [a]) is False                # só o morto conectado
    _sql("UPDATE participacao SET pronto = true WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    assert turno.ninguem_para_jogar(pid, [a, b]) is True


# ================================================================== abates, ouro e efeito do golpe
def test_golpe_traz_o_efeito_aplicado_e_o_drop_com_icone_e_ouro_creditado(cena):
    dragao = cena.inimigo(8, (1, 0), vida_atual=1)
    cena.inimigo(1, (-5, -5))
    cena.limpar_spawn()
    with transacao() as cur:
        adaga = mochila.guardar(cur, cena.jogador, ADAGA, 1, None)[0][0]
    x, y = cena.pos((1, 0))
    r = partidas.lancar(cena.pid, cena.jogador, adaga, x, y)
    assert r["efeito_aplicado"] == "SANGRAMENTO"
    morte = r["mortes"][0]
    assert morte["inimigo_id"] == dragao and morte["jogador"] == cena.jogador
    assert morte["ouro"] == cena.ini(dragao)["ouro"] > 0                       # o mesmo valor creditado
    assert all(d["icone"] and d["raridade"] for d in morte["drops"])
    ganho = consultar("""SELECT ouro FROM progresso_evento WHERE jogador_id = %s AND inimigo_id = %s""",
                      (cena.jogador, dragao))[0]["ouro"]
    assert ganho == morte["ouro"]


def test_golpe_sem_efeito_nao_pinta_o_numero(cena):
    goblin = cena.inimigo(1, (1, 0))
    cena.inimigo(1, (-5, -5))
    cena.limpar_spawn()
    espada = consultar("SELECT id FROM item WHERE jogador_id = %s AND carta_id = %s", (cena.jogador, ESPADA))[0]["id"]
    r = partidas.lancar(cena.pid, cena.jogador, espada, *cena.pos((1, 0)))
    assert r["efeito"] > 0 and r["efeito_aplicado"] is None and cena.ini(goblin)["vida_atual"] > 0


def test_explosao_do_cogumelo_da_o_abate_a_quem_provocou(cena):
    cogumelo = cena.inimigo(12, (0, 1), ultimo_atacante=cena.jogador)   # alguém já tinha acertado o cogumelo
    goblin = cena.inimigo(1, (1, 1))
    cena.inimigo(1, (-6, -6))
    cena.limpar_spawn()
    with transacao() as cur:
        efeitos.aplicar(cur, cena.pid, "INIMIGO", goblin, "CONGELADO", 3)
    cena.rodada()                                                         # telegrafa
    cena.mover_jogador(cena.jogador, (0, 0))
    r = cena.rodada()                                                     # explode
    assert cena.ini(cogumelo)["vida_atual"] == 0 and cena.ini(goblin)["vida_atual"] == 0
    morte = next(m for m in r["mortes"] if m["inimigo_id"] == goblin)
    assert morte["jogador"] == cena.jogador and morte["ouro"] == cena.ini(goblin)["ouro"]
    assert cena.ini(goblin)["morto_por"] == cena.jogador
    with transacao() as cur:
        assert turno._abates(cur, cena.pid)[cena.jogador] == 1          # o resumo conta o mesmo abate


def test_xama_cura_ate_a_vida_escalada_da_masmorra():
    pid, (a, b) = _expedicao(n=2)
    alvo = consultar("""SELECT i.id, i.vida_max, t.vida_maxima FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                        WHERE i.partida_id = %s AND i.vida_max > t.vida_maxima ORDER BY i.id LIMIT 1""", (pid,))[0]
    _sql("UPDATE inimigo SET vida_atual = %s WHERE id = %s", (alvo["vida_maxima"], alvo["id"]))
    with transacao() as cur:
        item: dict = {}
        partidas._aplicar_cura(cur, pid, ia.AcaoInimigo(alvo["id"], "curar", aliado=alvo["id"], valor=50), item, {})
    assert item["vida"] == alvo["vida_max"]                               # passou da vida do tipo


# ================================================================== resumo da masmorra
def test_resumo_da_masmorra_le_o_resultado_e_os_abates_dos_andares_de_cima():
    pid, (a, b) = _expedicao(n=2)
    inimigo = consultar("""SELECT id, x, y FROM inimigo WHERE partida_id = %s AND NOT oculto ORDER BY id LIMIT 1""",
                        (pid,))[0]
    vizinho = next((inimigo["x"] + dx, inimigo["y"] + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                   if (inimigo["x"] + dx, inimigo["y"] + dy) in expedicao_livres(pid))
    _por(pid, a, vizinho)
    _sql("UPDATE inimigo SET vida_atual = 1 WHERE id = %s", (inimigo["id"],))
    partidas.lancar(pid, a, None, inimigo["x"], inimigo["y"], carta_id=ESPADA)
    _descer_ate(pid, 2)                                                   # o andar 1 (e o corpo) some
    assert not consultar("SELECT 1 FROM inimigo WHERE id = %s", (inimigo["id"],))
    portal = partidas.estado(pid)["extracoes"][0]
    _por(pid, a, tuple(portal))
    expedicao.extrair(pid, a)
    _sql("UPDATE partida SET situacao = 'ABANDONADA', termino = now() WHERE id = %s", (pid,))
    resumo = turno.resumo(pid)
    assert (resumo["modo"], resumo["andar"], resumo["andares"]) == ("MASMORRA", 2, 3)
    jogadores = {j["id"]: j for j in resumo["jogadores"]}
    assert jogadores[a]["resultado"] == "EXTRAIU" and jogadores[b]["resultado"] == "EM_JOGO"
    assert jogadores[a]["abates"] == 1


def expedicao_livres(pid: int) -> set[tuple[int, int]]:
    with transacao() as cur:
        livres = expedicao.transitaveis(cur, _p(pid))
        ocupados = expedicao._ocupados(cur, pid)
    return livres - ocupados


# ================================================================== equilíbrio da Tundra (sim_masmorra.py)
def test_tundra_tem_inimigos_menos_vivos_e_o_4o_andar_nao_cresce_em_quantidade():
    assert expedicao.escala_vida(2, 4) < expedicao.escala_vida(2, 3) == expedicao.escala_vida(2)
    assert masmorra.quantidade_inimigos(4, 4, 2) == masmorra.quantidade_inimigos(4, 3, 2)
    assert masmorra.quantidade_inimigos(4, 2, 2) < masmorra.quantidade_inimigos(4, 3, 2)
    assert masmorra.quantidade_inimigos(1, 3, 2) < masmorra.quantidade_inimigos(3, 3, 2)
