"""Golpes das armas com padrão (v3, pacote N) contra o banco de desenvolvimento (PGDATABASE).

Cada arma do catálogo batendo como deve (varredura, estocada, giro, cruz com empurrão, projétil,
perfurante, ricochete, próprio, domo), empurrão contra pedra/unidade/borda com impacto, projétil
parado por pedra e por aliado, PvP só em outro grupo, as travas do banco em jogada_alvo (RN51/RN52)
e a bomba explodindo pelo padrão AREA (consumíveis com padrão desde o 22_itens_v3.sql).
"""
from __future__ import annotations

import uuid

import bcrypt
import pytest

from motor import contas, golpes, mochila, partidas, pvpve
from motor.banco import RegraErro, transacao

_HASH = bcrypt.hashpw(b"sem-login", bcrypt.gensalt(4)).decode("ascii")
GUERREIRO, GUARDIAO, CLERIGO = 1, 2, 3
GOBLIN, ORC_ESCUDEIRO, REI_GOBLIN = 1, 13, 16
ESPADA, MARTELO, ADAGA, LAMINA_SOMBRIA, ESCUDO, ARMADURA, EGIDE = 3, 5, 7, 10, 11, 14, 16
ARCO, FLECHA, BESTA, VIROTE, CAJADO, MANA = 23, 24, 27, 28, 29, 30
LANCA, MACHADO, TORRE, LAMINA_REI, GARRA, BOMBA = 31, 32, 33, 34, 43, 39
Pos = tuple


# ------------------------------------------------------------------ apoio
def _sql(sql: str, parametros=()) -> list[dict]:
    with transacao() as cur:
        cur.execute(sql, parametros)
        return [dict(r) for r in cur.fetchall()] if cur.description else []


def _novo_jogador() -> int:
    """Conta só para o motor, veterana (RN31 não barra nenhuma região), com a mochila vazia."""
    sufixo = uuid.uuid4().hex[:8]
    jogador = contas._inserir_conta(f"teste_g{sufixo}", f"teste_g{sufixo}@teste.dev", _HASH)
    with transacao() as cur:
        cur.execute("""INSERT INTO progresso (jogador_id, xp) VALUES (%s, 1000000)
                       ON CONFLICT (jogador_id) DO UPDATE SET xp = EXCLUDED.xp""", (jogador,))
        mochila.garantir_kit(cur, jogador)
        cur.execute("DELETE FROM item WHERE jogador_id = %s", (jogador,))
    return jogador


@pytest.fixture(autouse=True)
def _limpar():
    yield
    with transacao() as cur:
        cur.execute("""DELETE FROM partida WHERE criada_por IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_g%')""")
        cur.execute("DELETE FROM usuario WHERE id IN (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_g%')")


def _soma(o: Pos, rel: Pos) -> Pos:
    return (o[0] + rel[0], o[1] + rel[1])


