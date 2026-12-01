"""Perfil do jogador: estatísticas e histórico, lidos das visões de 17_perfil.sql.

Abates são EXATOS, pelo mesmo critério do resumo do fim (inimigo.morto_por/último que bateu e o
livro-caixa progresso_evento ABATE, que guarda os andares apagados da masmorra); as visões do 17 só
estimam pelo tile, e a estimativa fica apenas para partidas sem nenhum desses registros.

O nível/XP vem da progressão de verdade (15_progressao.sql, motor/progressao.py): `provisorio` é
false. nivel_por_xp/xp_estimado ficam como a estimativa antiga (mesma curva), só para referência.
"""
from __future__ import annotations

from . import progressao
from .banco import consultar

HISTORICO = 10
# XP provisório: vitória pesa mais que participar, abate e dano contam um pouco
XP_POR_PARTIDA, XP_POR_VITORIA, XP_POR_ABATE, DANO_POR_XP = 20, 60, 15, 10
XP_BASE_NIVEL = 100        # nível n exige 100·n XP a mais que o anterior (curva triangular)
CLASSE_POR_CATEGORIA = {"ATAQUE": 1, "DEFESA": 2, "SUPORTE": 3}   # palpite p/ quem só tem histórico sem classe


def nivel_por_xp(xp: int) -> dict:
    """Nível 1 começa em 0 XP; subir do nível n para n+1 custa 100·n."""
    nivel, piso = 1, 0
    while xp >= piso + XP_BASE_NIVEL * nivel:
        piso += XP_BASE_NIVEL * nivel
        nivel += 1
    return {"nivel": nivel, "xp": xp, "xp_nivel": xp - piso, "xp_proximo": XP_BASE_NIVEL * nivel, "provisorio": True}


