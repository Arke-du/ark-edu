"""Diário de classe em implantação: consultas à escola em modo leitura e registros isolados.

Visibilidade baseada no cargo real e no vínculo de escola/turma/componente do usuário.
Nenhum caminho deste módulo grava no banco escolar principal.
"""
import ast
import calendar
import json
import re
import os
import secrets
import sqlite3
from contextlib import closing
from datetime import date, timedelta, datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from flask import Blueprint, abort, current_app, redirect, render_template, request, session, url_for, jsonify

bp = Blueprint('diario_beta', __name__, url_prefix='/diario-experimental')
CARGOS = {'Administrador Geral', 'Administrador da Instituição', 'Secretaria',
          'Coordenador', 'Professor', 'Professor Autônomo'}
GESTORES = {'Administrador Geral', 'Administrador da Instituição', 'Secretaria'}
PROFESSORES = {'Professor', 'Professor Autônomo'}
TIPOS = {'frequencia', 'conteudo', 'notas', 'situacao'}


def _hoje_escolar():
    """Data vigente no fuso horário usado pelas escolas brasileiras."""
    return datetime.now(ZoneInfo('America/Sao_Paulo')).date()


def init_diario(app, caminho):
    app.config['DIARIO_FONTE'] = os.path.abspath(caminho)
    app.register_blueprint(bp)


def fonte():
    c = sqlite3.connect(Path(current_app.config['DIARIO_FONTE']).as_uri() + '?mode=ro', uri=True)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA query_only=ON')
    return c


def beta():
    # Arquivo independente no mesmo volume persistente do banco principal.
    c = sqlite3.connect(current_app.config['DIARIO_FONTE'] + '.diario-beta.sqlite3', timeout=20)
    c.row_factory = sqlite3.Row
    c.execute('''CREATE TABLE IF NOT EXISTS registros (
        escola INTEGER, ano INTEGER, turma INTEGER, componente INTEGER,
        tipo TEXT, chave TEXT, dados TEXT NOT NULL,
        PRIMARY KEY(escola,ano,turma,componente,tipo,chave))''')
    c.execute('''CREATE TABLE IF NOT EXISTS configuracoes (
        escola INTEGER NOT NULL, ano INTEGER NOT NULL, dados TEXT NOT NULL,
        PRIMARY KEY(escola,ano))''')
    c.execute('''CREATE TABLE IF NOT EXISTS periodos (
        escola INTEGER NOT NULL, ano INTEGER NOT NULL, numero INTEGER NOT NULL,
        inicio TEXT, fim TEXT, PRIMARY KEY(escola,ano,numero))''')
    c.execute('''CREATE TABLE IF NOT EXISTS avaliacao_regras (
        escola INTEGER NOT NULL, ano INTEGER NOT NULL, turma INTEGER NOT NULL,
        componente INTEGER NOT NULL, bimestre INTEGER NOT NULL,
        quantidade INTEGER NOT NULL, formula TEXT NOT NULL,
        PRIMARY KEY(escola,ano,turma,componente,bimestre))''')
    c.execute('''CREATE TABLE IF NOT EXISTS avaliacao_notas (
        escola INTEGER NOT NULL, ano INTEGER NOT NULL, turma INTEGER NOT NULL,
        componente INTEGER NOT NULL, bimestre INTEGER NOT NULL,
        aluno INTEGER NOT NULL, avaliacao INTEGER NOT NULL, valor REAL NOT NULL,
        PRIMARY KEY(escola,ano,turma,componente,bimestre,aluno,avaliacao))''')
    c.execute('''CREATE TABLE IF NOT EXISTS avaliacao_recuperacoes (
        escola INTEGER NOT NULL, ano INTEGER NOT NULL, turma INTEGER NOT NULL,
        componente INTEGER NOT NULL, bimestre INTEGER NOT NULL,
        aluno INTEGER NOT NULL, valor REAL NOT NULL,
        PRIMARY KEY(escola,ano,turma,componente,bimestre,aluno))''')
    # V52: alvo de recuperação definido pela regra (NULL=legado, 0=desativada, N=alvo).
    cols_regra = {r['name'] for r in c.execute('PRAGMA table_info(avaliacao_regras)')}
    if 'recuperacao_substitui' not in cols_regra:
        c.execute('ALTER TABLE avaliacao_regras ADD COLUMN recuperacao_substitui INTEGER')
    # Legado V45: manter a coluna individual apenas para leitura de históricos.
    cols_rec = {r['name'] for r in c.execute('PRAGMA table_info(avaliacao_recuperacoes)')}
    if 'substituir' not in cols_rec:
        c.execute('ALTER TABLE avaliacao_recuperacoes ADD COLUMN substituir INTEGER')
    # Aulas inseridas manualmente ficam somente no banco experimental.
    # O id negativo é utilizado como período virtual, sem colisões com a grade oficial.
    c.execute('''CREATE TABLE IF NOT EXISTS aulas_manuais (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        escola INTEGER NOT NULL, ano INTEGER NOT NULL, turma INTEGER NOT NULL,
        componente INTEGER NOT NULL, data TEXT NOT NULL, ordem INTEGER NOT NULL,
        inicio TEXT NOT NULL DEFAULT '', fim TEXT NOT NULL DEFAULT '',
        professor_id INTEGER NOT NULL,
        UNIQUE(escola,ano,turma,componente,data,ordem,professor_id))''')
    c.execute('''CREATE TABLE IF NOT EXISTS dias_letivos_excecoes (
        escola INTEGER NOT NULL, ano INTEGER NOT NULL, data TEXT NOT NULL,
        tipo TEXT NOT NULL CHECK(tipo IN ('sem_aula','reposicao')),
        dia_referencia INTEGER,
        PRIMARY KEY(escola, ano, data))''')
    cols = {r['name'] for r in c.execute('PRAGMA table_info(periodos)')}
    for col in ('prazo_notas', 'prazo_conteudo', 'prazo_frequencia'):
        if col not in cols:
            c.execute(f'ALTER TABLE periodos ADD COLUMN {col} TEXT')
    return c


def _tabela(c, nome):
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nome,)).fetchone() is not None


def _usuario():
    uid = session.get('usuario_id')
    if not uid:
        abort(401)
    with closing(fonte()) as c:
        usuario = c.execute('''SELECT u.id, u.escola_id, u.tipo_conta, g.nome AS cargo
            FROM usuarios u JOIN cargos g ON g.id=u.cargo_id
            WHERE u.id=? AND u.ativo=1''', (uid,)).fetchone()
        if not usuario:
            abort(403)
        cargo = 'Professor Autônomo' if (usuario['tipo_conta'] or '').lower() == 'autonomo' else usuario['cargo']
        if cargo not in CARGOS or session.get('usuario_cargo') != cargo:
            abort(403)
        # Uma negativa explícita cadastrada no gerenciamento de permissões prevalece.
        if _tabela(c, 'usuario_permissoes'):
            negacao = c.execute('''SELECT pode_acessar FROM usuario_permissoes
                WHERE usuario_id=? AND modulo=?''', (uid, 'Diário de Classe')).fetchone()
            if negacao and not negacao['pode_acessar']:
                abort(403)
        if cargo != 'Administrador Geral' and _tabela(c, 'instituicao_modulos'):
            permitido = c.execute('''SELECT habilitado FROM instituicao_modulos
                WHERE escola_id=? AND modulo='diario' ''', (usuario['escola_id'],)).fetchone()
            if permitido and not permitido['habilitado']:
                abort(403, 'O Diário de Classe não está habilitado nesta instituição.')
        return {'id': int(usuario['id']), 'escola_id': usuario['escola_id'], 'cargo': cargo}


@bp.before_request
def proteger():
    _usuario()
    session.setdefault('portal_csrf', secrets.token_hex(32))
    if request.method == 'POST':
        token = str(request.form.get('csrf_token', ''))
        if not secrets.compare_digest(str(session['portal_csrf']), token):
            abort(403)


def _selecionar(rows, parametro, selecionar_primeiro=True):
    ids = [int(r['id']) for r in rows]
    enviado = request.values.get(parametro)
    if enviado not in (None, ''):
        try:
            v = int(enviado)
        except (ValueError, TypeError):
            abort(400)
        if v not in ids:
            abort(403)  # Nunca permitir escopo fora dos vínculos.
        return v
    return ids[0] if ids and (selecionar_primeiro or (len(ids)==1 and session.get("usuario_cargo") != "Administrador Geral")) else None


def _turmas_autorizadas(c, e, a, pessoa):
    base = '''SELECT t.id,t.nome FROM turmas t WHERE t.escola_id=? AND t.ano_letivo_id=?'''
    args = [e, a]
    if pessoa['cargo'] in PROFESSORES:
        base += ''' AND (EXISTS (SELECT 1 FROM professor_vinculos pv WHERE pv.turma_id=t.id AND pv.professor_id=?)
                   OR EXISTS (SELECT 1 FROM professor_componentes pc WHERE pc.turma_id=t.id AND pc.professor_id=? AND pc.escola_id=t.escola_id))'''
        args += [pessoa['id'], pessoa['id']]
    elif pessoa['cargo'] == 'Coordenador':
        base += ''' AND EXISTS (SELECT 1 FROM coordenador_turmas ct WHERE ct.turma_id=t.id AND ct.usuario_id=?)'''
        args.append(pessoa['id'])
    return c.execute(base + ' ORDER BY t.nome', args).fetchall()


def _componentes_autorizados(c, e, t, pessoa):
    if not t:
        return []
    sql = "SELECT DISTINCT cc.id,cc.nome FROM componentes_curriculares cc WHERE cc.escola_id=? AND cc.ativo=1"
    args = [e]
    if pessoa['cargo'] in PROFESSORES:
        sql += """ AND (EXISTS (SELECT 1 FROM professor_vinculos pv WHERE pv.componente_id=cc.id AND pv.turma_id=? AND pv.professor_id=?)
                    OR EXISTS (SELECT 1 FROM professor_componentes pc WHERE pc.componente_id=cc.id AND pc.turma_id=? AND pc.professor_id=? AND pc.escola_id=?))"""
        args += [t, pessoa['id'], t, pessoa['id'], e]
    return c.execute(sql + ' ORDER BY cc.nome', args).fetchall()


def _contexto(pessoa):
    with closing(fonte()) as c:
        if pessoa['cargo'] == 'Administrador Geral':
            escolas = c.execute('SELECT id,nome_instituicao AS nome FROM escolas WHERE COALESCE(status,1)=1 ORDER BY nome').fetchall()
        else:
            # Restrição vinda do banco, não de um parâmetro ou escola_id da sessão.
            escolas = c.execute('SELECT id,nome_instituicao AS nome FROM escolas WHERE id=? AND COALESCE(status,1)=1', (pessoa['escola_id'],)).fetchall()
        e = _selecionar(escolas, 'escola', selecionar_primeiro=False)
        anos = c.execute('''SELECT id,ano AS nome,ativo FROM anos_letivos
            WHERE escola_id=? ORDER BY ativo DESC,ano DESC''', (e,)).fetchall() if e else []
        # O ano é definido pela seleção geral da plataforma, se válida para esta escola.
        # Caso contrário, usa o ano oficialmente ativo (nunca um parâmetro arbitrário).
        ano_global = session.get('ano_letivo_visualizado') or session.get('ano_letivo')
        a = next((r['id'] for r in anos if ano_global and str(r['nome']) == str(ano_global)), None)
        if a is None:
            a = next((r['id'] for r in anos if r['ativo']), None)
        if a is None and anos:
            a = anos[0]['id']
        turmas = _turmas_autorizadas(c, e, a, pessoa) if a else []
        t = _selecionar(turmas, 'turma', selecionar_primeiro=False)
        comps = _componentes_autorizados(c, e, t, pessoa) if t else []
        # Na chamada consolidada a disciplina não é filtro. Um componente
        # autorizado pode ser usado internamente pelas rotinas legadas do Diário,
        # mas nunca limita as aulas de destino nem aparece no formulário.
        modo_consolidado = (request.values.get('tipo', 'frequencia') == 'frequencia' and
                            (request.values.get('modo_frequencia') == 'consolidada' or
                             getattr(request,'path','').startswith('/diario-experimental/api/frequencia-consolidada')))
        d = (int(comps[0]['id']) if comps else None) if modo_consolidado else _selecionar(comps, 'componente', selecionar_primeiro=False)
        alunos = c.execute('''SELECT DISTINCT al.id,al.nome FROM aluno_matriculas m
            JOIN alunos al ON al.id=m.aluno_id AND al.escola_id=m.escola_id
            WHERE m.escola_id=? AND m.ano_letivo_id=? AND m.turma_id=? ORDER BY al.nome''', (e, a, t)).fetchall() if d else []
        docentes = c.execute('''SELECT DISTINCT u.id,u.nome FROM usuarios u WHERE u.escola_id=?
            AND (EXISTS (SELECT 1 FROM professor_vinculos pv WHERE pv.professor_id=u.id AND pv.turma_id=? AND pv.componente_id=?)
              OR EXISTS (SELECT 1 FROM professor_componentes pc WHERE pc.professor_id=u.id AND pc.turma_id=? AND pc.componente_id=? AND pc.escola_id=?))
            ORDER BY u.nome''', (e, t, d, t, d, e)).fetchall() if d else []
        # Todos os docentes com vínculo à TURMA, não apenas à disciplina selecionada.
        docentes_consolidados = c.execute('''SELECT DISTINCT u.id,u.nome FROM usuarios u
            WHERE u.escola_id=? AND u.ativo=1 AND (
              EXISTS (SELECT 1 FROM professor_vinculos pv WHERE pv.professor_id=u.id AND pv.turma_id=?)
              OR EXISTS (SELECT 1 FROM professor_componentes pc
                         WHERE pc.professor_id=u.id AND pc.turma_id=? AND pc.escola_id=?))
            ORDER BY u.nome''', (e,t,t,e)).fetchall() if t else []
        if pessoa['cargo'] in PROFESSORES:
            docentes_consolidados = [doc for doc in docentes_consolidados if int(doc['id'])==pessoa['id']]
    return {'escolas': escolas, 'anos': anos, 'turmas': turmas, 'comps': comps,
            'alunos': alunos, 'docentes': docentes, 'docentes_consolidados': docentes_consolidados,
            'e': e, 'a': a, 't': t, 'd': d}


