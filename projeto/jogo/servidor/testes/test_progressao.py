"""Progressão e Mercador (pacote P): curva de nível, créditos por gatilho (abate, chefe, vitória,
extração, participação), região bloqueada por nível, vida máxima, livro-caixa com saldo nunca
negativo, estoque do dia determinístico e as transações do Mercador (comprar, vender, melhorar,
ampliar), pelo motor e pelas rotas REST.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta

import bcrypt
import pytest
from fastapi.testclient import TestClient

import main
from motor import contas, mercador, mochila, partidas, progressao, turno
from motor.banco import RegraErro, consultar, transacao

ESPADA, ESCUDO, ARCO, FLECHA, ERVA_VERDE, BOMBA, POCAO = 3, 11, 23, 24, 35, 39, 17
RUBI, MOEDAS = 45, 44
GOBLIN, REI_GOBLIN, COGUMELO = 1, 16, 12
GUERREIRO, CLERIGO = 1, 3
_HASH = bcrypt.hashpw(b"segredo123", bcrypt.gensalt(4)).decode("ascii")
api = TestClient(main.app)


# ------------------------------------------------------------------ ajudantes
def _sql(sql: str, parametros=()) -> list[dict]:
    with transacao() as cur:
        cur.execute(sql, parametros)
        return [dict(r) for r in cur.fetchall()] if cur.description else []


def _novo() -> int:
    sufixo = uuid.uuid4().hex[:8]
    return contas._inserir_conta(f"teste_p{sufixo}", f"teste_p{sufixo}@teste.dev", _HASH)


def _dar_xp(jogador: int, xp: int) -> None:
    """XP de presente (um 'fim de partida' sem partida) para testar o que o nível libera."""
    _sql("INSERT INTO progresso_evento (jogador_id, motivo, xp) VALUES (%s, 'PARTIDA', %s)", (jogador, xp))


def _dar_ouro(jogador: int, ouro: int) -> None:
    _sql("INSERT INTO progresso_evento (jogador_id, motivo, ouro) VALUES (%s, 'PARTIDA', %s)", (jogador, ouro))


def _carteira(jogador: int) -> dict:
    with transacao() as cur:
        return progressao.carteira(cur, jogador)


def _eventos(jogador: int, motivo: str | None = None) -> list[dict]:
    return _sql("""SELECT * FROM progresso_evento WHERE jogador_id = %s AND (%s::text IS NULL OR motivo = %s)
                   ORDER BY id""", (jogador, motivo, motivo))


def _posicao(pid: int, jogador: int) -> tuple[int, int]:
    p = _sql("SELECT x, y FROM participacao WHERE partida_id = %s AND jogador_id = %s", (pid, jogador))[0]
    return p["x"], p["y"]


def _vizinho_livre(pid: int, x: int, y: int) -> tuple[int, int]:
    ocupados = {(r["x"], r["y"]) for r in _sql("""SELECT x, y FROM inimigo WHERE partida_id = %s
                                                  UNION SELECT x, y FROM participacao WHERE partida_id = %s""",
                                               (pid, pid))}
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if (x + dx, y + dy) not in ocupados and 0 <= x + dx < 32 and 0 <= y + dy < 32:
            return x + dx, y + dy
    raise AssertionError("sem vizinho livre")


def _inimigo_ao_lado(pid: int, jogador: int, tipo: int, vida: int) -> tuple[int, int, int]:
    x, y = _vizinho_livre(pid, *_posicao(pid, jogador))
    linha = _sql("""INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual)
                    VALUES (%s, %s, %s, %s, %s) RETURNING id""", (pid, tipo, x, y, vida))
    return linha[0]["id"], x, y


def _golpe(pid: int, jogador: int, x: int, y: int) -> dict:
    _sql("UPDATE participacao SET acoes = 2 WHERE partida_id = %s AND jogador_id = %s", (pid, jogador))
    return partidas.lancar(pid, jogador, None, x, y, carta_id=ESPADA)


def _encerrar(pid: int, situacao: str) -> None:
    _sql("UPDATE partida SET situacao = %s, termino = greatest(now(), inicio) WHERE id = %s", (situacao, pid))


@pytest.fixture(scope="module", autouse=True)
def _limpar():
    yield
    with transacao() as cur:
        cur.execute("""DELETE FROM partida WHERE criada_por IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_p%')""")
        cur.execute("""DELETE FROM usuario WHERE id IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_p%')""")


