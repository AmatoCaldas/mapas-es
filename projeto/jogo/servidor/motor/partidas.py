"""Lobby, estado e ações de uma partida.

As regras de jogada (posse, alcance, alvo, fase, ações, bônus de classe) são dos gatilhos
do banco. Aqui ficam só as partes que o E1 deixou para o servidor: spawn, caminho do
movimento, coleta ao pisar, IA dos inimigos e a virada de rodada.
"""
from __future__ import annotations

import json
import random
from typing import Iterable

from . import aliados, chao, efeitos, expedicao, golpes, grade, ia, magias_ataque, magias_suporte, mochila, pvpve, spawn, turno
from .banco import RegraErro, consultar, transacao

PASSOS_PADRAO = 3
ACOES_POR_RODADA = 2


# ------------------------------------------------------------------ catálogo
def classes() -> list[dict]:
    return consultar("""SELECT id, nome, descricao, passos, categoria_bonus, bonus_efeito, bonus_alcance
                        FROM classe ORDER BY id""")


def regioes() -> list[dict]:
    return consultar("SELECT id, nome, descricao FROM regiao ORDER BY id")


def mapa(regiao_id: int, partida_id: int | None = None) -> list[list[int]]:
    """Terreno de cada tile, como linhas [y][x]. Na masmorra, o andar atual da partida (16×16)."""
    andar = expedicao.mapa_atual(partida_id) if partida_id is not None else None   # gancho da masmorra
    if andar is not None:
        return andar
    grade_ = [[1] * grade.TAMANHO for _ in range(grade.TAMANHO)]
    for t in consultar("SELECT x, y, terreno_id FROM tile WHERE regiao_id = %s", (regiao_id,)):
        grade_[t["y"]][t["x"]] = t["terreno_id"]
    return pvpve.com_extracoes(grade_, partida_id) if partida_id is not None else grade_   # gancho do PvPvE


# ------------------------------------------------------------------ lobby
def partida_atual(jogador_id: int) -> int | None:
    linhas = consultar("""
        SELECT p.id FROM participacao pa JOIN partida p ON p.id = pa.partida_id
        WHERE pa.jogador_id = %s AND p.situacao = 'EM_ANDAMENTO'
          AND pa.resultado = 'EM_JOGO'      -- extraiu/morreu: já está livre (RN11 do 18_correcoes.sql)
          AND pa.classe_id IS NOT NULL      -- só partidas do jogo (a carga histórica não tem classe)
        ORDER BY p.id DESC LIMIT 1""", (jogador_id,))
    return linhas[0]["id"] if linhas else None


def abertas() -> list[dict]:
    return consultar("""
        SELECT v.id, v.regiao_id, r.nome AS regiao, j.apelido AS criada_por, p.rodada, p.modo, p.andar,
               p.segundos_turno, count(pa.jogador_id) AS jogadores,
               CASE WHEN p.modo = 'MASMORRA' THEN 8 ELSE 4 END AS vagas,
               -- classes sem vaga: 1 por classe no clássico, 2 na masmorra (RN17 versão do jogo)
               -- (sem nenhuma classe cheia o FILTER dá NULL: vira [] para o cliente não quebrar a lista)
               coalesce(array_remove(array_agg(pa.classe_id) FILTER (
                   WHERE pa.vaga_classe = CASE WHEN p.modo = 'MASMORRA' THEN 2 ELSE 1 END), NULL),
                        '{}') AS classes_ocupadas
        FROM vw_partida_aberta v
        JOIN partida p ON p.id = v.id
        JOIN regiao r ON r.id = v.regiao_id
        JOIN jogador j ON j.usuario_id = v.criada_por
        JOIN participacao pa ON pa.partida_id = v.id
        GROUP BY v.id, v.regiao_id, r.nome, j.apelido, p.rodada, p.modo, p.andar, p.segundos_turno
        HAVING count(pa.jogador_id) < CASE WHEN p.modo = 'MASMORRA' THEN 8 ELSE 4 END
           AND (p.modo <> 'MASMORRA' OR p.andar = 1)   -- na masmorra só se entra no 1º andar
           AND count(pa.classe_id) = count(*)   -- esconde as partidas históricas da carga (sem classe)
        ORDER BY v.id DESC
        LIMIT 20""")


def _transitaveis(cur, regiao_id: int) -> set[tuple[int, int]]:
    cur.execute("""SELECT t.x, t.y FROM tile t JOIN terreno te ON te.id = t.terreno_id
                   WHERE t.regiao_id = %s AND te.transitavel""", (regiao_id,))
    return {(r["x"], r["y"]) for r in cur.fetchall()}


def _transitaveis_da_partida(cur, p: dict) -> set[tuple[int, int]]:
    """Gancho da masmorra: o andar atual (sem o corpo dos chefes); no PvPvE, a região sem o corpo do
    Dragão; no clássico, o mapa da região. Em todos, sem as muralhas de pé (v3, magias_ataque)."""
    if expedicao.e_masmorra(p):
        livres = expedicao.transitaveis(cur, p)
    else:
        livres = pvpve.transitaveis(cur, p) if pvpve.e_pvpve(p) else _transitaveis(cur, p["regiao_id"])
    return livres - magias_ataque.muralhas(cur, p["id"])


def _passos_da_classe(cur, classe_id: int | None) -> int:
    if classe_id is None:
        return PASSOS_PADRAO
    cur.execute("SELECT passos FROM classe WHERE id = %s", (classe_id,))
    linha = cur.fetchone()
    if not linha:
        raise RegraErro("Classe inexistente.")
    return linha["passos"]


def criar(jogador_id: int, regiao_id: int, classe_id: int, modo: str = expedicao.CLASSICO) -> int:
    """RF05: cria a partida, posiciona inimigos e loots e coloca o criador nela."""
    if modo == expedicao.MASMORRA:                     # gancho: expedição de andares (motor/expedicao.py)
        return expedicao.criar(jogador_id, regiao_id, classe_id)
    if modo == pvpve.PVPVE:                            # gancho: Mapa do Chefe (motor/pvpve.py)
        return pvpve.criar(jogador_id, regiao_id, classe_id)
    if modo != expedicao.CLASSICO:
        raise RegraErro("Modo de jogo desconhecido.")
    with transacao() as cur:
        cur.execute("INSERT INTO partida (regiao_id, criada_por) VALUES (%s, %s) RETURNING id",
                    (regiao_id, jogador_id))
        partida_id = cur.fetchone()["id"]
        livres = _transitaveis(cur, regiao_id)
        plano = spawn.planejar(regiao_id, lambda p: p in livres, semente=partida_id,
                               elenco=_elenco(cur, regiao_id), matilha=_matilha(cur),
                               tabela_loot=_tabela_loot(cur))
        x, y = plano.inicio[0]
        cur.execute("""INSERT INTO participacao (partida_id, jogador_id, x, y, classe_id, passos, desconectado_desde)
                       VALUES (%s, %s, %s, %s, %s, %s, now())""",
                    (partida_id, jogador_id, x, y, classe_id, _passos_da_classe(cur, classe_id)))
        for tipo, (ix, iy) in plano.inimigos:
            _inserir_inimigo(cur, partida_id, tipo, ix, iy)
        for raridade, (bx, by) in plano.baus:
            cur.execute("INSERT INTO bau_mapa (partida_id, x, y, raridade) VALUES (%s, %s, %s, %s)",
                        (partida_id, bx, by, raridade))
        for carta, (lx, ly) in plano.loots:           # v2: o loot é item no chão (motor/chao.py)
            quantidade = plano.quantidades.get((lx, ly)) or _quantidade_no_chao(cur, carta)
            chao.soltar(cur, partida_id, carta, quantidade, lx, ly)
    return partida_id


