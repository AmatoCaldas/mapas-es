"""Mochila estilo RE4 (v2, pacote B; formas da v3, pacote S2): grade, regras do banco (RN19–RN22),
receitas, armas e munição, área, chão, passar item, destino do loot em risco e as rotas REST.
As formas de Tetris em si (rotação, células, reacomodação, migração) estão em test_formas.py.

Usa o servidor de teste e os ajudantes de test_partida (mesmo banco, mesma porta).
"""
from __future__ import annotations

import pytest

from motor import chao, formas, mochila, partidas
from motor.banco import RegraErro, transacao
from motor.grade import TAMANHO
from testes.test_partida import (_WS, _apagar_jogadores_de_teste, _ler_ate, _novo_jogador,  # noqa: F401
                                 _sem_limite_de_tentativas, cliente)

ESPADA, ESCUDO, ARCO, FLECHA, FLECHA_FOGO, VIROTE = 3, 11, 23, 24, 25, 28
ERVA_VERDE, ERVA_VERMELHA, MISTURA_VERDE, MISTURA_VERMELHA = 35, 36, 37, 38
BOMBA, POLVORA, RUBI, CALICE, MACHADO = 39, 40, 45, 46, 32
A_POS, B_POS = (20, 20), (20, 21)


# ------------------------------------------------------------------ ajudantes
def _sql(sql: str, parametros=()) -> list[dict]:
    with transacao() as cur:
        cur.execute(sql, parametros)
        return [dict(r) for r in cur.fetchall()] if cur.description else []


def _id(jogador: dict) -> int:
    return jogador["jogador"]["id"]


def _cab(jogador: dict) -> dict:
    return {"Authorization": f"Bearer {jogador['token']}"}


def _itens(jogador_id: int, local: str = "MOCHILA") -> list[dict]:
    with transacao() as cur:
        return mochila.itens(cur, "i.jogador_id = %s AND i.local = %s", (jogador_id, local))


def _da_carta(jogador_id: int, carta_id: int, local: str = "MOCHILA") -> dict | None:
    return next((i for i in _itens(jogador_id, local) if i["carta_id"] == carta_id), None)


def _por(item_id: int) -> dict | None:
    with transacao() as cur:
        linhas = mochila.itens(cur, "i.id = %s", (item_id,))
    return linhas[0] if linhas else None


def _esvaziar(jogador_id: int) -> None:
    _sql("DELETE FROM item WHERE jogador_id = %s", (jogador_id,))


def _dar(jogador_id: int, carta_id: int, quantidade: int = 1, partida_id: int | None = None) -> int:
    """Põe a carta na mochila pelo encaixe automático; devolve o id do último item tocado."""
    with transacao() as cur:
        tocados, resto = mochila.guardar(cur, jogador_id, carta_id, quantidade, partida_id)
    assert resto == 0
    return tocados[-1]


def _inimigo(pid: int, x: int, y: int, vida: int = 30) -> int:
    return _sql("""INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual)
                   VALUES (%s, 1, %s, %s, %s) RETURNING id""", (pid, x, y, vida))[0]["id"]


def _vida(inimigo_id: int) -> int:
    return _sql("SELECT vida_atual FROM inimigo WHERE id = %s", (inimigo_id,))[0]["vida_atual"]


def _acoes(pid: int, jogador_id: int, valor: int | None = None) -> int:
    if valor is not None:
        _sql("UPDATE participacao SET acoes = %s WHERE partida_id = %s AND jogador_id = %s", (valor, pid, jogador_id))
    return _sql("SELECT acoes FROM participacao WHERE partida_id = %s AND jogador_id = %s",
                (pid, jogador_id))[0]["acoes"]


def _celulas_ocupadas(itens: list[dict]) -> list[tuple[int, int]]:
    return [tuple(c) for i in itens for c in i["celulas"]]


@pytest.fixture()
def jogador():
    j = _novo_jogador("teste_m")
    yield j
    _apagar_jogadores_de_teste()


@pytest.fixture()
def arena():
    """Partida com A (Guerreiro) e B (Clérigo) lado a lado em (20,20)/(20,21), sem inimigos por perto.
    Um "guarda" longe impede que a partida termine sem querer."""
    a, b = _novo_jogador("teste_ma"), _novo_jogador("teste_mb")
    pid = cliente.post("/api/partidas", json={"regiao_id": 1, "classe_id": 1}, headers=_cab(a)).json()["partida_id"]
    assert cliente.post(f"/api/partidas/{pid}/entrar", json={"classe_id": 3}, headers=_cab(b)).status_code == 200
    _sql("DELETE FROM inimigo WHERE partida_id = %s", (pid,))
    _sql("DELETE FROM item WHERE partida_id = %s AND local = 'CHAO'", (pid,))
    _inimigo(pid, 31, 31, vida=99)
    for jogador_, (x, y) in ((a, A_POS), (b, B_POS)):
        _sql("UPDATE participacao SET x = %s, y = %s WHERE partida_id = %s AND jogador_id = %s",
             (x, y, pid, _id(jogador_)))
    yield pid, _id(a), _id(b), a, b
    _apagar_jogadores_de_teste()


