"""Regras transacionais de renovação e transferência de matrículas da Plataforma Educacional.

A tabela aluno_matriculas preserva a matrícula por ano; alunos.* é um
atalho para a matrícula atual, não o histórico.
"""
import re


ETAPA_INICIAIS = 'Ensino Fundamental - Anos Iniciais'
ETAPA_FINAIS = 'Ensino Fundamental - Anos Finais'
ETAPA_MEDIO = 'Ensino Médio'


def identificacao_turma(nome):
    """A série é armazenada separadamente; conserva a identificação da turma."""
    texto = (nome or '').strip()
    while True:
        novo = re.sub(r'^\d+\s*[º°ªoa]?\s*(?:ano|série|serie)\b\s*[-/–:]?\s*', '', texto, flags=re.I).strip()
        if not novo or novo == texto:
            return texto
        texto = novo


def nome_completo_turma(serie, nome):
    serie = str(serie or "").strip()
    nome = identificacao_turma(nome)
    if not nome or not serie or nome.casefold() == serie.casefold():
        return nome
    return f"{serie} {nome}".strip()


def corrigir_identificacoes_ativas(cursor):
    """Corrige somente turmas de anos ativos, sem modificar IDs ou históricos."""
    linhas = cursor.execute('''SELECT t.id,t.nome,t.etapa,t.ano,t.turno,t.escola_id,t.ano_letivo_id
        FROM turmas t JOIN anos_letivos a ON a.id=t.ano_letivo_id
        WHERE a.ativo=1 AND a.encerrado=0''').fetchall()
    def chave(r):
        return (r[5],r[6],*(str(v or '').strip().casefold() for v in (r[2],r[3],r[4],identificacao_turma(r[1]))))
    from collections import Counter
    contagem = Counter(chave(r) for r in linhas)
    for r in linhas:
        nome = nome_completo_turma(r[3], r[1])
        if nome == r[1]: continue
        if contagem[chave(r)] > 1:
            print(f'Conflito de identificação: turma {r[0]}; correção ignorada.')
            continue
        cursor.execute('UPDATE turmas SET nome=? WHERE id=?',(nome,r[0]))


def destino_progressao(etapa, serie, situacao='Cursando'):
    """Retorna (etapa, serie) ou None quando não há progressão determinística."""
    serie = (serie or '').strip()
    etapa = (etapa or '').strip()
    if (situacao or '').strip().casefold() == 'reprovado':
        return etapa, serie
    numero = re.fullmatch(r'([1-9])\s*[º°oªa]?\s*Ano', serie, re.IGNORECASE)
    if numero:
        n = int(numero.group(1))
        if n < 9:
            novo = n + 1
            return (ETAPA_INICIAIS if novo <= 5 else ETAPA_FINAIS), f'{novo}º Ano'
        return ETAPA_MEDIO, '1ª Série'
    serie_em = re.fullmatch(r'([1-3])\s*[ªaº°]?\s*Série', serie, re.IGNORECASE)
    if serie_em:
        n = int(serie_em.group(1))
        return (ETAPA_MEDIO, f'{n+1}ª Série') if n < 3 else None
    return None


def renovar_matriculas(cursor, escola_id, ano_origem_id, ano_destino_id, numero_ano_destino):
    """Promove alunos ativos, sem duplicar matrículas e sem alterar registros antigos.

    A promoção é sempre uma decisão explícita do gestor. Alunos sem
    progressão determinística (incluindo 3ª série do EM e EJA) não são movidos.
    """
    cursor.execute('''SELECT t.id, t.nome, t.etapa, t.ano, t.turno
                      FROM turmas t WHERE t.escola_id=? AND t.ano_letivo_id=?
                      ORDER BY t.id''', (escola_id, ano_origem_id))
    turmas = cursor.fetchall()
    resultado = {'promovidos': 0, 'ja_matriculados': 0, 'ignorados': 0,
                 'turmas_criadas': 0, 'repetentes': 0}
    destinos = {}
    for turma in turmas:
        # Matrículas oficiais têm prioridade sobre cadastros legados.
        cursor.execute('''SELECT am.aluno_id AS id, am.situacao
                          FROM aluno_matriculas am
                          JOIN alunos a ON a.id=am.aluno_id
                          WHERE am.escola_id=? AND am.ano_letivo_id=? AND am.turma_id=?
                          UNION ALL
                          SELECT a.id, 'Cursando' FROM alunos a
                          WHERE a.escola_id=? AND a.ano_letivo_id=? AND a.turma_id=?
                          AND NOT EXISTS (SELECT 1 FROM aluno_matriculas am
                                          WHERE am.aluno_id=a.id AND am.ano_letivo_id=?)''',
                       (escola_id, ano_origem_id, turma['id'],
                        escola_id, ano_origem_id, turma['id'], ano_origem_id))
        alunos = cursor.fetchall()
        for aluno in alunos:
            situacao = (aluno['situacao'] or 'Cursando').strip().casefold()
            if situacao in {'transferido', 'cancelado', 'evadido', 'concluído',
                            'concluido', 'desistente', 'falecido'}:
                resultado['ignorados'] += 1
                continue
            destino = destino_progressao(turma['etapa'], turma['ano'], situacao)
            if not destino:
                resultado['ignorados'] += 1
                continue
            cursor.execute('SELECT 1 FROM aluno_matriculas WHERE aluno_id=? AND ano_letivo_id=?',
                           (aluno['id'], ano_destino_id))
            if cursor.fetchone():
                resultado['ja_matriculados'] += 1
                continue
            etapa, serie = destino
            chave = (nome_completo_turma(serie, turma['nome']).casefold(), etapa.casefold(),
                     serie.casefold(), (turma['turno'] or '').strip().casefold())
            if chave not in destinos:
                cursor.execute('''SELECT id FROM turmas WHERE escola_id=? AND ano_letivo_id=?
                                  AND LOWER(TRIM(nome))=? AND LOWER(TRIM(etapa))=?
                                  AND LOWER(TRIM(ano))=? AND LOWER(TRIM(turno))=? LIMIT 1''',
                               (escola_id, ano_destino_id, *chave))
                existente = cursor.fetchone()
                if existente:
                    destinos[chave] = existente['id']
                else:
                    cursor.execute('''INSERT INTO turmas
                                      (nome, etapa, ano, turno, escola_id, ano_letivo, ano_letivo_id)
                                      VALUES (?, ?, ?, ?, ?, ?, ?)''',
                                   (nome_completo_turma(serie, turma['nome']), etapa, serie, turma['turno'],
                                    escola_id, numero_ano_destino, ano_destino_id))
                    destinos[chave] = cursor.lastrowid
                    resultado['turmas_criadas'] += 1
            nova_turma_id = destinos[chave]
            cursor.execute('''INSERT INTO aluno_matriculas
                              (aluno_id, escola_id, ano_letivo_id, turma_id, situacao, observacao)
                              VALUES (?, ?, ?, ?, 'Cursando', ?)''',
                           (aluno['id'], escola_id, ano_destino_id, nova_turma_id,
                            f'Renovação do ano letivo {numero_ano_destino} a partir da turma {turma["id"]}.'))
            cursor.execute('''UPDATE alunos SET turma_id=?, ano_letivo_id=?
                              WHERE id=? AND escola_id=?''',
                           (nova_turma_id, ano_destino_id, aluno['id'], escola_id))
            resultado['promovidos'] += 1
            if situacao == 'reprovado':
                resultado['repetentes'] += 1
    return resultado


