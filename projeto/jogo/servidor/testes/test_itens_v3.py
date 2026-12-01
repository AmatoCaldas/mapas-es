"""Conteúdo base da v3 (onda 2, pacote C) contra o banco de desenvolvimento (PGDATABASE).

Catálogo 1–75 batendo com o contrato (seção 5) e com a arte (forma, raridade, ícone no disco),
subclasse coerente com a categoria, padrão das magias, efeitos novos aceitos nas CHECKs, AMULETO
e MATERIAL recusados ao lançar (RN53), receitas novas, drops/baús/Mercador com os itens novos e o
kit inicial ainda cabendo na mochila 6×4 com as formas. Armas novas batendo de verdade (Arco Longo
a 6 tiles com Flecha Venenosa, Chicote puxando, Raízes prendendo).
"""
from __future__ import annotations

import datetime
import json
import os
import uuid

import bcrypt
import pytest

from motor import contas, formas, mercador, mochila, partidas
from motor.banco import RegraErro, transacao

AQUI = os.path.dirname(os.path.abspath(__file__))
JOGO = os.path.dirname(os.path.dirname(AQUI))
ICONES = os.path.join(JOGO, "cliente", "public", "assets", "itens")
ARTE = os.path.join(JOGO, "arte", "icones_v3.json")
_HASH = bcrypt.hashpw(b"sem-login", bcrypt.gensalt(4)).decode("ascii")
CLERIGO, GOBLIN = 3, 1
ARANHA, DRAGAO = 14, 8
FLECHA, ERVA_VERMELHA, POCAO_VIDA, POCAO_GRANDE = 24, 36, 17, 42
CHICOTE, ARCO_LONGO, RAIZES = 49, 51, 56
VENENO_ARANHA, FLECHA_VENENOSA, OVO_DRAGAO = 66, 67, 75
AMULETOS = (68, 69, 70, 71, 72)
RARIDADES = ("COMUM", "INCOMUM", "RARO", "EPICO", "LENDARIO")
NOVOS = range(48, 76)

