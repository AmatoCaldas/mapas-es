"""Padrões de golpe (v3, pacote N): que tiles um golpe cobre, quem ele atinge, com que fator e
quem é empurrado ou puxado para onde.

Uma fonte de verdade: o servidor (motor/golpes.py) aplica o golpe com este módulo e o cliente tem
um espelho exato em cliente/src/jogo/padroes.ts (prévia da mira). Os dois passam os mesmos casos de
testes/vetores_padroes.json — prévia e servidor nunca discordam. Puro e determinístico: sem banco,
sem rede, sem `random` (a CHUVA sorteia com xorshift32 e a semente da jogada).

Convenções (ARQUITETURA_V3.md, seção 3):
- O = origem (herói), T = tile escolhido; d = eixo dominante de O→T (empate: eixo x).
- Distâncias em Manhattan; linhas por Bresenham (O e T inclusive; o golpe ignora O).
- Fator em porcentagem inteira (100 = ×1,0): a conta de dano dá o mesmo número em Python, TS e SQL.
- Projétil para em Pedra/Parede (`Mapa.bloqueia`) e na 1ª unidade em pé; aliado no caminho segura o
  tiro (`bloqueio`). Unidade caída (vida 0) não segura projétil, mas ocupa o tile.
- Empurrão/puxão anda tile a tile; bater em unidade, terreno intransitável ou borda para no último
  tile livre e soma IMPACTO ao golpe. Puxão que chega colado no herói só para (sem impacto).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

Pos = Tuple[int, int]

PADROES = ("UNICO", "VARREDURA", "ESTOCADA", "GIRO", "CRUZ", "PROJETIL", "PERFURANTE", "RICOCHETE",
           "CORRENTE", "CONE", "AREA", "DOMO", "PROPRIO", "PONTO", "MURALHA", "CHUVA")
INIMIGO, ALIADO = "INIMIGO", "ALIADO"        # lado da unidade em relação a quem golpeia
ATAQUE = "ATAQUE"
IMPACTO = 2                                  # dano extra de quem bate em parede/unidade ao ser empurrado
FATORES_RICOCHETE = (100, 60, 40)            # 1º alvo, 1º salto, 2º salto em diante
CENTRADOS = ("GIRO", "CRUZ")                 # o empurrão sai do centro do golpe, não do herói
SEMENTE_ZERO = 0x9E3779B9                    # xorshift32 não sai do zero
MASCARA = 0xFFFFFFFF


# ------------------------------------------------------------------ entrada e saída
@dataclass(frozen=True)
class Unidade:
    """Quem ocupa o mapa. `lado` é relativo a quem golpeia; `fixo` (chefe 2×2) não é empurrado;
    `caido` (jogador com vida 0) não é alvo de ataque nem segura projétil."""
    tipo: str                 # 'INIMIGO' | 'JOGADOR'
    id: int
    x: int
    y: int
    lado: str
    tamanho: int = 1
    fixo: bool = False
    caido: bool = False

    @property
    def chave(self) -> Tuple[str, int]:
        return (self.tipo, self.id)

    def corpo(self) -> List[Pos]:
        return [(self.x + i, self.y + j) for j in range(self.tamanho) for i in range(self.tamanho)]


@dataclass(frozen=True)
class Mapa:
    """Tamanho do mapa, tiles que param projétil (Pedra, Parede, obstáculos temporários) e tiles
    onde não se pisa (Água, corpo de inimigo morto...). Fora do mapa para tudo."""
    largura: int
    altura: int
    bloqueia: frozenset = frozenset()
    intransitavel: frozenset = frozenset()

    def dentro(self, p: Pos) -> bool:
        return 0 <= p[0] < self.largura and 0 <= p[1] < self.altura

    def para_projetil(self, p: Pos) -> bool:
        return not self.dentro(p) or p in self.bloqueia

    def pisavel(self, p: Pos) -> bool:
        return self.dentro(p) and p not in self.bloqueia and p not in self.intransitavel


@dataclass(frozen=True)
class Golpe:
    padrao: str
    origem: Pos
    alvo: Pos
    categoria: str = ATAQUE           # ATAQUE acerta INIMIGO; DEFESA/SUPORTE (e DOMO) acertam ALIADO
    alcance: int = 1                  # alcance efetivo (PERFURANTE vai até ele)
    params: Mapping = field(default_factory=dict)
    semente: int = 0                  # CHUVA


@dataclass(frozen=True)
class Atingido:
    tipo: str
    id: int
    x: int                            # o tile do golpe que pegou nele (no 2×2, uma célula do corpo)
    y: int
    pct: int                          # fator × 100

    @property
    def fator(self) -> float:
        return self.pct / 100


@dataclass(frozen=True)
class Movimento:
    tipo: str
    id: int
    de: Pos
    para: Pos
    impacto: int


@dataclass(frozen=True)
class Resultado:
    tiles: Tuple[Pos, ...]            # área desenhada
    atingidos: Tuple[Atingido, ...]
    movimentos: Tuple[Movimento, ...]
    bloqueio: Optional[Pos]           # onde o golpe parou sem acertar (pedra, aliado, PONTO ocupado)
    direcao: Optional[Pos]


# ------------------------------------------------------------------ geometria básica
def distancia(a: Pos, b: Pos) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _sinal(v: int) -> int:
    return (v > 0) - (v < 0)


def direcao(origem: Pos, alvo: Pos) -> Optional[Pos]:
    """Passo unitário no eixo dominante de origem→alvo (empate: eixo x); None se coincidem."""
    dx, dy = alvo[0] - origem[0], alvo[1] - origem[1]
    if dx == 0 and dy == 0:
        return None
    return (_sinal(dx), 0) if abs(dx) >= abs(dy) else (0, _sinal(dy))


def _perpendicular(d: Pos) -> Pos:
    return (-d[1], d[0])


def _soma(p: Pos, d: Pos, k: int = 1) -> Pos:
    return (p[0] + d[0] * k, p[1] + d[1] * k)


def bresenham(a: Pos, b: Pos) -> List[Pos]:
    """Tiles da linha de a até b, inclusive os dois (passos diagonais permitidos)."""
    x, y = a
    dx, dy = abs(b[0] - x), -abs(b[1] - y)
    sx, sy = (1 if x < b[0] else -1), (1 if y < b[1] else -1)
    erro = dx + dy
    linha = [(x, y)]
    while (x, y) != tuple(b):
        e2 = 2 * erro
        if e2 >= dy:
            erro += dy
            x += sx
        if e2 <= dx:
            erro += dx
            y += sy
        linha.append((x, y))
    return linha


def losango(centro: Pos, raio: int, mapa: Mapa) -> List[Pos]:
    cx, cy = centro
    return [(x, y) for y in range(cy - raio, cy + raio + 1) for x in range(cx - raio, cx + raio + 1)
            if abs(x - cx) + abs(y - cy) <= raio and mapa.dentro((x, y))]


def distancia_corpos(a: Unidade, b: Unidade) -> int:
    return min(distancia(p, q) for p in a.corpo() for q in b.corpo())


def xorshift32(estado: int) -> int:
    x = estado & MASCARA
    x ^= (x << 13) & MASCARA
    x ^= x >> 17
    x ^= (x << 5) & MASCARA
    return x & MASCARA


def semente_jogada(partida: int, rodada: int, jogador: int, alvo: Pos) -> int:
    """Semente da CHUVA: a mesma jogada (partida, rodada, quem, onde) sorteia os mesmos tiles —
    o servidor reproduz e a prévia do cliente acerta."""
    return (partida * 1000003 + rodada * 7919 + jogador * 101 + alvo[0] * 32 + alvo[1]) & MASCARA


def valor_com_fator(base: int, fator: float) -> int:
    """Valor de um alvo: base × fator arredondado para cima no meio (a mesma conta do banco)."""
    return (base * round(fator * 100) + 50) // 100


# ------------------------------------------------------------------ cena: golpe + mapa + unidades
class _Cena:
    def __init__(self, golpe: Golpe, mapa: Mapa, unidades: Sequence[Unidade]):
        self.golpe, self.mapa, self.unidades = golpe, mapa, list(unidades)
        self.por_tile: Dict[Pos, List[Unidade]] = {}
        for u in self.unidades:
            for p in u.corpo():
                self.por_tile.setdefault(p, []).append(u)
        self.d = direcao(golpe.origem, golpe.alvo)

    def param(self, nome: str, padrao: int = 0) -> int:
        return int(self.golpe.params.get(nome, padrao) or 0)

    def em(self, p: Pos) -> List[Unidade]:
        return self.por_tile.get(p, [])

    def valido(self, u: Unidade) -> bool:
        if self.golpe.padrao == "DOMO" or self.golpe.categoria != ATAQUE:
            return u.lado == ALIADO
        return u.lado == INIMIGO and not u.caido


Acerto = Tuple[Unidade, Pos, int]                     # (unidade, tile do acerto, fator %)
Geometria = Tuple[List[Pos], List[Acerto], Optional[Pos]]


def _nos_tiles(cena: _Cena, tiles: Sequence[Pos]) -> List[Acerto]:
    """Quem é atingido numa área: cada unidade válida uma vez, no 1º tile do golpe que a cobre."""
    acertos: List[Acerto] = []
    vistos = set()
    for p in tiles:
        for u in cena.em(p):
            if cena.valido(u) and u.chave not in vistos:
                vistos.add(u.chave)
                acertos.append((u, p, 100))
    return acertos


def _area(cena: _Cena, tiles: List[Pos]) -> Geometria:
    return tiles, _nos_tiles(cena, tiles), None


def _voo(cena: _Cena, caminho: Sequence[Pos], perfura: bool) -> Geometria:
    """Projétil tile a tile: para no terreno que bloqueia; sem `perfura`, para na 1ª unidade em pé
    (aliado no caminho segura o tiro e vira `bloqueio`)."""
    tiles: List[Pos] = []
    acertos: List[Acerto] = []
    vistos = set()
    for p in caminho:
        if cena.mapa.para_projetil(p):
            return tiles, acertos, p
        tiles.append(p)
        for u in cena.em(p):
            if u.caido:
                continue
            if cena.valido(u):
                if u.chave not in vistos:
                    vistos.add(u.chave)
                    acertos.append((u, p, 100))
                if not perfura:
                    return tiles, acertos, None
            elif not perfura:
                return tiles, acertos, p
    return tiles, acertos, None


def _mais_perto(cena: _Cena, de: Unidade, atingidos: set, alcance: int) -> Optional[Unidade]:
    candidatos = [u for u in cena.unidades
                  if cena.valido(u) and not u.caido and u.chave not in atingidos
                  and distancia_corpos(de, u) <= alcance]
    if not candidatos:
        return None
    return min(candidatos, key=lambda u: (distancia_corpos(de, u), u.y, u.x, u.tipo, u.id))


def _saltar(cena: _Cena, tiles: List[Pos], acertos: List[Acerto]) -> None:
    """RICOCHETE/CORRENTE: do último atingido para o válido mais perto ainda não atingido."""
    atual = acertos[0][0]
    for k in range(1, cena.param("saltos") + 1):
        prox = _mais_perto(cena, atual, {a[0].chave for a in acertos}, cena.param("distancia"))
        if prox is None:
            return
        acertos.append((prox, (prox.x, prox.y), FATORES_RICOCHETE[min(k, len(FATORES_RICOCHETE) - 1)]))
        tiles.append((prox.x, prox.y))
        atual = prox


# ------------------------------------------------------------------ um padrão por função
def _unico(c: _Cena) -> Geometria:
    return _area(c, [c.golpe.alvo] if c.mapa.dentro(c.golpe.alvo) else [])


def _varredura(c: _Cena) -> Geometria:
    if c.d is None:
        return [], [], None
    centro, lado = _soma(c.golpe.origem, c.d), _perpendicular(c.d)
    meia = (c.param("largura", 3) - 1) // 2
    return _area(c, [p for p in (_soma(centro, lado, j) for j in range(-meia, meia + 1)) if c.mapa.dentro(p)])


def _estocada(c: _Cena) -> Geometria:
    if c.d is None:
        return [], [], None
    tiles: List[Pos] = []
    for i in range(1, c.param("comprimento", 1) + 1):
        p = _soma(c.golpe.origem, c.d, i)
        if c.mapa.para_projetil(p):
            return tiles, _nos_tiles(c, tiles), p
        tiles.append(p)
    return _area(c, tiles)


def _giro(c: _Cena) -> Geometria:
    ox, oy = c.golpe.origem
    return _area(c, [(ox + dx, oy + dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                     if (dx, dy) != (0, 0) and c.mapa.dentro((ox + dx, oy + dy))])


def _cruz(c: _Cena) -> Geometria:
    tx, ty = c.golpe.alvo
    return _area(c, [p for p in ((tx, ty), (tx, ty - 1), (tx - 1, ty), (tx + 1, ty), (tx, ty + 1))
                     if c.mapa.dentro(p)])


def _projetil(c: _Cena) -> Geometria:
    return _voo(c, bresenham(c.golpe.origem, c.golpe.alvo)[1:], perfura=False)


def _perfurante(c: _Cena) -> Geometria:
    o, t, alcance = c.golpe.origem, c.golpe.alvo, c.golpe.alcance
    if c.d is None or alcance <= 0:
        return [], [], None
    fim = (o[0] + (t[0] - o[0]) * alcance, o[1] + (t[1] - o[1]) * alcance)
    caminho = []
    for p in bresenham(o, fim)[1:]:
        if distancia(o, p) > alcance:
            break
        caminho.append(p)
    return _voo(c, caminho, perfura=True)


def _ricochete(c: _Cena) -> Geometria:
    tiles, acertos, bloqueio = _projetil(c)
    if acertos:
        _saltar(c, tiles, acertos)
    return tiles, acertos, bloqueio


def _corrente(c: _Cena) -> Geometria:
    t = c.golpe.alvo
    if not c.mapa.dentro(t):
        return [], [], None
    tiles = [t]
    primeiro = next((u for u in c.em(t) if c.valido(u)), None)
    if primeiro is None:
        return tiles, [], None
    acertos: List[Acerto] = [(primeiro, t, 100)]
    _saltar(c, tiles, acertos)
    return tiles, acertos, None


def _cone(c: _Cena) -> Geometria:
    if c.d is None:
        return [], [], None
    lado, tiles = _perpendicular(c.d), []
    for i in range(1, c.param("comprimento", 1) + 1):
        eixo = _soma(c.golpe.origem, c.d, i)
        tiles += [p for p in (_soma(eixo, lado, j) for j in range(-(i - 1), i)) if c.mapa.dentro(p)]
    return _area(c, tiles)


def _losango(c: _Cena) -> Geometria:
    return _area(c, losango(c.golpe.alvo, c.param("raio"), c.mapa))


def _proprio(c: _Cena) -> Geometria:
    return _area(c, [c.golpe.origem])


def _ponto(c: _Cena) -> Geometria:
    t = c.golpe.alvo
    if c.mapa.pisavel(t) and not c.em(t):
        return [t], [], None
    return [], [], t


def _muralha(c: _Cena) -> Geometria:
    if c.d is None:
        return [], [], None
    lado, n = _perpendicular(c.d), c.param("comprimento", 1)
    tiles = [p for p in (_soma(c.golpe.alvo, lado, k - (n - 1) // 2) for k in range(n)) if c.mapa.dentro(p)]
    return tiles, [], None


def _chuva(c: _Cena) -> Geometria:
    tx, ty = c.golpe.alvo
    vagas = [(x, y) for y in (ty - 1, ty, ty + 1) for x in (tx - 1, tx, tx + 1) if c.mapa.dentro((x, y))]
    k = min(c.param("impactos", 1), len(vagas))
    estado = (c.golpe.semente & MASCARA) or SEMENTE_ZERO
    for i in range(k):                                  # Fisher–Yates parcial
        estado = xorshift32(estado)
        j = i + estado % (len(vagas) - i)
        vagas[i], vagas[j] = vagas[j], vagas[i]
    return _area(c, vagas[:k])


_GEOMETRIA: Dict[str, Callable[[_Cena], Geometria]] = {
    "UNICO": _unico, "VARREDURA": _varredura, "ESTOCADA": _estocada, "GIRO": _giro, "CRUZ": _cruz,
    "PROJETIL": _projetil, "PERFURANTE": _perfurante, "RICOCHETE": _ricochete, "CORRENTE": _corrente,
    "CONE": _cone, "AREA": _losango, "DOMO": _losango, "PROPRIO": _proprio, "PONTO": _ponto,
    "MURALHA": _muralha, "CHUVA": _chuva,
}


# ------------------------------------------------------------------ fator de flanco
def _flanco(c: _Cena, acertos: List[Acerto]) -> List[Acerto]:
    """Adaga: +50% (params.flanco = 1.5) se o alvo tem outro aliado em pé colado nele."""
    flanco = c.golpe.params.get("flanco")
    if not flanco or c.golpe.categoria != ATAQUE:
        return acertos
    pct_flanco = round(float(flanco) * 100)
    parceiros = [u for u in c.unidades
                 if u.lado == ALIADO and not u.caido and c.golpe.origem not in u.corpo()]
    return [(u, p, pct * pct_flanco // 100 if any(distancia_corpos(u, a) == 1 for a in parceiros) else pct)
            for u, p, pct in acertos]


# ------------------------------------------------------------------ empurrar e puxar
def _passo(golpe: Golpe, u: Unidade, puxa: bool) -> Optional[Pos]:
    o = golpe.origem
    if puxa:
        return direcao((u.x, u.y), o)
    centro = golpe.alvo if golpe.padrao == "CRUZ" else o
    passo = direcao(centro, (u.x, u.y))
    return passo if passo is not None else direcao(o, golpe.alvo)


def _deslizar(golpe: Golpe, mapa: Mapa, ocupado: set, u: Unidade, n: int, puxa: bool) -> Optional[Movimento]:
    passo = _passo(golpe, u, puxa)
    de = (u.x, u.y)
    if passo is None:
        return None
    pos, impacto = de, 0
    ocupado.discard(de)
    for _ in range(n):
        prox = _soma(pos, passo)
        if puxa and prox == tuple(golpe.origem):
            break
        if not mapa.pisavel(prox) or prox in ocupado:
            impacto = IMPACTO
            break
        pos = prox
    ocupado.add(pos)
    return Movimento(u.tipo, u.id, de, pos, impacto) if pos != de or impacto else None


def resolver_movimentos(golpe: Golpe, mapa: Mapa, unidades: Sequence[Unidade],
                        atingidos: Sequence[Unidade]) -> List[Movimento]:
    """Empurra (para longe de O; em GIRO/CRUZ, do centro) ou puxa (para O) os atingidos que podem
    se mover. Quem está mais à frente anda primeiro, para os de trás poderem segui-lo."""
    params = golpe.params
    empurra, puxa = int(params.get("empurra", 0) or 0), int(params.get("puxa", 0) or 0)
    if golpe.categoria != ATAQUE or (empurra <= 0 and puxa <= 0):
        return []
    puxando = puxa > 0
    n = puxa if puxando else empurra
    centro = golpe.alvo if golpe.padrao == "CRUZ" else golpe.origem
    ocupado = {p for u in unidades for p in u.corpo()}
    moveis = [u for u in atingidos if not u.fixo and u.tamanho == 1]
    if puxando:
        ordem = sorted(moveis, key=lambda u: distancia(golpe.origem, (u.x, u.y)))
    else:
        ordem = sorted(moveis, key=lambda u: -distancia(centro, (u.x, u.y)))
    movimentos = []
    for u in ordem:
        m = _deslizar(golpe, mapa, ocupado, u, n, puxando)
        if m is not None:
            movimentos.append(m)
    return movimentos


# ------------------------------------------------------------------ ponto de entrada
def calcular(golpe: Golpe, mapa: Mapa, unidades: Sequence[Unidade]) -> Resultado:
    """Tiles, atingidos (com fator) e movimentos do golpe. Padrão desconhecido não acerta nada."""
    cena = _Cena(golpe, mapa, unidades)
    geometria = _GEOMETRIA.get(golpe.padrao)
    if geometria is None:
        return Resultado((), (), (), None, cena.d)
    tiles, acertos, bloqueio = geometria(cena)
    acertos = _flanco(cena, acertos)
    movimentos = resolver_movimentos(golpe, mapa, cena.unidades, [u for u, _, _ in acertos])
    atingidos = tuple(Atingido(u.tipo, u.id, p[0], p[1], pct) for u, p, pct in acertos)
    return Resultado(tuple(tiles), atingidos, tuple(movimentos), bloqueio, cena.d)


# ------------------------------------------------------------------ JSON (vetores de teste e cliente)
def _pos(v) -> Pos:
    return (int(v[0]), int(v[1]))


def de_json(entrada: Mapping) -> Tuple[Golpe, Mapa, List[Unidade]]:
    """Entrada no formato dos vetores (o mesmo objeto que o padroes.ts recebe)."""
    m = entrada["mapa"]
    mapa = Mapa(int(m["largura"]), int(m["altura"]),
                frozenset(_pos(p) for p in m.get("bloqueia", [])),
                frozenset(_pos(p) for p in m.get("intransitavel", [])))
    golpe = Golpe(entrada["padrao"], _pos(entrada["origem"]), _pos(entrada["alvo"]),
                  entrada.get("categoria", ATAQUE), int(entrada.get("alcance", 1)),
                  dict(entrada.get("params", {})), int(entrada.get("semente", 0)))
    unidades = [Unidade(u["tipo"], int(u["id"]), int(u["x"]), int(u["y"]), u["lado"],
                        int(u.get("tamanho", 1)), bool(u.get("fixo", False)), bool(u.get("caido", False)))
                for u in entrada.get("unidades", [])]
    return golpe, mapa, unidades


def para_json(r: Resultado) -> dict:
    return {
        "tiles": [list(p) for p in r.tiles],
        "atingidos": [{"tipo": a.tipo, "id": a.id, "x": a.x, "y": a.y, "fator": a.fator} for a in r.atingidos],
        "movimentos": [{"tipo": m.tipo, "id": m.id, "de": list(m.de), "para": list(m.para), "impacto": m.impacto}
                       for m in r.movimentos],
        "bloqueio": list(r.bloqueio) if r.bloqueio is not None else None,
        "direcao": list(r.direcao) if r.direcao is not None else None,
    }
