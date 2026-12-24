"""Módulo Horários v1 refeito sem dependências do módulo anterior."""
import sqlite3
import secrets
from collections import defaultdict
from horarios_integracao_v8 import turmas_ativas, preencher_matriz_institucional
from matriz_em_lote import turmas_ano_ativo, listar_componentes, mapa_cargas, aplicar_matriz
from flask import Blueprint, session, request, redirect, url_for, render_template, flash, jsonify, abort

bp = Blueprint('horarios_novo', __name__, url_prefix='/horarios')
_connect = None

def init_horarios(app, conectar):
    global _connect
    _connect = conectar
    app.register_blueprint(bp)

def db():
    con = _connect(); con.row_factory = sqlite3.Row
    con.executescript('''
    CREATE TABLE IF NOT EXISTS horario_periodos (
      id INTEGER PRIMARY KEY AUTOINCREMENT, escola_id INTEGER NOT NULL, turno TEXT NOT NULL,
      dia INTEGER NOT NULL, ordem INTEGER NOT NULL, inicio TEXT NOT NULL, fim TEXT NOT NULL,
      tipo TEXT NOT NULL DEFAULT 'aula', UNIQUE(escola_id,turno,dia,ordem));
    CREATE TABLE IF NOT EXISTS horario_matriz (
      escola_id INTEGER NOT NULL, turma_id INTEGER NOT NULL, componente_id INTEGER NOT NULL,
      aulas_semanais INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY(escola_id,turma_id,componente_id));
    ''')
    # A coluna periodo_id não pode ser globalmente UNIQUE: cada período atende várias turmas.
    # Em bancos novos e antigos, usamos tabela corrigida separada para evitar migração destrutiva.
    con.execute('''CREATE TABLE IF NOT EXISTS horario_grade (
       escola_id INTEGER NOT NULL, turma_id INTEGER NOT NULL, periodo_id INTEGER NOT NULL,
       componente_id INTEGER NOT NULL, professor_id INTEGER NOT NULL,
       PRIMARY KEY(escola_id,turma_id,periodo_id))''')
    return con

def scope(con, escola_param=None):
    uid = session.get('usuario_id'); cargo = (session.get('usuario_cargo') or '').strip()
    if not uid: abort(401)
    if cargo == 'Administrador Geral':
        escola = escola_param or session.get('escola_id')
        if not escola: return None, cargo
    else:
        row = con.execute('SELECT escola_id FROM usuarios WHERE id=?', (uid,)).fetchone()
        escola = row['escola_id'] if row else None
    if not escola: abort(403)
    return int(escola), cargo

def editable(cargo):
    return cargo in ('Administrador Geral','Administrador da Instituição','Coordenador','Professor Autônomo')

def professor_only(cargo):
    return cargo == 'Professor'

def validar_csrf():
    token = session.get('portal_csrf', '')
    if not token or not secrets.compare_digest(str(token), request.form.get('csrf_token', '')):
        abort(403)


def turnos(con, escola):
    nomes = {r['turno'] for r in con.execute('SELECT DISTINCT turno FROM turmas WHERE escola_id=?', (escola,)) if r['turno']}
    nomes.update(r['turno'] for r in con.execute('SELECT DISTINCT turno FROM horario_periodos WHERE escola_id=?', (escola,)))
    padrao = ('Matutino', 'Vespertino', 'Noturno', 'Integral')
    return sorted(nomes, key=lambda v: (padrao.index(v) if v in padrao else 10, v))


def turmas(con, escola, cargo):
    if professor_only(cargo):
        autorizadas = con.execute('''SELECT DISTINCT t.* FROM turmas t JOIN professor_vinculos pv ON pv.turma_id=t.id
            WHERE t.escola_id=? AND pv.professor_id=? ORDER BY t.nome''', (escola, session['usuario_id'])).fetchall()
    else:
        autorizadas = con.execute('SELECT * FROM turmas WHERE escola_id=? ORDER BY nome', (escola,)).fetchall()
    return turmas_ativas(con, escola, autorizadas)


def nome_turma(t):
    return t['nome']


