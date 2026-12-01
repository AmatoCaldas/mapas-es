"""Simulação de equilíbrio da Masmorra: bots (testes/test_expedicao.py) jogam expedições inteiras.

Cada bot entra no nível mínimo da região (RN31): é a primeira vez de quem acabou de liberar o
lugar, o caso mais difícil. Não é teste do pytest (demora); rode à mão contra o SEU banco:

    PGDATABASE=mapas_z python -m testes.sim_masmorra [regioes] [jogadores] [sementes]
    PGDATABASE=mapas_z python -m testes.sim_masmorra 1,2,3,4 2 7,11,23
"""
from __future__ import annotations

import os
import sys
import time
import uuid

from motor import contas
from motor.banco import transacao
from testes import test_expedicao as te

XP_MINIMO = {1: 0, 2: 300, 3: 1000, 4: 2800}       # nível 1, 3, 5 e 8 (regiao.nivel_minimo)


def _prefixo(regiao: int) -> str:
    return f"simz{regiao}p{os.getpid()}_"      # um por processo: dá para rodar vários em paralelo


def _jogador_da_regiao(regiao: int):
    def novo() -> int:
        sufixo = uuid.uuid4().hex[:8]
        jogador = contas._inserir_conta(f"{_prefixo(regiao)}{sufixo}", f"{_prefixo(regiao)}{sufixo}@teste.dev", te._HASH)
        xp = XP_MINIMO[regiao]
        with transacao() as cur:
            cur.execute("INSERT INTO progresso (jogador_id, xp) VALUES (%s, %s)", (jogador, xp))
        return jogador
    return novo


def _apagar(regiao: int) -> None:
    padrao = _prefixo(regiao).replace("_", r"\_") + "%"
    with transacao() as cur:
        cur.execute("""DELETE FROM partida WHERE criada_por IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE %s)""", (padrao,))
        cur.execute("""DELETE FROM usuario WHERE id IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE %s)""", (padrao,))


def simular(regiao: int, jogadores: int, semente: int) -> dict:
    te._novo_jogador = _jogador_da_regiao(regiao)
    inicio = time.time()
    try:
        r = te.jogar_expedicao(regiao, jogadores, semente=semente, rodadas_max=260)
    finally:
        _apagar(regiao)
    r["segundos"] = round(time.time() - inicio)
    return r


def main() -> None:
    regioes = [int(x) for x in (sys.argv[1] if len(sys.argv) > 1 else "1,2,3,4").split(",")]
    jogadores = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    sementes = [int(x) for x in (sys.argv[3] if len(sys.argv) > 3 else "7,11,23").split(",")]
    print("regiao | jog | semente | situacao | andar | rodadas | chefe | extrairam | morreram | por andar")
    for regiao in regioes:
        for semente in sementes:
            r = simular(regiao, jogadores, semente)
            chefe = f"{r['chefe'][0]}/{r['chefe'][1]}" if r["chefe"] else "-"
            print(f"{regiao} | {jogadores} | {semente} | {r['situacao']} | {r['andar']} | {r['rodadas']} | {chefe} | "
                  f"{r['extrairam']} | {r['morreram']} | {r['rodadas_por_andar']}", flush=True)


if __name__ == "__main__":
    main()