# Seção 5 do contrato, itens 48–75: (tipo, raridade, forma, padrão, parâmetros, alcance, valor, efeito)
# valor "—" do contrato = 0 (a mecânica da magia é o efeito)
CONTRATO = {
    48: ("ARMA", "INCOMUM", "#./##/.#", "UNICO", {"puxa": 1}, 2, 4, None),
    49: ("ARMA", "COMUM", "##/.#", "UNICO", {"puxa": 1}, 3, 2, ("SANGRAMENTO", 1)),
    50: ("ARMA", "RARO", "##/#./#.", "VARREDURA", {"largura": 5}, 1, 5, None),
    51: ("ARMA", "RARO", "#/#/#/#", "PROJETIL", {}, 6, 5, None),
    52: ("CONSUMIVEL", "INCOMUM", "#", "PROJETIL", {}, 3, 3, None),
    53: ("ARMA", "EPICO", "#.#/###/.#.", "CONE", {"comprimento": 2, "puxa": 1}, 2, 7, None),
    54: ("ARMA", "INCOMUM", "##/.#", "UNICO", {}, 1, 5, ("ATORDOADO", 1)),
    55: ("CONSUMIVEL", "RARO", "#", "PONTO", {}, 4, 0, None),
    56: ("CONSUMIVEL", "INCOMUM", "#", "AREA", {"raio": 1}, 3, 1, ("PRESO", 2)),
    57: ("CONSUMIVEL", "EPICO", "#/#", "PONTO", {}, 1, 0, None),
    58: ("CONSUMIVEL", "INCOMUM", "#", "GIRO", {"empurra": 1}, 0, 3, None),
    59: ("CONSUMIVEL", "EPICO", "#/#", "UNICO", {"vida_pct": 30}, 1, 0, None),
    60: ("CONSUMIVEL", "COMUM", "#", "DOMO", {"raio": 4}, 0, 0, None),
    61: ("CONSUMIVEL", "INCOMUM", "#", "AREA", {"raio": 1}, 3, 0, None),
    62: ("CONSUMIVEL", "RARO", "#", "PROPRIO", {}, 0, 0, ("REFLETIR", 1)),
    63: ("CONSUMIVEL", "INCOMUM", "#/#", "PROPRIO", {}, 0, 0, ("ACELERADO", 1)),
    64: ("CONSUMIVEL", "RARO", "#/#", "PROPRIO", {}, 0, 0, ("FORTE", 2)),
    65: ("CONSUMIVEL", "INCOMUM", "#", "PROPRIO", {}, 0, 0, ("ARMA_FOGO", 3)),
    66: ("MATERIAL", "COMUM", "#", None, {}, 0, 0, None),
    67: ("MUNICAO", "INCOMUM", "#", None, {}, 0, 1, ("VENENO", 2)),
    68: ("AMULETO", "RARO", "#", None, {}, 0, 0, None),
    69: ("AMULETO", "RARO", "#", None, {}, 0, 0, None),
    70: ("AMULETO", "INCOMUM", "#", None, {}, 0, 0, None),
    71: ("AMULETO", "EPICO", "##/.#", None, {}, 0, 0, None),
    72: ("AMULETO", "LENDARIO", "#.#/.#.", None, {}, 0, 0, None),
    73: ("TESOURO", "RARO", "#/#", None, {}, 0, 0, None),
    74: ("TESOURO", "EPICO", "####", None, {}, 0, 0, None),
    75: ("TESOURO", "LENDARIO", "##/##", None, {}, 0, 0, None),
}
# consumíveis de magia que já existiam (seção 5): padrão e parâmetros
MAGIAS = {
    1: ("PROJETIL", {}), 2: ("AREA", {"raio": 1}), 6: ("CORRENTE", {"saltos": 2, "distancia": 2}),
    8: ("CHUVA", {"impactos": 3}), 9: ("CONE", {"comprimento": 3}), 12: ("MURALHA", {"comprimento": 3}),
    13: ("DOMO", {"raio": 1}), 15: ("PROPRIO", {}), 18: ("DOMO", {"raio": 1}), 22: ("DOMO", {"raio": 2}),
    39: ("AREA", {"raio": 1}), 40: ("UNICO", {}),
}
BONUS = {68: {"passos": 1}, 69: {"vida_max": 15}, 70: {"cura": 3}, 71: {"alcance": 1}, 72: {"sorte": 25}}
PRECO_RARIDADE = {"COMUM": 10, "INCOMUM": 30, "RARO": 80, "EPICO": 200, "LENDARIO": 500}
PRECO_TESOURO = {73: 150, 74: 280, 75: 900}
EFEITOS_NOVOS = ("PRESO", "INVISIVEL", "ACELERADO", "FORTE", "REFLETIR", "MOLHADO", "ARMA_FOGO")


# ------------------------------------------------------------------ apoio
def _sql(sql: str, parametros=()) -> list[dict]:
    with transacao() as cur:
        cur.execute(sql, parametros)
        return [dict(r) for r in cur.fetchall()] if cur.description else []


def _cartas() -> dict[int, dict]:
    return {r["id"]: r for r in _sql("""
        SELECT c.*, ca.dano, cd.bloqueio, cs.cura,
               (ca.carta_id IS NOT NULL)::int + (cd.carta_id IS NOT NULL)::int
                 + (cs.carta_id IS NOT NULL)::int AS subclasses
        FROM carta c LEFT JOIN carta_ataque ca ON ca.carta_id = c.id
             LEFT JOIN carta_defesa cd ON cd.carta_id = c.id LEFT JOIN carta_suporte cs ON cs.carta_id = c.id
        ORDER BY c.id""")}