def _config(b, e, a):
    defaults = {'nota_maxima': 10, 'media_aprovacao': 7.0, 'permitir_justificada': True, 'restringir_datas': False, 'dias_semana': [1,2,3,4,5]}
    row = b.execute('SELECT dados FROM configuracoes WHERE escola=? AND ano=?', (e, a)).fetchone()
    if row:
        defaults.update(json.loads(row['dados']))
    periodos = {i: {'inicio': '', 'fim': '', 'prazo_notas': '', 'prazo_conteudo': '', 'prazo_frequencia': ''} for i in range(1, 5)}
    for r in b.execute('SELECT * FROM periodos WHERE escola=? AND ano=?', (e, a)):
        periodos[r['numero']] = {k: (r[k] or '') for k in ('inicio', 'fim', 'prazo_notas', 'prazo_conteudo', 'prazo_frequencia')}
    # Compatibilidade: quando versões anteriores possuíam prazos distintos,
    # o prazo único inicia com o maior prazo cadastrado, sem antecipar bloqueios.
    for periodo in periodos.values():
        datas = [periodo.get('prazo_' + nome, '') for nome in ('notas', 'conteudo', 'frequencia')]
        periodo['prazo_geral'] = max((valor for valor in datas if valor), default='')
    return defaults, periodos


def _calendario(b, e, a, config):
    """O calendário do Diário é isolado do calendário oficial da escola."""
    dias = {int(n) for n in config.get('dias_semana', [1,2,3,4,5]) if str(n).isdigit() and 1 <= int(n) <= 7}
    excecoes = {r['data']: {'tipo':r['tipo'], 'dia_referencia':r['dia_referencia']}
                for r in b.execute('SELECT data,tipo,dia_referencia FROM dias_letivos_excecoes WHERE escola=? AND ano=?',(e,a))} if e and a else {}
    return {'dias': dias, 'excecoes': excecoes}


def _dia_referencia(dia, calendario):
    """Retorna o dia-base da grade (1-7), ou None quando não há aula."""
    ex = calendario['excecoes'].get(dia.isoformat())
    if ex:
        if ex['tipo'] == 'sem_aula':
            return None
        if ex['tipo'] == 'reposicao':
            return ex['dia_referencia']
    return dia.isoweekday() if dia.isoweekday() in calendario['dias'] else None


def _dentro_bimestre(dia, periodos, bi):
    p = periodos.get(bi, {})
    return bool(p.get('inicio') and p.get('fim') and
                date.fromisoformat(p['inicio']) <= dia <= date.fromisoformat(p['fim']))


def _validar_data(chave):
    try:
        return date.fromisoformat(chave)
    except (ValueError, TypeError):
        abort(400, 'Data inválida.')


def _bimestre_data(periodos, data):
    for n, p in periodos.items():
        if p['inicio'] and p['fim'] and _validar_data(p['inicio']) <= data <= _validar_data(p['fim']):
            return n
    return None


def _intervalo_lancamento(b, e, a, chave, tipo, config, periodos):
    # Datas-limite só bloqueiam gravações. A consulta a registros anteriores continua.
    if tipo in ('frequencia', 'conteudo'):
        dia = _validar_data(chave.split('@', 1)[0])
        periodo = _bimestre_data(periodos, dia)
        if config['restringir_datas'] and periodo is None:
            abort(400, 'A aula está fora dos bimestres configurados.')
    else:
        periodo = int(chave)
        p = periodos[periodo]
        if config['restringir_datas'] and (not p['inicio'] or not p['fim'] or
            _hoje_escolar() < _validar_data(p['inicio'])):
            abort(400, 'Bimestre ainda não iniciado ou não configurado.')
    if periodo is not None:
        prazo = periodos[periodo].get('prazo_' + ('notas' if tipo == 'notas' else tipo))
        if prazo and _hoje_escolar() > _validar_data(prazo):
            abort(403, 'O prazo de lançamento deste bimestre foi encerrado.')


def _avaliacao_regra(b, e, a, t, d, bi):
    r = b.execute('SELECT quantidade,formula,recuperacao_substitui FROM avaliacao_regras WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=?',
                  (e, a, t, d, bi)).fetchone()
    return {'quantidade': r['quantidade'], 'formula': r['formula'], 'recuperacao_substitui': r['recuperacao_substitui'], 'personalizada': True} if r else {
        'quantidade': 1, 'formula': 'N1', 'recuperacao_substitui': None, 'personalizada': False}


_OPERACOES = {ast.Add: lambda x,y:x+y, ast.Sub: lambda x,y:x-y, ast.Mult: lambda x,y:x*y,
              ast.Div: lambda x,y:x/y}


def _formula(formula, quantidade, notas=None):
    # Calculadora restrita, sem eval, imports ou acesso a objetos.
    formula = formula.strip().upper()
    if not formula or len(formula) > 160 or not re.fullmatch(r'[0-9N,().+*/\s\-A-Z]+', formula):
        raise ValueError('Fórmula inválida. Use N1, N2, operações e MEDIA(...).')
    arvore = ast.parse(formula, mode='eval')
    def calc(nodo):
        if isinstance(nodo, ast.Expression): return calc(nodo.body)
        if isinstance(nodo, ast.Constant) and type(nodo.value) in (int, float) and abs(nodo.value) <= 100:
            return float(nodo.value)
        if isinstance(nodo, ast.Name) and re.fullmatch(r'N[1-8]', nodo.id):
            n = int(nodo.id[1:])
            if n > quantidade: raise ValueError('A fórmula utiliza uma nota fora da quantidade configurada.')
            if notas is None: return 1.0
            if n not in notas: raise LookupError('Nota pendente')
            return notas[n]
        if isinstance(nodo, ast.BinOp) and type(nodo.op) in _OPERACOES:
            a, b = calc(nodo.left), calc(nodo.right)
            if isinstance(nodo.op, ast.Div) and b == 0: raise ValueError('Divisão por zero na fórmula.')
            return _OPERACOES[type(nodo.op)](a, b)
        if isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, (ast.USub, ast.UAdd)):
            return (-1 if isinstance(nodo.op, ast.USub) else 1) * calc(nodo.operand)
        if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name) and not nodo.keywords and 1 <= len(nodo.args) <= 8:
            vals = [calc(x) for x in nodo.args]
            if nodo.func.id == 'MEDIA': return sum(vals) / len(vals)
            if nodo.func.id == 'MIN': return min(vals)
            if nodo.func.id == 'MAX': return max(vals)
        raise ValueError('Fórmula não permitida. Use somente notas, +, -, *, /, MEDIA, MIN e MAX.')
    try:
        valor = calc(arvore)
    except (SyntaxError, OverflowError, ZeroDivisionError, RecursionError) as ex:
        raise ValueError('Fórmula inválida.') from ex
    if abs(valor) > 10000:
        raise ValueError('Resultado fora do limite.')
    return round(valor + 1e-9, 2)



def _resultado_avaliacao(regra, notas, recuperacao=None, media_aprovacao=7.0, substituir=None, nota_maxima=10.0):
    '''Calcula pela fórmula configurada sem apagar avaliação original.

    A avaliação-alvo é definida no cadastro da regra, para toda a turma.
    Regras antigas ainda sem configuração usam exclusivamente o alvo histórico
    por aluno, quando já existe, sem alterar os registros gravados.
    '''
    if not regra['quantidade']:
        return {'media': None, 'previa': None, 'situacao': 'Sem nota', 'substituida': None, 'original': None}
    try:
        original = _formula(regra['formula'], regra['quantidade'], notas)
    except LookupError:
        previa = None
        if notas:
            try:
                zeros = {n: notas.get(n, 0.0) for n in range(1, regra['quantidade']+1)}
                previa = _formula(regra['formula'], regra['quantidade'], zeros)
            except (LookupError, ValueError):
                pass
        return {'media': None, 'previa': previa, 'situacao': 'Pendente',
                'substituida': None, 'original': None}
    melhor, substituida = original, None
    alvo_avaliado = (regra.get('recuperacao_substitui') if
                     regra.get('recuperacao_substitui') is not None else substituir)
    observacao = ''
    if recuperacao is not None:
        if alvo_avaliado not in range(1, regra['quantidade'] + 1):
            observacao = 'Recuperação sem avaliação-alvo configurada.'
        elif alvo_avaliado not in notas:
            observacao = f'Aguardando N{alvo_avaliado} para comparar com a recuperação.'
        else:
            nota_original = notas[alvo_avaliado]
            # V53: comparação DIRETA na mesma escala digitada. Não dividir R pelo
            # número de avaliações nem procurar uma avaliação mais vantajosa.
            if recuperacao > nota_original + 1e-9:
                trocadas = dict(notas)
                trocadas[alvo_avaliado] = recuperacao
                recalculada = _formula(regra['formula'], regra['quantidade'], trocadas)
                # O total da nota nunca pode exceder a escala geral da instituição,
                # ainda que a fórmula some parcelas que normalmente valem menos.
                limitada = recalculada > nota_maxima
                recalculada = min(recalculada, float(nota_maxima))
                if recalculada >= original - 1e-9:
                    melhor, substituida = recalculada, alvo_avaliado
                    observacao = (
                        f'Recuperação {recuperacao:.2f} substituiu N{alvo_avaliado} '
                        f'({nota_original:.2f}); resultado anterior {original:.2f}, '
                        f'novo resultado {melhor:.2f}.' +
                        (f' Aplicado teto institucional de {nota_maxima:g}.' if limitada else '')
                    )
                else:
                    observacao = 'A fórmula cadastrada reduziria o resultado; mantida a média anterior.'
            else:
                observacao = (
                    f'N{alvo_avaliado} ({nota_original:.2f}) foi mantida: '
                    f'recuperação {recuperacao:.2f} não é maior.'
                )
    return {'media': melhor, 'previa': None,
            'situacao': 'Aprovado' if melhor >= media_aprovacao else 'Reprovado',
            'substituida': substituida, 'original': original,
            'recuperacao_alvo': alvo_avaliado,
            'recuperacao_aplicada': substituida is not None,
            'recuperacao_equivalente': recuperacao,
            'recuperacao_observacao': observacao}


def _recuperacoes_dados(b, e, a, t, d, bi):
    return {str(r['aluno']): {'valor': r['valor'], 'substituir': r['substituir']}
            for r in b.execute('''SELECT aluno,valor,substituir FROM avaliacao_recuperacoes
                WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=?''',
                (e,a,t,d,bi))}


def _recuperacoes_mapa(b, e, a, t, d, bi):
    return {aid:r['valor'] for aid,r in _recuperacoes_dados(b,e,a,t,d,bi).items()}


def _medias_da_turma(regra, notas_mapa, recuperacoes, media_aprovacao, alvos=None, nota_maxima=10.0):
    alvos = alvos or {}
    resultados = {}
    for aid in set(notas_mapa) | set(recuperacoes):
        resultados[aid] = _resultado_avaliacao(regra, notas_mapa.get(aid, {}),
                                              recuperacoes.get(aid), media_aprovacao,
                                              alvos.get(aid), nota_maxima)
    return resultados


def _aulas_do_quadro(c, e, a, t, d, pessoa):
    # Combina a grade oficial com exceções manuais do Diário, sem escrever na grade.
    aulas = []
    if _tabela(c, 'horario_grade') and _tabela(c, 'horario_periodos'):
        query = '''SELECT g.periodo_id,p.dia,p.turno,p.ordem,p.inicio,p.fim,p.tipo,g.professor_id
            FROM horario_grade g JOIN horario_periodos p ON p.id=g.periodo_id AND p.escola_id=g.escola_id
            WHERE g.escola_id=? AND g.turma_id=? AND g.componente_id=? AND p.tipo='aula' AND p.dia BETWEEN 1 AND 6'''
        args = [e, t, d]
        if pessoa['cargo'] in PROFESSORES:
            query += ' AND g.professor_id=?'
            args.append(pessoa['id'])
        aulas = [dict(r) for r in c.execute(query + ' ORDER BY p.dia,p.inicio,p.ordem', args)]
    if e and a and t and d:
        with closing(beta()) as b:
            sql = '''SELECT id,data,ordem,inicio,fim,professor_id FROM aulas_manuais
                     WHERE escola=? AND ano=? AND turma=? AND componente=?'''
            args = [e, a, t, d]
            if pessoa['cargo'] in PROFESSORES:
                sql += ' AND professor_id=?'
                args.append(pessoa['id'])
            for r in b.execute(sql + ' ORDER BY data,ordem', args):
                aulas.append(dict(periodo_id=-int(r['id']), dia=date.fromisoformat(r['data']).isoweekday(),
                                  turno='Manual', ordem=r['ordem'], inicio=r['inicio'], fim=r['fim'],
                                  tipo='aula', professor_id=r['professor_id'], manual=True,
                                  data_manual=r['data']))
    return aulas


def _aula_chave(data, periodo_id):
    return f'{data.isoformat()}@{int(periodo_id)}'


def _aula_por_chave(chave, quadro, ano_numero, calendario=None, periodos=None, bimestre=None):
    try:
        dia_texto, pid_texto = chave.split('@', 1)
        dia = date.fromisoformat(dia_texto)
        pid = int(pid_texto)
    except (ValueError, TypeError):
        abort(400, 'Escolha uma aula válida do horário semanal.')
    referencia = _dia_referencia(dia, calendario) if calendario is not None else dia.isoweekday()
    manual = next((p for p in quadro if p.get('manual') and p['periodo_id']==pid
                   and p.get('data_manual')==dia.isoformat()), None)
    sem_aula = bool(calendario and calendario['excecoes'].get(dia.isoformat(),{}).get('tipo')=='sem_aula')
    valido_grade = referencia is not None and any(
        not p.get('manual') and p['periodo_id']==pid and p['dia']==referencia for p in quadro)
    if dia.year != ano_numero or (not valido_grade and (not manual or sem_aula)):
        abort(403, 'Esta aula não pertence ao horário, ao dia letivo ou ao vínculo selecionado.')
    if periodos is not None and bimestre is not None and not _dentro_bimestre(dia,periodos,bimestre):
        abort(403, 'Esta aula não pertence ao bimestre selecionado.')
    return dia, pid


def _agenda_semana(quadro, inicio, ano_numero, b, e, a, t, d, calendario=None, periodos=None, bimestre=None):
    return _agenda_janela(quadro,inicio,ano_numero,b,e,a,t,d,semanas=1,
                         calendario=calendario,periodos=periodos,bimestre=bimestre)


