"""Expedição na Masmorra (modo MASMORRA): andares procedurais até o chefe e extração por jogador.

Ciclo: criar (gera o andar 1) → explorar, lutar, lootear → descer (o grupo reunido na escada gera
o próximo andar com semente derivada) → … → arena do chefe → extrair no portal. Cada um sai
sozinho: EXTRAIU garante o loot dele, MORREU perde (cai no chão, o "saco"). A partida acaba quando
ninguém mais está EM_JOGO: VITORIA se alguém extraiu, DERROTA se não. A integridade é do banco
(14_masmorra.sql: RN10/RN11/RN17 por modo, RN24, RN25); aqui ficam geração, posições e o chefe.

| Regra (decisão do pacote M) | Como |
|---|---|
| Entrar | só no 1º andar, até 8, num tile livre perto do grupo; o andar ganha reforços para o grupo novo |
| Descer | um jogador de pé NA escada pede; todos os de pé e presentes (não ausentes nem desconectados) a até RAIO_DESCER tiles dela (senão o grupo inteiro recebe o aviso de quem falta); ausentes e desconectados vão junto; caídos longe ficam para trás (morrem); efeitos ruins acabam (fôlego da escada; os buffs descem junto); ações e passos da rodada continuam |
| Caído | vida 0 = caído: o grupo tem a fase seguinte para curá-lo; no fim da próxima fase dos inimigos ele morre. Sem ninguém de pé, morrem todos |
| Extrair | de pé num tile de Extração (andares pares e o portal atrás do chefe, que só abre com ele morto); não gasta ação |
| Escala | quantidade de inimigos (masmorra.py) e vida deles +15% por jogador; chefe +60% por jogador (chefes.py); loot no chão e baús melhoram com a profundidade |
| Chefe 2×2 | UMA linha em `inimigo`, ancorada no canto superior esquerdo (x, y), ocupando x..x+1 × y..y+1: ninguém pisa nesses 4 tiles e o golpe em qualquer um deles acerta (gatilho trg_jogada_0_chefe) |
| Quem sai | vai para uma vaga fora do andar (x 16..23, y 31) com resultado EXTRAIU/MORREU; o cliente não desenha |
| Chefe e efeitos | o chefe sofre veneno/queimadura, mas CONGELADO/ATORDOADO não interrompem a IA dele (chefes.py) |

Protocolo (o que o cliente recebe a mais na masmorra):
- `inicio`: `mapa` = andar atual (16×16, terrenos 7–10), `modo`, `andar`, `andares`.
- `estado.estado` (via complementar): `modo`, `andar`, `andares`, `tamanho` (16), `escada` [x, y] | null,
  `extracoes` [[x, y]…], `extracao_aberta`, `extracao_apos_chefe`, `perigos` [{efeito, rodadas, tiles}];
  cada jogador ganha `resultado` (EM_JOGO | EXTRAIU | MORREU) e `caido` (vida 0, ainda dá para curar);
  cada inimigo traz `vida_maxima` escalada; o chefe (tamanho 2, x/y = canto superior esquerdo) traz
  `enterrado` (esconda o sprite), `vulneravel` (rodadas de dano ×1,5) e `ataque` (nome do golpe telegrafado).
- `mapa {jogador, mapa, andar, andares, regiao_id, modo, deixados}`: o grupo desceu (troque o mapa inteiro).
- `extraido {jogador, itens_garantidos, situacao}`: alguém saiu pelo portal (`fim` vem logo depois se acabou).
- `fase_inimigos.acoes` ganha as ações do chefe (chefes.py: telegrafar, executar/emergir com `atingidos`,
  mover com o caminho do canto, pular, invocar com `novos`, enterrar, poca, gelo, atacar com `ataca`,
  fase, vulneravel), `efeito` com `perigo: [x, y]` (poça/gelo pegou alguém) e `morreu {jogador}`.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, replace
from typing import Mapping, Optional

from . import aliados, chao, chefes, efeitos, grade, magias_ataque, masmorra, spawn
from .banco import RegraErro, consultar, transacao

CLASSICO, MASMORRA = "CLASSICO", "MASMORRA"
TAMANHO_ANDAR = masmorra.TAMANHO
RAIO_DESCER = 3                 # o grupo reunido na sala da escada (8 pessoas não cabem a 1 tile)
VIDA_POR_JOGADOR = 0.15         # inimigos comuns: +15% de vida por jogador além do 1º
# equilíbrio (onda 3): na Tundra, Yeti (25) e Orc Escudeiro (24) são os mais vivos do jogo e o
# 4º andar a mais pesava em dobro; os bots com 2 jogadores morriam no 3º–4º andar (sim_masmorra.py)
VIDA_DA_REGIAO = {4: 0.85}
LOOT_BASE = 2                   # itens soltos no chão do andar: LOOT_BASE + número do andar
DURACAO_GELO = 2                # LENTO do gelo dura 2 para valer na rodada seguinte
SAIU_X, SAIU_Y = 16, 31         # 1ª vaga de quem saiu (o gatilho RN25 escolhe), fora do andar 16×16
TRANSITO_Y = 30                 # linha de passagem ao descer (troca de posições sem bater na RN06)
Posicao = tuple[int, int]


class FaltaChegar(RegraErro):
    """RN26: o grupo desce junto e ainda falta gente perto da escada (a sala avisa o grupo todo)."""


@dataclass(frozen=True)
class Vez:
    """O que a fase dos inimigos precisa saber depois da vez do chefe (gancho de partidas.py)."""
    acoes: list
    livres: set
    ignorar: frozenset          # ids que a IA comum (ia.py) não move: os chefes
    tamanho: int


def e_masmorra(p: Mapping) -> bool:
    return p.get("modo") == MASMORRA


def semente_do_andar(semente: int, numero: int) -> int:
    """Semente do andar `numero` derivada da do andar anterior (a expedição inteira é reproduzível)."""
    return random.Random(f"andar:{semente}:{numero}").randrange(1, 2 ** 31)


def escala_vida(jogadores: int, regiao: int = 0) -> float:
    grupo = 1 + VIDA_POR_JOGADOR * (max(1, min(masmorra.MAX_JOGADORES, jogadores)) - 1)
    return grupo * VIDA_DA_REGIAO.get(regiao, 1.0)


# ------------------------------------------------------------------ leitura do andar
def _andar(cur, p: Mapping) -> dict:
    cur.execute("SELECT * FROM andar WHERE partida_id = %s AND numero = %s", (p["id"], p["andar"]))
    return cur.fetchone()


def _chao(cur, p: Mapping) -> set[Posicao]:
    """Tiles transitáveis do andar atual (piso, escada, extração)."""
    cur.execute("""SELECT t.x, t.y FROM andar_tile t JOIN terreno te ON te.id = t.terreno_id AND te.transitavel
                   WHERE t.partida_id = %s AND t.numero = %s""", (p["id"], p["andar"]))
    return {(r["x"], r["y"]) for r in cur.fetchall()}


def _corpos_grandes(cur, partida_id: int) -> set[Posicao]:
    """Os tiles ocupados pelos inimigos 2×2 vivos (o canto já bloqueia por ser a posição do inimigo)."""
    cur.execute("""SELECT i.x, i.y, t.tamanho FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                   WHERE i.partida_id = %s AND i.vida_atual > 0 AND t.tamanho > 1""", (partida_id,))
    return {p for r in cur.fetchall() for p in chefes.corpo((r["x"], r["y"]), r["tamanho"])}


def transitaveis(cur, p: Mapping) -> set[Posicao]:
    """Onde jogadores e inimigos comuns podem pisar: o chão do andar menos o corpo dos chefes."""
    return _chao(cur, p) - _corpos_grandes(cur, p["id"])


def _especiais(cur, p: Mapping) -> tuple[Optional[Posicao], list[Posicao]]:
    cur.execute("""SELECT x, y, terreno_id FROM andar_tile WHERE partida_id = %s AND numero = %s
                     AND terreno_id IN (%s, %s) ORDER BY y, x""",
                (p["id"], p["andar"], masmorra.ESCADA, masmorra.EXTRACAO))
    linhas = cur.fetchall()
    escada = next(((r["x"], r["y"]) for r in linhas if r["terreno_id"] == masmorra.ESCADA), None)
    return escada, [(r["x"], r["y"]) for r in linhas if r["terreno_id"] == masmorra.EXTRACAO]


def mapa_atual(partida_id: int) -> Optional[list[list[int]]]:
    """Terreno do andar atual em linhas [y][x]; None se a partida não é de masmorra."""
    linhas = consultar("""SELECT a.largura, a.altura, t.x, t.y, t.terreno_id
                          FROM partida p JOIN andar a ON a.partida_id = p.id AND a.numero = p.andar
                          JOIN andar_tile t ON t.partida_id = a.partida_id AND t.numero = a.numero
                          WHERE p.id = %s AND p.modo = %s""", (partida_id, MASMORRA))
    if not linhas:
        return None
    mapa = [[masmorra.PAREDE] * linhas[0]["largura"] for _ in range(linhas[0]["altura"])]
    for t in linhas:
        mapa[t["y"]][t["x"]] = t["terreno_id"]
    return mapa


# ------------------------------------------------------------------ geração e povoamento
def _gerar(cur, partida_id: int, regiao: int, numero: int, total: int, semente: int, jogadores: int,
           rodada: int) -> masmorra.Andar:
    """Gera o andar, grava andar/andar_tile e faz dele o andar atual da partida."""
    plano = masmorra.gerar_andar(regiao, numero, total, semente, jogadores)
    cur.execute("""INSERT INTO andar (partida_id, numero, semente, largura, altura, jogadores, grupo, rodada_inicio)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (partida_id, numero, semente, TAMANHO_ANDAR, TAMANHO_ANDAR, plano.jogadores, plano.jogadores, rodada))
    xs, ys, terrenos = zip(*plano.tiles())
    cur.execute("""INSERT INTO andar_tile (partida_id, numero, x, y, terreno_id)
                   SELECT %s, %s, u.x, u.y, u.t
                   FROM unnest(%s::smallint[], %s::smallint[], %s::smallint[]) AS u (x, y, t)""",
                (partida_id, numero, list(xs), list(ys), list(terrenos)))
    cur.execute("UPDATE partida SET andar = %s WHERE id = %s", (numero, partida_id))
    return plano