def _novo_jogador() -> int:
    sufixo = uuid.uuid4().hex[:8]
    jogador = contas._inserir_conta(f"teste_i3{sufixo}", f"teste_i3{sufixo}@teste.dev", _HASH)
    with transacao() as cur:
        cur.execute("""INSERT INTO progresso (jogador_id, xp) VALUES (%s, 1000000)
                       ON CONFLICT (jogador_id) DO UPDATE SET xp = EXCLUDED.xp""", (jogador,))
        mochila.garantir_kit(cur, jogador)
    return jogador


def _esvaziar(jogador: int) -> None:
    _sql("DELETE FROM item WHERE jogador_id = %s", (jogador,))


def _dar(jogador: int, carta: int, qtd: int = 1) -> int:
    with transacao() as cur:
        tocados, resto = mochila.guardar(cur, jogador, carta, qtd, None)
    assert resto == 0
    return tocados[0]


@pytest.fixture(autouse=True)
def _limpar():
    yield
    with transacao() as cur:
        cur.execute("""DELETE FROM partida WHERE criada_por IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_i3%')""")
        cur.execute("DELETE FROM usuario WHERE id IN (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_i3%')")


class _Campo:
    """Partida clássica só com o herói (Clérigo), sem inimigos do spawn, baús nem chão, e uma
    faixa reta de chão livre (sem pedra/parede, que seguram projétil) para montar a cena."""

    def __init__(self):
        self.heroi = _novo_jogador()
        _esvaziar(self.heroi)
        self.pid = partidas.criar(self.heroi, 1, CLERIGO)
        for tabela in ("inimigo", "bau_mapa"):
            _sql(f"DELETE FROM {tabela} WHERE partida_id = %s", (self.pid,))
        _sql("DELETE FROM item WHERE partida_id = %s AND local = 'CHAO'", (self.pid,))
        regiao = _sql("SELECT regiao_id FROM partida WHERE id = %s", (self.pid,))[0]["regiao_id"]
        self.tiles = {(r["x"], r["y"]): r["livre"] for r in _sql(
            """SELECT t.x, t.y, te.transitavel AND t.terreno_id NOT IN (6, 8) AS livre
               FROM tile t JOIN terreno te ON te.id = t.terreno_id WHERE t.regiao_id = %s""", (regiao,))}

    def faixa(self, comprimento: int) -> tuple[int, int]:
        """Origem com `comprimento` tiles livres à direita; o herói vai para lá com 2 ações."""
        for o in sorted(self.tiles, key=lambda p: (abs(p[0] - 16) + abs(p[1] - 16), p)):
            if all(self.tiles.get((o[0] + k, o[1] + dy), False)
                   for k in range(comprimento + 1) for dy in (-1, 0, 1)):
                _sql("UPDATE participacao SET x = %s, y = %s, acoes = 2 WHERE partida_id = %s AND jogador_id = %s",
                     (o[0], o[1], self.pid, self.heroi))
                return o
        raise AssertionError(f"nenhuma faixa livre de {comprimento}")

    def inimigo(self, pos: tuple[int, int]) -> int:
        with transacao() as cur:
            novo = partidas._inserir_inimigo(cur, self.pid, GOBLIN, pos[0], pos[1])
            cur.execute("UPDATE inimigo SET vida_atual = 30 WHERE id = %s", (novo["id"],))
        return novo["id"]

    def efeitos(self, inimigo_id: int) -> dict:
        return {r["efeito"]: r["rodadas"] for r in _sql(
            "SELECT efeito, rodadas FROM efeito_ativo WHERE partida_id = %s AND alvo_tipo = 'INIMIGO' AND alvo_id = %s",
            (self.pid, inimigo_id))}

    def acoes(self) -> int:
        return _sql("SELECT acoes FROM participacao WHERE partida_id = %s AND jogador_id = %s",
                    (self.pid, self.heroi))[0]["acoes"]


