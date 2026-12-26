"""Testes unitários offline da V30. Executar: python tests_v30_ano_letivo.py"""
import sqlite3
import unittest
from portal_ano_letivo import contexto_ano,filtro_ano_aplicacao,args_filtro_ano

class TestAnoLetivo(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row
        self.db.executescript('''
          CREATE TABLE escolas(id INTEGER PRIMARY KEY);
          CREATE TABLE anos_letivos(id INTEGER PRIMARY KEY,escola_id INT,ano INT,ativo INT);
          CREATE TABLE turmas(id INTEGER PRIMARY KEY,escola_id INT,nome TEXT,ano_letivo_id INT);
          CREATE TABLE alunos(id INTEGER PRIMARY KEY,escola_id INT,turma_id INT,nome TEXT);
          CREATE TABLE aluno_matriculas(id INTEGER PRIMARY KEY,aluno_id INT,escola_id INT,ano_letivo_id INT,turma_id INT,situacao TEXT);
          CREATE TABLE provas(id INTEGER PRIMARY KEY,turma_id INT,ano_letivo_id INT);
          CREATE TABLE aplicacoes(id INTEGER PRIMARY KEY,prova_id INT,turma_id INT,ano_letivo_id INT);
          CREATE TABLE aplicacao_alunos(aluno_id INT,aplicacao_id INT);
          INSERT INTO escolas VALUES(1),(2);
          INSERT INTO anos_letivos VALUES(1,1,2025,0),(2,1,2026,1),(3,2,2026,1);
          INSERT INTO turmas VALUES(11,1,'4º Ano B',1),(12,1,'5º Ano B',2),(13,2,'5º Ano B',3);
          INSERT INTO alunos VALUES(1,1,12,'Aluno Um'),(2,2,13,'Aluno Dois');
          INSERT INTO aluno_matriculas VALUES(1,1,1,1,11,'Concluído'),(2,1,1,2,12,'Cursando'),(3,2,2,3,13,'Cursando');
          INSERT INTO provas VALUES(10,11,1),(20,12,2),(30,13,3);
          INSERT INTO aplicacoes VALUES(10,10,11,1),(20,20,12,2),(30,30,13,3);
          INSERT INTO aplicacao_alunos VALUES(1,10),(1,20),(2,30);
        ''')
        self.aluno={'id':1,'escola_id':1,'turma_id':12,'turma':'5º Ano B'}
    def listar(self,ctx):
        return [r[0] for r in self.db.execute('''SELECT ap.id FROM aplicacoes ap JOIN provas pr ON pr.id=ap.prova_id
          JOIN aplicacao_alunos aa ON aa.aplicacao_id=ap.id WHERE aa.aluno_id=? AND '''+filtro_ano_aplicacao(),
          (ctx['id'],*args_filtro_ano(ctx)))]
    def test_padrao_ano_ativo(self):
        x=contexto_ano(self.db,self.aluno)
        self.assertEqual((x['ano_letivo'],x['turma_id']),(2026,12));self.assertEqual(self.listar(x),[20])
    def test_historico(self):
        x=contexto_ano(self.db,self.aluno,1)
        self.assertEqual((x['ano_letivo'],x['turma_id']),(2025,11));self.assertEqual(self.listar(x),[10])
    def test_sem_vinculo_ano_de_outra_escola(self):
        x=contexto_ano(self.db,self.aluno,3)
        self.assertEqual(x['ano_letivo_id'],2)
    def test_sem_vinculos_sem_dados(self):
        x=contexto_ano(self.db,{'id':999,'escola_id':1,'turma_id':12,'turma':'5º Ano B'})
        self.assertIsNone(x['ano_letivo_id']);self.assertEqual(self.listar(x),[])
    def test_ano_legado_ambiguidade_evitar_ano_errado(self):
        self.db.execute('INSERT INTO provas VALUES(40,11,NULL)')
        self.db.execute('INSERT INTO aplicacoes VALUES(40,40,11,NULL)')
        self.db.execute('INSERT INTO aplicacao_alunos VALUES(1,40)')
        x2025=contexto_ano(self.db,self.aluno,1)
        x2026=contexto_ano(self.db,self.aluno,2)
        self.assertEqual(self.listar(x2025),[10,40]); self.assertEqual(self.listar(x2026),[20])

if __name__=='__main__':unittest.main(verbosity=2)
