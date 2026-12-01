"""Pacote D: arquétipos da IA, telegrafia → execução, efeitos e duração, drops e baús.

A primeira metade é pura (ia.py, efeitos.py); a segunda roda contra o banco de desenvolvimento
(PGDATABASE), montando cenários pequenos dentro de uma partida real da Floresta.
"""
from __future__ import annotations

import random
import uuid

import bcrypt
import pytest

from motor import chao, contas, efeitos, ia, mochila, partidas, spawn, turno
from motor.banco import RegraErro, consultar, transacao
from motor.grade import ao_alcance, caminho, distancia, vizinhos


def tudo_livre(_):
    return True


def I(id_, pos, dano=3, **kw):  # noqa: E743 — atalho dos testes
    return ia.Inimigo(id_, pos, dano, **kw)


# ================================================================== IA pura
def test_matilha_ganha_bonus_com_companheiro_ao_lado_do_alvo():
    alvo = ia.Alvo(9, (10, 10))
    sozinho = ia.planejar([I(1, (10, 12), 4, arquetipo="MATILHA", passos=5)], [alvo], tudo_livre)
    assert sozinho[0].tipo == "atacar" and sozinho[0].dano == 4
    bando = ia.planejar([I(1, (10, 12), 4, arquetipo="MATILHA", passos=5),
                         I(2, (11, 10), 4, arquetipo="MATILHA", passos=5)], [alvo], tudo_livre)
    assert [a.dano for a in bando] == [4 + ia.BONUS_MATILHA, 4 + ia.BONUS_MATILHA]


def test_matilha_prefere_o_alvo_que_ja_esta_cercado():
    cercado, livre = ia.Alvo(1, (10, 14)), ia.Alvo(2, (10, 6))
    lobos = [I(1, (10, 10), 4, arquetipo="MATILHA", passos=5), I(2, (11, 14), 4, arquetipo="MATILHA", passos=5)]
    acao = ia.planejar(lobos, [cercado, livre], tudo_livre)[0]
    assert acao.ataca == 1


def test_atirador_atira_de_longe_sem_se_mexer():
    acoes = ia.planejar([I(1, (10, 14), arquetipo="ATIRADOR", alcance=4)], [ia.Alvo(9, (10, 10))], tudo_livre)
    assert acoes[0].tipo == "atacar" and acoes[0].caminho == [] and acoes[0].ataca == 9


def test_atirador_recua_quando_encostam_e_atira():
    acao = ia.planejar([I(1, (10, 10), arquetipo="ATIRADOR", alcance=4)], [ia.Alvo(9, (10, 11))], tudo_livre)[0]
    assert acao.caminho and distancia(acao.destino, (10, 11)) >= ia.DISTANCIA_CONFORTO
    assert acao.tipo == "atacar" and acao.ataca == 9


def test_atirador_longe_se_aproxima_ate_o_alcance():
    acao = ia.planejar([I(1, (10, 17), arquetipo="ATIRADOR", alcance=4)], [ia.Alvo(9, (10, 10))], tudo_livre)[0]
    assert distancia(acao.destino, (10, 10)) == 4 and acao.tipo == "atacar"


def test_investida_alinhada_telegrafa_a_linha():
    acao = ia.planejar([I(1, (10, 13), 5, arquetipo="INVESTIDA")], [ia.Alvo(9, (10, 10))], tudo_livre)[0]
    assert acao.tipo == "telegrafar" and acao.ataque == "investida" and acao.caminho == []
    assert acao.tiles == [(10, 12), (10, 11), (10, 10), (10, 9)]
    assert acao.telegrafia.dano == 7 and acao.telegrafia.tiles == tuple(acao.tiles)


def test_investida_desalinhada_se_posiciona_e_telegrafa():
    acao = ia.planejar([I(1, (13, 13), 5, arquetipo="INVESTIDA")], [ia.Alvo(9, (10, 10))], tudo_livre)[0]
    assert acao.tipo == "telegrafar" and (10, 10) in acao.tiles
    assert acao.caminho and distancia(acao.destino, (10, 10)) >= 2


def test_investida_executa_e_atropela_quem_ficou_na_linha():
    tg = ia.Telegrafia("investida", ((10, 12), (10, 11), (10, 10), (10, 9)), 7, "VENENO", 2)
    acao = ia.planejar([I(1, (10, 13), 5, arquetipo="INVESTIDA", telegrafia=tg)],
                       [ia.Alvo(8, (10, 11)), ia.Alvo(9, (10, 10)), ia.Alvo(7, (11, 11))], tudo_livre)[0]
    assert acao.tipo == "investida" and acao.atingidos == [8, 9]
    assert acao.destino == (10, 9) and acao.dano == 7 and acao.efeito == "VENENO"


def test_investida_para_antes_de_obstaculo_e_quem_saiu_escapa():
    tg = ia.Telegrafia("investida", ((10, 12), (10, 11), (10, 10), (10, 9)), 7)
    acao = ia.planejar([I(1, (10, 13), 5, arquetipo="INVESTIDA", telegrafia=tg)],
                       [ia.Alvo(9, (11, 10))], lambda p: p != (10, 10))[0]
    assert acao.atingidos == [] and acao.destino == (10, 11)


def test_explosivo_encosta_telegrafa_e_explode_na_fase_seguinte():
    acao = ia.planejar([I(1, (10, 12), 10, arquetipo="EXPLOSIVO", passos=2, efeito="VENENO", efeito_duracao=1)],
                       [ia.Alvo(9, (10, 10))], tudo_livre)[0]
    assert acao.tipo == "telegrafar" and acao.ataque == "explodir" and acao.destino == (10, 11)
    assert set(acao.tiles) == set(ao_alcance((10, 11), 1))
    boom = ia.planejar([I(1, (10, 11), 10, arquetipo="EXPLOSIVO", telegrafia=acao.telegrafia),
                        I(2, (11, 11), 3, vida=5)],
                       [ia.Alvo(9, (10, 10)), ia.Alvo(8, (14, 14))], tudo_livre)
    assert boom[0].tipo == "explodir" and boom[0].atingidos == [9] and boom[0].inimigos_atingidos == [2]
    assert len(boom) == 1          # o goblin caiu na explosão e não age


def test_xama_cura_o_aliado_mais_ferido():
    xama = I(1, (10, 10), 2, arquetipo="XAMA", alcance=3, vida=9, vida_maxima=9)
    ferido = I(2, (12, 10), vida=4, vida_maxima=10)
    acao = ia.planejar([xama, ferido], [ia.Alvo(9, (25, 25))], tudo_livre)[0]
    assert acao.tipo == "curar" and acao.aliado == 2 and acao.valor == ia.CURA_XAMA