@pytest.fixture()
def partida() -> tuple[int, int]:
    """Um Guerreiro numa partida da Floresta (com os inimigos do spawn longe dele)."""
    j = _novo()
    return partidas.criar(j, 1, GUERREIRO), j


# ------------------------------------------------------------------ curva (pura e no banco)
@pytest.mark.parametrize("xp, nivel, no_nivel, custo", [
    (0, 1, 0, 100), (99, 1, 99, 100), (100, 2, 0, 200), (299, 2, 199, 200), (300, 3, 0, 300),
    (1000, 5, 0, 500), (2799, 7, 699, 700), (2800, 8, 0, 800),
])
def test_curva_de_nivel(xp, nivel, no_nivel, custo):
    assert progressao.barra(xp) == {"nivel": nivel, "xp": xp, "xp_nivel": no_nivel, "xp_proximo": custo}


def test_vida_maxima_cresce_5_por_nivel_ate_mais_100():
    assert [progressao.vida_maxima(n) for n in (1, 2, 3, 8, 21, 40)] == [100, 105, 110, 135, 200, 200]


def test_curva_do_banco_e_a_mesma_do_python():
    linhas = _sql("""SELECT xp, fn_nivel(xp) AS nivel, fn_vida_maxima(fn_nivel(xp)) AS vida
                     FROM generate_series(0, 12000, 7) xp""")
    for r in linhas:
        nivel = progressao.nivel_por_xp(r["xp"])
        assert (r["nivel"], r["vida"]) == (nivel, progressao.vida_maxima(nivel)), r["xp"]
    fronteiras = _sql("SELECT n, fn_nivel(fn_xp_do_nivel(n)) AS a, fn_nivel(fn_xp_do_nivel(n) - 1) AS b "
                      "FROM generate_series(2, 30) n")
    assert all(r["a"] == r["n"] and r["b"] == r["n"] - 1 for r in fronteiras)


# ------------------------------------------------------------------ região bloqueada e vida máxima
def test_regiao_bloqueada_pelo_nivel_e_liberada_depois():
    j = _novo()
    with pytest.raises(RegraErro, match=r"RN31: Pântano exige nível 3 \(você está no nível 1\)"):
        partidas.criar(j, 2, GUERREIRO)
    assert not _sql("SELECT 1 FROM partida WHERE criada_por = %s", (j,))      # nada ficou pela metade
    with pytest.raises(RegraErro, match="RN31: Tundra exige nível 8"):
        partidas.criar(j, 4, GUERREIRO)
    _dar_xp(j, 300)                                                          # nível 3
    pid = partidas.criar(j, 2, GUERREIRO)
    eu = _sql("SELECT vida, vida_max FROM participacao WHERE partida_id = %s", (pid,))[0]
    assert eu == {"vida": 110, "vida_max": 110}
    regioes = {r["id"]: r["liberada"] for r in progressao.progresso(j)["regioes"]}
    assert regioes == {1: True, 2: True, 3: False, 4: False}


def test_entrar_na_partida_de_outro_tambem_respeita_o_nivel():
    dono, novato = _novo(), _novo()
    _dar_xp(dono, 1000)                                                      # nível 5: Deserto
    pid = partidas.criar(dono, 3, GUERREIRO)
    with pytest.raises(RegraErro, match="RN31: Deserto exige nível 5"):
        partidas.entrar(novato, pid, CLERIGO)


