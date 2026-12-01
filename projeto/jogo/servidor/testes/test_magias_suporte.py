"""Magias de suporte, invocação e amuletos (v3, onda 2, pacote Ib) contra o banco (PGDATABASE).

Cada carta faz o que diz nos modos em que faz sentido: Barreira (domo de escudo), Manto (inimigo não
mira), Bênção (cura e tira 1 efeito ruim), Canto e Poção de Velocidade (+1 ação e +2 passos na rodada
seguinte), Poção de Força (+3 no golpe), Óleo de Fogo (3 ataques queimam), Raízes (preso não anda mas
age), Lobo Espiritual (age do lado dos jogadores, apanha e expira), Ressurgir (só em caído), Revelar
(tira da tocaia; +3 de visão no PvPvE) e Espelho (reflete e se consome). Amuletos só na mochila e sem
somar o mesmo duas vezes. A primeira parte é pura (efeitos, IA, lobo, sorte).
"""
from __future__ import annotations

import random
import uuid

import bcrypt
import pytest

from motor import aliados, contas, efeitos, grade, ia, magias, magias_suporte, mochila, partidas, pvpve
from motor.banco import RegraErro, transacao

_HASH = bcrypt.hashpw(b"sem-login", bcrypt.gensalt(4)).decode("ascii")
GUERREIRO, GUARDIAO, CLERIGO = 1, 2, 3
GOBLIN, ARQUEIRO = 1, 10
ESPADA, ARCO, FLECHA, ANTIDOTO, CHA = 3, 23, 24, 41, 19
BARREIRA, MANTO, BENCAO, CANTO = 13, 15, 18, 22
RAIZES, LOBO, RESSURGIR, REVELAR, ESPELHO = 56, 57, 59, 60, 62
VELOCIDADE, FORCA, OLEO = 63, 64, 65
VENTO, ANEL, CURANDEIRO, CACADOR, TALISMA = 68, 69, 70, 71, 72
Pos = tuple


def _sql(sql: str, parametros=()) -> list[dict]:
    with transacao() as cur:
        cur.execute(sql, parametros)
        return [dict(r) for r in cur.fetchall()] if cur.description else []


def _soma(o: Pos, rel: Pos) -> Pos:
    return (o[0] + rel[0], o[1] + rel[1])


# ================================================================== regras puras
def _e(efeito: str, rodadas: int = 1, alvo: int = 1, id_: int = 1) -> efeitos.EfeitoAtivo:
    return efeitos.EfeitoAtivo(id_, efeitos.JOGADOR, alvo, efeito, rodadas, efeitos.INTENSIDADE[efeito])


def test_acelerado_da_acao_e_passos_preso_zera_passos_congelado_manda():
    assert efeitos.recursos_do_jogador(2, 3, [_e("ACELERADO")]) == (3, 5)
    assert efeitos.recursos_do_jogador(2, 3, [_e("PRESO")]) == (2, 0)
    assert efeitos.recursos_do_jogador(2, 3, [_e("ACELERADO"), _e("PRESO")]) == (3, 0)
    assert efeitos.recursos_do_jogador(2, 3, [_e("ACELERADO"), _e("CONGELADO")]) == (0, 0)
    assert efeitos.recursos_do_jogador(2, 3, [_e("ACELERADO"), _e("LENTO")]) == (3, 3)


def test_cargas_nao_passam_com_a_rodada():
    continuam, acabaram = efeitos.decrementar([_e("REFLETIR", 1), _e("ARMA_FOGO", 3), _e("FORTE", 1)])
    assert {e.efeito: e.rodadas for e in continuam} == {"REFLETIR": 1, "ARMA_FOGO": 3}
    assert [e.efeito for e in acabaram] == ["FORTE"]


def test_bencao_tira_primeiro_o_que_impede():
    lista = [_e("LENTO", id_=1), _e("VENENO", id_=2), _e("FORTE", id_=3), _e("PRESO", id_=4)]
    assert efeitos.negativo_a_tirar(lista).efeito == "PRESO"
    assert efeitos.negativo_a_tirar([_e("FORTE"), _e("ACELERADO")]) is None
    assert [r["efeito"] for r in efeitos.resumo(lista)] == ["VENENO", "LENTO", "PRESO", "FORTE"]


def test_ia_nao_mira_invisivel_mas_a_explosao_pega():
    goblin = ia.Inimigo(1, (10, 12), 3)
    sumido, visivel = ia.Alvo(7, (10, 11), invisivel=True), ia.Alvo(8, (10, 16))
    acao = ia.planejar([goblin], [sumido, visivel], lambda p: True)[0]
    assert acao.ataca == 8
    assert ia.planejar([goblin], [sumido], lambda p: True) == []
    tg = ia.Telegrafia("explodir", ((10, 11), (10, 12)), 9)
    boom = ia.planejar([ia.Inimigo(2, (10, 12), 9, arquetipo="EXPLOSIVO", telegrafia=tg)], [sumido], lambda p: True)
    assert boom[0].tipo == "explodir" and boom[0].atingidos == [7]


def test_ia_preso_nao_anda_mas_bate_em_quem_encosta():
    longe = ia.planejar([ia.Inimigo(1, (10, 14), 3, preso=True)], [ia.Alvo(9, (10, 10))], lambda p: True)
    assert longe == []
    perto = ia.planejar([ia.Inimigo(1, (10, 11), 3, preso=True)], [ia.Alvo(9, (10, 10))], lambda p: True)[0]
    assert perto.tipo == "atacar" and perto.caminho == []
    tg = ia.Telegrafia("investida", ((10, 12), (10, 11)), 7)
    preso = ia.planejar([ia.Inimigo(2, (10, 13), 5, arquetipo="INVESTIDA", telegrafia=tg, preso=True)],
                        [ia.Alvo(9, (10, 11))], lambda p: True)[0]
    assert preso.tipo == "efeito" and preso.telegrafia_cancelada and preso.atingidos == []


