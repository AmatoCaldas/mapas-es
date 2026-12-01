"""IA dos chefes (motor/chefes.py): telegrafia antes do golpe forte, janela vulnerável, troca de
fase, comportamentos de cada chefe e invocações dentro da arena."""
from __future__ import annotations

import json
import random
from dataclasses import replace

import pytest

from motor.chefes import (
    CD_FORTE, FICHAS, INTERVALO_INVOCACAO, MAX_INVOCADOS, Atacar, Emergir, Enterrar, EstadoChefe, Executar,
    Gelo, Invocar, JogadorAlvo, Mover, Poca, Pular, Situacao, Telegrafar, Telegrafia, TrocarFase, Vulneravel,
    corpo, cone, dano_forte, dist_corpo, estado_inicial, fase_por_vida, planejar, vida_chefe,
)
from motor.masmorra import gerar_andar

ARENA = gerar_andar(1, 3, 3, 0, 4)
TRANSITAVEIS = frozenset((x, y) for y in range(16) for x in range(16) if ARENA.transitavel((x, y)))
ABERTA = frozenset((x, y) for x in range(1, 15) for y in range(1, 15))     # arena sem pilares
CHEFES = (16, 17, 18, 19, 8)


def situacao(chefe, jogadores, rodada=1, semente=7, transitaveis=ABERTA, **kw):
    return Situacao(chefe, tuple(jogadores), transitaveis, rodada, semente, **kw)


