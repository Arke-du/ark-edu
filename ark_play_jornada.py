"""ARK PLAY V37 - Jornada de Aprendizagem.

Entidades isoladas no SQLite pedagógico já utilizado pelo ARK PLAY.
Nenhuma alteração em boletins, matrículas, notas ou frequências oficiais.
"""
from contextlib import closing
from datetime import datetime
import sqlite3

from flask import abort, flash, redirect, render_template, request, url_for


METAS_MEDALHAS = (
    ('bronze', 'Primeiros passos', 'Bronze', 1, 'Conclua sua primeira etapa.'),
    ('prata', 'Caminho do conhecimento', 'Prata', 3, 'Conclua três etapas.'),
    ('ouro', 'Explorador dedicado', 'Ouro', 5, 'Conclua cinco etapas.'),
    ('diamante', 'Mestre da Jornada', 'Diamante', 10, 'Conclua dez etapas.'),
)


def criar_tabelas_jornada(db):
    """DDL idempotente; não toca nas tabelas escolares ou missões existentes."""
    db.executescript('''
    CREATE TABLE IF NOT EXISTS jornada_trilhas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        escola_id INTEGER NOT NULL,
        turma_id INTEGER NOT NULL,
        componente_id INTEGER NOT NULL,
        disciplina TEXT NOT NULL,
        titulo TEXT NOT NULL,
        descricao TEXT NOT NULL DEFAULT '',
        minimo_percent INTEGER NOT NULL DEFAULT 70 CHECK(minimo_percent BETWEEN 0 AND 100),
        sequencial INTEGER NOT NULL DEFAULT 1 CHECK(sequencial IN (0,1)),
        publicada INTEGER NOT NULL DEFAULT 0 CHECK(publicada IN (0,1)),
        publicada_antes INTEGER NOT NULL DEFAULT 0 CHECK(publicada_antes IN (0,1)),
        criado_por INTEGER NOT NULL,
        criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS jornada_etapas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        trilha_id INTEGER NOT NULL,
        ordem INTEGER NOT NULL,
        titulo TEXT NOT NULL,
        descricao TEXT NOT NULL DEFAULT '',
        habilidade TEXT NOT NULL DEFAULT '',
        descritor TEXT NOT NULL DEFAULT '',
        minimo_percent INTEGER NOT NULL DEFAULT 70 CHECK(minimo_percent BETWEEN 0 AND 100),
        UNIQUE(trilha_id,ordem),
        FOREIGN KEY(trilha_id) REFERENCES jornada_trilhas(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS jornada_etapa_missoes (
        etapa_id INTEGER NOT NULL,
        missao_id INTEGER NOT NULL,
        PRIMARY KEY(etapa_id,missao_id),
        FOREIGN KEY(etapa_id) REFERENCES jornada_etapas(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS jornada_medalhas (
        aluno_id INTEGER NOT NULL,
        escola_id INTEGER NOT NULL,
        turma_id INTEGER NOT NULL,
        codigo TEXT NOT NULL,
        criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(aluno_id,escola_id,turma_id,codigo)
    );
    CREATE TABLE IF NOT EXISTS jornada_praticas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        etapa_id INTEGER NOT NULL,
        aluno_id INTEGER NOT NULL,
        acertos INTEGER NOT NULL,
        total INTEGER NOT NULL,
        criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS ix_jornada_turma ON jornada_trilhas(escola_id,turma_id,publicada);
    CREATE INDEX IF NOT EXISTS ix_jornada_etapas_trilha ON jornada_etapas(trilha_id,ordem);
    CREATE INDEX IF NOT EXISTS ix_jornada_medalhas_aluno ON jornada_medalhas(escola_id,turma_id,aluno_id);
    CREATE INDEX IF NOT EXISTS ix_jornada_praticas_aluno ON jornada_praticas(etapa_id,aluno_id);
    ''')
    # Compatibilidade com instalações que já possuam o primeiro esquema V37.
    colunas={r[1] for r in db.execute('PRAGMA table_info(jornada_trilhas)')}
    if 'publicada_antes' not in colunas:
        db.execute('ALTER TABLE jornada_trilhas ADD COLUMN publicada_antes INTEGER NOT NULL DEFAULT 0')


