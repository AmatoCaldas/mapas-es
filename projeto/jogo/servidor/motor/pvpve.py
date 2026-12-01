"""Mapa do Chefe (modo PVPVE): vários grupos no mapa 32×32 da região, o Dragão Ancestral numa arena
no centro, névoa de guerra, PvP, saco de quem morre, maré e extração por jogador.

A integridade é do banco (16_pvpve.sql: RN10/RN17 por modo, RN40–RN45; 12_itens.sql: PvP no
fn_processar_jogada). Aqui ficam a geração do mapa, onde cada um nasce, o que cada jogador vê,
a vez do Dragão, a maré e o resumo.

| Regra (decisão do pacote X) | Como |
|---|---|
| Sessão | criar = grupo 1; entrar escolhe um grupo com vaga (`grupo: N`) ou abre um novo (`'novo'`); sem escolha, completa o 1º grupo com vaga. Até 3 por grupo, 4 grupos, 12 jogadores; entrada só nas 3 primeiras rodadas; timer ≥ 30 s; com um grupo só, a 1ª rodada espera ESPERA_ENTRADA_S (sala de espera) |
| Onde nasce | o 1º de um grupo novo nasce na âncora de borda mais longe de todos os que estão no mapa; os outros, no tile livre mais perto de um colega |
| Mapa | o da região (terreno todo conhecido); Dragão (tipo 8, vida para um grupo de 3) no centro, preso à arena 14×14 (RN45); inimigos da região em bandos longe das bordas; loot e baús com raridade maior perto do centro (2 baús dentro da arena) |
| Extrações | 4 pontos (um por quadrante): 2 opostos abertos desde o início, 2 abrem na metade do tempo (`rodadas_limite // 2 + 1`). Extrair = regra da masmorra (RN25/RN44): de pé no ponto aberto, na vez do grupo; garante o loot em risco |
| Maré | `rodadas_restantes` conta a rodada atual; no fim da fase dos inimigos da última rodada, quem não extraiu morre |
| Caído | vida 0 = caído: o próprio grupo tem a fase seguinte para curá-lo; sem ninguém do grupo de pé, morre na hora. Morrer deixa o loot em risco no chão (o saco) — qualquer um pisa e pega |
| PvP | ataque acerta jogador de outro grupo com dano ×2 (escudo absorve); derrubar dá 25 XP (1 vez por vítima) e entra no resumo |
| Visão | raio 6 (Manhattan) de cada membro VIVO e no mapa do seu grupo: só o que está nesse raio sai do servidor (unidades, chão, baús, alvos de área, respostas de erro do `mover`). O próprio grupo e o Dragão (com a telegrafia) são sempre visíveis; o alvo do Dragão fora da visão, não. v3: dentro da FUMAÇA só se vê colado (1 tile); obstáculos e perigos só no raio; o Revelar soma +3 ao raio de quem lançou (`visao_extra`); rival com o Manto (INVISIVEL) some (estado, movimento, jogada, baú e o mover dos outros); invocados de outro grupo só no raio e sem `dono` (as ações do lobo, idem); amuletos (`bonus`) e `visao_extra` só para o próprio grupo |
| Sementes | o mapa, o conteúdo dos baús e os drops saem de `partida.semente` (secreta), nunca do id público |
| Dragão | só acorda com alguém a até 3 tiles da arena; anda, sopra e voa dentro dela (chefes.py) |

Protocolo (o que muda no PvPvE; o resto é igual à masmorra):
- `inicio`: `modo:'PVPVE'`, `grupo`; o `mapa` traz as extrações como terreno 10.
- `estado.estado`: `modo`, `grupo` (seu), `visao` (raio), `tamanho` (32), `rodada`, `rodadas_limite`,
  `rodadas_restantes`, `extracoes:[{x, y, aberta, abre_rodada}]`, `arena:{x0, y0, x1, y1}`; cada jogador traz
  `grupo`, `resultado` e `caido` (jogadores de outros grupos só aparecem se estão no raio e no mapa).
- `mare {rodada, rodadas_limite, rodadas_restantes, abriram:[[x, y]]}` no começo de cada rodada.
- `fim {situacao:'EXTRAIU'|'MORREU', parcial:true, individual:true, jogador, resultado, resumo}` só para
  quem saiu (continua vendo o próprio grupo; o `mvp` só aparece se for do grupo dele) — o mesmo vale na
  masmorra; `fim {situacao:'VITORIA'|'DERROTA', resumo}` para todos quando ninguém mais está no mapa.
  O resumo ganha, por jogador, `grupo`, `abates_jogadores` e `abatido_por`. Quem saiu fica livre
  (RN11, Mercador, Acampamento: 18_correcoes.sql).
- `movimento`, `jogada`, `bau_aberto`, `fase_inimigos`: cada um recebe só o que vê (salas.py +
  `filtrar`); `extraido` e a ação `morreu` vão para todos, sem posição. Pings só para o próprio grupo.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, replace
from typing import Iterable, Mapping, Optional, Union

from . import aliados, chao, chefes, efeitos, expedicao, grade, magias_ataque, magias_suporte, spawn
from .banco import RegraErro, consultar, transacao

PVPVE = "PVPVE"
TAMANHO = grade.TAMANHO
MAX_GRUPOS, POR_GRUPO, MAX_JOGADORES = 4, 3, 12      # espelham 16_pvpve.sql (RN42, RN10)
RODADAS_ENTRADA = 3                                 # RN43
# Sala de espera: com um grupo só, a 1ª rodada não vira antes disso (nem com "pronto"), senão o
# criador fechava a entrada (RN43) em segundos, antes de alguém ver a sessão no lobby (motor/turno.py)
ESPERA_ENTRADA_S = 120
RODADAS_LIMITE = 30
SEGUNDOS_MIN = 30                                   # RN43
RAIO_VISAO = 6
ARENA_MIN, ARENA_MAX = 9, 22                        # fn_arena_pvpve (RN45)
CENTRO = (15, 15)                                   # canto do Dragão: ocupa 15..16 × 15..16
COVIL = 3                                           # o Dragão acorda com alguém a até 3 tiles da arena
DRAGAO = 8
VIDA_DRAGAO_JOGADORES = 3                           # vida de chefe para um grupo cheio
PONTOS_EXTRACAO = ((5, 5), (26, 5), (26, 26), (5, 26))          # um por quadrante (0–2 e 1–3 são opostos)
ANCORAS = ((1, 1), (30, 30), (30, 1), (1, 30), (16, 1), (16, 30), (1, 16), (30, 16))
JOGADORES_DO_ELENCO = 4                             # inimigos comuns como numa partida de 4
QTD_LOOT, QTD_BAUS, BAUS_NA_ARENA = 14, 8, 2
DIST_LOOT_ANCORA, DIST_BAU_ANCORA = 4, 5
MULT_PVP = 2                                        # dano em jogador ×2 (espelha c_mult_pvp do 12_itens.sql)
ALCANCE_MAX_AREA = 2                                # maior área de carta (Bola de Fogo, Bomba): quem sente o golpe
# pesos COMUM, INCOMUM, RARO, EPICO, LENDARIO dos baús por anel (5 = centro, 1 = borda)
PESO_BAU_POR_ANEL = {
    5: (0, 0, 30, 45, 25),
    4: (5, 20, 40, 25, 10),
    3: (20, 40, 30, 9, 1),
    2: (45, 35, 15, 5, 0),
    1: (60, 30, 9, 1, 0),
}
Posicao = tuple[int, int]
Grupo = Union[int, str, None]          # número do grupo, 'novo' ou None (o 1º com vaga)


def e_pvpve(p: Mapping) -> bool:
    return p.get("modo") == PVPVE


def na_arena(p: Posicao) -> bool:
    return ARENA_MIN <= p[0] <= ARENA_MAX and ARENA_MIN <= p[1] <= ARENA_MAX


def no_covil(p: Posicao) -> bool:
    return ARENA_MIN - COVIL <= p[0] <= ARENA_MAX + COVIL and ARENA_MIN - COVIL <= p[1] <= ARENA_MAX + COVIL


def anel(p: Posicao) -> int:
    """5 no miolo da arena, 1 na borda do mapa: quanto mais perto do Dragão, melhor o loot."""
    c = max(abs(2 * p[0] - 31), abs(2 * p[1] - 31))       # 2× a distância de Chebyshev até (15.5, 15.5)
    return 5 if c <= 8 else 4 if c <= 14 else 3 if c <= 20 else 2 if c <= 26 else 1


def abre_na_metade(rodadas_limite: int) -> int:
    return rodadas_limite // 2 + 1


def rodadas_restantes(rodada: int, rodadas_limite: int) -> int:
    """Quantas rodadas ainda dá para jogar, contando a atual (1 = a última)."""
    return max(0, rodadas_limite - rodada + 1)


# ------------------------------------------------------------------ geração do mapa (pura)
@dataclass(frozen=True)
class PlanoMapa:
    dragao: Posicao
    extracoes: tuple[tuple[Posicao, int], ...]            # (tile, abre_rodada)
    ancoras: tuple[Posicao, ...]
    inimigos: tuple[tuple[int, Posicao], ...]
    loots: tuple[tuple[int, int, Posicao], ...]           # (carta, quantidade, tile)
    baus: tuple[tuple[str, Posicao], ...]


def _mais_perto(alvo: Posicao, candidatos: Iterable[Posicao]) -> Optional[Posicao]:
    return min(candidatos, key=lambda q: (grade.distancia(q, alvo), q[1], q[0]), default=None)


def lugar_do_dragao(livres: set[Posicao]) -> Posicao:
    """Canto 2×2 mais perto do centro com os 4 tiles livres e dentro da arena."""
    cantos = [(x, y) for x in range(ARENA_MIN, ARENA_MAX) for y in range(ARENA_MIN, ARENA_MAX)
              if all(t in livres for t in chefes.corpo((x, y)))]
    canto = _mais_perto(CENTRO, cantos)
    if canto is None:
        raise RegraErro("Essa região não tem espaço para a arena do Dragão.")
    return canto


def ancoras(livres: set[Posicao], proibidos: set[Posicao] = frozenset()) -> tuple[Posicao, ...]:
    """Pontos de nascimento na borda (cantos e meios), já no tile livre mais perto."""
    saida: list[Posicao] = []
    for a in ANCORAS:
        q = _mais_perto(a, (t for t in livres if t not in proibidos and t not in saida))
        if q is not None:
            saida.append(q)
    return tuple(saida)


def _extracoes(rnd: random.Random, livres: set[Posicao], proibidos: set[Posicao],
               rodadas_limite: int) -> tuple[tuple[Posicao, int], ...]:
    abertos = rnd.choice(((0, 2), (1, 3)))                  # um par de quadrantes opostos abre já
    saida = []
    for k, ponto in enumerate(PONTOS_EXTRACAO):
        q = _mais_perto(ponto, (t for t in livres if t not in proibidos and not na_arena(t)))
        if q is not None:
            saida.append((q, 1 if k in abertos else abre_na_metade(rodadas_limite)))
            proibidos = proibidos | {q}
    return tuple(saida)


def _espalhar(rnd: random.Random, candidatos: list[Posicao], n: int, espaco: int,
              ja: Iterable[Posicao] = ()) -> list[Posicao]:
    escolhidos: list[Posicao] = []
    outros = list(ja)
    for p in candidatos:
        if len(escolhidos) == n:
            break
        if all(grade.distancia(p, q) >= espaco for q in escolhidos + outros):
            escolhidos.append(p)
    return escolhidos


def planejar(regiao: int, livres: set[Posicao], semente: int, elenco: Optional[list] = None,
             matilha: Iterable[int] = spawn.MATILHA_PADRAO, tabela_loot: Optional[spawn.TabelaLoot] = None,
             rodadas_limite: int = RODADAS_LIMITE) -> PlanoMapa:
    """O mapa da sessão (puro, determinístico pela semente)."""
    rnd = random.Random(f"pvpve:{semente}:{regiao}")
    dragao = lugar_do_dragao(livres)
    corpo = set(chefes.corpo(dragao))
    extracoes = _extracoes(rnd, livres, corpo, rodadas_limite)
    tiles_extracao = {t for t, _ in extracoes}
    bordas = ancoras(livres, corpo | tiles_extracao)
    fora = sorted(t for t in livres if not na_arena(t) and t not in tiles_extracao and t not in bordas)
    rnd.shuffle(fora)
    elenco = elenco or spawn.elenco_padrao(regiao)
    inimigos = spawn._bandos(rnd, fora, list(bordas), spawn.quantidade_inimigos(regiao, JOGADORES_DO_ELENCO),
                             elenco, set(matilha))
    tomados = corpo | tiles_extracao | set(bordas) | {q for _, q in inimigos}

    longe_das_bordas = lambda q, d: min(grade.distancia(q, a) for a in bordas) >= d   # noqa: E731
    candidatos = sorted(t for t in livres if t not in tomados)
    rnd.shuffle(candidatos)
    arena = [t for t in candidatos if na_arena(t) and min(grade.distancia(t, c) for c in corpo) >= 2]
    baus_pos = _espalhar(rnd, arena, BAUS_NA_ARENA, 4)
    baus_pos += _espalhar(rnd, [t for t in candidatos if not na_arena(t) and longe_das_bordas(t, DIST_BAU_ANCORA)],
                          QTD_BAUS - len(baus_pos), 5, baus_pos)
    baus = tuple((rnd.choices(spawn.RARIDADES, PESO_BAU_POR_ANEL[anel(p)])[0], p) for p in baus_pos)

    lugares = _espalhar(rnd, [t for t in candidatos if t not in baus_pos and longe_das_bordas(t, DIST_LOOT_ANCORA)],
                        QTD_LOOT, 3)
    loots = []
    for p in lugares:
        if tabela_loot:
            carta, qtd = spawn.sortear_loot_chao(tabela_loot, anel(p), rnd)
        else:
            carta, qtd = rnd.choice(sorted(spawn.PESO_CARTA)), 1
        loots.append((carta, qtd, p))
    return PlanoMapa(dragao, extracoes, bordas, tuple(inimigos), tuple(loots), baus)


# ------------------------------------------------------------------ banco: leitura
def _chao_da_regiao(cur, regiao_id: int) -> set[Posicao]:
    cur.execute("""SELECT t.x, t.y FROM tile t JOIN terreno te ON te.id = t.terreno_id
                   WHERE t.regiao_id = %s AND te.transitavel""", (regiao_id,))
    return {(r["x"], r["y"]) for r in cur.fetchall()}


def transitaveis(cur, p: Mapping) -> set[Posicao]:
    """Onde se pisa no PvPvE: o chão da região menos o corpo do Dragão (os 4 tiles)."""
    return _chao_da_regiao(cur, p["regiao_id"]) - expedicao._corpos_grandes(cur, p["id"])


def _elenco(cur, regiao_id: int) -> Optional[list[tuple[int, int]]]:
    cur.execute("""SELECT ir.tipo_inimigo_id AS tipo, ir.peso FROM inimigo_regiao ir
                   JOIN tipo_inimigo t ON t.id = ir.tipo_inimigo_id
                   WHERE ir.regiao_id = %s AND NOT t.chefe ORDER BY 1""", (regiao_id,))
    return [(r["tipo"], r["peso"]) for r in cur.fetchall()] or None


def _matilha(cur) -> list[int]:
    cur.execute("SELECT id FROM tipo_inimigo WHERE arquetipo = 'MATILHA' ORDER BY id")
    return [r["id"] for r in cur.fetchall()]


def _ocupados(cur, partida_id: int) -> set[Posicao]:
    """Tiles onde ninguém pode nascer: jogadores, inimigos (com o corpo do Dragão) e baús."""
    return expedicao._ocupados(cur, partida_id) | expedicao._corpos_grandes(cur, partida_id)


def modo_da_partida(partida_id: int) -> Optional[str]:
    linhas = consultar("SELECT modo FROM partida WHERE id = %s", (partida_id,))
    return linhas[0]["modo"] if linhas else None


def grupos(partida_id: int) -> dict[int, Optional[int]]:
    """{jogador: grupo} da partida."""
    return {r["jogador_id"]: r["grupo"] for r in consultar(
        "SELECT jogador_id, grupo FROM participacao WHERE partida_id = %s", (partida_id,))}


# ------------------------------------------------------------------ criar e entrar
def _vaga_perto(origem: Posicao, livres: set[Posicao], ocupados: set[Posicao]) -> Optional[Posicao]:
    """Tile livre mais perto (pelo caminho) de `origem`."""
    if origem in livres and origem not in ocupados:
        return origem
    rota = grade.caminho(origem, [q for q in livres if q not in ocupados], lambda q: q in livres)
    return rota[-1] if rota else None


def _inserir_participacao(cur, partida_id: int, jogador_id: int, classe_id: int, pos: Posicao, grupo: int) -> None:
    cur.execute("SELECT passos FROM classe WHERE id = %s", (classe_id,))
    linha = cur.fetchone()
    if not linha:
        raise RegraErro("Classe inexistente.")
    cur.execute("""INSERT INTO participacao (partida_id, jogador_id, x, y, classe_id, passos, grupo, desconectado_desde)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, now())""",
                (partida_id, jogador_id, pos[0], pos[1], classe_id, linha["passos"], grupo))


def _inserir_dragao(cur, partida_id: int, pos: Posicao) -> int:
    vida = chefes.vida_chefe(DRAGAO, VIDA_DRAGAO_JOGADORES)
    cur.execute("""INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual, vida_max)
                   VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""", (partida_id, DRAGAO, pos[0], pos[1], vida, vida))
    dragao_id = cur.fetchone()["id"]
    estado = chefes.estado_inicial(dragao_id, DRAGAO, pos, VIDA_DRAGAO_JOGADORES)
    cur.execute("UPDATE inimigo SET estado_chefe = %s::jsonb WHERE id = %s", (json.dumps(estado.para_dict()), dragao_id))
    return dragao_id


def _povoar(cur, partida_id: int, plano: PlanoMapa) -> None:
    for (x, y), abre in plano.extracoes:
        cur.execute("INSERT INTO extracao_pvpve (partida_id, x, y, abre_rodada) VALUES (%s, %s, %s, %s)",
                    (partida_id, x, y, abre))
    _inserir_dragao(cur, partida_id, plano.dragao)
    for tipo, (x, y) in plano.inimigos:
        expedicao._inserir_inimigo(cur, partida_id, tipo, x, y, 1.0)
    for raridade, (x, y) in plano.baus:
        cur.execute("INSERT INTO bau_mapa (partida_id, x, y, raridade) VALUES (%s, %s, %s, %s)",
                    (partida_id, x, y, raridade))
    for carta, quantidade, (x, y) in plano.loots:
        chao.soltar(cur, partida_id, carta, quantidade, x, y)


def criar(jogador_id: int, regiao_id: int, classe_id: int, semente: Optional[int] = None,
          rodadas_limite: int = RODADAS_LIMITE) -> int:
    """Sessão nova: mapa da região com Dragão, extrações, inimigos, loot e baús; o criador abre o grupo 1."""
    with transacao() as cur:
        cur.execute("""INSERT INTO partida (regiao_id, criada_por, modo, rodadas_limite)
                       VALUES (%s, %s, %s, %s) RETURNING id, semente""", (regiao_id, jogador_id, PVPVE, rodadas_limite))
        nova = cur.fetchone()
        partida_id = nova["id"]
        livres = _chao_da_regiao(cur, regiao_id)
        # semente secreta (18_correcoes.sql): pelo id público, quem tem o código saberia o mapa todo
        plano = planejar(regiao_id, livres, semente if semente is not None else nova["semente"],
                         _elenco(cur, regiao_id), _matilha(cur), expedicao._tabela_raridade(cur), rodadas_limite)
        _inserir_participacao(cur, partida_id, jogador_id, classe_id, plano.ancoras[0], 1)
        _povoar(cur, partida_id, plano)
    return partida_id


def escolher_grupo(contagem: Mapping[int, int], pedido: Grupo,
                   classes: Optional[Mapping[int, set]] = None, classe: Optional[int] = None) -> int:
    """Grupo de quem entra: o pedido; 'novo' = menor número livre; None = 1º grupo com vaga que ainda
    não tem a classe dele (RN17 por grupo), ou um novo."""
    if pedido == "novo" or pedido is None:
        if pedido is None:
            com_vaga = sorted(g for g, n in contagem.items() if n < POR_GRUPO
                              and classe not in (classes or {}).get(g, set()))
            if com_vaga:
                return com_vaga[0]
        livres = [g for g in range(1, MAX_GRUPOS + 1) if g not in contagem]
        if not livres:
            raise RegraErro(f"RN42: a sessão já tem {MAX_GRUPOS} grupos; entre num grupo com vaga.")
        return livres[0]
    if isinstance(pedido, bool) or not isinstance(pedido, int) or not 1 <= pedido <= MAX_GRUPOS:
        raise RegraErro(f"RN42: escolha um grupo de 1 a {MAX_GRUPOS} ou 'novo'.")
    return pedido


def lugar_de_entrada(livres: set[Posicao], ocupados: set[Posicao], colegas: list[Posicao],
                     outros: list[Posicao]) -> Optional[Posicao]:
    """Perto de um colega vivo; grupo novo: a âncora de borda mais longe de todos que estão no mapa."""
    if colegas:
        return _vaga_perto(colegas[0], livres, ocupados)
    candidatas = ancoras(livres)
    if outros:
        candidatas = tuple(sorted(candidatas, key=lambda a: (-min(grade.distancia(a, o) for o in outros), a)))
    for a in candidatas:
        vaga = _vaga_perto(a, livres, ocupados)
        if vaga is not None:
            return vaga
    return None


def entrar(cur, jogador_id: int, p: Mapping, classe_id: int, grupo: Grupo = None) -> int:
    """Entra na sessão (dentro da transação de partidas.entrar). RN10/RN17/RN42/RN43 no banco."""
    cur.execute("SELECT id FROM partida WHERE id = %s FOR UPDATE", (p["id"],))   # dois 'novo' juntos: grupos diferentes
    cur.execute("""SELECT jogador_id, grupo, classe_id, x, y, vida, resultado FROM participacao
                   WHERE partida_id = %s ORDER BY entrou_em""", (p["id"],))
    gente = cur.fetchall()
    contagem: dict[int, int] = {}
    classes: dict[int, set] = {}
    for g in gente:
        contagem[g["grupo"]] = contagem.get(g["grupo"], 0) + 1
        classes.setdefault(g["grupo"], set()).add(g["classe_id"])
    numero = escolher_grupo(contagem, grupo, classes, classe_id)
    no_mapa = [g for g in gente if g["resultado"] == "EM_JOGO"]
    colegas = [(g["x"], g["y"]) for g in no_mapa if g["grupo"] == numero and g["vida"] > 0]
    outros = [(g["x"], g["y"]) for g in no_mapa if g["grupo"] != numero]
    vaga = lugar_de_entrada(transitaveis(cur, p), _ocupados(cur, p["id"]), colegas, outros)
    if vaga is None:
        raise RegraErro("Não há espaço livre para entrar.")
    _inserir_participacao(cur, p["id"], jogador_id, classe_id, vaga, numero)
    return numero


# ------------------------------------------------------------------ estado e visão
def extracoes(cur, partida_id: int, rodada: int) -> list[dict]:
    cur.execute("SELECT x, y, abre_rodada FROM extracao_pvpve WHERE partida_id = %s ORDER BY y, x", (partida_id,))
    return [{"x": r["x"], "y": r["y"], "aberta": r["abre_rodada"] <= rodada, "abre_rodada": r["abre_rodada"]}
            for r in cur.fetchall()]


def com_extracoes(mapa: list[list[int]], partida_id: int) -> list[list[int]]:
    """O mapa da região com os pontos de extração como terreno 10 (o cliente desenha o portal)."""
    pontos = consultar("""SELECT e.x, e.y FROM extracao_pvpve e JOIN partida p ON p.id = e.partida_id
                          WHERE e.partida_id = %s AND p.modo = %s""", (partida_id, PVPVE))
    if not pontos:
        return mapa
    novo = [list(linha) for linha in mapa]
    for e in pontos:
        novo[e["y"]][e["x"]] = 10
    return novo


def complementar(estado: dict) -> dict:
    """Acrescenta ao estado (completo, do servidor) o que é do PvPvE. Fora dele devolve igual."""
    if estado.get("modo") != PVPVE:
        return estado
    with transacao() as cur:
        cur.execute("SELECT rodada, rodadas_limite FROM partida WHERE id = %s", (estado["id"],))
        p = cur.fetchone()
        cur.execute("SELECT jogador_id, grupo, resultado FROM participacao WHERE partida_id = %s", (estado["id"],))
        saida = {r["jogador_id"]: r for r in cur.fetchall()}
        cur.execute("""SELECT id, vida_max, estado_chefe FROM inimigo
                       WHERE partida_id = %s AND (vida_max IS NOT NULL OR estado_chefe IS NOT NULL)""", (estado["id"],))
        extras = {r["id"]: r for r in cur.fetchall()}
        pontos = extracoes(cur, estado["id"], p["rodada"])
    jogadores = []
    for j in estado["jogadores"]:
        s = saida.get(j["id"], {})
        resultado = s.get("resultado", "EM_JOGO")
        jogadores.append({**j, "grupo": s.get("grupo"), "resultado": resultado,
                          "caido": j["vida"] == 0 and resultado == "EM_JOGO"})
    return {**estado, "modo": PVPVE, "tamanho": TAMANHO, "visao": RAIO_VISAO,
            "rodadas_limite": p["rodadas_limite"], "rodadas_restantes": rodadas_restantes(p["rodada"], p["rodadas_limite"]),
            "extracoes": pontos, "arena": {"x0": ARENA_MIN, "y0": ARENA_MIN, "x1": ARENA_MAX, "y1": ARENA_MAX},
            "jogadores": jogadores,
            "inimigos": [expedicao._inimigo_com_extras(i, extras.get(i["id"])) for i in estado["inimigos"]]}


def _corpo(unidade: Mapping) -> list[Posicao]:
    return chefes.corpo((unidade["x"], unidade["y"]), unidade.get("tamanho") or 1)


@dataclass(frozen=True)
class Visao:
    """O que um jogador enxerga: raio de visão em volta de cada membro vivo e no mapa do grupo (o
    Revelar soma `visao_extra` ao raio de quem o lançou). Rival com INVISIVEL (Manto) não é visto."""
    jogador: int
    grupo: Optional[int]
    fontes: tuple[Posicao, ...]
    meus: frozenset            # ids do próprio grupo (inclusive quem já saiu)
    posicoes_meus: tuple[Posicao, ...]
    raio: int = RAIO_VISAO
    fumaca: frozenset = frozenset()     # tiles com fumaça (v3): só se vê dentro dela de colado
    raios: tuple[int, ...] = ()         # raio de cada fonte (vazio = todas com `raio`)
    invisiveis: frozenset = frozenset()  # rivais com INVISIVEL: somem da visão (Manto de Névoa)

    @classmethod
    def de(cls, estado: Mapping, jogador_id: int) -> "Visao":
        eu = next((j for j in estado["jogadores"] if j["id"] == jogador_id), None)
        grupo = eu.get("grupo") if eu else None
        meus = [j for j in estado["jogadores"] if j["id"] == jogador_id or (grupo is not None and j.get("grupo") == grupo)]
        ids_meus = frozenset(j["id"] for j in meus)
        no_mapa = [j for j in meus if j.get("resultado", "EM_JOGO") == "EM_JOGO"]
        de_pe = [j for j in no_mapa if j["vida"] > 0]
        fumaca = frozenset(magias_ataque.tiles_de(estado.get("obstaculos", []), magias_ataque.FUMACA))
        invisiveis = frozenset(j["id"] for j in estado["jogadores"]
                               if j["id"] not in ids_meus and _invisivel(j))
        return cls(jogador_id, grupo, tuple((j["x"], j["y"]) for j in de_pe), ids_meus,
                   tuple((j["x"], j["y"]) for j in no_mapa), RAIO_VISAO, fumaca,
                   tuple(RAIO_VISAO + max(0, int(j.get("visao_extra") or 0)) for j in de_pe), invisiveis)

    def _raios(self) -> Iterable[tuple[Posicao, int]]:
        return zip(self.fontes, self.raios) if self.raios else ((f, self.raio) for f in self.fontes)

    def alcanca(self, x: int, y: int) -> bool:
        """O tile está no raio de visão (o chão e o que está nele, sem contar a fumaça)."""
        return any(abs(x - fx) + abs(y - fy) <= r for (fx, fy), r in self._raios())

    def ve(self, x: int, y: int) -> bool:
        if (x, y) in self.fumaca:
            return any(abs(x - fx) + abs(y - fy) <= 1 for fx, fy in self.fontes)
        return self.alcanca(x, y)

    def ve_unidade(self, u: Mapping) -> bool:
        return any(self.ve(*t) for t in _corpo(u))

    def ve_jogador(self, j: Mapping) -> bool:
        """O próprio grupo sempre; o rival só no mapa, no raio e sem o Manto."""
        if j["id"] in self.meus:
            return True
        return (j.get("resultado", "EM_JOGO") == "EM_JOGO" and j["id"] not in self.invisiveis
                and self.ve(j["x"], j["y"]))

    def ve_invocado(self, i: Mapping) -> bool:
        return i.get("dono") in self.meus or self.ve(i["x"], i["y"])

    def sente(self, x: int, y: int) -> bool:
        """Vê o tile ou um colega no mapa está perto dele (sente um golpe que vem da névoa)."""
        return self.ve(x, y) or any(abs(x - px) + abs(y - py) <= ALCANCE_MAX_AREA for px, py in self.posicoes_meus)


def _invisivel(j: Mapping) -> bool:
    return any(e.get("efeito") == "INVISIVEL" for e in j.get("efeitos") or [])


# o que só o dono (e o grupo dele) sabe: os amuletos da mochila e o Revelar
_PRIVADO_DO_GRUPO = ("bonus", "visao_extra")


def _jogadores_visiveis(estado: Mapping, v: Visao) -> list[dict]:
    return [j if j["id"] in v.meus else {k: x for k, x in j.items() if k not in _PRIVADO_DO_GRUPO}
            for j in estado["jogadores"] if v.ve_jogador(j)]


def _inimigos_visiveis(estado: Mapping, v: Visao) -> list[dict]:
    """O Dragão (com a telegrafia) sempre; os outros só no raio."""
    return [i for i in estado["inimigos"] if i.get("chefe") or v.ve_unidade(i)]


def _invocados_visiveis(estado: Mapping, v: Visao) -> list[dict]:
    """Os do grupo sempre; os de outro grupo só no raio, sem dizer de quem são."""
    return [i if i.get("dono") in v.meus else {**i, "dono": None}
            for i in estado.get("invocados", []) if v.ve_invocado(i)]


def visao(estado: dict, jogador_id: int) -> dict:
    """O estado como ESTE jogador o vê (o que ele não vê não sai do servidor). Fora do PvPvE, igual."""
    if estado.get("modo") != PVPVE:
        return estado
    v = Visao.de(estado, jogador_id)
    no_raio = lambda lista: [c for c in lista if v.ve(c["x"], c["y"])]   # noqa: E731
    return {**estado, "grupo": v.grupo, "jogadores": _jogadores_visiveis(estado, v),
            "inimigos": _inimigos_visiveis(estado, v), "chao": no_raio(estado.get("chao", [])),
            "loots": no_raio(estado.get("loots", [])), "baus": no_raio(estado.get("baus", [])),
            "invocados": _invocados_visiveis(estado, v),
            "obstaculos": [o for o in estado.get("obstaculos", []) if v.alcanca(o["x"], o["y"])],
            "perigos": _perigos_no_raio(estado.get("perigos", []), v)}


def _perigos_no_raio(perigos: list[dict], v: Visao) -> list[dict]:
    vistos = ({**p, "tiles": [t for t in p["tiles"] if v.alcanca(t[0], t[1])]} for p in perigos)
    return [p for p in vistos if p["tiles"]]


# ------------------------------------------------------------------ mensagens filtradas pela visão
def filtrar(msg: dict, estado: Mapping, jogador_id: int) -> Optional[dict]:
    """A mensagem de jogo que ESTE jogador recebe (None = nada). `estado` é o completo, já depois
    da ação. Mensagens sem posição (extraido, morreu) vão para todos, genéricas."""
    if estado.get("modo") != PVPVE:
        return msg
    v = Visao.de(estado, jogador_id)
    filtro = _FILTROS.get(msg.get("tipo"))
    return filtro(msg, estado, v) if filtro else msg


def _posicao(estado: Mapping, jogador_id) -> Optional[Posicao]:
    j = next((j for j in estado["jogadores"] if j["id"] == jogador_id), None)
    return (j["x"], j["y"]) if j and j.get("resultado", "EM_JOGO") == "EM_JOGO" else None


def _filtrar_movimento(msg: dict, estado: Mapping, v: Visao) -> Optional[dict]:
    if msg["jogador"] in v.meus:
        return msg
    if msg["jogador"] in v.invisiveis:          # o Manto: o rival não vê nem o rastro
        return None
    visto = [q for q in msg.get("caminho", []) if v.ve(q[0], q[1])]
    if not visto:
        return None
    return {"tipo": "movimento", "jogador": msg["jogador"], "caminho": visto, "coletas": [],
            "parcial": len(visto) != len(msg.get("caminho", []))}


def _filtrar_jogada(msg: dict, estado: Mapping, v: Visao) -> Optional[dict]:
    if msg["jogador"] in v.meus:
        return msg
    if msg["jogador"] in v.invisiveis and not _me_pega(msg, v):
        return None                             # o Manto: só quem leva o golpe fica sabendo
    origem = None if msg["jogador"] in v.invisiveis else _posicao(estado, msg["jogador"])
    if not ((origem and v.ve(*origem)) or v.sente(*msg["alvo"])):
        return None
    # quem só vê parte da área não fica sabendo de quem estava no resto dela (nem do que morreu lá);
    # o tile de um rival invisível não sai (nem como alvo, nem como empurrão)
    escondidos = {(j["x"], j["y"]) for j in estado["jogadores"] if j["id"] in v.invisiveis}
    perto = lambda x, y: (v.ve(x, y) or (x, y) in v.posicoes_meus) and (x, y) not in escondidos   # noqa: E731
    novo = {**msg, "area_alvos": [q for q in msg.get("area_alvos", []) if perto(q[0], q[1])],
            "mortes": [{**m, "novos": [n for n in m.get("novos", []) if v.ve(n["x"], n["y"])]}
                       for m in msg.get("mortes", []) if v.ve(m["x"], m["y"]) or m.get("jogador") in v.meus]}
    # v3: alvos, empurrões e área do golpe também só no que se vê (um ricochete não entrega a névoa)
    if "alvos" in msg:
        novo["alvos"] = [a for a in msg["alvos"] if perto(a["x"], a["y"])]
    if "movimentos" in msg:
        novo["movimentos"] = [m for m in msg["movimentos"] if perto(*m["de"]) and perto(*m["para"])]
    if "tiles" in msg:
        novo["tiles"] = [t for t in msg["tiles"] if v.alcanca(t[0], t[1])]
    if msg.get("magia"):
        novo["magia"] = _magia_vista(msg["magia"], v, perto)
    return novo


def _magia_vista(magia: dict, v: Visao, perto) -> dict:
    """A parte da magia que este jogador vê: tiles no raio; o teleporte só mostra a ponta vista."""
    novo = dict(magia)
    for chave in ("tiles", "impactos"):
        if chave in novo:
            novo[chave] = [t for t in novo[chave] if v.alcanca(t[0], t[1])]
    for chave in ("cadeia", "molhados"):
        if chave in novo:
            novo[chave] = [t for t in novo[chave] if perto(t[0], t[1])]
    for chave in ("de", "para"):
        if novo.get(chave) is not None and not perto(*novo[chave]):
            novo[chave] = None
    if "revelados" in novo:                     # a aranha que o Revelar tirou da tocaia longe daqui
        novo["revelados"] = [r for r in novo["revelados"] if perto(r["x"], r["y"])]
    if novo.get("invocado") is not None:        # o lobo de outro grupo: só no raio e sem o dono
        lobo = novo["invocado"]
        novo["invocado"] = {**lobo, "dono": None} if perto(lobo["x"], lobo["y"]) else None
    novo.pop("coletas", None)
    return novo


def _me_pega(msg: Mapping, v: Visao) -> bool:
    """A jogada acertou alguém do grupo deste jogador."""
    alvos = msg.get("alvos", [])
    return (any(a.get("tipo") == efeitos.JOGADOR and a.get("id") in v.meus for a in alvos)
            or any(tuple(q) in v.posicoes_meus for q in msg.get("area_alvos", [])))


def _filtrar_bau(msg: dict, estado: Mapping, v: Visao) -> Optional[dict]:
    if msg["jogador"] in v.meus:
        return msg
    return msg if msg["jogador"] not in v.invisiveis and v.ve(msg["x"], msg["y"]) else None


def _filtrar_extraido(msg: dict, estado: Mapping, v: Visao) -> dict:
    if msg["jogador"] in v.meus:
        return msg
    return {"tipo": "extraido", "jogador": msg["jogador"], "situacao": msg["situacao"]}


def _filtrar_fase(msg: dict, estado: Mapping, v: Visao) -> dict:
    vistos_j = {j["id"] for j in _jogadores_visiveis(estado, v)}
    unidades = {i["id"]: i for i in estado["inimigos"]}
    vistos_i = {i["id"] for i in _inimigos_visiveis(estado, v)}
    invocados = {i["id"]: i for i in estado.get("invocados", [])}
    acoes = [a for a in (_acao_vista(a, v, vistos_j, vistos_i, unidades, invocados) for a in msg.get("acoes", []))
             if a]
    mortes = [{**m, "novos": [n for n in m.get("novos", []) if v.ve(n["x"], n["y"])]}
              for m in msg.get("mortes", []) if v.ve(m["x"], m["y"]) or m.get("jogador") in v.meus]
    return {**msg, "acoes": acoes, "mortes": mortes}


def _so_vistos(lista, chave: str, vistos: set) -> list:
    return [x for x in lista if x.get(chave) in vistos]


def _acao_vista(a: dict, v: Visao, vistos_j: set, vistos_i: set, unidades: Mapping,
                invocados: Optional[Mapping] = None) -> Optional[dict]:
    """Uma ação dos inimigos, como este jogador a vê (None = some na névoa)."""
    if a.get("tipo") in ("morreu", "mare"):
        return a
    if a.get("tipo") in _ACOES_DE_INVOCADO:
        return _invocado_visto(a, v, vistos_i, invocados or {})
    if a.get("alvo_tipo") == efeitos.JOGADOR:
        return a if a.get("alvo_id") in vistos_j else None
    if a.get("alvo_tipo") == efeitos.INIMIGO and a.get("inimigo_id") is None:   # chão mágico (v3)
        return a if a.get("alvo_id") in vistos_i else None
    ini = a.get("inimigo_id")
    if ini is None:                                        # reforço/invocação sem dono: só quem nasceu no raio
        novos = [n for n in a.get("novos", []) if v.ve(n["x"], n["y"])]
        return {**a, "novos": novos} if novos else None
    chefe = bool(unidades.get(ini, {}).get("chefe"))
    caminho = a.get("caminho") or []
    perto = ini in vistos_i or any(v.ve(q[0], q[1]) for q in caminho)
    me_pega = (a.get("ataca") in v.meus or a.get("jogador_id") in v.meus
               or any(x.get("jogador") in v.meus for x in a.get("atingidos", []))
               or any(x.get("jogador_id") in v.meus for x in a.get("acertos", [])))
    if not (chefe or perto or me_pega):
        return None
    novo = dict(a)
    if "atingidos" in novo:
        novo["atingidos"] = _so_vistos(novo["atingidos"], "jogador", vistos_j)
    if "acertos" in novo:
        novo["acertos"] = _so_vistos(novo["acertos"], "jogador_id", vistos_j)
    if "novos" in novo:
        novo["novos"] = [n for n in novo["novos"] if v.ve(n["x"], n["y"])]
    ocultos = [c for c in ("ataca", "jogador_id") if novo.get(c) is not None and novo[c] not in vistos_j]
    if not ocultos:
        return novo
    if not chefe:
        return None
    # o Dragão é sempre visto, o alvo dele não: nada do alvo sai (id, vida, escudo, distância, efeito)
    for chave in ocultos:
        novo[chave] = None
    for chave in _DADOS_DO_ALVO:
        novo.pop(chave, None)
    return novo


_DADOS_DO_ALVO = ("vida", "escudo", "distancia", "efeito_aplicado")
_ACOES_DE_INVOCADO = ("invocado", "invocado_sumiu")


def _invocado_visto(a: dict, v: Visao, vistos_i: set, invocados: Mapping) -> Optional[dict]:
    """O lobo andou/mordeu/sumiu: o grupo do dono vê tudo; os outros, só se o lobo (ou a presa) está
    no raio — e sem saber de quem ele é."""
    if a.get("dono") in v.meus:
        return a
    tiles = [tuple(q) for q in a.get("caminho") or []]
    if a.get("x") is not None:
        tiles.append((a["x"], a["y"]))
    agora = invocados.get(a.get("invocado_id"))
    if agora is not None:
        tiles.append((agora["x"], agora["y"]))
    if not (any(v.ve(*q) for q in tiles) or a.get("alvo") in vistos_i):
        return None
    return {**a, "dono": None}


_FILTROS = {"movimento": _filtrar_movimento, "jogada": _filtrar_jogada, "bau_aberto": _filtrar_bau,
            "extraido": _filtrar_extraido, "fase_inimigos": _filtrar_fase}


# ------------------------------------------------------------------ fase dos inimigos (ganchos)
def _situacao_dragao(cur, p: Mapping, chefe: Mapping, arena: frozenset) -> chefes.Situacao:
    est = replace(chefes.EstadoChefe.de_dict(chefe["estado_chefe"]),     # posição e vida mandam sobre o jsonb
                  id=chefe["id"], pos=(chefe["x"], chefe["y"]), vida=chefe["vida_atual"])
    cur.execute("""SELECT jogador_id, x, y, vida FROM participacao
                   WHERE partida_id = %s AND resultado = 'EM_JOGO' ORDER BY jogador_id""", (p["id"],))
    gente = cur.fetchall()
    cur.execute("SELECT x, y FROM inimigo WHERE partida_id = %s AND id <> %s", (p["id"], chefe["id"]))
    ocupados = ({(r["x"], r["y"]) for r in cur.fetchall()} | {(r["x"], r["y"]) for r in gente if r["vida"] == 0}
                | magias_ataque.muralhas(cur, p["id"])                    # a muralha segura o Dragão
                | aliados.ocupados(cur, p["id"]))                         # e ele não pisa no lobo
    invisiveis, preso = expedicao.efeitos_contra_o_chefe(cur, p["id"], chefe["id"])
    alvos = expedicao.alvos_do_chefe(gente, invisiveis, no_covil)
    return chefes.Situacao(est, alvos, arena, rodada=p["rodada"], semente=p["id"], ocupados=frozenset(ocupados),
                           preso=preso)


def vez_do_dragao(cur, p: Mapping, livres: set) -> expedicao.Vez:
    """A vez do Dragão (antes da IA comum): só age com alguém no covil; anda, sopra e voa na arena."""
    cur.execute("""SELECT id, x, y, vida_atual, estado_chefe FROM inimigo
                   WHERE partida_id = %s AND estado_chefe IS NOT NULL ORDER BY id""", (p["id"],))
    lista = [dict(r) for r in cur.fetchall()]
    acoes: list[dict] = []
    arena = frozenset(t for t in _chao_da_regiao(cur, p["regiao_id"]) if na_arena(t))
    for c in lista:
        if c["vida_atual"] > 0:
            acoes += expedicao.agir_chefe(cur, p, c["id"], _situacao_dragao(cur, p, c, arena))
    tirar_loot_do_corpo(cur, p["id"])
    return expedicao.Vez(acoes, transitaveis(cur, p), frozenset(c["id"] for c in lista), TAMANHO)


def tirar_loot_do_corpo(cur, partida_id: int) -> None:
    """Item no chão sob o corpo 2×2 do Dragão vai para o tile livre mais perto: parado em cima do
    saco, ele deixaria o loot inalcançável (ninguém pisa no corpo e `pegar` exige estar no tile)."""
    corpo = expedicao._corpos_grandes(cur, partida_id)
    if not corpo:
        return
    cur.execute("""SELECT id, x, y FROM item WHERE partida_id = %s AND local = 'CHAO'
                   AND (x, y) IN (SELECT x, y FROM unnest(%s::int[], %s::int[]) AS t(x, y)) ORDER BY id""",
                (partida_id, [q[0] for q in corpo], [q[1] for q in corpo]))
    presos = cur.fetchall()
    if not presos:
        return
    cur.execute("SELECT regiao_id FROM partida WHERE id = %s", (partida_id,))
    livres = _chao_da_regiao(cur, cur.fetchone()["regiao_id"]) - corpo
    for item in presos:
        destino = _mais_perto((item["x"], item["y"]), livres)
        if destino is not None:
            cur.execute("UPDATE item SET x = %s, y = %s WHERE id = %s", (*destino, item["id"]))


def fim_da_fase(cur, p: Mapping) -> list[dict]:
    """Depois da IA: caído há uma fase (ou sem ninguém do grupo de pé) morre; na última rodada a
    maré leva quem não extraiu. Cada morte solta o saco (gatilho do 14) e pode encerrar a sessão."""
    if not e_pvpve(p):
        return []
    cur.execute("""UPDATE participacao SET caiu_rodada = %s
                   WHERE partida_id = %s AND resultado = 'EM_JOGO' AND vida = 0 AND caiu_rodada IS NULL""",
                (p["rodada"], p["id"]))
    cur.execute("""UPDATE participacao pa SET resultado = 'MORREU'
                   WHERE pa.partida_id = %(p)s AND pa.resultado = 'EM_JOGO' AND pa.vida = 0
                     AND (pa.caiu_rodada < %(r)s
                          OR NOT EXISTS (SELECT 1 FROM participacao o WHERE o.partida_id = %(p)s
                                           AND o.grupo = pa.grupo AND o.resultado = 'EM_JOGO' AND o.vida > 0))
                   RETURNING pa.jogador_id""", {"p": p["id"], "r": p["rodada"]})
    mortos = [r["jogador_id"] for r in cur.fetchall()]
    levados = _mare(cur, p)
    acoes = [{"tipo": "mare", "inimigo_id": None, "caminho": [], "jogadores": levados}] if levados else []
    return acoes + [{"tipo": "morreu", "inimigo_id": None, "caminho": [], "jogador": j}
                    for j in sorted(mortos + levados)]


def _mare(cur, p: Mapping) -> list[int]:
    """Última rodada: quem ainda está no mapa cai e morre (a maré fechou o mapa). Devolve quem levou."""
    if p["rodada"] < p["rodadas_limite"]:
        return []
    cur.execute("SELECT situacao FROM partida WHERE id = %s", (p["id"],))
    if cur.fetchone()["situacao"] != "EM_ANDAMENTO":
        return []
    cur.execute("""UPDATE participacao SET vida = 0 WHERE partida_id = %s AND resultado = 'EM_JOGO' AND vida > 0""",
                (p["id"],))
    cur.execute("""UPDATE participacao SET resultado = 'MORREU' WHERE partida_id = %s AND resultado = 'EM_JOGO'
                   RETURNING jogador_id""", (p["id"],))
    return sorted(r["jogador_id"] for r in cur.fetchall())


def mare(partida_id: int) -> Optional[dict]:
    """Mensagem `mare` do começo da rodada (rodadas restantes e extrações que abriram agora)."""
    with transacao() as cur:
        cur.execute("SELECT modo, situacao, rodada, rodadas_limite FROM partida WHERE id = %s", (partida_id,))
        p = cur.fetchone()
        if not p or p["modo"] != PVPVE or p["situacao"] != "EM_ANDAMENTO":
            return None
        cur.execute("""SELECT x, y FROM extracao_pvpve WHERE partida_id = %s AND abre_rodada = %s
                       ORDER BY y, x""", (partida_id, p["rodada"]))
        abriram = [[r["x"], r["y"]] for r in cur.fetchall()]
    return {"tipo": "mare", "rodada": p["rodada"], "rodadas_limite": p["rodadas_limite"],
            "rodadas_restantes": rodadas_restantes(p["rodada"], p["rodadas_limite"]), "abriram": abriram}


# ------------------------------------------------------------------ mover na névoa (gancho de partidas.mover)
def na_nevoa(cur, p: Mapping, jogador_id: int, ocupado: set, ocultos: dict) -> tuple[set, dict]:
    """Jogador de outro grupo (fora da visão ou com o Manto), lobo de outro grupo ou inimigo fora da
    visão não entra na conta do caminho nem na resposta do destino (senão "não dá para ficar nesse
    tile" de longe varreria o mapa atrás de monstros e rivais): quem tromba nele para no tile
    anterior — a mesma emboscada da aranha."""
    gente = gente_vista_do_banco(cur, p)
    v = Visao.de({"jogadores": gente, "obstaculos": magias_ataque.obstaculos(cur, p["id"])}, jogador_id)
    ocupado, ocultos = set(ocupado), dict(ocultos)
    for g in gente:
        pos = (g["x"], g["y"])
        if g["resultado"] != "EM_JOGO" or v.ve_jogador(g):
            continue
        ocupado.discard(pos)
        ocultos[pos] = {"inimigo_id": None, "jogador_id": g["id"], "nome": g["apelido"], "x": pos[0], "y": pos[1]}
    cur.execute("""SELECT id, x, y, dono_id, tipo FROM invocado WHERE partida_id = %s AND vida > 0
                   ORDER BY id""", (p["id"],))
    for i in cur.fetchall():
        pos = (i["x"], i["y"])
        if v.ve_invocado({"dono": i["dono_id"], "x": i["x"], "y": i["y"]}) or pos in ocultos:
            continue
        ocupado.discard(pos)
        ocultos[pos] = {"inimigo_id": None, "invocado_id": i["id"], "nome": "Lobo Espiritual", "x": pos[0], "y": pos[1]}
    cur.execute("""SELECT i.id, i.x, i.y, t.nome, t.tamanho FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                   WHERE i.partida_id = %s AND i.vida_atual > 0 AND NOT i.oculto AND NOT t.chefe""", (p["id"],))
    for i in cur.fetchall():
        pos = (i["x"], i["y"])
        if v.ve_unidade(i) or pos in ocultos:
            continue
        ocupado.discard(pos)
        ocultos[pos] = {"inimigo_id": i["id"], "nome": i["nome"], "x": pos[0], "y": pos[1]}
    return ocupado, ocultos


def gente_vista_do_banco(cur, p: Mapping) -> list[dict]:
    """Os jogadores da partida no formato do estado que a Visao precisa: posição, grupo, resultado,
    efeitos (o Manto) e o `visao_extra` do Revelar."""
    cur.execute("""SELECT pa.jogador_id AS id, pa.x, pa.y, pa.vida, pa.grupo, pa.resultado, j.apelido,
                          CASE WHEN pa.visao_extra_ate >= pt.rodada THEN %s ELSE 0 END AS visao_extra,
                          EXISTS (SELECT 1 FROM efeito_ativo e WHERE e.partida_id = pa.partida_id
                                    AND e.alvo_tipo = 'JOGADOR' AND e.alvo_id = pa.jogador_id
                                    AND e.efeito = 'INVISIVEL') AS invisivel
                   FROM participacao pa JOIN jogador j ON j.usuario_id = pa.jogador_id
                   JOIN partida pt ON pt.id = pa.partida_id
                   WHERE pa.partida_id = %s""", (magias_suporte.VISAO_EXTRA, p["id"]))
    return [{**r, "efeitos": [{"efeito": "INVISIVEL"}] if r["invisivel"] else []} for r in map(dict, cur.fetchall())]


# ------------------------------------------------------------------ extrair e resumo
def extrair(partida_id: int, jogador_id: int) -> dict:
    """Sai pelo ponto de extração (RN25/RN44 no banco): o loot em risco vira garantido. Se era o
    último no mapa, a sessão termina (o gatilho decide VITORIA)."""
    with transacao() as cur:
        cur.execute("SELECT modo, situacao FROM partida WHERE id = %s FOR UPDATE", (partida_id,))
        p = cur.fetchone()
        if not p or p["situacao"] != "EM_ANDAMENTO":
            raise RegraErro("Esta partida já terminou.")
        if p["modo"] != PVPVE:
            raise RegraErro("Isso só existe no Mapa do Chefe.")
        cur.execute("""SELECT count(*) AS n FROM item WHERE partida_id = %s AND jogador_id = %s
                         AND local IN ('MOCHILA', 'BOLSO')""", (partida_id, jogador_id))
        garantidos = cur.fetchone()["n"]
        cur.execute("""UPDATE participacao SET resultado = 'EXTRAIU' WHERE partida_id = %s AND jogador_id = %s
                       RETURNING jogador_id""", (partida_id, jogador_id))
        if not cur.fetchone():
            raise RegraErro("Você não está nesta partida.")
        cur.execute("SELECT situacao FROM partida WHERE id = %s", (partida_id,))
        situacao = cur.fetchone()["situacao"]
    return {"jogador": jogador_id, "itens_garantidos": garantidos, "situacao": situacao}


def resultado_de(partida_id: int, jogador_id: int) -> Optional[str]:
    linhas = consultar("SELECT resultado FROM participacao WHERE partida_id = %s AND jogador_id = %s",
                       (partida_id, jogador_id))
    return linhas[0]["resultado"] if linhas else None


def resumo(partida_id: int, base: dict, para: Optional[int] = None) -> dict:
    """O ResumoPartida do turno com o que é do PvPvE: grupo, resultado real, abates de jogador e
    quem derrubou. Com `para` (fim parcial de quem saiu), só o grupo dele (a sessão continua)."""
    with transacao() as cur:
        cur.execute("SELECT jogador_id, grupo, resultado FROM participacao WHERE partida_id = %s", (partida_id,))
        saida = {r["jogador_id"]: r for r in cur.fetchall()}
        cur.execute("""SELECT autor_id, count(*) AS n FROM abate_jogador WHERE partida_id = %s
                       GROUP BY autor_id""", (partida_id,))
        abates = {r["autor_id"]: r["n"] for r in cur.fetchall()}
        cur.execute("""SELECT DISTINCT ON (vitima_id) vitima_id, autor_id FROM abate_jogador
                       WHERE partida_id = %s ORDER BY vitima_id, id DESC""", (partida_id,))
        derrubado = {r["vitima_id"]: r["autor_id"] for r in cur.fetchall()}
    jogadores = [{**j, "grupo": saida.get(j["id"], {}).get("grupo"),
                  "resultado": saida.get(j["id"], {}).get("resultado", j.get("resultado")),
                  "abates_jogadores": abates.get(j["id"], 0), "abatido_por": derrubado.get(j["id"])}
                 for j in base["jogadores"]]
    mvp = base.get("mvp")
    if para is not None:
        grupo = saida.get(para, {}).get("grupo")
        jogadores = [j for j in jogadores if j["id"] == para or (grupo is not None and j["grupo"] == grupo)]
        if mvp not in {j["id"] for j in jogadores}:      # a sessão segue: o melhor de outro grupo não sai
            mvp = None
    return {**base, "modo": PVPVE, "mvp": mvp, "jogadores": jogadores}


# ------------------------------------------------------------------ lobby
def sessoes_abertas() -> list[dict]:
    """Sessões em que ainda dá para entrar (rodada ≤ 3 e menos de 12), com os grupos e as vagas."""
    sessoes = consultar("""
        SELECT p.id, p.regiao_id, r.nome AS regiao, j.apelido AS criada_por, p.rodada, p.rodadas_limite,
               p.segundos_turno, count(pa.jogador_id) AS jogadores
        FROM partida p
        JOIN regiao r ON r.id = p.regiao_id
        JOIN jogador j ON j.usuario_id = p.criada_por
        JOIN participacao pa ON pa.partida_id = p.id
        WHERE p.modo = %s AND p.situacao = 'EM_ANDAMENTO' AND p.rodada <= %s
        GROUP BY p.id, r.nome, j.apelido
        HAVING count(pa.jogador_id) < %s
        ORDER BY p.id DESC LIMIT 20""", (PVPVE, RODADAS_ENTRADA, MAX_JOGADORES))
    if not sessoes:
        return []
    membros: dict[int, dict[int, list]] = {}
    for m in consultar("""SELECT pa.partida_id, pa.grupo, j.apelido, pa.classe_id FROM participacao pa
                          JOIN jogador j ON j.usuario_id = pa.jogador_id
                          WHERE pa.partida_id = ANY(%s) ORDER BY pa.grupo, pa.entrou_em""",
                       ([s["id"] for s in sessoes],)):
        membros.setdefault(m["partida_id"], {}).setdefault(m["grupo"], []).append(
            {"apelido": m["apelido"], "classe_id": m["classe_id"]})
    saida = []
    for s in sessoes:
        grupos_ = [{"grupo": g, "jogadores": lista, "vagas": POR_GRUPO - len(lista),
                    "classes_ocupadas": sorted(x["classe_id"] for x in lista)}
                   for g, lista in sorted(membros.get(s["id"], {}).items())]
        grupo_novo = len(grupos_) < MAX_GRUPOS
        # quem entra sem escolher grupo cai num com vaga e sem a classe dele, ou num novo
        livres = [set(g["classes_ocupadas"]) for g in grupos_ if g["vagas"] > 0]
        ocupadas = [] if grupo_novo else sorted(set.intersection(*livres)) if livres else [1, 2, 3, 4]
        saida.append({**s, "modo": PVPVE, "vagas": MAX_JOGADORES - s["jogadores"], "entrada_ate": RODADAS_ENTRADA,
                      "grupos": grupos_, "grupo_novo": grupo_novo, "classes_ocupadas": ocupadas})
    return saida