# ------------------------------------------------------------------ catálogo
def test_catalogo_tem_75_itens_com_forma_raridade_e_icone_da_arte():
    arte = {e["id"]: e for e in json.load(open(ARTE, encoding="utf-8"))}
    cartas = _cartas()
    assert set(range(1, 76)) <= set(cartas) and set(arte) == set(range(1, 76))
    for cid, e in arte.items():
        c = cartas[cid]
        assert (c["forma"], c["raridade"], c["icone"]) == (e["forma"], e["raridade"], e["icone"]), cid
        assert cid < 48 or c["nome"] == e["nome"], cid          # a arte encurta alguns nomes da v1 (Chá)
        assert (c["largura"], c["altura"]) == formas.dimensoes(c["forma"]), cid
        assert os.path.isfile(os.path.join(ICONES, c["icone"] + ".png")), c["icone"]


def test_itens_novos_batem_com_o_contrato():
    cartas = _cartas()
    for cid, (tipo, raridade, forma, padrao, params, alcance, valor, efeito) in CONTRATO.items():
        c = cartas[cid]
        assert (c["tipo_item"], c["raridade"], c["forma"], c["padrao"]) == (tipo, raridade, forma, padrao), cid
        assert params.items() <= c["padrao_params"].items(), cid
        assert c["alcance"] == alcance, cid
        assert (c["dano"] if c["categoria"] == "ATAQUE" else c["bloqueio"] if c["categoria"] == "DEFESA"
                else c["cura"]) == valor, cid
        assert (efeito is None and c["efeito"] is None) or (c["efeito"], c["efeito_duracao"]) == efeito, cid
        assert c["descricao"] and len(c["descricao"]) <= 120, cid
        assert c["preco"] == PRECO_TESOURO.get(cid, PRECO_RARIDADE[raridade]), cid
    assert cartas[ARCO_LONGO]["municao"] == "FLECHA" and cartas[FLECHA_VENENOSA]["municao"] == "FLECHA"
    assert cartas[52]["empilha"] == 4 and cartas[FLECHA_VENENOSA]["empilha"] == 12


def test_toda_carta_tem_uma_subclasse_coerente_com_a_categoria():
    for cid, c in _cartas().items():
        assert c["subclasses"] == 1, cid
        coluna = {"ATAQUE": "dano", "DEFESA": "bloqueio", "SUPORTE": "cura"}[c["categoria"]]
        assert c[coluna] is not None, cid
    # tesouro, amuleto e material não atacam nem defendem
    assert all(c["categoria"] == "SUPORTE" for c in _cartas().values()
               if c["tipo_item"] in ("TESOURO", "AMULETO", "MATERIAL"))


def test_magias_que_ja_existiam_ganham_o_padrao_da_secao_5():
    cartas = _cartas()
    for cid, (padrao, params) in MAGIAS.items():
        assert (cartas[cid]["padrao"], cartas[cid]["padrao_params"]) == (padrao, params), cid
    assert (cartas[15]["efeito"], cartas[22]["efeito"]) == ("INVISIVEL", "ACELERADO")
    # o alcance do cone só aponta a direção (precisa de 1+); os de alcance 0 saem do herói
    assert cartas[9]["alcance"] == 2 and cartas[22]["alcance"] == 0 and cartas[15]["alcance"] == 0
    assert (cartas[1]["alcance"], cartas[8]["alcance"], cartas[12]["alcance"]) == (4, 3, 3)


def test_amuletos_tem_o_passivo_e_nao_empilham():
    cartas = _cartas()
    for cid in AMULETOS:
        assert cartas[cid]["bonus"] == BONUS[cid] and cartas[cid]["empilha"] == 1
    assert all(c["bonus"] == {} for cid, c in cartas.items() if cid not in AMULETOS)
    with pytest.raises(RegraErro):                   # passivo só em amuleto
        _sql("UPDATE carta SET bonus = '{\"passos\": 1}' WHERE id = %s", (FLECHA,))
    with pytest.raises(RegraErro):                   # chave que ninguém soma
        _sql("UPDATE carta SET bonus = '{\"voar\": 1}' WHERE id = 68")