# ------------------------------------------------------------------ núcleo puro
def _linhas(de: int, ate: int) -> set[tuple[int, int]]:
    return {(x, y) for x in range(6) for y in range(de, ate)}


def test_encaixar_procura_a_primeira_posicao_livre():
    assert formas.encaixar((6, 4), set(), "##/##") == (0, 0, 0)
    assert formas.encaixar((6, 4), {(0, 0)}, "#") == (1, 0, 0)
    assert formas.encaixar((6, 4), _linhas(0, 3), "#") == (0, 3, 0)


def test_encaixar_tenta_girado_quando_em_pe_nao_cabe():
    # sobra só a última linha (6×1): a espada 1×3 só entra deitada (rotação 1)
    assert formas.encaixar((6, 4), _linhas(0, 3), "#/#/#") == (0, 3, 1)
    assert formas.encaixar((6, 4), _linhas(0, 4), "#") is None
    assert formas.dimensoes("#/#/#", 1) == (3, 1)


def test_cabe_respeita_borda_e_ocupadas():
    assert formas.cabe((6, 4), set(), "#/#/#", 0, 5, 1)
    assert not formas.cabe((6, 4), set(), "#/#/#", 0, 5, 2)
    assert not formas.cabe((6, 4), {(5, 3)}, "#/#/#", 0, 5, 1)


# ------------------------------------------------------------------ kit e regras do banco
def test_cadastro_cria_mochila_com_o_kit(jogador):
    eu = _id(jogador)
    estado = mochila.ver(eu)
    m = estado["mochila"]
    assert (m["largura"], m["altura"]) == (6, 4)
    nomes = {i["nome"]: i["quantidade"] for i in m["itens"]}
    assert nomes == {"Escudo de Carvalho": 1, "Golpe de Espada": 1, "Arco Curto": 1, "Flecha": 10,
                     "Erva Verde": 2, "Bomba": 1}
    assert {i["nome"] for i in estado["bau"]} == {"Poção de Vida", "Adaga Rápida"}
    assert estado["bau_capacidade"] == 40 and estado["bolso"] is None and estado["tem_bolso"] is False
    celulas = _celulas_ocupadas(m["itens"])
    assert len(celulas) == len(set(celulas)) == 13        # nada sobreposto, tudo dentro da grade
    assert all(0 <= x < 6 and 0 <= y < 4 for x, y in celulas)
    assert not any(i["em_risco"] for i in m["itens"])
    assert not _sql("SELECT 1 FROM inventario WHERE jogador_id = %s", (eu,))
    campos_item = {"id", "carta_id", "nome", "descricao", "categoria", "tipo_item", "raridade", "icone", "largura",
                   "altura", "girado", "local", "x", "y", "quantidade", "empilha", "nivel", "valor", "alcance",
                   "area", "municao", "efeito", "efeito_duracao", "preco", "em_risco",
                   "forma", "rotacao", "celulas",                 # v3 (S2)
                   "padrao", "padrao_params", "bonus"}            # v3: a prévia mira pelo padrão da carta
    assert set(m["itens"][0]) == campos_item
    espada = next(i for i in m["itens"] if i["nome"] == "Golpe de Espada")
    assert espada["padrao"] and isinstance(espada["padrao_params"], dict) and espada["bonus"] == {}


def test_kit_e_criado_no_primeiro_acesso_de_quem_nao_tem_mochila(jogador):
    eu = _id(jogador)
    _sql("DELETE FROM mochila WHERE jogador_id = %s", (eu,))
    _esvaziar(eu)
    assert len(mochila.ver(eu)["mochila"]["itens"]) == 6
    assert len(mochila.ver(eu)["mochila"]["itens"]) == 6          # 2º acesso não duplica


def test_rn19_banco_recusa_sobreposicao(jogador):
    eu = _id(jogador)
    escudo = _da_carta(eu, ESCUDO)
    with pytest.raises(RegraErro) as erro:
        _sql("INSERT INTO item (carta_id, jogador_id, local, x, y) VALUES (%s, %s, 'MOCHILA', %s, %s)",
             (RUBI, eu, escudo["x"] + 1, escudo["y"] + 1))
    assert erro.value.restricao == "pk_item_celula"               # RN19 por célula (20_formas.sql)
    espada = _da_carta(eu, ESPADA)
    with pytest.raises(RegraErro, match="RN19"):                  # pelo motor, a mensagem é legível
        mochila.mover_fora(eu, espada["id"], "MOCHILA", escudo["x"], escudo["y"], 0)