def test_vida_nunca_passa_da_maxima_e_cura_nao_tira_vida():
    j = _novo()
    _dar_xp(j, 300)                                                          # vida máxima 110
    pid = partidas.criar(j, 1, GUERREIRO)
    x, y = _posicao(pid, j)
    r = partidas.lancar(pid, j, None, x, y, carta_id=ERVA_VERDE)            # cheio de vida: a cura não fere
    assert r["efeito"] == 0
    assert _sql("SELECT vida FROM participacao WHERE partida_id = %s", (pid,))[0]["vida"] == 110
    _sql("UPDATE participacao SET vida = 200 WHERE partida_id = %s", (pid,))
    assert _sql("SELECT vida FROM participacao WHERE partida_id = %s", (pid,))[0]["vida"] == 110
    with pytest.raises(RegraErro) as erro:
        _sql("UPDATE participacao SET vida_max = 300 WHERE partida_id = %s", (pid,))
    assert erro.value.restricao == "ck_participacao_vida_max"


# ------------------------------------------------------------------ créditos por abate
def test_abate_credita_xp_e_o_ouro_do_drop_a_quem_matou(partida):
    pid, j = partida
    antes = _carteira(j)
    inimigo, x, y = _inimigo_ao_lado(pid, j, GOBLIN, 1)
    _golpe(pid, j, x, y)
    abate = _eventos(j, "ABATE")
    morto = _sql("SELECT ouro, ultimo_atacante FROM inimigo WHERE id = %s", (inimigo,))[0]
    assert len(abate) == 1 and abate[0]["inimigo_id"] == inimigo and abate[0]["partida_id"] == pid
    assert abate[0]["xp"] == 10 and 1 <= abate[0]["ouro"] <= 4 and abate[0]["ouro"] == morto["ouro"]
    assert morto["ultimo_atacante"] == j
    assert _carteira(j) == {"xp": antes["xp"] + 10, "ouro": antes["ouro"] + abate[0]["ouro"]}


def test_ouro_do_drop_e_deterministico_e_fica_na_faixa():
    valores = _sql("""SELECT fn_ouro_do_abate(7, n, 2, 5) AS a, fn_ouro_do_abate(7, n, 2, 5) AS b
                      FROM generate_series(1, 400) n""")
    assert all(v["a"] == v["b"] for v in valores)
    assert {v["a"] for v in valores} == {2, 3, 4, 5}


def test_morte_por_efeito_vai_para_o_ultimo_que_bateu(partida):
    pid, j = partida
    inimigo, x, y = _inimigo_ao_lado(pid, j, GOBLIN, 9)
    _golpe(pid, j, x, y)                                                     # 3 + 2 do Guerreiro: sobra 4
    assert not _eventos(j, "ABATE")
    _sql("UPDATE inimigo SET vida_atual = 0 WHERE id = %s", (inimigo,))      # o veneno termina o serviço
    assert [e["inimigo_id"] for e in _eventos(j, "ABATE")] == [inimigo]


def test_explosao_e_inimigo_sem_atacante_nao_dao_credito(partida):
    pid, j = partida
    cogumelo, x, y = _inimigo_ao_lado(pid, j, COGUMELO, 6)
    _golpe(pid, j, x, y)                                                     # ferido pelo jogador…
    _sql("UPDATE inimigo SET vida_atual = 0, drop_feito = true WHERE id = %s", (cogumelo,))   # …mas explodiu
    sozinho, _, _ = _inimigo_ao_lado(pid, j, GOBLIN, 5)
    _sql("UPDATE inimigo SET vida_atual = 0 WHERE id = %s", (sozinho,))      # ninguém bateu nele
    assert not _eventos(j, "ABATE")


def test_chefe_vale_para_o_grupo_e_o_ouro_e_de_quem_matou(partida):
    pid, j = partida
    aliado, caido = _novo(), _novo()
    partidas.entrar(aliado, pid, CLERIGO)
    partidas.entrar(caido, pid, 4)
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, caido))
    chefe, x, y = _inimigo_ao_lado(pid, j, REI_GOBLIN, 2)
    _golpe(pid, j, x, y)
    meu, dele = _eventos(j, "CHEFE"), _eventos(aliado, "CHEFE")
    assert [e["xp"] for e in meu] == [200] and [e["xp"] for e in dele] == [200]
    assert 50 <= meu[0]["ouro"] <= 90 and dele[0]["ouro"] == 0
    assert not _eventos(caido, "CHEFE")                                      # caído não leva


