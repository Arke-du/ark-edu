"""Teste isolado dos vínculos e da proteção contra gravação acadêmica oficial."""
import json
import os
import sqlite3
import tempfile
from flask import Flask, jsonify
import diario_experimental as diary


def init_fixture(p):
    c=sqlite3.connect(p)
    c.executescript('''
    CREATE TABLE cargos (id INTEGER PRIMARY KEY,nome TEXT);
    CREATE TABLE usuarios (id INTEGER PRIMARY KEY, nome TEXT, ativo INTEGER, escola_id INTEGER, tipo_conta TEXT, cargo_id INTEGER);
    CREATE TABLE escolas (id INTEGER PRIMARY KEY,nome_instituicao TEXT,status INTEGER);
    CREATE TABLE anos_letivos (id INTEGER PRIMARY KEY,escola_id INTEGER,ano INTEGER,ativo INTEGER);
    CREATE TABLE turmas (id INTEGER PRIMARY KEY,nome TEXT,escola_id INTEGER,ano_letivo_id INTEGER);
    CREATE TABLE componentes_curriculares (id INTEGER PRIMARY KEY,nome TEXT,escola_id INTEGER,ativo INTEGER);
    CREATE TABLE professor_vinculos (professor_id INTEGER,turma_id INTEGER,componente_id INTEGER);
    CREATE TABLE professor_componentes (professor_id INTEGER,turma_id INTEGER,componente_id INTEGER,escola_id INTEGER);
    CREATE TABLE coordenador_turmas (usuario_id INTEGER,turma_id INTEGER);
    CREATE TABLE alunos (id INTEGER PRIMARY KEY,nome TEXT,escola_id INTEGER);
    CREATE TABLE aluno_matriculas (escola_id INTEGER,ano_letivo_id INTEGER,turma_id INTEGER,aluno_id INTEGER,situacao TEXT);
    CREATE TABLE usuario_permissoes (usuario_id INTEGER,modulo TEXT,pode_acessar INTEGER);
    INSERT INTO cargos VALUES (1,'Administrador Geral'),(2,'Administrador da Instituição'),(3,'Secretaria'),(4,'Coordenador'),(5,'Professor');
    INSERT INTO escolas VALUES (1,'Escola A',1),(2,'Escola B',1);
    INSERT INTO usuarios VALUES (1,'Geral',1,NULL,NULL,1),(2,'Admin A',1,1,NULL,2),(3,'Secretaria A',1,1,NULL,3),(4,'Coordenador A',1,1,NULL,4),(5,'Professor A',1,1,NULL,5),(6,'Professor B',1,2,NULL,5),(7,'Professor A2',1,1,NULL,5);
    INSERT INTO anos_letivos VALUES (10,1,2026,1),(20,2,2026,1);
    INSERT INTO turmas VALUES (100,'5 A',1,10),(101,'5 B',1,10),(200,'6 A',2,20);
    INSERT INTO componentes_curriculares VALUES (1000,'História',1,1),(1001,'Matemática',1,1),(2000,'Ciências',2,1);
    INSERT INTO professor_vinculos VALUES (5,100,1000),(7,101,1001),(6,200,2000);
    INSERT INTO coordenador_turmas VALUES (4,100);
    INSERT INTO alunos VALUES (500,'Aluno A',1),(600,'Aluno B',2);
    INSERT INTO aluno_matriculas VALUES (1,10,100,500,'Cursando'),(2,20,200,600,'Aprovado');
    ''')
    c.commit();c.close()


def run():
  with tempfile.TemporaryDirectory() as td:
    orig=os.path.join(td,'principal.sqlite3');init_fixture(orig)
    app=Flask(__name__);app.config['TESTING']=True;app.secret_key='123'
    diary.init_diario(app,orig)
    saved=diary.render_template
    diary.render_template=lambda n,**kw: jsonify(template=n, scope={k:kw.get(k) for k in ('e','a','t','d')},items=[x['nome'] for x in kw.get('turmas',[])], comps=[x['nome'] for x in kw.get('comps',[])], docentes=[x['nome'] for x in kw.get('docentes',[])], pessoas=[x['nome'] for x in kw.get('alunos',[])])
    try:
      client=app.test_client()
      def login(uid,cargo):
        with client.session_transaction() as s:
          s['usuario_id']=uid;s['usuario_cargo']=cargo;s['portal_csrf']='TESTE'
      login(5,'Professor')
      r=client.get('/diario-experimental/');assert r.status_code==200,r.data
      assert r.json['items']==['5 A'], r.json
      assert r.json['comps']==['História'],r.json
      assert client.get('/diario-experimental/?escola=2').status_code==403
      assert client.get('/diario-experimental/?turma=101').status_code==403
      assert client.get('/diario-experimental/?componente=1001').status_code==403
      assert client.get('/diario-experimental/?tipo=situacao').status_code==403
      assert client.get('/diario-experimental/configuracoes').status_code==403
      data=dict(csrf_token='TESTE',escola='1',ano='10',turma='100',componente='1000',tipo='notas',chave='1',aluno_500='8,5')
      assert client.post('/diario-experimental/',data=data).status_code==302
      # Nenhum dado oficial modificado, apenas banco separado.
      official=sqlite3.connect(orig)
      assert official.execute('SELECT situacao FROM aluno_matriculas WHERE aluno_id=500').fetchone()[0]=='Cursando'
      assert official.execute('SELECT situacao FROM aluno_matriculas WHERE aluno_id=600').fetchone()[0]=='Aprovado'
      official.close()
      c=sqlite3.connect(orig+'.diario-beta.sqlite3')
      assert json.loads(c.execute('SELECT dados FROM registros').fetchone()[0])['500']=='8.5';c.close()
      login(4,'Coordenador')
      assert client.get('/diario-experimental/').json['items']==['5 A']
      assert client.get('/diario-experimental/?turma=101').status_code==403
      login(3,'Secretaria')
      assert client.get('/diario-experimental/').json['items']==['5 A','5 B']
      assert client.get('/diario-experimental/?escola=2').status_code==403
      assert client.get('/diario-experimental/configuracoes').status_code==200
      config=dict(csrf_token='TESTE',escola='1',ano='10',nota_maxima='10',permitir_justificada='on',inicio_1='2026-01-01',fim_1='2026-03-30')
      assert client.post('/diario-experimental/configuracoes',data=config).status_code==302
      login(2,'Administrador da Instituição')
      assert client.get('/diario-experimental/configuracoes?escola=2').status_code==403
      login(1,'Administrador Geral')
      assert client.get('/diario-experimental/?escola=2&ano=20&turma=200&componente=2000').status_code==200
      login(5,'Professor')
      with client.session_transaction() as s:s['portal_csrf']='TESTE'
      bad=dict(data,escola='2',ano='20',turma='200',componente='2000')
      assert client.post('/diario-experimental/',data=bad).status_code==403
      assert client.post('/diario-experimental/',data=dict(data,csrf_token='invalido')).status_code==403
      official=sqlite3.connect(orig)
      official.execute('INSERT INTO usuario_permissoes VALUES (5,?,0)',('Diário de Classe',));official.commit();official.close()
      assert client.get('/diario-experimental/').status_code==403
      print('OK: vínculos, perfis, isolamento, configurações, CSRF, autorizações e bloqueio de acesso')
    finally:diary.render_template=saved

if __name__=='__main__':run()