def nivel_jornada(pontos):
    """Níveis sem recompensas adicionais: a pontuação original é preservada."""
    faixas=((900,5,'Mestre da Jornada'),(500,4,'Estrategista'),
            (250,3,'Aprendiz'),(100,2,'Explorador'),(0,1,'Iniciante'))
    return next((nivel,nome) for minimo,nivel,nome in faixas if pontos >= minimo)


def trilha_tem_respostas(gam, trilha_id):
    return bool(gam.execute('''SELECT 1 FROM jornada_etapas e
        JOIN jornada_etapa_missoes em ON em.etapa_id=e.id
        JOIN respostas r ON r.missao_id=em.missao_id WHERE e.trilha_id=? LIMIT 1''',
        (trilha_id,)).fetchone())


def _db_missoes_etapa(gam, etapa_id):
    return gam.execute('''SELECT m.id,m.titulo,m.modo,m.publicada,m.inicio_em,m.fim_em,
        (SELECT COUNT(*) FROM itens i WHERE i.missao_id=m.id) total
        FROM jornada_etapa_missoes em JOIN missoes m ON m.id=em.missao_id
        WHERE em.etapa_id=? ORDER BY m.id''', (etapa_id,)).fetchall()


def avaliar_etapa(gam, etapa, aluno_id):
    """Uma etapa só se conclui com TODAS as missões e aproveitamento mínimo."""
    missoes = _db_missoes_etapa(gam, etapa['id'])
    total = feitas = acertos = 0
    todas = bool(missoes)
    missoes_status = []
    for m in missoes:
        r = gam.execute('''SELECT COUNT(*) respondidas, COALESCE(SUM(acertou),0) corretas
                 FROM respostas WHERE missao_id=? AND aluno_id=?''', (m['id'], aluno_id)).fetchone()
        qtd, correto = int(r['respondidas']), int(r['corretas'])
        completas = m['total'] > 0 and qtd >= m['total']
        total += int(m['total']); feitas += min(qtd,int(m['total'])); acertos += correto
        todas = todas and completas
        missoes_status.append(dict(id=m['id'],titulo=m['titulo'],total=m['total'],feitas=qtd,
                                   completas=completas,publicada=bool(m['publicada'])))
    taxa_inicial = round(100*acertos/total) if total else 0
    pratica=gam.execute('''SELECT MAX(CASE WHEN total>0 THEN 100.0*acertos/total ELSE 0 END)
        FROM jornada_praticas WHERE etapa_id=? AND aluno_id=?''',(etapa['id'],aluno_id)).fetchone()[0]
    taxa = max(taxa_inicial, round(pratica) if pratica is not None else 0)
    concluida = bool(total and todas and taxa >= etapa['minimo_percent'])
    repeticao=gam.execute('''SELECT COUNT(DISTINCT r.missao_id) missoes,
        COUNT(DISTINCT date(r.criado_em)) dias,COUNT(*) acertos
        FROM jornada_etapa_missoes em JOIN respostas r ON r.missao_id=em.missao_id
        WHERE em.etapa_id=? AND r.aluno_id=? AND r.acertou=1''',(etapa['id'],aluno_id)).fetchone()
    dominio_consolidado=bool(concluida and repeticao['acertos']>=2 and
                            (repeticao['missoes']>=2 or repeticao['dias']>=2))
    return dict(etapa_id=etapa['id'], titulo=etapa['titulo'], descricao=etapa['descricao'],
                habilidade=etapa['habilidade'],descritor=etapa['descritor'],
                minimo_percent=etapa['minimo_percent'],
                total=total,feitas=feitas,acertos=acertos,taxa=taxa,
                taxa_inicial=taxa_inicial,precisa_praticar=bool(total and todas and not concluida),
                concluida=concluida,dominio_consolidado=dominio_consolidado,
                missoes=missoes_status)


def avaliar_trilha(gam, trilha, aluno_id):
    etapas = gam.execute('SELECT * FROM jornada_etapas WHERE trilha_id=? ORDER BY ordem,id',(trilha['id'],)).fetchall()
    resultado=[]
    anterior_concluida=True
    for pos, etapa in enumerate(etapas,1):
        e=avaliar_etapa(gam, etapa, aluno_id)
        e['ordem']=pos
        e['status']=('dominio_consolidado' if e['dominio_consolidado'] else
                    'concluida' if e['concluida'] else
                    'bloqueada' if trilha['sequencial'] and not anterior_concluida else
                    'em_andamento' if e['feitas'] else 'disponivel')
        anterior_concluida=e['concluida']
        resultado.append(e)
    concluidas=sum(1 for e in resultado if e['concluida'])
    return dict(id=trilha['id'],titulo=trilha['titulo'],descricao=trilha['descricao'],
                disciplina=trilha['disciplina'],turma_id=trilha['turma_id'],
                total=len(resultado),concluidas=concluidas,
                percentual=round(100*concluidas/len(resultado)) if resultado else 0,
                completa=bool(resultado and concluidas==len(resultado)),etapas=resultado)


