"""Testes isolados V43 sem conexão com o banco de produção da Plataforma Educacional."""
import ast
import importlib.util
import json
import sqlite3
import sys
import tempfile
import types
from pathlib import Path
from contextlib import closing

HERE=Path(__file__).parent
SOURCE_TEST=HERE/'tests_diario_v21.py'
func=next(n for n in ast.parse(SOURCE_TEST.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='init_fixture')
exec(compile(ast.Module(body=[func],type_ignores=[]),str(SOURCE_TEST),'exec'))

class HTTPError(Exception):
    def __init__(self,status,message=''):
        super().__init__(message)
        self.status=status
class Form(dict):
    def getlist(self,k):
        val=self.get(k,[])
        return val if isinstance(val,list) else [val]
class Blueprint:
    def __init__(self,*a,**kw): pass
    def before_request(self,fun): return fun
    def route(self,*a,**kw): return lambda fun:fun
flask=types.ModuleType('flask')
flask.Blueprint=Blueprint
flask.abort=lambda status,msg='': (_ for _ in ()).throw(HTTPError(status,msg))
flask.current_app=types.SimpleNamespace(config={})
flask.session={}
flask.request=types.SimpleNamespace(values=Form(),form=Form(),args=Form(),method='GET')
flask.redirect=lambda url:('redirect',url)
flask.render_template=lambda name,**kw:dict(template=name,**kw)
flask.url_for=lambda name,**kw:'/'+name+'?'+'&'.join(f'{k}={v}' for k,v in kw.items())
flask.jsonify=lambda **kw:kw
sys.modules['flask']=flask
spec=importlib.util.spec_from_file_location('diario_experimental',HERE/'diario_experimental.py')
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

def req(data=None,post=False):
    obj=Form(data or {})
    flask.request.values=obj
    flask.request.args=Form() if post else obj
    flask.request.form=obj if post else Form()
    flask.request.method='POST' if post else 'GET'
def login(uid=5,role='Professor'):
    flask.session.clear()
    flask.session.update(usuario_id=uid,usuario_cargo=role,portal_csrf='TEST',ano_letivo_visualizado=2026)
def denied(action,status=403):
    try: action()
    except HTTPError as err: assert err.status==status,(err.status,status)
    else: raise AssertionError('Deveria bloquear com HTTP %s'%status)

with tempfile.TemporaryDirectory() as td:
    source=Path(td)/'principal.sqlite3'
    init_fixture(str(source))
    with sqlite3.connect(source) as c:
        c.executescript("""CREATE TABLE horario_periodos (id INTEGER PRIMARY KEY,escola_id INTEGER,turno TEXT,dia INTEGER,ordem INTEGER,inicio TEXT,fim TEXT,tipo TEXT);
        CREATE TABLE horario_grade (escola_id INTEGER,turma_id INTEGER,periodo_id INTEGER,componente_id INTEGER,professor_id INTEGER);
        INSERT INTO horario_periodos VALUES(901,1,'Matutino',3,2,'08:00','08:45','aula');
        INSERT INTO horario_periodos VALUES(902,1,'Matutino',3,3,'08:45','09:30','aula');
        INSERT INTO horario_periodos VALUES(903,1,'Matutino',4,3,'08:45','09:30','aula');
        INSERT INTO horario_grade VALUES(1,100,901,1000,5);
        INSERT INTO horario_grade VALUES(1,100,902,1001,5);
        INSERT INTO horario_grade VALUES(1,100,903,1001,7);
        INSERT INTO professor_vinculos VALUES(5,100,1001);
        INSERT INTO professor_vinculos VALUES(7,100,1001);
        """)
    flask.current_app.config['DIARIO_FONTE']=str(source)
    with closing(mod.beta()) as b,b:
        b.execute('INSERT INTO configuracoes VALUES(1,10,?)',(json.dumps({'dias_semana':[1,2,3,4,5],'permitir_justificada':True}),))
        b.execute("INSERT INTO periodos(escola,ano,numero,inicio,fim) VALUES(1,10,4,'2026-11-01','2026-12-31')")
    login()
    params={'tipo':'frequencia','modo_frequencia':'consolidada','escola':'1','turma':'100','bimestre':'4','professor_consolidada':'5'}
    req(params)
    ctx=mod.index()
    target=next(r for r in ctx['datas_consolidadas'] if r['data']=='2026-12-23')
    assert target['estados']['500']=='' and target['aulas']==2
    changes=[{'data':'2026-12-16','aluno':'500','valor':'P'},{'data':'2026-12-23','aluno':'500','valor':'P'}]
    payload=dict(params,csrf_token='TEST',alteracoes_json=json.dumps(changes))
    req(payload,True)
    result=mod.salvar_grade_frequencia_consolidada()
    assert result['ok'] and result['alteradas']==2 and result['aulas']==4,result
    with closing(mod.beta()) as b:
        old=b.execute("SELECT componente,chave,dados FROM registros WHERE tipo='frequencia' ORDER BY chave,componente").fetchall()
        assert len(old)==4 and all(json.loads(r['dados'])=={'500':'P'} for r in old)
        assert {r['componente'] for r in old}=={1000,1001}
    req(params)
    refreshed=mod.index()
    assert next(r for r in refreshed['datas_consolidadas'] if r['data']=='2026-12-23')['estados']['500']=='P'
    # V48: presença em uma aula + outra sem registro NÃO configura divergência.
    with closing(mod.beta()) as b,b:
        b.execute("UPDATE registros SET dados=? WHERE componente=1000 AND chave LIKE '2026-12-23@%'",(json.dumps({}),))
    req(params)
    partial=next(r for r in mod.index()['datas_consolidadas'] if r['data']=='2026-12-23')
    assert partial['estados']['500']=='P',partial
    assert partial['parciais']['500'] is True,partial
    assert partial['detalhes']['500']=={'registradas':1,'total':2},partial
    # Clicar no estado parcial sem trocar a presença envia o mesmo P para
    # completar somente a aula pendente, sem precisar autorizar sobrescrita.
    req(dict(payload,alteracoes_json=json.dumps([{'data':'2026-12-23','aluno':'500','valor':'P'}])),True)
    result=mod.salvar_grade_frequencia_consolidada()
    assert result['ok'] and result['aulas']==2,result
    req(params)
    complete=next(r for r in mod.index()['datas_consolidadas'] if r['data']=='2026-12-23')
    assert complete['estados']['500']=='P' and not complete['parciais']['500'],complete
    # Divergência verdadeira (F e P) deve permanecer visível.

    with closing(mod.beta()) as b,b:
        b.execute("UPDATE registros SET dados=? WHERE componente=1000 AND chave LIKE '2026-12-23@%'",(json.dumps({'500':'F'}),))
    req(params)
    different=mod.index()
    assert next(r for r in different['datas_consolidadas'] if r['data']=='2026-12-23')['estados']['500']=='M'
    req(dict(payload,alteracoes_json=json.dumps([{'data':'2026-12-23','aluno':'500','valor':'F'}])),True)
    conflict=mod.salvar_grade_frequencia_consolidada()
    assert conflict[1]==409 and conflict[0]['conflito'],conflict
    with closing(mod.beta()) as b:
        statuses={r['componente']:json.loads(r['dados'])['500'] for r in b.execute("SELECT componente,dados FROM registros WHERE chave LIKE '2026-12-23@%'")}
        assert statuses=={1000:'F',1001:'P'},statuses
    req(dict(payload,alteracoes_json=json.dumps([{'data':'2026-12-23','aluno':'500','valor':'F'}]),sobrescrever_consolidada='1'),True)
    assert mod.salvar_grade_frequencia_consolidada()['ok']
    with closing(mod.beta()) as b:
        statuses={r['componente']:json.loads(r['dados'])['500'] for r in b.execute("SELECT componente,dados FROM registros WHERE chave LIKE '2026-12-23@%'")}
        assert statuses=={1000:'F',1001:'F'},statuses
    # Data pertencente a outro docente no mesmo turno: rejeitar sem salvamentos parciais.
    req(dict(payload,alteracoes_json=json.dumps([{'data':'2026-12-23','aluno':'500','valor':'P'},
             {'data':'2026-12-24','aluno':'500','valor':'P'}]),sobrescrever_consolidada='1'),True)
    bad=mod.salvar_grade_frequencia_consolidada()
    assert bad[1]==400 and not bad[0]['ok'],bad
    with closing(mod.beta()) as b:
        assert not b.execute("SELECT 1 FROM registros WHERE chave LIKE '2026-12-24@%'").fetchone()
    # Impedir outro professor de editar os registros.
    login(7,'Professor')
    req(dict(payload,alteracoes_json=json.dumps([{'data':'2026-12-23','aluno':'500','valor':'P'}])),True)
    other=mod.salvar_grade_frequencia_consolidada()
    assert other[1]==403,other
    login(5,'Professor')
    req(dict(payload,csrf_token='ERRADO'),True)
    forged=mod.salvar_grade_frequencia_consolidada()
    assert forged[1]==403,forged
    # Tela renderizada contém a grade em matriz e os registros existentes.
    from jinja2 import Environment,FileSystemLoader
    env=Environment(loader=FileSystemLoader(str(HERE/'templates')))
    req(params)
    page=mod.index()
    template=(HERE/'templates'/'diario_beta.html').read_text().replace("{% extends 'layout/base.html' %}",'',1)
    html=env.from_string(template).render(**page,request=flask.request,session=flask.session,url_for=flask.url_for)
    assert 'dc-consolidated-attend-matrix' in html and 'data-dc-date="2026-12-23"' in html
    assert 'dc-consolidated-cell' in html and 'data-original="F"' in html
    assert 'select name="componente"' not in html
    print('V48 OK: presença parcial ≠ divergência, preenchimento seguro, conflitos e HTML.')