def chefe(tipo, pos=(7, 4), vida_pct=100, **kw):
    vida_max = FICHAS[tipo].vida
    return EstadoChefe(1, tipo, pos, vida_max * vida_pct // 100, vida_max, **kw)


def tipos(plano):
    return [a.tipo for a in plano.acoes]


def de(plano, classe):
    return [a for a in plano.acoes if isinstance(a, classe)]


# ------------------------------------------------------------------------------ números
def test_fases_em_66_e_33_por_cento():
    assert [fase_por_vida(v, 100) for v in (100, 67, 66, 34, 33, 1)] == [1, 1, 2, 2, 3, 3]


def test_vida_escala_com_o_grupo():
    assert vida_chefe(16, 1) == 90
    assert vida_chefe(16, 1) < vida_chefe(16, 4) < vida_chefe(16, 8)
    ch = estado_inicial(5, 19, (7, 4), 4)
    assert ch.vida == ch.vida_max == vida_chefe(19, 4) and ch.fase == 1


def test_geometria_do_corpo_2x2_e_do_cone():
    assert corpo((3, 3)) == [(3, 3), (4, 3), (3, 4), (4, 4)]
    assert dist_corpo((3, 3), (4, 4)) == 0 and dist_corpo((3, 3), (6, 3)) == 2 and dist_corpo((3, 3), (2, 2)) == 2
    leste = cone((3, 3), (1, 0), 3)
    assert len(leste) == 2 + 4 + 6 and (5, 3) in leste and (7, 1) in leste and (7, 6) in leste


def test_tipo_que_nao_e_chefe_da_erro():
    with pytest.raises(ValueError):
        planejar(situacao(EstadoChefe(1, 1, (7, 4), 10, 10), [JogadorAlvo(1, (7, 7))]))


def test_chefe_morto_nao_age():
    plano = planejar(situacao(chefe(16, vida_pct=0), [JogadorAlvo(1, (7, 6))]))
    assert plano.acoes == ()


# ------------------------------------------------------------------------------ telegrafia e janela
@pytest.mark.parametrize("tipo", CHEFES)
def test_cada_chefe_telegrafa_antes_de_bater_forte(tipo):
    alvo = JogadorAlvo(1, (7, 7))          # logo abaixo do corpo (7..8, 4..5)
    p1 = planejar(situacao(chefe(tipo), [alvo]))
    tel = de(p1, Telegrafar)
    assert len(tel) == 1 and alvo.pos in tel[0].tiles
    assert not de(p1, Atacar) and not de(p1, Mover)            # parado, preparando
    assert p1.estado.telegrafia is not None and p1.estado.cd("forte") == CD_FORTE[1]
    assert tel[0].dano == dano_forte(FICHAS[tipo], 1) > FICHAS[tipo].dano

    p2 = planejar(situacao(p1.estado, [alvo], rodada=2))
    golpe = de(p2, Executar)
    assert len(golpe) == 1 and golpe[0].tiles == tel[0].tiles
    assert [(a.jogador_id, a.dano) for a in golpe[0].acertos] == [(1, tel[0].dano)]
    assert golpe[0].efeito == FICHAS[tipo].efeito
    assert p2.estado.telegrafia is None and p2.estado.vulneravel == 1 and de(p2, Vulneravel)


@pytest.mark.parametrize("tipo", CHEFES)
def test_quem_sai_da_area_marcada_nao_toma_dano(tipo):
    p1 = planejar(situacao(chefe(tipo), [JogadorAlvo(1, (7, 7))]))
    longe = next(p for p in sorted(ABERTA) if p not in p1.estado.telegrafia.tiles and dist_corpo((7, 4), p) > 2)
    p2 = planejar(situacao(p1.estado, [JogadorAlvo(1, longe)], rodada=2))
    assert de(p2, Executar)[0].acertos == ()


@pytest.mark.parametrize("tipo", CHEFES)
def test_janela_vulneravel_chefe_nao_age_na_vez_seguinte(tipo):
    alvo = JogadorAlvo(1, (7, 7))
    p1 = planejar(situacao(chefe(tipo), [alvo]))
    p2 = planejar(situacao(p1.estado, [alvo], rodada=2))
    p3 = planejar(situacao(p2.estado, [alvo], rodada=4))
    assert not ({"atacar", "mover", "telegrafar", "executar", "pular"} & set(tipos(p3)))
    assert p3.estado.vulneravel == 0
    p4 = planejar(situacao(p3.estado, [alvo], rodada=5))
    assert de(p4, Atacar) or de(p4, Telegrafar)            # voltou a lutar


def test_sem_ninguem_na_area_o_chefe_anda_e_bate():
    p = planejar(situacao(chefe(16), [JogadorAlvo(1, (12, 12))]))
    assert not de(p, Telegrafar)
    mov = de(p, Mover)[0]
    assert len(mov.caminho) <= FICHAS[16].passos
    assert all(t in ABERTA for pos in mov.caminho for t in corpo(pos))
    assert p.estado.pos == mov.caminho[-1]


def test_golpe_basico_quando_o_forte_esta_em_recarga():
    ch = chefe(16, cooldowns={"forte": 3})
    p = planejar(situacao(ch, [JogadorAlvo(1, (7, 6))]))
    assert [(a.jogador_id, a.dano) for a in de(p, Atacar)] == [(1, FICHAS[16].dano)]
    assert p.estado.cd("forte") == 2


# ------------------------------------------------------------------------------ fases
def test_troca_de_fase_acontece_uma_vez():
    ch = chefe(19, vida_pct=60, cooldowns={"forte": 9})
    p1 = planejar(situacao(ch, [JogadorAlvo(1, (12, 12))]))
    assert de(p1, TrocarFase)[0].fase == 2 and p1.estado.fase == 2
    p2 = planejar(situacao(p1.estado, [JogadorAlvo(1, (12, 12))], rodada=2))
    assert not de(p2, TrocarFase)


def test_queda_brusca_pula_direto_para_a_fase_3():
    p = planejar(situacao(chefe(17, vida_pct=20), [JogadorAlvo(1, (12, 12))]))
    assert [a.fase for a in de(p, TrocarFase)] == [3] and p.estado.fase == 3


def test_ataque_forte_fica_mais_forte_e_mais_frequente_nas_fases():
    f = FICHAS[18]
    assert dano_forte(f, 1) < dano_forte(f, 2) < dano_forte(f, 3)
    assert CD_FORTE[1] > CD_FORTE[2] > CD_FORTE[3]


# ------------------------------------------------------------------------------ Rei Goblin
def test_rei_goblin_invoca_dois_goblins_a_cada_3_rodadas():
    ch = chefe(16, cooldowns={"forte": 9})
    jog = [JogadorAlvo(1, (12, 12))]
    for rodada in range(1, 10):
        inv = de(planejar(situacao(ch, jog, rodada=rodada)), Invocar)
        if rodada % INTERVALO_INVOCACAO == 0:
            assert [(i.tipo_inimigo, len(i.posicoes)) for i in inv] == [(1, 2)]
        else:
            assert inv == []


def test_rei_goblin_na_fase_3_chama_um_xama():
    ch = chefe(16, vida_pct=25, fase=3, marcos=frozenset({"pulo"}), cooldowns={"forte": 9})
    inv = de(planejar(situacao(ch, [JogadorAlvo(1, (12, 12))], rodada=3)), Invocar)
    assert sorted(i.tipo_inimigo for i in inv) == [1, 9]


def test_invocacao_respeita_o_limite_de_lacaios():
    ch = chefe(16, cooldowns={"forte": 9})
    jog = [JogadorAlvo(1, (12, 12))]
    assert de(planejar(situacao(ch, jog, rodada=3, invocados_vivos=MAX_INVOCADOS)), Invocar) == []
    inv = de(planejar(situacao(ch, jog, rodada=3, invocados_vivos=MAX_INVOCADOS - 1)), Invocar)
    assert sum(len(i.posicoes) for i in inv) == 1


def test_rei_goblin_pula_uma_vez_ao_chegar_em_50_por_cento():
    jog = [JogadorAlvo(1, (7, 7)), JogadorAlvo(2, (9, 6))]
    ch = chefe(16, vida_pct=50, fase=2, cooldowns={"forte": 9})
    p = planejar(situacao(ch, jog, rodada=1, transitaveis=TRANSITAVEIS))
    pulo = de(p, Pular)
    assert len(pulo) == 1 and pulo[0].motivo == "pulo" and pulo[0].para == p.estado.pos
    assert all(t in TRANSITAVEIS for t in corpo(p.estado.pos))
    assert min(dist_corpo(p.estado.pos, j.pos) for j in jog) >= 2
    p2 = planejar(situacao(p.estado, jog, rodada=2, transitaveis=TRANSITAVEIS))
    assert not de(p2, Pular)


def test_lacaio_invocado_bloqueia_o_passo_do_chefe_na_mesma_vez():
    ch = chefe(16, pos=(1, 13), cooldowns={"forte": 9})
    p = planejar(situacao(ch, [JogadorAlvo(1, (4, 12))], rodada=3))
    lacaios = {pos for i in de(p, Invocar) for pos in i.posicoes}
    assert lacaios and not lacaios & set(corpo(p.estado.pos))


# ------------------------------------------------------------------------------ Matriarca do Lodo
def test_matriarca_se_divide_ao_entrar_em_fase_nova():
    jog = [JogadorAlvo(1, (12, 12))]
    p2 = planejar(situacao(chefe(17, vida_pct=60), jog))
    assert [(i.tipo_inimigo, len(i.posicoes)) for i in de(p2, Invocar)] == [(4, 2)]
    p3 = planejar(situacao(replace(p2.estado, vida=20), jog, rodada=2))
    assert [(i.tipo_inimigo, len(i.posicoes)) for i in de(p3, Invocar)] == [(4, 3)]


def test_matriarca_cospe_acido_que_vira_poca():
    alvo = JogadorAlvo(1, (7, 9))
    p1 = planejar(situacao(chefe(17), [alvo]))
    tel = de(p1, Telegrafar)[0]
    assert tel.ataque == "cuspe_acido" and len(tel.tiles) == 9 and alvo.pos in tel.tiles
    p2 = planejar(situacao(p1.estado, [alvo], rodada=2))
    poca = de(p2, Poca)[0]
    assert set(poca.tiles) == set(tel.tiles) and poca.efeito == "VENENO"


def test_matriarca_na_fase_3_cospe_em_dois_alvos():
    jog = [JogadorAlvo(1, (7, 9)), JogadorAlvo(2, (12, 4))]
    tel = de(planejar(situacao(chefe(17, vida_pct=30, fase=3), jog)), Telegrafar)[0]
    assert all(j.pos in tel.tiles for j in jog) and len(tel.tiles) == 18


def test_matriarca_deixa_trilha_de_veneno_ao_andar():
    p = planejar(situacao(chefe(17, cooldowns={"forte": 9}), [JogadorAlvo(1, (7, 13))]))
    mov, poca = de(p, Mover), de(p, Poca)
    assert mov and poca
    assert not set(poca[0].tiles) & set(corpo(p.estado.pos))
    assert set(poca[0].tiles) <= set(corpo((7, 4))) | {t for pos in mov[0].caminho for t in corpo(pos)}


# ------------------------------------------------------------------------------ Escorpião-Imperador
def test_escorpiao_investida_em_linha_e_termina_no_fim_dela():
    alvo = JogadorAlvo(1, (8, 9))
    p1 = planejar(situacao(chefe(18), [alvo]))
    tel = de(p1, Telegrafar)[0]
    assert tel.ataque == "investida" and tel.destino is not None
    assert {x for x, _ in tel.tiles} == {7, 8} and all(y > 5 for _, y in tel.tiles)   # faixa reta p/ baixo
    p2 = planejar(situacao(p1.estado, [alvo], rodada=2))
    golpe = de(p2, Executar)[0]
    assert [a.jogador_id for a in golpe.acertos] == [1]
    assert p2.estado.pos == golpe.destino and alvo.pos not in corpo(p2.estado.pos)


def test_escorpiao_se_enterra_na_fase_2_e_emerge_com_area():
    jog = [JogadorAlvo(1, (7, 7)), JogadorAlvo(2, (12, 12))]
    p1 = planejar(situacao(chefe(18, vida_pct=60), jog))
    assert tipos(p1)[:3] == ["fase", "enterrar", "telegrafar"]
    assert p1.estado.enterrado and p1.estado.invulneravel
    tel = p1.estado.telegrafia
    assert tel.ataque == "emergir" and (12, 12) in tel.tiles      # surge embaixo de quem está longe
    p2 = planejar(situacao(p1.estado, jog, rodada=2))
    em = de(p2, Emergir)[0]
    assert [a.jogador_id for a in em.acertos] == [2]
    assert not p2.estado.enterrado and p2.estado.pos == em.pos and p2.estado.vulneravel == 1
    assert not {(7, 7), (12, 12)} & set(corpo(em.pos))


def test_escorpiao_emerge_ao_lado_se_alguem_pisou_no_ponto():
    jog = [JogadorAlvo(1, (12, 12))]
    p1 = planejar(situacao(chefe(18, vida_pct=60), jog))
    ponto = p1.estado.telegrafia.destino
    invasor = JogadorAlvo(2, ponto)
    p2 = planejar(situacao(p1.estado, jog + [invasor], rodada=2))
    em = de(p2, Emergir)[0]
    assert ponto not in corpo(em.pos) and all(t in ABERTA for t in corpo(em.pos))


# ------------------------------------------------------------------------------ Yeti Ancião
def test_yeti_pisao_congela_e_deixa_gelo():
    alvo = JogadorAlvo(1, (8, 7))
    p1 = planejar(situacao(chefe(19), [alvo]))
    tel = de(p1, Telegrafar)[0]
    assert tel.ataque == "pisao" and tel.efeito == "CONGELADO"
    p2 = planejar(situacao(p1.estado, [alvo], rodada=2))
    gelo = de(p2, Gelo)
    assert gelo and set(gelo[0].tiles) == set(tel.tiles) and gelo[0].efeito == "LENTO"


def test_yeti_nevasca_na_troca_de_fase_e_rastro_de_gelo():
    jog = [JogadorAlvo(1, (7, 13))]
    p = planejar(situacao(chefe(19, vida_pct=60, cooldowns={"forte": 9}), jog))
    gelos = de(p, Gelo)
    assert len(gelos) == 2                         # nevasca + rastro (fase 2 deixa gelo ao andar)
    assert all(t in ABERTA for g in gelos for t in g.tiles)


# ------------------------------------------------------------------------------ Dragão
def test_dragao_sopro_grande_e_voo_entre_fases():
    jog = [JogadorAlvo(1, (7, 9)), JogadorAlvo(2, (9, 10))]
    p1 = planejar(situacao(chefe(8), jog))
    tel = de(p1, Telegrafar)[0]
    assert tel.ataque == "sopro" and len(tel.tiles) >= 25 and all(j.pos in tel.tiles for j in jog)
    voo = planejar(situacao(chefe(8, vida_pct=60, fase=2), jog))
    assert [p.motivo for p in de(voo, Pular)] == ["voo"] and "voo2" in voo.estado.marcos
    assert not de(planejar(situacao(voo.estado, jog, rodada=2)), Pular)


# ------------------------------------------------------------------------------ propriedades (simulação)
def _simular(tipo, semente, rodadas=40):
    """Luta simulada: jogadores andam ao acaso (às vezes fugindo da área marcada), o chefe apanha.
    Confere as regras a cada vez do chefe."""
    rnd = random.Random(semente)
    livres = sorted(TRANSITAVEIS - set(corpo((7, 4))))
    jog = [JogadorAlvo(i, p) for i, p in enumerate(rnd.sample([p for p in livres if p[1] >= 9], 4), 1)]
    ch = estado_inicial(1, tipo, (7, 4), len(jog))
    lacaios: set = set()
    anterior = None
    for rodada in range(1, rodadas + 1):
        plano = planejar(Situacao(ch, tuple(jog), TRANSITAVEIS, rodada, semente, frozenset(lacaios), len(lacaios)))
        _conferir(plano, anterior, ch, jog, lacaios)
        for inv in de(plano, Invocar):
            lacaios |= set(inv.posicoes)
        ch, anterior = plano.estado, plano
        if ch.vida <= 0:
            break
        jog = _jogadores_andam(rnd, jog, ch, lacaios)
        if not ch.invulneravel:
            dano = rnd.randint(0, 12) * (2 if ch.vulneravel else 1)
            ch = replace(ch, vida=max(0, ch.vida - dano))
    return ch


def _conferir(plano, anterior, ch, jog, lacaios):
    novo = plano.estado
    corpo_novo = set(corpo(novo.pos))
    assert corpo_novo <= TRANSITAVEIS
    assert novo.fase == max(ch.fase, fase_por_vida(ch.vida, ch.vida_max))
    golpes = de(plano, Executar) + de(plano, Emergir)
    if golpes:   # todo golpe forte foi telegrafado na vez anterior, com os mesmos tiles e dano
        tel = de(anterior, Telegrafar)
        assert tel and tel[0].tiles == golpes[0].tiles and tel[0].dano == golpes[0].dano
        posicoes = {j.id: j.pos for j in jog}
        assert all(posicoes[a.jogador_id] in golpes[0].tiles for a in golpes[0].acertos)
        assert novo.vulneravel == 1
    if de(plano, Telegrafar):
        assert not de(plano, Atacar) and not de(plano, Mover)
    if ch.vulneravel and not ch.telegrafia:
        assert not de(plano, Atacar) and not de(plano, Mover) and not de(plano, Telegrafar)
    if de(plano, Mover) or de(plano, Pular) or golpes:
        assert not corpo_novo & {j.pos for j in jog} and not corpo_novo & lacaios
    for a in de(plano, Atacar):
        alvo = next(j for j in jog if j.id == a.jogador_id)
        assert dist_corpo(novo.pos, alvo.pos) <= FICHAS[ch.tipo].alcance
    for inv in de(plano, Invocar):   # invocações dentro da arena, em tile livre
        for p in inv.posicoes:
            assert p in TRANSITAVEIS and p not in lacaios and p not in {j.pos for j in jog}
            assert p not in set(corpo(ch.pos)) and p not in corpo_novo
    todas = [p for inv in de(plano, Invocar) for p in inv.posicoes]
    assert len(todas) == len(set(todas)) and len(lacaios) + len(todas) <= MAX_INVOCADOS
    for area in de(plano, Poca) + de(plano, Gelo):
        assert set(area.tiles) <= TRANSITAVEIS


def _jogadores_andam(rnd, jog, ch, lacaios):
    perigo = set(ch.telegrafia.tiles) if ch.telegrafia else set()
    ocupado = set(corpo(ch.pos)) | lacaios
    novos = []
    for j in jog:
        tomados = ocupado | {o.pos for o in novos} | {o.pos for o in jog if o.id > j.id}
        opcoes = [(j.pos[0] + dx, j.pos[1] + dy) for dx in range(-2, 3) for dy in range(-2, 3)
                  if abs(dx) + abs(dy) <= 2]
        opcoes = [p for p in opcoes if p in TRANSITAVEIS and p not in tomados] or [j.pos]
        if perigo and rnd.random() < 0.6:
            opcoes = [p for p in opcoes if p not in perigo] or opcoes
        novos.append(replace(j, pos=rnd.choice(sorted(opcoes))))
    return novos


@pytest.mark.parametrize("tipo", CHEFES)
def test_simulacao_respeita_as_regras(tipo):
    for semente in range(12):
        _simular(tipo, semente)


@pytest.mark.parametrize("tipo", CHEFES)
def test_simulacao_passa_pelas_tres_fases(tipo):
    finais = [_simular(tipo, s, rodadas=80) for s in range(5)]
    assert any(ch.fase == 3 for ch in finais)


# ------------------------------------------------------------------------------ determinismo e JSON
@pytest.mark.parametrize("tipo", CHEFES)
def test_mesma_situacao_mesmo_plano(tipo):
    jog = [JogadorAlvo(1, (3, 12)), JogadorAlvo(2, (11, 10)), JogadorAlvo(3, (6, 8))]
    for vida in (100, 60, 30):
        s = situacao(chefe(tipo, vida_pct=vida), jog, rodada=3, semente=99, transitaveis=TRANSITAVEIS)
        assert planejar(s) == planejar(s)


def test_simulacao_e_reproduzivel():
    assert _simular(18, 3) == _simular(18, 3)


def test_acoes_e_estado_viram_json_e_voltam():
    jog = [JogadorAlvo(1, (7, 7)), JogadorAlvo(2, (12, 12))]
    p1 = planejar(situacao(chefe(18, vida_pct=60), jog))
    dicts = json.loads(json.dumps(p1.para_dicts()))
    assert [d["tipo"] for d in dicts] == ["fase", "enterrar", "telegrafar"]
    assert all(d["inimigo_id"] == 1 for d in dicts)
    tel = dicts[2]
    assert isinstance(tel["tiles"][0], list) and {"tiles", "dano", "efeito"} <= set(tel)
    estado = json.loads(json.dumps(p1.estado.para_dict()))
    volta = EstadoChefe.de_dict(estado)
    assert volta == p1.estado
    assert Telegrafia.de_dict(p1.estado.telegrafia.para_dict()) == p1.estado.telegrafia
    p2 = planejar(situacao(volta, jog, rodada=2))
    assert de(p2, Emergir) and isinstance(de(p2, Enterrar), list)