def _trilhas_aluno(gam, escola_id, turma_id):
    return gam.execute('''SELECT * FROM jornada_trilhas
        WHERE escola_id=? AND turma_id=? AND publicada=1 ORDER BY id DESC''',
        (escola_id,turma_id)).fetchall()


def atualizar_medalhas_jornada(gam, aluno_id, escola_id, turma_id):
    """Idempotente e sem pontos extras: usa exclusivamente respostas já existentes."""
    trilhas=[avaliar_trilha(gam,t,aluno_id) for t in _trilhas_aluno(gam,escola_id,turma_id)]
    etapas_concluidas=sum(t['concluidas'] for t in trilhas)
    novas=[]
    def registrar(codigo, quando):
        if quando:
            r=gam.execute('''INSERT OR IGNORE INTO jornada_medalhas
                (aluno_id,escola_id,turma_id,codigo) VALUES(?,?,?,?)''',
                (aluno_id,escola_id,turma_id,codigo))
            if r.rowcount: novas.append(codigo)
    for codigo, _nome, _tier, meta, _texto in METAS_MEDALHAS:
        registrar(codigo,etapas_concluidas >= meta)
    registrar('primeira_trilha',any(t['completa'] for t in trilhas))
    for t in trilhas:
        registrar('trilha_'+str(t['id']),t['completa'])
    return novas


