"""Monta o recorte público do MAPAS para a entrega da DCC061 (repositório mapas-es).

Copia só o que está em PERMITIDOS (lista explícita: o que não está aqui não sai), gera os anexos (PDFs,
trecho da regra RN13, diff da correção, saída da demonstração), marca os links para arquivos retirados e
varre tudo atrás de dado sensível. Se a varredura achar algo, o script falha e não há o que publicar.

Uso, na raiz do repositório completo (o destino é recriado; a pasta .git dele é preservada):
    .venv/bin/python engsoft/publico/montar.py [destino]       # padrão: ../mapas-es
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))
DESTINO = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(RAIZ, "..", "mapas-es"))

PERMITIDOS = [
    "engsoft",
    "projeto/jogo/docs/arquitetura",
    "projeto/jogo/docs/qualidade",
    "projeto/jogo/servidor",                 # o jogo: motor, migrações e testes
    "projeto/jogo/cliente",                  # o jogo: cliente Phaser + testes
    "projeto/jogo/arte",                     # catálogo de ícones lido pelos testes de itens
    "projeto/sql",                           # entregas 01–07 do curso (o migrar.py aplica antes das do jogo)
    "projeto/jogo/ARQUITETURA_V3.md",        # contrato de mensagens e rotas (ADR-0003, ADR-0007)
    ".github/workflows/ci.yml",              # o CI roda de verdade no recorte
]
SNAPSHOT_ANTES = "engsoft/demo/antes_v3"     # cliente/src da v3 publicada: a demo roda sem o histórico do Git

ANTES = "9ab1263"   # v3 publicada, antes da correção da erosão
CORRIGIDOS = ["projeto/jogo/cliente/src/jogo/pvpve/lobby.ts", "projeto/jogo/cliente/src/ui/progresso.ts"]
MIGRACAO = "projeto/jogo/servidor/sql/21_golpes.sql"

SENSIVEIS = {
    "empresa/infra": r"(?i)tremed|nck\.ia|publicar\.sh|DEPLOY\.md|\bssh\b",
    "e-mail pessoal": r"(?i)@(gmail|hotmail|outlook|yahoo)\.",
    "caminho local": r"/Users/|C:[\\/]Users|joaovitor|MacBook",
    "chave/token": r"BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}",
    "endereço IP": r"\b(?!127\.0\.0\.1\b|0\.0\.0\.0\b)(?:\d{1,3}\.){3}\d{1,3}\b",
}


def limpar_destino() -> None:
    os.makedirs(DESTINO, exist_ok=True)
    for nome in os.listdir(DESTINO):
        if nome == ".git":
            continue
        caminho = os.path.join(DESTINO, nome)
        shutil.rmtree(caminho) if os.path.isdir(caminho) else os.remove(caminho)


def copiar(relativo: str, destino_rel: str | None = None) -> None:
    """Copia um arquivo ou, para pasta, só o que está versionado (nada de node_modules, dist, .pgdata)."""
    if not os.path.exists(os.path.join(RAIZ, relativo)):
        sys.exit(f"falta na lista permitida: {relativo}")
    arquivos = [relativo] if os.path.isfile(os.path.join(RAIZ, relativo)) else rodar("git", "ls-files", "-z", "--", relativo).split("\0")
    for arq in (a for a in arquivos if a):
        alvo = os.path.join(DESTINO, (destino_rel or relativo) + arq[len(relativo):])
        os.makedirs(os.path.dirname(alvo), exist_ok=True)
        shutil.copy2(os.path.join(RAIZ, arq), alvo)


def snapshot_antes() -> None:
    """Extrai o cliente/src do commit ANTES para a demo comparar antes × depois sem precisar do histórico."""
    destino = os.path.join(DESTINO, SNAPSHOT_ANTES)
    os.makedirs(destino)
    tar = subprocess.run(["git", "archive", ANTES, "projeto/jogo/cliente/src"], cwd=RAIZ, check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "--strip-components=4", "-C", destino], input=tar, check=True)


def escrever(relativo: str, texto: str) -> None:
    alvo = os.path.join(DESTINO, relativo)
    os.makedirs(os.path.dirname(alvo), exist_ok=True)
    with open(alvo, "w", encoding="utf-8") as f:
        f.write(texto)


def rodar(*comando: str) -> str:
    return subprocess.run(comando, cwd=RAIZ, check=True, capture_output=True, text=True).stdout


def marcar_links_quebrados() -> None:
    """Link markdown para arquivo que não veio no recorte vira texto com a marca *(repositório completo)*."""
    link = re.compile(r"\[([^\]]+)\]\(([^)#\s]+)(#[^)]*)?\)")
    for pasta, _, arquivos in os.walk(DESTINO):
        if ".git" in pasta.split(os.sep):
            continue
        for nome in (a for a in arquivos if a.endswith(".md")):
            caminho = os.path.join(pasta, nome)
            with open(caminho, encoding="utf-8") as f:
                texto = f.read()

            def trocar(m: re.Match, pasta: str = pasta) -> str:
                alvo = m.group(2)
                if re.match(r"[a-z]+:", alvo):
                    return m.group(0)
                if os.path.exists(os.path.normpath(os.path.join(pasta, alvo))):
                    return f"[{m.group(1)}]({alvo}{m.group(3) or ''})"
                return f"{m.group(1)} *(repositório completo)*"

            with open(caminho, "w", encoding="utf-8") as f:
                f.write(link.sub(trocar, texto))


def textos_para_varrer():
    for pasta, _, arquivos in os.walk(DESTINO):
        if ".git" in pasta.split(os.sep):
            continue
        for nome in arquivos:
            caminho = os.path.join(pasta, nome)
            if nome.endswith(".pdf"):
                yield caminho, texto_do_pdf(caminho)
                continue
            try:
                with open(caminho, encoding="utf-8") as f:
                    yield caminho, f.read()
            except UnicodeDecodeError:
                continue   # imagem: não tem texto


def texto_do_pdf(caminho: str) -> str:
    import pypdfium2   # vem com o .venv do engsoft
    pdf = pypdfium2.PdfDocument(caminho)
    return "\n".join(pagina.get_textpage().get_text_range() for pagina in pdf)


def varrer() -> list[str]:
    achados = []
    for caminho, texto in textos_para_varrer():
        if os.path.basename(caminho) == "montar.py":
            continue   # este arquivo contém os próprios padrões
        for rotulo, padrao in SENSIVEIS.items():
            for m in re.finditer(padrao, texto):
                linha = texto.count("\n", 0, m.start()) + 1
                achados.append(f"{os.path.relpath(caminho, DESTINO)}:{linha}: {rotulo} → {m.group(0)!r}")
    return achados


def main() -> None:
    print("PDFs…");                    rodar(sys.executable, "engsoft/gerar.py")
    limpar_destino()
    for item in PERMITIDOS:
        copiar(item)
    shutil.copy2(os.path.join(AQUI, "testar_tudo.sh"), os.path.join(DESTINO, "testar_tudo.sh"))
    copia = os.path.join(DESTINO, "engsoft", "publico", "testar_tudo.sh")   # já está na raiz
    if os.path.exists(copia):
        os.remove(copia)
    snapshot_antes()
    shutil.copy2(os.path.join(AQUI, "LEIAME.md"), os.path.join(DESTINO, "README.md"))
    os.remove(os.path.join(DESTINO, "engsoft", "publico", "LEIAME.md"))   # já virou o README
    os.makedirs(os.path.join(DESTINO, "entrega"))
    for pdf in sorted(os.listdir(os.path.join(RAIZ, "engsoft", "saida"))):
        if pdf.endswith(".pdf"):
            shutil.copy2(os.path.join(RAIZ, "engsoft", "saida", pdf), os.path.join(DESTINO, "entrega", pdf))
    escrever("engsoft/demo/correcao.diff", rodar("git", "diff", ANTES, "--", *CORRIGIDOS))
    print("demonstração…");            escrever("engsoft/demo/saida_erosao.txt", rodar("bash", "engsoft/demo/erosao.sh"))
    escrever(".gitignore", "engsoft/saida/\n__pycache__/\n.DS_Store\nnode_modules/\ndist/\n.venv/\n.coverage\n.ruff_cache/\nprojeto/jogo/.pgdata/\nprojeto/jogo/.pgdata.log\n")
    marcar_links_quebrados()

    achados = varrer()
    if achados:
        print("\n".join(achados))
        sys.exit(f"\n{len(achados)} possível(is) dado(s) sensível(is): nada a publicar até resolver.")
    total = sum(1 for _ in textos_para_varrer())
    print(f"→ {DESTINO}: {total} arquivos de texto/PDF, varredura limpa")


if __name__ == "__main__":
    main()
