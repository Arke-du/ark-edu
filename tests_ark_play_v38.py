"""Standalone regression tests V38; no production database and no Flask installation."""
import datetime, importlib, sqlite3, sys, tempfile, types
from pathlib import Path

F=types.ModuleType('flask')
F.session={}
F.request=types.SimpleNamespace(form={},args={},values={},method='GET')
F.abort=lambda code: (_ for _ in ()).throw(PermissionError(code))
F.flash=lambda *x: None
F.redirect=lambda dest,code=302: ('redirect',dest,code)
F.render_template=lambda tmpl,**kwargs:(tmpl,kwargs)
F.url_for=lambda name,**kw:'/'+name+('/'+str(kw['missao_id']) if 'missao_id' in kw else '')
sys.modules['flask']=F
P=types.ModuleType('portal_aluno')
P.preparar_enunciado_html_aluno=lambda v: v
sys.modules['portal_aluno']=P
A=types.ModuleType('portal_ano_letivo')
A.contexto_ano_atualizado=lambda db,al,session: al
sys.modules['portal_ano_letivo']=A
import ark_play_pedagogico as ark
from jinja2 import Environment, FileSystemLoader

class Form(dict):
    def getlist(self,key):return self.get(key,[]) if isinstance(self.get(key,[]),list) else [self.get(key)]

class APP:
    def __init__(self): self.routes={}
    def get(self,path):return self.route(path,methods=['GET'])
    def post(self,path):return self.route(path,methods=['POST'])
    def route(self,path,methods=None,endpoint=None):
        def deco(fn):self.routes[path,tuple(methods or ['GET'])]=fn;return fn
        return deco

