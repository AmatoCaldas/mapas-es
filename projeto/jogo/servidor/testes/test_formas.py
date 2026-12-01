"""Formas de Tetris na mochila (v3, pacote S2): geometria pura (motor/formas.py), as regras do banco
(sql/20_formas.sql: RN19 por célula, RN20 por célula, bolso de 1 célula, rotação e compatibilidade
com `girado`), o encaixe automático com rotação, o JSON do Item e a reacomodação quando a forma de
uma carta muda — inclusive a migração por cima de mochilas reais da v2.

A migração de ponta a ponta (banco novo com 01–19, mochilas da v2, aplica o 20) cria e apaga um
banco `<PGDATABASE>_v2`; roda só com MAPAS_TESTE_MIGRACAO=1.
"""
from __future__ import annotations

import os
import re

import psycopg2
import psycopg2.extras
import pytest

import migrar
from motor import formas, mochila
from motor.banco import RegraErro, transacao
from testes.test_mochila import (A_POS, ESCUDO, ESPADA, RUBI, _cab, _da_carta, _dar, _esvaziar, _id, _itens,  # noqa: F401
                                 _por, _sql, arena, jogador)
from testes.test_partida import _WS, _ler_ate, cliente

MACHADO, MARTELO, LANCA, ADAGA, LAMINA_REI = 32, 5, 31, 7, 34
CARTA_TESTE = 990                       # carta só destes testes (tesouro, forma mexida à vontade)

# seção 5 do contrato: as formas dos itens 1–47
CATALOGO = {
    1: "#", 2: "#", 3: "#/#/#", 4: "#", 5: "###/.#.", 6: "#", 7: "#/#", 8: "#", 9: "#", 10: "#./##/#.",
    11: "##/##", 12: "#", 13: "#", 14: "##/##/##", 15: "#/#", 16: ".#./###/.#.", 17: "#/#", 18: "#",
    19: "#", 20: "#", 21: "##/#.", 22: "#", 23: "#/#/#", 24: "#", 25: "#", 26: "#", 27: "###/.#.",
    28: "#", 29: "#/#/#/#", 30: "#", 31: "#/#/#/#", 32: "#./##", 33: "##/##/##", 34: "###/.#./.#.",
    35: "#", 36: "#", 37: "#", 38: "#", 39: "#", 40: "#", 41: "#", 42: "#/#", 43: "#.#/###", 44: "#",
    45: "#", 46: "###/.#.", 47: "#.#/###",
}


# ================================================================== geometria pura
def test_rotacao_do_l_e_do_t_no_sentido_horario():
    # L de 3 (Machado): cada passo gira 90° horário — (x, y) numa caixa L×A vira (A−1−y, x)
    assert [formas.para_texto(formas.girar("#./##", r)) for r in range(4)] == ["#./##", "##/#.", "##/.#", ".#/##"]
    # T de 4 (Martelo, Besta, Cálice)
    assert [formas.para_texto(formas.girar("###/.#.", r)) for r in range(4)] == \
        ["###/.#.", ".#/##/.#", ".#./###", "#./##/#."]
    assert formas.girar_passo({(0, 0), (0, 1), (1, 1)}, 2) == {(1, 0), (0, 0), (0, 1)}
    assert formas.dimensoes("###/.#.", 1) == (2, 3) and formas.dimensoes("###/.#.", 2) == (3, 2)


@pytest.mark.parametrize("carta,forma", sorted(CATALOGO.items()))
def test_formas_do_catalogo_giram_sem_perder_celula(carta, forma):
    formas.validar(forma)
    n = formas.tamanho(forma)
    largura, altura = formas.dimensoes(forma)
    assert min(largura, altura) <= 3 and max(largura, altura) <= formas.LADO_MAXIMO   # cabe na mochila 4×3
    for r in formas.ROTACOES:
        desenho = formas.girar(forma, r)
        assert len(desenho) == n and formas.normalizar(desenho) == desenho          # encostado no canto
        assert (max(x for x, _ in desenho) + 1, max(y for _, y in desenho) + 1) == formas.dimensoes(forma, r)
    # 4 passos voltam ao começo
    volta = formas.celulas_da_forma(forma)
    for _ in range(4):
        volta = formas.normalizar(formas.girar_passo(volta, max(y for _, y in volta) + 1))
    assert volta == formas.celulas_da_forma(forma)


def test_rotacoes_distintas_e_tamanho():
    assert formas.rotacoes_distintas("#") == (0,)
    assert formas.rotacoes_distintas("##/##") == (0,)
    assert formas.rotacoes_distintas("#/#/#/#") == (0, 1)
    assert formas.rotacoes_distintas(".#./###/.#.") == (0,)                      # Égide: cruz
    assert formas.rotacoes_distintas("#./##") == (0, 1, 2, 3)
    assert formas.rotacoes_distintas("#.#/###") == (0, 1, 2, 3)                  # Coroa/Garra: U
    assert formas.tamanho("###/.#./.#.") == 5 and formas.tamanho("#.#/.#.") == 3


