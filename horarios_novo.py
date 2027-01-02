"""Módulo Horários v1 refeito sem dependências do módulo anterior."""
import sqlite3
from gestao_matriculas import nome_completo_turma
import secrets
import random
import json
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
    con.execute("""CREATE TABLE IF NOT EXISTS horario_disponibilidade (
        escola_id INTEGER NOT NULL, professor_id INTEGER NOT NULL, periodo_id INTEGER NOT NULL,
        estado INTEGER NOT NULL CHECK(estado IN (1,2)), PRIMARY KEY(escola_id,professor_id,periodo_id))""")
    if not any(r[1] == "bloqueada" for r in con.execute("PRAGMA table_info(horario_grade)")):
        con.execute("ALTER TABLE horario_grade ADD COLUMN bloqueada INTEGER NOT NULL DEFAULT 0")
        con.commit()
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
    return nome_completo_turma(t['ano'], t['nome'])


def _montar_periodos_turno(inicio, aulas, duracao, apos, intervalo):
    # Monta quadro canônico com ordem estável em todos os dias.
    from datetime import datetime, timedelta
    atual = datetime.strptime(inicio, '%H:%M')
    grade = []
    for numero in range(1, aulas + 1):
        fim = atual + timedelta(minutes=duracao)
        if fim.date() != atual.date():
            raise ValueError('Os períodos não podem ultrapassar a meia-noite.')
        grade.append((len(grade) + 1, atual.strftime('%H:%M'), fim.strftime('%H:%M'), 'aula'))
        atual = fim
        if numero == apos and intervalo:
            fim = atual + timedelta(minutes=intervalo)
            if fim.date() != atual.date():
                raise ValueError('O intervalo não pode ultrapassar a meia-noite.')
            grade.append((len(grade) + 1, atual.strftime('%H:%M'), fim.strftime('%H:%M'), 'intervalo'))
            atual = fim
    return grade


