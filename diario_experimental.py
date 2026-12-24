"""Diário beta: fonte oficial somente leitura, registros em banco independente."""
import sqlite3, secrets, json, os
from datetime import date
from contextlib import closing
from flask import Blueprint, session, request, abort, render_template, redirect, url_for
bp=Blueprint('diario_beta',__name__,url_prefix='/diario-experimental')

def init_diario(app, caminho):
    app.config['DIARIO_FONTE']=os.path.abspath(caminho)
    app.register_blueprint(bp)

def fonte():
    from flask import current_app
    from pathlib import Path
    c=sqlite3.connect(Path(current_app.config['DIARIO_FONTE']).as_uri()+'?mode=ro',uri=True)
    c.row_factory=sqlite3.Row
    c.execute('PRAGMA query_only=ON')
    return c

def beta():
    from flask import current_app
    c=sqlite3.connect(current_app.config['DIARIO_FONTE']+'.diario-beta.sqlite3')
    c.execute('CREATE TABLE IF NOT EXISTS registros (escola INTEGER, ano INTEGER, turma INTEGER, componente INTEGER, tipo TEXT, chave TEXT, dados TEXT NOT NULL, PRIMARY KEY(escola,ano,turma,componente,tipo,chave))')
    return c

@bp.before_request
def proteger():
    if session.get('usuario_cargo')!='Administrador Geral' or not session.get('usuario_id'): abort(403)
    with closing(fonte()) as c:
        if not c.execute('SELECT 1 FROM usuarios u JOIN cargos g ON g.id=u.cargo_id WHERE u.id=? AND u.ativo=1 AND g.nome=?',(session['usuario_id'],'Administrador Geral')).fetchone(): abort(403)
    session.setdefault('portal_csrf',secrets.token_hex(32))
    if request.method=='POST' and not secrets.compare_digest(session['portal_csrf'],request.form.get('csrf_token','')): abort(403)

@bp.route('/',methods=['GET','POST'])
def index():
    def escolha(rows,key):
        ids=[r['id'] for r in rows]; v=request.values.get(key,type=int)
        if v is not None and v not in ids: abort(400)
        return v if v is not None else (ids[0] if ids else None)
    with closing(fonte()) as c:
        escolas=c.execute('SELECT id,nome_instituicao AS nome FROM escolas ORDER BY nome').fetchall(); e=escolha(escolas,'escola')
        anos=c.execute('SELECT id,ano AS nome FROM anos_letivos WHERE escola_id=? ORDER BY ativo DESC,ano DESC',(e,)).fetchall(); a=escolha(anos,'ano')
        turmas=c.execute('SELECT id,nome FROM turmas WHERE escola_id=? AND ano_letivo_id=? ORDER BY nome',(e,a)).fetchall(); t=escolha(turmas,'turma')
        comps=c.execute('SELECT DISTINCT c.id,c.nome FROM componentes_curriculares c JOIN horario_matriz m ON m.componente_id=c.id AND m.escola_id=c.escola_id WHERE m.escola_id=? AND m.turma_id=? AND m.aulas_semanais>0 AND c.ativo=1 ORDER BY c.nome',(e,t)).fetchall() if c.execute("SELECT 1 FROM sqlite_master WHERE name='horario_matriz'").fetchone() else []
        if not comps:
            comps=c.execute('SELECT DISTINCT c.id,c.nome FROM componentes_curriculares c JOIN professor_vinculos v ON v.componente_id=c.id WHERE c.escola_id=? AND v.turma_id=? AND c.ativo=1 ORDER BY c.nome',(e,t)).fetchall()
        d=escolha(comps,'componente')
        alunos=c.execute('SELECT DISTINCT al.id,al.nome FROM aluno_matriculas m JOIN alunos al ON al.id=m.aluno_id AND al.escola_id=m.escola_id WHERE m.escola_id=? AND m.ano_letivo_id=? AND m.turma_id=? ORDER BY al.nome',(e,a,t)).fetchall()
        docentes=c.execute('SELECT DISTINCT u.nome FROM professor_vinculos v JOIN usuarios u ON u.id=v.professor_id WHERE v.turma_id=? AND v.componente_id=? AND u.escola_id=? ORDER BY u.nome',(t,d,e)).fetchall()
    tipo=request.values.get('tipo','frequencia'); chave=request.values.get('chave',date.today().isoformat() if tipo in ('frequencia','conteudo') else '1')
    if tipo not in ('frequencia','conteudo','notas','situacao'): abort(400)
    if tipo in ('frequencia','conteudo'):
        try: date.fromisoformat(chave)
        except ValueError: abort(400)
    elif chave not in ('1','2','3','4'): abort(400)
    escopo=(e,a,t,d); dados={}
    if request.method=='POST':
        if not all(escopo): abort(400)
        acao=request.form.get('acao','salvar')
        with closing(beta()) as b, b:
            if acao=='limpar':
                if request.form.get('confirmar')!='LIMPAR': abort(400)
                b.execute('DELETE FROM registros WHERE escola=?',(e,))
            elif acao=='salvar':
                if tipo=='conteudo': dados={'texto':request.form.get('texto','')[:20000]}
                else:
                    for aluno in alunos:
                        v=request.form.get('aluno_'+str(aluno['id']),'')
                        if tipo=='frequencia' and v not in ('','P','F','J'): abort(400)
                        if tipo=='situacao' and v not in ('','Cursando','Aprovado','Reprovado','Concluído','Transferido'): abort(400)
                        if tipo=='notas' and v:
                            try: n=float(v); assert 0<=n<=10
                            except (ValueError,AssertionError): abort(400)
                        dados[str(aluno['id'])]=v
                b.execute('INSERT OR REPLACE INTO registros VALUES (?,?,?,?,?,?,?)',(*escopo,tipo,chave,json.dumps(dados,ensure_ascii=False)))
            else: abort(400)
        return redirect(url_for('diario_beta.index',escola=e,ano=a,turma=t,componente=d,tipo=tipo,chave=chave,salvo=1))
    if all(escopo):
        with closing(beta()) as b:
            r=b.execute('SELECT dados FROM registros WHERE escola=? AND ano=? AND turma=? AND componente=? AND tipo=? AND chave=?',(*escopo,tipo,chave)).fetchone()
            if r: dados=json.loads(r[0])
    return render_template('diario_beta.html',escolas=escolas,anos=anos,turmas=turmas,comps=comps,alunos=alunos,docentes=docentes,e=e,a=a,t=t,d=d,tipo=tipo,chave=chave,dados=dados)
