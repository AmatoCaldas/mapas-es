"""Gerador de andares da Masmorra (motor/masmorra.py): conexidade, determinismo, limites,
nada nascendo em parede, escada/extração onde devem, arena com chefe no último andar."""
from __future__ import annotations

import json
from collections import deque

import pytest

from motor.masmorra import (
    ANDARES_POR_REGIAO, CHEFE_POR_REGIAO, DIST_SEGURA, ELENCO, ESCADA, EXTRACAO, MAX_JOGADORES, PAREDE,
    PISO, RARIDADES, TAMANHO, _principal, alcancaveis, desenhar, distancia, gerar_andar,
    quantidade_inimigos, tem_extracao, total_andares,
)

SEMENTES = range(25)
JOGADORES = (1, 4, 8)


def todos_os_andares(sementes=SEMENTES, jogadores=JOGADORES):
    for regiao, total in ANDARES_POR_REGIAO.items():
        for numero in range(1, total + 1):
            for semente in sementes:
                for j in jogadores:
                    yield gerar_andar(regiao, numero, total, semente, j)


ANDARES = list(todos_os_andares())


def contar(andar, terreno):
    return sum(1 for linha in andar.terreno for t in linha if t == terreno)


# ------------------------------------------------------------------------------ estrutura
def test_andares_por_regiao():
    assert [total_andares(r) for r in (1, 2, 3, 4)] == [3, 4, 4, 5]
    with pytest.raises(ValueError):
        total_andares(9)


def test_parametros_invalidos():
    with pytest.raises(ValueError):
        gerar_andar(7, 1, 3, 1, 1)
    with pytest.raises(ValueError):
        gerar_andar(1, 4, 3, 1, 1)
    with pytest.raises(ValueError):
        gerar_andar(1, 0, 3, 1, 1)


def test_grade_16x16_com_borda_de_parede_e_terrenos_validos():
    for a in ANDARES:
        assert len(a.terreno) == TAMANHO and all(len(l) == TAMANHO for l in a.terreno)
        assert {t for l in a.terreno for t in l} <= {PISO, PAREDE, ESCADA, EXTRACAO}
        borda = [(x, y) for x in range(TAMANHO) for y in (0, TAMANHO - 1)] + \
                [(x, y) for y in range(TAMANHO) for x in (0, TAMANHO - 1)]
        assert all(a.terreno_em(p) == PAREDE for p in borda)
        assert len(a.tiles()) == TAMANHO * TAMANHO


def test_todo_tile_transitavel_e_alcancavel_da_entrada():
    for a in ANDARES:
        livres = {(x, y) for y in range(TAMANHO) for x in range(TAMANHO) if a.transitavel((x, y))}
        assert alcancaveis(a.terreno, a.entrada) == livres, (a.regiao_id, a.numero, a.semente)


def test_bfs_independente_chega_na_escada_e_na_extracao():
    """Conexidade conferida por um BFS escrito aqui (não o do módulo)."""
    for a in ANDARES[::7]:
        vistos, fila = {a.entrada}, deque([a.entrada])
        while fila:
            x, y = fila.popleft()
            for v in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if v not in vistos and a.terreno[v[1]][v[0]] != PAREDE:
                    vistos.add(v)
                    fila.append(v)
        alvos = list(a.extracao) + ([a.escada] if a.escada else []) + [(b.x, b.y) for b in a.baus]
        alvos += [(i.x, i.y) for i in a.inimigos] + list(a.inicio)
        assert set(alvos) <= vistos


def test_nada_nasce_em_parede_nem_empilhado():
    for a in ANDARES:
        pontos = list(a.inicio) + [(i.x, i.y) for i in a.inimigos] + [(b.x, b.y) for b in a.baus]
        assert all(a.transitavel(p) for p in pontos)
        assert len(pontos) == len(set(pontos))
        if a.chefe:
            assert all(a.transitavel(p) for p in a.chefe.tiles())
            assert not set(a.chefe.tiles()) & set(pontos)
        especiais = set(a.extracao) | ({a.escada} if a.escada else set())
        assert not {(i.x, i.y) for i in a.inimigos} & especiais
        assert not {(b.x, b.y) for b in a.baus} & especiais


