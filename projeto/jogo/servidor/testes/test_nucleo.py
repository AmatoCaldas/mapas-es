"""Testes do núcleo puro do motor: grade (caminho/alcance), IA dos inimigos e spawn."""
from motor.grade import ao_alcance, caminho, distancia
from motor.ia import Alvo, Inimigo, planejar as planejar_ia
import random

from motor.spawn import DISTANCIA_MIN_INIMIGOS, QTD_INIMIGOS, QTD_LOOTS, planejar as planejar_spawn
from motor.spawn import (DISTANCIA_MIN_BAUS, INIMIGOS_POR_JOGADOR_EXTRA, ITENS_POR_BAU, QTD_BAUS,
                         quantidade_inimigos, reforcos, sortear_bau, sortear_drops, sortear_ouro)


def tudo_livre(_):
    return True


# ---------------------------------------------------------------- grade
def test_caminho_reto_tem_o_tamanho_da_distancia():
    rota = caminho((0, 0), [(3, 0)], tudo_livre)
    assert rota == [(1, 0), (2, 0), (3, 0)]


def test_caminho_contorna_obstaculo():
    parede = {(1, 0), (1, 1)}
    rota = caminho((0, 0), [(2, 0)], lambda p: p not in parede)
    assert rota is not None and rota[-1] == (2, 0)
    assert not set(rota) & parede
    assert len(rota) == 6          # desce até (0,2), atravessa e sobe


def test_caminho_respeita_limite_de_passos():
    assert caminho((0, 0), [(5, 0)], tudo_livre, limite=4) is None
    assert caminho((0, 0), [(4, 0)], tudo_livre, limite=4) is not None


def test_destino_pode_estar_ocupado_mas_o_caminho_nao():
    rota = caminho((0, 0), [(2, 0)], lambda p: p != (2, 0))
    assert rota == [(1, 0), (2, 0)]


def test_alcance_e_um_losango_de_manhattan():
    tiles = ao_alcance((10, 10), 3)
    assert (12, 11) in tiles and (14, 13) not in tiles
    assert all(distancia((10, 10), t) <= 3 for t in tiles)
    assert len(tiles) == 25        # 1 + 4 + 8 + 12


# ---------------------------------------------------------------- IA
def test_inimigo_adjacente_ataca_sem_andar():
    acoes = planejar_ia([Inimigo(1, (5, 5), 3)], [Alvo(9, (5, 6))], tudo_livre)
    assert acoes[0].caminho == [] and acoes[0].ataca == 9 and acoes[0].dano == 3


def test_inimigo_anda_no_maximo_3_e_ataca_se_chegar():
    acoes = planejar_ia([Inimigo(1, (5, 5), 4)], [Alvo(9, (5, 9))], tudo_livre)
    assert len(acoes[0].caminho) == 3 and acoes[0].caminho[-1] == (5, 8)
    assert acoes[0].ataca == 9


def test_inimigo_longe_nao_percebe_o_jogador():
    assert planejar_ia([Inimigo(1, (0, 0), 3)], [Alvo(9, (20, 20))], tudo_livre) == []


def test_dois_inimigos_nao_param_no_mesmo_tile():
    acoes = planejar_ia([Inimigo(1, (5, 2), 3), Inimigo(2, (5, 3), 3)], [Alvo(9, (5, 5))], tudo_livre)
    finais = [a.caminho[-1] if a.caminho else None for a in acoes]
    finais = [f for f in finais if f]
    assert len(finais) == len(set(finais))


# ---------------------------------------------------------------- spawn
def test_spawn_respeita_quantidades_e_distancias():
    agua = {(x, y) for x in range(10, 14) for y in range(10, 14)}
    transitavel = lambda p: p not in agua  # noqa: E731
    plano = planejar_spawn(3, transitavel, semente=42)
    assert len(plano.inicio) == 4 and len(plano.inimigos) == QTD_INIMIGOS[3]
    assert len(plano.loots) == QTD_LOOTS
    todos = plano.inicio + [p for _, p in plano.inimigos] + [p for _, p in plano.loots]
    assert len(todos) == len(set(todos))                      # ninguém no mesmo tile
    assert not set(todos) & agua                              # tudo em tile transitável
    assert all(min(distancia(p, s) for s in plano.inicio) >= DISTANCIA_MIN_INIMIGOS for _, p in plano.inimigos)


def test_spawn_e_deterministico_pela_semente():
    assert planejar_spawn(1, tudo_livre, 7) == planejar_spawn(1, tudo_livre, 7)


# ---------------------------------------------------------------- v2: spawn com elenco, escala, baús e loot
def test_inimigos_escalam_com_o_grupo():
    assert quantidade_inimigos(1, 1) == QTD_INIMIGOS[1]
    assert quantidade_inimigos(4, 4) == QTD_INIMIGOS[4] + 3 * INIMIGOS_POR_JOGADOR_EXTRA
    plano = planejar_spawn(1, tudo_livre, semente=3, jogadores=3)
    assert len(plano.inimigos) == QTD_INIMIGOS[1] + 2 * INIMIGOS_POR_JOGADOR_EXTRA


