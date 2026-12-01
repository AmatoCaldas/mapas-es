"""Aplica no banco os scripts SQL que ainda faltam (curso 01–07 + migrações do jogo).

Uso:  python migrar.py          # conexão pelas variáveis PG* (mesmos padrões de motor/banco.py)

- Registra cada script aplicado na tabela mapas_migracao; rodar de novo não faz nada.
- Recusa rodar num banco que já tem tabelas mas não tem o registro (não mistura com dados alheios).
- Trava consultiva no PostgreSQL: dois containers subindo juntos não migram ao mesmo tempo.
- Script interrompido no meio fica marcado como não concluído. Os do jogo a partir do 11 são
  idempotentes e são reaplicados na próxima subida (a causa corrigida, o deploy segue); um do curso
  ou o 10 pela metade trava as próximas subidas com uma mensagem clara (não cabem numa transação só).
- Em produção (MAPAS_PRODUCAO=1) troca a senha pública das contas de teste da carga.
- Usa o psql (os scripts do curso são executados com ele desde a E2).
"""
from __future__ import annotations

import glob
import hashlib
import os
import re
import secrets
import subprocess
import sys

import bcrypt
import psycopg2

AQUI = os.path.dirname(os.path.abspath(__file__))
PROJETO = os.path.dirname(os.path.dirname(AQUI))
PSQL = os.environ.get("PSQL", "psql")
TRAVA = 20261003                     # identificador da trava consultiva (pg_advisory_lock)
# migrações do jogo reaplicáveis se interrompidas (IF NOT EXISTS, CREATE OR REPLACE...); o 10_jogo.sql
# (CREATE TABLE puro, da v1) não é
IDEMPOTENTE = re.compile(r"^jogo/servidor/sql/(1[1-9]|[2-9]\d)_[^/]+\.sql$")
SENHA_DA_CARGA = b"mapas2026"        # senha das contas @mapas.dev de 02_carga.sql (pública no relatório)


def scripts() -> list[str]:
    """Ordem de aplicação: entregas do curso (projeto/sql/0*.sql) e depois as do jogo."""
    return (sorted(glob.glob(os.path.join(PROJETO, "sql", "0*.sql")))
            + sorted(glob.glob(os.path.join(AQUI, "sql", "*.sql"))))


def _conexao_env() -> dict[str, str]:
    return {
        "PGHOST": os.environ.get("PGHOST", "localhost"),
        "PGPORT": os.environ.get("PGPORT", "5499"),
        "PGDATABASE": os.environ.get("PGDATABASE", "mapas_jogo"),
        "PGUSER": os.environ.get("PGUSER", "postgres"),
        "PGPASSWORD": os.environ.get("PGPASSWORD", ""),
    }


