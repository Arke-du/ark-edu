"""Integração offline sem Flask: permissões, grade, prazos, fórmulas e HTML renderizado."""
import ast, importlib.util, json, os, sqlite3, sys, tempfile, types, hashlib
from pathlib import Path
from datetime import date
from jinja2 import Environment, DictLoader, ChoiceLoader, FileSystemLoader, StrictUndefined
here=Path(__file__).parent
node=next(n for n in ast.parse((here/'tests_diario_v21.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='init_fixture')
exec(compile(ast.Module(body=[node],type_ignores=[]),'<fixture>','exec'))
class HttpError(Exception):
 def __init__(self,status,message=''):self.status=status;self.message=message
class BP:
 def __init__(self,*a,**k):pass
 def before_request(self,func):return func
 def route(self,*a,**kw):return lambda func:func
flask=types.ModuleType('flask')
flask.Blueprint=BP
flask.abort=lambda status,msg='': (_ for _ in ()).throw(HttpError(status,msg))
flask.current_app=types.SimpleNamespace(config={})
flask.session={}
flask.request=types.SimpleNamespace(values={},args={},form={},method='GET')
flask.redirect=lambda url: ('redirect',url)
flask.render_template=lambda name,**kw:{'template':name,**kw}
flask.url_for=lambda name,**kw:'/'+name+'?'+'&'.join(f'{k}={v}' for k,v in kw.items())
sys.modules['flask']=flask
spec=importlib.util.spec_from_file_location('diario_experimental',here/'diario_experimental.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

def login(uid,cargo):
 flask.session.clear();flask.session.update(usuario_id=uid,usuario_cargo=cargo,portal_csrf='abc')

def req(vals=None,post=False):
 vals=dict(vals or {});flask.request.values=vals
 flask.request.form=vals if post else {};flask.request.args=vals if not post else {}
 flask.request.method='POST' if post else 'GET'

def fails(fn,status):
 try:fn()
 except HttpError as err:assert err.status==status,(err.status,status,err.message)
 else:raise AssertionError('Esperava erro '+str(status))

with tempfile.TemporaryDirectory() as tmp:
 source=Path(tmp)/'app.db';init_fixture(str(source))
 with sqlite3.connect(source) as b:
  b.executescript('''
   CREATE TABLE horario_periodos (id INTEGER PRIMARY KEY,escola_id INTEGER,turno TEXT,dia INTEGER,ordem INTEGER,inicio TEXT,fim TEXT,tipo TEXT);
   CREATE TABLE horario_grade (escola_id INTEGER,turma_id INTEGER,periodo_id INTEGER,componente_id INTEGER,professor_id INTEGER);
   INSERT INTO horario_periodos VALUES (901,1,'Matutino',3,2,'08:00','09:00','aula'),(902,1,'Matutino',5,1,'07:00','08:00','aula');
   INSERT INTO horario_grade VALUES(1,100,901,1000,5),(1,100,902,1000,5);
  ''')
 flask.current_app.config['DIARIO_FONTE']=str(source)
 original_hash=hashlib.sha256(source.read_bytes()).hexdigest()
 assert mod._formula('MEDIA(N1,N2)',2,{1:8.0,2:6.0})==7.0
 assert mod._formula('(N1*2+N2)/3',2,{1:8,2:7})==7.67
 assert mod._formula('N1',1,{1:0.0})==0.0
 for expr in ['__IMPORT__(1)','N3','N1**2','N1.__class__','OPEN(1)','1/0']:
  try:mod._formula(expr,2)
  except (ValueError,LookupError):pass
  else:raise AssertionError('Fórmula inválida passou: '+expr)
 login(5,'Professor')
 req({'escola':'1','ano':'10','turma':'100','componente':'1000','tipo':'frequencia','semana':'2026-12-23'})
 doc=mod.index()
 assert len(doc['aulas'])==2 and doc['selecionada']['chave']=='2026-12-23@901', doc.get('aulas')
 assert doc['quadro'][0]['periodo_id']==901
 assert doc['total']==1
 chave='2026-12-23@901'
 form=dict(csrf_token='abc',escola='1',ano='10',turma='100',componente='1000',tipo='frequencia',chave=chave,semana='2026-12-23',aluno_500='P')
 req(form,True);assert mod.index()[0]=='redirect'
 with mod.beta() as b:
  assert json.loads(b.execute('SELECT dados FROM registros WHERE tipo="frequencia"').fetchone()[0])=={'500':'P'}
 req({'escola':'1','ano':'10','turma':'100','componente':'1000','tipo':'frequencia','chave':chave,'semana':'2026-12-23'})
 doc=mod.index();assert doc['progresso']==1 and doc['historico'][0]['quantidade']==1
 # V24: grade contínua de três semanas; lançamento de duas datas em uma transação.
 req({'escola':'1','ano':'10','turma':'100','componente':'1000','tipo':'frequencia','semana':'2026-12-23'})
 doc=mod.index(); assert len(doc['aulas_periodo'])>=3 and len(doc['dias_conteudo'])>=3
 fgrade=dict(csrf_token='abc',escola='1',ano='10',turma='100',componente='1000',tipo='frequencia',
             acao='salvar_grade',semana='2026-12-23',**{'freq_2026-12-23@901_500':'F','freq_2026-12-25@902_500':'J'})
 req(fgrade,True); assert mod.index()[0]=='redirect'
 with mod.beta() as b:
  assert json.loads(b.execute('SELECT dados FROM registros WHERE tipo="frequencia" AND chave=?',('2026-12-23@901',)).fetchone()[0])['500']=='F'
  assert json.loads(b.execute('SELECT dados FROM registros WHERE tipo="frequencia" AND chave=?',('2026-12-25@902',)).fetchone()[0])['500']=='J'
 # Formato compacto V24: apenas alterações enviadas em JSON, com validação por aula e estudante.
 compact=dict(csrf_token='abc',escola='1',ano='10',turma='100',componente='1000',tipo='frequencia',acao='salvar_grade',
              semana='2026-12-23',grade_json=json.dumps({'2026-12-25@902':{'500':'P'}}))
 req(compact,True);assert mod.index()[0]=='redirect'
 with mod.beta() as b:
  assert json.loads(b.execute('SELECT dados FROM registros WHERE tipo="frequencia" AND chave=?',('2026-12-25@902',)).fetchone()[0])['500']=='P'
 req({**compact,'grade_json':json.dumps({'2026-12-24@901':{'500':'P'}})},True);fails(mod.index,403)
 req({**compact,'grade_json':json.dumps({'2026-12-25@902':{'600':'P'}})},True);fails(mod.index,403)
 req({**compact,'grade_json':'not valid json'},True);fails(mod.index,400)
 # Chaves adicionais injetadas não produzem registros em datas não autorizadas.
 fgrade['freq_2026-12-24@901_500']='P'
 req(fgrade,True); mod.index()
 with mod.beta() as b:
  assert not b.execute('SELECT 1 FROM registros WHERE chave=?',('2026-12-24@901',)).fetchone()
 form['chave']='2026-12-24@901';req(form,True);fails(mod.index,403)
 form.update(tipo='conteudo',chave=chave,texto='Estudo da História do Brasil')
 req(form,True);assert mod.index()[0]=='redirect'
 req({'escola':'1','ano':'10','turma':'100','componente':'1000','tipo':'conteudo','semana':'2026-12-23','chave':chave})
 doc=mod.index();assert 'História do Brasil' in doc['dados']['texto']
 # Conteúdos por dia: sobrescreve somente os horários autorizados do dia.
 cday=dict(csrf_token='abc',escola='1',ano='10',turma='100',componente='1000',tipo='conteudo',
           acao='salvar_dia',semana='2026-12-23',data='2026-12-23',chave='2026-12-23@901',texto_901='Atividade de leitura')
 req(cday,True);assert mod.index()[0]=='redirect'
 with mod.beta() as b:
  assert json.loads(b.execute('SELECT dados FROM registros WHERE tipo="conteudo" AND chave=?',('2026-12-23@901',)).fetchone()[0])['texto']=='Atividade de leitura'
 req({'escola':'1','ano':'10','turma':'100','componente':'1000','tipo':'conteudo','data':'2026-12-23','semana':'2026-12-23'})
 assert mod.index()['dia_selecionado']['completos']==1
 # Manipulação de escopo do professor rejeitada inclusive para regras de avaliação.
 req({'escola':'2'});fails(lambda:mod._contexto(mod._usuario()),403)
 req({'tipo':'situacao'});fails(mod.index,403)
 req({'escola':'1','ano':'10'});fails(mod.avaliacoes,403)
 login(1,'Administrador Geral')
 ruleform=dict(csrf_token='abc',escola='1',ano='10',bimestre='1',quantidade='2',formula='MEDIA(N1,N2)',turmas=['100'],componentes=['1000'])
 req(ruleform,True)
 # Fake request.form is dict; provide getlist as Werkzeug-like form.
 class FormDict(dict):
  def getlist(self,k):return self.get(k,[])
 flask.request.form=FormDict(ruleform);flask.request.values=ruleform
 assert mod.avaliacoes()[0]=='redirect'
 login(5,'Professor')
 noteform=dict(csrf_token='abc',escola='1',ano='10',turma='100',componente='1000',tipo='notas',chave='1',nota_500_1='8,0',nota_500_2='6,0')
 req(noteform,True);assert mod.index()[0]=='redirect'
 req({'escola':'1','ano':'10','turma':'100','componente':'1000','tipo':'notas','chave':'1'})
 doc=mod.index();assert doc['media_mapa']['500']==7.0 and doc['regra']['quantidade']==2
 login(1,'Administrador Geral')
 with mod.beta() as b,b:
  b.execute("INSERT INTO periodos(escola,ano,numero,inicio,fim,prazo_notas,prazo_conteudo,prazo_frequencia) VALUES (1,10,1,'2026-01-01','2026-12-31','2027-01-31','2027-01-30','2026-01-01') ON CONFLICT(escola,ano,numero) DO UPDATE SET prazo_frequencia='2026-01-01'")
 login(5,'Professor')
 req(form | {'chave':chave,'tipo':'frequencia'},True);fails(mod.index,403)
 # A consulta continua disponível após o prazo.
 req({'escola':'1','ano':'10','turma':'100','componente':'1000','tipo':'frequencia','chave':chave,'semana':'2026-12-23'})
 doc=mod.index();assert doc['progresso']==1
 assert hashlib.sha256(source.read_bytes()).hexdigest()==original_hash,'O banco oficial foi alterado!'
 env=Environment(loader=ChoiceLoader([DictLoader({'layout/base.html':'{% block titulo %}{% endblock %}{% block estilos %}{% endblock %}{% block conteudo %}{% endblock %}'}),FileSystemLoader(str(here/'templates'))]))
 env.globals.update(url_for=flask.url_for,session=flask.session,request=flask.request)
 for template,context in [('diario_beta.html',doc)]:
  rendered=env.get_template(template).render(**context)
  assert 'Frequência por aula e data' in rendered and 'Salvar frequência' in rendered and 'Aluno A' in rendered
 login(1,'Administrador Geral')
 req({'escola':'1','ano':'10'})
 cfg=mod.configuracoes();rules=mod.avaliacoes()
 html_cfg=env.get_template('diario_config.html').render(**cfg)
 html_rules=env.get_template('diario_avaliacoes.html').render(**rules)
 assert 'Prazo final para lançamento' in html_cfg
 assert 'Regras de avaliação' in html_rules and 'MEDIA(N1,N2)' in html_rules
 print('OK V24: frequência horizontal em lote, conteúdos por dia, escopo por professor, fórmula segura, prazos, render Jinja e isolamento oficial')
