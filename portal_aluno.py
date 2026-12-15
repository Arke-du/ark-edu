"""Autenticação estudantil independente da sessão administrativa."""
import sqlite3
import secrets
import re
from flask import request, session, redirect, url_for, render_template, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash


def salvar_acesso(cursor, aluno_id, login, senha, ativo=True):
    login = login.strip().lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9._@-]{2,79}', login):
        raise ValueError('Login deve ter de 3 a 80 caracteres válidos.')
    if cursor.execute('SELECT 1 FROM usuarios WHERE LOWER(TRIM(email))=?', (login,)).fetchone():
        raise ValueError('Este login já está em uso.')
    anterior = cursor.execute('SELECT senha_hash FROM acessos_alunos WHERE aluno_id=?', (aluno_id,)).fetchone()
    if senha and not 8 <= len(senha) <= 128:
        raise ValueError('A senha deve ter de 8 a 128 caracteres.')
    if not senha and not anterior:
        raise ValueError('Informe uma senha para criar o acesso.')
    if cursor.execute('SELECT 1 FROM acessos_alunos WHERE login=? AND aluno_id<>?', (login, aluno_id)).fetchone():
        raise ValueError('Este login já está em uso.')
    senha_hash = generate_password_hash(senha) if senha else anterior[0]
    cursor.execute('''INSERT INTO acessos_alunos(aluno_id,login,senha_hash,ativo,versao)
        VALUES(?,?,?,?,?) ON CONFLICT(aluno_id) DO UPDATE SET login=excluded.login,
        senha_hash=excluded.senha_hash,ativo=excluded.ativo,versao=excluded.versao''',
        (aluno_id,login,senha_hash,int(ativo),secrets.token_hex(24)))


def init_portal(app, conectar, cargo_permitido, obter_escola):
    with conectar() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS acessos_alunos(
            aluno_id INTEGER PRIMARY KEY REFERENCES alunos(id) ON DELETE CASCADE,
            login TEXT NOT NULL UNIQUE COLLATE NOCASE, senha_hash TEXT NOT NULL,
            ativo INTEGER NOT NULL DEFAULT 1, versao TEXT NOT NULL)''')
        # Reserva o identificador em ambos os cadastros, inclusive contas inativas.
        for tabela, coluna, outra, outra_coluna in [('acessos_alunos','login','usuarios','email'),('usuarios','email','acessos_alunos','login')]:
            for evento in ('INSERT','UPDATE OF '+coluna):
                nome = 'login_unico_'+tabela+('_insert' if evento=='INSERT' else '_update')
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS {nome} BEFORE {evento} ON {tabela}
                    WHEN EXISTS (SELECT 1 FROM {outra} WHERE LOWER(TRIM({outra_coluna}))=LOWER(TRIM(NEW.{coluna})))
                    BEGIN SELECT RAISE(ABORT,'Login indisponível'); END""")
    def csrf():
        return session.setdefault('portal_csrf', secrets.token_hex(32))
    def validar_csrf():
        if not session.get('portal_csrf') or not secrets.compare_digest(session['portal_csrf'], request.form.get('portal_csrf','')):
            abort(400)
    def estudante():
        with conectar() as db:
            db.row_factory=sqlite3.Row
            return db.execute('''SELECT a.id,a.nome,a.matricula,t.nome AS turma,e.nome_instituicao
                FROM acessos_alunos x JOIN alunos a ON a.id=x.aluno_id
                LEFT JOIN turmas t ON t.id=a.turma_id LEFT JOIN escolas e ON e.id=a.escola_id
                WHERE x.aluno_id=? AND x.versao=? AND x.ativo=1''',
                (session.get('aluno_id'),session.get('aluno_versao'))).fetchone()
    @app.before_request
    def isolar_portal_aluno():
        if session.get('aluno_id') and request.endpoint not in {'portal_aluno','login_aluno','sair_aluno','static','logout'}:
            return redirect(url_for('portal_aluno')) if request.method=='GET' else abort(403)
    @app.route('/aluno/login',methods=['GET','POST'])
    def login_aluno():
        return redirect(url_for('login'), code=307 if request.method=='POST' else 302)
    @app.route('/aluno/portal')
    def portal_aluno():
        aluno=estudante()
        if not aluno:
            if session.get('aluno_id'): session.clear()
            return redirect(url_for('login'))
        return render_template('portal_aluno.html',modo='portal',aluno=aluno,csrf=csrf())
    @app.post('/aluno/sair')
    def sair_aluno():
        validar_csrf(); session.clear(); return redirect(url_for('login'))
    @app.route('/alunos/<int:aluno_id>/acesso',methods=['GET','POST'])
    def gerenciar_acesso_aluno(aluno_id):
        if not cargo_permitido(['Administrador Geral','Administrador da Instituição','Coordenador','Secretaria','Professor Autônomo']): abort(403)
        with conectar() as db:
            db.row_factory=sqlite3.Row
            aluno=db.execute('SELECT id,nome,escola_id FROM alunos WHERE id=?',(aluno_id,)).fetchone()
            if not aluno or (session.get('usuario_cargo')!='Administrador Geral' and aluno['escola_id']!=obter_escola()): abort(404)
            acesso=db.execute('SELECT login,ativo FROM acessos_alunos WHERE aluno_id=?',(aluno_id,)).fetchone()
            if request.method=='POST':
                validar_csrf()
                try:
                    salvar_acesso(db.cursor(),aluno_id,request.form.get('login',''),request.form.get('senha',''),request.form.get('ativo')=='1')
                    db.commit(); flash('Acesso atualizado.','sucesso'); return redirect(url_for('gerenciar_acesso_aluno',aluno_id=aluno_id))
                except (ValueError,sqlite3.IntegrityError) as exc:
                    db.rollback(); flash(str(exc) if isinstance(exc,ValueError) else 'Login indisponível.','erro')
        return render_template('portal_aluno.html',modo='gestao',aluno=aluno,acesso=acesso,csrf=csrf())
