"""Login, cadastro e sessões (tokens assinados com HMAC, sem estado no servidor)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time

import bcrypt

from . import mochila
from .banco import RegraErro, consultar, transacao

TAMANHO_MINIMO_SENHA = 8
TAMANHO_MAXIMO_SENHA = 72                 # limite do bcrypt
APELIDO_VALIDO = re.compile(r"^[A-Za-z0-9_.\-À-ÿ]{3,20}$")
VALIDADE_SESSAO_S = 7 * 24 * 3600
MENSAGEM_DUPLICADO = {
    "uq_usuario_email_rn01": "Este e-mail já está cadastrado.",
    "uq_jogador_apelido_rn01": "Este apelido já está em uso; escolha outro.",
    "uq_jogador_apelido_ci": "Este apelido já está em uso; escolha outro.",     # 18_correcoes.sql
}

# Sessão sem estado: token = carga.assinatura (HMAC-SHA256). Sobrevive a reinícios e
# redeploys; em produção o segredo vem de SEGREDO_SESSAO (sem ele, vale só até o reinício).
_SEGREDO = (os.environ.get("SEGREDO_SESSAO") or secrets.token_hex(32)).encode()
if os.environ.get("MAPAS_PRODUCAO") == "1" and len(os.environ.get("SEGREDO_SESSAO", "")) < 32:
    raise RuntimeError("Em produção, SEGREDO_SESSAO precisa ter pelo menos 32 caracteres.")
# hash de uma senha que ninguém sabe: login de e-mail inexistente gasta o mesmo tempo de bcrypt
_HASH_FICTICIO = bcrypt.hashpw(secrets.token_urlsafe(16).encode(), bcrypt.gensalt(10))


def _assinar(carga: str) -> bytes:
    return hmac.new(_SEGREDO, carga.encode(), hashlib.sha256).hexdigest().encode()


def _abrir_sessao(jogador: dict) -> dict:
    dados = {"id": jogador["id"], "apelido": jogador["apelido"], "exp": int(time.time()) + VALIDADE_SESSAO_S}
    carga = base64.urlsafe_b64encode(json.dumps(dados, separators=(",", ":")).encode()).decode().rstrip("=")
    return {"token": f"{carga}.{_assinar(carga).decode()}", "jogador": jogador}


def jogador_da_sessao(token: str | None) -> dict:
    invalida = RegraErro("Sessão inválida: faça login de novo.")
    if not token or len(token) > 512 or not token.isascii() or token.count(".") != 1:
        raise invalida
    carga, assinatura = token.split(".")
    if not hmac.compare_digest(assinatura.encode(), _assinar(carga)):
        raise invalida
    try:
        dados = json.loads(base64.urlsafe_b64decode(carga + "=" * (-len(carga) % 4)))
    except ValueError as erro:
        raise invalida from erro
    if dados.get("exp", 0) < time.time():
        raise RegraErro("Sessão expirada: faça login de novo.")
    return {"id": int(dados["id"]), "apelido": str(dados["apelido"])}


def login(email: str, senha: str) -> dict:
    linhas = consultar("""
        SELECT u.id, u.senha_hash, j.apelido
        FROM usuario u JOIN jogador j ON j.usuario_id = u.id
        WHERE u.email = %s""", (email.strip().lower(),))
    senha_ok = bcrypt.checkpw(senha.encode("utf-8")[:TAMANHO_MAXIMO_SENHA],
                              linhas[0]["senha_hash"].encode("ascii") if linhas else _HASH_FICTICIO)
    if not linhas or not senha_ok:
        raise RegraErro("E-mail ou senha incorretos.")
    return _abrir_sessao({"id": linhas[0]["id"], "apelido": linhas[0]["apelido"]})


def cadastrar(apelido: str, email: str, senha: str) -> dict:
    apelido, email = apelido.strip(), email.strip().lower()
    if not TAMANHO_MINIMO_SENHA <= len(senha.encode("utf-8")) <= TAMANHO_MAXIMO_SENHA:
        raise RegraErro(f"A senha precisa ter entre {TAMANHO_MINIMO_SENHA} e {TAMANHO_MAXIMO_SENHA} caracteres.")
    if not APELIDO_VALIDO.match(apelido):
        raise RegraErro("O apelido deve ter de 3 a 20 letras, números, ponto, hífen ou sublinhado.")
    if len(email) > 120:
        raise RegraErro("E-mail longo demais.")
    # "Ana" e "ana" seriam a mesma pessoa no lobby, no log e no perfil: o apelido não diferencia
    # maiúsculas (o índice uq_jogador_apelido_ci garante; aqui a mensagem sai antes do bcrypt)
    if consultar("SELECT 1 FROM jogador WHERE lower(apelido) = lower(%s)", (apelido,)):
        raise RegraErro(MENSAGEM_DUPLICADO["uq_jogador_apelido_rn01"])
    senha_hash = bcrypt.hashpw(senha.encode("utf-8"), bcrypt.gensalt(10)).decode("ascii")
    try:
        novo_id = _inserir_conta(apelido, email, senha_hash)
    except RegraErro as erro:
        restricao = getattr(getattr(erro.__cause__, "diag", None), "constraint_name", None)
        if restricao in MENSAGEM_DUPLICADO:
            raise RegraErro(MENSAGEM_DUPLICADO[restricao]) from erro
        raise
    return _abrir_sessao({"id": novo_id, "apelido": apelido})


def _inserir_conta(apelido: str, email: str, senha_hash: str) -> int:
    with transacao() as cur:
        cur.execute("INSERT INTO usuario (email, senha_hash, tipo) VALUES (%s, %s, 'JOGADOR') RETURNING id",
                    (email, senha_hash))
        novo_id = cur.fetchone()["id"]
        cur.execute("INSERT INTO jogador (usuario_id, apelido) VALUES (%s, %s)", (novo_id, apelido))
        mochila.garantir_kit(cur, novo_id)       # v2: mochila 6×4 com o kit inicial (o inventário saiu do jogo)
    return novo_id
