from gestao_matriculas import nome_completo_turma
"""Carga horária e vinculação de turmas aos componentes da instituição.

Sem exclusão física de componentes: preserva IDs utilizados em avaliações,
professores e horários, e registra novos vínculos por escola/turma.
"""
import json
import sqlite3

TURNOS = ('Matutino', 'Vespertino', 'Noturno', 'Integral')


def chave(etapa, nome):
    return (str(etapa).strip().casefold(), str(nome).strip().casefold())


def preparar_schema_curriculo(cursor):
    cols = {r[1] for r in cursor.execute('PRAGMA table_info(componentes_curriculares)').fetchall()}
    for coluna in ('carga_horaria_semanal', 'carga_horaria_anual'):
        if coluna not in cols:
            cursor.execute(f'ALTER TABLE componentes_curriculares ADD COLUMN {coluna} INTEGER NOT NULL DEFAULT 0')
    cursor.execute('''CREATE TABLE IF NOT EXISTS componente_turmas (
        escola_id INTEGER NOT NULL,
        componente_id INTEGER NOT NULL,
        turma_id INTEGER NOT NULL,
        criado_em TEXT DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (escola_id, componente_id, turma_id),
        FOREIGN KEY (escola_id) REFERENCES escolas(id) ON DELETE CASCADE,
        FOREIGN KEY (componente_id) REFERENCES componentes_curriculares(id) ON DELETE CASCADE,
        FOREIGN KEY (turma_id) REFERENCES turmas(id) ON DELETE CASCADE
    )''')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_componente_turmas_turma ON componente_turmas(turma_id)')


def ler_payload(raw, selecionados):
    """Lê apenas parâmetros adicionais; os checkboxes originais seguem como fonte.

    Retorna None para formulários antigos: evita apagar cargas e vínculos existentes.
    """
    if raw is None or raw == '':
        return None
    try:
        items = json.loads(raw)
    except (TypeError, ValueError):
        raise ValueError('Os dados de carga horária e turmas estão inválidos.')
    if not isinstance(items, list):
        raise ValueError('Os dados curriculares devem ser uma lista.')
    selecionados = {chave(x['etapa'], x['nome']) for x in selecionados}
    dados = {}
    for obj in items:
        if not isinstance(obj, dict):
            raise ValueError('Componente curricular inválido.')
        k = chave(obj.get('etapa', ''), obj.get('nome', ''))
        if k not in selecionados:
            raise ValueError('Um componente curricular não corresponde às etapas selecionadas.')
        if k in dados:
            raise ValueError('Componente curricular duplicado na configuração.')
        sem = _numero(obj.get('carga_semanal', 0), 'carga semanal', 40)
        anual = _numero(obj.get('carga_anual', 0), 'carga anual', 5000)
        ts = obj.get('turmas', [])
        if not isinstance(ts, list):
            raise ValueError('A lista de turmas vinculadas é inválida.')
        if len(ts) > 1000:
            raise ValueError('Quantidade excessiva de turmas vinculadas.')
        ids = []
        for id_original in ts:
            identificador = str(id_original).strip()
            if not identificador or len(identificador) > 50:
                raise ValueError('Identificador de turma inválido.')
            if identificador not in ids:
                ids.append(identificador)
        dados[k] = {'carga_semanal': sem, 'carga_anual': anual, 'turmas': ids}
    return dados


def _numero(valor, descricao, limite):
    if valor is None or valor == '':
        return 0
    try:
        numero = int(str(valor).strip())
    except (TypeError, ValueError):
        raise ValueError(f'Informe um número inteiro válido na {descricao}.')
    if not 0 <= numero <= limite:
        raise ValueError(f'A {descricao} deve estar entre 0 e {limite}.')
    return numero