# ------------------------------------------------------------------ fim de partida e extração
def test_vitoria_paga_quem_ficou_de_pe_e_participacao_aos_caidos(partida):
    pid, j = partida
    caido = _novo()
    partidas.entrar(caido, pid, CLERIGO)
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, caido))
    _encerrar(pid, "VITORIA")
    assert [(e["motivo"], e["xp"], e["ouro"]) for e in _eventos(j)] == [("VITORIA", 80, 20)]
    assert [(e["motivo"], e["xp"], e["ouro"]) for e in _eventos(caido)] == [("PARTIDA", 15, 0)]
    resumo = {r["id"]: r for r in turno.resumo(pid)["jogadores"]}
    assert (resumo[j]["xp"], resumo[j]["ouro"], resumo[caido]["xp"]) == (80, 20, 15)


def test_derrota_da_participacao_e_abandono_nao_paga():
    a, b = _novo(), _novo()
    derrota, abandono = partidas.criar(a, 1, GUERREIRO), partidas.criar(b, 1, GUERREIRO)
    _encerrar(derrota, "DERROTA")
    _encerrar(abandono, "ABANDONADA")
    assert [(e["motivo"], e["xp"]) for e in _eventos(a)] == [("PARTIDA", 15)]
    assert _eventos(b) == []


def test_extracao_credita_uma_vez_e_substitui_a_vitoria(partida):
    pid, j = partida
    assert consultar("SELECT fn_creditar_extracao(%s, %s) AS ok", (pid, j))[0]["ok"] is True
    with transacao() as cur:
        assert progressao.creditar_extracao(cur, pid, j) is False            # não paga duas vezes
    _encerrar(pid, "VITORIA")
    assert [(e["motivo"], e["xp"], e["ouro"]) for e in _eventos(j)] == [("EXTRACAO", 100, 30)]


def test_abate_e_fim_aparecem_juntos_no_resumo(partida):
    pid, j = partida
    _, x, y = _inimigo_ao_lado(pid, j, GOBLIN, 1)
    _golpe(pid, j, x, y)
    _encerrar(pid, "DERROTA")
    eu = turno.resumo(pid)["jogadores"][0]
    abate = _eventos(j, "ABATE")[0]
    assert (eu["xp"], eu["ouro"]) == (10 + 15, abate["ouro"])


# ------------------------------------------------------------------ saldo nunca negativo
def test_saldo_nunca_fica_negativo():
    j = _novo()
    _dar_ouro(j, 0)                                                          # abre a carteira (50)
    with pytest.raises(RegraErro, match="RN30: ouro insuficiente: custa 51, você tem 50"):
        _sql("INSERT INTO progresso_evento (jogador_id, motivo, ouro) VALUES (%s, 'PARTIDA', -51)", (j,))
    with pytest.raises(RegraErro) as ouro:
        _sql("UPDATE progresso SET ouro = -1 WHERE jogador_id = %s", (j,))
    assert ouro.value.restricao == "ck_progresso_ouro_rn30"
    with pytest.raises(RegraErro) as xp:
        _sql("INSERT INTO progresso_evento (jogador_id, motivo, xp) VALUES (%s, 'PARTIDA', -5)", (j,))
    assert xp.value.restricao == "ck_progresso_evento_xp"
    assert _carteira(j) == {"xp": 0, "ouro": 50}


def test_carteira_nasce_com_a_bolsa_inicial():
    j = _novo()
    assert progressao.progresso(j)["ouro"] == progressao.OURO_INICIAL
    assert _sql("SELECT 1 FROM progresso WHERE jogador_id = %s", (j,)) == []   # só nasce no 1º evento