def test_celulas_absolutas_partem_do_canto_da_caixa_girada():
    assert formas.celulas_absolutas("#./##", 0, 2, 1) == {(2, 1), (2, 2), (3, 2)}
    assert formas.celulas_absolutas("#./##", 1, 2, 1) == {(2, 1), (3, 1), (2, 2)}
    assert formas.celulas_absolutas("#/#/#/#", 1, 0, 3) == {(0, 3), (1, 3), (2, 3), (3, 3)}
    assert formas.retangulo(2, 3) == "##/##/##" and formas.para_texto({(5, 5), (6, 6)}) == "#./.#"


def test_formas_invalidas_sao_recusadas():
    for ruim in ("", "#/##", "..#", "#./..", "x", "#//#", ".#/.#", "#" * 41, None):
        with pytest.raises(ValueError):
            formas.validar(ruim)
    with pytest.raises(ValueError):
        formas.girar("#./##", 4)


def test_colisao_l_com_l_encaixa_onde_as_caixas_se_cruzam():
    primeiro = formas.celulas_absolutas("#./##", 0, 0, 0)          # (0,0) (0,1) (1,1)
    segundo = formas.celulas_absolutas("#./##", 2, 1, 0)           # ##/.# em (1,0): (1,0) (2,0) (2,1)
    assert not formas.colide(primeiro, segundo)                   # as caixas 2×2 se cruzam na coluna 1
    assert formas.cabe((6, 4), set(primeiro), "#./##", 2, 1, 0)
    assert not formas.cabe((6, 4), set(primeiro), "#./##", 0, 1, 0)
    assert formas.colide(primeiro, formas.celulas_absolutas("#", 0, 1, 1))


def test_fora_da_grade():
    assert formas.dentro((6, 4), formas.celulas_absolutas("#/#/#/#", 0, 5, 0))
    assert not formas.dentro((6, 4), formas.celulas_absolutas("#/#/#/#", 0, 5, 1))
    assert not formas.dentro((6, 4), formas.celulas_absolutas("###/.#.", 0, 4, 0))
    assert not formas.cabe((6, 4), set(), "#", 0, -1, 0)


def test_encaixe_automatico_usa_a_rotacao():
    # I de 4 numa mochila de 3 linhas: só deitado
    assert formas.encaixar((4, 3), set(), "#/#/#/#") == (0, 0, 1)
    # só sobra a última linha (6×1): a espada vai deitada
    cheia = {(x, y) for x in range(6) for y in range(3)}
    assert formas.encaixar((6, 4), cheia, "#/#/#") == (0, 3, 1)
    # buraco em L virado (##/.#) no canto: o machado só entra na rotação 2
    buraco = {(4, 0), (5, 0), (5, 1)}
    resto = {(x, y) for x in range(6) for y in range(4)} - buraco
    assert formas.encaixar((6, 4), resto, "#./##") == (4, 0, 2)
    assert formas.encaixar((6, 4), resto | {(5, 1)}, "#./##") is None
    # quadrado não tenta rotação à toa; prefere a rotação 0
    assert formas.encaixar((6, 4), set(), "##/##") == (0, 0, 0)
    assert formas.encaixar((6, 4), {(0, 0)}, "#") == (1, 0, 0)


# ================================================================== banco: catálogo e geometria
def test_catalogo_tem_as_formas_da_v3_e_largura_altura_derivadas():
    cartas = {c["id"]: c for c in cliente.get("/api/catalogo/itens").json()["cartas"]}
    for carta, forma in CATALOGO.items():
        assert cartas[carta]["forma"] == forma, carta
        assert (cartas[carta]["largura"], cartas[carta]["altura"]) == formas.dimensoes(forma), carta


def test_banco_e_python_giram_igual():
    linhas = _sql("""SELECT k.forma, r, array_agg(ARRAY[c.cx, c.cy]) AS celulas
                     FROM (SELECT DISTINCT forma FROM carta) k, generate_series(0, 3) r,
                          LATERAL fn_forma_celulas(k.forma, r) c
                     GROUP BY k.forma, r""")
    assert len(linhas) == 4 * len({c["forma"] for c in _sql("SELECT forma FROM carta")})
    for linha in linhas:
        assert {tuple(c) for c in linha["celulas"]} == formas.girar(linha["forma"], linha["r"]), linha


def test_banco_recusa_forma_invalida_e_deriva_largura_altura():
    with pytest.raises(RegraErro):
        _sql("UPDATE carta SET forma = '#/##' WHERE id = %s", (RUBI,))
    with pytest.raises(RegraErro):
        _sql("UPDATE carta SET forma = '#/#/#/#/#' WHERE id = %s", (RUBI,))     # não cabe na mochila 4×3
    assert _sql("SELECT forma, largura, altura FROM carta WHERE id = %s", (LAMINA_REI,))[0] == \
        {"forma": "###/.#./.#.", "largura": 3, "altura": 3}
    validas = _sql("SELECT fn_forma_valida('#./##') AS a, fn_forma_valida('..#') AS b, fn_forma_valida(NULL) AS c")
    assert validas == [{"a": True, "b": False, "c": False}]