class _Arena:
    """Partida com o herói (Clérigo: sem bônus de ataque, o dano é o da carta) e aliados, sem
    inimigos do spawn, baús nem chão. `lugar` acha no mapa real uma origem onde os tiles relativos
    pedidos são chão livre (e os de `pedras`, Pedra)."""

    def __init__(self, pid: int, heroi: int, aliados: list[int]):
        self.pid, self.heroi, self.aliados = pid, heroi, aliados
        p = _sql("SELECT * FROM partida WHERE id = %s", (pid,))[0]
        self.pvp = p["modo"] == "PVPVE"
        self.tiles = {(r["x"], r["y"]): (r["terreno_id"], r["transitavel"]) for r in _sql(
            """SELECT t.x, t.y, t.terreno_id, te.transitavel FROM tile t JOIN terreno te ON te.id = t.terreno_id
               WHERE t.regiao_id = %s""", (p["regiao_id"],))}
        self.usados: set = set()

    @classmethod
    def classica(cls, aliados: int = 1, regiao: int = 1) -> "_Arena":
        heroi = _novo_jogador()
        pid = partidas.criar(heroi, regiao, CLERIGO)
        outros = []
        for classe in (GUERREIRO, GUARDIAO)[:aliados]:
            outros.append(_novo_jogador())
            partidas.entrar(outros[-1], pid, classe)
        arena = cls(pid, heroi, outros)
        arena._limpar_mapa()
        return arena

    @classmethod
    def pvpve(cls) -> "_Arena":
        """Herói e um colega no grupo 1, um rival no grupo 2 (aliados[0] = colega, aliados[1] = rival)."""
        heroi, colega, rival = _novo_jogador(), _novo_jogador(), _novo_jogador()
        pid = pvpve.criar(heroi, 1, CLERIGO, semente=2026)
        partidas.entrar(colega, pid, GUERREIRO, 1)
        partidas.entrar(rival, pid, GUERREIRO, "novo")
        _sql("UPDATE inimigo SET vida_atual = 0, drop_feito = true WHERE partida_id = %s AND estado_chefe IS NULL",
             (pid,))
        arena = cls(pid, heroi, [colega, rival])
        arena.usados |= {(r["x"], r["y"]) for r in _sql("SELECT x, y FROM inimigo WHERE partida_id = %s", (pid,))}
        arena.usados |= {(x, y) for x in range(9, 23) for y in range(9, 23)}     # longe do Dragão
        return arena

    def _limpar_mapa(self) -> None:
        _sql("DELETE FROM inimigo WHERE partida_id = %s", (self.pid,))
        _sql("DELETE FROM bau_mapa WHERE partida_id = %s", (self.pid,))
        _sql("DELETE FROM item WHERE partida_id = %s AND local = 'CHAO'", (self.pid,))
        guarda = next(p for p in sorted(self.tiles) if self.tiles[p][1] and p[1] == 31)
        self.inimigo(guarda, vida=99)           # sem ele, matar o último inimigo daria vitória
        self.usados.add(guarda)

    def lugar(self, livres, pedras=()) -> Pos:
        for o in sorted(self.tiles, key=lambda p: (abs(p[0] - 16) + abs(p[1] - 16), p)):
            ok = all(self.tiles.get(_soma(o, r), (0, False))[1] and _soma(o, r) not in self.usados
                     and 1 <= _soma(o, r)[1] <= 30 for r in ((0, 0), *livres))
            if ok and all(self.tiles.get(_soma(o, r), (0, True))[0] == 6 for r in pedras):
                self._afastar_jogadores()
                self.usados |= {_soma(o, r) for r in ((0, 0), *livres)}
                self.por(self.heroi, o)
                return o
        raise AssertionError(f"nenhum lugar com {livres} livres e pedras em {pedras}")

    def _afastar_jogadores(self) -> None:
        """Tira todo mundo do caminho (linha 0/31) antes de montar a cena."""
        vagas = iter(p for p in sorted(self.tiles) if p[1] in (0, 31) and p not in self.usados)
        for j in [self.heroi, *self.aliados]:
            p = next(vagas)
            self.usados.add(p)
            self.por(j, p)

    def por(self, jogador: int, pos: Pos) -> None:
        _sql("UPDATE participacao SET x = %s, y = %s, acoes = 2 WHERE partida_id = %s AND jogador_id = %s",
             (pos[0], pos[1], self.pid, jogador))

    def inimigo(self, pos: Pos, tipo: int = GOBLIN, vida: int = 30, **campos) -> int:
        with transacao() as cur:
            novo = partidas._inserir_inimigo(cur, self.pid, tipo, pos[0], pos[1])
            cur.execute("UPDATE inimigo SET vida_atual = %s WHERE id = %s", (vida, novo["id"]))
            if campos:                                 # nomes de coluna só dos próprios testes
                sets = ", ".join(f"{coluna} = %s" for coluna in campos)
                cur.execute(f"UPDATE inimigo SET {sets} WHERE id = %s", (*campos.values(), novo["id"]))
        return novo["id"]

    def dar(self, carta: int, qtd: int = 1, jogador: int | None = None) -> int:
        with transacao() as cur:
            tocados, resto = mochila.guardar(cur, jogador or self.heroi, carta, qtd, None)
        assert resto == 0
        return tocados[0]

    def lancar(self, item: int, alvo: Pos, jogador: int | None = None) -> dict:
        return partidas.lancar(self.pid, jogador or self.heroi, item, alvo[0], alvo[1])

    def vida(self, inimigo_id: int) -> int:
        return _sql("SELECT vida_atual FROM inimigo WHERE id = %s", (inimigo_id,))[0]["vida_atual"]

    def pos_inimigo(self, inimigo_id: int) -> Pos:
        r = _sql("SELECT x, y FROM inimigo WHERE id = %s", (inimigo_id,))[0]
        return (r["x"], r["y"])

    def eu(self, jogador: int | None = None) -> dict:
        return _sql("SELECT * FROM participacao WHERE partida_id = %s AND jogador_id = %s",
                    (self.pid, jogador or self.heroi))[0]

    def efeitos(self, tipo: str, alvo: int) -> dict:
        return {r["efeito"]: r["rodadas"] for r in _sql(
            "SELECT efeito, rodadas FROM efeito_ativo WHERE partida_id = %s AND alvo_tipo = %s AND alvo_id = %s",
            (self.pid, tipo, alvo))}

    def quantidade(self, carta: int) -> int:
        return _sql("""SELECT coalesce(sum(quantidade), 0)::int AS n FROM item
                       WHERE jogador_id = %s AND carta_id = %s AND local = 'MOCHILA'""",
                    (self.heroi, carta))[0]["n"]