def test_spawn_usa_o_elenco_dado():
    plano = planejar_spawn(2, tudo_livre, semente=5, elenco=[(14, 1)])
    assert {t for t, _ in plano.inimigos} == {14}


def test_lobos_nascem_em_bando():
    for semente in range(10):
        plano = planejar_spawn(1, tudo_livre, semente=semente, elenco=[(2, 1)], matilha=[2])
        lobos = [p for _, p in plano.inimigos]
        acompanhados = [p for p in lobos if any(q != p and distancia(p, q) <= 2 for q in lobos)]
        assert len(acompanhados) >= len(lobos) - 1          # só o último bando pode sair cortado pela conta


def test_baus_ficam_longe_do_inicio_e_sem_sobrepor():
    plano = planejar_spawn(4, tudo_livre, semente=11, jogadores=3)
    assert len(plano.baus) == QTD_BAUS + 1
    posicoes = [p for _, p in plano.baus]
    ocupados = plano.inicio + [p for _, p in plano.inimigos] + [p for _, p in plano.loots]
    assert not set(posicoes) & set(ocupados) and len(set(posicoes)) == len(posicoes)
    assert all(min(distancia(p, s) for s in plano.inicio) >= DISTANCIA_MIN_BAUS for p in posicoes)


def test_reforcos_nascem_longe_dos_jogadores():
    jogadores = [(2, 2), (30, 30)]
    novos = reforcos(3, tudo_livre, ocupado=[(5, 5)], jogadores=jogadores, elenco=[(1, 1)], semente=1)
    assert len(novos) == 3
    assert all(min(distancia(p, j) for j in jogadores) >= DISTANCIA_MIN_INIMIGOS for _, p in novos)


def test_drop_respeita_a_chance_e_a_quantidade():
    rnd = random.Random(1)
    sempre = [sortear_drops([(21, 1.0, 2, 4)], rnd) for _ in range(50)]
    assert all(len(d) == 1 and 2 <= d[0][1] <= 4 for d in sempre)
    raros = sum(bool(sortear_drops([(21, 0.05, 1, 1)], rnd)) for _ in range(2000))
    assert 50 < raros < 160                                    # ~5 %
    assert sortear_ouro(0, 0, rnd) == 0 and 3 <= sortear_ouro(3, 7, rnd) <= 7


def test_bau_sorteia_sem_repetir_carta():
    tabela = [(c, 1, 1, 3) for c in range(1, 6)]
    minimo, maximo = ITENS_POR_BAU["LENDARIO"]
    for semente in range(30):
        itens = sortear_bau("LENDARIO", tabela, random.Random(semente))
        assert minimo <= len(itens) <= maximo and len({c for c, _ in itens}) == len(itens)
    assert sortear_bau("EPICO", [(7, 1, 1, 1)], random.Random(0)) == [(7, 1)]   # tabela curta não quebra


def test_ia_antiga_continua_valendo_para_o_bruto_padrao():
    acoes = planejar_ia([Inimigo(1, (5, 5), 3)], [Alvo(9, (5, 6))], tudo_livre)
    assert acoes[0].tipo == "atacar" and acoes[0].relato()["ataca"] == 9


# ---------------------------------------------------------------- onda 2 (I): loot do chão por raridade
TABELA_FALSA = {"COMUM": [(24, 1, 3, 6)], "INCOMUM": [(36, 1, 1, 1)], "RARO": [(45, 1, 1, 1)],
                "EPICO": [(46, 1, 1, 1)], "LENDARIO": [(47, 1, 1, 1)]}


def test_loot_do_chao_respeita_a_profundidade():
    from motor.spawn import sortear_loot_chao
    rnd = random.Random(5)
    raso = [sortear_loot_chao(TABELA_FALSA, 1, rnd) for _ in range(400)]
    fundo = [sortear_loot_chao(TABELA_FALSA, 5, rnd) for _ in range(400)]
    assert not {c for c, _ in raso} & {46, 47}                # nada épico/lendário na superfície
    assert 47 in {c for c, _ in fundo}                        # bem fundo, a coroa aparece
    assert all(3 <= q <= 6 for c, q in raso if c == 24)       # quantidade da linha (punhado de flechas)
    assert sum(c == 24 for c, _ in raso) > sum(c == 24 for c, _ in fundo)


def test_spawn_com_tabela_tem_quantidade_por_tile():
    plano = planejar_spawn(1, tudo_livre, semente=11, tabela_loot=TABELA_FALSA)
    assert len(plano.loots) == QTD_LOOTS and set(plano.quantidades) == {p for _, p in plano.loots}
    assert planejar_spawn(1, tudo_livre, semente=11).quantidades == {}   # sem tabela: como antes
