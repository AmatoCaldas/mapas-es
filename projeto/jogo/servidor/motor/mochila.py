"""Mochila estilo RE4 com formas de Tetris (v2 pacote B; v3 pacote S2): grade, peças com forma e
4 rotações, pilhas, receitas, baú, bolso e chão.

O banco é o árbitro (sql/12_itens.sql e 20_formas.sql): RN19 sem sobreposição (uma linha por célula
em item_celula, PRIMARY KEY), RN20 toda célula na grade (bolso: só item de 1 célula; baú com
capacidade), RN21 munição e RN22 pilha. Aqui fica o que é escolha e não regra: onde encaixar
automaticamente (motor/formas.py, tentando as 4 rotações), quando empilhar, combinar e para onde
vai cada item.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Optional

from . import chao, formas
from .banco import RegraErro, transacao
from .formas import Celula

# kit de quem começa (contrato, seção 2): maiores primeiro, para o encaixe automático ficar arrumado
KIT_MOCHILA = ((11, 1), (3, 1), (23, 1), (24, 10), (35, 2), (39, 1))   # escudo, espada, arco, flechas, ervas, bomba
KIT_BAU = ((17, 1), (7, 1))                                             # poção de vida, adaga
BAU_MAXIMO = 500             # ck_mochila_bau (12_itens.sql)
LOCAIS_NA_PARTIDA = ("MOCHILA", "BOLSO")
LOCAIS_FORA = ("MOCHILA", "BAU", "BOLSO")
MUNICAO_NO_CHAO = 6          # munição achada no mapa vem num punhado, não uma flecha só
LONGE_PARA_PASSAR = "Só dá para passar item para um aliado vizinho."
OCUPADO_RN19 = "RN19: esse espaço da mochila já está ocupado."
MENSAGEM_RESTRICAO = {
    "pk_item_celula": OCUPADO_RN19,
    "uq_item_bolso": "RN20: o bolso seguro já está ocupado.",
}


def rotacao_valida(valor) -> int:
    """Rotação 0–3 vinda de fora (WS/REST/motor). O `girado` da v2 (bool) vale como 0/1."""
    if isinstance(valor, bool):
        return int(valor)
    if isinstance(valor, int) and valor in formas.ROTACOES:
        return valor
    raise RegraErro("Mensagem inválida.")


def rotacao_da_mensagem(msg: dict) -> int:
    """`rotacao` da mensagem do WS (`mochila_mover`, `pegar`); sem ela, o `girado` da v2 (true = 1)."""
    valor = msg.get("rotacao")
    if valor is None:
        return 1 if msg.get("girado") is True else 0
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise RegraErro("Mensagem inválida.")
    return rotacao_valida(valor)


def _com_celulas(item: dict) -> dict:
    """`celulas`: células absolutas [x, y] que o item ocupa na mochila, já giradas (vazio fora dela)."""
    if item["local"] != "MOCHILA" or item["x"] is None:
        return {**item, "celulas": []}
    absolutas = formas.celulas_absolutas(item["forma"], item["rotacao"], item["x"], item["y"])
    return {**item, "celulas": [[x, y] for x, y in sorted(absolutas, key=lambda c: (c[1], c[0]))]}


# ------------------------------------------------------------------ leitura
def _campos_carta(cur) -> str:
    """Campos de `Item`/catálogo vindos da carta (efeito e duração são do 13_inimigos.sql; padrão do
    golpe do 21_golpes.sql; bônus de amuleto do 22_itens_v3.sql). Sem o padrão, a prévia do cliente
    calcularia a mira de consumíveis e pergaminhos pela área da v2 (diferente do que o servidor golpeia)."""
    return """c.nome, coalesce(c.descricao, '') AS descricao, c.categoria, c.tipo_item, c.raridade,
              coalesce(c.icone, '') AS icone, c.forma, c.largura, c.altura, c.empilha,
              coalesce(ca.dano, cd.bloqueio, cs.cura, 0) AS valor, c.alcance, c.area, c.municao,
              c.efeito, c.efeito_duracao, c.preco, c.padrao, c.padrao_params, c.bonus"""


_SUBCLASSES = """LEFT JOIN carta_ataque ca ON ca.carta_id = c.id
                 LEFT JOIN carta_defesa cd ON cd.carta_id = c.id
                 LEFT JOIN carta_suporte cs ON cs.carta_id = c.id"""


def itens(cur, onde: str, parametros=()) -> list[dict]:
    """Itens no formato `Item` do cliente (tipos.ts): com `forma` (rotação 0), `rotacao`, `celulas`
    e `girado` (= rotação ímpar, para quem ainda lê a v2). `onde` é sempre texto fixo do servidor."""
    cur.execute(f"""
        SELECT i.id, i.carta_id, {_campos_carta(cur)}, i.rotacao, i.girado, i.local, i.x, i.y, i.quantidade,
               i.nivel, i.partida_id IS NOT NULL AS em_risco
        FROM item i JOIN carta c ON c.id = i.carta_id {_SUBCLASSES}
        WHERE {onde} ORDER BY i.y NULLS LAST, i.x, i.id""", parametros)
    return [_com_celulas(dict(r)) for r in cur.fetchall()]


def chao_da_partida(cur, partida_id: int) -> list[dict]:
    """Itens no chão da partida (`ItemChao`)."""
    cur.execute("""SELECT i.id, i.carta_id, c.nome, coalesce(c.icone, '') AS icone, c.raridade, i.x, i.y,
                          i.quantidade
                   FROM item i JOIN carta c ON c.id = i.carta_id
                   WHERE i.partida_id = %s AND i.local = 'CHAO' ORDER BY i.id""", (partida_id,))
    return [dict(r) for r in cur.fetchall()]


def _item_chao(linha: dict) -> dict:
    return {k: linha[k] for k in ("id", "carta_id", "nome", "icone", "raridade", "x", "y", "quantidade")}


def _grade(cur, jogador_id: int, travar: bool = False) -> tuple[int, int]:
    cur.execute("SELECT largura, altura FROM mochila WHERE jogador_id = %s" + (" FOR UPDATE" if travar else ""),
                (jogador_id,))
    linha = cur.fetchone()
    if not linha:
        raise RegraErro("RN20: você ainda não tem mochila.")
    return linha["largura"], linha["altura"]


def _ocupadas(cur, jogador_id: int, exceto: Optional[int] = None) -> set[Celula]:
    """Células já ocupadas da mochila, lidas da própria RN19 (item_celula, mantida pelo banco)."""
    cur.execute("SELECT x, y, item_id FROM item_celula WHERE jogador_id = %s", (jogador_id,))
    return {(r["x"], r["y"]) for r in cur.fetchall() if r["item_id"] != exceto}


def mochila(cur, jogador_id: int) -> dict:
    """`Mochila` do jogador (cria o kit inicial no 1º acesso)."""
    garantir_kit(cur, jogador_id)
    largura, altura = _grade(cur, jogador_id)
    return {"largura": largura, "altura": altura,
            "itens": itens(cur, "i.jogador_id = %s AND i.local = 'MOCHILA'", (jogador_id,))}


def estado(cur, jogador_id: int) -> dict:
    """`EstadoMochila` (+ `tem_bolso`, para o cliente saber se mostra a célula do bolso)."""
    m = mochila(cur, jogador_id)
    cur.execute("SELECT bau_capacidade FROM mochila WHERE jogador_id = %s", (jogador_id,))
    extra = cur.fetchone()
    return {"mochila": m, "bau": itens(cur, "i.jogador_id = %s AND i.local = 'BAU'", (jogador_id,)),
            "bau_capacidade": extra["bau_capacidade"], **_bolso(cur, jogador_id)}


def _bolso(cur, jogador_id: int) -> dict:
    """{bolso: o item no bolso seguro ou None, tem_bolso: comprou o bolso?}."""
    cur.execute("SELECT bolso FROM mochila WHERE jogador_id = %s", (jogador_id,))
    linha = cur.fetchone()
    bolso = itens(cur, "i.jogador_id = %s AND i.local = 'BOLSO'", (jogador_id,))
    return {"bolso": bolso[0] if bolso else None, "tem_bolso": bool(linha and linha["bolso"])}


def pessoal(jogador_id: int) -> dict:
    """O que só o próprio jogador recebe junto do estado: a mochila e o bolso seguro (o item que
    ele trouxe no bolso aparece e dá para tirar/guardar durante a expedição)."""
    with transacao() as cur:
        return {"mochila": mochila(cur, jogador_id), **_bolso(cur, jogador_id)}


def catalogo() -> dict:
    """GET /api/catalogo/itens: todas as cartas com formato, raridade, ícone e efeito, e as receitas."""
    with transacao() as cur:
        cur.execute(f"""SELECT c.id, c.id AS carta_id, {_campos_carta(cur)}
                        FROM carta c {_SUBCLASSES} ORDER BY c.id""")
        cartas = [dict(r) for r in cur.fetchall()]
        cur.execute("SELECT carta_a, carta_b, resultado FROM receita ORDER BY resultado, carta_a, carta_b")
        receitas = [dict(r) for r in cur.fetchall()]
    return {"cartas": cartas, "receitas": receitas}


# ------------------------------------------------------------------ escrita (dentro da transação do chamador)
def garantir_kit(cur, jogador_id: int) -> bool:
    """Cria a mochila com o kit inicial para quem ainda não tem; devolve True se criou agora."""
    cur.execute("SELECT 1 FROM mochila WHERE jogador_id = %s", (jogador_id,))
    if cur.fetchone():
        return False
    cur.execute("INSERT INTO mochila (jogador_id) VALUES (%s) ON CONFLICT DO NOTHING RETURNING jogador_id",
                (jogador_id,))
    if not cur.fetchone():           # outra conexão criou ao mesmo tempo (e pôs o kit)
        return False
    for carta, quantidade in KIT_MOCHILA:
        guardar(cur, jogador_id, carta, quantidade, None)
    for carta, quantidade in KIT_BAU:
        cur.execute("INSERT INTO item (carta_id, jogador_id, local, quantidade) VALUES (%s, %s, 'BAU', %s)",
                    (carta, jogador_id, quantidade))
    _trazer_inventario_v1(cur, jogador_id)
    return True


def _trazer_inventario_v1(cur, jogador_id: int) -> None:
    """Quem jogou a v1 tem as cartas na tabela `inventario` (scripts do curso): na 1ª mochila elas vão
    para o baú, em pilhas do tamanho da carta, junto com o kit. Roda uma vez só (a mochila acabou de
    nascer). Se não couberem no baú padrão, o baú cresce o necessário: a coleção não se perde."""
    cur.execute("""SELECT i.carta_id, i.quantidade, c.empilha FROM inventario i JOIN carta c ON c.id = i.carta_id
                   WHERE i.jogador_id = %s AND i.quantidade > 0 ORDER BY i.carta_id""", (jogador_id,))
    pilhas = [(r["carta_id"], min(r["empilha"], r["quantidade"] - k))
              for r in cur.fetchall() for k in range(0, r["quantidade"], max(1, r["empilha"]))]
    if not pilhas:
        return
    cur.execute("SELECT count(*) AS n FROM item WHERE jogador_id = %s AND local = 'BAU'", (jogador_id,))
    no_bau = cur.fetchone()["n"]
    cur.execute("UPDATE mochila SET bau_capacidade = GREATEST(bau_capacidade, LEAST(%s, %s)) WHERE jogador_id = %s",
                (no_bau + len(pilhas), BAU_MAXIMO, jogador_id))
    for carta, quantidade in pilhas[:BAU_MAXIMO - no_bau]:
        cur.execute("INSERT INTO item (carta_id, jogador_id, local, quantidade) VALUES (%s, %s, 'BAU', %s)",
                    (carta, jogador_id, quantidade))


def guardar(cur, jogador_id: int, carta_id: int, quantidade: int, partida_id: Optional[int],
            nivel: int = 0) -> tuple[list[int], int]:
    """Põe unidades na mochila como no RE4: completa pilhas iguais e encaixa o resto no 1º espaço livre.
    Só empilha com a mesma origem (loot em risco não se mistura com o que é garantido).
    Devolve (ids dos itens que receberam algo, unidades que não couberam)."""
    grade = _grade(cur, jogador_id, travar=True)
    cur.execute("SELECT forma, empilha FROM carta WHERE id = %s", (carta_id,))
    carta = cur.fetchone()
    resto, tocados = quantidade, []
    cur.execute("""SELECT id, quantidade FROM item
                   WHERE jogador_id = %s AND local = 'MOCHILA' AND carta_id = %s AND nivel = %s
                     AND partida_id IS NOT DISTINCT FROM %s AND quantidade < %s
                   ORDER BY quantidade DESC, id FOR UPDATE""",
                (jogador_id, carta_id, nivel, partida_id, carta["empilha"]))
    for pilha in cur.fetchall():
        if resto == 0:
            break
        soma = min(resto, carta["empilha"] - pilha["quantidade"])
        cur.execute("UPDATE item SET quantidade = quantidade + %s WHERE id = %s", (soma, pilha["id"]))
        resto -= soma
        tocados.append(pilha["id"])
    ocupadas = _ocupadas(cur, jogador_id)
    while resto > 0:
        lugar = formas.encaixar(grade, ocupadas, carta["forma"])
        if lugar is None:
            break
        x, y, rotacao = lugar
        pilha = min(resto, carta["empilha"])
        cur.execute("""INSERT INTO item (carta_id, jogador_id, local, x, y, rotacao, quantidade, nivel, partida_id)
                       VALUES (%s, %s, 'MOCHILA', %s, %s, %s, %s, %s, %s) RETURNING id""",
                    (carta_id, jogador_id, x, y, rotacao, pilha, nivel, partida_id))
        tocados.append(cur.fetchone()["id"])
        ocupadas |= formas.celulas_absolutas(carta["forma"], rotacao, x, y)
        resto -= pilha
    return tocados, resto


def _item_do_jogador(cur, jogador_id: int, item_id: int, locais: tuple[str, ...]) -> dict:
    cur.execute("""SELECT i.*, c.empilha, c.nome, c.forma FROM item i JOIN carta c ON c.id = i.carta_id
                   WHERE i.id = %s FOR UPDATE OF i""", (item_id,))
    item = cur.fetchone()
    if not item or item["jogador_id"] != jogador_id or item["local"] not in locais:
        raise RegraErro("Esse item não está com você.")
    return dict(item)


def _gastar(cur, item: dict, unidades: int) -> bool:
    """Tira unidades da pilha; devolve True se a pilha acabou (e foi apagada)."""
    if item["quantidade"] <= unidades:
        cur.execute("DELETE FROM item WHERE id = %s", (item["id"],))
        return True
    cur.execute("UPDATE item SET quantidade = quantidade - %s WHERE id = %s", (unidades, item["id"]))
    return False


def _pecas_sob(cur, jogador_id: int, celulas: frozenset[Celula], exceto: int) -> list[dict]:
    """Peças da mochila que ocupam alguma das `celulas` (fora a própria)."""
    cur.execute("""SELECT i.*, c.empilha FROM item i JOIN carta c ON c.id = i.carta_id
                   WHERE i.id IN (SELECT ic.item_id FROM item_celula ic
                                  JOIN unnest(%s::int[], %s::int[]) AS alvo(x, y) ON (alvo.x, alvo.y) = (ic.x, ic.y)
                                  WHERE ic.jogador_id = %s)
                     AND i.id <> %s
                   ORDER BY i.id FOR UPDATE OF i""",
                ([x for x, _ in celulas], [y for _, y in celulas], jogador_id, exceto))
    return [dict(r) for r in cur.fetchall()]


def _colocar(cur, jogador_id: int, item: dict, x: int, y: int, rotacao: int) -> None:
    """Solta a pilha `item` com o canto da caixa em (x, y) e a rotação dada. Por cima de UMA pilha
    igual: soma até o limite (o que sobra fica onde estava). Senão, move; o banco recusa
    sobreposição (RN19) e célula fora da grade (RN20)."""
    sob = _pecas_sob(cur, jogador_id, formas.celulas_absolutas(item["forma"], rotacao, x, y), item["id"])
    if not sob:
        cur.execute("""UPDATE item SET local = 'MOCHILA', jogador_id = %s, x = %s, y = %s, rotacao = %s
                       WHERE id = %s""", (jogador_id, x, y, rotacao, item["id"]))
        return
    alvo = sob[0]
    if len(sob) > 1 or alvo["carta_id"] != item["carta_id"] or alvo["nivel"] != item["nivel"]:
        raise RegraErro(OCUPADO_RN19)
    if alvo["partida_id"] != item["partida_id"]:
        if item["local"] == "CHAO":             # pegou do chão por cima da pilha que trouxe: pilha à parte
            _, resto = guardar(cur, jogador_id, item["carta_id"], item["quantidade"], item["partida_id"],
                               item["nivel"])
            if resto < item["quantidade"]:
                _gastar(cur, item, item["quantidade"] - resto)
                return
        raise RegraErro("Loot em risco não se junta com item garantido: use outro espaço.")
    soma = min(alvo["empilha"] - alvo["quantidade"], item["quantidade"])
    if soma <= 0:
        raise RegraErro(f"RN22: essa pilha já está cheia ({alvo['empilha']}).")
    cur.execute("UPDATE item SET quantidade = quantidade + %s WHERE id = %s", (soma, alvo["id"]))
    _gastar(cur, item, soma)


def _mover(cur, jogador_id: int, item_id: int, local: str, x: Optional[int], y: Optional[int],
           rotacao: int, origens: tuple[str, ...]) -> None:
    rotacao = rotacao_valida(rotacao)
    item = _item_do_jogador(cur, jogador_id, item_id, origens)
    if local != "MOCHILA":                      # baú e bolso: o gatilho confere capacidade/forma
        cur.execute("UPDATE item SET local = %s WHERE id = %s", (local, item_id))
        return
    if x is None or y is None:                  # sem posição: encaixe automático (as 4 rotações)
        lugar = formas.encaixar(_grade(cur, jogador_id), _ocupadas(cur, jogador_id, exceto=item_id),
                                item["forma"])
        if lugar is None:
            raise RegraErro("RN20: não há espaço na mochila para esse item.")
        x, y, rotacao = lugar
    _colocar(cur, jogador_id, item, x, y, rotacao)


def _combinar(cur, jogador_id: int, item_id: int, alvo_id: int, origens: tuple[str, ...],
              no_chao: Optional[tuple[int, int, int]] = None) -> dict:
    """Receita do banco (par não ordenado): gasta 1 de cada (ou 2 da mesma pilha, se alvo == item).
    O resultado vai para o lugar do alvo se couber, senão para o 1º espaço livre, senão para o chão
    (`no_chao` = partida, x, y — só na partida; no Acampamento a falta de espaço desfaz tudo)."""
    a = _item_do_jogador(cur, jogador_id, item_id, origens)
    b = a if alvo_id == item_id else _item_do_jogador(cur, jogador_id, alvo_id, origens)
    menor, maior = sorted((a["carta_id"], b["carta_id"]))
    cur.execute("""SELECT r.resultado, c.nome, c.forma FROM receita r JOIN carta c ON c.id = r.resultado
                   WHERE r.carta_a = %s AND r.carta_b = %s""", (menor, maior))
    receita = cur.fetchone()
    if not receita:
        raise RegraErro(f"{a['nome']} e {b['nome']} não combinam.")
    if a is b and a["quantidade"] < 2:
        raise RegraErro(f"Precisa de 2 {a['nome']} para combinar.")
    risco = a["partida_id"] or b["partida_id"]  # misturou loot em risco: o resultado também está em risco
    if a is b:
        alvo_acabou = _gastar(cur, a, 2)
    else:
        _gastar(cur, a, 1)
        alvo_acabou = _gastar(cur, b, 1)
    if b["local"] == "BAU":
        cur.execute("""INSERT INTO item (carta_id, jogador_id, local, quantidade) VALUES (%s, %s, 'BAU', 1)
                       RETURNING id""", (receita["resultado"], jogador_id))
        return {"item_id": cur.fetchone()["id"], "resultado": receita["nome"]}
    rotacao = _rotacao_no_lugar(cur, jogador_id, receita["forma"], b) if alvo_acabou else None
    if rotacao is not None:
        cur.execute("""INSERT INTO item (carta_id, jogador_id, local, x, y, rotacao, quantidade, partida_id)
                       VALUES (%s, %s, 'MOCHILA', %s, %s, %s, 1, %s) RETURNING id""",
                    (receita["resultado"], jogador_id, b["x"], b["y"], rotacao, risco))
        return {"item_id": cur.fetchone()["id"], "resultado": receita["nome"]}
    tocados, resto = guardar(cur, jogador_id, receita["resultado"], 1, risco)
    if resto and no_chao:                       # na partida: sem espaço, o resultado cai aos pés
        partida_id, x, y = no_chao
        chao.soltar(cur, partida_id, receita["resultado"], 1, x, y)
        return {"item_id": None, "resultado": receita["nome"], "no_chao": True}
    if resto:
        raise RegraErro(f"Não sobra espaço para {receita['nome']}: abra espaço na mochila.")
    return {"item_id": tocados[0], "resultado": receita["nome"]}


def _rotacao_no_lugar(cur, jogador_id: int, forma: str, alvo: dict) -> Optional[int]:
    """Rotação em que o resultado de uma receita cabe no lugar do alvo (a do alvo primeiro), ou None."""
    if alvo["local"] != "MOCHILA":
        return None
    grade, ocupadas = _grade(cur, jogador_id), _ocupadas(cur, jogador_id)
    candidatas = sorted(formas.rotacoes_distintas(forma), key=lambda r: r != alvo["rotacao"])
    return next((r for r in candidatas if formas.cabe(grade, ocupadas, forma, r, alvo["x"], alvo["y"])), None)


@contextmanager
def _traduzir():
    """Violação de restrição sem RNxx na mensagem (EXCLUDE, índice único) ganha uma frase legível."""
    try:
        yield
    except RegraErro as erro:
        nome = getattr(getattr(erro.__cause__, "diag", None), "constraint_name", None)
        if nome in MENSAGEM_RESTRICAO:
            raise RegraErro(MENSAGEM_RESTRICAO[nome]) from erro
        raise


# ------------------------------------------------------------------ fora da partida (Acampamento, REST)
def _partida_em_andamento(cur, jogador_id: int) -> Optional[int]:
    """Id da partida em andamento do jogador (a mochila dele está lá), ou None. Quem já extraiu ou
    morreu está no Acampamento, mesmo com a partida seguindo para o resto do grupo."""
    cur.execute("""SELECT p.id FROM participacao pa JOIN partida p ON p.id = pa.partida_id
                   WHERE pa.jogador_id = %s AND p.situacao = 'EM_ANDAMENTO'
                     AND pa.resultado = 'EM_JOGO'
                     AND pa.classe_id IS NOT NULL      -- a carga histórica (sem classe) não prende ninguém
                   ORDER BY p.id DESC LIMIT 1""", (jogador_id,))
    linha = cur.fetchone()
    return linha["id"] if linha else None


def _fora_da_partida(cur, jogador_id: int) -> None:
    if _partida_em_andamento(cur, jogador_id) is not None:
        raise RegraErro("Você está numa partida em andamento: organize a mochila por lá.")


def ver(jogador_id: int) -> dict:
    """EstadoMochila + `em_partida` (id da partida em andamento, ou null): com ela, o Acampamento
    avisa que a mochila está na expedição e oferece o Continuar."""
    with transacao() as cur:
        return {**estado(cur, jogador_id), "em_partida": _partida_em_andamento(cur, jogador_id)}


def mover_fora(jogador_id: int, item_id: int, local: str, x: Optional[int], y: Optional[int],
               rotacao: int = 0) -> dict:
    """Acampamento: mochila ↔ baú ↔ bolso. `rotacao` 0–3 (o `girado` da v2 vale como 0/1)."""
    with _traduzir(), transacao() as cur:
        _fora_da_partida(cur, jogador_id)
        garantir_kit(cur, jogador_id)
        _mover(cur, jogador_id, item_id, local, x, y, rotacao, LOCAIS_FORA)
    return ver(jogador_id)


def combinar_fora(jogador_id: int, item_id: int, alvo_id: int) -> dict:
    with _traduzir(), transacao() as cur:
        _fora_da_partida(cur, jogador_id)
        _combinar(cur, jogador_id, item_id, alvo_id, LOCAIS_FORA)
    return ver(jogador_id)


def descartar_fora(jogador_id: int, item_id: int) -> dict:
    """Fora da partida não há chão: descartar apaga o item (do baú, da mochila ou do bolso)."""
    with transacao() as cur:
        _fora_da_partida(cur, jogador_id)
        _item_do_jogador(cur, jogador_id, item_id, LOCAIS_FORA)
        cur.execute("DELETE FROM item WHERE id = %s", (item_id,))
    return ver(jogador_id)


# ------------------------------------------------------------------ na partida (WebSocket)
def _participante(cur, partida_id: int, jogador_id: int) -> dict:
    """Confere partida em andamento, vez dos jogadores e jogador vivo; trava a participação."""
    cur.execute("SELECT situacao, fase FROM partida WHERE id = %s", (partida_id,))
    p = cur.fetchone()
    if not p or p["situacao"] != "EM_ANDAMENTO":
        raise RegraErro("Esta partida já terminou.")
    if p["fase"] != "JOGADORES":
        raise RegraErro("Agora é a vez dos inimigos.")
    cur.execute("SELECT * FROM participacao WHERE partida_id = %s AND jogador_id = %s FOR UPDATE",
                (partida_id, jogador_id))
    eu = cur.fetchone()
    if not eu:
        raise RegraErro("Você não está nesta partida.")
    if eu["resultado"] != "EM_JOGO":         # extraiu/morreu: a mochila dele já foi decidida
        raise RegraErro("RN25: você já saiu da expedição.")
    if eu["vida"] == 0:
        raise RegraErro("Você está abatido.")
    return dict(eu)


def mover_na_partida(partida_id: int, jogador_id: int, item_id: int, local: str,
                     x: Optional[int], y: Optional[int], rotacao: int = 0) -> None:
    """Organizar é livre (não gasta ação); na partida só entre mochila e bolso."""
    if local not in LOCAIS_NA_PARTIDA:
        raise RegraErro("O baú fica no Acampamento.")
    with _traduzir(), transacao() as cur:
        _participante(cur, partida_id, jogador_id)
        _mover(cur, jogador_id, item_id, local, x, y, rotacao, LOCAIS_NA_PARTIDA)


def combinar_na_partida(partida_id: int, jogador_id: int, item_id: int, alvo_id: int) -> dict:
    with _traduzir(), transacao() as cur:
        eu = _participante(cur, partida_id, jogador_id)
        return _combinar(cur, jogador_id, item_id, alvo_id, LOCAIS_NA_PARTIDA, (partida_id, eu["x"], eu["y"]))


def descartar_na_partida(partida_id: int, jogador_id: int, item_id: int) -> dict:
    """O item vira loot no chão do tile do jogador (um colega pode pegar)."""
    with transacao() as cur:
        eu = _participante(cur, partida_id, jogador_id)
        _item_do_jogador(cur, jogador_id, item_id, LOCAIS_NA_PARTIDA)
        cur.execute("""UPDATE item SET local = 'CHAO', jogador_id = NULL, partida_id = %s, x = %s, y = %s,
                              rotacao = 0
                       WHERE id = %s""", (partida_id, eu["x"], eu["y"], item_id))
        return {"item_id": item_id, "x": eu["x"], "y": eu["y"]}


def _guardar_do_chao(cur, partida_id: int, jogador_id: int, item: dict) -> tuple[list[int], int]:
    """Leva a pilha do chão para a mochila (o que não couber continua no chão)."""
    tocados, resto = guardar(cur, jogador_id, item["carta_id"], item["quantidade"], partida_id, item["nivel"])
    if resto == 0:
        cur.execute("DELETE FROM item WHERE id = %s", (item["id"],))
    elif resto < item["quantidade"]:
        cur.execute("UPDATE item SET quantidade = %s WHERE id = %s", (resto, item["id"]))
    return tocados, resto


def coletar_tile(cur, partida_id: int, jogador_id: int, x: int, y: int) -> tuple[list[dict], list[dict]]:
    """Quem pisa no tile pega o que couber. Devolve (coletas, itens que ficaram por falta de espaço)."""
    cur.execute("""SELECT i.*, c.nome FROM item i JOIN carta c ON c.id = i.carta_id
                   WHERE i.partida_id = %s AND i.local = 'CHAO' AND i.x = %s AND i.y = %s
                   ORDER BY i.id FOR UPDATE OF i""", (partida_id, x, y))
    no_tile = [dict(r) for r in cur.fetchall()]
    if not no_tile:
        return [], []
    garantir_kit(cur, jogador_id)
    coletas, cheios = [], []
    for item in no_tile:
        tocados, resto = _guardar_do_chao(cur, partida_id, jogador_id, item)
        for guardado in itens(cur, "i.id = ANY(%s)", (tocados,)):
            coletas.append({"item": guardado, "carta": item["nome"], "x": x, "y": y})
        if resto:
            cheios.append(item["id"])
    restantes = [_item_chao(r) for r in chao_da_partida(cur, partida_id) if r["id"] in cheios]
    return coletas, restantes


def pegar(partida_id: int, jogador_id: int, item_id: int, x: Optional[int] = None, y: Optional[int] = None,
          rotacao: int = 0) -> Optional[dict]:
    """Pega um item do chão do próprio tile: no lugar escolhido (canto x, y e rotação) ou no 1º
    espaço livre em qualquer rotação. Se não coube nada, devolve o `ItemChao` (a sala manda
    `mochila_cheia` só para quem pediu)."""
    rotacao = rotacao_valida(rotacao)
    with _traduzir(), transacao() as cur:
        eu = _participante(cur, partida_id, jogador_id)
        cur.execute("""SELECT i.*, c.empilha, c.nome, c.forma FROM item i JOIN carta c ON c.id = i.carta_id
                       WHERE i.id = %s AND i.partida_id = %s AND i.local = 'CHAO' FOR UPDATE OF i""",
                    (item_id, partida_id))
        item = cur.fetchone()
        # a mesma resposta para "sumiu" e "está longe": senão o id de um item na névoa (PvPvE)
        # diria se um rival já pegou o loot
        if not item or (item["x"], item["y"]) != (eu["x"], eu["y"]):
            raise RegraErro("Ande até o item para pegá-lo (ele precisa estar no seu tile).")
        garantir_kit(cur, jogador_id)
        item = dict(item)
        if x is not None and y is not None:
            _colocar(cur, jogador_id, item, x, y, rotacao)
            return None
        _, resto = _guardar_do_chao(cur, partida_id, jogador_id, item)
        if resto < item["quantidade"]:
            return None
        return next((_item_chao(r) for r in chao_da_partida(cur, partida_id) if r["id"] == item["id"]), None)


def passar(partida_id: int, jogador_id: int, item_id: int, para: int, quantidade: Optional[int] = None) -> dict:
    """Entrega unidades de uma pilha a um aliado vizinho (padrão: a pilha inteira; menos que isso
    divide a pilha). Custa 1 ação e precisa caber na mochila dele: senão nada muda."""
    if para == jogador_id:
        raise RegraErro("Escolha um aliado.")
    with transacao() as cur:
        eu = _participante(cur, partida_id, jogador_id)
        if eu["acoes"] < 1:
            raise RegraErro("RN16: você já usou as 2 ações desta rodada")
        cur.execute("""SELECT pa.x, pa.y, pa.vida, pa.grupo, pa.resultado, j.apelido
                       FROM participacao pa JOIN jogador j ON j.usuario_id = pa.jogador_id
                       WHERE pa.partida_id = %s AND pa.jogador_id = %s""", (partida_id, para))
        aliado = cur.fetchone()
        # rival (outro grupo, no PvPvE) ou quem não está na partida: a resposta de quem está longe,
        # sem dizer se ele está de pé (o id de qualquer jogador sai do lobby e do perfil)
        if not aliado or aliado["grupo"] != eu["grupo"]:
            raise RegraErro(LONGE_PARA_PASSAR)
        if aliado["vida"] == 0 or aliado["resultado"] != "EM_JOGO":
            raise RegraErro("Esse aliado não pode receber itens.")
        if abs(aliado["x"] - eu["x"]) + abs(aliado["y"] - eu["y"]) != 1:
            raise RegraErro(LONGE_PARA_PASSAR)
        item = _item_do_jogador(cur, jogador_id, item_id, LOCAIS_NA_PARTIDA)
        unidades = item["quantidade"] if quantidade is None else quantidade
        if not 1 <= unidades <= item["quantidade"]:
            raise RegraErro(f"Escolha de 1 a {item['quantidade']} {item['nome']} para passar.")
        garantir_kit(cur, para)
        # o que ele recebe é loot em risco desta partida (como antes: a pilha passada fica em risco)
        _, resto = guardar(cur, para, item["carta_id"], unidades, partida_id, item["nivel"])
        if resto:
            raise RegraErro(f"Não cabe na mochila de {aliado['apelido']}: abra espaço ou passe menos.")
        _gastar(cur, item, unidades)
        cur.execute("UPDATE participacao SET acoes = acoes - 1 WHERE partida_id = %s AND jogador_id = %s",
                    (partida_id, jogador_id))
        return {"de": jogador_id, "para": para, "carta": item["nome"], "quantidade": unidades}
