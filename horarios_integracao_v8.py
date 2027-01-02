"""Integração institucional / horários. Operações não alteram anos históricos.

Não converte automaticamente horas anuais em aulas semanais: são medidas distintas.
As associações explícitas de componente_turmas prevalecem sobre a regra por etapa.
"""
from matriz_em_lote import turmas_ano_ativo


def tabelas(con):
    return {r['name'] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def turmas_ativas(con, escola, turmas_autorizadas=None):
    if turmas_autorizadas is None:
        turmas_autorizadas = con.execute('SELECT * FROM turmas WHERE escola_id=? ORDER BY nome', (escola,)).fetchall()
    return list(turmas_ano_ativo(con, escola, turmas_autorizadas))


def componentes_e_ofertas(con, escola, lista):
    """Retorna [(componente, turma_id)] válidos para o ano ativo."""
    cs = [dict(r) for r in con.execute('''SELECT id, nome, etapa_ensino, carga_horaria_semanal,
                    carga_horaria_anual FROM componentes_curriculares
                    WHERE escola_id=? AND ativo=1 ORDER BY etapa_ensino,nome''', (escola,))]
    links = {}
    if 'componente_turmas' in tabelas(con):
        for l in con.execute('''SELECT componente_id, turma_id FROM componente_turmas
                                  WHERE escola_id=?''', (escola,)):
            links.setdefault(l['componente_id'], set()).add(l['turma_id'])
    pares = []
    for c in cs:
        c_link = (links.get(c['id']) or set()) & {t['id'] for t in turmas_ativas(con, escola)}
        for t in lista:
            if str(c['etapa_ensino'] or '').strip().casefold() != str(t['etapa'] or '').strip().casefold():
                continue
            # Quando não há vínculos explícitos, mantém a compatibilidade por etapa.
            if c_link and t['id'] not in c_link:
                continue
            pares.append((c, t['id']))
    return cs, pares


def preencher_matriz_institucional(con, escola, lista):
    """Sincroniza cargas institucionais sem apagar aulas distribuídas."""
    componentes, pares = componentes_e_ofertas(con, escola, lista)
    avisos = 0
    for c, tid in pares:
        carga = max(0, int(c['carga_horaria_semanal'] or 0))
        usadas = con.execute('SELECT COUNT(*) n FROM horario_grade WHERE escola_id=? AND turma_id=? AND componente_id=?', (escola,tid,c['id'])).fetchone()['n']
        if usadas > carga:
            avisos += 1
        con.execute('''INSERT INTO horario_matriz(escola_id,turma_id,componente_id,aulas_semanais)
            VALUES (?,?,?,?) ON CONFLICT(escola_id,turma_id,componente_id)
            DO UPDATE SET aulas_semanais=excluded.aulas_semanais''', (escola,tid,c['id'],carga))
    return avisos


def consultar_curriculo(con, escola):
    """Dados da aba Ver instituição; consulta de ano ativo e totais em segurança."""
    ts = turmas_ativas(con, escola)
    componentes, pares = componentes_e_ofertas(con, escola, ts)
    ids = {t['id'] for t in ts}
    por_turma = {tid: {} for tid in ids}
    matrizes = {}
    if ids and 'horario_matriz' in tabelas(con):
        for r in con.execute('''SELECT turma_id,componente_id,aulas_semanais FROM horario_matriz WHERE escola_id=?''',(escola,)):
            if r['turma_id'] in ids:
                matrizes[(r['turma_id'],r['componente_id'])] = r['aulas_semanais']
    por_componente = {}
    for c, tid in pares:
        semanal = int(c['carga_horaria_semanal'] or 0)
        turma = next(t for t in ts if t['id'] == tid)
        dados = {'id':tid, 'nome':turma['nome'], 'turno': turma['turno'], 'semanal':semanal}
        por_componente.setdefault(c['id'], []).append(dados)
        por_turma[tid][c['id']] = semanal
    resumo_turmas=[]
    for t in ts:
        resumo_turmas.append({'id':t['id'],'nome':t['nome'],'ano':t['ano'],
                              'turno':t['turno'],'etapa':t['etapa'],
                              'componentes':len(por_turma[t['id']]),
                              'aulas':sum(por_turma[t['id']].values())})
    for c in componentes:
        c['turmas'] = por_componente.get(c['id'], [])
    antigas = [dict(t) for t in con.execute('SELECT id,nome,turno,etapa,ano,ano_letivo FROM turmas WHERE escola_id=? ORDER BY ano_letivo DESC,nome', (escola,)) if t['id'] not in ids]
    return {'componentes':componentes,'turmas':resumo_turmas,'arquivadas':antigas,
            'totais':{'turmas':len(ts),'componentes':len(componentes),
                      'vinculos':sum(len(c['turmas']) for c in componentes)}}