def test_pilares_sao_parede_dentro_de_sala():
    for a in ANDARES:
        for p in a.pilares:
            assert a.terreno_em(p) == PAREDE
            assert any(s.contem(p) for s in a.salas)


# ------------------------------------------------------------------------------ escada, extração e arena
def test_escada_so_nos_andares_nao_finais():
    for a in ANDARES:
        if a.final:
            assert a.escada is None and contar(a, ESCADA) == 0
        else:
            assert a.escada is not None and contar(a, ESCADA) == 1
            assert a.terreno_em(a.escada) == ESCADA


def test_extracao_nos_pares_e_no_final():
    for a in ANDARES:
        esperado = a.numero % 2 == 0 or a.numero == a.total
        assert tem_extracao(a.numero, a.total) == esperado
        assert bool(a.extracao) == esperado
        assert contar(a, EXTRACAO) == len(a.extracao)
        assert all(a.terreno_em(p) == EXTRACAO for p in a.extracao)


def test_escada_e_extracao_em_salas_diferentes_e_longe_da_entrada():
    for a in ANDARES:
        if a.final or not a.extracao:
            continue
        sala = lambda p: next(s for s in a.salas if s.contem(p))  # noqa: E731, B023 (usada dentro da própria volta do laço)
        assert sala(a.escada).id != sala(a.extracao[0]).id
        assert sala(a.escada).papel == "ESCADA" and sala(a.extracao[0]).papel == "EXTRACAO"
        assert sala(a.entrada).papel == "ENTRADA"


def test_ultimo_andar_e_arena_aberta_com_o_chefe_da_regiao():
    for a in ANDARES:
        if not a.final:
            assert a.chefe is None
            continue
        assert a.chefe.tipo == CHEFE_POR_REGIAO[a.regiao_id] and a.chefe.tamanho == 2
        assert len(a.salas) == 1 and a.salas[0].papel == "ARENA"
        assert (a.salas[0].largura, a.salas[0].altura) == (14, 14)
        interior = [(x, y) for x in range(1, 15) for y in range(1, 15)]
        assert all(a.transitavel(p) or p in a.pilares for p in interior)
        assert not a.inimigos              # quem aparece na arena é o chefe que invoca
        assert a.extracao_apos_chefe
        # o portal fica atrás do chefe: entrada embaixo, chefe no meio, extração em cima
        assert max(y for _, y in a.extracao) < a.chefe.y < a.entrada[1]
        assert all(RARIDADES.index(b.raridade) >= RARIDADES.index("RARO") for b in a.baus)


def test_andares_comuns_tem_salas_variadas():
    tamanhos = {(s.largura, s.altura) for a in ANDARES if not a.final for s in a.salas}
    assert len(tamanhos) >= 10
    assert all(4 <= len(a.salas) <= 7 for a in ANDARES if not a.final)


# ------------------------------------------------------------------------------ jogadores e inimigos
def test_uma_vaga_por_jogador_na_sala_de_entrada():
    for j in (0, 1, 3, 8, 12):
        a = gerar_andar(2, 1, 4, 11, j)
        esperado = max(1, min(MAX_JOGADORES, j))
        assert len(a.inicio) == esperado and a.jogadores == esperado
        assert a.entrada in a.inicio
        entrada = next(s for s in a.salas if s.papel == "ENTRADA")
        assert all(entrada.contem(p) for p in a.inicio)
    arena = gerar_andar(2, 4, 4, 11, 8)
    assert len(arena.inicio) == 8 and all(p[1] >= 10 for p in arena.inicio)   # longe do chefe


def test_sala_de_entrada_e_segura():
    for a in ANDARES:
        entrada = next(s for s in a.salas if s.contem(a.entrada))
        for i in a.inimigos:
            assert not entrada.contem((i.x, i.y))
            assert min(distancia((i.x, i.y), p) for p in a.inicio) >= DIST_SEGURA


