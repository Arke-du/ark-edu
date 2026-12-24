"""Diário de classe em implantação: consultas à escola em modo leitura e registros isolados.

Visibilidade baseada no cargo real e no vínculo de escola/turma/componente do usuário.
Nenhum caminho deste módulo grava no banco escolar principal.
"""
import json
import os
import secrets
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from flask import Blueprint, abort, current_app, redirect, render_template, request, session, url_for

bp = Blueprint('diario_beta', __name__, url_prefix='/diario-experimental')
CARGOS = {'Administrador Geral', 'Administrador da Instituição', 'Secretaria',
          'Coordenador', 'Professor', 'Professor Autônomo'}
GESTORES = {'Administrador Geral', 'Administrador da Instituição', 'Secretaria'}
PROFESSORES = {'Professor', 'Professor Autônomo'}
TIPOS = {'frequencia', 'conteudo', 'notas', 'situacao'}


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
        return {'id': int(usuario['id']), 'escola_id': usuario['escola_id'], 'cargo': cargo}


@bp.before_request
def proteger():
    _usuario()
    session.setdefault('portal_csrf', secrets.token_hex(32))
    if request.method == 'POST':
        token = str(request.form.get('csrf_token', ''))
        if not secrets.compare_digest(str(session['portal_csrf']), token):
            abort(403)


def _selecionar(rows, parametro):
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
    return ids[0] if ids else None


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
    sql = '''SELECT DISTINCT cc.id,cc.nome FROM componentes_curriculares cc
        WHERE cc.escola_id=? AND cc.ativo=1 AND (
          EXISTS (SELECT 1 FROM professor_vinculos pv WHERE pv.componente_id=cc.id AND pv.turma_id=?)
          OR EXISTS (SELECT 1 FROM professor_componentes pc WHERE pc.componente_id=cc.id AND pc.turma_id=? AND pc.escola_id=?)'''
    args = [e, t, t, e]
    if _tabela(c, 'horario_matriz'):
        sql += ' OR EXISTS (SELECT 1 FROM horario_matriz hm WHERE hm.componente_id=cc.id AND hm.turma_id=? AND hm.escola_id=? AND hm.aulas_semanais>0)'
        args += [t, e]
    sql += ')'
    if pessoa['cargo'] in PROFESSORES:
        sql += ''' AND (EXISTS (SELECT 1 FROM professor_vinculos pv WHERE pv.componente_id=cc.id AND pv.turma_id=? AND pv.professor_id=?)
                    OR EXISTS (SELECT 1 FROM professor_componentes pc WHERE pc.componente_id=cc.id AND pc.turma_id=? AND pc.professor_id=? AND pc.escola_id=?))'''
        args += [t, pessoa['id'], t, pessoa['id'], e]
    return c.execute(sql + ' ORDER BY cc.nome', args).fetchall()


def _contexto(pessoa):
    with closing(fonte()) as c:
        if pessoa['cargo'] == 'Administrador Geral':
            escolas = c.execute('SELECT id,nome_instituicao AS nome FROM escolas WHERE COALESCE(status,1)=1 ORDER BY nome').fetchall()
        else:
            # Restrição vinda do banco, não de um parâmetro ou escola_id da sessão.
            escolas = c.execute('SELECT id,nome_instituicao AS nome FROM escolas WHERE id=? AND COALESCE(status,1)=1', (pessoa['escola_id'],)).fetchall()
        e = _selecionar(escolas, 'escola')
        anos = c.execute('SELECT id,ano AS nome FROM anos_letivos WHERE escola_id=? ORDER BY ativo DESC,ano DESC', (e,)).fetchall() if e else []
        a = _selecionar(anos, 'ano')
        turmas = _turmas_autorizadas(c, e, a, pessoa) if a else []
        t = _selecionar(turmas, 'turma')
        comps = _componentes_autorizados(c, e, t, pessoa) if t else []
        d = _selecionar(comps, 'componente')
        alunos = c.execute('''SELECT DISTINCT al.id,al.nome FROM aluno_matriculas m
            JOIN alunos al ON al.id=m.aluno_id AND al.escola_id=m.escola_id
            WHERE m.escola_id=? AND m.ano_letivo_id=? AND m.turma_id=? ORDER BY al.nome''', (e, a, t)).fetchall() if d else []
        docentes = c.execute('''SELECT DISTINCT u.nome FROM usuarios u WHERE u.escola_id=?
            AND (EXISTS (SELECT 1 FROM professor_vinculos pv WHERE pv.professor_id=u.id AND pv.turma_id=? AND pv.componente_id=?)
              OR EXISTS (SELECT 1 FROM professor_componentes pc WHERE pc.professor_id=u.id AND pc.turma_id=? AND pc.componente_id=? AND pc.escola_id=?))
            ORDER BY u.nome''', (e, t, d, t, d, e)).fetchall() if d else []
    return {'escolas': escolas, 'anos': anos, 'turmas': turmas, 'comps': comps,
            'alunos': alunos, 'docentes': docentes, 'e': e, 'a': a, 't': t, 'd': d}


