"""Exclusão de anos sem vida escolar: turmas vazias e vínculos sem provas.

A exclusão nunca é automática. Executar somente dentro de BEGIN IMMEDIATE com
backup prévio e confirmação explícita na rota ou comando administrativo.
"""
import datetime
import re


def _q(identificador):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', identificador):
        raise ValueError('Identificador SQLite inválido.')
    return '"' + identificador + '"'


def _colunas(cursor, tabela):
    return {linha[1] for linha in cursor.execute(f'PRAGMA table_info({_q(tabela)})').fetchall()}


def _tabelas(cursor):
    return [r[0] for r in cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]


def analisar_ano_para_exclusao(cursor, ano_id):
    """Inspeciona vínculos explícitos e implícitos; desconhecidos são BLOQUEADOS."""
    cursor.execute('SELECT * FROM anos_letivos WHERE id=?', (ano_id,))
    ano = cursor.fetchone()
    if ano is None:
        raise ValueError('Ano letivo não encontrado.')
    escola_id, ano_numero = ano['escola_id'], ano['ano']
    turmas = [r[0] for r in cursor.execute('SELECT id FROM turmas WHERE ano_letivo_id=? AND escola_id=?',
                                          (ano_id, escola_id)).fetchall()]
    bloqueios = {}
    detalhes = {'turmas_vazias': len(turmas), 'vinculos_professores': 0, 'planos_progresso': 0}
    placeholders = ','.join('?' for _ in turmas)
    # Uma exclusão de período sempre preserva logs (ON DELETE SET NULL).
    permitidos = {'ano_letivo_auditoria', 'professor_vinculos',
                  'ano_progressao_turmas', 'ano_progressao_alunos',
                  'anos_letivos', 'turmas'}
    for tabela in _tabelas(cursor):
        cols = _colunas(cursor, tabela)
        if tabela == 'professor_vinculos':
            if turmas and 'turma_id' in cols:
                detalhes['vinculos_professores'] = cursor.execute(
                    f'SELECT COUNT(*) FROM {_q(tabela)} WHERE turma_id IN ({placeholders})', turmas).fetchone()[0]
            continue
        if tabela == 'ano_progressao_turmas':
            if 'ano_destino_id' in cols:
                detalhes['planos_progresso'] = cursor.execute(
                    'SELECT COUNT(*) FROM ano_progressao_turmas WHERE ano_destino_id=?', (ano_id,)).fetchone()[0]
            if turmas and 'turma_origem_id' in cols:
                n = cursor.execute(f'''SELECT COUNT(*) FROM ano_progressao_turmas
                     WHERE turma_origem_id IN ({placeholders}) AND ano_destino_id<>?''', (*turmas,ano_id)).fetchone()[0]
                if n: bloqueios['planos_de_outro_ano'] = n
            continue
        if tabela == 'ano_progressao_alunos':
            if turmas and {'turma_origem_id','ano_destino_id'} <= cols:
                n = cursor.execute(f'''SELECT COUNT(*) FROM ano_progressao_alunos
                     WHERE turma_origem_id IN ({placeholders}) AND ano_destino_id<>?''', (*turmas,ano_id)).fetchone()[0]
                if n: bloqueios['decisoes_de_outro_ano'] = n
            continue
        if tabela in permitidos:
            continue
        checagens = []
        for coluna in ('ano_letivo_id', 'ano_destino_id', 'ano_origem_id'):
            if coluna in cols: checagens.append((coluna, [ano_id]))
        for coluna in ('turma_id', 'turma_origem_id', 'turma_destino_id'):
            if coluna in cols and turmas: checagens.append((coluna,turmas))
        # Verifica também FKs com nomes de coluna que não seguem o padrão.
        for fk in cursor.execute(f'PRAGMA foreign_key_list({_q(tabela)})').fetchall():
            if fk[2] == 'anos_letivos' and fk[3] in cols:
                if not any(c == fk[3] for c,_ in checagens): checagens.append((fk[3], [ano_id]))
            if fk[2] == 'turmas' and fk[3] in cols and turmas:
                if not any(c == fk[3] for c,_ in checagens): checagens.append((fk[3], turmas))
        for coluna, ids in checagens:
            h = ','.join('?' for _ in ids)
            n = cursor.execute(f'SELECT COUNT(*) FROM {_q(tabela)} WHERE {_q(coluna)} IN ({h})', ids).fetchone()[0]
            if n: bloqueios[f'{tabela}.{coluna}'] = n
    # Confere que a turma NÃO pertence a outro período, em caso de dados corrompidos.
    fora = cursor.execute('SELECT COUNT(*) FROM turmas WHERE ano_letivo_id=? AND escola_id<>?',
                          (ano_id,escola_id)).fetchone()[0]
    if fora: bloqueios['turmas_outra_escola'] = fora
    return {'ano': dict(ano), 'escola_id': escola_id, 'ano_numero': ano_numero,
            'turma_ids': turmas, 'detalhes': detalhes, 'bloqueios': bloqueios,
            'pode_excluir': not bool(bloqueios)}


