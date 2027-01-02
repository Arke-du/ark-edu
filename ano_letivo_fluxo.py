"""Planejamento por turma, ativação e encerramento datados do ano letivo.

Não copia professores nem destrói históricos. Chame aplicar_agenda em uma
transação SQLite; cada escola/ano tem IDs distintos e únicos.
"""
import re
from gestao_matriculas import destino_progressao, identificacao_turma, nome_completo_turma

DECISOES = {'promover', 'repetir', 'concluir', 'nao_matricular'}
TURNOS = ('Matutino', 'Vespertino', 'Noturno', 'Integral')


def preparar_schema(cursor):
    existentes = {r[1] for r in cursor.execute('PRAGMA table_info(anos_letivos)').fetchall()}
    if 'publicacao_confirmada' not in existentes:
        cursor.execute('ALTER TABLE anos_letivos ADD COLUMN publicacao_confirmada INTEGER NOT NULL DEFAULT 0')
    existentes_turmas = {r[1] for r in cursor.execute('PRAGMA table_info(turmas)').fetchall()}
    if 'situacao' not in existentes_turmas:
        cursor.execute("ALTER TABLE turmas ADD COLUMN situacao TEXT NOT NULL DEFAULT 'Em andamento'")
    cursor.execute('''CREATE TABLE IF NOT EXISTS ano_progressao_turmas (
        ano_destino_id INTEGER NOT NULL,
        turma_origem_id INTEGER NOT NULL,
        escola_id INTEGER NOT NULL,
        nome_destino TEXT NOT NULL,
        etapa_destino TEXT,
        serie_destino TEXT,
        turno_destino TEXT NOT NULL,
        concluir_turma INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (ano_destino_id, turma_origem_id),
        FOREIGN KEY (ano_destino_id) REFERENCES anos_letivos(id) ON DELETE CASCADE,
        FOREIGN KEY (turma_origem_id) REFERENCES turmas(id) ON DELETE CASCADE
    )''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS ano_progressao_alunos (
        ano_destino_id INTEGER NOT NULL,
        turma_origem_id INTEGER NOT NULL,
        aluno_id INTEGER NOT NULL,
        decisao TEXT NOT NULL,
        PRIMARY KEY (ano_destino_id, aluno_id),
        FOREIGN KEY (ano_destino_id, turma_origem_id)
            REFERENCES ano_progressao_turmas(ano_destino_id, turma_origem_id)
            ON DELETE CASCADE,
        FOREIGN KEY (aluno_id) REFERENCES alunos(id) ON DELETE CASCADE
    )''')
    cursor.execute('''CREATE INDEX IF NOT EXISTS idx_ano_progressao_escola
                      ON ano_progressao_turmas(escola_id, ano_destino_id)''')


def escola_termina_5_ano(etapas):
    texto = (etapas or '').lower()
    iniciais = any(x in texto for x in ('anos iniciais', 'fundamental i', 'fundamental 1', '1º ao 5º', '1° ao 5°'))
    finais = any(x in texto for x in ('anos finais', 'fundamental ii', 'fundamental 2', '6º ao 9º', '6° ao 9°'))
    return iniciais and not finais


def alunos_origem(cursor, escola_id, origem_id, turma_id):
    """Um aluno por linha; vínculo anual vale mais que campo legado de alunos."""
    return cursor.execute('''
        SELECT a.id, a.nome, COALESCE(am.situacao, 'Cursando') AS situacao
        FROM alunos a
        LEFT JOIN aluno_matriculas am ON am.aluno_id=a.id AND am.ano_letivo_id=?
        WHERE a.escola_id=? AND (
            am.turma_id=? OR (am.id IS NULL AND a.ano_letivo_id=? AND a.turma_id=?))
        ORDER BY a.nome COLLATE NOCASE''',
        (origem_id, escola_id, turma_id, origem_id, turma_id)).fetchall()


def sugerir_destino(turma, etapas):
    destino = destino_progressao(turma['etapa'], turma['ano'])
    if not destino:
        return ('', '', True)
    termina = bool(re.fullmatch(r'5\s*[º°oªa]?\s*Ano', turma['ano'] or '', re.I)) and escola_termina_5_ano(etapas)
    return (destino[0], destino[1], termina)