def _configurar_turno(con, escola):
    from datetime import datetime, timedelta
    turno = (request.form.get('turno') or '').strip()
    if turno not in ('Matutino', 'Vespertino', 'Noturno', 'Integral') and turno not in turnos(con, escola):
        raise ValueError('Escolha um turno permitido para esta instituição.')
    try:
        aulas = int(request.form.get('aulas', 5))
        duracao = int(request.form.get('duracao', 50))
        intervalo = int(request.form.get('intervalo', 15))
        apos = int(request.form.get('apos', 3))
        base = datetime.strptime(request.form.get('inicio', '07:00'), '%H:%M')
    except (TypeError, ValueError):
        raise ValueError('Confira os horários e as durações informadas.')
    if not (1 <= aulas <= 12 and 20 <= duracao <= 120 and 0 <= intervalo <= 90 and 0 <= apos <= aulas):
        raise ValueError('A quantidade de aulas, duração ou intervalo está fora dos limites.')
    for dia in range(1, 6):
        ocupadas = con.execute('''SELECT COUNT(*) n FROM horario_grade g
            JOIN horario_periodos p ON p.id=g.periodo_id
            WHERE g.escola_id=? AND p.turno=? AND p.dia=?''', (escola, turno, dia)).fetchone()['n']
        if ocupadas:
            raise ValueError('O turno já possui aulas distribuídas; remova-as antes de modificar seus períodos.')
    for dia in range(1, 6):
        con.execute('DELETE FROM horario_periodos WHERE escola_id=? AND turno=? AND dia=?', (escola, turno, dia))
        atual = base
        ordem = 1
        for i in range(1, aulas + 1):
            fim = atual + timedelta(minutes=duracao)
            if fim.date() != atual.date():
                raise ValueError('Os períodos não podem ultrapassar a meia-noite.')
            con.execute('''INSERT INTO horario_periodos(escola_id,turno,dia,ordem,inicio,fim,tipo)
              VALUES(?,?,?,?,?,?,?)''', (escola, turno, dia, ordem, atual.strftime('%H:%M'), fim.strftime('%H:%M'), 'aula'))
            atual, ordem = fim, ordem + 1
            if i == apos and intervalo:
                fim = atual + timedelta(minutes=intervalo)
                if fim.date() != atual.date():
                    raise ValueError('O intervalo não pode ultrapassar a meia-noite.')
                con.execute('''INSERT INTO horario_periodos(escola_id,turno,dia,ordem,inicio,fim,tipo)
                  VALUES(?,?,?,?,?,?,?)''', (escola, turno, dia, ordem, atual.strftime('%H:%M'), fim.strftime('%H:%M'), 'intervalo'))
                atual, ordem = fim, ordem + 1


@bp.route('/', methods=['GET', 'POST'])
def index():
    con = db()
    try:
        escola, cargo = scope(con, request.values.get('escola_id'))
        if escola is None:
            escolas = con.execute('SELECT id,nome_instituicao FROM escolas ORDER BY nome_instituicao').fetchall()
            return render_template('horarios_novo/escolher.html', escolas=escolas)
        session.setdefault('portal_csrf', secrets.token_hex(32))
        if request.method == 'POST':
            if not editable(cargo): abort(403)
            validar_csrf()
            con.execute('BEGIN IMMEDIATE')
            try:
                _configurar_turno(con, escola)
                con.commit()
                flash('Períodos do turno salvos com sucesso.', 'sucesso')
            except ValueError as exc:
                con.rollback()
                flash(str(exc), 'erro')
            return redirect(url_for('.index', escola_id=escola))
        periodo_rows = [dict(r) for r in con.execute('''SELECT * FROM horario_periodos
              WHERE escola_id=? AND dia=1 ORDER BY turno,ordem''', (escola,))]
        todos_turnos = turnos(con, escola)
        # A aba Horários abre diretamente a grade, como um planejador de
        # horários, quando já existem períodos e turmas do ano ativo.
        # A tela anterior continua disponível em ?configurar=1.
        if request.args.get('configurar') != '1' and periodo_rows:
            turno_edicao = next((t for t in todos_turnos
                                if any(p['turno'] == t for p in periodo_rows)
                                and any(aluno['turno'] == t for aluno in turmas(con, escola, cargo))), None)
            if turno_edicao:
                return redirect(url_for('.editor', escola_id=escola, turno=turno_edicao))
        grade_ocupada = {r['turno']: r['n'] for r in con.execute('''SELECT p.turno,COUNT(*) n
             FROM horario_grade g JOIN horario_periodos p ON p.id=g.periodo_id
             WHERE g.escola_id=? GROUP BY p.turno''', (escola,))}
        turmas_lista = turmas(con, escola, cargo)
        cargas = con.execute('''SELECT COUNT(*) n FROM horario_matriz WHERE escola_id=? AND aulas_semanais>0''', (escola,)).fetchone()['n']
        return render_template('horarios_novo/index.html', escola=escola, cargo=cargo,
            editavel=editable(cargo), pode_excluir=cargo in ('Administrador Geral', 'Administrador da Instituição'),
            turnos=todos_turnos, periodos=periodo_rows, turmas=turmas_lista,
            cargas=cargas, grade_ocupada=grade_ocupada,
            turnos_configurados=[r['turno'] for r in con.execute(
                'SELECT DISTINCT turno FROM horario_periodos WHERE escola_id=? ORDER BY turno', (escola,))])
    finally:
        con.close()


