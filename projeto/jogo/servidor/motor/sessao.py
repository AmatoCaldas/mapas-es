"""Sessão do jogador numa partida: desistir, desconexão, abandono e bloqueio (pacote S1, v3).

As regras ficam no banco (19_sessao.sql): resultado DESISTIU/ABANDONOU, o saco de quem desiste,
o loot apagado de quem abandona, a tabela `abandono`, fn_bloqueado_ate e a RN50. Aqui ficam:

| Função | O quê |
|---|---|
| marcar_desconectado / marcar_conectado | a sala chama quando a última conexão do jogador cai / quando ele volta |
| desistir | sai na hora: saco no tile, resultado DESISTIU, fora do mapa; sem ninguém de pé, a partida acaba |
| situacao | GET /api/sessao: partida em andamento (volta obrigatória), bloqueio, abandonos nas últimas 24 h e `agora` |
| conferir_bloqueio | RN50 antes de criar/entrar (o gatilho do banco confere de novo) |
| participa | consulta leve (sem trava) antes de a rota de desistir pegar a trava da sala |
| limpar_partidas_vazias | o vigia apaga as partidas encerradas que ninguém jogou (criar e desistir em laço) |
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import partidas
from .banco import RegraErro, consultar, transacao

DESISTIU = "DESISTIU"
ABANDONOU = "ABANDONOU"
# espelho do 19_sessao.sql (fn_bloqueado_ate): 3 abandonos em 24 h → 10 min sem jogar
ABANDONOS_PARA_BLOQUEIO, JANELA_H, BLOQUEIO_MIN = 3, 24, 10
TOLERANCIA_QUEDA_S = 20          # espelho do fn_caiu_de_vez: queda mais curta que isso não é abandono
# Partida encerrada sem nenhuma jogada, crédito, abandono ou item em risco: some depois disso
MINUTOS_PARA_LIMPAR, LIMPEZA_POR_VEZ = 30, 500


def _iso(momento: datetime | None) -> str | None:
    """ISO em UTC com 'Z' (o mesmo formato do timer)."""
    if momento is None:
        return None
    return momento.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


# ------------------------------------------------------------------ conexão
def marcar_desconectado(partida_id: int, jogador_id: int) -> None:
    """A última conexão do jogador na sala caiu: o relógio do "caiu há…" começa (só para quem
    ainda está no mapa de uma partida em andamento; marcar de novo não reinicia a contagem)."""
    with transacao() as cur:
        cur.execute("""UPDATE participacao pa SET desconectado_desde = now()
                       FROM partida p
                       WHERE p.id = pa.partida_id AND pa.partida_id = %s AND pa.jogador_id = %s
                         AND p.situacao = 'EM_ANDAMENTO' AND pa.resultado = 'EM_JOGO'
                         AND pa.desconectado_desde IS NULL""", (partida_id, jogador_id))


def marcar_conectado(partida_id: int, jogador_id: int) -> None:
    with transacao() as cur:
        cur.execute("""UPDATE participacao SET desconectado_desde = NULL
                       WHERE partida_id = %s AND jogador_id = %s AND desconectado_desde IS NOT NULL""",
                    (partida_id, jogador_id))


# ------------------------------------------------------------------ desistir
def desistir(partida_id: int, jogador_id: int) -> dict:
    """Sai da partida na hora (o banco faz o saco, a vaga fora do mapa e o fim se era o último).
    Devolve a mensagem `desistiu` para o grupo: {jogador, apelido, x, y, itens_no_saco, situacao}."""
    with transacao() as cur:
        cur.execute("SELECT * FROM partida WHERE id = %s FOR UPDATE", (partida_id,))
        p = cur.fetchone()
        if not p or p["situacao"] != "EM_ANDAMENTO":
            raise RegraErro("Esta partida já terminou.")
        cur.execute("""SELECT pa.x, pa.y, pa.resultado, j.apelido
                       FROM participacao pa JOIN jogador j ON j.usuario_id = pa.jogador_id
                       WHERE pa.partida_id = %s AND pa.jogador_id = %s FOR UPDATE OF pa""",
                    (partida_id, jogador_id))
        eu = cur.fetchone()
        if not eu:
            raise RegraErro("Você não está nesta partida.")
        if eu["resultado"] != "EM_JOGO":
            raise RegraErro("Você já saiu desta partida.")
        cur.execute("""SELECT count(*) AS n FROM item WHERE partida_id = %s AND jogador_id = %s
                         AND local = 'MOCHILA'""", (partida_id, jogador_id))
        no_saco = cur.fetchone()["n"]
        cur.execute("UPDATE participacao SET resultado = %s WHERE partida_id = %s AND jogador_id = %s",
                    (DESISTIU, partida_id, jogador_id))
        _sem_ninguem_de_pe(cur, dict(p))
        cur.execute("SELECT situacao FROM partida WHERE id = %s", (partida_id,))
        situacao = cur.fetchone()["situacao"]
    return {"jogador": jogador_id, "apelido": eu["apelido"], "x": eu["x"], "y": eu["y"],
            "itens_no_saco": no_saco, "situacao": situacao}


def _sem_ninguem_de_pe(cur, p: dict) -> None:
    """Quem desistiu era o último de pé: os caídos não têm quem os levante, a partida acaba agora
    (sem isso ela esperaria uma virada de rodada que ninguém conectado faria). Na masmorra e no
    PvPvE eles morrem (o gatilho encerra); no clássico é derrota."""
    cur.execute("""SELECT count(*) FILTER (WHERE vida > 0) AS de_pe, count(*) AS em_jogo
                   FROM participacao WHERE partida_id = %s AND resultado = 'EM_JOGO'""", (p["id"],))
    linha = cur.fetchone()
    if linha["em_jogo"] == 0 or linha["de_pe"] > 0:
        return
    if p["modo"] in ("MASMORRA", "PVPVE"):
        cur.execute("UPDATE participacao SET resultado = 'MORREU' WHERE partida_id = %s AND resultado = 'EM_JOGO'",
                    (p["id"],))
    else:
        cur.execute("""UPDATE partida SET situacao = 'DERROTA', termino = greatest(now(), inicio), prazo_fase = NULL
                       WHERE id = %s AND situacao = 'EM_ANDAMENTO'""", (p["id"],))


def participa(partida_id: int, jogador_id: int) -> bool:
    """Está (ou esteve) nesta partida? Leitura sem trava, só para filtrar a rota de desistir."""
    return bool(consultar("SELECT 1 FROM participacao WHERE partida_id = %s AND jogador_id = %s",
                          (partida_id, jogador_id)))


# ------------------------------------------------------------------ limpeza
def limpar_partidas_vazias(minutos: int = MINUTOS_PARA_LIMPAR, limite: int = LIMPEZA_POR_VEZ) -> int:
    """Apaga as partidas do jogo já encerradas há `minutos` que não deixaram nada: ainda na 1ª rodada,
    sem jogada, sem crédito (progresso_evento), sem abandono (o bloqueio da RN50 conta com ele), sem
    abate de jogador e sem item preso a ela. É o lixo de quem cria e desiste em laço; o ON DELETE
    CASCADE leva mapa, inimigos, baús e andares. A carga histórica (sem classe) nunca entra."""
    linhas = consultar("""
        DELETE FROM partida WHERE id IN (
            SELECT p.id FROM partida p
            WHERE p.situacao <> 'EM_ANDAMENTO' AND p.rodada <= 1
              AND p.termino < now() - make_interval(mins => %s)
              AND EXISTS (SELECT 1 FROM participacao pa WHERE pa.partida_id = p.id)
              AND NOT EXISTS (SELECT 1 FROM participacao pa WHERE pa.partida_id = p.id AND pa.classe_id IS NULL)
              AND NOT EXISTS (SELECT 1 FROM jogada jg WHERE jg.partida_id = p.id)
              AND NOT EXISTS (SELECT 1 FROM progresso_evento e WHERE e.partida_id = p.id)
              AND NOT EXISTS (SELECT 1 FROM abandono a WHERE a.partida_id = p.id)
              AND NOT EXISTS (SELECT 1 FROM abate_jogador a WHERE a.partida_id = p.id)
              AND NOT EXISTS (SELECT 1 FROM item i WHERE i.partida_id = p.id AND i.local <> 'CHAO')
            ORDER BY p.id LIMIT %s)
        RETURNING id""", (minutos, limite))
    return len(linhas)


# ------------------------------------------------------------------ volta obrigatória e bloqueio
def situacao(jogador_id: int) -> dict:
    """GET /api/sessao: a partida em que ele está (o cliente vai direto para ela), até quando está
    bloqueado (RN50), quantos abandonos somou nas últimas 24 h e os itens que a migração das formas
    (20_formas.sql) mudou de lugar e ele ainda não viu (`realocados`)."""
    linha = consultar("""SELECT fn_bloqueado_ate(%(j)s) AS ate, now() AS agora,
                                (SELECT count(*) FROM abandono
                                 WHERE jogador_id = %(j)s AND em > now() - make_interval(hours => %(h)s)) AS n""",
                      {"j": jogador_id, "h": JANELA_H})[0]
    # `agora` (relógio do banco) deixa o cliente contar o bloqueio sem depender do relógio do aparelho
    return {"partida_atual": partidas.partida_atual(jogador_id), "bloqueado_ate": _iso(linha["ate"]),
            "abandonos_24h": int(linha["n"]), "agora": _iso(linha["agora"]), "realocados": realocados(jogador_id)}


def realocados(jogador_id: int) -> list[dict]:
    """Itens que a v3 mudou de lugar porque ganharam forma nova: {item_id, carta_id, nome, de, para}
    (para: MOCHILA = outro lugar dela, BAU, CHAO = aos pés na partida em andamento)."""
    return consultar("""SELECT r.item_id, r.carta_id, c.nome, r.de, r.para
                        FROM item_realocado r JOIN carta c ON c.id = r.carta_id
                        WHERE r.jogador_id = %s AND r.visto_em IS NULL ORDER BY r.id""", (jogador_id,))


def marcar_realocados_vistos(jogador_id: int) -> int:
    """O jogador leu o aviso: os realocados dele saem de `realocados`."""
    return len(consultar("""UPDATE item_realocado SET visto_em = now()
                            WHERE jogador_id = %s AND visto_em IS NULL RETURNING id""", (jogador_id,)))


def conferir_bloqueio(jogador_id: int) -> None:
    """RN50 antes de criar/entrar: a mesma mensagem do gatilho, com o tempo que falta."""
    mensagem = consultar("SELECT fn_mensagem_bloqueio(%s) AS m", (jogador_id,))[0]["m"]
    if mensagem:
        raise RegraErro(mensagem)
