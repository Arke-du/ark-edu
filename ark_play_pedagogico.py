"""ARK PLAY pedagógico V25 — missões, revisões espaçadas e acompanhamento.

Somente consulta o cadastro escolar e o banco de questões da Plataforma Educacional.
Os resultados pedagógicos são gravados num SQLite próprio, sem afetar notas,
matrículas, médias ou resultados de avaliações oficiais.
"""
import json
import html
import os
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from flask import abort, flash, redirect, render_template, request, session, url_for

from portal_aluno import preparar_enunciado_html_aluno
from portal_ano_letivo import contexto_ano_atualizado

GESTORES = {'Administrador Geral', 'Administrador da Instituição', 'Secretaria'}
EQUIPE = GESTORES | {'Coordenador', 'Professor', 'Professor Autônomo'}
FUSO_PLAY = ZoneInfo('America/Sao_Paulo')


def agora_play():
    # Todas as liberações verificadas no horário de Brasília.
    return datetime.now(FUSO_PLAY).replace(tzinfo=None)


def estado_missao(m, feitas, total, agora=None):
    # Concluída prevalece sobre prazo.
    if total and feitas >= total:
        return 'concluida'
    agora = agora or agora_play()
    inicio = m['inicio_em'] if 'inicio_em' in m.keys() else None
    fim = m['fim_em'] if 'fim_em' in m.keys() else None
    if fim and agora >= datetime.fromisoformat(fim):
        return 'perdida'
    if inicio and agora < datetime.fromisoformat(inicio):
        return 'agendada'
    return 'pendente'


def data_hora_br(valor):
    if not valor: return ''
    try: return datetime.fromisoformat(valor).strftime('%d/%m/%Y às %H:%M')
    except (ValueError, TypeError): return ''


def consultar_resumo_ark_play(caminho_db, aluno):
    # Resumo somente leitura para o painel.
    caminho = Path(str(caminho_db) + '.ark-play-pedagogico.sqlite3')
    resumo = {'pontos':0, 'nivel':1, 'pendentes':[], 'concluidas':0, 'perdidas':0}
    if not caminho.is_file(): return resumo
    try:
        with sqlite3.connect(caminho.as_uri()+'?mode=ro',uri=True) as db:
            db.row_factory=sqlite3.Row
            acertos = db.execute('''SELECT COUNT(*) FROM respostas r JOIN missoes m ON m.id=r.missao_id
                                  WHERE r.aluno_id=? AND m.turma_id=? AND m.escola_id=? AND r.acertou=1''',
                                  (aluno['id'],aluno['turma_id'],aluno['escola_id'])).fetchone()[0]
            resumo['pontos']=10*acertos
            resumo['nivel']=1+resumo['pontos']//100
            rows=db.execute('''SELECT m.*,
                (SELECT COUNT(*) FROM itens i WHERE i.missao_id=m.id) total,
                (SELECT COUNT(*) FROM respostas r WHERE r.missao_id=m.id AND r.aluno_id=?) feitas
                FROM missoes m WHERE m.escola_id=? AND m.turma_id=? AND m.publicada=1 AND m.excluida_em IS NULL
                ORDER BY m.id DESC''',(aluno['id'],aluno['escola_id'],aluno['turma_id']))
            for row in rows:
                status=estado_missao(row,row['feitas'],row['total'])
                if status=='concluida': resumo['concluidas']+=1
                elif status=='perdida': resumo['perdidas']+=1
                else:
                    resumo['pendentes'].append(dict(id=row['id'],titulo=row['titulo'],
                        disciplina=row['disciplina'],status=status,prazo=data_hora_br(row['fim_em'] if 'fim_em' in row.keys() else None)))
    except (sqlite3.Error, ValueError):
        return {'pontos':0,'nivel':1,'pendentes':[], 'concluidas':0, 'perdidas':0}
    return resumo


