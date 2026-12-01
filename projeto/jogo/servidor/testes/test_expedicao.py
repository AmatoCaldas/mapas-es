"""Pacote M: a expedição na Masmorra de ponta a ponta, contra o banco de desenvolvimento (PGDATABASE).

Criar (andar gravado e conexo), vagas por modo (8/4), entrar, descer, extrair (loot garantido só de
quem extraiu), morrer (perde o loot), fim da partida, chefe (telegrafa → bate, invoca, poça/gelo,
2×2, enterrado e vulnerável) e uma expedição inteira jogada por bots.
"""
from __future__ import annotations

import json
import uuid
from collections import deque

import bcrypt
import pytest

from motor import chefes, contas, expedicao, grade, masmorra, mochila, partidas, sessao
from motor.banco import RegraErro, consultar, transacao

_HASH = bcrypt.hashpw(b"sem-login", bcrypt.gensalt(4)).decode("ascii")   # conta só para o motor (barata)
CLASSES = (1, 3, 4, 2, 1, 3, 4, 2)         # Guerreiro, Clérigo, Batedor, Guardião (2 vagas cada na masmorra)


def _novo_jogador() -> int:
    """Conta de teste já veterana: as regiões exigem nível (RN31, 15_progressao.sql)."""
    sufixo = uuid.uuid4().hex[:8]
    jogador = contas._inserir_conta(f"teste_m{sufixo}", f"teste_m{sufixo}@teste.dev", _HASH)
    with transacao() as cur:
        cur.execute("""INSERT INTO progresso (jogador_id, xp) VALUES (%s, 1000000)
                       ON CONFLICT (jogador_id) DO UPDATE SET xp = EXCLUDED.xp""", (jogador,))
    return jogador


def _apagar() -> None:
    with transacao() as cur:
        cur.execute("""DELETE FROM partida WHERE criada_por IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_m%')""")
        cur.execute("""DELETE FROM usuario WHERE id IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\\_m%')""")


@pytest.fixture(autouse=True)
def _limpar():
    yield
    _apagar()


def _expedicao(regiao: int = 1, n: int = 1, semente: int = 2026) -> tuple[int, list[int]]:
    jogadores = [_novo_jogador() for _ in range(n)]
    pid = expedicao.criar(jogadores[0], regiao, CLASSES[0], semente=semente)
    for j, classe in zip(jogadores[1:], CLASSES[1:]):
        partidas.entrar(j, pid, classe)
    for j in jogadores:                    # todos na sala (quem entra pela REST começa desconectado)
        sessao.marcar_conectado(pid, j)
    return pid, jogadores


def _p(pid: int) -> dict:
    return consultar("SELECT * FROM partida WHERE id = %s", (pid,))[0]


def _eu(pid: int, jogador: int) -> dict:
    return consultar("SELECT * FROM participacao WHERE partida_id = %s AND jogador_id = %s", (pid, jogador))[0]


def _mapa(pid: int) -> list[list[int]]:
    return partidas.mapa(_p(pid)["regiao_id"], pid)


def _chao_livre(pid: int) -> set[tuple[int, int]]:
    """Tiles transitáveis sem ninguém (jogador, inimigo, baú)."""
    with transacao() as cur:
        livres = expedicao.transitaveis(cur, _p(pid))
        ocupados = expedicao._ocupados(cur, pid)
    return livres - ocupados


def _por(pid: int, jogador: int, pos: tuple[int, int]) -> None:
    with transacao() as cur:
        cur.execute("UPDATE participacao SET x = %s, y = %s WHERE partida_id = %s AND jogador_id = %s",
                    (pos[0], pos[1], pid, jogador))


def _fase(pid: int) -> dict:
    with transacao() as cur:
        cur.execute("UPDATE participacao SET pronto = true WHERE partida_id = %s", (pid,))
    r = partidas.fase_inimigos(pid)
    assert r is not None
    return r


def _sem_inimigos_comuns(pid: int) -> None:
    """Os inimigos comuns viram corpos (para cenas de teste sem interferência)."""
    with transacao() as cur:
        cur.execute("""UPDATE inimigo SET vida_atual = 0, drop_feito = true
                       WHERE partida_id = %s AND estado_chefe IS NULL""", (pid,))


def _reunir_na_escada(pid: int, jogadores: list[int]) -> tuple[int, int]:
    """Põe o 1º na escada e os outros de pé em volta (a até RAIO_DESCER)."""
    escada = tuple(partidas.estado(pid)["escada"])
    _por(pid, jogadores[0], escada)
    perto = sorted((q for q in _chao_livre(pid) if 0 < grade.distancia(q, escada) <= expedicao.RAIO_DESCER),
                   key=lambda q: (grade.distancia(q, escada), q))
    for j, q in zip(jogadores[1:], perto):
        _por(pid, j, q)
    return escada


def _descer_ate(pid: int, numero: int) -> None:
    while _p(pid)["andar"] < numero:
        vivos = [r["jogador_id"] for r in consultar(
            """SELECT jogador_id FROM participacao WHERE partida_id = %s AND resultado = 'EM_JOGO' AND vida > 0
               ORDER BY entrou_em""", (pid,))]
        _reunir_na_escada(pid, vivos)
        expedicao.descer(pid, vivos[0])


def _bfs(mapa: list[list[int]], origem: tuple[int, int]) -> set[tuple[int, int]]:
    livre = {(x, y) for y, linha in enumerate(mapa) for x, t in enumerate(linha) if t in masmorra.TRANSITAVEIS}
    vistos, fila = {origem}, deque([origem])
    while fila:
        atual = fila.popleft()
        for v in grade.vizinhos(atual, len(mapa)):
            if v in livre and v not in vistos:
                vistos.add(v)
                fila.append(v)
    return vistos