@bp.route('/turnos/excluir', methods=['POST'])
def excluir_turno():
    con = db()
    try:
        escola, cargo = scope(con, request.form.get('escola_id'))
        if cargo not in ('Administrador Geral', 'Administrador da Instituição'):
            abort(403)
        validar_csrf()
        if (request.form.get('confirmacao') or '').strip().upper() != 'EXCLUIR':
            abort(400)
        con.execute('BEGIN IMMEDIATE')
        turno = (request.form.get('turno') or '').strip()
        if not turno or not con.execute('SELECT 1 FROM horario_periodos WHERE escola_id=? AND turno=?', (escola, turno)).fetchone():
            abort(404)
        ocupado = con.execute('''SELECT COUNT(*) n FROM horario_grade g JOIN horario_periodos p ON p.id=g.periodo_id
                                     WHERE g.escola_id=? AND p.escola_id=? AND p.turno=?''', (escola, escola, turno)).fetchone()['n']
        if ocupado:
            flash('Este turno contém aulas no horário. Remova as alocações antes de excluir a configuração.', 'erro')
            return redirect(url_for('.index', escola_id=escola, configurar=1))
        con.execute('DELETE FROM horario_periodos WHERE escola_id=? AND turno=?', (escola, turno))
        con.commit()
        flash('Configuração de horários do turno excluída. As turmas permanecem cadastradas.', 'sucesso')
        return redirect(url_for('.index', escola_id=escola, configurar=1))
    finally:
        con.close()