def _tabela_loot(cur) -> spawn.TabelaLoot:
    """drop_raridade agrupada por raridade: o loot do chão e o dos baús saem da mesma tabela."""
    cur.execute("""SELECT raridade, carta_id, peso, qtd_min, qtd_max FROM drop_raridade
                   ORDER BY raridade, carta_id""")
    tabela: dict[str, list[tuple[int, int, int, int]]] = {}
    for r in cur.fetchall():
        tabela.setdefault(r["raridade"], []).append((r["carta_id"], r["peso"], r["qtd_min"], r["qtd_max"]))
    return tabela


def _quantidade_no_chao(cur, carta_id: int) -> int:
    cur.execute("SELECT tipo_item FROM carta WHERE id = %s", (carta_id,))
    linha = cur.fetchone()
    return mochila.MUNICAO_NO_CHAO if linha and linha["tipo_item"] == "MUNICAO" else 1


def entrar(jogador_id: int, partida_id: int, classe_id: int, grupo: pvpve.Grupo = None) -> None:
    """RF06: entra perto dos aliados. RN10, RN11 e RN17 são conferidas pelo banco. `grupo` (número
    ou 'novo') só existe no Mapa do Chefe."""
    with transacao() as cur:
        cur.execute("SELECT * FROM partida WHERE id = %s", (partida_id,))
        linha = cur.fetchone()
        if not linha:
            raise RegraErro("Partida não encontrada.")
        if pvpve.e_pvpve(linha):                       # gancho: grupo existente com vaga ou novo
            pvpve.entrar(cur, jogador_id, linha, classe_id, grupo)
            return
        if grupo is not None:
            raise RegraErro("RN42: grupos só existem no Mapa do Chefe.")
        if expedicao.e_masmorra(linha):                # gancho: entra perto do grupo no andar atual
            expedicao.entrar(cur, jogador_id, linha, classe_id)
            return
        livres = _transitaveis(cur, linha["regiao_id"]) - magias_ataque.muralhas(cur, partida_id)
        cur.execute("SELECT x, y FROM participacao WHERE partida_id = %s ORDER BY entrou_em", (partida_id,))
        gente = [(r["x"], r["y"]) for r in cur.fetchall()]
        cur.execute("SELECT x, y FROM inimigo WHERE partida_id = %s AND vida_atual > 0", (partida_id,))
        ocupado = set(gente) | {(r["x"], r["y"]) for r in cur.fetchall()} | aliados.ocupados(cur, partida_id)
        destino = grade.caminho(gente[0], [p for p in livres if p not in ocupado],
                                lambda p: p in livres) if gente else None
        if not destino:
            raise RegraErro("Não há espaço livre perto do grupo.")
        x, y = destino[-1]
        cur.execute("""INSERT INTO participacao (partida_id, jogador_id, x, y, classe_id, passos, desconectado_desde)
                       VALUES (%s, %s, %s, %s, %s, %s, now())""",
                    (partida_id, jogador_id, x, y, classe_id, _passos_da_classe(cur, classe_id)))


# ------------------------------------------------------------------ estado
def estado(partida_id: int) -> dict:
    p = consultar("""SELECT p.id, p.regiao_id, r.nome AS regiao, p.situacao, p.rodada, p.fase
                     FROM partida p JOIN regiao r ON r.id = p.regiao_id WHERE p.id = %s""", (partida_id,))
    if not p:
        raise RegraErro("Partida não encontrada.")
    jogadores = consultar("""
        SELECT pa.jogador_id AS id, j.apelido, pa.classe_id, c.nome AS classe, pa.x, pa.y, pa.vida, pa.vida_max,
               pa.escudo, pa.acoes, pa.passos, pa.pronto
        FROM participacao pa JOIN jogador j ON j.usuario_id = pa.jogador_id
        LEFT JOIN classe c ON c.id = pa.classe_id
        WHERE pa.partida_id = %s ORDER BY pa.entrou_em""", (partida_id,))
    efeitos_ = _efeitos_por_alvo(partida_id)
    passivos = magias_suporte.bonus_da_partida(partida_id)      # amuletos (v3 Ib) e visão do Revelar
    for j in jogadores:
        j["efeitos"] = efeitos_.get((efeitos.JOGADOR, j["id"]), [])
        j.update(passivos.get(j["id"], {"bonus": dict(magias_suporte.BONUS_VAZIO), "visao_extra": 0}))
    inimigos = _inimigos_visiveis(partida_id, efeitos_)
    with transacao() as cur:
        chao_ = mochila.chao_da_partida(cur, partida_id)
    return pvpve.complementar(expedicao.complementar({   # ganchos: modo, andar, chefe; grupos e maré do PvPvE
        **p[0], "jogadores": jogadores, "inimigos": inimigos, "chao": chao_, "baus": _baus(partida_id),
        "invocados": aliados.estado(partida_id),
        **magias_ataque.para_estado(partida_id)}))           # v3: obstáculos e perigos (chamas, gelo)


def _efeitos_por_alvo(partida_id: int) -> dict[tuple[str, int], list[dict]]:
    grupos: dict[tuple[str, int], list[dict]] = {}
    for e in consultar("""SELECT alvo_tipo, alvo_id, efeito, rodadas FROM efeito_ativo
                          WHERE partida_id = %s ORDER BY id""", (partida_id,)):
        grupos.setdefault((e["alvo_tipo"], e["alvo_id"]), []).append({"efeito": e["efeito"], "rodadas": e["rodadas"]})
    return grupos


