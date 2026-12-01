"""Gerador dos ícones de item da v3: cada ícone tem o FORMATO DA PEÇA na mochila (formas.py).

- 16 px por célula da caixa da forma; células '.' ficam transparentes (a máscara impede o pincel
  de pintar fora das células '#', com 1 px de folga para o contorno roxo do pack).
- Só as 33 cores do pack, alfa 0 ou 255.
- A raridade aparece também sem cor: RARO ganha 1 brilho, ÉPICO 2, LENDÁRIO 3 (dentro da forma).
- Verificação embutida: tamanho = caixa × 16, forma lida de volta da imagem = forma do contrato,
  toda célula '#' com desenho de verdade (cobertura mínima) e catálogo = contrato = 12_itens.sql.

Saídas: cliente/public/assets/itens/<icone>.png (75 ícones), arte/icones_v3.json (índice para o
pacote de conteúdo) e a prancha arte/prancha_v3_itens.png.
Uso: python itens_v3.py   (reexecutável)
"""
from __future__ import annotations

import json
import os
import sys

from PIL import Image, ImageDraw

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import formas  # noqa: E402
import itens as i1  # noqa: E402
import itens_armas as ia  # noqa: E402
import itens_magia as im  # noqa: E402
from itens import C, DESTINO, PALETA, RARIDADE_BRILHOS, Tela, brilho  # noqa: E402
from pixel import contornar  # noqa: E402

COBERTURA_MINIMA = 0.15      # toda célula '#' precisa de desenho, não só de um respingo de contorno


def _f(fn, *args):
    return lambda t: fn(t, *args)


# icone → função de desenho (recebe a TelaForma já do tamanho da caixa)
DESENHOS = {
    "pergaminho_gelo": _f(i1.pergaminho, "gelo"),
    "pergaminho_fogo": _f(i1.pergaminho, "fogo"),
    "espada": i1.espada,
    "flecha_certeira": _f(i1.feixe, i1._ponta_ouro, C["lima"]),
    "martelo": ia.martelo,
    "pergaminho_raio": _f(i1.pergaminho, "raio"),
    "adaga": i1.adaga,
    "pergaminho_pedras": _f(i1.pergaminho, "pedras"),
    "pergaminho_vento": _f(i1.pergaminho, "vento"),
    "lamina_sombria": ia.lamina_sombria,
    "escudo_carvalho": i1.escudo_carvalho,
    "pergaminho_muralha": _f(i1.pergaminho, "muralha"),
    "pergaminho_barreira": _f(i1.pergaminho, "barreira"),
    "armadura": i1.armadura,
    "manto": i1.manto,
    "egide": ia.egide,
    "pocao_vida": i1.pocao_vida,
    "pergaminho_bencao": _f(i1.pergaminho, "bencao"),
    "cha": i1.cha,
    "orvalho": i1.orvalho,
    "elixir": im.elixir,
    "pergaminho_canto": _f(i1.pergaminho, "canto"),
    "arco_curto": i1.arco_curto,
    "flecha": _f(i1.feixe, i1._ponta_aco, C["branco"]),
    "flecha_fogo": _f(i1.feixe, i1._ponta_fogo, C["laranja"]),
    "flecha_gelo": _f(i1.feixe, i1._ponta_gelo, C["azul_cl"]),
    "besta": ia.besta,
    "virote": _f(i1.feixe, i1._ponta_virote, C["cinza"], C["aco"], True, True),
    "cajado": ia.cajado,
    "cristal_mana": i1.cristal_mana,
    "lanca": ia.lanca,
    "machado": ia.machado,
    "escudo_torre": i1.escudo_torre,
    "lamina_rei": ia.lamina_rei,
    "erva_verde": _f(i1.erva, i1.VERDE),
    "erva_vermelha": _f(i1.erva, (C["vinho"], C["carmim"], C["salmao"], C["creme"])),
    "mistura_verde": _f(i1.mistura, i1.VERDE, C["verde_cl"]),
    "mistura_vermelha": _f(i1.mistura, i1.VERMELHO, C["carmim"]),
    "bomba": i1.bomba,
    "polvora": i1.polvora,
    "antidoto": i1.antidoto,
    "pocao_grande": i1.pocao_grande,
    "garra_dragao": ia.garra_dragao,
    "moedas": i1.moedas,
    "rubi": i1.rubi,
    "calice": im.calice,
    "coroa_goblin": im.coroa_goblin,
    "mangual": ia.mangual,
    "chicote": ia.chicote,
    "foice": ia.foice,
    "arco_longo": ia.arco_longo,
    "adagas_de_arremesso": ia.adagas_de_arremesso,
    "tridente": ia.tridente,
    "maca_estrela": ia.maca_estrela,
    "pergaminho_de_teleporte": _f(im.pergaminho_v3, "teleporte"),
    "pergaminho_de_raizes": _f(im.pergaminho_v3, "raizes"),
    "pergaminho_do_lobo_espiritual": im.pergaminho_lobo,
    "pergaminho_do_tremor": _f(im.pergaminho_v3, "tremor"),
    "pergaminho_de_ressurgir": im.pergaminho_ressurgir,
    "pergaminho_de_revelar": _f(im.pergaminho_v3, "revelar"),
    "bomba_de_fumaca": im.bomba_fumaca,
    "pergaminho_do_espelho": _f(im.pergaminho_v3, "espelho"),
    "pocao_de_velocidade": im.pocao_velocidade,
    "pocao_de_forca": im.pocao_forca,
    "oleo_de_fogo": im.oleo_fogo,
    "veneno_de_aranha": im.veneno_aranha,
    "flecha_venenosa": _f(i1.feixe, im.ponta_veneno, C["verde_cl"]),
    "amuleto_do_vento": im.amuleto_vento,
    "anel_da_vida": im.anel_vida,
    "amuleto_do_curandeiro": im.amuleto_curandeiro,
    "pedra_do_cacador": im.pedra_cacador,
    "talisma_da_sorte": im.talisma_sorte,
    "idolo_de_jade": im.idolo_jade,
    "tapecaria_antiga": im.tapecaria,
    "ovo_de_dragao": im.ovo_dragao,
}


