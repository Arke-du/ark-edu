"""V27: non-production isolated tests; require only stdlib + Jinja2."""
import sys,types,sqlite3,tempfile,os,datetime,importlib
from pathlib import Path
F=types.ModuleType('flask')
F.session={}
F.request=types.SimpleNamespace(form={},args={},values={},method='GET')
F.abort=lambda code: (_ for _ in ()).throw(PermissionError(code))
F.flash=lambda *a: None
F.redirect=lambda dest,code=302: ('redirect',dest,code)
F.render_template=lambda tmpl,**kwargs:(tmpl,kwargs)
F.url_for=lambda name,**kwargs:'/'+name+('/'+str(kwargs['missao_id']) if 'missao_id' in kwargs else '')
sys.modules['flask']=F
# Provide only safe question sanitizer for import.
P=types.ModuleType('portal_aluno')
P.preparar_enunciado_html_aluno=lambda t:t
sys.modules['portal_aluno']=P
sys.path.insert(0,str(Path(__file__).parent))
import ark_play_pedagogico as ark
from jinja2 import Environment, FileSystemLoader

def run():
  with tempfile.TemporaryDirectory() as d:
    path=Path(d)/'school.db'
    conn=sqlite3.connect(path);conn.executescript('''
    CREATE TABLE escolas (id INTEGER PRIMARY KEY,nome_instituicao TEXT);
    CREATE TABLE turmas(id INTEGER PRIMARY KEY,escola_id INTEGER,nome TEXT);
    CREATE TABLE alunos(id INTEGER PRIMARY KEY,escola_id INTEGER,turma_id INTEGER,nome TEXT);
    CREATE TABLE acessos_alunos(aluno_id INTEGER,versao TEXT,ativo INTEGER);
    CREATE TABLE usuarios(id INTEGER PRIMARY KEY,escola_id INTEGER,ativo INTEGER,tipo_conta TEXT,cargo_id INTEGER);
    CREATE TABLE cargos(id INTEGER PRIMARY KEY,nome TEXT);
    CREATE TABLE professor_vinculos(professor_id INTEGER,turma_id INTEGER,componente_id INTEGER);
    CREATE TABLE professor_componentes(professor_id INTEGER,turma_id INTEGER,componente_id INTEGER,escola_id INTEGER);
    CREATE TABLE coordenador_turmas(usuario_id INTEGER,turma_id INTEGER);
    CREATE TABLE componentes_curriculares(id INTEGER PRIMARY KEY,escola_id INTEGER,nome TEXT,ativo INTEGER);
    CREATE TABLE questoes(id INTEGER PRIMARY KEY,escola_id INTEGER,disciplina TEXT,tipo_questao TEXT,enunciado TEXT,
        assunto TEXT,habilidade TEXT,dificuldade TEXT,alternativas_json TEXT,respostas_corretas TEXT,
        alternativa_a TEXT,alternativa_b TEXT,alternativa_c TEXT,alternativa_d TEXT,correta TEXT);
    INSERT INTO escolas VALUES(1,'Teste'),(2,'Outra');
    INSERT INTO turmas VALUES(1,1,'5º B'),(2,2,'5º C');
    INSERT INTO alunos VALUES(10,1,1,'Estudante'),(20,2,2,'Outro');
    INSERT INTO acessos_alunos VALUES(10,'token',1),(20,'token2',1);
    INSERT INTO cargos VALUES(1,'Professor');
    INSERT INTO usuarios VALUES(8,1,1,'normal',1);
    INSERT INTO professor_vinculos VALUES(8,1,40);
    INSERT INTO componentes_curriculares VALUES(40,1,'Matemática',1);
    INSERT INTO questoes VALUES (1,1,'Matemática','multipla_escolha','Quanto é 2+2?','Soma','EF05MA01','Fácil',
       '[{"letra":"A","texto":"4"},{"letra":"B","texto":"5"}]','["A"]','','','','','');
    '''); conn.commit();conn.close()
    class APP:
      def __init__(self):self.routes={}
      def get(self,r):return self.route(r,methods=['GET'])
      def post(self,r):return self.route(r,methods=['POST'])
      def route(self,r,methods=None):
        def dec(fn):self.routes[(r,tuple(methods or ['GET']))]=fn;return fn
        return dec
    app=APP()
    ark.init_ark_play_pedagogico(app,lambda:sqlite3.connect(path),str(path))
    F.session.update(aluno_id=10,aluno_versao='token')
    screen=app.routes[('/aluno/ark-play',('GET',))]()
    assert screen[0]=='ark_play/estudante.html'
    gp=Path(str(path)+'.ark-play-pedagogico.sqlite3')
    with sqlite3.connect(gp) as g:
      assert {'inicio_em','fim_em'}.issubset({x[1] for x in g.execute('PRAGMA table_info(missoes)')})
      now=ark.agora_play()
      yesterday=(now-datetime.timedelta(days=1)).isoformat(timespec='minutes')
      tomorrow=(now+datetime.timedelta(days=1)).isoformat(timespec='minutes')
      g.execute("INSERT INTO missoes(escola_id,turma_id,componente_id,disciplina,titulo,criado_por,inicio_em,fim_em) VALUES (1,1,40,'Matemática','Missão em dia',8,?,?)",(yesterday,tomorrow))
      g.execute('INSERT INTO itens VALUES(1,1,0,\'\')')
      g.commit()
      m=g.execute('SELECT * FROM missoes WHERE id=1').fetchone();g.row_factory=sqlite3.Row;m=g.execute('SELECT * FROM missoes WHERE id=1').fetchone()
      assert ark.estado_missao(m,0,1)=='pendente'
      assert ark.estado_missao(m,1,1)=='concluida'
      assert ark.estado_missao({'inicio_em':tomorrow,'fim_em':None},0,1)=='agendada'
      assert ark.estado_missao({'inicio_em':None,'fim_em':yesterday},0,1)=='perdida'
      g.execute("INSERT INTO respostas VALUES(1,10,1,'A',1,CURRENT_TIMESTAMP)")
      g.commit()
    resumo=ark.consultar_resumo_ark_play(path,{'id':10,'escola_id':1,'turma_id':1})
    assert resumo['pontos']==10 and resumo['concluidas']==1,resumo
    resumo2=ark.consultar_resumo_ark_play(path,{'id':20,'escola_id':2,'turma_id':2})
    assert resumo2['pontos']==0 and resumo2['concluidas']==0,resumo2
    # Professor: banco filtrado por turma/disciplina, prazo em pt-BR e publicação.
    F.session.clear();F.session.update(usuario_id=8,usuario_cargo='Professor',portal_csrf='ok')
    F.request.values={'turma_id':'1','componente_id':'40','tipo_jogo':'classica'}
    F.request.method='GET'
    create=app.routes[('/ark-play/pedagogico/criar',('GET','POST'))]
    page=create()
    assert page[0]=='ark_play/criar.html' and page[1]['banco_visivel'][0]['correta']=='A'
    class Form(dict):
      def getlist(self,key):return ['1'] if key=='questoes' else []
    dt0=(ark.agora_play()-datetime.timedelta(minutes=5)).strftime('%d/%m/%Y %H:%M')
    dt1=(ark.agora_play()+datetime.timedelta(hours=2)).strftime('%d/%m/%Y %H:%M')
    F.request.method='POST'
    F.request.form=Form(portal_csrf='ok',titulo='Missão de Matemática',instrucao='',inicio_br=dt0,fim_br=dt1)
    created=create()
    assert created[0]=='redirect',created
    with sqlite3.connect(gp) as g:
      row=g.execute('SELECT inicio_em,fim_em FROM missoes WHERE id=2').fetchone()
      assert row[0].startswith(ark.agora_play().strftime('%Y-%m-%d')),row
      assert row[1]>row[0],row
    F.request.form=Form(portal_csrf='ok',titulo='Missão inválida',inicio_br='45/99/2026 99:99',fim_br='46/99/2026 88:88')
    refused=create()
    assert refused[0]=='redirect'
    with sqlite3.connect(gp) as g:
      assert g.execute('SELECT COUNT(*) FROM missoes').fetchone()[0]==2
    # Resposta correta vale 10 pontos, sem pontuar respostas erradas.
    F.session.clear();F.session.update(aluno_id=10,aluno_versao='token',portal_csrf='ok')
    F.request.form=Form(portal_csrf='ok',questao_id='1',resposta='A')
    F.request.method='POST'
    responder=app.routes[('/aluno/ark-play/missao/<int:missao_id>/responder',('POST',))]
    assert responder(2)[0]=='redirect'
    resumo_atual=ark.consultar_resumo_ark_play(path,{'id':10,'escola_id':1,'turma_id':1})
    assert resumo_atual['pontos']==20 and resumo_atual['concluidas']==2,resumo_atual
    # Reenvio da mesma resposta não duplica pontos.
    assert responder(2)[0]=='redirect'
    assert ark.consultar_resumo_ark_play(path,{'id':10,'escola_id':1,'turma_id':1})['pontos']==20
    # O servidor recusa um envio fora do prazo.
    with sqlite3.connect(gp) as g:
      g.execute('UPDATE missoes SET fim_em=? WHERE id=2',((ark.agora_play()-datetime.timedelta(hours=1)).isoformat(timespec='minutes'),))
      g.execute('DELETE FROM respostas WHERE missao_id=2')
      g.commit()
    try: responder(2)
    except PermissionError as exc: assert exc.args==(409,)
    else: raise AssertionError('Missão fora do prazo aceita indevidamente')
    F.session.clear();F.session.update(aluno_id=20,aluno_versao='token2')
    F.request.method='GET';F.request.args={}
    assert app.routes[('/aluno/ark-play',('GET',))]()[1]['missoes']==[]
    # migrations on old schema
    with sqlite3.connect(gp) as g:
      g.execute('UPDATE missoes SET fim_em=? WHERE id=1',(yesterday,));g.commit()
    assert ark.consultar_resumo_ark_play(path,{'id':10,'escola_id':1,'turma_id':1})['concluidas']==1
  env=Environment(loader=FileSystemLoader(str(Path(__file__).parent/'templates')))
  for t in ['ark_play/estudante.html','ark_play/missao.html','ark_play/criar.html','ark_play/professor.html','aluno/inicio.html','aluno/painel.html','aluno/base.html','layout/base.html']:
    env.get_template(t)
  print('V27 PASS: migração, prazos, pontos, vínculos, Jinja')
if __name__=='__main__':run()