def _inimigos_visiveis(partida_id: int, efeitos_: dict[tuple[str, int], list[dict]]) -> list[dict]:
    """Inimigos do estado (a aranha de tocaia não aparece) com arquétipo, efeitos e telegrafia."""
    inimigos = consultar("""
        SELECT i.id, i.tipo_inimigo_id AS tipo, t.nome, i.x, i.y, i.vida_atual AS vida, t.vida_maxima, t.dano,
               t.arquetipo, t.sprite, t.tamanho, t.chefe, i.fase, i.escudo, i.telegrafia, i.frente_x, i.frente_y
        FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
        WHERE i.partida_id = %s AND NOT (i.oculto AND i.vida_atual > 0) ORDER BY i.id""", (partida_id,))
    for i in inimigos:
        tg = i["telegrafia"] if i["vida"] > 0 else None
        i["telegrafia"] = _telegrafia_publica(tg) if tg else None
        i["frente"] = [i.pop("frente_x"), i.pop("frente_y")]
        i["efeitos"] = efeitos_.get((efeitos.INIMIGO, i["id"]), [])
    return inimigos


_CAMPOS_TELEGRAFIA = ("tipo", "tiles", "dano", "efeito", "ataque", "efeito_duracao", "destino")


def _telegrafia_publica(tg: dict) -> dict:
    """O que o cliente marca no chão. Os chefes (expedicao.py) trazem também `ataque`, `destino` e
    `efeito_duracao`: a barra do chefe e a seta da investida dependem deles."""
    return {k: tg.get(k) for k in _CAMPOS_TELEGRAFIA if k in tg or k in ("tipo", "efeito")}


def _baus(partida_id: int) -> list[dict]:
    return consultar("SELECT id, x, y, aberto, raridade FROM bau_mapa WHERE partida_id = %s ORDER BY id",
                     (partida_id,))


# ------------------------------------------------------------------ ações do jogador
def _partida_para_agir(cur, partida_id: int) -> dict:
    cur.execute("SELECT * FROM partida WHERE id = %s FOR UPDATE", (partida_id,))
    p = cur.fetchone()
    if not p or p["situacao"] != "EM_ANDAMENTO":
        raise RegraErro("Esta partida já terminou.")
    if p["fase"] != "JOGADORES":
        raise RegraErro("Agora é a vez dos inimigos.")
    return p


def mover(partida_id: int, jogador_id: int, destino: tuple[int, int]) -> dict:
    """Anda pelo caminho mais curto e coleta o que pisar. Inimigo oculto não entra na conta do
    caminho (senão a rota entregaria a aranha): quem tropeça nele para no tile anterior, revela o
    bicho e perde o resto dos passos — a resposta traz `emboscada`."""
    with transacao() as cur:
        p = _partida_para_agir(cur, partida_id)
        cur.execute("SELECT * FROM participacao WHERE partida_id = %s AND jogador_id = %s FOR UPDATE",
                    (partida_id, jogador_id))
        eu = cur.fetchone()
        if not eu:
            raise RegraErro("Você não está nesta partida.")
        if eu["vida"] == 0 or eu["pronto"]:
            raise RegraErro("Você não pode mais se mover nesta rodada.")
        if _preso(cur, partida_id, jogador_id):
            raise RegraErro("Você está preso por raízes: não dá para andar nesta rodada.")
        livres = _transitaveis_da_partida(cur, p)
        ocupado, ocultos = _obstaculos(cur, partida_id, jogador_id)
        if pvpve.e_pvpve(p):                 # gancho: quem está na névoa não desvia a rota (emboscada)
            ocupado, ocultos = pvpve.na_nevoa(cur, p, jogador_id, ocupado, ocultos)
        destino = tuple(destino)
        if destino not in livres or destino in ocupado:
            raise RegraErro("Não dá para ficar nesse tile.")
        rota = grade.caminho((eu["x"], eu["y"]), [destino], lambda q: q in livres and q not in ocupado,
                             limite=eu["passos"])
        if rota is None:
            raise RegraErro(f"Longe demais: restam {eu['passos']} passos nesta rodada.")
        andou, emboscada = _ate_a_emboscada(rota, ocultos)
        _andar(cur, partida_id, jogador_id, andou, emboscada)
        coletas, cheia = [], []
        for x, y in andou:                   # pisou no item, encaixa na mochila se couber (RF09 v2)
            pegos, sobrou = mochila.coletar_tile(cur, partida_id, jogador_id, x, y)
            coletas += pegos
            if (x, y) == tuple(andou[-1]):   # só o tile onde parou abre o "mochila cheia" (dá para pegar dali)
                cheia = sobrou
    resposta = {"caminho": [list(q) for q in andou], "coletas": coletas, "mochila_cheia": cheia}
    if emboscada:
        resposta["emboscada"] = emboscada
    return resposta


def _preso(cur, partida_id: int, jogador_id: int) -> bool:
    cur.execute("""SELECT 1 FROM efeito_ativo WHERE partida_id = %s AND alvo_tipo = %s AND alvo_id = %s
                     AND efeito = 'PRESO'""", (partida_id, efeitos.JOGADOR, jogador_id))
    return cur.fetchone() is not None


def _obstaculos(cur, partida_id: int, jogador_id: int) -> tuple[set, dict]:
    """(tiles que o jogador vê ocupados, {tile: inimigo} dos ocultos — que ele não vê)."""
    cur.execute("SELECT x, y FROM participacao WHERE partida_id = %s AND jogador_id <> %s",
                (partida_id, jogador_id))
    ocupado = {(r["x"], r["y"]) for r in cur.fetchall()} | aliados.ocupados(cur, partida_id)
    cur.execute("""SELECT i.id, i.x, i.y, i.oculto, t.nome FROM inimigo i
                   JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                   WHERE i.partida_id = %s AND i.vida_atual > 0""", (partida_id,))
    ocultos = {}
    for r in cur.fetchall():
        if r["oculto"]:
            ocultos[(r["x"], r["y"])] = {"inimigo_id": r["id"], "nome": r["nome"], "x": r["x"], "y": r["y"]}
        else:
            ocupado.add((r["x"], r["y"]))
    return ocupado, ocultos


def _ate_a_emboscada(rota: list, ocultos: dict) -> tuple[list, dict | None]:
    """Corta a rota antes do primeiro tile com inimigo oculto."""
    for k, passo in enumerate(rota):
        if tuple(passo) in ocultos:
            return rota[:k], ocultos[tuple(passo)]
    return rota, None


def _andar(cur, partida_id: int, jogador_id: int, andou: list, emboscada: dict | None) -> None:
    """Grava a posição nova (o gatilho de sangramento conta os tiles) e, na emboscada, revela o
    inimigo e zera os passos — num UPDATE à parte, para o sangramento não cobrar passos não andados."""
    if andou:
        cur.execute("""UPDATE participacao SET x = %s, y = %s, passos = passos - %s
                       WHERE partida_id = %s AND jogador_id = %s""",
                    (*andou[-1], len(andou), partida_id, jogador_id))
    if emboscada:
        cur.execute("UPDATE inimigo SET oculto = false WHERE id = %s", (emboscada["inimigo_id"],))
        cur.execute("UPDATE participacao SET passos = 0 WHERE partida_id = %s AND jogador_id = %s",
                    (partida_id, jogador_id))