def test_rn20_item_fora_da_grade_e_recusado(jogador):
    eu = _id(jogador)
    _esvaziar(eu)
    with pytest.raises(RegraErro, match="RN20"):
        _sql("INSERT INTO item (carta_id, jogador_id, local, x, y) VALUES (%s, %s, 'MOCHILA', 5, 2)", (ESPADA, eu))
    with pytest.raises(RegraErro, match="RN20"):                  # deitada (3×1) a partir de x=4 passa da borda
        _sql("INSERT INTO item (carta_id, jogador_id, local, x, y, girado) VALUES (%s, %s, 'MOCHILA', 4, 3, true)",
             (ESPADA, eu))
    with pytest.raises(RegraErro, match="RN20"):                  # idem pela rotação (3 = deitada também)
        _sql("INSERT INTO item (carta_id, jogador_id, local, x, y, rotacao) VALUES (%s, %s, 'MOCHILA', 4, 3, 3)",
             (ESPADA, eu))
    _sql("INSERT INTO item (carta_id, jogador_id, local, x, y) VALUES (%s, %s, 'MOCHILA', 5, 1)", (ESPADA, eu))
    _sql("INSERT INTO item (carta_id, jogador_id, local, x, y, girado) VALUES (%s, %s, 'MOCHILA', 2, 3, true)",
         (ESPADA, eu))


def test_rn20_mochila_nao_encolhe_por_cima_dos_itens(jogador):
    eu = _id(jogador)
    _esvaziar(eu)
    _sql("INSERT INTO item (carta_id, jogador_id, local, x, y) VALUES (%s, %s, 'MOCHILA', 5, 0)", (RUBI, eu))
    with pytest.raises(RegraErro, match="RN20"):
        _sql("UPDATE mochila SET largura = 5 WHERE jogador_id = %s", (eu,))
    _sql("UPDATE mochila SET largura = 7, altura = 5 WHERE jogador_id = %s", (eu,))


def test_girar_item_na_mochila(jogador):
    eu = _id(jogador)
    _esvaziar(eu)
    espada = _dar(eu, ESPADA)
    mochila.mover_fora(eu, espada, "MOCHILA", 3, 3, 1)             # deitada na última linha
    item = _por(espada)
    assert (item["x"], item["y"], item["rotacao"], item["girado"]) == (3, 3, 1, True)
    assert item["celulas"] == [[3, 3], [4, 3], [5, 3]]
    with pytest.raises(RegraErro, match="RN20"):                   # em pé não cabe ali
        mochila.mover_fora(eu, espada, "MOCHILA", 3, 3, 0)
    mochila.mover_fora(eu, espada, "MOCHILA", 3, 3, True)          # `girado` da v2 ainda vale (= 1)
    rubi = _dar(eu, RUBI)
    with pytest.raises(RegraErro, match="RN19"):                   # célula (4,3) é da espada deitada
        mochila.mover_fora(eu, rubi, "MOCHILA", 4, 3, 0)


def test_rn22_pilha_tem_limite_e_empilhar_soma_ate_ele(jogador):
    eu = _id(jogador)
    with pytest.raises(RegraErro, match="RN22"):
        _sql("INSERT INTO item (carta_id, jogador_id, local, x, y, quantidade) VALUES (%s, %s, 'MOCHILA', 5, 3, 13)",
             (FLECHA, eu))
    flechas = _da_carta(eu, FLECHA)                                # 10 do kit
    _sql("INSERT INTO item (carta_id, jogador_id, local, x, y, quantidade) VALUES (%s, %s, 'MOCHILA', 5, 3, 5)",
         (FLECHA, eu))
    outra = next(i for i in _itens(eu) if i["carta_id"] == FLECHA and i["id"] != flechas["id"])
    mochila.mover_fora(eu, outra["id"], "MOCHILA", flechas["x"], flechas["y"], False)
    assert _por(flechas["id"])["quantidade"] == 12                 # encheu a pilha
    assert _por(outra["id"])["quantidade"] == 3                    # o resto ficou onde estava
    with pytest.raises(RegraErro, match="RN22"):
        mochila.mover_fora(eu, outra["id"], "MOCHILA", flechas["x"], flechas["y"], False)