def _inserir_inimigo(cur, partida_id: int, tipo: int, x: int, y: int, fator: float) -> dict:
    """Inimigo com a vida escalada pelo grupo; quem é de EMBOSCADA nasce oculto."""
    cur.execute("""
        WITH novo AS (
            INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual, vida_max, oculto)
            SELECT %s, t.id, %s, %s, v.vida, v.vida, t.arquetipo = 'EMBOSCADA'
            FROM tipo_inimigo t, LATERAL (SELECT greatest(1, round(t.vida_maxima * %s))::smallint AS vida) v
            WHERE t.id = %s
            RETURNING id, tipo_inimigo_id, x, y, oculto)
        SELECT n.id, n.tipo_inimigo_id AS tipo, t.nome, n.x, n.y, n.oculto
        FROM novo n JOIN tipo_inimigo t ON t.id = n.tipo_inimigo_id""", (partida_id, x, y, fator, tipo))
    return dict(cur.fetchone())


def _inserir_chefe(cur, partida_id: int, plano: masmorra.ChefePlano, jogadores: int) -> int:
    vida = chefes.vida_chefe(plano.tipo, jogadores)
    cur.execute("""INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual, vida_max)
                   VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""", (partida_id, plano.tipo, plano.x, plano.y, vida, vida))
    chefe_id = cur.fetchone()["id"]
    estado = chefes.estado_inicial(chefe_id, plano.tipo, (plano.x, plano.y), jogadores)
    cur.execute("UPDATE inimigo SET estado_chefe = %s::jsonb WHERE id = %s", (json.dumps(estado.para_dict()), chefe_id))
    return chefe_id


