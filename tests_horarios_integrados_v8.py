"""Teste de regressão independente de Flask e da base de produção.
Executar: python tests_horarios_integrados_v8.py
"""
import os, sys, sqlite3, tempfile, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

# No ambiente de testes é permitido carregar as funções de rota sem subir um servidor Flask.
try:
    import flask
except ImportError:
    flask = types.ModuleType('flask')
    class Blueprint:
        def __init__(self, *a, **k): pass
        def route(self, *a, **k): return lambda f:f
    class HTTPError(Exception): pass
    def abort(code): raise HTTPError(code)
    flask.Blueprint=Blueprint
    flask.session={}
    flask.request=types.SimpleNamespace(form={}, values={}, args={})
    flask.redirect=lambda value:value
    flask.url_for=lambda name,**kwargs:name
    flask.render_template=lambda *a,**kw:kw
    flask.flash=lambda *a,**kw:None
    flask.jsonify=lambda **kw:kw
    flask.abort=abort
    sys.modules['flask']=flask
from horarios_integracao_v8 import consultar_curriculo, preencher_matriz_institucional, turmas_ativas
import horarios_novo as hr

class Multi(dict):
    def get(self, key, default=None, type=None):
        v=super().get(key, default)
        if type is None:return v
        try:return type(v)
        except (TypeError,ValueError):return default

def make_conn(path):
    con=sqlite3.connect(path)
    con.row_factory=sqlite3.Row
    return con