# ================================================================== banco: regras por célula
def test_rn19_por_celula_l_com_l_encaixa(jogador):
    eu = _id(jogador)
    _esvaziar(eu)
    _sql("INSERT INTO item (carta_id, jogador_id, local, x, y, rotacao) VALUES (%s, %s, 'MOCHILA', 0, 0, 0)",
         (MACHADO, eu))
    _sql("INSERT INTO item (carta_id, jogador_id, local, x, y, rotacao) VALUES (%s, %s, 'MOCHILA', 1, 0, 2)",
         (MACHADO, eu))                                          # caixas se cruzam, células não
    with pytest.raises(RegraErro, match="RN19") as erro:
        _sql("INSERT INTO item (carta_id, jogador_id, local, x, y) VALUES (%s, %s, 'MOCHILA', 1, 1)", (RUBI, eu))
    assert erro.value.restricao == "pk_item_celula"
    assert _sql("SELECT count(*) AS n FROM item_celula WHERE jogador_id = %s", (eu,))[0]["n"] == 6
    # os dois L fecham um retângulo 3×2 sem sobra (com caixas, só caberia um)
    celulas = sorted(c for i in _itens(eu) for c in map(tuple, i["celulas"]))
    assert celulas == sorted((x, y) for x in range(3) for y in range(2))
    _sql("INSERT INTO item (carta_id, jogador_id, local, x, y) VALUES (%s, %s, 'MOCHILA', 3, 0)", (RUBI, eu))


def test_rn20_por_celula_e_rotacao_valida(jogador):
    eu = _id(jogador)
    _esvaziar(eu)
    with pytest.raises(RegraErro, match="RN20"):                 # T em pé (1 col × 3) a partir de (5,0): sai
        _sql("INSERT INTO item (carta_id, jogador_id, local, x, y, rotacao) VALUES (%s, %s, 'MOCHILA', 5, 0, 1)",
             (MARTELO, eu))
    with pytest.raises(RegraErro, match="RN20"):                 # deitado (3×2) a partir de (4,0): sai
        _sql("INSERT INTO item (carta_id, jogador_id, local, x, y) VALUES (%s, %s, 'MOCHILA', 4, 0)", (MARTELO, eu))
    with pytest.raises(RegraErro):
        _sql("INSERT INTO item (carta_id, jogador_id, local, x, y, rotacao) VALUES (%s, %s, 'MOCHILA', 0, 0, 4)",
             (MARTELO, eu))
    _sql("INSERT INTO item (carta_id, jogador_id, local, x, y, rotacao) VALUES (%s, %s, 'MOCHILA', 4, 0, 1)",
         (MARTELO, eu))
    martelo = _da_carta(eu, MARTELO)
    assert martelo["celulas"] == [[5, 0], [4, 1], [5, 1], [5, 2]] and martelo["girado"] is True
    with pytest.raises(RegraErro, match="RN20"):                 # a grade não encolhe por cima de célula
        _sql("UPDATE mochila SET largura = 5 WHERE jogador_id = %s", (eu,))
    _sql("UPDATE mochila SET altura = 3 WHERE jogador_id = %s", (eu,))      # (5,2) é a última célula


def test_girado_da_v2_continua_valendo_como_rotacao_1(jogador):
    eu = _id(jogador)
    _esvaziar(eu)
    _sql("INSERT INTO item (carta_id, jogador_id, local, x, y, girado) VALUES (%s, %s, 'MOCHILA', 0, 3, true)",
         (ESPADA, eu))
    espada = _da_carta(eu, ESPADA)
    assert (espada["rotacao"], espada["girado"], espada["celulas"]) == (1, True, [[0, 3], [1, 3], [2, 3]])
    _sql("UPDATE item SET x = 0, y = 0, girado = false WHERE id = %s", (espada["id"],))   # quem escreve girado
    assert (_por(espada["id"])["rotacao"], _por(espada["id"])["celulas"]) == (0, [[0, 0], [0, 1], [0, 2]])
    _sql("UPDATE item SET rotacao = 3 WHERE id = %s", (espada["id"],))
    assert _por(espada["id"])["girado"] is True
    _sql("UPDATE item SET local = 'BAU' WHERE id = %s", (espada["id"],))                  # fora da grade não gira
    assert (_por(espada["id"])["rotacao"], _por(espada["id"])["celulas"]) == (0, [])
    assert not _sql("SELECT 1 FROM item_celula WHERE item_id = %s", (espada["id"],))


