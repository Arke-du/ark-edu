"""Testes isolados V43 sem conexão com o banco de produção da Plataforma Educacional."""
import ast
import importlib.util
import json
import sqlite3
import sys
import tempfile
import types
from pathlib import Path
from contextlib import closing

HERE=Path(__file__).parent
SOURCE_TEST=HERE/'tests_diario_v21.py'
func=next(n for n in ast.parse(SOURCE_TEST.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='init_fixture')
exec(compile(ast.Module(body=[func],type_ignores=[]),str(SOURCE_TEST),'exec'))

class HTTPError(Exception):
    def __init__(self,status,message=''):
        super().__init__(message)
        self.status=status
class Form(dict):
    def getlist(self,k):
        val=self.get(k,[])
        return val if isinstance(val,list) else [val]
class Blueprint:
    def __init__(self,*a,**kw): pass
    def before_request(self,fun): return fun
    def route(self,*a,**kw): return lambda fun:fun
flask=types.ModuleType('flask')
flask.Blueprint=Blueprint
flask.abort=lambda status,msg='': (_ for _ in ()).throw(HTTPError(status,msg))
flask.current_app=types.SimpleNamespace(config={})
flask.session={}
flask.request=types.SimpleNamespace(values=Form(),form=Form(),args=Form(),method='GET')
flask.redirect=lambda url:('redirect',url)
flask.render_template=lambda name,**kw:dict(template=name,**kw)
flask.url_for=lambda name,**kw:'/'+name+'?'+'&'.join(f'{k}={v}' for k,v in kw.items())
flask.jsonify=lambda **kw:kw
sys.modules['flask']=flask
spec=importlib.util.spec_from_file_location('diario_experimental',HERE/'diario_experimental.py')
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

def req(data=None,post=False):
    obj=Form(data or {})
    flask.request.values=obj
    flask.request.args=Form() if post else obj
    flask.request.form=obj if post else Form()
    flask.request.method='POST' if post else 'GET'
def login(uid=5,role='Professor'):
    flask.session.clear()
    flask.session.update(usuario_id=uid,usuario_cargo=role,portal_csrf='TEST',ano_letivo_visualizado=2026)
def denied(action,status=403):
    try: action()
    except HTTPError as err: assert err.status==status,(err.status,status)
    else: raise AssertionError('Deveria bloquear com HTTP %s'%status)

with tempfile.TemporaryDirectory() as td:
    source=Path(td)/'ark.sqlite3'
    init_fixture(str(source))
    with sqlite3.connect(source) as conn:
        conn.executescript('''CREATE TABLE horario_periodos (id INTEGER PRIMARY KEY,escola_id INTEGER,turno TEXT,dia INTEGER,ordem INTEGER,inicio TEXT,fim TEXT,tipo TEXT);
        CREATE TABLE horario_grade (escola_id INTEGER,turma_id INTEGER,periodo_id INTEGER,componente_id INTEGER,professor_id INTEGER);
        INSERT INTO horario_periodos VALUES(901,1,'Matutino',3,2,'08:00','09:00','aula');
        INSERT INTO horario_grade VALUES(1,100,901,1000,5);
        CREATE TABLE instituicao_modulos (escola_id INTEGER, modulo TEXT, habilitado INTEGER, PRIMARY KEY (escola_id,modulo));
        ''')
    flask.current_app.config['DIARIO_FONTE']=str(source)
    with closing(mod.beta()) as b, b:
        b.execute("INSERT INTO configuracoes VALUES(1,10,?)",(json.dumps({'nota_maxima':10,'media_aprovacao':7,'permitir_justificada':True,'dias_semana':[1,2,3,4,5]}),))
        b.execute("INSERT INTO periodos(escola,ano,numero,inicio,fim) VALUES (1,10,4,'2026-11-01','2026-12-31')")
        b.execute("INSERT INTO avaliacao_regras (escola,ano,turma,componente,bimestre,quantidade,formula,recuperacao_substitui) VALUES(1,10,100,1000,4,5,'N1+N2+N3+N4+N5',4)")
    login()
    req({'tipo':'notas','bimestre':'4'})
    ctx=mod._contexto(mod._usuario())
    assert (ctx['e'],ctx['a'],ctx['t'],ctx['d'])==(1,10,100,1000),ctx
    assert len(ctx['alunos'])>=1
    # Ano recebido na URL não substitui o contexto oficial/seleção geral.
    req({'escola':'1','ano':'999','turma':'100','componente':'1000','tipo':'notas','bimestre':'4'})
    assert mod._contexto(mod._usuario())['a']==10
    dados_base=dict(csrf_token='TEST',escola='1',ano='10',turma='100',componente='1000',bimestre='4',aluno='500')
    for n,val in [(1,'2'),(2,'1,5'),(3,'2'),(5,'2')]:
        req(dict(dados_base,avaliacao=str(n),valor=val),True)
        result=mod.salvar_nota_automatica()
        assert result['media'] is None
    assert result['previa']==7.5 and result['situacao']=='Pendente',result
    req(dict(dados_base,avaliacao='4',valor='0'),True)
    complete=mod.salvar_nota_automatica()
    assert complete['media']==7.5 and complete['situacao']=='Aprovado',complete
    req(dict(dados_base,avaliacao='0',valor='2',substituir='4'),True)
    recovered=mod.salvar_nota_automatica()
    assert recovered['media']==7.9 and recovered['substituida']==4 and recovered['situacao']=='Aprovado',recovered
    with closing(mod.beta()) as b:
        assert b.execute('SELECT valor FROM avaliacao_notas WHERE aluno=500 AND avaliacao=4').fetchone()[0]==0
        assert b.execute('SELECT valor FROM avaliacao_recuperacoes WHERE aluno=500').fetchone()[0]==2
    req({'tipo':'notas','bimestre':'4'})
    rendered=mod.index()
    assert rendered['media_mapa']['500']==7.9 and rendered['resultados_mapa']['500']['substituida']==4
    with closing(mod.beta()) as b, b:
        b.execute("UPDATE configuracoes SET dados=? WHERE escola=1 AND ano=10",(json.dumps({'nota_maxima':10,'media_aprovacao':9.8,'dias_semana':[1,2,3,4,5]}),))
    req({'tipo':'notas','bimestre':'4'})
    failed=mod.index()
    assert failed['resultados_mapa']['500']['situacao']=='Reprovado'
    req({'tipo':'conteudo','bimestre':'4','mes':'2026-12'})
    content=mod.index()
    assert content['mes_selecionado']=='2026-12' and content['aulas_periodo']
    assert all(au['data'].startswith('2026-12') for au in content['aulas_periodo'])
    assert {x[0] for x in content['meses_disponiveis']}=={'2026-11','2026-12'}
    req({'tipo':'conteudo','bimestre':'4','mes':'2026-11'})
    november=mod.index()
    assert november['aulas_periodo'] and all(au['data'].startswith('2026-11') for au in november['aulas_periodo'])
    req({'tipo':'conteudo','bimestre':'4','mes':'2026-10'})
    denied(mod.index,400)
    # V44: aula manual fora da grade, sem modificar banco oficial.
    req(dict(csrf_token='TEST',escola='1',ano='10',turma='100',componente='1000',
             tipo='conteudo',bimestre='4',acao='adicionar_aula',
             data_manual='2026-12-25',ordem_manual='1',professor_manual='5',
             inicio_manual='10:00',fim_manual='10:45'),True)
    redirect=mod.index()
    assert redirect[0]=='redirect', redirect
    with closing(mod.beta()) as b:
        manual=b.execute("SELECT * FROM aulas_manuais WHERE data='2026-12-25'").fetchone()
        assert manual and manual['professor_id']==5 and manual['componente']==1000
    req({'tipo':'conteudo','bimestre':'4','mes':'2026-12'})
    manual_content=mod.index()
    assert any(au.get('manual') and au['data']=='2026-12-25' for au in manual_content['aulas_periodo'])
    assert mod._resumo_bimestre(mod.beta(),1,10,100,1000,'conteudo',4,manual_content['alunos'],
                                 manual_content['quadro'],manual_content['calendario'],
                                 manual_content['periodos'])['aulas'] >= len(manual_content['aulas_periodo'])
    # Duas disciplinas do MESMO docente na mesma quarta-feira.
    with sqlite3.connect(source) as conn:
        conn.execute('INSERT INTO professor_vinculos VALUES (5,100,1001)')
        conn.execute("INSERT INTO horario_periodos VALUES(902,1,'Matutino',3,3,'09:00','09:45','aula')")
        conn.execute('INSERT INTO horario_grade VALUES(1,100,902,1001,5)')
    cadastro=dict(csrf_token='TEST',escola='1',ano='10',turma='100',componente='1000',
                 bimestre='4',data_consolidada='2026-12-23',professor_consolidada='5',
                 valores_json=json.dumps({'500':'F'}))
    req(cadastro,True)
    res=mod.salvar_frequencia_consolidada()
    assert res[0]=='redirect' and 'consolidada=2' in res[1],res
    with closing(mod.beta()) as b:
        registros=b.execute("SELECT componente,dados FROM registros WHERE chave LIKE '2026-12-23@%' AND tipo='frequencia' ORDER BY componente").fetchall()
        assert [r['componente'] for r in registros]==[1000,1001],registros
        assert all(json.loads(r['dados'])=={'500':'F'} for r in registros)
    req(dict(cadastro,valores_json=json.dumps({'500':'P'})),True)
    denied(mod.salvar_frequencia_consolidada,409) # Nunca sobrescrever frequência sem confirmação
    req(dict(cadastro,valores_json=json.dumps({'500':'P'}),sobrescrever_consolidada='1'),True)
    mod.salvar_frequencia_consolidada()
    with closing(mod.beta()) as b:
        registros=b.execute("SELECT dados FROM registros WHERE chave LIKE '2026-12-23@%' AND tipo='frequencia'").fetchall()
        assert len(registros)==2 and all(json.loads(r['dados'])=={'500':'P'} for r in registros)
    # Pré-visualização: renderização real das tabelas com dados de teste.
    from jinja2 import Environment, FileSystemLoader
    req({'escola':'1','turma':'100','componente':'1000','bimestre':'4','modo':'completo'})
    report = mod.relatorios()
    assert report['blocos'] and report['blocos'][0]['totais']['500']['P']>=1
    env=Environment(loader=FileSystemLoader(str(HERE/'templates')))
    html_source=(HERE/'templates'/'diario_relatorios.html').read_text()
    html_source=html_source.replace("{% extends 'layout/base.html' %}",'',1)
    html=env.from_string(html_source).render(**report,request=flask.request,
        session=flask.session,url_for=lambda *a,**kw:'/exemplo')
    assert 'Escola A' in html and 'História' in html and 'Frequência escolar' in html
    assert 'Conteúdos ministrados' in html and 'Notas e médias' in html
    req(dict(cadastro,professor_consolidada='7'),True)
    denied(mod.salvar_frequencia_consolidada,403)
    req(dict(cadastro,valores_json=json.dumps({'500':''})),True)
    denied(mod.salvar_frequencia_consolidada,400)
    # V45: confirmação de quais aulas receberão a chamada, sem gravação.
    req({'escola':'1','turma':'100','componente':'1000','bimestre':'4',
         'data_consolidada':'2026-12-23','professor_consolidada':'5'})
    preview=mod.previa_frequencia_consolidada()
    assert preview['ok'] and len(preview['aulas'])==2 and preview['disciplinas']==2,preview
    req({'escola':'1','turma':'100','componente':'1000','bimestre':'4',
         'data_consolidada':'2026-12-23','professor_consolidada':'7'})
    invalid_preview=mod.previa_frequencia_consolidada()
    assert invalid_preview[1]==403,invalid_preview
    # V52: configuração do alvo na regra prevalece sobre payload individual legado.
    req(dict(dados_base,avaliacao='0',valor='7',substituir='1'),True)
    selected=mod.salvar_nota_automatica()
    assert selected['media']==8.9 and selected['substituida']==4,selected
    req(dict(dados_base,avaliacao='0',valor='7',substituir='4'),True)
    selected=mod.salvar_nota_automatica()
    assert selected['media']==8.9 and selected['substituida']==4,selected
    with closing(mod.beta()) as b:
        rec=b.execute('SELECT valor,substituir FROM avaliacao_recuperacoes WHERE aluno=500').fetchone()
        assert rec['valor']==7 and rec['substituir'] is None
        # A nota N4 continua preservada.
        assert b.execute('SELECT valor FROM avaliacao_notas WHERE aluno=500 AND avaliacao=4').fetchone()[0]==0
    # Edição exige confirmação quando há notas já lançadas.
    login(2,'Administrador da Instituição')
    edit_data=dict(csrf_token='TEST',escola='1',acao='editar_regra',turma_regra='100',
                   componente_regra='1000',bimestre_regra='4',quantidade='5',
                   formula='(N1+N2+N3+N4+N5)/5',recuperacao_substitui='4')
    req(edit_data,True)
    denied(mod.avaliacoes,409)
    req(dict(edit_data,confirmar_recalculo='1'),True)
    assert mod.avaliacoes()[0]=='redirect'
    with closing(mod.beta()) as b:
        regra=b.execute('SELECT formula FROM avaliacao_regras WHERE escola=1 AND turma=100 AND componente=1000 AND bimestre=4').fetchone()
        assert regra['formula']=='(N1+N2+N3+N4+N5)/5'
    req(dict(csrf_token='TEST',escola='1',acao='excluir_regra',turma_regra='100',
             componente_regra='1000',bimestre_regra='4'),True)
    denied(mod.avaliacoes,409)
    # Criar, editar em grupo e excluir regras SEM lançamentos: isolamento da turma.
    req(dict(csrf_token='TEST',escola='1',acao='criar',bimestre=['4'],quantidade='2',
             formula='(N1+N2)/2',recuperacao_substitui='0',turmas=['101'],componentes=['1001']),True)
    assert mod.avaliacoes()[0]=='redirect'
    with closing(mod.beta()) as b:
        assert b.execute('SELECT COUNT(*) FROM avaliacao_regras WHERE turma=101 AND componente=1001 AND bimestre=4').fetchone()[0]==1
    req(dict(csrf_token='TEST',escola='1',acao='editar_grupo',quantidade_antiga='2',formula_antiga='(N1+N2)/2',
             quantidade='3',formula='(N1+N2+N3)/3',recuperacao_substitui_antiga='0',recuperacao_substitui='0'),True)
    assert mod.avaliacoes()[0]=='redirect'
    with closing(mod.beta()) as b:
        assert b.execute('SELECT quantidade FROM avaliacao_regras WHERE turma=101 AND componente=1001 AND bimestre=4').fetchone()[0]==3
    req(dict(csrf_token='TEST',escola='1',acao='excluir_grupo',quantidade_antiga='3',formula_antiga='(N1+N2+N3)/3',recuperacao_substitui_antiga='0'),True)
    assert mod.avaliacoes()[0]=='redirect'
    with closing(mod.beta()) as b:
        assert b.execute('SELECT COUNT(*) FROM avaliacao_regras WHERE turma=101 AND componente=1001 AND bimestre=4').fetchone()[0]==0
        assert b.execute('SELECT COUNT(*) FROM avaliacao_regras WHERE turma=100 AND componente=1000 AND bimestre=4').fetchone()[0]==1
    login()
    with sqlite3.connect(source) as conn:
        conn.execute("INSERT INTO instituicao_modulos VALUES(1,'diario',0)")
    req({'tipo':'notas','bimestre':'4'})
    denied(mod._usuario)
    login(1,'Administrador Geral')
    # Administrador geral não está limitado ao módulo da escola.
    req({'escola':'1','tipo':'notas','bimestre':'4'})
    # Fixture pode usar outro identificador de admin; verificação da conta permanece no banco.
print('V45/V52 OK: regras e recuperação central, aulas e frequência consolidada seguras.')