@bp.route('/matriz',methods=['GET','POST'])
def matriz():
    con = db()
    try:
        escola, cargo = scope(con, request.values.get('escola_id'))
        if escola is None:
            return redirect(url_for('.index'))
        if not editable(cargo):
            abort(403)
        lista = turmas_ano_ativo(con, escola, turmas(con, escola, cargo))
        ids = {int(t['id']) for t in lista}
        turma_id = request.values.get('turma_id', type=int)
        if turma_id not in ids:
            turma_id = next(iter(sorted(ids)), None)
        todos_componentes = listar_componentes(con, escola)
        if request.method == 'POST':
            token = session.setdefault('portal_csrf', secrets.token_hex(32))
            if not secrets.compare_digest(str(token), request.form.get('csrf_token', '')):
                abort(403)
            if not lista:
                flash('Não há turmas do ano letivo ativo para configurar.', 'erro')
                return redirect(url_for('.matriz', escola_id=escola))
            modo = request.form.get('modo', 'lote')
            try:
                if modo == 'individual':
                    tid = request.form.get('turma_id', type=int)
                    cid = request.form.get('componente_id', type=int)
                    qtd = request.form.get('aulas_semanais', '').strip()
                    if tid not in ids or cid is None or not qtd:
                        raise ValueError('Selecione uma turma, um componente e a carga semanal.')
                    resultado = aplicar_matriz(con, escola, lista, [tid], {cid: qtd}, 'substituir')
                    turma_id = tid
                elif modo == 'lote':
                    selecionadas = request.form.getlist('turma_ids')
                    cargas = {}
                    for c in todos_componentes:
                        valor = request.form.get(f'carga_{c["id"]}', '').strip()
                        if valor != '':
                            cargas[c['id']] = valor
                    resultado = aplicar_matriz(
                        con, escola, lista, selecionadas, cargas,
                        request.form.get('politica', 'vazias'))
                else:
                    raise ValueError('Modo de configuração inválido.')
                con.commit()
            except ValueError as exc:
                con.rollback()
                flash(str(exc), 'erro')
                return redirect(url_for('.matriz', escola_id=escola, turma_id=turma_id, **({'individual': 1} if modo == 'individual' else {})))
            flash(f'Matriz atualizada: {resultado["gravadas"]} carga(s) salva(s); '
                  f'{resultado["preservadas"]} configuração(ões) anterior(es) preservada(s).', 'sucesso')
            return redirect(url_for('.matriz', escola_id=escola, turma_id=turma_id, **({'individual': 1} if modo == 'individual' else {})))
        session.setdefault('portal_csrf', secrets.token_hex(32))
        cargas = mapa_cargas(con, escola, ids)
        registros = []
        for c in todos_componentes:
            d = dict(c)
            d['aulas'] = cargas.get(f'{turma_id}:{c["id"]}', 0)
            registros.append(d)
        return render_template('horarios_novo/matriz.html',
            escola=escola, turmas=lista, turma_id=turma_id,
            componentes=registros, cargas=cargas)
    finally:
        con.close()

@bp.route('/editor')
def editor():
    con = db()
    try:
        escola, cargo = scope(con, request.args.get('escola_id'))
        if escola is None: return redirect(url_for('.index'))
        session.setdefault('portal_csrf', secrets.token_hex(32))
        turnos_disponiveis = turnos(con, escola)
        turno = request.args.get('turno') or (turnos_disponiveis or [''])[0]
        if turno not in turnos_disponiveis: abort(404)
        lista = turmas(con, escola, cargo)
        if editable(cargo):
            preencher_matriz_institucional(con, escola, lista)
            con.commit()
        grade = con.execute('''SELECT * FROM horario_periodos WHERE escola_id=? AND turno=? ORDER BY dia,ordem''', (escola, turno)).fetchall()
        ts = [dict(t, rotulo=nome_turma(t)) for t in lista if t['turno'] == turno]
        ids = {t['id'] for t in ts}
        vinculados = [dict(v) for v in con.execute('''SELECT DISTINCT pv.professor_id,pv.turma_id,pv.componente_id,
            u.nome AS professor,c.nome AS componente FROM professor_vinculos pv
            JOIN usuarios u ON u.id=pv.professor_id JOIN componentes_curriculares c ON c.id=pv.componente_id
            JOIN turmas t ON t.id=pv.turma_id
            WHERE t.escola_id=? AND t.turno=? AND c.escola_id=? AND c.ativo=1
            ORDER BY c.nome,u.nome''', (escola, turno, escola)) if v['turma_id'] in ids]
        if professor_only(cargo):
            vinculados = [v for v in vinculados if v['professor_id'] == session['usuario_id']]
        matriz = [dict(m) for m in con.execute('''SELECT m.turma_id,m.componente_id,m.aulas_semanais,c.nome AS componente
             FROM horario_matriz m JOIN componentes_curriculares c ON c.id=m.componente_id
             WHERE m.escola_id=? AND c.escola_id=? AND c.ativo=1''', (escola, escola)) if m['turma_id'] in ids]
        if not professor_only(cargo):
            # A montagem pode começar antes do vínculo com o professor.
            tem_vinculo = {(v['turma_id'], v['componente_id']) for v in vinculados}
            for m in matriz:
                if m['aulas_semanais'] > 0 and (m['turma_id'], m['componente_id']) not in tem_vinculo:
                    vinculados.append(dict(turma_id=m['turma_id'], componente_id=m['componente_id'],
                                           professor_id=0, professor='A definir', componente=m['componente']))
        aloc = [dict(a) for a in con.execute('''SELECT g.*,p.dia,p.ordem,c.nome AS componente,
               COALESCE(u.nome,'A definir') AS professor FROM horario_grade g
               JOIN horario_periodos p ON p.id=g.periodo_id
               JOIN componentes_curriculares c ON c.id=g.componente_id
               LEFT JOIN usuarios u ON u.id=g.professor_id
               WHERE g.escola_id=? AND p.escola_id=? AND p.turno=?''', (escola, escola, turno)) if a['turma_id'] in ids]
        if professor_only(cargo): aloc = [a for a in aloc if a['professor_id'] == session['usuario_id']]
        return render_template('horarios_novo/editor.html', escola=escola, cargo=cargo,
            editavel=editable(cargo), turno=turno, turnos=turnos_disponiveis,
            turmas=ts, periodos=[dict(p) for p in grade], vinculos=vinculados,
            matriz=matriz, alocacoes=aloc)
    finally: con.close()