def ler_turmas_iniciais(raw, etapas):
    if not raw:
        return []
    try:
        lista = json.loads(raw)
    except (TypeError, ValueError):
        raise ValueError('A lista das turmas iniciais é inválida.')
    if not isinstance(lista, list) or len(lista) > 100:
        raise ValueError('Cadastre no máximo 100 turmas iniciais por vez.')
    ids = set()
    descricoes = set()
    saida = []
    for item in lista:
        if not isinstance(item, dict):
            raise ValueError('Uma turma inicial é inválida.')
        tid = str(item.get('temp_id', '')).strip()
        nome = str(item.get('nome', '')).strip()
        serie = str(item.get('ano', '')).strip()
        etapa = str(item.get('etapa', '')).strip()
        turno = str(item.get('turno', '')).strip()
        if not tid.startswith('nova_') or tid in ids or len(tid) > 30:
            raise ValueError('Identificador duplicado ou inválido para turma nova.')
        if not (nome and serie and len(nome) <= 120 and len(serie) <= 60):
            raise ValueError('Preencha o nome e a série de cada turma inicial.')
        if etapa not in etapas or turno not in TURNOS:
            raise ValueError('Etapa ou turno inválido para a turma inicial.')
        desc = (etapa.casefold(), serie.casefold(), nome.casefold(), turno.casefold())
        if desc in descricoes:
            raise ValueError('Há turmas iniciais duplicadas.')
        descricoes.add(desc)
        ids.add(tid)
        saida.append({'temp_id': tid, 'nome': nome, 'ano': serie, 'etapa': etapa, 'turno': turno})
    return saida


def criar_turmas_iniciais(cursor, escola_id, ano_letivo, ano_letivo_id, turmas):
    ids = {}
    for turma in turmas:
        cursor.execute('''INSERT INTO turmas
            (nome, etapa, ano, turno, escola_id, ano_letivo, ano_letivo_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)''',
            (nome_completo_turma(turma['ano'], turma['nome']), turma['etapa'], turma['ano'], turma['turno'],
             escola_id, str(ano_letivo), ano_letivo_id))
        ids[turma['temp_id']] = cursor.lastrowid
    return ids


def salvar_componentes(cursor, escola_id, componentes, configuracoes=None, novos_ids=None):
    """Upsert seguro; componentes antigos permanecem com seus IDs.

    Configuracoes ausentes não mexem em carga nem em vínculos (clientes legados).
    Escolas diferentes e turmas de outras etapas nunca podem ser vinculadas.
    """
    preparar_schema_curriculo(cursor)
    existentes = cursor.execute('''SELECT * FROM componentes_curriculares WHERE escola_id=?''', (escola_id,)).fetchall()
    por_chave = {chave(r['etapa_ensino'], r['nome']): r for r in existentes}
    ativos = set()
    novos_ids = novos_ids or {}
    # Apenas turmas do ano ativo são editáveis neste formulário. Vinculações
    # de turmas históricas permanecem preservadas no banco.
    turmas_ativas = {str(t['id']) for t in ler_turmas_para_edicao(cursor, escola_id)}
    turmas_ativas.update(str(tid) for tid in novos_ids.values())
    for componente in componentes:
        k = chave(componente['etapa'], componente['nome'])
        ativos.add(k)
        config = (configuracoes or {}).get(k)
        anterior = por_chave.get(k)
        if anterior:
            cid = anterior['id']
            if config is None:
                cursor.execute('''UPDATE componentes_curriculares
                    SET ativo=1, tipo=? WHERE id=? AND escola_id=?''',
                    (componente['tipo'], cid, escola_id))
            else:
                cursor.execute('''UPDATE componentes_curriculares
                    SET ativo=1, tipo=?, carga_horaria_semanal=?, carga_horaria_anual=?
                    WHERE id=? AND escola_id=?''',
                    (componente['tipo'], config['carga_semanal'], config['carga_anual'], cid, escola_id))
        else:
            cursor.execute('''INSERT INTO componentes_curriculares
                (escola_id, etapa_ensino, nome, tipo, ativo, carga_horaria_semanal, carga_horaria_anual)
                VALUES (?, ?, ?, ?, 1, ?, ?)''',
                (escola_id, componente['etapa'], componente['nome'], componente['tipo'],
                 config['carga_semanal'] if config else 0,
                 config['carga_anual'] if config else 0))
            cid = cursor.lastrowid
        if config is not None:
            ids = set()
            for raw in config['turmas']:
                if raw in novos_ids:
                    turma_id = novos_ids[raw]
                else:
                    try:
                        turma_id = int(raw)
                    except ValueError:
                        raise ValueError('Turma informada não existe nesta instituição.')
                if str(turma_id) not in turmas_ativas:
                    raise ValueError('Só é possível vincular turmas do ano letivo ativo.')
                registro = cursor.execute('SELECT escola_id, etapa FROM turmas WHERE id=?', (turma_id,)).fetchone()
                if not registro or int(registro['escola_id']) != int(escola_id):
                    raise ValueError('A turma selecionada não pertence a esta instituição.')
                if registro['etapa'] and registro['etapa'].strip().casefold() != k[0]:
                    raise ValueError('Não é possível vincular componente a turma de outra etapa.')
                ids.add(turma_id)
            # Mantém vínculos de anos anteriores para consulta histórica.
            if turmas_ativas:
                marcadores = ','.join('?' for _ in turmas_ativas)
                cursor.execute(f'''DELETE FROM componente_turmas
                    WHERE escola_id=? AND componente_id=? AND turma_id IN ({marcadores})''',
                    [escola_id, cid, *sorted(int(x) for x in turmas_ativas)])
            cursor.executemany('''INSERT INTO componente_turmas(escola_id, componente_id, turma_id)
                VALUES (?, ?, ?)''', [(escola_id, cid, tid) for tid in sorted(ids)])
            # Só cria matriz se ainda não existir. Matrizes planejadas pelo
            # editor de horários não são sobrescritas nem apagadas aqui.
            if config['carga_semanal'] > 0 and ids:
                cursor.execute('''CREATE TABLE IF NOT EXISTS horario_matriz (
                    escola_id INTEGER NOT NULL, turma_id INTEGER NOT NULL, componente_id INTEGER NOT NULL,
                    aulas_semanais INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(escola_id, turma_id, componente_id))''')
                cursor.executemany('''INSERT OR IGNORE INTO horario_matriz
                    (escola_id, turma_id, componente_id, aulas_semanais) VALUES (?, ?, ?, ?)''',
                    [(escola_id, tid, cid, config['carga_semanal']) for tid in ids])
    # Desmarca, não exclui fisicamente: preserva professor_vinculos, provas etc.
    for k, registro in por_chave.items():
        if k not in ativos and registro['ativo']:
            cursor.execute('UPDATE componentes_curriculares SET ativo=0 WHERE id=? AND escola_id=?',
                           (registro['id'], escola_id))


