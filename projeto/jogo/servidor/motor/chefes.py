"""IA dos chefes (função pura, determinística pela semente).

Recebe uma `Situacao` (estado do chefe 2×2, jogadores, tiles transitáveis, rodada, semente) e
devolve um `PlanoChefe`: a lista de ações tipadas da vez e o novo estado do chefe (a onda 2 grava
o estado no banco e aplica o dano/efeitos das ações). Nada aqui toca em banco nem em rede.

Regras comuns (seção 5 do contrato):
- Fases em 66% e 33% de vida; a troca de fase dispara o comportamento de cada chefe.
- O ataque forte é SEMPRE telegrafado: numa vez o chefe marca os tiles (ação `telegrafar`), na vez
  seguinte ele executa (`executar`/`emergir`) e só acerta quem continuou nos tiles marcados.
- Depois do ataque forte vem a janela vulnerável: durante a fase dos jogadores que segue, o chefe
  recebe dano ×MULT_DANO_VULNERAVEL e, na vez seguinte dele, só se recupera (não age).
- No turno em que telegrafa, o chefe fica parado preparando (quadros 8–9 do sprite).
- Manto de Névoa (JogadorAlvo.invisivel): o chefe não escolhe o invisível como alvo (nem para mirar a
  área do ataque forte), mas a área já marcada e o golpe em área acertam quem estiver nela.
- Raízes (Situacao.preso): o chefe não anda, não pula/voa, não investe e não se enterra; bate em
  quem estiver ao alcance e o ataque forte em área continua (executado no lugar, sem deslocamento).

Ações (campo `tipo` no JSON, sempre com `inimigo_id` do chefe):
  telegrafar {ataque, tiles, dano, efeito, efeito_duracao, destino}
  executar   {ataque, tiles, dano, efeito, efeito_duracao, destino, acertos:[{jogador_id, dano}]}
  emergir    {pos, tiles, dano, efeito, efeito_duracao, acertos}
  mover      {caminho:[pos do canto superior esquerdo]}     pular {de, para, motivo}
  invocar    {tipo_inimigo, posicoes}                      enterrar {pos}
  poca       {tiles, rodadas, efeito, efeito_duracao}      gelo {tiles, rodadas, efeito}
  atacar     {jogador_id, dano, efeito, efeito_duracao}    fase {fase}    vulneravel {rodadas}
"""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field, fields, replace
from typing import Callable, ClassVar, Mapping, Optional, Union

from .grade import Posicao

TAM = 2                         # chefes ocupam 2×2; `pos` é o canto superior esquerdo
DIRECOES = ((1, 0), (-1, 0), (0, 1), (0, -1))
JANELA_VULNERAVEL = 1
MULT_DANO_VULNERAVEL = 1.5      # a onda 2 multiplica o dano recebido enquanto `vulneravel > 0`
MAX_INVOCADOS = 6
INTERVALO_INVOCACAO = 3         # Rei Goblin chama reforços a cada 3 rodadas
CD_FORTE = {1: 5, 2: 4, 3: 3}   # rodadas entre ataques fortes (contadas a partir do telegrafar)
CD_ENTERRAR = {2: 6, 3: 5}
RODADAS_POCA = 3
RODADAS_GELO = 3
ALCANCE_CUSPE = 6
GELO_NEVASCA = 6                # tiles congelados pela nevasca do Yeti ao trocar de fase
POUSO_MIN, POUSO_MAX = 2, 5     # distância do pouso (pulo/voo) até o jogador mais perto


@dataclass(frozen=True)
class Ficha:
    tipo: int
    nome: str
    vida: int
    dano: int
    passos: int
    alcance: int
    efeito: Optional[str]
    efeito_duracao: int


FICHAS = {
    16: Ficha(16, "Rei Goblin", 90, 8, 2, 1, None, 0),
    17: Ficha(17, "Matriarca do Lodo", 100, 7, 2, 2, "VENENO", 2),
    18: Ficha(18, "Escorpião-Imperador", 110, 10, 3, 1, "VENENO", 3),
    19: Ficha(19, "Yeti Ancião", 130, 11, 2, 2, "CONGELADO", 1),
    8: Ficha(8, "Dragão Ancestral", 160, 15, 2, 3, "QUEIMADURA", 2),
}


def vida_chefe(tipo: int, jogadores: int) -> int:
    """Vida máxima do chefe para o tamanho do grupo (+60% por jogador além do 1º)."""
    return round(FICHAS[tipo].vida * (1 + 0.6 * (max(1, jogadores) - 1)))


