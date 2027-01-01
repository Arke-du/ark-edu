"""Paletas globais configuráveis pelo Administrador Geral.

Não altera dados acadêmicos, usuários, assinaturas nem logos institucionais.
As duas paletas são persistidas por âmbito no mesmo SQLite da aplicação.
"""
from __future__ import annotations

from contextlib import closing
from functools import lru_cache
import re
import secrets
import sqlite3

from flask import abort, flash, g, make_response, redirect, request, session, url_for

PADRAO = {
    "plataforma": {"principal": "#140175", "secundaria": "#FF7900", "destaque": "#62F50B"},
    "site": {"principal": "#140175", "secundaria": "#FF7900", "destaque": "#62F50B"},
}
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def validar_cor(valor):
    if not isinstance(valor, str) or not HEX.fullmatch(valor):
        raise ValueError("Cor inválida. Escolha uma cor hexadecimal no formato #RRGGBB.")
    return valor.upper()


def rgb(cor):
    return tuple(int(cor[i:i+2], 16) for i in (1, 3, 5))


def mesclar(cor_a, cor_b, peso_a):
    va, vb = rgb(cor_a), rgb(cor_b)
    return "#" + "".join(f"{round(a * peso_a + b * (1-peso_a)):02X}" for a, b in zip(va, vb))


def rgba(cor, alpha):
    r, g, b = rgb(cor)
    return f"rgba({r},{g},{b},{alpha})"


def contraste(cor):
    def linear(c):
        c = c / 255
        return c / 12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4
    r, g, b = rgb(cor)
    luz = .2126*linear(r) + .7152*linear(g) + .0722*linear(b)
    return "#151524" if luz > .179 else "#FFFFFF"