def xp_estimado(est: dict) -> int:
    return (est["partidas"] * XP_POR_PARTIDA + est["vitorias"] * XP_POR_VITORIA
            + est["abates"] * XP_POR_ABATE + est["dano"] // DANO_POR_XP)


def _progresso(jogador_id: int) -> dict:
    """Nível e XP reais (a carteira de ouro não aparece no perfil público)."""
    linhas = consultar("SELECT xp FROM progresso WHERE jogador_id = %s", (jogador_id,))
    return {**progressao.barra(linhas[0]["xp"] if linhas else 0), "provisorio": False}


def _jogador(apelido: str | None, jogador_id: int | None) -> dict | None:
    if apelido is not None:
        # sem diferenciar maiúsculas; se houver "Ana" e "ana", o apelido exato ganha
        linhas = consultar("""SELECT * FROM vw_perfil_jogador WHERE lower(apelido) = lower(%s)
                              ORDER BY (apelido = %s) DESC LIMIT 1""", (apelido, apelido))
    else:
        linhas = consultar("SELECT * FROM vw_perfil_jogador WHERE jogador_id = %s", (jogador_id,))
    return linhas[0] if linhas else None


def _carta_favorita(jogador_id: int) -> dict | None:
    linhas = consultar("""SELECT carta_id, carta AS nome, categoria, usos, efeito_total
                          FROM vw_perfil_carta WHERE jogador_id = %s
                          ORDER BY usos DESC, efeito_total DESC, carta_id LIMIT 1""", (jogador_id,))
    return linhas[0] if linhas else None


def _classe_favorita(jogador_id: int, carta: dict | None) -> dict | None:
    linhas = consultar("""SELECT classe_id AS id, classe AS nome, partidas, vitorias
                          FROM vw_perfil_classe WHERE jogador_id = %s
                          ORDER BY partidas DESC, vitorias DESC, classe_id LIMIT 1""", (jogador_id,))
    if linhas:
        return {**linhas[0], "estimada": False}
    if not carta:
        return None
    # só histórico sem classe: a classe cujo bônus combina com a categoria que ele mais usa
    linhas = consultar("SELECT id, nome FROM classe WHERE id = %s", (CLASSE_POR_CATEGORIA[carta["categoria"]],))
    return {**linhas[0], "partidas": 0, "vitorias": 0, "estimada": True} if linhas else None


def _abates(jogador_id: int) -> dict[int, int]:
    """{partida_id: abates} do jogador, pelo mesmo critério do resumo do fim (turno._abates): o
    crédito do inimigo (morto_por ou, sem ele, o último que bateu) unido ao livro-caixa (progresso_evento
    ABATE), que guarda os inimigos dos andares da masmorra apagados ao descer. Partida antiga, sem
    nenhum dos dois registros, cai na estimativa das visões: último ataque com efeito no tile do corpo."""
    linhas = consultar("""
        WITH minhas AS (SELECT partida_id FROM participacao WHERE jogador_id = %(j)s),
        creditos AS (
            SELECT i.partida_id, i.id AS inimigo_id, coalesce(i.morto_por, i.ultimo_atacante) AS jogador_id
            FROM inimigo i JOIN minhas m USING (partida_id)
            WHERE i.vida_atual = 0
              -- o golpe gravado vale sempre; o último que bateu, só se a morte rendeu (o cogumelo
              -- que explodiu sozinho não é abate de ninguém)
              AND (i.morto_por IS NOT NULL OR (i.ultimo_atacante IS NOT NULL AND i.ouro IS NOT NULL))
            UNION
            SELECT e.partida_id, e.inimigo_id, e.jogador_id
            FROM progresso_evento e JOIN minhas m USING (partida_id)
            WHERE e.motivo = 'ABATE' AND e.inimigo_id IS NOT NULL),
        exatas AS (SELECT DISTINCT partida_id FROM creditos),
        estimadas AS (
            SELECT i.partida_id, i.id AS inimigo_id
            FROM inimigo i JOIN minhas m USING (partida_id)
            WHERE i.vida_atual = 0 AND i.partida_id NOT IN (SELECT partida_id FROM exatas)
              AND (SELECT jg.jogador_id FROM jogada jg JOIN carta ca ON ca.id = jg.carta_id
                   WHERE jg.partida_id = i.partida_id AND jg.alvo_x = i.x AND jg.alvo_y = i.y
                     AND ca.categoria = 'ATAQUE' AND jg.efeito > 0
                   ORDER BY jg.realizada_em DESC, jg.id DESC LIMIT 1) = %(j)s)
        SELECT partida_id, count(DISTINCT inimigo_id) AS abates FROM (
            SELECT partida_id, inimigo_id FROM creditos WHERE jogador_id = %(j)s
            UNION ALL
            SELECT partida_id, inimigo_id FROM estimadas) a
        GROUP BY partida_id""", {"j": jogador_id})
    return {r["partida_id"]: r["abates"] for r in linhas}


def _historico(jogador_id: int, abates: dict[int, int]) -> list[dict]:
    """Últimas partidas; `resultado` é o dele (EXTRAIU, MORREU, DESISTIU, ABANDONOU ou EM_JOGO)."""
    linhas = consultar("""SELECT v.partida_id, v.regiao_id, v.regiao, v.situacao, v.inicio, v.termino, v.rodadas,
                                 v.classe_id, v.classe, v.vida_final, v.jogadas, v.dano, v.cura, v.bloqueio,
                                 v.abates, pa.resultado
                          FROM vw_perfil_partida v
                          JOIN participacao pa ON pa.partida_id = v.partida_id AND pa.jogador_id = v.jogador_id
                          WHERE v.jogador_id = %s
                          ORDER BY v.inicio DESC, v.partida_id DESC LIMIT %s""", (jogador_id, HISTORICO))
    return [{**l, "inicio": _iso(l["inicio"]), "termino": _iso(l["termino"]),
             "abates": abates.get(l["partida_id"], 0)} for l in linhas]


def _sessao(jogador_id: int) -> dict:
    """Abandonos (19_sessao.sql) e a taxa sobre as partidas que já acabaram para ele, em %."""
    linhas = consultar("SELECT abandonos, desistencias, concluidas FROM vw_perfil_sessao WHERE jogador_id = %s",
                       (jogador_id,))
    s = linhas[0] if linhas else {"abandonos": 0, "desistencias": 0, "concluidas": 0}
    taxa = round(100.0 * s["abandonos"] / s["concluidas"], 1) if s["concluidas"] else 0.0
    return {"abandonos": int(s["abandonos"]), "desistencias": int(s["desistencias"]), "taxa_abandono": taxa}


def _iso(data) -> str | None:
    return data.isoformat() if data is not None else None


def perfil(apelido: str | None = None, jogador_id: int | None = None) -> dict | None:
    """Perfil completo por apelido (sem diferenciar maiúsculas) ou id; None se não existe."""
    j = _jogador(apelido, jogador_id)
    if j is None:
        return None
    est = {k: (float(j[k]) if k == "taxa_vitoria" else int(j[k])) for k in (
        "partidas", "vitorias", "derrotas", "abandonadas", "em_andamento", "taxa_vitoria",
        "dano", "cura", "bloqueio", "abates", "jogadas", "maior_rodada")}
    abates = _abates(j["jogador_id"])
    est["abates"] = sum(abates.values())
    est.update(_sessao(j["jogador_id"]))
    carta = _carta_favorita(j["jogador_id"])
    return {
        "jogador": {"id": j["jogador_id"], "apelido": j["apelido"], "desde": _iso(j["desde"])},
        "classe_favorita": _classe_favorita(j["jogador_id"], carta),
        "progresso": _progresso(j["jogador_id"]),
        "estatisticas": est,
        "carta_favorita": carta,
        "historico": _historico(j["jogador_id"], abates),
    }
