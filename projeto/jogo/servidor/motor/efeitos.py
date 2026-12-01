"""Efeitos de estado: VENENO, QUEIMADURA, LENTO, CONGELADO, ATORDOADO, SANGRAMENTO e MOLHADO, e os da v3
(onda 2, pacote Ib): PRESO, INVISIVEL, ACELERADO, FORTE, REFLETIR e ARMA_FOGO.

Regras (as funções puras decidem; as de banco só gravam):

| Efeito      | Em jogador                         | Em inimigo                      |
|-------------|------------------------------------|---------------------------------|
| VENENO      | perde 2 de vida por rodada         | igual                           |
| QUEIMADURA  | perde 3 de vida por rodada         | igual                           |
| LENTO       | −2 passos na rodada                | −2 passos na fase dele          |
| CONGELADO   | perde a vez (0 ações e 0 passos)   | não age (cancela a telegrafia)  |
| ATORDOADO   | perde 1 ação                       | não age (cancela a telegrafia)  |
| SANGRAMENTO | perde 1 por tile andado (gatilho)  | perde 1 por tile andado         |
| MOLHADO     | o Raio dobra (v3)                  | igual                           |
| PRESO       | 0 passos na rodada (mas age)       | não anda (mas ataca quem encosta)|
| INVISIVEL   | inimigos não o miram               | —                               |
| ACELERADO   | +1 ação e +2 passos na rodada nova | —                               |
| FORTE       | +3 de dano nos golpes (banco)      | —                               |
| REFLETIR    | carga: devolve o próximo projétil  | —                               |
| ARMA_FOGO   | carga: o próximo ataque queima     | —                               |

- MOLHADO também vale sem efeito: quem está colado na Água ou em cima de poça/gelo está molhado
  (`molhado`, usado pelo Raio em motor/magias_ataque.py).

- Dano por rodada e sangramento passam pelo escudo; sangramento não derruba (para em 1 de vida).
- Duração = quantas vezes a vítima é afetada. Na fase dos inimigos, os efeitos que já existiam
  no começo da fase fazem efeito e perdem 1 rodada; os aplicados durante a fase só contam
  a partir da próxima. Reaplicar o mesmo efeito renova (fica a maior duração/intensidade).
- REFLETIR e ARMA_FOGO são CARGAS: não passam com a rodada, gastam-se ao usar (24_magias_suporte.sql).
- O Antídoto (carta 41) limpa os efeitos ruins do aliado (gatilho de jogada; 24_magias_suporte.sql).
- Abate por veneno/queimadura vai para quem aplicou o efeito (efeito_ativo.aplicado_por → inimigo.morto_por).
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable, Optional

EFEITOS = ("VENENO", "QUEIMADURA", "LENTO", "CONGELADO", "ATORDOADO", "SANGRAMENTO", "MOLHADO")
# v3 (pacote Ib): buffs e controle; a ordem é a do ícone no cliente
EFEITOS_SUPORTE = ("PRESO", "INVISIVEL", "ACELERADO", "FORTE", "REFLETIR", "ARMA_FOGO")
EFEITOS += EFEITOS_SUPORTE
# espelha fn_intensidade_efeito() do banco (FORTE guarda o dano a mais)
INTENSIDADE = {"VENENO": 2, "QUEIMADURA": 3, "LENTO": 2, "CONGELADO": 1, "ATORDOADO": 1, "SANGRAMENTO": 1,
               "MOLHADO": 1, "PRESO": 1, "INVISIVEL": 1, "ACELERADO": 1, "FORTE": 3, "REFLETIR": 1, "ARMA_FOGO": 1}
# o que Bênção e Antídoto tiram (espelha fn_efeito_negativo do banco)
NEGATIVOS = ("CONGELADO", "ATORDOADO", "PRESO", "VENENO", "QUEIMADURA", "SANGRAMENTO", "LENTO", "MOLHADO")
CARGAS = ("REFLETIR", "ARMA_FOGO")           # gastam ao usar, não com a rodada
ACELERADO_ACOES, ACELERADO_PASSOS = 1, 2
ACOES_MAX, PASSOS_MAX = 3, 12                # CHECKs da participação (24_magias_suporte.sql)
DANO_POR_RODADA = ("VENENO", "QUEIMADURA")
IMPEDEM = ("CONGELADO", "ATORDOADO")         # em ordem de prioridade
JOGADOR, INIMIGO = "JOGADOR", "INIMIGO"


@dataclass(frozen=True)
class EfeitoAtivo:
    id: int
    alvo_tipo: str
    alvo_id: int
    efeito: str
    rodadas: int
    intensidade: int = 1
    aplicado_por: Optional[int] = None


# ------------------------------------------------------------------ regras puras
def por_alvo(efeitos: Iterable[EfeitoAtivo]) -> dict[tuple[str, int], list[EfeitoAtivo]]:
    grupos: dict[tuple[str, int], list[EfeitoAtivo]] = {}
    for e in efeitos:
        grupos.setdefault((e.alvo_tipo, e.alvo_id), []).append(e)
    return grupos


def nomes(efeitos: Iterable[EfeitoAtivo]) -> set[str]:
    return {e.efeito for e in efeitos}


def dano_da_rodada(efeitos: Iterable[EfeitoAtivo]) -> list[tuple[str, int]]:
    """(efeito, dano) de cada efeito que machuca por rodada."""
    return [(e.efeito, e.intensidade) for e in efeitos if e.efeito in DANO_POR_RODADA and e.intensidade > 0]


def impedimento(efeitos: Iterable[EfeitoAtivo]) -> Optional[str]:
    """CONGELADO ou ATORDOADO, se algum impede o inimigo de agir."""
    ativos = nomes(efeitos)
    return next((e for e in IMPEDEM if e in ativos), None)


def passos_com_efeitos(passos: int, efeitos: Iterable[EfeitoAtivo]) -> int:
    lento = [e.intensidade for e in efeitos if e.efeito == "LENTO"]
    return max(0, passos - max(lento)) if lento else passos


def recursos_do_jogador(acoes: int, passos: int, efeitos: Iterable[EfeitoAtivo]) -> tuple[int, int]:
    """Ações e passos da rodada nova de um jogador sob efeitos. Congelado não joga (nem acelerado);
    preso não anda, mas age."""
    efeitos = list(efeitos)
    ativos = nomes(efeitos)
    if "CONGELADO" in ativos:
        return 0, 0
    if "ACELERADO" in ativos:
        acoes, passos = acoes + ACELERADO_ACOES, passos + ACELERADO_PASSOS
    if "ATORDOADO" in ativos:
        acoes = max(0, acoes - 1)
    passos = 0 if "PRESO" in ativos else passos_com_efeitos(passos, efeitos)
    return min(acoes, ACOES_MAX), min(passos, PASSOS_MAX)


def decrementar(efeitos: Iterable[EfeitoAtivo]) -> tuple[list[EfeitoAtivo], list[EfeitoAtivo]]:
    """Passa uma rodada: (os que continuam, com 1 rodada a menos; os que acabaram). Cargas não passam."""
    continuam, acabaram = [], []
    for e in efeitos:
        if e.efeito in CARGAS:
            continuam.append(e)
        elif e.rodadas > 1:
            continuam.append(replace(e, rodadas=e.rodadas - 1))
        else:
            acabaram.append(e)
    return continuam, acabaram


def molhado(efeitos: Iterable[EfeitoAtivo], beira_dagua: bool, em_poca: bool) -> bool:
    """MOLHADO por efeito ou por cálculo: colado na Água (o tile não se pisa) ou em poça/gelo."""
    return beira_dagua or em_poca or "MOLHADO" in nomes(efeitos)


def dano_sangramento(tiles: int, efeitos: Iterable[EfeitoAtivo], vida: int) -> int:
    """Quanto o sangramento tira ao andar `tiles` (sem baixar a vida de 1)."""
    intensidade = max((e.intensidade for e in efeitos if e.efeito == "SANGRAMENTO"), default=0)
    if not intensidade or tiles <= 0 or vida <= 1:
        return 0
    return min(tiles * intensidade, vida - 1)


def resumo(efeitos: Iterable[EfeitoAtivo]) -> list[dict]:
    """Formato EfeitoAtivo do cliente (tipos.ts)."""
    ordem = {nome: i for i, nome in enumerate(EFEITOS)}
    return [{"efeito": e.efeito, "rodadas": e.rodadas}
            for e in sorted(efeitos, key=lambda e: ordem.get(e.efeito, len(ordem)))]


def invisiveis(efeitos: Iterable[EfeitoAtivo]) -> set[int]:
    """Jogadores que os inimigos não miram nesta fase."""
    return {e.alvo_id for e in efeitos if e.alvo_tipo == JOGADOR and e.efeito == "INVISIVEL"}


def negativo_a_tirar(efeitos: Iterable[EfeitoAtivo]) -> Optional[EfeitoAtivo]:
    """O pior efeito ruim do alvo (a Bênção tira 1): impedimentos primeiro, depois o que fere."""
    ruins = [e for e in efeitos if e.efeito in NEGATIVOS]
    return min(ruins, key=lambda e: (NEGATIVOS.index(e.efeito), e.id)) if ruins else None


# ------------------------------------------------------------------ banco
def listar(cur, partida_id: int) -> list[EfeitoAtivo]:
    cur.execute("""SELECT id, alvo_tipo, alvo_id, efeito, rodadas, intensidade, aplicado_por FROM efeito_ativo
                   WHERE partida_id = %s ORDER BY id""", (partida_id,))
    return [EfeitoAtivo(**linha) for linha in cur.fetchall()]


def aplicar(cur, partida_id: int, alvo_tipo: str, alvo_id: int, efeito: str, rodadas: int,
            intensidade: Optional[int] = None, aplicado_por: Optional[int] = None) -> None:
    """Aplica (ou renova) um efeito no alvo. `aplicado_por` = jogador que leva o abate se o efeito matar."""
    if efeito not in EFEITOS or rodadas < 1:
        return
    cur.execute("""
        INSERT INTO efeito_ativo (partida_id, alvo_tipo, alvo_id, efeito, rodadas, intensidade, aplicado_por)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (partida_id, alvo_tipo, alvo_id, efeito) DO UPDATE
            SET rodadas = greatest(efeito_ativo.rodadas, EXCLUDED.rodadas),
                intensidade = greatest(efeito_ativo.intensidade, EXCLUDED.intensidade),
                aplicado_por = coalesce(EXCLUDED.aplicado_por, efeito_ativo.aplicado_por)""",
                (partida_id, alvo_tipo, alvo_id, efeito, min(rodadas, 9),
                 INTENSIDADE[efeito] if intensidade is None else intensidade, aplicado_por))


def limpar(cur, partida_id: int, alvo_tipo: str, alvo_id: int) -> None:
    cur.execute("DELETE FROM efeito_ativo WHERE partida_id = %s AND alvo_tipo = %s AND alvo_id = %s",
                (partida_id, alvo_tipo, alvo_id))


def passar_rodada(cur, retrato: list[EfeitoAtivo]) -> None:
    """Desconta 1 rodada dos efeitos do retrato do começo da fase e apaga os que acabaram.
    Quem foi renovado durante a fase (rodadas mudou) não perde a rodada: a renovação vale inteira.
    Cargas (Espelho, Óleo de Fogo) não passam com a rodada."""
    retrato = [e for e in retrato if e.efeito not in CARGAS]
    if not retrato:
        return
    ids, rodadas = [e.id for e in retrato], [e.rodadas for e in retrato]
    cur.execute("""DELETE FROM efeito_ativo e USING unnest(%s::bigint[], %s::smallint[]) AS r (id, rodadas)
                   WHERE e.id = r.id AND e.rodadas = r.rodadas AND r.rodadas <= 1""", (ids, rodadas))
    cur.execute("""UPDATE efeito_ativo e SET rodadas = e.rodadas - 1
                   FROM unnest(%s::bigint[], %s::smallint[]) AS r (id, rodadas)
                   WHERE e.id = r.id AND e.rodadas = r.rodadas AND r.rodadas > 1""", (ids, rodadas))


def autor(cur, jogador_id: Optional[int]) -> None:
    """Quem leva o abate se o próximo dano matar (o gatilho fn_inimigo_autor lê esta marca).
    None limpa: dano de inimigo (explosão) ou do ambiente não é de ninguém."""
    cur.execute("SELECT set_config('mapas.autor', %s, true)", ("" if jogador_id is None else str(jogador_id),))


def dano_direto(cur, ligado: bool) -> None:
    """Dano que ignora escudo e escudo frontal (o gatilho fn_inimigo_defesa lê esta marca)."""
    cur.execute("SELECT set_config('mapas.dano_direto', %s, true)", ("1" if ligado else "",))


def aplicar_danos(cur, partida_id: int, efeitos: list[EfeitoAtivo]) -> list[dict]:
    """Veneno e queimadura do começo da fase. Devolve as ações 'efeito' para o cliente animar."""
    relato = []
    dano_direto(cur, True)
    for (alvo_tipo, alvo_id), lista in sorted(por_alvo(efeitos).items()):
        quem = {e.efeito: e.aplicado_por for e in lista}
        for efeito, dano in dano_da_rodada(lista):
            autor(cur, quem.get(efeito) if alvo_tipo == INIMIGO else None)
            vida = _ferir(cur, partida_id, alvo_tipo, alvo_id, dano)
            if vida is None:
                continue
            relato.append({"tipo": "efeito", "inimigo_id": alvo_id if alvo_tipo == INIMIGO else None,
                           "alvo_tipo": alvo_tipo, "alvo_id": alvo_id, "efeito": efeito, "dano": dano, "vida": vida})
    autor(cur, None)
    dano_direto(cur, False)
    return relato


def _ferir(cur, partida_id: int, alvo_tipo: str, alvo_id: int, dano: int) -> Optional[int]:
    if alvo_tipo == JOGADOR:
        cur.execute("""UPDATE participacao SET vida = greatest(vida - %s, 0)
                       WHERE partida_id = %s AND jogador_id = %s AND vida > 0 RETURNING vida""",
                    (dano, partida_id, alvo_id))
    else:
        cur.execute("""UPDATE inimigo SET vida_atual = greatest(vida_atual - %s, 0)
                       WHERE partida_id = %s AND id = %s AND vida_atual > 0 RETURNING vida_atual AS vida""",
                    (dano, partida_id, alvo_id))
    linha = cur.fetchone()
    return linha["vida"] if linha else None