def ler_turmas_para_edicao(cursor, escola_id):
    # Somente as turmas do ano ativo, evitando selecionar turmas antigas.
    ano = cursor.execute('''SELECT id, ano FROM anos_letivos
        WHERE escola_id=? AND ativo=1 ORDER BY ano DESC LIMIT 1''', (escola_id,)).fetchone()
    if ano:
        registros = cursor.execute('''SELECT id, nome, ano, etapa, turno FROM turmas
            WHERE escola_id=? AND (ano_letivo_id=? OR (ano_letivo_id IS NULL AND ano_letivo=?))
            ORDER BY etapa, nome''', (escola_id, ano['id'], str(ano['ano']))).fetchall()
    else:
        registros = cursor.execute('''SELECT id, nome, ano, etapa, turno FROM turmas
            WHERE escola_id=? ORDER BY etapa, nome''', (escola_id,)).fetchall()
    return [dict(r) for r in registros]


def ler_componentes_para_edicao(cursor, escola_id):
    preparar_schema_curriculo(cursor)
    registros = cursor.execute('''SELECT id, etapa_ensino, nome, tipo, ativo,
        carga_horaria_semanal, carga_horaria_anual FROM componentes_curriculares
        WHERE escola_id=? AND ativo=1 ORDER BY etapa_ensino, nome''', (escola_id,)).fetchall()
    saida = []
    for r in registros:
        vinculadas = cursor.execute('''SELECT turma_id FROM componente_turmas
            WHERE escola_id=? AND componente_id=?''', (escola_id, r['id'])).fetchall()
        saida.append({'id': r['id'], 'etapa': r['etapa_ensino'], 'nome': r['nome'],
                      'tipo': r['tipo'] or 'padrao', 'ativo': r['ativo'],
                      'carga_semanal': r['carga_horaria_semanal'] or 0,
                      'carga_anual': r['carga_horaria_anual'] or 0,
                      'turmas': [t['turma_id'] for t in vinculadas]})
    return saida