def _povoar(cur, partida_id: int, plano: masmorra.Andar, jogadores: int) -> None:
    fator = escala_vida(jogadores, plano.regiao_id)
    for ini in plano.inimigos:
        _inserir_inimigo(cur, partida_id, ini.tipo, ini.x, ini.y, fator)
    if plano.chefe:
        _inserir_chefe(cur, partida_id, plano.chefe, jogadores)
    for b in plano.baus:
        cur.execute("INSERT INTO bau_mapa (partida_id, x, y, raridade) VALUES (%s, %s, %s, %s)",
                    (partida_id, b.x, b.y, b.raridade))
    _soltar_loot(cur, partida_id, plano)


def _tabela_raridade(cur) -> dict[str, list[tuple[int, int, int, int]]]:
    cur.execute("SELECT raridade, carta_id, peso, qtd_min, qtd_max FROM drop_raridade ORDER BY raridade, carta_id")
    tabela: dict[str, list[tuple[int, int, int, int]]] = {}
    for r in cur.fetchall():
        tabela.setdefault(r["raridade"], []).append((r["carta_id"], r["peso"], r["qtd_min"], r["qtd_max"]))
    return tabela


def lugares_de_loot(plano: masmorra.Andar) -> list[Posicao]:
    """Onde o loot solto do andar cai: piso das salas (menos a de entrada), longe de tudo e entre si.
    A quantidade e a raridade sobem com a profundidade; a arena não tem (baús e chefe bastam)."""
    if plano.final:
        return []
    rnd = random.Random(f"loot:{plano.semente}:{plano.regiao_id}:{plano.numero}")
    ocupados = ({(i.x, i.y) for i in plano.inimigos} | {(b.x, b.y) for b in plano.baus} | set(plano.inicio)
                | set(plano.extracao) | ({plano.escada} if plano.escada else set()))
    candidatos = sorted({p for s in plano.salas if s.papel != "ENTRADA" for p in s.tiles()
                         if plano.terreno_em(p) == masmorra.PISO and p not in ocupados})
    rnd.shuffle(candidatos)
    escolhidos: list[Posicao] = []
    for p in candidatos:
        if len(escolhidos) == LOOT_BASE + plano.numero:
            break
        if all(grade.distancia(p, q) >= 3 for q in escolhidos):
            escolhidos.append(p)
    return escolhidos


def _soltar_loot(cur, partida_id: int, plano: masmorra.Andar) -> None:
    lugares = lugares_de_loot(plano)
    if not lugares:
        return
    tabela = _tabela_raridade(cur)
    rnd = random.Random(f"loot-itens:{plano.semente}:{plano.numero}")
    for x, y in lugares:
        raridade = masmorra.raridade_bau(rnd, plano.regiao_id, plano.numero, plano.total)
        for carta, quantidade in spawn.sortear_bau(raridade, tabela.get(raridade, []), rnd)[:1]:
            chao.soltar(cur, partida_id, carta, quantidade, x, y)


def _passos_da_classe(cur, classe_id: int) -> int:
    cur.execute("SELECT passos FROM classe WHERE id = %s", (classe_id,))
    linha = cur.fetchone()
    if not linha:
        raise RegraErro("Classe inexistente.")
    return linha["passos"]