def aplicar_progressao(cursor, destino):
    """Aplica plano somente na ativação. Nunca duplica matrículas e não copia professores."""
    resumo = {'turmas': 0, 'matriculas': 0, 'concluidos': 0, 'repetentes': 0, 'ignorados': 0}
    planos = cursor.execute('''SELECT * FROM ano_progressao_turmas
                             WHERE ano_destino_id=? ORDER BY turma_origem_id''',
                             (destino['id'],)).fetchall()
    for plano in planos:
        concluir = bool(plano['concluir_turma'])
        matriculas = cursor.execute('''SELECT pa.aluno_id, pa.decisao, a.escola_id, am.situacao AS situacao_origem,
                                COALESCE(am.turma_id,a.turma_id) AS turma_origem_real
                                FROM ano_progressao_alunos pa
                                JOIN alunos a ON a.id=pa.aluno_id
                                LEFT JOIN aluno_matriculas am ON am.aluno_id=a.id AND am.ano_letivo_id=?
                                WHERE pa.ano_destino_id=? AND pa.turma_origem_id=?''',
                                (destino['origem_id'], destino['id'], plano['turma_origem_id'])).fetchall()
        destinos_criados = {}
        origem_turma = cursor.execute('SELECT etapa,ano FROM turmas WHERE id=?',
                                      (plano['turma_origem_id'],)).fetchone()
        def criar_turma_destino(decisao):
            # Alunos reprovados permanecem na série de ORIGEM, não na próxima série.
            etapa = origem_turma['etapa'] if decisao == 'repetir' else plano['etapa_destino']
            serie = origem_turma['ano'] if decisao == 'repetir' else plano['serie_destino']
            chave = (etapa, serie)
            if chave not in destinos_criados:
                existente = cursor.execute('''SELECT id FROM turmas WHERE escola_id=? AND ano_letivo_id=?
                   AND LOWER(TRIM(nome))=LOWER(TRIM(?)) AND LOWER(TRIM(ano))=LOWER(TRIM(?))
                   AND LOWER(TRIM(turno))=LOWER(TRIM(?)) LIMIT 1''',
                   (destino['escola_id'], destino['id'], nome_completo_turma(serie, plano['nome_destino']),
                    serie, plano['turno_destino'])).fetchone()
                if existente:
                    destinos_criados[chave] = existente['id']
                else:
                    cursor.execute('''INSERT INTO turmas (nome, etapa, ano, turno, escola_id, ano_letivo, ano_letivo_id)
                           VALUES (?, ?, ?, ?, ?, ?, ?)''',
                           (nome_completo_turma(serie, plano['nome_destino']), etapa, serie,
                            plano['turno_destino'], destino['escola_id'], destino['ano'], destino['id']))
                    destinos_criados[chave] = cursor.lastrowid
                    resumo['turmas'] += 1
            return destinos_criados[chave]
        if not concluir and plano['serie_destino']:
            # Cria a turma planejada mesmo quando não há estudantes a promover.
            criar_turma_destino('promover')
        for a in matriculas:
            if (a['escola_id'] != destino['escola_id'] or a['turma_origem_real'] != plano['turma_origem_id']
                    or (a['situacao_origem'] or '').casefold() in ('transferido','cancelado','falecido','evadido')):
                resumo['ignorados'] += 1
                continue
            decisao = ('concluir' if concluir and a['decisao'] in ('promover','repetir') else a['decisao'])
            if decisao != 'nao_matricular' and destino['origem_id']:
                # Matrículas legadas podem existir só em alunos.*: registra histórico anual
                # antes de alterar seu estado, sem perder a turma de origem.
                cursor.execute('''INSERT OR IGNORE INTO aluno_matriculas
                    (aluno_id,escola_id,ano_letivo_id,turma_id,situacao,observacao)
                    VALUES (?,?,?,?,'Cursando','Matrícula de origem preservada durante progressão.')''',
                    (a['aluno_id'], destino['escola_id'], destino['origem_id'],plano['turma_origem_id']))
            if decisao == 'concluir':
                cursor.execute('''UPDATE aluno_matriculas SET situacao='Concluído',data_encerramento=COALESCE(data_encerramento,CURRENT_TIMESTAMP)
                    WHERE aluno_id=? AND ano_letivo_id=? AND situacao NOT IN ('Transferido','Cancelado','Falecido')''',
                    (a['aluno_id'], destino['origem_id']))
                resumo['concluidos'] += 1
                continue
            if decisao == 'nao_matricular':
                resumo['ignorados'] += 1
                continue
            serie_destino = plano['serie_destino']
            if not serie_destino and decisao != 'repetir':
                resumo['ignorados'] += 1
                continue
            anterior = cursor.execute('SELECT id FROM aluno_matriculas WHERE aluno_id=? AND ano_letivo_id=?',
                                      (a['aluno_id'], destino['id'])).fetchone()
            if anterior:
                resumo['ignorados'] += 1
                continue
            turma_nova = criar_turma_destino(decisao)
            cursor.execute('''INSERT INTO aluno_matriculas (aluno_id, escola_id, ano_letivo_id, turma_id, situacao, observacao)
                              VALUES (?,?,?,?, 'Cursando', ?)''',
                              (a['aluno_id'], destino['escola_id'], destino['id'], turma_nova,
                               f'Progressão {destino["ano"]} (turma origem {plano["turma_origem_id"]}, decisão {decisao}).'))
            cursor.execute('''UPDATE alunos SET turma_id=?, ano_letivo_id=? WHERE id=? AND escola_id=?''',
                           (turma_nova, destino['id'], a['aluno_id'], destino['escola_id']))
            cursor.execute('''UPDATE aluno_matriculas SET situacao=? WHERE aluno_id=? AND ano_letivo_id=?
                              AND situacao NOT IN ('Transferido','Cancelado','Falecido')''',
                           ('Reprovado' if decisao == 'repetir' else 'Aprovado', a['aluno_id'], destino['origem_id']))
            resumo['matriculas'] += 1
            if decisao == 'repetir':
                resumo['repetentes'] += 1
        if concluir:
            cursor.execute("UPDATE turmas SET situacao='Concluída' WHERE id=? AND escola_id=?",
                           (plano['turma_origem_id'], destino['escola_id']))
    return resumo