def test_ia_ataca_invocado_como_jogador():
    acao = ia.planejar([ia.Inimigo(1, (10, 12), 3)], [ia.Alvo(-5, (10, 11)), ia.Alvo(9, (10, 20))], lambda p: True)[0]
    assert acao.ataca == -5 and aliados.relato_do_alvo(acao.ataca) == {"ataca": None, "invocado": 5}


def test_lobo_encosta_e_morde_o_mais_perto_ou_segue_o_dono():
    presas = [aliados.Presa(1, (10, 15)), aliados.Presa(2, (15, 10))]
    rota, presa = aliados.planejar((10, 10), 4, presas, (9, 9), lambda p: True)
    assert presa.id == 1 and rota[-1] == (10, 14) and len(rota) == 4
    rota, presa = aliados.planejar((10, 10), 2, presas, None, lambda p: True)
    assert presa is None and len(rota) == 2                       # longe demais: chega mais perto
    rota, presa = aliados.planejar((10, 10), 4, [aliados.Presa(3, (25, 25))], (10, 14), lambda p: True)
    assert presa is None and rota[-1] == (10, 13)                 # ninguém no faro: volta para o dono
    chefe = aliados.Presa(4, (12, 10), tamanho=2)
    assert aliados.planejar((11, 11), 4, [chefe], None, lambda p: True) == ([], chefe)
    # corredor (y = 10) com o dono no caminho: o lobo fantasma atravessa e não para em cima dele
    corredor = lambda p: p[1] == 10                                  # noqa: E731
    rota, presa = aliados.planejar((10, 10), 4, [aliados.Presa(5, (14, 10))], None, corredor,
                                   parar=lambda p: corredor(p) and p != (11, 10))
    assert rota == [(11, 10), (12, 10), (13, 10)] and presa.id == 5
    rota, _ = aliados.planejar((10, 10), 1, [aliados.Presa(5, (14, 10))], None, corredor,
                               parar=lambda p: corredor(p) and p != (11, 10))
    assert rota == []                                                # 1 passo cairia no dono: fica


def test_sorte_sobe_uma_raridade_e_lendario_fica():
    tabela = {"INCOMUM": [(56, 1, 1, 1)], "LENDARIO": [(72, 1, 1, 1)]}
    raridade = {60: "COMUM", 57: "EPICO", 75: "LENDARIO"}
    itens = [(60, 1), (57, 1), (75, 1)]
    assert magias_suporte.subir_raridade(itens, raridade, tabela, 100, random.Random(1)) == [(56, 1), (72, 1), (75, 1)]
    assert magias_suporte.subir_raridade(itens, raridade, tabela, 0, random.Random(1)) == itens
    subiu = sum(magias_suporte.subir_raridade([(60, 1)], raridade, tabela, 25, random.Random(s))[0][0] == 56
                for s in range(400))
    assert 70 <= subiu <= 130                                     # ~25%


def test_registro_das_mecanicas():
    assert {13, 15, 18, 22, 56, 57, 59, 60, 62, 63, 64, 65} <= set(magias.MECANICAS)
    assert magias.dispensa_alvo(LOBO) and not magias.dispensa_alvo(RESSURGIR)


# ================================================================== banco: cena
def _novo_jogador() -> int:
    sufixo = uuid.uuid4().hex[:8]
    jogador = contas._inserir_conta(f"teste_ib{sufixo}", f"teste_ib{sufixo}@teste.dev", _HASH)
    with transacao() as cur:
        cur.execute("""INSERT INTO progresso (jogador_id, xp) VALUES (%s, 0)
                       ON CONFLICT (jogador_id) DO UPDATE SET xp = EXCLUDED.xp""", (jogador,))
        mochila.garantir_kit(cur, jogador)
        cur.execute("DELETE FROM item WHERE jogador_id = %s", (jogador,))
    return jogador


def _dar(jogador: int, carta: int, qtd: int = 1) -> int:
    with transacao() as cur:
        tocados, resto = mochila.guardar(cur, jogador, carta, qtd, None)
    assert resto == 0
    return tocados[-1]


@pytest.fixture(autouse=True)
def _limpar():
    yield
    with transacao() as cur:
        cur.execute("""DELETE FROM partida WHERE criada_por IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_ib%')""")
        cur.execute("DELETE FROM usuario WHERE id IN (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_ib%')")