def run():
 with tempfile.TemporaryDirectory() as temp:
    path=Path(temp)/'escola.db'
    with sqlite3.connect(path) as db:
      db.executescript('''
        CREATE TABLE escolas(id INTEGER PRIMARY KEY,nome_instituicao TEXT);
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
        INSERT INTO escolas VALUES(1,'Escola A'),(2,'Escola B');
        INSERT INTO turmas VALUES(1,1,'5º Ano B'),(2,2,'5º Ano C');
        INSERT INTO alunos VALUES(10,1,1,'Aluno A'),(20,2,2,'Aluno B');
        INSERT INTO acessos_alunos VALUES(10,'tok',1),(20,'tok2',1);
        INSERT INTO cargos VALUES(1,'Professor'),(2,'Administrador Geral');
        INSERT INTO usuarios VALUES(8,1,1,'normal',1),(9,2,1,'normal',1),(1,1,1,'normal',2);
        INSERT INTO professor_vinculos VALUES(8,1,40),(9,2,50);
        INSERT INTO componentes_curriculares VALUES(40,1,'Matemática',1),(50,2,'História',1);
        INSERT INTO questoes VALUES(1,1,'Matemática','multipla_escolha','Quanto é 2 + 2?','Soma','EF05MA01','Fácil',
          '[{"letra":"A","texto":"4"},{"letra":"B","texto":"5"}]','["A"]','','','','','');
        INSERT INTO questoes VALUES(2,1,'Matemática','multipla_escolha','Quanto é 3 + 3?','Soma','EF05MA01','Fácil',
          '[{"letra":"A","texto":"6"},{"letra":"B","texto":"7"}]','["A"]','','','','','');
        INSERT INTO questoes VALUES(3,2,'História','multipla_escolha','Questão de outra escola','Tema','HIS','Fácil',
          '[{"letra":"A","texto":"X"},{"letra":"B","texto":"Y"}]','["A"]','','','','','');
      ''')
    app=APP()
    ark.init_ark_play_pedagogico(app,lambda:sqlite3.connect(path),str(path))
    dbfile=Path(str(path)+'.ark-play-pedagogico.sqlite3')
    with sqlite3.connect(dbfile) as db:
      cols=[c[1] for c in db.execute('PRAGMA table_info(missoes)')]
      assert 'excluida_em' in cols and 'excluida_por' in cols
      db.execute("INSERT INTO missoes(escola_id,turma_id,componente_id,disciplina,titulo,criado_por) VALUES(1,1,40,'Matemática','Missão 1',8)")
      db.execute("INSERT INTO itens VALUES(1,1,0,'Explicação original')")
      db.commit()
    F.session.update(usuario_id=8,usuario_cargo='Professor',portal_csrf='seguro')
    F.request.method='GET';F.request.form=Form();F.request.values={}
    editar=app.routes['/ark-play/pedagogico/missao/<int:missao_id>/editar',('GET','POST')]
    ex=app.routes['/ark-play/pedagogico/missao/<int:missao_id>/excluir',('POST',)]
    page=editar(1)
    assert page[0]=='ark_play/editar.html' and page[1]['total_respostas']==0
    assert page[1]['selecionadas']==[1]
    # Can change questions before anyone responds.
    F.request.method='POST';F.request.form=Form(portal_csrf='seguro',titulo='Missão editada',instrucao='Leia e resolva',questoes=['2'],
                                                explicacao_2='Boa resolução')
    assert editar(1)[0]=='redirect'
    with sqlite3.connect(dbfile) as db:
      assert db.execute('SELECT titulo FROM missoes WHERE id=1').fetchone()[0]=='Missão editada'
      assert db.execute('SELECT questao_id FROM itens WHERE missao_id=1').fetchone()[0]==2
      db.execute("INSERT INTO respostas(missao_id,aluno_id,questao_id,resposta,acertou) VALUES(1,10,2,'A',1)")
      db.commit()
    # After first answer, modifying questions must fail.
    F.request.form=Form(portal_csrf='seguro',titulo='Alteração proibida',questoes=['1'])
    try: editar(1)
    except PermissionError as exc: assert exc.args==(409,)
    else:raise AssertionError('Alterou questões com respostas')
    with sqlite3.connect(dbfile) as db:
      assert db.execute('SELECT titulo FROM missoes WHERE id=1').fetchone()[0]=='Missão editada'
      assert db.execute('SELECT questao_id FROM itens WHERE missao_id=1').fetchone()[0]==2
    # With responses, title and instructions still editable.
    F.request.form=Form(portal_csrf='seguro',titulo='Missão atualizada',instrucao='Novas orientações')
    assert editar(1)[0]=='redirect'
    # Must confirm DELETE with exact word, and missing/invalid CSRF rejects.
    F.request.form=Form(portal_csrf='seguro',confirmacao='NÃO')
    assert ex(1)[0]=='redirect'
    with sqlite3.connect(dbfile) as db:
      assert db.execute('SELECT excluida_em FROM missoes WHERE id=1').fetchone()[0] is None
    F.request.form=Form(portal_csrf='erro',confirmacao='EXCLUIR')
    try:ex(1)
    except PermissionError as exc: assert exc.args==(403,)
    else: raise AssertionError('CSRF foi aceito')
    F.request.form=Form(portal_csrf='seguro',confirmacao='EXCLUIR')
    assert ex(1)[0]=='redirect'
    with sqlite3.connect(dbfile) as db:
      assert db.execute('SELECT publicada,excluida_em FROM missoes WHERE id=1').fetchone()[0]==0
      assert db.execute('SELECT COUNT(*) FROM respostas WHERE missao_id=1').fetchone()[0]==1
    # Historical points retained; deleted mission not listed.
    summary=ark.consultar_resumo_ark_play(path,{'id':10,'turma_id':1,'escola_id':1})
    assert summary['pontos']==10 and not summary['pendentes'],summary
    F.request.method='GET';F.request.form=Form()
    prof=app.routes['/ark-play/pedagogico',('GET',)]()
    assert prof[1]['missoes']==[]
    try:editar(1)
    except PermissionError as exc:assert exc.args==(404,)
    else:raise AssertionError('Mission archived was edit-accessible')
    # Permission: teacher from another school cannot see mission (must not leak even via URL).
    with sqlite3.connect(dbfile) as db:
      db.execute("INSERT INTO missoes(escola_id,turma_id,componente_id,disciplina,titulo,criado_por) VALUES(1,1,40,'Matemática','Missão 2',8)")
      db.commit()
    F.session.clear();F.session.update(usuario_id=9,usuario_cargo='Professor',portal_csrf='seguro')
    try:editar(2)
    except PermissionError as exc:assert exc.args==(403,)
    else:raise AssertionError('Cross-school edit accessible')
    F.request.method='POST';F.request.form=Form(portal_csrf='seguro',confirmacao='EXCLUIR')
    try:ex(2)
    except PermissionError as exc:assert exc.args==(403,)
    else:raise AssertionError('Cross-school delete accessible')
    # Jinja source compilation, no app filters requirement.
    e=Environment(loader=FileSystemLoader(str(Path(__file__).parent/'templates')))
    e.filters['imagem_data_uri']=lambda x:x
    e.filters['formatar_data_br']=lambda x:x
    for t in ['ark_play/editar.html','ark_play/professor.html','ark_play/criar.html','ark_play/relatorio.html','gestao/progressao_ano.html']:
      e.get_template(t)
    css=(Path(__file__).parent/'templates/gestao/progressao_ano.html').read_text()
    assert '-webkit-text-fill-color:#ffffff!important' in css
 print('V38 PASS: edição, travamento de questões, CSRF, exclusão lógica, pontos, escola, templates e contraste')

if __name__=='__main__':run()