def _efeitos_por_id(r: dict) -> dict:
    return {a["id"]: a["efeito"] for a in r["alvos"]}


@pytest.fixture()
def arena():
    return _Arena.classica()


# ------------------------------------------------------------------ armas corpo a corpo
def test_espada_varre_os_tres_da_frente(arena):
    o = arena.lugar([(1, -1), (1, 0), (1, 1), (2, 0)])
    ids = [arena.inimigo(_soma(o, r)) for r in ((1, -1), (1, 0), (1, 1), (2, 0))]
    r = arena.lancar(arena.dar(ESPADA), _soma(o, (1, 0)))
    assert _efeitos_por_id(r) == {ids[0]: 3, ids[1]: 3, ids[2]: 3}
    assert r["efeito"] == 9 and arena.vida(ids[3]) == 30
    assert r["tiles"] == [list(_soma(o, t)) for t in ((1, -1), (1, 0), (1, 1))]
    assert r["movimentos"] == [] and sorted(r["area_alvos"]) == sorted([a["x"], a["y"]] for a in r["alvos"])
    assert arena.eu()["acoes"] == 1
    jogada = _sql("SELECT padrao, base, efeito FROM jogada WHERE id = %s", (r["jogada_id"],))[0]
    assert jogada == {"padrao": "VARREDURA", "base": 3, "efeito": 9}
    assert _sql("SELECT count(*)::int AS n FROM jogada_alvo WHERE jogada_id = %s", (r["jogada_id"],))[0]["n"] == 3


def test_adaga_flanco_da_50_por_cento_e_sangra(arena):
    o = arena.lugar([(1, 0), (2, 0)])
    alvo = arena.inimigo(_soma(o, (1, 0)))
    arena.por(arena.aliados[0], _soma(o, (2, 0)))
    adaga = arena.dar(ADAGA)
    assert arena.lancar(adaga, _soma(o, (1, 0)))["efeito"] == 3          # 2 × 1,5
    assert arena.efeitos("INIMIGO", alvo) == {"SANGRAMENTO": 2}
    arena.por(arena.aliados[0], next(p for p in arena.tiles if p[1] == 0 and arena.tiles[p][1]))
    assert arena.lancar(adaga, _soma(o, (1, 0)))["efeito"] == 2          # sem parceiro colado