class _Cena:
    """Partida (nível 1, sem bônus de vida) com o herói Clérigo e aliados; o spawn vira corpo na borda
    de cima (sem reforços) e um guarda de 99 de vida fica no canto (sem vitória ao matar o último)."""

    def __init__(self, pid: int, heroi: int, aliados_: list[int]):
        self.pid, self.heroi, self.aliados = pid, heroi, aliados_
        p = _sql("SELECT * FROM partida WHERE id = %s", (pid,))[0]
        self.tiles = {(r["x"], r["y"]): r["transitavel"] for r in _sql(
            """SELECT t.x, t.y, te.transitavel FROM tile t JOIN terreno te ON te.id = t.terreno_id
               WHERE t.regiao_id = %s""", (p["regiao_id"],))}
        self.usados: set = set()

    @classmethod
    def classica(cls, n_aliados: int = 1, amuletos: tuple = ()) -> "_Cena":
        heroi = _novo_jogador()
        for a in amuletos:
            _dar(heroi, a)
        pid = partidas.criar(heroi, 1, CLERIGO)
        outros = []
        for classe in (GUERREIRO, GUARDIAO)[:n_aliados]:
            outros.append(_novo_jogador())
            partidas.entrar(outros[-1], pid, classe)
        cena = cls(pid, heroi, outros)
        cena._arrumar()
        return cena

    @classmethod
    def pvpve(cls) -> "_Cena":
        """Herói e colega no grupo 1, rival no grupo 2 (aliados = [colega, rival])."""
        heroi, colega, rival = _novo_jogador(), _novo_jogador(), _novo_jogador()
        pid = pvpve.criar(heroi, 1, CLERIGO, semente=2026)
        partidas.entrar(colega, pid, GUERREIRO, 1)
        partidas.entrar(rival, pid, GUERREIRO, "novo")
        _sql("UPDATE inimigo SET vida_atual = 0, drop_feito = true WHERE partida_id = %s AND estado_chefe IS NULL", (pid,))
        cena = cls(pid, heroi, [colega, rival])
        cena.usados |= {(r["x"], r["y"]) for r in _sql("SELECT x, y FROM inimigo WHERE partida_id = %s", (pid,))}
        cena.usados |= {(x, y) for x in range(9, 23) for y in range(9, 23)}     # longe do Dragão
        return cena

    def _arrumar(self) -> None:
        """Spawn para a borda de cima (cada um num x), guarda no canto de baixo e o spawn vira corpo
        — nessa ordem: com o guarda vivo, matar o resto não dá vitória (RN14)."""
        with transacao() as cur:
            cur.execute("SELECT id, x, y FROM inimigo WHERE partida_id = %s ORDER BY id", (self.pid,))
            spawn = cur.fetchall()
            vagas = iter(x for x in range(32) if (x, 0) not in {(r["x"], r["y"]) for r in spawn})
            for r in spawn:                                          # quem já está na borda fica
                if r["y"] != 0:
                    cur.execute("UPDATE inimigo SET x = %s, y = 0 WHERE id = %s", (next(vagas), r["id"]))
            cur.execute("DELETE FROM bau_mapa WHERE partida_id = %s", (self.pid,))
            cur.execute("DELETE FROM item WHERE partida_id = %s AND local = 'CHAO'", (self.pid,))
            cur.execute("SELECT x, y FROM participacao WHERE partida_id = %s", (self.pid,))
            gente = {(r["x"], r["y"]) for r in cur.fetchall()}
        self.usados |= {(x, 0) for x in range(32)}
        canto = next(p for p in sorted(self.tiles, reverse=True) if self.tiles[p] and p[1] == 31 and p not in gente)
        guarda = self.inimigo(canto, vida=99)
        self.usados.add(canto)
        _sql("UPDATE inimigo SET vida_atual = 0, drop_feito = true WHERE partida_id = %s AND id <> %s",
             (self.pid, guarda))

    def lugar(self, livres) -> Pos:
        """Origem perto do meio com os tiles relativos pedidos livres; o herói vai para ela."""
        for o in sorted(self.tiles, key=lambda p: (abs(p[0] - 16) + abs(p[1] - 15), p)):
            if all(self.tiles.get(_soma(o, r)) and _soma(o, r) not in self.usados and 2 <= _soma(o, r)[1] <= 29
                   for r in ((0, 0), *livres)):
                self._afastar()
                self.usados |= {_soma(o, r) for r in ((0, 0), *livres)}
                self.por(self.heroi, o)
                return o
        raise AssertionError(f"nenhum lugar com {livres} livres")

    def _afastar(self) -> None:
        vagas = iter(p for p in sorted(self.tiles) if p[1] == 31 and self.tiles[p] and p not in self.usados)
        for j in [self.heroi, *self.aliados]:
            p = next(vagas)
            self.usados.add(p)
            self.por(j, p)

    def por(self, jogador: int, pos: Pos, **campos) -> None:
        sets = "".join(f", {c} = %s" for c in campos)
        _sql(f"UPDATE participacao SET x = %s, y = %s, acoes = 2{sets} WHERE partida_id = %s AND jogador_id = %s",
             (pos[0], pos[1], *campos.values(), self.pid, jogador))

    def inimigo(self, pos: Pos, tipo: int = GOBLIN, vida: int = 30, **campos) -> int:
        with transacao() as cur:
            novo = partidas._inserir_inimigo(cur, self.pid, tipo, pos[0], pos[1])
            cur.execute("UPDATE inimigo SET vida_atual = %s WHERE id = %s", (vida, novo["id"]))
            for coluna, valor in campos.items():          # nomes de coluna só dos próprios testes
                cur.execute(f"UPDATE inimigo SET {coluna} = %s WHERE id = %s", (valor, novo["id"]))
        return novo["id"]

    def lancar(self, carta: int, alvo: Pos, jogador: int | None = None) -> dict:
        jogador = jogador or self.heroi
        return partidas.lancar(self.pid, jogador, _dar(jogador, carta), alvo[0], alvo[1])

    def rodada(self) -> dict:
        _sql("UPDATE participacao SET pronto = true WHERE partida_id = %s", (self.pid,))
        r = partidas.fase_inimigos(self.pid)
        assert r is not None
        return r

    def eu(self, jogador: int | None = None) -> dict:
        return _sql("SELECT * FROM participacao WHERE partida_id = %s AND jogador_id = %s",
                    (self.pid, jogador or self.heroi))[0]

    def ini(self, inimigo_id: int) -> dict:
        return _sql("SELECT * FROM inimigo WHERE id = %s", (inimigo_id,))[0]

    def efeitos(self, tipo: str, alvo: int) -> dict:
        return {r["efeito"]: r["rodadas"] for r in _sql(
            "SELECT efeito, rodadas FROM efeito_ativo WHERE partida_id = %s AND alvo_tipo = %s AND alvo_id = %s",
            (self.pid, tipo, alvo))}

    def efeito(self, tipo: str, alvo: int, efeito: str, rodadas: int) -> None:
        with transacao() as cur:
            efeitos.aplicar(cur, self.pid, tipo, alvo, efeito, rodadas)

    def invocados(self) -> list[dict]:
        return _sql("SELECT * FROM invocado WHERE partida_id = %s ORDER BY id", (self.pid,))


@pytest.fixture()
def cena():
    return _Cena.classica()


def _jogador_no(estado: dict, jogador: int) -> dict:
    return next(j for j in estado["jogadores"] if j["id"] == jogador)