def test_efeitos_novos_valem_em_toda_check_de_efeito():
    for tabela, restricao in (("carta", "ck_carta_efeito"), ("tipo_inimigo", "ck_tipo_inimigo_efeito"),
                              ("efeito_ativo", "ck_efeito_ativo_efeito"), ("tile_perigo", "ck_tile_perigo_efeito")):
        definicao = _sql("""SELECT pg_get_constraintdef(oid) AS d FROM pg_constraint
                            WHERE conname = %s AND conrelid = %s::regclass""", (restricao, tabela))[0]["d"]
        assert all(e in definicao for e in EFEITOS_NOVOS), tabela


# ------------------------------------------------------------------ RN53 e golpes dos itens novos
@pytest.mark.parametrize("carta", [68, 72, VENENO_ARANHA])
def test_amuleto_e_material_nao_se_lancam(carta):
    campo = _Campo()
    o = campo.faixa(1)
    item = _dar(campo.heroi, carta)
    with pytest.raises(RegraErro, match="RN53"):
        partidas.lancar(campo.pid, campo.heroi, item, o[0], o[1])
    assert campo.acoes() == 2                                       # nada foi gasto
    assert _sql("SELECT 1 FROM item WHERE id = %s", (item,))


def test_arco_longo_acerta_a_6_tiles_com_flecha_venenosa():
    campo = _Campo()
    o = campo.faixa(6)
    alvo = campo.inimigo((o[0] + 6, o[1]))
    arco = _dar(campo.heroi, ARCO_LONGO)
    _dar(campo.heroi, FLECHA_VENENOSA, 3)
    r = partidas.lancar(campo.pid, campo.heroi, arco, o[0] + 6, o[1])
    assert r["efeito"] == 6                                         # 5 do arco + 1 da flecha venenosa
    assert campo.efeitos(alvo) == {"VENENO": 2}
    assert _sql("SELECT quantidade FROM item WHERE jogador_id = %s AND carta_id = %s",
                (campo.heroi, FLECHA_VENENOSA))[0]["quantidade"] == 2


def test_chicote_puxa_e_faz_sangrar():
    campo = _Campo()
    o = campo.faixa(3)
    alvo = campo.inimigo((o[0] + 3, o[1]))
    r = partidas.lancar(campo.pid, campo.heroi, _dar(campo.heroi, CHICOTE), o[0] + 3, o[1])
    assert r["efeito"] == 2 and r["movimentos"][0]["para"] == [o[0] + 2, o[1]]
    assert campo.efeitos(alvo) == {"SANGRAMENTO": 1}


def test_raizes_prendem_todos_em_volta_do_alvo():
    campo = _Campo()
    o = campo.faixa(4)
    ids = [campo.inimigo((o[0] + 3, o[1])), campo.inimigo((o[0] + 4, o[1]))]
    r = partidas.lancar(campo.pid, campo.heroi, _dar(campo.heroi, RAIZES), o[0] + 3, o[1])
    assert {a["id"] for a in r["alvos"]} == set(ids)
    assert all(campo.efeitos(i) == {"PRESO": 2} for i in ids)


# ------------------------------------------------------------------ receitas
@pytest.mark.parametrize("a, b, resultado", [(FLECHA, VENENO_ARANHA, FLECHA_VENENOSA),
                                             (POCAO_VIDA, ERVA_VERMELHA, POCAO_GRANDE)])
def test_receitas_novas(a, b, resultado):
    jogador = _novo_jogador()
    _esvaziar(jogador)
    item_a, item_b = _dar(jogador, a), _dar(jogador, b)
    m = mochila.combinar_fora(jogador, item_a, item_b)
    assert [i["carta_id"] for i in m["mochila"]["itens"]] == [resultado]
    receitas = {(r["carta_a"], r["carta_b"]): r["resultado"] for r in mochila.catalogo()["receitas"]}
    assert receitas[tuple(sorted((a, b)))] == resultado