# ------------------------------------------------------------------ criar e entrar
def criar(jogador_id: int, regiao_id: int, classe_id: int, semente: Optional[int] = None) -> int:
    """Nova expedição: andar 1 gerado e povoado, criador na 1ª vaga da sala de entrada."""
    if regiao_id not in masmorra.ANDARES_POR_REGIAO:
        raise RegraErro("Essa região não tem masmorra.")
    total = masmorra.total_andares(regiao_id)
    semente = semente if semente is not None else random.randrange(1, 2 ** 31)
    with transacao() as cur:
        cur.execute("""INSERT INTO partida (regiao_id, criada_por, modo, andar, andares)
                       VALUES (%s, %s, %s, 1, %s) RETURNING id""", (regiao_id, jogador_id, MASMORRA, total))
        partida_id = cur.fetchone()["id"]
        plano = _gerar(cur, partida_id, regiao_id, 1, total, semente, 1, 1)
        x, y = plano.inicio[0]
        cur.execute("""INSERT INTO participacao (partida_id, jogador_id, x, y, classe_id, passos, desconectado_desde)
                       VALUES (%s, %s, %s, %s, %s, %s, now())""",
                    (partida_id, jogador_id, x, y, classe_id, _passos_da_classe(cur, classe_id)))
        _povoar(cur, partida_id, plano, 1)
    return partida_id


def _ocupados(cur, partida_id: int) -> set[Posicao]:
    cur.execute("""SELECT x, y FROM participacao WHERE partida_id = %(p)s
                   UNION SELECT x, y FROM inimigo WHERE partida_id = %(p)s
                   UNION SELECT x, y FROM bau_mapa WHERE partida_id = %(p)s""", {"p": partida_id})
    return {(r["x"], r["y"]) for r in cur.fetchall()}


def entrar(cur, jogador_id: int, p: Mapping, classe_id: int) -> None:
    """Entra perto do grupo (dentro da transação de partidas.entrar). RN10/RN11/RN17 no banco."""
    livres = transitaveis(cur, p)
    cur.execute("""SELECT x, y FROM participacao WHERE partida_id = %s AND resultado = 'EM_JOGO'
                   ORDER BY entrou_em""", (p["id"],))
    aliados = [(r["x"], r["y"]) for r in cur.fetchall()]
    ocupado = _ocupados(cur, p["id"])
    destino = grade.caminho(aliados[0], [q for q in livres if q not in ocupado], lambda q: q in livres,
                            tamanho=TAMANHO_ANDAR) if aliados else None
    if not destino:
        raise RegraErro("Não há espaço livre perto do grupo.")
    x, y = destino[-1]
    cur.execute("""INSERT INTO participacao (partida_id, jogador_id, x, y, classe_id, passos, desconectado_desde)
                   VALUES (%s, %s, %s, %s, %s, %s, now())""",
                (p["id"], jogador_id, x, y, classe_id, _passos_da_classe(cur, classe_id)))
    _reforcar(cur, p)


def _reforcar(cur, p: Mapping) -> list[dict]:
    """O grupo cresceu: o andar ganha os inimigos que faltam para o tamanho novo, longe de todos."""
    andar = _andar(cur, p)
    cur.execute("SELECT x, y FROM participacao WHERE partida_id = %s AND resultado = 'EM_JOGO'", (p["id"],))
    jogadores = [(r["x"], r["y"]) for r in cur.fetchall()]
    n = min(len(jogadores), masmorra.MAX_JOGADORES)
    if p["andar"] >= p["andares"] or n <= andar["grupo"]:
        return []
    falta = (masmorra.quantidade_inimigos(p["regiao_id"], p["andar"], n)
             - masmorra.quantidade_inimigos(p["regiao_id"], p["andar"], andar["grupo"]))
    rnd = random.Random(f"reforco:{andar['semente']}:{n}")
    ocupado = _ocupados(cur, p["id"])
    candidatos = sorted(q for q in transitaveis(cur, p) if q not in ocupado
                        and min(grade.distancia(q, j) for j in jogadores) >= masmorra.DIST_SEGURA)
    rnd.shuffle(candidatos)
    novos: list[dict] = []
    for q in candidatos:
        if len(novos) >= falta:
            break
        if all(grade.distancia(q, (o["x"], o["y"])) >= 2 for o in novos):
            tipo = masmorra.sortear_tipo(rnd, p["regiao_id"], p["andar"])
            novos.append(_inserir_inimigo(cur, p["id"], tipo, q[0], q[1], escala_vida(n, p["regiao_id"])))
    cur.execute("UPDATE andar SET grupo = %s WHERE partida_id = %s AND numero = %s", (n, p["id"], p["andar"]))
    return novos