def _dar_loot(pid: int, jogador: int, carta: int = 45, qtd: int = 1) -> int:
    """Um item EM RISCO (partida_id) na mochila do jogador; devolve o id."""
    with transacao() as cur:
        tocados, resto = mochila.guardar(cur, jogador, carta, qtd, pid)
    assert resto == 0
    return tocados[0]


# ================================================================== criar e vagas
def test_criar_expedicao_grava_o_andar_conexo_e_povoado():
    pid, (eu,) = _expedicao(regiao=2)
    p = _p(pid)
    assert p["modo"] == "MASMORRA" and p["andar"] == 1 and p["andares"] == masmorra.total_andares(2)
    andar = consultar("SELECT * FROM andar WHERE partida_id = %s", (pid,))
    assert len(andar) == 1 and andar[0]["semente"] == 2026 and andar[0]["largura"] == 16
    tiles = consultar("SELECT count(*) AS n FROM andar_tile WHERE partida_id = %s AND numero = 1", (pid,))[0]["n"]
    assert tiles == 16 * 16
    gerado = masmorra.gerar_andar(2, 1, p["andares"], 2026, 1)
    mapa = _mapa(pid)
    assert mapa == [list(linha) for linha in gerado.terreno]           # o banco guarda o que o gerador fez
    j = _eu(pid, eu)
    assert (j["x"], j["y"]) == gerado.inicio[0] and j["resultado"] == "EM_JOGO"
    # conexidade do andar gravado: tudo que é chão é alcançável da posição do jogador
    chao_ = {(x, y) for y, l in enumerate(mapa) for x, t in enumerate(l) if t in masmorra.TRANSITAVEIS}
    assert _bfs(mapa, (j["x"], j["y"])) == chao_
    estado = partidas.estado(pid)
    assert estado["modo"] == "MASMORRA" and estado["tamanho"] == 16 and estado["escada"]
    assert len(estado["inimigos"]) == len(gerado.inimigos) and len(estado["baus"]) == len(gerado.baus)
    assert all((i["x"], i["y"]) in chao_ for i in estado["inimigos"])
    assert len(estado["chao"]) >= expedicao.LOOT_BASE                  # loot solto no andar
    assert all(i["vida_maxima"] >= 1 for i in estado["inimigos"])


def test_masmorra_tem_8_vagas_com_2_por_classe_e_o_classico_4():
    pid, jogadores = _expedicao(n=8)
    assert len(partidas.estado(pid)["jogadores"]) == 8
    with pytest.raises(RegraErro, match="RN10: a partida .* já tem 8 jogadores"):
        partidas.entrar(_novo_jogador(), pid, 1)
    # 3ª pessoa da mesma classe: a RN17 da masmorra só tem 2 vagas
    pid2, _ = _expedicao(n=2)
    partidas.entrar(_novo_jogador(), pid2, 1)                       # 2º Guerreiro: ok
    with pytest.raises(RegraErro, match="^RN17") as erro:
        partidas.entrar(_novo_jogador(), pid2, 1)
    assert erro.value.restricao == "uq_participacao_classe_rn17"     # o nome não vai para o jogador
    # o clássico continua com 4 e 1 por classe
    dono = _novo_jogador()
    classico = partidas.criar(dono, 1, 1)
    for classe in (2, 3, 4):
        partidas.entrar(_novo_jogador(), classico, classe)
    with pytest.raises(RegraErro, match="RN10: a partida .* já tem 4 jogadores"):
        partidas.entrar(_novo_jogador(), classico, 1)
    abertas = {a["id"]: a for a in partidas.abertas()}
    assert pid not in abertas and classico not in abertas          # cheias saem do lobby
    assert abertas[pid2]["modo"] == "MASMORRA" and abertas[pid2]["vagas"] == 8
    assert abertas[pid2]["classes_ocupadas"] == [1]                 # Guerreiro sem vaga; Clérigo ainda tem


def test_quem_entra_fica_perto_do_grupo_e_o_andar_ganha_reforcos():
    pid, (dono,) = _expedicao()
    antes = len(partidas.estado(pid)["inimigos"])
    novos = [_novo_jogador() for _ in range(3)]
    for j, classe in zip(novos, (3, 4, 2)):
        partidas.entrar(j, pid, classe)
    estado = partidas.estado(pid)
    base = _eu(pid, dono)
    assert all(grade.distancia((j["x"], j["y"]), (base["x"], base["y"])) <= 4 for j in estado["jogadores"])
    esperado = masmorra.quantidade_inimigos(1, 1, 4) - masmorra.quantidade_inimigos(1, 1, 1)
    assert len(estado["inimigos"]) >= antes + esperado - 1           # (pode faltar vaga longe de todos)
    assert consultar("SELECT grupo FROM andar WHERE partida_id = %s", (pid,))[0]["grupo"] == 4