def folha_cores(ambito, cores):
    """Somente valores hexadecimais previamente validados entram em CSS."""
    p, s, d = (validar_cor(cores[k]) for k in ('principal', 'secundaria', 'destaque'))
    escuro = mesclar(p, '#000000', .78)
    hover = mesclar(p, '#000000', .88)
    secundario_escuro = mesclar(s, '#000000', .80)
    claro = mesclar(s, '#FFFFFF', .085)
    borda = mesclar(p, '#FFFFFF', .12)
    fundo = mesclar(p, '#FFFFFF', .035)
    texto_p = contraste(p)
    texto_s = contraste(s)
    if ambito == 'plataforma':
        return f'''/* Tema personalizado da plataforma: gerado a partir de cores validadas. */
:root {{
 --pe-navy:{p}; --pe-navy-deep:{escuro}; --pe-navy-soft:{hover};
 --pe-green:{s}; --pe-green-dark:{secundario_escuro}; --pe-lime:{d};
 --pe-green-tint:{claro}; --pe-focus:{rgba(s, '.22')};
 --pe-purple:{p}; --pe-orange:{s}; --pe-cyan:{d};
 --pe-bg:{fundo}; --pe-border:{borda};
 --azul:{p}; --azul-escuro:{escuro}; --azul-hover:{hover}; --azul-claro:{mesclar(p,'#FFFFFF',.06)};
 --ciano:{s}; --ciano-escuro:{secundario_escuro}; --ciano-claro:{claro};
 --ark-primary:{p}; --ark-primary-strong:{escuro}; --ark-accent:{s}; --ark-accent-strong:{secundario_escuro};
 --ark-surface-soft:{fundo}; --ark-border:{borda}; --blue:{p}; --blue2:{s};
 --tema-cor-principal:{p}; --tema-cor-secundaria:{s}; --tema-cor-destaque:{d};
 --tema-texto-principal:{texto_p}; --tema-texto-secundaria:{texto_s};
 accent-color:{s};
}}
@media screen {{
 body:not(.site-editorial) .topbar {{ background:{p} !important; color:{texto_p} !important; }}
 body:not(.site-editorial) .topbar :is(h1,h2,.topbar-title,.user-box strong) {{ color:{texto_p} !important; }}
 body:not(.site-editorial) :is(.content h1,.content h2,.content h3,.pf h1,.pf-head h2,.pf-marca-tipo h3,.pf-cores-tipo h3,.ark-page-title) {{color:{p} !important;}}
 body:not(.site-editorial) .menu a:is(.ativo-menu,.ativo,[aria-current="page"]) {{background:{claro} !important;color:{p} !important;border-color:{mesclar(s,'#FFFFFF',.26)} !important;}}
 body:not(.site-editorial) .menu a:is(.ativo-menu,.ativo,[aria-current="page"])::before {{background:{s} !important;}}
 body:not(.site-editorial) .menu a:is(.ativo-menu,.ativo,[aria-current="page"]) svg {{color:{secundario_escuro} !important;}}
 body:not(.site-editorial) :is(.content,.main) :is(.btn-primary,.btn-primario,.btn-salvar,.botao-principal,[class*="btn-principal"],[class*="btn-criar"],[class*="btn-adicionar"],[class*="btn-novo"]) {{background:{p} !important;border-color:{p} !important;color:{texto_p} !important;}}
 body:not(.site-editorial) :is(.content,.main) :is(.btn-primary,.btn-primario,.btn-salvar,.botao-principal,[class*="btn-principal"],[class*="btn-criar"],[class*="btn-adicionar"],[class*="btn-novo"]):hover {{background:{hover} !important;border-color:{hover} !important;}}
 body:not(.site-editorial) :is(.pf-btn,.aluno-btn-primario) {{background:{p} !important;color:{texto_p} !important;}}
 body:not(.site-editorial) :is(.pf-tabs a,.pf-admin-link,.pf-stage h3) {{color:{p} !important;}}
 body:not(.site-editorial) :is(.content,.aluno-conteudo) :is(input,select,textarea):focus {{border-color:{s} !important;box-shadow:0 0 0 3px {rgba(s,'.20')} !important;}}
 body:not(.site-editorial) :is(input[type="checkbox"],input[type="radio"],progress) {{accent-color:{s};}}
 body:not(.site-editorial) :is(.content,.aluno-conteudo) :is(table th,table thead td) {{background:{p} !important;color:{texto_p} !important;}}
 body:not(.site-editorial) :is(.pf-note,.pf-head) {{background:{fundo} !important;}}
 body:not(.site-editorial) .pf-note {{color:{p} !important;}}
 body:not(.site-editorial) .pf-marca-tipo,body:not(.site-editorial) .pf-cores-tipo {{border-color:{borda};}}
 body:not(.site-editorial) .content [class*="-badge"]:not(.badge-erro) {{border-color:{borda};}}
 body:not(.site-editorial) .aluno-menu-toggle {{color:{p} !important;}}
 body:not(.site-editorial) .login-area h1,body:not(.site-editorial) .login-area .esqueci a,body:not(.site-editorial) .login-area .info strong {{color:{p} !important;}}
 body:not(.site-editorial) .login-area button {{background:{p} !important;color:{texto_p} !important;}}
 body:not(.site-editorial) .login-area input:focus {{border-color:{s} !important;box-shadow:0 0 0 4px {rgba(s,'.18')} !important;}}
 body:not(.site-editorial) .wrap .top h1,body:not(.site-editorial) .wrap .section h2,body:not(.site-editorial) .wrap .price,body:not(.site-editorial) .wrap .back {{color:{p} !important;}}
 body:not(.site-editorial) .wrap a.btn:not(.secondary) {{background:{p} !important;color:{texto_p} !important;}}
 body:not(.site-editorial) .wrap a.btn.secondary {{color:{p} !important;border-color:{p} !important;}}
}}
'''
    return f'''/* Tema personalizado do site institucional (independente da área autenticada). */
:root,.site-editorial {{
 --pe-violet:{p}; --pe-violet-dark:{escuro}; --pe-orange:{s}; --pe-orange-dark:{secundario_escuro};
 --pe-lime:{d}; --pe-cyan:{d}; --pe-line:{borda}; --pe-soft:{fundo};
 --blue:{p}; --blue2:{s}; --ink:{p}; --line:{borda}; --soft:{fundo};
 --tema-cor-principal:{p}; --tema-cor-secundaria:{s}; --tema-cor-destaque:{d};
 --tema-texto-principal:{texto_p}; --tema-texto-secundaria:{texto_s};
}}
@media screen {{
 .site-editorial :is(.pe-bottom-cta,.pe-school-hero,.site-footer,.pe-product-tile-purple,.pe-explainer-card:not(.pe-explainer-card-soft),.audience-card.dark) {{background:{p} !important;color:{texto_p} !important;}}
 .site-editorial :is(.pe-bottom-cta,.pe-school-hero,.site-footer,.pe-product-tile-purple,.pe-explainer-card:not(.pe-explainer-card-soft),.audience-card.dark) :is(h1,h2,h3,strong) {{color:{texto_p} !important;}}
 .site-editorial :is(.pe-bottom-cta,.pe-school-hero,.site-footer,.pe-product-tile-purple,.pe-explainer-card:not(.pe-explainer-card-soft),.audience-card.dark) p {{color:{texto_p} !important;}}
 .site-editorial :is(.btn-primary,.pe-price-label,.popular) {{background:{s} !important;border-color:{s} !important;color:{texto_s} !important;}}
 .site-editorial :is(.btn-primary,.pe-price-label,.popular):hover {{background:{secundario_escuro} !important;}}
 .site-editorial :is(.pe-page-hero h1,.pe-hero h1,.pe-center-heading h2,.pe-section-top h2,.pe-detail-heading h2,.pe-feature h3,.pe-plan-name,.pe-price,.pe-faq-list summary,.site-header a:hover) {{color:{p} !important;}}
 .site-editorial :is(.pe-hero h1 span,.pe-section-top h2 span) {{color:{secundario_escuro} !important;}}
 .site-editorial .pe-product-tile-orange {{background:{claro} !important;}}
 .site-editorial :is(.pe-kicker-dot,.pe-tile-row b:first-child,.pe-explainer-plus) {{background-color:{d} !important;}}
 .site-editorial :is(.pe-price-featured,.pe-contact-form input:focus,.pe-contact-form select:focus,.pe-contact-form textarea:focus) {{border-color:{p} !important;}}
 .site-editorial .site-footer a, .site-editorial .pe-bottom-cta a:not(.btn),.site-editorial .pe-school-hero a:not(.btn) {{color:{texto_p} !important;}}
}}
'''


