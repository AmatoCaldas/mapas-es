"""Teste de integração: uma partida jogada de ponta a ponta contra o banco de desenvolvimento.

Requer o banco no ar (python banco_dev.py iniciar). Cada execução usa jogadores novos.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid

import httpx
import pytest
import uvicorn
from websockets.sync.client import connect

import main
from main import app
from motor import partidas
from motor.banco import transacao
from motor.grade import distancia

# Servidor real numa thread: o TestClient do Starlette põe cada WebSocket num event loop
# próprio, o que não reflete o uvicorn (um loop só, compartilhado pela sala).
PORTA_TESTE = int(os.environ.get("MAPAS_PORTA_TESTE", "8011"))   # agentes em paralelo usam portas diferentes
URL = f"http://127.0.0.1:{PORTA_TESTE}"
_servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORTA_TESTE, log_level="warning"))
_thread_servidor = threading.Thread(target=_servidor.run, daemon=True)
_thread_servidor.start()
for _ in range(50):
    if _servidor.started:
        break
    time.sleep(0.1)
cliente = httpx.Client(base_url=URL, timeout=15)


class _WS:
    """Cliente WebSocket com o mesmo jeitão do TestClient (send_json/receive_json), com timeout."""
    def __init__(self, caminho: str, token: str | None = None):
        self._ws = connect(f"ws://127.0.0.1:{PORTA_TESTE}{caminho}", open_timeout=10)
        if token is not None:                 # o cliente manda o token na 1ª mensagem
            self.send_json({"token": token})

    def send_text(self, texto: str) -> None:
        self._ws.send(texto)

    def send_json(self, dados: dict) -> None:
        self._ws.send(json.dumps(dados))

    def receive_json(self) -> dict:
        return json.loads(self._ws.recv(timeout=10))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._ws.close()


def _novo_jogador(apelido_base: str) -> dict:
    sufixo = uuid.uuid4().hex[:8]
    r = cliente.post("/api/cadastro", json={"apelido": f"{apelido_base}{sufixo}",
                                            "email": f"{apelido_base}{sufixo}@teste.dev", "senha": "segredo123"})
    assert r.status_code == 200, r.text
    return r.json()


def _ler_ate(ws, tipo: str) -> dict:
    for _ in range(20):
        msg = ws.receive_json()
        if msg["tipo"] == tipo:
            return msg
    raise AssertionError(f"mensagem {tipo} não chegou")


@pytest.fixture(scope="module", autouse=True)
def _desligar_servidor():
    """Desliga o uvicorn ao fim do módulo (sem isso ele morre no meio de uma resposta ao sair)."""
    yield
    _servidor.should_exit = True
    _thread_servidor.join(timeout=10)


@pytest.fixture(autouse=True)
def _sem_limite_de_tentativas():
    """Os testes cadastram várias contas do mesmo IP; o limite é testado à parte."""
    main.limite_login._tentativas.clear()
    main.limite_login_ip._tentativas.clear()
    main.limite_cadastro._tentativas.clear()


@pytest.fixture()
def dupla():
    a, b = _novo_jogador("teste_a"), _novo_jogador("teste_b")
    cab_a = {"Authorization": f"Bearer {a['token']}"}
    cab_b = {"Authorization": f"Bearer {b['token']}"}
    pid = cliente.post("/api/partidas", json={"regiao_id": 1, "classe_id": 1}, headers=cab_a).json()["partida_id"]
    r = cliente.post(f"/api/partidas/{pid}/entrar", json={"classe_id": 3}, headers=cab_b)
    assert r.status_code == 200, r.text
    yield pid, a, b, cab_a, cab_b
    _apagar_jogadores_de_teste()


def _apagar_jogadores_de_teste():
    """Remove partidas e contas criadas pelos testes (o lobby real não deve vê-las)."""
    with transacao() as cur:
        cur.execute("""DELETE FROM partida WHERE criada_por IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\_%' OR apelido LIKE 'dbg%')""")
        cur.execute("""DELETE FROM usuario WHERE id IN
                       (SELECT usuario_id FROM jogador WHERE apelido LIKE 'teste\_%' OR apelido LIKE 'dbg%')""")


def test_cadastro_rejeita_senha_curta():
    r = cliente.post("/api/cadastro", json={"apelido": "x", "email": "x@teste.dev", "senha": "123"})
    assert r.status_code == 400 and "entre 8 e 72" in r.json()["erro"]


@pytest.mark.parametrize("apelido", ["<img src=x onerror=alert(1)>", "ab", "nome com espaço", "x" * 21])
def test_cadastro_rejeita_apelido_invalido(apelido):
    r = cliente.post("/api/cadastro", json={"apelido": apelido, "email": "y@teste.dev", "senha": "segredo123"})
    assert r.status_code == 400 and "apelido" in r.json()["erro"]