def test_xama_da_escudo_na_linha_de_frente_quando_ninguem_esta_ferido():
    xama = I(1, (10, 10), 2, arquetipo="XAMA", alcance=3, vida=9, vida_maxima=9)
    frente = I(2, (10, 13), vida=10, vida_maxima=10)
    acao = ia.planejar([xama, frente], [ia.Alvo(9, (10, 17))], tudo_livre)[0]
    assert acao.tipo == "efeito" and acao.efeito == "ESCUDO" and acao.aliado == 2 and acao.valor == ia.ESCUDO_XAMA


def test_tanque_se_vira_para_o_alvo():
    acao = ia.planejar([I(1, (10, 10), arquetipo="TANQUE", passos=2)], [ia.Alvo(9, (14, 10))], tudo_livre)[0]
    assert acao.frente == (1, 0)


def test_emboscada_espera_oculta_rasteja_e_se_revela_com_bonus():
    aranha = I(1, (10, 10), 4, arquetipo="EMBOSCADA", oculto=True, passos=4)
    longe = I(2, (0, 0), percepcao=1)                                                   # um aliado visível
    assert ia.planejar([aranha, longe], [ia.Alvo(9, (10, 18))], tudo_livre) == []      # longe: nem se mexe
    rasteja = ia.planejar([aranha, longe], [ia.Alvo(9, (10, 16))], tudo_livre)[0]
    assert rasteja.caminho == [(10, 11), (10, 12)] and not rasteja.revelado and rasteja.ataca is None
    bote = ia.planejar([aranha, longe], [ia.Alvo(9, (10, 13))], tudo_livre)[0]
    assert bote.revelado and bote.tipo == "atacar" and bote.dano == 4 + ia.BONUS_EMBOSCADA


def test_emboscada_sozinha_sai_da_nevoa():
    aranha = I(1, (10, 10), 4, arquetipo="EMBOSCADA", oculto=True, passos=4)
    acao = ia.planejar([aranha], [ia.Alvo(9, (30, 30))], tudo_livre)[0]
    assert acao.revelado and acao.caminho == []


def test_congelado_nao_age_e_perde_a_telegrafia():
    tg = ia.Telegrafia("investida", ((10, 12), (10, 11)), 7)
    acao = ia.planejar([I(1, (10, 13), arquetipo="INVESTIDA", telegrafia=tg, impedido="CONGELADO")],
                       [ia.Alvo(9, (10, 11))], tudo_livre)[0]
    assert acao.tipo == "efeito" and acao.efeito == "CONGELADO" and acao.telegrafia_cancelada and not acao.caminho


def test_lento_anda_dois_a_menos():
    acao = ia.planejar([I(1, (10, 10), passos=3, lento=True)], [ia.Alvo(9, (10, 16))], tudo_livre)[0]
    assert len(acao.caminho) == 1


def test_relato_so_tem_os_campos_do_tipo():
    r = ia.AcaoInimigo(1, "atacar", caminho=[(1, 2)], ataca=9, dano=3).relato()
    assert r == {"tipo": "atacar", "inimigo_id": 1, "caminho": [[1, 2]], "ataca": 9, "dano": 3,
                 "efeito": None, "efeito_duracao": 0}
    t = ia.AcaoInimigo(1, "telegrafar", tiles=[(1, 1)], dano=5, ataque="explodir").relato()
    assert t["ataque"] == "explodir" and t["tiles"] == [[1, 1]]


def test_telegrafia_vai_e_volta_do_json():
    tg = ia.Telegrafia("explodir", ((1, 2), (3, 4)), 10, "VENENO", 1)
    assert ia.Telegrafia.de_json(tg.para_json()) == tg and ia.Telegrafia.de_json(None) is None


# ================================================================== efeitos puros
def E(efeito, rodadas=1, alvo=("JOGADOR", 1), id_=1):
    return efeitos.EfeitoAtivo(id_, alvo[0], alvo[1], efeito, rodadas, efeitos.INTENSIDADE[efeito])


def test_recursos_do_jogador_sob_efeitos():
    assert efeitos.recursos_do_jogador(2, 3, [E("CONGELADO")]) == (0, 0)
    assert efeitos.recursos_do_jogador(2, 3, [E("ATORDOADO")]) == (1, 3)
    assert efeitos.recursos_do_jogador(2, 5, [E("LENTO")]) == (2, 3)
    assert efeitos.recursos_do_jogador(2, 1, [E("LENTO"), E("ATORDOADO")]) == (1, 0)
    assert efeitos.recursos_do_jogador(2, 3, [E("VENENO")]) == (2, 3)


def test_dano_por_rodada_e_impedimento():
    lista = [E("VENENO"), E("QUEIMADURA"), E("LENTO"), E("ATORDOADO"), E("CONGELADO")]
    assert efeitos.dano_da_rodada(lista) == [("VENENO", 2), ("QUEIMADURA", 3)]
    assert efeitos.impedimento(lista) == "CONGELADO" and efeitos.impedimento([E("LENTO")]) is None


def test_duracao_decresce_e_acaba():
    continuam, acabaram = efeitos.decrementar([E("VENENO", 2, id_=1), E("LENTO", 1, id_=2)])
    assert [(e.id, e.rodadas) for e in continuam] == [(1, 1)] and [e.id for e in acabaram] == [2]


def test_sangramento_nao_derruba():
    assert efeitos.dano_sangramento(3, [E("SANGRAMENTO")], 10) == 3
    assert efeitos.dano_sangramento(5, [E("SANGRAMENTO")], 3) == 2
    assert efeitos.dano_sangramento(5, [E("VENENO")], 10) == 0


# ================================================================== no banco
_HASH = bcrypt.hashpw(b"sem-login", bcrypt.gensalt(4)).decode("ascii")   # conta só para o motor (barata)


def _novo_jogador() -> int:
    sufixo = uuid.uuid4().hex[:8]
    return contas._inserir_conta(f"teste_d{sufixo}", f"teste_d{sufixo}@teste.dev", _HASH)


def _apagar():
    with transacao() as cur:
        cur.execute("""DELETE FROM partida WHERE criada_por IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_d%')""")
        cur.execute("""DELETE FROM usuario WHERE id IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_d%')""")


ARENA = 99          # região só de grama, criada para os testes (as do jogo têm pedra e água demais)


@pytest.fixture(scope="module")
def arena():
    with transacao() as cur:
        cur.execute("""INSERT INTO regiao (id, nome, descricao) VALUES (%s, 'Arena de teste D', 'só grama')
                       ON CONFLICT (id) DO NOTHING""", (ARENA,))
        cur.execute("""INSERT INTO tile (regiao_id, x, y, terreno_id)
                       SELECT %s, x, y, 1 FROM generate_series(0, 31) x, generate_series(0, 31) y
                       ON CONFLICT DO NOTHING""", (ARENA,))
    yield ARENA
    _apagar()
    with transacao() as cur:
        cur.execute("DELETE FROM partida WHERE regiao_id = %s", (ARENA,))
        cur.execute("DELETE FROM regiao WHERE id = %s", (ARENA,))


