"""Smoke test sem servidor Flask: edição não destrutiva, impressão multipágina."""
import sqlite3, tempfile, types, sys
from pathlib import Path
try:
    import flask
except ImportError:
    flask=types.ModuleType('flask')
    class Blueprint:
        def __init__(self,*a,**k):pass
        def route(self,*a,**k): return lambda f:f
    flask.Blueprint=Blueprint
    flask.session={};flask.request=types.SimpleNamespace(form={},args={},values={})
    flask.redirect=lambda x:x;flask.url_for=lambda *a,**k:'#'
    flask.render_template=lambda template,**kwargs:dict(template=template,**kwargs)
    flask.flash=lambda *a,**k:None
    flask.jsonify=lambda **k:k
    flask.abort=lambda code: (_ for _ in ()).throw(ValueError(code))
    sys.modules['flask']=flask
import horarios_novo as h
with tempfile.TemporaryDirectory() as tmp:
    path=str(Path(tmp)/'esc.sqlite')
    def connect():
        c=sqlite3.connect(path);c.row_factory=sqlite3.Row;return c
    c=connect()
    c.executescript('''
    CREATE TABLE escolas(id INTEGER PRIMARY KEY,nome_instituicao TEXT,logo TEXT,ano_letivo TEXT);
    INSERT INTO escolas VALUES (1,'Escola Exemplo',NULL,'2026');
    CREATE TABLE turmas(id INTEGER PRIMARY KEY,escola_id INTEGER,nome TEXT,turno TEXT);
    INSERT INTO turmas VALUES (10,1,'5º A','Matutino'),(11,1,'5º B','Vespertino');
    CREATE TABLE usuarios(id INTEGER PRIMARY KEY,nome TEXT);
    INSERT INTO usuarios VALUES (2,'Professora Ana');
    CREATE TABLE professor_vinculos(professor_id INTEGER,turma_id INTEGER,componente_id INTEGER);
    INSERT INTO professor_vinculos VALUES (2,10,4),(2,11,4);
    CREATE TABLE componentes_curriculares(id INTEGER PRIMARY KEY,escola_id INTEGER,nome TEXT);
    INSERT INTO componentes_curriculares VALUES (4,1,'Língua Portuguesa');
    CREATE TABLE horario_periodos(id INTEGER PRIMARY KEY AUTOINCREMENT,escola_id INTEGER,turno TEXT,dia INTEGER,ordem INTEGER,inicio TEXT,fim TEXT,tipo TEXT,UNIQUE(escola_id,turno,dia,ordem));
    CREATE TABLE horario_grade(escola_id INTEGER,turma_id INTEGER,periodo_id INTEGER,componente_id INTEGER,professor_id INTEGER,PRIMARY KEY(escola_id,turma_id,periodo_id));
    ''')
    h._connect=connect
    h.request.form=dict(turno='Matutino',inicio='07:00',aulas='5',duracao='50',apos='3',intervalo='15')
    h._configurar_turno(c,1)
    h.request.form=dict(turno='Vespertino',inicio='13:00',aulas='4',duracao='50',apos='2',intervalo='15')
    h._configurar_turno(c,1)
    pid1=c.execute("SELECT id FROM horario_periodos WHERE turno='Matutino' AND dia=1 AND ordem=1").fetchone()[0]
    pid2=c.execute("SELECT id FROM horario_periodos WHERE turno='Vespertino' AND dia=1 AND ordem=1").fetchone()[0]
    c.execute('INSERT INTO horario_grade VALUES (1,10,?,4,2)',(pid1,))
    c.execute('INSERT INTO horario_grade VALUES (1,11,?,4,2)',(pid2,))
    c.commit()
    h.request.form=dict(turno='Matutino',inicio='07:20',aulas='5',duracao='45',apos='3',intervalo='15')
    h._configurar_turno(c,1);c.commit()
    assert c.execute('SELECT inicio FROM horario_periodos WHERE id=?',(pid1,)).fetchone()[0]=='07:20'
    assert c.execute('SELECT periodo_id FROM horario_grade WHERE turma_id=10').fetchone()[0]==pid1
    try:
        h.request.form=dict(turno='Matutino',inicio='07:00',aulas='6',duracao='45',apos='3',intervalo='15')
        h._configurar_turno(c,1)
        raise AssertionError('permitiu alterar quantidade de períodos com aulas')
    except ValueError:
        c.rollback()
    try:
        h.request.form=dict(turno='Matutino',inicio='13:00',aulas='5',duracao='45',apos='3',intervalo='15')
        h._configurar_turno(c,1)
        raise AssertionError('permitiu criar choque de professor entre turnos')
    except ValueError:
        c.rollback()
    h.scope=lambda con,escola_param=None:(1,'Administrador Geral')
    h.turmas=lambda con,escola,cargo: con.execute('SELECT * FROM turmas').fetchall()
    h.request.args=dict(escola_id='1',modo='turmas',turno='todos')
    h.render_template=lambda template,**kw:dict(template=template,**kw)
    result=h.imprimir_grade()
    assert result['template']=='horarios_novo/imprimir.html' and len(result['paginas'])==2
    assert result['paginas'][0]['quadros'][0]['linhas'][0]['celulas'][0]['texto']=='Língua Portuguesa'
    h.request.args=dict(escola_id='1',modo='professores',turno='todos')
    result=h.imprimir_grade()
    assert len(result['paginas'])==1
    assert len(result['paginas'][0]['quadros'])==2,'cada professor deve ter os 2 turnos na mesma página'
    assert result['paginas'][0]['nome']=='Professora Ana'
    c.close()
    print('OK V10: períodos editáveis preservam IDs e aulas, conflito entre turnos bloqueado, impressão uma página por turma/professor e dois turnos agrupados.')