def _agenda_janela(quadro, inicio, ano_numero, b, e, a, t, d, semanas=3,
                    calendario=None, periodos=None, bimestre=None):
    # Cada dia é validado contra o calendário e o bimestre antes de gerar a aula.
    inicio -= timedelta(days=inicio.weekday())
    calendario = calendario or {'dias': {1,2,3,4,5}, 'excecoes': {}}
    aulas = []
    for semana in range(semanas):
        for deslocamento in range(7):
            dia = inicio + timedelta(days=semana * 7 + deslocamento)
            if dia.year != ano_numero or (periodos is not None and bimestre is not None
                                           and not _dentro_bimestre(dia,periodos,bimestre)):
                continue
            referencia = _dia_referencia(dia, calendario)
            sem_aula = calendario['excecoes'].get(dia.isoformat(),{}).get('tipo')=='sem_aula'
            for p in quadro:
                if p.get('manual'):
                    if sem_aula or p['data_manual'] != dia.isoformat(): continue
                elif referencia is None or p['dia'] != referencia:
                    continue
                aulas.append(dict(p, data=dia.isoformat(), chave=_aula_chave(dia,p['periodo_id']),
                                  dia_texto=('Segunda','Terça','Quarta','Quinta','Sexta','Sábado','Domingo')[dia.isoweekday()-1],
                                  dia_real=dia.isoweekday(), semana=semana,
                                  reposicao=not p.get('manual') and referencia!=dia.isoweekday()))
    aulas.sort(key=lambda item:(item['data'],item['inicio'] or '',item['periodo_id']))
    if not aulas: return []
    chaves = [item['chave'] for item in aulas]
    placeholders = ','.join('?' for _ in chaves)
    linhas = b.execute('''SELECT tipo,chave,dados FROM registros WHERE escola=? AND ano=? AND turma=?
        AND componente=? AND tipo IN ('frequencia','conteudo') AND chave IN (''' + placeholders + ')',
        (e,a,t,d,*chaves)).fetchall()
    existentes = {(r['tipo'],r['chave']):json.loads(r['dados']) for r in linhas}
    for aula in aulas:
        aula['frequencias'] = existentes.get(('frequencia',aula['chave']),{})
        aula['texto'] = existentes.get(('conteudo',aula['chave']),{}).get('texto','')
        aula['conteudo'] = bool(aula['texto'].strip())
        aula['frequencia'] = sum(bool(x) for x in aula['frequencias'].values())
    return aulas


def _agrupar_por_dia(aulas):
    grupos = []
    for aula in aulas:
        if not grupos or grupos[-1]['data'] != aula['data']:
            grupos.append({'data':aula['data'], 'dia_texto':aula['dia_texto'],
                           'aulas':[], 'total':0, 'completos':0})
        atual = grupos[-1]
        atual['aulas'].append(aula)
        atual['total'] += 1
        atual['completos'] += int(aula['conteudo'])
    return grupos


def _prazo_bloqueado(periodos, config, tipo, chave, hoje=None):
    # Somente para exibição: o POST valida novamente.
    hoje = hoje or _hoje_escolar()
    dia = date.fromisoformat(chave.split('@',1)[0])
    n = _bimestre_data(periodos, dia)
    if config.get('restringir_datas') and n is None:
        return True
    prazo = periodos[n].get('prazo_'+tipo,'') if n else ''
    return bool(prazo and hoje > date.fromisoformat(prazo))


def _historico(b, quadro, e, a, t, d, ano_numero, tipo, periodos=None, bimestre=None):
    if tipo not in ('frequencia', 'conteudo'): return []
    rows = b.execute('''SELECT chave,dados FROM registros WHERE escola=? AND ano=? AND turma=? AND componente=?
       AND tipo=? AND chave LIKE '____-__-__@%' ORDER BY chave DESC LIMIT 200''', (e, a, t, d, tipo)).fetchall()
    historico = []
    for r in rows:
        try:
            dia, pid = _aula_por_chave(r['chave'], quadro, ano_numero)
        except Exception:
            # Registros antigos com períodos removidos não são apresentados a outros usuários.
            continue
        if periodos is not None and bimestre is not None and not _dentro_bimestre(dia,periodos,bimestre):
            continue
        dados = json.loads(r['dados'])
        cont = len([v for v in dados.values() if v]) if tipo=='frequencia' else int(bool(dados.get('texto', '').strip()))
        historico.append({'chave':r['chave'],'data':dia.strftime('%d/%m/%Y'), 'periodo_id':pid,
                          'rotulo': next((p['inicio'] for p in quadro if p['periodo_id']==pid),''),
                          'quantidade':cont, 'resumo':(dados.get('texto', '')[:110] if tipo=='conteudo' else f'{cont} registros')})
    return historico[:80]




def _resumo_bimestre(b, e, a, t, d, tipo, bimestre, alunos, quadro, calendario, periodos,
                      notas_mapa=None, regra=None):
    '''Resumo do bimestre INTEIRO, não somente da janela visível no navegador.

    Nunca altera registros; ignora datas fora da grade/feriados e estudantes de outras turmas.
    '''
    nomes = {'frequencia': 'Frequência', 'conteudo': 'Conteúdos', 'notas': 'Notas'}
    unidades = {'frequencia': 'marcações', 'conteudo': 'aulas', 'notas': 'notas'}
    resumo = {'titulo': nomes.get(tipo, 'Diário'), 'unidade': unidades.get(tipo, 'registros'),
              'total': 0, 'preenchidos': 0, 'pendentes': 0, 'percentual': 0, 'aulas': 0,
              'aulas_completas': 0, 'configurado': True}
    if tipo == 'notas':
        quantidade = int((regra or {}).get('quantidade', 1))
        resumo['total'] = len(alunos) * quantidade
        mapa = notas_mapa or {}
        resumo['preenchidos'] = sum(1 for al in alunos for n in range(1, quantidade+1)
                                   if mapa.get(str(al['id']), {}).get(n) is not None)
    elif tipo in ('frequencia', 'conteudo'):
        periodo = periodos.get(bimestre, {})
        if not periodo.get('inicio') or not periodo.get('fim'):
            resumo['configurado'] = False
            return resumo
        primeiro = date.fromisoformat(periodo['inicio'])
        ultimo = date.fromisoformat(periodo['fim'])
        por_dia = {}
        manuais = []
        for aula in quadro:
            if aula.get('manual'):
                manuais.append(aula)
            else:
                por_dia.setdefault(int(aula['dia']), []).append(aula['periodo_id'])
        chaves = set()
        dia = primeiro
        while dia <= ultimo:
            ref = _dia_referencia(dia, calendario)
            if ref is not None:
                for periodo_id in por_dia.get(ref, []):
                    chaves.add(_aula_chave(dia, periodo_id))
            dia += timedelta(days=1)
        for aula in manuais:
            dia_manual = date.fromisoformat(aula['data_manual'])
            if primeiro <= dia_manual <= ultimo and calendario['excecoes'].get(aula['data_manual'],{}).get('tipo')!='sem_aula':
                chaves.add(_aula_chave(dia_manual,aula['periodo_id']))
        resumo['aulas'] = len(chaves)
        if not chaves:
            return resumo
        # Busca por intervalo e vínculo, sem executar SELECT para cada dia/estudante.
        linhas = b.execute('''SELECT chave,dados FROM registros WHERE escola=? AND ano=? AND turma=?
             AND componente=? AND tipo=? AND substr(chave,1,10) BETWEEN ? AND ?''',
             (e,a,t,d,tipo,primeiro.isoformat(),ultimo.isoformat())).fetchall()
        registros = {r['chave']: json.loads(r['dados']) for r in linhas if r['chave'] in chaves}
        if tipo == 'conteudo':
            resumo['total'] = len(chaves)
            resumo['preenchidos'] = sum(bool(registros.get(chave, {}).get('texto', '').strip()) for chave in chaves)
            resumo['aulas_completas'] = resumo['preenchidos']
        else:
            estudantes = {str(al['id']) for al in alunos}
            resumo['total'] = len(chaves) * len(estudantes)
            for chave in chaves:
                valores = registros.get(chave, {})
                marcados = sum(valores.get(al) in ('P','F','J') for al in estudantes)
                resumo['preenchidos'] += marcados
                resumo['aulas_completas'] += int(bool(estudantes) and marcados == len(estudantes))
    resumo['pendentes'] = max(0, resumo['total'] - resumo['preenchidos'])
    resumo['percentual'] = round(100 * resumo['preenchidos'] / resumo['total']) if resumo['total'] else 0
    return resumo