def test_bolso_so_aceita_item_de_uma_celula(jogador):
    eu = _id(jogador)
    _sql("UPDATE mochila SET bolso = true WHERE jogador_id = %s", (eu,))
    adaga = _dar(eu, ADAGA)                                      # #/# — 2 células
    with pytest.raises(RegraErro, match="RN20: no bolso seguro só cabe item de 1 célula"):
        mochila.mover_fora(eu, adaga, "BOLSO", None, None)
    rubi = _dar(eu, RUBI)
    estado = mochila.mover_fora(eu, rubi, "BOLSO", None, None)
    assert estado["bolso"]["id"] == rubi and estado["bolso"]["celulas"] == []
    assert not _sql("SELECT 1 FROM item_celula WHERE item_id = %s", (rubi,)) and estado["tem_bolso"] is True


# ================================================================== motor: encaixe, mover, girar
def test_guardar_encaixa_usando_rotacao(jogador):
    eu = _id(jogador)
    _esvaziar(eu)
    with transacao() as cur:                                     # 3 primeiras linhas cheias
        for _ in range(18):
            mochila.guardar(cur, eu, RUBI, 1, None)
    lanca = _dar(eu, LANCA)                                      # I de 4: só deitada na última linha
    item = _por(lanca)
    assert (item["x"], item["y"], item["rotacao"]) == (0, 3, 1)
    assert item["celulas"] == [[0, 3], [1, 3], [2, 3], [3, 3]]
    with transacao() as cur:
        assert mochila.guardar(cur, eu, MACHADO, 1, None) == ([], 1)   # L não cabe em 2 células soltas


def test_mover_com_rotacao_e_encaixe_automatico_nas_4_rotacoes(jogador):
    eu = _id(jogador)
    _esvaziar(eu)
    machado = _dar(eu, MACHADO)
    for r in range(4):
        estado = mochila.mover_fora(eu, machado, "MOCHILA", 2, 1, r)
        item = next(i for i in estado["mochila"]["itens"] if i["id"] == machado)
        assert item["rotacao"] == r and item["girado"] is (r % 2 == 1)
        assert {tuple(c) for c in item["celulas"]} == formas.celulas_absolutas("#./##", r, 2, 1)
    with pytest.raises(RegraErro, match="Mensagem inválida"):
        mochila.mover_fora(eu, machado, "MOCHILA", 0, 0, 7)
    # mochila cheia menos um buraco em ##/.# no canto: o encaixe automático acha a rotação 2
    _sql("DELETE FROM item WHERE id = %s", (machado,))
    for x, y in ((x, y) for y in range(4) for x in range(6) if (x, y) not in {(4, 0), (5, 0), (5, 1)}):
        _sql("INSERT INTO item (carta_id, jogador_id, local, x, y) VALUES (%s, %s, 'MOCHILA', %s, %s)",
             (RUBI, eu, x, y))
    _sql("INSERT INTO item (carta_id, jogador_id, local) VALUES (%s, %s, 'BAU')", (MACHADO, eu))
    do_bau = _da_carta(eu, MACHADO, "BAU")
    estado = mochila.mover_fora(eu, do_bau["id"], "MOCHILA", None, None)
    item = next(i for i in estado["mochila"]["itens"] if i["id"] == do_bau["id"])
    assert (item["x"], item["y"], item["rotacao"]) == (4, 0, 2)


def test_soltar_por_cima_de_outra_peca_e_rn19(jogador):
    eu = _id(jogador)
    _esvaziar(eu)
    machado = _dar(eu, MACHADO)                                  # (0,0) (0,1) (1,1)
    espada = _dar(eu, ESPADA)
    with pytest.raises(RegraErro, match="RN19"):                 # deitada em (0,1): bate no machado
        mochila.mover_fora(eu, espada, "MOCHILA", 0, 1, 1)
    mochila.mover_fora(eu, espada, "MOCHILA", 1, 0, 1)           # (1,0) (2,0) (3,0): no vão do L
    assert _por(espada)["celulas"] == [[1, 0], [2, 0], [3, 0]] and _por(machado)["x"] == 0


def test_combinar_poe_o_resultado_no_lugar_do_alvo(jogador):
    eu = _id(jogador)
    ervas = _da_carta(eu, 35)
    mochila.combinar_fora(eu, ervas["id"], ervas["id"])
    mistura = _da_carta(eu, 37)
    assert (mistura["x"], mistura["y"], mistura["rotacao"]) == (ervas["x"], ervas["y"], 0)
    assert mistura["celulas"] == [[ervas["x"], ervas["y"]]]


def test_item_json_tem_forma_rotacao_e_celulas(jogador):
    estado = cliente.get("/api/mochila", headers=_cab(jogador)).json()
    escudo = next(i for i in estado["mochila"]["itens"] if i["carta_id"] == ESCUDO)
    assert escudo["forma"] == "##/##" and escudo["rotacao"] == 0 and escudo["girado"] is False
    assert escudo["celulas"] == [[escudo["x"], escudo["y"]], [escudo["x"] + 1, escudo["y"]],
                                 [escudo["x"], escudo["y"] + 1], [escudo["x"] + 1, escudo["y"] + 1]]
    assert all(i["celulas"] == [] for i in estado["bau"])
    assert all(i["forma"] and i["rotacao"] == 0 for i in estado["bau"])


