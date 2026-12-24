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