# ------------------------------------------------------------------ loot e Mercador
def test_drops_dos_inimigos_trazem_os_itens_novos():
    drops = {(r["tipo_inimigo_id"], r["carta_id"]) for r in _sql("SELECT * FROM drop_inimigo")}
    assert (ARANHA, VENENO_ARANHA) in drops and (DRAGAO, OVO_DRAGAO) in drops
    assert not any(c == VENENO_ARANHA for t, c in drops if t != ARANHA)   # só a aranha tem veneno
    assert not any(c == OVO_DRAGAO for t, c in drops if t != DRAGAO)
    bau = _sql("SELECT d.raridade, d.carta_id, c.raridade AS da_carta, c.tipo_item FROM drop_raridade d "
               "JOIN carta c ON c.id = d.carta_id WHERE d.carta_id >= 48")
    em_algum = {c for _, c in drops} | {r["carta_id"] for r in bau}
    assert set(NOVOS) <= em_algum                                   # todo item novo cai em algum lugar
    for r in bau:                                                   # baú nunca dá item acima da raridade dele
        assert RARIDADES.index(r["raridade"]) >= RARIDADES.index(r["da_carta"]), r
    amuletos = [r for r in bau if r["tipo_item"] == "AMULETO"]
    assert {r["carta_id"] for r in amuletos} == set(AMULETOS)
    assert all(RARIDADES.index(r["raridade"]) >= RARIDADES.index("RARO") for r in amuletos)


def test_mercador_oferece_itens_novos_mas_nao_material():
    hoje = datetime.date(2026, 10, 4)
    vistos = set()
    for d in range(120):
        vistos |= {r["carta_id"] for r in _sql("SELECT carta_id FROM fn_estoque_mercador(%s)",
                                                (hoje + datetime.timedelta(days=d),))}
    tipos = {r["id"]: r["tipo_item"] for r in _sql("SELECT id, tipo_item FROM carta")}
    novos = vistos & set(NOVOS)
    assert len(novos) >= 10 and novos & set(AMULETOS)
    assert not any(tipos[c] in ("MATERIAL", "TESOURO") for c in vistos)


def test_vitrine_do_mercador_manda_a_forma():
    jogador = _novo_jogador()
    estoque = mercador.ver(jogador)["estoque"]
    assert all({"forma", "padrao", "bonus"} <= set(e) for e in estoque)


def test_material_se_vende_pela_metade():
    jogador = _novo_jogador()
    _sql("INSERT INTO item (carta_id, jogador_id, local, quantidade) VALUES (%s, %s, 'BAU', 4)",
         (VENENO_ARANHA, jogador))
    item = _sql("SELECT id FROM item WHERE jogador_id = %s AND carta_id = %s", (jogador, VENENO_ARANHA))[0]["id"]
    assert _sql("SELECT fn_valor_venda(%s) AS v", (item,))[0]["v"] == 20


# ------------------------------------------------------------------ kit inicial
def test_kit_inicial_cabe_na_mochila_6x4_com_as_formas():
    jogador = _novo_jogador()
    m = _sql("SELECT largura, altura FROM mochila WHERE jogador_id = %s", (jogador,))[0]
    assert (m["largura"], m["altura"]) == (6, 4)
    na_mochila = {}
    for r in _sql("SELECT carta_id, quantidade FROM item WHERE jogador_id = %s AND local = 'MOCHILA'", (jogador,)):
        na_mochila[r["carta_id"]] = na_mochila.get(r["carta_id"], 0) + r["quantidade"]
    assert na_mochila == dict(mochila.KIT_MOCHILA)
    no_bau = {r["carta_id"] for r in _sql("SELECT carta_id FROM item WHERE jogador_id = %s AND local = 'BAU'",
                                          (jogador,))}
    assert no_bau == {c for c, _ in mochila.KIT_BAU}