def fase_por_vida(vida: int, vida_max: int) -> int:
    if vida * 100 <= vida_max * 33:
        return 3
    if vida * 100 <= vida_max * 66:
        return 2
    return 1


def dano_forte(ficha: Ficha, fase: int) -> int:
    return round(ficha.dano * 1.75) + 2 * (fase - 1)


# ------------------------------------------------------------------------------ entrada
def _pos(v) -> Optional[Posicao]:
    return None if v is None else (int(v[0]), int(v[1]))


@dataclass(frozen=True)
class Telegrafia:
    ataque: str
    tiles: tuple[Posicao, ...]
    dano: int
    efeito: Optional[str] = None
    efeito_duracao: int = 0
    destino: Optional[Posicao] = None     # onde o chefe termina (investida, emergir)

    def para_dict(self) -> dict:
        return _json(self)

    @classmethod
    def de_dict(cls, d: Mapping) -> "Telegrafia":
        return cls(d["ataque"], tuple(_pos(t) for t in d["tiles"]), int(d["dano"]), d.get("efeito"),
                   int(d.get("efeito_duracao") or 0), _pos(d.get("destino")))


@dataclass(frozen=True)
class EstadoChefe:
    id: int
    tipo: int
    pos: Posicao
    vida: int
    vida_max: int
    fase: int = 1
    cooldowns: Mapping[str, int] = field(default_factory=dict)
    telegrafia: Optional[Telegrafia] = None
    vulneravel: int = 0
    enterrado: bool = False
    marcos: frozenset = frozenset()       # gatilhos que só acontecem uma vez (pulo a 50%, voo por fase)

    @property
    def invulneravel(self) -> bool:
        return self.enterrado

    def cd(self, nome: str) -> int:
        return self.cooldowns.get(nome, 0)

    def para_dict(self) -> dict:
        d = _json(self)
        d["marcos"] = sorted(self.marcos)
        return d

    @classmethod
    def de_dict(cls, d: Mapping) -> "EstadoChefe":
        tel = d.get("telegrafia")
        return cls(int(d["id"]), int(d["tipo"]), _pos(d["pos"]), int(d["vida"]), int(d["vida_max"]),
                   int(d.get("fase", 1)), dict(d.get("cooldowns") or {}),
                   Telegrafia.de_dict(tel) if tel else None, int(d.get("vulneravel", 0)),
                   bool(d.get("enterrado", False)), frozenset(d.get("marcos") or ()))


@dataclass(frozen=True)
class JogadorAlvo:
    id: int
    pos: Posicao
    vida: int = 100
    invisivel: bool = False            # Manto de Névoa: o chefe não mira nele, mas a área marcada pega


@dataclass(frozen=True)
class Situacao:
    chefe: EstadoChefe
    jogadores: tuple[JogadorAlvo, ...]
    transitaveis: frozenset            # tiles em que dá para pisar (arena)
    rodada: int
    semente: int
    ocupados: frozenset = frozenset()  # outros inimigos: bloqueiam passo e invocação
    invocados_vivos: int = 0
    preso: bool = False                # Raízes: não anda, não pula, não investe nem se enterra (mas bate)


# ------------------------------------------------------------------------------ saída
@dataclass(frozen=True)
class Acerto:
    jogador_id: int
    dano: int


@dataclass(frozen=True)
class Telegrafar:
    tipo: ClassVar[str] = "telegrafar"
    ataque: str
    tiles: tuple[Posicao, ...]
    dano: int
    efeito: Optional[str] = None
    efeito_duracao: int = 0
    destino: Optional[Posicao] = None


@dataclass(frozen=True)
class Executar:
    tipo: ClassVar[str] = "executar"
    ataque: str
    tiles: tuple[Posicao, ...]
    dano: int
    efeito: Optional[str]
    efeito_duracao: int
    acertos: tuple[Acerto, ...]
    destino: Optional[Posicao] = None


@dataclass(frozen=True)
class Emergir:
    tipo: ClassVar[str] = "emergir"
    pos: Posicao
    tiles: tuple[Posicao, ...]
    dano: int
    efeito: Optional[str]
    efeito_duracao: int
    acertos: tuple[Acerto, ...]


@dataclass(frozen=True)
class Mover:
    tipo: ClassVar[str] = "mover"
    caminho: tuple[Posicao, ...]