@pytest.fixture()
def cena(arena):
    """Partida na arena com 1 jogador (Guerreiro) num descampado; os inimigos do spawn viram corpos distantes."""
    jogador = _novo_jogador()
    pid = partidas.criar(jogador, arena, 1)
    yield _Cena(pid, jogador)
    _apagar()


class _Cena:
    def __init__(self, pid: int, jogador: int):
        self.pid, self.jogador = pid, jogador
        self.centro = self._achar_centro()
        self.mover_jogador(self.jogador, (0, 0))
        self.vivos_do_spawn = [r["id"] for r in consultar(
            "SELECT id FROM inimigo WHERE partida_id = %s", (pid,))]

    def _achar_centro(self) -> tuple[int, int]:
        """Afasta o que o spawn espalhou (inimigos para a borda de cima, baús e loots para a de baixo)
        e devolve o meio da arena, livre num raio de 6."""
        with transacao() as cur:
            self._para_a_borda(cur, "inimigo", 0)
            self._para_a_borda(cur, "bau_mapa", 31)
            cur.execute("UPDATE item SET y = 30 WHERE partida_id = %s AND local = 'CHAO'", (self.pid,))
        return 16, 16

    def _para_a_borda(self, cur, tabela: str, linha: int) -> None:
        cur.execute(f"SELECT id, x, y FROM {tabela} WHERE partida_id = %s ORDER BY id", (self.pid,))
        linhas = cur.fetchall()
        vagas = iter(x for x in range(0, 32, 2) if (x, linha) not in {(r["x"], r["y"]) for r in linhas})
        for r in linhas:
            if r["y"] != linha:
                cur.execute(f"UPDATE {tabela} SET x = %s, y = %s WHERE id = %s", (next(vagas), linha, r["id"]))

    def pos(self, rel: tuple[int, int]) -> tuple[int, int]:
        return self.centro[0] + rel[0], self.centro[1] + rel[1]

    def mover_jogador(self, jogador: int, rel: tuple[int, int]) -> None:
        x, y = self.pos(rel)
        with transacao() as cur:
            cur.execute("UPDATE participacao SET x = %s, y = %s WHERE partida_id = %s AND jogador_id = %s",
                        (x, y, self.pid, jogador))

    def inimigo(self, tipo: int, rel: tuple[int, int], **campos) -> int:
        x, y = self.pos(rel)
        with transacao() as cur:
            novo = partidas._inserir_inimigo(cur, self.pid, tipo, x, y)
            if campos:                                   # nomes de coluna vêm só dos próprios testes
                sets = ", ".join(f"{coluna} = %s" for coluna in campos)
                cur.execute(f"UPDATE inimigo SET {sets} WHERE id = %s", (*campos.values(), novo["id"]))
        return novo["id"]

    def limpar_spawn(self) -> None:
        """Mata os inimigos do spawn (ficam como corpos longe) — chame depois de pôr os do teste."""
        with transacao() as cur:
            cur.execute("UPDATE inimigo SET vida_atual = 0, drop_feito = true WHERE id = ANY(%s)",
                        (self.vivos_do_spawn,))

    def eu(self, jogador: int | None = None) -> dict:
        return consultar("SELECT * FROM participacao WHERE partida_id = %s AND jogador_id = %s",
                         (self.pid, jogador or self.jogador))[0]

    def ini(self, inimigo_id: int) -> dict:
        return consultar("SELECT * FROM inimigo WHERE id = %s", (inimigo_id,))[0]

    def efeitos_de(self, alvo_tipo: str, alvo_id: int) -> dict[str, int]:
        return {r["efeito"]: r["rodadas"] for r in consultar(
            "SELECT efeito, rodadas FROM efeito_ativo WHERE partida_id = %s AND alvo_tipo = %s AND alvo_id = %s",
            (self.pid, alvo_tipo, alvo_id))}

    def rodada(self) -> dict:
        with transacao() as cur:
            cur.execute("UPDATE participacao SET pronto = true WHERE partida_id = %s", (self.pid,))
        r = partidas.fase_inimigos(self.pid)
        assert r is not None
        return r

    def dar_carta(self, carta: int, qtd: int = 1) -> int:
        """Põe a carta na mochila do jogador (v2: itens com id); devolve o id da instância."""
        with transacao() as cur:
            tocados, resto = mochila.guardar(cur, self.jogador, carta, qtd, None)
        assert resto == 0
        return tocados[-1]

    def item(self, carta: int) -> int:
        """Id do item do kit inicial com essa carta (espada, arco, escudo...)."""
        return _item_de(self.jogador, carta)

    def no_chao(self, x: int, y: int) -> int:
        """Unidades no chão do tile (drops, baús): instâncias de item no local CHAO."""
        return consultar("""SELECT coalesce(sum(quantidade), 0)::int AS n FROM item
                            WHERE partida_id = %s AND local = 'CHAO' AND x = %s AND y = %s""",
                         (self.pid, x, y))[0]["n"]


def _item_de(jogador: int, carta: int) -> int | None:
    linhas = consultar("""SELECT id FROM item WHERE jogador_id = %s AND local = 'MOCHILA' AND carta_id = %s
                          ORDER BY id LIMIT 1""", (jogador, carta))
    return linhas[0]["id"] if linhas else None


def _acoes(r: dict, tipo: str) -> list[dict]:
    return [a for a in r["acoes"] if a["tipo"] == tipo]


def test_intensidade_do_banco_e_a_do_motor():
    for efeito, valor in efeitos.INTENSIDADE.items():
        assert consultar("SELECT fn_intensidade_efeito(%s) AS v", (efeito,))[0]["v"] == valor


def test_catalogo_de_inimigos_tem_arquetipos_e_elenco():
    tipos = {r["id"]: r for r in consultar("SELECT * FROM tipo_inimigo")}
    assert tipos[6]["arquetipo"] == "INVESTIDA" and tipos[6]["efeito"] == "VENENO" and tipos[8]["vida_maxima"] == 160
    assert tipos[14]["arquetipo"] == "EMBOSCADA" and tipos[4]["divide_em"] == 15 and tipos[19]["chefe"]
    elenco = consultar("SELECT tipo_inimigo_id AS t, peso FROM inimigo_regiao WHERE regiao_id = 1 ORDER BY 1")
    assert {(r["t"], r["peso"]) for r in elenco} >= set(spawn.ELENCO_PADRAO[1])
    cartas = {r["id"]: (r["efeito"], r["efeito_duracao"])
              for r in consultar("SELECT id, efeito, efeito_duracao FROM carta")}
    # v3 (contrato do gelo): a Lança congela o 1º e o Sopro deixa o cone lento
    assert cartas[1] == ("CONGELADO", 1) and cartas[9] == ("LENTO", 2) and cartas[3] == (None, None)