# ================================================================== cartas
def test_barreira_arcana_e_domo_de_escudo_so_nos_aliados(cena):
    o = cena.lugar([(2, 0), (3, 0), (2, 1), (5, 0)])
    aliado = cena.aliados[0]
    cena.por(aliado, _soma(o, (3, 0)))
    goblin = cena.inimigo(_soma(o, (2, 1)))
    r = cena.lancar(BARREIRA, _soma(o, (2, 0)))
    assert cena.eu(aliado)["escudo"] == 6 and cena.eu()["escudo"] == 0           # herói a 2: fora do raio 1
    assert r["magia"] == {"tipo": "domo", "tiles": r["tiles"]} and len(r["tiles"]) == 5
    assert cena.ini(goblin)["escudo"] == 0 and [a["id"] for a in r["alvos"]] == [aliado]


def test_manto_inimigo_nao_mira_e_some_depois_da_fase(cena):
    o = cena.lugar([(1, 0)])
    goblin = cena.inimigo(_soma(o, (1, 0)))
    r = cena.lancar(MANTO, o)
    assert r["magia"] == {"tipo": "manto", "rodadas": 1}
    assert cena.efeitos("JOGADOR", cena.heroi) == {"INVISIVEL": 1}
    vida, escudo = cena.eu()["vida"], cena.eu()["escudo"]
    fase = cena.rodada()
    assert not [a for a in fase["acoes"] if a.get("inimigo_id") == goblin and a["tipo"] == "atacar"]
    assert cena.eu()["vida"] == vida and escudo == 4                 # o manto também dá escudo 4
    assert cena.efeitos("JOGADOR", cena.heroi) == {}
    cena.rodada()
    assert cena.eu()["vida"] < vida                                  # sem manto, apanha


def test_bencao_cura_a_area_e_tira_um_efeito_ruim(cena):
    o = cena.lugar([(1, 0), (2, 0)])
    aliado = cena.aliados[0]
    cena.por(aliado, _soma(o, (2, 0)), vida=50)
    for efeito, rodadas in (("VENENO", 3), ("LENTO", 2), ("FORTE", 2)):
        cena.efeito("JOGADOR", aliado, efeito, rodadas)
    r = cena.lancar(BENCAO, _soma(o, (1, 0)))
    assert cena.eu(aliado)["vida"] == 50 + 15 + 4                    # cura 15 + Clérigo 4
    assert cena.efeitos("JOGADOR", aliado) == {"LENTO": 2, "FORTE": 2}
    assert r["magia"]["tipo"] == "bencao" and {"id": aliado, "efeito": "VENENO"} in r["magia"]["removidos"]


def test_canto_acelera_a_proxima_rodada_e_so_ela(cena):
    o = cena.lugar([(1, 1)])
    aliado = cena.aliados[0]
    cena.por(aliado, _soma(o, (1, 1)))
    r = cena.lancar(CANTO, o)
    assert r["magia"]["tipo"] == "canto" and sorted(r["magia"]["acelerados"]) == sorted([cena.heroi, aliado])
    assert cena.eu()["acoes"] == 1                                   # nesta rodada, nada muda
    cena.rodada()
    assert (cena.eu()["acoes"], cena.eu()["passos"]) == (3, 4 + 2)  # Clérigo anda 4
    assert (cena.eu(aliado)["acoes"], cena.eu(aliado)["passos"]) == (3, 3 + 2)
    cena.rodada()
    assert (cena.eu()["acoes"], cena.eu()["passos"]) == (2, 4)


def test_tres_acoes_de_verdade_com_a_pocao_de_velocidade(cena):
    o = cena.lugar([(1, 0)])
    cena.lancar(VELOCIDADE, o)
    cena.rodada()
    goblin = cena.inimigo(_soma(o, (1, 0)), vida=99)
    espada = _dar(cena.heroi, ESPADA)
    for _ in range(3):
        partidas.lancar(cena.pid, cena.heroi, espada, o[0] + 1, o[1])
    assert cena.ini(goblin)["vida_atual"] == 99 - 9
    with pytest.raises(RegraErro, match="RN16"):
        partidas.lancar(cena.pid, cena.heroi, espada, o[0] + 1, o[1])


def test_pocao_de_forca_soma_tres_por_duas_rodadas(cena):
    o = cena.lugar([(1, 0)])
    goblin = cena.inimigo(_soma(o, (1, 0)), vida=99)
    cena.lancar(FORCA, o)
    assert cena.efeitos("JOGADOR", cena.heroi) == {"FORTE": 2}
    espada = _dar(cena.heroi, ESPADA)
    assert partidas.lancar(cena.pid, cena.heroi, espada, o[0] + 1, o[1])["efeito"] == 3 + 3
    _sql("UPDATE inimigo SET vida_atual = 99, x = %s, y = %s WHERE id = %s", (o[0] + 1, o[1], goblin))
    cena.rodada()
    cena.por(cena.heroi, o)
    assert partidas.lancar(cena.pid, cena.heroi, espada, o[0] + 1, o[1])["efeito"] == 6
    cena.rodada()
    cena.por(cena.heroi, o)
    _sql("UPDATE inimigo SET x = %s, y = %s WHERE id = %s", (o[0] + 1, o[1], goblin))
    assert partidas.lancar(cena.pid, cena.heroi, espada, o[0] + 1, o[1])["efeito"] == 3