def test_rest_mover_aceita_rotacao_e_girado(jogador):
    cab = _cab(jogador)
    eu = _id(jogador)
    _esvaziar(eu)
    machado = _dar(eu, MACHADO)
    r = cliente.post("/api/mochila/mover", json={"item": machado, "local": "MOCHILA", "x": 3, "y": 1, "rotacao": 3},
                     headers=cab)
    assert r.status_code == 200
    item = next(i for i in r.json()["mochila"]["itens"] if i["id"] == machado)
    assert (item["x"], item["y"], item["rotacao"]) == (3, 1, 3)
    r = cliente.post("/api/mochila/mover", json={"item": machado, "local": "MOCHILA", "x": 0, "y": 0, "girado": True},
                     headers=cab)
    assert next(i for i in r.json()["mochila"]["itens"] if i["id"] == machado)["rotacao"] == 1
    r = cliente.post("/api/mochila/mover", json={"item": machado, "local": "MOCHILA", "x": 0, "y": 0, "rotacao": 4},
                     headers=cab)
    assert r.status_code == 422


def test_ws_mochila_mover_e_pegar_com_rotacao(arena):
    pid, a, b, ja, _ = arena
    _esvaziar(a)
    from motor import chao
    with transacao() as cur:
        chao.soltar(cur, pid, MACHADO, 1, *A_POS)
    no_chao = _sql("SELECT id FROM item WHERE partida_id = %s AND local = 'CHAO'", (pid,))[0]["id"]
    with _WS(f"/ws/{pid}", ja["token"]) as ws:
        _ler_ate(ws, "estado")
        ws.send_json({"acao": "pegar", "item": no_chao, "x": 2, "y": 1, "rotacao": 2})
        estado = _ler_ate(ws, "estado")
        pego = next(i for i in estado["mochila"]["itens"] if i["carta_id"] == MACHADO)
        assert (pego["x"], pego["y"], pego["rotacao"], pego["em_risco"]) == (2, 1, 2, True)
        assert pego["celulas"] == [[2, 1], [3, 1], [3, 2]]
        ws.send_json({"acao": "mochila_mover", "item": pego["id"], "local": "MOCHILA", "x": 0, "y": 0, "rotacao": 3})
        estado = _ler_ate(ws, "estado")
        assert next(i for i in estado["mochila"]["itens"] if i["id"] == pego["id"])["rotacao"] == 3
        ws.send_json({"acao": "mochila_mover", "item": pego["id"], "local": "MOCHILA", "x": 0, "y": 0, "girado": True})
        estado = _ler_ate(ws, "estado")
        assert next(i for i in estado["mochila"]["itens"] if i["id"] == pego["id"])["rotacao"] == 1
        for lixo in ({"acao": "mochila_mover", "item": pego["id"], "x": 0, "y": 0, "rotacao": 9},
                     {"acao": "mochila_mover", "item": pego["id"], "x": 0, "y": 0, "rotacao": "1"},
                     {"acao": "pegar", "item": pego["id"], "rotacao": True}):
            ws.send_json(lixo)
            assert _ler_ate(ws, "erro")["mensagem"] == "Mensagem inválida."


# ================================================================== reacomodação (forma de carta mudou)
@pytest.fixture()
def carta_teste():
    """Tesouro 1×1 só destes testes; o teste muda a forma dele e vê as mochilas se refazerem."""
    _sql("""INSERT INTO carta (id, nome, descricao, alcance, categoria, criada_por, tipo_item, forma, preco)
            VALUES (%s, 'Peça de Teste S2', '', 0, 'SUPORTE', 1, 'TESOURO', '#', 10)
            ON CONFLICT (id) DO UPDATE SET forma = '#'""", (CARTA_TESTE,))
    yield CARTA_TESTE
    _sql("DELETE FROM item_realocado WHERE carta_id = %s", (CARTA_TESTE,))
    _sql("DELETE FROM item WHERE carta_id = %s", (CARTA_TESTE,))
    _sql("DELETE FROM carta WHERE id = %s", (CARTA_TESTE,))


def _inserir(jogador_id: int, carta: int, x: int, y: int, partida_id: int | None = None) -> int:
    return _sql("""INSERT INTO item (carta_id, jogador_id, local, x, y, partida_id)
                   VALUES (%s, %s, 'MOCHILA', %s, %s, %s) RETURNING id""", (carta, jogador_id, x, y, partida_id))[0]["id"]


def _celulas_consistentes(jogador_id: int) -> None:
    """Toda peça na mochila tem exatamente as células da forma girada, dentro da grade."""
    grade = _sql("SELECT largura, altura FROM mochila WHERE jogador_id = %s", (jogador_id,))[0]
    for item in _itens(jogador_id):
        no_banco = {(r["x"], r["y"]) for r in _sql("SELECT x, y FROM item_celula WHERE item_id = %s", (item["id"],))}
        assert no_banco == {tuple(c) for c in item["celulas"]}
        assert no_banco == formas.celulas_absolutas(item["forma"], item["rotacao"], item["x"], item["y"])
        assert formas.dentro((grade["largura"], grade["altura"]), no_banco)