def test_lanca_e_lamina_sombria_perfuram_dois_em_linha(arena):
    o = arena.lugar([(1, 0), (2, 0), (3, 0)])
    ids = [arena.inimigo(_soma(o, (k, 0))) for k in (1, 2, 3)]
    r = arena.lancar(arena.dar(LANCA), _soma(o, (2, 0)))
    assert _efeitos_por_id(r) == {ids[0]: 5, ids[1]: 5} and arena.vida(ids[2]) == 30
    r = arena.lancar(arena.dar(LAMINA_SOMBRIA), _soma(o, (1, 0)))
    assert _efeitos_por_id(r) == {ids[0]: 7, ids[1]: 7}
    assert arena.efeitos("INIMIGO", ids[1]) == {"VENENO": 3}


def test_machado_e_garra_giram_sem_ferir_aliado(arena):
    o = arena.lugar([(-1, -1), (0, 1), (1, 1), (1, 0)])
    ids = [arena.inimigo(_soma(o, r)) for r in ((-1, -1), (0, 1), (1, 1))]
    arena.por(arena.aliados[0], _soma(o, (1, 0)))
    vida_aliado = arena.eu(arena.aliados[0])["vida"]
    r = arena.lancar(arena.dar(MACHADO), _soma(o, (1, 0)))
    assert _efeitos_por_id(r) == {i: 6 for i in ids} and len(r["tiles"]) == 8
    assert arena.eu(arena.aliados[0])["vida"] == vida_aliado
    assert all(arena.efeitos("INIMIGO", i) == {"SANGRAMENTO": 2} for i in ids)
    r = arena.lancar(arena.dar(GARRA), _soma(o, (0, 1)))
    assert _efeitos_por_id(r) == {i: 12 for i in ids}
    assert arena.efeitos("INIMIGO", ids[0])["QUEIMADURA"] == 3


def test_lamina_do_rei_varre_cinco_e_faz_sangrar(arena):
    o = arena.lugar([(1, -2), (1, -1), (1, 0), (1, 1), (1, 2)])
    ids = [arena.inimigo(_soma(o, (1, k))) for k in (-2, 0, 2)]
    r = arena.lancar(arena.dar(LAMINA_REI), _soma(o, (1, 0)))
    assert _efeitos_por_id(r) == {i: 10 for i in ids} and len(r["tiles"]) == 5
    assert arena.efeitos("INIMIGO", ids[2]) == {"SANGRAMENTO": 2}


def test_chefe_grande_leva_o_giro_uma_vez_so(arena):
    o = arena.lugar([(1, -1), (2, -1), (1, 0), (2, 0)])
    rei = arena.inimigo(_soma(o, (1, -1)), tipo=REI_GOBLIN, vida=90)
    r = arena.lancar(arena.dar(MACHADO), _soma(o, (1, 0)))
    assert [(a["id"], a["efeito"]) for a in r["alvos"]] == [(rei, 6)] and arena.vida(rei) == 84


def test_tanque_de_frente_segura_metade_do_golpe(arena):
    o = arena.lugar([(1, 0)])
    orc = arena.inimigo(_soma(o, (1, 0)), tipo=ORC_ESCUDEIRO, frente_x=-1, frente_y=0)
    assert arena.lancar(arena.dar(ESPADA), _soma(o, (1, 0)))["alvos"] == [
        {"tipo": "INIMIGO", "id": orc, "x": o[0] + 1, "y": o[1], "efeito": 2}]


