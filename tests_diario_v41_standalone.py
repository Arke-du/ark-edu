"""V41: validação offline sem dependência de Flask instalado neste ambiente."""
import ast, importlib.util, sqlite3, tempfile, types, sys, json, hashlib
from pathlib import Path
from datetime import date
from contextlib import closing
from jinja2 import Environment, FileSystemLoader
here=Path(__file__).parent
node=next(n for n in ast.parse((here/'tests_diario_v21.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='init_fixture')
exec(compile(ast.Module(body=[node],type_ignores=[]),'<fixture>','exec'))
class HttpError(Exception):
 def __init__(self,status,message=''):super().__init__(message);self.status=status
class Form(dict):
 def getlist(self,k):
  v=self.get(k,[]);return v if isinstance(v,list) else [v]
class BP:
 def __init__(self,*a,**kw):pass
 def before_request(self,f):return f
 def route(self,*a,**kw):return lambda f:f
flask=types.ModuleType('flask')
flask.Blueprint=BP
flask.abort=lambda code,msg='': (_ for _ in ()).throw(HttpError(code,msg))
flask.current_app=types.SimpleNamespace(config={})
flask.session={}
flask.request=types.SimpleNamespace(values=Form(),form=Form(),args=Form(),method='GET')
flask.redirect=lambda url:('redirect',url)
flask.render_template=lambda name,**kw:{'template':name,**kw}
flask.url_for=lambda name,**kw:'/'+name+'?'+'&'.join(f'{k}={v}' for k,v in kw.items())
flask.jsonify=lambda **kw:kw
sys.modules['flask']=flask
spec=importlib.util.spec_from_file_location('diario_experimental',here/'diario_experimental.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
checks=[]
def check(ok,label):
 assert ok,label
 checks.append(label)
def req(data={},post=False):
 obj=Form(data)
 flask.request.values=obj;flask.request.args=Form() if post else obj
 flask.request.form=obj if post else Form();flask.request.method='POST' if post else 'GET'
def login(uid=5,cargo='Professor'):
 flask.session.clear();flask.session.update(usuario_id=uid,usuario_cargo=cargo,portal_csrf='TEST')
def blocked(action,code):
 try:action()
 except HttpError as ex:check(ex.status==code,'HTTP %d protegido'%code)
 else:raise AssertionError('Não bloqueou operação esperada: '+str(code))
with tempfile.TemporaryDirectory() as tmp:
 source=Path(tmp)/'original.sqlite3';init_fixture(str(source))
 with sqlite3.connect(source) as b:
  b.executescript('''
   CREATE TABLE horario_periodos (id INTEGER PRIMARY KEY,escola_id INTEGER,turno TEXT,dia INTEGER,ordem INTEGER,inicio TEXT,fim TEXT,tipo TEXT);
   CREATE TABLE horario_grade (escola_id INTEGER,turma_id INTEGER,periodo_id INTEGER,componente_id INTEGER,professor_id INTEGER);
   INSERT INTO horario_periodos VALUES (901,1,'Matutino',3,2,'08:00','09:00','aula');
   INSERT INTO horario_grade VALUES(1,100,901,1000,5);
  ''')
 flask.current_app.config['DIARIO_FONTE']=str(source)
 oficial=hashlib.sha256(source.read_bytes()).hexdigest()
 login(3,'Secretaria');req()
 cfg=mod.configuracoes();check(cfg['e'] is None and cfg['a'] is None,'Configurações começam sem escola ou ano')
 login(5,'Professor');req()
 grade=mod.index();check(grade['e'] is None and grade['a'] is None,'Diário começa com filtros vazios')
 login(3,'Secretaria')
 dados=dict(csrf_token='TEST',escola='1',ano='10',nota_maxima='10',permitir_justificada='on',dias_semana=['1','2','3','4','5'],inicio_4='2026-01-01',fim_4='2026-12-31',prazo_geral_4='2026-12-31',restringir_datas='on',excecoes_json='[]')
 req(dados,True)
 result=mod.configuracoes();check(result[0]=='redirect','Calendário salva com prazo único')
 with closing(mod.beta()) as b:
  cfg,per=mod._config(b,1,10)
  check(per[4]['prazo_geral']=='2026-12-31' and len({per[4]['prazo_'+x] for x in ('notas','conteudo','frequencia')})==1,'Um prazo para as três áreas')
  b.execute("INSERT INTO avaliacao_regras VALUES (1,10,100,1000,4,2,'(N1+N2)/2')");b.commit()
 login()
 base=dict(csrf_token='TEST',escola='1',ano='10',turma='100',componente='1000',bimestre='4')
 req(dict(base,aluno='500',avaliacao='1',valor='7,5'),True)
 one=mod.salvar_nota_automatica();check(one['ok'] and one['media'] is None and one['resumo']['preenchidos']==1,'Nota parcial salva sem criar média incorreta')
 req(dict(base,aluno='500',avaliacao='2',valor='8,5'),True)
 two=mod.salvar_nota_automatica();check(two['media']==8.0 and two['resumo']['percentual']==100,'Média recalculada ao preencher N2')
 req(dict(base,aluno='500',avaliacao='2',valor=''),True)
 cleared=mod.salvar_nota_automatica();check(cleared['media'] is None and cleared['resumo']['pendentes']==1,'Limpar nota recalcula pendências')
 req(dict(base,alteracoes_json=json.dumps([dict(aluno=500,avaliacao=1,valor='9,0'),dict(aluno=500,avaliacao=2,valor='7,0')])),True)
 bres=mod.salvar_notas_lote();check(bres['medias']['500']==8.0 and bres['atualizadas']==2,'Lançamento em lote salva em uma transação')
 req(dict(base,aluno='600',avaliacao='1',valor='10'),True)
 blocked(mod.salvar_nota_automatica,403)
 req(dict(base,aluno='500',avaliacao='3',valor='10'),True)
 blocked(mod.salvar_nota_automatica,400)
 req(dict(base,aluno='500',avaliacao='1',valor='11'),True)
 blocked(mod.salvar_nota_automatica,400)
 req(dict(base,alteracoes_json=json.dumps([dict(aluno=500,avaliacao=1,valor='2'),dict(aluno=600,avaliacao=2,valor='3')])),True)
 blocked(mod.salvar_notas_lote,403)
 with closing(mod.beta()) as b:
  check(b.execute('SELECT valor FROM avaliacao_notas WHERE aluno=500 AND avaliacao=1').fetchone()[0]==9.0,'Lote inválido não modifica nota existente')
 req(dict(base,chave='2026-12-23@901',texto='Revisão dos conteúdos de História.'),True)
 cont=mod.salvar_conteudo_automatico();check(cont['ok'] and cont['preenchido'],'Conteúdo salva pela aula real da grade')
 req(dict(base,chave='2026-12-24@901',texto='Tentativa fora da grade'),True)
 blocked(mod.salvar_conteudo_automatico,403)
 req(dict(base,chave='2026-12-23@901',texto=''),True)
 empty=mod.salvar_conteudo_automatico();check(not empty['preenchido'],'Conteúdo apagado mantém registro vazio e pendência')
 req(dict(base,chave='2026-12-23@901',texto='Métodos e conceitos'),True)
 mod.salvar_conteudo_automatico()
 req(dict(base,tipo='conteudo'),False)
 get=mod.index();check(get['resumo']['preenchidos']==1 and get['resumo']['aulas']>0,'Lista de conteúdos projeta datas reais por bimestre')
 login(6,'Professor');req(dict(base,chave='2026-12-23@901',texto='Invasão'),True)
 blocked(mod.salvar_conteudo_automatico,403)
 login(5,'Professor');req(dict(base,tipo='notas'),False)
 preview=mod.index()
 check(preview['regra']['quantidade']==2,'Regra de avaliação preservada')
 check(hashlib.sha256(source.read_bytes()).hexdigest()==oficial,'Banco oficial permanece intocado')
 for name in ['diario_beta.html','diario_config.html','diario_avaliacoes.html']:
  Environment(loader=FileSystemLoader(str(here/'templates'))).get_template(name)
 check(True,'Templates Jinja compilados')
print(f'OK: {len(checks)} verificações V41.\n'+'\n'.join(' - '+x for x in checks))