def test_bau_tem_capacidade_e_bolso_so_quando_liberado(jogador):
    eu = _id(jogador)
    _sql("UPDATE mochila SET bau_capacidade = 2 WHERE jogador_id = %s", (eu,))
    erva = _da_carta(eu, ERVA_VERDE)
    with pytest.raises(RegraErro, match="RN20: o baú está cheio"):
        mochila.mover_fora(eu, erva["id"], "BAU", None, None, False)
    with pytest.raises(RegraErro, match="RN20: você ainda não tem o bolso"):
        mochila.mover_fora(eu, erva["id"], "BOLSO", None, None, False)
    _sql("UPDATE mochila SET bolso = true WHERE jogador_id = %s", (eu,))
    estado = mochila.mover_fora(eu, erva["id"], "BOLSO", None, None, False)
    assert estado["bolso"]["id"] == erva["id"] and estado["tem_bolso"]
    with pytest.raises(RegraErro, match="1 célula"):
        mochila.mover_fora(eu, _da_carta(eu, ESPADA)["id"], "BOLSO", None, None, False)


# ------------------------------------------------------------------ receitas
def test_receitas_combinam_e_o_resultado_ocupa_o_lugar_do_alvo(jogador):
    eu = _id(jogador)
    ervas = _da_carta(eu, ERVA_VERDE)                              # pilha de 2: combina consigo mesma
    mochila.combinar_fora(eu, ervas["id"], ervas["id"])
    mistura = _da_carta(eu, MISTURA_VERDE)
    assert mistura and (mistura["x"], mistura["y"]) == (ervas["x"], ervas["y"]) and _por(ervas["id"]) is None
    vermelha = _dar(eu, ERVA_VERMELHA)
    mochila.combinar_fora(eu, vermelha, mistura["id"])             # ordem do par não importa
    assert _da_carta(eu, MISTURA_VERMELHA) and not _da_carta(eu, MISTURA_VERDE) and _por(vermelha) is None

    polvora = _dar(eu, POLVORA, 3)
    flechas = _da_carta(eu, FLECHA)
    mochila.combinar_fora(eu, polvora, flechas["id"])
    assert _por(flechas["id"])["quantidade"] == 9 and _por(polvora)["quantidade"] == 2
    assert _da_carta(eu, FLECHA_FOGO)["quantidade"] == 1
    mochila.combinar_fora(eu, polvora, polvora)                     # pólvora + pólvora = bomba
    assert sum(i["quantidade"] for i in _itens(eu) if i["carta_id"] == BOMBA) == 2

    with pytest.raises(RegraErro, match="não combinam"):
        mochila.combinar_fora(eu, _da_carta(eu, ESPADA)["id"], _da_carta(eu, ARCO)["id"])
    with pytest.raises(RegraErro, match="Precisa de 2"):
        sozinha = _dar(eu, ERVA_VERDE)
        mochila.combinar_fora(eu, sozinha, sozinha)


def test_combinar_sem_espaco_para_o_resultado_desfaz_tudo(jogador):
    eu = _id(jogador)
    _esvaziar(eu)
    flechas = _dar(eu, FLECHA, 5)
    polvora = _dar(eu, POLVORA, 2)
    while True:                                                     # enche o resto com rubis
        with transacao() as cur:
            if mochila.guardar(cur, eu, RUBI, 1, None)[1]:
                break
    with pytest.raises(RegraErro, match="espaço"):
        mochila.combinar_fora(eu, polvora, flechas)
    assert _por(flechas)["quantidade"] == 5 and _por(polvora)["quantidade"] == 2


def test_combinar_na_partida_sem_espaco_deixa_o_resultado_no_chao(arena):
    pid, a, *_ = arena
    _esvaziar(a)
    polvora = _dar(a, POLVORA, 3)                                   # a pilha continua (sobra 1)
    while True:
        with transacao() as cur:
            if mochila.guardar(cur, a, RUBI, 1, None)[1]:
                break
    r = mochila.combinar_na_partida(pid, a, polvora, polvora)       # pólvora + pólvora = bomba
    assert r["no_chao"] and r["resultado"] == "Bomba" and _por(polvora)["quantidade"] == 1
    assert [(i["carta_id"], i["x"], i["y"]) for i in partidas.estado(pid)["chao"]] == [(BOMBA, *A_POS)]


def test_pegar_do_chao_sobre_a_pilha_que_trouxe_vira_pilha_separada(arena):
    pid, a, *_ = arena
    flechas = _da_carta(a, FLECHA)                                  # 10 garantidas, do kit
    with transacao() as cur:
        chao.soltar(cur, pid, FLECHA, 4, *A_POS)
    no_chao = next(i for i in partidas.estado(pid)["chao"] if i["carta_id"] == FLECHA)
    mochila.pegar(pid, a, no_chao["id"], flechas["x"], flechas["y"])   # soltou por cima (empilhar do cliente)
    pilhas = sorted((i["quantidade"], i["em_risco"]) for i in _itens(a) if i["carta_id"] == FLECHA)
    assert pilhas == [(4, True), (10, False)] and partidas.estado(pid)["chao"] == []