def registrar_jornada(app, escolar, progresso, csrf, verificar_csrf, estudante, staff,
                      turma_autorizada, disciplina_autorizada, turmas_staff,
                      questao_por_ref, questao_publica, ler_resposta):
    """Registra interfaces de professor e estudante com escopo existente da Plataforma Educacional."""

    def trilha_staff(db,gam,pessoa,trilha_id):
        trilha=gam.execute('SELECT * FROM jornada_trilhas WHERE id=?',(trilha_id,)).fetchone()
        if not trilha: abort(404)
        disciplina_autorizada(db,pessoa,trilha['turma_id'],trilha['componente_id'])
        return trilha

    def trilha_aluno(gam,aluno,trilha_id):
        trilha=gam.execute('''SELECT * FROM jornada_trilhas WHERE id=? AND escola_id=?
                         AND turma_id=? AND publicada=1''',(trilha_id,aluno['escola_id'],aluno['turma_id'])).fetchone()
        if not trilha: abort(404)
        return trilha

    @app.get('/ark-play/pedagogico/trilhas')
    def ark_jornada_professor():
        with closing(escolar()) as db,closing(progresso()) as gam:
            pessoa=staff(db)
            turmas=turmas_staff(db,pessoa)
            turmas_por_id={t['id']:t for t in turmas}
            registros=[]
            for t in gam.execute('SELECT * FROM jornada_trilhas ORDER BY id DESC'):
                if t['turma_id'] not in turmas_por_id: continue
                # Não revelar trilhas de disciplina sem vínculo.
                try: disciplina_autorizada(db,pessoa,t['turma_id'],t['componente_id'])
                except Exception as ex:
                    if getattr(ex,'code',None)==403: continue
                    raise
                total=gam.execute('SELECT COUNT(*) FROM jornada_etapas WHERE trilha_id=?',(t['id'],)).fetchone()[0]
                registros.append(dict(t,etapas=total,turma_nome=turmas_por_id[t['turma_id']]['nome'],
                                      escola_nome=turmas_por_id[t['turma_id']]['escola_nome']))
            return render_template('ark_play/jornada_professor.html',pessoa=pessoa,
                                   trilhas=registros,turmas=turmas,csrf=csrf())

    @app.route('/ark-play/pedagogico/trilhas/nova',methods=['GET','POST'])
    def ark_jornada_criar():
        with closing(escolar()) as db,closing(progresso()) as gam:
            pessoa=staff(db); turmas=turmas_staff(db,pessoa)
            try: tid=int(request.values.get('turma_id','0') or 0)
            except ValueError: abort(400)
            turma=None; comps=[]
            if tid:
                turma=turma_autorizada(db,pessoa,tid)
                comps=db.execute('SELECT id,nome FROM componentes_curriculares WHERE escola_id=? AND ativo=1 ORDER BY nome',
                                 (turma['escola_id'],)).fetchall()
                if pessoa['cargo'] in ('Professor','Professor Autônomo'):
                    permitidas=[]
                    for c in comps:
                        try: disciplina_autorizada(db,pessoa,tid,c['id']);permitidas.append(c)
                        except Exception as ex:
                            if getattr(ex,'code',None)!=403:raise
                    comps=permitidas
            if request.method=='POST':
                verificar_csrf()
                try: cid=int(request.form.get('componente_id','0') or 0)
                except ValueError: abort(400)
                turma,componente=disciplina_autorizada(db,pessoa,tid,cid)
                titulo=(request.form.get('titulo') or '').strip()[:120]
                descricao=(request.form.get('descricao') or '').strip()[:900]
                try: minimo=int(request.form.get('minimo_percent','70'))
                except ValueError: abort(400)
                if len(titulo)<4 or minimo<0 or minimo>100:
                    flash('Informe o nome da trilha e um percentual entre 0 e 100%.','erro')
                else:
                    res=gam.execute('''INSERT INTO jornada_trilhas
                       (escola_id,turma_id,componente_id,disciplina,titulo,descricao,minimo_percent,sequencial,criado_por)
                       VALUES (?,?,?,?,?,?,?,?,?)''',(turma['escola_id'],tid,cid,componente['nome'],titulo,descricao,
                       minimo,1 if request.form.get('sequencial')=='1' else 0,pessoa['id']))
                    gam.commit()
                    flash('Trilha criada como rascunho. Adicione etapas e missões antes de publicar.','success')
                    return redirect(url_for('ark_jornada_editar',trilha_id=res.lastrowid))
            return render_template('ark_play/jornada_criar.html',csrf=csrf(),turmas=turmas,
                                   comps=comps,tid=tid)

    @app.route('/ark-play/pedagogico/trilhas/<int:trilha_id>',methods=['GET','POST'])
    def ark_jornada_editar(trilha_id):
        with closing(escolar()) as db,closing(progresso()) as gam:
            pessoa=staff(db);trilha=trilha_staff(db,gam,pessoa,trilha_id)
            if request.method=='POST':
                verificar_csrf()
                acao=request.form.get('acao','')
                mutacoes={'adicionar_etapa','vincular_missao','retirar_missao',
                          'editar_etapa','mover_etapa','excluir_etapa'}
                if acao in mutacoes and trilha['publicada']:
                    flash('Retire a trilha de publicação antes de editar as etapas.','erro')
                    return redirect(url_for('ark_jornada_editar',trilha_id=trilha_id))
                if acao in mutacoes and trilha['publicada_antes'] and trilha_tem_respostas(gam,trilha_id):
                    flash('Esta trilha já possui respostas. Para preservar as conquistas, crie uma nova versão da jornada.','erro')
                    return redirect(url_for('ark_jornada_editar',trilha_id=trilha_id))
                if acao=='adicionar_etapa':
                    titulo=(request.form.get('titulo') or '').strip()[:120]
                    descricao=(request.form.get('descricao') or '').strip()[:600]
                    habilidade=(request.form.get('habilidade') or '').strip()[:130]
                    descritor=(request.form.get('descritor') or '').strip()[:130]
                    try: minimo=int(request.form.get('minimo_percent',trilha['minimo_percent']))
                    except ValueError: abort(400)
                    quantidade=gam.execute('SELECT COUNT(*) FROM jornada_etapas WHERE trilha_id=?',(trilha_id,)).fetchone()[0]
                    if len(titulo)<3 or not 0<=minimo<=100 or quantidade>=30:
                        flash('Etapa inválida. Limite de 30 etapas por trilha.','erro')
                    else:
                        gam.execute('''INSERT INTO jornada_etapas
                          (trilha_id,ordem,titulo,descricao,habilidade,descritor,minimo_percent)
                          VALUES(?,?,?,?,?,?,?)''',(trilha_id,quantidade+1,titulo,descricao,habilidade,descritor,minimo))
                        gam.commit();flash('Etapa adicionada. Vincule uma missão.','success')
                elif acao=='vincular_missao':
                    try: etapa_id=int(request.form.get('etapa_id','0'));missao_id=int(request.form.get('missao_id','0'))
                    except ValueError: abort(400)
                    etapa=gam.execute('SELECT * FROM jornada_etapas WHERE id=? AND trilha_id=?',(etapa_id,trilha_id)).fetchone()
                    missao=gam.execute('''SELECT * FROM missoes WHERE id=? AND turma_id=? AND escola_id=? AND componente_id=?''',
                                       (missao_id,trilha['turma_id'],trilha['escola_id'],trilha['componente_id'])).fetchone()
                    if not etapa or not missao: abort(403)
                    gam.execute('INSERT OR IGNORE INTO jornada_etapa_missoes(etapa_id,missao_id) VALUES(?,?)',(etapa_id,missao_id))
                    gam.commit();flash('Missão vinculada à etapa.','success')
                elif acao=='retirar_missao':
                    try: etapa_id=int(request.form.get('etapa_id','0'));missao_id=int(request.form.get('missao_id','0'))
                    except ValueError: abort(400)
                    etapa=gam.execute('SELECT 1 FROM jornada_etapas WHERE id=? AND trilha_id=?',(etapa_id,trilha_id)).fetchone()
                    if not etapa:abort(403)
                    if gam.execute('SELECT 1 FROM respostas WHERE missao_id=? LIMIT 1',(missao_id,)).fetchone():
                        flash('Missão já respondida: o vínculo foi preservado para não alterar o histórico.','erro')
                    else:
                        gam.execute('DELETE FROM jornada_etapa_missoes WHERE etapa_id=? AND missao_id=?',(etapa_id,missao_id))
                        gam.commit();flash('Vínculo removido.','success')
                elif acao=='editar_etapa':
                    try: etapa_id=int(request.form.get('etapa_id','0'))
                    except ValueError: abort(400)
                    etapa=gam.execute('SELECT 1 FROM jornada_etapas WHERE id=? AND trilha_id=?',(etapa_id,trilha_id)).fetchone()
                    if not etapa: abort(403)
                    titulo=(request.form.get('titulo') or '').strip()[:120]
                    descricao=(request.form.get('descricao') or '').strip()[:600]
                    habilidade=(request.form.get('habilidade') or '').strip()[:130]
                    descritor=(request.form.get('descritor') or '').strip()[:130]
                    try: minimo=int(request.form.get('minimo_percent','70'))
                    except ValueError: abort(400)
                    if len(titulo)<3 or not 0<=minimo<=100:
                        flash('Informe um nome e uma meta de 0 a 100%.','erro')
                    else:
                        gam.execute('''UPDATE jornada_etapas SET titulo=?,descricao=?,habilidade=?,descritor=?,
                            minimo_percent=? WHERE id=? AND trilha_id=?''',
                            (titulo,descricao,habilidade,descritor,minimo,etapa_id,trilha_id))
                        gam.commit();flash('Etapa atualizada.','success')
                elif acao=='excluir_etapa':
                    try: etapa_id=int(request.form.get('etapa_id','0'))
                    except ValueError: abort(400)
                    etapa=gam.execute('SELECT ordem FROM jornada_etapas WHERE id=? AND trilha_id=?',(etapa_id,trilha_id)).fetchone()
                    if not etapa: abort(403)
                    gam.execute('DELETE FROM jornada_etapa_missoes WHERE etapa_id=?',(etapa_id,))
                    gam.execute('DELETE FROM jornada_etapas WHERE id=? AND trilha_id=?',(etapa_id,trilha_id))
                    restantes=gam.execute('SELECT id FROM jornada_etapas WHERE trilha_id=? ORDER BY ordem',(trilha_id,)).fetchall()
                    for pos,r in enumerate(restantes,1):gam.execute('UPDATE jornada_etapas SET ordem=? WHERE id=?',(1000+pos,r['id']))
                    for pos,r in enumerate(restantes,1):gam.execute('UPDATE jornada_etapas SET ordem=? WHERE id=?',(pos,r['id']))
                    gam.commit();flash('Etapa excluída do rascunho.','success')
                elif acao=='mover_etapa':
                    try: etapa_id=int(request.form.get('etapa_id','0'))
                    except ValueError: abort(400)
                    direcao=request.form.get('direcao')
                    if direcao not in ('subir','descer'): abort(400)
                    atual=gam.execute('SELECT id,ordem FROM jornada_etapas WHERE id=? AND trilha_id=?',(etapa_id,trilha_id)).fetchone()
                    if not atual: abort(403)
                    destino=gam.execute('SELECT id,ordem FROM jornada_etapas WHERE trilha_id=? AND ordem=?',
                        (trilha_id,atual['ordem']+(-1 if direcao=='subir' else 1))).fetchone()
                    if destino:
                        gam.execute('UPDATE jornada_etapas SET ordem=-? WHERE id=?',(atual['ordem'],atual['id']))
                        gam.execute('UPDATE jornada_etapas SET ordem=? WHERE id=?',(atual['ordem'],destino['id']))
                        gam.execute('UPDATE jornada_etapas SET ordem=? WHERE id=?',(destino['ordem'],atual['id']))
                        gam.commit()
                elif acao=='publicar':
                    etapas=gam.execute('SELECT id FROM jornada_etapas WHERE trilha_id=?',(trilha_id,)).fetchall()
                    completas=bool(etapas) and all(_db_missoes_etapa(gam,e['id']) for e in etapas)
                    if not completas:
                        flash('Para publicar, todas as etapas precisam conter pelo menos uma missão.','erro')
                    elif any(not m['publicada'] or not m['total']
                             for e in etapas for m in _db_missoes_etapa(gam,e['id'])):
                        flash('As missões vinculadas precisam estar publicadas e ter questões válidas.','erro')
                    else:
                        gam.execute('''UPDATE jornada_trilhas SET publicada=1,publicada_antes=1,
                                       atualizado_em=CURRENT_TIMESTAMP WHERE id=?''',(trilha_id,))
                        gam.commit();flash('Jornada publicada para a turma!','success')
                elif acao=='ocultar':
                    gam.execute('UPDATE jornada_trilhas SET publicada=0, atualizado_em=CURRENT_TIMESTAMP WHERE id=?',(trilha_id,))
                    gam.commit();flash('Jornada retirada da visualização do estudante.','success')
                else:abort(400)
                return redirect(url_for('ark_jornada_editar',trilha_id=trilha_id))
            etapas=gam.execute('SELECT * FROM jornada_etapas WHERE trilha_id=? ORDER BY ordem',(trilha_id,)).fetchall()
            dados=[]
            for e in etapas:
                dados.append(dict(e,missoes=_db_missoes_etapa(gam,e['id'])))
            missoes=gam.execute('''SELECT id,titulo,modo FROM missoes WHERE escola_id=? AND turma_id=?
                            AND componente_id=? AND publicada=1 ORDER BY id DESC''',
                            (trilha['escola_id'],trilha['turma_id'],trilha['componente_id'])).fetchall()
            return render_template('ark_play/jornada_editar.html',csrf=csrf(),trilha=trilha,
                                   etapas=dados,missoes=missoes)

    @app.get('/ark-play/pedagogico/trilhas/<int:trilha_id>/relatorio')
    def ark_jornada_relatorio(trilha_id):
        with closing(escolar()) as db,closing(progresso()) as gam:
            pessoa=staff(db);trilha=trilha_staff(db,gam,pessoa,trilha_id)
            turma=turma_autorizada(db,pessoa,trilha['turma_id'])
            alunos=db.execute('''SELECT id,nome FROM alunos WHERE escola_id=? AND turma_id=? ORDER BY nome''',
                              (trilha['escola_id'],trilha['turma_id'])).fetchall()
            linhas=[]
            for a in alunos:
                progresso=avaliar_trilha(gam,trilha,a['id'])
                linhas.append(dict(id=a['id'],nome=a['nome'],progresso=progresso))
            media=round(sum(x['progresso']['percentual'] for x in linhas)/len(linhas)) if linhas else 0
            etapas=[]
            if linhas:
                for idx,e in enumerate(linhas[0]['progresso']['etapas']):
                    concluidas=sum(1 for a in linhas if a['progresso']['etapas'][idx]['concluida'])
                    etapas.append(dict(titulo=e['titulo'],habilidade=e['habilidade'],descritor=e['descritor'],
                                       concluidas=concluidas,total=len(linhas),percentual=round(100*concluidas/len(linhas))))
            return render_template('ark_play/jornada_relatorio.html',trilha=trilha,turma=turma,
                                   alunos=linhas,media=media,etapas=etapas)

    @app.get('/aluno/ark-play/trilhas')
    def ark_jornada_aluno():
        with closing(escolar()) as db,closing(progresso()) as gam:
            aluno=estudante(db)
            trilhas=[avaliar_trilha(gam,t,aluno['id']) for t in _trilhas_aluno(gam,aluno['escola_id'],aluno['turma_id'])]
            atualizar_medalhas_jornada(gam,aluno['id'],aluno['escola_id'],aluno['turma_id']);gam.commit()
            return render_template('ark_play/jornada_aluno.html',csrf=csrf(),aluno=aluno,trilhas=trilhas)

    @app.get('/aluno/ark-play/trilhas/<int:trilha_id>')
    def ark_jornada_detalhe(trilha_id):
        with closing(escolar()) as db,closing(progresso()) as gam:
            aluno=estudante(db);trilha=trilha_aluno(gam,aluno,trilha_id)
            progresso_trilha=avaliar_trilha(gam,trilha,aluno['id'])
            return render_template('ark_play/jornada_detalhe.html',csrf=csrf(),aluno=aluno,
                                   trilha=trilha,jornada=progresso_trilha)

    @app.route('/aluno/ark-play/trilhas/<int:trilha_id>/etapa/<int:etapa_id>/praticar',methods=['GET','POST'])
    def ark_jornada_praticar(trilha_id,etapa_id):
        with closing(escolar()) as db,closing(progresso()) as gam:
            aluno=estudante(db);trilha=trilha_aluno(gam,aluno,trilha_id)
            etapa=gam.execute('SELECT * FROM jornada_etapas WHERE id=? AND trilha_id=?',(etapa_id,trilha_id)).fetchone()
            if not etapa:abort(404)
            progresso_trilha=avaliar_trilha(gam,trilha,aluno['id'])
            situacao=next((e for e in progresso_trilha['etapas'] if e['etapa_id']==etapa_id),None)
            if not situacao or not situacao['precisa_praticar'] or situacao['status']=='bloqueada':
                return redirect(url_for('ark_jornada_detalhe',trilha_id=trilha_id))
            itens=[]
            for m in _db_missoes_etapa(gam,etapa_id):
                for item in gam.execute('SELECT questao_id FROM itens WHERE missao_id=? ORDER BY ordem',(m['id'],)):
                    q=questao_por_ref(db,gam,item['questao_id'])
                    if not q:abort(409)
                    itens.append(dict(missao_id=m['id'],questao_id=item['questao_id'],
                                     original=q,publica=questao_publica(q)))
            if not itens or len(itens)>60:abort(409)
            if request.method=='POST':
                verificar_csrf()
                hoje=gam.execute('''SELECT COUNT(*) FROM jornada_praticas WHERE etapa_id=? AND aluno_id=?
                    AND date(criado_em)=date('now')''',(etapa_id,aluno['id'])).fetchone()[0]
                if hoje >= 8:
                    flash('Você já praticou bastante hoje. Retome esta etapa em outro momento.','erro')
                    return redirect(url_for('ark_jornada_detalhe',trilha_id=trilha_id))
                acertos=0
                for i in itens:
                    prefixo=f"q_{i['missao_id']}_{i['questao_id']}"
                    if i['publica']['tipo']=='associacao':
                        formulario={'par_'+str(n):request.form.get(prefixo+'_par_'+str(n),'')
                                    for n in range(len(i['publica']['pares']))}
                    else:
                        formulario={'resposta':request.form.get(prefixo,'')}
                    _resposta, acertou=ler_resposta(i['original'],formulario)
                    acertos+=acertou
                gam.execute('''INSERT INTO jornada_praticas(etapa_id,aluno_id,acertos,total)
                    VALUES(?,?,?,?)''',(etapa_id,aluno['id'],acertos,len(itens)))
                novas=atualizar_medalhas_jornada(gam,aluno['id'],aluno['escola_id'],aluno['turma_id'])
                gam.commit()
                if novas:flash('Nova conquista da Jornada de Aprendizagem!','success')
                flash('Prática concluída: '+str(round(100*acertos/len(itens)))+'% de acertos. Você mantém os pontos já conquistados.','success')
                return redirect(url_for('ark_jornada_detalhe',trilha_id=trilha_id))
            return render_template('ark_play/jornada_praticar.html',csrf=csrf(),aluno=aluno,
                                   trilha=trilha,etapa=etapa,questoes_pratica=itens)

    @app.get('/aluno/ark-play/conquistas')
    def ark_jornada_conquistas():
        with closing(escolar()) as db,closing(progresso()) as gam:
            aluno=estudante(db)
            atualizar_medalhas_jornada(gam,aluno['id'],aluno['escola_id'],aluno['turma_id']);gam.commit()
            trilhas=[avaliar_trilha(gam,t,aluno['id']) for t in _trilhas_aluno(gam,aluno['escola_id'],aluno['turma_id'])]
            total_etapas=sum(t['concluidas'] for t in trilhas)
            ganhas={r['codigo'] for r in gam.execute('''SELECT codigo FROM jornada_medalhas
                WHERE escola_id=? AND turma_id=? AND aluno_id=?''',(aluno['escola_id'],aluno['turma_id'],aluno['id']))}
            badges=[dict(codigo=c,nome=n,tier=t,meta=meta,descricao=descricao,
                         atual=min(meta,total_etapas),conquistada=c in ganhas)
                    for c,n,t,meta,descricao in METAS_MEDALHAS]
            badges.append(dict(codigo='primeira_trilha',nome='Conquistador da Trilha',tier='Ouro',meta=1,
                               descricao='Conclua uma jornada inteira.',atual=sum(1 for t in trilhas if t['completa']),
                               conquistada='primeira_trilha' in ganhas))
            historico=gam.execute('''SELECT codigo,criado_em FROM jornada_medalhas WHERE escola_id=? AND turma_id=? AND aluno_id=?
                                ORDER BY criado_em DESC LIMIT 40''',(aluno['escola_id'],aluno['turma_id'],aluno['id'])).fetchall()
            antigos=gam.execute('SELECT codigo FROM conquistas WHERE aluno_id=? AND escola_id=?',
                                (aluno['id'],aluno['escola_id'])).fetchall()
            pontos=10*gam.execute('''SELECT COUNT(*) FROM respostas r JOIN missoes m ON m.id=r.missao_id
                                   WHERE r.aluno_id=? AND m.escola_id=? AND m.turma_id=? AND r.acertou=1''',
                                   (aluno['id'],aluno['escola_id'],aluno['turma_id'])).fetchone()[0]
            nivel,nivel_nome=nivel_jornada(pontos)
            return render_template('ark_play/jornada_conquistas.html',csrf=csrf(),aluno=aluno,
                                   badges=badges,historico=historico,total_etapas=total_etapas,
                                   antigas=[r['codigo'] for r in antigos],pontos=pontos,nivel=nivel,nivel_nome=nivel_nome)