def _validar_alocacao(con, escola, tid, pid, cid, uid):
    periodo = con.execute('''SELECT * FROM horario_periodos WHERE id=? AND escola_id=? AND tipo='aula' ''', (pid, escola)).fetchone()
    turma = con.execute('SELECT * FROM turmas WHERE id=? AND escola_id=?', (tid, escola)).fetchone()
    if not periodo or not turma or turma['turno'] != periodo['turno']:
        raise ValueError('Turma ou período inválido.')
    if turma['id'] not in {t['id'] for t in turmas_ativas(con, escola)}:
        raise ValueError('A turma não pertence ao ano letivo ativo.')
    if uid:
        vinculo = con.execute('''SELECT 1 FROM professor_vinculos pv
             JOIN componentes_curriculares c ON c.id=pv.componente_id
             WHERE pv.professor_id=? AND pv.turma_id=? AND pv.componente_id=? AND c.escola_id=? AND c.ativo=1''',
             (uid, tid, cid, escola)).fetchone()
        if not vinculo: raise ValueError('Professor sem vínculo com esta turma e disciplina.')
    carga = con.execute('''SELECT aulas_semanais FROM horario_matriz
             WHERE escola_id=? AND turma_id=? AND componente_id=?''', (escola, tid, cid)).fetchone()
    if not carga or carga['aulas_semanais'] <= 0:
        raise ValueError('Configure a carga semanal deste componente na matriz curricular.')
    ocupadas = con.execute('''SELECT COUNT(*) n FROM horario_grade
             WHERE escola_id=? AND turma_id=? AND componente_id=? AND periodo_id<>?''',
             (escola, tid, cid, pid)).fetchone()['n']
    if ocupadas >= carga['aulas_semanais']:
        raise ValueError('A carga semanal deste componente já está preenchida.')
    if uid:
        # Mesmo professor não pode ser alocado simultaneamente em turmas distintas,
        # mesmo quando compartilham o ID do período, e em turnos sobrepostos.
        conflito = con.execute('''SELECT 1 FROM horario_grade g JOIN horario_periodos p ON p.id=g.periodo_id
            WHERE g.professor_id=? AND p.dia=? AND p.inicio<? AND p.fim>?
            AND NOT (g.escola_id=? AND g.turma_id=? AND g.periodo_id=?) LIMIT 1''',
            (uid, periodo['dia'], periodo['fim'], periodo['inicio'], escola, tid, pid)).fetchone()
        if conflito: raise ValueError('O professor já possui outra aula nesse horário.')
    return periodo


