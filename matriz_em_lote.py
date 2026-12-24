"""Matriz curricular / aulas semanais em lote com isolamento por escola e ano.

Apenas as turmas do ano ativo podem ser modificadas; cargas de períodos
anteriores e horários efetivamente alocados são protegidos.
"""


def _etapa(v):
    return str(v or '').strip().casefold()


def turmas_ano_ativo(con, escola_id, turmas_autorizadas):
    """Retorna turmas do ano ativo, sem incluir anos encerrados/planejados."""
    ano = con.execute('''SELECT id, ano FROM anos_letivos
        WHERE escola_id=? AND ativo=1 ORDER BY ano DESC LIMIT 1''', (escola_id,)).fetchone()
    if not ano:
        # Em escolas legadas sem nenhum ano cadastrado ainda é possível operar.
        ha_anos = con.execute('SELECT 1 FROM anos_letivos WHERE escola_id=? LIMIT 1', (escola_id,)).fetchone()
        return list(turmas_autorizadas) if not ha_anos else []
    return [t for t in turmas_autorizadas
            if (t['ano_letivo_id'] is not None and int(t['ano_letivo_id']) == int(ano['id']))
            or (t['ano_letivo_id'] is None and str(t['ano_letivo'] or '') == str(ano['ano']))]


def listar_componentes(con, escola_id):
    return con.execute('''SELECT id, nome, etapa_ensino, carga_horaria_semanal
        FROM componentes_curriculares WHERE escola_id=? AND ativo=1
        ORDER BY etapa_ensino, nome, id''', (escola_id,)).fetchall()


def mapa_cargas(con, escola_id, turma_ids):
    if not turma_ids:
        return {}
    marcadores = ','.join('?' for _ in turma_ids)
    registros = con.execute(f'''SELECT turma_id, componente_id, aulas_semanais FROM horario_matriz
        WHERE escola_id=? AND turma_id IN ({marcadores})''', [escola_id, *turma_ids]).fetchall()
    return {f"{r['turma_id']}:{r['componente_id']}": r['aulas_semanais'] for r in registros}


def aplicar_matriz(con, escola_id, turmas_permitidas, selecionadas, cargas, politica='vazias'):
    """Valida *tudo* antes da escrita. Commit controlado pela rota.

    cargas: dict componente_id -> inteiro [0..40]. Somente componentes passados
    são alterados. Em 'vazias', registros com carga positiva ficam intocados.
    Em 'substituir', substitui mesmo que já configurados, desde que não remova
    aulas já alocadas na grade.
    """
    if politica not in ('vazias', 'substituir'):
        raise ValueError('Escolha como aplicar as configurações existentes.')
    try:
        turma_ids = [int(t) for t in selecionadas]
    except (ValueError, TypeError):
        raise ValueError('Seleção de turmas inválida.')
    if not turma_ids or len(turma_ids) > 300 or len(set(turma_ids)) != len(turma_ids):
        raise ValueError('Selecione de 1 a 300 turmas, sem duplicidades.')
    permitido = {int(t['id']): t for t in turmas_permitidas}
    if any(tid not in permitido for tid in turma_ids):
        raise ValueError('Uma turma não pertence ao ano letivo ativo desta instituição.')
    if not cargas or len(cargas) > 120:
        raise ValueError('Informe a carga semanal de pelo menos um componente.')
    try:
        valores = {int(cid): int(valor) for cid, valor in cargas.items()}
    except (ValueError, TypeError):
        raise ValueError('Há cargas horárias inválidas.')
    if any(not (0 <= valor <= 40) for valor in valores.values()):
        raise ValueError('A quantidade de aulas deve estar entre 0 e 40.')
    componentes = {int(c['id']): c for c in listar_componentes(con, escola_id)}
    if any(cid not in componentes for cid in valores):
        raise ValueError('Um componente não pertence à instituição ou está inativo.')

    grupos = [(tid, cid, quantidade) for tid in turma_ids for cid, quantidade in valores.items()
              if _etapa(permitido[tid]['etapa']) == _etapa(componentes[cid]['etapa_ensino'])]
    if not grupos:
        raise ValueError('Nenhuma turma selecionada possui uma etapa compatível com os componentes informados.')
    if len(grupos) > 10000:
        raise ValueError('O lote excedeu a quantidade permitida de alterações.')

    anteriores = mapa_cargas(con, escola_id, turma_ids)
    alterar = []
    ignoradas = 0
    for tid, cid, qtd in grupos:
        antiga = anteriores.get(f'{tid}:{cid}')
        if politica == 'vazias' and antiga is not None and antiga > 0:
            ignoradas += 1
            continue
        # Não reduzir carga abaixo de aulas já distribuídas na grade.
        registradas = con.execute('''SELECT COUNT(*) AS n FROM horario_grade
            WHERE escola_id=? AND turma_id=? AND componente_id=?''', (escola_id, tid, cid)).fetchone()['n']
        if qtd < registradas:
            t = permitido[tid]
            c = componentes[cid]
            raise ValueError(f'Não é possível reduzir {c["nome"]} em {t["nome"]} para {qtd} aula(s): '
                             f'já existem {registradas} aula(s) distribuídas no horário.')
        alterar.append((escola_id, tid, cid, qtd))

    con.executemany('''INSERT INTO horario_matriz(escola_id,turma_id,componente_id,aulas_semanais)
        VALUES (?,?,?,?) ON CONFLICT(escola_id,turma_id,componente_id)
        DO UPDATE SET aulas_semanais=excluded.aulas_semanais''', alterar)
    # A oferta curricular passa a contemplar essas turmas, sem remover vínculos antigos.
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='componente_turmas'").fetchone():
        con.executemany('''INSERT OR IGNORE INTO componente_turmas(escola_id, componente_id, turma_id)
            VALUES (?,?,?)''', [(escola_id, cid, tid) for _, tid, cid, _ in alterar])
    return {'gravadas': len(alterar), 'preservadas': ignoradas,
            'turmas': len(turma_ids), 'componentes': len(valores), 'pares_compativeis': len(grupos)}