# ------------------------------------------------------------------ armas, munição, área
def test_arma_nao_e_consumida(arena):
    pid, a, *_ = arena
    alvo = _inimigo(pid, A_POS[0] + 1, A_POS[1])
    espada = _da_carta(a, ESPADA)
    r = partidas.lancar(pid, a, espada["id"], A_POS[0] + 1, A_POS[1])
    assert r["efeito"] == 3 + 2 and r["item_id"] == espada["id"]   # dano da arma + Guerreiro (RN18)
    assert _vida(alvo) == 25 and _por(espada["id"]) is not None and _acoes(pid, a) == 1


def test_municao_e_consumida_e_sem_ela_o_arco_nao_dispara(arena):
    pid, a, *_ = arena
    alvo = _inimigo(pid, A_POS[0] + 3, A_POS[1], vida=60)
    arco, flechas = _da_carta(a, ARCO), _da_carta(a, FLECHA)
    r = partidas.lancar(pid, a, arco["id"], *([A_POS[0] + 3, A_POS[1]]))
    assert r["efeito"] == 3 + 0 + 2 and r["municao_id"] == flechas["id"]
    assert _por(flechas["id"])["quantidade"] == 9 and _por(arco["id"]) is not None

    fogo = _dar(a, FLECHA_FOGO, 2)                                   # escolhida: +2 de bônus
    r = partidas.lancar(pid, a, arco["id"], A_POS[0] + 3, A_POS[1], municao_id=fogo)
    assert r["efeito"] == 3 + 2 + 2 and _por(fogo)["quantidade"] == 1
    assert _vida(alvo) == 60 - 5 - 7

    _acoes(pid, a, 2)
    virote = _dar(a, VIROTE)
    with pytest.raises(RegraErro, match="RN21: essa munição não serve"):
        partidas.lancar(pid, a, arco["id"], A_POS[0] + 3, A_POS[1], municao_id=virote)
    with pytest.raises(RegraErro, match="RN21: .*é munição"):
        partidas.lancar(pid, a, flechas["id"], A_POS[0] + 3, A_POS[1])
    _sql("DELETE FROM item WHERE jogador_id = %s AND carta_id IN (%s, %s)", (a, FLECHA, FLECHA_FOGO))
    with pytest.raises(RegraErro, match="RN21: sem munição"):
        partidas.lancar(pid, a, arco["id"], A_POS[0] + 3, A_POS[1])
    assert _acoes(pid, a) == 2                                       # jogada recusada não gasta ação
    rubi = _dar(a, RUBI)
    with pytest.raises(RegraErro, match="RN12: .*tesouro"):
        partidas.lancar(pid, a, rubi, A_POS[0], A_POS[1])


def test_regras_antigas_continuam_valendo(arena):
    pid, a, b, *_ = arena
    _inimigo(pid, A_POS[0] + 5, A_POS[1])
    espada = _da_carta(a, ESPADA)
    with pytest.raises(RegraErro, match="RN13: o alvo está a 5 tiles"):
        partidas.lancar(pid, a, espada["id"], A_POS[0] + 5, A_POS[1])
    with pytest.raises(RegraErro, match="RN12: esse item não está na sua mochila"):
        partidas.lancar(pid, b, espada["id"], A_POS[0] + 5, A_POS[1])   # item de outro jogador
    _acoes(pid, a, 0)
    with pytest.raises(RegraErro, match="RN16"):
        partidas.lancar(pid, a, espada["id"], A_POS[0] + 1, A_POS[1])
    _acoes(pid, a, 2)
    _sql("UPDATE partida SET fase = 'INIMIGOS' WHERE id = %s", (pid,))
    with pytest.raises(RegraErro, match="RN15"):
        partidas.lancar(pid, a, espada["id"], A_POS[0] + 1, A_POS[1])
    _sql("UPDATE partida SET fase = 'JOGADORES' WHERE id = %s", (pid,))
    r = partidas.lancar(pid, a, None, A_POS[0], A_POS[1], carta_id=ESCUDO)   # cliente da v1: só a carta
    assert r["carta"] == "Escudo de Carvalho" and r["efeito"] == 5


def test_bomba_atinge_todos_no_raio(arena):
    pid, a, *_ = arena
    cx, cy = A_POS[0] + 3, A_POS[1]
    perto = [_inimigo(pid, cx, cy), _inimigo(pid, cx + 1, cy), _inimigo(pid, cx, cy - 1)]
    longe = _inimigo(pid, cx + 2, cy)
    bomba = _da_carta(a, BOMBA)
    with pytest.raises(RegraErro, match="RN13: não há inimigo vivo"):        # v3: área pelo padrão AREA
        partidas.lancar(pid, a, bomba["id"], A_POS[0], A_POS[1] - 3)
    r = partidas.lancar(pid, a, bomba["id"], cx, cy)
    dano = 9 + 2
    assert [_vida(i) for i in perto] == [30 - dano] * 3 and _vida(longe) == 30
    assert r["efeito"] == 3 * dano and sorted(r["area_alvos"]) == sorted([[cx, cy], [cx + 1, cy], [cx, cy - 1]])
    assert _por(bomba["id"]) is None                                  # consumível: era a única


