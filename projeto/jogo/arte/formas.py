"""Formas dos itens da v3 (poliminós da mochila) e o catálogo de ícones com a forma de cada um.

Notação (ARQUITETURA_V3.md, seção 2): linhas de cima para baixo separadas por '/', '#' = célula
ocupada, '.' = vazia, na rotação 0. O ícone tem 16 px por célula da caixa da forma; as células '.'
ficam transparentes.

O catálogo abaixo é escrito à mão (fica legível e serve de índice para o pacote de conteúdo), mas
`conferir_catalogo()` o confronta com o contrato (formas, nomes e raridades dos 48–75) e com
servidor/sql/12_itens.sql (ícones e raridades dos 1–47): se alguém mudar uma forma no contrato,
o script de arte falha alto em vez de gerar um ícone que não encaixa.
"""
from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass

AQUI = os.path.dirname(os.path.abspath(__file__))
JOGO = os.path.dirname(AQUI)
CONTRATO = os.path.join(JOGO, "ARQUITETURA_V3.md")
SQL_ITENS = os.path.join(JOGO, "servidor", "sql", "12_itens.sql")
CELULA = 16


@dataclass(frozen=True)
class Item:
    id: int
    nome: str
    icone: str
    raridade: str
    forma: str


# id, nome, ícone (1–47: o já usado; 48–75: nome sem acento), raridade, forma (rotação 0)
CATALOGO = [Item(*linha) for linha in (
    (1, "Lança de Gelo", "pergaminho_gelo", "INCOMUM", "#"),
    (2, "Bola de Fogo", "pergaminho_fogo", "RARO", "#"),
    (3, "Golpe de Espada", "espada", "COMUM", "#/#/#"),
    (4, "Flecha Certeira", "flecha_certeira", "INCOMUM", "#"),
    (5, "Martelo Sísmico", "martelo", "RARO", "###/.#."),
    (6, "Raio", "pergaminho_raio", "RARO", "#"),
    (7, "Adaga Rápida", "adaga", "COMUM", "#/#"),
    (8, "Chuva de Pedras", "pergaminho_pedras", "INCOMUM", "#"),
    (9, "Sopro Gélido", "pergaminho_vento", "RARO", "#"),
    (10, "Lâmina Sombria", "lamina_sombria", "EPICO", "#./##/#."),
    (11, "Escudo de Carvalho", "escudo_carvalho", "COMUM", "##/##"),
    (12, "Muralha de Pedra", "pergaminho_muralha", "INCOMUM", "#"),
    (13, "Barreira Arcana", "pergaminho_barreira", "RARO", "#"),
    (14, "Armadura de Ferro", "armadura", "RARO", "##/##/##"),
    (15, "Manto de Névoa", "manto", "INCOMUM", "#/#"),
    (16, "Égide", "egide", "LENDARIO", ".#./###/.#."),
    (17, "Poção de Vida", "pocao_vida", "INCOMUM", "#/#"),
    (18, "Bênção", "pergaminho_bencao", "INCOMUM", "#"),
    (19, "Chá", "cha", "COMUM", "#"),
    (20, "Orvalho", "orvalho", "INCOMUM", "#"),
    (21, "Elixir", "elixir", "LENDARIO", "##/#."),
    (22, "Canto Revigorante", "pergaminho_canto", "RARO", "#"),
    (23, "Arco Curto", "arco_curto", "COMUM", "#/#/#"),
    (24, "Flecha", "flecha", "COMUM", "#"),
    (25, "Flecha de Fogo", "flecha_fogo", "INCOMUM", "#"),
    (26, "Flecha de Gelo", "flecha_gelo", "INCOMUM", "#"),
    (27, "Besta", "besta", "RARO", "###/.#."),
    (28, "Virote", "virote", "COMUM", "#"),
    (29, "Cajado Arcano", "cajado", "RARO", "#/#/#/#"),
    (30, "Cristal de Mana", "cristal_mana", "INCOMUM", "#"),
    (31, "Lança", "lanca", "INCOMUM", "#/#/#/#"),
    (32, "Machado de Guerra", "machado", "RARO", "#./##"),
    (33, "Escudo Torre", "escudo_torre", "EPICO", "##/##/##"),
    (34, "Lâmina do Rei", "lamina_rei", "LENDARIO", "###/.#./.#."),
    (35, "Erva Verde", "erva_verde", "COMUM", "#"),
    (36, "Erva Vermelha", "erva_vermelha", "INCOMUM", "#"),
    (37, "Mistura Verde", "mistura_verde", "INCOMUM", "#"),
    (38, "Mistura Vermelha", "mistura_vermelha", "RARO", "#"),
    (39, "Bomba", "bomba", "INCOMUM", "#"),
    (40, "Pólvora", "polvora", "COMUM", "#"),
    (41, "Antídoto", "antidoto", "INCOMUM", "#"),
    (42, "Poção Grande", "pocao_grande", "RARO", "#/#"),
    (43, "Garra do Dragão", "garra_dragao", "LENDARIO", "#.#/###"),
    (44, "Moedas Antigas", "moedas", "COMUM", "#"),
    (45, "Rubi", "rubi", "RARO", "#"),
    (46, "Cálice de Ouro", "calice", "EPICO", "###/.#."),
    (47, "Coroa do Rei Goblin", "coroa_goblin", "LENDARIO", "#.#/###"),
    (48, "Mangual", "mangual", "INCOMUM", "#./##/.#"),
    (49, "Chicote", "chicote", "COMUM", "##/.#"),
    (50, "Foice", "foice", "RARO", "##/#./#."),
    (51, "Arco Longo", "arco_longo", "RARO", "#/#/#/#"),
    (52, "Adagas de Arremesso", "adagas_de_arremesso", "INCOMUM", "#"),
    (53, "Tridente", "tridente", "EPICO", "#.#/###/.#."),
    (54, "Maça Estrela", "maca_estrela", "INCOMUM", "##/.#"),
    (55, "Pergaminho de Teleporte", "pergaminho_de_teleporte", "RARO", "#"),
    (56, "Pergaminho de Raízes", "pergaminho_de_raizes", "INCOMUM", "#"),
    (57, "Pergaminho do Lobo Espiritual", "pergaminho_do_lobo_espiritual", "EPICO", "#/#"),
    (58, "Pergaminho do Tremor", "pergaminho_do_tremor", "INCOMUM", "#"),
    (59, "Pergaminho de Ressurgir", "pergaminho_de_ressurgir", "EPICO", "#/#"),
    (60, "Pergaminho de Revelar", "pergaminho_de_revelar", "COMUM", "#"),
    (61, "Bomba de Fumaça", "bomba_de_fumaca", "INCOMUM", "#"),
    (62, "Pergaminho do Espelho", "pergaminho_do_espelho", "RARO", "#"),
    (63, "Poção de Velocidade", "pocao_de_velocidade", "INCOMUM", "#/#"),
    (64, "Poção de Força", "pocao_de_forca", "RARO", "#/#"),
    (65, "Óleo de Fogo", "oleo_de_fogo", "INCOMUM", "#"),
    (66, "Veneno de Aranha", "veneno_de_aranha", "COMUM", "#"),
    (67, "Flecha Venenosa", "flecha_venenosa", "INCOMUM", "#"),
    (68, "Amuleto do Vento", "amuleto_do_vento", "RARO", "#"),
    (69, "Anel da Vida", "anel_da_vida", "RARO", "#"),
    (70, "Amuleto do Curandeiro", "amuleto_do_curandeiro", "INCOMUM", "#"),
    (71, "Pedra do Caçador", "pedra_do_cacador", "EPICO", "##/.#"),
    (72, "Talismã da Sorte", "talisma_da_sorte", "LENDARIO", "#.#/.#."),
    (73, "Ídolo de Jade", "idolo_de_jade", "RARO", "#/#"),
    (74, "Tapeçaria Antiga", "tapecaria_antiga", "EPICO", "####"),
    (75, "Ovo de Dragão", "ovo_de_dragao", "LENDARIO", "##/##"),
)]
POR_ICONE = {it.icone: it for it in CATALOGO}


