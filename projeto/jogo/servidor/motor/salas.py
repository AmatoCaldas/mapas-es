"""Salas multiplayer: uma por partida. Serializa as ações (uma de cada vez por sala), transmite
eventos e o estado atualizado a todos os conectados e cuida do relógio do turno: uma tarefa por
sala dorme até o prazo da vez do grupo e, ao vencer, adianta quem ficou parado (motor/turno.py).

No Mapa do Chefe (PvPvE) o estado e as mensagens de jogo são montados POR JOGADOR pela visão do
grupo dele (motor/pvpve.py): o que ele não vê não sai do servidor. Nos outros modos, todos recebem tudo."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque

from fastapi import WebSocket

from . import expedicao, grade, mochila, partidas, pvpve, sessao, turno
from .banco import RegraErro

log = logging.getLogger("mapas.salas")
COORDENADA_MAX = 1000         # o mapa tem 32×32; qualquer coisa fora disso é lixo
ID_MAX = 2**62               # ids de item/jogador (bigint): bem acima das coordenadas
PRAZO_ENVIO_S = 3             # quem não lê o socket nesse tempo sai da sala (não trava os outros)
FOLGA_TIMER_S = 0.05          # acorda um pouco depois do prazo: o now() do banco já passou dele
INTERVALO_ABANDONO_S = 60     # de quanto em quanto tempo o vigia procura partidas abandonadas
INTERVALO_LIMPEZA_S = 3600    # de quanto em quanto tempo o vigia apaga as partidas vazias (sessao.py)
VIRADAS_SEGUIDAS = 4          # rodadas que viram sozinhas em sequência (todos congelados) antes de esperar
# Conexões do mesmo jogador na mesma sala: a nova derruba a mais antiga (outra aba, reconexão). Sem
# isso, N sockets de uma conta multiplicavam o custo de cada estado para a sala inteira.
MAX_CONEXOES_POR_JOGADOR = 1
CODIGO_OUTRA_JANELA = 4409


def _inteiros(msg: dict, *campos: str) -> list[int]:
    """Lê campos inteiros da mensagem do cliente; formato errado vira erro de regra (não derruba a sala)."""
    try:
        valores = [int(msg[c]) for c in campos]
    except (KeyError, TypeError, ValueError, OverflowError) as erro:
        raise RegraErro("Mensagem inválida.") from erro
    if any(abs(v) > COORDENADA_MAX for v in valores):
        raise RegraErro("Mensagem inválida.")
    return valores


def _ids(msg: dict, *campos: str) -> list[int]:
    """Ids (item, alvo, aliado): inteiros positivos; formato errado vira "Mensagem inválida."."""
    try:
        valores = [int(msg[c]) for c in campos]
    except (KeyError, TypeError, ValueError, OverflowError) as erro:
        raise RegraErro("Mensagem inválida.") from erro
    if any(not 1 <= v <= ID_MAX for v in valores):
        raise RegraErro("Mensagem inválida.")
    return valores


def _opcional(msg: dict, campo: str, leitor=_inteiros) -> int | None:
    """Campo inteiro que pode faltar (ou vir null)."""
    return leitor(msg, campo)[0] if msg.get(campo) is not None else None


def _local(msg: dict) -> str:
    local = msg.get("local", "MOCHILA")
    if local not in mochila.LOCAIS_NA_PARTIDA:
        raise RegraErro("Mensagem inválida.")
    return local


class Sala:
    def __init__(self, partida_id: int):
        self.partida_id = partida_id
        self.conexoes: dict[WebSocket, int] = {}
        self.trava = asyncio.Lock()
        self.versao = 0          # cresce a cada estado enviado; o cliente ignora versões antigas
        self.reservas = 0        # conexões que pegaram a sala e ainda não entraram (impede descartá-la)
        self.timer: asyncio.Task | None = None
        self.modo: str | None = None     # lido do banco na 1ª vez (não muda durante a partida)

    def entrar(self, ws: WebSocket, jogador_id: int) -> None:
        self.conexoes[ws] = jogador_id

    def sair(self, ws: WebSocket) -> None:
        self.conexoes.pop(ws, None)

    def conectados(self) -> set[int]:
        return set(self.conexoes.values())

    async def enviar(self, ws: WebSocket, mensagem: dict) -> None:
        """Envia com prazo; conexão caída ou lenta demais some da sala e é fechada."""
        try:
            await asyncio.wait_for(ws.send_json(mensagem), PRAZO_ENVIO_S)
        except Exception:
            self.sair(ws)
            try:
                await asyncio.wait_for(ws.close(code=4408), 1)
            except Exception:
                pass

    async def transmitir(self, mensagem: dict) -> None:
        for ws in list(self.conexoes):
            await self.enviar(ws, mensagem)

    async def enviar_para(self, jogador_id: int, mensagem: dict) -> None:
        """Só para as conexões de um jogador (ex.: mochila cheia de quem pisou no item)."""
        for ws, dono in list(self.conexoes.items()):
            if dono == jogador_id:
                await self.enviar(ws, mensagem)

    async def e_pvpve(self) -> bool:
        if self.modo is None:
            self.modo = await asyncio.to_thread(pvpve.modo_da_partida, self.partida_id)
        return self.modo == pvpve.PVPVE

    async def enviar_estado(self) -> None:
        """Chame sempre com a trava: garante que estados saem na ordem em que foram lidos.
        Cada um recebe o estado pela própria visão (no PvPvE; nos outros modos é o mesmo para todos)."""
        estado = await asyncio.to_thread(partidas.estado, self.partida_id)
        estado = await asyncio.to_thread(turno.complementar, estado, self.conectados())
        self.versao += 1
        pessoais: dict[int, dict] = {}           # uma consulta de mochila por jogador, não por conexão
        for ws, jogador_id in list(self.conexoes.items()):
            if jogador_id not in pessoais:
                pessoais[jogador_id] = await asyncio.to_thread(mochila.pessoal, jogador_id)   # a mochila é só dele
            await self.enviar(ws, {"tipo": "estado", "versao": self.versao,
                                   "estado": pvpve.visao(estado, jogador_id), **pessoais[jogador_id]})

    async def transmitir_jogo(self, mensagem: dict) -> None:
        """Evento de jogo (movimento, jogada, baú, extração, fase dos inimigos): no PvPvE cada um
        recebe só o que vê (pvpve.filtrar, sobre o estado já depois da ação); nos outros modos, todos."""
        if not await self.e_pvpve():
            await self.transmitir(mensagem)
            return
        estado = await asyncio.to_thread(partidas.estado, self.partida_id)
        for ws, jogador_id in list(self.conexoes.items()):
            visto = pvpve.filtrar(mensagem, estado, jogador_id)
            if visto is not None:
                await self.enviar(ws, visto)

    async def transmitir_ao_grupo(self, jogador_id: int, mensagem: dict) -> None:
        """Ping: no PvPvE só o grupo de quem pingou recebe (nos outros modos, todos)."""
        if not await self.e_pvpve():
            await self.transmitir(mensagem)
            return
        grupos = await asyncio.to_thread(pvpve.grupos, self.partida_id)
        for ws, dono in list(self.conexoes.items()):
            if grupos.get(dono) == grupos.get(jogador_id):
                await self.enviar(ws, mensagem)

    async def conectar(self, ws: WebSocket, jogador_id: int, inicio: dict) -> None:
        try:
            async with self.trava:
                await self._derrubar_antigas(jogador_id)
                self.entrar(ws, jogador_id)
                await asyncio.to_thread(turno.reconectar, self.partida_id, jogador_id)
                await asyncio.to_thread(sessao.marcar_conectado, self.partida_id, jogador_id)   # some o "caiu há…"
                relogio = await asyncio.to_thread(turno.garantir_prazo, self.partida_id)
                await self.enviar(ws, inicio)
                if relogio["situacao"] == "EM_ANDAMENTO":
                    await self.transmitir(turno.mensagem_timer(relogio))
                    self._armar(relogio)
                await self.enviar_estado()              # os outros veem o colega conectado de novo
                if relogio["situacao"] != "EM_ANDAMENTO":
                    await self.enviar(ws, await self._mensagem_fim(relogio["situacao"]))
                else:                                   # já saiu do mapa: assiste o grupo com o fim dele na tela
                    saida = await asyncio.to_thread(pvpve.resultado_de, self.partida_id, jogador_id)
                    if saida not in (None, "EM_JOGO"):     # extraiu, morreu, desistiu ou abandonou
                        await self.enviar(ws, await self._mensagem_fim(saida, para=jogador_id))
        finally:
            self.reservas -= 1

    async def _derrubar_antigas(self, jogador_id: int) -> None:
        """Abre espaço para a conexão nova do jogador: as mais antigas além do limite saem da sala
        (avisadas) e são fechadas. Chame com a trava."""
        minhas = [ws for ws, dono in self.conexoes.items() if dono == jogador_id]
        for ws in minhas[:max(0, len(minhas) - MAX_CONEXOES_POR_JOGADOR + 1)]:
            self.sair(ws)
            try:
                await asyncio.wait_for(ws.send_json({"tipo": "erro", "mensagem":
                                                     "Esta partida foi aberta em outra janela."}), 1)
                await asyncio.wait_for(ws.close(code=CODIGO_OUTRA_JANELA), 1)
            except Exception:
                pass

    async def tratar(self, ws: WebSocket, jogador_id: int, msg: dict) -> None:
        async with self.trava:
            try:
                # qualquer ação conta como presença, mesmo recusada: quem tenta jogar não está ausente
                if isinstance(msg.get("acao"), str):
                    await asyncio.to_thread(turno.registrar_atividade, self.partida_id, jogador_id)
                await self._executar(jogador_id, msg)
            except RegraErro as erro:
                await self.enviar(ws, {"tipo": "erro", "mensagem": str(erro)})
                return
            except Exception:
                log.exception("falha ao tratar %r na partida %s", str(msg.get("acao"))[:20], self.partida_id)
                await self.enviar(ws, {"tipo": "erro", "mensagem": "Erro interno no servidor; tente de novo."})
                return
            await self.enviar_estado()

    async def _executar(self, jogador_id: int, msg: dict) -> None:
        acao = msg.get("acao")
        if acao == "mover":
            x, y = _inteiros(msg, "x", "y")
            r = await asyncio.to_thread(partidas.mover, self.partida_id, jogador_id, (x, y))
            cheia = r.pop("mochila_cheia", [])
            await self.transmitir_jogo({"tipo": "movimento", "jogador": jogador_id, **r})
            for item in cheia:
                await self.enviar_para(jogador_id, {"tipo": "mochila_cheia", "item": item})
        elif acao == "lancar":
            x, y = _inteiros(msg, "x", "y")
            item = _opcional(msg, "item", _ids)
            carta = None if item is not None else _inteiros(msg, "carta")[0]   # "carta": cliente da v1
            r = await asyncio.to_thread(partidas.lancar, self.partida_id, jogador_id, item, x, y,
                                        carta, _opcional(msg, "municao", _ids))
            await self.transmitir_jogo({"tipo": "jogada", "jogador": jogador_id, **r})
            if r["situacao"] != "EM_ANDAMENTO":
                await self._fim(r["situacao"])
        elif acao == "abrir_bau":
            bau = msg.get("bau")                 # id do banco: passa de COORDENADA_MAX, valida à parte
            if type(bau) is not int or not 0 < bau < 2 ** 31:
                raise RegraErro("Mensagem inválida.")
            r = await asyncio.to_thread(partidas.abrir_bau, self.partida_id, jogador_id, bau)
            await self.transmitir_jogo({"tipo": "bau_aberto", "jogador": jogador_id, **r})
        elif acao == "descer":
            try:
                r = await asyncio.to_thread(expedicao.descer, self.partida_id, jogador_id)
            except expedicao.FaltaChegar as erro:   # os outros também ficam sabendo quem segura o grupo
                await self._avisar_outros(jogador_id, str(erro))
                raise
            await self.transmitir({"tipo": "mapa", "jogador": jogador_id, **r})    # andar novo para todos
        elif acao == "extrair":
            pvp = await self.e_pvpve()
            extrair = pvpve.extrair if pvp else expedicao.extrair
            r = await asyncio.to_thread(extrair, self.partida_id, jogador_id)
            await self.transmitir_jogo({"tipo": "extraido", **r})
            if r["situacao"] != "EM_ANDAMENTO":
                await self._fim(r["situacao"])
                return
            # a partida segue: o fim dele já vem (assiste o grupo ou volta ao lobby)
            await self.enviar_para(jogador_id, await self._mensagem_fim("EXTRAIU", para=jogador_id))
            if await asyncio.to_thread(turno.so_faltam_desconectados, self.partida_id, self.conectados()):
                await self._avancar()            # só faltava quem saiu: a rodada vira
        elif acao == "desistir":
            await self._desistir(jogador_id)
        elif acao == "pronto":
            todos = await asyncio.to_thread(partidas.marcar_pronto, self.partida_id, jogador_id, self.conectados())
            if todos:
                await self._avancar()
        elif acao in _ACOES_MOCHILA:
            await self._mochila(jogador_id, acao, msg)
        elif acao == "ping":
            await self.transmitir_ao_grupo(jogador_id, _ping(self.partida_id, jogador_id, msg))
        else:
            raise RegraErro("Ação desconhecida.")

    async def _avisar_outros(self, jogador_id: int, texto: str) -> None:
        """`aviso {jogador, texto}` para quem está na sala, menos quem pediu (ele recebe o `erro`)."""
        for ws, dono in list(self.conexoes.items()):
            if dono != jogador_id:
                await self.enviar(ws, {"tipo": "aviso", "jogador": jogador_id, "texto": texto})

    async def _mochila(self, jogador_id: int, acao: str, msg: dict) -> None:
        """Organizar, combinar, descartar e pegar são livres; passar gasta 1 ação. O estado
        (com a mochila nova) sai logo depois, em tratar()."""
        pid = self.partida_id
        if acao == "mochila_mover":
            item, local = _ids(msg, "item")[0], _local(msg)
            await asyncio.to_thread(mochila.mover_na_partida, pid, jogador_id, item, local,
                                    _opcional(msg, "x"), _opcional(msg, "y"), mochila.rotacao_da_mensagem(msg))
        elif acao == "mochila_combinar":
            item, alvo = _ids(msg, "item", "alvo")
            await asyncio.to_thread(mochila.combinar_na_partida, pid, jogador_id, item, alvo)
        elif acao == "descartar":
            await asyncio.to_thread(mochila.descartar_na_partida, pid, jogador_id, _ids(msg, "item")[0])
        elif acao == "pegar":
            cheia = await asyncio.to_thread(mochila.pegar, pid, jogador_id, _ids(msg, "item")[0],
                                            _opcional(msg, "x"), _opcional(msg, "y"),
                                            mochila.rotacao_da_mensagem(msg))
            if cheia:                    # não coube nada: só quem pediu abre o "organizar" com o item
                await self.enviar_para(jogador_id, {"tipo": "mochila_cheia", "item": cheia})
        elif acao == "passar":
            item, para = _ids(msg, "item", "para")
            quantidade = _opcional(msg, "quantidade")            # sem ela: a pilha inteira
            await asyncio.to_thread(mochila.passar, pid, jogador_id, item, para, quantidade)

    async def _desistir(self, jogador_id: int) -> dict:
        """Sai na hora: o grupo vê o saco e a saída (no PvPvE só o grupo dele fica sabendo); quem
        desistiu recebe o fim dele. Se era o último no mapa, a partida acaba para todos; senão, se
        só faltava ele terminar a vez, a rodada vira. Chame com a trava."""
        r = await asyncio.to_thread(sessao.desistir, self.partida_id, jogador_id)
        await self.transmitir_ao_grupo(jogador_id, {"tipo": "desistiu", **r})
        if r["situacao"] != "EM_ANDAMENTO":
            await self._fim(r["situacao"])
            return r
        await self.enviar_para(jogador_id, await self._mensagem_fim(sessao.DESISTIU, para=jogador_id))
        if await asyncio.to_thread(turno.so_faltam_desconectados, self.partida_id, self.conectados()):
            await self._avancar()
        return r

    # -------------------------------------------------------------- virada de rodada e fim
    async def _avancar(self) -> None:
        """Fecha a vez do grupo, roda a dos inimigos e abre a próxima rodada. Se nela ninguém
        conectado pode jogar (congelados; ausentes já ficam prontos), vira de novo na hora — com ou
        sem timer —, até VIRADAS_SEGUIDAS (o gelo passa antes disso). Chame com a trava."""
        for _ in range(VIRADAS_SEGUIDAS):
            if not await self._virar_rodada():
                return
            if not await asyncio.to_thread(turno.ninguem_para_jogar, self.partida_id, self.conectados()):
                return
            await self.enviar_estado()       # o grupo vê a rodada congelada antes de ela virar

    async def _virar_rodada(self) -> bool:
        """Uma virada: quem faltou fica pronto, inimigos agem, prazo novo. False = não abriu rodada nova."""
        await asyncio.to_thread(turno.fechar_rodada, self.partida_id)
        await self.enviar_estado()
        r = await asyncio.to_thread(partidas.fase_inimigos, self.partida_id)
        if not r:
            return False
        await self.transmitir_jogo({"tipo": "fase_inimigos", **r})
        if r["situacao"] != "EM_ANDAMENTO":
            await self._fim(r["situacao"])
            return False
        for acao in r["acoes"]:                  # quem morreu nesta fase (caído, maré) recebe o fim dele
            if acao.get("tipo") == "morreu":
                await self.enviar_para(acao["jogador"], await self._mensagem_fim("MORREU", para=acao["jogador"]))
        relogio = await asyncio.to_thread(turno.iniciar_fase, self.partida_id, self.conectados(),
                                          turno.folga_animacao(r["acoes"]))
        await self.transmitir(turno.mensagem_timer(relogio))
        self._armar(relogio)
        mare = await asyncio.to_thread(pvpve.mare, self.partida_id) if await self.e_pvpve() else None
        if mare:                                 # a maré: rodadas restantes e extrações que abriram
            await self.transmitir(mare)
        return True

    async def _mensagem_fim(self, situacao: str, para: int | None = None) -> dict:
        """`fim` da partida (todos) ou o fim de quem saiu da masmorra/PvPvE (`para`): `parcial` e
        `individual` (o cliente mostra "assistir o grupo / voltar ao lobby"), `jogador` e `resultado`."""
        resumo = await asyncio.to_thread(turno.resumo, self.partida_id)
        if await self.e_pvpve():
            resumo = await asyncio.to_thread(pvpve.resumo, self.partida_id, resumo, para)
        if para is None:
            return {"tipo": "fim", "situacao": situacao, "resumo": resumo}
        return {"tipo": "fim", "situacao": situacao, "resumo": resumo, "parcial": True, "individual": True,
                "jogador": para, "resultado": situacao}

    async def _fim(self, situacao: str) -> None:
        self._desarmar()
        await self.transmitir(await self._mensagem_fim(situacao))

    # -------------------------------------------------------------- timer
    def _armar(self, relogio: dict) -> None:
        self._desarmar()
        if relogio["restante"] is not None:
            self.timer = asyncio.get_running_loop().create_task(self._esperar_prazo(relogio["restante"]))

    def _desarmar(self) -> None:
        # a própria tarefa do timer rearma ao abrir a rodada seguinte: não pode cancelar a si mesma
        if self.timer is not None and self.timer is not asyncio.current_task():
            self.timer.cancel()
        self.timer = None

    async def _esperar_prazo(self, restante: float) -> None:
        await asyncio.sleep(max(0.0, restante) + FOLGA_TIMER_S)
        try:
            await self.vencer_prazo()
        except Exception:
            log.exception("falha no timer da partida %s", self.partida_id)

    async def vencer_prazo(self) -> bool:
        """O prazo da vez do grupo venceu: adianta quem ficou parado e vira a rodada. Sala vazia
        não joga por ninguém (o prazo fica no banco e vence quando alguém voltar)."""
        async with self.trava:
            if not self.conexoes:
                return False
            if await asyncio.to_thread(turno.expirar, self.partida_id) is None:
                return False                     # a rodada já virou por outro caminho
            await self._avancar()
            await self.enviar_estado()
            return True

    # -------------------------------------------------------------- saída de conexão
    async def depois_de_sair(self, jogador_id: int | None = None) -> None:
        """Alguém saiu: o relógio do abandono recomeça, quem ficou sem nenhuma conexão na sala é
        marcado desconectado (o "caiu há…" e a penalidade do 19_sessao.sql), os outros veem o
        indicador de conexão e, se só faltava quem saiu, a rodada vira."""
        async with self.trava:
            await asyncio.to_thread(turno.marcar_atividade, self.partida_id)
            if jogador_id is not None and jogador_id not in self.conectados():
                await asyncio.to_thread(sessao.marcar_desconectado, self.partida_id, jogador_id)
            if self.conexoes:
                await self.enviar_estado()
                if await asyncio.to_thread(turno.so_faltam_desconectados, self.partida_id, self.conectados()):
                    await self._avancar()
                    await self.enviar_estado()
            # a última saída pode ter chegado com a trava ocupada (sair() não descartou): descarta aqui
            if not self.conexoes and not self.reservas and _salas.get(self.partida_id) is self:
                self._desarmar()
                del _salas[self.partida_id]



_ACOES_MOCHILA = ("mochila_mover", "mochila_combinar", "descartar", "pegar", "passar")

# -------------------------------------------------------------- pings (marcadores no mapa)
TIPOS_PING = ("VIR", "ATACAR", "PERIGO", "LOOT")
PINGS_POR_JANELA = 3          # até 3 pings…
JANELA_PING_S = 4.0           # …a cada 4 s por jogador: comunica sem virar spam
_pings: dict[tuple[int, int], deque[float]] = {}
_relogio = time.monotonic     # trocável nos testes sem mexer no relógio do event loop


def _ping(partida_id: int, jogador_id: int, msg: dict) -> dict:
    """Valida o ping e devolve a mensagem para a sala. Não toca no banco: é só comunicação, vale
    em qualquer fase (e para quem já caiu), não gasta ação. O tipo do ping vai no campo `ping`
    porque `tipo` já é o da mensagem."""
    x, y = _inteiros(msg, "x", "y")
    if not (0 <= x < grade.TAMANHO and 0 <= y < grade.TAMANHO):
        raise RegraErro("Ping fora do mapa.")
    tipo = msg.get("tipo")
    if tipo not in TIPOS_PING:
        raise RegraErro("Mensagem inválida.")
    _limitar_ping(partida_id, jogador_id)
    return {"tipo": "ping", "jogador": jogador_id, "x": x, "y": y, "ping": tipo}


def _limitar_ping(partida_id: int, jogador_id: int) -> None:
    agora = _relogio()
    if len(_pings) > 1000:                       # esquece quem não pinga há tempo (não cresce sem fim)
        for chave in [c for c, f in _pings.items() if not f or agora - f[-1] > JANELA_PING_S]:
            del _pings[chave]
    fila = _pings.setdefault((partida_id, jogador_id), deque())
    while fila and agora - fila[0] > JANELA_PING_S:
        fila.popleft()
    if len(fila) >= PINGS_POR_JANELA:
        raise RegraErro("Calma: muitos pings seguidos.")
    fila.append(agora)


_salas: dict[int, Sala] = {}
_tarefas: set[asyncio.Task] = set()       # referência forte: tarefa solta pode ser coletada no meio


def _em_segundo_plano(coro) -> None:
    tarefa = asyncio.get_running_loop().create_task(coro)
    _tarefas.add(tarefa)
    tarefa.add_done_callback(_tarefas.discard)


def reservar(partida_id: int) -> Sala:
    """Sala da partida, reservada até o conectar() — chame logo antes dele."""
    if partida_id not in _salas:
        _salas[partida_id] = Sala(partida_id)
    _salas[partida_id].reservas += 1
    return _salas[partida_id]


def sair(partida_id: int, ws: WebSocket, jogador_id: int | None = None) -> None:
    """Tira a conexão da sala e descarta a sala quando ninguém mais está nela. `jogador_id`: de
    quem era a conexão (a sala pode já ter tirado o socket lento; sem ele, vale o que a sala sabe)."""
    atual = _salas.get(partida_id)
    if atual is None:
        if jogador_id is not None:           # sala já descartada: a marca de desconexão não pode faltar
            _em_segundo_plano(_marcar_fora(partida_id, jogador_id))
        return
    dono = jogador_id if jogador_id is not None else atual.conexoes.get(ws)
    atual.sair(ws)
    _em_segundo_plano(_depois_de_sair(atual, dono))
    if not atual.conexoes and not atual.reservas and not atual.trava.locked():
        atual._desarmar()
        del _salas[partida_id]


async def _marcar_fora(partida_id: int, jogador_id: int) -> None:
    try:
        await asyncio.to_thread(sessao.marcar_desconectado, partida_id, jogador_id)
    except Exception:
        log.exception("falha ao marcar a desconexão na partida %s", partida_id)


async def _depois_de_sair(sala: Sala, jogador_id: int | None = None) -> None:
    try:
        await sala.depois_de_sair(jogador_id)
    except Exception:
        log.exception("falha ao tratar a saída na partida %s", sala.partida_id)


async def desistir(partida_id: int, jogador_id: int) -> dict:
    """Desistir pela rota REST (tela de volta obrigatória, sem WebSocket): com a sala aberta, vai
    pela trava dela e o grupo recebe as mensagens e o estado; sem sala, direto no banco. Quem não
    está no mapa desta partida é recusado antes de pegar a trava (os ids são públicos no lobby: uma
    rajada de pedidos alheios seguraria a sala de quem está jogando)."""
    if not await asyncio.to_thread(sessao.participa, partida_id, jogador_id):
        raise RegraErro("Você não está nesta partida.")
    sala = _salas.get(partida_id)
    if sala is None or not sala.conexoes:
        return await asyncio.to_thread(sessao.desistir, partida_id, jogador_id)
    async with sala.trava:
        r = await sala._desistir(jogador_id)
        await sala.enviar_estado()
    return r


def partidas_conectadas() -> list[int]:
    return [pid for pid, sala in _salas.items() if sala.conexoes]


async def vigiar_abandono(intervalo_s: float = INTERVALO_ABANDONO_S) -> None:
    """Tarefa do ciclo de vida do servidor: encerra as partidas sem ninguém há turno.MINUTOS_ABANDONO
    e, de hora em hora, apaga as partidas encerradas que ninguém jogou (sessao.limpar_partidas_vazias)."""
    ultima_limpeza = None
    while True:
        try:
            encerradas = await asyncio.to_thread(turno.abandonar_inativas, partidas_conectadas())
            if encerradas:
                log.info("partidas abandonadas: %s", encerradas)
        except Exception:
            log.exception("falha ao procurar partidas abandonadas")
        agora = time.monotonic()
        if ultima_limpeza is None or agora - ultima_limpeza >= INTERVALO_LIMPEZA_S:
            ultima_limpeza = agora
            try:
                apagadas = await asyncio.to_thread(sessao.limpar_partidas_vazias)
                if apagadas:
                    log.info("partidas vazias apagadas: %s", apagadas)
            except Exception:
                log.exception("falha ao apagar partidas vazias")
        await asyncio.sleep(intervalo_s)
