"""Comportamento dos inimigos na fase deles, por arquétipo (funções puras).

Cada inimigo vivo que enxerga um jogador (a até `percepcao` tiles) age conforme o arquétipo,
um de cada vez, em ordem de id. Inimigos não atravessam tiles bloqueados, outros inimigos,
corpos (o chamador tira os corpos de `transitavel`) nem jogadores — exceto a INVESTIDA, que
atropela quem está na linha.

| Arquétipo | O que faz |
|---|---|
| BRUTO     | anda até encostar e bate (ou bate em quem já estiver ao alcance) |
| MATILHA   | como o bruto, prefere quem já tem um lobo do lado; +2 de dano se outro MATILHA encosta no alvo |
| ATIRADOR  | procura ficar a 3–alcance do alvo; recua se encostam; atira de longe |
| INVESTIDA | alinhado com o alvo (até 4 tiles) TELEGRAFA a linha; na fase seguinte avança nela e atropela todos na linha (dano ×1,5) |
| DIVISOR   | bruto; ao morrer vira 2 menores (gatilho no banco) |
| XAMA      | cura 4 no aliado mais ferido ao alcance (não a si); senão dá escudo 3 a quem está na linha de frente; senão atira |
| EXPLOSIVO | anda até encostar e TELEGRAFA a explosão (raio 1); na fase seguinte explode (amigos e inimigos) e morre |
| TANQUE    | bruto que se vira para o alvo: golpe vindo da frente perde metade (gatilho no banco) |
| EMBOSCADA | oculta: parada até perceber alguém, depois rasteja (metade dos passos) sem aparecer; a 2 tiles de um jogador se revela e ataca com +2; sem aliados visíveis, sai da névoa (a partida não trava) |
| CHEFE     | bruto; na masmorra o chefe não passa por aqui: age por chefes.py (expedicao.vez_do_chefe) |

Inimigo CONGELADO/ATORDOADO não age e perde a telegrafia (atordoar interrompe o ataque preparado).
LENTO: −2 passos. PRESO (raízes): não anda — ataca quem estiver ao alcance; a investida não sai.
v3: muralha não se atravessa (o chamador tira de `transitavel`) e o ataque à
distância (alcance > 1) não passa por muralha nem fumaça (`bloqueia_tiro`, linha de Bresenham).

Alvos (v3, pacote Ib): jogador INVISIVEL não é mirado (mas a explosão e a investida pegam quem
estiver na área); invocados (Lobo Espiritual) entram como alvos com id NEGATIVO (−invocado.id) e
apanham como qualquer jogador — partidas.py traduz o id na hora de ferir.

Ações (mensagem `fase_inimigos.acoes[]`, depois de aplicadas por partidas.fase_inimigos). Todas têm
`tipo` e `inimigo_id` (null quando ninguém age, como reforços e efeitos em jogador); posições são [x, y].

| tipo        | campos |
|---|---|
| mover       | caminho: tiles percorridos (sem a origem) |
| atacar      | caminho; ataca: jogador_id; dano: dano do golpe; distancia: 1 = corpo a corpo, >1 = projétil; efeito/efeito_duracao (se o golpe aplica); vida, escudo: do jogador depois |
| telegrafar  | caminho; ataque: 'investida'\\|'explodir'; tiles: área marcada para a próxima fase; dano; efeito |
| investida   | caminho: até onde parou; tiles: a linha telegrafada; dano; efeito; atingidos: [{jogador, vida, escudo}] |
| explodir    | tiles; dano; efeito; atingidos: [{jogador, vida, escudo}]; inimigos_atingidos: [{inimigo, vida}] (o próprio morre) |
| curar       | caminho; aliado: inimigo curado; valor: vida recuperada; vida: do aliado depois |
| efeito      | (XAMA) aliado, efeito='ESCUDO', valor, escudo · (impedido) efeito='CONGELADO'\\|'ATORDOADO', telegrafia_cancelada · (tique) alvo_tipo, alvo_id, efeito, dano, vida |
| invocar     | novos: [{id, tipo, nome, x, y}] (inimigo_id null = reforços da região) |
| dividir     | novos: [{id, tipo, nome, x, y}] — o inimigo morto que se dividiu |

Extras opcionais em qualquer ação: `revelado: true` (EMBOSCADA saiu da tocaia), `frente: [dx, dy]` (TANQUE).
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field, replace
from typing import Callable, Optional

from .grade import TAMANHO, Posicao, ao_alcance, caminho, dentro, distancia, vizinhos
from .padroes import bresenham

PERCEPCAO = 7
PASSOS_INIMIGO = 3
ALCANCE_INVESTIDA = 4
RAIO_EXPLOSAO = 1
BONUS_MATILHA = 2
BONUS_EMBOSCADA = 2
RAIO_EMBOSCADA = 2
CURA_XAMA = 4
ESCUDO_XAMA = 3
DISTANCIA_CONFORTO = 3         # ATIRADOR e XAMA querem ficar pelo menos a isso dos jogadores
PASSOS_A_MENOS_LENTO = 2


@dataclass(frozen=True)
class Telegrafia:
    """Ataque preparado que acontece na próxima fase dos inimigos (fica em inimigo.telegrafia)."""
    tipo: str                          # 'investida' | 'explodir'
    tiles: tuple[Posicao, ...]
    dano: int
    efeito: Optional[str] = None
    efeito_duracao: int = 0

    def para_json(self) -> dict:
        return {"tipo": self.tipo, "tiles": [list(t) for t in self.tiles], "dano": self.dano,
                "efeito": self.efeito, "efeito_duracao": self.efeito_duracao}

    @staticmethod
    def de_json(dados: Optional[dict]) -> Optional["Telegrafia"]:
        if not dados:
            return None
        return Telegrafia(dados["tipo"], tuple(tuple(t) for t in dados["tiles"]), int(dados["dano"]),
                          dados.get("efeito"), int(dados.get("efeito_duracao") or 0))


@dataclass(frozen=True)
class Inimigo:
    id: int
    pos: Posicao
    dano: int
    arquetipo: str = "BRUTO"
    passos: int = PASSOS_INIMIGO
    alcance: int = 1
    percepcao: int = PERCEPCAO
    vida: int = 1
    vida_maxima: int = 1
    escudo: int = 0
    efeito: Optional[str] = None
    efeito_duracao: int = 0
    telegrafia: Optional[Telegrafia] = None
    oculto: bool = False
    impedido: Optional[str] = None     # 'CONGELADO' | 'ATORDOADO' nesta fase
    lento: bool = False
    preso: bool = False                # raízes: não anda nesta fase


@dataclass(frozen=True)
class Alvo:
    jogador_id: int                    # invocado: −id do invocado
    pos: Posicao
    invisivel: bool = False            # Manto de Névoa: ocupa o tile, mas ninguém mira nele

    @property
    def invocado(self) -> bool:
        return self.jogador_id < 0


@dataclass
class AcaoInimigo:
    inimigo_id: int
    tipo: str = "mover"
    caminho: list[Posicao] = field(default_factory=list)
    ataca: Optional[int] = None          # jogador_id atacado
    dano: int = 0
    efeito: Optional[str] = None
    efeito_duracao: int = 0
    ataque: Optional[str] = None         # telegrafar: 'investida' | 'explodir'
    tiles: list[Posicao] = field(default_factory=list)
    atingidos: list[int] = field(default_factory=list)            # jogadores (investida/explodir)
    inimigos_atingidos: list[int] = field(default_factory=list)   # explodir
    aliado: Optional[int] = None         # curar / efeito ESCUDO
    valor: int = 0
    frente: Optional[Posicao] = None
    revelado: bool = False
    telegrafia: Optional[Telegrafia] = None   # telegrafar: o que gravar no inimigo
    telegrafia_cancelada: bool = False

    @property
    def destino(self) -> Optional[Posicao]:
        return self.caminho[-1] if self.caminho else None

    def relato(self) -> dict:
        """Dicionário para o cliente (sem os campos que não valem para o tipo)."""
        r: dict = {"tipo": self.tipo, "inimigo_id": self.inimigo_id, "caminho": [list(p) for p in self.caminho]}
        if self.tipo == "atacar":
            r.update(ataca=self.ataca, dano=self.dano, efeito=self.efeito, efeito_duracao=self.efeito_duracao)
        elif self.tipo in ("telegrafar", "investida", "explodir"):
            r.update(tiles=[list(t) for t in self.tiles], dano=self.dano, efeito=self.efeito)
            if self.tipo == "telegrafar":
                r["ataque"] = self.ataque
        elif self.tipo == "curar":
            r.update(aliado=self.aliado, valor=self.valor)
        elif self.tipo == "efeito":
            r.update(efeito=self.efeito, aliado=self.aliado, valor=self.valor,
                     telegrafia_cancelada=self.telegrafia_cancelada)
        if self.frente is not None:
            r["frente"] = list(self.frente)
        if self.revelado:
            r["revelado"] = True
        return r


# ------------------------------------------------------------------ mapa da fase
class _Mapa:
    """Quem está onde durante o planejamento (as ações anteriores já contam)."""

    def __init__(self, inimigos: list[Inimigo], jogadores: list[Alvo], transitavel: Callable[[Posicao], bool],
                 tamanho: int = TAMANHO, bloqueia_tiro: frozenset = frozenset()):
        self.transitavel = transitavel
        self.bloqueia_tiro = bloqueia_tiro  # muralha e fumaça (v3): seguram o ataque à distância
        self.tamanho = tamanho              # lado do mapa: 32 no clássico, 16 no andar da masmorra
        self.inimigos = {i.id: i for i in inimigos}
        self.pos = {i.id: i.pos for i in inimigos}
        self.vida = {i.id: i.vida for i in inimigos}
        self.todos = list(jogadores)                         # inclusive os invisíveis (área pega)
        self.jogadores = [j for j in jogadores if not j.invisivel]   # quem dá para mirar
        self.jogador_em = {j.pos: j for j in jogadores}
        self.ocupado = set(self.pos.values()) | set(self.jogador_em)

    def livre(self, p: Posicao) -> bool:
        return self.transitavel(p) and p not in self.ocupado

    def tem_inimigo(self, p: Posicao, exceto: int) -> bool:
        return any(q == p for i, q in self.pos.items() if i != exceto)

    def na_mira(self, de: Posicao, alvo: Posicao) -> bool:
        """Corpo a corpo sempre; de longe, só se a linha até o alvo não cruza muralha/fumaça."""
        if distancia(de, alvo) <= 1 or not self.bloqueia_tiro:
            return True
        return not any(t in self.bloqueia_tiro for t in bresenham(de, alvo)[1:])

    def vivo(self, inimigo_id: int) -> bool:
        return self.vida.get(inimigo_id, 0) > 0

    def aliados(self, ini: Inimigo) -> list[Inimigo]:
        return [self.inimigos[i] for i in self.pos if i != ini.id and self.vivo(i) and not self.inimigos[i].oculto]


def _alcancaveis(m: _Mapa, origem: Posicao, limite: int) -> dict[Posicao, list[Posicao]]:
    """Tiles alcançáveis em até `limite` passos → rota (sem a origem). Ordem da BFS (determinística)."""
    rotas: dict[Posicao, list[Posicao]] = {origem: []}
    fila = deque([origem])
    while fila:
        atual = fila.popleft()
        if len(rotas[atual]) >= limite:
            continue
        for v in vizinhos(atual, m.tamanho):
            if v not in rotas and m.livre(v):
                rotas[v] = rotas[atual] + [v]
                fila.append(v)
    return rotas


def _aproximar(m: _Mapa, origem: Posicao, alvo: Posicao, alcance: int, passos: int) -> list[Posicao]:
    """Rota (cortada em `passos`) até ficar a `alcance` do alvo; vazia se já está."""
    if distancia(origem, alvo) <= alcance or passos <= 0:
        return []
    destinos = [t for t in ao_alcance(alvo, alcance, m.tamanho) if t != alvo and m.livre(t)]
    rota = caminho(origem, destinos, m.livre, tamanho=m.tamanho)
    return rota[:passos] if rota else []


def _percebidos(ini: Inimigo, m: _Mapa) -> list[Alvo]:
    return [j for j in m.jogadores if distancia(ini.pos, j.pos) <= ini.percepcao]


def _mais_proximo(pos: Posicao, alvos: list[Alvo]) -> Alvo:
    return min(alvos, key=lambda j: (distancia(pos, j.pos), j.jogador_id))


def _ao_alcance(pos: Posicao, alcance: int, preferido: Alvo, m: _Mapa) -> Optional[Alvo]:
    """O alvo preferido, se der; senão outro jogador ao alcance (o mais próximo)."""
    if distancia(pos, preferido.pos) <= alcance and m.na_mira(pos, preferido.pos):
        return preferido
    perto = [j for j in m.jogadores if distancia(pos, j.pos) <= alcance and m.na_mira(pos, j.pos)]
    return _mais_proximo(pos, perto) if perto else None


def _golpe(ini: Inimigo, acao: AcaoInimigo, alvo: Alvo, bonus: int = 0) -> AcaoInimigo:
    acao.tipo, acao.ataca, acao.dano = "atacar", alvo.jogador_id, ini.dano + bonus
    acao.efeito, acao.efeito_duracao = ini.efeito, ini.efeito_duracao if ini.efeito else 0
    return acao


def _frente(de: Posicao, para: Posicao) -> Posicao:
    dx, dy = para[0] - de[0], para[1] - de[1]
    if abs(dx) >= abs(dy) and dx:
        return (1 if dx > 0 else -1, 0)
    return (0, 1 if dy >= 0 else -1)


def _passos(ini: Inimigo) -> int:
    if ini.preso:
        return 0
    return max(0, ini.passos - PASSOS_A_MENOS_LENTO) if ini.lento else ini.passos


# ------------------------------------------------------------------ arquétipos
def _bruto(ini: Inimigo, m: _Mapa, bonus: int = 0) -> Optional[AcaoInimigo]:
    vistos = _percebidos(ini, m)
    if not vistos:
        return None
    alvo = _mais_proximo(ini.pos, vistos)
    acao = AcaoInimigo(ini.id, caminho=_aproximar(m, ini.pos, alvo.pos, ini.alcance, _passos(ini)))
    pos = acao.destino or ini.pos
    atingido = _ao_alcance(pos, ini.alcance, alvo, m)
    if atingido:
        _golpe(ini, acao, atingido, bonus)
    return acao if acao.caminho or acao.ataca is not None else None


def _matilha(ini: Inimigo, m: _Mapa) -> Optional[AcaoInimigo]:
    vistos = _percebidos(ini, m)
    if not vistos:
        return None
    companheiros = [m.pos[a.id] for a in m.aliados(ini) if a.arquetipo == "MATILHA"]

    def cercado(j: Alvo) -> bool:
        return any(distancia(c, j.pos) == 1 for c in companheiros)

    # caça em bando: entre os alcançáveis nesta fase, prefere quem já tem um lobo do lado
    alcance_fase = _passos(ini) + ini.alcance
    alvo = min(vistos, key=lambda j: (distancia(ini.pos, j.pos) > alcance_fase, not cercado(j),
                                      distancia(ini.pos, j.pos), j.jogador_id))
    acao = AcaoInimigo(ini.id, caminho=_aproximar(m, ini.pos, alvo.pos, ini.alcance, _passos(ini)))
    pos = acao.destino or ini.pos
    atingido = _ao_alcance(pos, ini.alcance, alvo, m)
    if atingido:
        _golpe(ini, acao, atingido, BONUS_MATILHA if cercado(atingido) else 0)
    return acao if acao.caminho or acao.ataca is not None else None


def _melhor_posicao_a_distancia(ini: Inimigo, m: _Mapa, alvo: Alvo, alcance: int) -> list[Posicao]:
    """Rota para o tile que deixa o alvo ao alcance sem ninguém encostado (ATIRADOR e XAMA)."""
    opcoes = _alcancaveis(m, ini.pos, _passos(ini))

    def nota(p: Posicao) -> tuple:
        d = distancia(p, alvo.pos)
        perto = min(distancia(p, j.pos) for j in m.jogadores)
        if perto <= 1:
            faixa = 3
        elif d <= alcance and not m.na_mira(p, alvo.pos):
            faixa = 2                                 # atrás da muralha/fumaça: procura outro ângulo
        elif DISTANCIA_CONFORTO <= d <= alcance:
            faixa = 0
        elif d <= alcance:
            faixa = 1
        else:
            faixa = 2
        return (faixa, d if faixa == 2 else 0, -min(perto, DISTANCIA_CONFORTO), len(opcoes[p]))

    return opcoes[min(opcoes, key=nota)]


def _atirador(ini: Inimigo, m: _Mapa) -> Optional[AcaoInimigo]:
    vistos = _percebidos(ini, m)
    if not vistos:
        return None
    alvo = _mais_proximo(ini.pos, vistos)
    acao = AcaoInimigo(ini.id, caminho=_melhor_posicao_a_distancia(ini, m, alvo, ini.alcance))
    atingido = _ao_alcance(acao.destino or ini.pos, ini.alcance, alvo, m)
    if atingido:
        _golpe(ini, acao, atingido)
    return acao if acao.caminho or acao.ataca is not None else None


def _linha(m: _Mapa, origem: Posicao, alvo: Posicao) -> Optional[list[Posicao]]:
    """Linha reta de investida de `origem` em direção ao alvo, se ele está alinhado e ao alcance."""
    dx, dy = alvo[0] - origem[0], alvo[1] - origem[1]
    if (dx and dy) or not (1 <= abs(dx) + abs(dy) <= ALCANCE_INVESTIDA):
        return None
    passo = ((dx > 0) - (dx < 0), (dy > 0) - (dy < 0))
    tiles = []
    for k in range(1, ALCANCE_INVESTIDA + 1):
        t = (origem[0] + passo[0] * k, origem[1] + passo[1] * k)
        if not dentro(t, m.tamanho) or not m.transitavel(t):
            break
        tiles.append(t)
    return tiles if alvo in tiles else None


def _telegrafar(ini: Inimigo, acao: AcaoInimigo, ataque: str, tiles: list[Posicao], dano: int) -> AcaoInimigo:
    acao.tipo, acao.ataque, acao.tiles, acao.dano = "telegrafar", ataque, tiles, dano
    acao.efeito = ini.efeito
    acao.telegrafia = Telegrafia(ataque, tuple(tiles), dano, ini.efeito, ini.efeito_duracao if ini.efeito else 0)
    return acao


def _dano_investida(ini: Inimigo) -> int:
    return ini.dano * 3 // 2


def _investida(ini: Inimigo, m: _Mapa) -> Optional[AcaoInimigo]:
    if ini.telegrafia and ini.telegrafia.tipo == "investida":
        return _executar_investida(ini, m)
    vistos = _percebidos(ini, m)
    if not vistos:
        return None
    alvo = _mais_proximo(ini.pos, vistos)
    linha = _linha(m, ini.pos, alvo.pos)
    if linha:
        return _telegrafar(ini, AcaoInimigo(ini.id), "investida", linha, _dano_investida(ini))
    # procura um tile alinhado com o alvo (a 2+ tiles, para dar tempo de reagir)
    opcoes = _alcancaveis(m, ini.pos, _passos(ini))
    alinhados = [p for p in opcoes if distancia(p, alvo.pos) >= 2 and _linha(m, p, alvo.pos)]
    if alinhados:
        destino = min(alinhados, key=lambda p: (len(opcoes[p]), distancia(p, alvo.pos)))
        acao = AcaoInimigo(ini.id, caminho=opcoes[destino])
        return _telegrafar(ini, acao, "investida", _linha(m, destino, alvo.pos) or [], _dano_investida(ini))
    acao = AcaoInimigo(ini.id, caminho=_aproximar(m, ini.pos, alvo.pos, 1, _passos(ini)))
    linha = _linha(m, acao.destino or ini.pos, alvo.pos)
    if linha:
        return _telegrafar(ini, acao, "investida", linha, _dano_investida(ini))
    return acao if acao.caminho else None


def _executar_investida(ini: Inimigo, m: _Mapa) -> AcaoInimigo:
    """Avança na linha telegrafada: atropela quem estiver nela e para antes de obstáculo ou inimigo.
    Preso nas raízes, a investida não sai (perde a telegrafia)."""
    tg = ini.telegrafia
    if ini.preso:
        return AcaoInimigo(ini.id, "efeito", efeito="PRESO", telegrafia_cancelada=True)
    percorrido: list[Posicao] = []
    atingidos: list[int] = []
    fim = 0
    for t in tg.tiles:
        if not m.transitavel(t) or m.tem_inimigo(t, ini.id):
            break
        percorrido.append(t)
        if t in m.jogador_em:
            atingidos.append(m.jogador_em[t].jogador_id)
        else:
            fim = len(percorrido)
    acao = AcaoInimigo(ini.id, "investida", caminho=percorrido[:fim], dano=tg.dano, efeito=tg.efeito,
                       efeito_duracao=tg.efeito_duracao, tiles=list(tg.tiles), atingidos=atingidos)
    return acao


def _explosivo(ini: Inimigo, m: _Mapa) -> Optional[AcaoInimigo]:
    if ini.telegrafia and ini.telegrafia.tipo == "explodir":
        tg = ini.telegrafia
        area = set(tg.tiles)
        return AcaoInimigo(ini.id, "explodir", dano=tg.dano, efeito=tg.efeito, efeito_duracao=tg.efeito_duracao,
                           tiles=list(tg.tiles),
                           atingidos=[j.jogador_id for j in m.todos if j.pos in area],
                           inimigos_atingidos=[i for i, p in sorted(m.pos.items())
                                               if i != ini.id and p in area and m.vivo(i)])
    vistos = _percebidos(ini, m)
    if not vistos:
        return None
    alvo = _mais_proximo(ini.pos, vistos)
    acao = AcaoInimigo(ini.id, caminho=_aproximar(m, ini.pos, alvo.pos, 1, _passos(ini)))
    pos = acao.destino or ini.pos
    if any(distancia(pos, j.pos) <= RAIO_EXPLOSAO for j in m.jogadores):
        return _telegrafar(ini, acao, "explodir", ao_alcance(pos, RAIO_EXPLOSAO, m.tamanho), ini.dano)
    return acao if acao.caminho else None


def _tanque(ini: Inimigo, m: _Mapa) -> Optional[AcaoInimigo]:
    acao = _bruto(ini, m)
    vistos = _percebidos(ini, m)
    if not vistos:
        return acao
    pos = (acao.destino if acao else None) or ini.pos
    alvo = _mais_proximo(pos, vistos)
    acao = acao or AcaoInimigo(ini.id)
    acao.frente = _frente(pos, alvo.pos)          # o escudo fica virado para quem ele encara
    return acao


def _emboscada(ini: Inimigo, m: _Mapa) -> Optional[AcaoInimigo]:
    if not ini.oculto:
        return _bruto(ini, m)
    if not m.aliados(ini):                        # sobrou sozinha (ou só com outras ocultas): sai da névoa
        acao = _bruto(ini, m) or AcaoInimigo(ini.id)
        acao.revelado = True
        return acao
    vistos = _percebidos(ini, m)
    if not vistos:
        return None                               # de tocaia, sem se mexer
    alvo = _mais_proximo(ini.pos, vistos)
    # rasteja escondida (metade dos passos); se ninguém está a 2 tiles no fim, segue oculta —
    # assim a aranha vem até o grupo e a partida não trava esperando alguém pisar nela
    rota = _aproximar(m, ini.pos, alvo.pos, 1, max(0 if ini.preso else 1, _passos(ini) // 2))
    pos = rota[-1] if rota else ini.pos
    acao = AcaoInimigo(ini.id, caminho=rota)
    if all(distancia(pos, j.pos) > RAIO_EMBOSCADA for j in m.jogadores):
        return acao if rota else None
    acao.revelado = True
    atingido = _ao_alcance(pos, ini.alcance, alvo, m)
    if atingido:
        _golpe(ini, acao, atingido, BONUS_EMBOSCADA)
    return acao


def _xama(ini: Inimigo, m: _Mapa) -> Optional[AcaoInimigo]:
    vistos = _percebidos(ini, m)
    aliados = m.aliados(ini)                      # não cura a si mesmo: senão vira um saco sem fundo
    feridos = [a for a in aliados if m.vivo(a.id) and m.vida[a.id] < a.vida_maxima]
    alcance_fase = _passos(ini) + ini.alcance
    feridos = [a for a in feridos if distancia(ini.pos, m.pos[a.id]) <= alcance_fase]
    if feridos:
        alvo_cura = min(feridos, key=lambda a: (m.vida[a.id] / a.vida_maxima, a.id))
        acao = _apoiar(ini, m, alvo_cura, vistos, "curar")
        if acao:
            return acao
    if not vistos:
        return None
    frente = [a for a in aliados if a.id != ini.id and a.escudo == 0
              and distancia(ini.pos, m.pos[a.id]) <= alcance_fase]
    if frente:
        protegido = min(frente, key=lambda a: (min(distancia(m.pos[a.id], j.pos) for j in vistos), a.id))
        acao = _apoiar(ini, m, protegido, vistos, "escudo")
        if acao:
            return acao
    return _atirador(ini, m) if vistos else None


def _apoiar(ini: Inimigo, m: _Mapa, aliado: Inimigo, vistos: list[Alvo], modo: str) -> Optional[AcaoInimigo]:
    """Chega ao alcance do aliado ficando o mais longe possível dos jogadores, e cura ou dá escudo."""
    opcoes = _alcancaveis(m, ini.pos, _passos(ini))
    destino_aliado = m.pos[aliado.id]

    def nota(p: Posicao) -> tuple:
        longe = min((distancia(p, j.pos) for j in vistos), default=99)
        return (distancia(p, destino_aliado) > ini.alcance, longe <= 1, -min(longe, DISTANCIA_CONFORTO),
                len(opcoes[p]))

    destino = min(opcoes, key=nota)
    acao = AcaoInimigo(ini.id, caminho=opcoes[destino])
    if distancia(destino, destino_aliado) > ini.alcance:
        return acao if acao.caminho else None
    acao.aliado = aliado.id
    if modo == "curar":
        acao.tipo, acao.valor = "curar", min(CURA_XAMA, aliado.vida_maxima - m.vida[aliado.id])
        m.vida[aliado.id] += acao.valor
    else:
        acao.tipo, acao.efeito, acao.valor = "efeito", "ESCUDO", ESCUDO_XAMA
    return acao


COMPORTAMENTOS: dict[str, Callable[[Inimigo, _Mapa], Optional[AcaoInimigo]]] = {
    "BRUTO": _bruto, "MATILHA": _matilha, "ATIRADOR": _atirador, "INVESTIDA": _investida,
    "DIVISOR": _bruto, "XAMA": _xama, "EXPLOSIVO": _explosivo, "TANQUE": _tanque,
    "EMBOSCADA": _emboscada, "CHEFE": _bruto,
}


# ------------------------------------------------------------------ planejamento
def planejar(inimigos: list[Inimigo], jogadores: list[Alvo],
             transitavel: Callable[[Posicao], bool], tamanho: int = TAMANHO,
             bloqueia_tiro: frozenset = frozenset()) -> list[AcaoInimigo]:
    """Ações da fase, em ordem de id. `tamanho` é o lado do mapa (padrão 32, o clássico);
    `bloqueia_tiro`, os tiles que seguram ataque à distância (muralha e fumaça)."""
    m = _Mapa(inimigos, jogadores, transitavel, tamanho, frozenset(bloqueia_tiro))
    acoes: list[AcaoInimigo] = []
    for ini in sorted(inimigos, key=lambda i: i.id):
        if not m.vivo(ini.id):
            continue                                  # caiu na explosão de um aliado nesta fase
        ini = replace(ini, pos=m.pos[ini.id])
        acao = _agir(ini, m)
        if acao is None:
            continue
        acoes.append(acao)
        _registrar(m, ini, acao)
    return acoes


def _agir(ini: Inimigo, m: _Mapa) -> Optional[AcaoInimigo]:
    if ini.impedido:
        return AcaoInimigo(ini.id, "efeito", efeito=ini.impedido, telegrafia_cancelada=ini.telegrafia is not None)
    m.ocupado.discard(ini.pos)                        # o próprio tile não bloqueia o próprio caminho
    try:
        return COMPORTAMENTOS.get(ini.arquetipo, _bruto)(ini, m)
    finally:
        m.ocupado.add(ini.pos)


def _registrar(m: _Mapa, ini: Inimigo, acao: AcaoInimigo) -> None:
    """Atualiza o mapa com o resultado da ação (posição nova, mortes da explosão)."""
    if acao.destino:
        m.ocupado.discard(ini.pos)
        m.ocupado.add(acao.destino)
        m.pos[ini.id] = acao.destino
    if acao.tipo == "explodir":
        m.vida[ini.id] = 0                            # o corpo fica no tile
        for i in acao.inimigos_atingidos:
            m.vida[i] -= acao.dano