# ------------------------------------------------------------------ estado para o cliente
def complementar(estado: dict) -> dict:
    """Acrescenta ao estado o que é da masmorra: modo, andar, escada, extrações, perigos, resultado
    de cada jogador e o estado do chefe. Na partida clássica só acrescenta o modo."""
    linhas = consultar("SELECT id, modo, andar, andares, rodada FROM partida WHERE id = %s", (estado["id"],))
    if not linhas or linhas[0]["modo"] != MASMORRA:
        return {**estado, "modo": linhas[0]["modo"] if linhas else CLASSICO}
    p = linhas[0]
    with transacao() as cur:
        escada, extracoes = _especiais(cur, p)
        cur.execute("SELECT x, y, efeito, rodadas FROM tile_perigo WHERE partida_id = %s ORDER BY efeito, rodadas, y, x",
                    (p["id"],))
        perigos = _agrupar_perigos(cur.fetchall())
        cur.execute("SELECT jogador_id, resultado, caiu_rodada FROM participacao WHERE partida_id = %s", (p["id"],))
        saida = {r["jogador_id"]: r for r in cur.fetchall()}
        cur.execute("""SELECT id, vida_max, estado_chefe, vida_atual FROM inimigo
                       WHERE partida_id = %s AND (vida_max IS NOT NULL OR estado_chefe IS NOT NULL)""", (p["id"],))
        extras = {r["id"]: r for r in cur.fetchall()}
    chefe_vivo = any(e["estado_chefe"] is not None and e["vida_atual"] > 0 for e in extras.values())
    final = p["andar"] == p["andares"]
    jogadores = [{**j, "resultado": saida.get(j["id"], {}).get("resultado", "EM_JOGO"),
                  "caido": j["vida"] == 0 and saida.get(j["id"], {}).get("resultado") == "EM_JOGO"}
                 for j in estado["jogadores"]]
    return {**estado, "modo": MASMORRA, "andar": p["andar"], "andares": p["andares"], "tamanho": TAMANHO_ANDAR,
            "escada": list(escada) if escada else None, "extracoes": [list(e) for e in extracoes],
            "extracao_apos_chefe": final, "extracao_aberta": bool(extracoes) and not (final and chefe_vivo),
            "perigos": perigos, "jogadores": jogadores,
            "inimigos": [_inimigo_com_extras(i, extras.get(i["id"])) for i in estado["inimigos"]]}


def _agrupar_perigos(linhas) -> list[dict]:
    grupos: dict[tuple[str, int], list] = {}
    for r in linhas:
        grupos.setdefault((r["efeito"], r["rodadas"]), []).append([r["x"], r["y"]])
    return [{"efeito": e, "rodadas": n, "tiles": tiles} for (e, n), tiles in grupos.items()]


def _inimigo_com_extras(inimigo: dict, extra: Optional[dict]) -> dict:
    if not extra:
        return inimigo
    novo = {**inimigo, "vida_maxima": extra["vida_max"] or inimigo["vida_maxima"]}
    est = extra["estado_chefe"]
    if est:
        tel = est.get("telegrafia")
        novo.update(enterrado=bool(est.get("enterrado")), vulneravel=int(est.get("vulneravel") or 0),
                    ataque=tel["ataque"] if tel else None)
    return novo


# ------------------------------------------------------------------ fase dos inimigos (ganchos)
def vez_do_chefe(cur, p: Mapping, livres: set) -> Vez:
    """Antes da IA comum: perigos do chão pegam quem está em cima e passam uma rodada; cada chefe
    vivo age (chefes.py). Devolve os tiles livres já com o chefe na posição nova."""
    if not e_masmorra(p):
        return Vez([], livres, frozenset(), grade.TAMANHO)
    acoes = _tique_perigos(cur, p)
    cur.execute("""SELECT id, x, y, vida_atual, estado_chefe FROM inimigo
                   WHERE partida_id = %s AND estado_chefe IS NOT NULL ORDER BY id""", (p["id"],))
    lista = [dict(r) for r in cur.fetchall()]
    if any(c["vida_atual"] > 0 for c in lista):
        andar = _andar(cur, p)
        for c in lista:
            if c["vida_atual"] > 0:
                acoes += _agir_chefe(cur, p, c, andar)
    return Vez(acoes, transitaveis(cur, p), frozenset(c["id"] for c in lista), TAMANHO_ANDAR)


def _tique_perigos(cur, p: Mapping) -> list[dict]:
    """Os perigos dos chefes (o chão mágico das magias é de magias_ataque.tique_perigos)."""
    cur.execute("""SELECT pa.jogador_id, pa.vida, tp.efeito, tp.duracao, tp.x, tp.y
                   FROM tile_perigo tp
                   JOIN participacao pa ON pa.partida_id = tp.partida_id AND pa.x = tp.x AND pa.y = tp.y
                   WHERE tp.partida_id = %s AND NOT tp.magia AND pa.vida > 0 AND pa.resultado = 'EM_JOGO'
                   ORDER BY pa.jogador_id, tp.efeito""", (p["id"],))
    relato = []
    for r in cur.fetchall():
        efeitos.aplicar(cur, p["id"], efeitos.JOGADOR, r["jogador_id"], r["efeito"], r["duracao"])
        relato.append({"tipo": "efeito", "inimigo_id": None, "caminho": [], "alvo_tipo": efeitos.JOGADOR,
                       "alvo_id": r["jogador_id"], "efeito": r["efeito"], "dano": 0, "vida": r["vida"],
                       "perigo": [r["x"], r["y"]]})
    cur.execute("DELETE FROM tile_perigo WHERE partida_id = %s AND NOT magia AND rodadas <= 1", (p["id"],))
    cur.execute("UPDATE tile_perigo SET rodadas = rodadas - 1 WHERE partida_id = %s AND NOT magia", (p["id"],))
    return relato


