"""V53: a recuperação compara valores diretamente, sem conversão da nota."""
from pathlib import Path
import ast
import sqlite3
import json
import tempfile
from contextlib import closing
# Reutiliza apenas infraestrutura isolada de testes, não executa outros casos.
old=Path(__file__).with_name('tests_diario_v45_standalone.py')
text=old.read_text()
prefix=text[:text.index('with tempfile.TemporaryDirectory() as td:')]
exec(compile(prefix, str(old), 'exec'))
with tempfile.TemporaryDirectory() as td:
    source=Path(td)/'ark.sqlite3'
    init_fixture(str(source))
    with sqlite3.connect(source) as c:
        c.executescript('''CREATE TABLE horario_periodos (id INTEGER PRIMARY KEY,escola_id INTEGER,turno TEXT,dia INTEGER,ordem INTEGER,inicio TEXT,fim TEXT,tipo TEXT);
            CREATE TABLE horario_grade (escola_id INTEGER,turma_id INTEGER,periodo_id INTEGER,componente_id INTEGER,professor_id INTEGER);
            INSERT INTO horario_periodos VALUES (901,1,'Matutino',3,2,'08:00','09:00','aula');
            INSERT INTO horario_grade VALUES (1,100,901,1000,5);
            CREATE TABLE instituicao_modulos (escola_id INTEGER, modulo TEXT, habilitado INTEGER, PRIMARY KEY (escola_id, modulo));''')
    flask.current_app.config['DIARIO_FONTE']=str(source)
    with closing(mod.beta()) as b,b:
        b.execute("INSERT INTO configuracoes VALUES(1,10,?)", (json.dumps({'nota_maxima':10,'media_aprovacao':7,'dias_semana':[1,2,3,4,5]}),))
        b.execute("INSERT INTO periodos(escola,ano,numero,inicio,fim) VALUES(1,10,4,'2026-11-01','2026-12-31')")
        # Simula V51 antes da migração: coluna alvo individual e regra sem o alvo.
        b.execute("INSERT INTO avaliacao_regras (escola,ano,turma,componente,bimestre,quantidade,formula) VALUES(1,10,100,1000,4,5,'N1+N2+N3+N4+N5')")
    with closing(mod.beta()) as b:
        row=b.execute('SELECT recuperacao_substitui FROM avaliacao_regras WHERE escola=1').fetchone()
        assert row['recuperacao_substitui'] is None
    login()
    dados_base=dict(csrf_token='TEST',escola='1',ano='10',turma='100',componente='1000',bimestre='4',aluno='500')
    for n,val in [(1,'2'),(2,'2'),(3,'0'),(4,'0'),(5,'2')]:
        req(dict(dados_base,avaliacao=str(n),valor=val),True)
        result=mod.salvar_nota_automatica()
    assert result['media']==6.0
    # Sem configuração da avaliação, recuperação nova é bloqueada.
    req(dict(dados_base,avaliacao='0',valor='5'),True)
    denied(mod.salvar_nota_automatica,400)
    login(2,'Administrador da Instituição')
    rule=dict(csrf_token='TEST',escola='1',acao='editar_regra',turma_regra='100',componente_regra='1000',bimestre_regra='4',quantidade='5',formula='N1+N2+N3+N4+N5',recuperacao_substitui='3')
    req(rule,True)
    denied(mod.avaliacoes,409)
    req(dict(rule,confirmar_recalculo='1'),True)
    assert mod.avaliacoes()[0]=='redirect'
    with closing(mod.beta()) as b:
        assert mod._avaliacao_regra(b,1,10,100,1000,4)['recuperacao_substitui']==3
    login()
    req(dict(dados_base,avaliacao='0',valor='5',substituir='1'),True)
    recovered=mod.salvar_nota_automatica()
    assert recovered['media']==10.0 and recovered['substituida']==3 and recovered['situacao']=='Aprovado',recovered
    with closing(mod.beta()) as b:
        rec=b.execute('SELECT valor,substituir FROM avaliacao_recuperacoes WHERE aluno=500').fetchone()
        assert rec['valor']==5 and rec['substituir'] is None,rec
        assert b.execute('SELECT valor FROM avaliacao_notas WHERE aluno=500 AND avaliacao=3').fetchone()['valor']==0
    # Lote: recuperação sem escolha individual, usando a regra.
    req(dict(dados_base,alteracoes_json=json.dumps([{'aluno':500,'avaliacao':0,'valor':'10'}])),True)
    batch=mod.salvar_notas_lote()
    assert batch['medias']['500']==10.0 and batch['substituidas']['500']==3,batch
    req({'tipo':'notas','bimestre':'4'})
    report=mod.index()
    assert report['regra']['recuperacao_substitui']==3
    assert report['media_mapa']['500']==10.0
    # Alterar alvo central recalcula, sem modificar as notas originais nem R.
    login(2,'Administrador da Instituição')
    req(dict(rule,recuperacao_substitui='1'),True)
    denied(mod.avaliacoes,409)
    req(dict(rule,recuperacao_substitui='1',confirmar_recalculo='1'),True)
    assert mod.avaliacoes()[0]=='redirect'
    login()
    req({'tipo':'notas','bimestre':'4'})
    report=mod.index()
    assert report['regra']['recuperacao_substitui']==1
    assert report['media_mapa']['500']==10.0 and report['resultados_mapa']['500']['substituida']==1, report['resultados_mapa']['500']
    # Caso do print: N1=2 e recuperação 5 substitui diretamente, resultando 9.
    req(dict(dados_base,avaliacao='0',valor='5'),True)
    exemplo=mod.salvar_nota_automatica()
    assert exemplo['media']==9.0 and exemplo['substituida']==1 and exemplo['situacao']=='Aprovado',exemplo
    assert '5.00 substituiu N1 (2.00)' in exemplo['recuperacao_observacao'],exemplo
    # Uma recuperação menor ou igual que N1 conserva a avaliação original.
    req(dict(dados_base,avaliacao='0',valor='2'),True)
    menor=mod.salvar_nota_automatica()
    assert menor['media']==6.0 and menor['substituida'] is None,menor
    req(dict(dados_base,avaliacao='0',valor='1'),True)
    inferior=mod.salvar_nota_automatica()
    assert inferior['media']==6.0 and inferior['substituida'] is None,inferior
    # Reposição dos dados usados pelas asserções de preservação abaixo.
    req(dict(dados_base,avaliacao='0',valor='10'),True)
    mod.salvar_nota_automatica()
    with closing(mod.beta()) as b:
        assert b.execute('SELECT valor FROM avaliacao_notas WHERE aluno=500 AND avaliacao=1').fetchone()['valor']==2
        assert b.execute('SELECT valor FROM avaliacao_recuperacoes WHERE aluno=500').fetchone()['valor']==10
    # Grupos devem separar regras com diferentes alvos.
    login(2,'Administrador da Instituição')
    req({'escola':'1'})
    config=mod.avaliacoes()
    assert any(k[2]==1 for k in config['grupos'])
    # Templates reais compilados: configuração e grade sem a coluna individual.
    from jinja2 import Environment,FileSystemLoader
    env=Environment(loader=FileSystemLoader(str(Path(__file__).parent/'templates')))
    for name in ('diario_avaliacoes.html','diario_beta.html','diario_relatorios.html'):
        env.get_template(name)
    grade_html=(Path(__file__).parent/'templates/diario_beta.html').read_text()
    assert '<th>Substitui</th>' not in grade_html
    assert 'class="dc-recovery-target"' not in grade_html
print('V53 OK: substituição direta, recuperação inferior, teto da nota, lote, preservação e templates.')
