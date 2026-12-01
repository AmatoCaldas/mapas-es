"""Servidor do jogo MAPAS (FastAPI).

Uso (a partir desta pasta):  python main.py   → http://localhost:8001
Conexão com o banco pelas variáveis PG* (padrão: banco de desenvolvimento, porta 5499).
Em produção (Docker) também serve o cliente já compilado (MAPAS_ESTATICO) na mesma origem.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import os
from contextlib import asynccontextmanager
from typing import Annotated, Literal, Optional, Union

import uvicorn
from fastapi import FastAPI, Header, Path, Request, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from motor import contas, mercador, mochila, partidas, perfil, progressao, pvpve, salas, sessao, turno
from motor.banco import RegraErro, consultar
from motor.limite import Balde, Limite, MuitasTentativas

log = logging.getLogger("mapas")
PRODUCAO = os.environ.get("MAPAS_PRODUCAO") == "1"
ESTATICO = os.environ.get("MAPAS_ESTATICO", "")
ESPERA_TOKEN_WS_S = 2            # o cliente manda o token assim que abre: 2 s sobram
# WebSockets aceitos e ainda sem token (anônimos): acima disso a conexão é recusada na hora. Sem o
# teto, 300 sockets anônimos segurados ocupavam todo o limit_concurrency e a API inteira dava 503.
MAX_WS_PENDENTES = int(os.environ.get("MAPAS_WS_PENDENTES", "64"))
# conexões simultâneas do uvicorn (cada jogador online segura 1 WebSocket)
LIMITE_CONCORRENCIA = int(os.environ.get("MAPAS_LIMITE_CONCORRENCIA", "2000"))
TAMANHO_MAX_WS = 4096            # as mensagens do jogo têm poucas dezenas de bytes
TAMANHO_MAX_CORPO = 8192         # login/cadastro/criar partida: bem menos que isso
MSGS_WS_POR_S, RAJADA_WS = 5, 15
ID_MAX = 2**31 - 1
ITEM_MAX = 2**63 - 1             # item.id é bigint

@asynccontextmanager
async def _ciclo_de_vida(_app):
    """Vigia de abandono: partida em andamento sem ninguém conectado há 15 min vira ABANDONADA."""
    vigia = asyncio.create_task(salas.vigiar_abandono())
    yield
    vigia.cancel()


app = FastAPI(title="MAPAS — servidor do jogo", docs_url=None if PRODUCAO else "/docs",
              redoc_url=None, openapi_url=None if PRODUCAO else "/openapi.json", lifespan=_ciclo_de_vida)
# Só as falhas de login contam. A chave principal é a CONTA: atrás do Traefik em modo ingress do
# Swarm todo cliente chega com o mesmo IP interno, então o limite por IP vira um teto geral.
limite_login = Limite(maximo=int(os.environ.get("MAPAS_LIMITE_LOGIN", "10")), janela_s=600)
limite_login_ip = Limite(maximo=int(os.environ.get("MAPAS_LIMITE_LOGIN_IP", "120")), janela_s=60)
limite_cadastro = Limite(maximo=int(os.environ.get("MAPAS_LIMITE_CADASTRO", "200")), janela_s=3600)
# Entradas na sala por conta: conectar e desconectar em laço força estado para a sala inteira
limite_ws = Limite(maximo=int(os.environ.get("MAPAS_LIMITE_WS", "30")), janela_s=60)
# Partidas novas por conta: criar e desistir em laço gravava dezenas de linhas por partida no Postgres
# compartilhado (sem limite, ~10 partidas/s por conta). O vigia apaga as que ninguém jogou.
limite_criar = Limite(maximo=int(os.environ.get("MAPAS_LIMITE_CRIAR", "6")), janela_s=60)
limite_criar_hora = Limite(maximo=int(os.environ.get("MAPAS_LIMITE_CRIAR_HORA", "40")), janela_s=3600)
# Desistir pela rota: cada pedido passa pela trava da sala daquela partida
limite_desistir = Limite(maximo=int(os.environ.get("MAPAS_LIMITE_DESISTIR", "10")), janela_s=60)
_ws_pendentes = 0

class LimiteDeCorpo:
    """Recusa corpos grandes (413) ou sem Content-Length (411) antes de o FastAPI ler tudo na memória."""

    def __init__(self, app, maximo: int):
        self.app, self.maximo = app, maximo

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] in ("POST", "PUT", "PATCH"):
            tamanho = dict(scope["headers"]).get(b"content-length", b"")
            status = 411 if not tamanho.isdigit() else 413 if int(tamanho) > self.maximo else 0
            if status:
                resposta = JSONResponse(status_code=status, content={"erro": "Requisição recusada."})
                return await resposta(scope, receive, send)
        return await self.app(scope, receive, send)


app.add_middleware(LimiteDeCorpo, maximo=TAMANHO_MAX_CORPO)

CABECALHOS_SEGURANCA = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                                "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"),
}


if PRODUCAO:   # sem includeSubDomains: o domínio pai é compartilhado com outros sistemas
    CABECALHOS_SEGURANCA["Strict-Transport-Security"] = "max-age=31536000"


@app.middleware("http")
async def _cabecalhos(request: Request, chamar_proximo):
    resposta = await chamar_proximo(request)
    resposta.headers.update(CABECALHOS_SEGURANCA)
    caminho = request.url.path
    if caminho.startswith("/api/"):
        resposta.headers["Cache-Control"] = "no-store"
    elif caminho == "/" or caminho.endswith(".html"):
        resposta.headers["Cache-Control"] = "no-cache"   # depois de um deploy, pega o index novo
    return resposta


@app.exception_handler(RegraErro)
async def _regra(_: Request, erro: RegraErro):
    return JSONResponse(status_code=429 if isinstance(erro, MuitasTentativas) else 400, content={"erro": str(erro)})


def _jogador(authorization: Optional[str]) -> dict:
    token = (authorization or "").removeprefix("Bearer ").strip()
    return contas.jogador_da_sessao(token)


def _contar(chave: str, *limites: Limite) -> None:
    """Recusa (429) se a chave esgotou algum dos limites; senão conta esta tentativa em todos."""
    for limite in limites:
        limite.conferir(chave)
    for limite in limites:
        limite.registrar(chave)


def _ip(request: Request) -> str:
    """Chave do limite de tentativas: o IP do cliente (IPv6 agrupado por /64)."""
    try:
        ip = ipaddress.ip_address(request.client.host if request.client else "")
    except ValueError:
        return "?"
    return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 else str(ip)


class Login(BaseModel):
    email: str = Field(max_length=120)
    senha: str = Field(max_length=200)


class Cadastro(Login):
    apelido: str = Field(max_length=40)


class NovaPartida(BaseModel):
    regiao_id: int = Field(ge=1, le=32767)
    classe_id: int = Field(ge=1, le=32767)
    segundos_turno: int = Field(default=turno.SEGUNDOS_PADRAO, ge=0, le=turno.SEGUNDOS_MAX)   # 0 = sem limite
    # MASMORRA: expedição de andares (motor/expedicao.py); PVPVE: Mapa do Chefe (motor/pvpve.py)
    modo: Literal["CLASSICO", "MASMORRA", "PVPVE"] = "CLASSICO"


class Entrada(BaseModel):
    classe_id: int = Field(ge=1, le=32767)
    # só no Mapa do Chefe: número do grupo com vaga ou 'novo' (sem: o 1º grupo com vaga)
    grupo: Optional[Union[Literal["novo"], Annotated[int, Field(ge=1, le=pvpve.MAX_GRUPOS)]]] = None


class ItemAlvo(BaseModel):
    item: int = Field(ge=1, le=ITEM_MAX)


class MoverItem(ItemAlvo):
    local: Literal["MOCHILA", "BAU", "BOLSO"] = "MOCHILA"
    x: Optional[int] = Field(None, ge=0, le=31)      # sem x/y na mochila: encaixe automático
    y: Optional[int] = Field(None, ge=0, le=31)
    rotacao: Optional[int] = Field(None, ge=0, le=3)   # v3: 0–3 passos de 90° no sentido horário
    girado: bool = False                               # v2 (compatibilidade): true = rotação 1

    def rotacao_pedida(self) -> int:
        return self.rotacao if self.rotacao is not None else int(self.girado)


class CombinarItem(ItemAlvo):
    alvo: int = Field(ge=1, le=ITEM_MAX)


class Compra(BaseModel):
    carta: int = Field(ge=1, le=32767)


class Venda(ItemAlvo):
    quantidade: Optional[int] = Field(None, ge=1, le=20)     # sem quantidade: a pilha inteira


class Ampliacao(BaseModel):
    tipo: Literal["MOCHILA", "BAU", "BOLSO"]


async def _em_thread(funcao, *args):
    return await asyncio.to_thread(funcao, *args)


@app.get("/api/saude")
async def saude():
    await _em_thread(consultar, "SELECT 1 AS ok")
    return {"ok": True}


@app.post("/api/login")
async def login(dados: Login, request: Request):
    conta, ip = dados.email.strip().lower(), _ip(request)
    limite_login.conferir(conta)
    limite_login_ip.conferir(ip)
    try:
        sessao = await _em_thread(contas.login, dados.email, dados.senha)
    except RegraErro:
        limite_login.registrar(conta)
        limite_login_ip.registrar(ip)
        raise
    return {**sessao, "partida_atual": await _em_thread(partidas.partida_atual, sessao["jogador"]["id"])}


@app.post("/api/cadastro")
async def cadastro(dados: Cadastro, request: Request):
    limite_cadastro.conferir(_ip(request))
    limite_cadastro.registrar(_ip(request))
    sessao = await _em_thread(contas.cadastrar, dados.apelido, dados.email, dados.senha)
    return {**sessao, "partida_atual": None}


@app.get("/api/lobby")
async def lobby(authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    abertas = await _em_thread(partidas.abertas)
    sessoes = await _em_thread(pvpve.sessoes_abertas)
    return {
        # o Mapa do Chefe vem com grupos e vagas (12, 3 por grupo), na lista geral e na própria
        "partidas": [p for p in abertas if p.get("modo") != pvpve.PVPVE] + sessoes,
        "pvpve": sessoes,
        "classes": await _em_thread(partidas.classes),
        "regioes": await _em_thread(partidas.regioes),
        "partida_atual": await _em_thread(partidas.partida_atual, eu["id"]),
    }


@app.post("/api/partidas")
async def criar_partida(dados: NovaPartida, authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    _contar(str(eu["id"]), limite_criar, limite_criar_hora)
    await _em_thread(sessao.conferir_bloqueio, eu["id"])   # RN50 (o gatilho confere de novo)
    turno.validar_segundos(dados.segundos_turno)          # antes de criar: não sobra partida pela metade
    if dados.modo == pvpve.PVPVE and dados.segundos_turno < pvpve.SEGUNDOS_MIN:
        raise RegraErro(f"RN43: o Mapa do Chefe exige timer de pelo menos {pvpve.SEGUNDOS_MIN} s por rodada.")
    partida_id = await _em_thread(partidas.criar, eu["id"], dados.regiao_id, dados.classe_id, dados.modo)
    await _em_thread(turno.definir_segundos, partida_id, dados.segundos_turno)
    return {"partida_id": partida_id}


@app.post("/api/partidas/{partida_id}/entrar")
async def entrar(dados: Entrada, partida_id: int = Path(ge=1, le=ID_MAX), authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    await _em_thread(sessao.conferir_bloqueio, eu["id"])   # RN50 (o gatilho confere de novo)
    await _em_thread(partidas.entrar, eu["id"], partida_id, dados.classe_id, dados.grupo)
    return {"partida_id": partida_id}


# ------------------------------------------------------------------ sessão (pacote S1, v3)
@app.get("/api/sessao")
async def minha_sessao(authorization: Optional[str] = Header(None)):
    """Volta obrigatória: com `partida_atual`, o cliente vai direto para a partida. Bloqueio da RN50."""
    eu = _jogador(authorization)
    return await _em_thread(sessao.situacao, eu["id"])


@app.post("/api/sessao/realocados/vistos")
async def realocados_vistos(authorization: Optional[str] = Header(None)):
    """O jogador leu o aviso dos itens que a v3 mudou de lugar (formas novas)."""
    eu = _jogador(authorization)
    return {"vistos": await _em_thread(sessao.marcar_realocados_vistos, eu["id"])}


@app.post("/api/partidas/{partida_id}/desistir")
async def desistir(partida_id: int = Path(ge=1, le=ID_MAX), authorization: Optional[str] = Header(None)):
    """Desistir sem estar na sala (tela "você está numa partida"): o grupo é avisado se estiver lá."""
    eu = _jogador(authorization)
    _contar(str(eu["id"]), limite_desistir)
    return await salas.desistir(partida_id, eu["id"])


# ------------------------------------------------------------------ mochila (Acampamento) e catálogo
@app.get("/api/mochila")
async def ver_mochila(authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    return await _em_thread(mochila.ver, eu["id"])


@app.post("/api/mochila/mover")
async def mover_item(dados: MoverItem, authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    return await _em_thread(mochila.mover_fora, eu["id"], dados.item, dados.local, dados.x, dados.y,
                            dados.rotacao_pedida())


@app.post("/api/mochila/combinar")
async def combinar_itens(dados: CombinarItem, authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    return await _em_thread(mochila.combinar_fora, eu["id"], dados.item, dados.alvo)


@app.post("/api/mochila/descartar")
async def descartar_item(dados: ItemAlvo, authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    return await _em_thread(mochila.descartar_fora, eu["id"], dados.item)


@app.get("/api/catalogo/itens")
async def catalogo_itens():
    return await _em_thread(mochila.catalogo)


# ------------------------------------------------------------------ progressão e Mercador (pacote P)
@app.get("/api/progresso")
async def meu_progresso(authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    return await _em_thread(progressao.progresso, eu["id"])


@app.get("/api/mercador")
async def ver_mercador(authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    return await _em_thread(mercador.ver, eu["id"])


@app.post("/api/mercador/comprar")
async def comprar(dados: Compra, authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    return await _em_thread(mercador.comprar, eu["id"], dados.carta)


@app.post("/api/mercador/vender")
async def vender(dados: Venda, authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    return await _em_thread(mercador.vender, eu["id"], dados.item, dados.quantidade)


@app.post("/api/mercador/melhorar")
async def melhorar(dados: ItemAlvo, authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    return await _em_thread(mercador.melhorar, eu["id"], dados.item)


@app.post("/api/mercador/ampliar")
async def ampliar(dados: Ampliacao, authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    return await _em_thread(mercador.ampliar, eu["id"], dados.tipo)


@app.get("/api/perfil")
async def meu_perfil(authorization: Optional[str] = Header(None)):
    eu = _jogador(authorization)
    return _resposta_perfil(await _em_thread(perfil.perfil, None, eu["id"]))


@app.get("/api/perfil/{apelido}")
async def perfil_de(apelido: str = Path(min_length=1, max_length=30), authorization: Optional[str] = Header(None)):
    _jogador(authorization)                 # perfis são públicos entre jogadores logados
    return _resposta_perfil(await _em_thread(perfil.perfil, apelido))


def _resposta_perfil(dados: dict | None):
    if dados is None:
        return JSONResponse(status_code=404, content={"erro": "Jogador não encontrado."})
    return dados


async def _receber_mensagem(ws: WebSocket) -> dict | None:
    """Próxima mensagem JSON do cliente; None se veio malformada (o laço segue).
    Desconexão (WebSocketDisconnect) sobe normalmente."""
    if ws.application_state != WebSocketState.CONNECTED:   # a sala fechou esta conexão (lenta/caída)
        raise WebSocketDisconnect(1006)
    try:
        texto = await ws.receive_text()
    except KeyError:                          # quadro binário
        return None
    try:
        msg = json.loads(texto)
    except (ValueError, RecursionError):      # JSON inválido ou aninhado demais
        return None
    return msg if isinstance(msg, dict) else None


async def _autenticar_ws(ws: WebSocket, partida_id: int) -> dict | None:
    """O token chega na 1ª mensagem (não na URL, que vai parar nos logs de acesso)."""
    try:
        primeira = await asyncio.wait_for(_receber_mensagem(ws), ESPERA_TOKEN_WS_S)
        eu = contas.jogador_da_sessao(str((primeira or {}).get("token", "")))
        limite_ws.conferir(str(eu["id"]))
        limite_ws.registrar(str(eu["id"]))
        estado = await _em_thread(partidas.estado, partida_id)
    except (RegraErro, asyncio.TimeoutError) as erro:
        await ws.send_json({"tipo": "erro", "mensagem": str(erro) or "Tempo esgotado para entrar na partida."})
        await ws.close(code=4401)
        return None
    if eu["id"] not in {j["id"] for j in estado["jogadores"]}:
        await ws.send_json({"tipo": "erro", "mensagem": "Você não está nesta partida."})
        await ws.close(code=4403)
        return None
    return {"eu": eu, "estado": estado}


@app.websocket("/ws/{partida_id}")
async def ws_partida(ws: WebSocket, partida_id: int = Path(ge=1, le=ID_MAX)):
    global _ws_pendentes
    if _ws_pendentes >= MAX_WS_PENDENTES:     # inundação de sockets anônimos: recusa antes de aceitar
        await ws.close(code=1013)
        return
    _ws_pendentes += 1
    try:
        await ws.accept()
        entrada = await _autenticar_ws(ws, partida_id)
    except WebSocketDisconnect:
        return
    finally:
        _ws_pendentes -= 1
    if entrada is None:
        return
    eu, estado = entrada["eu"], entrada["estado"]
    try:
        # na masmorra o mapa é o do andar atual (16×16); quem troca de andar recebe a mensagem `mapa`
        inicio = {"tipo": "inicio", "eu": eu["id"], "regiao_id": estado["regiao_id"],
                  "mapa": await _em_thread(partidas.mapa, estado["regiao_id"], partida_id),
                  "modo": estado.get("modo", "CLASSICO"), "andar": estado.get("andar"),
                  "andares": estado.get("andares"),
                  "grupo": next((j.get("grupo") for j in estado["jogadores"] if j["id"] == eu["id"]), None),
                  "classes": await _em_thread(partidas.classes)}
        sala = salas.reservar(partida_id)       # sem await entre reservar e conectar
        await sala.conectar(ws, eu["id"], inicio)
        balde = Balde(MSGS_WS_POR_S, RAJADA_WS)
        while True:
            msg = await _receber_mensagem(ws)
            if not balde.consumir():             # inundação: derruba a conexão
                await ws.close(code=4429)
                return
            if msg is None:
                await sala.enviar(ws, {"tipo": "erro", "mensagem": "Mensagem inválida."})
                continue
            await sala.tratar(ws, eu["id"], msg)
    except WebSocketDisconnect:
        pass
    finally:
        salas.sair(partida_id, ws, eu["id"])   # qualquer queda de conexão tira o jogador da sala


if ESTATICO and os.path.isdir(ESTATICO):
    # por último: as rotas /api e /ws acima têm prioridade sobre os arquivos
    app.mount("/", StaticFiles(directory=ESTATICO, html=True), name="cliente")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    uvicorn.run(app, host=os.environ.get("MAPAS_HOST", "127.0.0.1"), port=int(os.environ.get("MAPAS_PORTA", "8001")),
                proxy_headers=True, forwarded_allow_ips=os.environ.get("MAPAS_PROXIES", "127.0.0.1"),
                ws_max_size=TAMANHO_MAX_WS, server_header=False, limit_concurrency=LIMITE_CONCORRENCIA,
                timeout_keep_alive=5)