# ------------------------------------------------------------------ loot em risco
def test_vitoria_garante_o_loot_em_risco(arena):
    pid, a, *_ = arena
    _sql("DELETE FROM inimigo WHERE partida_id = %s", (pid,))
    ultimo = _inimigo(pid, A_POS[0] + 1, A_POS[1], vida=1)
    with transacao() as cur:
        chao.soltar(cur, pid, RUBI, 1, *A_POS)
        chao.soltar(cur, pid, CALICE, 1, 0, 0)                          # fica no chão até o fim
    rubi = next(i for i in partidas.estado(pid)["chao"] if i["carta_id"] == RUBI)
    mochila.pegar(pid, a, rubi["id"])
    assert _da_carta(a, RUBI)["em_risco"]
    r = partidas.lancar(pid, a, _da_carta(a, ESPADA)["id"], A_POS[0] + 1, A_POS[1])
    assert r["situacao"] == "VITORIA" and _vida(ultimo) == 0
    assert not _da_carta(a, RUBI)["em_risco"]                           # agora é dele
    assert not _sql("SELECT 1 FROM item WHERE partida_id = %s", (pid,))   # chão limpo


def test_derrota_perde_o_loot_em_risco_mas_nao_o_que_trouxe(arena):
    pid, a, b, *_ = arena
    with transacao() as cur:
        chao.soltar(cur, pid, RUBI, 1, *A_POS)
        chao.soltar(cur, pid, CALICE, 1, 0, 0)
    mochila.pegar(pid, a, next(i["id"] for i in partidas.estado(pid)["chao"] if i["carta_id"] == RUBI))
    trazidos = {i["id"] for i in _itens(a) if not i["em_risco"]}
    _sql("UPDATE partida SET situacao = 'DERROTA', termino = now() WHERE id = %s", (pid,))
    assert _da_carta(a, RUBI) is None
    assert {i["id"] for i in _itens(a)} == trazidos and len(trazidos) == 6
    assert not _sql("SELECT 1 FROM item WHERE partida_id = %s", (pid,))


# ------------------------------------------------------------------ chão, pegar, passar
def _vizinho_livre(pid: int, de: tuple[int, int]) -> tuple[int, int]:
    estado = partidas.estado(pid)
    mapa = partidas.mapa(estado["regiao_id"])
    ocupado = {(j["x"], j["y"]) for j in estado["jogadores"]} | {(i["x"], i["y"]) for i in estado["inimigos"]}
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        x, y = de[0] + dx, de[1] + dy
        if 0 <= x < TAMANHO and 0 <= y < TAMANHO and mapa[y][x] not in (5, 6) and (x, y) not in ocupado:
            return x, y
    raise AssertionError("sem vizinho livre")


def test_pisar_no_item_guarda_na_mochila(arena):
    pid, a, *_ = arena
    destino = _vizinho_livre(pid, A_POS)
    with transacao() as cur:
        chao.soltar(cur, pid, FLECHA, 6, *destino)
    r = partidas.mover(pid, a, destino)
    assert [c["item"]["nome"] for c in r["coletas"]] == ["Flecha"] and r["mochila_cheia"] == []
    pega = r["coletas"][0]["item"]
    assert pega["quantidade"] == 6 and pega["em_risco"]               # pilha separada das 10 que trouxe
    assert _da_carta(a, FLECHA)["quantidade"] == 10
    assert partidas.estado(pid)["chao"] == []


def test_descartar_vira_chao_e_o_colega_pega(arena):
    pid, a, b, *_ = arena
    bomba = _da_carta(a, BOMBA)
    mochila.descartar_na_partida(pid, a, bomba["id"])
    no_chao = partidas.estado(pid)["chao"]
    assert [(i["id"], i["x"], i["y"]) for i in no_chao] == [(bomba["id"], *A_POS)]
    assert set(no_chao[0]) == {"id", "carta_id", "nome", "icone", "raridade", "x", "y", "quantidade"}
    with pytest.raises(RegraErro, match="Ande até o item"):
        mochila.pegar(pid, b, bomba["id"])
    _sql("UPDATE participacao SET x = 25, y = 25 WHERE partida_id = %s AND jogador_id = %s", (pid, a))
    _sql("UPDATE participacao SET x = %s, y = %s WHERE partida_id = %s AND jogador_id = %s", (*A_POS, pid, b))
    mochila.pegar(pid, b, bomba["id"])
    bombas_b = [i for i in _itens(b) if i["carta_id"] == BOMBA]
    assert any(i["em_risco"] for i in bombas_b) and _da_carta(a, BOMBA) is None


