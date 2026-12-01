"""Padrões de golpe (v3, pacote N): motor/padroes.py contra os vetores compartilhados com o cliente.

testes/vetores_padroes.json é a fonte dos casos que o Python (aqui) e o TypeScript
(cliente/src/jogo/padroes.teste.mjs) precisam dar IGUAL. Os casos nascem em CASOS, abaixo; mudou a
regra de propósito? Regenere com `python -m testes.test_padroes gerar` (em projeto/jogo/servidor),
confira o diff do JSON caso a caso e rode os dois lados. Os testes "à mão" no fim conferem as regras
principais sem depender do arquivo gerado.
"""
from __future__ import annotations

import json
import os
import sys

import pytest

from motor import padroes
from motor.padroes import Golpe, Mapa, Unidade

VETORES = os.path.join(os.path.dirname(__file__), "vetores_padroes.json")
HEROI = {"tipo": "JOGADOR", "id": 1, "lado": "ALIADO"}


# ------------------------------------------------------------------ montagem dos casos
def _inimigo(id_: int, x: int, y: int, **extra) -> dict:
    return {"tipo": "INIMIGO", "id": id_, "x": x, "y": y, "lado": "INIMIGO", **extra}


def _aliado(id_: int, x: int, y: int, **extra) -> dict:
    return {"tipo": "JOGADOR", "id": id_, "x": x, "y": y, "lado": "ALIADO", **extra}


def _rival(id_: int, x: int, y: int, **extra) -> dict:
    """Jogador de outro grupo no PvPvE: é alvo de ataque."""
    return {"tipo": "JOGADOR", "id": id_, "x": x, "y": y, "lado": "INIMIGO", **extra}


def _caso(nome: str, padrao: str, origem, alvo, unidades=(), largura: int = 10, altura: int = 10,
          bloqueia=(), intransitavel=(), **golpe) -> dict:
    entrada = {"padrao": padrao, "origem": list(origem), "alvo": list(alvo),
               "categoria": golpe.pop("categoria", "ATAQUE"), "alcance": golpe.pop("alcance", 1),
               "params": golpe.pop("params", {}), "semente": golpe.pop("semente", 0),
               "mapa": {"largura": largura, "altura": altura, "bloqueia": [list(p) for p in bloqueia],
                        "intransitavel": [list(p) for p in intransitavel]},
               "unidades": [{**HEROI, "x": origem[0], "y": origem[1]}] + list(unidades)}
    assert not golpe, golpe
    return {"nome": nome, "entrada": entrada}


