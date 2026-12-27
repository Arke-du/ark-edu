"""Regression tests for year-plan completion and scheduled activation.

The complete app depends on optional production packages. These tests load only
its three year-flow functions by AST and exercise them against actual SQLite.
"""
import ast
from datetime import datetime
from pathlib import Path
import logging
import secrets
import sqlite3
import tempfile
import types
import unittest
import sys
from zoneinfo import ZoneInfo

from ano_letivo_fluxo import preparar_schema, sincronizar_datas

APP_PATH = Path(__file__).with_name('app.py')


class YearFlowV34(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.dbpath = Path(self.root.name) / 'school.db'
        self.conn = sqlite3.connect(self.dbpath)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute('PRAGMA foreign_keys=ON')
        self.conn.executescript('''
            CREATE TABLE escolas(id INTEGER PRIMARY KEY, ano_letivo TEXT);
            CREATE TABLE usuarios(id INTEGER PRIMARY KEY);
            CREATE TABLE anos_letivos(id INTEGER PRIMARY KEY, escola_id INTEGER NOT NULL, ano INTEGER NOT NULL,
                data_inicio TEXT, data_fim TEXT, ativo INTEGER DEFAULT 0, encerrado INTEGER DEFAULT 0);
            CREATE TABLE turmas(id INTEGER PRIMARY KEY, escola_id INTEGER, ano_letivo_id INTEGER,
                nome TEXT,etapa TEXT,ano TEXT,turno TEXT,ano_letivo TEXT);
            CREATE TABLE alunos(id INTEGER PRIMARY KEY, escola_id INTEGER, ano_letivo_id INTEGER,
                turma_id INTEGER, nome TEXT);
            CREATE TABLE aluno_matriculas(id INTEGER PRIMARY KEY, aluno_id INTEGER, escola_id INTEGER,
                ano_letivo_id INTEGER, turma_id INTEGER, situacao TEXT,
                data_encerramento TEXT,observacao TEXT,UNIQUE(aluno_id,ano_letivo_id));
            CREATE TABLE ano_letivo_auditoria(id INTEGER PRIMARY KEY,escola_id INTEGER,ano_letivo_id INTEGER,
                usuario_id INTEGER,acao TEXT,detalhes TEXT);
        ''')
        preparar_schema(self.conn.cursor())
        self.conn.execute("INSERT INTO usuarios(id) VALUES(1)")
        self.conn.executemany("INSERT INTO escolas(id,ano_letivo) VALUES(?, '2026')", [(1,), (2,)])
        self.conn.executemany('''INSERT INTO anos_letivos
            (id,escola_id,ano,data_inicio,data_fim,ativo,encerrado,publicacao_confirmada)
            VALUES(?,?,?,?,?,?,?,?)''', [
            (11,1,2026,'2026-01-01','2026-12-31',1,0,1),
            (12,1,2027,'2027-01-01','2027-12-31',0,0,0),
            (21,2,2026,'2026-01-01','2026-12-31',1,0,1),
            (22,2,2027,'2027-01-01','2027-12-31',0,0,0),
        ])
        self.conn.executemany('''INSERT INTO turmas
            (id,escola_id,ano_letivo_id,nome,etapa,ano,turno,ano_letivo)
            VALUES(?,?,?,?,?,?,?,?)''', [
            (101,1,11,'1º Ano A','Ensino Fundamental','1º Ano','Matutino','2026'),
            (201,2,21,'1º Ano B','Ensino Fundamental','1º Ano','Vespertino','2026')])
        self.conn.executemany('''INSERT INTO alunos(id,escola_id,ano_letivo_id,turma_id,nome)
            VALUES(?,?,?,?,?)''',[(1,1,11,101,'Aluno um'), (2,2,21,201,'Aluno dois')])
        self.conn.executemany('''INSERT INTO aluno_matriculas
            (aluno_id,escola_id,ano_letivo_id,turma_id,situacao)
            VALUES(?,?,?,?,'Cursando')''',[(1,1,11,101),(2,2,21,201)])
        self.conn.executemany('''INSERT INTO ano_progressao_turmas
           (ano_destino_id,turma_origem_id,escola_id,nome_destino,etapa_destino,serie_destino,turno_destino,concluir_turma)
           VALUES(?,?,?,?,?,?,?,0)''', [
            (12,101,1,'2º Ano A','Ensino Fundamental','2º Ano','Matutino'),
            (22,201,2,'2º Ano B','Ensino Fundamental','2º Ano','Vespertino')])
        self.conn.executemany('''INSERT INTO ano_progressao_alunos
           (ano_destino_id,turma_origem_id,aluno_id,decisao)
           VALUES(?,?,?,'promover')''',[(12,101,1),(22,201,2)])
        self.conn.commit()
        self.flash_messages=[]
        self.session={'usuario_id':1,'usuario_cargo':'Administrador Geral','portal_csrf':'safe-csrf'}
        self.request=types.SimpleNamespace(form={'modo':'agendar','csrf_token':'safe-csrf'})
        # Route uses an import inside its body.
        fake_werkzeug=types.ModuleType('werkzeug')
        fake_exc=types.ModuleType('werkzeug.exceptions')
        class HTTPException(Exception):pass
        fake_exc.HTTPException=HTTPException
        self.old_module=sys.modules.get('werkzeug')
        self.old_exc=sys.modules.get('werkzeug.exceptions')
        sys.modules['werkzeug']=fake_werkzeug
        sys.modules['werkzeug.exceptions']=fake_exc
        def get_connection():
            c=sqlite3.connect(self.dbpath);c.row_factory=sqlite3.Row
            c.execute('PRAGMA foreign_keys=ON')
            return c
        self.connect=get_connection
        env={
            'sqlite3':sqlite3,'datetime':datetime,'ZoneInfo':ZoneInfo,
            'sincronizar_datas':sincronizar_datas,'conectar_banco':get_connection,
            'session':self.session,'request':self.request,'secrets':secrets,
            'cargo_permitido': lambda roles: True,
            '_ano_para_gestor':lambda cur, aid:cur.execute('SELECT * FROM anos_letivos WHERE id=?',(aid,)).fetchone(),
            'redirect':lambda url:url,'flash':lambda msg,cat:self.flash_messages.append((msg,cat)),
            'app':types.SimpleNamespace(logger=logging.getLogger('year-v34-tests')),
            'abort': lambda code, message='': (_ for _ in ()).throw(HTTPException(f'{code}: {message}')),
        }
        tree=ast.parse(APP_PATH.read_text(encoding='utf-8'))
        for name in ('agora_sistema','finalizar_planejamento_ano','_executar_transicoes_anos'):
            original=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name==name)
            no_dec=ast.FunctionDef(name=original.name,args=original.args,body=original.body,
                        decorator_list=[],returns=original.returns,type_comment=None)
            ast.fix_missing_locations(no_dec)
            exec(compile(ast.Module(body=[no_dec],type_ignores=[]),str(APP_PATH),'exec'),env)
        self.env=env

    def tearDown(self):
        self.conn.close()
        self.root.cleanup()
        if self.old_module is None:sys.modules.pop('werkzeug',None)
        else:sys.modules['werkzeug']=self.old_module
        if self.old_exc is None:sys.modules.pop('werkzeug.exceptions',None)
        else:sys.modules['werkzeug.exceptions']=self.old_exc

    def row(self,sql,args=()):return self.conn.execute(sql,args).fetchone()

    def test_timezone_is_brasilia(self):
        now=self.env['agora_sistema']()
        self.assertEqual(now.tzinfo.key,'America/Sao_Paulo')

    def test_scheduled_confirmation_does_not_touch_other_school(self):
        self.assertEqual(self.env['finalizar_planejamento_ano'](12),'/anos-letivos')
        self.assertEqual(self.row('SELECT publicacao_confirmada FROM anos_letivos WHERE id=12')[0],1)
        self.assertEqual(self.row('SELECT publicacao_confirmada FROM anos_letivos WHERE id=22')[0],0)
        self.assertEqual(self.row('SELECT ativo FROM anos_letivos WHERE id=11')[0],1)
        self.assertEqual(self.row('SELECT ano_letivo_id FROM alunos WHERE id=1')[0],11)
        self.assertTrue(any(cat=='success' for _,cat in self.flash_messages),self.flash_messages)

    def test_immediate_activation_changes_only_selected_school(self):
        self.request.form={'modo':'agora','csrf_token':'safe-csrf'}
        self.assertEqual(self.env['finalizar_planejamento_ano'](12),'/anos-letivos')
        self.assertTrue(any(cat=='success' for _,cat in self.flash_messages),self.flash_messages)
        self.assertEqual(self.row('SELECT ativo FROM anos_letivos WHERE id=12')[0],1)
        self.assertEqual(self.row('SELECT ano_letivo_id FROM alunos WHERE id=1')[0],12)
        self.assertEqual(self.row('SELECT ativo FROM anos_letivos WHERE id=21')[0],1)
        self.assertEqual(self.row('SELECT ano_letivo_id FROM alunos WHERE id=2')[0],21)

    def test_incomplete_plan_rolls_back_entire_confirmation(self):
        self.conn.execute('DELETE FROM ano_progressao_turmas WHERE ano_destino_id=12')
        self.conn.commit()
        self.env['finalizar_planejamento_ano'](12)
        self.assertTrue(any(cat=='erro' for _,cat in self.flash_messages))
        self.assertEqual(self.row('SELECT publicacao_confirmada FROM anos_letivos WHERE id=12')[0],0)
        self.assertEqual(self.row('SELECT ativo FROM anos_letivos WHERE id=11')[0],1)

    def test_scheduled_sync_opens_only_after_date(self):
        self.env['finalizar_planejamento_ano'](12)
        c=self.connect()
        try:
            self.assertEqual(sincronizar_datas(c.cursor(),'2026-12-31',escola_id=1)['abertos'],0)
            self.assertEqual(sincronizar_datas(c.cursor(),'2027-01-01',escola_id=1)['abertos'],1)
            c.commit()
        finally:c.close()
        self.assertEqual(self.row('SELECT ano_letivo_id FROM alunos WHERE id=1')[0],12)
        self.assertEqual(self.row('SELECT ano_letivo_id FROM alunos WHERE id=2')[0],21)

if __name__=='__main__':unittest.main(verbosity=2)