def _config(b, e, a):
    defaults = {'nota_maxima': 10, 'permitir_justificada': True, 'restringir_datas': False}
    row = b.execute('SELECT dados FROM configuracoes WHERE escola=? AND ano=?', (e, a)).fetchone()
    if row:
        defaults.update(json.loads(row['dados']))
    periodos = {i: {'inicio': '', 'fim': ''} for i in range(1, 5)}
    for r in b.execute('SELECT numero,inicio,fim FROM periodos WHERE escola=? AND ano=?', (e, a)):
        periodos[r['numero']] = {'inicio': r['inicio'] or '', 'fim': r['fim'] or ''}
    return defaults, periodos


def _validar_data(chave):
    try:
        return date.fromisoformat(chave)
    except (ValueError, TypeError):
        abort(400)


def _intervalo_lancamento(b, e, a, chave, tipo, config, periodos):
    if not config['restringir_datas']:
        return
    if tipo in ('frequencia', 'conteudo'):
        d = _validar_data(chave)
        if not any(p['inicio'] and p['fim'] and date.fromisoformat(p['inicio']) <= d <= date.fromisoformat(p['fim']) for p in periodos.values()):
            abort(400, 'Data fora dos bimestres configurados para lançamento.')
    else:
        p = periodos[int(chave)]
        if not p['inicio'] or not p['fim'] or not (date.fromisoformat(p['inicio']) <= date.today() <= date.fromisoformat(p['fim'])):
            abort(400, 'Bimestre fora do período permitido para lançamento.')


