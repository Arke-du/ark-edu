"""Testes de progressão e transições sem dependências Flask (SQLite temporário)."""
import sqlite3
import unittest
from ano_letivo_fluxo import preparar_schema, sincronizar_datas, sugerir_destino, escola_termina_5_ano


class FluxoAnualTestes(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
            CREATE TABLE escolas(id INTEGER PRIMARY KEY, ano_letivo TEXT);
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
        preparar_schema(self.db.cursor())
        self.db.execute("INSERT INTO escolas(id,ano_letivo) VALUES(1,'2026')")
        self.db.executemany('''INSERT INTO anos_letivos(id,escola_id,ano,data_inicio,data_fim,ativo,encerrado,publicacao_confirmada)
                              VALUES(?,?,?,?,?,?,?,?)''',[
            (1,1,2026,'2026-02-01','2027-01-01',1,0,1),
            (2,1,2027,'2027-02-01','2027-12-20',0,0,1)
        ])
        self.db.executemany('''INSERT INTO turmas(id,escola_id,ano_letivo_id,nome,etapa,ano,turno,ano_letivo)
                               VALUES(?,?,?,?,?,?,?,?)''', [
            (10,1,1,'A','Ensino Fundamental - Anos Iniciais','5º Ano','Matutino','2026'),
            (11,1,1,'B','Ensino Fundamental - Anos Iniciais','5º Ano','Vespertino','2026'),
        ])
        self.db.executemany('''INSERT INTO alunos(id,escola_id,ano_letivo_id,turma_id,nome)
                               VALUES (?,?,?,?,?)''',[(100,1,1,10,'Aluno aprovado'),(101,1,1,10,'Aluno repetente'),
                                                   (102,1,1,11,'Aluno concluinte'),(103,1,1,11,'Aluno não matriculado')])
        self.db.executemany('''INSERT INTO aluno_matriculas(aluno_id,escola_id,ano_letivo_id,turma_id,situacao)
                               VALUES(?,?,?,?,?)''', [(100,1,1,10,'Cursando'),(101,1,1,10,'Reprovado'),
                                                   (102,1,1,11,'Cursando'),(103,1,1,11,'Transferido')])
        self.db.executemany('''INSERT INTO ano_progressao_turmas
            (ano_destino_id,turma_origem_id,escola_id,nome_destino,etapa_destino,serie_destino,turno_destino,concluir_turma)
            VALUES(?,?,?,?,?,?,?,?)''', [(2,10,1,'A','Ensino Fundamental - Anos Finais','6º Ano','Vespertino',0),
                                           (2,11,1,'B','Ensino Fundamental - Anos Finais','6º Ano','Matutino',1)])
        self.db.executemany('''INSERT INTO ano_progressao_alunos(ano_destino_id,turma_origem_id,aluno_id,decisao)
             VALUES (?,?,?,?)''',[(2,10,100,'promover'),(2,10,101,'repetir'),(2,11,102,'concluir'),
                                 (2,11,103,'nao_matricular')])
        self.db.commit()

    def tearDown(self):self.db.close()

    def row(self,query,params=()):return self.db.execute(query,params).fetchone()

    def test_planejado_nao_ativa_antes(self):
        r=sincronizar_datas(self.db.cursor(),'2027-01-01')
        self.assertEqual(r['abertos'],0)
        self.assertEqual(self.row('SELECT ativo FROM anos_letivos WHERE id=1')[0],1)
        self.assertEqual(self.row('SELECT COUNT(*) FROM aluno_matriculas WHERE ano_letivo_id=2')[0],0)

    def test_ativa_data_progride_conclui_e_nao_duplica(self):
        cur=self.db.cursor()
        self.assertEqual(sincronizar_datas(cur,'2027-02-01')['abertos'],1)
        self.db.commit()
        self.assertEqual(self.row('SELECT ativo FROM anos_letivos WHERE id=2')[0],1)
        self.assertEqual(self.row('SELECT ativo FROM anos_letivos WHERE id=1')[0],0)
        aprovado=self.row('''SELECT a.ano_letivo_id,t.ano,t.turno,am.situacao
                             FROM alunos a JOIN turmas t ON t.id=a.turma_id
                             JOIN aluno_matriculas am ON am.aluno_id=a.id AND am.ano_letivo_id=2
                             WHERE a.id=100''')
        self.assertEqual(tuple(aprovado),(2,'6º Ano','Vespertino','Cursando'))
        repetente=self.row('''SELECT t.ano,t.turno FROM alunos a JOIN turmas t ON t.id=a.turma_id WHERE a.id=101''')
        self.assertEqual(tuple(repetente),('5º Ano','Vespertino'))
        self.assertEqual(self.row('SELECT situacao FROM aluno_matriculas WHERE ano_letivo_id=1 AND aluno_id=101')[0],'Reprovado')
        self.assertEqual(self.row('SELECT situacao FROM aluno_matriculas WHERE ano_letivo_id=1 AND aluno_id=100')[0],'Aprovado')
        self.assertEqual(self.row('SELECT situacao FROM aluno_matriculas WHERE ano_letivo_id=1 AND aluno_id=102')[0],'Concluído')
        self.assertEqual(self.row('SELECT situacao FROM turmas WHERE id=11')[0],'Concluída')
        self.assertEqual(self.row('SELECT COUNT(*) FROM aluno_matriculas WHERE ano_letivo_id=2')[0],2)
        self.assertEqual(self.row('SELECT ano_letivo_id FROM alunos WHERE id=103')[0],1)
        self.assertEqual(sincronizar_datas(cur,'2027-02-01')['abertos'],0)
        self.assertEqual(self.row('SELECT COUNT(*) FROM aluno_matriculas WHERE ano_letivo_id=2')[0],2)
        self.assertEqual(self.row('SELECT ano_letivo FROM escolas WHERE id=1')[0],'2027')

    def test_encerramento_apos_fim_sem_renascer(self):
        cur=self.db.cursor();sincronizar_datas(cur,'2027-02-01')
        self.assertEqual(sincronizar_datas(cur,'2027-12-20')['encerrados'],0)
        self.assertEqual(sincronizar_datas(cur,'2027-12-21')['encerrados'],1)
        self.assertEqual(self.row('SELECT ativo,encerrado FROM anos_letivos WHERE id=2')[:],(0,1))
        self.assertEqual(sincronizar_datas(cur,'2027-12-22')['encerrados'],0)

    def test_nao_publicado_nao_ativa(self):
        self.db.execute('UPDATE anos_letivos SET publicacao_confirmada=0 WHERE id=2')
        self.assertEqual(sincronizar_datas(self.db.cursor(),'2027-02-01')['abertos'],0)

    def test_serie_terminal_da_escola(self):
        turma=self.row('SELECT * FROM turmas WHERE id=10')
        self.assertTrue(escola_termina_5_ano('Ensino Fundamental - Anos Iniciais'))
        self.assertEqual(sugerir_destino(turma,'Ensino Fundamental - Anos Iniciais')[-1],True)
        self.assertEqual(sugerir_destino(turma,'Ensino Fundamental - Anos Iniciais e Anos Finais')[-1],False)


if __name__=='__main__':unittest.main(verbosity=2)