# ------------------------------------------------------------------ martelo: cruz, empurrão e impacto
def test_martelo_acerta_a_cruz_empurra_e_atordoa(arena):
    o = arena.lugar([(1, 0), (1, -1), (2, 0), (1, -2)])
    centro, cima = arena.inimigo(_soma(o, (1, 0))), arena.inimigo(_soma(o, (1, -1)))
    r = arena.lancar(arena.dar(MARTELO), _soma(o, (1, 0)))
    assert _efeitos_por_id(r) == {centro: 7, cima: 7}
    assert arena.pos_inimigo(centro) == _soma(o, (2, 0)) and arena.pos_inimigo(cima) == _soma(o, (1, -2))
    assert sorted((m["id"], tuple(m["para"]), m["impacto"]) for m in r["movimentos"]) == sorted(
        [(centro, _soma(o, (2, 0)), 0), (cima, _soma(o, (1, -2)), 0)])
    assert arena.efeitos("INIMIGO", centro) == {"ATORDOADO": 1}


def test_martelo_contra_a_pedra_da_mais_2(arena):
    o = arena.lugar([(1, 0)], pedras=[(2, 0)])
    alvo = arena.inimigo(_soma(o, (1, 0)))
    r = arena.lancar(arena.dar(MARTELO), _soma(o, (1, 0)))
    assert r["movimentos"] == [{"tipo": "INIMIGO", "id": alvo, "de": list(_soma(o, (1, 0))),
                                "para": list(_soma(o, (1, 0))), "impacto": 2}]
    assert _efeitos_por_id(r) == {alvo: 9} and r["efeito"] == 9 and arena.vida(alvo) == 21
    assert _sql("SELECT impacto, efeito FROM jogada_alvo WHERE jogada_id = %s", (r["jogada_id"],)) == [
        {"impacto": 2, "efeito": 9}]


def test_martelo_contra_outra_unidade_da_impacto_e_nao_fere_quem_segurou(arena):
    o = arena.lugar([(1, 0), (1, -1), (1, -2)])
    alvo = arena.inimigo(_soma(o, (1, -1)))
    arena.por(arena.aliados[0], _soma(o, (1, -2)))
    vida_aliado = arena.eu(arena.aliados[0])["vida"]
    r = arena.lancar(arena.dar(MARTELO), _soma(o, (1, 0)))
    assert _efeitos_por_id(r) == {alvo: 9} and arena.pos_inimigo(alvo) == _soma(o, (1, -1))
    assert arena.eu(arena.aliados[0])["vida"] == vida_aliado


def test_impacto_que_mata_credita_quem_golpeou(arena):
    o = arena.lugar([(1, 0)], pedras=[(2, 0)])
    alvo = arena.inimigo(_soma(o, (1, 0)), vida=8)
    r = arena.lancar(arena.dar(MARTELO), _soma(o, (1, 0)))
    assert arena.vida(alvo) == 0 and [m["inimigo_id"] for m in r["mortes"]] == [alvo]
    assert _sql("SELECT morto_por FROM inimigo WHERE id = %s", (alvo,))[0]["morto_por"] == arena.heroi


def test_quem_morre_no_golpe_nao_e_empurrado(arena):
    o = arena.lugar([(1, 0), (2, 0)])
    alvo = arena.inimigo(_soma(o, (1, 0)), vida=5)
    r = arena.lancar(arena.dar(MARTELO), _soma(o, (1, 0)))
    assert arena.vida(alvo) == 0 and arena.pos_inimigo(alvo) == _soma(o, (1, 0)) and r["movimentos"] == []


def test_empurrao_na_borda_do_mapa_da_impacto(arena):
    borda = next(p for p in sorted(arena.tiles) if p[0] == 31 and 2 <= p[1] <= 29 and arena.tiles[p][1]
                 and arena.tiles[(30, p[1])][1])
    arena._afastar_jogadores()
    arena.por(arena.heroi, (30, borda[1]))
    alvo = arena.inimigo(borda)
    r = arena.lancar(arena.dar(MARTELO), borda)
    assert [(m["id"], m["impacto"]) for m in r["movimentos"]] == [(alvo, 2)] and arena.vida(alvo) == 21