@dataclass(frozen=True)
class Pular:
    tipo: ClassVar[str] = "pular"
    de: Posicao
    para: Posicao
    motivo: str          # 'pulo' (Rei Goblin a 50%) | 'voo' (Dragão entre fases)


@dataclass(frozen=True)
class Invocar:
    tipo: ClassVar[str] = "invocar"
    tipo_inimigo: int
    posicoes: tuple[Posicao, ...]


@dataclass(frozen=True)
class Enterrar:
    tipo: ClassVar[str] = "enterrar"
    pos: Posicao


@dataclass(frozen=True)
class Poca:
    tipo: ClassVar[str] = "poca"
    tiles: tuple[Posicao, ...]
    rodadas: int
    efeito: str = "VENENO"
    efeito_duracao: int = 2


@dataclass(frozen=True)
class Gelo:
    tipo: ClassVar[str] = "gelo"
    tiles: tuple[Posicao, ...]
    rodadas: int
    efeito: str = "LENTO"


@dataclass(frozen=True)
class Atacar:
    tipo: ClassVar[str] = "atacar"
    jogador_id: int
    dano: int
    efeito: Optional[str] = None
    efeito_duracao: int = 0


@dataclass(frozen=True)
class TrocarFase:
    tipo: ClassVar[str] = "fase"
    fase: int


@dataclass(frozen=True)
class Vulneravel:
    tipo: ClassVar[str] = "vulneravel"
    rodadas: int


Acao = Union[Telegrafar, Executar, Emergir, Mover, Pular, Invocar, Enterrar, Poca, Gelo, Atacar,
             TrocarFase, Vulneravel]


@dataclass(frozen=True)
class PlanoChefe:
    acoes: tuple[Acao, ...]
    estado: EstadoChefe

    def para_dicts(self) -> list[dict]:
        return [{"tipo": a.tipo, "inimigo_id": self.estado.id, **_json(a)} for a in self.acoes]


def _json(valor):
    """Dataclass/tupla/conjunto → estruturas JSON (posições viram listas [x, y])."""
    if hasattr(valor, "__dataclass_fields__"):
        return {f.name: _json(getattr(valor, f.name)) for f in fields(valor)}
    if isinstance(valor, (tuple, list)):
        return [_json(v) for v in valor]
    if isinstance(valor, (set, frozenset)):
        return sorted(_json(v) for v in valor)
    if isinstance(valor, Mapping):
        return {k: _json(v) for k, v in valor.items()}
    return valor


# ------------------------------------------------------------------------------ geometria 2×2
def corpo(pos: Posicao, tam: int = TAM) -> list[Posicao]:
    return [(pos[0] + dx, pos[1] + dy) for dy in range(tam) for dx in range(tam)]


def dist_corpo(pos: Posicao, p: Posicao, tam: int = TAM) -> int:
    """Distância de Manhattan de um tile até o tile mais próximo do corpo do chefe."""
    dx = max(pos[0] - p[0], 0, p[0] - (pos[0] + tam - 1))
    dy = max(pos[1] - p[1], 0, p[1] - (pos[1] + tam - 1))
    return dx + dy


def cone(pos: Posicao, direcao: tuple[int, int], comprimento: int, tam: int = TAM) -> list[Posicao]:
    """Cone à frente do corpo: largura `tam` na 1ª linha e +1 de cada lado a cada linha."""
    dx, dy = direcao
    tiles = []
    for k in range(1, comprimento + 1):
        abre = k - 1
        if dx:
            x = pos[0] + tam - 1 + k if dx > 0 else pos[0] - k
            tiles += [(x, y) for y in range(pos[1] - abre, pos[1] + tam + abre)]
        else:
            y = pos[1] + tam - 1 + k if dy > 0 else pos[1] - k
            tiles += [(x, y) for x in range(pos[0] - abre, pos[0] + tam + abre)]
    return tiles


def faixa(pos: Posicao, direcao: tuple[int, int], k: int, tam: int = TAM) -> list[Posicao]:
    """A k-ésima linha (largura `tam`) à frente do corpo."""
    dx, dy = direcao
    if dx:
        x = pos[0] + tam - 1 + k if dx > 0 else pos[0] - k
        return [(x, pos[1] + i) for i in range(tam)]
    y = pos[1] + tam - 1 + k if dy > 0 else pos[1] - k
    return [(pos[0] + i, y) for i in range(tam)]