def lancar(partida_id: int, jogador_id: int, item_id: int | None, x: int, y: int,
           carta_id: int | None = None, municao_id: int | None = None) -> dict:
    """RF08: o INSERT dispara o gatilho, que valida tudo (posse na mochila, munição, alcance...)
    e aplica o efeito. Sem `item_id`, usa a 1ª instância da carta na mochila (cliente da v1).
    v3: arma com padrão (varredura, projétil, cruz…) vai por motor/golpes.py — alvos calculados,
    jogada_alvo e empurrão na mesma transação. A mensagem traz `alvos`, `tiles` e `movimentos`."""
    with transacao() as cur:
        lancada = golpes.carta_lancada(cur, item_id, carta_id)
        if golpes.tem_padrao(lancada):
            r = golpes.golpear(cur, partida_id, jogador_id, lancada, item_id, carta_id, municao_id, x, y)
        else:
            r = _lancar_v2(cur, partida_id, jogador_id, lancada, item_id, carta_id, municao_id, x, y)
        jogada = r["jogada"]
        cur.execute("SELECT nome, categoria, efeito FROM carta WHERE id = %s", (jogada["carta_id"],))
        carta = cur.fetchone()
        aplicado = _efeito_aplicado(cur, carta, jogada)
        mortes = processar_mortes(cur, partida_id)      # drop, ouro e divisão já saem na jogada
        cur.execute("SELECT situacao FROM partida WHERE id = %s", (partida_id,))
        situacao = cur.fetchone()["situacao"]
        # v3 onda 2: a mecânica da magia (contrato: jogada.magia) e o que o Espelho devolveu
        extra = {"magia": r["magia"]} if r.get("magia") else {}
        refletidos = magias_suporte.refletidos(cur, jogada["id"])
        if refletidos:
            extra["refletidos"] = refletidos
    return {"jogada_id": jogada["id"], "efeito": jogada["efeito"], "carta": carta["nome"],
            "categoria": carta["categoria"], "alvo": [x, y], "situacao": situacao,
            "item_id": jogada["item_id"], "municao_id": jogada["municao_id"], "area_alvos": r["area_alvos"],
            "efeito_aplicado": aplicado, "mortes": mortes,
            "alvos": r["alvos"], "tiles": r["tiles"], "movimentos": r["movimentos"], **extra}


def _lancar_v2(cur, partida_id: int, jogador_id: int, carta: dict | None, item_id: int | None,
               carta_id: int | None, municao_id: int | None, x: int, y: int) -> dict:
    """Consumível/pergaminho (e arma sem padrão): a área em losango da v2, toda no gatilho do banco.
    O retrato antes/depois só descreve, para a mensagem, quem a área pegou."""
    area_alvos = _alvos_da_area(cur, partida_id, item_id, carta_id, x, y)
    antes = golpes.retrato(cur, partida_id, carta, x, y) if carta else {}
    cur.execute("""INSERT INTO jogada (partida_id, jogador_id, carta_id, item_id, municao_id, alvo_x, alvo_y)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   RETURNING id, efeito, carta_id, item_id, municao_id, municao_carta_id""",
                (partida_id, jogador_id, carta_id, item_id, municao_id, x, y))
    jogada = cur.fetchone()
    return {"jogada": jogada, "area_alvos": area_alvos, "movimentos": [],
            "alvos": golpes.alvos_v2(cur, partida_id, carta, antes) if carta else [],
            "tiles": golpes.tiles_v2(cur, partida_id, carta, x, y) if carta else [[x, y]]}


def _efeito_aplicado(cur, carta: dict, jogada: dict) -> str | None:
    """Efeito de estado do golpe (a munição manda: Flecha de Fogo queima mesmo saindo do arco
    comum) — o cliente pinta o número do dano com a cor dele. Só ataque que acertou aplica."""
    if carta["categoria"] != "ATAQUE" or not jogada["efeito"]:
        return None
    if jogada["municao_carta_id"] is not None:
        cur.execute("SELECT efeito FROM carta WHERE id = %s", (jogada["municao_carta_id"],))
        municao = cur.fetchone()
        if municao and municao["efeito"]:
            return municao["efeito"]
    return carta["efeito"]


def _alvos_da_area(cur, partida_id: int, item_id: int | None, carta_id: int | None, x: int, y: int) -> list[list[int]]:
    """Quem a jogada vai atingir (lido antes do INSERT, na mesma transação): inimigos vivos no raio
    para ataque, jogadores no raio para defesa/suporte. Se a jogada for recusada, nada disso sai."""
    cur.execute("""SELECT c.area, c.categoria FROM carta c
                   WHERE c.id = coalesce((SELECT carta_id FROM item WHERE id = %s), %s)""", (item_id, carta_id))
    carta = cur.fetchone()
    if not carta:
        return []
    if carta["categoria"] == "ATAQUE":
        cur.execute("""SELECT x, y FROM inimigo WHERE partida_id = %s AND vida_atual > 0
                         AND abs(x - %s) + abs(y - %s) <= %s ORDER BY id""", (partida_id, x, y, carta["area"]))
    else:
        cur.execute("""SELECT x, y FROM participacao WHERE partida_id = %s
                         AND abs(x - %s) + abs(y - %s) <= %s ORDER BY jogador_id""", (partida_id, x, y, carta["area"]))
    return [[r["x"], r["y"]] for r in cur.fetchall()]


def marcar_pronto(partida_id: int, jogador_id: int, conectados: Iterable[int] | None = None) -> bool:
    """Marca o jogador como pronto; devolve True se todos os vivos estão prontos. Com `conectados`,
    só quem está na sala conta: um jogador que caiu da conexão não trava o grupo."""
    with transacao() as cur:
        _partida_para_agir(cur, partida_id)
        cur.execute("UPDATE participacao SET pronto = true WHERE partida_id = %s AND jogador_id = %s",
                    (partida_id, jogador_id))
        return turno.todos_prontos(cur, partida_id, conectados)


# ------------------------------------------------------------------ baús, drops e reforços (pacote D)
def _elenco(cur, regiao_id: int) -> list[tuple[int, int]] | None:
    """Elenco da região (inimigo_regiao), sem os chefes; None = usa o padrão do spawn."""
    cur.execute("""SELECT ir.tipo_inimigo_id AS tipo, ir.peso FROM inimigo_regiao ir
                   JOIN tipo_inimigo t ON t.id = ir.tipo_inimigo_id
                   WHERE ir.regiao_id = %s AND NOT t.chefe ORDER BY 1""", (regiao_id,))
    return [(r["tipo"], r["peso"]) for r in cur.fetchall()] or None