def test_forma_nova_reacomoda_sem_perder_nada(arena, carta_teste):
    pid, a, *_ = arena
    _esvaziar(a)
    _sql("UPDATE mochila SET bolso = true WHERE jogador_id = %s", (a,))
    fica = _inserir(a, carta_teste, 0, 0)                          # 1º na ordem de leitura: fica
    em_risco = _inserir(a, carta_teste, 1, 0, pid)                 # sem lugar: cai no chão aos pés
    canto = _inserir(a, carta_teste, 5, 3)                         # T sai da grade: vai para o baú
    rubis = {(x, y): _inserir(a, RUBI, x, y) for y in range(4) for x in range(6)
             if (x, y) not in {(0, 0), (1, 0), (5, 3)}}
    bolso = _sql("""INSERT INTO item (carta_id, jogador_id, local) VALUES (%s, %s, 'BOLSO') RETURNING id""",
                 (carta_teste, a))[0]["id"]
    ids = [fica, em_risco, canto, bolso, *rubis.values()]
    antes = {r["id"]: r["quantidade"] for r in _sql("SELECT id, quantidade FROM item WHERE id = ANY(%s)", (ids,))}
    _sql("UPDATE carta SET forma = '###/.#.' WHERE id = %s", (carta_teste,))

    depois = {r["id"]: r for r in _sql("SELECT * FROM item WHERE id = ANY(%s)", (ids,))}
    assert {i: r["quantidade"] for i, r in depois.items()} == antes            # nada sumiu
    onde = {i: (r["local"], r["x"], r["y"]) for i, r in depois.items()}
    # o 1º na ordem de leitura fica: (0,0) (1,0) (2,0) (1,1); quem estava nessas células se muda
    assert onde[fica] == ("MOCHILA", 0, 0)
    assert onde[em_risco] == ("CHAO", *A_POS) and depois[em_risco]["partida_id"] == pid   # aos pés, ainda em risco
    assert onde[canto] == ("BAU", None, None) and depois[canto]["partida_id"] is None
    assert onde[bolso] == ("BAU", None, None)                                   # bolso: só 1 célula
    assert onde[rubis[(2, 0)]] == ("MOCHILA", 5, 3)                             # 1 célula: acha o vão que sobrou
    assert onde[rubis[(1, 1)]] == ("BAU", None, None)
    assert all(onde[i] == ("MOCHILA", *p) for p, i in rubis.items() if p not in {(2, 0), (1, 1)})
    log = _sql("SELECT item_id, de, para FROM item_realocado WHERE jogador_id = %s", (a,))
    assert sorted((r["item_id"], r["de"], r["para"]) for r in log) == sorted(
        [(em_risco, "MOCHILA", "CHAO"), (canto, "MOCHILA", "BAU"), (bolso, "BOLSO", "BAU"),
         (rubis[(2, 0)], "MOCHILA", "MOCHILA"), (rubis[(1, 1)], "MOCHILA", "BAU")])
    _celulas_consistentes(a)


def test_forma_nova_procura_lugar_em_outra_rotacao(jogador, carta_teste):
    eu = _id(jogador)
    _esvaziar(eu)
    for x in range(6):                                             # 1ª linha cheia: nada em pé com 4 de altura
        _inserir(eu, RUBI, x, 0)
    peca = _inserir(eu, carta_teste, 0, 3)
    _sql("UPDATE carta SET forma = '#/#/#/#' WHERE id = %s", (carta_teste,))   # I de 4 em pé em (0,3): sai
    item = _por(peca)
    assert (item["local"], item["x"], item["y"], item["rotacao"]) == ("MOCHILA", 0, 1, 1)   # deitado
    assert item["celulas"] == [[0, 1], [1, 1], [2, 1], [3, 1]]
    log = _sql("SELECT para, x, y, rotacao FROM item_realocado WHERE item_id = %s ORDER BY id", (peca,))
    assert log == [{"para": "MOCHILA", "x": 0, "y": 1, "rotacao": 1}]
    _celulas_consistentes(eu)
    _sql("UPDATE carta SET forma = '#' WHERE id = %s", (carta_teste,))         # encolher nunca tira do lugar
    assert (_por(peca)["x"], _por(peca)["y"]) == (0, 1) and len(_sql(
        "SELECT 1 FROM item_realocado WHERE item_id = %s", (peca,))) == 1
    _celulas_consistentes(eu)


