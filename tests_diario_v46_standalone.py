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
        b.execute("INSERT INTO configuracoes VALUES(1,10,?)",(json.dumps({'dias_semana':[1,2,3,4,5],'permitir_justificada':True}),))
        b.execute("INSERT INTO periodos(escola,ano,numero,inicio,fim) VALUES(1,10,4,'2026-11-01','2026-12-31')")
    login()
    req({'tipo':'frequencia','modo_frequencia':'consolidada','escola':'1','turma':'100','bimestre':'4'})
    ctx=mod.index()
    assert ctx['professor_consolidada']==5 and ctx['modo_frequencia']=='consolidada',ctx
    assert any(r['data']=='2026-12-23' and r['aulas']==2 and r['disciplinas']==2 for r in ctx['datas_consolidadas']),ctx['datas_consolidadas']
    assert ctx['data_consolidada_selecionada'] in {r['data'] for r in ctx['datas_consolidadas']}
    req({'tipo':'frequencia','modo_frequencia':'consolidada','escola':'1','turma':'100',
         'bimestre':'4','data_consolidada':'2026-12-23','professor_consolidada':'5'})
    preview=mod.previa_frequencia_consolidada()
    assert preview['ok'] and len(preview['aulas'])==2,preview
    req({'csrf_token':'TEST','tipo':'frequencia','modo_frequencia':'consolidada',
         'escola':'1','turma':'100','bimestre':'4','data_consolidada':'2026-12-23',
         'professor_consolidada':'5','valores_json':json.dumps({'500':'P'})},True)
    saved=mod.salvar_frequencia_consolidada()
    assert 'modo_frequencia=consolidada' in saved[1],saved
    with closing(mod.beta()) as b:
        aulas=b.execute("SELECT componente FROM registros WHERE tipo='frequencia' AND chave LIKE '2026-12-23@%' ORDER BY componente").fetchall()
        assert [r['componente'] for r in aulas]==[1000,1001],aulas
    req({'tipo':'frequencia','modo_frequencia':'disciplina','escola':'1','turma':'100',
         'componente':'1000','bimestre':'4'})
    by_subject=mod.index()
    assert by_subject['modo_frequencia']=='disciplina' and by_subject['aulas_periodo']
    req({'tipo':'frequencia','modo_frequencia':'consolidada','escola':'1','turma':'200','bimestre':'4'})
    denied(mod.index)
    login(2,'Administrador da Instituição')
    req({'tipo':'frequencia','modo_frequencia':'consolidada','escola':'1','turma':'100','bimestre':'4'})
    admin=mod.index()
    assert admin['professor_consolidada'] is None,admin['professor_consolidada']
    req({'tipo':'frequencia','modo_frequencia':'consolidada','escola':'1','turma':'100',
         'professor_consolidada':'7','bimestre':'4'})
    admin=mod.index()
    assert any(r['data']=='2026-12-24' for r in admin['datas_consolidadas'])
    assert not any(r['data']=='2026-12-23' for r in admin['datas_consolidadas'])
    req({'tipo':'frequencia','modo_frequencia':'consolidada','escola':'1','turma':'100',
         'professor_consolidada':'6','bimestre':'4'})
    denied(mod.index)
    from jinja2 import Environment,FileSystemLoader
    env=Environment(loader=FileSystemLoader(str(HERE/'templates')))
    env.get_template('diario_beta.html')
    template=(HERE/'templates'/'diario_beta.html').read_text().replace("{% extends 'layout/base.html' %}",'',1)
    req({'tipo':'frequencia','modo_frequencia':'consolidada','escola':'1','turma':'100',
         'professor_consolidada':'7','bimestre':'4'})
    admin=mod.index()
    html=env.from_string(template).render(**admin,request=flask.request,session=flask.session,url_for=flask.url_for)
    assert 'Datas das aulas geradas' in html and 'data-dc-date=' in html
    assert 'select name="componente"' not in html,html[:1500]
    assert 'Consolidada por data' in html
    req({'tipo':'frequencia','modo_frequencia':'disciplina','escola':'1','turma':'100',
         'componente':'1000','bimestre':'4'})
    normal=mod.index()
    html=env.from_string(template).render(**normal,request=flask.request,session=flask.session,url_for=flask.url_for)
    assert 'select name="componente"' in html and 'Frequência por aula e data' in html
    assert 'Datas das aulas geradas' not in html
print('V46 OK: escolha nos filtros, datas automáticas, consolidação multicomponente, segurança e HTML.')