def missao_bloqueada_jornada(gam, missao_id, aluno_id, escola_id, turma_id):
    """Respeita desbloqueio sequencial também ao abrir uma missão por URL direta.

    Missões sem vínculo com trilhas publicadas continuam disponíveis normalmente.
    Se uma missão fizer parte de mais de uma trilha, basta estar liberada em uma.
    """
    total=gam.execute('SELECT COUNT(*) FROM itens WHERE missao_id=?',(missao_id,)).fetchone()[0]
    feitas=gam.execute('SELECT COUNT(*) FROM respostas WHERE missao_id=? AND aluno_id=?',
                       (missao_id,aluno_id)).fetchone()[0]
    # Missão previamente concluída continua consultável mesmo se a fase estiver bloqueada.
    if total and feitas >= total:
        return False
    trilhas = gam.execute('''SELECT DISTINCT t.* FROM jornada_trilhas t
        JOIN jornada_etapas e ON e.trilha_id=t.id
        JOIN jornada_etapa_missoes em ON em.etapa_id=e.id
        WHERE em.missao_id=? AND t.escola_id=? AND t.turma_id=? AND t.publicada=1''',
        (missao_id,escola_id,turma_id)).fetchall()
    if not trilhas:
        return False
    for t in trilhas:
        aval=avaliar_trilha(gam,t,aluno_id)
        for e in aval['etapas']:
            if any(m['id']==missao_id for m in e['missoes']) and e['status']!='bloqueada':
                return False
    return True