# ------------------------------------------------------------------ à distância
def test_arco_para_no_primeiro_e_gasta_uma_flecha(arena):
    o = arena.lugar([(1, 0), (2, 0), (3, 0), (4, 0)])
    perto, longe = arena.inimigo(_soma(o, (2, 0))), arena.inimigo(_soma(o, (4, 0)))
    arena.dar(FLECHA, 10)
    r = arena.lancar(arena.dar(ARCO), _soma(o, (4, 0)))
    assert _efeitos_por_id(r) == {perto: 3} and arena.vida(longe) == 30
    assert r["tiles"] == [list(_soma(o, (k, 0))) for k in (1, 2)] and arena.quantidade(FLECHA) == 9


def test_pedra_segura_a_flecha_sem_gastar_acao_nem_flecha(arena):
    o = arena.lugar([(1, 0), (3, 0)], pedras=[(2, 0)])
    alvo = arena.inimigo(_soma(o, (3, 0)))
    arena.dar(FLECHA, 10)
    arco = arena.dar(ARCO)
    with pytest.raises(RegraErro, match="terreno bloqueia"):
        arena.lancar(arco, _soma(o, (3, 0)))
    assert arena.vida(alvo) == 30 and arena.eu()["acoes"] == 2 and arena.quantidade(FLECHA) == 10


def test_aliado_na_linha_de_tiro_segura_a_flecha(arena):
    o = arena.lugar([(1, 0), (2, 0), (3, 0)])
    arena.inimigo(_soma(o, (3, 0)))
    arena.por(arena.aliados[0], _soma(o, (1, 0)))
    arena.dar(FLECHA, 3)
    with pytest.raises(RegraErro, match="aliado na linha de tiro"):
        arena.lancar(arena.dar(ARCO), _soma(o, (3, 0)))


def test_besta_atravessa_dois_ate_o_alcance(arena):
    o = arena.lugar([(k, 0) for k in range(1, 7)])
    ids = [arena.inimigo(_soma(o, (k, 0))) for k in (2, 4, 6)]
    arena.por(arena.aliados[0], _soma(o, (3, 0)))            # o virote passa pelo aliado sem feri-lo
    arena.dar(VIROTE, 4)
    r = arena.lancar(arena.dar(BESTA), _soma(o, (2, 0)))
    assert _efeitos_por_id(r) == {ids[0]: 6, ids[1]: 6} and arena.vida(ids[2]) == 30
    assert arena.quantidade(VIROTE) == 3


def test_cajado_ricocheteia_com_fatores(arena):
    o = arena.lugar([(1, 0), (2, 0), (3, 0), (4, 1), (5, 2)])
    ids = [arena.inimigo(_soma(o, r)) for r in ((3, 0), (4, 1), (5, 2))]
    arena.dar(MANA, 2)
    r = arena.lancar(arena.dar(CAJADO), _soma(o, (3, 0)))
    assert [(a["id"], a["efeito"]) for a in r["alvos"]] == list(zip(ids, (5, 3, 2)))
    fatores = _sql("SELECT alvo_id, fator FROM jogada_alvo WHERE jogada_id = %s ORDER BY fator DESC",
                   (r["jogada_id"],))
    assert [float(f["fator"]) for f in fatores] == [1.0, 0.6, 0.4]


# ------------------------------------------------------------------ defesa
def test_escudos_proprios_so_em_quem_usa(arena):
    o = arena.lugar([(1, 0)])
    arena.por(arena.aliados[0], _soma(o, (1, 0)))
    for carta, valor in ((ESCUDO, 5), (ARMADURA, 8)):
        antes = arena.eu()["escudo"]
        r = arena.lancar(arena.dar(carta), o)
        assert _efeitos_por_id(r) == {arena.heroi: valor} and arena.eu()["escudo"] == antes + valor
    assert arena.eu(arena.aliados[0])["escudo"] == 0


