"""Seguranca do contato publico Plataforma Educacional.

Este modulo nao grava mensagens, e-mails ou IPs em texto puro. Para limitar
spam entre processos Gunicorn usa o mesmo SQLite persistente da plataforma.
"""
from contextlib import closing
import hashlib
import hmac
import re
import secrets
import sqlite3
import time

import requests

ASSUNTOS_PERMITIDOS = frozenset({
    "Quero conhecer a plataforma",
    "Plano Professor",
    "Plano Start",
    "Plano Essencial",
    "Suporte",
})
LINK_SUSPEITO = re.compile(
    r"(?i)(?:https?://|www\.|<a\s|\b[a-z0-9_-]+(?:\.[a-z0-9_-]+)*\.(?:com|net|org|xyz|top|ru|io|br|info|site|click|link|png|jpg|jpeg|webp)(?:\b|/))"
)
EMAIL_VALIDO = re.compile(r"[^\s@<>]+@[^\s@<>.]+(?:\.[^\s@<>.]+)+\Z")
CONTROLE_INDEVIDO = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def criar_csrf(sessao):
    token = sessao.get("_arkedus_contato_csrf")
    if not isinstance(token, str) or len(token) < 20:
        token = secrets.token_urlsafe(32)
        sessao["_arkedus_contato_csrf"] = token
    return token


def conferir_csrf(sessao, recebido):
    esperado = sessao.get("_arkedus_contato_csrf", "")
    return (isinstance(esperado, str) and len(esperado) >= 20
            and isinstance(recebido, str)
            and secrets.compare_digest(esperado, recebido))


def validar_campos(form):
    dados = {chave: (form.get(chave, "") or "").strip()
             for chave in ("nome", "email", "telefone", "assunto", "mensagem")}
    nome, email, telefone = dados["nome"], dados["email"], dados["telefone"]
    assunto, mensagem = dados["assunto"], dados["mensagem"]

    if any(CONTROLE_INDEVIDO.search(valor) for valor in dados.values()):
        return None, "Os campos contêm caracteres inválidos."
    if not 2 <= len(nome) <= 120 or "\r" in nome or "\n" in nome:
        return None, "Informe seu nome (até 120 caracteres)."
    if len(email) > 254 or not EMAIL_VALIDO.fullmatch(email) or "\r" in email or "\n" in email:
        return None, "Informe um e-mail válido."
    if len(telefone) > 30 or not re.fullmatch(r"[+0-9() .\-]*", telefone):
        return None, "Informe um telefone válido ou deixe em branco."
    if assunto not in ASSUNTOS_PERMITIDOS:
        return None, "Selecione um assunto válido."
    if not 5 <= len(mensagem) <= 2500:
        return None, "A mensagem deve ter entre 5 e 2.500 caracteres."
    if LINK_SUSPEITO.search(mensagem):
        return None, "Por segurança, envie sua mensagem sem links ou endereços de sites."
    return dados, None


def _hash_valor(secreto, categoria, valor):
    return hmac.new(str(secreto).encode("utf-8"),
                    f"{categoria}:{valor}".encode("utf-8"), hashlib.sha256).hexdigest()


def _criar_tabelas(con):
    con.execute("""CREATE TABLE IF NOT EXISTS contato_rate_limits (
        escopo TEXT NOT NULL,
        identificador TEXT NOT NULL,
        janela INTEGER NOT NULL,
        quantidade INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (escopo, identificador, janela)
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS contato_bloqueios_resumo (
        motivo TEXT NOT NULL,
        ip_hash TEXT NOT NULL,
        dia INTEGER NOT NULL,
        quantidade INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (motivo, ip_hash, dia)
    )""")


def consumir_limite(db_path, ip, email, segredo, agora=None):
    """Aplica 8/10min e 50/dia por IP; 4/h por email.

    Operacao atomica evita bypass com requisicoes simultaneas. Para um DB sem
    escrita, propaga a excecao para impedir envio desprotegido (fail closed).
    """
    agora = int(time.time()) if agora is None else int(agora)
    ip_hash = _hash_valor(segredo, "ip", ip or "desconhecido")
    email_normalizado = (email or "").strip().lower()[:254]
    limites = [
        ("ip_10m", ip_hash, 600, 8),
        ("ip_dia", ip_hash, 86400, 50),
    ]
    if email_normalizado:
        limites.append(("email_1h", _hash_valor(segredo, "email", email_normalizado), 3600, 4))
    with closing(sqlite3.connect(db_path, timeout=5)) as con:
        con.execute("PRAGMA busy_timeout=5000")
        _criar_tabelas(con)
        con.commit()
        con.execute("BEGIN IMMEDIATE")
        entradas = []
        for escopo, identificador, duracao, limite in limites:
            janela = agora - (agora % duracao)
            row = con.execute(
                "SELECT quantidade FROM contato_rate_limits WHERE escopo=? AND identificador=? AND janela=?",
                (escopo, identificador, janela),
            ).fetchone()
            if row and row[0] >= limite:
                con.rollback()
                return False
            entradas.append((escopo, identificador, janela))
        for escopo, identificador, janela in entradas:
            con.execute("""INSERT INTO contato_rate_limits (escopo, identificador, janela, quantidade)
                       VALUES (?, ?, ?, 1)
                       ON CONFLICT(escopo, identificador, janela)
                       DO UPDATE SET quantidade = quantidade + 1""", (escopo, identificador, janela))
        con.execute("DELETE FROM contato_rate_limits WHERE janela < ?", (agora - 3 * 86400,))
        con.commit()
    return True


def registrar_bloqueio(db_path, ip, motivo, segredo, agora=None):
    """Guarda contagens anonimizadas por dia, com descarte apos 30 dias."""
    agora = int(time.time()) if agora is None else int(agora)
    dia = agora - agora % 86400
    motivo = re.sub(r"[^a-z0-9_]", "", str(motivo).lower())[:35] or "outro"
    ip_hash = _hash_valor(segredo, "ip", ip or "desconhecido")
    with closing(sqlite3.connect(db_path, timeout=5)) as con:
        _criar_tabelas(con)
        con.execute("""INSERT INTO contato_bloqueios_resumo (motivo, ip_hash, dia, quantidade)
                       VALUES (?, ?, ?, 1)
                       ON CONFLICT(motivo, ip_hash, dia)
                       DO UPDATE SET quantidade = quantidade + 1""", (motivo, ip_hash, dia))
        con.execute("DELETE FROM contato_bloqueios_resumo WHERE dia < ?", (agora - 30 * 86400,))
        con.commit()


def validar_turnstile(token, segredo, ip=None, hostnames=None):
    """Consulta Siteverify no backend; falha de rede/Cloudflare bloqueia envio."""
    if not token or not segredo:
        return False
    dados = {"secret": segredo, "response": token}
    if ip:
        dados["remoteip"] = ip
    try:
        resposta = requests.post(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data=dados, timeout=6,
        )
        resposta.raise_for_status()
        resultado = resposta.json()
    except (requests.RequestException, ValueError):
        return False
    if not resultado.get("success"):
        return False
    if resultado.get("action") != "contato_arkedus":
        return False
    if hostnames:
        host = (resultado.get("hostname") or "").strip().lower()
        permitidos = {x.strip().lower() for x in hostnames.split(",") if x.strip()}
        if host not in permitidos:
            return False
    return True