class _Ctx:
    """Dados derivados da situação, calculados uma vez por planejamento (somente leitura)."""

    def __init__(self, s: Situacao, rnd: Optional[random.Random] = None):
        self.s = s
        self.ficha = FICHAS[s.chefe.tipo]
        self.rnd = rnd or random.Random(f"chefe:{s.semente}:{s.chefe.id}:{s.rodada}")
        self.vivos = sorted((j for j in s.jogadores if j.vida > 0), key=lambda j: j.id)
        self.miraveis = [j for j in self.vivos if not j.invisivel]     # quem o chefe escolhe como alvo
        self.pos_jogadores = frozenset(j.pos for j in self.vivos)
        self.bloqueados = (frozenset(s.ocupados) | self.pos_jogadores) - frozenset(corpo(s.chefe.pos))

    def com_invocados(self, acoes: list) -> "_Ctx":
        """Contexto novo em que quem acabou de ser invocado já ocupa o tile."""
        novos = [p for a in acoes if isinstance(a, Invocar) for p in a.posicoes]
        if not novos:
            return self
        s = replace(self.s, ocupados=frozenset(self.s.ocupados) | frozenset(novos),
                    invocados_vivos=self.s.invocados_vivos + len(novos))
        return _Ctx(s, self.rnd)

    def cabe(self, pos: Posicao) -> bool:
        return all(t in self.s.transitaveis and t not in self.bloqueados for t in corpo(pos))

    def acertos(self, tiles, dano: int) -> tuple[Acerto, ...]:
        alvo = set(tiles)
        return tuple(Acerto(j.id, dano) for j in self.vivos if j.pos in alvo)

    def no_chao(self, tiles) -> tuple[Posicao, ...]:
        """Só os tiles transitáveis (sem repetição, em ordem estável)."""
        return tuple(sorted({t for t in tiles if t in self.s.transitaveis}, key=lambda p: (p[1], p[0])))

    def livres_perto(self, pos: Posicao, n: int) -> list[Posicao]:
        """Até n tiles livres mais perto do corpo (invocações), desempate pela semente."""
        proibidos = self.bloqueados | frozenset(corpo(pos))
        candidatos = [t for t in self.s.transitaveis if t not in proibidos]
        sorteio = {t: self.rnd.random() for t in sorted(candidatos)}
        return sorted(candidatos, key=lambda t: (dist_corpo(pos, t), sorteio[t]))[:n]

    def alvo_mais_proximo(self, pos: Posicao) -> Optional[JogadorAlvo]:
        if not self.miraveis:
            return None
        return min(self.miraveis, key=lambda j: (dist_corpo(pos, j.pos), j.vida, j.id))

    def rota(self, origem: Posicao, chegou: Callable[[Posicao], bool]) -> Optional[list[Posicao]]:
        """BFS de posições do canto do 2×2; devolve o caminho (sem a origem) até a 1ª que `chegou`."""
        anterior = {origem: origem}
        fila = deque([origem])
        while fila:
            atual = fila.popleft()
            for dx, dy in DIRECOES:
                prox = (atual[0] + dx, atual[1] + dy)
                if prox in anterior or not self.cabe(prox):
                    continue
                anterior[prox] = atual
                if chegou(prox):
                    rota = [prox]
                    while anterior[rota[-1]] != origem:
                        rota.append(anterior[rota[-1]])
                    return list(reversed(rota))
                fila.append(prox)
        return None

    def pouso_longe(self, pos: Posicao) -> Optional[Posicao]:
        """Pulo/voo para o outro lado: o mais longe de onde estava, mas a POUSO_MIN–POUSO_MAX
        tiles do jogador mais perto (não cai em cima de ninguém nem some no canto da arena)."""
        cantos = sorted({(x, y) for x, y in self.s.transitaveis if self.cabe((x, y))} - {pos})
        if not cantos:
            return None
        sorteio = {c: self.rnd.random() for c in cantos}
        perto = {c: min((dist_corpo(c, j.pos) for j in self.miraveis), default=POUSO_MIN) for c in cantos}
        bons = [c for c in cantos if POUSO_MIN <= perto[c] <= POUSO_MAX]
        if not bons:
            return max(cantos, key=lambda c: (perto[c], sorteio[c]))
        return max(bons, key=lambda c: (abs(c[0] - pos[0]) + abs(c[1] - pos[1]), sorteio[c]))

    def pouso_perto(self, alvo: Posicao, origem: Posicao) -> Posicao:
        """Posição livre mais próxima de `alvo` (cai de volta na origem se não houver)."""
        if alvo == origem or self.cabe(alvo):
            return alvo
        vistos, fila = {alvo}, deque([alvo])
        while fila:
            atual = fila.popleft()
            for dx, dy in DIRECOES:
                prox = (atual[0] + dx, atual[1] + dy)
                if prox in vistos or not any(t in self.s.transitaveis for t in corpo(prox)):
                    continue
                if prox == origem or self.cabe(prox):
                    return prox
                vistos.add(prox)
                fila.append(prox)
        return origem