@bp.route('/', methods=['GET', 'POST'])
def index():
    pessoa = _usuario()
    ctx = _contexto(pessoa)
    e, a, t, d = (ctx[k] for k in ('e', 'a', 't', 'd'))
    tipo = request.values.get('tipo', 'frequencia')
    if tipo not in TIPOS or (tipo == 'situacao' and pessoa['cargo'] in PROFESSORES):
        abort(403)
    chave = request.values.get('chave', date.today().isoformat() if tipo in ('frequencia', 'conteudo') else '1')
    if tipo in ('frequencia', 'conteudo'):
        _validar_data(chave)
    elif chave not in ('1', '2', '3', '4'):
        abort(400)
    dados, config, periodos, progresso, total = {}, {}, {}, 0, len(ctx['alunos'])
    with closing(beta()) as b:
        if e and a:
            config, periodos = _config(b, e, a)
        if all((e, a, t, d)):
            item = b.execute('SELECT dados FROM registros WHERE escola=? AND ano=? AND turma=? AND componente=? AND tipo=? AND chave=?',
                             (e, a, t, d, tipo, chave)).fetchone()
            if item:
                dados = json.loads(item['dados'])
            if tipo == 'notas':
                progresso = sum(bool(str(dados.get(str(al['id']), '')).strip()) for al in ctx['alunos'])
            elif tipo in ('frequencia', 'situacao'):
                progresso = sum(bool(dados.get(str(al['id']), '')) for al in ctx['alunos'])
            else:
                progresso = int(bool(dados.get('texto', '').strip()))
                total = 1
    if request.method == 'POST':
        if not all((e, a, t, d)):
            abort(400)
        acao = request.form.get('acao', 'salvar')
        if acao == 'limpar':
            if pessoa['cargo'] not in GESTORES or request.form.get('confirmar') != 'LIMPAR':
                abort(403)
            with closing(beta()) as b, b:
                b.execute('DELETE FROM registros WHERE escola=?', (e,))
        elif acao == 'salvar':
            with closing(beta()) as b, b:
                _intervalo_lancamento(b, e, a, chave, tipo, config, periodos)
                if tipo == 'conteudo':
                    dados = {'texto': request.form.get('texto', '')[:20000]}
                else:
                    dados = {}
                    for aluno in ctx['alunos']:
                        v = request.form.get('aluno_' + str(aluno['id']), '').strip()
                        if tipo == 'frequencia' and (v not in ('', 'P', 'F', 'J') or (v == 'J' and not config['permitir_justificada'])):
                            abort(400)
                        if tipo == 'situacao' and v not in ('', 'Cursando', 'Aprovado', 'Reprovado', 'Concluído', 'Transferido'):
                            abort(400)
                        if tipo == 'notas' and v:
                            try:
                                nota = float(v.replace(',', '.'))
                                if not 0 <= nota <= float(config['nota_maxima']):
                                    raise ValueError()
                            except ValueError:
                                abort(400, 'Nota fora da escala configurada.')
                            v = str(nota)
                        dados[str(aluno['id'])] = v
                b.execute('INSERT OR REPLACE INTO registros VALUES (?,?,?,?,?,?,?)',
                          (e, a, t, d, tipo, chave, json.dumps(dados, ensure_ascii=False)))
        else:
            abort(400)
        return redirect(url_for('diario_beta.index', escola=e, ano=a, turma=t, componente=d, tipo=tipo, chave=chave, salvo=1))
    return render_template('diario_beta.html', **ctx, tipo=tipo, chave=chave, dados=dados,
                           config=config, periodos=periodos, progresso=progresso, total=total, pessoa=pessoa)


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
        e = _selecionar(escolas, 'escola')
        anos = c.execute('SELECT id,ano AS nome FROM anos_letivos WHERE escola_id=? ORDER BY ano DESC', (e,)).fetchall() if e else []
        a = _selecionar(anos, 'ano')
    with closing(beta()) as b:
        cfg, periodos = _config(b, e, a) if e and a else ({}, {})
    if request.method == 'POST':
        if not e or not a:
            abort(400)
        try:
            nota_maxima = float(request.form.get('nota_maxima', '10').replace(',', '.'))
            if not 1 <= nota_maxima <= 100:
                raise ValueError
            novos = {}
            ultimo_fim = None
            for n in range(1, 5):
                inicio, fim = request.form.get(f'inicio_{n}', ''), request.form.get(f'fim_{n}', '')
                if bool(inicio) != bool(fim):
                    raise ValueError('Preencha início e fim de cada bimestre.')
                if inicio:
                    di, df = _validar_data(inicio), _validar_data(fim)
                    if di > df or (ultimo_fim and di <= ultimo_fim):
                        raise ValueError('Os bimestres precisam ter datas crescentes e sem sobreposição.')
                    ultimo_fim = df
                novos[n] = (inicio or None, fim or None)
        except ValueError as err:
            abort(400, str(err))
        cfg = {'nota_maxima': nota_maxima, 'permitir_justificada': request.form.get('permitir_justificada') == 'on',
               'restringir_datas': request.form.get('restringir_datas') == 'on'}
        if cfg['restringir_datas'] and not any(v[0] and v[1] for v in novos.values()):
            abort(400, 'Cadastre pelo menos um bimestre antes de restringir as datas.')
        with closing(beta()) as b, b:
            b.execute('INSERT OR REPLACE INTO configuracoes VALUES (?,?,?)', (e, a, json.dumps(cfg)))
            for numero, (inicio, fim) in novos.items():
                b.execute('INSERT OR REPLACE INTO periodos VALUES (?,?,?,?,?)', (e, a, numero, inicio, fim))
        return redirect(url_for('diario_beta.configuracoes', escola=e, ano=a, salvo=1))
    return render_template('diario_config.html', escolas=escolas, anos=anos, e=e, a=a,
                           config=cfg, periodos=periodos, pessoa=pessoa)