def test_criar_poe_baus_e_estado_traz_os_campos_novos(cena):
    estado = partidas.estado(cena.pid)
    assert len(estado["baus"]) >= spawn.QTD_BAUS
    assert all(b["raridade"] in spawn.RARIDADES and not b["aberto"] for b in estado["baus"])
    ini = estado["inimigos"][0]
    assert {"arquetipo", "sprite", "tamanho", "efeitos", "telegrafia", "fase", "escudo", "frente"} <= set(ini)
    assert estado["jogadores"][0]["efeitos"] == []


def test_bruto_bate_e_aplica_o_efeito_que_dura_uma_rodada(cena):
    yeti = cena.inimigo(7, (1, 0))
    cena.limpar_spawn()
    r = cena.rodada()
    golpe = _acoes(r, "atacar")[0]
    assert golpe["inimigo_id"] == yeti and golpe["dano"] == 7 and golpe["vida"] == 93 and golpe["distancia"] == 1
    assert cena.efeitos_de("JOGADOR", cena.jogador) == {"LENTO": 1}
    assert cena.eu()["passos"] == 1                               # Guerreiro: 3 − 2
    assert partidas.estado(cena.pid)["jogadores"][0]["efeitos"] == [{"efeito": "LENTO", "rodadas": 1}]
    cena.inimigo(1, (5, 5))                                       # (antes: matar o último daria vitória)
    with transacao() as cur:                                      # o yeti sai de cena para o lento expirar
        cur.execute("UPDATE inimigo SET vida_atual = 0, drop_feito = true WHERE id = %s", (yeti,))
    cena.rodada()
    assert cena.efeitos_de("JOGADOR", cena.jogador) == {} and cena.eu()["passos"] == 3


def test_investida_telegrafada_acerta_quem_fica_e_erra_quem_sai(cena):
    escorpiao = cena.inimigo(6, (3, 0))
    cena.limpar_spawn()
    r = cena.rodada()
    tele = _acoes(r, "telegrafar")[0]
    assert tele["ataque"] == "investida" and list(cena.pos((0, 0))) in tele["tiles"]
    visto = next(i for i in partidas.estado(cena.pid)["inimigos"] if i["id"] == escorpiao)
    assert visto["telegrafia"]["dano"] == 7 and len(visto["telegrafia"]["tiles"]) == 4
    r = cena.rodada()                                             # ficou parado na linha
    inv = _acoes(r, "investida")[0]
    assert inv["atingidos"] == [{"jogador": cena.jogador, "vida": 93, "escudo": 0}]
    assert cena.efeitos_de("JOGADOR", cena.jogador) == {"VENENO": 2}
    assert cena.ini(escorpiao)["telegrafia"] is None


def test_investida_esquivada(cena):
    cena.inimigo(6, (3, 0))
    cena.limpar_spawn()
    cena.rodada()
    cena.mover_jogador(cena.jogador, (0, 2))                     # sai da linha marcada
    r = cena.rodada()
    assert _acoes(r, "investida")[0]["atingidos"] == [] and cena.eu()["vida"] == 100


def test_explosivo_explode_sem_drop_e_fere_aliados(cena):
    cogumelo = cena.inimigo(12, (0, 1))
    goblin = cena.inimigo(1, (1, 1))
    cena.limpar_spawn()
    with transacao() as cur:                                      # o goblin fica parado dentro da explosão
        efeitos.aplicar(cur, cena.pid, "INIMIGO", goblin, "CONGELADO", 3)
    r = cena.rodada()
    assert _acoes(r, "telegrafar")[0]["inimigo_id"] == cogumelo
    cena.mover_jogador(cena.jogador, (0, 0))
    r = cena.rodada()
    boom = _acoes(r, "explodir")[0]
    assert boom["atingidos"][0]["jogador"] == cena.jogador
    assert {"inimigo": goblin, "vida": 0} in boom["inimigos_atingidos"]
    assert cena.ini(cogumelo)["vida_atual"] == 0
    assert [m["inimigo_id"] for m in r["mortes"]] == [goblin]      # o cogumelo não deixa loot
    assert r["situacao"] == "VITORIA"                            # eram os dois últimos


def test_slime_se_divide_ao_morrer_e_nao_da_vitoria(cena):
    slime = cena.inimigo(4, (4, 0))
    cena.limpar_spawn()
    with transacao() as cur:
        cur.execute("UPDATE inimigo SET vida_atual = 0 WHERE id = %s", (slime,))
    filhos = consultar("SELECT tipo_inimigo_id, x, y, vida_atual FROM inimigo WHERE pai_id = %s", (slime,))
    assert len(filhos) == 2 and all(f["tipo_inimigo_id"] == 15 and f["vida_atual"] == 3 for f in filhos)
    assert consultar("SELECT situacao FROM partida WHERE id = %s", (cena.pid,))[0]["situacao"] == "EM_ANDAMENTO"
    r = cena.rodada()
    div = _acoes(r, "dividir")[0]
    assert div["inimigo_id"] == slime and len(div["novos"]) == 2


def test_drop_do_inimigo_cai_no_tile_uma_vez(cena):
    dragao = cena.inimigo(8, (6, 6))                            # Elixir com chance 1
    cena.inimigo(1, (-5, -5))
    cena.limpar_spawn()
    with transacao() as cur:
        cur.execute("UPDATE inimigo SET vida_atual = 0 WHERE id = %s", (dragao,))
        mortes = partidas.processar_mortes(cur, cena.pid)
        de_novo = partidas.processar_mortes(cur, cena.pid)
    assert de_novo == [] and len(mortes) == 1
    morte = mortes[0]
    assert 21 in [d["carta_id"] for d in morte["drops"]]
    assert morte["jogador"] is None and morte["ouro"] == 0       # morto à mão: ninguém leva abate nem ouro
    x, y = cena.pos((6, 6))
    assert cena.no_chao(x, y) == sum(d["quantidade"] for d in morte["drops"])