# ------------------------------------------------------------------------------ formas dos ataques fortes
Forma = Callable[[EstadoChefe, _Ctx], Optional[Telegrafia]]


def _melhor_direcao(ctx: _Ctx, pos: Posicao, desenho: Callable[[tuple[int, int]], list[Posicao]]
                    ) -> Optional[list[Posicao]]:
    """Direção cujo desenho pega mais jogadores (desempate: alvo mais perto; depois a ordem fixa)."""
    melhor, nota_melhor = None, None
    for d in DIRECOES:
        tiles = desenho(d)
        dentro = [j for j in ctx.miraveis if j.pos in set(tiles)]
        if not dentro:
            continue
        nota = (len(dentro), -min(dist_corpo(pos, j.pos) for j in dentro))
        if nota_melhor is None or nota > nota_melhor:
            melhor, nota_melhor = tiles, nota
    return melhor


def _forma_cone(ataque: str, comprimento: Mapping[int, int]) -> Forma:
    def forma(ch: EstadoChefe, ctx: _Ctx) -> Optional[Telegrafia]:
        tiles = _melhor_direcao(ctx, ch.pos, lambda d: list(ctx.no_chao(cone(ch.pos, d, comprimento[ch.fase]))))
        if not tiles:
            return None
        f = ctx.ficha
        return Telegrafia(ataque, tuple(tiles), dano_forte(f, ch.fase), f.efeito, f.efeito_duracao)
    return forma


def _faixa_investida(ch: EstadoChefe, ctx: _Ctx, d: tuple[int, int], limite: int) -> tuple[list[Posicao], Posicao]:
    """Linha reta 2-larga até bater em parede/inimigo (jogadores são atravessados e atingidos)."""
    tiles: list[Posicao] = []
    destino = ch.pos
    for k in range(1, limite + 1):
        linha = faixa(ch.pos, d, k)
        if any(t not in ctx.s.transitaveis or t in ctx.s.ocupados for t in linha):
            break
        tiles += linha
        destino = (ch.pos[0] + d[0] * k, ch.pos[1] + d[1] * k)
    return tiles, destino


def _forma_investida(ch: EstadoChefe, ctx: _Ctx) -> Optional[Telegrafia]:
    if ctx.s.preso:                    # preso pelas raízes: a investida não sai
        return None
    limite = 6 if ch.fase == 1 else 8
    escolhas = {}
    for d in DIRECOES:
        tiles, destino = _faixa_investida(ch, ctx, d, limite)
        if destino != ch.pos and len(tiles) >= 2 * TAM:
            escolhas[d] = (tiles, destino)
    tiles = _melhor_direcao(ctx, ch.pos, lambda d: escolhas.get(d, ([], None))[0])
    if not tiles:
        return None
    destino = next(dest for t, dest in escolhas.values() if t == tiles)
    f = ctx.ficha
    return Telegrafia("investida", tuple(tiles), dano_forte(f, ch.fase), f.efeito, f.efeito_duracao, destino)