with tempfile.TemporaryDirectory() as td:
    path=Path(td)/'teste.sqlite'
    con=make_conn(path)
    con.executescript('''
    CREATE TABLE escolas(id INTEGER PRIMARY KEY,nome_instituicao TEXT);
    CREATE TABLE usuarios(id INTEGER PRIMARY KEY,nome TEXT,escola_id INTEGER,ativo INTEGER);
    CREATE TABLE anos_letivos(id INTEGER PRIMARY KEY,escola_id INTEGER,ano INTEGER,ativo INTEGER);
    CREATE TABLE turmas(id INTEGER PRIMARY KEY, escola_id INTEGER,nome TEXT,etapa TEXT,ano TEXT,ano_letivo TEXT,ano_letivo_id INTEGER,turno TEXT);
    CREATE TABLE componentes_curriculares(id INTEGER PRIMARY KEY,escola_id INTEGER,nome TEXT,etapa_ensino TEXT,ativo INTEGER,carga_horaria_semanal INTEGER,carga_horaria_anual INTEGER);
    CREATE TABLE componente_turmas(escola_id INTEGER,componente_id INTEGER,turma_id INTEGER,UNIQUE(escola_id,componente_id,turma_id));
    CREATE TABLE professor_vinculos(id INTEGER PRIMARY KEY,professor_id INTEGER,turma_id INTEGER,componente_id INTEGER);
    INSERT INTO escolas VALUES(1,'Escola Exemplo'),(2,'Outra Escola');
    INSERT INTO usuarios VALUES(10,'Professora Ana',1,1),(11,'Professor Bruno',1,1),(20,'Professora B',2,1);
    INSERT INTO anos_letivos VALUES(1,1,2026,1),(2,1,2025,0),(3,2,2026,1);
    INSERT INTO turmas VALUES
       (101,1,'5A','Fundamental', '5º','2026',1,'Matutino'),
       (102,1,'5B','Fundamental', '5º','2026',1,'Matutino'),
       (103,1,'5C','Fundamental','5º','2025',2,'Matutino'),
       (201,2,'5D','Fundamental','5º','2026',3,'Matutino');
    INSERT INTO componentes_curriculares VALUES
       (301,1,'Matemática','Fundamental',1,3,120),
       (302,1,'História','Fundamental',1,2,80),
       (303,1,'Inglês','Fundamental',1,1,40),
       (401,2,'Matemática','Fundamental',1,3,120);
    INSERT INTO componente_turmas VALUES(1,301,101),(1,301,102),(1,302,101),(1,303,102);
    INSERT INTO professor_vinculos VALUES(1,10,101,301),(2,10,102,301),(3,11,101,302);
    ''')
    con.commit()
    hr._connect=lambda:make_conn(path)
    con.executescript("""CREATE TABLE horario_matriz(escola_id INTEGER, turma_id INTEGER, componente_id INTEGER, aulas_semanais INTEGER, PRIMARY KEY(escola_id,turma_id,componente_id)); CREATE TABLE horario_grade(escola_id INTEGER, turma_id INTEGER, periodo_id INTEGER, componente_id INTEGER, professor_id INTEGER, PRIMARY KEY(escola_id,turma_id,periodo_id)); CREATE TABLE horario_periodos(id INTEGER PRIMARY KEY AUTOINCREMENT, escola_id INTEGER, turno TEXT, dia INTEGER, ordem INTEGER, inicio TEXT, fim TEXT, tipo TEXT, UNIQUE(escola_id,turno,dia,ordem));""")
    # import da carga só para as turmas do ano ativo da mesma escola
    lista=turmas_ativas(con,1)
    assert {t['id'] for t in lista}=={101,102}
    changes=preencher_matriz_institucional(con,1,lista)
    assert changes==4, changes
    con.commit()
    assert preencher_matriz_institucional(con,1,lista)==0
    assert not con.execute('SELECT 1 FROM horario_matriz WHERE turma_id=103').fetchone()
    resumo=consultar_curriculo(con,1)
    assert resumo['totais']=={'turmas':2,'componentes':3,'vinculos':4},resumo['totais']
    assert {t['nome'] for t in resumo['turmas']}=={'5A','5B'}
    assert [c for c in resumo['componentes'] if c['nome']=='História'][0]['turmas'][0]['nome']=='5A'
    assert any(c['carga_horaria_anual']==120 for c in resumo['componentes'])
    # Preserva carga individual customizada da turma.
    con.execute('UPDATE horario_matriz SET aulas_semanais=5 WHERE turma_id=102 AND componente_id=301')
    assert preencher_matriz_institucional(con,1,lista)==0
    assert con.execute('SELECT aulas_semanais FROM horario_matriz WHERE turma_id=102 AND componente_id=301').fetchone()['aulas_semanais']==5

    # Definição do turno e grade em duas turmas.
    from datetime import datetime
    for dia in range(1,6):
        for ordem,hora in [(1,'07:00'),(2,'07:50'),(3,'08:40'),(4,'09:30')]:
            fim=(datetime.strptime(hora,'%H:%M').timestamp()+50*60)
            from datetime import timedelta
            final=(datetime.strptime(hora,'%H:%M')+timedelta(minutes=50)).strftime('%H:%M')
            con.execute('INSERT INTO horario_periodos(escola_id,turno,dia,ordem,inicio,fim,tipo) VALUES (1,?,?,?,?,?,?)',('Matutino',dia,ordem,hora,final,'aula'))
    p1=con.execute('SELECT id FROM horario_periodos WHERE dia=1 AND ordem=1').fetchone()['id']
    p2=con.execute('SELECT id FROM horario_periodos WHERE dia=1 AND ordem=2').fetchone()['id']
    con.execute('CREATE TABLE horario_disponibilidade(escola_id INTEGER, professor_id INTEGER, periodo_id INTEGER, estado INTEGER)')
    con.execute('INSERT INTO horario_disponibilidade VALUES(1,10,?,2)',(p1,))
    try:
        hr._validar_alocacao(con,1,101,p1,301,10)
        raise AssertionError('Disponibilidade bloqueada aceita')
    except ValueError as exc:
        assert 'indisponível' in str(exc)
    con.execute('UPDATE horario_disponibilidade SET estado=1')
    hr._validar_alocacao(con,1,101,p1,301,10)
    con.execute('INSERT INTO horario_grade VALUES(1,101,?,?,?)',(p1,301,10))
    try:
        hr._validar_alocacao(con,1,102,p1,301,10)
        raise AssertionError('Não bloqueou docente em duas turmas no mesmo período')
    except ValueError as e: assert 'professor' in str(e)
    # Professor ainda não vinculado é permitido: a grade fica com A definir.
    hr._validar_alocacao(con,1,102,p1,301,0)
    con.execute('INSERT INTO horario_grade VALUES(1,102,?,?,0)',(p1,301))
    assert con.execute('SELECT professor_id FROM horario_grade WHERE turma_id=102 AND periodo_id=?',(p1,)).fetchone()['professor_id']==0
    # Não pode alocar mais aulas do que a carga da matriz.
    for p in con.execute('SELECT id FROM horario_periodos WHERE dia=2 AND ordem<=2').fetchall():
        hr._validar_alocacao(con,1,101,p['id'],301,0)
        con.execute('INSERT INTO horario_grade VALUES(1,101,?,?,0)',(p['id'],301))
    try:
        hr._validar_alocacao(con,1,101,p2,301,0)
        raise AssertionError('Carga excedida não foi bloqueada')
    except ValueError as e: assert 'carga' in str(e)
    # Turma histórica não pode ter o horário alterado.
    try:
        hr._validar_alocacao(con,1,103,p2,301,0)
        raise AssertionError('Turma antiga alterável')
    except ValueError as e: assert 'ano letivo' in str(e)
    con.commit()
    # Teste de geração assistida: não sobrepõe nenhum horário já salvo.
    hr.session.update({'usuario_id':10,'usuario_cargo':'Administrador Geral','escola_id':1,'portal_csrf':'teste'})
    hr.request.form=Multi(escola_id='1',turno='Matutino',csrf_token='teste')
    resposta=hr.gerar_assistido()
    assert resposta['ok'] and resposta['adicionadas']>0,resposta
    con=make_conn(path)
    assert con.execute('SELECT professor_id FROM horario_grade WHERE turma_id=101 AND periodo_id=?',(p1,)).fetchone()['professor_id']==10
    assert con.execute('SELECT professor_id FROM horario_grade WHERE turma_id=102 AND periodo_id=?',(p1,)).fetchone()['professor_id']==0
    assert con.execute('SELECT COUNT(*) n FROM horario_grade WHERE turma_id=103').fetchone()['n']==0
    # Apagar turno com aulas deve preservar configuração existente.
    hr.request.form=Multi(escola_id='1',turno='Matutino',confirmacao='EXCLUIR',csrf_token='teste')
    retorno=hr.excluir_turno()
    assert retorno == '.index'
    assert con.execute('SELECT COUNT(*) n FROM horario_periodos WHERE escola_id=1').fetchone()['n']>0
    # Configurar novo turno vazio e remover com EXCLUIR.
    for dia in range(1,6):
        con.execute('INSERT INTO horario_periodos(escola_id,turno,dia,ordem,inicio,fim,tipo) VALUES(1,"Noturno",?,1,"19:00","19:50","aula")',(dia,))
    con.commit()
    hr.request.form=Multi(escola_id='1',turno='Noturno',confirmacao='EXCLUIR',csrf_token='teste')
    hr.excluir_turno()
    assert con.execute('SELECT COUNT(*) n FROM horario_periodos WHERE turno="Noturno"').fetchone()['n']==0
    assert con.execute('SELECT COUNT(*) n FROM turmas WHERE escola_id=1').fetchone()['n']==3
    print('OK: integração, carga, vínculo turma, ano ativo, conflitos, professor a definir, limites, gerador e exclusão segura')