@bp.route('/alocar', methods=['POST'])
def alocar():
    con = db()
    try:
        escola, cargo = scope(con, request.form.get('escola_id'))
        if not editable(cargo): abort(403)
        validar_csrf()
        con.execute('BEGIN IMMEDIATE')
        tid = request.form.get('turma_id', type=int)
        pid = request.form.get('periodo_id', type=int)
        cid = request.form.get('componente_id', type=int)
        uid = request.form.get('professor_id', default=0, type=int)
        if not tid or not pid: return jsonify(erro='Dados incompletos.'), 400
        atual = con.execute('SELECT 1 FROM horario_grade WHERE escola_id=? AND turma_id=? AND periodo_id=?',
                            (escola, tid, pid)).fetchone()
        if not cid:
            if not atual: return jsonify(erro='Não existe aula nessa posição.'), 404
            # Reforça o escopo mesmo nas exclusões de células.
            periodo = con.execute('SELECT * FROM horario_periodos WHERE escola_id=? AND id=?', (escola, pid)).fetchone()
            turma = con.execute('SELECT * FROM turmas WHERE escola_id=? AND id=?', (escola, tid)).fetchone()
            if not periodo or not turma or turma['turno'] != periodo['turno'] or turma['id'] not in {t['id'] for t in turmas_ativas(con, escola)}:
                return jsonify(erro='Turma ou período inválido.'), 400
            if request.form.get('confirmacao', '').strip().upper() != 'EXCLUIR':
                return jsonify(erro='Digite EXCLUIR para remover a aula.'), 400
            con.execute('DELETE FROM horario_grade WHERE escola_id=? AND turma_id=? AND periodo_id=?', (escola, tid, pid))
            con.commit()
            return jsonify(ok=True)
        try:
            _validar_alocacao(con, escola, tid, pid, cid, uid or 0)
        except ValueError as exc:
            return jsonify(erro=str(exc)), 409
        con.execute('''INSERT INTO horario_grade(escola_id,turma_id,periodo_id,componente_id,professor_id)
             VALUES(?,?,?,?,?) ON CONFLICT(escola_id,turma_id,periodo_id)
             DO UPDATE SET componente_id=excluded.componente_id,professor_id=excluded.professor_id''',
             (escola, tid, pid, cid, uid or 0))
        con.commit()
        return jsonify(ok=True)
    finally: con.close()


@bp.route('/gerar-assistido', methods=['POST'])
def gerar_assistido():
    # Distribuição gulosa não destrutiva; não é solucionador completo de restrições.
    con = db()
    try:
        escola, cargo = scope(con, request.form.get('escola_id'))
        if not editable(cargo): abort(403)
        validar_csrf()
        con.execute('BEGIN IMMEDIATE')
        turno = (request.form.get('turno') or '').strip()
        if turno not in turnos(con, escola): abort(400)
        lista = [t for t in turmas(con, escola, cargo) if t['turno'] == turno]
        preencher_matriz_institucional(con, escola, lista)
        periodos = [dict(p) for p in con.execute('''SELECT * FROM horario_periodos
            WHERE escola_id=? AND turno=? AND tipo='aula' ORDER BY dia,ordem''', (escola, turno))]
        if not periodos or not lista:
            return jsonify(erro='Configure os períodos e cadastre as turmas deste turno antes de gerar.'), 400
        adicionadas = 0
        pendentes = 0
        for turma in lista:
            tid = turma['id']
            componentes = con.execute('''SELECT c.id,c.nome,m.aulas_semanais FROM horario_matriz m
                JOIN componentes_curriculares c ON c.id=m.componente_id
                WHERE m.escola_id=? AND m.turma_id=? AND m.aulas_semanais>0 AND c.ativo=1
                ORDER BY m.aulas_semanais DESC,c.nome''', (escola, tid)).fetchall()
            for c in componentes:
                cid = c['id']
                usados = con.execute('''SELECT COUNT(*) n FROM horario_grade WHERE escola_id=? AND turma_id=? AND componente_id=?''',
                     (escola, tid, cid)).fetchone()['n']
                faltam = max(0, c['aulas_semanais'] - usados)
                vinculo = con.execute('''SELECT pv.professor_id FROM professor_vinculos pv JOIN usuarios u ON u.id=pv.professor_id
                    WHERE pv.turma_id=? AND pv.componente_id=? AND u.ativo=1 ORDER BY u.nome LIMIT 1''',
                    (tid, cid)).fetchone()
                uid = vinculo['professor_id'] if vinculo else 0
                for _ in range(faltam):
                    usados_dia = {r['dia']:r['n'] for r in con.execute('''SELECT p.dia,COUNT(*) n FROM horario_grade g
                        JOIN horario_periodos p ON p.id=g.periodo_id
                        WHERE g.escola_id=? AND g.turma_id=? AND g.componente_id=? GROUP BY p.dia''',
                        (escola, tid, cid))}
                    candidatos = sorted(periodos, key=lambda p:(usados_dia.get(p['dia'], 0), p['ordem'], p['dia']))
                    alocado = False
                    for p in candidatos:
                        if con.execute('SELECT 1 FROM horario_grade WHERE escola_id=? AND turma_id=? AND periodo_id=?',
                                       (escola, tid, p['id'])).fetchone(): continue
                        try:
                            _validar_alocacao(con, escola, tid, p['id'], cid, uid)
                        except ValueError:
                            continue
                        con.execute('''INSERT INTO horario_grade(escola_id,turma_id,periodo_id,componente_id,professor_id)
                                  VALUES (?,?,?,?,?)''', (escola, tid, p['id'], cid, uid))
                        adicionadas += 1
                        alocado = True
                        break
                    if not alocado: pendentes += 1
        con.commit()
        return jsonify(ok=True, adicionadas=adicionadas, pendentes=pendentes,
                       aviso='Sugestão assistida: não altera aulas anteriores e não garante uma grade ótima.')
    finally: con.close()

