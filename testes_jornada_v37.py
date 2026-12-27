"""Testes offline da Jornada de Aprendizagem; sem acesso ao banco de produção.
Execute: python testes_jornada_v37.py
"""
import sqlite3
import sys
import types
import unittest

try:
    import flask  # noqa: F401
except ImportError:
    fake=types.ModuleType('flask')
    def stub(*a,**kw):return None
    for nome in ('abort','flash','redirect','render_template','url_for'):
        setattr(fake,nome,stub)
    fake.request=types.SimpleNamespace()
    sys.modules['flask']=fake
from ark_play_jornada import (criar_tabelas_jornada, avaliar_etapa,avaliar_trilha,
     atualizar_medalhas_jornada,missao_bloqueada_jornada,nivel_jornada,trilha_tem_respostas,
     registrar_jornada)


class JornadaV37(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.db.executescript('''
            CREATE TABLE missoes(id INTEGER PRIMARY KEY, escola_id INTEGER, turma_id INTEGER,
                componente_id INTEGER, titulo TEXT,modo TEXT,publicada INTEGER,inicio_em TEXT,fim_em TEXT);
            CREATE TABLE itens(missao_id INTEGER, questao_id INTEGER, ordem INTEGER);
            CREATE TABLE respostas(missao_id INTEGER, aluno_id INTEGER, questao_id INTEGER,
                resposta TEXT,acertou INTEGER,criado_em TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(missao_id,aluno_id,questao_id));
        ''')
        criar_tabelas_jornada(self.db)
        self.db.execute('''INSERT INTO jornada_trilhas
           (id,escola_id,turma_id,componente_id,disciplina,titulo,descricao,minimo_percent,sequencial,publicada,criado_por)
           VALUES(1,1,10,5,'Matemática','Frações e porcentagem','Teste',70,1,1,3)''')
        for ordem,eid,mid in [(1,1,100),(2,2,101)]:
            self.db.execute('''INSERT INTO jornada_etapas(id,trilha_id,ordem,titulo,minimo_percent)
                             VALUES(?,?,?,?,?)''',(eid,1,ordem,f'Etapa {ordem}',70))
            self.db.execute('''INSERT INTO missoes(id,escola_id,turma_id,componente_id,titulo,modo,publicada)
                             VALUES(?,?,?,?,?,?,1)''',(mid,1,10,5,f'Missão {ordem}','classica'))
            self.db.execute('INSERT INTO jornada_etapa_missoes(etapa_id,missao_id) VALUES(?,?)',(eid,mid))
            for i in range(4):self.db.execute('INSERT INTO itens VALUES(?,?,?)',(mid,mid*10+i,i))
        self.db.commit()
    def tearDown(self):self.db.close()
    def trilha(self):return self.db.execute('SELECT * FROM jornada_trilhas WHERE id=1').fetchone()
    def responder(self,missao_id,aluno_id,acertos):
        for i in range(4):
            self.db.execute('''INSERT INTO respostas(missao_id,aluno_id,questao_id,resposta,acertou,criado_em)
                   VALUES(?,?,?,'A',?,'2026-12-27 10:00:00')''',(missao_id,aluno_id,missao_id*10+i,int(i<acertos)))
        self.db.commit()
    def test_bloqueio_sequencial(self):
        self.assertTrue(missao_bloqueada_jornada(self.db,101,10,1,10))
        self.assertFalse(missao_bloqueada_jornada(self.db,100,10,1,10))
        self.assertFalse(missao_bloqueada_jornada(self.db,999,10,1,10))
        self.responder(100,10,3)
        self.assertFalse(missao_bloqueada_jornada(self.db,101,10,1,10))
    def test_progresso_criterio_e_tentativa(self):
        self.responder(100,10,3)
        self.responder(101,10,2)
        aval=avaliar_trilha(self.db,self.trilha(),10)
        self.assertEqual(aval['concluidas'],1)
        self.assertEqual(aval['etapas'][1]['taxa'],50)
        self.assertTrue(aval['etapas'][1]['precisa_praticar'])
        self.db.execute('INSERT INTO jornada_praticas(etapa_id,aluno_id,acertos,total) VALUES(2,10,4,4)')
        self.assertTrue(avaliar_trilha(self.db,self.trilha(),10)['completa'])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM respostas WHERE aluno_id=10').fetchone()[0],8)
    def test_medalhas_sem_duplicidade(self):
        self.responder(100,10,4)
        novas=atualizar_medalhas_jornada(self.db,10,1,10)
        self.assertIn('bronze',novas)
        self.assertEqual(atualizar_medalhas_jornada(self.db,10,1,10),[])
        self.responder(101,10,4)
        novas=atualizar_medalhas_jornada(self.db,10,1,10)
        self.assertIn('primeira_trilha',novas)
        self.assertIn('trilha_1',novas)
    def test_escopo_da_escola_e_turma(self):
        self.responder(100,10,4)
        self.assertEqual(atualizar_medalhas_jornada(self.db,10,2,10),[])
        self.assertEqual(atualizar_medalhas_jornada(self.db,10,1,11),[])
        self.assertEqual(avaliar_trilha(self.db,self.trilha(),11)['concluidas'],0)
    def test_pontos_preservados_niveis(self):
        self.assertEqual(nivel_jornada(0),(1,'Iniciante'))
        self.assertEqual(nivel_jornada(100),(2,'Explorador'))
        self.assertEqual(nivel_jornada(250),(3,'Aprendiz'))
        self.assertEqual(nivel_jornada(500),(4,'Estrategista'))
        self.assertEqual(nivel_jornada(900),(5,'Mestre da Jornada'))
    def test_rascunho_e_respostas(self):
        self.assertFalse(trilha_tem_respostas(self.db,1))
        self.responder(100,10,2)
        self.assertTrue(trilha_tem_respostas(self.db,1))
        self.db.execute('UPDATE jornada_trilhas SET publicada=0 WHERE id=1')
        self.assertFalse(missao_bloqueada_jornada(self.db,101,10,1,10))
    def test_migracao_idempotente(self):
        criar_tabelas_jornada(self.db);criar_tabelas_jornada(self.db)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM jornada_etapas').fetchone()[0],2)
    def test_integridade_meta(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute('INSERT INTO jornada_etapas(trilha_id,ordem,titulo,minimo_percent) VALUES(1,3,\'inválido\',110)')
    def test_missao_historica_concluida_consultavel(self):
        self.responder(101,11,3)
        # A antiga missão respondida não é escondida, ainda que a fase precedente esteja bloqueada.
        self.assertFalse(missao_bloqueada_jornada(self.db,101,11,1,10))
    def test_domino_consolidado_por_dois_contextos(self):
        self.db.execute('INSERT INTO missoes VALUES(102,1,10,5,\'Complementar\',\'classica\',1,NULL,NULL)')
        self.db.execute('INSERT INTO itens VALUES(102,1020,1)')
        self.db.execute('INSERT INTO jornada_etapa_missoes VALUES(1,102)')
        self.responder(100,10,4)
        self.db.execute('''INSERT INTO respostas VALUES(102,10,1020,'A',1,'2026-12-28 10:00:00')''')
        aval=avaliar_trilha(self.db,self.trilha(),10)
        self.assertEqual(aval['etapas'][0]['status'],'dominio_consolidado')
    def test_todas_as_rotas_da_jornada_registradas(self):
        class FakeApp:
            def __init__(self):self.paths=[]
            def _decorator(self,path,**kw):
                def registrar(fn):self.paths.append((path,fn.__name__));return fn
                return registrar
            get=_decorator
            route=_decorator
        app=FakeApp()
        registrar_jornada(app,*([lambda *a,**kw:None]*12))
        self.assertEqual(len(app.paths),8)
        self.assertEqual(len({x[0] for x in app.paths}),8)

if __name__=='__main__':unittest.main(verbosity=2)