def _configurar_turno(con, escola):
    turno = (request.form.get('turno') or '').strip()
    if turno not in ('Matutino', 'Vespertino', 'Noturno', 'Integral') and turno not in turnos(con, escola):
        raise ValueError('Escolha um turno permitido para esta instituição.')
    try:
        aulas = int(request.form.get('aulas', 5))
        duracao = int(request.form.get('duracao', 50))
        intervalo = int(request.form.get('intervalo', 15))
        apos = int(request.form.get('apos', 3))
        inicio = request.form.get('inicio', '07:00')
    except (TypeError, ValueError):
        raise ValueError('Confira os horários e as durações informadas.')
    if not (1 <= aulas <= 12 and 20 <= duracao <= 120 and 0 <= intervalo <= 90 and 0 <= apos <= aulas):
        raise ValueError('A quantidade de aulas, duração ou intervalo está fora dos limites.')
    try:
        novos = _montar_periodos_turno(inicio, aulas, duracao, apos, intervalo)
    except (TypeError, ValueError) as exc:
        raise ValueError('Confira o início do turno (HH:MM).') from exc
    for dia in range(1, 6):
        atuais = [dict(r) for r in con.execute('''SELECT * FROM horario_periodos
            WHERE escola_id=? AND turno=? AND dia=? ORDER BY ordem''', (escola, turno, dia))]
        ocupados = con.execute('''SELECT g.professor_id, g.turma_id, p.ordem FROM horario_grade g
            JOIN horario_periodos p ON p.id=g.periodo_id
            WHERE g.escola_id=? AND p.escola_id=? AND p.turno=? AND p.dia=?''',
            (escola, escola, turno, dia)).fetchall()
        atual_por_ordem = {r['ordem']: r for r in atuais}
        mesma_estrutura = len(atuais) == len(novos) and all(
            atual_por_ordem.get(ordem, {}).get('tipo') == tipo
            for ordem, _, _, tipo in novos)
        if ocupados and not mesma_estrutura:
            if request.form.get('confirmar_estrutura') != '1':
                raise ValueError('Confirme a alteração estrutural para devolver as aulas à bandeja.')
            con.execute('DELETE FROM horario_grade WHERE escola_id=? AND periodo_id IN (SELECT id FROM horario_periodos WHERE escola_id=? AND turno=? AND dia=?)', (escola, escola, turno, dia))
            ocupados = []
        if ocupados:
            # Mudanças de horários preservam os IDs e não podem colocar um professor
            # em períodos simultâneos de turnos diferentes.
            novo_por_ordem = {ordem: (inicio_a, fim_a) for ordem, inicio_a, fim_a, _ in novos}
            for alocacao in ocupados:
                uid = int(alocacao['professor_id'] or 0)
                if uid <= 0:
                    continue
                inicio_a, fim_a = novo_por_ordem[alocacao['ordem']]
                conflito = con.execute('''SELECT 1 FROM horario_grade g
                    JOIN horario_periodos p ON p.id=g.periodo_id
                    JOIN turmas t ON t.id=g.turma_id
                    JOIN turmas origem ON origem.id=?
                    WHERE CAST(t.ano_letivo AS TEXT)=CAST(origem.ano_letivo AS TEXT) AND g.escola_id=? AND p.escola_id=? AND g.professor_id=?
                    AND p.dia=? AND p.turno<>? AND p.inicio<? AND p.fim>? LIMIT 1''',
                    (alocacao['turma_id'], escola, escola, uid, dia, turno, fim_a, inicio_a)).fetchone()
                if conflito:
                    raise ValueError('A alteração criaria sobreposição de aulas de um professor entre turnos. Ajuste os horários informados.')
        # A atualização de turnos com aulas alocadas é não destrutiva.
        if mesma_estrutura:
            for ordem, inicio_a, fim_a, tipo in novos:
                con.execute('''UPDATE horario_periodos SET inicio=?,fim=?
                    WHERE id=? AND escola_id=?''',
                    (inicio_a, fim_a, atual_por_ordem[ordem]['id'], escola))
        else:
            # Sem aulas referenciadas, pode mudar o número de períodos.
            con.execute('DELETE FROM horario_disponibilidade WHERE escola_id=? AND periodo_id IN (SELECT id FROM horario_periodos WHERE escola_id=? AND turno=? AND dia=?)', (escola, escola, turno, dia))
            con.execute('DELETE FROM horario_periodos WHERE escola_id=? AND turno=? AND dia=?',
                        (escola, turno, dia))
            for ordem, inicio_a, fim_a, tipo in novos:
                con.execute('''INSERT INTO horario_periodos(escola_id,turno,dia,ordem,inicio,fim,tipo)
                    VALUES(?,?,?,?,?,?,?)''', (escola, turno, dia, ordem, inicio_a, fim_a, tipo))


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
        if professor_only(cargo):
            return redirect(url_for('.editor', escola_id=escola))
        periodo_rows = [dict(r) for r in con.execute('''SELECT * FROM horario_periodos
              WHERE escola_id=? AND dia=1 ORDER BY turno,ordem''', (escola,))]
        todos_turnos = turnos(con, escola)
        # A aba Horários abre diretamente a grade, como um planejador de
        # horários, quando já existem períodos e turmas do ano ativo.
        # A tela anterior continua disponível em ?configurar=1.
        if request.args.get('configurar') != '1' and periodo_rows:
            ativos_no_turno = {aluno['turno'] for aluno in turmas(con, escola, cargo)}
            configurados = [t for t in todos_turnos if t in ativos_no_turno
                            and any(p['turno'] == t for p in periodo_rows)]
            if configurados:
                return redirect(url_for('.editor', escola_id=escola, janela=1,
                                        turno='todos' if len(configurados) > 1 else configurados[0]))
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
        for tabela in ('horario_grade', 'horario_disponibilidade'):
            con.execute(f'DELETE FROM {tabela} WHERE escola_id=? AND periodo_id IN (SELECT id FROM horario_periodos WHERE escola_id=? AND turno=?)', (escola, escola, turno))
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