def init_tema_personalizado(app, db_path):
    def abrir():
        con = sqlite3.connect(db_path, timeout=15)
        con.row_factory = sqlite3.Row
        return con

    # Migração aditiva e idempotente, sem tocar nas demais tabelas.
    with closing(abrir()) as db:
        db.execute('''CREATE TABLE IF NOT EXISTS identidade_cores (
            ambito TEXT PRIMARY KEY CHECK(ambito IN ('plataforma','site')),
            principal TEXT NOT NULL,
            secundaria TEXT NOT NULL,
            destaque TEXT NOT NULL,
            atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )''')
        db.commit()

    def carregar_temas():
        if hasattr(g, '_temas_personalizados'):
            return g._temas_personalizados
        valores = {ambito: dict(cores) for ambito, cores in PADRAO.items()}
        with closing(abrir()) as db:
            for reg in db.execute('SELECT ambito, principal, secundaria, destaque FROM identidade_cores'):
                if reg['ambito'] in PADRAO:
                    try:
                        valores[reg['ambito']] = {campo: validar_cor(reg[campo]) for campo in ('principal','secundaria','destaque')}
                    except ValueError:
                        app.logger.warning('Paleta inválida no banco ignorada: %s', reg['ambito'])
        g._temas_personalizados = valores
        return valores

    @app.context_processor
    def contexto_tema_personalizado():
        return {'tema_cores': carregar_temas()}

    @app.get('/identidade/cores/<ambito>.css')
    def css_cores_publicas(ambito):
        if ambito not in PADRAO:
            abort(404)
        resp = make_response(folha_cores(ambito, carregar_temas()[ambito]))
        resp.mimetype = 'text/css'
        resp.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        resp.headers['X-Content-Type-Options'] = 'nosniff'
        return resp

    @app.post('/admin/cores-sistema')
    def salvar_cores_sistema():
        if not session.get('usuario_id') or session.get('usuario_cargo') != 'Administrador Geral':
            abort(403)
        esperado = session.get('_csrf_marca', '')
        recebido = request.form.get('csrf_marca', '')
        if not esperado or not recebido or not secrets.compare_digest(esperado, recebido):
            abort(403)
        ambito = request.form.get('ambito', '')
        if ambito not in PADRAO:
            abort(400)
        operacao = request.form.get('operacao', 'salvar')
        if operacao not in ('salvar','restaurar'):
            abort(400)
        try:
            with closing(abrir()) as db:
                if operacao == 'restaurar':
                    db.execute('DELETE FROM identidade_cores WHERE ambito=?', (ambito,))
                    mensagem = 'Paleta padrão restaurada.'
                else:
                    p, s, d = [validar_cor(request.form.get(c)) for c in ('principal','secundaria','destaque')]
                    db.execute('''INSERT INTO identidade_cores(ambito,principal,secundaria,destaque,atualizado_em)
                        VALUES(?,?,?,?,CURRENT_TIMESTAMP) ON CONFLICT(ambito) DO UPDATE SET
                        principal=excluded.principal, secundaria=excluded.secundaria,
                        destaque=excluded.destaque, atualizado_em=CURRENT_TIMESTAMP''', (ambito,p,s,d))
                    mensagem = 'Cores atualizadas com sucesso.'
                db.commit()
            flash(f'{"Site institucional" if ambito == "site" else "Plataforma"}: {mensagem}', 'success')
        except (ValueError, sqlite3.Error) as ex:
            app.logger.warning('Falha ao salvar cores da identidade visual: %s', ex)
            flash('Não foi possível salvar as cores. Confira os valores informados.', 'erro')
        return redirect(url_for('meu_perfil') + '#cores-sistema')

    app.extensions['tema_cores_atual'] = carregar_temas