def test_egide_protege_quem_esta_colado():
    arena = _Arena.classica(aliados=2)
    o = arena.lugar([(1, 0), (0, 2)])
    colado, longe = arena.aliados
    arena.por(colado, _soma(o, (1, 0)))
    arena.por(longe, _soma(o, (0, 2)))
    r = arena.lancar(arena.dar(EGIDE), o)
    assert _efeitos_por_id(r) == {arena.heroi: 12, colado: 12} and arena.eu(longe)["escudo"] == 0


def test_escudo_torre_e_proprio():
    a = _Arena.classica(aliados=0)
    o = a.lugar([])
    assert a.lancar(a.dar(TORRE), o)["efeito"] == 9


# ------------------------------------------------------------------ PvPvE
def test_pvp_a_varredura_so_pega_o_outro_grupo():
    a = _Arena.pvpve()
    colega, rival = a.aliados
    o = a.lugar([(1, -1), (1, 1)])
    a.por(colega, _soma(o, (1, 1)))
    a.por(rival, _soma(o, (1, -1)))
    _sql("UPDATE participacao SET escudo = 2 WHERE partida_id = %s AND jogador_id = %s", (a.pid, rival))
    vida_rival, vida_colega = a.eu(rival)["vida"], a.eu(colega)["vida"]
    r = a.lancar(a.dar(ESPADA), _soma(o, (1, 0)))
    assert _efeitos_por_id(r) == {rival: 4}                       # 3 × 2 = 6, o escudo segura 2
    assert a.eu(rival)["vida"] == vida_rival - 4 and a.eu(colega)["vida"] == vida_colega


def test_pvp_golpe_so_no_proprio_grupo_e_recusado():
    a = _Arena.pvpve()
    colega = a.aliados[0]
    o = a.lugar([(1, 0)])
    a.por(colega, _soma(o, (1, 0)))
    with pytest.raises(RegraErro, match="RN40"):
        a.lancar(a.dar(ESPADA), _soma(o, (1, 0)))


# ------------------------------------------------------------------ consumíveis com padrão (v3, 22_itens_v3)
def test_bomba_explode_pelo_padrao_area(arena):
    o = arena.lugar([(2, 0), (3, 0), (3, 1)])
    ids = [arena.inimigo(_soma(o, r)) for r in ((3, 0), (3, 1))]
    r = arena.lancar(arena.dar(BOMBA), _soma(o, (3, 0)))
    assert _efeitos_por_id(r) == {ids[0]: 9, ids[1]: 9} and r["efeito"] == 18 and r["movimentos"] == []
    assert len(r["tiles"]) == 5
    jogada = _sql("SELECT padrao, base FROM jogada WHERE id = %s", (r["jogada_id"],))[0]
    assert jogada == {"padrao": "AREA", "base": 9}
    assert len(_sql("SELECT 1 FROM jogada_alvo WHERE jogada_id = %s", (r["jogada_id"],))) == 2


# ------------------------------------------------------------------ travas do banco
def test_alvo_fora_da_transacao_da_jogada_e_recusado(arena):
    o = arena.lugar([(1, 0)])
    alvo = arena.inimigo(_soma(o, (1, 0)))
    r = arena.lancar(arena.dar(ESPADA), _soma(o, (1, 0)))
    with pytest.raises(RegraErro, match="RN51"):
        _sql("""INSERT INTO jogada_alvo (jogada_id, alvo_tipo, alvo_id, x, y) VALUES (%s, 'INIMIGO', %s, %s, %s)""",
             (r["jogada_id"], alvo, *_soma(o, (1, 0))))
    with pytest.raises(RegraErro, match="RN52"):
        _sql("UPDATE jogada_alvo SET impacto = 2 WHERE jogada_id = %s", (r["jogada_id"],))