def test_abrir_bau_custa_acao_solta_itens_e_abre_uma_vez(cena):
    x, y = cena.pos((1, 0))
    with transacao() as cur:
        cur.execute("INSERT INTO bau_mapa (partida_id, x, y, raridade) VALUES (%s, %s, %s, 'RARO') RETURNING id",
                    (cena.pid, x, y))
        bau = cur.fetchone()["id"]
        cur.execute("INSERT INTO bau_mapa (partida_id, x, y, raridade) VALUES (%s, %s, %s, 'COMUM') RETURNING id",
                    (cena.pid, x + 3, y))
        longe = cur.fetchone()["id"]
    r = partidas.abrir_bau(cena.pid, cena.jogador, bau)
    minimo, maximo = spawn.ITENS_POR_BAU["RARO"]
    assert minimo <= len(r["itens"]) <= maximo and r["raridade"] == "RARO"
    assert cena.eu()["acoes"] == 1
    assert cena.no_chao(x, y) == sum(i["quantidade"] for i in r["itens"])
    with pytest.raises(RegraErro, match="RN23: esse baú já foi aberto"):
        partidas.abrir_bau(cena.pid, cena.jogador, bau)
    with pytest.raises(RegraErro, match="RN23: chegue ao lado"):
        partidas.abrir_bau(cena.pid, cena.jogador, longe)
    with transacao() as cur:
        cur.execute("UPDATE participacao SET acoes = 0 WHERE partida_id = %s", (cena.pid,))
        cur.execute("UPDATE bau_mapa SET x = %s WHERE id = %s", (x - 1, longe))
    with pytest.raises(RegraErro, match="RN16"):
        partidas.abrir_bau(cena.pid, cena.jogador, longe)
    assert next(b for b in partidas.estado(cena.pid)["baus"] if b["id"] == bau)["aberto"]


def test_carta_aplica_efeito_no_inimigo_e_lento_tira_passos(cena):
    orc = cena.inimigo(5, (0, 3))
    cena.limpar_spawn()
    sopro = cena.dar_carta(9)                                    # Sopro Gélido: LENTO 2 no cone (v3)
    dano = consultar("SELECT dano FROM carta_ataque WHERE carta_id = 9")[0]["dano"]
    r = partidas.lancar(cena.pid, cena.jogador, sopro, *cena.pos((0, 1)))   # o cone de 3 pega o orc
    assert r["item_id"] == sopro and r["efeito"] == dano + 2    # Guerreiro: +2
    assert cena.efeitos_de("INIMIGO", orc) == {"LENTO": 2}
    assert consultar("SELECT 1 FROM item WHERE id = %s", (sopro,)) == []   # consumível: acabou
    cena.mover_jogador(cena.jogador, (0, -3))
    r = cena.rodada()
    passo = next(a for a in r["acoes"] if a["inimigo_id"] == orc)
    assert len(passo["caminho"]) == 1                            # 3 − 2
    assert cena.efeitos_de("INIMIGO", orc) == {"LENTO": 1}
    cena.rodada()
    assert cena.efeitos_de("INIMIGO", orc) == {}


def test_congelar_cancela_a_investida(cena):
    escorpiao = cena.inimigo(6, (2, 0))
    cena.limpar_spawn()
    cena.rodada()
    assert cena.ini(escorpiao)["telegrafia"] is not None
    lanca = cena.dar_carta(1)                                    # Lança de Gelo: CONGELADO 1 (v3)
    partidas.lancar(cena.pid, cena.jogador, lanca, *cena.pos((2, 0)))
    r = cena.rodada()
    parado = next(a for a in r["acoes"] if a["inimigo_id"] == escorpiao)
    assert parado["tipo"] == "efeito" and parado["efeito"] == "CONGELADO" and parado["telegrafia_cancelada"]
    assert cena.ini(escorpiao)["telegrafia"] is None and cena.eu()["vida"] == 100


def test_veneno_tica_por_rodada_e_acaba(cena):
    cena.inimigo(1, (5, 5))
    cena.mover_jogador(cena.jogador, (-5, -5))
    cena.limpar_spawn()
    with transacao() as cur:
        efeitos.aplicar(cur, cena.pid, "JOGADOR", cena.jogador, "VENENO", 2)
    vidas = []
    for _ in range(3):
        cena.rodada()
        vidas.append(cena.eu()["vida"])
    assert vidas == [98, 96, 96]
    assert any(a["tipo"] == "efeito" and a["efeito"] == "VENENO" for a in cena.rodada()["acoes"]) is False


def test_congelado_e_atordoado_no_jogador_na_rodada_nova(cena):
    cena.inimigo(1, (5, 5))
    cena.mover_jogador(cena.jogador, (-5, -5))
    cena.limpar_spawn()
    with transacao() as cur:
        efeitos.aplicar(cur, cena.pid, "JOGADOR", cena.jogador, "CONGELADO", 2)
    cena.rodada()
    assert (cena.eu()["acoes"], cena.eu()["passos"]) == (0, 0)
    with transacao() as cur:
        efeitos.limpar(cur, cena.pid, "JOGADOR", cena.jogador)
        efeitos.aplicar(cur, cena.pid, "JOGADOR", cena.jogador, "ATORDOADO", 2)
    cena.rodada()
    assert (cena.eu()["acoes"], cena.eu()["passos"]) == (1, 3)


def test_sangramento_ao_andar(cena):
    cena.inimigo(1, (5, 5))
    cena.limpar_spawn()
    with transacao() as cur:
        efeitos.aplicar(cur, cena.pid, "JOGADOR", cena.jogador, "SANGRAMENTO", 2)
    partidas.mover(cena.pid, cena.jogador, cena.pos((0, 2)))
    assert cena.eu()["vida"] == 98


def test_escudo_frontal_do_tanque_e_escudo_do_xama(cena):
    tanque = cena.inimigo(13, (1, 0), frente_x=-1, frente_y=0)   # virado para o jogador
    cena.inimigo(1, (5, 5))
    cena.limpar_spawn()
    espada = cena.item(3)                                        # Golpe de Espada do kit: 3 + 2 do Guerreiro
    r = partidas.lancar(cena.pid, cena.jogador, espada, *cena.pos((1, 0)))
    assert cena.ini(tanque)["vida_atual"] == 24 - 3              # 5 pela frente vira 3
    assert r["efeito"] == 3                                      # a jogada conta o dano que entrou
    with transacao() as cur:
        cur.execute("UPDATE inimigo SET frente_x = 1, escudo = 2 WHERE id = %s", (tanque,))
    r = partidas.lancar(cena.pid, cena.jogador, espada, *cena.pos((1, 0)))
    tanque_depois = cena.ini(tanque)
    assert tanque_depois["vida_atual"] == 21 - 3 and tanque_depois["escudo"] == 0   # pelas costas, escudo come 2
    assert r["efeito"] == 3 and cena.item(3) == espada          # a arma fica na mochila