def situacao_do_chefe(cur, p: Mapping, chefe: dict, andar: dict) -> chefes.Situacao:
    """Monta a entrada de chefes.planejar a partir do banco (posição e vida mandam sobre o jsonb)."""
    est = chefes.EstadoChefe.de_dict(chefe["estado_chefe"])
    est = replace(est, id=chefe["id"], pos=(chefe["x"], chefe["y"]), vida=chefe["vida_atual"])
    cur.execute("""SELECT jogador_id, x, y, vida FROM participacao
                   WHERE partida_id = %s AND resultado = 'EM_JOGO' ORDER BY jogador_id""", (p["id"],))
    gente = cur.fetchall()
    cur.execute("SELECT x, y, vida_atual FROM inimigo WHERE partida_id = %s AND id <> %s", (p["id"], chefe["id"]))
    outros = cur.fetchall()
    # corpos e caídos também bloqueiam o passo e a invocação (a RN06 vale para eles); a muralha e o
    # lobo espiritual também (o goblin invocado não nasce em cima dele)
    ocupados = ({(r["x"], r["y"]) for r in outros} | {(r["x"], r["y"]) for r in gente if r["vida"] == 0}
                | magias_ataque.muralhas(cur, p["id"]) | aliados.ocupados(cur, p["id"]))
    invisiveis, preso = efeitos_contra_o_chefe(cur, p["id"], chefe["id"])
    return chefes.Situacao(
        est, alvos_do_chefe(gente, invisiveis),
        frozenset(_chao(cur, p)), rodada=p["rodada"] - andar["rodada_inicio"] + 1, semente=andar["semente"],
        ocupados=frozenset(ocupados), invocados_vivos=sum(1 for r in outros if r["vida_atual"] > 0), preso=preso)


def efeitos_contra_o_chefe(cur, partida_id: int, chefe_id: int) -> tuple[set[int], bool]:
    """(jogadores com o Manto — o chefe não mira neles —, o chefe está preso pelas Raízes?)."""
    cur.execute("""SELECT alvo_tipo, alvo_id, efeito FROM efeito_ativo
                   WHERE partida_id = %s AND ((alvo_tipo = %s AND efeito = 'INVISIVEL')
                                              OR (alvo_tipo = %s AND alvo_id = %s AND efeito = 'PRESO'))""",
                (partida_id, efeitos.JOGADOR, efeitos.INIMIGO, chefe_id))
    linhas = cur.fetchall()
    return ({r["alvo_id"] for r in linhas if r["alvo_tipo"] == efeitos.JOGADOR},
            any(r["alvo_tipo"] == efeitos.INIMIGO for r in linhas))


def alvos_do_chefe(gente, invisiveis: set[int], filtro=lambda pos: True) -> tuple[chefes.JogadorAlvo, ...]:
    """Os jogadores de pé como alvos do chefe; quem tem o Manto vai marcado (não é mirado, mas a
    área já marcada o pega)."""
    return tuple(chefes.JogadorAlvo(r["jogador_id"], (r["x"], r["y"]), r["vida"], r["jogador_id"] in invisiveis)
                 for r in gente if r["vida"] > 0 and filtro((r["x"], r["y"])))


def _agir_chefe(cur, p: Mapping, chefe: dict, andar: dict) -> list[dict]:
    return agir_chefe(cur, p, chefe["id"], situacao_do_chefe(cur, p, chefe, andar))


def agir_chefe(cur, p: Mapping, chefe_id: int, situacao: chefes.Situacao) -> list[dict]:
    """A vez de um chefe (chefes.planejar): aplica dano/efeitos e grava o estado novo. Serve à
    masmorra e ao Dragão do Mapa do Chefe (motor/pvpve.py), cada um com a sua Situacao."""
    plano = chefes.planejar(situacao)
    relato = plano.para_dicts()
    for acao, item in zip(plano.acoes, relato):
        item.setdefault("caminho", [])
        aplicar = _APLICAR_CHEFE.get(acao.tipo)
        if aplicar:
            aplicar(cur, p, acao, item)
    novo = plano.estado
    tel = novo.telegrafia
    cur.execute("""UPDATE inimigo SET x = %s, y = %s, fase = %s, estado_chefe = %s::jsonb, telegrafia = %s::jsonb
                   WHERE id = %s""",
                (novo.pos[0], novo.pos[1], novo.fase, json.dumps(novo.para_dict()),
                 json.dumps(_telegrafia_cliente(tel)) if tel else None, chefe_id))
    return relato


def _telegrafia_cliente(tel: chefes.Telegrafia) -> dict:
    """No formato de inimigo.telegrafia (pacote D) para o cliente marcar os tiles; `tipo` = ataque."""
    return {"tipo": tel.ataque, "ataque": tel.ataque, "tiles": [list(t) for t in tel.tiles], "dano": tel.dano,
            "efeito": tel.efeito, "efeito_duracao": tel.efeito_duracao,
            "destino": list(tel.destino) if tel.destino else None}


def _ferir(cur, partida_id: int, jogador_id: int, dano: int, efeito: Optional[str], duracao: int) -> dict:
    """Escudo absorve antes da vida; o efeito do golpe só pega se passou do escudo (como no pacote D)."""
    cur.execute("SELECT vida FROM participacao WHERE partida_id = %s AND jogador_id = %s FOR UPDATE",
                (partida_id, jogador_id))
    antes = cur.fetchone()["vida"]
    cur.execute("""UPDATE participacao
                   SET escudo = GREATEST(escudo - %s, 0),
                       vida   = GREATEST(vida - GREATEST(%s - escudo, 0), 0)
                   WHERE partida_id = %s AND jogador_id = %s AND vida > 0
                   RETURNING vida, escudo""", (dano, dano, partida_id, jogador_id))
    depois = cur.fetchone()
    if not depois:
        return {"jogador": jogador_id, "vida": 0, "escudo": 0}
    if efeito and duracao and 0 < depois["vida"] < antes:
        efeitos.aplicar(cur, partida_id, efeitos.JOGADOR, jogador_id, efeito, duracao)
    return {"jogador": jogador_id, "vida": depois["vida"], "escudo": depois["escudo"]}


