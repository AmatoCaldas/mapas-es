"""Progressão (pacote P · Fase 4): XP, nível, ouro e as regiões que o nível libera.

O banco é o árbitro (sql/15_progressao.sql): os créditos de abate, chefe, vitória, extração e
participação saem por gatilho, todo ganho/gasto vira uma linha de `progresso_evento` e o saldo
nunca fica negativo (RN30). Aqui fica a curva em Python (espelho de fn_nivel, conferido por teste)
e a leitura do que o cliente mostra.

Curva: o nível n começa em 50·n·(n−1) XP (subir de n para n+1 custa 100·n);
cada nível acima do 1 dá +5 de vida máxima na partida (até +100).
"""
from __future__ import annotations

from .banco import consultar, transacao

XP_BASE_NIVEL = 100                 # subir do nível n para n+1 custa 100·n
VIDA_BASE, VIDA_POR_NIVEL, BONUS_VIDA_MAX = 100, 5, 100
OURO_INICIAL = 50                   # bolsa de quem abre a carteira (DEFAULT de progresso.ouro)


# ------------------------------------------------------------------ curva (pura)
def xp_do_nivel(nivel: int) -> int:
    """XP total em que o nível começa."""
    n = max(nivel, 1)
    return XP_BASE_NIVEL * n * (n - 1) // 2


def nivel_por_xp(xp: int) -> int:
    nivel = 1
    while xp_do_nivel(nivel + 1) <= xp:
        nivel += 1
    return nivel


def vida_maxima(nivel: int) -> int:
    return VIDA_BASE + min(VIDA_POR_NIVEL * (max(nivel, 1) - 1), BONUS_VIDA_MAX)


def barra(xp: int) -> dict:
    """{nivel, xp, xp_nivel, xp_proximo}: xp_nivel = quanto já tem dentro do nível,
    xp_proximo = quanto o nível inteiro custa (a barra é xp_nivel / xp_proximo)."""
    nivel = nivel_por_xp(xp)
    piso = xp_do_nivel(nivel)
    return {"nivel": nivel, "xp": xp, "xp_nivel": xp - piso, "xp_proximo": xp_do_nivel(nivel + 1) - piso}


# ------------------------------------------------------------------ leitura
def carteira(cur, jogador_id: int) -> dict:
    """xp e ouro do jogador; quem ainda não tem carteira aparece com a bolsa inicial."""
    cur.execute("SELECT xp, ouro FROM progresso WHERE jogador_id = %s", (jogador_id,))
    linha = cur.fetchone()
    return {"xp": linha["xp"], "ouro": linha["ouro"]} if linha else {"xp": 0, "ouro": OURO_INICIAL}


def _regioes(cur, nivel: int) -> list[dict]:
    cur.execute("SELECT id, nome, nivel_minimo FROM regiao ORDER BY id")
    return [{**dict(r), "liberada": nivel >= r["nivel_minimo"]} for r in cur.fetchall()]


def resumo(cur, jogador_id: int) -> dict:
    """GET /api/progresso: {nivel, xp, xp_nivel, xp_proximo, ouro} + vida_max e regiões liberadas."""
    c = carteira(cur, jogador_id)
    b = barra(c["xp"])
    return {**b, "ouro": c["ouro"], "vida_max": vida_maxima(b["nivel"]), "regioes": _regioes(cur, b["nivel"])}


def progresso(jogador_id: int) -> dict:
    with transacao() as cur:
        return resumo(cur, jogador_id)


def creditos_da_partida(cur, partida_id: int) -> dict[int, dict]:
    """xp e ouro que cada jogador ganhou na partida (abates, chefe, fim) — para o resumo do fim."""
    cur.execute("""SELECT jogador_id, sum(xp)::int AS xp, sum(ouro)::int AS ouro FROM progresso_evento
                   WHERE partida_id = %s AND motivo IN ('ABATE', 'CHEFE', 'VITORIA', 'EXTRACAO', 'PARTIDA', 'PVP')
                   GROUP BY jogador_id""", (partida_id,))
    return {r["jogador_id"]: {"xp": r["xp"], "ouro": r["ouro"]} for r in cur.fetchall()}


def historico(jogador_id: int, limite: int = 20) -> list[dict]:
    """Últimos ganhos e gastos (livro-caixa), do mais novo para o mais velho."""
    linhas = consultar("""SELECT e.motivo, e.xp, e.ouro, e.partida_id, c.nome AS carta, e.quantidade, e.detalhe,
                                 e.criado_em
                          FROM progresso_evento e LEFT JOIN carta c ON c.id = e.carta_id
                          WHERE e.jogador_id = %s ORDER BY e.id DESC LIMIT %s""", (jogador_id, limite))
    return [{**l, "criado_em": l["criado_em"].isoformat()} for l in linhas]


# ------------------------------------------------------------------ créditos fora dos gatilhos
def creditar_extracao(cur, partida_id: int, jogador_id: int) -> bool:
    """Para a masmorra (pacote M) chamar se preferir ao gatilho de participacao.resultado.
    Idempotente: a segunda chamada não paga de novo."""
    cur.execute("SELECT fn_creditar_extracao(%s, %s) AS ok", (partida_id, jogador_id))
    return bool(cur.fetchone()["ok"])