def test_emboscada_rasteja_oculta_e_da_o_bote(cena):
    aranha = cena.inimigo(14, (0, 9))
    cena.inimigo(1, (-6, -6))                                    # aliado visível e distante: a tocaia vale
    cena.limpar_spawn()
    assert cena.ini(aranha)["oculto"]
    assert aranha not in [i["id"] for i in partidas.estado(cena.pid)["inimigos"]]
    r = cena.rodada()                                            # a 9 tiles: não percebe ninguém
    assert not [a for a in r["acoes"] if a["inimigo_id"] == aranha]
    cena.mover_jogador(cena.jogador, (0, 4))                     # a 5: rasteja 2 sem aparecer
    r = cena.rodada()
    assert not [a for a in r["acoes"] if a["inimigo_id"] == aranha]
    assert cena.ini(aranha)["oculto"] and (cena.ini(aranha)["x"], cena.ini(aranha)["y"]) == cena.pos((0, 7))
    assert aranha not in [i["id"] for i in partidas.estado(cena.pid)["inimigos"]]
    r = cena.rodada()                                            # a 3: chega e dá o bote
    bote = next(a for a in r["acoes"] if a["inimigo_id"] == aranha)
    assert bote["revelado"] and bote["tipo"] == "atacar" and bote["dano"] == 4 + ia.BONUS_EMBOSCADA
    assert aranha in [i["id"] for i in partidas.estado(cena.pid)["inimigos"]]
    assert cena.efeitos_de("JOGADOR", cena.jogador) == {"VENENO": 2}


def test_reforcos_quando_o_grupo_cresce(cena):
    outro = _novo_jogador()
    partidas.entrar(outro, cena.pid, 3)
    antes = consultar("SELECT count(*) AS n FROM inimigo WHERE partida_id = %s", (cena.pid,))[0]["n"]
    r = cena.rodada()
    chegada = _acoes(r, "invocar")[0]
    assert chegada["inimigo_id"] is None and len(chegada["novos"]) <= spawn.INIMIGOS_POR_JOGADOR_EXTRA
    depois = consultar("SELECT count(*) AS n FROM inimigo WHERE partida_id = %s", (cena.pid,))[0]["n"]
    assert depois == antes + spawn.INIMIGOS_POR_JOGADOR_EXTRA
    assert not _acoes(cena.rodada(), "invocar")                  # a conta já fechou


def test_antidoto_limpa_efeitos(cena):
    cena.inimigo(1, (5, 5))
    cena.limpar_spawn()
    with transacao() as cur:
        efeitos.aplicar(cur, cena.pid, "JOGADOR", cena.jogador, "VENENO", 3)
    antidoto = cena.dar_carta(41)
    partidas.lancar(cena.pid, cena.jogador, antidoto, *cena.pos((0, 0)))
    assert cena.efeitos_de("JOGADOR", cena.jogador) == {}


# ================================================================== onda 2 (I): mochila + inimigos juntos
FLECHA_FOGO, FLECHA_GELO, POLVORA = 25, 26, 40


def _municao_da_jogada(jogada_id: int) -> int | None:
    return consultar("SELECT municao_carta_id AS c FROM jogada WHERE id = %s", (jogada_id,))[0]["c"]


def test_flecha_de_fogo_e_de_gelo_aplicam_o_efeito_da_municao(cena):
    orc, outro = cena.inimigo(5, (0, 3)), cena.inimigo(5, (3, 0))
    cena.limpar_spawn()
    fogo, gelo, arco = cena.dar_carta(FLECHA_FOGO, 2), cena.dar_carta(FLECHA_GELO, 2), cena.item(ARCO)
    r = partidas.lancar(cena.pid, cena.jogador, arco, *cena.pos((0, 3)), municao_id=fogo)
    assert r["municao_id"] == fogo and r["efeito"] == 3 + 2 + 2          # arco + fogo + Guerreiro
    assert cena.efeitos_de("INIMIGO", orc) == {"QUEIMADURA": 2} and _municao_da_jogada(r["jogada_id"]) == FLECHA_FOGO
    partidas.lancar(cena.pid, cena.jogador, arco, *cena.pos((3, 0)), municao_id=gelo)
    assert cena.efeitos_de("INIMIGO", outro) == {"LENTO": 2}
    with transacao() as cur:
        cur.execute("UPDATE participacao SET acoes = 2 WHERE partida_id = %s", (cena.pid,))
    r = partidas.lancar(cena.pid, cena.jogador, arco, *cena.pos((3, 0)))  # sem escolher: a flecha comum
    assert _municao_da_jogada(r["jogada_id"]) == FLECHA
    assert cena.efeitos_de("INIMIGO", outro) == {"LENTO": 2}             # flecha comum não aplica nada


def test_queimadura_que_mata_conta_para_quem_flechou(cena):
    orc = cena.inimigo(5, (0, 3), vida_atual=8)
    cena.inimigo(1, (6, 6))
    cena.limpar_spawn()
    fogo = cena.dar_carta(FLECHA_FOGO, 1)
    partidas.lancar(cena.pid, cena.jogador, cena.item(ARCO), *cena.pos((0, 3)), municao_id=fogo)
    assert cena.ini(orc)["vida_atual"] == 1
    cena.mover_jogador(cena.jogador, (-6, -6))                           # longe: o orc não alcança
    r = cena.rodada()
    assert [m["jogador"] for m in r["mortes"] if m["inimigo_id"] == orc] == [cena.jogador]
    assert cena.ini(orc)["morto_por"] == cena.jogador


def test_andar_por_cima_da_aranha_oculta_e_emboscada(cena):
    aranha = cena.inimigo(14, (0, 2))
    cena.inimigo(1, (-6, -6))
    cena.limpar_spawn()
    with transacao() as cur:
        chao.soltar(cur, cena.pid, FLECHA, 3, *cena.pos((0, 1)))
    r = partidas.mover(cena.pid, cena.jogador, cena.pos((0, 3)))        # o caminho passa pela aranha
    assert r["caminho"] == [list(cena.pos((0, 1)))] and r["emboscada"]["inimigo_id"] == aranha
    assert [c["item"]["carta_id"] for c in r["coletas"]] == [FLECHA]    # pegou o que pisou antes do susto
    eu = cena.eu()
    assert (eu["x"], eu["y"]) == cena.pos((0, 1)) and eu["passos"] == 0
    assert not cena.ini(aranha)["oculto"]
    assert aranha in [i["id"] for i in partidas.estado(cena.pid)["inimigos"]]


def test_escudo_dura_uma_rodada_e_congelado_comeca_pronto(cena):
    cena.inimigo(1, (6, 6))
    cena.mover_jogador(cena.jogador, (-6, -6))
    cena.limpar_spawn()
    r = partidas.lancar(cena.pid, cena.jogador, cena.item(ESCUDO), *cena.pos((-6, -6)))
    assert r["efeito"] == 5 and cena.eu()["escudo"] == 5
    with transacao() as cur:
        efeitos.aplicar(cur, cena.pid, "JOGADOR", cena.jogador, "CONGELADO", 2)
    cena.rodada()
    eu = cena.eu()
    assert eu["escudo"] == 0 and (eu["acoes"], eu["passos"]) == (0, 0) and eu["pronto"]