# ------------------------------------------------------------------ estoque do dia
def test_estoque_do_dia_e_deterministico_e_muda_com_a_data():
    dias = [date(2026, 10, 1) + timedelta(days=i) for i in range(10)]
    estoques = [tuple(r["carta_id"] for r in _sql("SELECT * FROM fn_estoque_mercador(%s)", (d,))) for d in dias]
    assert estoques[0] == tuple(r["carta_id"] for r in _sql("SELECT * FROM fn_estoque_mercador(%s)", (dias[0],)))
    assert len(set(estoques)) >= 8                                           # muda de um dia para o outro
    for d, e in zip(dias, estoques):
        assert len(e) == len(set(e)) == 8 and FLECHA in e and ERVA_VERDE in e, d
        linhas = _sql("""SELECT e.*, c.tipo_item, c.preco AS cheio FROM fn_estoque_mercador(%s) e
                         JOIN carta c ON c.id = e.carta_id""", (d,))
        assert all(l["tipo_item"] != "TESOURO" for l in linhas)
        assert sum(l["oferta"] for l in linhas) <= 1
        for l in linhas:
            assert l["preco"] == ((l["cheio"] * 3 + 3) // 4 if l["oferta"] else l["cheio"])
        assert next(l["lote"] for l in linhas if l["carta_id"] == FLECHA) == 6


# ------------------------------------------------------------------ Mercador
def _item(jogador: int, carta: int, local: str = "MOCHILA") -> dict | None:
    with transacao() as cur:
        lista = mochila.itens(cur, "i.jogador_id = %s AND i.local = %s AND i.carta_id = %s", (jogador, local, carta))
    return lista[0] if lista else None


def _quantidade(jogador: int, carta: int) -> int:
    return _sql("SELECT coalesce(sum(quantidade), 0)::int AS q FROM item WHERE jogador_id = %s AND carta_id = %s",
                (jogador, carta))[0]["q"]


def test_ver_o_mercador_traz_estoque_precos_ampliacoes_e_mochila():
    j = _novo()
    m = mercador.ver(j)
    assert m["ouro"] == 50 and m["progresso"]["nivel"] == 1 and m["em_partida"] is False
    assert len(m["estoque"]) == 8 and {"lote", "preco", "oferta", "icone", "largura"} <= set(m["estoque"][0])
    assert m["dia"] == consultar("SELECT fn_dia_mercador()::text AS d")[0]["d"]
    espada = _item(j, ESPADA)
    preco = next(p for p in m["precos"] if p["item_id"] == espada["id"])
    assert preco == {"item_id": espada["id"], "venda": 5, "melhoria": 62}
    amp = {a["tipo"]: a for a in m["ampliacoes"]}
    assert amp["MOCHILA"] == {"tipo": "MOCHILA", "atual": "6×4", "proxima": "7×5", "custo": 300,
                              "nivel_minimo": 2, "liberada": False}
    assert amp["BOLSO"]["proxima"] == "sim" and amp["BAU"]["proxima"] == "60"
    assert m["mochila"]["mochila"]["largura"] == 6


def test_comprar_do_estoque_paga_o_preco_do_banco_e_guarda_na_mochila():
    j = _novo()
    antes = _quantidade(j, FLECHA)
    r = mercador.comprar(j, FLECHA)
    assert r["transacao"] == {"motivo": "COMPRA", "ouro": -10, "carta": "Flecha", "quantidade": 6, "destino": "mochila"}
    assert r["ouro"] == 40 and _quantidade(j, FLECHA) == antes + 6
    assert _eventos(j, "COMPRA")[0]["ouro"] == -10


def test_comprar_fora_do_estoque_ou_sem_ouro_e_recusado():
    j = _novo()
    with pytest.raises(RegraErro, match="RN33: o Mercador não tem esse item hoje"):
        mercador.comprar(j, RUBI)                                            # tesouro nunca está à venda
    caro = _sql("SELECT carta_id, preco FROM fn_estoque_mercador(fn_dia_mercador()) ORDER BY preco DESC LIMIT 1")[0]
    if caro["preco"] > 50:
        with pytest.raises(RegraErro, match="RN30: ouro insuficiente"):
            mercador.comprar(j, caro["carta_id"])
    assert _carteira(j)["ouro"] == 50 and not _eventos(j)


def test_compra_que_nao_cabe_na_mochila_vai_para_o_bau():
    j = _novo()
    _dar_ouro(j, 100)
    with transacao() as cur:                                 # completa as flechas e enche o resto de pólvora
        mochila.guardar(cur, j, FLECHA, 2, None)
        mochila.guardar(cur, j, 40, 6 * 4 * 5, None)
    r = mercador.comprar(j, FLECHA)
    assert r["transacao"]["destino"] == "baú"
    assert _item(j, FLECHA, "BAU")["quantidade"] == 6


def test_vender_metade_do_preco_tesouro_cheio_e_parcial():
    j = _novo()
    with transacao() as cur:
        mochila.guardar(cur, j, RUBI, 1, None)
        mochila.guardar(cur, j, MOEDAS, 4, None)
    rubi, moedas, flechas = _item(j, RUBI), _item(j, MOEDAS), _item(j, FLECHA)
    assert mercador.vender(j, rubi["id"])["transacao"]["ouro"] == 120        # tesouro: preço cheio
    assert mercador.vender(j, moedas["id"], 3)["transacao"]["ouro"] == 15
    assert _item(j, MOEDAS)["quantidade"] == 1
    assert mercador.vender(j, flechas["id"])["transacao"]["ouro"] == 8       # 10 flechas: 10·10/(2·6)
    escudo = _item(j, ESCUDO)
    r = mercador.vender(j, escudo["id"])
    assert r["transacao"]["ouro"] == 5 and _item(j, ESCUDO) is None
    assert r["ouro"] == 50 + 120 + 15 + 8 + 5
    with pytest.raises(RegraErro, match="não está com você"):
        mercador.vender(j, escudo["id"])
    with pytest.raises(RegraErro, match="Quantidade inválida"):
        mercador.vender(j, _item(j, MOEDAS)["id"], 5)


def test_nao_vende_item_de_outro_jogador_nem_loot_em_risco():
    dono, ladrao = _novo(), _novo()
    espada = _item(dono, ESPADA)
    with pytest.raises(RegraErro, match="não está com você"):
        mercador.vender(ladrao, espada["id"])
    with pytest.raises(RegraErro, match="RN33: esse item não está com você"):
        _sql("INSERT INTO progresso_evento (jogador_id, motivo, item_id, quantidade) VALUES (%s, 'VENDA', %s, 1)",
             (ladrao, espada["id"]))


def test_melhorar_arma_ate_o_nivel_5_com_preco_crescente():
    j = _novo()
    _dar_ouro(j, 2000)
    espada = _item(j, ESPADA)
    custos = []
    for nivel in range(1, 6):
        r = mercador.melhorar(j, espada["id"])
        assert r["transacao"]["nivel"] == nivel
        custos.append(-r["transacao"]["ouro"])
    assert custos == [62, 124, 206, 308, 460] and custos == sorted(custos)
    assert _item(j, ESPADA)["nivel"] == 5
    with pytest.raises(RegraErro, match="RN33: \"Golpe de Espada\" já está no nível máximo"):
        mercador.melhorar(j, espada["id"])
    with pytest.raises(RegraErro, match="RN33: só armas e escudos"):
        mercador.melhorar(j, _item(j, ERVA_VERDE)["id"])
    preco = next(p for p in mercador.ver(j)["precos"] if p["item_id"] == espada["id"])
    assert preco["melhoria"] is None and preco["venda"] == 5 + sum(custos) // 2   # devolve metade do investido


def test_nivel_do_item_soma_no_dano_da_jogada(partida):
    pid, j = partida
    _dar_ouro(j, 500)
    _sql("UPDATE partida SET situacao = 'ABANDONADA', termino = now() WHERE id = %s", (pid,))
    mercador.melhorar(j, _item(j, ESPADA)["id"])
    mercador.melhorar(j, _item(j, ESPADA)["id"])
    nova = partidas.criar(j, 1, GUERREIRO)
    _, x, y = _inimigo_ao_lado(nova, j, REI_GOBLIN, 90)
    assert _golpe(nova, j, x, y)["efeito"] == 3 + 2 + 2                      # espada + Guerreiro + nível 2


def test_ampliar_mochila_bau_e_bolso():
    j = _novo()
    _dar_ouro(j, 5000)
    with pytest.raises(RegraErro, match="RN33: essa ampliação exige nível 2"):
        mercador.ampliar(j, "MOCHILA")
    _dar_xp(j, 2800)                                                         # nível 8
    for largura, altura, custo in ((7, 5, 300), (8, 6, 800), (9, 7, 1600)):
        r = mercador.ampliar(j, "MOCHILA")
        assert r["transacao"]["ouro"] == -custo
        assert (r["mochila"]["mochila"]["largura"], r["mochila"]["mochila"]["altura"]) == (largura, altura)
    with pytest.raises(RegraErro, match="RN33: não há mais o que ampliar"):
        mercador.ampliar(j, "MOCHILA")
    r = mercador.ampliar(j, "BAU")
    assert r["mochila"]["bau_capacidade"] == 60 and r["transacao"]["ouro"] == -150
    r = mercador.ampliar(j, "BOLSO")
    assert r["mochila"]["tem_bolso"] is True
    with pytest.raises(RegraErro, match="RN33"):
        mercador.ampliar(j, "BOLSO")
    assert r["ouro"] == 50 + 5000 - 300 - 800 - 1600 - 150 - 400


def test_mercador_nao_atende_durante_a_partida(partida):
    pid, j = partida
    assert mercador.ver(j)["em_partida"] is True
    with pytest.raises(RegraErro, match="RN32: o Mercador não atende no meio da expedição"):
        mercador.comprar(j, ERVA_VERDE)
    with pytest.raises(RegraErro, match="RN32"):
        mercador.vender(j, _item(j, ESPADA)["id"])
    _encerrar(pid, "ABANDONADA")
    assert mercador.comprar(j, ERVA_VERDE)["transacao"]["ouro"] == -10


# ------------------------------------------------------------------ rotas
def test_rotas_de_progresso_e_mercador():
    conta = contas.cadastrar(f"teste_p{uuid.uuid4().hex[:8]}", f"r{uuid.uuid4().hex[:8]}@teste.dev", "segredo123")
    cab = {"Authorization": f"Bearer {conta['token']}"}
    assert api.get("/api/progresso").status_code == 400                     # sem sessão
    p = api.get("/api/progresso", headers=cab).json()
    assert {k: p[k] for k in ("nivel", "xp", "xp_nivel", "xp_proximo", "ouro")} == \
        {"nivel": 1, "xp": 0, "xp_nivel": 0, "xp_proximo": 100, "ouro": 50}
    assert p["vida_max"] == 100 and len(p["regioes"]) >= 4
    m = api.get("/api/mercador", headers=cab).json()
    assert len(m["estoque"]) == 8
    r = api.post("/api/mercador/comprar", json={"carta": ERVA_VERDE}, headers=cab)
    assert r.status_code == 200 and r.json()["ouro"] == 40 and r.json()["transacao"]["motivo"] == "COMPRA"
    espada = next(i for i in r.json()["mochila"]["mochila"]["itens"] if i["carta_id"] == ESPADA)
    r = api.post("/api/mercador/vender", json={"item": espada["id"]}, headers=cab)
    assert r.status_code == 200 and r.json()["ouro"] == 45
    r = api.post("/api/mercador/melhorar", json={"item": _item(conta["jogador"]["id"], ARCO)["id"]}, headers=cab)
    assert r.status_code == 400 and r.json()["erro"].startswith("RN30")
    r = api.post("/api/mercador/ampliar", json={"tipo": "BAU"}, headers=cab)
    assert r.status_code == 400 and r.json()["erro"].startswith("RN30")
    assert api.post("/api/mercador/ampliar", json={"tipo": "CARROCA"}, headers=cab).status_code == 422
    assert api.post("/api/mercador/vender", json={"item": espada["id"], "quantidade": 0}, headers=cab).status_code == 422
    assert api.get("/api/perfil", headers=cab).json()["progresso"] == {
        "nivel": 1, "xp": 0, "xp_nivel": 0, "xp_proximo": 100, "provisorio": False}
