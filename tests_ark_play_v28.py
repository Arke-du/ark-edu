"""Testes isolados do ARK PLAY V28: banco completo e escopo, imagens, filtros e prazos.
Não executa migrações no banco de produção.
"""
import sqlite3, tempfile, datetime, json
from pathlib import Path
import tests_ark_play_v27 as legacy
from ark_play_pedagogico import init_ark_play_pedagogico, agora_play
F=legacy.F

class MockApp:
    def __init__(self): self.routes={}
    def get(self, route):return self.route(route,methods=['GET'])
    def post(self, route):return self.route(route,methods=['POST'])
    def route(self, route,methods=None):
        def dec(fn):self.routes[(route,tuple(methods or ['GET']))]=fn;return fn
        return dec

with tempfile.TemporaryDirectory() as temp:
    path=Path(temp)/'escola.db'
    db=sqlite3.connect(path)
    db.executescript('''
    CREATE TABLE escolas(id INTEGER PRIMARY KEY,nome_instituicao TEXT);
    CREATE TABLE turmas(id INTEGER PRIMARY KEY,escola_id INTEGER,nome TEXT);
    CREATE TABLE usuarios(id INTEGER PRIMARY KEY,escola_id INTEGER,ativo INTEGER,tipo_conta TEXT,cargo_id INTEGER,nome TEXT);
    CREATE TABLE cargos(id INTEGER PRIMARY KEY,nome TEXT);
    CREATE TABLE professor_vinculos(professor_id INTEGER,turma_id INTEGER,componente_id INTEGER);
    CREATE TABLE professor_componentes(professor_id INTEGER,turma_id INTEGER,componente_id INTEGER,escola_id INTEGER);
    CREATE TABLE coordenador_turmas(usuario_id INTEGER,turma_id INTEGER);
    CREATE TABLE componentes_curriculares(id INTEGER PRIMARY KEY,escola_id INTEGER,nome TEXT,ativo INTEGER);
    CREATE TABLE questoes(id INTEGER PRIMARY KEY,escola_id INTEGER,disciplina TEXT,tipo_questao TEXT,
        enunciado TEXT,enunciado_html TEXT,imagem TEXT,assunto TEXT,habilidade TEXT,
        habilidade_bncc TEXT,descritor_saeb TEXT,dificuldade TEXT,alternativas_json TEXT,
        respostas_corretas TEXT,alternativa_a TEXT,alternativa_b TEXT,alternativa_c TEXT,
        alternativa_d TEXT,correta TEXT);
    INSERT INTO escolas VALUES(1,'Escola A'),(2,'Escola B');
    INSERT INTO turmas VALUES(1,1,'5º B'),(2,2,'5º C');
    INSERT INTO usuarios VALUES(8,1,1,'normal',1,'Professora');
    INSERT INTO cargos VALUES(1,'Professor');
    INSERT INTO professor_vinculos VALUES(8,1,40);
    INSERT INTO componentes_curriculares VALUES(40,1,'Matemática',1);
    ''')
    opt=json.dumps([{'letra':'A','texto':'<b>Sim</b>','imagem':'/uploads/a.png'}, {'letra':'B','texto':'Não'}])
    rows=[(1,1,'Português','multipla_escolha','Questão com imagem','<p>Questão <img src="/uploads/q.png"></p>','q.png','Textos','', 'EF05LP10','D2','Médio',opt,'["A"]', '', '', '', '', ''),
          (2,None,'Matemática','objetiva','Quanto é 2+2?',None,None,'Soma','', 'EF05MA01','D1','Fácil',opt,'["A"]', '', '', '', '', ''),
          (3,2,'Geografia','multipla_escolha','Pergunta secreta',None,None,'Mapa','', 'EF05GE01','D3','Fácil',opt,'["A"]', '', '', '', '', ''),
          (4,1,'Ciências','discursiva','Discursiva',None,None,'Ciências','', 'EF05CI01','D4','Médio',None,None,'','','','','')]
    db.executemany('INSERT INTO questoes VALUES('+','.join('?'*19)+')',rows)
    db.commit();db.close()
    app=MockApp()
    init_ark_play_pedagogico(app,lambda:sqlite3.connect(path),str(path))
    F.session.clear();F.session.update(usuario_id=8,usuario_cargo='Professor',portal_csrf='ok')
    F.request.values={'turma_id':'1','componente_id':'40','tipo_jogo':'classica'}
    F.request.method='GET'
    criacao=app.routes[('/ark-play/pedagogico/criar',('GET','POST'))]
    page=criacao()[1]
    ids={q['id'] for q in page['banco_visivel']}
    assert ids=={1,2,4},ids  # escola privada 2 NÃO acessível
    assert {q['id'] for q in page['banco_visivel'] if q['compativel']}=={1,2}
    image=[q for q in page['banco_visivel'] if q['id']==1][0]
    assert image['imagem']=='q.png' and image['opcoes'][0]['imagem']=='/uploads/a.png'
    assert image['descritor']=='D2' and image['habilidade']=='EF05LP10'
    assert image['html'].startswith('<p>Questão <img')
    # Sessão salva datas brasileiras separadas de horas.
    class Form(dict):
        def getlist(self,k):return ['1'] if k=='questoes' else []
    F.request.method='POST'
    F.request.form=Form(portal_csrf='ok',titulo='Missão com data',instrucao='',
        abertura_data='26/12/2026',abertura_hora='07:00',encerramento_data='27/12/2026',encerramento_hora='23:59')
    result=criacao()
    assert result[0]=='redirect'
    with sqlite3.connect(str(path)+'.ark-play-pedagogico.sqlite3') as g:
        row=g.execute('SELECT inicio_em,fim_em FROM missoes').fetchone()
        assert row==('2026-12-26T07:00','2026-12-27T23:59'),row
    # Questões discursivas são consultáveis, mas não publicáveis nesse jogo.
    F.request.form=Form(portal_csrf='ok',titulo='Não publicar discursiva',instrucao='',
        abertura_data='',encerramento_data='')
    F.request.form.getlist=lambda k:['4'] if k=='questoes' else []
    try:
        criacao()
    except PermissionError as exc:
        assert exc.args==(400,)
    else:
        raise AssertionError('Questão incompatível publicada')
    with sqlite3.connect(str(path)+'.ark-play-pedagogico.sqlite3') as g:
        assert g.execute('SELECT COUNT(*) FROM missoes').fetchone()[0]==1
    print('V28 PASS: acervo completo no escopo, imagem e alternativas, BNCC, SAEB, regras de seleção, datas BR')