def horario_pessoal(con, escola):
    uid = int(session['usuario_id'])
    nome = con.execute('SELECT nome FROM usuarios WHERE id=? AND escola_id=?', (uid, escola)).fetchone()
    if not nome: abort(403)
    lista = turmas(con, escola, 'Professor')
    ids = {t['id']: t['nome'] for t in lista}
    turnos_docente = {t['turno'] for t in lista}
    periodos = [dict(p) for p in con.execute('SELECT * FROM horario_periodos WHERE escola_id=? ORDER BY dia,ordem', (escola,)) if p['turno'] in turnos_docente]
    aulas = defaultdict(list)
    for a in con.execute('''SELECT g.turma_id,g.periodo_id,c.id AS componente_id,c.nome AS componente
        FROM horario_grade g JOIN componentes_curriculares c ON c.id=g.componente_id AND c.escola_id=g.escola_id
        WHERE g.escola_id=? AND g.professor_id=?''', (escola,uid)):
        if a['turma_id'] in ids:
            cores=['#f5d458','#f3bf8d','#efb4db','#9de0b0','#75ddd7','#b2bdfb','#d4a8f2','#f08ac2','#9fe5c2','#f7b7a3']
            import unicodedata
            chave=''.join(x for x in unicodedata.normalize('NFD',a['componente'].upper()) if not unicodedata.combining(x))
            nomes=['LINGUA PORTUGUESA','MATEMATICA','CIENCIAS','HISTORIA','GEOGRAFIA','ENSINO RELIGIOSO','EDUCACAO FISICA','ARTE','LINGUA INGLESA','PRODUCAO TEXTUAL']
            cor=cores[nomes.index(chave) if chave in nomes else a['componente_id']%10]
            aulas[a['periodo_id']].append(dict(componente=a['componente'],turma=ids[a['turma_id']],cor=cor))
    quadros=[]
    for turno in turnos(con,escola):
        ps=[p for p in periodos if p['turno']==turno]
        if not ps: continue
        mapa={(p['dia'],p['ordem']):p for p in ps}
        linhas=[]; numero=0
        for ordem in sorted({p['ordem'] for p in ps}):
            ref=next(p for p in ps if p['ordem']==ordem)
            intervalo=ref['tipo']=='intervalo'
            if not intervalo: numero+=1
            celulas=[]
            for dia in range(1,6):
                p=mapa.get((dia,ordem))
                celulas.append(dict(periodo=p,aulas=aulas.get(p['id'],[]) if p and p['tipo']=='aula' else []))
            linhas.append(dict(numero=numero,intervalo=intervalo,ref=ref,celulas=celulas))
        quadros.append(dict(turno=turno,linhas=linhas))
    return render_template('horarios_novo/professor.html', escola=escola, nome=nome['nome'], quadros=quadros)