def _forma_cuspe(ch: EstadoChefe, ctx: _Ctx) -> Optional[Telegrafia]:
    """Cuspe ácido: área 3×3 sobre o jogador (ou dois, na fase 3) onde pega mais gente."""
    def area(c: Posicao) -> set[Posicao]:
        return {(c[0] + dx, c[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    alvos = [j for j in ctx.miraveis if dist_corpo(ch.pos, j.pos) <= ALCANCE_CUSPE]
    if not alvos:
        return None
    nota = lambda j: (sum(1 for o in ctx.miraveis if o.pos in area(j.pos)), -dist_corpo(ch.pos, j.pos), -j.id)  # noqa: E731
    ordem = sorted(alvos, key=nota, reverse=True)
    escolhidos = [ordem[0]]
    if ch.fase >= 3:
        escolhidos += [j for j in ordem[1:] if j.pos not in area(ordem[0].pos)][:1]
    tiles: set[Posicao] = set()
    for j in escolhidos:
        tiles |= area(j.pos)
    f = ctx.ficha
    return Telegrafia("cuspe_acido", ctx.no_chao(tiles), dano_forte(f, ch.fase), f.efeito, f.efeito_duracao)


# ------------------------------------------------------------------------------ peças de comportamento
Resultado = tuple[EstadoChefe, list]


def _com_cd(ch: EstadoChefe, nome: str, valor: int) -> EstadoChefe:
    return replace(ch, cooldowns={**ch.cooldowns, nome: valor})


def _telegrafar(ch: EstadoChefe, tel: Telegrafia) -> Resultado:
    novo = _com_cd(replace(ch, telegrafia=tel), "forte", CD_FORTE[ch.fase])
    return novo, [Telegrafar(tel.ataque, tel.tiles, tel.dano, tel.efeito, tel.efeito_duracao, tel.destino)]


def _andar_e_bater(ch: EstadoChefe, ctx: _Ctx) -> tuple[EstadoChefe, list, list[Posicao]]:
    """Anda até `passos` na direção do mais próximo e dá o golpe básico se ficar ao alcance.
    Devolve também o rastro (tiles que o corpo deixou) para poças/gelo."""
    alvo = ctx.alvo_mais_proximo(ch.pos)
    if alvo is None:
        return ch, [], []
    f, acoes, rastro = ctx.ficha, [], []
    novo = ch
    if dist_corpo(ch.pos, alvo.pos) > f.alcance and not ctx.s.preso:
        rota = ctx.rota(ch.pos, lambda q: dist_corpo(q, alvo.pos) <= f.alcance)
        if rota:
            passos = rota[:f.passos]
            novo = replace(ch, pos=passos[-1])
            acoes.append(Mover(tuple(passos)))
            pisados = set(corpo(ch.pos)).union(*(corpo(p) for p in passos[:-1]))
            rastro = sorted(pisados - set(corpo(novo.pos)), key=lambda p: (p[1], p[0]))
    if dist_corpo(novo.pos, alvo.pos) <= f.alcance:
        acoes.append(Atacar(alvo.id, f.dano))
    return novo, acoes, rastro


def _padrao(ch: EstadoChefe, ctx: _Ctx, forma: Forma) -> tuple[EstadoChefe, list, list[Posicao]]:
    """Ataque forte telegrafado quando pronto e alguém está na área; senão anda e bate."""
    if ch.cd("forte") == 0:
        tel = forma(ch, ctx)
        if tel is not None:
            novo, acoes = _telegrafar(ch, tel)
            return novo, acoes, []
    return _andar_e_bater(ch, ctx)


def _invocar(ch: EstadoChefe, ctx: _Ctx, tipos: list[int]) -> list:
    vagas = max(0, MAX_INVOCADOS - ctx.s.invocados_vivos)
    posicoes = ctx.livres_perto(ch.pos, min(vagas, len(tipos)))
    acoes: list = []
    for tipo in sorted(set(tipos)):
        minhas = tuple(p for p, t in zip(posicoes, tipos) if t == tipo)
        if minhas:
            acoes.append(Invocar(tipo, minhas))
    return acoes


def _pular(ch: EstadoChefe, ctx: _Ctx, motivo: str, marco: str) -> Optional[Resultado]:
    if ctx.s.preso:                    # preso: pula quando as raízes soltarem
        return None
    destino = ctx.pouso_longe(ch.pos)
    if destino is None:
        return None
    return replace(ch, pos=destino, marcos=ch.marcos | {marco}), [Pular(ch.pos, destino, motivo)]


# ------------------------------------------------------------------------------ os cinco chefes
_cone_rei = _forma_cone("golpe_cone", {1: 2, 2: 3, 3: 3})
_cone_yeti = _forma_cone("pisao", {1: 3, 2: 3, 3: 4})
_cone_dragao = _forma_cone("sopro", {1: 5, 2: 5, 3: 6})


def _rei_goblin(ch: EstadoChefe, ctx: _Ctx) -> Resultado:
    """A 50% pula para o outro lado da arena; ataque forte: golpe de machado em cone.
    (Os 2 goblins a cada 3 rodadas — um xamã na fase 3 — saem de `_periodico`.)"""
    acoes: list = []
    if "pulo" not in ch.marcos and ch.vida * 2 <= ch.vida_max:
        pulo = _pular(ch, ctx, "pulo", "pulo")
        if pulo:
            return pulo[0], acoes + pulo[1]
    novo, mais, _ = _padrao(ch, ctx, _cone_rei)
    return novo, acoes + mais


def _matriarca(ch: EstadoChefe, ctx: _Ctx) -> Resultado:
    """Cospe ácido em área (deixa poças) e larga uma trilha de poças por onde se arrasta."""
    novo, acoes, rastro = _padrao(ch, ctx, _forma_cuspe)
    if rastro:
        acoes.append(Poca(ctx.no_chao(rastro), RODADAS_POCA, "VENENO", ctx.ficha.efeito_duracao))
    return novo, acoes


def _escorpiao(ch: EstadoChefe, ctx: _Ctx) -> Resultado:
    """Investida em linha longa; da fase 2 em diante se enterra (invulnerável 1 rodada) e
    emerge embaixo de quem está mais longe, com ataque em área."""
    if ch.fase >= 2 and ch.cd("enterrar") == 0 and ctx.miraveis and not ctx.s.preso:
        alvo = max(ctx.miraveis, key=lambda j: (dist_corpo(ch.pos, j.pos), -j.id))
        perto = [(alvo.pos[0] + dx, alvo.pos[1] + dy) for dx in range(-2, 2) for dy in range(-2, 2)]
        livres = [p for p in perto if ctx.cabe(p) and dist_corpo(p, alvo.pos) == 1] or [ch.pos]
        destino = ctx.rnd.choice(sorted(livres))
        area = [(destino[0] + dx, destino[1] + dy) for dx in range(-1, TAM + 1) for dy in range(-1, TAM + 1)]
        f = ctx.ficha
        tel = Telegrafia("emergir", ctx.no_chao(area), dano_forte(f, ch.fase), f.efeito, f.efeito_duracao, destino)
        novo = _com_cd(replace(ch, enterrado=True, telegrafia=tel), "enterrar", CD_ENTERRAR[ch.fase])
        novo = _com_cd(novo, "forte", max(novo.cd("forte"), 2))
        return novo, [Enterrar(ch.pos), Telegrafar(tel.ataque, tel.tiles, tel.dano, tel.efeito,
                                                   tel.efeito_duracao, tel.destino)]
    novo, acoes, _ = _padrao(ch, ctx, _forma_investida)
    return novo, acoes


def _yeti(ch: EstadoChefe, ctx: _Ctx) -> Resultado:
    """Pisão em cone que congela e cobre o chão de gelo; da fase 2 em diante deixa gelo ao andar."""
    novo, acoes, rastro = _padrao(ch, ctx, _cone_yeti)
    if rastro and ch.fase >= 2:
        acoes.append(Gelo(ctx.no_chao(rastro), RODADAS_GELO))
    return novo, acoes


def _dragao(ch: EstadoChefe, ctx: _Ctx) -> Resultado:
    """Sopro em área grande (queima); ao entrar em fase nova levanta voo e pousa longe."""
    marco = f"voo{ch.fase}"
    if ch.fase >= 2 and marco not in ch.marcos:
        voo = _pular(ch, ctx, "voo", marco)
        if voo:
            return voo
    novo, acoes, _ = _padrao(ch, ctx, _cone_dragao)
    return novo, acoes


AGIR: dict[int, Callable[[EstadoChefe, _Ctx], Resultado]] = {
    16: _rei_goblin, 17: _matriarca, 18: _escorpiao, 19: _yeti, 8: _dragao,
}


def _periodico(ch: EstadoChefe, ctx: _Ctx) -> list:
    """O que acontece em rodada fixa, mesmo se o chefe está executando ou se recuperando."""
    if ch.tipo == 16 and ctx.s.rodada > 0 and ctx.s.rodada % INTERVALO_INVOCACAO == 0:
        return _invocar(ch, ctx, [1, 9] if ch.fase >= 3 else [1, 1])
    return []


def _ao_trocar_fase(ch: EstadoChefe, ctx: _Ctx) -> list:
    if ch.tipo == 17:      # a Matriarca se divide: 2 slimes na fase 2, 3 na fase 3
        return _invocar(ch, ctx, [4] * (ch.fase))
    if ch.tipo == 19:      # nevasca: gelo espalhado perto dos jogadores
        perto = sorted({t for t in ctx.s.transitaveis if t not in ctx.bloqueados
                        and any(abs(t[0] - j.pos[0]) + abs(t[1] - j.pos[1]) <= 3 for j in ctx.vivos)})
        if perto:
            return [Gelo(ctx.no_chao(ctx.rnd.sample(perto, min(GELO_NEVASCA, len(perto)))), RODADAS_GELO)]
    return []


def _depois_do_forte(ch: EstadoChefe, tel: Telegrafia, ctx: _Ctx) -> list:
    if ch.tipo == 17:
        return [Poca(tel.tiles, RODADAS_POCA - 1, "VENENO", ctx.ficha.efeito_duracao)]
    if ch.tipo == 19:
        return [Gelo(tel.tiles, RODADAS_GELO)]
    return []


def _executar(ch: EstadoChefe, ctx: _Ctx) -> Resultado:
    """Resolve o ataque telegrafado na vez anterior: acerta só quem ficou nos tiles marcados."""
    tel = ch.telegrafia
    acertos = ctx.acertos(tel.tiles, tel.dano)
    if tel.ataque == "emergir":
        destino = ctx.pouso_perto(tel.destino, ch.pos)
        acao = Emergir(destino, tel.tiles, tel.dano, tel.efeito, tel.efeito_duracao, acertos)
        novo = replace(ch, pos=destino, enterrado=False)
    else:
        destino = ch.pos
        if tel.destino is not None and not ctx.s.preso:   # investida: para antes de quem estiver no ponto final
            destino = _recuar_ate_caber(ctx, ch.pos, tel.destino)
        acao = Executar(tel.ataque, tel.tiles, tel.dano, tel.efeito, tel.efeito_duracao, acertos,
                        destino if tel.destino is not None else None)
        novo = replace(ch, pos=destino)
    novo = replace(novo, telegrafia=None, vulneravel=JANELA_VULNERAVEL)
    return novo, [acao, *_depois_do_forte(novo, tel, ctx), Vulneravel(JANELA_VULNERAVEL)]


def _recuar_ate_caber(ctx: _Ctx, origem: Posicao, destino: Posicao) -> Posicao:
    dx = (origem[0] > destino[0]) - (origem[0] < destino[0])
    dy = (origem[1] > destino[1]) - (origem[1] < destino[1])
    atual = destino
    while atual != origem and not ctx.cabe(atual):
        atual = (atual[0] + dx, atual[1] + dy)
    return atual


# ------------------------------------------------------------------------------ API
def planejar(s: Situacao) -> PlanoChefe:
    """A vez do chefe: troca de fase → ataque pendente → janela vulnerável → comportamento."""
    if s.chefe.tipo not in FICHAS:
        raise ValueError(f"tipo {s.chefe.tipo} não é chefe")
    ctx = _Ctx(s)
    ch = s.chefe
    if ch.vida <= 0:
        return PlanoChefe((), ch)
    ch = replace(ch, cooldowns={k: max(0, v - 1) for k, v in ch.cooldowns.items()})
    acoes: list = []

    fase = fase_por_vida(ch.vida, ch.vida_max)
    if fase > ch.fase:
        ch = replace(ch, fase=fase)
        acoes += [TrocarFase(fase), *_ao_trocar_fase(ch, ctx)]
        ctx = ctx.com_invocados(acoes)
    periodicas = _periodico(ch, ctx)
    ctx = ctx.com_invocados(periodicas)
    acoes += periodicas

    if ch.telegrafia is not None:
        ch, mais = _executar(ch, ctx)
        return PlanoChefe(tuple(acoes + mais), ch)
    if ch.vulneravel > 0:          # recuperando do ataque forte: não age
        return PlanoChefe(tuple(acoes), replace(ch, vulneravel=ch.vulneravel - 1))
    if not ctx.miraveis:           # ninguém à vista (todos com o Manto): fica onde está
        return PlanoChefe(tuple(acoes), ch)
    ch, mais = AGIR[ch.tipo](ch, ctx)
    return PlanoChefe(tuple(acoes + mais), ch)


def estado_inicial(id: int, tipo: int, pos: Posicao, jogadores: int) -> EstadoChefe:
    """Chefe recém-criado na arena, com a vida escalada pelo tamanho do grupo."""
    vida = vida_chefe(tipo, jogadores)
    return EstadoChefe(id, tipo, pos, vida, vida)