# ================================================================== migração da v2 (ponta a ponta)
SEMENTE_V2 = """
-- estado da v2: retângulos (girado = deitado), sem sobreposição pelo EXCLUDE
INSERT INTO mochila (jogador_id) VALUES (3), (4);
INSERT INTO mochila (jogador_id, largura, altura, bolso) VALUES (5, 4, 3, true);
-- Ana: 6×4 com 23 de 24 células ocupadas
INSERT INTO item (carta_id, jogador_id, local, x, y, girado, quantidade) VALUES
    (34, 3, 'MOCHILA', 0, 0, false, 1),   -- Lâmina do Rei 1×3 → T de 5 (3×3)
    (43, 3, 'MOCHILA', 1, 0, false, 1),   -- Garra 2×2 → U (3×2)
    (31, 3, 'MOCHILA', 3, 0, false, 1),   -- Lança 1×3 → I de 4
    (47, 3, 'MOCHILA', 4, 0, false, 1),   -- Coroa 2×2 → U (3×2)
    ( 1, 3, 'MOCHILA', 1, 2, false, 1),
    (45, 3, 'MOCHILA', 2, 2, false, 1),
    (46, 3, 'MOCHILA', 4, 2, false, 1),   -- Cálice 1×2 → T de 4
    (24, 3, 'MOCHILA', 5, 2, false, 10),
    ( 3, 3, 'MOCHILA', 0, 3, true, 1),    -- Espada deitada: continua igual
    (35, 3, 'MOCHILA', 5, 3, false, 2);
INSERT INTO item (carta_id, jogador_id, local, quantidade) SELECT 45, 3, 'BAU', 1 FROM generate_series(1, 40);
-- Bruno: na partida 1 (em andamento, em (8,9)), mochila cheia com loot em risco
INSERT INTO item (carta_id, jogador_id, local, x, y, girado, quantidade, partida_id) VALUES
    (32, 4, 'MOCHILA', 0, 0, false, 1, 1),     -- Machado 2×2 → L de 3: fica
    ( 5, 4, 'MOCHILA', 2, 0, false, 1, 1),     -- Martelo 2×2 → T: cabe no lugar
    (27, 4, 'MOCHILA', 4, 0, false, 1, NULL),  -- Besta 2×2 (trouxe) → T: sai da grade, acha lugar em pé
    (14, 4, 'MOCHILA', 0, 2, true, 1, NULL),   -- Armadura deitada 3×2: continua
    (16, 4, 'MOCHILA', 3, 2, false, 1, 1),     -- Égide 2×2 → cruz 3×3: em risco, sem lugar
    (45, 4, 'MOCHILA', 5, 2, false, 1, 1),
    (44, 4, 'MOCHILA', 5, 3, false, 10, 1);
UPDATE participacao SET x = 8, y = 9, resultado = 'EM_JOGO' WHERE partida_id = 1 AND jogador_id = 4;
-- Carla: mochila mínima com retângulos que não mudam e o bolso seguro
INSERT INTO item (carta_id, jogador_id, local, x, y, quantidade) VALUES
    (33, 5, 'MOCHILA', 0, 0, 1), (23, 5, 'MOCHILA', 2, 0, 1), (7, 5, 'MOCHILA', 3, 0, 1);
INSERT INTO item (carta_id, jogador_id, local, quantidade) VALUES (45, 5, 'BOLSO', 1);
-- Davi: baú e um item no chão de outra partida (não são da grade)
INSERT INTO mochila (jogador_id) VALUES (6);
INSERT INTO item (carta_id, jogador_id, local, quantidade) VALUES (34, 6, 'BAU', 1);
INSERT INTO item (carta_id, local, x, y, quantidade, partida_id) VALUES (47, 'CHAO', 3, 3, 1, 2);
"""


def _numero(arquivo: str) -> int:
    return int(re.match(r"(\d+)_", os.path.basename(arquivo)).group(1))


@pytest.mark.skipif(os.environ.get("MAPAS_TESTE_MIGRACAO") != "1",
                    reason="cria um banco à parte; rode com MAPAS_TESTE_MIGRACAO=1")
def test_migracao_v2_preserva_os_itens_das_mochilas(monkeypatch):
    env = migrar._conexao_env()
    banco = env["PGDATABASE"] + "_v2"
    pgbin = os.environ.get("PGBIN", r"C:\Program Files\PostgreSQL\14\bin")
    if os.path.exists(os.path.join(pgbin, "psql.exe")):
        monkeypatch.setattr(migrar, "PSQL", os.path.join(pgbin, "psql.exe"))
    admin = psycopg2.connect(host=env["PGHOST"], port=int(env["PGPORT"]), dbname="postgres", user=env["PGUSER"],
                             password=env["PGPASSWORD"])
    admin.autocommit = True
    with admin.cursor() as cur:
        cur.execute(f'DROP DATABASE IF EXISTS "{banco}" WITH (FORCE)')
        cur.execute(f'CREATE DATABASE "{banco}"')
    env_v2 = {**env, "PGDATABASE": banco}
    try:
        for arquivo in migrar.scripts():
            if _numero(arquivo) < 20:                         # a v2 em produção (+ o 19 da v3)
                migrar._aplicar(arquivo, env_v2)
        conn = psycopg2.connect(host=env["PGHOST"], port=int(env["PGPORT"]), dbname=banco, user=env["PGUSER"],
                                password=env["PGPASSWORD"], cursor_factory=psycopg2.extras.RealDictCursor)
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(SEMENTE_V2)
            cur.execute("SELECT id, jogador_id, carta_id, quantidade, local, x, y, partida_id FROM item ORDER BY id")
            antes = {r["id"]: dict(r) for r in cur.fetchall()}
            migrar._aplicar(os.path.join(migrar.AQUI, "sql", "20_formas.sql"), env_v2)
            cur.execute("""SELECT i.*, c.forma, c.nome FROM item i JOIN carta c ON c.id = i.carta_id ORDER BY i.id""")
            depois = {r["id"]: dict(r) for r in cur.fetchall()}
            _conferir_migracao(cur, antes, depois)
        conn.close()
    finally:
        with admin.cursor() as cur:
            cur.execute(f'DROP DATABASE IF EXISTS "{banco}" WITH (FORCE)')
        admin.close()