@bp.route('/editor')
def editor():
    con = db()
    try:
        escola, cargo = scope(con, request.args.get('escola_id'))
        if escola is None: return redirect(url_for('.index'))
        session.setdefault('portal_csrf', secrets.token_hex(32))
        if professor_only(cargo):
            return horario_pessoal(con, escola)
        turnos_disponiveis = turnos(con, escola)
        turnos_com_periodos = {r['turno'] for r in con.execute('SELECT DISTINCT turno FROM horario_periodos WHERE escola_id=?', (escola,))}
        preferido = 'todos' if len(turnos_com_periodos) > 1 else (turnos_disponiveis or [''])[0]
        turno = request.args.get('turno') or preferido
        if turno not in turnos_disponiveis and turno != 'todos': abort(404)
        if turno == 'todos' and len(turnos_disponiveis) < 2:
            turno = (turnos_disponiveis or [''])[0]
        turnos_visiveis = turnos_disponiveis if turno == 'todos' else [turno]
        lista = turmas(con, escola, cargo)
        if editable(cargo):
            avisos = preencher_matriz_institucional(con, escola, lista)
            con.commit()
            if avisos: flash(f"{avisos} carga(s) abaixo das aulas já distribuídas. Confira a matriz institucional.", "erro")
        grade = con.execute('''SELECT * FROM horario_periodos WHERE escola_id=? ORDER BY dia,turno,ordem''', (escola,)).fetchall()
        grade = [p for p in grade if p['turno'] in turnos_visiveis]
        ts = [dict(t, rotulo=nome_turma(t)) for t in lista if t['turno'] in turnos_visiveis]
        ids = {t['id'] for t in ts}
        vinculados = [dict(v) for v in con.execute('''SELECT DISTINCT pv.professor_id,pv.turma_id,pv.componente_id,
            u.nome AS professor,c.nome AS componente FROM professor_vinculos pv
            JOIN usuarios u ON u.id=pv.professor_id JOIN componentes_curriculares c ON c.id=pv.componente_id
            JOIN turmas t ON t.id=pv.turma_id
            WHERE t.escola_id=? AND c.escola_id=? AND c.ativo=1
            ORDER BY c.nome,u.nome''', (escola, escola)) if v['turma_id'] in ids]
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
               WHERE g.escola_id=? AND p.escola_id=?''', (escola, escola)) if a['turma_id'] in ids and a['periodo_id'] in {p['id'] for p in grade}]
        if professor_only(cargo): aloc = [a for a in aloc if a['professor_id'] == session['usuario_id']]
        standalone = request.args.get('janela') == '1'
        return render_template('horarios_novo/editor.html', escola=escola, cargo=cargo,
            editavel=editable(cargo), turno=turno, turnos=turnos_disponiveis,
            turmas=ts, periodos=[dict(p) for p in grade], vinculos=vinculados,
            matriz=matriz, alocacoes=aloc, standalone=standalone)
    finally: con.close()


@bp.route('/imprimir')
def imprimir_grade():
    # Relatório A4: uma página por turma ou professor.
    con = db()
    try:
        escola, cargo = scope(con, request.args.get('escola_id'))
        if escola is None:
            return redirect(url_for('.index'))
        modo = 'professores' if professor_only(cargo) else request.args.get('modo', 'turmas')
        if modo not in ('turmas', 'professores'):
            abort(400)
        turno = request.args.get('turno', 'todos')
        disponiveis = [r['turno'] for r in con.execute('''SELECT DISTINCT turno FROM horario_periodos
            WHERE escola_id=? ORDER BY turno''', (escola,))]
        if turno != 'todos' and turno not in disponiveis:
            abort(400)
        selecionados = disponiveis if turno == 'todos' else [turno]
        autorizadas = [dict(t) for t in turmas(con, escola, cargo)
                       if t['turno'] in selecionados]
        ids = {int(t['id']) for t in autorizadas}
        escola_info = con.execute('''SELECT nome_instituicao, logo, ano_letivo
            FROM escolas WHERE id=?''', (escola,)).fetchone()
        if not escola_info:
            abort(404)
        periodos = [dict(p) for p in con.execute('''SELECT id,turno,dia,ordem,inicio,fim,tipo
            FROM horario_periodos WHERE escola_id=? ORDER BY turno,dia,ordem''', (escola,))
            if p['turno'] in selecionados]
        periodos_por_turno = {}
        for nome in selecionados:
            periodos_por_turno[nome] = [p for p in periodos if p['turno'] == nome]
        alocacoes = [dict(a) for a in con.execute('''SELECT g.turma_id,g.periodo_id,g.professor_id,
            c.nome AS componente, COALESCE(u.nome,'A definir') AS professor
            FROM horario_grade g
            JOIN horario_periodos p ON p.id=g.periodo_id AND p.escola_id=g.escola_id
            JOIN componentes_curriculares c ON c.id=g.componente_id
            LEFT JOIN usuarios u ON u.id=g.professor_id
            WHERE g.escola_id=?''', (escola,)) if int(a['turma_id']) in ids]
        if professor_only(cargo):
            alocacoes = [a for a in alocacoes if int(a['professor_id']) == int(session['usuario_id'])]
        aulas = {(int(a['turma_id']), int(a['periodo_id'])): a for a in alocacoes}
        paginas = []
        if modo == 'turmas':
            for turma_info in sorted(autorizadas, key=lambda x: (x['turno'], x['nome'])):
                paginas.append({'nome': turma_info['nome'],
                                'tipo': 'Turma',
                                'subtitulo': turma_info['turno'],
                                'turnos': [(turma_info['turno'], turma_info['id'])]})
        else:
            professores = {}
            # Inclui professores já vinculados, mesmo que a grade esteja incompleta.
            if ids:
                vinculos = con.execute('''SELECT DISTINCT pv.professor_id, u.nome, pv.turma_id
                    FROM professor_vinculos pv JOIN usuarios u ON u.id=pv.professor_id
                    JOIN turmas t ON t.id=pv.turma_id WHERE t.escola_id=?''', (escola,)).fetchall()
                for v in vinculos:
                    if int(v['turma_id']) in ids:
                        professores[int(v['professor_id'])] = v['nome']
            for a in alocacoes:
                if int(a['professor_id'] or 0) > 0:
                    professores[int(a['professor_id'])] = a['professor']
            if professor_only(cargo):
                professores = {k:v for k,v in professores.items() if k == int(session['usuario_id'])}
            for professor_id, nome in sorted(professores.items(), key=lambda kv: kv[1].casefold()):
                turnos_professor = sorted({t['turno'] for t in autorizadas
                    if any(int(a['turma_id']) == int(t['id']) and int(a['professor_id']) == professor_id
                           for a in alocacoes)} or set(selecionados))
                paginas.append({'nome': nome, 'tipo': 'Professor(a)',
                                'subtitulo': ' · '.join(turnos_professor),
                                'turnos': [(nome_turno, professor_id) for nome_turno in turnos_professor]})
        turma_por_id = {int(t['id']): t['nome'] for t in autorizadas}
        def tabela(nome_turno, chave, por_professor):
            linhas = []
            base = periodos_por_turno.get(nome_turno, [])
            ordens = sorted({int(p['ordem']) for p in base})
            mapa = {(int(p['dia']), int(p['ordem'])): p for p in base}
            numero_aula = 0
            for ordem in ordens:
                referencia = next((p for p in base if int(p['ordem']) == ordem), None)
                eh_intervalo = bool(referencia and referencia['tipo'] == 'intervalo')
                if not eh_intervalo:
                    numero_aula += 1
                celulas = []
                for dia in range(1, 6):
                    periodo = mapa.get((dia, ordem))
                    aloc = None
                    if periodo and periodo['tipo'] == 'aula':
                        if por_professor:
                            aloc = next((a for a in alocacoes
                                if int(a['periodo_id']) == int(periodo['id'])
                                and int(a['professor_id']) == int(chave)), None)
                        else:
                            aloc = aulas.get((int(chave), int(periodo['id'])))
                    celulas.append({'texto': ((turma_por_id.get(int(aloc['turma_id']), '') + ' · ') if por_professor else '') + aloc['componente'] if aloc else '',
                                   'sub': aloc['professor'] if aloc and not por_professor else '',
                                   'intervalo': bool(periodo and periodo['tipo'] == 'intervalo')})
                linhas.append({'ordem': numero_aula if not eh_intervalo else ordem,
                               'inicio': referencia['inicio'] if referencia else '',
                               'fim': referencia['fim'] if referencia else '',
                               'intervalo': eh_intervalo,
                               'celulas': celulas})
            return {'nome': nome_turno, 'linhas': linhas}
        for pagina in paginas:
            pagina['quadros'] = [tabela(nome_turno, chave, modo == 'professores')
                                  for nome_turno, chave in pagina.pop('turnos')]
        return render_template('horarios_novo/imprimir.html',
            escola=escola_info, paginas=paginas, modo=modo, turno=turno)
    finally:
        con.close()


def _estado_disponibilidade(con, escola, uid, pid):
    row = con.execute('SELECT estado FROM horario_disponibilidade WHERE escola_id=? AND professor_id=? AND periodo_id=?', (escola, uid, pid)).fetchone()
    return row['estado'] if row else 0


@bp.route('/disponibilidade', methods=['GET', 'POST'])
def disponibilidade():
    con = db()
    try:
        escola, cargo = scope(con, request.values.get('escola_id'))
        if not editable(cargo): abort(403)
        professores = [dict(r) for r in con.execute("""SELECT DISTINCT u.id,u.nome FROM usuarios u
            LEFT JOIN cargos c ON c.id=u.cargo_id WHERE u.escola_id=? AND u.ativo=1
            AND (c.nome IN ('Professor','Professor Autônomo') OR EXISTS (SELECT 1 FROM professor_vinculos pv JOIN turmas t ON t.id=pv.turma_id WHERE pv.professor_id=u.id AND t.escola_id=u.escola_id)) ORDER BY u.nome""", (escola,))]
        periodos = [dict(r) for r in con.execute("SELECT * FROM horario_periodos WHERE escola_id=? AND tipo='aula' ORDER BY dia,ordem", (escola,))]
        if request.method == 'POST':
            validar_csrf()
            uid = request.form.get('professor_id', type=int)
            if uid not in {r['id'] for r in professores}: abort(403)
            try:
                estados = json.loads(request.form.get('estados','{}'))
                if not isinstance(estados,dict): raise ValueError()
                estados = {int(k):v for k,v in estados.items()}
                if any(type(v) is not int or v not in (0,1,2) for v in estados.values()): raise ValueError()
                if set(estados) != {r['id'] for r in periodos}: raise ValueError()
            except (ValueError,TypeError): return jsonify(erro='Grade de disponibilidade inválida. Atualize a tela.'),400
            con.execute('BEGIN IMMEDIATE')
            con.execute('DELETE FROM horario_disponibilidade WHERE escola_id=? AND professor_id=?',(escola,uid))
            con.executemany('INSERT INTO horario_disponibilidade VALUES (?,?,?,?)',[(escola,uid,pid,v) for pid,v in estados.items() if v])
            con.commit()
            return jsonify(ok=True)
        estados = [dict(r) for r in con.execute('SELECT professor_id,periodo_id,estado FROM horario_disponibilidade WHERE escola_id=?',(escola,))]
        ids_ativos = {t['id'] for t in turmas_ativas(con, escola)}
        ocupados = [dict(r) for r in con.execute('SELECT turma_id,professor_id,periodo_id FROM horario_grade WHERE escola_id=?',(escola,)) if r['turma_id'] in ids_ativos]
        return jsonify(professores=professores,periodos=periodos,estados=estados,ocupados=ocupados,turnos=turnos(con,escola))
    finally: con.close()


def _validar_alocacao(con, escola, tid, pid, cid, uid):
    periodo = con.execute('''SELECT * FROM horario_periodos WHERE id=? AND escola_id=? AND tipo='aula' ''', (pid, escola)).fetchone()
    turma = con.execute('SELECT * FROM turmas WHERE id=? AND escola_id=?', (tid, escola)).fetchone()
    if not periodo or not turma or turma['turno'] != periodo['turno']:
        raise ValueError('Turma ou período inválido.')
    if turma['id'] not in {t['id'] for t in turmas_ativas(con, escola)}:
        raise ValueError('A turma não pertence ao ano letivo ativo.')
    if uid:
        if _estado_disponibilidade(con, escola, uid, pid) == 2:
            raise ValueError('Professor indisponível neste horário.')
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
            JOIN turmas t ON t.id=g.turma_id AND t.escola_id=g.escola_id
            WHERE CAST(t.ano_letivo AS TEXT)=CAST(? AS TEXT) AND g.professor_id=? AND p.dia=? AND p.inicio<? AND p.fim>?
            AND NOT (g.escola_id=? AND g.turma_id=? AND g.periodo_id=?) LIMIT 1''',
            (turma['ano_letivo'], uid, periodo['dia'], periodo['fim'], periodo['inicio'], escola, tid, pid)).fetchone()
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
        if con.execute('SELECT 1 FROM horario_grade WHERE escola_id=? AND turma_id=? AND periodo_id=? AND bloqueada=1',(escola,tid,pid)).fetchone():
            return jsonify(erro='Desbloqueie a aula antes de alterar.'),409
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
        if turno != 'todos' and turno not in turnos(con, escola): abort(400)
        lista = [t for t in turmas(con, escola, cargo) if turno == 'todos' or t['turno'] == turno]
        preencher_matriz_institucional(con, escola, lista)
        periodos = [dict(p) for p in con.execute('''SELECT * FROM horario_periodos
            WHERE escola_id=? AND (?='todos' OR turno=?) AND tipo='aula' ORDER BY dia,ordem''', (escola, turno, turno))]
        if not periodos or not lista:
            return jsonify(erro='Configure os períodos e cadastre as turmas deste turno antes de gerar.'), 400
        random.shuffle(lista)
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
                    candidatos = sorted((p for p in periodos if p["turno"] == turma["turno"]), key=lambda p:(_estado_disponibilidade(con, escola, uid, p['id']), usados_dia.get(p['dia'], 0), random.random()))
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
                       aviso='Sugestão assistida: preserva aulas bloqueadas e não garante uma grade ótima.')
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
        aula = con.execute('''SELECT componente_id, professor_id, bloqueada FROM horario_grade
            WHERE escola_id=? AND turma_id=? AND periodo_id=?''',
            (escola, tid, origem)).fetchone()
        if aula is not None and aula["bloqueada"]:
            return jsonify(erro="Desbloqueie a aula antes de mover."),409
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


