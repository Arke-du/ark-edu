import unittest,sqlite3
from ano_letivo_exclusao_segura import reverter_ano_com_progressao,analisar_reversao_progressao

class ReversaoV36(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
        CREATE TABLE escolas(id INTEGER PRIMARY KEY,ano_letivo TEXT);
        CREATE TABLE anos_letivos(id INTEGER PRIMARY KEY,escola_id INTEGER,ano INTEGER,
          ativo INTEGER DEFAULT 0,encerrado INTEGER DEFAULT 0);
        CREATE TABLE turmas(id INTEGER PRIMARY KEY,escola_id INTEGER,ano_letivo_id INTEGER,etapa TEXT,ano TEXT,
          FOREIGN KEY (ano_letivo_id) REFERENCES anos_letivos(id));
        CREATE TABLE alunos(id INTEGER PRIMARY KEY,escola_id INTEGER,ano_letivo_id INTEGER,turma_id INTEGER,
          FOREIGN KEY (turma_id) REFERENCES turmas(id));
        CREATE TABLE aluno_matriculas(id INTEGER PRIMARY KEY,aluno_id INTEGER,escola_id INTEGER,
          ano_letivo_id INTEGER,turma_id INTEGER,situacao TEXT,observacao TEXT,data_encerramento TEXT,
          FOREIGN KEY(ano_letivo_id) REFERENCES anos_letivos(id),FOREIGN KEY(turma_id) REFERENCES turmas(id));
        CREATE TABLE provas(id INTEGER PRIMARY KEY,turma_id INTEGER,ano_letivo_id INTEGER);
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
        INSERT INTO escolas VALUES(1,'2027'),(2,'2026');
        INSERT INTO anos_letivos VALUES(1,1,2026,0,1),(2,1,2027,1,0),(3,2,2026,1,0);
        INSERT INTO turmas VALUES(10,1,1,'Fundamental','5º'),(40,2,3,'Fundamental','4º');
        INSERT INTO provas VALUES(77,10,1);
        INSERT INTO ano_progressao_turmas VALUES(2,10);
        INSERT INTO ano_progressao_alunos VALUES(2,10,1);
        ''')
        for i in range(311):
            turma=100+(i%13)
            self.db.execute('INSERT OR IGNORE INTO turmas VALUES (?,?,?,?,?)',(turma,1,2,'Fundamental','6º'))
            if i==0:self.db.execute('INSERT INTO professor_vinculos VALUES(1,9,?)',(turma,))
            aluno=i+1
            self.db.execute('INSERT INTO alunos VALUES (?,?,?,?)',(aluno,1,2,turma))
            self.db.execute('INSERT INTO aluno_matriculas VALUES (?,?,?,?,?,?,?,?)',
               (aluno,aluno,1,1,10,'Aprovado',None,None))
            self.db.execute('INSERT INTO aluno_matriculas VALUES (?,?,?,?,?,?,?,?)',
               (1000+aluno,aluno,1,2,turma,'Cursando',f'Progressão 2027 (turma origem 10, decisão promover).',None))
        self.db.execute('INSERT INTO alunos VALUES (9000,2,3,40)')
        self.db.commit()
    def tearDown(self):self.db.close()
    def run_revert(self):
        self.db.commit();c=self.db.cursor();c.execute('BEGIN IMMEDIATE')
        try:
            r=reverter_ano_com_progressao(c,2,7)
            self.db.commit()
            return r
        except Exception:
            self.db.rollback()
            raise
    def test_reverte_311_e_retorna_2026(self):
        r=self.run_revert();self.assertEqual(r['matriculas_revertidas'],311)
        self.assertEqual(r['restaurado'],2026)
        self.assertEqual(self.db.execute('SELECT count(*) FROM alunos WHERE escola_id=1').fetchone()[0],311)
        self.assertEqual(self.db.execute('SELECT count(*) FROM aluno_matriculas WHERE ano_letivo_id=2').fetchone()[0],0)
        self.assertEqual(self.db.execute('SELECT count(*) FROM aluno_matriculas WHERE ano_letivo_id=1').fetchone()[0],311)
        self.assertEqual(self.db.execute('SELECT count(*) FROM turmas WHERE ano_letivo_id=2').fetchone()[0],0)
        self.assertEqual(self.db.execute('SELECT ano_letivo FROM escolas WHERE id=1').fetchone()[0],'2026')
        self.assertEqual(self.db.execute('SELECT ativo FROM anos_letivos WHERE id=1').fetchone()[0],1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM provas WHERE ano_letivo_id=1').fetchone()[0],1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM alunos WHERE escola_id=2').fetchone()[0],1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM ano_letivo_auditoria WHERE acao="REVERTER_PROGRESSAO_ANO"').fetchone()[0],1)
    def test_bloqueia_matricula_manual(self):
        self.db.execute('UPDATE aluno_matriculas SET observacao="Novo estudante" WHERE id=1001')
        with self.assertRaisesRegex(ValueError,'não originada'):self.run_revert()
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM aluno_matriculas WHERE ano_letivo_id=2').fetchone()[0],311)
    def test_bloqueia_avaliacao_do_ano_novo(self):
        self.db.execute('INSERT INTO provas VALUES(91,100,2)')
        with self.assertRaisesRegex(ValueError,'provas'):self.run_revert()
        self.assertEqual(self.db.execute('SELECT ativo FROM anos_letivos WHERE id=2').fetchone()[0],1)
    def test_bloqueia_diario(self):
        self.db.execute('CREATE TABLE diario_extra(id INTEGER PRIMARY KEY,turma_id INTEGER,conteudo TEXT)')
        self.db.execute('INSERT INTO diario_extra VALUES(1,100,"Teste")')
        with self.assertRaisesRegex(ValueError,'diario_extra'):self.run_revert()
    def test_bloqueia_uso_externo_de_matricula_por_fk(self):
        self.db.execute('CREATE TABLE vinculos_matricula(id INTEGER PRIMARY KEY,matricula_id INTEGER,FOREIGN KEY(matricula_id) REFERENCES aluno_matriculas(id))')
        self.db.execute('INSERT INTO vinculos_matricula VALUES(1,1001)')
        with self.assertRaisesRegex(ValueError,'matrículas'):self.run_revert()
    def test_bloqueia_apontamento_aluno_alterado(self):
        self.db.execute('UPDATE alunos SET turma_id=101 WHERE id=1')
        with self.assertRaisesRegex(ValueError,'alterada'):self.run_revert()
    def test_bloqueia_reversao_nao_ativa(self):
        self.db.execute('UPDATE anos_letivos SET ativo=0 WHERE id=2')
        with self.assertRaisesRegex(ValueError,'ativo'):self.run_revert()
if __name__=='__main__':unittest.main()
