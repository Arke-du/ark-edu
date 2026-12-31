"""Regressão de isolamento de escolas no planejamento/ativação (Plataforma Educacional V33)."""
import sqlite3
import unittest
from ano_letivo_fluxo import preparar_schema, sincronizar_datas


class EscopoAnualV33(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
          CREATE TABLE escolas(id INTEGER PRIMARY KEY, ano_letivo TEXT);
          CREATE TABLE anos_letivos(id INTEGER PRIMARY KEY, escola_id INTEGER, ano INTEGER,
             data_inicio TEXT, data_fim TEXT, ativo INTEGER, encerrado INTEGER);
          CREATE TABLE turmas(id INTEGER PRIMARY KEY, escola_id INTEGER, ano_letivo_id INTEGER,
             nome TEXT, etapa TEXT, ano TEXT, turno TEXT, ano_letivo TEXT);
          CREATE TABLE alunos(id INTEGER PRIMARY KEY, escola_id INTEGER, ano_letivo_id INTEGER,
             turma_id INTEGER, nome TEXT);
          CREATE TABLE aluno_matriculas(id INTEGER PRIMARY KEY, aluno_id INTEGER,
             escola_id INTEGER, ano_letivo_id INTEGER, turma_id INTEGER,
             situacao TEXT, data_encerramento TEXT, observacao TEXT,
             UNIQUE(aluno_id, ano_letivo_id));
          CREATE TABLE ano_letivo_auditoria(id INTEGER PRIMARY KEY, escola_id INTEGER,
             ano_letivo_id INTEGER, usuario_id INTEGER, acao TEXT, detalhes TEXT);
        ''')
        preparar_schema(self.db.cursor())
        self.db.executescript('''
           INSERT INTO escolas VALUES(1,'2026'),(2,'2025');
           INSERT INTO anos_letivos VALUES
             (1,1,2026,'2026-01-01','2026-12-31',1,0,1),
             (2,1,2027,'2027-01-01','2027-12-31',0,0,1),
             (3,2,2025,'2025-01-01','2025-12-31',1,0,1);
        ''')

    def tearDown(self):
        self.db.close()

    def test_agendamento_futuro_nao_abre_antes_da_data(self):
        resultado = sincronizar_datas(self.db.cursor(), '2026-12-26', escola_id=1)
        self.assertEqual(resultado, {'encerrados': 0, 'abertos': 0})
        self.assertEqual(self.db.execute('SELECT ativo FROM anos_letivos WHERE id=2').fetchone()[0], 0)

    def test_escopo_da_escola_nao_muda_outra_instituicao(self):
        resultado = sincronizar_datas(self.db.cursor(), '2027-01-01', escola_id=1)
        self.assertEqual(resultado['abertos'], 1)
        self.assertEqual(tuple(self.db.execute('SELECT ativo,encerrado FROM anos_letivos WHERE id=3').fetchone()), (1,0))
        self.assertEqual(self.db.execute('SELECT ativo FROM anos_letivos WHERE id=2').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT ano_letivo FROM escolas WHERE id=2').fetchone()[0], '2025')


if __name__ == '__main__':
    unittest.main(verbosity=2)
