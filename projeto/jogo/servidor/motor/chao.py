"""Itens soltos no chão de uma partida — ponto único usado por drops de inimigo, baús e descarte.

Contrato da v2 (ARQUITETURA_V2.md): dono = pacote B (mochila). Cada unidade solta vira uma
instância de `item` no local CHAO, no tile (x, y) da partida; pilhas maiores que o limite da
carta são divididas em várias (RN22).
"""
from __future__ import annotations


def soltar(cur, partida_id: int, carta_id: int, quantidade: int, x: int, y: int) -> None:
    """Deixa `quantidade` unidades da carta no tile (x, y) da partida, dentro da transação do chamador."""
    cur.execute("SELECT empilha FROM carta WHERE id = %s", (carta_id,))
    linha = cur.fetchone()
    empilha = (linha["empilha"] if isinstance(linha, dict) else linha[0]) if linha else 1
    resto = max(1, quantidade)
    while resto > 0:
        pilha = min(resto, empilha)
        cur.execute("""INSERT INTO item (carta_id, local, x, y, quantidade, partida_id)
                       VALUES (%s, 'CHAO', %s, %s, %s, %s)""", (carta_id, x, y, pilha, partida_id))
        resto -= pilha
