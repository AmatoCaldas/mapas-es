"""Pings no mapa (pacote V): {acao:'ping', x, y, tipo} vira {tipo:'ping', jogador, x, y, ping} para todos.

A sala é exercitada com WebSockets falsos (como em test_turno.py). Requer o banco de desenvolvimento.
"""
from __future__ import annotations

import asyncio
import uuid

import pytest

from motor import contas, partidas, salas
from motor.banco import transacao

PREFIXO = "teste_pi"


class _WSFalso:
    def __init__(self):
        self.recebidas: list[dict] = []

    async def send_json(self, mensagem: dict) -> None:
        self.recebidas.append(mensagem)

    async def close(self, code: int = 1000) -> None:
        pass

    def do_tipo(self, tipo: str) -> list[dict]:
        return [m for m in self.recebidas if m["tipo"] == tipo]


def _jogador() -> dict:
    sufixo = uuid.uuid4().hex[:8]
    return contas.cadastrar(f"{PREFIXO}{sufixo}", f"{PREFIXO}{sufixo}@teste.dev", "segredo123")["jogador"]


@pytest.fixture()
def dupla():
    a, b = _jogador(), _jogador()
    pid = partidas.criar(a["id"], 1, 1)
    partidas.entrar(b["id"], pid, 3)
    salas._pings.clear()
    yield pid, a["id"], b["id"]
    with transacao() as cur:
        cur.execute("""DELETE FROM partida WHERE criada_por IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE %s)""", (PREFIXO + "%",))
        cur.execute("""DELETE FROM usuario WHERE id IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE %s)""", (PREFIXO + "%",))


async def _conectar(pid: int, jogador_id: int) -> _WSFalso:
    ws = _WSFalso()
    await salas.reservar(pid).conectar(ws, jogador_id, {"tipo": "inicio", "eu": jogador_id})
    return ws


async def _sair(pid: int, *conexoes: _WSFalso) -> None:
    for ws in conexoes:
        salas.sair(pid, ws)
    await asyncio.sleep(0.1)


def test_ping_vai_para_todos_com_quem_pingou(dupla):
    pid, a, b = dupla

    async def roteiro():
        wa, wb = await _conectar(pid, a), await _conectar(pid, b)
        await salas._salas[pid].tratar(wa, a, {"acao": "ping", "x": 5, "y": 7, "tipo": "PERIGO"})
        esperado = {"tipo": "ping", "jogador": a, "x": 5, "y": 7, "ping": "PERIGO"}
        assert wa.do_tipo("ping") == [esperado] and wb.do_tipo("ping") == [esperado]
        assert not wa.do_tipo("erro")
        await _sair(pid, wa, wb)
    asyncio.run(roteiro())


@pytest.mark.parametrize("msg, erro", [
    ({"acao": "ping", "x": 5, "y": 7, "tipo": "DANCAR"}, "Mensagem inválida."),
    ({"acao": "ping", "x": 5, "y": 7}, "Mensagem inválida."),
    ({"acao": "ping", "x": "a", "y": 7, "tipo": "VIR"}, "Mensagem inválida."),
    ({"acao": "ping", "x": 5, "tipo": "VIR"}, "Mensagem inválida."),
    ({"acao": "ping", "x": -1, "y": 7, "tipo": "VIR"}, "Ping fora do mapa."),
    ({"acao": "ping", "x": 5, "y": 32, "tipo": "VIR"}, "Ping fora do mapa."),
])
def test_ping_invalido_vira_erro_so_para_quem_mandou(dupla, msg, erro):
    pid, a, b = dupla

    async def roteiro():
        wa, wb = await _conectar(pid, a), await _conectar(pid, b)
        sala = salas._salas[pid]
        await sala.tratar(wa, a, msg)
        assert wa.do_tipo("erro")[-1]["mensagem"] == erro
        assert not wa.do_tipo("ping") and not wb.do_tipo("ping") and not wb.do_tipo("erro")
        await _sair(pid, wa, wb)
    asyncio.run(roteiro())


def test_ping_tem_limite_por_jogador_e_a_janela_libera_de_novo(dupla, monkeypatch):
    pid, a, b = dupla
    relogio = [1000.0]
    monkeypatch.setattr(salas, "_relogio", lambda: relogio[0])

    async def roteiro():
        wa, wb = await _conectar(pid, a), await _conectar(pid, b)
        sala = salas._salas[pid]
        for i in range(salas.PINGS_POR_JANELA + 1):
            await sala.tratar(wa, a, {"acao": "ping", "x": i, "y": 0, "tipo": "VIR"})
        assert len(wb.do_tipo("ping")) == salas.PINGS_POR_JANELA
        assert wa.do_tipo("erro")[-1]["mensagem"] == "Calma: muitos pings seguidos."
        await sala.tratar(wb, b, {"acao": "ping", "x": 1, "y": 1, "tipo": "LOOT"})   # o limite é por jogador
        assert wa.do_tipo("ping")[-1]["jogador"] == b
        relogio[0] += salas.JANELA_PING_S + 0.1
        await sala.tratar(wa, a, {"acao": "ping", "x": 9, "y": 9, "tipo": "ATACAR"})
        assert wb.do_tipo("ping")[-1] == {"tipo": "ping", "jogador": a, "x": 9, "y": 9, "ping": "ATACAR"}
        await _sair(pid, wa, wb)
    asyncio.run(roteiro())


def test_ping_vale_na_vez_dos_inimigos_e_nao_gasta_acao(dupla):
    pid, a, b = dupla
    with transacao() as cur:
        cur.execute("UPDATE partida SET fase = 'INIMIGOS' WHERE id = %s", (pid,))

    async def roteiro():
        wa = await _conectar(pid, a)
        sala = salas._salas[pid]
        await sala.tratar(wa, a, {"acao": "ping", "x": 3, "y": 3, "tipo": "VIR"})
        assert wa.do_tipo("ping") and not wa.do_tipo("erro")
        eu = [j for j in wa.do_tipo("estado")[-1]["estado"]["jogadores"] if j["id"] == a][0]
        assert eu["acoes"] == 2
        await _sair(pid, wa)
    asyncio.run(roteiro())