O = (5, 5)
CASOS = [
    # UNICO (+ flanco da Adaga)
    _caso("unico_inimigo", "UNICO", O, (6, 5), [_inimigo(10, 6, 5)]),
    _caso("unico_vazio", "UNICO", O, (6, 5)),
    _caso("unico_flanco", "UNICO", O, (6, 5), [_inimigo(10, 6, 5), _aliado(2, 7, 5)], params={"flanco": 1.5}),
    _caso("unico_flanco_so_heroi_nao_conta", "UNICO", O, (6, 5), [_inimigo(10, 6, 5)], params={"flanco": 1.5}),
    _caso("unico_flanco_aliado_caido_nao_conta", "UNICO", O, (6, 5),
          [_inimigo(10, 6, 5), _aliado(2, 7, 5, caido=True)], params={"flanco": 1.5}),
    _caso("unico_flanco_diagonal_nao_conta", "UNICO", O, (6, 5), [_inimigo(10, 6, 5), _aliado(2, 7, 6)],
          params={"flanco": 1.5}),
    _caso("unico_suporte_aliado_caido", "UNICO", O, (5, 6), [_aliado(2, 5, 6, caido=True)], categoria="SUPORTE"),
    _caso("unico_ataque_ignora_aliado", "UNICO", O, (6, 5), [_aliado(2, 6, 5)]),
    _caso("unico_pvp_rival", "UNICO", O, (6, 5), [_rival(3, 6, 5)]),
    _caso("unico_puxa_chicote", "UNICO", O, (8, 5), [_inimigo(10, 8, 5)], alcance=3, params={"puxa": 1}),
    _caso("unico_puxa_colado_sem_impacto", "UNICO", O, (6, 5), [_inimigo(10, 6, 5)], params={"puxa": 1}),
    _caso("unico_puxa_pedra_impacto", "UNICO", O, (7, 5), [_inimigo(10, 7, 5)], bloqueia=[(6, 5)],
          alcance=2, params={"puxa": 1}),
    _caso("unico_puxa_diagonal_eixo_x", "UNICO", O, (7, 7), [_inimigo(10, 7, 7)], alcance=4, params={"puxa": 1}),
    _caso("unico_puxa_2_para_colado", "UNICO", O, (8, 5), [_inimigo(10, 8, 5)], alcance=3, params={"puxa": 2}),
    # VARREDURA
    _caso("varredura3_leste", "VARREDURA", O, (6, 5),
          [_inimigo(10, 6, 4), _inimigo(11, 6, 5), _inimigo(12, 6, 6), _inimigo(13, 6, 7)], params={"largura": 3}),
    _caso("varredura3_norte", "VARREDURA", O, (5, 4), [_inimigo(10, 4, 4), _inimigo(11, 6, 4)], params={"largura": 3}),
    _caso("varredura5_sul", "VARREDURA", O, (5, 6),
          [_inimigo(10, 3, 6), _inimigo(11, 7, 6), _inimigo(12, 8, 6)], params={"largura": 5}),
    _caso("varredura5_oeste_borda", "VARREDURA", (1, 1), (0, 1), [_inimigo(10, 0, 0), _inimigo(11, 0, 3)],
          params={"largura": 5}),
    _caso("varredura_diagonal_empate_eixo_x", "VARREDURA", O, (6, 6), [_inimigo(10, 6, 6)], alcance=2,
          params={"largura": 3}),
    _caso("varredura_sem_direcao", "VARREDURA", O, O, [_inimigo(10, 6, 5)], alcance=0, params={"largura": 3}),
    _caso("varredura_poupa_aliado", "VARREDURA", O, (6, 5), [_aliado(2, 6, 4), _inimigo(10, 6, 6)],
          params={"largura": 3}),
    # ESTOCADA
    _caso("estocada2_leste", "ESTOCADA", O, (7, 5), [_inimigo(10, 6, 5), _inimigo(11, 7, 5), _inimigo(12, 8, 5)],
          alcance=2, params={"comprimento": 2}),
    _caso("estocada2_pedra_no_meio", "ESTOCADA", O, (7, 5), [_inimigo(10, 6, 5), _inimigo(11, 7, 5)],
          bloqueia=[(7, 5)], alcance=2, params={"comprimento": 2}),
    _caso("estocada2_direcao_dominante_y", "ESTOCADA", O, (6, 7), [_inimigo(10, 5, 6), _inimigo(11, 5, 7)],
          alcance=3, params={"comprimento": 2}),
    _caso("estocada2_empurra_em_fila", "ESTOCADA", O, (6, 5), [_inimigo(10, 6, 5), _inimigo(11, 7, 5)],
          params={"comprimento": 2, "empurra": 1}),
    # GIRO
    _caso("giro_todos_menos_aliado", "GIRO", O, (6, 5),
          [_inimigo(10, 4, 4), _inimigo(11, 5, 4), _aliado(2, 6, 4), _inimigo(12, 4, 6), _inimigo(13, 6, 6),
           _inimigo(14, 7, 5)]),
    _caso("giro_canto", "GIRO", (0, 0), (1, 0), [_inimigo(10, 1, 1), _inimigo(11, 0, 1)]),
    _caso("giro_empurra_tremor", "GIRO", O, (6, 5), [_inimigo(10, 6, 6), _inimigo(11, 4, 5), _inimigo(12, 5, 4)],
          params={"empurra": 1}),
    # CRUZ (+ empurrão do Martelo)
    _caso("cruz_martelo", "CRUZ", O, (6, 5),
          [_inimigo(10, 6, 5), _inimigo(11, 6, 4), _inimigo(12, 7, 5), _inimigo(13, 6, 6), _inimigo(14, 7, 7)]),
    _caso("cruz_empurra_todos", "CRUZ", O, (6, 5),
          [_inimigo(10, 6, 5), _inimigo(11, 6, 4), _inimigo(12, 7, 5), _inimigo(13, 6, 6)], params={"empurra": 1}),
    _caso("cruz_empurra_pedra", "CRUZ", O, (6, 5), [_inimigo(12, 7, 5)], bloqueia=[(8, 5)], params={"empurra": 1}),
    _caso("cruz_empurra_contra_unidade", "CRUZ", O, (6, 5), [_inimigo(11, 6, 4), _aliado(2, 6, 3)],
          params={"empurra": 1}),
    _caso("cruz_empurra_borda", "CRUZ", (8, 5), (9, 5), [_inimigo(10, 9, 5)], params={"empurra": 1}),
    _caso("cruz_empurra_agua", "CRUZ", O, (6, 5), [_inimigo(13, 6, 6)], intransitavel=[(6, 7)],
          params={"empurra": 1}),
    _caso("cruz_chefe_fixo", "CRUZ", O, (6, 5), [_inimigo(20, 6, 5, tamanho=2, fixo=True)], params={"empurra": 1}),
    _caso("cruz_empurra_2", "CRUZ", O, (6, 5), [_inimigo(12, 7, 5)], bloqueia=[(9, 5)], params={"empurra": 2}),
    # PROJETIL
    _caso("projetil_livre", "PROJETIL", (2, 5), (6, 5), [_inimigo(10, 6, 5)], alcance=4),
    _caso("projetil_para_no_primeiro", "PROJETIL", (2, 5), (6, 5), [_inimigo(10, 4, 5), _inimigo(11, 6, 5)],
          alcance=4),
    _caso("projetil_pedra_segura", "PROJETIL", (2, 5), (6, 5), [_inimigo(10, 6, 5)], bloqueia=[(4, 5)], alcance=4),
    _caso("projetil_agua_nao_segura", "PROJETIL", (2, 5), (6, 5), [_inimigo(10, 6, 5)], intransitavel=[(4, 5)],
          alcance=4),
    _caso("projetil_aliado_segura", "PROJETIL", (2, 5), (6, 5), [_aliado(2, 4, 5), _inimigo(10, 6, 5)], alcance=4),
    _caso("projetil_caido_nao_segura", "PROJETIL", (2, 5), (6, 5),
          [_aliado(2, 4, 5, caido=True), _inimigo(10, 6, 5)], alcance=4),
    _caso("projetil_diagonal", "PROJETIL", (1, 1), (4, 3), [_inimigo(10, 4, 3)], alcance=5),
    _caso("projetil_vazio", "PROJETIL", (2, 5), (6, 5), alcance=4),
    _caso("projetil_borda_do_andar", "PROJETIL", (5, 3), (9, 3), [], largura=8, altura=8, alcance=4),
    _caso("projetil_rival_pvp", "PROJETIL", (2, 5), (5, 5), [_aliado(2, 3, 4), _rival(3, 5, 5)], alcance=4),
    # PERFURANTE
    _caso("perfurante_besta", "PERFURANTE", (1, 5), (3, 5),
          [_inimigo(10, 3, 5), _aliado(2, 4, 5), _inimigo(11, 5, 5), _inimigo(12, 7, 5)], alcance=5),
    _caso("perfurante_pedra", "PERFURANTE", (1, 5), (3, 5), [_inimigo(10, 3, 5), _inimigo(11, 6, 5)],
          bloqueia=[(5, 5)], alcance=5),
    _caso("perfurante_diagonal", "PERFURANTE", (0, 0), (2, 1), [_inimigo(10, 2, 1), _inimigo(11, 4, 2)], alcance=5),
    _caso("perfurante_chefe_2x2_uma_vez", "PERFURANTE", (1, 5), (3, 5), [_inimigo(20, 4, 4, tamanho=2, fixo=True)],
          alcance=5),
    _caso("perfurante_sai_do_mapa", "PERFURANTE", (5, 2), (7, 2), [_inimigo(10, 9, 2)], alcance=6),
    # RICOCHETE
    _caso("ricochete_dois_saltos", "RICOCHETE", (1, 5), (5, 5),
          [_inimigo(10, 5, 5), _inimigo(11, 6, 6), _inimigo(12, 8, 6), _inimigo(13, 5, 8)], alcance=4,
          params={"saltos": 2, "distancia": 2}),
    _caso("ricochete_empate_y_depois_x", "RICOCHETE", (1, 5), (5, 5),
          [_inimigo(10, 5, 5), _inimigo(11, 6, 6), _inimigo(12, 4, 6), _inimigo(13, 6, 4)], alcance=4,
          params={"saltos": 1, "distancia": 2}),
    _caso("ricochete_sem_vizinho", "RICOCHETE", (1, 5), (5, 5), [_inimigo(10, 5, 5), _inimigo(11, 9, 9)], alcance=4,
          params={"saltos": 2, "distancia": 2}),
    _caso("ricochete_nao_volta", "RICOCHETE", (1, 5), (5, 5), [_inimigo(10, 5, 5), _inimigo(11, 6, 5)], alcance=4,
          params={"saltos": 2, "distancia": 2}),
    _caso("ricochete_bloqueado", "RICOCHETE", (1, 5), (5, 5), [_inimigo(10, 5, 5), _inimigo(11, 6, 5)],
          bloqueia=[(3, 5)], alcance=4, params={"saltos": 2, "distancia": 2}),
    _caso("ricochete_pula_aliado", "RICOCHETE", (1, 5), (5, 5), [_inimigo(10, 5, 5), _aliado(2, 6, 5),
                                                                  _inimigo(11, 7, 5)], alcance=4,
          params={"saltos": 2, "distancia": 2}),
    _caso("ricochete_tres_saltos_fator_minimo", "RICOCHETE", (0, 5), (2, 5),
          [_inimigo(10, 2, 5), _inimigo(11, 4, 5), _inimigo(12, 6, 5), _inimigo(13, 8, 5)], alcance=4,
          params={"saltos": 3, "distancia": 2}),
    # CORRENTE
    _caso("corrente_raio", "CORRENTE", (1, 1), (4, 4), [_inimigo(10, 4, 4), _inimigo(11, 5, 5), _inimigo(12, 7, 5)],
          alcance=6, params={"saltos": 2, "distancia": 2}),
    _caso("corrente_tile_vazio", "CORRENTE", (1, 1), (4, 4), [_inimigo(11, 5, 5)], alcance=6,
          params={"saltos": 2, "distancia": 2}),
    # CONE
    _caso("cone3_leste", "CONE", O, (6, 5), [_inimigo(10, 6, 5), _inimigo(11, 7, 3), _inimigo(12, 8, 7),
                                              _inimigo(13, 8, 8)], alcance=0, params={"comprimento": 3}),
    _caso("cone2_norte_puxa", "CONE", O, (5, 3), [_inimigo(10, 4, 3), _inimigo(11, 5, 3), _inimigo(12, 6, 4)],
          alcance=2, params={"comprimento": 2, "puxa": 1}),
    # AREA / DOMO
    _caso("area_r1", "AREA", O, (7, 5), [_inimigo(10, 7, 5), _inimigo(11, 8, 5), _inimigo(12, 8, 6),
                                          _aliado(2, 7, 4)], alcance=3, params={"raio": 1}),
    _caso("area_r1_canto", "AREA", (2, 2), (0, 0), [_inimigo(10, 0, 1)], alcance=4, params={"raio": 1}),
    _caso("domo_defesa", "DOMO", O, O, [_aliado(2, 5, 6), _aliado(3, 6, 6), _inimigo(10, 4, 5)],
          categoria="DEFESA", alcance=0, params={"raio": 1}),
    _caso("domo_ataque_so_aliados", "DOMO", O, O, [_inimigo(10, 4, 5), _aliado(2, 6, 5)], alcance=0,
          params={"raio": 1}),
    # PROPRIO
    _caso("proprio_defesa", "PROPRIO", O, O, [_aliado(2, 6, 5)], categoria="DEFESA", alcance=0),
    _caso("proprio_ataque_nao_acerta", "PROPRIO", O, O, [_inimigo(10, 6, 5)], alcance=0),
    # PONTO
    _caso("ponto_livre", "PONTO", O, (8, 5), [], alcance=4),
    _caso("ponto_ocupado", "PONTO", O, (8, 5), [_inimigo(10, 8, 5)], alcance=4),
    _caso("ponto_pedra", "PONTO", O, (8, 5), [], bloqueia=[(8, 5)], alcance=4),
    _caso("ponto_agua", "PONTO", O, (8, 5), [], intransitavel=[(8, 5)], alcance=4),
    # MURALHA
    _caso("muralha3_leste", "MURALHA", O, (7, 5), [], alcance=3, params={"comprimento": 3}),
    _caso("muralha4_norte", "MURALHA", O, (5, 3), [], alcance=3, params={"comprimento": 4}),
    _caso("muralha3_borda", "MURALHA", (5, 1), (5, 0), [], alcance=3, params={"comprimento": 3}),
    # CHUVA
    _caso("chuva3_semente", "CHUVA", O, (7, 5), [_inimigo(10, 7, 5), _inimigo(11, 6, 4), _inimigo(12, 8, 6)],
          alcance=3, params={"impactos": 3}, semente=12345),
    _caso("chuva3_outra_semente", "CHUVA", O, (7, 5), [_inimigo(10, 7, 5)], alcance=3, params={"impactos": 3},
          semente=987654321),
    _caso("chuva_semente_zero", "CHUVA", O, (7, 5), [], alcance=3, params={"impactos": 3}, semente=0),
    _caso("chuva_canto_menos_vagas", "CHUVA", (2, 2), (0, 0), [], alcance=4, params={"impactos": 5}, semente=42),
    _caso("chuva_semente_grande", "CHUVA", O, (6, 6), [], alcance=3, params={"impactos": 9}, semente=4294967295),
    # desconhecido
    _caso("padrao_desconhecido", "NADA", O, (6, 5), [_inimigo(10, 6, 5)]),
]