# ================================================================== descer
def test_descer_exige_o_grupo_na_escada_e_gera_o_proximo_andar():
    pid, (a, b) = _expedicao(n=2)
    escada = tuple(partidas.estado(pid)["escada"])
    with pytest.raises(RegraErro, match="RN26: fique em cima da escada"):
        expedicao.descer(pid, a)
    _por(pid, a, escada)
    longe = max(_chao_livre(pid), key=lambda q: grade.distancia(q, escada))
    _por(pid, b, longe)
    with pytest.raises(RegraErro, match="RN26: o grupo desce junto"):
        expedicao.descer(pid, a)
    semente1 = consultar("SELECT semente FROM andar WHERE partida_id = %s", (pid,))[0]["semente"]
    velhos = {r["id"] for r in consultar("SELECT id FROM inimigo WHERE partida_id = %s", (pid,))}
    _reunir_na_escada(pid, [a, b])
    r = expedicao.descer(pid, a)
    assert r["andar"] == 2 and r["andares"] == 3 and r["modo"] == "MASMORRA" and len(r["mapa"]) == 16
    assert _p(pid)["andar"] == 2
    novo = consultar("SELECT * FROM andar WHERE partida_id = %s AND numero = 2", (pid,))[0]
    assert novo["semente"] == expedicao.semente_do_andar(semente1, 2) and novo["jogadores"] == 2
    gerado = masmorra.gerar_andar(1, 2, 3, novo["semente"], 2)
    assert r["mapa"] == [list(linha) for linha in gerado.terreno] == _mapa(pid)
    posicoes = {(j["x"], j["y"]) for j in partidas.estado(pid)["jogadores"]}
    assert posicoes == set(gerado.inicio[:2])
    assert not velhos & {r["id"] for r in consultar("SELECT id FROM inimigo WHERE partida_id = %s", (pid,))}
    assert partidas.estado(pid)["extracoes"]                        # andar par tem extração
    with pytest.raises(RegraErro, match="RN11: a expedição .* já desceu"):
        partidas.entrar(_novo_jogador(), pid, 3)