def _matilha(cur) -> list[int]:
    """Tipos que nascem em bando do mesmo tipo (arquétipo MATILHA)."""
    cur.execute("SELECT id FROM tipo_inimigo WHERE arquetipo = 'MATILHA' ORDER BY id")
    return [r["id"] for r in cur.fetchall()]


def _inserir_inimigo(cur, partida_id: int, tipo: int, x: int, y: int) -> dict:
    """Inimigo novo com a vida cheia; quem é de EMBOSCADA já nasce oculto."""
    cur.execute("""
        WITH novo AS (
            INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual, oculto)
            SELECT %s, id, %s, %s, vida_maxima, arquetipo = 'EMBOSCADA' FROM tipo_inimigo WHERE id = %s
            RETURNING id, tipo_inimigo_id, x, y, oculto)
        SELECT n.id, n.tipo_inimigo_id AS tipo, t.nome, n.x, n.y, n.oculto
        FROM novo n JOIN tipo_inimigo t ON t.id = n.tipo_inimigo_id""", (partida_id, x, y, tipo))
    return dict(cur.fetchone())


def _visiveis(novos: list[dict]) -> list[dict]:
    """Quem nasceu, sem entregar a aranha de tocaia."""
    return [{k: n[k] for k in ("id", "tipo", "nome", "x", "y")} for n in novos if not n.get("oculto")]


def abrir_bau(partida_id: int, jogador_id: int, bau_id: int) -> dict:
    """Abre um baú do mapa (RN23 no banco: no tile ou ao lado, 1 ação, uma vez) e solta o conteúdo no tile dele."""
    with transacao() as cur:
        cur.execute("INSERT INTO abertura_bau (bau_id, partida_id, jogador_id) VALUES (%s, %s, %s)",
                    (bau_id, partida_id, jogador_id))
        cur.execute("SELECT x, y, raridade FROM bau_mapa WHERE id = %s", (bau_id,))
        bau = cur.fetchone()
        cur.execute("""SELECT carta_id, peso, qtd_min, qtd_max FROM drop_raridade
                       WHERE raridade = %s ORDER BY carta_id""", (bau["raridade"],))
        tabela = [(r["carta_id"], r["peso"], r["qtd_min"], r["qtd_max"]) for r in cur.fetchall()]
        sorteio = spawn.sortear_bau(bau["raridade"], tabela, _sorteio("bau", _semente(cur, partida_id), bau_id))
        sorteio = magias_suporte.com_sorte(cur, sorteio, jogador_id,           # Talismã da Sorte (v3 Ib)
                                           _sorteio("sorte-bau", _semente(cur, partida_id), bau_id))
        itens = _soltar(cur, partida_id, sorteio, bau["x"], bau["y"])
    return {"bau": bau_id, "x": bau["x"], "y": bau["y"], "raridade": bau["raridade"], "itens": itens}


def _semente(cur, partida_id: int) -> dict:
    cur.execute("SELECT id, semente FROM partida WHERE id = %s", (partida_id,))
    return cur.fetchone() or {"id": partida_id, "semente": None}


def _sorteio(prefixo: str, p: dict, chave: int) -> random.Random:
    """Gerador do conteúdo de um baú/drop pela semente secreta da partida (18_correcoes.sql), nunca
    pelo id público: quem portasse o algoritmo saberia o que tem em cada baú. Partida de antes da
    coluna cai no id."""
    return random.Random(f"{prefixo}:{p['semente'] if p.get('semente') is not None else p['id']}:{chave}")


def _soltar(cur, partida_id: int, itens: list[tuple[int, int]], x: int, y: int) -> list[dict]:
    """Põe os itens no chão (sempre via chao.soltar) e devolve nome e quantidade de cada um."""
    if not itens:
        return []
    fichas = _fichas(cur, itens)
    for carta, quantidade in itens:
        chao.soltar(cur, partida_id, carta, quantidade, x, y)
    return [{**fichas[c], "quantidade": q} for c, q in itens]


def _fichas(cur, itens: list[tuple[int, int]]) -> dict[int, dict]:
    """Nome, ícone e raridade de cada carta sorteada (o cliente desenha o drop sem o catálogo)."""
    cur.execute("SELECT id, nome, coalesce(icone, '') AS icone, raridade FROM carta WHERE id = ANY(%s)",
                ([c for c, _ in itens],))
    achadas = {r["id"]: r for r in cur.fetchall()}
    return {c: {"carta_id": c, "nome": achadas[c]["nome"] if c in achadas else "?",
                "icone": achadas[c]["icone"] if c in achadas else "",
                "raridade": achadas[c]["raridade"] if c in achadas else "COMUM"} for c, _ in itens}


def processar_mortes(cur, partida_id: int) -> list[dict]:
    """Inimigos que caíram e ainda não deixaram loot: sorteia o drop (drop_inimigo) e o ouro,
    solta no tile do corpo e lista quem nasceu da divisão. Rode na mesma transação da morte.
    `jogador` = quem matou (inimigo.morto_por ou, sem ele, o último que bateu — o mesmo critério do
    crédito de XP/ouro do 15_progressao.sql; None = ninguém). Se a morte encerrou a partida
    (o gatilho de fim já limpou o chão), o drop vai direto, garantido, para a mochila de quem matou."""
    cur.execute("""
        UPDATE inimigo i SET drop_feito = true, telegrafia = NULL
        FROM tipo_inimigo t
        WHERE t.id = i.tipo_inimigo_id AND i.partida_id = %s AND i.vida_atual = 0 AND NOT i.drop_feito
        RETURNING i.id, i.x, i.y, i.tipo_inimigo_id AS tipo, i.ouro,
                  coalesce(i.morto_por, i.ultimo_atacante) AS matador""",
                (partida_id,))
    mortas = sorted(cur.fetchall(), key=lambda r: r["id"])
    if not mortas:
        return []
    cur.execute("SELECT id, situacao, semente FROM partida WHERE id = %s", (partida_id,))
    partida = cur.fetchone()
    encerrada = partida["situacao"] != "EM_ANDAMENTO"
    mortes = []
    for m in mortas:
        efeitos.limpar(cur, partida_id, efeitos.INIMIGO, m["id"])
        cur.execute("""SELECT carta_id, chance, qtd_min, qtd_max FROM drop_inimigo
                       WHERE tipo_inimigo_id = %s ORDER BY carta_id""", (m["tipo"],))
        tabela = [(r["carta_id"], r["chance"], r["qtd_min"], r["qtd_max"]) for r in cur.fetchall()]
        rnd = _sorteio("drop", partida, m["id"])
        sorteio = magias_suporte.com_sorte(cur, spawn.sortear_drops(tabela, rnd), m["matador"],
                                           _sorteio("sorte", partida, m["id"]))       # Talismã da Sorte
        drops = (_premiar(cur, m["matador"], sorteio) if encerrada
                 else _soltar(cur, partida_id, sorteio, m["x"], m["y"]))
        cur.execute("""SELECT i.id, i.tipo_inimigo_id AS tipo, t.nome, i.x, i.y, i.oculto
                       FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                       WHERE i.pai_id = %s ORDER BY i.id""", (m["id"],))
        # ouro = o que o 15_progressao.sql sorteou e creditou a quem matou (sem dono, ninguém recebe)
        mortes.append({"inimigo_id": m["id"], "x": m["x"], "y": m["y"], "jogador": m["matador"],
                       "drops": drops, "ouro": (m["ouro"] or 0) if m["matador"] is not None else 0,
                       "novos": _visiveis([dict(r) for r in cur.fetchall()])})
    return mortes