def sincronizar_datas(cursor, hoje, usuario_id=None, escola_id=None):
    """Executa transições idempotentes e seguras em transação exclusiva.

    Data fim é inclusiva; encerramento ocorre no dia seguinte. Faz a transição
    somente dos anos confirmados/agendados, preservando legados sem datas.
    """
    encerrados = 0
    abertos = 0
    # No fechamento manual, sincronize apenas a escola solicitada. O agendamento
    # global continua disponível para o job cron e o acesso à plataforma.
    filtro_escola = ' AND escola_id=?' if escola_id is not None else ''
    parametros_escola = (int(escola_id),) if escola_id is not None else ()
    para_encerrar = cursor.execute('SELECT * FROM anos_letivos WHERE ativo=1 AND encerrado=0 '
                                   'AND publicacao_confirmada=1 AND data_fim IS NOT NULL '
                                   'AND data_fim < ?' + filtro_escola,
                                   (hoje, *parametros_escola)).fetchall()
    for ano in para_encerrar:
        cursor.execute('UPDATE anos_letivos SET ativo=0, encerrado=1 WHERE id=? AND ativo=1', (ano['id'],))
        encerrados += cursor.rowcount
        cursor.execute('''INSERT INTO ano_letivo_auditoria(escola_id,ano_letivo_id,usuario_id,acao,detalhes)
                          VALUES (?,?,?,'ENCERRAMENTO_PROGRAMADO',?)''',
                       (ano['escola_id'], ano['id'], usuario_id, f'Encerrado após {ano["data_fim"]}.'))
    sql_abrir = """SELECT n.*, (
                          SELECT a.id FROM anos_letivos a
                          WHERE a.escola_id=n.escola_id AND a.ano<n.ano
                          ORDER BY a.ano DESC LIMIT 1
                      ) AS origem_id
                      FROM anos_letivos n
                      WHERE n.ativo=0 AND n.encerrado=0
                        AND n.publicacao_confirmada=1 AND n.data_inicio IS NOT NULL
                        AND n.data_inicio <= ?
                        AND (n.data_fim IS NULL OR n.data_fim >= ?)"""
    if escola_id is not None:
        sql_abrir += ' AND n.escola_id=?'
    sql_abrir += ' ORDER BY n.ano ASC, n.id ASC'
    para_abrir = cursor.execute(sql_abrir, (hoje, hoje, *parametros_escola)).fetchall()
    for ano in para_abrir:
        # Outra transição no mesmo dia não muda o destino mais recente.
        cursor.execute('''UPDATE anos_letivos SET ativo=0, encerrado=1
                          WHERE escola_id=? AND id<>? AND ativo=1''', (ano['escola_id'],ano['id']))
        cursor.execute('UPDATE anos_letivos SET ativo=1,encerrado=0 WHERE id=? AND ativo=0', (ano['id'],))
        if not cursor.rowcount:
            continue
        resumo = aplicar_progressao(cursor, ano)
        cursor.execute('UPDATE escolas SET ano_letivo=? WHERE id=?', (str(ano['ano']),ano['escola_id']))
        cursor.execute('''INSERT INTO ano_letivo_auditoria(escola_id,ano_letivo_id,usuario_id,acao,detalhes)
                          VALUES(?,?,?,'ABERTURA_PROGRAMADA',?)''',
                       (ano['escola_id'], ano['id'], usuario_id, str(resumo)))
        abertos += 1
    return {'encerrados':encerrados,'abertos':abertos}
