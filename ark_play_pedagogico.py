"""ARK PLAY pedagógico V25 — missões, revisões espaçadas e acompanhamento.

Somente consulta o cadastro escolar e o banco de questões da ArkEdus.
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
from datetime import date, timedelta
from pathlib import Path
from flask import abort, flash, redirect, render_template, request, session, url_for

from portal_aluno import preparar_enunciado_html_aluno

GESTORES = {'Administrador Geral', 'Administrador da Instituição', 'Secretaria'}
EQUIPE = GESTORES | {'Coordenador', 'Professor', 'Professor Autônomo'}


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
        if 'modo' not in [c[1] for c in db.execute('PRAGMA table_info(missoes)')]:
            db.execute("ALTER TABLE missoes ADD COLUMN modo TEXT NOT NULL DEFAULT 'classica'")
        return db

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
        return dict(row)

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
        ('revisor','Revisor dedicado','Acertou sua primeira revisão.'),
        ('superacao','Aprendi com o erro','Acertou na revisão após errar inicialmente.'),
        ('habilidade','Conhecimento consolidado','Avançou duas etapas de revisão.')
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

    def pontos_aluno(gam, aluno_id):
        dados=gam.execute('SELECT COUNT(*) n,COALESCE(SUM(acertou),0) a FROM respostas WHERE aluno_id=?',
                          (aluno_id,)).fetchone()
        revisao=gam.execute('SELECT COUNT(*) n,COALESCE(SUM(acertou),0) a FROM revisao_respostas WHERE aluno_id=?',
                            (aluno_id,)).fetchone()
        return int(2*dados['n'] + 8*dados['a'] + revisao['n'] + 4*revisao['a'])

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
        revisadas=gam.execute('SELECT COUNT(*) FROM revisao_respostas WHERE aluno_id=? AND acertou=1',
                             (aluno_id,)).fetchone()[0]
        atribuir('revisor',revisadas>0)
        superacao=gam.execute('''SELECT 1 FROM revisao_respostas rr JOIN respostas r
            ON r.aluno_id=rr.aluno_id AND r.missao_id=rr.missao_id AND r.questao_id=rr.questao_id
            WHERE rr.aluno_id=? AND rr.acertou=1 AND r.acertou=0 LIMIT 1''',(aluno_id,)).fetchone()
        atribuir('superacao',bool(superacao))
        atribuir('habilidade',bool(gam.execute('SELECT 1 FROM revisoes WHERE aluno_id=? AND etapa>=2 LIMIT 1',
                                            (aluno_id,)).fetchone()))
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
        if str(q['tipo_questao']).lower() not in ('multipla_escolha', 'multipla escolha', 'verdadeiro_falso'):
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
            if letra in 'ABCDE' and valor and letra not in [v['letra'] for v in itens]:
                itens.append({'letra': letra, 'texto': valor})
        if not itens:
            for l in 'ABCD':
                valor = str(q['alternativa_' + l.lower()] or '').strip()
                if valor:
                    itens.append({'letra': l, 'texto': valor})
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
        texto = (html.escape(q['enunciado'] or '').replace('\n','<br>') if proprio
                 else preparar_enunciado_html_aluno(q['enunciado'] or ''))
        return {'id': q['id'], 'html': texto,
                'alternativas':opcoes(q), 'tipo':q['tipo_questao'],
                'pares': pares(q), 'assunto': q['assunto'] or '',
                'habilidade': q['habilidade'] or q['assunto'] or 'Conhecimentos da disciplina'}

    def banco_questoes(db, escola_id, disciplina):
        rows = db.execute('''SELECT * FROM questoes WHERE
            (escola_id=? OR escola_id IS NULL) AND LOWER(TRIM(disciplina))=LOWER(TRIM(?))
            AND tipo_questao='multipla_escolha' ORDER BY id DESC LIMIT 500''',
            (escola_id,disciplina)).fetchall()
        return [q for q in rows if opcoes(q) and gabarito(q)]

    def missao_autorizada(db, gam, missao_id, aluno=None, pessoa=None):
        m = gam.execute('SELECT * FROM missoes WHERE id=?',(missao_id,)).fetchone()
        if not m:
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
            missoes = [dict(m) for m in gam.execute('''SELECT m.*,(SELECT COUNT(*) FROM itens i WHERE i.missao_id=m.id) total,
                (SELECT COUNT(*) FROM respostas r WHERE r.missao_id=m.id AND r.aluno_id=?) feitas
                FROM missoes m WHERE m.escola_id=? AND m.turma_id=? AND m.publicada=1 ORDER BY m.id DESC''',
                (aluno['id'],aluno['escola_id'],aluno['turma_id']))]
            hoje = date.today().isoformat()
            pendentes = gam.execute('''SELECT COUNT(*) FROM revisoes r JOIN missoes m ON m.id=r.missao_id
                WHERE r.aluno_id=? AND r.proxima_em<=? AND m.escola_id=? AND m.turma_id=? AND m.publicada=1''',
                (aluno['id'],hoje,aluno['escola_id'],aluno['turma_id'])).fetchone()[0]
            contagem = gam.execute('''SELECT COUNT(*) FROM revisoes r JOIN missoes m ON m.id=r.missao_id
                WHERE r.aluno_id=? AND r.etapa>=2 AND m.escola_id=? AND m.turma_id=? AND m.publicada=1''',
                (aluno['id'],aluno['escola_id'],aluno['turma_id'])).fetchone()[0]
            ganhos={r['codigo'] for r in gam.execute('SELECT codigo FROM conquistas WHERE aluno_id=? AND escola_id=?',
                                                     (aluno['id'],aluno['escola_id']))}
            pts=pontos_aluno(gam,aluno['id'])
            return render_template('ark_play/estudante.html',aluno=aluno,csrf=csrf(),missoes=missoes,
                                   pendentes=pendentes,consolidadas=contagem,pts=pts,nivel=pts//100+1,
                                   conquistas=CONQUISTAS,ganhos=ganhos)

    @app.get('/aluno/ark-play/missao/<int:missao_id>')
    def ark_play_missao(missao_id):
        with closing(escolar()) as db, closing(progresso()) as gam:
            aluno = estudante(db)
            m = missao_autorizada(db,gam,missao_id,aluno=aluno)
            itens,respostas,proxima,q = detalhes_missao(db,gam,missao_id,aluno['id'])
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
            pontuacao=pontos_aluno(gam,aluno['id'])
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
            missao_autorizada(db,gam,missao_id,aluno=aluno)
            itens,respostas,proxima,q = detalhes_missao(db,gam,missao_id,aluno['id'])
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
            hoje=date.today()
            insercao=gam.execute('''INSERT OR IGNORE INTO respostas(missao_id,aluno_id,questao_id,resposta,acertou)
                VALUES(?,?,?,?,?)''',(missao_id,aluno['id'],enviado,resp,acertou))
            if insercao.rowcount == 0:
                return redirect(url_for('ark_play_missao',missao_id=missao_id,resposta=enviado))
            gam.execute('''INSERT INTO revisoes(missao_id,aluno_id,questao_id,etapa,proxima_em)
                VALUES(?,?,?,?,?) ON CONFLICT(missao_id,aluno_id,questao_id)
                DO UPDATE SET etapa=excluded.etapa,proxima_em=excluded.proxima_em,atualizado_em=CURRENT_TIMESTAMP''',
                (missao_id,aluno['id'],enviado, 1 if acertou else 0,
                 (hoje+timedelta(days=3 if acertou else 1)).isoformat()))
            novas=premiar(gam,aluno['id'],aluno['escola_id'])
            gam.commit()
            if novas:
                nomes=[nome for codigo,nome,_ in CONQUISTAS if codigo in novas]
                flash('Nova conquista: '+', '.join(nomes)+'!', 'success')
        return redirect(url_for('ark_play_missao',missao_id=missao_id,resposta=enviado))

    def pergunta_da_revisao(db, gam, revisao):
        """Prefere uma questão equivalente para revisar um erro, se houver na missão."""
        origem = questao_por_ref(db,gam,revisao['questao_id'])
        if origem is None:
            return None
        if revisao['etapa'] != 0:
            return origem
        habilidade = (origem['habilidade'] or origem['assunto'] or '').strip().casefold()
        if not habilidade:
            return origem
        for item in itens_missao(gam, revisao['missao_id']):
            if item['questao_id'] == origem['id']:
                continue
            q = questao_por_ref(db,gam,item['questao_id'])
            if q and gabarito(q) and (q['habilidade'] or q['assunto'] or '').strip().casefold() == habilidade:
                return q
        return origem

    @app.get('/aluno/ark-play/revisoes')
    def ark_play_revisoes():
        with closing(escolar()) as db, closing(progresso()) as gam:
            aluno=estudante(db)
            hoje=date.today().isoformat()
            rows=gam.execute('''SELECT r.*,m.titulo,m.disciplina,m.turma_id,m.escola_id,m.publicada FROM revisoes r
                JOIN missoes m ON m.id=r.missao_id WHERE r.aluno_id=? ORDER BY r.proxima_em,r.missao_id LIMIT 300''',
                (aluno['id'],)).fetchall()
            due=[dict(r) for r in rows if r['proxima_em']<=hoje and r['escola_id']==aluno['escola_id'] and r['turma_id']==aluno['turma_id'] and r['publicada']]
            futuras=[dict(r) for r in rows if r['proxima_em']>hoje and r['escola_id']==aluno['escola_id'] and r['turma_id']==aluno['turma_id'] and r['publicada']]
            item=due[0] if due else None
            pergunta=None
            if item:
                q=pergunta_da_revisao(db,gam,item)
                if q and gabarito(q):
                    pergunta=questao_publica(q)
            return render_template('ark_play/revisoes.html',aluno=aluno,csrf=csrf(),atrasadas=due,
                                   futuras=futuras,atual=item,pergunta=pergunta)

    @app.post('/aluno/ark-play/revisoes/responder')
    def ark_play_revisao_responder():
        verificar_csrf()
        with closing(escolar()) as db, closing(progresso()) as gam:
            aluno=estudante(db)
            try:
                mid=int(request.form.get('missao_id','0'))
                qid=int(request.form.get('questao_id','0'))
            except ValueError:
                abort(400)
            missao_autorizada(db,gam,mid,aluno=aluno)
            revisão=gam.execute('''SELECT * FROM revisoes WHERE missao_id=? AND aluno_id=? AND questao_id=?
                AND proxima_em<=?''',(mid,aluno['id'],qid,date.today().isoformat())).fetchone()
            if not revisão:
                abort(409)
            q=pergunta_da_revisao(db,gam,revisão)
            if not q or not gabarito(q):
                abort(409)
            try:
                exibida_id=int(request.form.get('questao_exibida_id','0'))
            except ValueError:
                abort(400)
            if q['id'] != exibida_id:
                abort(409)
            resp,acertou=ler_resposta(q,request.form)
            etapa=min(revisão['etapa']+1,4) if acertou else 0
            dias={0:1,1:3,2:7,3:14,4:30}[etapa]
            gam.execute('''INSERT INTO revisao_respostas(missao_id,aluno_id,questao_id,resposta,acertou)
                VALUES(?,?,?,?,?)''',(mid,aluno['id'],qid,resp,acertou))
            gam.execute('''UPDATE revisoes SET etapa=?,proxima_em=?,atualizado_em=CURRENT_TIMESTAMP
                WHERE missao_id=? AND aluno_id=? AND questao_id=?''',
                (etapa,(date.today()+timedelta(days=dias)).isoformat(),mid,aluno['id'],qid))
            novas=premiar(gam,aluno['id'],aluno['escola_id'])
            gam.commit()
            item=gam.execute('SELECT explicacao FROM itens WHERE missao_id=? AND questao_id=?',
                             (mid,q['id'])).fetchone()
            explicacao=(item['explicacao'] if item else '') or 'Releia o conteúdo e tente explicar o raciocínio com suas palavras.'
            mensagem = ('Acertou! Você revisará o conteúdo novamente.' if acertou else
                        f'Ainda não foi dessa vez. '+ ('Revise as associações. ' if q['tipo_questao']=='associacao' else f'Resposta correta: {gabarito(q)}. ') + explicacao)
            flash(mensagem,'success' if acertou else 'erro')
            if novas:
                flash('Nova conquista: '+', '.join(nome for code,nome,_ in CONQUISTAS if code in novas),'success')
        return redirect(url_for('ark_play_revisoes'))

    def turmas_staff(db,pessoa):
        sql='SELECT * FROM turmas t WHERE 1=1'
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
        return db.execute(sql+' ORDER BY t.nome',(args)).fetchall()

    @app.get('/ark-play/pedagogico')
    def ark_play_professor():
        with closing(escolar()) as db, closing(progresso()) as gam:
            pessoa=staff(db)
            turmas=turmas_staff(db,pessoa)
            ids=[t['id'] for t in turmas]
            missoes=[]
            if ids:
                ids_p=','.join('?' for _ in ids)
                missoes=[dict(m) for m in gam.execute(f'''SELECT m.*,
                    (SELECT COUNT(DISTINCT aluno_id) FROM respostas r WHERE r.missao_id=m.id) participantes,
                    (SELECT COUNT(*) FROM respostas r WHERE r.missao_id=m.id) respostas_total,
                    (SELECT COUNT(*) FROM respostas r WHERE r.missao_id=m.id AND r.acertou=1) acertos
                    FROM missoes m WHERE m.turma_id IN ({ids_p}) ORDER BY m.id DESC LIMIT 100''',ids)]
            return render_template('ark_play/professor.html',csrf=csrf(),pessoa=pessoa,missoes=missoes,
                                   turmas=turmas)

    @app.route('/ark-play/pedagogico/criar',methods=['GET','POST'])
    def ark_play_criar():
        with closing(escolar()) as db, closing(progresso()) as gam:
            pessoa=staff(db)
            turmas=turmas_staff(db,pessoa)
            try:
                tid=int(request.values.get('turma_id','0'))
                cid=int(request.values.get('componente_id','0'))
            except ValueError:
                abort(400)
            if tid:
                turma=turma_autorizada(db,pessoa,tid)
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
                questoes=banco_questoes(db,turma['escola_id'],comp['nome'])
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
                questoes=([*questoes,*personalizadas] if modo=='classica' else personalizadas)
            if request.method=='POST':
                verificar_csrf()
                if not comp:
                    abort(400)
                titulo=(request.form.get('titulo') or '').strip()[:130]
                instrucao=(request.form.get('instrucao') or '').strip()[:700]
                if len(titulo)<4:
                    abort(400)
                selecionadas=[]
                validas={q['id']:q for q in questoes}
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
                    cur=gam.execute('''INSERT INTO missoes(escola_id,turma_id,componente_id,disciplina,titulo,instrucao,criado_por,modo)
                        VALUES(?,?,?,?,?,?,?,?)''',
                        (turma['escola_id'],tid,cid,comp['nome'],titulo,instrucao,pessoa['id'],modo))
                    mid=cur.lastrowid
                    for i,qid in enumerate(selecionadas):
                        explicacao=((request.form.get('explicacao_'+str(qid)) or '').strip() or (validas[qid]['explicacao'] if qid<0 else ''))[:1200]
                        gam.execute('INSERT INTO itens VALUES(?,?,?,?)',(mid,qid,i,explicacao))
                    gam.commit()
                    flash('Missão publicada para a turma.','success')
                    return redirect(url_for('ark_play_professor'))
            return render_template('ark_play/criar.html',csrf=csrf(),turmas=turmas,
                                   turma=turma,tid=tid,comps=comps,cid=cid,comp=comp,
                                   questoes=questoes,modo=modo,modos=MODOS)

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
