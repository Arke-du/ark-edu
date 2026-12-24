import sqlite3
import unittest
from matriz_em_lote import aplicar_matriz, turmas_ano_ativo, listar_componentes


class TestMatrizEmLote(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
            CREATE TABLE anos_letivos(id INTEGER PRIMARY KEY, escola_id INTEGER, ano INTEGER, ativo INTEGER);
            CREATE TABLE turmas(id INTEGER PRIMARY KEY, escola_id INTEGER, nome TEXT,
                ano TEXT, etapa TEXT, turno TEXT, ano_letivo TEXT, ano_letivo_id INTEGER);
            CREATE TABLE componentes_curriculares(id INTEGER PRIMARY KEY, escola_id INTEGER,
                nome TEXT, etapa_ensino TEXT, ativo INTEGER, carga_horaria_semanal INTEGER);
            CREATE TABLE horario_matriz(escola_id INTEGER,turma_id INTEGER,componente_id INTEGER,
                aulas_semanais INTEGER,PRIMARY KEY(escola_id,turma_id,componente_id));
            CREATE TABLE horario_grade(escola_id INTEGER,turma_id INTEGER,componente_id INTEGER,
                periodo_id INTEGER,professor_id INTEGER);
            CREATE TABLE componente_turmas(escola_id INTEGER, turma_id INTEGER, componente_id INTEGER,
                PRIMARY KEY (escola_id, turma_id, componente_id));
            INSERT INTO anos_letivos VALUES (1,10,2026,1),(2,10,2025,0),(3,11,2026,1);
            INSERT INTO turmas VALUES
              (1,10,'5A','5º Ano','Ensino Fundamental - Anos Iniciais','Matutino','2026',1),
              (2,10,'5B','5º Ano','Ensino Fundamental - Anos Iniciais','Vespertino','2026',1),
              (3,10,'8A','8º Ano','Ensino Fundamental - Anos Finais','Matutino','2026',1),
              (4,10,'5A antiga','5º Ano','Ensino Fundamental - Anos Iniciais','Matutino','2025',2),
              (5,11,'Outra escola','5º Ano','Ensino Fundamental - Anos Iniciais','Matutino','2026',3);
            INSERT INTO componentes_curriculares VALUES
              (1,10,'Português','Ensino Fundamental - Anos Iniciais',1,5),
              (2,10,'Matemática','Ensino Fundamental - Anos Iniciais',1,4),
              (3,10,'História','Ensino Fundamental - Anos Finais',1,3),
              (4,11,'Ciências','Ensino Fundamental - Anos Iniciais',1,3),
              (5,10,'Desativada','Ensino Fundamental - Anos Iniciais',0,2);
            INSERT INTO horario_matriz VALUES (10,1,1,5),(10,4,1,7);
        ''')
        self.allowed = turmas_ano_ativo(self.db,10,self.db.execute('SELECT * FROM turmas WHERE escola_id=10').fetchall())

    def tearDown(self): self.db.close()

    def query(self, t, c):
        r = self.db.execute('SELECT aulas_semanais FROM horario_matriz WHERE escola_id=10 AND turma_id=? AND componente_id=?',(t,c)).fetchone()
        return r[0] if r else None

    def test_filtro_ano_ativo(self):
        self.assertEqual({r['id'] for r in self.allowed}, {1,2,3})

    def test_lote_multiplas_turmas(self):
        s=aplicar_matriz(self.db,10,self.allowed,[1,2],{1:5,2:4},'substituir');self.db.commit()
        self.assertEqual(s['gravadas'],4)
        self.assertEqual(self.query(2,1),5)
        self.assertEqual(self.query(1,2),4)
        self.assertEqual(self.query(4,1),7)  # Histórico preservado
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM componente_turmas WHERE escola_id=10').fetchone()[0],4)

    def test_nao_sobrescrever_sem_permissao_explicitada(self):
        s=aplicar_matriz(self.db,10,self.allowed,[1,2],{1:2},'vazias');self.db.commit()
        self.assertEqual(s['gravadas'],1)
        self.assertEqual(s['preservadas'],1)
        self.assertEqual(self.query(1,1),5)
        self.assertEqual(self.query(2,1),2)

    def test_aplica_somente_etapas_compatíveis(self):
        s=aplicar_matriz(self.db,10,self.allowed,[1,2,3],{1:5,3:3},'substituir');self.db.commit()
        self.assertEqual(s['gravadas'],3)
        self.assertIsNone(self.query(3,1))
        self.assertIsNone(self.query(1,3))
        self.assertEqual(self.query(3,3),3)

    def test_bloqueia_turma_historica_e_outra_escola(self):
        for tid in [4,5,999]:
            with self.assertRaises(ValueError): aplicar_matriz(self.db,10,self.allowed,[tid],{1:5})

    def test_bloqueia_componentes_estranhos_e_inativos(self):
        for cid in [4,5,999]:
            with self.assertRaises(ValueError): aplicar_matriz(self.db,10,self.allowed,[1],{cid:3})

    def test_impede_reducao_abaixo_de_aulas_alocadas(self):
        self.db.execute('INSERT INTO horario_grade VALUES (10,1,1,1,1)')
        self.db.execute('INSERT INTO horario_grade VALUES (10,1,1,2,1)')
        with self.assertRaisesRegex(ValueError, 'já existem 2 aula'):
            aplicar_matriz(self.db,10,self.allowed,[1],{1:1},'substituir')
        self.assertEqual(self.query(1,1),5)

    def test_operacao_atomica_em_erro_de_reducao(self):
        self.db.execute('INSERT INTO horario_grade VALUES (10,2,1,1,1)')
        with self.assertRaises(ValueError):
            aplicar_matriz(self.db,10,self.allowed,[1,2],{1:0,2:3},'substituir')
        self.db.rollback()
        self.assertEqual(self.query(1,1),5)
        self.assertEqual(self.query(2,1),None)

    def test_zero_permitido_e_somente_componentes_preenchidos(self):
        aplicar_matriz(self.db,10,self.allowed,[1],{1:0},'substituir');self.db.commit()
        self.assertEqual(self.query(1,1),0)
        self.assertEqual(self.query(1,2),None)

    def test_valida_cargas_e_duplicidade(self):
        for v in [-1,41,'1.5','abc']:
            with self.assertRaises(ValueError): aplicar_matriz(self.db,10,self.allowed,[1],{1:v})
        with self.assertRaises(ValueError): aplicar_matriz(self.db,10,self.allowed,[1,1],{1:5})

    def test_sem_ano_ativo_bloqueia_edicao_de_historico(self):
        self.db.execute('UPDATE anos_letivos SET ativo=0 WHERE escola_id=10')
        lista=turmas_ano_ativo(self.db,10,self.db.execute('SELECT * FROM turmas WHERE escola_id=10'))
        self.assertEqual(lista,[])


if __name__=='__main__': unittest.main()
