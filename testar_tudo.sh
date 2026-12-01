#!/usr/bin/env bash
# Roda TODOS os testes do MAPAS, na ordem do CI (.github/workflows/ci.yml).
# Uso, na raiz do repositório:   bash testar_tudo.sh            (tudo; precisa do PostgreSQL 14)
#                                bash testar_tudo.sh --sem-banco (pula só os testes que usam o banco)
# Precisa de: Node 22+, Python 3.9+ e, para a etapa 4, os binários do PostgreSQL 14 (initdb, pg_ctl, psql)
# no PATH ou em PGBIN. Se PGHOST estiver definido, usa esse servidor em vez de subir um.
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")" && pwd)"
CLIENTE="$RAIZ/projeto/jogo/cliente"; SERVIDOR="$RAIZ/projeto/jogo/servidor"
SEM_BANCO=0; [ "${1:-}" = "--sem-banco" ] && SEM_BANCO=1
etapa() { printf '\n\033[1m=== %s ===\033[0m\n' "$1"; }

etapa "1/4 · cliente: tipos, testes, regras de arquitetura e cobertura"
cd "$CLIENTE"
[ -d node_modules ] || npm ci --no-audit --no-fund
npm run checar
npm run cobertura

etapa "2/4 · servidor: ambiente Python e regras de arquitetura (sem banco)"
cd "$RAIZ"
if [ ! -x .venv/bin/python ]; then
  "${PYTHON:-python3}" -m venv .venv
  REQ=requisitos.txt; .venv/bin/python -c 'import sys; sys.exit(sys.version_info < (3, 12))' && REQ=requisitos.lock
  .venv/bin/pip install -q -r "$SERVIDOR/$REQ" pytest==8.4.2 httpx==0.28.1
fi
PY="$RAIZ/.venv/bin/python"
cd "$SERVIDOR"
"$PY" -m pytest testes/test_arquitetura.py -q -p no:cacheprovider

etapa "3/4 · demonstração: a mesma regra antes (v3) e depois da correção"
bash "$RAIZ/engsoft/demo/erosao.sh"

if [ "$SEM_BANCO" = 1 ]; then
  printf '\nOK: cliente, arquitetura e demonstração passaram (testes com banco pulados: --sem-banco).\n'; exit 0
fi

etapa "4/4 · servidor: todos os testes contra um PostgreSQL recém-criado"
if [ -n "${PGHOST:-}" ]; then
  export PGUSER="${PGUSER:-postgres}" PGDATABASE="${PGDATABASE:-mapas_jogo}"
  psql -d postgres -qc "DROP DATABASE IF EXISTS $PGDATABASE WITH (FORCE)" -c "CREATE DATABASE $PGDATABASE"
  "$PY" migrar.py
else
  if [ -z "${PGBIN:-}" ]; then
    command -v pg_ctl >/dev/null || { echo "PostgreSQL 14 não encontrado: instale-o e ponha os binários no PATH (ou defina PGBIN), ou use --sem-banco."; exit 1; }
    PGBIN="$(dirname "$(command -v pg_ctl)")"
  fi
  export PGBIN
  "$PY" banco_dev.py iniciar
  "$PY" banco_dev.py recriar
fi
"$PY" -m pytest testes -q -p no:cacheprovider

printf '\nOK: todos os testes passaram.\n'