def apagar_ano_seguro(cursor, ano_id, usuario_id=None, ano_atual=None):
    """REMOVE somente planejamento e turmas sem registros; restaura período real anterior.

    A transação (BEGIN IMMEDIATE, commit/rollback) é responsabilidade do chamador.
    """
    info = analisar_ano_para_exclusao(cursor, ano_id)
    if info['bloqueios']:
        campos = ', '.join(info['bloqueios'])
        raise ValueError('Exclusão bloqueada: existem registros vinculados (' + campos + ').')
    ano = info['ano']; escola_id=info['escola_id']; ano_numero=info['ano_numero']
    # Planos de PROGRESSÃO desse período: rascunhos, ainda não executados.
    if 'ano_progressao_alunos' in _tabelas(cursor):
        cursor.execute('DELETE FROM ano_progressao_alunos WHERE ano_destino_id=?',(ano_id,))
    if 'ano_progressao_turmas' in _tabelas(cursor):
        cursor.execute('DELETE FROM ano_progressao_turmas WHERE ano_destino_id=?',(ano_id,))
    for turma_id in info['turma_ids']:
        if 'professor_vinculos' in _tabelas(cursor):
            cursor.execute('DELETE FROM professor_vinculos WHERE turma_id=?', (turma_id,))
        cursor.execute('DELETE FROM turmas WHERE id=? AND escola_id=? AND ano_letivo_id=?',
                       (turma_id, escola_id, ano_id))
    cursor.execute('DELETE FROM anos_letivos WHERE id=? AND escola_id=?',(ano_id,escola_id))
    if cursor.rowcount != 1:
        raise ValueError('O ano letivo foi alterado durante a exclusão.')
    # Restaura 2026 (ou outro período anterior) quando o único ano ativo era o excluído.
    ativo = cursor.execute('SELECT id,ano FROM anos_letivos WHERE escola_id=? AND ativo=1 AND encerrado=0 ORDER BY ano DESC LIMIT 1',
                           (escola_id,)).fetchone()
    hoje = int(ano_atual or datetime.date.today().year)
    restaurado = None
    if not ativo:
        anterior = cursor.execute('''SELECT al.id,al.ano FROM anos_letivos al
            WHERE al.escola_id=? AND al.ano<=? AND al.ano<?
              AND (EXISTS(SELECT 1 FROM turmas t WHERE t.ano_letivo_id=al.id)
               OR EXISTS(SELECT 1 FROM aluno_matriculas am WHERE am.ano_letivo_id=al.id)
               OR EXISTS(SELECT 1 FROM provas p WHERE p.ano_letivo_id=al.id))
            ORDER BY al.ano DESC LIMIT 1''', (escola_id,hoje,ano_numero)).fetchone()
        if anterior:
            cursor.execute('UPDATE anos_letivos SET ativo=1,encerrado=0 WHERE id=? AND escola_id=?',
                           (anterior['id'],escola_id))
            ativo=anterior; restaurado=int(anterior['ano'])
    if ativo:
        cursor.execute('UPDATE escolas SET ano_letivo=? WHERE id=?',(str(ativo['ano']),escola_id))
    elif str(ano_numero)==str(cursor.execute('SELECT ano_letivo FROM escolas WHERE id=?',(escola_id,)).fetchone()[0]):
        cursor.execute('UPDATE escolas SET ano_letivo=NULL WHERE id=?',(escola_id,))
    if 'ano_letivo_auditoria' in _tabelas(cursor):
        cursor.execute('''INSERT INTO ano_letivo_auditoria(escola_id,ano_letivo_id,usuario_id,acao,detalhes)
            VALUES (?,NULL,?,'EXCLUIR_ANO_TESTE',?)''',
            (escola_id,usuario_id,f'Ano {ano_numero}, ID {ano_id}. Turmas sem dados: {len(info["turma_ids"])}; '
                                  f'vínculos de professores removidos: {info["detalhes"]["vinculos_professores"]}; '
                                  f'ano restaurado: {restaurado or "nenhum"}.'))
    return {'ano': ano_numero,'escola_id': escola_id,'restaurado':restaurado,'detalhes':info['detalhes']}


