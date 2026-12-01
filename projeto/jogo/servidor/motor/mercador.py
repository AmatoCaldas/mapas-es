"""O Mercador ("What're ya buyin'?"): comprar, vender, melhorar arma e ampliar mochila/baú/bolso.

Cada transação é uma linha em `progresso_evento` e quem calcula o preço é o banco
(sql/15_progressao.sql): estoque do dia, metade na venda, custo da melhoria e da ampliação,
saldo nunca negativo (RN30), nada no meio da expedição (RN32) e os limites (RN33).
Aqui fica o que acontece com os itens depois que o banco aceita o pagamento.
"""
from __future__ import annotations

from typing import Optional

from . import mochila, progressao
from .banco import RegraErro, transacao

TIPOS_AMPLIACAO = ("MOCHILA", "BAU", "BOLSO")
LOCAIS_DO_JOGADOR = ("MOCHILA", "BAU", "BOLSO")

_CAMPOS_CARTA = """c.id AS carta_id, c.nome, coalesce(c.descricao, '') AS descricao, c.categoria, c.tipo_item,
                   c.raridade, coalesce(c.icone, '') AS icone, c.forma, c.largura, c.altura, c.empilha,
                   coalesce(ca.dano, cd.bloqueio, cs.cura, 0) AS valor, c.alcance, c.area, c.municao, c.efeito,
                   c.efeito_duracao, c.padrao, c.padrao_params, c.bonus"""   # a vitrine desenha a peça (v3)
_SUBCLASSES = """LEFT JOIN carta_ataque ca ON ca.carta_id = c.id
                 LEFT JOIN carta_defesa cd ON cd.carta_id = c.id
                 LEFT JOIN carta_suporte cs ON cs.carta_id = c.id"""


# ------------------------------------------------------------------ leitura
def _estoque(cur) -> list[dict]:
    """Estoque do dia com tudo que a vitrine mostra; a oferta vem primeiro, o básico por último."""
    cur.execute(f"""SELECT {_CAMPOS_CARTA}, e.lote, e.preco, c.preco AS preco_cheio, e.oferta
                    FROM fn_estoque_mercador(fn_dia_mercador()) e
                    JOIN carta c ON c.id = e.carta_id {_SUBCLASSES}
                    ORDER BY e.oferta DESC, e.ordem <= 0, e.ordem""")
    return [dict(r) for r in cur.fetchall()]


def _precos(cur, jogador_id: int) -> list[dict]:
    """Quanto cada item do jogador vale na venda e quanto custa o próximo nível (só armas)."""
    cur.execute("""SELECT i.id AS item_id, fn_valor_venda(i.id) AS venda,
                          CASE WHEN c.tipo_item = 'ARMA' AND i.nivel < 5
                               THEN fn_custo_melhoria(c.id, i.nivel + 1) END AS melhoria
                   FROM item i JOIN carta c ON c.id = i.carta_id
                   WHERE i.jogador_id = %s AND i.local IN ('MOCHILA', 'BAU', 'BOLSO') AND i.partida_id IS NULL
                   ORDER BY i.id""", (jogador_id,))
    return [dict(r) for r in cur.fetchall()]


def _ampliacoes(cur, jogador_id: int, nivel: int) -> list[dict]:
    cur.execute("SELECT largura, altura, bau_capacidade, bolso FROM mochila WHERE jogador_id = %s", (jogador_id,))
    m = cur.fetchone()
    atual = {"MOCHILA": f"{m['largura']}×{m['altura']}", "BAU": str(m["bau_capacidade"]),
             "BOLSO": "sim" if m["bolso"] else "não"}
    lista = []
    for tipo in TIPOS_AMPLIACAO:
        cur.execute("SELECT * FROM fn_proxima_ampliacao(%s, %s)", (jogador_id, tipo))
        a = cur.fetchone()
        proxima = None
        if a:
            proxima = {"MOCHILA": f"{a['largura']}×{a['altura']}", "BAU": str(a["bau_capacidade"]),
                       "BOLSO": "sim"}[tipo]
        lista.append({"tipo": tipo, "atual": atual[tipo], "proxima": proxima,
                      "custo": a["custo"] if a else None, "nivel_minimo": a["nivel_minimo"] if a else None,
                      "liberada": bool(a) and nivel >= a["nivel_minimo"]})
    return lista