def transferir_aluno(cursor, *, aluno_id, turma_origem_id, turma_destino_id,
                     escola_id, ano_letivo_id, usuario_id, observacao=''):
    """Transfere dentro da mesma escola e ano ativo; mantém aluno e histórico de provas."""
    if turma_origem_id == turma_destino_id:
        raise ValueError('Selecione uma turma de destino diferente da turma atual.')
    cursor.execute('''SELECT id, escola_id, ano_letivo_id FROM turmas
                      WHERE id IN (?, ?)''', (turma_origem_id, turma_destino_id))
    turmas = {r['id']: r for r in cursor.fetchall()}
    if (len(turmas) != 2 or any(t['escola_id'] != escola_id or
                               t['ano_letivo_id'] != ano_letivo_id for t in turmas.values())):
        raise ValueError('A transferência exige duas turmas da mesma instituição e ano letivo.')
    cursor.execute('''SELECT id FROM anos_letivos WHERE id=? AND escola_id=?
                      AND ativo=1 AND encerrado=0''', (ano_letivo_id, escola_id))
    if not cursor.fetchone():
        raise ValueError('Não é possível transferir estudantes em um ano encerrado.')
    cursor.execute('''SELECT id, turma_id, ano_letivo_id FROM alunos
                      WHERE id=? AND escola_id=?''', (aluno_id, escola_id))
    aluno = cursor.fetchone()
    if not aluno:
        raise ValueError('Aluno não encontrado na instituição.')
    cursor.execute('''SELECT id, turma_id, situacao FROM aluno_matriculas
                      WHERE aluno_id=? AND ano_letivo_id=?''', (aluno_id, ano_letivo_id))
    matricula = cursor.fetchone()
    origem_real = matricula['turma_id'] if matricula else aluno['turma_id']
    if origem_real != turma_origem_id or (not matricula and aluno['ano_letivo_id'] != ano_letivo_id):
        raise ValueError('O aluno já não está matriculado nesta turma. Recarregue a página.')
    if matricula and (matricula['situacao'] or '').casefold() in {'cancelado', 'transferido'}:
        raise ValueError('A matrícula não está ativa para transferência.')
    if matricula:
        cursor.execute('''UPDATE aluno_matriculas SET turma_id=?,
                          observacao=COALESCE(observacao, '') || ? WHERE id=?''',
                       (turma_destino_id,
                        f' | Transferência da turma {turma_origem_id} para {turma_destino_id}.',
                        matricula['id']))
    else:
        cursor.execute('''INSERT INTO aluno_matriculas
                          (aluno_id, escola_id, ano_letivo_id, turma_id, situacao)
                          VALUES (?, ?, ?, ?, 'Cursando')''',
                       (aluno_id, escola_id, ano_letivo_id, turma_destino_id))
    cursor.execute('''UPDATE alunos SET turma_id=?, ano_letivo_id=?
                      WHERE id=? AND escola_id=?''',
                   (turma_destino_id, ano_letivo_id, aluno_id, escola_id))
    cursor.execute('''INSERT INTO aluno_transferencias
                      (aluno_id, escola_id, ano_letivo_id, turma_origem_id,
                       turma_destino_id, usuario_id, observacao)
                      VALUES (?, ?, ?, ?, ?, ?, ?)''',
                   (aluno_id, escola_id, ano_letivo_id, turma_origem_id,
                    turma_destino_id, usuario_id, observacao.strip()[:500]))