def test_oleo_de_fogo_queima_nos_tres_proximos_ataques(cena):
    o = cena.lugar([(1, 0)])
    goblin = cena.inimigo(_soma(o, (1, 0)), vida=99)
    r = cena.lancar(OLEO, o)
    assert r["magia"] == {"tipo": "oleo", "efeito": "ARMA_FOGO", "rodadas": 3}
    cena.rodada()                                                    # carga não passa com a rodada
    _sql("UPDATE efeito_ativo SET rodadas = 1 WHERE partida_id = %s AND alvo_tipo = 'INIMIGO'", (cena.pid,))
    assert cena.efeitos("JOGADOR", cena.heroi) == {"ARMA_FOGO": 3}
    espada = _dar(cena.heroi, ESPADA)
    cena.por(cena.heroi, o)
    _sql("UPDATE inimigo SET x = %s, y = %s WHERE id = %s", (o[0] + 1, o[1], goblin))
    for carga in (2, 1, 0):
        _sql("DELETE FROM efeito_ativo WHERE partida_id = %s AND alvo_tipo = 'INIMIGO'", (cena.pid,))
        cena.por(cena.heroi, o)
        partidas.lancar(cena.pid, cena.heroi, espada, o[0] + 1, o[1])
        assert cena.efeitos("INIMIGO", goblin) == {"QUEIMADURA": 2}
        assert cena.efeitos("JOGADOR", cena.heroi) == ({"ARMA_FOGO": carga} if carga else {})
    _sql("DELETE FROM efeito_ativo WHERE partida_id = %s AND alvo_tipo = 'INIMIGO'", (cena.pid,))
    cena.por(cena.heroi, o)
    partidas.lancar(cena.pid, cena.heroi, espada, o[0] + 1, o[1])
    assert cena.efeitos("INIMIGO", goblin) == {}                     # acabou o óleo


def test_raizes_prendem_o_inimigo_que_nao_anda_mas_bate(cena):
    o = cena.lugar([(3, 0), (1, 0), (4, 0)])
    longe = cena.inimigo(_soma(o, (3, 0)))
    r = cena.lancar(RAIZES, _soma(o, (3, 0)))
    assert r["magia"] == {"tipo": "raizes", "tiles": r["tiles"], "rodadas": 2}
    assert cena.efeitos("INIMIGO", longe) == {"PRESO": 2}
    cena.rodada()
    assert (cena.ini(longe)["x"], cena.ini(longe)["y"]) == _soma(o, (3, 0))   # preso não anda
    perto = cena.inimigo(_soma(o, (1, 0)))
    cena.efeito("INIMIGO", perto, "PRESO", 2)
    vida = cena.eu()["vida"]
    fase = cena.rodada()
    assert any(a["tipo"] == "atacar" and a["inimigo_id"] == perto for a in fase["acoes"])
    assert cena.eu()["vida"] < vida and (cena.ini(perto)["x"], cena.ini(perto)["y"]) == _soma(o, (1, 0))
    assert cena.efeitos("INIMIGO", longe) == {}                      # 2 fases e acabou
    cena.rodada()
    assert (cena.ini(longe)["x"], cena.ini(longe)["y"]) != _soma(o, (3, 0))


def test_raizes_no_pvpve_prendem_o_rival_que_ainda_age():
    cena = _Cena.pvpve()
    colega, rival = cena.aliados
    o = cena.lugar([(3, 0), (4, 0), (5, 0)])
    cena.por(rival, _soma(o, (3, 0)))
    cena.lancar(RAIZES, _soma(o, (3, 0)))
    assert cena.efeitos("JOGADOR", rival) == {"PRESO": 2} and cena.eu(rival)["passos"] == 0
    with pytest.raises(RegraErro):
        partidas.mover(cena.pid, rival, _soma(o, (4, 0)))
    cena.por(rival, _soma(o, (3, 0)))
    r = cena.lancar(MANTO, _soma(o, (3, 0)), jogador=rival)          # preso, mas age
    assert r["magia"]["tipo"] == "manto"