@bp.route('/limpar-grade', methods=['POST'])
def limpar_grade():
    con = db()
    try:
        escola, cargo = scope(con, request.form.get('escola_id'))
        if not editable(cargo): abort(403)
        validar_csrf()
        if request.form.get('confirmacao') != 'EXCLUIR': abort(400)
        turno = request.form.get('turno')
        if turno != 'todos' and turno not in turnos(con, escola): abort(400)
        con.execute('BEGIN IMMEDIATE')
        ids = [t['id'] for t in turmas(con, escola, cargo) if turno == 'todos' or t['turno'] == turno]
        for tid in ids:
            con.execute('DELETE FROM horario_grade WHERE escola_id=? AND turma_id=? AND periodo_id IN (SELECT id FROM horario_periodos WHERE escola_id=? AND (?=? OR turno=?))', (escola, tid, escola, turno, "todos", turno))
        con.commit()
        return jsonify(ok=True)
    finally: con.close()

@bp.route('/bloquear-aulas', methods=['POST'])
def bloquear_aulas():
    con = db()
    try:
        escola,cargo = scope(con,request.form.get('escola_id'))
        if not editable(cargo): abort(403)
        validar_csrf()
        turno=request.form.get('turno')
        modo=request.form.get('modo')
        estado=request.form.get('estado',type=int)
        tid=request.form.get('turma_id',type=int)
        pid=request.form.get('periodo_id',type=int)
        dia=request.form.get('dia',type=int)
        if estado not in (0,1) or modo not in ('aula','dia','turma','grade') or (turno!='todos' and turno not in turnos(con,escola)): abort(400)
        ids=[t['id'] for t in turmas(con,escola,cargo) if turno=='todos' or t['turno']==turno]
        if modo in ('aula','turma') and tid not in ids: abort(400)
        if modo=='dia' and dia not in range(1,6): abort(400)
        if modo=='aula' and not pid: abort(400)
        con.execute('BEGIN IMMEDIATE')
        for i in ids:
            if modo in ('aula','turma') and i!=tid: continue
            con.execute("""UPDATE horario_grade SET bloqueada=? WHERE escola_id=? AND turma_id=? AND periodo_id IN (SELECT id FROM horario_periodos WHERE escola_id=? AND (?='todos' OR turno=?) AND (? IS NULL OR dia=?) AND (? IS NULL OR id=?))""",(estado,escola,i,escola,turno,turno,dia if modo=='dia' else None,dia,pid if modo=='aula' else None,pid))
        con.commit()
        return jsonify(ok=True)
    finally: con.close()