# ---------------------------------------------------------------- geometria da forma
def linhas(forma: str) -> list[str]:
    partes = forma.split("/")
    assert partes and all(partes) and len({len(p) for p in partes}) == 1, f"forma torta: {forma!r}"
    assert set("".join(partes)) <= {"#", "."}, f"forma com caractere estranho: {forma!r}"
    return partes


def caixa(forma: str) -> tuple[int, int]:
    """(largura, altura) da caixa da forma, em células."""
    ls = linhas(forma)
    return len(ls[0]), len(ls)


def celulas(forma: str) -> set[tuple[int, int]]:
    """Células ocupadas (coluna, linha)."""
    return {(x, y) for y, linha in enumerate(linhas(forma)) for x, ch in enumerate(linha) if ch == "#"}


def tamanho_px(forma: str) -> tuple[int, int]:
    largura, altura = caixa(forma)
    return largura * CELULA, altura * CELULA


def mascara(forma: str) -> set[tuple[int, int]]:
    """Pixels onde o desenho pode pintar: dentro das células '#', com 1 px de folga de tudo que
    não é '#' (células vazias e borda da imagem) — é ali que entra o contorno roxo."""
    ocupadas = celulas(forma)
    w, h = tamanho_px(forma)

    def livre(x: int, y: int) -> bool:
        return 0 <= x < w and 0 <= y < h and (x // CELULA, y // CELULA) in ocupadas

    return {(x, y) for y in range(h) for x in range(w)
            if all(livre(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1))}


def forma_da_imagem(img) -> str:
    """Lê a forma de volta de um ícone: célula com algum pixel opaco vira '#'."""
    w, h = img.size
    alfa = img.getchannel("A")
    saida = []
    for cy in range(h // CELULA):
        linha = ""
        for cx in range(w // CELULA):
            bloco = alfa.crop((cx * CELULA, cy * CELULA, (cx + 1) * CELULA, (cy + 1) * CELULA))
            linha += "#" if bloco.getbbox() else "."
        saida.append(linha)
    return "/".join(saida)


def cobertura(img, cx: int, cy: int) -> float:
    """Fração de pixels opacos da célula (cx, cy)."""
    bloco = img.getchannel("A").crop((cx * CELULA, cy * CELULA, (cx + 1) * CELULA, (cy + 1) * CELULA))
    return sum(1 for a in bloco.getdata() if a) / (CELULA * CELULA)


# ---------------------------------------------------------------- conferência com o contrato
def nome_para_icone(nome: str) -> str:
    """'Pergaminho de Raízes' → 'pergaminho_de_raizes' (regra dos ícones novos, seção 6)."""
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", sem_acento.lower()).strip("_")


def _ids(celula: str) -> list[int]:
    ids = []
    for parte in re.split(r"[,/]", celula):
        parte = parte.strip()
        if "–" in parte or "-" in parte:
            a, b = re.split(r"[–-]", parte)
            ids += list(range(int(a), int(b) + 1))
        elif parte:
            ids.append(int(parte))
    return ids


def formas_do_contrato(caminho: str = CONTRATO) -> dict[int, dict]:
    """{id: {forma, nome?, raridade?}} lido das tabelas da seção 5 do contrato."""
    saida: dict[int, dict] = {}
    cabecalho: list[str] = []
    with open(caminho, encoding="utf-8") as f:
        for linha in f:
            if not linha.startswith("|"):
                cabecalho = []
                continue
            cols = [c.strip() for c in linha.strip().strip("|").split("|")]
            if cols and cols[0] == "id":
                cabecalho = cols
                continue
            if "Forma" not in cabecalho or not re.fullmatch(r"\d[\d\s,/–-]*", cols[0]):
                continue
            ids = _ids(cols[0])
            formas = re.findall(r"`([#./]+)`", cols[cabecalho.index("Forma")])
            assert len(formas) in (1, len(ids)), f"linha do contrato ambígua: {linha!r}"
            for i, id_ in enumerate(ids):
                info = {"forma": formas[0] if len(formas) == 1 else formas[i]}
                if len(ids) == 1:
                    info["nome"] = cols[cabecalho.index("Nome")]
                    info["raridade"] = cols[cabecalho.index("Raridade")]
                saida[id_] = info
    return saida


def icones_do_sql(caminho: str = SQL_ITENS) -> dict[int, tuple[str, str]]:
    """{id: (raridade, icone)} do INSERT INTO _catalogo de 12_itens.sql (itens 1–47)."""
    with open(caminho, encoding="utf-8") as f:
        texto = f.read()
    padrao = re.compile(r"\(\s*(\d+),\s*'\w+',\s*\d+,\s*\d+,\s*\d+,\s*(?:NULL|'\w+'),\s*'(\w+)',\s*'(\w+)'")
    return {int(i): (rar, ico) for i, rar, ico in padrao.findall(texto)}


def conferir_catalogo() -> None:
    """Falha alto se o catálogo da arte divergir do contrato ou do banco."""
    ids = [it.id for it in CATALOGO]
    assert ids == list(range(1, 76)), "o catálogo precisa ter os ids 1–75 em ordem"
    assert len(POR_ICONE) == len(CATALOGO), "ícone repetido no catálogo"
    contrato = formas_do_contrato()
    sql = icones_do_sql()
    for it in CATALOGO:
        celulas(it.forma)                                    # forma bem formada
        assert it.id in contrato, f"id {it.id} não aparece nas tabelas do contrato"
        assert contrato[it.id]["forma"] == it.forma, (it.id, it.forma, contrato[it.id]["forma"])
        if it.id <= 47:
            assert sql[it.id][1] == it.icone, (it.id, it.icone, sql[it.id])
        else:
            assert contrato[it.id]["nome"] == it.nome, (it.id, it.nome, contrato[it.id]["nome"])
            assert nome_para_icone(it.nome) == it.icone, (it.id, it.icone)
            assert contrato[it.id]["raridade"] == it.raridade, (it.id, it.raridade)


if __name__ == "__main__":
    conferir_catalogo()
    print(f"ok: {len(CATALOGO)} formas conferem com o contrato e com 12_itens.sql")