def test_drop_sai_na_jogada_e_o_do_golpe_final_vai_para_a_mochila(cena):
    goblin = cena.inimigo(1, (1, 0), vida_atual=1)
    # Elixir e Garra com chance 1; o Dragão (2×2) fica fora da varredura da espada para o leste (v3)
    dragao = cena.inimigo(8, (-2, -1), vida_atual=1)
    cena.limpar_spawn()
    espada = cena.item(ESPADA)
    r = partidas.lancar(cena.pid, cena.jogador, espada, *cena.pos((1, 0)))
    assert r["situacao"] == "EM_ANDAMENTO" and [m["inimigo_id"] for m in r["mortes"]] == [goblin]
    assert r["mortes"][0]["jogador"] == cena.jogador
    assert cena.no_chao(*cena.pos((1, 0))) == sum(d["quantidade"] for d in r["mortes"][0]["drops"])
    r = partidas.lancar(cena.pid, cena.jogador, espada, *cena.pos((-1, 0)))     # (-1, 0) é do corpo dele
    assert r["situacao"] == "VITORIA" and r["mortes"][0]["inimigo_id"] == dragao
    drops = r["mortes"][0]["drops"]
    assert {21, 43} <= {d["carta_id"] for d in drops} and sum(d["guardado"] for d in drops) >= 1
    for d in drops:                                                     # o que coube está garantido
        guardados = consultar("""SELECT coalesce(sum(quantidade), 0)::int AS n FROM item
                                 WHERE jogador_id = %s AND carta_id = %s AND partida_id IS NULL
                                   AND local = 'MOCHILA'""", (cena.jogador, d["carta_id"]))[0]["n"]
        assert guardados >= d["guardado"]
    assert consultar("SELECT 1 FROM item WHERE partida_id = %s", (cena.pid,)) == []   # nada órfão no chão


def test_loot_do_chao_vem_da_tabela_de_raridade(cena):
    with transacao() as cur:
        tabela = partidas._tabela_loot(cur)
    validas = {c for linhas in tabela.values() for c, *_ in linhas}
    no_chao = partidas.estado(cena.pid)["chao"]
    assert len(no_chao) >= spawn.QTD_LOOTS and {i["carta_id"] for i in no_chao} <= validas
    rnd = random.Random(1)
    sorteadas = {spawn.sortear_loot_chao(tabela, 1, rnd)[0] for _ in range(300)}
    assert {FLECHA, 35, 44, POLVORA} <= sorteadas                       # munição, erva, moedas e pólvora


# ================================================================== partida simulada (balanceamento)
# Bots simples jogam uma partida inteira pelo motor real (gatilhos, IA, efeitos, drops) com o kit da
# v2: espada e arco (armas que ficam), flechas que acabam, escudo que dura uma rodada, ervas e bomba.
# Guerreiro e Clérigo; o Clérigo leva Bênçãos a mais (cura à distância, consumível).
ESPADA, ESCUDO, ARCO, FLECHA, BENCAO, ERVA_VERDE = 3, 11, 23, 24, 18, 35
EXTRAS_BOT = {1: {FLECHA: 12}, 3: {FLECHA: 12}}
ALCANCE_CURA, ALCANCE_ARCO = 2, 4


def _bfs(origem, livre, limite):
    rotas, fila = {origem: []}, [origem]
    while fila:
        atual = fila.pop(0)
        if len(rotas[atual]) >= limite:
            continue
        for v in vizinhos(atual):
            if v not in rotas and livre(v):
                rotas[v] = rotas[atual] + [v]
                fila.append(v)
    return rotas


def _turno_do_bot(pid: int, jogador: int, classe: int, livres: set) -> list[dict]:
    """Anda (fugindo da telegrafia) e age duas vezes; devolve as jogadas feitas."""
    estado = partidas.estado(pid)
    eu = next(j for j in estado["jogadores"] if j["id"] == jogador)
    vivos = [i for i in estado["inimigos"] if i["vida"] > 0]
    if eu["vida"] == 0 or not vivos:
        return []
    perigo = {tuple(t) for i in vivos if i.get("telegrafia") for t in i["telegrafia"]["tiles"]}
    ocupado = {(j["x"], j["y"]) for j in estado["jogadores"] if j["id"] != jogador} | \
              {(i["x"], i["y"]) for i in estado["inimigos"]}
    pos = (eu["x"], eu["y"])
    alvo = min(vivos, key=lambda i: (distancia(pos, (i["x"], i["y"])), i["vida"]))
    alcance = 1 if (classe == 1 and eu["vida"] > 40) or not _item_de(jogador, FLECHA) else ALCANCE_ARCO

    def livre(q):
        return q in livres and q not in ocupado

    alvo_pos = (alvo["x"], alvo["y"])
    destinos = [q for q in ao_alcance(alvo_pos, alcance) if livre(q) and q not in perigo]
    rota = (caminho(pos, destinos, livre) or [])[:eu["passos"]] if pos not in destinos else []
    while rota and rota[-1] in perigo:                           # não termina em tile telegrafado
        rota.pop()
    if not rota and pos in perigo:
        rotas = _bfs(pos, livre, eu["passos"])
        rota = rotas[min(rotas, key=lambda q: (q in perigo, distancia(q, alvo_pos), len(rotas[q])))]
    destino = rota[-1] if rota else pos
    if destino != pos:
        try:
            andou = partidas.mover(pid, jogador, destino)["caminho"]
            pos = tuple(andou[-1]) if andou else pos            # emboscada: parou antes da aranha
        except RegraErro:
            pass
    jogadas = []
    for _ in range(2):
        estado = partidas.estado(pid)
        if estado["situacao"] != "EM_ANDAMENTO":
            break
        jogada = _agir_bot(pid, jogador, classe, pos, estado)
        if jogada:
            jogadas.append(jogada)
    return jogadas