def test_token_adulterado_e_recusado():
    a = _novo_jogador("teste_t")
    carga, assinatura = a["token"].split(".")
    falso = f"{carga[:-2]}xx.{assinatura}"
    for token in (falso, "lixo", "a.b", a["token"] + "0"):
        r = cliente.get("/api/lobby", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 400 and "Sessão" in r.json()["erro"], token
    assert cliente.get("/api/lobby", headers={"Authorization": f"Bearer {a['token']}"}).status_code == 200
    _apagar_jogadores_de_teste()


def test_login_tem_limite_de_tentativas():
    codigos = [cliente.post("/api/login", json={"email": "ninguem@teste.dev", "senha": "errada123"}).status_code
               for _ in range(main.limite_login.maximo + 1)]
    assert codigos[:-1] == [400] * main.limite_login.maximo and codigos[-1] == 429


def test_limite_de_login_e_por_conta():
    """Outra conta (mesmo IP) continua podendo errar a senha: o bloqueio é da conta atacada."""
    for _ in range(main.limite_login.maximo):
        cliente.post("/api/login", json={"email": "alvo@teste.dev", "senha": "errada123"})
    r = cliente.post("/api/login", json={"email": "alvo@teste.dev", "senha": "errada123"})
    assert r.status_code == 429
    r = cliente.post("/api/login", json={"email": "outra@teste.dev", "senha": "errada123"})
    assert r.status_code == 400


def test_login_certo_nao_gasta_a_cota():
    a = _novo_jogador("teste_l")
    for _ in range(main.limite_login.maximo + 3):
        r = cliente.post("/api/login", json={"email": f"{a['jogador']['apelido']}@teste.dev", "senha": "segredo123"})
        assert r.status_code == 200, r.text
    _apagar_jogadores_de_teste()


def test_cadastro_repetido_tem_mensagem_amigavel():
    a = _novo_jogador("teste_r")
    apelido = a["jogador"]["apelido"]
    r = cliente.post("/api/cadastro", json={"apelido": apelido + "x", "email": f"{apelido}@teste.dev", "senha": "segredo123"})
    assert r.status_code == 400 and r.json()["erro"] == "Este e-mail já está cadastrado."
    r = cliente.post("/api/cadastro", json={"apelido": apelido, "email": f"outro{apelido}@teste.dev", "senha": "segredo123"})
    assert r.status_code == 400 and "apelido já está em uso" in r.json()["erro"]
    _apagar_jogadores_de_teste()


def test_saude_e_cabecalhos_de_seguranca():
    r = cliente.get("/api/saude")
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert r.headers["x-content-type-options"] == "nosniff" and "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_ws_sem_token_valido_e_fechado(dupla):
    pid, a, b, *_ = dupla
    with _WS(f"/ws/{pid}", "token-falso") as ws:
        assert ws.receive_json()["tipo"] == "erro"
    c = _novo_jogador("teste_c")                       # conta válida, mas fora da partida
    with _WS(f"/ws/{pid}", c["token"]) as ws:
        assert ws.receive_json()["mensagem"] == "Você não está nesta partida."


def test_corpo_grande_ou_sem_tamanho_e_recusado():
    r = cliente.post("/api/login", content=b'{"email":"' + b"a" * 20000 + b'","senha":"x"}',
                     headers={"Content-Type": "application/json"})
    assert r.status_code == 413

    def pedacos():
        yield b'{"email":"a@b.c",'
        yield b'"senha":"segredo123"}'
    r = cliente.post("/api/login", content=pedacos(), headers={"Content-Type": "application/json"})
    assert r.status_code == 411


def test_token_com_caractere_estranho_nao_quebra():
    r = cliente.get("/api/lobby", headers={"Authorization": "Bearer abc.déf".encode("utf-8")})
    assert r.status_code == 400


def test_ws_inundacao_derruba_so_quem_inundou(dupla):
    pid, a, b, *_ = dupla
    with _WS(f"/ws/{pid}", a["token"]) as ws_a, _WS(f"/ws/{pid}", b["token"]) as ws_b:
        _ler_ate(ws_a, "estado")
        _ler_ate(ws_b, "estado")
        with pytest.raises(Exception):  # noqa: B017 (fecha com ConnectionClosed ou erro de envio, conforme o tempo)
            for _ in range(100):
                ws_a.send_text("{}")
            for _ in range(200):
                ws_a.receive_json()
        for _ in range(30):                          # o send pode falhar ainda no meio do fechamento:
            if ws_a._ws.close_code is not None:      # espera o handshake terminar para ler o código
                break
            time.sleep(0.1)
        assert ws_a._ws.close_code == 4429
        ws_b.send_json({"acao": "pronto"})           # o parceiro segue jogando
        _ler_ate(ws_b, "estado")


def test_ws_mensagem_malformada_nao_derruba_a_sala(dupla):
    pid, a, *_ = dupla
    with _WS(f"/ws/{pid}", a["token"]) as ws:
        _ler_ate(ws, "estado")
        for lixo in ("não é json", "[1, 2]", "[" * 3000, '{"acao": "mover", "x": 1e999, "y": 0}',
                     json.dumps({"acao": "mover", "x": "a"}),
                     json.dumps({"acao": "lancar", "carta": None, "x": 1, "y": 1}),
                     json.dumps({"acao": "mover", "x": 10**9, "y": 0}), json.dumps({"acao": "voar"})):
            ws.send_text(lixo)
            assert _ler_ate(ws, "erro")["mensagem"] in ("Mensagem inválida.", "Ação desconhecida.")
        ws.send_json({"acao": "pronto"})                # a conexão segue viva e aceita ação válida
        _ler_ate(ws, "estado")


def test_classe_repetida_na_mesma_partida_e_barrada(dupla):
    pid, *_ = dupla
    c = _novo_jogador("teste_c")
    r = cliente.post(f"/api/partidas/{pid}/entrar", json={"classe_id": 1},
                     headers={"Authorization": f"Bearer {c['token']}"})
    assert r.status_code == 400 and r.json()["erro"].startswith("RN17")
    assert "uq_" not in r.json()["erro"]                  # o nome da constraint não vai para o jogador


def test_partida_completa_em_dupla(dupla):
    pid, a, b, cab_a, _ = dupla
    estado = partidas.estado(pid)
    assert len(estado["jogadores"]) == 2 and len(estado["inimigos"]) == 6 and len(estado["chao"]) == 8
    eu = next(j for j in estado["jogadores"] if j["id"] == a["jogador"]["id"])
    assert eu["classe"] == "Guerreiro" and eu["passos"] == 3

    with _WS(f"/ws/{pid}", a["token"]) as ws_a, _WS(f"/ws/{pid}", b["token"]) as ws_b:
        inicio = _ler_ate(ws_a, "inicio")
        assert len(inicio["mapa"]) == 32 and inicio["eu"] == a["jogador"]["id"]
        _ler_ate(ws_a, "estado")
        _ler_ate(ws_b, "inicio")

        # mover 1 tile para um vizinho livre
        livres = {(x, y) for y, linha in enumerate(inicio["mapa"]) for x, t in enumerate(linha) if t not in (5, 6)}
        ocupado = {(j["x"], j["y"]) for j in estado["jogadores"]} | {(i["x"], i["y"]) for i in estado["inimigos"]}
        destino = next(p for p in [(eu["x"] + 1, eu["y"]), (eu["x"], eu["y"] - 1), (eu["x"] - 1, eu["y"])]
                       if p in livres and p not in ocupado)
        ws_a.send_json({"acao": "mover", "x": destino[0], "y": destino[1]})
        mov = _ler_ate(ws_b, "movimento")                     # o parceiro vê o movimento
        assert mov["caminho"][-1] == list(destino)
        _ler_ate(ws_a, "movimento")
        atual = _ler_ate(ws_a, "estado")["estado"]           # o estado que vem depois do movimento
        assert next(j for j in atual["jogadores"] if j["id"] == a["jogador"]["id"])["passos"] == 2

        # carta num tile vazio: o gatilho recusa e só quem jogou recebe o erro
        vazio = next(p for p in livres if p not in ocupado and distancia(p, destino) == 1)
        ws_a.send_json({"acao": "lancar", "carta": 3, "x": vazio[0], "y": vazio[1]})
        erro = _ler_ate(ws_a, "erro")
        assert erro["mensagem"].startswith("RN13")

        # escudo no próprio tile: aceito
        ws_a.send_json({"acao": "lancar", "carta": 11, "x": destino[0], "y": destino[1]})
        jog = _ler_ate(ws_b, "jogada")
        assert jog["categoria"] == "DEFESA" and jog["efeito"] == 5

        # os dois prontos → fase dos inimigos → rodada 2
        ws_a.send_json({"acao": "pronto"})
        ws_b.send_json({"acao": "pronto"})
        fase = _ler_ate(ws_a, "fase_inimigos")
        assert fase["rodada"] == 2 and fase["situacao"] == "EM_ANDAMENTO"
        final = partidas.estado(pid)
        assert final["rodada"] == 2 and final["fase"] == "JOGADORES"
        assert all(j["acoes"] == 2 and not j["pronto"] for j in final["jogadores"])