def _estado(cur, jogador_id: int) -> dict:
    mochila.garantir_kit(cur, jogador_id)
    prog = progressao.resumo(cur, jogador_id)
    cur.execute("""SELECT fn_dia_mercador() AS dia, fn_em_partida(%s) AS em_partida,
                          ((fn_dia_mercador() + 1)::timestamp AT TIME ZONE 'America/Sao_Paulo') AS renova_em""",
                (jogador_id,))
    tempo = cur.fetchone()
    return {"progresso": prog, "ouro": prog["ouro"], "dia": tempo["dia"].isoformat(),
            "renova_em": tempo["renova_em"].isoformat(), "em_partida": tempo["em_partida"],
            "estoque": _estoque(cur), "precos": _precos(cur, jogador_id),
            "ampliacoes": _ampliacoes(cur, jogador_id, prog["nivel"]),
            "mochila": mochila.estado(cur, jogador_id)}


def ver(jogador_id: int) -> dict:
    """GET /api/mercador: carteira, estoque do dia, preço de venda/melhoria de cada item, ampliações e a mochila."""
    with transacao() as cur:
        return _estado(cur, jogador_id)


def _com_transacao(jogador_id: int, transacao_: dict) -> dict:
    return {**ver(jogador_id), "transacao": transacao_}


# ------------------------------------------------------------------ escrita
def _pagar(cur, jogador_id: int, motivo: str, carta_id: Optional[int] = None, item_id: Optional[int] = None,
           quantidade: Optional[int] = None, detalhe: Optional[str] = None) -> dict:
    """Lança a transação no livro-caixa; o gatilho calcula o preço e recusa saldo negativo."""
    cur.execute("""INSERT INTO progresso_evento (jogador_id, motivo, carta_id, item_id, quantidade, detalhe)
                   VALUES (%s, %s, %s, %s, %s, %s) RETURNING ouro, quantidade, carta_id""",
                (jogador_id, motivo, carta_id, item_id, quantidade, detalhe))
    return dict(cur.fetchone())


def _item(cur, jogador_id: int, item_id: int) -> dict:
    cur.execute("""SELECT i.*, c.nome, c.empilha, c.tipo_item FROM item i JOIN carta c ON c.id = i.carta_id
                   WHERE i.id = %s FOR UPDATE OF i""", (item_id,))
    item = cur.fetchone()
    if (not item or item["jogador_id"] != jogador_id or item["local"] not in LOCAIS_DO_JOGADOR
            or item["partida_id"] is not None):
        raise RegraErro("Esse item não está com você.")
    return dict(item)


