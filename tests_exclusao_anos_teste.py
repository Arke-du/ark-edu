"""Executar: python -m unittest tests_exclusao_anos_teste -v"""
import sqlite3
import unittest
from ano_letivo_exclusao_segura import analisar_ano_para_exclusao, apagar_ano_seguro


class TestesExclusaoSegura(unittest.TestCase):
    def setUp(self):
        self.banco=sqlite3.connect(':memory:')
        self.banco.row_factory=sqlite3.Row
        self.banco.execute('PRAGMA foreign_keys=ON')
        self.banco.executescript('''
          CREATE TABLE escolas(id INTEGER PRIMARY KEY,nome_instituicao TEXT,ano_letivo TEXT);
          CREATE TABLE anos_letivos(id INTEGER PRIMARY KEY,escola_id INTEGER,ano INTEGER,ativo INTEGER DEFAULT 0,
             encerrado INTEGER DEFAULT 0,FOREIGN KEY(escola_id) REFERENCES escolas(id));
          CREATE TABLE turmas(id INTEGER PRIMARY KEY,escola_id INTEGER,ano_letivo_id INTEGER,
             FOREIGN KEY(ano_letivo_id) REFERENCES anos_letivos(id));
          CREATE TABLE alunos(id INTEGER PRIMARY KEY,escola_id INTEGER,ano_letivo_id INTEGER,turma_id INTEGER,
             FOREIGN KEY(turma_id) REFERENCES turmas(id));
          CREATE TABLE aluno_matriculas(id INTEGER PRIMARY KEY,escola_id INTEGER,ano_letivo_id INTEGER,turma_id INTEGER,
             FOREIGN KEY(ano_letivo_id) REFERENCES anos_letivos(id));
          CREATE TABLE provas(id INTEGER PRIMARY KEY,ano_letivo_id INTEGER,turma_id INTEGER,
             FOREIGN KEY(turma_id) REFERENCES turmas(id));
          CREATE TABLE professor_vinculos(id INTEGER PRIMARY KEY,professor_id INTEGER,turma_id INTEGER,
             FOREIGN KEY(turma_id) REFERENCES turmas(id));
          CREATE TABLE ano_progressao_turmas(ano_destino_id INTEGER,turma_origem_id INTEGER,
             FOREIGN KEY(ano_destino_id) REFERENCES anos_letivos(id),
             FOREIGN KEY(turma_origem_id) REFERENCES turmas(id));
          CREATE TABLE ano_progressao_alunos(ano_destino_id INTEGER,turma_origem_id INTEGER,aluno_id INTEGER,
             FOREIGN KEY(ano_destino_id) REFERENCES anos_letivos(id));
          CREATE TABLE ano_letivo_auditoria(id INTEGER PRIMARY KEY,escola_id INTEGER,ano_letivo_id INTEGER,
             usuario_id INTEGER,acao TEXT,detalhes TEXT,
             FOREIGN KEY(ano_letivo_id) REFERENCES anos_letivos(id) ON DELETE SET NULL);
          INSERT INTO escolas VALUES(1,'Escola de Teste','2028');
          INSERT INTO escolas VALUES(2,'Outra Escola','2026');
          INSERT INTO anos_letivos VALUES(1,1,2026,0,1);
          INSERT INTO anos_letivos VALUES(2,1,2027,0,0);
          INSERT INTO anos_letivos VALUES(3,1,2028,1,0);
          INSERT INTO anos_letivos VALUES(4,2,2026,1,0);
          INSERT INTO turmas VALUES(10,1,1);
          INSERT INTO alunos VALUES(101,1,1,10);
          INSERT INTO aluno_matriculas VALUES(101,1,1,10);
          INSERT INTO provas VALUES(77,1,10);
          INSERT INTO turmas VALUES(5000,2,4);
          INSERT INTO alunos VALUES(202,2,4,5000);
          INSERT INTO ano_letivo_auditoria VALUES(1,1,3,1,'CRIAR','Teste');
        ''')
        for i in range(16):
            self.banco.execute('INSERT INTO turmas VALUES(?,?,?)',(100+i,1,2))
            self.banco.execute('INSERT INTO professor_vinculos VALUES(?,?,?)',(1000+i,200+i,100+i))
            self.banco.execute('INSERT INTO turmas VALUES(?,?,?)',(300+i,1,3))
        self.banco.execute('INSERT INTO ano_progressao_turmas VALUES(2,10)')
        self.banco.commit()

    def tearDown(self): self.banco.close()

    def test_remover_2028_e_2027_restaurando_2026(self):
        c=self.banco.cursor();c.execute('BEGIN IMMEDIATE')
        primeiro=apagar_ano_seguro(c,3,usuario_id=1,ano_atual=2026)
        segundo=apagar_ano_seguro(c,2,usuario_id=1,ano_atual=2026)
        self.banco.commit()
        self.assertEqual(primeiro['restaurado'],2026)
        self.assertIsNone(segundo['restaurado'])
        self.assertEqual(c.execute('SELECT ano_letivo FROM escolas WHERE id=1').fetchone()[0],'2026')
        self.assertEqual(tuple(c.execute('SELECT ano,ativo,encerrado FROM anos_letivos WHERE escola_id=1').fetchone()),(2026,1,0))
        self.assertEqual(c.execute('SELECT COUNT(*) FROM turmas WHERE escola_id=1').fetchone()[0],1)
        self.assertEqual(c.execute('SELECT COUNT(*) FROM professor_vinculos').fetchone()[0],0)
        self.assertEqual(c.execute('SELECT COUNT(*) FROM alunos WHERE escola_id=1').fetchone()[0],1)
        self.assertEqual(c.execute('SELECT COUNT(*) FROM provas WHERE ano_letivo_id=1').fetchone()[0],1)
        self.assertEqual(c.execute('SELECT COUNT(*) FROM alunos WHERE escola_id=2').fetchone()[0],1)
        self.assertEqual(c.execute('SELECT COUNT(*) FROM ano_letivo_auditoria WHERE acao="EXCLUIR_ANO_TESTE"').fetchone()[0],2)
        self.assertIsNone(c.execute('SELECT ano_letivo_id FROM ano_letivo_auditoria WHERE id=1').fetchone()[0])

    def test_bloqueia_ano_com_alunos_mesmo_sem_vinculo_anual(self):
        self.banco.execute('INSERT INTO alunos VALUES(501,1,1,300)')
        self.assertFalse(analisar_ano_para_exclusao(self.banco.cursor(),3)['pode_excluir'])
        with self.assertRaises(ValueError): apagar_ano_seguro(self.banco.cursor(),3,ano_atual=2026)

    def test_bloqueia_prova_associada_a_turma(self):
        self.banco.execute('INSERT INTO provas VALUES(90,3,300)')
        self.assertFalse(analisar_ano_para_exclusao(self.banco.cursor(),3)['pode_excluir'])

    def test_bloqueia_referencia_estranha_por_fk(self):
        self.banco.execute('CREATE TABLE notas_extra (id INTEGER PRIMARY KEY, classe_referencia INTEGER, FOREIGN KEY(classe_referencia) REFERENCES turmas(id))')
        self.banco.execute('INSERT INTO notas_extra VALUES(1,300)')
        self.assertFalse(analisar_ano_para_exclusao(self.banco.cursor(),3)['pode_excluir'])

    def test_bloqueia_exclusao_do_2026_real(self):
        self.assertFalse(analisar_ano_para_exclusao(self.banco.cursor(),1)['pode_excluir'])

    def test_bloqueia_turma_usada_no_plano_de_outro_ano(self):
        self.banco.execute('INSERT INTO ano_progressao_turmas VALUES(3,100)')
        self.assertFalse(analisar_ano_para_exclusao(self.banco.cursor(),2)['pode_excluir'])

    def test_permitido_sem_efeito_de_outra_escola(self):
        self.assertTrue(analisar_ano_para_exclusao(self.banco.cursor(),3)['pode_excluir'])
        apagar_ano_seguro(self.banco.cursor(),3,ano_atual=2026)
        self.assertEqual(self.banco.execute('SELECT COUNT(*) FROM anos_letivos WHERE escola_id=2').fetchone()[0],1)

if __name__=='__main__':unittest.main()
