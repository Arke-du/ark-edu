"""Contexto de ano letivo do aluno, com isolamento pelos vínculos de matrícula.

A seleção não altera matrículas, turma oficial ou situação acadêmica.
"""
import sqlite3


def anos_matriculados(db, aluno_id, escola_id):
    db.row_factory = sqlite3.Row
    return [dict(r) for r in db.execute('''
        SELECT al.id AS ano_letivo_id, al.ano AS ano_letivo,
               al.ativo AS ano_ativo, am.turma_id, t.nome AS turma,
               am.situacao
        FROM aluno_matriculas am
        JOIN anos_letivos al ON al.id=am.ano_letivo_id AND al.escola_id=am.escola_id
        JOIN turmas t ON t.id=am.turma_id AND t.escola_id=am.escola_id
        WHERE am.aluno_id=? AND am.escola_id=?
        ORDER BY al.ativo DESC, al.ano DESC, am.id DESC
    ''',(aluno_id,escola_id))]


def contexto_ano(db, aluno, preferido=None):
    """Só permite exibir um ano/turma que pertença ao estudante autenticado."""
    matriculas=anos_matriculados(db,aluno['id'],aluno['escola_id'])
    escolhido=None
    for m in matriculas:
        if str(m['ano_letivo_id'])==str(preferido):
            escolhido=m
            break
    if not escolhido and matriculas:
        escolhido=matriculas[0]  # ano ativo matriculado; caso contrário, o mais recente
    aluno=dict(aluno)
    aluno['anos_disponiveis']=matriculas
    if escolhido:
        aluno.update({k:escolhido[k] for k in ('ano_letivo_id','ano_letivo','turma_id','turma','situacao')})
    else:
        # Sem vínculo confirmado: não expor dados de turma, provas ou missões.
        aluno.update(ano_letivo_id=None,ano_letivo=None,turma_id=None,turma=None,situacao=None)
    return aluno


def filtro_ano_aplicacao(alias='ap', prova='pr'):
    """Filtro por ano explícito, ou por turma para dados legados sem ano.

    Parâmetros: turma_id, ano_id, ano_id, ano_id, aluno_id, ano_id.
    """
    return f'''{alias}.turma_id=? AND (
         {alias}.ano_letivo_id=?
         OR ({alias}.ano_letivo_id IS NULL AND {prova}.ano_letivo_id=?)
         OR ({alias}.ano_letivo_id IS NULL AND {prova}.ano_letivo_id IS NULL
             AND EXISTS(SELECT 1 FROM turmas t WHERE t.id={alias}.turma_id AND t.ano_letivo_id=?))
         OR ({alias}.ano_letivo_id IS NULL AND {prova}.ano_letivo_id IS NULL
             AND EXISTS(SELECT 1 FROM turmas t WHERE t.id={alias}.turma_id AND t.ano_letivo_id IS NULL)
             AND EXISTS(SELECT 1 FROM aluno_matriculas am
                 WHERE am.turma_id={alias}.turma_id AND am.aluno_id=? AND am.ano_letivo_id=?))
    )'''


def args_filtro_ano(aluno):
    return (aluno['turma_id'],aluno['ano_letivo_id'],aluno['ano_letivo_id'],
            aluno['ano_letivo_id'],aluno['id'],aluno['ano_letivo_id'])


def contexto_ano_atualizado(db, aluno, sessao):
    """Sincroniza a matrícula visível com a abertura de um novo ano vigente.

    Mantém consultas manuais a anos anteriores enquanto o ano ativo não mudar.
    Quando a escola abre outro ano, inicia pela matrícula vigente do estudante.
    Nunca cria matrícula e nunca altera dados acadêmicos.
    """
    matriculas = anos_matriculados(db, aluno['id'], aluno['escola_id'])
    vigente = next((m for m in matriculas if m['ano_ativo']), None)
    if vigente:
        ativo_id = vigente['ano_letivo_id']
        if str(sessao.get('aluno_ano_ativo_visto_id') or '') != str(ativo_id):
            sessao['aluno_ano_ativo_visto_id'] = ativo_id
            sessao['aluno_ano_letivo_id'] = ativo_id
    elif not matriculas:
        sessao.pop('aluno_ano_ativo_visto_id', None)
        sessao.pop('aluno_ano_letivo_id', None)
    return contexto_ano(db, aluno, sessao.get('aluno_ano_letivo_id'))