def _agir_bot(pid: int, jogador: int, classe: int, pos, estado: dict) -> dict | None:
    """Uma ação: cura (Clérigo), espada colado, arco de longe, escudo/erva se não há o que fazer.
    Devolve a jogada (com as mortes que ela causou) ou None."""
    eu = next(j for j in estado["jogadores"] if j["id"] == jogador)
    feridos = [j for j in estado["jogadores"]
               if 0 < j["vida"] < 60 and distancia(pos, (j["x"], j["y"])) <= ALCANCE_CURA]
    vivos = [i for i in estado["inimigos"] if i["vida"] > 0]
    try:
        if classe == 3 and feridos and _item_de(jogador, BENCAO):
            alvo = min(feridos, key=lambda j: j["vida"])
            return partidas.lancar(pid, jogador, _item_de(jogador, BENCAO), alvo["x"], alvo["y"])
        if eu["vida"] < 50 and _item_de(jogador, ERVA_VERDE):
            return partidas.lancar(pid, jogador, _item_de(jogador, ERVA_VERDE), *pos)
        if not vivos:
            return None
        alvo = min(vivos, key=lambda i: (distancia(pos, (i["x"], i["y"])), i["vida"]))
        d = distancia(pos, (alvo["x"], alvo["y"]))
        if d <= 1:
            return partidas.lancar(pid, jogador, _item_de(jogador, ESPADA), alvo["x"], alvo["y"])
        if d <= ALCANCE_ARCO and _item_de(jogador, FLECHA):
            return partidas.lancar(pid, jogador, _item_de(jogador, ARCO), alvo["x"], alvo["y"])
        if classe == 1:
            return partidas.lancar(pid, jogador, _item_de(jogador, ESCUDO), *pos)
    except RegraErro:
        pass
    return None


def _dano_nos_jogadores(acao: dict) -> int:
    if acao["tipo"] == "atacar":
        return acao["dano"]
    if acao["tipo"] in ("investida", "explodir"):
        return acao["dano"] * len(acao["atingidos"])
    if acao["tipo"] == "efeito" and acao.get("alvo_tipo") == "JOGADOR":
        return acao["dano"]
    return 0


def simular(regiao: int, rodadas_max: int = 60, curas: int = 6) -> dict:
    """Uma partida Guerreiro + Clérigo do começo ao fim; devolve o resumo para o balanceamento.
    `curas` = Bênçãos a mais na mochila do Clérigo (cada uma ocupa uma célula)."""
    jogadores = [(_novo_jogador(), 1), (_novo_jogador(), 3)]
    pid = partidas.criar(jogadores[0][0], regiao, 1)
    partidas.entrar(jogadores[1][0], pid, 3)
    with transacao() as cur:
        for jogador, classe in jogadores:
            for carta, qtd in {**EXTRAS_BOT[classe], **({BENCAO: curas} if classe == 3 else {})}.items():
                mochila.guardar(cur, jogador, carta, qtd, None)
    livres = {(t["x"], t["y"]) for t in consultar("""
        SELECT t.x, t.y FROM tile t JOIN terreno te ON te.id = t.terreno_id
        WHERE t.regiao_id = %s AND te.transitavel""", (regiao,))}
    tipos_de_acao: dict[str, int] = {}
    drops = dano = 0
    situacao, rodada = "EM_ANDAMENTO", 1
    while situacao == "EM_ANDAMENTO" and rodada <= rodadas_max:
        for jogador, classe in jogadores:
            for jogada in _turno_do_bot(pid, jogador, classe, livres):
                drops += sum(len(m["drops"]) for m in jogada["mortes"])
        with transacao() as cur:
            cur.execute("UPDATE participacao SET pronto = true WHERE partida_id = %s", (pid,))
        r = partidas.fase_inimigos(pid) or {"acoes": [], "mortes": [], "situacao": partidas.estado(pid)["situacao"],
                                             "rodada": rodada}
        for a in r["acoes"]:
            tipos_de_acao[a["tipo"]] = tipos_de_acao.get(a["tipo"], 0) + 1
            dano += _dano_nos_jogadores(a)
        drops += sum(len(m["drops"]) for m in r["mortes"])
        situacao, rodada = r["situacao"], r["rodada"]
    final = partidas.estado(pid)
    resumo = turno.resumo(pid)
    return {"regiao": regiao, "situacao": final["situacao"], "rodadas": final["rodada"],
            "vida": [j["vida"] for j in final["jogadores"]],
            "inimigos": len(final["inimigos"]), "abatidos": sum(i["vida"] == 0 for i in final["inimigos"]),
            "abates": sum(j["abates"] for j in resumo["jogadores"]),
            "garantidos": sum(j["itens_garantidos"] for j in resumo["jogadores"]),
            "acoes": tipos_de_acao, "drops": drops, "dano_recebido": dano}


def test_partida_simulada_de_ponta_a_ponta():
    resumo = simular(1)
    assert resumo["situacao"] in ("VITORIA", "DERROTA", "EM_ANDAMENTO")
    assert resumo["abatidos"] >= 1 and resumo["acoes"].get("atacar", 0) >= 1
    assert 1 <= resumo["abates"] <= resumo["abatidos"]          # abate exato: só o que os bots derrubaram
    _apagar()


def test_abrir_bau_e_fase_inimigos_pelo_websocket(arena):
    from testes import test_partida as tp              # o servidor de teste sobe junto com esse módulo
    tp.main.limite_cadastro._tentativas.clear()
    a = tp._novo_jogador("teste_d")
    cab = {"Authorization": f"Bearer {a['token']}"}
    pid = tp.cliente.post("/api/partidas", json={"regiao_id": arena, "classe_id": 1}, headers=cab).json()["partida_id"]
    eu = consultar("SELECT x, y FROM participacao WHERE partida_id = %s", (pid,))[0]
    with transacao() as cur:
        cur.execute("INSERT INTO bau_mapa (partida_id, x, y, raridade) VALUES (%s, %s, %s, 'EPICO') RETURNING id",
                    (pid, eu["x"], eu["y"] - 1))
        bau = cur.fetchone()["id"]
    with tp._WS(f"/ws/{pid}", a["token"]) as ws:
        estado = tp._ler_ate(ws, "estado")["estado"]
        assert any(b["id"] == bau for b in estado["baus"])
        ws.send_json({"acao": "abrir_bau", "bau": bau})
        aberto = tp._ler_ate(ws, "bau_aberto")
        assert aberto["jogador"] == a["jogador"]["id"] and aberto["raridade"] == "EPICO" and aberto["itens"]
        depois = tp._ler_ate(ws, "estado")["estado"]
        assert next(b for b in depois["baus"] if b["id"] == bau)["aberto"]
        ws.send_json({"acao": "abrir_bau", "bau": bau})
        assert tp._ler_ate(ws, "erro")["mensagem"].startswith("RN23")
        ws.send_json({"acao": "abrir_bau", "bau": "x"})
        assert tp._ler_ate(ws, "erro")["mensagem"] == "Mensagem inválida."
        ws.send_json({"acao": "pronto"})
        fase = tp._ler_ate(ws, "fase_inimigos")
        assert fase["situacao"] == "EM_ANDAMENTO" and "mortes" in fase
        assert all("tipo" in acao and "inimigo_id" in acao for acao in fase["acoes"])