def test_caido_longe_da_escada_fica_para_tras():
    pid, (a, b) = _expedicao(n=2)
    escada = _reunir_na_escada(pid, [a])
    longe = max(_chao_livre(pid), key=lambda q: grade.distancia(q, escada))
    _por(pid, b, longe)
    with transacao() as cur:
        cur.execute("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    r = expedicao.descer(pid, a)
    assert r["deixados"] == [b] and _eu(pid, b)["resultado"] == "MORREU"
    assert _eu(pid, a)["resultado"] == "EM_JOGO" and _p(pid)["situacao"] == "EM_ANDAMENTO"


# ================================================================== extrair, morrer e fim
def test_extrair_garante_so_o_loot_de_quem_extraiu():
    pid, (a, b) = _expedicao(n=2)
    _descer_ate(pid, 2)
    rubi_a, rubi_b = _dar_loot(pid, a), _dar_loot(pid, b)
    with pytest.raises(RegraErro, match="RN25: fique num tile de extração"):
        expedicao.extrair(pid, a)
    portal = tuple(partidas.estado(pid)["extracoes"][0])
    _por(pid, a, portal)
    r = expedicao.extrair(pid, a)
    assert r == {"jogador": a, "itens_garantidos": 1, "situacao": "EM_ANDAMENTO"}
    sai = _eu(pid, a)
    assert sai["resultado"] == "EXTRAIU" and sai["y"] == 31 and sai["pronto"] and sai["acoes"] == 0
    itens = {r["id"]: r for r in consultar("SELECT id, partida_id, jogador_id FROM item WHERE id IN (%s, %s)",
                                            (rubi_a, rubi_b))}
    assert itens[rubi_a]["partida_id"] is None and itens[rubi_a]["jogador_id"] == a      # garantido
    assert itens[rubi_b]["partida_id"] == pid                                            # o do outro segue em risco
    with pytest.raises(RegraErro, match="RN25: quem já saiu"):
        expedicao.extrair(pid, a)
    assert a not in {j["jogador_id"] for j in consultar(           # inimigo não mira quem saiu
        "SELECT jogador_id FROM participacao WHERE partida_id = %s AND resultado = 'EM_JOGO'", (pid,))}
    # o último a extrair encerra a partida em VITORIA
    _por(pid, b, tuple(partidas.estado(pid)["extracoes"][1]))
    assert expedicao.extrair(pid, b)["situacao"] == "VITORIA"
    assert consultar("SELECT partida_id FROM item WHERE id = %s", (rubi_b,))[0]["partida_id"] is None


def test_caido_tem_uma_rodada_para_ser_levantado_e_depois_morre_perdendo_o_loot():
    pid, (a, b) = _expedicao(n=2)
    _sem_inimigos_comuns(pid)
    rubi = _dar_loot(pid, b)
    garantido = consultar("""SELECT id FROM item WHERE jogador_id = %s AND local = 'MOCHILA'
                             AND partida_id IS NULL LIMIT 1""", (b,))[0]["id"]
    with transacao() as cur:
        cur.execute("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    _fase(pid)
    caiu = _eu(pid, b)
    assert caiu["resultado"] == "EM_JOGO" and caiu["caiu_rodada"] == 1      # caído: dá para levantar
    assert next(j for j in partidas.estado(pid)["jogadores"] if j["id"] == b)["caido"]
    r = _fase(pid)
    morto = _eu(pid, b)
    assert morto["resultado"] == "MORREU" and {"tipo": "morreu", "inimigo_id": None, "caminho": [], "jogador": b} \
        in r["acoes"]
    saco = consultar("SELECT local, jogador_id, x, y FROM item WHERE id = %s", (rubi,))[0]
    assert saco["local"] == "CHAO" and saco["jogador_id"] is None and (saco["x"], saco["y"]) == (caiu["x"], caiu["y"])
    assert consultar("SELECT jogador_id FROM item WHERE id = %s", (garantido,))[0]["jogador_id"] == b   # o que levou fica
    assert r["situacao"] == "EM_ANDAMENTO"                           # a ainda está de pé


def test_caido_curado_a_tempo_levanta():
    pid, (a, b) = _expedicao(n=2)
    _sem_inimigos_comuns(pid)
    with transacao() as cur:
        cur.execute("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    _fase(pid)
    with transacao() as cur:     # um aliado cura (como a jogada de suporte faz)
        cur.execute("UPDATE participacao SET vida = 20 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    _fase(pid)
    levantado = _eu(pid, b)
    assert levantado["resultado"] == "EM_JOGO" and levantado["caiu_rodada"] is None and levantado["vida"] == 20


def test_todos_caidos_morrem_e_a_partida_termina_em_derrota():
    pid, (a,) = _expedicao()
    _dar_loot(pid, a)
    with transacao() as cur:
        cur.execute("UPDATE participacao SET vida = 0 WHERE partida_id = %s", (pid,))
    r = _fase(pid)
    assert r["situacao"] == "DERROTA" and _p(pid)["situacao"] == "DERROTA"
    assert _eu(pid, a)["resultado"] == "MORREU"
    assert not consultar("SELECT 1 FROM item WHERE partida_id = %s", (pid,))   # o loot em risco se perdeu


def test_um_extraiu_e_o_outro_morreu_e_vitoria():
    pid, (a, b) = _expedicao(n=2)
    _descer_ate(pid, 2)
    _sem_inimigos_comuns(pid)
    _por(pid, a, tuple(partidas.estado(pid)["extracoes"][0]))
    expedicao.extrair(pid, a)
    with transacao() as cur:
        cur.execute("UPDATE participacao SET vida = 0 WHERE partida_id = %s AND jogador_id = %s", (pid, b))
    r = _fase(pid)                                                   # ninguém de pé: morre na hora
    assert r["situacao"] == "VITORIA" and _eu(pid, b)["resultado"] == "MORREU"


def test_slime_se_divide_so_em_chao_do_andar():
    pid, (a,) = _expedicao(regiao=2)
    mapa = _mapa(pid)
    chao_ = {(x, y) for y, l in enumerate(mapa) for x, t in enumerate(l) if t in masmorra.TRANSITAVEIS}
    livres = _chao_livre(pid)
    canto = max(sorted(livres), key=lambda q: sum(v not in chao_ for v in grade.vizinhos(q, 16)))  # mais parede em volta
    with transacao() as cur:
        slime = expedicao._inserir_inimigo(cur, pid, 4, canto[0], canto[1], 1.0)["id"]
        cur.execute("UPDATE inimigo SET vida_atual = 0 WHERE id = %s", (slime,))
    filhos = consultar("SELECT x, y FROM inimigo WHERE pai_id = %s", (slime,))
    assert filhos and all((f["x"], f["y"]) in chao_ for f in filhos)
    with pytest.raises(RegraErro, match="RN24"):                    # inimigo comum fora do chão: barrado
        with transacao() as cur:
            parede = next((x, y) for y, l in enumerate(mapa) for x, t in enumerate(l) if t == masmorra.PAREDE)
            expedicao._inserir_inimigo(cur, pid, 4, parede[0], parede[1], 1.0)


# ================================================================== chefe
def _arena(regiao: int = 1, n: int = 1) -> tuple[int, list[int], dict]:
    pid, jogadores = _expedicao(regiao=regiao, n=n)
    _descer_ate(pid, masmorra.total_andares(regiao))
    chefe = consultar("SELECT * FROM inimigo WHERE partida_id = %s AND estado_chefe IS NOT NULL", (pid,))[0]
    return pid, jogadores, chefe


def _chefe(pid: int) -> dict:
    return consultar("SELECT * FROM inimigo WHERE partida_id = %s AND estado_chefe IS NOT NULL", (pid,))[0]


def test_arena_tem_o_chefe_2x2_com_vida_escalada_e_o_portal_fechado():
    pid, (a, b), chefe = _arena(n=2)
    assert chefe["tipo_inimigo_id"] == masmorra.CHEFE_POR_REGIAO[1]
    assert chefe["vida_atual"] == chefe["vida_max"] == chefes.vida_chefe(16, 2)
    estado = partidas.estado(pid)
    assert estado["extracao_apos_chefe"] and not estado["extracao_aberta"]
    ini = next(i for i in estado["inimigos"] if i["id"] == chefe["id"])
    assert ini["tamanho"] == 2 and ini["vida_maxima"] == chefe["vida_max"] and ini["enterrado"] is False
    # ninguém pisa nos 4 tiles do corpo
    corpo = chefes.corpo((chefe["x"], chefe["y"]))
    _por(pid, a, (corpo[3][0], corpo[3][1] + 1))
    with pytest.raises(RegraErro, match="Não dá para ficar"):
        partidas.mover(pid, a, corpo[3])
    # o portal só abre com o chefe morto
    _por(pid, a, tuple(estado["extracoes"][0]))
    with pytest.raises(RegraErro, match="RN25: o portal só abre"):
        expedicao.extrair(pid, a)


def test_golpe_em_qualquer_tile_do_corpo_acerta_o_chefe_e_a_ancora_volta():
    pid, (a,), chefe = _arena()
    canto = (chefe["x"], chefe["y"])
    oposto = (canto[0] + 1, canto[1] + 1)
    _por(pid, a, (oposto[0] + 1, oposto[1]))                       # encostado no tile de baixo à direita
    r = partidas.lancar(pid, a, None, *oposto, carta_id=3)          # espada (do kit) no tile que não é a âncora
    depois = _chefe(pid)
    assert r["efeito"] > 0 and depois["vida_atual"] == chefe["vida_atual"] - r["efeito"]
    assert (depois["x"], depois["y"]) == canto                       # a âncora voltou


def test_enterrado_ignora_dano_e_vulneravel_recebe_mais():
    pid, (a,), chefe = _arena()
    canto = (chefe["x"], chefe["y"])
    _por(pid, a, (canto[0], canto[1] + 2))
    est = dict(chefe["estado_chefe"], enterrado=True)
    with transacao() as cur:
        cur.execute("UPDATE inimigo SET estado_chefe = %s::jsonb WHERE id = %s", (json.dumps(est), chefe["id"]))
    partidas.lancar(pid, a, None, canto[0], canto[1] + 1, carta_id=3)
    assert _chefe(pid)["vida_atual"] == chefe["vida_atual"]
    est = dict(chefe["estado_chefe"], enterrado=False, vulneravel=1)
    with transacao() as cur:
        cur.execute("UPDATE inimigo SET estado_chefe = %s::jsonb WHERE id = %s", (json.dumps(est), chefe["id"]))
    r = partidas.lancar(pid, a, None, canto[0], canto[1] + 1, carta_id=3)
    perda = chefe["vida_atual"] - _chefe(pid)["vida_atual"]
    assert perda == r["efeito"] == 8          # jogada.efeito é o dano real: espada 3 + Guerreiro 2 → ⌈5 × 1,5⌉


def test_chefe_telegrafa_e_bate_em_quem_ficou_na_area():
    pid, (a,), chefe = _arena()
    canto = (chefe["x"], chefe["y"])
    _por(pid, a, (canto[0], canto[1] + 2))                         # logo abaixo do corpo
    vida = _eu(pid, a)["vida"]
    r = _fase(pid)
    tel = [x for x in r["acoes"] if x["tipo"] == "telegrafar"]
    assert tel and [a_pos for a_pos in tel[0]["tiles"]].count([canto[0], canto[1] + 2]) == 1
    marcado = next(i for i in partidas.estado(pid)["inimigos"] if i["id"] == chefe["id"])
    assert marcado["telegrafia"] and marcado["ataque"] == tel[0]["ataque"]
    r = _fase(pid)                                                  # ficou parado na área: apanha
    golpe = next(x for x in r["acoes"] if x["tipo"] == "executar")
    assert golpe["atingidos"] and golpe["atingidos"][0]["jogador"] == a
    assert _eu(pid, a)["vida"] < vida
    assert any(x["tipo"] == "vulneravel" for x in r["acoes"])
    assert _chefe(pid)["estado_chefe"]["vulneravel"] == 1


def test_rei_goblin_invoca_lacaios():
    pid, (a,), chefe = _arena()
    _por(pid, a, (2, 13))
    invocados = []
    for _ in range(4):
        r = _fase(pid)
        invocados += [x for x in r["acoes"] if x["tipo"] == "invocar"]
        if invocados:
            break
    assert invocados and invocados[0]["novos"]
    ids = {n["id"] for n in invocados[0]["novos"]}
    lacaios = consultar("SELECT id, vida_atual, tipo_inimigo_id FROM inimigo WHERE id = ANY(%s)", (list(ids),))
    assert len(lacaios) == len(ids) and all(l["tipo_inimigo_id"] == 1 for l in lacaios)


def test_poca_envenena_quem_pisa_e_quem_fica_e_gelo_deixa_lento():
    pid, (a,), chefe = _arena(regiao=2)                             # Matriarca do Lodo
    _sem_inimigos_comuns(pid)
    eu = _eu(pid, a)
    alvo = next(q for q in sorted(_chao_livre(pid)) if grade.distancia(q, (eu["x"], eu["y"])) == 1)
    with transacao() as cur:
        cur.execute("""INSERT INTO tile_perigo (partida_id, x, y, efeito, rodadas, duracao)
                       VALUES (%s, %s, %s, 'VENENO', 3, 2), (%s, %s, %s, 'LENTO', 3, 2)""",
                    (pid, *alvo, pid, eu["x"], eu["y"]))
    partidas.mover(pid, a, alvo)                                    # pisou na poça
    assert consultar("""SELECT rodadas FROM efeito_ativo WHERE partida_id = %s AND alvo_id = %s
                        AND efeito = 'VENENO'""", (pid, a))
    _por(pid, a, (eu["x"], eu["y"]))                                # ficou no gelo durante a fase
    r = _fase(pid)
    assert any(x["tipo"] == "efeito" and x.get("perigo") and x["efeito"] == "LENTO" for x in r["acoes"])
    assert _eu(pid, a)["passos"] < 3                                # LENTO na rodada nova
    assert consultar("SELECT rodadas FROM tile_perigo WHERE partida_id = %s AND efeito = 'LENTO'", (pid,))[0][
        "rodadas"] == 2
    estado = partidas.estado(pid)
    assert {p["efeito"] for p in estado["perigos"]} >= {"VENENO", "LENTO"}


def test_matriarca_deixa_rastro_de_pocas_ao_andar():
    pid, (a,), chefe = _arena(regiao=2)
    _por(pid, a, (2, 13))                                           # longe: ela se arrasta até o jogador
    rastro = []
    for _ in range(3):
        r = _fase(pid)
        rastro += [x for x in r["acoes"] if x["tipo"] == "poca"]
        if rastro:
            break
    assert rastro and consultar("SELECT count(*) AS n FROM tile_perigo WHERE partida_id = %s", (pid,))[0]["n"] > 0


def test_chefe_morto_abre_o_portal_e_solta_o_loot():
    pid, (a,), chefe = _arena()
    with transacao() as cur:
        cur.execute("UPDATE inimigo SET vida_atual = 0 WHERE id = %s", (chefe["id"],))
    assert _p(pid)["situacao"] == "EM_ANDAMENTO"                    # RN14 não vale na masmorra
    r = _fase(pid)
    morte = next(m for m in r["mortes"] if m["inimigo_id"] == chefe["id"])
    assert any(d["carta_id"] == 47 for d in morte["drops"])         # Coroa do Rei Goblin (100%)
    estado = partidas.estado(pid)
    assert estado["extracao_aberta"]
    _por(pid, a, tuple(estado["extracoes"][0]))
    assert expedicao.extrair(pid, a)["situacao"] == "VITORIA"


# ================================================================== pelo WebSocket
def test_masmorra_pelo_websocket_inicio_descer_extrair_e_fim():
    from testes import test_partida as tp              # o servidor de teste sobe junto com esse módulo
    tp.main.limite_cadastro._tentativas.clear()
    a, b = tp._novo_jogador("teste_m"), tp._novo_jogador("teste_m")
    cab_a, cab_b = ({"Authorization": f"Bearer {x['token']}"} for x in (a, b))
    r = tp.cliente.post("/api/partidas", json={"regiao_id": 1, "classe_id": 1, "modo": "MASMORRA"}, headers=cab_a)
    assert r.status_code == 200, r.text
    pid = r.json()["partida_id"]
    assert tp.cliente.post(f"/api/partidas/{pid}/entrar", json={"classe_id": 1}, headers=cab_b).status_code == 200
    ia_, ib = a["jogador"]["id"], b["jogador"]["id"]
    with tp._WS(f"/ws/{pid}", a["token"]) as ws_a, tp._WS(f"/ws/{pid}", b["token"]) as ws_b:
        inicio = tp._ler_ate(ws_a, "inicio")
        assert inicio["modo"] == "MASMORRA" and inicio["andar"] == 1 and inicio["andares"] == 3
        assert len(inicio["mapa"]) == 16 and len(inicio["mapa"][0]) == 16
        estado = tp._ler_ate(ws_a, "estado")["estado"]
        assert estado["modo"] == "MASMORRA" and estado["escada"]
        tp._ler_ate(ws_b, "inicio")
        ws_a.send_json({"acao": "descer"})
        assert tp._ler_ate(ws_a, "erro")["mensagem"].startswith("RN26")
        _reunir_na_escada(pid, [ia_, ib])
        ws_a.send_json({"acao": "descer"})
        novo = tp._ler_ate(ws_b, "mapa")                          # todos recebem o andar novo
        assert novo["andar"] == 2 and novo["modo"] == "MASMORRA" and novo["regiao_id"] == 1
        assert len(novo["mapa"]) == 16 and novo["mapa"] == _mapa(pid)
        assert tp._ler_ate(ws_a, "estado")["estado"]["andar"] == 2
        portais = partidas.estado(pid)["extracoes"]
        _por(pid, ia_, tuple(portais[0]))
        ws_b.send_json({"acao": "pronto"})                         # b terminou a vez; só falta a
        tp._ler_ate(ws_b, "estado")
        ws_a.send_json({"acao": "extrair"})
        saiu = tp._ler_ate(ws_b, "extraido")
        assert saiu["jogador"] == ia_ and saiu["situacao"] == "EM_ANDAMENTO"
        assert tp._ler_ate(ws_b, "fase_inimigos")["rodada"] == 2   # quem saiu não segura a rodada
        meu = tp._ler_ate(ws_a, "fim")                             # o fim individual de quem extraiu
        assert meu["situacao"] == "EXTRAIU" and meu["parcial"] and meu["individual"] and meu["jogador"] == ia_
        _por(pid, ib, tuple(portais[1]))
        ws_b.send_json({"acao": "extrair"})
        fim = tp._ler_ate(ws_a, "fim")
        assert fim["situacao"] == "VITORIA" and "parcial" not in fim
        assert {j["id"]: j["resultado"] for j in fim["resumo"]["jogadores"]} == {ia_: "EXTRAIU", ib: "EXTRAIU"}


# ================================================================== IA e grade com tamanho
def test_grade_e_ia_respeitam_o_tamanho_do_mapa():
    assert grade.dentro((20, 3)) and not grade.dentro((20, 3), 16)
    assert (16, 15) not in grade.vizinhos((15, 15), 16) and (16, 15) in grade.vizinhos((15, 15))
    assert all(grade.dentro(p, 16) for p in grade.ao_alcance((15, 15), 2, 16))
    from motor import ia
    boom = ia.planejar([ia.Inimigo(1, (15, 14), 10, arquetipo="EXPLOSIVO")], [ia.Alvo(9, (15, 15))],
                       lambda _: True, tamanho=16)[0]
    assert boom.tipo == "telegrafar" and all(grade.dentro(t, 16) for t in boom.tiles)


# ================================================================== expedição jogada por bots
# Bot simples e guloso: cura quem está mal (e levanta caído), luta com o inimigo mais perto com a
# melhor arma que alcança, abre baús, pega loot do chão, desce quando o andar está limpo (ou demora
# demais), extrai no portal quando está ferido ou quando o chefe cai. Desvia de tiles telegrafados.
LIMITE_POR_ANDAR = 30          # rodadas num andar antes de largar os inimigos e ir para a escada
VIDA_PARA_CURAR, VIDA_PARA_EXTRAIR = 45, 30
BONUS = {1: (2, 0), 4: (0, 1)}           # classe: (+dano, +alcance) nos ataques (RN18)


def _armas(itens: list[dict], classe: int) -> list[tuple[int, int, int]]:
    """(id, dano, alcance) de cada item de ataque usável agora (arma à distância só com munição)."""
    familias = {i["municao"] for i in itens if i["tipo_item"] == "MUNICAO"}
    dano, alcance = BONUS.get(classe, (0, 0))
    return [(i["id"], i["valor"] + dano + i["nivel"], i["alcance"] + alcance) for i in itens
            if i["categoria"] == "ATAQUE" and i["tipo_item"] in ("ARMA", "CONSUMIVEL")
            and (i["tipo_item"] != "ARMA" or i["municao"] is None or i["municao"] in familias)
            and i["carta_id"] != 40]                                    # pólvora fica para receita


def _curas(itens: list[dict]) -> list[tuple[int, int, int]]:
    return sorted(((i["id"], i["valor"], i["alcance"]) for i in itens
                   if i["categoria"] == "SUPORTE" and i["tipo_item"] == "CONSUMIVEL" and i["valor"] > 0),
                  key=lambda c: c[1])


def _corpo(i: dict) -> list[tuple[int, int]]:
    return chefes.corpo((i["x"], i["y"]), i.get("tamanho") or 1)


def _dist(pos: tuple[int, int], i: dict) -> int:
    return min(grade.distancia(pos, t) for t in _corpo(i))


class _Bot:
    def __init__(self, pid: int, jogador: int, classe: int):
        self.pid, self.jogador, self.classe = pid, jogador, classe
        self.sem_espaco: set = set()     # tiles com loot que não coube na mochila

    # ------------------------------------------------------------------ leitura
    def ler(self) -> bool:
        self.estado = partidas.estado(self.pid)
        self.eu = next(j for j in self.estado["jogadores"] if j["id"] == self.jogador)
        self.pos = (self.eu["x"], self.eu["y"])
        self.itens = mochila.pessoal(self.jogador)["mochila"]["itens"]
        return (self.estado["situacao"] == "EM_ANDAMENTO" and self.eu["resultado"] == "EM_JOGO"
                and self.eu["vida"] > 0)

    def vivos(self) -> list[dict]:
        return [i for i in self.estado["inimigos"] if i["vida"] > 0 and not i.get("enterrado")]

    def perigo(self) -> set[tuple[int, int]]:
        tiles = {tuple(t) for i in self.vivos() if i.get("telegrafia") for t in i["telegrafia"]["tiles"]}
        return tiles | {tuple(t) for p in self.estado.get("perigos", []) for t in p["tiles"]}

    def livre(self) -> set[tuple[int, int]]:
        mapa = partidas.mapa(self.estado["regiao_id"], self.pid)
        chao_ = {(x, y) for y, l in enumerate(mapa) for x, t in enumerate(l) if t in masmorra.TRANSITAVEIS}
        ocupado = {(j["x"], j["y"]) for j in self.estado["jogadores"] if j["id"] != self.jogador}
        ocupado |= {t for i in self.estado["inimigos"] if i["vida"] > 0 for t in _corpo(i)}
        return chao_ - ocupado

    # ------------------------------------------------------------------ ações
    def andar_para(self, destinos, evitar=frozenset()) -> bool:
        """Anda o que der na direção do destino mais perto, sem terminar em tile perigoso."""
        livre = self.livre()
        alvos = [d for d in destinos if d in livre]
        if not alvos or self.pos in destinos or self.eu["passos"] == 0:
            return False
        rota = grade.caminho(self.pos, alvos, lambda q: q in livre, tamanho=16)
        if rota is None:                # sem caminho (um inimigo tampa o corredor): chega o mais perto possível
            rota = self.rota_mais_perto(alvos, livre)
        rota = rota[:self.eu["passos"]]
        while rota and rota[-1] in evitar:
            rota.pop()
        if not rota:
            return False
        try:
            partidas.mover(self.pid, self.jogador, rota[-1])
            return True
        except RegraErro:
            return False

    def rota_mais_perto(self, alvos, livre) -> list:
        rotas, fila = {self.pos: []}, deque([self.pos])
        while fila:
            atual = fila.popleft()
            for v in grade.vizinhos(atual, 16):
                if v in livre and v not in rotas:
                    rotas[v] = rotas[atual] + [v]
                    fila.append(v)
        melhor = min(rotas, key=lambda q: (min(grade.distancia(q, a) for a in alvos), len(rotas[q])))
        return rotas[melhor]

    def usar(self, item: int, alvo: tuple[int, int]) -> bool:
        try:
            partidas.lancar(self.pid, self.jogador, item, *alvo)
            return True
        except RegraErro:
            return False

    def cuidar(self) -> bool:
        """Levanta o caído ou cura o mais ferido ao alcance (inclusive a si)."""
        feridos = sorted((j for j in self.estado["jogadores"]
                          if j["resultado"] == "EM_JOGO" and j["vida"] < VIDA_PARA_CURAR),
                         key=lambda j: (not j.get("caido"), j["vida"]))
        for j in feridos:
            d = grade.distancia(self.pos, (j["x"], j["y"]))
            for item, _, alcance in _curas(self.itens):
                if alcance >= d and self.usar(item, (j["x"], j["y"])):
                    return True
        return False

    def lutar(self, alvo: dict) -> None:
        armas = _armas(self.itens, self.classe)
        if not armas:
            return
        alcance = max(a for _, _, a in armas)
        if _dist(self.pos, alvo) > alcance:
            perto = [t for t in self.livre() if _dist(t, alvo) <= alcance]
            self.andar_para(perto, self.perigo())
        for _ in range(2):
            if not self.ler() or self.eu["acoes"] == 0 or not self.vivos():
                return
            alvo = min(self.vivos(), key=lambda i: (_dist(self.pos, i), i["vida"]))
            boas = [a for a in _armas(self.itens, self.classe) if a[2] >= _dist(self.pos, alvo)]
            if not boas:
                return
            tile = min(_corpo(alvo), key=lambda t: grade.distancia(self.pos, t))
            if not self.usar(max(boas, key=lambda a: a[1])[0], tile):
                return

    def turno(self, rodadas_no_andar: int) -> None:
        if not self.ler():
            return
        if self.eu["vida"] < VIDA_PARA_CURAR or any(j.get("caido") for j in self.estado["jogadores"]):
            if self.cuidar() and not self.ler():
                return
        final = self.estado["andar"] == self.estado["andares"]
        portal = [tuple(e) for e in self.estado["extracoes"]] if self.estado["extracao_aberta"] else []
        if portal and (final or self.eu["vida"] < VIDA_PARA_EXTRAIR):
            self.andar_para(portal, self.perigo())
            if self.ler() and self.pos in portal:
                expedicao.extrair(self.pid, self.jogador)
            return
        vivos = self.vivos()
        if vivos and (final or rodadas_no_andar < LIMITE_POR_ANDAR):
            self.lutar(self.alvo(vivos))
        elif not self.abrir_e_pegar() and not self.ir_descer() and vivos:
            self.lutar(self.alvo(vivos))                                     # algo tampa a escada

    def alvo(self, vivos: list[dict]) -> dict:
        """O inimigo mais perto PELO CAMINHO (o que tampa um corredor vem antes do que está atrás da parede)."""
        corpos = {t: i for i in vivos for t in _corpo(i)}
        livre = self.livre()
        rota = grade.caminho(self.pos, list(corpos), lambda q: q in livre, tamanho=16)
        if rota:
            return corpos[rota[-1]]
        return min(vivos, key=lambda i: (_dist(self.pos, i), i["vida"]))

    def abrir_e_pegar(self) -> bool:
        fechados = [b for b in self.estado["baus"] if not b["aberto"]]
        if fechados:
            bau = min(fechados, key=lambda b: grade.distancia(self.pos, (b["x"], b["y"])))
            if grade.distancia(self.pos, (bau["x"], bau["y"])) > 1:
                self.andar_para(grade.vizinhos((bau["x"], bau["y"]), 16) + [(bau["x"], bau["y"])])
            try:
                partidas.abrir_bau(self.pid, self.jogador, bau["id"])
                return True
            except RegraErro:
                return self.eu["passos"] > 0 and grade.distancia(self.pos, (bau["x"], bau["y"])) > 1
        if self.pos in {(i["x"], i["y"]) for i in self.estado["chao"]}:
            self.sem_espaco.add((self.estado["andar"], self.pos))     # pisou e não coube: deixa
        no_chao = [(i["x"], i["y"]) for i in self.estado["chao"]
                   if (self.estado["andar"], (i["x"], i["y"])) not in self.sem_espaco]
        return bool(no_chao) and self.andar_para(no_chao)

    def ir_descer(self) -> bool:
        """Vai para a escada (ou para perto dela) e desce quando o grupo chega. False = sem caminho."""
        escada = tuple(self.estado["escada"]) if self.estado["escada"] else None
        if not escada:
            return False
        livre = self.livre()
        perto = grade.distancia(self.pos, escada) <= expedicao.RAIO_DESCER
        if escada in livre:
            andou = self.andar_para([escada])
        elif self.pos != escada:        # entra no raio da escada e vai chegando (sem entupir o corredor)
            d = min(grade.distancia(self.pos, escada), expedicao.RAIO_DESCER + 1)
            andou = self.andar_para([q for q in livre if grade.distancia(q, escada) < d])
        else:
            andou = False
        if self.ler() and self.pos == escada:
            try:
                expedicao.descer(self.pid, self.jogador)
            except RegraErro:
                pass
            return True
        return andou or perto


def jogar_expedicao(regiao: int, n: int, semente: int = 7, rodadas_max: int = 160) -> dict:
    """Uma expedição inteira com `n` bots; devolve o resumo para o balanceamento."""
    pid, jogadores = _expedicao(regiao=regiao, n=n, semente=semente)
    bots = [_Bot(pid, j, CLASSES[k]) for k, j in enumerate(jogadores)]
    por_andar: dict[int, int] = {}
    chefe = None
    for _ in range(rodadas_max):
        p = _p(pid)
        if p["situacao"] != "EM_ANDAMENTO":
            break
        por_andar[p["andar"]] = por_andar.get(p["andar"], 0) + 1
        for bot in bots:
            if _p(pid)["situacao"] == "EM_ANDAMENTO":
                bot.turno(por_andar.get(_p(pid)["andar"], 0))
        if _p(pid)["situacao"] == "EM_ANDAMENTO":
            _fase(pid)
        linhas = consultar("SELECT vida_atual, vida_max FROM inimigo WHERE partida_id = %s AND estado_chefe IS NOT NULL",
                           (pid,))
        chefe = linhas[0] if linhas else chefe
    fim = _p(pid)
    saidas = {r["resultado"]: r["n"] for r in consultar(
        "SELECT resultado, count(*) AS n FROM participacao WHERE partida_id = %s GROUP BY resultado", (pid,))}
    return {"regiao": regiao, "jogadores": n, "situacao": fim["situacao"], "andar": fim["andar"],
            "rodadas": fim["rodada"], "rodadas_por_andar": por_andar,
            "chefe": (chefe["vida_atual"], chefe["vida_max"]) if chefe else None,
            "chefe_vencido": bool(chefe) and chefe["vida_atual"] == 0,
            "extrairam": saidas.get("EXTRAIU", 0), "morreram": saidas.get("MORREU", 0)}


def test_expedicao_inteira_jogada_por_bots():
    r = jogar_expedicao(regiao=1, n=2, semente=7, rodadas_max=200)
    assert r["situacao"] in ("VITORIA", "DERROTA")                   # a expedição termina
    assert len(r["rodadas_por_andar"]) >= 2                          # desceu pelo menos uma vez
    assert r["extrairam"] + r["morreram"] == 2