def test_lobo_espiritual_age_apanha_e_expira(cena):
    o = cena.lugar([(1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (6, 0)])
    goblin = cena.inimigo(_soma(o, (6, 0)), vida=99)
    r = cena.lancar(LOBO, _soma(o, (1, 0)))
    lobo = r["magia"]["invocado"]
    assert r["magia"]["tipo"] == "invocar" and r["alvos"] == [] and r["magia"]["para"] == list(_soma(o, (1, 0)))
    assert lobo == {"id": lobo["id"], "tipo": "LOBO_ESPIRITUAL", "sprite": "lobo_espiritual", "x": o[0] + 1, "y": o[1],
                    "vida": 12, "vida_maxima": 12, "dono": cena.heroi, "rodadas": 3}
    assert partidas.estado(cena.pid)["invocados"] == [lobo]
    with pytest.raises(RegraErro, match="RN58"):                     # 1 por jogador; a carta não se gasta
        cena.lancar(LOBO, _soma(o, (-1, 0)) if cena.tiles.get(_soma(o, (-1, 0))) else _soma(o, (0, 1)))
    cena._afastar()                                                  # só o lobo perto do goblin
    for rodada, vida_lobo in ((1, 9), (2, 6), (3, 3)):
        fase = cena.rodada()
        mordida = next(a for a in fase["acoes"] if a["tipo"] == "invocado")
        ataque = next(a for a in fase["acoes"] if a["tipo"] == "atacar" and a["inimigo_id"] == goblin)
        assert fase["acoes"].index(mordida) < fase["acoes"].index(ataque)    # o lobo age antes
        assert mordida["alvo"] == goblin and mordida["dano"] == 4 and cena.ini(goblin)["vida_atual"] == 99 - 4 * rodada
        assert ataque["ataca"] is None and ataque["invocado"] == lobo["id"] and ataque["vida"] == vida_lobo
    assert any(a["tipo"] == "invocado_sumiu" and a["invocado_id"] == lobo["id"] for a in fase["acoes"])
    assert cena.invocados() == [] and partidas.estado(cena.pid)["invocados"] == []


def test_lobo_abatido_some_e_o_abate_dele_e_do_dono(cena):
    o = cena.lugar([(1, 0), (2, 0)])
    goblin = cena.inimigo(_soma(o, (2, 0)), vida=3)
    cena.lancar(LOBO, _soma(o, (1, 0)))
    fase = cena.rodada()
    assert cena.ini(goblin)["vida_atual"] == 0 and cena.ini(goblin)["morto_por"] == cena.heroi
    assert any(m["inimigo_id"] == goblin and m["jogador"] == cena.heroi for m in fase["mortes"])
    with transacao() as cur:
        lobo = cena.invocados()[0]
        assert aliados.ferir(cur, cena.pid, lobo["id"], 50) == {"invocado": lobo["id"], "vida": 0, "escudo": 0}
    assert cena.invocados() == []


def test_lobo_precisa_de_tile_livre_e_ocupa_o_tile(cena):
    o = cena.lugar([(1, 0), (0, 1)])
    cena.por(cena.aliados[0], _soma(o, (1, 0)))
    with pytest.raises(RegraErro):
        cena.lancar(LOBO, _soma(o, (1, 0)))
    assert cena.eu()["acoes"] == 2 and cena.invocados() == []
    cena.lancar(LOBO, _soma(o, (0, 1)))
    with pytest.raises(RegraErro):
        partidas.mover(cena.pid, cena.aliados[0], _soma(o, (0, 1)))


def test_ressurgir_so_levanta_caido(cena):
    o = cena.lugar([(1, 0)])
    aliado = cena.aliados[0]
    cena.por(aliado, _soma(o, (1, 0)))
    with pytest.raises(RegraErro, match="caído"):
        cena.lancar(RESSURGIR, _soma(o, (1, 0)))
    assert cena.eu()["acoes"] == 2
    _sql("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (cena.pid, aliado))
    r = cena.lancar(RESSURGIR, _soma(o, (1, 0)))
    assert cena.eu(aliado)["vida"] == 30 and r["efeito"] == 30
    assert r["alvos"] == [{"tipo": "JOGADOR", "id": aliado, "x": o[0] + 1, "y": o[1], "efeito": 30}]
    assert r["magia"] == {"tipo": "ressurgir", "para": list(_soma(o, (1, 0))), "tiles": r["tiles"]}


def test_suporte_sem_cura_nao_levanta_caido_nem_com_o_clerigo(cena):
    o = cena.lugar([(2, 0)])
    aliado = cena.aliados[0]
    cena.por(aliado, _soma(o, (2, 0)), vida=0)
    r = cena.lancar(REVELAR, o)
    assert cena.eu(aliado)["vida"] == 0 and r["efeito"] == 0


def test_revelar_tira_da_tocaia_so_no_raio(cena):
    o = cena.lugar([(0, 3), (0, 6)])
    perto = cena.inimigo(_soma(o, (0, 3)), oculto=True)
    longe = cena.inimigo(_soma(o, (0, 6)), oculto=True)
    r = cena.lancar(REVELAR, o)
    assert not cena.ini(perto)["oculto"] and cena.ini(longe)["oculto"]
    assert r["magia"]["revelados"] == [{"id": perto, "x": o[0], "y": o[1] + 3}] and "rodadas" not in r["magia"]
    assert _jogador_no(partidas.estado(cena.pid), cena.heroi)["visao_extra"] == 0


def test_revelar_no_pvpve_da_mais_tres_de_visao_por_duas_rodadas():
    cena = _Cena.pvpve()
    cena.lugar([])
    r = cena.lancar(REVELAR, (cena.eu()["x"], cena.eu()["y"]))
    assert r["magia"]["rodadas"] == 2
    assert _jogador_no(partidas.estado(cena.pid), cena.heroi)["visao_extra"] == 3
    _sql("UPDATE partida SET rodada = rodada + 1 WHERE id = %s", (cena.pid,))
    assert _jogador_no(partidas.estado(cena.pid), cena.heroi)["visao_extra"] == 3
    _sql("UPDATE partida SET rodada = rodada + 1 WHERE id = %s", (cena.pid,))
    assert _jogador_no(partidas.estado(cena.pid), cena.heroi)["visao_extra"] == 0


def test_espelho_devolve_a_flecha_do_arqueiro_e_se_gasta(cena):
    o = cena.lugar([(0, 3), (0, 4)])
    arqueiro = cena.inimigo(_soma(o, (0, 4)), tipo=ARQUEIRO, vida=40)
    dano = _sql("SELECT dano FROM tipo_inimigo WHERE id = %s", (ARQUEIRO,))[0]["dano"]
    cena.lancar(ESPELHO, o)
    assert cena.efeitos("JOGADOR", cena.heroi) == {"REFLETIR": 1}
    vida = cena.eu()["vida"]
    fase = cena.rodada()
    tiro = next(a for a in fase["acoes"] if a["inimigo_id"] == arqueiro and a["tipo"] == "atacar")
    assert tiro["refletido"] and tiro["distancia"] > 1 and tiro["vida_atirador"] == 40 - dano
    assert cena.eu()["vida"] == vida and cena.ini(arqueiro)["vida_atual"] == 40 - dano
    assert cena.efeitos("JOGADOR", cena.heroi) == {}
    cena.rodada()
    assert cena.eu()["vida"] < vida                                  # o próximo pega


def test_espelho_no_pvp_reflete_o_projetil_e_nao_o_corpo_a_corpo():
    cena = _Cena.pvpve()
    colega, rival = cena.aliados
    o = cena.lugar([(3, 0), (1, 0)])
    cena.por(rival, _soma(o, (3, 0)))
    cena.lancar(ESPELHO, o)
    _dar(rival, FLECHA, 5)
    arco = _dar(rival, ARCO)
    vida_eu, vida_rival = cena.eu()["vida"], cena.eu(rival)["vida"]
    r = partidas.lancar(cena.pid, rival, arco, o[0], o[1])
    tiro = (3 + 2) * 2                                                # arco 3 + Guerreiro 2, PvP ×2
    assert r["alvos"][0]["efeito"] == 0 and cena.eu()["vida"] == vida_eu
    assert cena.eu(rival)["vida"] == vida_rival - tiro
    assert r["refletidos"] == [{"refletor": cena.heroi, "autor": rival, "dano": tiro}]
    assert cena.efeitos("JOGADOR", cena.heroi) == {}
    partidas.lancar(cena.pid, rival, arco, o[0], o[1])
    assert cena.eu()["vida"] == vida_eu - tiro                        # sem espelho, pega
    cena.lancar(ESPELHO, o)
    cena.por(rival, _soma(o, (1, 0)))
    partidas.lancar(cena.pid, rival, _dar(rival, ESPADA), o[0], o[1])
    assert cena.efeitos("JOGADOR", cena.heroi) == {"REFLETIR": 1}     # espada não é projétil


def test_antidoto_tira_so_os_efeitos_ruins(cena):
    o = cena.lugar([])
    cena.efeito("JOGADOR", cena.heroi, "VENENO", 3)
    cena.efeito("JOGADOR", cena.heroi, "FORTE", 2)
    cena.lancar(ANTIDOTO, o)
    assert cena.efeitos("JOGADOR", cena.heroi) == {"FORTE": 2}


def test_jogada_pelo_websocket_traz_a_magia_e_o_estado_os_invocados():
    from testes import test_partida as tp              # o servidor de teste sobe junto com esse módulo
    tp.main.limite_cadastro._tentativas.clear()
    a = tp._novo_jogador("teste_ib")
    cab = {"Authorization": f"Bearer {a['token']}"}
    pid = tp.cliente.post("/api/partidas", json={"regiao_id": 1, "classe_id": CLERIGO}, headers=cab).json()["partida_id"]
    manto = _dar(a["jogador"]["id"], MANTO)
    eu = _sql("SELECT x, y FROM participacao WHERE partida_id = %s", (pid,))[0]
    with tp._WS(f"/ws/{pid}", a["token"]) as ws:
        estado = tp._ler_ate(ws, "estado")["estado"]
        assert estado["invocados"] == []
        assert _jogador_no(estado, a["jogador"]["id"])["bonus"] == magias_suporte.BONUS_VAZIO
        ws.send_json({"acao": "lancar", "item": manto, "x": eu["x"], "y": eu["y"]})
        jogada = tp._ler_ate(ws, "jogada")
        assert jogada["magia"] == {"tipo": "manto", "rodadas": 1}
        depois = tp._ler_ate(ws, "estado")["estado"]
        assert {"efeito": "INVISIVEL", "rodadas": 1} in _jogador_no(depois, a["jogador"]["id"])["efeitos"]


# ================================================================== amuletos
def test_amuletos_so_valem_na_mochila_e_nao_somam_iguais():
    heroi = _novo_jogador()
    _dar(heroi, VENTO)
    _dar(heroi, VENTO)
    _dar(heroi, ANEL)
    no_bau = _dar(heroi, CURANDEIRO)
    mochila.mover_fora(heroi, no_bau, "BAU", None, None)
    pid = partidas.criar(heroi, 1, CLERIGO)
    eu = _sql("SELECT * FROM participacao WHERE partida_id = %s", (pid,))[0]
    assert (eu["passos"], eu["vida_max"], eu["vida"], eu["bonus_vida"]) == (4 + 1, 115, 115, 15)
    bonus = _jogador_no(partidas.estado(pid), heroi)["bonus"]
    assert bonus == {"passos": 1, "vida_max": 15, "cura": 0, "alcance": 0, "sorte": 0}


def test_anel_da_vida_que_sai_da_mochila_leva_a_vida_maxima_junto(cena):
    o = cena.lugar([])
    anel = _dar(cena.heroi, ANEL)
    eu = cena.eu()
    assert (eu["vida_max"], eu["vida"]) == (115, 100)               # ganhar não cura
    _sql("UPDATE participacao SET vida = 112 WHERE partida_id = %s AND jogador_id = %s", (cena.pid, cena.heroi))
    mochila.descartar_na_partida(cena.pid, cena.heroi, anel)         # vira item no chão
    eu = cena.eu()
    assert (eu["vida_max"], eu["vida"], eu["bonus_vida"]) == (100, 100, 0)
    assert o


def test_amuleto_do_vento_na_rodada_nova(cena):
    cena.lugar([])
    vento = _dar(cena.heroi, VENTO)
    cena.rodada()
    assert cena.eu()["passos"] == 4 + 1
    mochila.descartar_na_partida(cena.pid, cena.heroi, vento)
    cena.rodada()
    assert cena.eu()["passos"] == 4                                  # no chão não vale


def test_amuleto_do_curandeiro_soma_tres_em_toda_cura(cena):
    o = cena.lugar([(1, 0), (2, 0)])
    aliado = cena.aliados[0]
    cena.por(aliado, _soma(o, (1, 0)), vida=40)
    _dar(cena.heroi, CURANDEIRO)
    cena.lancar(BENCAO, _soma(o, (1, 0)))
    assert cena.eu(aliado)["vida"] == 40 + 15 + 4 + 3
    _sql("UPDATE participacao SET vida = 40, acoes = 2 WHERE partida_id = %s AND jogador_id = %s", (cena.pid, aliado))
    r = cena.lancar(CHA, _soma(o, (1, 0)))                           # chá da v2 (sem padrão)
    assert cena.eu(aliado)["vida"] == 40 + 10 + 4 + 3 and r["efeito"] == 17


def test_pedra_do_cacador_mais_um_de_alcance_no_arco(cena):
    o = cena.lugar([(1, 0), (2, 0), (3, 0), (4, 0), (5, 0)])
    goblin = cena.inimigo(_soma(o, (5, 0)), vida=50)
    _dar(cena.heroi, FLECHA, 5)
    arco = _dar(cena.heroi, ARCO)
    with pytest.raises(RegraErro, match="RN13"):
        partidas.lancar(cena.pid, cena.heroi, arco, o[0] + 5, o[1])
    _dar(cena.heroi, CACADOR)
    partidas.lancar(cena.pid, cena.heroi, arco, o[0] + 5, o[1])
    assert cena.ini(goblin)["vida_atual"] == 50 - 3
    assert _jogador_no(partidas.estado(cena.pid), cena.heroi)["bonus"]["alcance"] == 1


def test_talisma_da_sorte_sobe_o_drop_de_quem_matou(cena):
    o = cena.lugar([(1, 0)])
    _dar(cena.heroi, TALISMA)
    _sql("UPDATE carta SET bonus = '{\"sorte\": 100}' WHERE id = %s", (TALISMA,))
    try:
        goblin = cena.inimigo(_soma(o, (1, 0)), vida=1)
        _sql("DELETE FROM drop_inimigo WHERE tipo_inimigo_id = %s AND carta_id = 60", (GOBLIN,))
        _sql("INSERT INTO drop_inimigo (tipo_inimigo_id, carta_id, chance, qtd_min, qtd_max) VALUES (%s, 60, 1, 1, 1)",
             (GOBLIN,))
        r = partidas.lancar(cena.pid, cena.heroi, _dar(cena.heroi, ESPADA), o[0] + 1, o[1])
        raridades = {d["raridade"] for m in r["mortes"] if m["inimigo_id"] == goblin for d in m["drops"]}
        assert raridades and "COMUM" not in raridades                # revelar (comum) subiu
    finally:
        _sql("UPDATE carta SET bonus = '{\"sorte\": 25}' WHERE id = %s", (TALISMA,))
        _sql("DELETE FROM drop_inimigo WHERE tipo_inimigo_id = %s AND carta_id = 60", (GOBLIN,))


# ================================================================== simulação (não é teste do pytest)
# Expedições da masmorra com os bots de testes/test_expedicao.py, sem e com o kit de suporte, para
# ver se alguma carta ficou forte demais. Rode à mão contra o SEU banco (demora):
#     PGDATABASE=mapas_ib python -m testes.test_magias_suporte 1,2 2 7,11,23
KIT_SUPORTE = (LOBO, FORCA, OLEO, CANTO, VELOCIDADE, ESPELHO, MANTO, RESSURGIR, BENCAO, VENTO, ANEL, CURANDEIRO)
_USADOS: dict = {}
_LOBO = {"mordidas": 0, "dano": 0}


def _bot_suporte(base):
    """O bot guloso da masmorra que, com inimigo perto, solta o lobo e bebe as poções antes de lutar;
    levanta caído com Ressurgir e some no Manto quando está mal."""
    class BotSuporte(base):
        def _usar_carta(self, carta: int, alvo) -> bool:
            item = next((i["id"] for i in self.itens if i["carta_id"] == carta), None)
            if item is None or not self.usar(item, alvo):
                return False
            _USADOS[carta] = _USADOS.get(carta, 0) + 1
            self.ler()
            return True

        def _apoiar(self) -> None:
            caidos = [j for j in self.estado["jogadores"] if j.get("caido")
                      and grade.distancia(self.pos, (j["x"], j["y"])) <= 1]
            if caidos and self._usar_carta(RESSURGIR, (caidos[0]["x"], caidos[0]["y"])):
                return
            if self.eu["vida"] < 40 and self._usar_carta(MANTO, self.pos):
                return
            perto = [i for i in self.vivos() if grade.distancia(self.pos, (i["x"], i["y"])) <= 6]
            if not perto or self.eu["acoes"] < 2:
                return
            livres = [t for t in grade.vizinhos(self.pos, 16) if t in self.livre()]
            if livres and self._usar_carta(LOBO, livres[0]):
                return
            for carta in (FORCA, OLEO, CANTO, VELOCIDADE, ESPELHO):
                if self._usar_carta(carta, self.pos):
                    return

        def turno(self, rodadas_no_andar: int) -> None:
            if self.ler():
                self._apoiar()
            super().turno(rodadas_no_andar)

    return BotSuporte


def simular(regiao: int, jogadores: int, semente: int, com_kit: bool) -> dict:
    from testes import sim_masmorra as sm, test_expedicao as te
    base_bot, base_novo, base_fase = te._Bot, te._novo_jogador, te._fase
    novo_da_regiao = sm._jogador_da_regiao(regiao)

    def novo() -> int:
        jogador = novo_da_regiao()
        if com_kit:
            with transacao() as cur:
                mochila.garantir_kit(cur, jogador)
                for carta in KIT_SUPORTE:
                    mochila.guardar(cur, jogador, carta, 1, None)
        return jogador

    def fase(pid: int) -> dict:
        r = base_fase(pid)
        for a in r["acoes"]:
            if a["tipo"] == "invocado" and a.get("alvo"):
                _LOBO["mordidas"] += 1
                _LOBO["dano"] += a["dano"]
        return r

    te._novo_jogador, te._fase = novo, fase
    te._Bot = _bot_suporte(base_bot) if com_kit else base_bot
    try:
        return te.jogar_expedicao(regiao, jogadores, semente=semente, rodadas_max=260)
    finally:
        te._Bot, te._novo_jogador, te._fase = base_bot, base_novo, base_fase
        sm._apagar(regiao)


def _main(argv) -> None:
    regioes = [int(x) for x in (argv[1] if len(argv) > 1 else "1,2").split(",")]
    jogadores = int(argv[2]) if len(argv) > 2 else 2
    sementes = [int(x) for x in (argv[3] if len(argv) > 3 else "7,11,23").split(",")]
    print("kit | regiao | semente | situacao | andar | rodadas | chefe | extrairam | morreram")
    for regiao in regioes:
        for semente in sementes:
            for com_kit in (False, True):
                r = simular(regiao, jogadores, semente, com_kit)
                chefe = f"{r['chefe'][0]}/{r['chefe'][1]}" if r["chefe"] else "-"
                print(f"{'sim' if com_kit else 'nao'} | {regiao} | {semente} | {r['situacao']} | {r['andar']} | "
                      f"{r['rodadas']} | {chefe} | {r['extrairam']} | {r['morreram']}", flush=True)
    print("cartas usadas:", _USADOS, "| lobo:", _LOBO)


if __name__ == "__main__":
    import sys
    _main(sys.argv)