def _aplicar_golpe_forte(cur, p: Mapping, acao, item: dict) -> None:
    item["atingidos"] = [_ferir(cur, p["id"], a.jogador_id, a.dano, acao.efeito, acao.efeito_duracao)
                         for a in acao.acertos]


def _aplicar_atacar(cur, p: Mapping, acao: chefes.Atacar, item: dict) -> None:
    ferido = _ferir(cur, p["id"], acao.jogador_id, acao.dano, acao.efeito, acao.efeito_duracao)
    item.update(ataca=acao.jogador_id, vida=ferido["vida"], escudo=ferido["escudo"], distancia=1)


def _aplicar_invocar(cur, p: Mapping, acao: chefes.Invocar, item: dict) -> None:
    cur.execute("SELECT count(*) AS n FROM participacao WHERE partida_id = %s AND resultado = 'EM_JOGO'", (p["id"],))
    fator = escala_vida(cur.fetchone()["n"], p["regiao_id"])
    novos = [_inserir_inimigo(cur, p["id"], acao.tipo_inimigo, x, y, fator) for x, y in acao.posicoes]
    item["novos"] = [{k: n[k] for k in ("id", "tipo", "nome", "x", "y")} for n in novos if not n["oculto"]]


def _aplicar_perigo(cur, p: Mapping, acao, item: dict) -> None:
    duracao = DURACAO_GELO if acao.tipo == "gelo" else max(1, acao.efeito_duracao)
    if not acao.tiles:
        return
    xs, ys = zip(*acao.tiles)
    cur.execute("""INSERT INTO tile_perigo (partida_id, x, y, efeito, rodadas, duracao)
                   SELECT %s, u.x, u.y, %s, %s, %s FROM unnest(%s::smallint[], %s::smallint[]) AS u (x, y)
                   ON CONFLICT (partida_id, x, y, efeito) DO UPDATE
                       SET rodadas = greatest(tile_perigo.rodadas, EXCLUDED.rodadas),
                           duracao = greatest(tile_perigo.duracao, EXCLUDED.duracao)""",
                (p["id"], acao.efeito, min(9, max(1, acao.rodadas)), min(5, duracao), list(xs), list(ys)))


_APLICAR_CHEFE = {"executar": _aplicar_golpe_forte, "emergir": _aplicar_golpe_forte, "atacar": _aplicar_atacar,
                  "invocar": _aplicar_invocar, "poca": _aplicar_perigo, "gelo": _aplicar_perigo}


def fim_da_fase(cur, p: Mapping) -> list[dict]:
    """Depois da IA: quem caiu numa fase anterior e ninguém levantou morre (perde o loot em risco);
    sem ninguém de pé, morrem todos. Quem caiu agora ganha a próxima fase para ser curado."""
    if not e_masmorra(p):
        return []
    cur.execute("""UPDATE participacao SET caiu_rodada = %s
                   WHERE partida_id = %s AND resultado = 'EM_JOGO' AND vida = 0 AND caiu_rodada IS NULL""",
                (p["rodada"], p["id"]))
    cur.execute("""UPDATE participacao pa SET resultado = 'MORREU'
                   WHERE pa.partida_id = %(p)s AND pa.resultado = 'EM_JOGO' AND pa.vida = 0
                     AND (pa.caiu_rodada < %(r)s
                          OR NOT EXISTS (SELECT 1 FROM participacao o WHERE o.partida_id = %(p)s
                                           AND o.resultado = 'EM_JOGO' AND o.vida > 0))
                   RETURNING pa.jogador_id""", {"p": p["id"], "r": p["rodada"]})
    return [{"tipo": "morreu", "inimigo_id": None, "caminho": [], "jogador": r["jogador_id"]}
            for r in sorted(cur.fetchall(), key=lambda r: r["jogador_id"])]


# ------------------------------------------------------------------ descer e extrair
def _partida_masmorra(cur, partida_id: int) -> dict:
    cur.execute("SELECT * FROM partida WHERE id = %s FOR UPDATE", (partida_id,))
    p = cur.fetchone()
    if not p or p["situacao"] != "EM_ANDAMENTO":
        raise RegraErro("Esta partida já terminou.")
    if p["modo"] != MASMORRA:
        raise RegraErro("Isso só existe na masmorra.")
    return dict(p)