def _premiar(cur, jogador_id: int | None, itens: list[tuple[int, int]]) -> list[dict]:
    """Drop do golpe que venceu: entra garantido na mochila de quem matou; o que não couber se perde,
    como o resto do chão no fim. `guardado` diz quantas unidades entraram."""
    if not itens:
        return []
    fichas = _fichas(cur, itens)
    relato = []
    for carta, quantidade in itens:
        resto = quantidade
        if jogador_id is not None:
            mochila.garantir_kit(cur, jogador_id)
            _, resto = mochila.guardar(cur, jogador_id, carta, quantidade, None)
        relato.append({**fichas[carta], "quantidade": quantidade, "guardado": quantidade - resto})
    return relato


def _reforcar(cur, p: dict, livres: set[tuple[int, int]]) -> dict | None:
    """Grupo maior que o da criação: chegam inimigos (longe de todos) até a conta da região fechar."""
    cur.execute("SELECT x, y FROM participacao WHERE partida_id = %s", (p["id"],))
    jogadores = [(r["x"], r["y"]) for r in cur.fetchall()]
    cur.execute("""SELECT count(*) AS n FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                   WHERE i.partida_id = %s AND i.pai_id IS NULL AND NOT t.chefe""", (p["id"],))
    falta = spawn.quantidade_inimigos(p["regiao_id"], len(jogadores)) - cur.fetchone()["n"]
    if falta <= 0:
        return None
    cur.execute("SELECT x, y FROM inimigo WHERE partida_id = %s", (p["id"],))
    ocupado = {(r["x"], r["y"]) for r in cur.fetchall()} | set(jogadores)
    elenco = _elenco(cur, p["regiao_id"]) or spawn.elenco_padrao(p["regiao_id"])
    posicoes = spawn.reforcos(falta, lambda q: q in livres, ocupado, jogadores, elenco,
                              semente=p["id"] * 1000 + p["rodada"])
    novos = [_inserir_inimigo(cur, p["id"], tipo, x, y) for tipo, (x, y) in posicoes]
    return {"tipo": "invocar", "inimigo_id": None, "caminho": [], "novos": _visiveis(novos)} if novos else None


# ------------------------------------------------------------------ fase dos inimigos
def fase_inimigos(partida_id: int) -> dict | None:
    """Mortes da rodada → reforços → veneno/queimadura → inimigos agem (telegrafias pendentes
    primeiro, por arquétipo) → efeitos passam uma rodada → rodada nova com LENTO/CONGELADO/ATORDOADO."""
    with transacao() as cur:
        cur.execute("SELECT * FROM partida WHERE id = %s FOR UPDATE", (partida_id,))
        p = cur.fetchone()
        if not p or p["situacao"] != "EM_ANDAMENTO" or p["fase"] != "JOGADORES":
            return None
        cur.execute("UPDATE partida SET fase = 'INIMIGOS' WHERE id = %s", (partida_id,))
        livres = _transitaveis_da_partida(cur, p)
        acoes: list[dict] = []
        mortes: list[dict] = []
        _recolher_mortes(cur, partida_id, acoes, mortes)
        # a masmorra escala ao entrar; o Mapa do Chefe já nasce povoado para a sessão cheia
        reforco = None if expedicao.e_masmorra(p) or pvpve.e_pvpve(p) else _reforcar(cur, p, livres)
        if reforco:
            acoes.append(reforco)
        acoes += magias_ataque.tique_perigos(cur, p)        # chão mágico: queima/gela quem está em cima
        retrato = efeitos.listar(cur, partida_id)          # quem já estava sob efeito no começo da fase
        acoes += efeitos.aplicar_danos(cur, partida_id, retrato)
        _recolher_mortes(cur, partida_id, acoes, mortes)
        acoes += aliados.agir(cur, partida_id, livres, _tamanho(p))   # invocados (v3 Ib): do lado dos jogadores
        _recolher_mortes(cur, partida_id, acoes, mortes)
        vez = (pvpve.vez_do_dragao(cur, p, livres) if pvpve.e_pvpve(p)     # gancho: o Dragão do PvPvE
               else expedicao.vez_do_chefe(cur, p, livres))       # gancho: perigos do chão e chefes (chefes.py)
        acoes += vez.acoes
        _recolher_mortes(cur, partida_id, acoes, mortes)
        acoes += _agir_inimigos(cur, partida_id, vez.livres - magias_ataque.muralhas(cur, partida_id), retrato,
                                vez.ignorar, vez.tamanho)
        _recolher_mortes(cur, partida_id, acoes, mortes)
        efeitos.passar_rodada(cur, retrato)
        acoes += aliados.expirar(cur, partida_id)
        acoes += expedicao.fim_da_fase(cur, p)              # gancho: caído não levantado morre
        acoes += pvpve.fim_da_fase(cur, p)                  # gancho: caídos e maré do PvPvE
        return _encerrar_fase(cur, p, acoes, mortes)


def _tamanho(p: dict) -> int:
    return expedicao.TAMANHO_ANDAR if expedicao.e_masmorra(p) else grade.TAMANHO


def _recolher_mortes(cur, partida_id: int, acoes: list[dict], mortes: list[dict]) -> None:
    for m in processar_mortes(cur, partida_id):
        mortes.append(m)
        if m["novos"]:
            acoes.append({"tipo": "dividir", "inimigo_id": m["inimigo_id"], "caminho": [], "novos": m["novos"]})


