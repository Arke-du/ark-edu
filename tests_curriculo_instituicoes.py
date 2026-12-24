"""Testes da configuração curricular da instituição. Executar: python -m unittest tests_curriculo_instituicoes.py"""
import json
import sqlite3
import unittest

from curriculo_instituicoes import (preparar_schema_curriculo, ler_payload,
    ler_turmas_iniciais, criar_turmas_iniciais, salvar_componentes,
    ler_turmas_para_edicao, ler_componentes_para_edicao)

ETAPA='Ensino Fundamental - Anos Iniciais'
ETAPA2='Ensino Médio'


class CurriculoInstituicoesTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
        CREATE TABLE escolas(id INTEGER PRIMARY KEY, nome_instituicao TEXT);
        CREATE TABLE anos_letivos(id INTEGER PRIMARY KEY, escola_id INTEGER, ano INTEGER, ativo INTEGER);
        CREATE TABLE turmas(id INTEGER PRIMARY KEY, escola_id INTEGER, nome TEXT, etapa TEXT,
           ano TEXT, turno TEXT, ano_letivo TEXT, ano_letivo_id INTEGER);
        CREATE TABLE componentes_curriculares(id INTEGER PRIMARY KEY, escola_id INTEGER NOT NULL,
           etapa_ensino TEXT NOT NULL, nome TEXT NOT NULL, tipo TEXT DEFAULT 'padrao',
           ativo INTEGER DEFAULT 1);
        CREATE TABLE professor_vinculos(professor_id INTEGER, turma_id INTEGER, componente_id INTEGER,
           FOREIGN KEY(componente_id) REFERENCES componentes_curriculares(id));
        CREATE TABLE horario_matriz (escola_id INTEGER,turma_id INTEGER,componente_id INTEGER,
           aulas_semanais INTEGER,PRIMARY KEY(escola_id,turma_id,componente_id));
        INSERT INTO escolas VALUES(1,'Escola A');INSERT INTO escolas VALUES(2,'Escola B');
        INSERT INTO anos_letivos VALUES(1,1,2026,0);
        INSERT INTO anos_letivos VALUES(2,1,2027,1);
        INSERT INTO anos_letivos VALUES(3,2,2027,1);
        ''')
        self.db.execute("INSERT INTO turmas VALUES(10,1,'5º A',?,'5º Ano','Matutino','2026',1)",(ETAPA,))
        self.db.execute("INSERT INTO turmas VALUES(20,1,'1º A',?,'1º Ano','Matutino','2027',2)",(ETAPA,))
        self.db.execute("INSERT INTO turmas VALUES(30,1,'1º Médio',?,'1ª Série','Vespertino','2027',2)",(ETAPA2,))
        self.db.execute("INSERT INTO turmas VALUES(40,2,'1º B',?,'1º Ano','Matutino','2027',3)",(ETAPA,))
        preparar_schema_curriculo(self.db.cursor())
        self.comp=[{'etapa':ETAPA,'nome':'Matemática','tipo':'padrao'}]
    def tearDown(self): self.db.close()
    def conf(self, ids, s=5, a=200):
        return ler_payload(json.dumps([dict(etapa=ETAPA,nome='Matemática',carga_semanal=s,carga_anual=a,turmas=ids)]), self.comp)
    def test_migracao_conserva_componentes_legados(self):
        self.db.execute("INSERT INTO componentes_curriculares(escola_id,etapa_ensino,nome) VALUES(1,?,?)",(ETAPA,'Matemática'))
        cid=self.db.execute('SELECT id FROM componentes_curriculares').fetchone()[0]
        preparar_schema_curriculo(self.db.cursor())
        r=self.db.execute('SELECT id,carga_horaria_semanal,carga_horaria_anual FROM componentes_curriculares').fetchone()
        self.assertEqual((r[0],r[1],r[2]),(cid,0,0))
    def test_salva_componentes_e_vinculos_e_matriz(self):
        salvar_componentes(self.db.cursor(),1,self.comp,self.conf(['20']))
        c=ler_componentes_para_edicao(self.db.cursor(),1)[0]
        self.assertEqual((c['carga_semanal'],c['carga_anual'],c['turmas']),(5,200,[20]))
        m=self.db.execute('SELECT aulas_semanais FROM horario_matriz').fetchone()[0]
        self.assertEqual(m,5)
    def test_preserva_ids_vinculos_de_professores_e_grade(self):
        salvar_componentes(self.db.cursor(),1,self.comp,self.conf(['20']))
        cid=ler_componentes_para_edicao(self.db.cursor(),1)[0]['id']
        self.db.execute('INSERT INTO professor_vinculos VALUES(1,20,?)',(cid,))
        self.db.execute('UPDATE horario_matriz SET aulas_semanais=4')
        salvar_componentes(self.db.cursor(),1,self.comp,self.conf([],6,300))
        self.assertEqual(ler_componentes_para_edicao(self.db.cursor(),1)[0]['id'],cid)
        self.assertEqual(self.db.execute('SELECT componente_id FROM professor_vinculos').fetchone()[0],cid)
        self.assertEqual(self.db.execute('SELECT aulas_semanais FROM horario_matriz').fetchone()[0],4)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM componente_turmas').fetchone()[0],0)
    def test_historico_de_turmas_preservado(self):
        salvar_componentes(self.db.cursor(),1,self.comp,self.conf(['20']))
        cid=ler_componentes_para_edicao(self.db.cursor(),1)[0]['id']
        self.db.execute('INSERT INTO componente_turmas(escola_id,componente_id,turma_id) VALUES(1,?,10)',(cid,))
        salvar_componentes(self.db.cursor(),1,self.comp,self.conf([]))
        self.assertEqual(self.db.execute('SELECT turma_id FROM componente_turmas').fetchone()[0],10)
        self.assertEqual(len(ler_turmas_para_edicao(self.db.cursor(),1)),2)
    def test_impede_turma_de_outra_escola_ou_etapa_ano(self):
        for ids in (['40'],['30'],['10'],['999999'],['nova_falsa']):
            with self.subTest(ids=ids),self.assertRaises(ValueError):
                with self.db:
                    salvar_componentes(self.db.cursor(),1,self.comp,self.conf(ids))
    def test_cadastro_turmas_iniciais(self):
        turma=dict(temp_id='nova_1',nome='1º A',ano='1º Ano',etapa=ETAPA,turno='Matutino')
        parsed=ler_turmas_iniciais(json.dumps([turma]),[ETAPA])
        ids=criar_turmas_iniciais(self.db.cursor(),1,2027,2,parsed)
        self.assertIn('nova_1',ids)
        salvar_componentes(self.db.cursor(),1,self.comp,self.conf(['nova_1']),ids)
        self.assertEqual(ler_componentes_para_edicao(self.db.cursor(),1)[0]['turmas'],[ids['nova_1']])
    def test_desativacao_preserva_historico_e_reativacao(self):
        salvar_componentes(self.db.cursor(),1,self.comp,self.conf(['20']))
        cid=ler_componentes_para_edicao(self.db.cursor(),1)[0]['id']
        salvar_componentes(self.db.cursor(),1,[],{})
        self.assertEqual(self.db.execute('SELECT ativo FROM componentes_curriculares WHERE id=?',(cid,)).fetchone()[0],0)
        salvar_componentes(self.db.cursor(),1,self.comp,None)
        self.assertEqual(ler_componentes_para_edicao(self.db.cursor(),1)[0]['id'],cid)
        self.assertEqual(self.db.execute('SELECT turma_id FROM componente_turmas').fetchone()[0],20)
    def test_sem_payload_preserva_carga_e_vinculos(self):
        salvar_componentes(self.db.cursor(),1,self.comp,self.conf(['20']))
        salvar_componentes(self.db.cursor(),1,self.comp,None)
        self.assertEqual(ler_componentes_para_edicao(self.db.cursor(),1)[0]['carga_semanal'],5)
    def test_campos_invalidos(self):
        for n in ['-1','41','texto','5.5']:
            with self.subTest(n=n),self.assertRaises(ValueError): self.conf(['20'],s=n)
        with self.assertRaises(ValueError):
            ler_turmas_iniciais('[{"temp_id":"nova_1","nome":"A","ano":"1º","turno":"Vespertino","etapa":"Ensino Médio"}]',[ETAPA])

if __name__=='__main__':unittest.main()