def init_ark_play_pedagogico(app, conectar, caminho_db):
    caminho_progresso = str(caminho_db) + '.ark-play-pedagogico.sqlite3'

    def escolar():
        db = conectar()
        db.row_factory = sqlite3.Row
        return db

    def progresso():
        Path(caminho_progresso).parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(caminho_progresso, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA busy_timeout=15000')
        db.executescript('''
            CREATE TABLE IF NOT EXISTS missoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                escola_id INTEGER NOT NULL, turma_id INTEGER NOT NULL,
                componente_id INTEGER NOT NULL, disciplina TEXT NOT NULL,
                titulo TEXT NOT NULL, instrucao TEXT DEFAULT '',
                criado_por INTEGER NOT NULL, publicada INTEGER NOT NULL DEFAULT 1,
                modo TEXT NOT NULL DEFAULT 'classica',
                inicio_em TEXT, fim_em TEXT,
                criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS itens (
                missao_id INTEGER NOT NULL, questao_id INTEGER NOT NULL,
                ordem INTEGER NOT NULL, explicacao TEXT DEFAULT '',
                PRIMARY KEY (missao_id, questao_id)
            );
            CREATE TABLE IF NOT EXISTS respostas (
                missao_id INTEGER NOT NULL, aluno_id INTEGER NOT NULL,
                questao_id INTEGER NOT NULL, resposta TEXT NOT NULL,
                acertou INTEGER NOT NULL, criado_em TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (missao_id, aluno_id, questao_id)
            );
            CREATE TABLE IF NOT EXISTS revisoes (
                missao_id INTEGER NOT NULL, aluno_id INTEGER NOT NULL,
                questao_id INTEGER NOT NULL, etapa INTEGER NOT NULL DEFAULT 0,
                proxima_em TEXT NOT NULL, atualizado_em TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (missao_id, aluno_id, questao_id)
            );
            CREATE TABLE IF NOT EXISTS revisao_respostas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                missao_id INTEGER NOT NULL, aluno_id INTEGER NOT NULL,
                questao_id INTEGER NOT NULL, resposta TEXT NOT NULL,
                acertou INTEGER NOT NULL, criado_em TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS questoes_play (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                escola_id INTEGER NOT NULL, componente_id INTEGER NOT NULL,
                disciplina TEXT NOT NULL, tipo TEXT NOT NULL,
                enunciado TEXT NOT NULL, assunto TEXT NOT NULL DEFAULT '',
                habilidade TEXT NOT NULL DEFAULT '', dificuldade TEXT DEFAULT 'Médio',
                alternativas_json TEXT NOT NULL DEFAULT '[]',
                correta TEXT NOT NULL DEFAULT '', pares_json TEXT NOT NULL DEFAULT '[]',
                explicacao TEXT NOT NULL DEFAULT '', criado_por INTEGER NOT NULL,
                criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS conquistas (
                aluno_id INTEGER NOT NULL, escola_id INTEGER NOT NULL,
                codigo TEXT NOT NULL, criado_em TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (aluno_id, escola_id, codigo)
            );
            CREATE INDEX IF NOT EXISTS ix_questoes_play_escola ON questoes_play(escola_id,componente_id,tipo);
            CREATE INDEX IF NOT EXISTS ix_conquistas_aluno ON conquistas(escola_id,aluno_id);
            CREATE INDEX IF NOT EXISTS ix_revisoes_aluno ON revisoes(aluno_id,proxima_em);
            CREATE INDEX IF NOT EXISTS ix_respostas_missao ON respostas(missao_id,aluno_id);
        ''')
        # Migração não destrutiva: versões V25 existentes não possuíam modo.
        colunas={c[1] for c in db.execute('PRAGMA table_info(missoes)')}
        if 'modo' not in colunas:
            db.execute("ALTER TABLE missoes ADD COLUMN modo TEXT NOT NULL DEFAULT 'classica'")
        if 'inicio_em' not in colunas:
            db.execute('ALTER TABLE missoes ADD COLUMN inicio_em TEXT')
        if 'fim_em' not in colunas:
            db.execute('ALTER TABLE missoes ADD COLUMN fim_em TEXT')
        if 'excluida_em' not in colunas:
            db.execute('ALTER TABLE missoes ADD COLUMN excluida_em TEXT')
        if 'excluida_por' not in colunas:
            db.execute('ALTER TABLE missoes ADD COLUMN excluida_por INTEGER')
        db.commit()
        return db

    # Migração não destrutiva no início da aplicação, antes das consultas do portal.
    with closing(progresso()):
        pass

    def csrf():
        return session.setdefault('portal_csrf', secrets.token_hex(32))

    def verificar_csrf():
        esperado = session.get('portal_csrf') or ''
        recebido = request.form.get('portal_csrf') or ''
        if not esperado or not secrets.compare_digest(esperado, recebido):
            abort(403)

    def estudante(db):
        aluno_id = session.get('aluno_id')
        token = session.get('aluno_versao')
        if not aluno_id or not token:
            abort(403)
        row = db.execute('''SELECT a.id,a.nome,a.turma_id,a.escola_id,
            t.nome turma,e.nome_instituicao
            FROM acessos_alunos x JOIN alunos a ON a.id=x.aluno_id
            JOIN turmas t ON t.id=a.turma_id AND t.escola_id=a.escola_id
            JOIN escolas e ON e.id=a.escola_id
            WHERE x.aluno_id=? AND x.versao=? AND x.ativo=1''',
            (aluno_id, token)).fetchone()
        if not row:
            abort(403)
        return contexto_ano_atualizado(db,dict(row),session)

    def staff(db):
        uid = session.get('usuario_id')
        if not uid or session.get('aluno_id'):
            abort(403)
        row = db.execute('''SELECT u.id,u.escola_id,u.ativo,u.tipo_conta,
            c.nome cargo FROM usuarios u JOIN cargos c ON c.id=u.cargo_id WHERE u.id=?''', (uid,)).fetchone()
        if not row or not row['ativo']:
            abort(403)
        cargo = ('Professor Autônomo' if str(row['tipo_conta'] or '').lower() == 'autonomo' else row['cargo'])
        if cargo not in EQUIPE or session.get('usuario_cargo') != cargo:
            abort(403)
        return {'id': row['id'], 'escola_id': row['escola_id'], 'cargo': cargo}

    def turma_autorizada(db, pessoa, turma_id):
        turma = db.execute('SELECT * FROM turmas WHERE id=?', (turma_id,)).fetchone()
        if not turma or (pessoa['cargo'] != 'Administrador Geral' and turma['escola_id'] != pessoa['escola_id']):
            abort(403)
        if pessoa['cargo'] in ('Professor','Professor Autônomo'):
            vinculo = db.execute('''SELECT 1 WHERE EXISTS (
              SELECT 1 FROM professor_vinculos WHERE turma_id=? AND professor_id=?)
              OR EXISTS (SELECT 1 FROM professor_componentes WHERE turma_id=? AND professor_id=? AND escola_id=?)''',
              (turma_id, pessoa['id'], turma_id, pessoa['id'], turma['escola_id'])).fetchone()
            if not vinculo:
                abort(403)
        if pessoa['cargo'] == 'Coordenador':
            if not db.execute('SELECT 1 FROM coordenador_turmas WHERE turma_id=? AND usuario_id=?',
                              (turma_id, pessoa['id'])).fetchone():
                abort(403)
        return turma

    def disciplina_autorizada(db, pessoa, turma_id, componente_id):
        turma = turma_autorizada(db, pessoa, turma_id)
        c = db.execute('''SELECT id,nome FROM componentes_curriculares WHERE id=? AND escola_id=? AND ativo=1''',
                       (componente_id, turma['escola_id'])).fetchone()
        if not c:
            abort(403)
        if pessoa['cargo'] in ('Professor', 'Professor Autônomo'):
            ok = db.execute('''SELECT 1 WHERE EXISTS (
                SELECT 1 FROM professor_vinculos WHERE professor_id=? AND turma_id=? AND componente_id=?)
                OR EXISTS (SELECT 1 FROM professor_componentes WHERE professor_id=? AND turma_id=? AND componente_id=? AND escola_id=?)''',
                (pessoa['id'],turma_id,componente_id,pessoa['id'],turma_id,componente_id,turma['escola_id'])).fetchone()
            if not ok:
                abort(403)
        return turma, c

    MODOS = {'classica':'Quiz clássico', 'verdadeiro_falso':'Verdadeiro ou falso',
             'associacao':'Associação de conceitos'}
    CONQUISTAS = [
        ('primeira_missao','Primeira conquista','Concluiu a primeira missão.'),
        ('sequencia_3','Três acertos','Acertou três questões seguidas.'),
        ('persistente','Persistência','Concluiu uma missão mesmo enfrentando erros.'),
        ('explorador','Explorador','Concluiu três missões.'),
        ('cinco_acertos','Foco nos estudos','Acertou cinco questões nas missões.'),
        ('dez_acertos','Conhecimento em ação','Acertou dez questões nas missões.'),
        ('perfeito','Missão impecável','Concluiu uma missão sem erros.')
    ]

    def questao_por_ref(db, gam, ref):
        # Positivos = banco oficial somente leitura; negativos = banco de jogos.
        if ref > 0:
            return db.execute('SELECT * FROM questoes WHERE id=?', (ref,)).fetchone()
        if ref == 0:
            return None
        item = gam.execute('SELECT * FROM questoes_play WHERE id=?', (-ref,)).fetchone()
        if not item:
            return None
        d = dict(item)
        d.update(id=ref, tipo_questao=d['tipo'],
                 alternativa_a='', alternativa_b='', alternativa_c='', alternativa_d='',
                 respostas_corretas=json.dumps([d['correta']]),
                 origem='ark_play')
        return d

    def pares(q):
        if not q or str(q['tipo_questao']) != 'associacao':
            return []
        try:
            dados=json.loads(q['pares_json'] or '[]')
            if isinstance(dados,list) and 2 <= len(dados) <= 5 and all(
                isinstance(x,dict) and x.get('esquerda') and x.get('direita') for x in dados):
                return dados
        except (ValueError,TypeError,KeyError):
            pass
        return []

    def pontos_aluno(gam, aluno_id, turma_id=None):
        acertos=gam.execute('''SELECT COUNT(*) FROM respostas r JOIN missoes m ON m.id=r.missao_id
                           WHERE r.aluno_id=? AND m.turma_id=? AND r.acertou=1''',
                           (aluno_id,turma_id)).fetchone()[0]
        return 10*int(acertos)

    def premiar(gam, aluno_id, escola_id):
        novas=[]
        def atribuir(codigo, condicao):
            if condicao:
                cur=gam.execute('INSERT OR IGNORE INTO conquistas(aluno_id,escola_id,codigo) VALUES(?,?,?)',
                                (aluno_id,escola_id,codigo))
                if cur.rowcount: novas.append(codigo)
        completas=gam.execute('''SELECT m.id,
            (SELECT COUNT(*) FROM itens i WHERE i.missao_id=m.id) total,
            (SELECT COUNT(*) FROM respostas r WHERE r.missao_id=m.id AND r.aluno_id=?) feitas,
            (SELECT COUNT(*) FROM respostas r WHERE r.missao_id=m.id AND r.aluno_id=? AND r.acertou=0) erros
            FROM missoes m WHERE m.escola_id=?''',(aluno_id,aluno_id,escola_id)).fetchall()
        concluidas=[m for m in completas if m['total']>0 and m['total']==m['feitas']]
        atribuir('primeira_missao',len(concluidas)>=1)
        atribuir('persistente',any(m['erros'] for m in concluidas))
        atribuir('explorador',len(concluidas)>=3)
        recentes=gam.execute('SELECT acertou FROM respostas WHERE aluno_id=? ORDER BY rowid DESC LIMIT 3',
                            (aluno_id,)).fetchall()
        atribuir('sequencia_3',len(recentes)==3 and all(r['acertou'] for r in recentes))
        acertos=gam.execute('SELECT COUNT(*) FROM respostas WHERE aluno_id=? AND acertou=1',
                            (aluno_id,)).fetchone()[0]
        atribuir('cinco_acertos',acertos>=5)
        atribuir('dez_acertos',acertos>=10)
        atribuir('perfeito',any(m['erros']==0 for m in concluidas))
        return novas

    def ler_resposta(q, formulario):
        if q['tipo_questao']=='associacao':
            itens=pares(q)
            respostas=[formulario.get('par_'+str(i),'') for i in range(len(itens))]
            if (not itens or any(v not in [str(i) for i in range(len(itens))] for v in respostas)
                    or len(set(respostas))!=len(respostas)):
                abort(400)
            return json.dumps(respostas,ensure_ascii=False), int(respostas==[str(i) for i in range(len(itens))])
        letra=(formulario.get('resposta') or '').strip().upper()
        if letra not in {a['letra'] for a in opcoes(q)}:
            abort(400)
        return letra, int(letra==gabarito(q))

    def opcoes(q):
        if str(q['tipo_questao']).lower() not in ('multipla_escolha', 'múltipla escolha', 'multipla escolha', 'objetiva', 'objetivo', 'multiple_choice', 'verdadeiro_falso'):
            return []
        try:
            bruto = json.loads(q['alternativas_json'] or '[]')
        except (ValueError, TypeError):
            bruto = []
        itens = []
        for i, a in enumerate(bruto):
            if isinstance(a, dict):
                letra = str(a.get('letra') or chr(65+i)).strip().upper()[:1]
                valor = str(a.get('texto') or '').strip()
            else:
                letra, valor = chr(65+i), str(a).strip()
            imagem = str(a.get('imagem') or a.get('image') or '') if isinstance(a, dict) else ''
            if letra in 'ABCDE' and (valor or imagem) and letra not in [v['letra'] for v in itens]:
                itens.append({'letra': letra, 'texto': valor or 'Imagem da alternativa',
                              'html': preparar_enunciado_html_aluno(valor or 'Imagem da alternativa'),
                              'imagem': imagem})
        if not itens:
            for l in 'ABCD':
                valor = str(q['alternativa_' + l.lower()] or '').strip()
                if valor:
                    itens.append({'letra': l, 'texto': valor, 'html': preparar_enunciado_html_aluno(valor), 'imagem': ''})
        return itens if 2 <= len(itens) <= 5 else []

    def gabarito(q):
        if str(q['tipo_questao']) == 'associacao':
            return 'ASSOCIACAO' if pares(q) else ''
        try:
            j = json.loads(q['respostas_corretas'] or '[]')
        except (ValueError, TypeError):
            j = []
        corretas = [str(x).strip().upper() for x in j] if isinstance(j,list) else []
        if not corretas:
            corretas = [str(q['correta'] or '').strip().upper()]
        possiveis = {v['letra'] for v in opcoes(q)}
        return corretas[0] if len(corretas)==1 and corretas[0] in possiveis else ''

    def questao_publica(q):
        proprio = (q['id'] < 0)
        bruto = (q['enunciado_html'] if not proprio and 'enunciado_html' in q.keys() and q['enunciado_html'] else q['enunciado'])
        texto = (html.escape(bruto or '').replace('\n','<br>') if proprio
                 else preparar_enunciado_html_aluno(bruto or ''))
        return {'id': q['id'], 'html': texto,
                'imagem': (q['imagem'] or '') if not proprio and 'imagem' in q.keys() else '',
                'alternativas':opcoes(q), 'tipo':q['tipo_questao'],
                'pares': pares(q), 'assunto': q['assunto'] or '',
                'habilidade': ((q['habilidade_bncc'] if 'habilidade_bncc' in q.keys() else '') or q['habilidade'] or q['assunto'] or 'Conhecimentos da disciplina')}

    def banco_questoes(db, escola_id, disciplina=None):
        # V28: todo o banco de questões compartilhadas + da instituição, independentemente
        # da disciplina da missão. Nunca incluir questões privadas de outra instituição.
        # Não utilizar LIMIT: os filtros permitem encontrar todo o acervo existente.
        return db.execute('''SELECT * FROM questoes WHERE
            (escola_id=? OR escola_id IS NULL)
            ORDER BY id DESC''', (escola_id,)).fetchall()

    def missao_autorizada(db, gam, missao_id, aluno=None, pessoa=None):
        m = gam.execute('SELECT * FROM missoes WHERE id=?',(missao_id,)).fetchone()
        if not m or m['excluida_em']:
            abort(404)
        if aluno:
            if not m['publicada'] or m['turma_id'] != aluno['turma_id'] or m['escola_id'] != aluno['escola_id']:
                abort(403)
        else:
            disciplina_autorizada(db, pessoa, m['turma_id'], m['componente_id'])
        return m

    def itens_missao(gam, missao_id):
        return gam.execute('SELECT * FROM itens WHERE missao_id=? ORDER BY ordem',(missao_id,)).fetchall()

    def detalhes_missao(db, gam, missao_id, aluno_id):
        itens = itens_missao(gam, missao_id)
        respostas = {r['questao_id']:r for r in gam.execute('''SELECT * FROM respostas
            WHERE missao_id=? AND aluno_id=?''',(missao_id,aluno_id))}
        proxima = next((i for i in itens if i['questao_id'] not in respostas), None)
        if proxima:
            q = questao_por_ref(db,gam,proxima['questao_id'])
            return itens,respostas,proxima, (questao_publica(q) if q and gabarito(q) else None)
        return itens,respostas,None,None

    @app.get('/aluno/ark-play')
    def ark_play_estudante():
        with closing(escolar()) as db, closing(progresso()) as gam:
            aluno = estudante(db)
            missoes=[dict(m) for m in gam.execute('''SELECT m.*,(SELECT COUNT(*) FROM itens i WHERE i.missao_id=m.id) total,
                (SELECT COUNT(*) FROM respostas r WHERE r.missao_id=m.id AND r.aluno_id=?) feitas
                FROM missoes m WHERE m.escola_id=? AND m.turma_id=? AND m.publicada=1 AND m.excluida_em IS NULL ORDER BY m.id DESC''',
                (aluno['id'],aluno['escola_id'],aluno['turma_id']))]
            counts={'pendente':0,'agendada':0,'concluida':0,'perdida':0}
            for m in missoes:
                m['estado']=estado_missao(m,m['feitas'],m['total'])
                counts[m['estado']]+=1
                m['inicio_br']=data_hora_br(m['inicio_em'])
                m['fim_br']=data_hora_br(m['fim_em'])
            ganhos={r['codigo'] for r in gam.execute('SELECT codigo FROM conquistas WHERE aluno_id=? AND escola_id=?',
                                                     (aluno['id'],aluno['escola_id']))}
            # Medalhas são históricas; pontos, tarefas e missões são da turma/ano selecionado.
            # Distintivos antigos de revisão permanecem no histórico, mas não são ofertados de novo.
            pts=pontos_aluno(gam,aluno['id'],aluno['turma_id'])
            return render_template('ark_play/estudante.html',aluno=aluno,csrf=csrf(),missoes=missoes,
                                   contagens=counts,pts=pts,nivel=pts//100+1,
                                   conquistas=CONQUISTAS,ganhos=ganhos)

    @app.get('/aluno/ark-play/missao/<int:missao_id>')
    def ark_play_missao(missao_id):
        with closing(escolar()) as db, closing(progresso()) as gam:
            aluno = estudante(db)
            m = missao_autorizada(db,gam,missao_id,aluno=aluno)
            itens,respostas,proxima,q = detalhes_missao(db,gam,missao_id,aluno['id'])
            estado=estado_missao(m,len(respostas),len(itens))
            if estado in ('perdida','agendada'):
                flash('Esta missão ainda não está disponível.' if estado=='agendada' else 'O prazo desta missão terminou.','aviso')
                return redirect(url_for('ark_play_estudante'))
            feedback=None
            try:
                ultima_id = int(request.args.get('resposta','0'))
            except ValueError:
                ultima_id = 0
            if ultima_id and ultima_id in respostas:
                resp=respostas[ultima_id]
                quest=questao_por_ref(db,gam,ultima_id)
                if quest:
                    item=next((i for i in itens if i['questao_id']==ultima_id),None)
                    feedback={'acertou':bool(resp['acertou']), 'correta':('Associações apresentadas na explicação' if quest['tipo_questao']=='associacao' else gabarito(quest)),
                              'explicacao':(item['explicacao'] if item else '') or 'Revise o conceito e pratique outra questão sobre este assunto.',
                              'habilidade':quest['habilidade'] or quest['assunto'] or ''}
            pontuacao=pontos_aluno(gam,aluno['id'],aluno['turma_id'])
            medalhas=[dict(codigo=r['codigo'],nome=next((a[1] for a in CONQUISTAS if a[0]==r['codigo']),r['codigo']))
                      for r in gam.execute('SELECT codigo FROM conquistas WHERE aluno_id=? AND escola_id=?',
                                           (aluno['id'],aluno['escola_id']))]
            return render_template('ark_play/missao.html',aluno=aluno,csrf=csrf(),missao=m,pergunta=q,
                                   atual=min(len(respostas)+1,len(itens)),total=len(itens),feitas=len(respostas),
                                   feedback=feedback,pontuacao=pontuacao,medalhas=medalhas)

    @app.post('/aluno/ark-play/missao/<int:missao_id>/responder')
    def ark_play_responder(missao_id):
        verificar_csrf()
        with closing(escolar()) as db, closing(progresso()) as gam:
            aluno=estudante(db)
            m=missao_autorizada(db,gam,missao_id,aluno=aluno)
            itens,respostas,proxima,q = detalhes_missao(db,gam,missao_id,aluno['id'])
            estado=estado_missao(m,len(respostas),len(itens))
            if estado=='concluida':
                return redirect(url_for('ark_play_missao',missao_id=missao_id))
            if estado!='pendente':
                abort(409)
            if not proxima:
                return redirect(url_for('ark_play_missao',missao_id=missao_id))
            try:
                enviado=int(request.form.get('questao_id','0'))
            except ValueError:
                abort(400)
            if enviado!=proxima['questao_id']:
                abort(409)
            quest=questao_por_ref(db,gam,enviado)
            if not quest or not gabarito(quest):
                abort(409)
            resp,acertou=ler_resposta(quest,request.form)
            insercao=gam.execute('''INSERT OR IGNORE INTO respostas(missao_id,aluno_id,questao_id,resposta,acertou)
                VALUES(?,?,?,?,?)''',(missao_id,aluno['id'],enviado,resp,acertou))
            if insercao.rowcount == 0:
                return redirect(url_for('ark_play_missao',missao_id=missao_id,resposta=enviado))
            # A V27 pontua apenas acertos das missões; revisões antigas ficam arquivadas.
            novas=premiar(gam,aluno['id'],aluno['escola_id'])
            gam.commit()
            if novas:
                nomes=[nome for codigo,nome,_ in CONQUISTAS if codigo in novas]
                flash('Nova conquista: '+', '.join(nomes)+'!', 'success')
        return redirect(url_for('ark_play_missao',missao_id=missao_id,resposta=enviado))

    @app.get('/aluno/ark-play/revisoes')
    def ark_play_revisoes():
        return redirect(url_for('ark_play_estudante'),code=302)

    @app.post('/aluno/ark-play/revisoes/responder')
    def ark_play_revisao_responder():
        abort(404)

    def turmas_staff(db,pessoa):
        sql='SELECT t.*, e.nome_instituicao AS escola_nome FROM turmas t LEFT JOIN escolas e ON e.id=t.escola_id WHERE 1=1'
        args=[]
        if pessoa['cargo']!='Administrador Geral':
            sql+=' AND t.escola_id=?'; args.append(pessoa['escola_id'])
        if pessoa['cargo'] in ('Professor','Professor Autônomo'):
            sql+=''' AND (EXISTS(SELECT 1 FROM professor_vinculos pv WHERE pv.turma_id=t.id AND pv.professor_id=?)
                OR EXISTS(SELECT 1 FROM professor_componentes pc WHERE pc.turma_id=t.id AND pc.professor_id=? AND pc.escola_id=t.escola_id))'''
            args.extend([pessoa['id'],pessoa['id']])
        if pessoa['cargo']=='Coordenador':
            sql+=' AND EXISTS (SELECT 1 FROM coordenador_turmas ct WHERE ct.turma_id=t.id AND ct.usuario_id=?)'
            args.append(pessoa['id'])
        return db.execute(sql+' ORDER BY e.nome_instituicao,t.nome',(args)).fetchall()

    @app.get('/ark-play/pedagogico')
    def ark_play_professor():
        with closing(escolar()) as db, closing(progresso()) as gam:
            pessoa=staff(db)
            turmas=turmas_staff(db,pessoa)
            escolas=[]
            if pessoa['cargo']=='Administrador Geral':
                escolas=db.execute('SELECT id,nome_instituicao FROM escolas ORDER BY nome_instituicao').fetchall()
            ids=[t['id'] for t in turmas]
            missoes=[]
            if ids:
                ids_p=','.join('?' for _ in ids)
                missoes=[dict(m) for m in gam.execute(f'''SELECT m.*,
                    (SELECT COUNT(DISTINCT aluno_id) FROM respostas r WHERE r.missao_id=m.id) participantes,
                    (SELECT COUNT(*) FROM respostas r WHERE r.missao_id=m.id) respostas_total,
                    (SELECT COUNT(*) FROM respostas r WHERE r.missao_id=m.id AND r.acertou=1) acertos
                    FROM missoes m WHERE m.turma_id IN ({ids_p}) AND m.excluida_em IS NULL ORDER BY m.id DESC''',ids)]
            nomes_turmas={t['id']:t['nome'] for t in turmas}
            instante=agora_play()
            for m in missoes:
                m['inicio_br']=data_hora_br(m['inicio_em'])
                m['fim_br']=data_hora_br(m['fim_em'])
                m['turma_nome']=nomes_turmas.get(m['turma_id'],'Turma')
                m['escola_nome']=next((t['escola_nome'] for t in turmas if t['id']==m['turma_id']),'')
                m['situacao']=('Encerrada' if m['fim_em'] and instante >= datetime.fromisoformat(m['fim_em'])
                              else 'Programada' if m['inicio_em'] and instante < datetime.fromisoformat(m['inicio_em'])
                              else 'Em andamento')
            return render_template('ark_play/professor.html',csrf=csrf(),pessoa=pessoa,missoes=missoes,
                                   turmas=turmas,escolas=escolas)

    def _prazo_missao(form):
        # Interpreta datas brasileiras sem aceitar períodos incompletos ou inválidos.
        inicio_data=(form.get('abertura_data') or '').strip()
        fim_data=(form.get('encerramento_data') or '').strip()
        if not inicio_data and not fim_data:
            return None, None
        if not inicio_data or not fim_data:
            raise ValueError('Informe as duas datas ou deixe ambas vazias.')
        inicio_hora=(form.get('abertura_hora') or '07:00').strip()
        fim_hora=(form.get('encerramento_hora') or '23:59').strip()
        try:
            abertura=datetime.strptime(inicio_data+' '+inicio_hora,'%d/%m/%Y %H:%M')
            encerramento=datetime.strptime(fim_data+' '+fim_hora,'%d/%m/%Y %H:%M')
            if abertura.strftime('%d/%m/%Y')!=inicio_data or encerramento.strftime('%d/%m/%Y')!=fim_data:
                raise ValueError()
        except ValueError:
            raise ValueError('Informe datas válidas no formato DD/MM/AAAA e horários HH:MM.')
        if encerramento<=abertura or encerramento-abertura>timedelta(days=366):
            raise ValueError('O encerramento deve ser posterior à abertura e ter até 366 dias de intervalo.')
        return abertura.isoformat(timespec='minutes'), encerramento.isoformat(timespec='minutes')

    @app.route('/ark-play/pedagogico/missao/<int:missao_id>/editar', methods=['GET','POST'])
    def ark_play_editar(missao_id):
        # Edição preserva respostas: itens são imutáveis após a primeira participação.
        with closing(escolar()) as db, closing(progresso()) as gam:
            pessoa=staff(db)
            missao=missao_autorizada(db,gam,missao_id,pessoa=pessoa)
            total_respostas=gam.execute('SELECT COUNT(*) FROM respostas WHERE missao_id=?',(missao_id,)).fetchone()[0]
            itens=itens_missao(gam,missao_id)
            selecionadas=[i['questao_id'] for i in itens]
            turma,comp=disciplina_autorizada(db,pessoa,missao['turma_id'],missao['componente_id'])
            tipos={'classica':('multipla_escolha','multipla escolha','múltipla escolha','objetiva','objetivo','multiple_choice'),
                   'verdadeiro_falso':('verdadeiro_falso',),'associacao':('associacao',)}
            modo=missao['modo'] or 'classica'
            if request.method=='POST':
                verificar_csrf()
                titulo=(request.form.get('titulo') or '').strip()[:130]
                instrucao=(request.form.get('instrucao') or '').strip()[:700]
                try:
                    if not 4<=len(titulo)<=130:
                        raise ValueError('Informe um título de 4 a 130 caracteres.')
                    inicio, fim = _prazo_missao(request.form)
                    if total_respostas:
                        # Com respostas, as perguntas e a turma ficam rigorosamente intactas.
                        if 'questoes' in request.form or 'modo' in request.form:
                            abort(409)
                        # Não é permitido encerrar retroativamente uma missão que tem participantes.
                        if fim and datetime.fromisoformat(fim)<agora_play():
                            raise ValueError('A missão com respostas não pode receber um encerramento retroativo.')
                    else:
                        ids=[]
                        for raw in request.form.getlist('questoes'):
                            try: qid=int(raw)
                            except (ValueError, TypeError): abort(400)
                            if qid in ids: abort(400)
                            ids.append(qid)
                        if not 1<=len(ids)<=12:
                            raise ValueError('Selecione de 1 a 12 questões.')
                        # Autoriza apenas questões da própria instituição ou compartilhadas.
                        permitidas={q['id'] for q in banco_questoes(db,missao['escola_id'])
                                    if str(q['tipo_questao']).lower() in tipos[modo] and gabarito(q)}
                        modo_questao={'classica':'multipla_escolha','verdadeiro_falso':'verdadeiro_falso','associacao':'associacao'}[modo]
                        for item in gam.execute('SELECT id FROM questoes_play WHERE escola_id=? AND componente_id=? AND tipo=?',
                                                (missao['escola_id'],missao['componente_id'],modo_questao)):
                            q=questao_por_ref(db,gam,-item['id'])
                            if q and gabarito(q): permitidas.add(-item['id'])
                        if not set(ids).issubset(permitidas): abort(403)
                    with gam:
                        gam.execute('UPDATE missoes SET titulo=?,instrucao=?,inicio_em=?,fim_em=? WHERE id=? AND excluida_em IS NULL',
                                    (titulo,instrucao,inicio,fim,missao_id))
                        if not total_respostas:
                            # Só remove vínculos de questões quando não existe nenhuma resposta.
                            gam.execute('DELETE FROM itens WHERE missao_id=?',(missao_id,))
                            gam.executemany('INSERT INTO itens(missao_id,questao_id,ordem,explicacao) VALUES(?,?,?,?)',
                                            [(missao_id,qid,ordem,(request.form.get('explicacao_'+str(qid)) or '')[:1200])
                                             for ordem,qid in enumerate(ids)])
                    flash('Missão atualizada com sucesso.','success')
                    return redirect(url_for('ark_play_professor'))
                except ValueError as exc:
                    flash(str(exc),'erro')
            banco=[]
            if not total_respostas:
                todas=[*banco_questoes(db,missao['escola_id'])]
                tipo_questao={'classica':'multipla_escolha','verdadeiro_falso':'verdadeiro_falso','associacao':'associacao'}[modo]
                for r in gam.execute('SELECT id FROM questoes_play WHERE escola_id=? AND componente_id=? AND tipo=?',
                                     (missao['escola_id'],missao['componente_id'],tipo_questao)):
                    q=questao_por_ref(db,gam,-r['id'])
                    if q: todas.append(q)
                for q in todas:
                    compat=str(q['tipo_questao']).lower() in tipos[modo] and bool(gabarito(q))
                    publico=questao_publica(q)
                    banco.append(dict(id=q['id'],titulo=(q['enunciado'] or '')[:180],html=publico['html'],
                        imagem=publico['imagem'],opcoes=opcoes(q),gabarito=gabarito(q),compativel=compat,
                        descricao=(q['assunto'] or q['habilidade'] or ''),selecionada=q['id'] in selecionadas,
                        explicacao=next((it['explicacao'] for it in itens if it['questao_id']==q['id']),'')))
            return render_template('ark_play/editar.html',csrf=csrf(),missao=missao,comp=comp,turma=turma,
                                   total_respostas=total_respostas,selecionadas=selecionadas,banco=banco,
                                   modo_nome=MODOS.get(modo,modo),data_hora_br=data_hora_br,
                                   inicio_data=(datetime.fromisoformat(missao['inicio_em']).strftime('%d/%m/%Y') if missao['inicio_em'] else ''),
                                   inicio_hora=(datetime.fromisoformat(missao['inicio_em']).strftime('%H:%M') if missao['inicio_em'] else '07:00'),
                                   fim_data=(datetime.fromisoformat(missao['fim_em']).strftime('%d/%m/%Y') if missao['fim_em'] else ''),
                                   fim_hora=(datetime.fromisoformat(missao['fim_em']).strftime('%H:%M') if missao['fim_em'] else '23:59'))

    @app.post('/ark-play/pedagogico/missao/<int:missao_id>/excluir')
    def ark_play_excluir(missao_id):
        verificar_csrf()
        with closing(escolar()) as db, closing(progresso()) as gam:
            pessoa=staff(db)
            missao=missao_autorizada(db,gam,missao_id,pessoa=pessoa)
            if (request.form.get('confirmacao') or '').strip().upper()!='EXCLUIR':
                flash('Para excluir, digite EXCLUIR no campo de confirmação.','erro')
                return redirect(url_for('ark_play_professor'))
            with gam:
                # Exclusão lógica: conserva respostas e pontos dos alunos, mesmo
                # quando o módulo antigo de trilhas já criou vínculos nesta missão.
                gam.execute('''UPDATE missoes SET publicada=0,excluida_em=?,excluida_por=?
                    WHERE id=? AND excluida_em IS NULL''',
                    (agora_play().isoformat(timespec='seconds'),pessoa['id'],missao_id))
            flash('Missão retirada do ARK PLAY. O histórico e os pontos dos alunos foram preservados.','success')
            return redirect(url_for('ark_play_professor'))

    @app.route('/ark-play/pedagogico/criar',methods=['GET','POST'])
    def ark_play_criar():
        with closing(escolar()) as db, closing(progresso()) as gam:
            pessoa=staff(db)
            turmas=turmas_staff(db,pessoa)
            escolas=(db.execute('SELECT id,nome_instituicao FROM escolas ORDER BY nome_instituicao').fetchall()
                     if pessoa['cargo']=='Administrador Geral' else [])
            try:
                escola_filtro=int(request.values.get('escola_id','0') or 0)
            except (ValueError,TypeError): abort(400)
            if escola_filtro and pessoa['cargo']!='Administrador Geral':
                if escola_filtro!=pessoa['escola_id']: abort(403)
            if escola_filtro:
                turmas=[t for t in turmas if t['escola_id']==escola_filtro]
            try:
                tid=int(request.values.get('turma_id','0'))
                cid=int(request.values.get('componente_id','0'))
            except ValueError:
                abort(400)
            if tid:
                turma=turma_autorizada(db,pessoa,tid)
                if escola_filtro and turma['escola_id']!=escola_filtro: abort(403)
                comps=db.execute('SELECT id,nome FROM componentes_curriculares WHERE escola_id=? AND ativo=1 ORDER BY nome',(turma['escola_id'],)).fetchall()
                if pessoa['cargo'] in ('Professor','Professor Autônomo'):
                    comps=[c for c in comps if db.execute('''SELECT 1 WHERE EXISTS
                      (SELECT 1 FROM professor_componentes WHERE professor_id=? AND turma_id=? AND componente_id=?)
                      OR EXISTS (SELECT 1 FROM professor_vinculos WHERE professor_id=? AND turma_id=? AND componente_id=?)''',
                      (pessoa['id'],tid,c['id'],pessoa['id'],tid,c['id'])).fetchone()]
            else:
                turma=None; comps=[]
            if cid:
                turma,comp=disciplina_autorizada(db,pessoa,tid,cid)
                questoes=banco_questoes(db,turma['escola_id'])
            else:
                comp=None; questoes=[]
            modo = (request.values.get('tipo_jogo') or 'classica').strip()
            if modo not in MODOS: abort(400)
            personalizadas=[]
            if comp:
                tipo_buscado={'classica':'multipla_escolha','verdadeiro_falso':'verdadeiro_falso',
                              'associacao':'associacao'}[modo]
                personalizadas=[]
                for qq in gam.execute('''SELECT id FROM questoes_play WHERE escola_id=? AND componente_id=? AND tipo=?
                    ORDER BY id DESC LIMIT 200''',(turma['escola_id'],cid,tipo_buscado)):
                    q=questao_por_ref(db,gam,-qq['id'])
                    if q and gabarito(q): personalizadas.append(q)
                questoes=[*questoes,*personalizadas]
            if request.method=='POST':
                verificar_csrf()
                if not comp:
                    abort(400)
                titulo=(request.form.get('titulo') or '').strip()[:130]
                instrucao=(request.form.get('instrucao') or '').strip()[:700]
                data_ini=(request.form.get('abertura_data') or '').strip()
                hora_ini=(request.form.get('abertura_hora') or '').strip()
                data_fim=(request.form.get('encerramento_data') or '').strip()
                hora_fim=(request.form.get('encerramento_hora') or '').strip()
                inicio_br=(request.form.get('inicio_br') or '').strip()
                fim_br=(request.form.get('fim_br') or '').strip()
                if data_ini or data_fim:
                    inicio_br=(data_ini + ' ' + hora_ini).strip()
                    fim_br=(data_fim + ' ' + hora_fim).strip()
                inicio_iso=fim_iso=None
                erro_prazo=None
                if bool(inicio_br) != bool(fim_br):
                    erro_prazo='Informe a abertura e o encerramento ou deixe ambos em branco.'
                elif inicio_br:
                    try:
                        if not re.fullmatch(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}',inicio_br) or not re.fullmatch(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}',fim_br):
                            raise ValueError('Formato inválido')
                        abertura=datetime.strptime(inicio_br,'%d/%m/%Y %H:%M')
                        encerramento=datetime.strptime(fim_br,'%d/%m/%Y %H:%M')
                        if (encerramento<=abertura or (encerramento-abertura).days>366):
                            erro_prazo='O encerramento deve ser posterior à abertura (máximo 366 dias).'
                        else:
                            inicio_iso=abertura.isoformat(timespec='minutes')
                            fim_iso=encerramento.isoformat(timespec='minutes')
                    except ValueError:
                        erro_prazo='Informe datas válidas no formato DD/MM/AAAA HH:MM.'
                if erro_prazo:
                    flash(erro_prazo,'erro')
                    return redirect(url_for('ark_play_criar',turma_id=tid,componente_id=cid,tipo_jogo=modo))
                if len(titulo)<4:
                    abort(400)
                selecionadas=[]
                tipo_necessario={'classica':('multipla_escolha','multipla escolha','múltipla escolha','objetiva','objetivo','multiple_choice'),
                               'verdadeiro_falso':('verdadeiro_falso',), 'associacao':('associacao',)}[modo]
                validas={q['id']:q for q in questoes if str(q['tipo_questao']).lower() in tipo_necessario and gabarito(q)}
                for valor in request.form.getlist('questoes'):
                    try:
                        qid=int(valor)
                    except ValueError:
                        abort(400)
                    if qid not in validas or qid in selecionadas:
                        abort(400)
                    selecionadas.append(qid)
                if not 1<=len(selecionadas)<=12:
                    flash('Selecione de 1 a 12 questões válidas para publicar a missão.','erro')
                else:
                    cur=gam.execute('''INSERT INTO missoes(escola_id,turma_id,componente_id,disciplina,titulo,instrucao,criado_por,modo,inicio_em,fim_em)
                        VALUES(?,?,?,?,?,?,?,?,?,?)''',
                        (turma['escola_id'],tid,cid,comp['nome'],titulo,instrucao,pessoa['id'],modo,inicio_iso,fim_iso))
                    mid=cur.lastrowid
                    for i,qid in enumerate(selecionadas):
                        explicacao=((request.form.get('explicacao_'+str(qid)) or '').strip() or (validas[qid]['explicacao'] if qid<0 else ''))[:1200]
                        gam.execute('INSERT INTO itens VALUES(?,?,?,?)',(mid,qid,i,explicacao))
                    gam.commit()
                    flash('Missão publicada para a turma.','success')
                    return redirect(url_for('ark_play_professor'))
            banco_visivel=[]
            for q in questoes:
                publico=questao_publica(q)
                tipo_necessario={'classica':('multipla_escolha','multipla escolha','múltipla escolha','objetiva','objetivo','multiple_choice'),
                               'verdadeiro_falso':('verdadeiro_falso',), 'associacao':('associacao',)}[modo]
                compativel=str(q['tipo_questao']).lower() in tipo_necessario and bool(gabarito(q))
                banco_visivel.append(dict(id=q['id'],q=q,compativel=compativel,html=publico['html'],
                    imagem=publico['imagem'],opcoes=opcoes(q), correta=gabarito(q),
                    assunto=str(q['assunto'] or ''),
                    habilidade=str((q['habilidade_bncc'] if 'habilidade_bncc' in q.keys() else '') or q['habilidade'] or ''),
                    descritor=str((q['descritor_saeb'] if 'descritor_saeb' in q.keys() else '') or ''),
                    disciplina=str(q['disciplina'] or ''),
                    dificuldade=str(q['dificuldade'] or ''),
                    origem='play' if q['id']<0 else 'banco'))
            return render_template('ark_play/criar.html',csrf=csrf(),turmas=turmas,escolas=escolas,escola_filtro=escola_filtro,pessoa=pessoa,
                                   turma=turma,tid=tid,comps=comps,cid=cid,comp=comp,
                                   questoes=questoes, banco_visivel=banco_visivel,modo=modo,modos=MODOS)

    @app.route('/ark-play/pedagogico/questoes/nova',methods=['GET','POST'])
    def ark_play_questao_nova():
        with closing(escolar()) as db, closing(progresso()) as gam:
            pessoa=staff(db)
            try:
                tid=int(request.values.get('turma_id','0'))
                cid=int(request.values.get('componente_id','0'))
            except ValueError:
                abort(400)
            if not tid or not cid: abort(400)
            turma,comp=disciplina_autorizada(db,pessoa,tid,cid)
            tipo=(request.values.get('tipo') or 'multipla_escolha').strip()
            if tipo not in ('multipla_escolha','verdadeiro_falso','associacao'): abort(400)
            if request.method=='POST':
                verificar_csrf()
                enunciado=(request.form.get('enunciado') or '').strip()
                habilidade=(request.form.get('habilidade') or '').strip()[:130]
                assunto=(request.form.get('assunto') or '').strip()[:130]
                explicacao=(request.form.get('explicacao') or '').strip()[:1200]
                if not 8<=len(enunciado)<=1600 or not explicacao or len(explicacao)<12:
                    flash('Informe o enunciado (8 a 1600 caracteres) e uma explicação com pelo menos 12 caracteres.','erro')
                else:
                    alternativas=[];correta='';pjs=[];erro=None
                    if tipo=='multipla_escolha':
                        alternativas=[{'letra':l,'texto':(request.form.get('alt_'+l) or '').strip()[:250]}
                                      for l in 'ABCD']
                        correta=(request.form.get('correta') or '').upper()
                        if any(not x['texto'] for x in alternativas) or correta not in ('A','B','C','D'):
                            erro='Preencha as quatro alternativas e selecione a correta.'
                    elif tipo=='verdadeiro_falso':
                        alternativas=[{'letra':'A','texto':'Verdadeiro'},{'letra':'B','texto':'Falso'}]
                        correta=(request.form.get('correta_vf') or '').upper()
                        if correta not in ('A','B'):
                            erro='Escolha verdadeiro ou falso.'
                    else:
                        for i in range(1,4):
                            esq=(request.form.get('termo_'+str(i)) or '').strip()[:180]
                            dir=(request.form.get('definicao_'+str(i)) or '').strip()[:240]
                            if esq and dir: pjs.append({'esquerda':esq,'direita':dir})
                        if len(pjs)<2 or len({x['esquerda'] for x in pjs})!=len(pjs) or len({x['direita'] for x in pjs})!=len(pjs):
                            erro='Informe pelo menos duas associações sem conceitos ou respostas repetidos.'
                    if erro:
                        flash(erro,'erro')
                    else:
                        gam.execute('''INSERT INTO questoes_play(escola_id,componente_id,disciplina,tipo,enunciado,
                            assunto,habilidade,alternativas_json,correta,pares_json,explicacao,criado_por)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
                            (turma['escola_id'],cid,comp['nome'],tipo,enunciado,assunto,habilidade,
                             json.dumps(alternativas,ensure_ascii=False),correta,
                             json.dumps(pjs,ensure_ascii=False),explicacao,pessoa['id']))
                        gam.commit()
                        flash('Questão salva na biblioteca pedagógica do ARK PLAY.','success')
                        modo={'multipla_escolha':'classica','verdadeiro_falso':'verdadeiro_falso',
                              'associacao':'associacao'}[tipo]
                        return redirect(url_for('ark_play_criar',turma_id=tid,componente_id=cid,tipo_jogo=modo))
            return render_template('ark_play/questao_nova.html',csrf=csrf(),turma=turma,comp=comp,
                                   tid=tid,cid=cid,tipo=tipo)

    @app.get('/ark-play/pedagogico/missao/<int:missao_id>/aluno/<int:aluno_id>')
    def ark_play_respostas_aluno(missao_id,aluno_id):
        with closing(escolar()) as db, closing(progresso()) as gam:
            pessoa=staff(db)
            missao=missao_autorizada(db,gam,missao_id,pessoa=pessoa)
            aluno=db.execute('''SELECT id,nome FROM alunos WHERE id=? AND turma_id=? AND escola_id=?''',
                             (aluno_id,missao['turma_id'],missao['escola_id'])).fetchone()
            if not aluno: abort(404)
            itens=itens_missao(gam,missao_id)
            respostas={r['questao_id']:r for r in gam.execute('''SELECT questao_id,resposta,acertou,criado_em
                FROM respostas WHERE missao_id=? AND aluno_id=?''',(missao_id,aluno_id)).fetchall()}
            detalhes=[]
            for item in itens:
                q=questao_por_ref(db,gam,item['questao_id'])
                if not q: continue
                publica=questao_publica(q)
                resposta=respostas.get(item['questao_id'])
                if resposta and q['tipo_questao']=='associacao':
                    try:
                        sequencia=json.loads(resposta['resposta'])
                        pares_originais=pares(q)
                        escolha='; '.join(f'{par["esquerda"]} → {pares_originais[int(idx)]["direita"]}'
                                          for par,idx in zip(pares_originais,sequencia))
                    except (ValueError,TypeError,IndexError,KeyError): escolha='Resposta registrada'
                    correta='Verifique os pares exibidos na questão'
                else:
                    alternativas={a['letra']:a['texto'] for a in opcoes(q)}
                    escolha=(f'{resposta["resposta"]} — {alternativas.get(resposta["resposta"], "")}'
                             if resposta else 'Não respondida')
                    letra=gabarito(q)
                    correta=f'{letra} — {alternativas.get(letra, "")}'
                detalhes.append(dict(html=publica['html'],imagem=publica['imagem'],
                                     resposta=escolha,correta=correta,
                                     acertou=resposta['acertou'] if resposta else None,
                                     habilidade=publica['habilidade'],
                                     data=resposta['criado_em'] if resposta else None))
            return render_template('ark_play/respostas_aluno.html',missao=missao,
                    aluno=aluno,detalhes=detalhes)

    @app.get('/ark-play/pedagogico/missao/<int:missao_id>')
    def ark_play_relatorio(missao_id):
        with closing(escolar()) as db, closing(progresso()) as gam:
            pessoa=staff(db)
            m=missao_autorizada(db,gam,missao_id,pessoa=pessoa)
            turma=db.execute('SELECT nome FROM turmas WHERE id=?',(m['turma_id'],)).fetchone()
            al=db.execute('SELECT id,nome FROM alunos WHERE turma_id=? AND escola_id=? ORDER BY nome',
                          (m['turma_id'],m['escola_id'])).fetchall()
            registros=gam.execute('SELECT aluno_id,questao_id,acertou FROM respostas WHERE missao_id=?',(missao_id,)).fetchall()
            dados={a['id']:{'nome':a['nome'],'respostas':0,'acertos':0} for a in al}
            total=len(itens_missao(gam,missao_id))
            for r in registros:
                if r['aluno_id'] in dados:
                    dados[r['aluno_id']]['respostas']+=1
                    dados[r['aluno_id']]['acertos']+=r['acertou']
            participantes=[dict(id=k,**v) for k,v in dados.items() if v['respostas']>0]
            itens=itens_missao(gam,missao_id)
            habilidades={}
            for item in itens:
                q=questao_por_ref(db,gam,item['questao_id'])
                if not q:
                    continue
                hab=q['habilidade'] or q['assunto'] or 'Sem habilidade informada'
                habilidades[hab]={'nome':hab,'questoes':0,'acertos':0,'taxa':None,'consolidadas':0}
            for item in itens:
                q=questao_por_ref(db,gam,item['questao_id'])
                if not q: continue
                hab=q['habilidade'] or q['assunto'] or 'Sem habilidade informada'
                r=gam.execute('SELECT COUNT(*) n,COALESCE(SUM(acertou),0) acertos FROM respostas WHERE missao_id=? AND questao_id=?',
                              (missao_id,item['questao_id'])).fetchone()
                habilidades[hab]['questoes']+=r['n']
                habilidades[hab]['acertos']+=r['acertos']
                habilidades[hab]['consolidadas']+=gam.execute('''SELECT COUNT(*) FROM revisoes
                   WHERE missao_id=? AND questao_id=? AND etapa>=2''',
                   (missao_id,item['questao_id'])).fetchone()[0]
            for v in habilidades.values():
                v['taxa']=round(v['acertos']/v['questoes']*100) if v['questoes'] else None
            return render_template('ark_play/relatorio.html',missao=m,turma=turma['nome'],
                                   total=total,alunos=len(al),participantes=participantes,
                                   habilidades=list(habilidades.values()))