def _conferir_migracao(cur, antes: dict, depois: dict) -> None:
    # nada some, nenhuma pilha muda de tamanho nem de carta
    assert set(depois) == set(antes)
    assert all((depois[i]["carta_id"], depois[i]["quantidade"]) == (a["carta_id"], a["quantidade"])
               for i, a in antes.items())

    def de(jogador: int, carta: int) -> dict:
        """O item que estava na mochila de `jogador` (uma pilha por carta na semente)."""
        return next(depois[i] for i, a in antes.items()
                    if (a["jogador_id"], a["carta_id"], a["local"]) == (jogador, carta, "MOCHILA"))

    # Ana: quem cabia ficou; Garra e Coroa (U 3×2) sem lugar → baú lotado, que cresce o necessário;
    # o Cálice (T) acha lugar em outra rotação
    assert (de(3, 34)["x"], de(3, 34)["y"], de(3, 34)["rotacao"]) == (0, 0, 0)
    assert (de(3, 3)["x"], de(3, 3)["y"], de(3, 3)["rotacao"], de(3, 3)["girado"]) == (0, 3, 1, True)
    assert (de(3, 31)["x"], de(3, 31)["y"], de(3, 31)["local"]) == (3, 0, "MOCHILA")
    assert de(3, 43)["local"] == "BAU" and de(3, 47)["local"] == "BAU"
    assert (de(3, 46)["local"], de(3, 46)["x"], de(3, 46)["y"], de(3, 46)["rotacao"]) == ("MOCHILA", 4, 0, 3)
    assert (de(3, 1)["local"], de(3, 1)["x"], de(3, 1)["y"]) == ("MOCHILA", 5, 0)
    cur.execute("SELECT jogador_id, bau_capacidade FROM mochila ORDER BY jogador_id")
    assert {r["jogador_id"]: r["bau_capacidade"] for r in cur.fetchall()} == {3: 42, 4: 40, 5: 40, 6: 40}
    # Bruno: Égide em risco cai aos pés dele na partida 1 (continua em risco); a Besta acha lugar em pé
    egide = de(4, 16)
    assert (egide["local"], egide["partida_id"], egide["x"], egide["y"], egide["jogador_id"]) == ("CHAO", 1, 8, 9, None)
    assert (de(4, 27)["local"], de(4, 27)["x"], de(4, 27)["y"], de(4, 27)["rotacao"]) == ("MOCHILA", 3, 1, 1)
    assert all(de(4, c)["local"] == "MOCHILA" for c in (32, 5, 14, 44))
    # Carla: nada mudou (formas iguais aos retângulos)
    for i in (d for d in depois.values() if d["jogador_id"] == 5):
        assert (i["local"], i["x"], i["y"]) == (antes[i["id"]]["local"], antes[i["id"]]["x"], antes[i["id"]]["y"])
    # Davi e o chão de outra partida: intocados
    assert all((depois[i]["local"], depois[i]["x"], depois[i]["y"]) == (a["local"], a["x"], a["y"])
               for i, a in antes.items() if a["local"] in ("BAU", "CHAO"))
    # o registro conta exatamente quem mudou de lugar
    cur.execute("SELECT item_id, de, para FROM item_realocado ORDER BY item_id")
    log = {r["item_id"]: (r["de"], r["para"]) for r in cur.fetchall()}
    mudaram = {i for i, d in depois.items() if antes[i]["local"] == "MOCHILA"
               and (d["local"], d["x"], d["y"]) != ("MOCHILA", antes[i]["x"], antes[i]["y"])}
    assert set(log) == mudaram and len(mudaram) == 6
    # toda peça na mochila tem as células da forma, dentro da grade (a PK garante que não se cruzam)
    cur.execute("SELECT jogador_id, largura, altura FROM mochila")
    grades = {r["jogador_id"]: (r["largura"], r["altura"]) for r in cur.fetchall()}
    for item in (d for d in depois.values() if d["local"] == "MOCHILA"):
        cur.execute("SELECT x, y FROM item_celula WHERE item_id = %s", (item["id"],))
        celulas = {(r["x"], r["y"]) for r in cur.fetchall()}
        assert celulas == formas.celulas_absolutas(item["forma"], item["rotacao"], item["x"], item["y"])
        assert formas.dentro(grades[item["jogador_id"]], celulas)