def _jogada_crua(arena: _Arena, item: int, alvo: Pos, cur) -> int:
    cur.execute("""INSERT INTO jogada (partida_id, jogador_id, carta_id, item_id, alvo_x, alvo_y)
                   VALUES (%s, %s, NULL, %s, %s, %s) RETURNING id""", (arena.pid, arena.heroi, item, *alvo))
    return cur.fetchone()["id"]


def test_alvo_longe_do_golpe_ou_do_lado_errado_e_recusado(arena):
    o = arena.lugar([(1, 0), (6, 0)])
    perto, longe = arena.inimigo(_soma(o, (1, 0))), arena.inimigo(_soma(o, (6, 0)))
    espada, escudo = arena.dar(ESPADA), arena.dar(ESCUDO)
    casos = [
        (espada, _soma(o, (1, 0)), ("INIMIGO", longe, _soma(o, (6, 0))), "RN51: o tile"),
        (espada, _soma(o, (1, 0)), ("INIMIGO", perto, _soma(o, (1, 1))), "RN51: o inimigo não está"),
        (espada, _soma(o, (1, 0)), ("JOGADOR", arena.heroi, o), "RN40"),
        (escudo, o, ("INIMIGO", perto, _soma(o, (1, 0))), "RN41"),
    ]
    for item, alvo, (tipo, id_, (x, y)), erro in casos:
        with pytest.raises(RegraErro, match=erro):
            with transacao() as cur:
                jogada = _jogada_crua(arena, item, alvo, cur)
                cur.execute("""INSERT INTO jogada_alvo (jogada_id, alvo_tipo, alvo_id, x, y)
                               VALUES (%s, %s, %s, %s, %s)""", (jogada, tipo, id_, x, y))
    assert arena.vida(perto) == 30 and arena.eu()["acoes"] == 2


def test_jogada_crua_de_arma_com_padrao_nao_acerta_ninguem_sozinha(arena):
    o = arena.lugar([(1, 0)])
    alvo = arena.inimigo(_soma(o, (1, 0)))
    with transacao() as cur:
        jogada = _jogada_crua(arena, arena.dar(ESPADA), _soma(o, (1, 0)), cur)
    assert arena.vida(alvo) == 30
    assert _sql("SELECT padrao, efeito FROM jogada WHERE id = %s", (jogada,))[0] == {"padrao": "VARREDURA",
                                                                                     "efeito": 0}


# ------------------------------------------------------------------ mensagem pelo WebSocket
def test_mensagem_jogada_traz_alvos_tiles_e_movimentos(arena):
    from testes.test_partida import _WS, _ler_ate        # servidor de teste (sobe ao importar)
    o = arena.lugar([(1, 0), (2, 0)])
    alvo = arena.inimigo(_soma(o, (1, 0)))
    martelo = arena.dar(MARTELO)
    apelido = _sql("SELECT apelido FROM jogador WHERE usuario_id = %s", (arena.heroi,))[0]["apelido"]
    token = contas._abrir_sessao({"id": arena.heroi, "apelido": apelido})["token"]
    with _WS(f"/ws/{arena.pid}", token) as ws:
        _ler_ate(ws, "estado")
        ws.send_json({"acao": "lancar", "item": martelo, "x": o[0] + 1, "y": o[1]})
        jogada = _ler_ate(ws, "jogada")
    assert jogada["alvos"] == [{"tipo": "INIMIGO", "id": alvo, "x": o[0] + 1, "y": o[1], "efeito": 7}]
    assert [o[0] + 1, o[1]] in jogada["tiles"] and len(jogada["tiles"]) == 5
    assert jogada["movimentos"] == [{"tipo": "INIMIGO", "id": alvo, "de": [o[0] + 1, o[1]],
                                     "para": [o[0] + 2, o[1]], "impacto": 0}]
    assert jogada["efeito"] == 7 and jogada["efeito_aplicado"] == "ATORDOADO"


def test_projetil_e_parede_bloqueiam():
    assert set(golpes.BLOQUEIA_PROJETIL) == {6, 8}