# V36 — reversão restrita à progressão produzida automaticamente pelo sistema.
def analisar_reversao_progressao(cursor, ano_id):
    """Verifica evidências de progressão, bloqueando qualquer lançamento acadêmico externo.

    A inclusão em aluno_matriculas não basta: a linha deve carregar o marcador
    preciso criado por aplicar_progressao(), e deve existir matrícula de origem.
    """
    info = analisar_ano_para_exclusao(cursor, ano_id)
    ano, escola_id = info['ano'], info['escola_id']
    if not int(ano['ativo'] or 0) or int(ano['encerrado'] or 0):
        raise ValueError('A reversão só pode ser feita sobre o ano ativo da escola.')
    anterior = cursor.execute('''SELECT * FROM anos_letivos WHERE escola_id=? AND ano<?
         ORDER BY ano DESC LIMIT 1''', (escola_id, info['ano_numero'])).fetchone()
    if anterior is None:
        raise ValueError('Não existe ano letivo anterior a restaurar.')
    # Exige progressão efetivamente processada; não permite reverter um ano comum.
    tabelas = set(_tabelas(cursor))
    if not {'ano_progressao_turmas','ano_progressao_alunos','aluno_matriculas'} <= tabelas:
        raise ValueError('Histórico da progressão indisponível. Reversão bloqueada.')
    planos = cursor.execute('SELECT COUNT(*) FROM ano_progressao_turmas WHERE ano_destino_id=?', (ano_id,)).fetchone()[0]
    if not planos:
        raise ValueError('O ano não possui plano de progressão verificado.')
    total = cursor.execute('''SELECT COUNT(*) FROM aluno_matriculas WHERE ano_letivo_id=?''',(ano_id,)).fetchone()[0]
    if not total:
        raise ValueError('Não foram encontradas matrículas geradas pela progressão. Use a exclusão normal.')
    prefixo = f'Progressão {info["ano_numero"]} (turma origem '
    linhas = cursor.execute('''SELECT am.id,am.aluno_id,am.turma_id,am.situacao,
            am.observacao,am.data_encerramento,a.escola_id AS estudante_escola,
            a.ano_letivo_id AS estudante_ano,a.turma_id AS estudante_turma,
            ant.id AS origem_matricula_id,ant.turma_id AS origem_turma,
            t.escola_id AS turma_escola,t.ano_letivo_id AS turma_ano
        FROM aluno_matriculas am
        JOIN alunos a ON a.id=am.aluno_id
        JOIN turmas t ON t.id=am.turma_id
        LEFT JOIN aluno_matriculas ant ON ant.aluno_id=am.aluno_id AND ant.ano_letivo_id=?
        WHERE am.ano_letivo_id=?''',(anterior['id'],ano_id)).fetchall()
    if len(linhas)!=total:
        raise ValueError('Matrícula sem identificação do estudante. Reversão bloqueada.')
    for a in linhas:
        # Não eliminar matrícula criada/editada manualmente após a abertura.
        if (not (a['observacao'] or '').startswith(prefixo) or
                a['situacao']!='Cursando' or a['data_encerramento'] is not None or
                int(a['estudante_escola']) != int(escola_id) or
                int(a['turma_escola']) != int(escola_id) or
                int(a['turma_ano']) != int(ano_id) or
                a['estudante_ano'] != ano_id or a['estudante_turma'] != a['turma_id'] or
                a['origem_matricula_id'] is None or a['origem_turma'] is None):
            raise ValueError('Há matrícula alterada ou não originada pela progressão. Nenhum dado será excluído.')
    # Rejeitar outras referências mesmo quando são tabelas novas no banco.
    # As três referências permitidas são exatamente as que serão restauradas/removidas.
    permitidos = {'aluno_matriculas.ano_letivo_id', 'aluno_matriculas.turma_id',
                  'alunos.ano_letivo_id', 'alunos.turma_id'}
    extras={k:v for k,v in info['bloqueios'].items() if k not in permitidos}
    if extras:
        raise ValueError('Há registros de aulas, avaliações ou outros vínculos que impedem a reversão: '+
                         ', '.join(sorted(extras)) + '.')
    # Outras tabelas podem apontar diretamente para a chave da matrícula, não da turma.
    matriculas_ids=[int(r['id']) for r in linhas]
    for tabela in tabelas:
        if tabela in ('aluno_matriculas', 'ano_letivo_auditoria'):continue
        colunas=_colunas(cursor,tabela)
        for fk in cursor.execute(f'PRAGMA foreign_key_list({_q(tabela)})').fetchall():
            if fk[2]=='aluno_matriculas' and fk[3] in colunas:
                marcadores=','.join('?' for _ in matriculas_ids)
                achados=cursor.execute(f'SELECT COUNT(*) FROM {_q(tabela)} WHERE {_q(fk[3])} IN ({marcadores})',
                                      matriculas_ids).fetchone()[0]
                if achados:
                    raise ValueError(f'Há {achados} registro(s) dependentes das matrículas em {tabela}. Reversão bloqueada.')
    return {'ano':ano, 'anterior':dict(anterior), 'info':info, 'matriculas':linhas}