def test_inimigos_sao_do_elenco_da_regiao_e_respeitam_o_andar_minimo():
    for a in ANDARES:
        permitidos = {t for t, _, minimo in ELENCO[a.regiao_id] if minimo <= a.numero}
        assert {i.tipo for i in a.inimigos} <= permitidos


def test_quantidade_de_inimigos_escala_com_grupo_e_profundidade():
    assert quantidade_inimigos(1, 1, 1) < quantidade_inimigos(1, 1, 4) < quantidade_inimigos(1, 1, 8)
    assert quantidade_inimigos(4, 1, 4) < quantidade_inimigos(4, 3, 4)
    soma = lambda numero, j: sum(len(gerar_andar(4, numero, 5, s, j).inimigos) for s in range(30))  # noqa: E731
    assert soma(1, 1) < soma(1, 8)
    assert soma(1, 4) < soma(4, 4)


# ------------------------------------------------------------------------------ baús
def test_bau_encostado_na_parede_e_fora_da_sala_de_entrada():
    for a in ANDARES:
        if a.final:
            continue
        for b in a.baus:
            sala = a.salas[b.sala]
            assert sala.papel != "ENTRADA" and sala.contem((b.x, b.y))
            assert any(a.terreno_em(v) == PAREDE for v in ((b.x + 1, b.y), (b.x - 1, b.y),
                                                          (b.x, b.y + 1), (b.x, b.y - 1)))


def test_raridade_dos_baus_cresce_com_a_profundidade():
    def media(regiao, numero):
        total = total_andares(regiao)
        notas = [RARIDADES.index(b.raridade) for s in range(150)
                 for b in gerar_andar(regiao, numero, total, s, 4).baus]
        return sum(notas) / len(notas)
    for regiao in (1, 4):
        medias = [media(regiao, n) for n in range(1, total_andares(regiao))]
        assert medias == sorted(medias) and medias[0] < medias[-1]
    assert media(1, 1) < media(4, 1)    # região mais difícil, tabela melhor


def test_mais_fundo_tem_mais_baus():
    assert len(gerar_andar(4, 4, 5, 3, 1).baus) >= len(gerar_andar(4, 1, 5, 3, 1).baus)


# ------------------------------------------------------------------------------ determinismo e saída
def test_mesma_semente_mesmo_andar():
    for regiao, total in ANDARES_POR_REGIAO.items():
        for numero in range(1, total + 1):
            assert gerar_andar(regiao, numero, total, 1234, 5) == gerar_andar(regiao, numero, total, 1234, 5)


def test_sementes_diferentes_geram_mapas_diferentes():
    mapas = {gerar_andar(1, 1, 3, s, 4).terreno for s in range(20)}
    assert len(mapas) >= 18
    # a mesma semente em andares diferentes também não repete o mapa
    assert gerar_andar(3, 1, 4, 5, 4).terreno != gerar_andar(3, 2, 4, 5, 4).terreno


def test_para_dict_e_json():
    a = gerar_andar(2, 4, 4, 9, 6)
    d = json.loads(json.dumps(a.para_dict()))
    assert d["tamanho"] == 16 and d["chefe"]["tipo"] == 17 and len(d["inicio"]) == 6
    assert d["extracao_apos_chefe"] is True and d["escada"] is None
    b = gerar_andar(2, 2, 4, 9, 6).para_dict()
    assert b["escada"] is not None and len(b["extracoes"]) == 4 and b["chefe"] is None


def test_visualizacao_ascii(capsys):
    assert _principal(["1", "2", "42", "4"]) == 0
    saida = capsys.readouterr().out
    assert "Floresta" in saida and ">" in saida and "X" in saida and "E" in saida
    assert _principal([]) == 2
    texto = desenhar(gerar_andar(4, 5, 5, 7, 8))
    assert texto.count("C") >= 4 and "Yeti Ancião" in texto