def gerar() -> list[dict]:
    casos = []
    for c in CASOS:
        golpe, mapa, unidades = padroes.de_json(c["entrada"])
        casos.append({**c, "saida": padroes.para_json(padroes.calcular(golpe, mapa, unidades))})
    return casos


def _gravar(casos: list[dict]) -> None:
    linhas = ",\n".join(" " + json.dumps(c, ensure_ascii=False, separators=(", ", ": ")) for c in casos)
    with open(VETORES, "w", encoding="utf-8", newline="\n") as f:
        f.write("[\n" + linhas + "\n]\n")


def _vetores() -> list[dict]:
    if not os.path.exists(VETORES):         # ainda não gerado: test_vetores_estao_em_dia_com_os_casos falha
        return []
    with open(VETORES, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------ vetores compartilhados
@pytest.mark.parametrize("vetor", _vetores(), ids=lambda v: v["nome"])
def test_vetor(vetor):
    golpe, mapa, unidades = padroes.de_json(vetor["entrada"])
    assert padroes.para_json(padroes.calcular(golpe, mapa, unidades)) == vetor["saida"]


def test_vetores_estao_em_dia_com_os_casos():
    assert [v["nome"] for v in _vetores()] == [c["nome"] for c in CASOS]
    assert [v["entrada"] for v in _vetores()] == [c["entrada"] for c in CASOS]


def test_vetores_cobrem_todos_os_padroes():
    usados = {v["entrada"]["padrao"] for v in _vetores()}
    assert set(padroes.PADROES) <= usados
    assert len(_vetores()) >= 40


# ------------------------------------------------------------------ regras conferidas à mão
MAPA = Mapa(10, 10)


def _u(tipo, id_, x, y, lado="INIMIGO", **kw) -> Unidade:
    return Unidade(tipo, id_, x, y, lado, **kw)


def _heroi(x=5, y=5) -> Unidade:
    return _u("JOGADOR", 1, x, y, "ALIADO")


def _ids(r) -> list[int]:
    return [a.id for a in r.atingidos]


def test_direcao_pelo_eixo_dominante_e_empate_no_x():
    assert padroes.direcao((5, 5), (8, 6)) == (1, 0)
    assert padroes.direcao((5, 5), (6, 2)) == (0, -1)
    assert padroes.direcao((5, 5), (4, 4)) == (-1, 0)
    assert padroes.direcao((5, 5), (5, 5)) is None


def test_bresenham_liga_as_pontas():
    assert padroes.bresenham((0, 0), (3, 0)) == [(0, 0), (1, 0), (2, 0), (3, 0)]
    linha = padroes.bresenham((1, 1), (4, 3))
    assert linha[0] == (1, 1) and linha[-1] == (4, 3) and len(linha) == 4


def test_varredura_pega_tres_na_frente():
    inimigos = [_u("INIMIGO", i, 6, y) for i, y in ((10, 4), (11, 5), (12, 6), (13, 7))]
    r = padroes.calcular(Golpe("VARREDURA", (5, 5), (6, 5), params={"largura": 3}), MAPA, [_heroi()] + inimigos)
    assert sorted(_ids(r)) == [10, 11, 12]


def test_projetil_para_na_pedra_e_no_primeiro():
    alvo = _u("INIMIGO", 10, 6, 5)
    parado = padroes.calcular(Golpe("PROJETIL", (2, 5), (6, 5), alcance=4),
                              Mapa(10, 10, bloqueia=frozenset({(4, 5)})), [_heroi(2, 5), alvo])
    assert parado.atingidos == () and parado.bloqueio == (4, 5)
    escudo_vivo = _u("INIMIGO", 11, 4, 5)
    r = padroes.calcular(Golpe("PROJETIL", (2, 5), (6, 5), alcance=4), MAPA, [_heroi(2, 5), escudo_vivo, alvo])
    assert _ids(r) == [11]


def test_besta_perfura_dois_e_para_no_alcance():
    unidades = [_heroi(1, 5), _u("INIMIGO", 10, 3, 5), _u("INIMIGO", 11, 5, 5), _u("INIMIGO", 12, 7, 5)]
    r = padroes.calcular(Golpe("PERFURANTE", (1, 5), (3, 5), alcance=5), MAPA, unidades)
    assert _ids(r) == [10, 11]


def test_ricochete_com_fatores_1_06_04():
    unidades = [_heroi(1, 5), _u("INIMIGO", 10, 5, 5), _u("INIMIGO", 11, 6, 6), _u("INIMIGO", 12, 8, 6)]
    r = padroes.calcular(Golpe("RICOCHETE", (1, 5), (5, 5), alcance=4, params={"saltos": 2, "distancia": 2}),
                         MAPA, unidades)
    assert [(a.id, a.fator) for a in r.atingidos] == [(10, 1.0), (11, 0.6), (12, 0.4)]
    assert [padroes.valor_com_fator(5, a.fator) for a in r.atingidos] == [5, 3, 2]


def test_martelo_empurra_e_parede_da_impacto():
    alvo = _u("INIMIGO", 12, 7, 5)
    r = padroes.calcular(Golpe("CRUZ", (5, 5), (6, 5), params={"empurra": 1}),
                         Mapa(10, 10, bloqueia=frozenset({(8, 5)})), [_heroi(), alvo])
    assert [(m.id, m.de, m.para, m.impacto) for m in r.movimentos] == [(12, (7, 5), (7, 5), padroes.IMPACTO)]
    livre = padroes.calcular(Golpe("CRUZ", (5, 5), (6, 5), params={"empurra": 1}), MAPA, [_heroi(), alvo])
    assert [(m.para, m.impacto) for m in livre.movimentos] == [((8, 5), 0)]


def test_empurrao_contra_unidade_da_impacto_nas_duas_pontas_nao():
    r = padroes.calcular(Golpe("CRUZ", (5, 5), (6, 5), params={"empurra": 1}), MAPA,
                         [_heroi(), _u("INIMIGO", 11, 6, 4), _u("JOGADOR", 2, 6, 3, "ALIADO")])
    assert [(m.id, m.para, m.impacto) for m in r.movimentos] == [(11, (6, 4), padroes.IMPACTO)]


def test_puxao_colado_no_heroi_nao_machuca():
    r = padroes.calcular(Golpe("UNICO", (5, 5), (8, 5), alcance=3, params={"puxa": 2}), MAPA,
                         [_heroi(), _u("INIMIGO", 10, 8, 5)])
    assert [(m.para, m.impacto) for m in r.movimentos] == [((6, 5), 0)]


def test_flanco_da_adaga():
    r = padroes.calcular(Golpe("UNICO", (5, 5), (6, 5), params={"flanco": 1.5}), MAPA,
                         [_heroi(), _u("INIMIGO", 10, 6, 5), _u("JOGADOR", 2, 7, 5, "ALIADO")])
    assert r.atingidos[0].fator == 1.5
    assert padroes.valor_com_fator(2, 1.5) == 3


def test_chuva_e_deterministica_e_sem_repetir():
    golpe = Golpe("CHUVA", (5, 5), (7, 5), alcance=3, params={"impactos": 3}, semente=777)
    a = padroes.calcular(golpe, MAPA, [_heroi()])
    assert a.tiles == padroes.calcular(golpe, MAPA, [_heroi()]).tiles
    assert len(set(a.tiles)) == 3
    assert all(abs(x - 7) <= 1 and abs(y - 5) <= 1 for x, y in a.tiles)


def test_domo_so_aliados_e_ponto_precisa_de_tile_livre():
    r = padroes.calcular(Golpe("DOMO", (5, 5), (5, 5), "DEFESA", 0, {"raio": 1}), MAPA,
                         [_heroi(), _u("JOGADOR", 2, 5, 6, "ALIADO"), _u("INIMIGO", 10, 4, 5)])
    assert sorted(_ids(r)) == [1, 2]
    assert padroes.calcular(Golpe("PONTO", (5, 5), (8, 5), alcance=4), MAPA,
                            [_heroi(), _u("INIMIGO", 10, 8, 5)]).bloqueio == (8, 5)


def test_semente_da_jogada_igual_a_do_cliente():
    # os mesmos números estão em padroes.teste.mjs: a prévia da CHUVA sorteia os mesmos tiles
    assert padroes.semente_jogada(123456, 7, 89, (3, 4)) == 3197350602
    assert padroes.semente_jogada(9000000, 300, 99999, (31, 31)) == 2082991502


def test_xorshift32_conhecido():
    # valor de referência do xorshift32 de Marsaglia (13, 17, 5) partindo de 1
    assert padroes.xorshift32(1) == 270369


if __name__ == "__main__" and sys.argv[1:] == ["gerar"]:
    _gravar(gerar())
    print(f"{len(CASOS)} vetores gravados em {VETORES}")