def _inimigos_da_fase(cur, partida_id: int, retrato: list[efeitos.EfeitoAtivo]) -> list[ia.Inimigo]:
    cur.execute("""
        SELECT i.id, i.x, i.y, i.vida_atual, i.escudo, i.telegrafia, i.oculto,
               t.dano, t.arquetipo, t.passos, t.alcance, t.percepcao, t.vida_maxima, t.efeito, t.efeito_duracao
        FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
        WHERE i.partida_id = %s AND i.vida_atual > 0 ORDER BY i.id""", (partida_id,))
    grupos = efeitos.por_alvo(retrato)
    inimigos = []
    for r in cur.fetchall():
        meus = grupos.get((efeitos.INIMIGO, r["id"]), [])
        inimigos.append(ia.Inimigo(
            r["id"], (r["x"], r["y"]), r["dano"], arquetipo=r["arquetipo"], passos=r["passos"], alcance=r["alcance"],
            percepcao=r["percepcao"], vida=r["vida_atual"], vida_maxima=r["vida_maxima"], escudo=r["escudo"],
            efeito=r["efeito"], efeito_duracao=r["efeito_duracao"] or 0,
            telegrafia=ia.Telegrafia.de_json(r["telegrafia"]), oculto=r["oculto"],
            impedido=efeitos.impedimento(meus), lento="LENTO" in efeitos.nomes(meus),
            preso="PRESO" in efeitos.nomes(meus)))
    return inimigos


def _agir_inimigos(cur, partida_id: int, livres: set[tuple[int, int]], retrato: list[efeitos.EfeitoAtivo],
                   ignorar: frozenset = frozenset(), tamanho: int = grade.TAMANHO) -> list[dict]:
    """`ignorar`: quem age por conta própria (chefes da masmorra); `tamanho`: lado do mapa."""
    inimigos = [i for i in _inimigos_da_fase(cur, partida_id, retrato) if i.id not in ignorar]
    cur.execute("SELECT x, y FROM inimigo WHERE partida_id = %s AND vida_atual = 0", (partida_id,))
    corpos = {(r["x"], r["y"]) for r in cur.fetchall()}
    cur.execute("""SELECT jogador_id, x, y FROM participacao
                   WHERE partida_id = %s AND vida > 0 AND resultado = 'EM_JOGO'""", (partida_id,))
    invisiveis = efeitos.invisiveis(retrato)               # Manto de Névoa: ninguém mira (v3 Ib)
    alvos = [ia.Alvo(r["jogador_id"], (r["x"], r["y"]), r["jogador_id"] in invisiveis) for r in cur.fetchall()]
    alvos += aliados.alvos(cur, partida_id)                 # invocados apanham como jogadores (id < 0)
    grupos = efeitos.por_alvo(retrato)
    ocultos = {i.id for i in inimigos if i.oculto}
    relato = []
    tiro = frozenset(magias_ataque.bloqueios(cur, partida_id, "PROJETIL"))   # muralha e fumaça seguram o tiro
    for acao in ia.planejar(inimigos, alvos, lambda q: q in livres and q not in corpos, tamanho, tiro):
        item = _aplicar_acao(cur, partida_id, acao, {a.jogador_id: a.pos for a in alvos},
                             grupos.get((efeitos.INIMIGO, acao.inimigo_id), []))
        if item and (acao.inimigo_id not in ocultos or acao.revelado):   # quem segue oculto não se entrega
            relato.append(item)
    return relato


def _aplicar_acao(cur, partida_id: int, acao: ia.AcaoInimigo, posicoes: dict[int, tuple[int, int]],
                  meus_efeitos: list[efeitos.EfeitoAtivo]) -> dict | None:
    """Grava no banco o que o inimigo planejou e devolve o relato (formato documentado em ia.py)."""
    cur.execute("SELECT vida_atual FROM inimigo WHERE id = %s", (acao.inimigo_id,))
    if cur.fetchone()["vida_atual"] == 0:
        return None                                    # caiu antes de agir (explosão de um aliado)
    item = acao.relato()
    if acao.destino:
        cur.execute("UPDATE inimigo SET x = %s, y = %s WHERE id = %s", (*acao.destino, acao.inimigo_id))
        _sangrar(cur, acao, meus_efeitos)
    if acao.frente:
        cur.execute("UPDATE inimigo SET frente_x = %s, frente_y = %s WHERE id = %s", (*acao.frente, acao.inimigo_id))
    if acao.revelado:
        cur.execute("UPDATE inimigo SET oculto = false WHERE id = %s", (acao.inimigo_id,))
    aplicar = _APLICAR.get(acao.tipo)
    if aplicar:
        aplicar(cur, partida_id, acao, item, posicoes)
    return item


def _sangrar(cur, acao: ia.AcaoInimigo, meus_efeitos: list[efeitos.EfeitoAtivo]) -> None:
    cur.execute("SELECT vida_atual FROM inimigo WHERE id = %s", (acao.inimigo_id,))
    dano = efeitos.dano_sangramento(len(acao.caminho), meus_efeitos, cur.fetchone()["vida_atual"])
    if dano:
        efeitos.dano_direto(cur, True)
        cur.execute("UPDATE inimigo SET vida_atual = vida_atual - %s WHERE id = %s", (dano, acao.inimigo_id))
        efeitos.dano_direto(cur, False)


def _ferir_jogador(cur, partida_id: int, jogador_id: int, dano: int, efeito: str | None, duracao: int) -> dict:
    """Escudo absorve antes da vida; o efeito do golpe só pega se passou do escudo. Id negativo é
    um invocado (motor/aliados.py)."""
    if jogador_id < 0:
        return aliados.ferir(cur, partida_id, -jogador_id, dano)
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


def _aplicar_ataque(cur, partida_id: int, acao: ia.AcaoInimigo, item: dict, posicoes: dict) -> None:
    origem = acao.destino or _posicao_inimigo(cur, acao.inimigo_id)
    distancia = grade.distancia(origem, posicoes.get(acao.ataca, origem))
    # Espelho (v3 Ib): o projétil de quem atira de longe volta para ele
    reflexo = (magias_suporte.refletir_ataque(cur, partida_id, acao.ataca, acao.inimigo_id, acao.dano)
               if distancia > 1 else None)
    if reflexo:
        item.update(distancia=distancia, efeito=None, efeito_duracao=0, **reflexo)
        return
    ferido = _ferir_jogador(cur, partida_id, acao.ataca, acao.dano, acao.efeito, acao.efeito_duracao)
    item.update(vida=ferido["vida"], escudo=ferido["escudo"], distancia=distancia,
                **aliados.relato_do_alvo(acao.ataca))


def _aplicar_telegrafia(cur, partida_id: int, acao: ia.AcaoInimigo, item: dict, posicoes: dict) -> None:
    cur.execute("UPDATE inimigo SET telegrafia = %s::jsonb WHERE id = %s",
                (json.dumps(acao.telegrafia.para_json()), acao.inimigo_id))


def _aplicar_investida(cur, partida_id: int, acao: ia.AcaoInimigo, item: dict, posicoes: dict) -> None:
    cur.execute("UPDATE inimigo SET telegrafia = NULL WHERE id = %s", (acao.inimigo_id,))
    item["atingidos"] = [_ferir_jogador(cur, partida_id, j, acao.dano, acao.efeito, acao.efeito_duracao)
                         for j in acao.atingidos]


