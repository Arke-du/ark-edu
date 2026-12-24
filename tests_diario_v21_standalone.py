"""Testes de autorização sem dependências externas (mock da camada Flask)."""
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import types
from pathlib import Path

# Extrair só a fixture sqlite, sem importar o cliente Flask de integração.
import ast
root=ast.parse((Path(__file__).parent / 'tests_diario_v21.py').read_text())
node=next(x for x in root.body if isinstance(x,ast.FunctionDef) and x.name=='init_fixture')
exec(compile(ast.Module(body=[node], type_ignores=[]), '<fixture>', 'exec'))

class HttpError(Exception):
    def __init__(self, status):
        self.status = status

class BP:
    def __init__(self,*a,**kw): pass
    def before_request(self,func):return func
    def route(self,*a,**kw):return lambda f:f

flask=types.ModuleType('flask')
flask.Blueprint=BP
flask.abort=lambda s,*a: (_ for _ in ()).throw(HttpError(s))
flask.current_app=types.SimpleNamespace(config={})
flask.session={}
flask.request=types.SimpleNamespace(values={}, args={}, form={}, method='GET')
flask.redirect=lambda *a,**kw: None
flask.render_template=lambda *a,**kw: kw
flask.url_for=lambda *a,**kw: 'url'
sys.modules['flask']=flask

spec=importlib.util.spec_from_file_location('diario_experimental', Path(__file__).parent / 'diario_experimental.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

def erro(func, expected):
    try:func()
    except HttpError as e:assert e.status==expected,(e.status,expected)
    else:raise AssertionError(f'Esperava status {expected}')

with tempfile.TemporaryDirectory() as tmp:
    original=os.path.join(tmp,'principal.sqlite3');init_fixture(original)
    flask.current_app.config['DIARIO_FONTE']=original
    def login(uid,cargo):
        flask.session.clear();flask.session.update(usuario_id=uid, usuario_cargo=cargo)
        flask.request.values={}
    login(5,'Professor')
    teacher=mod._usuario()
    ctx=mod._contexto(teacher)
    assert [r['nome'] for r in ctx['turmas']]==['5 A']
    assert [r['nome'] for r in ctx['comps']]==['História']
    assert [r['nome'] for r in ctx['alunos']]==['Aluno A']
    flask.request.values={'escola':'2'}
    erro(lambda:mod._contexto(teacher),403)
    flask.request.values={'turma':'101'}
    erro(lambda:mod._contexto(teacher),403)
    flask.request.values={'componente':'1001'}
    erro(lambda:mod._contexto(teacher),403)
    login(4,'Coordenador')
    coord=mod._contexto(mod._usuario())
    assert [r['nome'] for r in coord['turmas']]==['5 A']
    login(3,'Secretaria')
    sec=mod._contexto(mod._usuario())
    assert [r['nome'] for r in sec['turmas']]==['5 A','5 B']
    flask.request.values={'escola':'2'}
    erro(lambda:mod._contexto(mod._usuario()),403)
    login(1,'Administrador Geral')
    flask.request.values={'escola':'2','ano':'20','turma':'200','componente':'2000'}
    admin=mod._contexto(mod._usuario())
    assert [r['nome'] for r in admin['alunos']]==['Aluno B']
    with mod.beta() as db:
        db.execute('INSERT INTO registros VALUES (1,10,100,1000,\'notas\',\'1\',\'{"500":"9.5"}\')')
        db.execute('INSERT INTO configuracoes VALUES (1,10,\'{"nota_maxima":10}\')')
    with mod.fonte() as db:
        assert db.execute('SELECT situacao FROM aluno_matriculas WHERE aluno_id=500').fetchone()['situacao']=='Cursando'
        try:
            db.execute('UPDATE aluno_matriculas SET situacao="Reprovado"')
        except sqlite3.OperationalError:
            pass
        else:
            raise AssertionError('Conexão oficial não foi aberta em somente leitura')
    with mod.beta() as db:
        assert json.loads(db.execute('SELECT dados FROM registros').fetchone()['dados'])['500']=='9.5'
    # Exercitar rotas em processo: POST persiste somente no arquivo beta.
    login(5,'Professor')
    flask.session['portal_csrf']='abc'
    flask.request.method='POST'
    flask.request.form={'csrf_token':'abc','escola':'1','ano':'10','turma':'100','componente':'1000',
                        'tipo':'notas','chave':'1','aluno_500':'8,5'}
    flask.request.values=dict(flask.request.form)
    assert mod.index() is None
    with mod.beta() as db:
        assert json.loads(db.execute('SELECT dados FROM registros WHERE escola=1 AND ano=10').fetchone()['dados'])['500']=='8.5'
    flask.request.method='GET';flask.request.form={};flask.request.values={}
    with mod.fonte() as db:
        assert db.execute('SELECT situacao FROM aluno_matriculas WHERE aluno_id=500').fetchone()['situacao']=='Cursando'
    # Renderização Jinja real com layout mínimo, para validar componentes e filtros.
    from jinja2 import Environment, DictLoader, ChoiceLoader, FileSystemLoader
    env = Environment(loader=ChoiceLoader([
        DictLoader({'layout/base.html': '{% block titulo %}{% endblock %}{% block estilos %}{% endblock %}{% block conteudo %}{% endblock %}'}),
        FileSystemLoader(str(Path(__file__).parent / 'templates')),
    ]))
    env.globals.update(url_for=lambda *a,**kw: 'url',request=flask.request,session=flask.session)
    context=mod.index()
    html=env.get_template('diario_beta.html').render(**context)
    assert 'Registro de Frequência' in html and 'Aluno A' in html
    login(3,'Secretaria')
    cfg_context=mod.configuracoes()
    html_cfg=env.get_template('diario_config.html').render(**cfg_context)
    assert 'Datas dos bimestres' in html_cfg
    login(5,'Professor')
    with sqlite3.connect(original) as db:
        db.execute('INSERT INTO usuario_permissoes VALUES (5,\'Diário de Classe\',0)')
    erro(mod._usuario,403)
    print('OK: acessos por escola/turma/disciplina, coordenação, secretaria, admin, isolamento e negativa individual')