def _hash(arquivo: str) -> str:
    with open(arquivo, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _preparar(cur) -> set[str]:
    """Cria o registro na 1ª vez (só se o banco estiver vazio) e devolve o que já foi aplicado."""
    cur.execute("SELECT to_regclass('public.mapas_migracao') IS NOT NULL")
    if not cur.fetchone()[0]:
        cur.execute("SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")
        if cur.fetchone()[0]:
            raise SystemExit("O banco já tem tabelas e nenhum registro de migração: recusando rodar.")
        cur.execute("""CREATE TABLE mapas_migracao (
                           arquivo     text PRIMARY KEY,
                           sha256      text NOT NULL,
                           concluido   boolean NOT NULL DEFAULT false,
                           aplicado_em timestamptz NOT NULL DEFAULT now())""")
    cur.execute("SELECT arquivo FROM mapas_migracao WHERE NOT concluido")
    repetir = reaplicaveis([linha[0] for linha in cur.fetchall()])
    for nome in sorted(repetir):
        print(f"aviso: {nome} foi interrompido no meio; é idempotente e será reaplicado", flush=True)
    cur.execute("SELECT arquivo, sha256 FROM mapas_migracao WHERE concluido")
    aplicados = dict(cur.fetchall())
    for arquivo in scripts():
        nome = os.path.relpath(arquivo, PROJETO).replace(os.sep, "/")
        if nome in aplicados and aplicados[nome] != _hash(arquivo):
            print(f"aviso: {nome} mudou depois de aplicado (não é reaplicado)", flush=True)
    return set(aplicados)


def reaplicaveis(pela_metade: list[str]) -> set[str]:
    """Scripts marcados como não concluídos que podem rodar de novo: os do jogo a partir do 11 são
    idempotentes (IF NOT EXISTS, CREATE OR REPLACE, DROP ... IF EXISTS, ON CONFLICT). Um script do
    curso (projeto/sql/0*.sql) ou o 10_jogo.sql pela metade não é: aí só restaurando o banco."""
    ruins = [n for n in pela_metade if not IDEMPOTENTE.match(n)]
    if ruins:
        raise SystemExit(f"{ruins[0]} foi interrompido no meio da aplicação. Restaure o banco "
                         "(ou apague e recrie o banco vazio) antes de subir de novo.")
    return set(pela_metade)


def _aplicar(arquivo: str, env: dict[str, str]) -> None:
    r = subprocess.run([PSQL, "-X", "-q", "-v", "ON_ERROR_STOP=1", "-f", arquivo],
                       env={**os.environ, **env, "PGCLIENTENCODING": "UTF8"},
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise SystemExit(f"falhou em {os.path.basename(arquivo)}:\n{r.stderr.strip()}")


def migrar() -> int:
    """Aplica o que falta; devolve quantos scripts foram aplicados."""
    env = _conexao_env()
    conn = psycopg2.connect(host=env["PGHOST"], port=int(env["PGPORT"]), dbname=env["PGDATABASE"],
                            user=env["PGUSER"], password=env["PGPASSWORD"], connect_timeout=10)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(%s)", (TRAVA,))
            aplicados = _preparar(cur)
            novos = 0
            for arquivo in scripts():
                nome = os.path.relpath(arquivo, PROJETO).replace(os.sep, "/")
                if nome in aplicados:
                    continue
                print(f"aplicando {nome}...", flush=True)
                cur.execute("""INSERT INTO mapas_migracao (arquivo, sha256) VALUES (%s, %s)
                               ON CONFLICT (arquivo) DO UPDATE
                               SET sha256 = EXCLUDED.sha256, concluido = false, aplicado_em = now()""",
                            (nome, _hash(arquivo)))
                _aplicar(arquivo, env)
                cur.execute("UPDATE mapas_migracao SET concluido = true WHERE arquivo = %s", (nome,))
                novos += 1
            print(f"migrações em dia ({novos} aplicada(s) agora)", flush=True)
            if os.environ.get("MAPAS_PRODUCAO") == "1":
                _trancar_contas_da_carga(cur)
            return novos
    finally:
        conn.close()                 # fecha a sessão e libera a trava


def _trancar_contas_da_carga(cur) -> None:
    """Contas de teste da carga com a senha pública ganham uma senha aleatória que ninguém sabe.
    Idempotente: depois da 1ª vez não sobra hash que confira com a senha da carga."""
    cur.execute("SELECT DISTINCT senha_hash FROM usuario WHERE email LIKE %s", ("%@mapas.dev",))
    publicos = [h for (h,) in cur.fetchall() if bcrypt.checkpw(SENHA_DA_CARGA, h.encode("ascii"))]
    if not publicos:
        return
    novo = bcrypt.hashpw(secrets.token_urlsafe(32).encode(), bcrypt.gensalt(10)).decode("ascii")
    cur.execute("UPDATE usuario SET senha_hash = %s WHERE senha_hash = ANY(%s)", (novo, publicos))
    print(f"{cur.rowcount} conta(s) de teste da carga trancada(s)", flush=True)


if __name__ == "__main__":
    migrar()
    sys.exit(0)