@bp.route('/', methods=['GET', 'POST'])
def index():
    pessoa = _usuario()
    ctx = _contexto(pessoa)
    e, a, t, d = (ctx[k] for k in ('e', 'a', 't', 'd'))
    tipo = request.values.get('tipo', 'frequencia')
    modo_frequencia = request.values.get('modo_frequencia','disciplina') if tipo == 'frequencia' else 'disciplina'
    if modo_frequencia not in ('disciplina','consolidada'): abort(400,'Modo de frequência inválido.')
    if tipo not in TIPOS or (tipo == 'situacao' and pessoa['cargo'] in PROFESSORES):
        abort(403)
    with closing(fonte()) as c:
        r_ano = c.execute('SELECT ano FROM anos_letivos WHERE id=? AND escola_id=?',(a,e)).fetchone() if e and a else None
        ano_numero = int(r_ano['ano']) if r_ano else _hoje_escolar().year
        quadro = _aulas_do_quadro(c,e,a,t,d,pessoa) if all((e,a,t,d)) else []
    with closing(beta()) as b:
        config, periodos = _config(b,e,a) if e and a else ({'nota_maxima':10, 'permitir_justificada':True, 'restringir_datas':False},
                     {i: {'inicio':'','fim':'','prazo_notas':'','prazo_conteudo':'','prazo_frequencia':''} for i in range(1,5)})
        calendario = _calendario(b,e,a,config)
        informado = request.values.get('bimestre')
        if informado not in (None,'','1','2','3','4'):
            abort(400,'Bimestre inválido.')
        bimestre = (int(informado) if informado else
                    (_bimestre_data(periodos,_hoje_escolar()) or
                     max((n for n,p in periodos.items() if p['inicio'] and p['inicio'] <= _hoje_escolar().isoformat()),
                         default=next((n for n,p in periodos.items() if p['inicio']),1))))
        periodo_escolhido = periodos[bimestre]
        regra, notas_mapa, media_mapa, parcial_mapa, legado = {'quantidade':1,'formula':'N1','personalizada':False}, {}, {}, {}, {}
        recuperacoes_mapa, recuperacoes_alvos, resultados_mapa = {}, {}, {}
        previa_mapa = {}
        if tipo in ('notas','situacao'):
            chave = request.values.get('chave', str(bimestre))
            if chave not in ('1','2','3','4'): abort(400)
            bimestre=int(chave)
            periodo_escolhido=periodos[bimestre]
            if tipo=='notas' and all((e,a,t,d)):
                regra = _avaliacao_regra(b,e,a,t,d,int(chave))
                rows=b.execute('''SELECT aluno,avaliacao,valor FROM avaliacao_notas WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=?''',
                               (e,a,t,d,int(chave))).fetchall()
                for r in rows: notas_mapa.setdefault(str(r['aluno']), {})[r['avaliacao']]=r['valor']
                antigo=b.execute('''SELECT dados FROM registros WHERE escola=? AND ano=? AND turma=? AND componente=? AND tipo='notas' AND chave=?''',
                                 (e,a,t,d,chave)).fetchone()
                if antigo:
                    legado=json.loads(antigo['dados'])
                    for aid, valor in legado.items():
                        if aid not in notas_mapa and valor not in ('',None):
                            try: notas_mapa[aid] = {1:float(valor)}
                            except ValueError: pass
                rec_dados = _recuperacoes_dados(b,e,a,t,d,int(chave))
                recuperacoes_mapa = {k:v['valor'] for k,v in rec_dados.items()}
                recuperacoes_alvos = {k:v['substituir'] for k,v in rec_dados.items()}
                resultados_mapa = _medias_da_turma(regra,notas_mapa,recuperacoes_mapa,
                                                   float(config.get('media_aprovacao',7)), recuperacoes_alvos,
                                                   float(config.get('nota_maxima',10)))
                media_mapa = {aid: result['media'] for aid,result in resultados_mapa.items()}
                previa_mapa = {aid: result['previa'] for aid,result in resultados_mapa.items()}
                # A prévia usa a fórmula configurada, nunca uma média aritmética aleatória.
                parcial_mapa = previa_mapa
        else:
            # Frequência e conteúdos exibem APENAS o bimestre escolhido.
            # Sem datas configuradas não inventamos períodos letivos.
            inicio_bi = date.fromisoformat(periodo_escolhido['inicio']) if periodo_escolhido['inicio'] else None
            fim_bi = date.fromisoformat(periodo_escolhido['fim']) if periodo_escolhido['fim'] else None
            base = _hoje_escolar() if _hoje_escolar().year==ano_numero else date(ano_numero,3,1)
            if inicio_bi and fim_bi:
                base = min(max(base,inicio_bi),fim_bi)
            sem = request.values.get('semana',base.isoformat())
            if request.values.get('semana'):
                base = _validar_data(sem)
            if base.year != ano_numero: abort(400,'Selecione uma data do ano letivo.')
            if inicio_bi and fim_bi:
                base = min(max(base,inicio_bi),fim_bi)
            inicio = base - timedelta(days=base.weekday())
            aulas = _agenda_semana(quadro,inicio,ano_numero,b,e,a,t,d,
                                  calendario,periodos,bimestre) if all((e,a,t,d)) else []
            chave = request.values.get('chave')
            if chave:
                _aula_por_chave(chave,quadro,ano_numero,calendario,periodos,bimestre)
                data_chave = _validar_data(chave.split('@')[0])
                if not (inicio <= data_chave < inicio+timedelta(days=7)):
                    inicio = data_chave - timedelta(days=data_chave.weekday())
                    aulas = _agenda_semana(quadro,inicio,ano_numero,b,e,a,t,d,calendario,periodos,bimestre)
            else:
                chave = (next((p['chave'] for p in aulas if p['data'] >= base.isoformat()),None)
                         or (aulas[0]['chave'] if aulas else ''))
            selecionada = next((p for p in aulas if p['chave']==chave),None)
            historico = _historico(b,quadro,e,a,t,d,ano_numero,tipo,periodos,bimestre) if all((e,a,t,d)) else []
            if tipo == 'conteudo':
                mes_param = request.values.get('mes', '')
                if mes_param:
                    if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', mes_param):
                        abort(400, 'Mês inválido.')
                    ano_mes, numero_mes = map(int, mes_param.split('-'))
                    if ano_mes != ano_numero: abort(400, 'Mês fora do ano letivo.')
                    primeiro_mes = date(ano_mes, numero_mes, 1)
                else:
                    primeiro_mes = base.replace(day=1)
                ultimo_mes = date(primeiro_mes.year,primeiro_mes.month,
                                  calendar.monthrange(primeiro_mes.year,primeiro_mes.month)[1])
                primeiro_semana = primeiro_mes - timedelta(days=primeiro_mes.weekday())
                semanas_mes = ((ultimo_mes - primeiro_semana).days // 7) + 1
                aulas_periodo = (_agenda_janela(quadro,primeiro_semana,ano_numero,b,e,a,t,d,
                                               semanas=semanas_mes,calendario=calendario,
                                               periodos=periodos,bimestre=bimestre)
                                  if all((e,a,t,d)) else [])
                aulas_periodo = [au for au in aulas_periodo if primeiro_mes.isoformat() <= au['data'] <= ultimo_mes.isoformat()]
                mes_selecionado = primeiro_mes.strftime('%Y-%m')
                # Mostra somente meses abrangidos pelo bimestre configurado.
                # Sem período cadastrado, permite navegar nos meses do ano letivo.
                primeiro_permitido = (inicio_bi.replace(day=1) if inicio_bi else date(ano_numero,1,1))
                ultimo_permitido = (fim_bi.replace(day=1) if fim_bi else date(ano_numero,12,1))
                meses_disponiveis = []
                cursor_mes = primeiro_permitido
                nomes_meses = ('Janeiro','Fevereiro','Março','Abril','Maio','Junho',
                               'Julho','Agosto','Setembro','Outubro','Novembro','Dezembro')
                while cursor_mes <= ultimo_permitido:
                    meses_disponiveis.append((cursor_mes.strftime('%Y-%m'),nomes_meses[cursor_mes.month-1]))
                    cursor_mes = (date(cursor_mes.year+1,1,1) if cursor_mes.month==12 else
                                  date(cursor_mes.year,cursor_mes.month+1,1))
                if mes_selecionado not in {valor for valor,_ in meses_disponiveis}:
                    abort(400, 'Escolha um mês pertencente ao bimestre selecionado.')
                mes_anterior = (primeiro_mes-timedelta(days=1)).replace(day=1)
                mes_proximo = (ultimo_mes+timedelta(days=1)).replace(day=1)
                if mes_anterior < primeiro_permitido: mes_anterior = None
                if mes_proximo > ultimo_permitido: mes_proximo = None
            else:
                aulas_periodo = (_agenda_janela(quadro,inicio,ano_numero,b,e,a,t,d,
                                               calendario=calendario,periodos=periodos,bimestre=bimestre)
                                  if all((e,a,t,d)) else [])
                mes_selecionado,mes_anterior,mes_proximo,meses_disponiveis = '',None,None,[]
            dias_conteudo = _agrupar_por_dia(aulas_periodo)
            dia_pedido = request.values.get('data','')
            if dia_pedido:
                _validar_data(dia_pedido)
                if not any(gr['data']==dia_pedido for gr in dias_conteudo):
                    abort(400,'A data selecionada não possui aulas neste bimestre.')
            elif chave:
                dia_pedido = chave.split('@',1)[0]
            dia_selecionado = next((gr for gr in dias_conteudo if gr['data']==dia_pedido),
                                   dias_conteudo[0] if dias_conteudo else None)
            frequencia_bloqueada = {aula['chave']:_prazo_bloqueado(periodos,config,'frequencia',aula['chave'])
                                     for aula in aulas_periodo}
            conteudo_bloqueado = {aula['chave']:_prazo_bloqueado(periodos,config,'conteudo',aula['chave'])
                                  for aula in aulas_periodo}
        dados, progresso, total = {},0,len(ctx['alunos'])
        if all((e,a,t,d)) and chave and (tipo not in ('frequencia','conteudo') or selecionada):
            r=b.execute('SELECT dados FROM registros WHERE escola=? AND ano=? AND turma=? AND componente=? AND tipo=? AND chave=?',
                        (e,a,t,d,tipo,chave)).fetchone()
            dados=json.loads(r['dados']) if r else {}
        if tipo=='notas':
            progresso=sum(media_mapa.get(str(al['id'])) is not None for al in ctx['alunos'])
        elif tipo in ('frequencia','situacao'):
            progresso=sum(bool(dados.get(str(al['id']),'')) for al in ctx['alunos'])
        else:
            progresso=int(bool(dados.get('texto','').strip()))
            total=1
    if request.method == 'POST':
        if not all((e,a,t,d)): abort(400)
        acao=request.form.get('acao','salvar')
        if acao == 'limpar':
            if pessoa['cargo'] not in GESTORES or request.form.get('confirmar') != 'LIMPAR': abort(403)
            with closing(beta()) as b, b:
                b.execute('DELETE FROM registros WHERE escola=?',(e,))
                b.execute('DELETE FROM avaliacao_notas WHERE escola=?',(e,))
        elif acao == 'excluir_aula_manual' and tipo in ('conteudo','frequencia'):
            chave_excluir = request.form.get('aula_excluir','')
            aula = next((item for item in aulas_periodo if item['chave']==chave_excluir and item.get('manual')), None)
            if not aula or modo_frequencia == 'consolidada': abort(404)
            if pessoa['cargo'] in PROFESSORES and aula['professor_id'] != pessoa['id']: abort(403)
            with closing(beta()) as b, b:
                for registro_tipo in ('frequencia','conteudo'):
                    _intervalo_lancamento(b,e,a,chave_excluir,registro_tipo,config,periodos)
                b.execute('BEGIN IMMEDIATE')
                resultado = b.execute('DELETE FROM aulas_manuais WHERE id=? AND escola=? AND ano=? AND turma=? AND componente=? AND data=?',
                    (-aula['periodo_id'],e,a,t,d,aula['data']))
                if resultado.rowcount != 1: abort(404)
                b.execute("DELETE FROM registros WHERE escola=? AND ano=? AND turma=? AND componente=? AND chave=? AND tipo IN ('frequencia','conteudo')",(e,a,t,d,chave_excluir))
            return redirect(url_for('diario_beta.index',escola=e,turma=t,componente=d,tipo=tipo,bimestre=bimestre,
                mes=aula['data'][:7] if tipo=='conteudo' else None,semana=aula['data'] if tipo=='frequencia' else None,salvo=1))
        elif acao == 'adicionar_aula' and tipo in ('conteudo','frequencia'):
            data_aula = _validar_data(request.form.get('data_manual',''))
            if data_aula.year != ano_numero or not _dentro_bimestre(data_aula, periodos, bimestre):
                abort(400, 'A aula manual deve pertencer ao ano e bimestre selecionados.')
            if calendario['excecoes'].get(data_aula.isoformat(),{}).get('tipo') == 'sem_aula':
                abort(400, 'A data está bloqueada como dia sem aula. Ajuste o calendário antes.')
            try:
                professor_id = int(request.form.get('professor_manual') or (pessoa['id'] if pessoa['cargo'] in PROFESSORES else 0))
            except (ValueError,TypeError): abort(400, 'Professor inválido.')
            docentes_ids = {int(prof['id']) for prof in ctx['docentes']}
            if pessoa['cargo'] in PROFESSORES:
                if professor_id != pessoa['id']: abort(403)
            elif professor_id not in docentes_ids and not (professor_id == 0 and not docentes_ids and pessoa['cargo'] in GESTORES):
                abort(403, 'Escolha um professor vinculado à disciplina e à turma.')
            inicio_manual = fim_manual = ''
            with closing(beta()) as b, b:
                _intervalo_lancamento(b,e,a,data_aula.isoformat()+'@0',tipo,config,periodos)
                b.execute('BEGIN IMMEDIATE')
                ordem = b.execute('SELECT COALESCE(MAX(ordem),0)+1 FROM aulas_manuais WHERE escola=? AND ano=? AND turma=? AND componente=? AND data=? AND professor_id=?', (e,a,t,d,data_aula.isoformat(),professor_id)).fetchone()[0]
                try:
                    b.execute('''INSERT INTO aulas_manuais(escola,ano,turma,componente,data,ordem,inicio,fim,professor_id)
                        VALUES (?,?,?,?,?,?,?,?,?)''',
                        (e,a,t,d,data_aula.isoformat(),ordem,inicio_manual,fim_manual,professor_id))
                except sqlite3.IntegrityError:
                    abort(409, 'Já existe uma aula manual com esse professor, data e período.')
            return redirect(url_for('diario_beta.index',escola=e,turma=t,componente=d,tipo=tipo,
                                    bimestre=bimestre,mes=data_aula.strftime('%Y-%m') if tipo=='conteudo' else None,
                                    semana=data_aula.isoformat() if tipo=='frequencia' else None,salvo=1))
        elif acao == 'salvar_grade' and tipo == 'frequencia':
            # Envio compacto das células alteradas evita milhares de campos
            # POST em turmas grandes. Nada além das chaves vinculadas é aceito.
            if len(aulas_periodo) > 105: abort(400,'Janela de frequência maior que o permitido.')
            permitido = {aula['chave']:aula for aula in aulas_periodo}
            alunos_permitidos = {str(aluno['id']) for aluno in ctx['alunos']}
            raw = request.form.get('grade_json','')
            if raw:
                if len(raw) > 400000: abort(413,'Quantidade excessiva de marcações.')
                try: alteracoes = json.loads(raw)
                except (ValueError,TypeError): abort(400,'Marcações inválidas.')
                if not isinstance(alteracoes,dict):abort(400,'Marcações inválidas.')
                if any(ch not in permitido for ch in alteracoes):abort(403)
                if sum(len(v) for v in alteracoes.values() if isinstance(v,dict)) > 10000:
                    abort(413,'Quantidade excessiva de marcações.')
            else:
                # Compatibilidade com formulários da primeira prévia da V24.
                alteracoes = {}
                for aula in aulas_periodo:
                    valores = {}
                    for aid in alunos_permitidos:
                        nome = 'freq_' + aula['chave'] + '_' + aid
                        if nome in request.form:valores[aid]=request.form[nome]
                    if valores:alteracoes[aula['chave']]=valores
            with closing(beta()) as b, b:
                for chave_aula, valores in alteracoes.items():
                    if not isinstance(valores,dict) or any(str(aid) not in alunos_permitidos for aid in valores):
                        abort(403,'Estudante não vinculado à turma.')
                    antigas=permitido[chave_aula]['frequencias']
                    novas=dict(antigas)
                    for aid, valor in valores.items():
                        aid=str(aid)
                        if valor not in ('','P','F','J') or (valor=='J' and not config['permitir_justificada']):
                            abort(400,'Marcação de frequência inválida.')
                        novas[aid]=valor
                    if novas == antigas:continue
                    _aula_por_chave(chave_aula,quadro,ano_numero,calendario,periodos,bimestre)
                    _intervalo_lancamento(b,e,a,chave_aula,'frequencia',config,periodos)
                    b.execute('INSERT OR REPLACE INTO registros VALUES (?,?,?,?,?,?,?)',
                              (e,a,t,d,'frequencia',chave_aula,json.dumps(novas,ensure_ascii=False)))
        elif acao == 'salvar_dia' and tipo == 'conteudo':
            if not dia_selecionado or not dia_selecionado['aulas']:
                abort(400,'Selecione um dia que tenha aulas vinculadas.')
            with closing(beta()) as b, b:
                for aula in dia_selecionado['aulas']:
                    chave_aula = aula['chave']
                    texto = request.form.get('texto_'+str(aula['periodo_id']),'')
                    if len(texto) > 20000: abort(400,'Conteúdo muito extenso.')
                    if texto == aula['texto']: continue
                    _aula_por_chave(chave_aula,quadro,ano_numero,calendario,periodos,bimestre)
                    _intervalo_lancamento(b,e,a,chave_aula,'conteudo',config,periodos)
                    b.execute('INSERT OR REPLACE INTO registros VALUES (?,?,?,?,?,?,?)',
                              (e,a,t,d,'conteudo',chave_aula,json.dumps({'texto':texto},ensure_ascii=False)))
        elif acao=='salvar':
            if tipo in ('frequencia','conteudo'):
                if not chave: abort(400, 'Selecione uma aula do quadro de horários.')
                _aula_por_chave(chave,quadro,ano_numero,calendario,periodos,bimestre)
            with closing(beta()) as b, b:
                _intervalo_lancamento(b,e,a,chave,tipo,config,periodos)
                if tipo == 'notas':
                    if not regra['quantidade']: abort(403, 'Disciplina sem nota.')
                    for aluno in ctx['alunos']:
                        aid=int(aluno['id'])
                        notas={}
                        for n in range(1, regra['quantidade']+1):
                            v=request.form.get(f'nota_{aid}_{n}','').strip()
                            if not v: continue
                            try: valor=float(v.replace(',','.'))
                            except ValueError: abort(400,'Valor de nota inválido.')
                            if not 0<=valor<=float(config['nota_maxima']): abort(400,'Nota fora da escala configurada.')
                            notas[n]=valor
                        try: media=_formula(regra['formula'],regra['quantidade'],notas)
                        except LookupError: media=None
                        except ValueError as err: abort(400,str(err))
                        if media is not None and not 0<=media<=float(config['nota_maxima']):
                            abort(400, 'A fórmula resultou em nota fora da escala.')
                        b.execute('DELETE FROM avaliacao_notas WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=? AND aluno=?',
                                  (e,a,t,d,int(chave),aid))
                        for n,valor in notas.items():
                            b.execute('INSERT INTO avaliacao_notas VALUES (?,?,?,?,?,?,?,?)', (e,a,t,d,int(chave),aid,n,valor))
                else:
                    if tipo=='conteudo': dados={'texto':request.form.get('texto','')[:20000]}
                    else:
                        dados={}
                        for aluno in ctx['alunos']:
                            v=request.form.get('aluno_'+str(aluno['id']),'').strip()
                            if tipo=='frequencia' and (v not in ('','P','F','J') or (v=='J' and not config['permitir_justificada'])):
                                abort(400)
                            if tipo=='situacao' and v not in ('','Cursando','Aprovado','Reprovado','Concluído','Transferido'):
                                abort(400)
                            dados[str(aluno['id'])]=v
                    b.execute('INSERT OR REPLACE INTO registros VALUES (?,?,?,?,?,?,?)',
                              (e,a,t,d,tipo,chave,json.dumps(dados,ensure_ascii=False)))
        else: abort(400)
        params=dict(escola=e,ano=a,turma=t,componente=d,tipo=tipo,chave=chave,salvo=1,bimestre=bimestre)
        if tipo in ('conteudo','frequencia'):
            params['semana']=inicio.isoformat()
            if tipo=='conteudo':
                params['mes']=mes_selecionado
                if dia_selecionado: params['data']=dia_selecionado['data']
        return redirect(url_for('diario_beta.index', **params))
    periodo_atual = (_bimestre_data(periodos, _validar_data(chave.split('@')[0]))
                     if tipo in ('frequencia','conteudo') and chave else int(chave)
                     if tipo in ('notas','situacao') else None)
    prazo_tipo = 'notas' if tipo == 'notas' else tipo
    prazo_atual = (periodos[periodo_atual].get('prazo_'+prazo_tipo) if periodo_atual else '') or ''
    prazo_encerrado = bool(prazo_atual and _hoje_escolar() > _validar_data(prazo_atual))
    contexto_extra = dict(prazo_atual=prazo_atual, prazo_encerrado=prazo_encerrado,
                          aulas=aulas if tipo in ('frequencia','conteudo') else [],
                 historico=historico if tipo in ('frequencia','conteudo') else [],
                 inicio=inicio if tipo in ('frequencia','conteudo') else None,
                 selecionada=selecionada if tipo in ('frequencia','conteudo') else None,
                 semana_anterior=(inicio-timedelta(days=7)).isoformat() if tipo in ('frequencia','conteudo') else '',
                 semana_proxima=(inicio+timedelta(days=7)).isoformat() if tipo in ('frequencia','conteudo') else '',
                 aulas_semanais=sum(not p.get('manual') for p in quadro), quadro=quadro, regra=regra, notas_mapa=notas_mapa, media_mapa=media_mapa, parcial_mapa=parcial_mapa, legado=legado,
                 recuperacoes_mapa=recuperacoes_mapa, recuperacoes_alvos=recuperacoes_alvos, resultados_mapa=resultados_mapa, previa_mapa=previa_mapa,
                 fim_semana=(inicio+timedelta(days=6)).strftime('%d/%m/%Y') if tipo in ('frequencia','conteudo') else '',
                 fim_periodo=min(inicio+timedelta(days=20),date.fromisoformat(periodo_escolhido['fim']) if periodo_escolhido['fim'] else inicio+timedelta(days=20)).strftime('%d/%m/%Y') if tipo in ('frequencia','conteudo') else '',
                 periodo_anterior=(inicio-timedelta(days=21)).isoformat() if tipo in ('frequencia','conteudo') else '',
                 periodo_proximo=(inicio+timedelta(days=21)).isoformat() if tipo in ('frequencia','conteudo') else '',
                 mes_selecionado=mes_selecionado if tipo == 'conteudo' else '',
                 meses_disponiveis=meses_disponiveis if tipo == 'conteudo' else [],
                 mes_anterior=mes_anterior.strftime('%Y-%m') if tipo == 'conteudo' and mes_anterior and mes_anterior.year == ano_numero else '',
                 mes_proximo=mes_proximo.strftime('%Y-%m') if tipo == 'conteudo' and mes_proximo and mes_proximo.year == ano_numero else '',
                 aulas_periodo=aulas_periodo if tipo in ('frequencia','conteudo') else [],
                 dias_conteudo=dias_conteudo if tipo in ('frequencia','conteudo') else [],
                 dia_selecionado=dia_selecionado if tipo in ('frequencia','conteudo') else None,
                 frequencia_bloqueada=frequencia_bloqueada if tipo in ('frequencia','conteudo') else {},
                 conteudo_bloqueado=conteudo_bloqueado if tipo in ('frequencia','conteudo') else {},
                 bimestre_selecionado=int(chave) if tipo in ('notas','situacao') else bimestre,
                 periodo_escolhido=periodo_escolhido,
                 calendario_configurado=bool(periodo_escolhido['inicio'] and periodo_escolhido['fim']),
                 calendario=calendario)
    resumo = None
    if all((e,a,t,d)) and tipo in ('frequencia', 'conteudo', 'notas'):
        with closing(beta()) as b:
            resumo = _resumo_bimestre(b,e,a,t,d,tipo,bimestre,ctx['alunos'],quadro,calendario,periodos,
                                       notas_mapa,regra)
    docentes_consolidados=ctx['docentes_consolidados']
    if modo_frequencia=='consolidada' and all((e,a,t)):
        permitidos={int(prof['id']) for prof in docentes_consolidados}
        enviado=request.values.get('professor_consolidada')
        if enviado not in (None,''):
            try: professor_consolidada=int(enviado)
            except (ValueError,TypeError): abort(400,'Professor inválido.')
            if professor_consolidada not in permitidos: abort(403,'Professor fora do vínculo.')
        else:
            professor_consolidada=(pessoa['id'] if pessoa['cargo'] in PROFESSORES and pessoa['id'] in permitidos
                                   else int(docentes_consolidados[0]['id']) if len(docentes_consolidados)==1 else None)
        datas_consolidadas=(_datas_frequencia_consolidada(e,a,t,professor_consolidada,bimestre,
                            periodos,calendario,ano_numero,ctx['alunos']) if professor_consolidada else [])
        data_pedida=request.values.get('data_consolidada')
        datas_validas={row['data'] for row in datas_consolidadas}
        if data_pedida and data_pedida not in datas_validas:
            abort(400,'Escolha uma data gerada na grade do professor.')
        hoje=_hoje_escolar().isoformat()
        data_consolidada_selecionada=(data_pedida or
            next((row['data'] for row in reversed(datas_consolidadas) if row['data']<=hoje),None) or
            (datas_consolidadas[0]['data'] if datas_consolidadas else ''))
    else:
        professor_consolidada=None
        datas_consolidadas=[]
        data_consolidada_selecionada=''
    return render_template('diario_beta.html', **ctx, tipo=tipo, chave=chave, dados=dados, resumo=resumo,
                           config=config, periodos=periodos, progresso=progresso, total=total, pessoa=pessoa,
                           modo_frequencia=modo_frequencia,professor_consolidada=professor_consolidada,
                           datas_consolidadas=datas_consolidadas,
                           data_consolidada_selecionada=data_consolidada_selecionada,
                           **contexto_extra)



@bp.route('/api/salvar-nota', methods=['POST'])
def salvar_nota_automatica():
    "Persiste somente a célula alterada; nunca reenvia a planilha inteira."
    pessoa = _usuario()
    ctx = _contexto(pessoa)
    e, a, t, d = (ctx[key] for key in ('e', 'a', 't', 'd'))
    if not all((e, a, t, d)): abort(400, 'Escolha escola, ano, turma e disciplina.')
    try:
        bi = int(request.form.get('bimestre', '0'))
        aluno = int(request.form.get('aluno', '0'))
        avaliacao = int(request.form.get('avaliacao', '0'))
        raw = request.form.get('valor', '').strip()
        if bi not in range(1, 5): raise ValueError('Bimestre inválido.')
        if aluno not in {int(r['id']) for r in ctx['alunos']}: abort(403, 'Aluno não vinculado à turma.')
    except (TypeError, ValueError): abort(400, 'Dados da nota inválidos.')
    with closing(beta()) as b, b:
        config, periodos = _config(b, e, a)
        regra = _avaliacao_regra(b, e, a, t, d, bi)
        if not 0 <= avaliacao <= regra['quantidade'] or regra['quantidade']==0:
            abort(400, 'Avaliação ou recuperação fora da regra cadastrada.')
        _intervalo_lancamento(b, e, a, str(bi), 'notas', config, periodos)
        valor = None
        if raw:
            if not re.fullmatch(r'\d{1,3}(?:[.,]\d{1,2})?', raw): abort(400, 'Informe uma nota numérica válida.')
            valor = float(raw.replace(',', '.'))
            if not 0 <= valor <= float(config['nota_maxima']): abort(400, 'Nota fora da escala configurada.')
        if avaliacao == 0:
            if valor is not None and regra.get('recuperacao_substitui') not in range(1, regra['quantidade']+1):
                abort(400, 'Configure qual nota a recuperação substitui em Configurações > Regras de avaliação.')
            if valor is None:
                b.execute('''DELETE FROM avaliacao_recuperacoes WHERE escola=? AND ano=? AND turma=?
                             AND componente=? AND bimestre=? AND aluno=?''', (e,a,t,d,bi,aluno))
            else:
                b.execute('''INSERT INTO avaliacao_recuperacoes
                    (escola,ano,turma,componente,bimestre,aluno,valor,substituir) VALUES (?,?,?,?,?,?,?,NULL)
                    ON CONFLICT(escola,ano,turma,componente,bimestre,aluno)
                    DO UPDATE SET valor=excluded.valor,substituir=NULL''',(e,a,t,d,bi,aluno,valor))
        elif valor is None:
            b.execute('''DELETE FROM avaliacao_notas WHERE escola=? AND ano=? AND turma=? AND componente=?
                         AND bimestre=? AND aluno=? AND avaliacao=?''', (e, a, t, d, bi, aluno, avaliacao))
        else:
            b.execute('''INSERT INTO avaliacao_notas(escola,ano,turma,componente,bimestre,aluno,avaliacao,valor)
                         VALUES (?,?,?,?,?,?,?,?)
                         ON CONFLICT(escola,ano,turma,componente,bimestre,aluno,avaliacao)
                         DO UPDATE SET valor=excluded.valor''', (e, a, t, d, bi, aluno, avaliacao, valor))
        rows = b.execute('''SELECT aluno,avaliacao,valor FROM avaliacao_notas
                            WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=?''', (e,a,t,d,bi)).fetchall()
        mapa = {}
        for r in rows:
            mapa.setdefault(str(r['aluno']), {})[r['avaliacao']] = r['valor']
        notas = mapa.get(str(aluno), {})
        recuperacoes_dados = _recuperacoes_dados(b,e,a,t,d,bi)
        rec_atual = recuperacoes_dados.get(str(aluno),{})
        try:
            resultado = _resultado_avaliacao(regra,notas,rec_atual.get('valor'),
                                            float(config.get('media_aprovacao',7)),rec_atual.get('substituir'),
                                            float(config.get('nota_maxima',10)))
        except ValueError as erro:
            abort(400, str(erro))
        media=resultado['media']
        if media is not None and not 0 <= media <= float(config['nota_maxima']):
            abort(400, 'A fórmula ultrapassou o limite de notas da instituição.')
        resumo = _resumo_bimestre(b, e, a, t, d, 'notas', bi, ctx['alunos'], [], None,
                                 periodos, notas_mapa=mapa, regra=regra)
    return jsonify(ok=True, valor=valor, media=media, previa=resultado['previa'],
                   completa=(media is not None), situacao=resultado['situacao'],
                   substituida=resultado['substituida'], original=resultado['original'],
                   recuperacao_observacao=resultado.get('recuperacao_observacao',''), resumo=resumo)



@bp.route('/api/salvar-notas-lote', methods=['POST'])
def salvar_notas_lote():
    "Salva um lote de células alteradas, preservando notas já preenchidas." 
    pessoa = _usuario()
    ctx = _contexto(pessoa)
    e, a, t, d = (ctx[key] for key in ('e', 'a', 't', 'd'))
    if not all((e, a, t, d)): abort(400, 'Vínculos de lançamento incompletos.')
    try:
        bi = int(request.form.get('bimestre', '0'))
        alteracoes = json.loads(request.form.get('alteracoes_json', '[]'))
        if bi not in range(1, 5) or not isinstance(alteracoes, list) or not 1 <= len(alteracoes) <= 500:
            raise ValueError('Quantidade de alterações inválida.')
    except (ValueError, TypeError, json.JSONDecodeError):
        abort(400, 'Lote inválido.')
    permitidos = {int(al['id']) for al in ctx['alunos']}
    with closing(beta()) as b, b:
        config, periodos = _config(b,e,a)
        regra = _avaliacao_regra(b,e,a,t,d,bi)
        _intervalo_lancamento(b,e,a,str(bi),'notas',config,periodos)
        valores = {}
        for item in alteracoes:
            if not isinstance(item, dict): abort(400)
            try:
                aid = int(item.get('aluno', '0'))
                numero = int(item.get('avaliacao', '0'))
                bruto = str(item.get('valor', '')).strip()
            except (TypeError, ValueError): abort(400, 'Valor inválido no lote.')
            if aid not in permitidos or regra['quantidade']==0 or numero not in range(0,regra['quantidade']+1): abort(403)
            if bruto:
                if not re.fullmatch(r'\d{1,3}(?:[.,]\d{1,2})?', bruto): abort(400, 'Nota inválida no lote.')
                valor=float(bruto.replace(',','.'))
                if not 0<=valor<=float(config['nota_maxima']): abort(400, 'Nota fora da escala.')
            else:
                valor=None
            if numero==0 and valor is not None and regra.get('recuperacao_substitui') not in range(1,regra['quantidade']+1):
                abort(400,'Configure a avaliação substituída uma única vez nas Regras de avaliação.')
            valores[(aid,numero)]=valor
        for (aid,numero),valor in valores.items():
            if numero==0:
                if valor is None:
                    b.execute('''DELETE FROM avaliacao_recuperacoes WHERE escola=? AND ano=? AND turma=?
                                 AND componente=? AND bimestre=? AND aluno=?''',(e,a,t,d,bi,aid))
                else:
                    b.execute('''INSERT INTO avaliacao_recuperacoes
                                 (escola,ano,turma,componente,bimestre,aluno,valor,substituir) VALUES (?,?,?,?,?,?,?,NULL)
                                 ON CONFLICT(escola,ano,turma,componente,bimestre,aluno)
                                 DO UPDATE SET valor=excluded.valor,substituir=NULL''',(e,a,t,d,bi,aid,valor))
            elif valor is None:
                b.execute('''DELETE FROM avaliacao_notas WHERE escola=? AND ano=? AND turma=? AND componente=?
                             AND bimestre=? AND aluno=? AND avaliacao=?''',(e,a,t,d,bi,aid,numero))
            else:
                b.execute('''INSERT INTO avaliacao_notas VALUES (?,?,?,?,?,?,?,?)
                             ON CONFLICT(escola,ano,turma,componente,bimestre,aluno,avaliacao)
                             DO UPDATE SET valor=excluded.valor''',(e,a,t,d,bi,aid,numero,valor))
        rows = b.execute('''SELECT aluno,avaliacao,valor FROM avaliacao_notas WHERE escola=? AND ano=? AND
                            turma=? AND componente=? AND bimestre=?''',(e,a,t,d,bi)).fetchall()
        mapa={}
        for r in rows: mapa.setdefault(str(r['aluno']),{})[r['avaliacao']]=r['valor']
        recuperacoes = _recuperacoes_dados(b,e,a,t,d,bi)
        medias={}
        previas={}
        situacoes={}
        substituidas={}
        observacoes={}
        for aid in {key[0] for key in valores}:
            try:
                rec = recuperacoes.get(str(aid), {})
                result = _resultado_avaliacao(regra,mapa.get(str(aid),{}),rec.get('valor'),
                                              float(config.get('media_aprovacao',7)),rec.get('substituir'),
                                              float(config.get('nota_maxima',10)))
            except ValueError as ex: abort(400,str(ex))
            if result['media'] is not None and not 0<=result['media']<=float(config['nota_maxima']):
                abort(400, 'Fórmula fora da escala de notas.')
            medias[str(aid)]=result['media']
            previas[str(aid)]=result['previa']
            situacoes[str(aid)]=result['situacao']
            substituidas[str(aid)]=result['substituida']
            observacoes[str(aid)]=result.get('recuperacao_observacao','')
        resumo = _resumo_bimestre(b,e,a,t,d,'notas',bi,ctx['alunos'],[],None,periodos,
                                   notas_mapa=mapa,regra=regra)
    return jsonify(ok=True, medias=medias, previas=previas,
                   situacoes=situacoes, substituidas=substituidas,
                   recuperacao_observacoes=observacoes, resumo=resumo, atualizadas=len(valores))


@bp.route('/api/salvar-conteudo', methods=['POST'])
def salvar_conteudo_automatico():
    "Cada linha da lista é uma aula real validada pelo quadro e calendário."
    pessoa = _usuario()
    ctx = _contexto(pessoa)
    e, a, t, d = (ctx[key] for key in ('e', 'a', 't', 'd'))
    if not all((e,a,t,d)): abort(400, 'Escolha escola, ano, turma e disciplina.')
    chave = request.form.get('chave', '')
    texto = request.form.get('texto', '')
    try:
        bi = int(request.form.get('bimestre', '0'))
    except ValueError:
        abort(400, 'Bimestre inválido.')
    if bi not in range(1,5) or len(texto) > 20000: abort(400, 'Dados do conteúdo inválidos.')
    with closing(fonte()) as c:
        row = c.execute('SELECT ano FROM anos_letivos WHERE id=? AND escola_id=?', (a,e)).fetchone()
        if not row: abort(403)
        ano_numero = int(row['ano'])
        quadro = _aulas_do_quadro(c,e,a,t,d,pessoa)
    with closing(beta()) as b, b:
        config, periodos = _config(b,e,a)
        calendario = _calendario(b,e,a,config)
        _aula_por_chave(chave,quadro,ano_numero,calendario,periodos,bi)
        _intervalo_lancamento(b,e,a,chave,'conteudo',config,periodos)
        b.execute('''INSERT INTO registros(escola,ano,turma,componente,tipo,chave,dados)
                     VALUES (?,?,?,?,?,?,?) ON CONFLICT(escola,ano,turma,componente,tipo,chave)
                     DO UPDATE SET dados=excluded.dados''',
                  (e,a,t,d,'conteudo',chave,json.dumps({'texto':texto},ensure_ascii=False)))
        resumo = _resumo_bimestre(b,e,a,t,d,'conteudo',bi,ctx['alunos'],quadro,calendario,periodos)
    return jsonify(ok=True, preenchido=bool(texto.strip()), resumo=resumo)


@bp.route('/configuracoes', methods=['GET', 'POST'])
def configuracoes():
    pessoa = _usuario()
    if pessoa['cargo'] not in GESTORES:
        abort(403)
    with closing(fonte()) as c:
        if pessoa['cargo'] == 'Administrador Geral':
            escolas = c.execute('SELECT id,nome_instituicao AS nome FROM escolas WHERE COALESCE(status,1)=1 ORDER BY nome').fetchall()
        else:
            escolas = c.execute('SELECT id,nome_instituicao AS nome FROM escolas WHERE id=?', (pessoa['escola_id'],)).fetchall()
        e = _selecionar(escolas, 'escola', selecionar_primeiro=False)
        anos = c.execute('SELECT id,ano AS nome,ativo FROM anos_letivos WHERE escola_id=? ORDER BY ativo DESC,ano DESC', (e,)).fetchall() if e else []
        a = next((r['id'] for r in anos if str(r['nome']) == str(session.get('ano_letivo_visualizado') or session.get('ano_letivo'))), None)
        a = a or next((r['id'] for r in anos if r['ativo']), None) or (anos[0]['id'] if anos else None)
    with closing(beta()) as b:
        cfg, periodos = _config(b, e, a) if e and a else ({}, {})
        excecoes = [dict(r) for r in b.execute('SELECT data,tipo,dia_referencia FROM dias_letivos_excecoes WHERE escola=? AND ano=? ORDER BY data',(e,a))] if e and a else []
    with closing(fonte()) as c:
        row_ano = c.execute('SELECT ano FROM anos_letivos WHERE id=? AND escola_id=?',(a,e)).fetchone() if e and a else None
        ano_numero = int(row_ano['ano']) if row_ano else None
    if request.method == 'POST':
        if not e or not a:
            abort(400)
        try:
            nota_maxima = float(request.form.get('nota_maxima', '10').replace(',', '.'))
            if not 1 <= nota_maxima <= 100:
                raise ValueError
            media_aprovacao = float(request.form.get('media_aprovacao', '7').replace(',', '.'))
            if not 0 <= media_aprovacao <= nota_maxima:
                raise ValueError('A média de aprovação deve ficar entre zero e a nota máxima.')
            novos = {}
            ultimo_fim = None
            for n in range(1, 5):
                inicio, fim = request.form.get(f'inicio_{n}', ''), request.form.get(f'fim_{n}', '')
                if bool(inicio) != bool(fim):
                    raise ValueError('Preencha início e fim de cada bimestre.')
                if inicio:
                    di, df = _validar_data(inicio), _validar_data(fim)
                    if di.year != ano_numero or df.year != ano_numero or di > df or (ultimo_fim and di <= ultimo_fim):
                        raise ValueError('Os bimestres precisam ter datas crescentes e sem sobreposição.')
                    ultimo_fim = df
                # V41: UM prazo por bimestre para notas, conteúdo e frequência.
                prazo_unico = request.form.get(f'prazo_geral_{n}')
                if prazo_unico is None:
                    antigos = [request.form.get(f'prazo_{categoria}_{n}', '') for categoria in ('notas','conteudo','frequencia')]
                    prazo_unico = max((x for x in antigos if x), default='')
                if prazo_unico:
                    limite = _validar_data(prazo_unico)
                    if not inicio or limite < _validar_data(inicio):
                        raise ValueError('O prazo único não pode ser anterior ao início do bimestre.')
                novos[n] = (inicio or None, fim or None, prazo_unico or None, prazo_unico or None, prazo_unico or None)
            dias_semana = {int(d) for d in request.form.getlist('dias_semana')}
            if not dias_semana or any(d not in range(1,8) for d in dias_semana):
                raise ValueError('Escolha ao menos um dia da semana.')
            raw_excecoes = request.form.get('excecoes_json','[]')
            if len(raw_excecoes)>120000: raise ValueError('Calendário muito extenso.')
            novas_excecoes=json.loads(raw_excecoes)
            if not isinstance(novas_excecoes,list) or len(novas_excecoes)>366:
                raise ValueError('Lista de datas letivas inválida.')
            validar_excecoes={}
            for x in novas_excecoes:
                if not isinstance(x,dict): raise ValueError('Data especial inválida.')
                dia = _validar_data(x.get('data'))
                if dia.year!=ano_numero or x.get('tipo') not in ('sem_aula','reposicao'):
                    raise ValueError('Data especial fora do ano ou com tipo inválido.')
                ref=int(x.get('dia_referencia') or 0) if x.get('tipo')=='reposicao' else None
                if x.get('tipo')=='reposicao' and ref not in range(1,7):
                    raise ValueError('Selecione o dia da grade para a reposição.')
                if dia.isoformat() in validar_excecoes: raise ValueError('Data especial repetida.')
                validar_excecoes[dia.isoformat()] = (x['tipo'],ref)
        except (ValueError,TypeError,KeyError,json.JSONDecodeError) as err:
            abort(400, str(err))
        cfg = {'nota_maxima': nota_maxima, 'media_aprovacao': media_aprovacao, 'permitir_justificada': request.form.get('permitir_justificada') == 'on',
               'restringir_datas': request.form.get('restringir_datas') == 'on',
               'dias_semana': sorted(dias_semana)}
        if cfg['restringir_datas'] and not any(v[0] and v[1] for v in novos.values()):
            abort(400, 'Cadastre pelo menos um bimestre antes de restringir as datas.')
        with closing(beta()) as b, b:
            b.execute('INSERT OR REPLACE INTO configuracoes VALUES (?,?,?)', (e, a, json.dumps(cfg)))
            for numero, (inicio, fim, pnotas, pconteudo, pfreq) in novos.items():
                b.execute('''INSERT INTO periodos(escola,ano,numero,inicio,fim,prazo_notas,prazo_conteudo,prazo_frequencia)
                   VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(escola,ano,numero) DO UPDATE SET
                   inicio=excluded.inicio,fim=excluded.fim,prazo_notas=excluded.prazo_notas,
                   prazo_conteudo=excluded.prazo_conteudo,prazo_frequencia=excluded.prazo_frequencia''',
                   (e,a,numero,inicio,fim,pnotas,pconteudo,pfreq))
            b.execute('DELETE FROM dias_letivos_excecoes WHERE escola=? AND ano=?',(e,a))
            for dia,(tipo_exc,referencia) in validar_excecoes.items():
                b.execute('INSERT INTO dias_letivos_excecoes VALUES (?,?,?,?,?)',(e,a,dia,tipo_exc,referencia))
        return redirect(url_for('diario_beta.configuracoes', escola=e, ano=a, salvo=1))
    return render_template('diario_config.html', escolas=escolas, anos=anos, e=e, a=a,
                           config=cfg, periodos=periodos, pessoa=pessoa,
                           excecoes=excecoes, ano_numero=ano_numero)


@bp.route('/configuracoes/avaliacoes', methods=['GET','POST'])
def avaliacoes():
    pessoa=_usuario()
    if pessoa['cargo'] not in GESTORES: abort(403)
    with closing(fonte()) as c:
        escolas = c.execute('SELECT id,nome_instituicao AS nome FROM escolas WHERE COALESCE(status,1)=1 ORDER BY nome' if pessoa['cargo']=='Administrador Geral' else
                   'SELECT id,nome_instituicao AS nome FROM escolas WHERE id=?', () if pessoa['cargo']=='Administrador Geral' else (pessoa['escola_id'],)).fetchall()
        e=_selecionar(escolas,'escola', selecionar_primeiro=False)
        anos=c.execute('SELECT id,ano AS nome,ativo FROM anos_letivos WHERE escola_id=? ORDER BY ativo DESC,ano DESC',(e,)).fetchall() if e else []
        a=next((r['id'] for r in anos if str(r['nome']) == str(session.get('ano_letivo_visualizado') or session.get('ano_letivo'))), None)
        a=a or next((r['id'] for r in anos if r['ativo']), None) or (anos[0]['id'] if anos else None)
        turmas=_turmas_autorizadas(c,e,a,pessoa) if a else []
        turma_ids={r['id'] for r in turmas}
        comps=c.execute('SELECT id,nome,etapa_ensino FROM componentes_curriculares WHERE escola_id=? AND ativo=1 ORDER BY nome,etapa_ensino',(e,)).fetchall() if e else []
        compat={(t,cmp['id']) for t in turma_ids for cmp in comps}
    if request.method=='POST':
        if not e or not a: abort(400, 'Selecione escola e ano letivo.')
        acao = request.form.get('acao','criar')
        permitidos_comp = {r['id'] for r in comps}
        if acao in ('excluir_regra','editar_regra','excluir_grupo','editar_grupo'):
            try:
                grupo = acao.endswith('grupo')
                if grupo:
                    antiga_quantidade = int(request.form['quantidade_antiga'])
                    antiga_formula = request.form['formula_antiga']
                    antiga_alvo_raw = request.form.get('recuperacao_substitui_antiga', '')
                    antiga_alvo = int(antiga_alvo_raw) if antiga_alvo_raw else None
                    if not 0<=antiga_quantidade<=8: raise ValueError('Grupo inválido.')
                else:
                    turma_regra=int(request.form['turma_regra'])
                    componente_regra=int(request.form['componente_regra'])
                    bi_regra=int(request.form['bimestre_regra'])
                    if bi_regra not in (1,2,3,4) or (turma_regra,componente_regra) not in compat:
                        abort(403, 'Regra não permitida para o usuário.')
                if acao.startswith('editar'):
                    quantidade=int(request.form['quantidade'])
                    formula=request.form.get('formula','').strip().upper()
                    if not 0<=quantidade<=8: raise ValueError('Quantidade inválida.')
                    if quantidade: _formula(formula,quantidade)
                    else: formula='SEM NOTA'
                    alvo_recuperacao=int(request.form.get('recuperacao_substitui','-1'))
                    if alvo_recuperacao not in range(0,quantidade+1):
                        raise ValueError('Defina no cadastro a nota que a recuperação substitui, ou desative a recuperação.')
            except (TypeError, KeyError,ValueError) as err:
                abort(400,str(err))
            with closing(beta()) as b, b:
                if grupo:
                    alvos=b.execute('''SELECT turma,componente,bimestre,quantidade,formula,recuperacao_substitui
                             FROM avaliacao_regras WHERE escola=? AND ano=? AND quantidade=? AND formula=? AND recuperacao_substitui IS ?''',
                             (e,a,antiga_quantidade,antiga_formula,antiga_alvo)).fetchall()
                    # Regras de vínculos não permitidos NÃO podem ser alteradas por este usuário.
                    if not alvos or any((r['turma'],r['componente']) not in compat for r in alvos):
                        abort(403,'Grupo não encontrado ou contém vínculos não autorizados.')
                else:
                    alvos=b.execute('''SELECT turma,componente,bimestre,quantidade,formula,recuperacao_substitui
                             FROM avaliacao_regras WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=?''',
                             (e,a,turma_regra,componente_regra,bi_regra)).fetchall()
                    if not alvos: abort(404,'Regra não encontrada.')
                for r in alvos:
                    ident=(e,a,r['turma'],r['componente'],r['bimestre'])
                    # Excluir nunca remove dados, nem deixa notas históricas sem regra.
                    if acao.startswith('excluir'):
                        if b.execute('''SELECT 1 FROM avaliacao_notas WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=? LIMIT 1''',ident).fetchone() or b.execute('''SELECT 1 FROM avaliacao_recuperacoes WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=? LIMIT 1''',ident).fetchone() or b.execute("SELECT 1 FROM registros WHERE escola=? AND ano=? AND turma=? AND componente=? AND tipo='notas' AND chave=? AND dados NOT IN ('{}','null')",(e,a,r['turma'],r['componente'],str(r['bimestre']))).fetchone():
                            abort(409,'Não é possível excluir regras com notas lançadas. Preserve os registros.')
                    else:
                        if b.execute('''SELECT 1 FROM avaliacao_notas WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=? AND avaliacao>? LIMIT 1''',ident+(quantidade,)).fetchone():
                            abort(409,'Há notas em avaliações que seriam removidas.')
                        if (quantidade==0 or alvo_recuperacao==0) and b.execute('''SELECT 1 FROM avaliacao_recuperacoes WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=? LIMIT 1''',ident).fetchone():
                            abort(409,'Há recuperações lançadas; escolha uma avaliação-alvo para preservá-las.')
                        has_notes = b.execute('''SELECT 1 FROM avaliacao_notas WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=? LIMIT 1''',ident).fetchone()
                        has_rec = b.execute('SELECT 1 FROM avaliacao_recuperacoes WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=? LIMIT 1',ident).fetchone()
                        if (has_notes or has_rec) and (quantidade!=r['quantidade'] or formula!=r['formula'] or alvo_recuperacao!=r['recuperacao_substitui']) and request.form.get('confirmar_recalculo')!='1':
                            abort(409,'A alteração muda médias já lançadas. Confirme o recálculo.')
                for r in alvos:
                    ident=(e,a,r['turma'],r['componente'],r['bimestre'])
                    if acao.startswith('excluir'):
                        b.execute('''DELETE FROM avaliacao_regras WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=?''',ident)
                    else:
                        b.execute('''UPDATE avaliacao_regras SET quantidade=?,formula=?,recuperacao_substitui=? WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=?''',(quantidade,formula,alvo_recuperacao)+ident)
            return redirect(url_for('diario_beta.avaliacoes',escola=e,ano=a,salvo=1))
        if acao!='criar': abort(400,'Ação inválida.')
        try:
            bis={int(x) for x in request.form.getlist('bimestre')}
            if not bis or not bis.issubset({1,2,3,4}): raise ValueError('Selecione os bimestres.')
            quantidade=int(request.form.get('quantidade','2'))
            if not 0<=quantidade<=8: raise ValueError('Confira bimestre e quantidade de notas.')
            formula=request.form.get('formula','').strip().upper()
            if quantidade: _formula(formula,quantidade)
            else: formula='SEM NOTA'
            alvo_recuperacao=int(request.form.get('recuperacao_substitui','-1'))
            if alvo_recuperacao not in range(0, quantidade+1):
                raise ValueError('Selecione a avaliação a substituir, ou marque sem recuperação.')
            ts={int(i) for i in request.form.getlist('turmas')}
            cs={int(i) for i in request.form.getlist('componentes')}
            if request.form.get('turma_sem_nota')=='1':
                if quantidade!=0: raise ValueError('Selecione Sem nota para aplicar à turma inteira.')
                cs=permitidos_comp
            if not ts or not cs or not ts.issubset(turma_ids) or not cs.issubset(permitidos_comp):
                abort(403, 'Selecione turmas e disciplinas permitidas.')
            pares={(turma,comp) for turma in ts for comp in cs}.intersection(compat)
            if not pares: abort(400,'Nenhum vínculo válido entre as turmas e disciplinas selecionadas.')
        except (ValueError,TypeError) as err:
            abort(400,str(err))
        with closing(beta()) as b,b:
            for turma,comp in pares:
                for bi in bis:
                    ident=(e,a,turma,comp,bi)
                    if b.execute('''SELECT 1 FROM avaliacao_notas WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=? AND avaliacao>? LIMIT 1''',ident+(quantidade,)).fetchone():
                        abort(409,'Há notas registradas em avaliações que seriam removidas.')
                    if (quantidade==0 or alvo_recuperacao==0) and b.execute('''SELECT 1 FROM avaliacao_recuperacoes WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=? LIMIT 1''',ident).fetchone():
                        abort(409,'Recuperações já lançadas: defina uma avaliação-alvo para preservá-las.')
                    atual=b.execute('SELECT quantidade,formula,recuperacao_substitui FROM avaliacao_regras WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=?',ident).fetchone()
                    if atual and (atual['quantidade']!=quantidade or atual['formula']!=formula or atual['recuperacao_substitui']!=alvo_recuperacao) and (b.execute('''SELECT 1 FROM avaliacao_notas WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=? LIMIT 1''',ident).fetchone() or b.execute('''SELECT 1 FROM avaliacao_recuperacoes WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=? LIMIT 1''',ident).fetchone()) and request.form.get('confirmar_recalculo')!='1':
                        abort(409,'Esta alteração recalculará notas existentes. Confirme para aplicar a nova regra.')
            for turma,comp in pares:
                for bi in bis:
                    b.execute('''INSERT INTO avaliacao_regras
                      (escola,ano,turma,componente,bimestre,quantidade,formula,recuperacao_substitui) VALUES (?,?,?,?,?,?,?,?)
                      ON CONFLICT(escola,ano,turma,componente,bimestre) DO UPDATE SET quantidade=excluded.quantidade,formula=excluded.formula,recuperacao_substitui=excluded.recuperacao_substitui''',
                      (e,a,turma,comp,bi,quantidade,formula,alvo_recuperacao))
        return redirect(url_for('diario_beta.avaliacoes',escola=e,ano=a,salvo=1))
    with closing(beta()) as b:
        regras=b.execute('''SELECT turma,componente,bimestre,quantidade,formula,recuperacao_substitui FROM avaliacao_regras
                WHERE escola=? AND ano=? ORDER BY bimestre,turma,componente''',(e,a)).fetchall() if e and a else []
    nomes_t={r['id']:r['nome'] for r in turmas}
    nomes_c={r['id']:r['nome'] for r in comps}
    configuradas=[dict(r,turma_nome=nomes_t.get(r['turma'],'(outro vínculo)'),componente_nome=nomes_c.get(r['componente'],'(outro vínculo)')) for r in regras if (r['turma'],r['componente']) in compat]
    grupos={}
    for r in configuradas:
        k=(r['quantidade'],r['formula'],r['recuperacao_substitui'])
        grupos.setdefault(k,[]).append(r)
    return render_template('diario_avaliacoes.html',grupos=grupos,pessoa=pessoa,escolas=escolas,anos=anos,e=e,a=a,
                           turmas=turmas,comps=comps,regras=configuradas)

@bp.route('/relatorios')
def relatorios():
    pessoa = _usuario()
    ctx = _contexto(pessoa)
    e,a,t,d = (ctx[k] for k in ('e','a','t','d'))
    periodo = request.args.get('bimestre','1')
    if periodo not in ('1','2','3','4','anual'): abort(400)
    modo = request.args.get('modo','completo')
    if modo not in ('completo','frequencia','conteudo','notas'): abort(400)
    blocos=[]
    cfg={}
    logo_relatorio=''
    if all((e,a,t,d)):
        with closing(fonte()) as c:
            ano_numero=int(c.execute('SELECT ano FROM anos_letivos WHERE id=? AND escola_id=?',(a,e)).fetchone()['ano'])
            # Logo da própria instituição quando o cadastro possuir a coluna.
            if 'logo' in {r['name'] for r in c.execute('PRAGMA table_info(escolas)')}:
                row_logo=c.execute('SELECT logo FROM escolas WHERE id=?',(e,)).fetchone()
                logo_relatorio = row_logo['logo'] or '' if row_logo else ''
            quadro=_aulas_do_quadro(c,e,a,t,d,pessoa)
        with closing(beta()) as b:
            cfg,periodos=_config(b,e,a)
            calendario=_calendario(b,e,a,cfg)
            for bi in (range(1,5) if periodo=='anual' else [int(periodo)]):
                per=periodos[bi]; aulas=[]
                if per['inicio'] and per['fim']:
                    inicio=date.fromisoformat(per['inicio']); fim=date.fromisoformat(per['fim'])
                    aulas=_agenda_janela(quadro,inicio,ano_numero,b,e,a,t,d,((fim-inicio).days+inicio.weekday())//7+1,calendario,periodos,bi)
                regra=_avaliacao_regra(b,e,a,t,d,bi); mapa={}; medias={}; situacoes={}; recuperacoes=_recuperacoes_mapa(b,e,a,t,d,bi); alvos={k:(regra['recuperacao_substitui'] if regra['recuperacao_substitui'] is not None else v['substituir']) for k,v in _recuperacoes_dados(b,e,a,t,d,bi).items()}
                if regra['quantidade']:
                    for r in b.execute('SELECT aluno,avaliacao,valor FROM avaliacao_notas WHERE escola=? AND ano=? AND turma=? AND componente=? AND bimestre=?',(e,a,t,d,bi)):
                        mapa.setdefault(str(r['aluno']),{})[r['avaliacao']]=r['valor']
                    antigo=b.execute("SELECT dados FROM registros WHERE escola=? AND ano=? AND turma=? AND componente=? AND tipo='notas' AND chave=?",(e,a,t,d,str(bi))).fetchone()
                    if antigo:
                        for aid,v in json.loads(antigo['dados']).items():
                            if aid not in mapa and v not in ('',None):
                                try: mapa[aid]={1:float(v)}
                                except (ValueError,TypeError): pass
                    for aid,notas in mapa.items():
                        try:
                            resultado=_resultado_avaliacao(regra,notas,recuperacoes.get(aid),
                                                           float(cfg.get('media_aprovacao',7)),alvos.get(aid),
                                                           float(cfg.get('nota_maxima',10)))
                            medias[aid]=resultado['media']
                            situacoes[aid]=resultado['situacao']
                        except ValueError: pass
                totais={}
                for al in ctx['alunos']:
                    marcacoes=[au['frequencias'].get(str(al['id']), '') for au in aulas]
                    totais[str(al['id'])]={k:marcacoes.count(k) for k in ('P','F','J')}
                blocos.append(dict(bi=bi,per=per,aulas=aulas,regra=regra,mapa=mapa,
                                   recuperacoes=recuperacoes,alvos=alvos,medias=medias,situacoes=situacoes,
                                   totais=totais, aulas_registradas=sum(bool(au.get('texto','').strip()) for au in aulas),
                                   frequencias_registradas=sum(sum(bool(v) for v in au['frequencias'].values()) for au in aulas)))
    return render_template('diario_relatorios.html',**ctx,pessoa=pessoa,periodo=periodo,modo=modo,blocos=blocos,config_relatorio=cfg,logo_relatorio=logo_relatorio)


def _datas_frequencia_consolidada(e,a,t,professor_id,bi,periodos,calendario,ano_numero,alunos=()):
    """Datas geradas pela grade real e exceções letivas; sem disciplinas de terceiros."""
    periodo=periodos.get(bi,{})
    if not (periodo.get('inicio') and periodo.get('fim')):
        return []
    primeira=date.fromisoformat(periodo['inicio'])
    ultima=date.fromisoformat(periodo['fim'])
    if primeira>ultima or (ultima-primeira).days>370:
        return []
    semanas=(ultima-(primeira-timedelta(days=primeira.weekday()))).days//7+1
    agrupadas={}
    docente={'id':professor_id,'cargo':'Professor'}
    with closing(fonte()) as c, closing(beta()) as b:
        for comp in _componentes_autorizados(c,e,t,docente):
            comp_id=int(comp['id'])
            quadro=_aulas_do_quadro(c,e,a,t,comp_id,docente)
            for aula in _agenda_janela(quadro,primeira,ano_numero,b,e,a,t,comp_id,
                                      semanas=semanas,calendario=calendario,periodos=periodos,bimestre=bi):
                dia=aula['data']
                grupo=agrupadas.setdefault(dia,{'data':dia,'aulas':0,'componentes':set(),'estados':{}})
                grupo['aulas']+=1
                grupo['componentes'].add(comp['nome'])
                for aluno in alunos:
                    aid=str(aluno['id'])
                    grupo['estados'].setdefault(aid,[]).append(aula['frequencias'].get(aid,''))
    nomes=('Janeiro','Fevereiro','Março','Abril','Maio','Junho','Julho','Agosto','Setembro','Outubro','Novembro','Dezembro')
    dias=('Seg','Ter','Qua','Qui','Sex','Sáb','Dom')
    resultado=[]
    for dia,item in sorted(agrupadas.items()):
        # V48: 'sem registro' NÃO é um estado contrário a Presente/Falta.
        # Divergência verdadeira exige dois estados efetivos diferentes.
        # Registros parciais permanecem visíveis e podem ser completados
        # voluntariamente, sem apagar as frequências já lançadas.
        estados={}
        parciais={}
        detalhes={}
        for aid,valores in item['estados'].items():
            preenchidos=[v for v in valores if v not in (None,'')]
            tipos=set(preenchidos)
            estado=('M' if len(tipos)>1 or any(v not in ('P','F','J') for v in preenchidos)
                    else (preenchidos[0] if preenchidos else ''))
            estados[aid]=estado
            parciais[aid]=bool(preenchidos) and len(preenchidos)<len(valores) and estado!='M'
            detalhes[aid]=dict(registradas=len(preenchidos),total=len(valores))
        resultado.append(dict(data=dia,mes=dia[:7],mes_nome=f'{nomes[int(dia[5:7])-1]} {dia[:4]}',
                     dia_semana=dias[date.fromisoformat(dia).weekday()],
                     aulas=item['aulas'],disciplinas=len(item['componentes']),estados=estados,
                     parciais=parciais,detalhes=detalhes,
                     registrados=sum(v in ('P','F','J') for v in estados.values()),
                     divergentes=sum(v=='M' for v in estados.values()),
                     incompletos=sum(parciais.values())))
    return resultado


@bp.route('/api/frequencia-consolidada/grade', methods=['POST'])
def salvar_grade_frequencia_consolidada():
    '''V47: salva APENAS células modificadas da grade por datas.

    Aplica cada célula às disciplinas/períodos do próprio professor na data.
    Confere todos os vínculos e prazos antes de efetuar qualquer gravação.
    '''
    pessoa=_usuario()
    ctx=_contexto(pessoa)
    e,a,t=(ctx[k] for k in ('e','a','t'))
    if not all((e,a,t)):
        return jsonify(ok=False,erro='Selecione escola e turma.'),400
    if (not session.get('portal_csrf') or
            request.form.get('csrf_token') != session.get('portal_csrf')):
        return jsonify(ok=False,erro='Sessão expirada. Atualize a página.'),403
    try:
        professor=int(request.form.get('professor_consolidada') or pessoa['id'])
        bi=int(request.form.get('bimestre','0'))
    except (TypeError,ValueError):
        return jsonify(ok=False,erro='Professor ou bimestre inválido.'),400
    permitidos={int(row['id']) for row in ctx['docentes_consolidados']}
    if (pessoa['cargo'] in PROFESSORES and professor!=pessoa['id']) or professor not in permitidos:
        return jsonify(ok=False,erro='Professor sem vínculo com a turma.'),403
    if bi not in range(1,5):
        return jsonify(ok=False,erro='Bimestre inválido.'),400
    bruto=request.form.get('alteracoes_json','')
    if len(bruto)>250000:
        return jsonify(ok=False,erro='Muitas alterações para um único envio.'),413
    try:
        alteracoes=json.loads(bruto)
    except (TypeError,ValueError):
        return jsonify(ok=False,erro='Dados de frequência inválidos.'),400
    if not isinstance(alteracoes,list) or len(alteracoes)>2500:
        return jsonify(ok=False,erro='Quantidade de alterações inválida.'),400
    if not alteracoes:
        return jsonify(ok=True,alteradas=0,aulas=0,datas=0)
    alunos={str(row['id']) for row in ctx['alunos']}
    por_dia={}
    vistos=set()
    for item in alteracoes:
        if not isinstance(item,dict):
            return jsonify(ok=False,erro='Formato de célula inválido.'),400
        dt,aid,estado=item.get('data'),str(item.get('aluno','')),item.get('valor')
        try:
            dia=_validar_data(dt)
        except (TypeError,ValueError):
            return jsonify(ok=False,erro='Data inválida.'),400
        if aid not in alunos or estado not in ('','P','F','J'):
            return jsonify(ok=False,erro='Estudante ou frequência inválidos.'),400
        if (dt,aid) in vistos:
            return jsonify(ok=False,erro='Célula duplicada.'),400
        vistos.add((dt,aid))
        por_dia.setdefault(dia,{})[aid]=estado
    if len(por_dia)>60:
        return jsonify(ok=False,erro='Envie no máximo 60 datas por vez.'),400
    autorizar=request.form.get('sobrescrever_consolidada')=='1'
    with closing(beta()) as b:
        cfg,periodos=_config(b,e,a)
        cal=_calendario(b,e,a,cfg)
        validos={'P','F','J',''} if cfg['permitir_justificada'] else {'P','F',''}
        if any(v not in validos for valores in por_dia.values() for v in valores.values()):
            return jsonify(ok=False,erro='Falta justificada não é permitida nesta escola.'),400
        for dia in por_dia:
            if _bimestre_data(periodos,dia)!=bi or cal['excecoes'].get(dia.isoformat(),{}).get('tipo')=='sem_aula':
                return jsonify(ok=False,erro='Data fora do bimestre ou sem aula.'),400
        with closing(fonte()) as c:
            numero=c.execute('SELECT ano FROM anos_letivos WHERE id=? AND escola_id=?',(a,e)).fetchone()
            if not numero or any(dia.year!=int(numero['ano']) for dia in por_dia):
                return jsonify(ok=False,erro='Data fora do ano letivo.'),400
            docente={'id':professor,'cargo':'Professor'}
            disciplinas=_componentes_autorizados(c,e,t,docente)
            if not disciplinas:
                return jsonify(ok=False,erro='Nenhuma disciplina vinculada ao professor.'),403
            # Gera toda a janela uma única vez por componente (não executa uma
            # consulta à grade para cada célula da matriz).
            primeiro=min(por_dia)
            ultimo=max(por_dia)
            semanas=(ultimo-(primeiro-timedelta(days=primeiro.weekday()))).days//7+1
            destinos={dia:[] for dia in por_dia}
            for componente in disciplinas:
                cid=int(componente['id'])
                quadro=_aulas_do_quadro(c,e,a,t,cid,docente)
                aulas=_agenda_janela(quadro,primeiro,int(numero['ano']),b,e,a,t,cid,
                                    semanas=semanas,calendario=cal,periodos=periodos,bimestre=bi)
                for aula in aulas:
                    dia=date.fromisoformat(aula['data'])
                    if dia in destinos:
                        destinos[dia].append((cid,aula['chave']))
        if any(not aulas for aulas in destinos.values()):
            return jsonify(ok=False,erro='Uma das datas não possui aula prevista para este professor.'),400
        # O SQLite usa transação: nenhum dia será salvo se qualquer célula
        # estiver bloqueada ou conflitar com os registros das disciplinas.
        atualizacoes=[]
        try:
            with b:
                for dia,aulas in destinos.items():
                    for cid,chave in aulas:
                        _intervalo_lancamento(b,e,a,chave,'frequencia',cfg,periodos)
                        registro=b.execute('''SELECT dados FROM registros WHERE escola=? AND ano=? AND turma=?
                                   AND componente=? AND tipo='frequencia' AND chave=?''',
                                   (e,a,t,cid,chave)).fetchone()
                        anterior=json.loads(registro['dados']) if registro else {}
                        if not isinstance(anterior,dict):
                            return jsonify(ok=False,erro='Há um registro inválido nessa data.'),409
                        final=anterior.copy()
                        for aid,valor in por_dia[dia].items():
                            antiga=anterior.get(aid,'')
                            if antiga not in ('',None,valor) and not autorizar:
                                return jsonify(ok=False,conflito=True,
                                  erro='Existem presenças diferentes em uma das disciplinas. Confirme a substituição.'),409
                            if valor:
                                final[aid]=valor
                            else:
                                final.pop(aid,None)
                        atualizacoes.append((cid,chave,final))
                for cid,chave,final in atualizacoes:
                    b.execute('''INSERT OR REPLACE INTO registros(escola,ano,turma,componente,tipo,chave,dados)
                                 VALUES (?,?,?,?,?,?,?)''',
                              (e,a,t,cid,'frequencia',chave,json.dumps(final,ensure_ascii=False)))
        except Exception:
            raise
    return jsonify(ok=True,alteradas=len(alteracoes),aulas=len(atualizacoes),datas=len(por_dia))


@bp.route('/api/frequencia-consolidada/previa', methods=['GET'])
def previa_frequencia_consolidada():
    """Confere as aulas e os vínculos sem gravar dados de frequência."""
    pessoa = _usuario()
    ctx = _contexto(pessoa)
    e,a,t,d = (ctx[k] for k in ('e','a','t','d'))
    if not all((e,a,t)):
        return jsonify(ok=False, erro='Selecione escola e turma.'),400
    try:
        dia = _validar_data(request.args.get('data_consolidada'))
        professor = int(request.args.get('professor_consolidada') or pessoa['id'])
    except (ValueError,TypeError):
        return jsonify(ok=False, erro='Informe data e professor válidos.'),400
    docentes={int(row['id']) for row in ctx['docentes_consolidados']}
    if (pessoa['cargo'] in PROFESSORES and professor!=pessoa['id']) or professor not in docentes:
        return jsonify(ok=False, erro='Professor não vinculado a esta turma.'),403
    with closing(beta()) as b:
        cfg,periodos=_config(b,e,a)
        cal=_calendario(b,e,a,cfg)
        bi=_bimestre_data(periodos,dia)
        if bi is None or str(bi)!=request.args.get('bimestre'):
            return jsonify(ok=False, erro='Escolha uma data do bimestre selecionado.'),400
        if cal['excecoes'].get(dia.isoformat(),{}).get('tipo')=='sem_aula':
            return jsonify(ok=False, erro='A data está marcada como sem aula no calendário.'),400
        with closing(fonte()) as c:
            numero=c.execute('SELECT ano FROM anos_letivos WHERE id=? AND escola_id=?',(a,e)).fetchone()
            if not numero or dia.year!=int(numero['ano']):
                return jsonify(ok=False, erro='A data não pertence ao ano letivo.'),400
            docente={'id':professor,'cargo':'Professor'}
            disciplinas=_componentes_autorizados(c,e,t,docente)
            aulas=[]
            for disciplina in disciplinas:
                quadro=_aulas_do_quadro(c,e,a,t,int(disciplina['id']),docente)
                agenda=_agenda_semana(quadro,dia,int(numero['ano']),b,e,a,t,int(disciplina['id']),cal,periodos,bi)
                for aula in agenda:
                    if aula['data']==dia.isoformat():
                        aulas.append(dict(disciplina=disciplina['nome'],periodo=aula['ordem'],
                                          inicio=aula.get('inicio',''),fim=aula.get('fim','')))
            if not aulas:
                return jsonify(ok=False,erro='Este professor não possui aulas geradas nessa data para a turma.'),400
    return jsonify(ok=True,aulas=sorted(aulas,key=lambda r:(r['periodo'],r['disciplina'])),
                   disciplinas=len({r['disciplina'] for r in aulas}))


@bp.route('/api/frequencia-consolidada', methods=['POST'])
def salvar_frequencia_consolidada():
    # Aplica presença diária às disciplinas que o MESMO professor lecionou na data.

    # Não replica para outros docentes, turmas ou dias; só grava na base experimental.
    # Requer confirmação explícita antes de substituir quaisquer registros existentes.
    pessoa = _usuario()
    ctx = _contexto(pessoa)
    e,a,t,d = (ctx[k] for k in ('e','a','t','d'))
    if not all((e,a,t)):
        abort(400, 'Selecione escola e turma.')
    dia = _validar_data(request.form.get('data_consolidada'))
    if len(request.form.get('valores_json','')) > 120000: abort(413)
    try:
        valores = json.loads(request.form.get('valores_json','{}'))
        professor_id = int(request.form.get('professor_consolidada') or pessoa['id'])
    except (ValueError,TypeError,json.JSONDecodeError): abort(400, 'Dados inválidos.')
    docentes = {int(row['id']) for row in ctx['docentes_consolidados']}
    if pessoa['cargo'] in PROFESSORES:
        if professor_id != pessoa['id']: abort(403)
    elif professor_id not in docentes:
        abort(403, 'Professor não vinculado à turma selecionada.')
    alunos = {str(row['id']) for row in ctx['alunos']}
    if not alunos:
        abort(400, 'Esta turma não possui estudantes matriculados.')
    if not isinstance(valores,dict) or set(valores)!=alunos:
        abort(400, 'Preencha a frequência de todos os estudantes da turma.')
    with closing(beta()) as b:
        cfg,periodos = _config(b,e,a)
        calendario = _calendario(b,e,a,cfg)
        bi = _bimestre_data(periodos,dia)
        if bi is None or str(bi) != request.form.get('bimestre'):
            abort(400,'Selecione uma data do bimestre atual.')
        if calendario['excecoes'].get(dia.isoformat(),{}).get('tipo')=='sem_aula':
            abort(400,'Data bloqueada no calendário letivo.')
        validos = {'P','F','J'} if cfg['permitir_justificada'] else {'P','F'}
        if any(v not in validos for v in valores.values()):
            abort(400, 'As marcações devem ser Presente, Falta ou Falta Justificada.')
        with closing(fonte()) as c:
            numero = c.execute('SELECT ano FROM anos_letivos WHERE id=? AND escola_id=?',(a,e)).fetchone()
            if not numero or dia.year!=int(numero['ano']): abort(400)
            docente = {'id':professor_id,'cargo':'Professor'}
            componentes = _componentes_autorizados(c,e,t,docente)
            aulas_destino = []
            for comp in componentes:
                quadro = _aulas_do_quadro(c,e,a,t,int(comp['id']),docente)
                # Um dia específico, sem gerar nem lançar aulas que não estejam previstas.
                agenda = _agenda_semana(quadro,dia, int(numero['ano']),b,e,a,t,int(comp['id']),
                                        calendario,periodos,bi)
                for aula in agenda:
                    if aula['data']==dia.isoformat():
                        aulas_destino.append((int(comp['id']),aula['chave']))
        if not aulas_destino:
            abort(400, 'Este professor não possui aulas geradas nessa data para a turma.')
        with b:
            # Valida o conjunto COMPLETO antes de escrever qualquer disciplina.
            mapas_finais = {}
            for comp,chave in aulas_destino:
                _intervalo_lancamento(b,e,a,chave,'frequencia',cfg,periodos)
                anterior = b.execute('''SELECT dados FROM registros WHERE escola=? AND ano=? AND turma=?
                                     AND componente=? AND tipo='frequencia' AND chave=?''',
                                     (e,a,t,comp,chave)).fetchone()
                originais = json.loads(anterior['dados']) if anterior else {}
                if not isinstance(originais,dict): abort(409,'Há um registro de frequência inválido nessa data.')
                if anterior and request.form.get('sobrescrever_consolidada')!='1':
                    if any(originais.get(aid) not in ('',None,valores[aid]) for aid in alunos):
                        abort(409, 'Já existem frequências diferentes nessa data. Marque a confirmação de substituição.')
                # Preserva os registros históricos de alunos que saíram da turma.
                mapas_finais[(comp,chave)] = dict(originais, **valores)
            for comp,chave in aulas_destino:
                b.execute('''INSERT OR REPLACE INTO registros(escola,ano,turma,componente,tipo,chave,dados)
                              VALUES (?,?,?,?,?,?,?)''',
                          (e,a,t,comp,'frequencia',chave,json.dumps(mapas_finais[(comp,chave)],ensure_ascii=False)))
    return redirect(url_for('diario_beta.index',escola=e,turma=t,tipo='frequencia',
                            modo_frequencia='consolidada',professor_consolidada=professor_id,
                            data_consolidada=dia.isoformat(),bimestre=bi,salvo=1,
                            consolidada=len(aulas_destino)))