def test_passar_item_para_aliado_vizinho_gasta_uma_acao(arena):
    pid, a, b, *_ = arena
    bomba = _da_carta(a, BOMBA)
    r = mochila.passar(pid, a, bomba["id"], b)
    assert r["carta"] == "Bomba" and _acoes(pid, a) == 1 and _da_carta(a, BOMBA) is None
    assert [i["em_risco"] for i in _itens(b) if i["carta_id"] == BOMBA] == [False, True]   # kit dele + a recebida
    _sql("UPDATE participacao SET y = 23 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    with pytest.raises(RegraErro, match="vizinho"):
        mochila.passar(pid, a, _da_carta(a, ESPADA)["id"], b)
    _sql("UPDATE participacao SET y = 21 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    _esvaziar(b)
    while True:                                                        # mochila do B lotada
        with transacao() as cur:
            if mochila.guardar(cur, b, RUBI, 1, None)[1]:
                break
    with pytest.raises(RegraErro, match="Não cabe na mochila"):
        mochila.passar(pid, a, _da_carta(a, ESCUDO)["id"], b)
    assert _da_carta(a, ESCUDO) is not None and _acoes(pid, a) == 1    # recusado: nada mudou
    _acoes(pid, a, 0)
    with pytest.raises(RegraErro, match="RN16"):
        mochila.passar(pid, a, _da_carta(a, ESPADA)["id"], b)


def test_mochila_cheia_pelo_websocket(arena):
    pid, a, b, ja, jb = arena
    destino = _vizinho_livre(pid, A_POS)
    _esvaziar(a)
    escudo = _dar(a, ESCUDO)
    while True:
        with transacao() as cur:
            if mochila.guardar(cur, a, RUBI, 1, None)[1]:
                break
    with transacao() as cur:
        chao.soltar(cur, pid, MACHADO, 1, *destino)                     # L de 3 (#./##)
    machado = partidas.estado(pid)["chao"][0]
    with _WS(f"/ws/{pid}", ja["token"]) as ws:
        estado = _ler_ate(ws, "estado")
        assert estado["mochila"]["largura"] == 6 and "mao" not in estado and estado["estado"]["chao"] == [machado]
        ws.send_json({"acao": "mover", "x": destino[0], "y": destino[1]})
        assert _ler_ate(ws, "movimento")["coletas"] == []
        cheia = _ler_ate(ws, "mochila_cheia")
        assert cheia["item"] == {**machado}
        ws.send_json({"acao": "pegar", "item": machado["id"]})
        assert _ler_ate(ws, "mochila_cheia")["item"] == machado          # só para quem pediu, sem erro
        assert _ler_ate(ws, "estado")["estado"]["chao"] == [machado]     # e nada mudou
        ws.send_json({"acao": "descartar", "item": escudo})             # abre espaço 2×2
        estado = _ler_ate(ws, "estado")
        assert {i["id"] for i in estado["estado"]["chao"]} == {machado["id"], escudo}
        ws.send_json({"acao": "pegar", "item": machado["id"], "x": 0, "y": 0, "girado": False})
        estado = _ler_ate(ws, "estado")
        pego = next(i for i in estado["mochila"]["itens"] if i["carta_id"] == MACHADO)
        assert (pego["x"], pego["y"], pego["em_risco"], pego["rotacao"]) == (0, 0, True, 0)
        ws.send_json({"acao": "mochila_mover", "item": pego["id"], "local": "MOCHILA", "x": 0, "y": 0, "girado": True})
        estado = _ler_ate(ws, "estado")
        girado = next(i for i in estado["mochila"]["itens"] if i["id"] == pego["id"])
        assert (girado["girado"], girado["rotacao"], girado["celulas"]) == (True, 1, [[0, 0], [1, 0], [0, 1]])
        for lixo in ({"acao": "passar", "item": "x", "para": 1}, {"acao": "pegar"},
                     {"acao": "mochila_mover", "item": 1, "local": "BAU"}, {"acao": "descartar", "item": -5}):
            ws.send_json(lixo)
            assert _ler_ate(ws, "erro")["mensagem"] == "Mensagem inválida."


def test_lancar_pelo_websocket_com_item(arena):
    pid, a, b, ja, _ = arena
    _inimigo(pid, A_POS[0] + 1, A_POS[1])
    espada = _da_carta(a, ESPADA)
    with _WS(f"/ws/{pid}", ja["token"]) as ws:
        _ler_ate(ws, "estado")
        ws.send_json({"acao": "lancar", "item": espada["id"], "x": A_POS[0] + 1, "y": A_POS[1]})
        jogada = _ler_ate(ws, "jogada")
        assert jogada["item_id"] == espada["id"] and jogada["area_alvos"] == [[A_POS[0] + 1, A_POS[1]]]
        _ler_ate(ws, "estado")                                          # o estado depois da jogada
        ws.send_json({"acao": "mochila_combinar", "item": _da_carta(a, ERVA_VERDE)["id"],
                      "alvo": _da_carta(a, ERVA_VERDE)["id"]})
        estado = _ler_ate(ws, "estado")
        assert any(i["carta_id"] == MISTURA_VERDE for i in estado["mochila"]["itens"])
        ws.send_json({"acao": "passar", "item": _da_carta(a, BOMBA)["id"], "para": b})
        estado = _ler_ate(ws, "estado")
        assert not any(i["carta_id"] == BOMBA for i in estado["mochila"]["itens"])


# ------------------------------------------------------------------ REST
def test_rest_mochila_e_bau(jogador):
    cab = _cab(jogador)
    r = cliente.get("/api/mochila", headers=cab)
    assert r.status_code == 200
    estado = r.json()
    espada = next(i for i in estado["mochila"]["itens"] if i["carta_id"] == ESPADA)
    estado = cliente.post("/api/mochila/mover", json={"item": espada["id"], "local": "BAU"}, headers=cab).json()
    assert any(i["id"] == espada["id"] for i in estado["bau"])
    estado = cliente.post("/api/mochila/mover", json={"item": espada["id"], "local": "MOCHILA"}, headers=cab).json()
    volta = next(i for i in estado["mochila"]["itens"] if i["id"] == espada["id"])
    assert volta["x"] is not None                                      # encaixe automático
    ervas = next(i for i in estado["mochila"]["itens"] if i["carta_id"] == ERVA_VERDE)
    estado = cliente.post("/api/mochila/combinar", json={"item": ervas["id"], "alvo": ervas["id"]}, headers=cab).json()
    assert any(i["carta_id"] == MISTURA_VERDE for i in estado["mochila"]["itens"])
    adaga = next(i for i in estado["bau"] if i["nome"] == "Adaga Rápida")
    estado = cliente.post("/api/mochila/descartar", json={"item": adaga["id"]}, headers=cab).json()
    assert all(i["id"] != adaga["id"] for i in estado["bau"])
    r = cliente.post("/api/mochila/mover", json={"item": espada["id"], "local": "MOCHILA", "x": 5, "y": 3},
                     headers=cab)
    assert r.status_code == 400 and r.json()["erro"].startswith("RN20")
    r = cliente.post("/api/mochila/mover", json={"item": espada["id"], "local": "CHAO"}, headers=cab)
    assert r.status_code == 422
    assert cliente.get("/api/mochila").status_code == 400              # sem sessão


def test_rest_recusa_mexer_durante_a_partida_e_item_alheio(arena):
    pid, a, b, ja, jb = arena
    espada = _da_carta(a, ESPADA)
    r = cliente.post("/api/mochila/mover", json={"item": espada["id"], "local": "BAU"}, headers=_cab(ja))
    assert r.status_code == 400 and "partida em andamento" in r.json()["erro"]
    assert cliente.get("/api/mochila", headers=_cab(ja)).status_code == 200   # ver pode
    _sql("UPDATE partida SET situacao = 'VITORIA', termino = now() WHERE id = %s", (pid,))
    r = cliente.post("/api/mochila/descartar", json={"item": espada["id"]}, headers=_cab(jb))
    assert r.status_code == 400 and r.json()["erro"] == "Esse item não está com você."


def test_catalogo_de_itens():
    r = cliente.get("/api/catalogo/itens")
    assert r.status_code == 200
    dados = r.json()
    cartas = {c["id"]: c for c in dados["cartas"]}
    assert len(cartas) == 75 and len(dados["receitas"]) == 7                # v3: 48–75 e 2 receitas (22_itens_v3)
    assert cartas[ARCO]["municao"] == "FLECHA" and cartas[ARCO]["tipo_item"] == "ARMA"
    assert (cartas[ESCUDO]["largura"], cartas[ESCUDO]["altura"], cartas[ESCUDO]["icone"]) == (2, 2, "escudo_carvalho")
    assert (cartas[CALICE]["forma"], cartas[CALICE]["largura"], cartas[CALICE]["altura"]) == ("###/.#.", 3, 2)
    assert cartas[47]["preco"] == 800 and cartas[47]["raridade"] == "LENDARIO"
    assert cartas[1]["preco"] == 30 and cartas[BOMBA]["area"] == 1 and cartas[FLECHA]["empilha"] == 12