def reverter_ano_com_progressao(cursor, ano_id, usuario_id=None):
    """Executar dentro de BEGIN IMMEDIATE. Em caso de erro, rollback pelo chamador."""
    dados=analisar_reversao_progressao(cursor, ano_id)
    ano=dados['ano']; anterior=dados['anterior']; escola_id=dados['info']['escola_id']
    # Primeiro restaura os ponteiros de alunos; nunca remove os cadastros de estudantes.
    for am in dados['matriculas']:
        cursor.execute('''UPDATE alunos SET ano_letivo_id=?,turma_id=?
            WHERE id=? AND escola_id=? AND ano_letivo_id=? AND turma_id=?''',
            (anterior['id'],am['origem_turma'],am['aluno_id'],escola_id,ano_id,am['turma_id']))
        if cursor.rowcount!=1:
            raise ValueError('Aluno modificado durante a reversão. Operação cancelada.')
        cursor.execute('DELETE FROM aluno_matriculas WHERE id=? AND ano_letivo_id=?',
                       (am['id'],ano_id))
        if cursor.rowcount!=1:
            raise ValueError('Matrícula modificada durante a reversão. Operação cancelada.')
    # Após retirar as matrículas geradas, o validador original precisa confirmar
    # que nenhum vínculo acadêmico desconhecido sobreviveu.
    restante=analisar_ano_para_exclusao(cursor,ano_id)
    if restante['bloqueios']:
        raise ValueError('A reversão foi cancelada por registros restantes: '+
                         ', '.join(sorted(restante['bloqueios'])) + '.')
    resultado=apagar_ano_seguro(cursor,ano_id,usuario_id=usuario_id)
    if resultado['restaurado']!=int(anterior['ano']):
        # Mesmo se houver ano mais antigo ativo, a solicitação é voltar ao ANTERIOR.
        cursor.execute('UPDATE anos_letivos SET ativo=0 WHERE escola_id=? AND id<>?',(escola_id,anterior['id']))
        cursor.execute('UPDATE anos_letivos SET ativo=1,encerrado=0 WHERE id=?',(anterior['id'],))
        cursor.execute('UPDATE escolas SET ano_letivo=? WHERE id=?',(str(anterior['ano']),escola_id))
        resultado['restaurado']=int(anterior['ano'])
    cursor.execute('''INSERT INTO ano_letivo_auditoria
        (escola_id,ano_letivo_id,usuario_id,acao,detalhes)
        VALUES (?,NULL,?,'REVERTER_PROGRESSAO_ANO',?)''',
        (escola_id,usuario_id, f'Excluído ano {ano["ano"]} ({ano_id}); restaurado {anterior["ano"]} ({anterior["id"]}); '
         f'{len(dados["matriculas"])} matrículas de progressão removidas; cadastros e histórico anterior preservados.'))
    resultado['matriculas_revertidas']=len(dados['matriculas'])
    resultado['ano_anterior_id']=anterior['id']
    return resultado
