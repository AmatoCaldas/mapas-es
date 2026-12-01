"""Banco PostgreSQL de desenvolvimento do jogo (cluster próprio, fora do git).

Uso:
    python banco_dev.py iniciar     # cria o cluster na 1ª vez e sobe na porta 5499
    python banco_dev.py recriar     # apaga e recria o banco mapas_jogo (01–07 + migrações do jogo, via migrar.py)
    python banco_dev.py parar
"""
from __future__ import annotations

import os
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
DADOS = os.path.join(os.path.dirname(AQUI), ".pgdata")
LOG = os.path.join(os.path.dirname(AQUI), ".pgdata.log")
PGBIN = os.environ.get("PGBIN", r"C:\Program Files\PostgreSQL\14\bin")
PORTA = os.environ.get("MAPAS_PG_PORTA", "5499")
BANCO = os.environ.get("MAPAS_PG_BANCO", "mapas_jogo")


def _rodar(args: list[str], **kw) -> subprocess.CompletedProcess:
    # saída sempre redirecionada: o postgres herda os handles e travaria um pipe
    with open(LOG, "a", encoding="utf-8") as log:
        return subprocess.run(args, stdout=log, stderr=log, stdin=subprocess.DEVNULL, **kw)


def _psql(*args: str) -> None:
    r = _rodar([os.path.join(PGBIN, "psql"), "-h", "localhost", "-p", PORTA, "-U", "postgres",
                "-v", "ON_ERROR_STOP=1", "-q", *args], env={**os.environ, "PGCLIENTENCODING": "UTF8"})
    if r.returncode != 0:
        raise SystemExit(f"psql falhou ({' '.join(args[-2:])}); veja {LOG}")


def rodando() -> bool:
    if not os.path.isdir(DADOS):
        return False
    r = subprocess.run([os.path.join(PGBIN, "pg_ctl"), "-D", DADOS, "status"],
                       capture_output=True, stdin=subprocess.DEVNULL)
    return r.returncode == 0


def iniciar() -> None:
    if rodando():                  # já está no ar: subir de novo travaria esperando a porta
        print(f"PostgreSQL de desenvolvimento já está rodando na porta {PORTA}")
        return
    novo = not os.path.isdir(DADOS)
    if novo:
        _rodar([os.path.join(PGBIN, "initdb"), "-D", DADOS, "-U", "postgres", "-A", "trust",
                "-E", "UTF8", "--locale=C"], check=True)
        with open(os.path.join(DADOS, "postgresql.auto.conf"), "a", encoding="utf-8") as f:
            f.write("max_wal_size = '64MB'\nmin_wal_size = '32MB'\n")
    _rodar([os.path.join(PGBIN, "pg_ctl"), "-D", DADOS, "-o", f"-p {PORTA}", "-l",
            os.path.join(DADOS, "postgres.log"), "-w", "start"])
    print(f"PostgreSQL de desenvolvimento na porta {PORTA}")
    if novo:                       # primeira vez neste computador: já cria o banco do jogo
        recriar()


def parar() -> None:
    _rodar([os.path.join(PGBIN, "pg_ctl"), "-D", DADOS, "-w", "stop"])
    print("parado")


def recriar() -> None:
    """Apaga o banco e aplica tudo pelo mesmo migrar.py que roda no container de produção."""
    _psql("-c", f"DROP DATABASE IF EXISTS {BANCO} WITH (FORCE)", "-c", f"CREATE DATABASE {BANCO}")
    os.environ.update({"PGHOST": "localhost", "PGPORT": PORTA, "PGDATABASE": BANCO, "PGUSER": "postgres",
                       "PSQL": os.path.join(PGBIN, "psql")})
    import migrar
    migrar.migrar()
    print(f"banco {BANCO} recriado")


if __name__ == "__main__":
    {"iniciar": iniciar, "parar": parar, "recriar": recriar}[sys.argv[1] if len(sys.argv) > 1 else "iniciar"]()
