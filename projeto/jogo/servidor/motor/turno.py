"""Relógio do turno: prazo da vez do grupo, auto-pronto, ausentes, abandono e resumo do fim.

O prazo fica no banco (partida.prazo_fase): se o servidor reiniciar, a sala rearma o timer a
partir dele quando alguém conecta. Tudo aqui é síncrono (roda em thread pela sala) e testável
sem esperar o relógio: expirar() faz exatamente o que o timer faz quando vence.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from . import progressao, pvpve
from .banco import RegraErro, consultar, transacao

SEGUNDOS_PADRAO = 45
SEGUNDOS_MIN, SEGUNDOS_MAX = 15, 300
# "Sem limite" (0) é folgado, não infinito: sem teto, um jogador conectado e parado travava a
# partida para sempre (nunca virava ausente). Com o teto ele vira ausente como em qualquer timer.
TETO_SEM_LIMITE_S = 600
RODADAS_PARA_AUSENTE = 2          # rodadas seguidas vencidas sem agir até virar ausente
MINUTOS_ABANDONO = 15             # partida sem nenhuma conexão por esse tempo vira ABANDONADA
PONTOS_POR_ABATE = 5              # peso do abate na escolha do MVP
PONTOS_POR_ABATE_JOGADOR = 15     # derrubar um jogador de outro grupo (PvPvE) vale mais que um bicho
# O cliente anima a fase dos inimigos antes de devolver a vez: o prazo ganha esse tempo de folga
# para ninguém perder segundos assistindo (valores próximos dos da cena.ts).
FOLGA_POR_ACAO_S, FOLGA_POR_PASSO_S, FOLGA_POR_ATAQUE_S, FOLGA_MAX_S = 0.15, 0.11, 0.5, 10.0


# ------------------------------------------------------------------ configuração
def validar_segundos(segundos: int) -> int:
    if segundos != 0 and not SEGUNDOS_MIN <= segundos <= SEGUNDOS_MAX:
        raise RegraErro(f"Tempo de turno: 0 (sem limite) ou de {SEGUNDOS_MIN} a {SEGUNDOS_MAX} segundos.")
    return segundos


def definir_segundos(partida_id: int, segundos: int) -> None:
    with transacao() as cur:
        cur.execute("UPDATE partida SET segundos_turno = %s WHERE id = %s", (validar_segundos(segundos), partida_id))


# ------------------------------------------------------------------ relógio
def _iso(momento: datetime | None) -> str | None:
    """ISO em UTC com milissegundos e 'Z' (o Date.parse de qualquer navegador entende)."""
    if momento is None:
        return None
    return momento.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _relogio(cur, partida_id: int) -> dict:
    cur.execute("""SELECT situacao, segundos_turno,
                          CASE WHEN situacao = 'EM_ANDAMENTO' AND fase = 'JOGADORES' THEN prazo_fase END AS prazo,
                          now() AS agora
                   FROM partida WHERE id = %s""", (partida_id,))
    p = cur.fetchone()
    if not p:
        raise RegraErro("Partida não encontrada.")
    restante = (p["prazo"] - p["agora"]).total_seconds() if p["prazo"] else None
    return {"situacao": p["situacao"], "segundos": segundos_efetivos(p["segundos_turno"]),
            "prazo_fase": _iso(p["prazo"]), "agora": _iso(p["agora"]), "restante": restante}


def segundos_efetivos(segundos_turno: int) -> int:
    """Duração da vez do grupo: a escolhida, ou o teto quando a partida é "sem limite" (0)."""
    return segundos_turno if segundos_turno > 0 else TETO_SEM_LIMITE_S


def relogio(partida_id: int) -> dict:
    """{situacao, segundos, prazo_fase, agora, restante}; prazo_fase/restante são None fora da vez do grupo."""
    with transacao() as cur:
        return _relogio(cur, partida_id)


def mensagem_timer(rel: dict) -> dict:
    """O que vai para o cliente: `agora` deixa ele corrigir a diferença de relógio com o servidor."""
    return {"tipo": "timer", "prazo_fase": rel["prazo_fase"], "segundos": rel["segundos"], "agora": rel["agora"]}


def folga_animacao(acoes: list[dict]) -> float:
    """Quanto tempo o cliente leva para animar as ações dos inimigos (aproximado, com teto)."""
    total = sum(FOLGA_POR_ACAO_S + FOLGA_POR_PASSO_S * len(a.get("caminho") or [])
                + (FOLGA_POR_ATAQUE_S if a.get("ataca") is not None else 0.0) for a in acoes)
    return round(min(FOLGA_MAX_S, total), 2)


_ESPERANDO_GRUPOS = f"""(p.modo = '{pvpve.PVPVE}' AND p.rodada = 1
                         AND p.inicio + make_interval(secs => {pvpve.ESPERA_ENTRADA_S}) > now()
                         AND (SELECT count(DISTINCT o.grupo) FROM participacao o WHERE o.partida_id = p.id) < 2)"""


def _novo_prazo(cur, partida_id: int, so_se_vazio: bool, folga_s: float = 0.0) -> None:
    """Prazo da vez do grupo. Na 1ª rodada do Mapa do Chefe com um grupo só, nunca antes do fim da
    sala de espera (pvpve.ESPERA_ENTRADA_S desde a criação): os outros grupos têm tempo de entrar."""
    cur.execute(f"""UPDATE partida p
                    SET prazo_fase = GREATEST(
                            now() + (CASE WHEN segundos_turno > 0 THEN segundos_turno ELSE %s END + %s)
                                    * interval '1 second',
                            CASE WHEN {_ESPERANDO_GRUPOS}
                                 THEN p.inicio + make_interval(secs => {pvpve.ESPERA_ENTRADA_S}) END)
                    WHERE id = %s AND situacao = 'EM_ANDAMENTO' AND fase = 'JOGADORES'
                      {"AND prazo_fase IS NULL" if so_se_vazio else ""}""",
                (TETO_SEM_LIMITE_S, folga_s, partida_id))


def garantir_prazo(partida_id: int) -> dict:
    """Partida nova (ou de antes do timer): o relógio começa quando alguém entra na sala."""
    with transacao() as cur:
        _novo_prazo(cur, partida_id, so_se_vazio=True)
        return _relogio(cur, partida_id)


def iniciar_fase(partida_id: int, conectados: Iterable[int], folga_s: float = 0.0) -> dict:
    """Começo da vez do grupo: prazo novo e ausentes já prontos (não bloqueiam quem está jogando).
    Só adianta os ausentes se há alguém vivo, conectado e presente; senão a rodada avançaria sozinha
    em sequência (todos AFK) — nesse caso quem decide é o timer."""
    with transacao() as cur:
        _novo_prazo(cur, partida_id, so_se_vazio=False, folga_s=folga_s)
        cur.execute("""UPDATE participacao SET pronto = true
                       WHERE partida_id = %(p)s AND ausente AND vida > 0
                         AND EXISTS (SELECT 1 FROM participacao o
                                     WHERE o.partida_id = %(p)s AND o.vida > 0 AND NOT o.ausente
                                       AND o.jogador_id = ANY(%(con)s))""",
                    {"p": partida_id, "con": list(conectados)})
        return _relogio(cur, partida_id)


# ------------------------------------------------------------------ prontos, ausentes e atividade
def todos_prontos(cur, partida_id: int, conectados: Iterable[int] | None) -> bool:
    """Todos os vivos prontos. Com `conectados`, só eles contam (quem caiu da conexão não trava o
    grupo), mas é preciso haver ao menos um conectado AINDA NO MAPA e de pé — ou, se no mapa só
    sobraram caídos, um deles conectado. Quem só assiste (desistiu, extraiu) não sustenta a rodada:
    sem isso, o F5 do último que joga virava a rodada na hora (e a partida podia acabar com ele fora)."""
    todos = conectados is None
    cur.execute(f"""SELECT count(*) FILTER (WHERE vida > 0 AND resultado = 'EM_JOGO'
                                            AND (%(todos)s OR jogador_id = ANY(%(con)s))) AS vivos,
                          count(*) FILTER (WHERE resultado = 'EM_JOGO'
                                            AND (%(todos)s OR jogador_id = ANY(%(con)s))) AS no_mapa,
                          count(*) FILTER (WHERE vida > 0 AND resultado = 'EM_JOGO') AS de_pe,
                          bool_and(pronto OR vida = 0 OR NOT (%(todos)s OR jogador_id = ANY(%(con)s))) AS prontos,
                          (SELECT {_ESPERANDO_GRUPOS} FROM partida p WHERE p.id = %(p)s) AS esperando
                   FROM participacao WHERE partida_id = %(p)s""",
                {"p": partida_id, "todos": todos, "con": list(conectados or [])})
    linha = cur.fetchone()
    if linha["esperando"]:          # sala de espera do PvPvE: só o timer vira a 1ª rodada
        return False
    alguem = linha["vivos"] > 0 or (linha["de_pe"] == 0 and linha["no_mapa"] > 0)
    return bool(linha["prontos"]) and (todos or alguem)


def so_faltam_desconectados(partida_id: int, conectados: Iterable[int]) -> bool:
    """Depois que alguém sai: a vez do grupo está aberta e todos os conectados já terminaram?"""
    with transacao() as cur:
        cur.execute("""SELECT 1 FROM partida WHERE id = %s AND situacao = 'EM_ANDAMENTO'
                         AND fase = 'JOGADORES'""", (partida_id,))
        return cur.fetchone() is not None and todos_prontos(cur, partida_id, conectados)


def ninguem_para_jogar(partida_id: int, conectados: Iterable[int]) -> bool:
    """A rodada acabou de abrir e todos os conectados já estão prontos (congelados; ausentes postos
    prontos pelo iniciar_fase): a sala vira de novo sem esperar o timer. Precisa de alguém conectado
    e ainda na luta — quem só assiste (extraiu/morreu) não faz a rodada girar sozinha."""
    con = list(conectados)
    with transacao() as cur:
        cur.execute("""SELECT 1 FROM partida p WHERE p.id = %(p)s AND p.situacao = 'EM_ANDAMENTO'
                         AND p.fase = 'JOGADORES'
                         AND EXISTS (SELECT 1 FROM participacao pa WHERE pa.partida_id = p.id
                                       AND pa.jogador_id = ANY(%(con)s) AND pa.vida > 0
                                       AND pa.resultado = 'EM_JOGO' AND NOT pa.ausente)""",
                    {"p": partida_id, "con": con})
        return cur.fetchone() is not None and todos_prontos(cur, partida_id, con)


def _fechar(cur, partida_id: int) -> dict:
    """Quem ainda não terminou a vez fica pronto; quem não fez nada na rodada soma uma rodada inativa
    e, com RODADAS_PARA_AUSENTE seguidas, vira ausente. A partida já deve estar travada (FOR UPDATE)."""
    cur.execute("""UPDATE participacao pa
                   SET pronto = true,
                       rodadas_inativas = CASE WHEN pa.rodada_ativa < p.rodada
                                               THEN pa.rodadas_inativas + 1 ELSE 0 END,
                       ausente = pa.ausente OR (pa.rodada_ativa < p.rodada
                                                AND pa.rodadas_inativas + 1 >= %s)
                   FROM partida p
                   WHERE p.id = pa.partida_id AND pa.partida_id = %s AND pa.vida > 0 AND NOT pa.pronto
                   RETURNING pa.jogador_id, pa.ausente""", (RODADAS_PARA_AUSENTE, partida_id))
    linhas = cur.fetchall()
    cur.execute("UPDATE partida SET prazo_fase = NULL WHERE id = %s", (partida_id,))
    return {"auto_pronto": [r["jogador_id"] for r in linhas],
            "ausentes": [r["jogador_id"] for r in linhas if r["ausente"]]}


def fechar_rodada(partida_id: int) -> dict:
    """Todos os conectados terminaram: os desconectados ficam prontos (e contam a rodada inativa)."""
    with transacao() as cur:
        cur.execute("SELECT id FROM partida WHERE id = %s FOR UPDATE", (partida_id,))
        return _fechar(cur, partida_id)


def expirar(partida_id: int) -> dict | None:
    """O que o timer faz ao vencer. None se o prazo ainda não venceu (ou a vez não é do grupo):
    seguro de chamar a mais, por exemplo quando a rodada já avançou por outro caminho."""
    with transacao() as cur:
        cur.execute("""SELECT id FROM partida
                       WHERE id = %s AND situacao = 'EM_ANDAMENTO' AND fase = 'JOGADORES'
                         AND prazo_fase IS NOT NULL AND prazo_fase <= now()
                       FOR UPDATE""", (partida_id,))
        if not cur.fetchone():
            return None
        return _fechar(cur, partida_id)


def registrar_atividade(partida_id: int, jogador_id: int) -> None:
    """O jogador mandou uma ação: deixa de ser ausente e a rodada atual conta como ativa."""
    with transacao() as cur:
        _voltou(cur, partida_id, jogador_id)
        cur.execute("""UPDATE participacao pa SET rodada_ativa = p.rodada FROM partida p
                       WHERE p.id = pa.partida_id AND pa.partida_id = %s AND pa.jogador_id = %s""",
                    (partida_id, jogador_id))


def reconectar(partida_id: int, jogador_id: int) -> None:
    with transacao() as cur:
        _voltou(cur, partida_id, jogador_id)


def _voltou(cur, partida_id: int, jogador_id: int) -> None:
    """Ausente que volta: zera a contagem e, se foi posto pronto automaticamente nesta rodada,
    pode jogar de novo (ausente + pronto só acontece pelo auto-pronto)."""
    cur.execute("""UPDATE participacao pa
                   SET pronto = CASE WHEN pa.ausente AND pa.vida > 0 AND p.fase = 'JOGADORES'
                                     THEN false ELSE pa.pronto END,
                       ausente = false, rodadas_inativas = 0
                   FROM partida p
                   WHERE p.id = pa.partida_id AND pa.partida_id = %s AND pa.jogador_id = %s
                     AND p.situacao = 'EM_ANDAMENTO'""", (partida_id, jogador_id))
    tocar(cur, partida_id)


def tocar(cur, partida_id: int) -> None:
    cur.execute("UPDATE partida SET ultima_atividade = now() WHERE id = %s AND situacao = 'EM_ANDAMENTO'",
                (partida_id,))


def marcar_atividade(partida_id: int) -> None:
    """Conexão saiu: o relógio do abandono conta a partir daqui."""
    with transacao() as cur:
        tocar(cur, partida_id)


def complementar(estado: dict, conectados: Iterable[int]) -> dict:
    """Acrescenta ao estado o que é do turno: prazo, duração e, por jogador, ausente/conectado,
    desde quando está desconectado (19_sessao.sql: o ícone e o "caiu há…") e o resultado (também
    no clássico, onde quem desistiu sai do mapa)."""
    linhas = consultar("""SELECT pa.jogador_id, pa.ausente, pa.desconectado_desde, pa.resultado, p.segundos_turno,
                                 CASE WHEN p.situacao = 'EM_ANDAMENTO' AND p.fase = 'JOGADORES'
                                      THEN p.prazo_fase END AS prazo
                          FROM participacao pa JOIN partida p ON p.id = pa.partida_id
                          WHERE pa.partida_id = %s""", (estado["id"],))
    por_id = {r["jogador_id"]: r for r in linhas}
    online = set(conectados)
    jogadores = [_com_turno(j, por_id.get(j["id"]) or {}, j["id"] in online) for j in estado["jogadores"]]
    extra = ({"prazo_fase": _iso(linhas[0]["prazo"]),
              "segundos_turno": segundos_efetivos(linhas[0]["segundos_turno"])} if linhas else {})
    return {**estado, **extra, "jogadores": jogadores}


def _com_turno(j: dict, linha: dict, conectado: bool) -> dict:
    return {**j, "ausente": linha.get("ausente", False), "conectado": conectado,
            "desconectado_desde": _iso(linha.get("desconectado_desde")),
            "resultado": j.get("resultado") or linha.get("resultado", "EM_JOGO")}


# ------------------------------------------------------------------ abandono
def abandonar_inativas(conectadas: Iterable[int], minutos: int = MINUTOS_ABANDONO) -> list[int]:
    """Partidas do jogo em andamento, sem conexão e sem atividade há `minutos`, viram ABANDONADA.
    As da carga histórica (participação sem classe) ficam como estão."""
    linhas = consultar("""
        UPDATE partida p SET situacao = 'ABANDONADA', termino = greatest(now(), p.inicio), prazo_fase = NULL
        WHERE p.situacao = 'EM_ANDAMENTO'
          AND p.ultima_atividade < now() - make_interval(mins => %s)
          AND NOT (p.id = ANY(%s))
          AND EXISTS (SELECT 1 FROM participacao pa WHERE pa.partida_id = p.id AND pa.classe_id IS NOT NULL)
        RETURNING p.id""", (minutos, list(conectadas)))
    return [r["id"] for r in linhas]


# ------------------------------------------------------------------ resumo do fim
def _abates(cur, partida_id: int) -> dict[int, int]:
    """Abate de quem levou o crédito: inimigo.morto_por (golpe final, área, veneno de quem aplicou,
    explosão do cogumelo que alguém provocou) ou, sem ele, o último que bateu — o mesmo critério do
    XP/ouro (15_progressao.sql). Os andares de cima da masmorra são apagados ao descer: o livro-caixa
    (progresso_evento ABATE) guarda esses. Morte sem ninguém (cena montada à mão) não conta."""
    cur.execute("""SELECT jogador_id, count(DISTINCT inimigo_id) AS abates FROM (
                       SELECT id AS inimigo_id, coalesce(morto_por, ultimo_atacante) AS jogador_id FROM inimigo
                       WHERE partida_id = %(p)s AND vida_atual = 0
                         AND ouro IS NOT NULL      -- o cogumelo que explodiu sozinho não é abate de ninguém
                       UNION
                       SELECT inimigo_id, jogador_id FROM progresso_evento
                       WHERE partida_id = %(p)s AND motivo = 'ABATE' AND inimigo_id IS NOT NULL) a
                   WHERE jogador_id IS NOT NULL GROUP BY jogador_id""", {"p": partida_id})
    return {r["jogador_id"]: r["abates"] for r in cur.fetchall()}


def _resultado(situacao: str, vida: int, saida: str = "EM_JOGO") -> str:
    """Na masmorra vale o que a participação registrou (extraiu/morreu), mesmo se a partida foi
    abandonada depois; no clássico (ou quem ainda estava lá dentro), deduz da vida e do fim."""
    if saida != "EM_JOGO":
        return saida
    if vida == 0:
        return "MORREU"
    return "EXTRAIU" if situacao == "VITORIA" else "EM_JOGO"


def pontos(j: dict) -> int:
    """Critério do MVP: dano + cura + metade do escudo dado + PONTOS_POR_ABATE por abate de inimigo
    + PONTOS_POR_ABATE_JOGADOR por jogador derrubado (PvPvE)."""
    return (j["dano"] + j["cura"] + j["bloqueio"] // 2 + PONTOS_POR_ABATE * j["abates"]
            + PONTOS_POR_ABATE_JOGADOR * j.get("abates_jogadores", 0))


def _abates_jogadores(cur, partida_id: int) -> dict[int, int]:
    cur.execute("SELECT autor_id, count(*) AS n FROM abate_jogador WHERE partida_id = %s GROUP BY autor_id",
                (partida_id,))
    return {r["autor_id"]: r["n"] for r in cur.fetchall()}


def resumo(partida_id: int) -> dict:
    """ResumoPartida (cliente/src/tipos.ts). xp/ouro vêm do livro-caixa da progressão (15_progressao.sql:
    abates, chefe e o crédito de fim, todos lançados por gatilho); itens = pilhas que cada um
    garantiu/perdeu (contadas pelo gatilho de fim do 12_itens.sql)."""
    with transacao() as cur:
        cur.execute("SELECT situacao, rodada, modo, andar, andares FROM partida WHERE id = %s", (partida_id,))
        p = cur.fetchone()
        if not p:
            raise RegraErro("Partida não encontrada.")
        cur.execute("""
            SELECT pa.jogador_id AS id, j.apelido, pa.vida, pa.resultado, pa.itens_garantidos, pa.itens_perdidos,
                   COALESCE(sum(jg.efeito) FILTER (WHERE c.categoria = 'ATAQUE'), 0)::int  AS dano,
                   COALESCE(sum(jg.efeito) FILTER (WHERE c.categoria = 'SUPORTE'), 0)::int AS cura,
                   COALESCE(sum(jg.efeito) FILTER (WHERE c.categoria = 'DEFESA'), 0)::int  AS bloqueio
            FROM participacao pa
            JOIN jogador j ON j.usuario_id = pa.jogador_id
            LEFT JOIN jogada jg ON jg.partida_id = pa.partida_id AND jg.jogador_id = pa.jogador_id
            LEFT JOIN carta c ON c.id = jg.carta_id
            WHERE pa.partida_id = %s
            GROUP BY pa.jogador_id, j.apelido, pa.vida, pa.resultado, pa.itens_garantidos, pa.itens_perdidos,
                     pa.entrou_em
            ORDER BY pa.entrou_em""", (partida_id,))
        linhas = cur.fetchall()
        abates = _abates(cur, partida_id)
        abates_jogadores = _abates_jogadores(cur, partida_id)
        creditos = progressao.creditos_da_partida(cur, partida_id)
    sem_credito = {"xp": 0, "ouro": 0}
    jogadores = [{"id": r["id"], "apelido": r["apelido"], "dano": r["dano"], "cura": r["cura"],
                  "bloqueio": r["bloqueio"], "abates": abates.get(r["id"], 0),
                  "abates_jogadores": abates_jogadores.get(r["id"], 0),
                  "resultado": _resultado(p["situacao"], r["vida"], r["resultado"]),
                  **creditos.get(r["id"], sem_credito), "itens_garantidos": r["itens_garantidos"],
                  "itens_perdidos": r["itens_perdidos"]} for r in linhas]
    melhor = max(jogadores, key=pontos, default=None)
    mvp = melhor["id"] if melhor and pontos(melhor) > 0 else None
    # modo/andar: na masmorra a tela de fim fala de extração (VITORIA = alguém saiu pelo portal)
    return {"situacao": p["situacao"], "rodadas": p["rodada"], "mvp": mvp, "jogadores": jogadores,
            "modo": p["modo"], "andar": p["andar"], "andares": p["andares"]}
