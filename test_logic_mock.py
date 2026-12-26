"""Unit-level route simulations without Flask, unavailable in the offline image."""
import sys, sqlite3, os, tempfile, types, traceback
sys.path.insert(0,'/mnt/data/arkv26work')
class AbortError(Exception):
 def __init__(self,status):self.status=status

def abort(status):raise AbortError(status)
class Form(dict):
 def getlist(self,name):
  v=self.get(name,[])
  return v if isinstance(v,list) else [v]
class Req:
 def __init__(self):self.form=Form();self.values={};self.args={};self.method='GET'
request=Req();session={}
fl=types.ModuleType('flask');fl.abort=abort;fl.flash=lambda *a:None;fl.request=request;fl.session=session
fl.redirect=lambda s:('redirect',s)
fl.render_template=lambda t,**kw:(t,kw)
fl.url_for=lambda name,**kw:name+('?'+'&'.join(f'{k}={v}' for k,v in kw.items()) if kw else '')
sys.modules['flask']=fl
pa=types.ModuleType('portal_aluno');pa.preparar_enunciado_html_aluno=lambda x:x;sys.modules['portal_aluno']=pa
from ark_play_pedagogico import init_ark_play_pedagogico
class MockApp:
 def __init__(self):self.routes={}
 def route(self,path,**k):return self.dec(path)
 def get(self,path):return self.dec(path)
 def post(self,path):return self.dec(path)
 def dec(self,path):
  def wrap(fn):self.routes[fn.__name__]=fn;return fn
  return wrap