def _guardar_no_bau(cur, jogador_id: int, carta_id: int, quantidade: int) -> None:
    """O que não coube na mochila vai para o baú (em pilhas), se houver lugar."""
    cur.execute("SELECT empilha FROM carta WHERE id = %s", (carta_id,))
    empilha = cur.fetchone()["empilha"]
    pilhas = -(-quantidade // empilha)
    cur.execute("""SELECT m.bau_capacidade - (SELECT count(*) FROM item WHERE jogador_id = %s AND local = 'BAU') AS livre
                   FROM mochila m WHERE m.jogador_id = %s FOR UPDATE""", (jogador_id, jogador_id))
    if cur.fetchone()["livre"] < pilhas:
        raise RegraErro("Não cabe na mochila nem no baú: abra espaço antes de comprar.")
    while quantidade > 0:
        pilha = min(quantidade, empilha)
        cur.execute("INSERT INTO item (carta_id, jogador_id, local, quantidade) VALUES (%s, %s, 'BAU', %s)",
                    (carta_id, jogador_id, pilha))
        quantidade -= pilha


def comprar(jogador_id: int, carta_id: int) -> dict:
    """Compra 1 lote do estoque do dia: vai para a mochila (encaixe automático) e o resto para o baú."""
    with transacao() as cur:
        mochila.garantir_kit(cur, jogador_id)
        paga = _pagar(cur, jogador_id, "COMPRA", carta_id=carta_id)
        _, resto = mochila.guardar(cur, jogador_id, carta_id, paga["quantidade"], None)
        if resto:
            _guardar_no_bau(cur, jogador_id, carta_id, resto)
        cur.execute("SELECT nome FROM carta WHERE id = %s", (carta_id,))
        nome = cur.fetchone()["nome"]
    destino = "mochila" if not resto else "baú" if resto == paga["quantidade"] else "mochila e baú"
    return _com_transacao(jogador_id, {"motivo": "COMPRA", "ouro": paga["ouro"], "carta": nome,
                                       "quantidade": paga["quantidade"], "destino": destino})


def vender(jogador_id: int, item_id: int, quantidade: Optional[int] = None) -> dict:
    """Vende a pilha inteira (ou parte dela) de um item garantido da mochila, do baú ou do bolso."""
    with transacao() as cur:
        item = _item(cur, jogador_id, item_id)
        qtd = item["quantidade"] if quantidade is None else quantidade
        if not 1 <= qtd <= item["quantidade"]:
            raise RegraErro(f"Quantidade inválida: você tem {item['quantidade']}.")
        paga = _pagar(cur, jogador_id, "VENDA", item_id=item_id, quantidade=qtd)
        if qtd == item["quantidade"]:
            cur.execute("DELETE FROM item WHERE id = %s", (item_id,))
        else:
            cur.execute("UPDATE item SET quantidade = quantidade - %s WHERE id = %s", (qtd, item_id))
    return _com_transacao(jogador_id, {"motivo": "VENDA", "ouro": paga["ouro"], "carta": item["nome"],
                                       "quantidade": qtd})


def melhorar(jogador_id: int, item_id: int) -> dict:
    """+1 nível na arma (até 5): soma 1 no dano/bloqueio a cada nível (fn_processar_jogada soma `nivel`)."""
    with transacao() as cur:
        item = _item(cur, jogador_id, item_id)
        paga = _pagar(cur, jogador_id, "MELHORIA", item_id=item_id)
        cur.execute("UPDATE item SET nivel = nivel + 1 WHERE id = %s RETURNING nivel", (item_id,))
        nivel = cur.fetchone()["nivel"]
    return _com_transacao(jogador_id, {"motivo": "MELHORIA", "ouro": paga["ouro"], "carta": item["nome"],
                                       "nivel": nivel})


def ampliar(jogador_id: int, tipo: str) -> dict:
    """Próximo passo de MOCHILA (6×4 → 7×5 → 8×6 → 9×7), BAU (+20) ou BOLSO (desbloqueia)."""
    if tipo not in TIPOS_AMPLIACAO:
        raise RegraErro("Ampliação desconhecida.")
    with transacao() as cur:
        mochila.garantir_kit(cur, jogador_id)
        cur.execute("SELECT 1 FROM mochila WHERE jogador_id = %s FOR UPDATE", (jogador_id,))   # um passo por vez
        cur.execute("SELECT * FROM fn_proxima_ampliacao(%s, %s)", (jogador_id, tipo))
        passo = cur.fetchone()
        paga = _pagar(cur, jogador_id, "AMPLIACAO", detalhe=tipo)      # sem próximo passo, o banco recusa
        if tipo == "MOCHILA":
            cur.execute("UPDATE mochila SET largura = %s, altura = %s WHERE jogador_id = %s",
                        (passo["largura"], passo["altura"], jogador_id))
        elif tipo == "BAU":
            cur.execute("UPDATE mochila SET bau_capacidade = %s WHERE jogador_id = %s",
                        (passo["bau_capacidade"], jogador_id))
        else:
            cur.execute("UPDATE mochila SET bolso = true WHERE jogador_id = %s", (jogador_id,))
    return _com_transacao(jogador_id, {"motivo": "AMPLIACAO", "ouro": paga["ouro"], "tipo": tipo,
                                       "passo": passo["passo"]})