# ---------------------------------------------------------------- tela com a máscara da forma
class TelaForma(Tela):
    """Tela do tamanho da caixa da forma que só aceita pixels dentro da máscara (formas.mascara)."""

    def __init__(self, forma: str):
        super().__init__(*formas.tamanho_px(forma))
        self.forma = forma
        self.mascara = formas.mascara(forma)

    def p(self, x, y, cor, alfa: int = 255) -> None:
        x, y = int(round(x)), int(round(y))
        if (x, y) in self.mascara:
            super().p(x, y, cor, alfa)


def _candidatos_brilho(t: TelaForma) -> list[tuple[int, int]]:
    """Cantos de cada célula ocupada, dos mais afastados do centro da peça para dentro."""
    cels = formas.celulas(t.forma)
    cx = sum(x for x, _ in cels) / len(cels) * 16 + 8
    cy = sum(y for _, y in cels) / len(cels) * 16 + 8
    pontos = [(x * 16 + dx, y * 16 + dy) for x, y in sorted(cels, key=lambda c: (c[1], c[0]))
              for dx, dy in ((3, 3), (12, 3), (3, 12), (12, 12), (8, 3), (3, 8), (12, 8), (8, 12))]
    return sorted(pontos, key=lambda p: -((p[0] - cx) ** 2 + (p[1] - cy) ** 2))


def por_brilhos(t: TelaForma, n: int) -> int:
    """Põe até n estrelinhas em cantos vazios da forma, afastadas entre si; devolve quantas pôs."""
    postos: list[tuple[int, int]] = []
    for x, y in _candidatos_brilho(t):
        if len(postos) == n:
            break
        janela = [(x + dx, y + dy) for dx in range(-2, 3) for dy in range(-2, 3)]
        if not all(p in t.mascara and not t.opaco(*p) for p in janela):
            continue
        if any(abs(x - a) + abs(y - b) < 10 for a, b in postos):
            continue
        brilho(t, x, y)
        postos.append((x, y))
    return len(postos)