def descer(partida_id: int, jogador_id: int) -> dict:
    """O grupo desce junto (regras no topo do módulo). Devolve a mensagem `mapa` do andar novo."""
    with transacao() as cur:
        p = _partida_masmorra(cur, partida_id)
        if p["fase"] != "JOGADORES":
            raise RegraErro("Agora é a vez dos inimigos.")
        if p["andar"] >= p["andares"]:
            raise RegraErro("RN26: este é o último andar: derrote o chefe e saia pelo portal.")
        cur.execute("""SELECT pa.jogador_id, pa.x, pa.y, pa.vida, pa.desconectado_desde IS NOT NULL OR pa.ausente AS ausente,
                              j.apelido
                       FROM participacao pa JOIN jogador j ON j.usuario_id = pa.jogador_id
                       WHERE pa.partida_id = %s AND pa.resultado = 'EM_JOGO' ORDER BY pa.entrou_em""", (partida_id,))
        grupo = [dict(r) for r in cur.fetchall()]
        eu = next((g for g in grupo if g["jogador_id"] == jogador_id), None)
        if not eu or eu["vida"] == 0:
            raise RegraErro("RN26: só quem está de pé na expedição pode descer.")
        escada, _ = _especiais(cur, p)
        if (eu["x"], eu["y"]) != escada:
            raise RegraErro("RN26: fique em cima da escada para descer.")
        perto = {g["jogador_id"]: grade.distancia((g["x"], g["y"]), escada) <= RAIO_DESCER for g in grupo}
        longe = [g["apelido"] for g in grupo if g["vida"] > 0 and not g["ausente"] and not perto[g["jogador_id"]]]
        if longe:
            raise FaltaChegar(f"RN26: o grupo desce junto; falta chegar perto da escada: {', '.join(longe)}.")
        deixados = [g["jogador_id"] for g in grupo if g["vida"] == 0 and not perto[g["jogador_id"]]]
        if deixados:                      # caído longe da escada fica para trás
            cur.execute("""UPDATE participacao SET resultado = 'MORREU'
                           WHERE partida_id = %s AND jogador_id = ANY(%s)""", (partida_id, deixados))
        vao = [g["jogador_id"] for g in grupo if g["jogador_id"] not in deixados]
        semente = semente_do_andar(_andar(cur, p)["semente"], p["andar"] + 1)
        _limpar_andar(cur, partida_id)
        plano = _gerar(cur, partida_id, p["regiao_id"], p["andar"] + 1, p["andares"], semente, len(vao), p["rodada"])
        _teleportar(cur, partida_id, vao, _vagas(plano, len(vao)))
        _povoar(cur, partida_id, plano, len(vao))
    return {"mapa": [list(linha) for linha in plano.terreno], "andar": plano.numero, "andares": plano.total,
            "regiao_id": plano.regiao_id, "modo": MASMORRA, "deixados": deixados}


def _limpar_andar(cur, partida_id: int) -> None:
    """O andar de cima fica para trás: inimigos (e corpos), baús, chão, perigos e os efeitos ruins
    (o fôlego da escada). Os buffs que o jogador acabou de gastar (Óleo, Força, Espelho, Manto…)
    descem com ele."""
    cur.execute("""DELETE FROM efeito_ativo WHERE partida_id = %s
                     AND (alvo_tipo <> %s OR efeito = ANY(%s))""",
                (partida_id, efeitos.JOGADOR, list(efeitos.NEGATIVOS)))
    cur.execute("DELETE FROM inimigo WHERE partida_id = %s", (partida_id,))
    cur.execute("DELETE FROM bau_mapa WHERE partida_id = %s", (partida_id,))
    cur.execute("DELETE FROM item WHERE partida_id = %s AND local = 'CHAO'", (partida_id,))
    cur.execute("DELETE FROM tile_perigo WHERE partida_id = %s", (partida_id,))


def _vagas(plano: masmorra.Andar, n: int) -> list[Posicao]:
    """As vagas da sala de entrada; se faltar (não deveria), as mais perto da entrada que estão livres."""
    vagas = list(plano.inicio[:n])
    if len(vagas) < n:
        tomados = set(vagas) | {(i.x, i.y) for i in plano.inimigos} | {(b.x, b.y) for b in plano.baus}
        if plano.chefe:
            tomados |= set(plano.chefe.tiles())
        livres = sorted((q for q in masmorra.alcancaveis(plano.terreno, plano.entrada) if q not in tomados),
                        key=lambda q: (grade.distancia(q, plano.entrada), q[1], q[0]))
        vagas += livres[:n - len(vagas)]
    return vagas


def _teleportar(cur, partida_id: int, jogadores: list[int], vagas: list[Posicao]) -> None:
    # duas passadas: as posições novas podem coincidir com as antigas de outro (RN06 não é adiável)
    for i, jogador in enumerate(jogadores):
        cur.execute("UPDATE participacao SET x = %s, y = %s WHERE partida_id = %s AND jogador_id = %s",
                    (SAIU_X + i, TRANSITO_Y, partida_id, jogador))
    for jogador, (x, y) in zip(jogadores, vagas):
        cur.execute("UPDATE participacao SET x = %s, y = %s WHERE partida_id = %s AND jogador_id = %s",
                    (x, y, partida_id, jogador))


def extrair(partida_id: int, jogador_id: int) -> dict:
    """Sai da masmorra no portal: o loot em risco dele vira garantido (RN25 no banco valida o tile,
    o chefe e a vez). Se era o último EM_JOGO, a partida termina (o gatilho decide VITORIA)."""
    with transacao() as cur:
        _partida_masmorra(cur, partida_id)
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