def _aplicar_explosao(cur, partida_id: int, acao: ia.AcaoInimigo, item: dict, posicoes: dict) -> None:
    # morre na explosão e sem drop: quem quer o loot do cogumelo precisa derrubá-lo antes
    cur.execute("""UPDATE inimigo SET vida_atual = 0, escudo = 0, telegrafia = NULL, drop_feito = true
                   WHERE id = %s RETURNING ultimo_atacante""", (acao.inimigo_id,))
    provocou = cur.fetchone()["ultimo_atacante"]
    efeitos.limpar(cur, partida_id, efeitos.INIMIGO, acao.inimigo_id)
    item["atingidos"] = [_ferir_jogador(cur, partida_id, j, acao.dano, acao.efeito, acao.efeito_duracao)
                         for j in acao.atingidos]
    # quem acertou o cogumelo por último leva os abates da explosão (atraiu a bomba para o bando);
    # sem ninguém, cada vítima fica com quem bateu nela por último (crédito do 15_progressao.sql)
    efeitos.autor(cur, provocou)
    feridos = []
    for i in acao.inimigos_atingidos:
        cur.execute("""UPDATE inimigo SET vida_atual = GREATEST(vida_atual - %s, 0)
                       WHERE id = %s AND vida_atual > 0 RETURNING vida_atual""", (acao.dano, i))
        linha = cur.fetchone()
        if linha:
            feridos.append({"inimigo": i, "vida": linha["vida_atual"]})
    efeitos.autor(cur, None)
    item["inimigos_atingidos"] = feridos


def _aplicar_cura(cur, partida_id: int, acao: ia.AcaoInimigo, item: dict, posicoes: dict) -> None:
    cur.execute("""UPDATE inimigo i SET vida_atual = LEAST(i.vida_atual + %s, coalesce(i.vida_max, t.vida_maxima))
                   FROM tipo_inimigo t WHERE t.id = i.tipo_inimigo_id AND i.id = %s AND i.vida_atual > 0
                   RETURNING i.vida_atual""", (acao.valor, acao.aliado))
    linha = cur.fetchone()
    item["vida"] = linha["vida_atual"] if linha else 0


def _aplicar_efeito(cur, partida_id: int, acao: ia.AcaoInimigo, item: dict, posicoes: dict) -> None:
    if acao.efeito == "ESCUDO" and acao.aliado:
        cur.execute("UPDATE inimigo SET escudo = escudo + %s WHERE id = %s RETURNING escudo",
                    (acao.valor, acao.aliado))
        item["escudo"] = cur.fetchone()["escudo"]
    elif acao.telegrafia_cancelada:
        cur.execute("UPDATE inimigo SET telegrafia = NULL WHERE id = %s", (acao.inimigo_id,))


_APLICAR = {"atacar": _aplicar_ataque, "telegrafar": _aplicar_telegrafia, "investida": _aplicar_investida,
            "explodir": _aplicar_explosao, "curar": _aplicar_cura, "efeito": _aplicar_efeito}


def _posicao_inimigo(cur, inimigo_id: int) -> tuple[int, int]:
    cur.execute("SELECT x, y FROM inimigo WHERE id = %s", (inimigo_id,))
    r = cur.fetchone()
    return r["x"], r["y"]


def _encerrar_fase(cur, p: dict, acoes: list[dict], mortes: list[dict]) -> dict:
    """Fim da fase: vitória (a RN14 pode ter disparado no meio), derrota, ou rodada nova com os efeitos."""
    partida_id = p["id"]
    cur.execute("SELECT situacao FROM partida WHERE id = %s", (partida_id,))
    if cur.fetchone()["situacao"] == "VITORIA":
        return {"acoes": acoes, "mortes": mortes, "situacao": "VITORIA", "rodada": p["rodada"]}
    # gancho da sessão (19_sessao.sql): no clássico, quem desistiu/abandonou já saiu e não segura a derrota
    cur.execute("""SELECT bool_and(vida = 0 OR (%s AND resultado <> 'EM_JOGO')) AS todos_caidos
                   FROM participacao WHERE partida_id = %s""", (p.get("modo") == expedicao.CLASSICO, partida_id))
    if cur.fetchone()["todos_caidos"]:
        cur.execute("""UPDATE partida SET situacao = 'DERROTA', termino = greatest(now(), inicio)
                       WHERE id = %s""", (partida_id,))
        return {"acoes": acoes, "mortes": mortes, "situacao": "DERROTA", "rodada": p["rodada"]}
    cur.execute("UPDATE partida SET rodada = rodada + 1, fase = 'JOGADORES' WHERE id = %s", (partida_id,))
    # bloqueio vale até a próxima rodada (PLANO_V2: "1 ação dá bloqueio até a próxima rodada"):
    # o escudo é arma e não acaba, então sem isso empilharia bloqueio sem fim
    cur.execute("""UPDATE participacao pa
                   SET acoes = %s,
                       passos = least(COALESCE((SELECT c.passos FROM classe c WHERE c.id = pa.classe_id), %s)
                                      + (fn_bonus_amuletos(pa.jogador_id) ->> 'passos')::int, 12),   -- amuleto (v3 Ib)
                       pronto = (pa.vida = 0),
                       escudo = 0
                   WHERE pa.partida_id = %s""", (ACOES_POR_RODADA, PASSOS_PADRAO, partida_id))
    _efeitos_na_rodada_nova(cur, partida_id)
    return {"acoes": acoes, "mortes": mortes, "situacao": "EM_ANDAMENTO", "rodada": p["rodada"] + 1}


def _efeitos_na_rodada_nova(cur, partida_id: int) -> None:
    """LENTO tira passos, ATORDOADO tira 1 ação, CONGELADO tira a vez — e quem fica sem ação e sem
    passo já começa pronto (não segura o grupo esperando quem não pode jogar)."""
    grupos = efeitos.por_alvo(e for e in efeitos.listar(cur, partida_id) if e.alvo_tipo == efeitos.JOGADOR)
    for (_, jogador_id), lista in grupos.items():
        cur.execute("SELECT acoes, passos FROM participacao WHERE partida_id = %s AND jogador_id = %s",
                    (partida_id, jogador_id))
        atual = cur.fetchone()
        if not atual:
            continue
        acoes, passos = efeitos.recursos_do_jogador(atual["acoes"], atual["passos"], lista)
        cur.execute("""UPDATE participacao SET acoes = %s, passos = %s, pronto = pronto OR %s
                       WHERE partida_id = %s AND jogador_id = %s""",
                    (acoes, passos, acoes == 0 and passos == 0, partida_id, jogador_id))