def gerar(item: formas.Item) -> Image.Image:
    t = TelaForma(item.forma)
    DESENHOS[item.icone](t)
    img = contornar(t.img)
    for x in range(img.width):                               # o contorno não vaza para células '.'
        for y in range(img.height):
            if (x // 16, y // 16) not in formas.celulas(item.forma):
                img.putpixel((x, y), (0, 0, 0, 0))
    t.img, t.px = img, img.load()
    por_brilhos(t, RARIDADE_BRILHOS[item.raridade])
    return t.img


def verificar(item: formas.Item, img: Image.Image) -> None:
    """Formato do contrato, forma lida de volta, cobertura por célula e paleta do pack."""
    assert img.size == formas.tamanho_px(item.forma), (item.icone, img.size)
    lida = formas.forma_da_imagem(img)
    assert lida == item.forma, f"{item.icone}: forma desenhada {lida!r} ≠ contrato {item.forma!r}"
    for cx, cy in formas.celulas(item.forma):
        cob = formas.cobertura(img, cx, cy)
        assert cob >= COBERTURA_MINIMA, f"{item.icone}: célula {(cx, cy)} quase vazia ({cob:.0%})"
    for r, g, b, a in img.getdata():
        if a:
            assert a == 255 and (r, g, b) in PALETA, (item.icone, (r, g, b, a))


# ---------------------------------------------------------------- prancha de revisão
COR_RARIDADE = {"COMUM": (169, 165, 196), "INCOMUM": C["verde"], "RARO": C["azul"],
                "EPICO": (180, 95, 232), "LENDARIO": C["ouro"]}
FUNDO, CELULA_ESC, GRADE = (29, 27, 44, 255), (42, 39, 64, 255), (58, 54, 86, 255)


def peca_na_grade(item: formas.Item, img: Image.Image, fator: int) -> Image.Image:
    """O ícone sobre as células da mochila que ele ocupa, ampliado, com a borda da raridade."""
    w, h = img.size
    base = Image.new("RGBA", (w * fator, h * fator))
    d = ImageDraw.Draw(base)
    passo = 16 * fator
    for cx, cy in formas.celulas(item.forma):
        d.rectangle((cx * passo, cy * passo, (cx + 1) * passo - 1, (cy + 1) * passo - 1), fill=CELULA_ESC,
                    outline=GRADE)
    base.alpha_composite(img.resize((w * fator, h * fator), Image.NEAREST))
    cor = COR_RARIDADE[item.raridade]
    for cx, cy in formas.celulas(item.forma):                # borda só no perímetro da peça
        x0, y0, x1, y1 = cx * passo, cy * passo, (cx + 1) * passo - 1, (cy + 1) * passo - 1
        ocup = formas.celulas(item.forma)
        if (cx, cy - 1) not in ocup:
            d.line((x0, y0, x1, y0), fill=cor, width=2)
        if (cx, cy + 1) not in ocup:
            d.line((x0, y1 - 1, x1, y1 - 1), fill=cor, width=2)
        if (cx - 1, cy) not in ocup:
            d.line((x0, y0, x0, y1), fill=cor, width=2)
        if (cx + 1, cy) not in ocup:
            d.line((x1 - 1, y0, x1 - 1, y1), fill=cor, width=2)
    return base


def prancha(imagens: dict[str, Image.Image], fator: int = 4, largura: int = 1880) -> Image.Image:
    """Todos os ícones em ordem de id, cada um na sua forma de mochila, com o tamanho real ao lado."""
    blocos = []
    for item in formas.CATALOGO:
        img = imagens[item.icone]
        grande = peca_na_grade(item, img, fator)
        blocos.append((item, img, grande, max(grande.width + img.width + 14, 150), grande.height + 34))
    x, y, alto, posicoes = 16, 16, 0, []
    for bloco in blocos:
        if x + bloco[3] > largura:
            x, y, alto = 16, y + alto + 12, 0
        posicoes.append((x, y))
        x, alto = x + bloco[3] + 16, max(alto, bloco[4])
    folha = Image.new("RGBA", (largura, y + alto + 16), FUNDO)
    d = ImageDraw.Draw(folha)
    for (item, img, grande, _, _), (x, y) in zip(blocos, posicoes):
        folha.alpha_composite(grande, (x, y))
        folha.alpha_composite(img, (x + grande.width + 8, y))
        d.text((x, y + grande.height + 4), f"{item.id} {item.icone}", fill=(240, 238, 248, 255))
        d.text((x, y + grande.height + 17), f"{item.forma}  {item.raridade.lower()}",
               fill=(169, 165, 196, 255))
    return folha


# Mochila de exemplo (8×6): confere se as peças irregulares se leem juntas, em escala de jogo.
EXEMPLO = [("martelo", 0, 0), ("machado", 3, 0), ("adagas_de_arremesso", 4, 0), ("pocao_vida", 5, 0),
           ("rubi", 6, 0), ("bomba", 7, 0), ("anel_da_vida", 0, 1), ("moedas", 2, 1), ("chicote", 6, 1),
           ("coroa_goblin", 0, 2), ("lamina_rei", 3, 2), ("pedra_do_cacador", 5, 3), ("espada", 7, 3),
           ("ovo_de_dragao", 0, 4), ("tapecaria_antiga", 2, 5)]


def mochila_exemplo(imagens: dict[str, Image.Image], fator: int = 3) -> Image.Image:
    colunas, linhas = 8, 6
    passo = 16 * fator
    folha = Image.new("RGBA", (colunas * passo, linhas * passo), FUNDO)
    d = ImageDraw.Draw(folha)
    for cx in range(colunas):
        for cy in range(linhas):
            d.rectangle((cx * passo, cy * passo, (cx + 1) * passo - 1, (cy + 1) * passo - 1), fill=CELULA_ESC,
                        outline=GRADE)
    ocupadas: set[tuple[int, int]] = set()
    for icone, x, y in EXEMPLO:
        item = formas.POR_ICONE[icone]
        cels = {(x + a, y + b) for a, b in formas.celulas(item.forma)}
        assert not cels & ocupadas and all(0 <= a < colunas and 0 <= b < linhas for a, b in cels), icone
        ocupadas |= cels
        img = imagens[icone]
        folha.alpha_composite(img.resize((img.width * fator, img.height * fator), Image.NEAREST),
                              (x * passo, y * passo))
    return folha


def main() -> None:
    formas.conferir_catalogo()
    assert set(DESENHOS) == set(formas.POR_ICONE), set(DESENHOS) ^ set(formas.POR_ICONE)
    os.makedirs(DESTINO, exist_ok=True)
    imagens, erros = {}, []
    for item in formas.CATALOGO:
        img = gerar(item)
        try:
            verificar(item, img)
        except AssertionError as e:                          # junta tudo: a prancha sai mesmo assim
            erros.append(str(e))
        img.save(os.path.join(DESTINO, f"{item.icone}.png"))
        imagens[item.icone] = img
    indice = [{"id": it.id, "nome": it.nome, "icone": it.icone, "raridade": it.raridade, "forma": it.forma,
               "largura": formas.caixa(it.forma)[0], "altura": formas.caixa(it.forma)[1]}
              for it in formas.CATALOGO]
    with open(os.path.join(AQUI, "icones_v3.json"), "w", encoding="utf-8") as f:
        json.dump(indice, f, ensure_ascii=False, indent=1)
        f.write("\n")
    folha = prancha(imagens)
    exemplo = mochila_exemplo(imagens)
    final = Image.new("RGBA", (folha.width, folha.height + exemplo.height + 40), FUNDO)
    final.alpha_composite(folha)
    final.alpha_composite(exemplo, (16, folha.height + 24))
    ImageDraw.Draw(final).text((16, folha.height + 8), "mochila de exemplo (x3, como no jogo)",
                               fill=(240, 238, 248, 255))
    final.save(os.path.join(AQUI, "prancha_v3_itens.png"))
    assert not erros, "ícones fora do padrão:\n" + "\n".join(erros)
    print(f"ok: {len(imagens)} ícones em {DESTINO}")


if __name__ == "__main__":
    main()
