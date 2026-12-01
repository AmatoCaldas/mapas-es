"""Formas de Tetris na mochila (v3, pacote S2): parse, rotação, células e colisão. Puro (sem banco).

Notação (ARQUITETURA_V3.md, seção 2): linhas de cima para baixo separadas por `/`, `#` = célula
ocupada, `.` = vazia, na rotação 0. Ex.: L de 3 = `#./##`; T de 4 = `###/.#.`; I de 4 = `#/#/#/#`.
Rotação 0–3 = passos de 90° no sentido horário: a célula (x, y) numa caixa L×A vira (A−1−y, x) e a
caixa vira A×L. A posição (x, y) de um item na mochila é o canto de cima à esquerda da caixa JÁ
girada. O banco (sql/20_formas.sql, fn_forma_celulas) faz a mesma conta: os dois nunca discordam.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Iterable, Optional

Celula = tuple[int, int]
Grade = tuple[int, int]

ROTACOES = (0, 1, 2, 3)
LADO_MAXIMO = 4              # ck_carta_formato (20_formas.sql): cabe na menor mochila (4×3) em alguma rotação
_FORMATO = re.compile(r"^[#.]+(/[#.]+)*$")


# ------------------------------------------------------------------ forma
def validar(forma: str) -> None:
    """Recusa forma malformada: linhas do mesmo tamanho, ao menos um `#` e sem borda vazia
    (a forma já vem normalizada; senão a mesma peça teria duas escritas). Mesmas regras do
    fn_forma_valida do banco."""
    if not isinstance(forma, str) or len(forma) > 40 or not _FORMATO.match(forma):
        raise ValueError(f"forma inválida: {forma!r}")
    linhas = forma.split("/")
    if len({len(linha) for linha in linhas}) != 1:
        raise ValueError(f"forma com linhas de tamanhos diferentes: {forma!r}")
    colunas = ["".join(linha[i] for linha in linhas) for i in range(len(linhas[0]))]
    if any("#" not in borda for borda in (linhas[0], linhas[-1], colunas[0], colunas[-1])):
        raise ValueError(f"forma com borda vazia (não normalizada): {forma!r}")


@lru_cache(maxsize=512)                  # poucas formas no catálogo; o estado recalcula a cada envio
def celulas_da_forma(forma: str) -> frozenset[Celula]:
    """Células ocupadas na rotação 0."""
    validar(forma)
    return frozenset((x, y) for y, linha in enumerate(forma.split("/"))
                     for x, c in enumerate(linha) if c == "#")


def dimensoes(forma: str, rotacao: int = 0) -> tuple[int, int]:
    """Largura × altura da caixa da forma já girada (rotação ímpar troca as duas)."""
    linhas = forma.split("/")
    largura, altura = len(linhas[0]), len(linhas)
    return (altura, largura) if rotacao % 2 else (largura, altura)


def retangulo(largura: int, altura: int) -> str:
    """Forma cheia L×A (o formato da v2, antes das formas de Tetris)."""
    return "/".join(["#" * largura] * altura)


def para_texto(celulas: Iterable[Celula]) -> str:
    """Volta da lista de células para a notação (normalizada)."""
    normal = normalizar(celulas)
    largura = max(x for x, _ in normal) + 1
    altura = max(y for _, y in normal) + 1
    return "/".join("".join("#" if (x, y) in normal else "." for x in range(largura)) for y in range(altura))


# ------------------------------------------------------------------ rotação
def normalizar(celulas: Iterable[Celula]) -> frozenset[Celula]:
    """Encosta as células no canto (0, 0): menor x e menor y viram 0."""
    lista = list(celulas)
    if not lista:
        return frozenset()
    mx, my = min(x for x, _ in lista), min(y for _, y in lista)
    return frozenset((x - mx, y - my) for x, y in lista)


def girar_passo(celulas: Iterable[Celula], altura: int) -> frozenset[Celula]:
    """Um passo de 90° horário numa caixa de altura `altura`: (x, y) → (A−1−y, x)."""
    return frozenset((altura - 1 - y, x) for x, y in celulas)


@lru_cache(maxsize=2048)
def girar(forma: str, rotacao: int) -> frozenset[Celula]:
    """Células relativas (canto da caixa girada) da forma na rotação 0–3."""
    if rotacao not in ROTACOES:
        raise ValueError(f"rotação inválida: {rotacao!r}")
    celulas = celulas_da_forma(forma)
    largura, altura = dimensoes(forma)
    for _ in range(rotacao):
        celulas = girar_passo(celulas, altura)
        largura, altura = altura, largura
    return celulas


def rotacoes_distintas(forma: str) -> tuple[int, ...]:
    """Rotações que dão desenhos diferentes (quadrado: só 0; I: 0 e 1; L e T: as 4)."""
    vistas: set[frozenset[Celula]] = set()
    distintas = []
    for r in ROTACOES:
        desenho = girar(forma, r)
        if desenho not in vistas:
            vistas.add(desenho)
            distintas.append(r)
    return tuple(distintas)


def celulas_absolutas(forma: str, rotacao: int, x: int, y: int) -> frozenset[Celula]:
    """Células da mochila ocupadas pelo item com o canto da caixa em (x, y)."""
    return frozenset((x + cx, y + cy) for cx, cy in girar(forma, rotacao))


def tamanho(forma: str) -> int:
    """Quantas células a forma ocupa (o bolso seguro só aceita 1)."""
    return len(celulas_da_forma(forma))


# ------------------------------------------------------------------ colisão e encaixe
def dentro(grade: Grade, celulas: Iterable[Celula]) -> bool:
    """RN20: toda célula dentro da grade L×A da mochila."""
    return all(0 <= x < grade[0] and 0 <= y < grade[1] for x, y in celulas)


def colide(celulas: Iterable[Celula], ocupadas: Iterable[Celula]) -> bool:
    """RN19: alguma célula já é de outra peça."""
    return not frozenset(celulas).isdisjoint(ocupadas)


def cabe(grade: Grade, ocupadas: set[Celula], forma: str, rotacao: int, x: int, y: int) -> bool:
    celulas = celulas_absolutas(forma, rotacao, x, y)
    return dentro(grade, celulas) and not colide(celulas, ocupadas)


def encaixar(grade: Grade, ocupadas: set[Celula], forma: str,
             rotacoes: Optional[Iterable[int]] = None) -> Optional[tuple[int, int, int]]:
    """Primeiro lugar livre (x, y, rotação): cada rotação distinta em ordem (0 primeiro, para a peça
    ficar como foi desenhada) e, nela, linha a linha de cima para baixo. None = não cabe."""
    for r in (rotacoes if rotacoes is not None else rotacoes_distintas(forma)):
        largura, altura = dimensoes(forma, r)
        desenho = girar(forma, r)
        for y in range(grade[1] - altura + 1):
            for x in range(grade[0] - largura + 1):
                if all((x + cx, y + cy) not in ocupadas for cx, cy in desenho):
                    return x, y, r
    return None
