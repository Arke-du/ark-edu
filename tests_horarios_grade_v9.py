"""Regressão do editor em grade, movimento transacional e validações de escopo.
Independente de Flask em ambiente offline: python tests_horarios_grade_v9.py
"""
import sys, sqlite3, types, tempfile
from pathlib import Path

try:
    import flask
except ImportError:
    flask=types.ModuleType('flask')
    class Blueprint:
        def __init__(self,*args,**kwargs):pass
        def route(self,*args,**kwargs):return lambda f:f
    class Error(Exception):pass
    def abort(code):raise Error(code)
    flask.Blueprint=Blueprint;flask.session={};flask.request=types.SimpleNamespace(form={},values={},args={})
    flask.redirect=lambda val:val;flask.url_for=lambda *args,**kwargs:'#'
    flask.render_template=lambda *args,**kwargs:kwargs;flask.flash=lambda *args,**kwargs:None
    flask.jsonify=lambda **kwargs:kwargs;flask.abort=abort;sys.modules['flask']=flask
import horarios_novo as h
class Multi(dict):
    def get(self,key,default=None,type=None):
        item=super().get(key,default)
        if type is None:return item
        try:return type(item)
        except (TypeError,ValueError):return default

with tempfile.TemporaryDirectory() as tmp:
    path=str(Path(tmp)/'grades.sqlite')
    def connect():
        conn=sqlite3.connect(path);conn.row_factory=sqlite3.Row;return conn
    h._connect=connect
    c=connect()
    c.executescript('''
     CREATE TABLE usuarios(id INTEGER PRIMARY KEY,nome TEXT,escola_id INTEGER,ativo INTEGER);
     CREATE TABLE anos_letivos(id INTEGER PRIMARY KEY,escola_id INTEGER,ano INTEGER,ativo INTEGER);
     CREATE TABLE turmas(id INTEGER PRIMARY KEY, escola_id INTEGER,nome TEXT,etapa TEXT,ano TEXT,ano_letivo TEXT,ano_letivo_id INTEGER,turno TEXT);
     CREATE TABLE componentes_curriculares(id INTEGER PRIMARY KEY,escola_id INTEGER,nome TEXT,etapa_ensino TEXT,ativo INTEGER,carga_horaria_semanal INTEGER,carga_horaria_anual INTEGER);
     CREATE TABLE professor_vinculos(id INTEGER PRIMARY KEY,professor_id INTEGER,turma_id INTEGER,componente_id INTEGER);
     INSERT INTO usuarios VALUES(10,'Ana',1,1),(11,'Bia',1,1);
     INSERT INTO anos_letivos VALUES(1,1,2026,1),(2,1,2025,0);
     INSERT INTO turmas VALUES(101,1,'5 A','Fundamental','5','2026',1,'Matutino'),
     (102,1,'5 B','Fundamental','5','2026',1,'Matutino'),
     (103,1,'5 Antiga','Fundamental','5','2025',2,'Matutino');
     INSERT INTO componentes_curriculares VALUES(301,1,'Matemática','Fundamental',1,3,120);
     INSERT INTO professor_vinculos VALUES(1,10,101,301),(2,10,102,301);
     CREATE TABLE horario_matriz(escola_id INTEGER,turma_id INTEGER,componente_id INTEGER,aulas_semanais INTEGER,
       PRIMARY KEY(escola_id,turma_id,componente_id));
     CREATE TABLE horario_grade(escola_id INTEGER,turma_id INTEGER,periodo_id INTEGER,componente_id INTEGER,professor_id INTEGER,
       PRIMARY KEY(escola_id,turma_id,periodo_id));
     CREATE TABLE horario_periodos(id INTEGER PRIMARY KEY AUTOINCREMENT, escola_id INTEGER,turno TEXT,dia INTEGER,ordem INTEGER,inicio TEXT,fim TEXT,tipo TEXT,
       UNIQUE(escola_id,turno,dia,ordem));
     INSERT INTO horario_matriz VALUES(1,101,301,3),(1,102,301,3);
     INSERT INTO horario_periodos(id,escola_id,turno,dia,ordem,inicio,fim,tipo) VALUES
      (1,1,'Matutino',1,1,'07:00','07:50','aula'),
      (2,1,'Matutino',1,2,'07:50','08:40','aula'),
      (3,1,'Matutino',1,3,'08:40','09:30','aula'),
      (4,1,'Matutino',2,1,'07:00','07:50','aula'),
      (5,1,'Vespertino',1,1,'13:00','13:50','aula'),
      (6,1,'Matutino',1,4,'09:30','09:45','intervalo'),
      (7,2,'Matutino',1,1,'07:00','07:50','aula');
     INSERT INTO horario_grade VALUES(1,101,1,301,10);
    ''')
    c.commit();c.close()
    h.session.update(usuario_id=10,usuario_cargo='Administrador Geral',escola_id=1,portal_csrf='token')
    def move(tid,src,dest,school='1'):
        h.request.form=Multi(escola_id=school,turma_id=str(tid),origem_periodo_id=str(src),destino_periodo_id=str(dest),csrf_token='token')
        return h.mover_aula()
    def count(src):
        c=connect();val=c.execute('SELECT COUNT(*) FROM horario_grade WHERE escola_id=1 AND turma_id=101 AND periodo_id=?',(src,)).fetchone()[0];c.close();return val
    assert move(101,1,2)['ok'] and count(1)==0 and count(2)==1,'Movimento válido não funcionou'
    assert move(101,2,5)[1]==400 and count(2)==1,'Mudança de turno foi permitida'
    assert move(101,2,6)[1]==400 and count(2)==1,'Movimento para intervalo foi permitido'
    assert move(101,2,7)[1]==400 and count(2)==1,'Movimento para outra escola foi permitido'
    assert move(101,2,2)[1]==400 and count(2)==1,'Movimento para mesma posição foi permitido'
    assert move(103,2,3)[1]==404 and count(2)==1,'Turma histórica afetou grade'
    # Professor em conflito na turma 102 no período 3: não permite mover aula da turma 101 para lá.
    c=connect();c.execute('INSERT INTO horario_grade VALUES(1,102,3,301,10)');c.commit();c.close()
    assert move(101,2,3)[1]==409 and count(2)==1,'Conflito de professor não preservou origem'
    # Destino ocupado na mesma turma: não sobrescreve nada.
    c=connect();c.execute('INSERT INTO horario_grade VALUES(1,101,4,301,0)');c.commit();c.close()
    assert move(101,2,4)[1]==409 and count(2)==1,'Destino ocupado deveria bloquear'
    h.session['usuario_cargo']='Professor'
    try:move(101,2,1);raise AssertionError('Professor sem perfil de edição conseguiu mover')
    except Exception as exc:assert '403' in str(exc)
    h.session['usuario_cargo']='Administrador Geral'
    h.request.form=Multi(escola_id='1',turma_id='101',origem_periodo_id='2',destino_periodo_id='1',csrf_token='invalido')
    try:h.mover_aula();raise AssertionError('CSRF incorreto não bloqueado')
    except Exception as exc:assert '403' in str(exc)
    assert count(2)==1
    # Entrada por Horários abre a grade, mas configuração continua acessível.
    h.request.method='GET';h.request.values=Multi(escola_id='1');h.request.args=Multi()
    h.url_for=lambda endpoint,**kwargs:(endpoint,kwargs)
    h.redirect=lambda value:('redirect',value)
    entrada=h.index()
    assert entrada[0]=='redirect' and entrada[1][0]=='.editor',entrada
    h.request.args=Multi(configurar='1')
    configuracao=h.index()
    assert 'turnos_configurados' in configuracao and 'Matutino' in configuracao['turnos_configurados'],configuracao
    print('OK: movimento seguro, conflitos, escola, turno, intervalos, histórico, perfil e CSRF; entrada direta na grade e acesso às configurações')
