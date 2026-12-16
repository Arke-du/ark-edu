"""Execute: python -m unittest tests_gestao_matriculas -v (sem Flask/Asaas)."""
import sqlite3
import unittest
from gestao_matriculas import renovar_matriculas, transferir_aluno, destino_progressao


class GestaoMatriculasTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
        CREATE TABLE turmas (id INTEGER PRIMARY KEY, nome TEXT, etapa TEXT, ano TEXT,
                             turno TEXT, escola_id INTEGER, ano_letivo INTEGER,
                             ano_letivo_id INTEGER);
        CREATE TABLE anos_letivos (id INTEGER PRIMARY KEY, escola_id INTEGER,
                                   ano INTEGER, ativo INTEGER, encerrado INTEGER);
        CREATE TABLE alunos (id INTEGER PRIMARY KEY, nome TEXT, matricula TEXT,
                             turma_id INTEGER, escola_id INTEGER, ano_letivo_id INTEGER);
        CREATE TABLE aluno_matriculas (id INTEGER PRIMARY KEY, aluno_id INTEGER,
                escola_id INTEGER, ano_letivo_id INTEGER, turma_id INTEGER,
                situacao TEXT, observacao TEXT,
                UNIQUE(aluno_id, ano_letivo_id));
        CREATE TABLE aluno_transferencias (id INTEGER PRIMARY KEY, aluno_id INTEGER,
                escola_id INTEGER, ano_letivo_id INTEGER, turma_origem_id INTEGER,
                turma_destino_id INTEGER, usuario_id INTEGER, observacao TEXT,
                criado_em TEXT DEFAULT CURRENT_TIMESTAMP);
        INSERT INTO anos_letivos VALUES(1,1,2026,0,1);
        INSERT INTO anos_letivos VALUES(2,1,2027,1,0);
        INSERT INTO turmas VALUES(10,'B','Ensino Fundamental - Anos Iniciais','5º Ano','Vespertino',1,2026,1);
        INSERT INTO turmas VALUES(11,'A','Ensino Fundamental - Anos Finais','9º Ano','Matutino',1,2026,1);
        INSERT INTO turmas VALUES(12,'A','Ensino Médio','3ª Série','Matutino',1,2026,1);
        INSERT INTO turmas VALUES(20,'B','Ensino Fundamental - Anos Iniciais','5º Ano','Vespertino',1,2027,2);
        INSERT INTO turmas VALUES(30,'C','Ensino Fundamental - Anos Finais','6º Ano','Vespertino',1,2027,2);
        INSERT INTO turmas VALUES(99,'X','Ensino Fundamental - Anos Finais','6º Ano','Vespertino',2,2027,2);
        INSERT INTO alunos VALUES (1,'Ana','A1',10,1,1);
        INSERT INTO alunos VALUES (2,'Breno','B1',10,1,1);
        INSERT INTO alunos VALUES (3,'Clara','C1',11,1,1);
        INSERT INTO alunos VALUES (4,'Diego','D1',12,1,1);
        INSERT INTO alunos VALUES (5,'Eva','E1',10,1,1);
        INSERT INTO alunos VALUES (6,'Fábio','F1',10,1,1);
        INSERT INTO aluno_matriculas (aluno_id,escola_id,ano_letivo_id,turma_id,situacao)
          VALUES (1,1,1,10,'Cursando'),(2,1,1,10,'Reprovado'),
                 (3,1,1,11,'Aprovado'),(4,1,1,12,'Cursando'),
                 (5,1,1,10,'Transferido');
        ''')
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_progressao_cria_destinos_e_preserva_historico(self):
        c = self.db.cursor()
        r = renovar_matriculas(c, 1, 1, 2, 2027)
        self.assertEqual(4, r['promovidos'])  # 1,2,3 e 6 legado
        self.assertEqual(2, r['ignorados'])   # EM 3 e transferido
        self.assertEqual(2, r['turmas_criadas'])
        self.assertEqual(1, r['repetentes'])
        self.assertEqual('5º Ano', c.execute('SELECT t.ano FROM alunos a JOIN turmas t ON t.id=a.turma_id WHERE a.id=2').fetchone()[0])
        self.assertEqual('6º Ano', c.execute('SELECT t.ano FROM alunos a JOIN turmas t ON t.id=a.turma_id WHERE a.id=1').fetchone()[0])
        self.assertEqual('1ª Série', c.execute('SELECT t.ano FROM alunos a JOIN turmas t ON t.id=a.turma_id WHERE a.id=3').fetchone()[0])
        self.assertEqual(10, c.execute('SELECT turma_id FROM aluno_matriculas WHERE aluno_id=1 AND ano_letivo_id=1').fetchone()[0])
        self.assertEqual(1, c.execute('SELECT COUNT(*) FROM alunos WHERE id=1').fetchone()[0])
        self.assertEqual(0, renovar_matriculas(c, 1, 1, 2, 2027)['promovidos'])
        self.assertEqual(4, c.execute('SELECT COUNT(*) FROM aluno_matriculas WHERE ano_letivo_id=2').fetchone()[0])

    def test_transferencia_preserva_matricula_e_audita(self):
        c = self.db.cursor()
        renovar_matriculas(c, 1, 1, 2, 2027)
        src = c.execute('SELECT turma_id FROM alunos WHERE id=1').fetchone()[0]
        transferir_aluno(c, aluno_id=1, turma_origem_id=src, turma_destino_id=30,
                         escola_id=1, ano_letivo_id=2, usuario_id=12, observacao='Alteração de turma')
        self.assertEqual(30, c.execute('SELECT turma_id FROM aluno_matriculas WHERE aluno_id=1 AND ano_letivo_id=2').fetchone()[0])
        self.assertEqual(10, c.execute('SELECT turma_id FROM aluno_matriculas WHERE aluno_id=1 AND ano_letivo_id=1').fetchone()[0])
        self.assertEqual(30, c.execute('SELECT turma_id FROM alunos WHERE id=1').fetchone()[0])
        self.assertEqual(1, c.execute('SELECT COUNT(*) FROM aluno_transferencias WHERE aluno_id=1').fetchone()[0])
        with self.assertRaisesRegex(ValueError, 'não está matriculado'):
            transferir_aluno(c, aluno_id=1, turma_origem_id=src, turma_destino_id=30,
                             escola_id=1, ano_letivo_id=2, usuario_id=12)
        with self.assertRaisesRegex(ValueError, 'mesma instituição'):
            transferir_aluno(c, aluno_id=1, turma_origem_id=30, turma_destino_id=99,
                             escola_id=1, ano_letivo_id=2, usuario_id=12)
        with self.assertRaisesRegex(ValueError, 'ano encerrado'):
            transferir_aluno(c, aluno_id=2, turma_origem_id=10, turma_destino_id=11,
                             escola_id=1, ano_letivo_id=1, usuario_id=12)

    def test_series_sem_correspondencia_nao_sao_inventadas(self):
        self.assertIsNone(destino_progressao('EJA', 'EJA — 1º Segmento'))
        self.assertIsNone(destino_progressao('Ensino Médio', '3ª Série'))
        self.assertEqual(('Ensino Fundamental - Anos Finais', '6º Ano'),
                         destino_progressao('Ensino Fundamental - Anos Iniciais', '5º Ano'))


if __name__ == '__main__':
    unittest.main()