def test():
 with tempfile.TemporaryDirectory() as folder:
  fp=os.path.join(folder,'escola.sqlite3')
  with sqlite3.connect(fp) as db:
   db.executescript('''
   CREATE TABLE escolas(id integer primary key,nome_instituicao text);
   CREATE TABLE turmas(id integer primary key,nome text,escola_id int);
   CREATE TABLE alunos(id integer primary key,nome text,turma_id int,escola_id int);
   CREATE TABLE acessos_alunos(aluno_id integer,ativo int,versao text);
   CREATE TABLE cargos(id integer primary key,nome text);
   CREATE TABLE usuarios(id integer primary key,escola_id int,ativo int,tipo_conta text,cargo_id int);
   CREATE TABLE professor_vinculos(professor_id int,turma_id int,componente_id int);
   CREATE TABLE professor_componentes(professor_id int,turma_id int,componente_id int,escola_id int);
   CREATE TABLE coordenador_turmas(usuario_id int,turma_id int);
   CREATE TABLE componentes_curriculares(id integer primary key,nome text,escola_id int,ativo int);
   CREATE TABLE questoes(id integer primary key,disciplina text,assunto text,habilidade text,tipo_questao text,
     enunciado text,alternativas_json text,alternativa_a text,alternativa_b text,alternativa_c text,alternativa_d text,correta text,respostas_corretas text,escola_id int,dificuldade text);
   CREATE TABLE registros_oficiais(aluno_id int,nota real,situacao text);
   INSERT INTO escolas VALUES (1,'Escola Um'),(2,'Escola Dois');
   INSERT INTO turmas VALUES (1,'5 B',1),(2,'6 A',2);
   INSERT INTO alunos VALUES (11,'Estudante',1,1),(12,'Outra escola',2,2);
   INSERT INTO acessos_alunos VALUES (11,1,'abc'),(12,1,'xyz');
   INSERT INTO cargos VALUES (1,'Professor'),(2,'Administrador Geral');
   INSERT INTO usuarios VALUES (5,1,1,NULL,1),(6,2,1,NULL,1),(9,NULL,1,NULL,2);
   INSERT INTO professor_vinculos VALUES (5,1,44);
   INSERT INTO componentes_curriculares VALUES (44,'Matemática',1,1),(88,'Matemática',2,1);
   INSERT INTO registros_oficiais VALUES (11,7.0,'Cursando');
   INSERT INTO questoes VALUES (101,'Matemática','Frações','EF05MA01','multipla_escolha','Quanto é 1 + 1?','[{"letra":"A","texto":"1"},{"letra":"B","texto":"2"},{"letra":"C","texto":"3"},{"letra":"D","texto":"4"}]','1','2','3','4','B','["B"]',1,'Fácil');
   INSERT INTO questoes VALUES (102,'Matemática','Frações','EF05MA01','multipla_escolha','Quanto é 2 + 2?',NULL,'1','2','3','4','D','["D"]',1,'Fácil');
   ''')
  def conectar():
   c=sqlite3.connect(fp);c.row_factory=sqlite3.Row;return c
  app=MockApp();init_ark_play_pedagogico(app,conectar,fp)
  def call(endpoint, args=None, form=None):
   request.values=args or {};request.args=args or {};request.form=Form(form or {});request.method='POST' if form is not None else 'GET'
   return app.routes[endpoint](**({'missao_id':args.pop('_missao_id')} if args and '_missao_id' in args else {}))
  def fails(code,fn):
   try:fn()
   except AbortError as e:assert e.status==code,(e.status,code)
   else:assert False,'did not fail'
  session.clear();session.update(usuario_id=5,usuario_cargo='Professor',portal_csrf='csrf-test')
  assert call('ark_play_professor')[0]=='ark_play/professor.html'
  assert call('ark_play_criar',{'turma_id':'1','componente_id':'44'})[1]['questoes']
  request.values={'turma_id':'1','componente_id':'44'}
  request.form=Form({'portal_csrf':'csrf-test','titulo':'Revisando frações','instrucao':'Pratique','questoes':['101','102'],'explicacao_101':'1+1 = 2'})
  request.method='POST'
  r=app.routes['ark_play_criar']()
  assert r[0]=='redirect',r
  with sqlite3.connect(fp+'.ark-play-pedagogico.sqlite3') as db:
   mid=db.execute('SELECT id FROM missoes').fetchone()[0]
   assert db.execute('SELECT COUNT(*) FROM itens').fetchone()[0]==2
  assert call('ark_play_relatorio',{'_missao_id':mid})[0]=='ark_play/relatorio.html'
  session.update(usuario_id=6,usuario_cargo='Professor')
  fails(403,lambda:call('ark_play_relatorio',{'_missao_id':mid}))
  session.clear();session.update(aluno_id=11,aluno_versao='abc',portal_csrf='student-csrf')
  assert call('ark_play_estudante')[0]=='ark_play/estudante.html'
  assert call('ark_play_missao',{'_missao_id':mid})[1]['pergunta']['id']==101
  fails(403,lambda:call('ark_play_responder',{'_missao_id':mid},{'portal_csrf':'wrong','questao_id':'101','resposta':'A'}))
  fails(409,lambda:call('ark_play_responder',{'_missao_id':mid},{'portal_csrf':'student-csrf','questao_id':'102','resposta':'D'}))
  assert call('ark_play_responder',{'_missao_id':mid},{'portal_csrf':'student-csrf','questao_id':'101','resposta':'A'})[0]=='redirect'
  assert call('ark_play_missao',{'_missao_id':mid,'resposta':'101'})[1]['feedback']['acertou']==False
  assert call('ark_play_responder',{'_missao_id':mid},{'portal_csrf':'student-csrf','questao_id':'102','resposta':'D'})[0]=='redirect'
  assert call('ark_play_revisoes')[0]=='ark_play/revisoes.html'
  with sqlite3.connect(fp+'.ark-play-pedagogico.sqlite3') as db:
   db.execute("UPDATE revisoes SET proxima_em='2024-01-01' WHERE questao_id=101");db.commit()
  assert call('ark_play_revisao_responder',form={'portal_csrf':'student-csrf','missao_id':str(mid),'questao_id':'101','questao_exibida_id':'102','resposta':'D'})[0]=='redirect'
  with sqlite3.connect(fp) as db:assert db.execute('select * from registros_oficiais').fetchone()==(11,7.0,'Cursando')
  session.update(aluno_id=12,aluno_versao='xyz')
  fails(403,lambda:call('ark_play_missao',{'_missao_id':mid}))
  session.clear();session.update(usuario_id=5,usuario_cargo='Professor')
  assert call('ark_play_relatorio',{'_missao_id':mid})[1]['participantes'][0]['respostas']==2
  # V26 - editar questões pedagógicas e validar 3 formatos.
  session.clear();session.update(usuario_id=5,usuario_cargo='Professor',portal_csrf='csrf-test')
  assert call('ark_play_questao_nova',{'turma_id':'1','componente_id':'44','tipo':'verdadeiro_falso'})[0]=='ark_play/questao_nova.html'
  result=call('ark_play_questao_nova',{'turma_id':'1','componente_id':'44','tipo':'verdadeiro_falso'},
     {'portal_csrf':'csrf-test','enunciado':'Uma metade vale 50 por cento?','habilidade':'EF05MA06','assunto':'Porcentagem',
      'explicacao':'Uma metade corresponde a cinquenta de cem.','correta_vf':'A'})
  assert result[0]=='redirect', result
  assert call('ark_play_questao_nova',{'turma_id':'1','componente_id':'44','tipo':'associacao'},
     {'portal_csrf':'csrf-test','enunciado':'Relacione operações e resultados','habilidade':'EF05MA06','assunto':'Operações',
      'explicacao':'Cada operação corresponde ao valor obtido no cálculo.',
      'termo_1':'2+2','definicao_1':'4', 'termo_2':'3+2','definicao_2':'5','termo_3':'4+2','definicao_3':'6'})[0]=='redirect'
  with sqlite3.connect(fp+'.ark-play-pedagogico.sqlite3') as g:
   rows=g.execute('SELECT id,tipo FROM questoes_play ORDER BY id').fetchall()
   assert [r[1] for r in rows]==['verdadeiro_falso','associacao'],rows
   vf=-rows[0][0];assoc=-rows[1][0]
  assert len(call('ark_play_criar',{'turma_id':'1','componente_id':'44','tipo_jogo':'verdadeiro_falso'})[1]['questoes'])==1
  assert len(call('ark_play_criar',{'turma_id':'1','componente_id':'44','tipo_jogo':'associacao'})[1]['questoes'])==1
  assert call('ark_play_criar',{'turma_id':'1','componente_id':'44','tipo_jogo':'verdadeiro_falso'},
     {'portal_csrf':'csrf-test','titulo':'Desafio verdadeiro ou falso','questoes':[str(vf)]})[0]=='redirect'
  assert call('ark_play_criar',{'turma_id':'1','componente_id':'44','tipo_jogo':'associacao'},
     {'portal_csrf':'csrf-test','titulo':'Associar conceitos matematicos','questoes':[str(assoc)]})[0]=='redirect'
  with sqlite3.connect(fp+'.ark-play-pedagogico.sqlite3') as g:
   vfmid,assocmid=[r[0] for r in g.execute('SELECT id FROM missoes ORDER BY id DESC LIMIT 2').fetchall()][::-1]
  session.clear();session.update(aluno_id=11,aluno_versao='abc',portal_csrf='student-csrf')
  assert call('ark_play_missao',{'_missao_id':vfmid})[1]['pergunta']['tipo']=='verdadeiro_falso'
  assert call('ark_play_responder',{'_missao_id':vfmid},{'portal_csrf':'student-csrf','questao_id':str(vf),'resposta':'A'})[0]=='redirect'
  assert call('ark_play_missao',{'_missao_id':assocmid})[1]['pergunta']['tipo']=='associacao'
  fails(400,lambda:call('ark_play_responder',{'_missao_id':assocmid},{'portal_csrf':'student-csrf','questao_id':str(assoc),
    'par_0':'0','par_1':'0','par_2':'2'}))
  assert call('ark_play_responder',{'_missao_id':assocmid},{'portal_csrf':'student-csrf','questao_id':str(assoc),
    'par_0':'0','par_1':'1','par_2':'2'})[0]=='redirect'
  with sqlite3.connect(fp+'.ark-play-pedagogico.sqlite3') as g:
   medals=[r[0] for r in g.execute('SELECT codigo FROM conquistas WHERE aluno_id=11')]
   assert 'primeira_missao' in medals,medals
   before=g.execute('SELECT COUNT(*) FROM conquistas').fetchone()[0]
  assert call('ark_play_estudante')[1]['pts']>=20
  assert call('ark_play_estudante')[1]['ganhos']
  with sqlite3.connect(fp+'.ark-play-pedagogico.sqlite3') as g:
   assert g.execute('SELECT COUNT(*) FROM conquistas').fetchone()[0]==before
  with sqlite3.connect(fp) as d:
   assert d.execute('SELECT * FROM registros_oficiais').fetchone()==(11,7.0,'Cursando')
  print('PASSOU V26: questões pedagógicas, 3 formatos, autorização, associação, conquistas únicas, preservação oficial')
  print('PASSOU: criação, vínculo, escola, CSRF, ordem das questões, resposta, revisão, relatório e isolamento de notas.')
test()