@bp.route('/mover-aula', methods=['POST'])
def mover_aula():
    """Move uma aula entre períodos livres da mesma turma em transação única.

    A grade completa continua como fonte de verdade; não executa exclusão e
    alocação em chamadas independentes, evitando perder a aula se houver erro.
    """
    con = db()
    try:
        escola, cargo = scope(con, request.form.get('escola_id'))
        if not editable(cargo):
            abort(403)
        validar_csrf()
        tid = request.form.get('turma_id', type=int)
        origem = request.form.get('origem_periodo_id', type=int)
        destino = request.form.get('destino_periodo_id', type=int)
        if not tid or not origem or not destino or origem == destino:
            return jsonify(erro='Informe uma aula de origem e outro período de destino.'), 400
        con.execute('BEGIN IMMEDIATE')
        aula = con.execute('''SELECT componente_id, professor_id FROM horario_grade
            WHERE escola_id=? AND turma_id=? AND periodo_id=?''',
            (escola, tid, origem)).fetchone()
        if aula is None:
            return jsonify(erro='A aula de origem não foi encontrada.'), 404
        if con.execute('''SELECT 1 FROM horario_grade
            WHERE escola_id=? AND turma_id=? AND periodo_id=?''',
            (escola, tid, destino)).fetchone():
            return jsonify(erro='O horário de destino já está ocupado.'), 409
        # Ambos os períodos precisam pertencer à mesma escola e turno.
        parametros = (escola, origem, destino)
        turnos = con.execute('''SELECT DISTINCT turno FROM horario_periodos
            WHERE escola_id=? AND id IN (?,?) AND tipo='aula' ''', parametros).fetchall()
        quantos = con.execute('''SELECT COUNT(*) n FROM horario_periodos
            WHERE escola_id=? AND id IN (?,?) AND tipo='aula' ''', parametros).fetchone()['n']
        if quantos != 2 or len(turnos) != 1:
            return jsonify(erro='A aula deve permanecer no mesmo turno.'), 400
        # Exclusão temporária na transação: carga máxima e conflitos passam a
        # considerar a posição de destino, e um erro desfaz toda a operação.
        con.execute('''DELETE FROM horario_grade
            WHERE escola_id=? AND turma_id=? AND periodo_id=?''', (escola, tid, origem))
        try:
            _validar_alocacao(con, escola, tid, destino,
                int(aula['componente_id']), int(aula['professor_id'] or 0))
        except ValueError as exc:
            con.rollback()
            return jsonify(erro=str(exc)), 409
        con.execute('''INSERT INTO horario_grade
            (escola_id,turma_id,periodo_id,componente_id,professor_id)
            VALUES (?,?,?,?,?)''',
            (escola, tid, destino, aula['componente_id'], aula['professor_id']))
        con.commit()
        return jsonify(ok=True)
    finally:
        con.close()
