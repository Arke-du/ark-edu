"""Portal estudantil integrado às aplicações e ao login único da ARK EDUS.

Não expõe endpoints administrativos ao estudante. As respostas e os prazos de
prova são confirmados no servidor; o JavaScript apenas melhora a experiência.
"""
import secrets
import sqlite3
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
from html import escape as escape_html
from html.parser import HTMLParser
from flask import (request, session, redirect, url_for, render_template,
                   flash, abort, jsonify)
from werkzeug.security import generate_password_hash
from acesso_estudantes_v29 import garantir_esquema, VERSAO_TERMOS_ESTUDANTES
import re

FUSO = ZoneInfo('America/Araguaina')


class _SanitizadorEnunciadoAluno(HTMLParser):
    """Exibe somente HTML seguro das questões, inclusive figuras do editor.

    A tela pública para estudantes não deve renderizar eventos, scripts,
    iframes ou estilos arbitrários que possam existir nos registros antigos.
    """
    TAGS = frozenset({
        "p", "div", "span", "br", "strong", "b", "em", "i", "u", "s",
        "ul", "ol", "li", "figure", "figcaption", "img", "sub", "sup",
        "table", "thead", "tbody", "tr", "th", "td", "blockquote",
        "h1", "h2", "h3", "h4", "h5", "h6", "a", "hr"
    })
    VAZIAS = frozenset({"br", "img", "hr"})
    REMOVER_CONTEUDO = frozenset({"script", "style", "iframe", "object", "embed", "svg", "math"})

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes = []
        self.bloqueados = 0

    @staticmethod
    def _url_segura(url, imagem=False):
        url = (url or "").strip().replace("\\", "/")
        if not url or any(ord(c) < 32 for c in url):
            return ""
        if imagem and re.match(r"^data:image/(?:png|jpe?g|webp|gif);base64,[a-zA-Z0-9+/=]+$", url, re.I):
            return url if len(url) <= 12_000_000 else ""
        if url.startswith("//"):
            return ""
        partes = urlsplit(url)
        if partes.scheme:
            return url if partes.scheme.lower() == "https" and partes.netloc else ""
        if url.startswith("/static/uploads/"):
            return "/uploads/" + url[len("/static/uploads/"):]
        if url.startswith("static/uploads/"):
            return "/uploads/" + url[len("static/uploads/"):]
        if url.startswith("uploads/"):
            return "/uploads/" + url[len("uploads/"):]
        if url.startswith("/"):
            return url
        return ""  # Não permitir URLs relativas imprevisíveis ou esquemas executáveis.

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in self.REMOVER_CONTEUDO:
            self.bloqueados += 1
            return
        if self.bloqueados or tag not in self.TAGS:
            return
        atributos = dict(attrs)
        seguros = []
        if tag == "img":
            src = self._url_segura(atributos.get("src"), imagem=True)
            if not src:
                return
            seguros.append('src="' + escape_html(src, quote=True) + '"')
            seguros.append('alt="' + escape_html(atributos.get("alt") or "Imagem do enunciado", quote=True) + '"')
            seguros.append('loading="lazy"')
        elif tag == "a":
            url = self._url_segura(atributos.get("href"))
            if url:
                seguros.append('href="' + escape_html(url, quote=True) + '"')
                seguros.append('rel="noopener noreferrer"')
        self.partes.append("<" + tag + (" " + " ".join(seguros) if seguros else "") + ">")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self.REMOVER_CONTEUDO:
            self.bloqueados = max(0, self.bloqueados - 1)
            return
        if not self.bloqueados and tag in self.TAGS and tag not in self.VAZIAS:
            self.partes.append("</" + tag + ">")

    def handle_data(self, data):
        if not self.bloqueados:
            self.partes.append(escape_html(data))


def preparar_enunciado_html_aluno(valor):
    """Preserva figuras e formatação da questão sem permitir JavaScript no HTML."""
    if not valor:
        return ""
    parser = _SanitizadorEnunciadoAluno()
    parser.feed(str(valor))
    parser.close()
    return "".join(parser.partes)


def salvar_acesso(cursor, aluno_id, login, senha, ativo=True):
    login = login.strip().lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9._@-]{2,79}', login):
        raise ValueError('Login deve ter de 3 a 80 caracteres válidos.')
    if cursor.execute('SELECT 1 FROM usuarios WHERE LOWER(TRIM(email))=?', (login,)).fetchone():
        raise ValueError('Este login já está em uso.')
    anterior = cursor.execute('SELECT senha_hash FROM acessos_alunos WHERE aluno_id=?', (aluno_id,)).fetchone()
    if senha and not 8 <= len(senha) <= 128:
        raise ValueError('A senha deve ter de 8 a 128 caracteres.')
    if not senha and not anterior:
        raise ValueError('Informe uma senha para criar o acesso.')
    if cursor.execute('SELECT 1 FROM acessos_alunos WHERE login=? AND aluno_id<>?', (login, aluno_id)).fetchone():
        raise ValueError('Este login já está em uso.')
    senha_hash = generate_password_hash(senha) if senha else anterior[0]
    cursor.execute('''INSERT INTO acessos_alunos(aluno_id,login,senha_hash,ativo,versao)
        VALUES(?,?,?,?,?) ON CONFLICT(aluno_id) DO UPDATE SET login=excluded.login,
        senha_hash=excluded.senha_hash,ativo=excluded.ativo,versao=excluded.versao''',
        (aluno_id,login,senha_hash,int(ativo),secrets.token_hex(24)))


def init_portal(app, conectar, cargo_permitido, obter_escola,
                garantir_aplicacoes, questoes_aplicacao, tipo_discursivo,
                sincronizar_status, caminho_db=None):
    with conectar() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS acessos_alunos(
            aluno_id INTEGER PRIMARY KEY REFERENCES alunos(id) ON DELETE CASCADE,
            login TEXT NOT NULL UNIQUE COLLATE NOCASE, senha_hash TEXT NOT NULL,
            ativo INTEGER NOT NULL DEFAULT 1, versao TEXT NOT NULL)''')
        garantir_esquema(db.cursor())
        for tabela, coluna, outra, outra_coluna in [
            ('acessos_alunos','login','usuarios','email'),
            ('usuarios','email','acessos_alunos','login')
        ]:
            for evento in ('INSERT','UPDATE OF '+coluna):
                nome = 'login_unico_'+tabela+('_insert' if evento == 'INSERT' else '_update')
                db.execute(f'''CREATE TRIGGER IF NOT EXISTS {nome} BEFORE {evento} ON {tabela}
                    WHEN EXISTS (SELECT 1 FROM {outra} WHERE LOWER(TRIM({outra_coluna}))=LOWER(TRIM(NEW.{coluna})))
                    BEGIN SELECT RAISE(ABORT,'Login indisponível'); END''')
        db.execute('''CREATE TABLE IF NOT EXISTS materiais_alunos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            escola_id INTEGER NOT NULL,
            turma_id INTEGER NOT NULL,
            titulo TEXT NOT NULL,
            descricao TEXT,
            link TEXT,
            criado_por INTEGER,
            publicado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (turma_id) REFERENCES turmas(id) ON DELETE CASCADE
        )''')
        db.commit()

    def csrf():
        return session.setdefault('portal_csrf', secrets.token_hex(32))

    def validar_csrf():
        token = session.get('portal_csrf', '')
        recebido = request.headers.get('X-CSRF-Token', '') or request.form.get('portal_csrf', '')
        if not token or not secrets.compare_digest(token, recebido):
            abort(400)

    def estudante(db):
        if not session.get('aluno_id'):
            return None
        aluno = db.execute('''SELECT a.id,a.nome,a.matricula,a.escola_id,a.turma_id,
            t.nome AS turma,e.nome_instituicao
            FROM acessos_alunos x JOIN alunos a ON a.id=x.aluno_id
            LEFT JOIN turmas t ON t.id=a.turma_id
            LEFT JOIN escolas e ON e.id=a.escola_id
            WHERE x.aluno_id=? AND x.versao=? AND x.ativo=1''',
            (session.get('aluno_id'),session.get('aluno_versao'))).fetchone()
        return dict(aluno) if aluno else None

    def bd_estudante():
        db = conectar()
        db.row_factory = sqlite3.Row
        aluno = estudante(db)
        if not aluno:
            db.close()
            session.clear()
            return None, None
        return db, aluno

    alunos_rotas = {
        'portal_aluno', 'aluno_avaliacoes', 'aluno_resultados',
        'aluno_materiais', 'aluno_turmas', 'aluno_prova', 'aluno_salvar_resposta',
        'aluno_iniciar_prova', 'aluno_finalizar_prova', 'aluno_revisar_prova', 'sair_aluno',
        'ark_play_estudante', 'ark_play_missao', 'ark_play_responder',
        'ark_play_revisoes', 'ark_play_revisao_responder',
        'static', 'servir_upload', 'login', 'login_aluno',
        'aluno_primeiro_acesso', 'site_termos', 'site_privacidade',
    }

    @app.before_request
    def isolar_portal_aluno():
        if not session.get('aluno_id'): return
        if request.endpoint not in alunos_rotas:
            return redirect(url_for('aluno_primeiro_acesso')) if request.method == 'GET' else abort(403)
        if request.endpoint in ('static','servir_upload','site_termos','site_privacidade','aluno_primeiro_acesso'):
            return
        # A obrigação é conferida no banco, não no JavaScript ou no navegador.
        with conectar() as db:
            row=db.execute('''SELECT senha_temporaria,termos_estudante_versao,versao,ativo
                FROM acessos_alunos WHERE aluno_id=?''', (session.get('aluno_id'),)).fetchone()
            if not row or row[2]!=session.get('aluno_versao') or not row[3]:
                session.clear()
                return redirect(url_for('login'))
            if row[0] or row[1]!=VERSAO_TERMOS_ESTUDANTES:
                return redirect(url_for('aluno_primeiro_acesso')) if request.method=='GET' else abort(403)

    @app.route('/aluno/login', methods=['GET'])
    def login_aluno():
        return redirect(url_for('login'))

    @app.route('/aluno/primeiro-acesso', methods=['GET','POST'])
    def aluno_primeiro_acesso():
        db, aluno=bd_estudante()
        if not aluno: return redirect(url_for('login'))
        try:
            conta=db.execute('''SELECT senha_temporaria,termos_estudante_versao,senha_hash,
                primeiro_acesso_falhas,primeiro_acesso_bloqueado_ate
                FROM acessos_alunos WHERE aluno_id=?''',(aluno['id'],)).fetchone()
            obrigatorio=conta[0] or conta[1]!=VERSAO_TERMOS_ESTUDANTES
            if not obrigatorio: return redirect(url_for('portal_aluno'))
            if request.method=='POST':
                validar_csrf()
                if conta['primeiro_acesso_bloqueado_ate']:
                    try:
                        ate=datetime.fromisoformat(conta['primeiro_acesso_bloqueado_ate'])
                    except ValueError:
                        ate=None
                    if ate and datetime.now(timezone.utc) < ate.replace(tzinfo=timezone.utc):
                        abort(429)
                matricula=(request.form.get('matricula') or '').strip()
                senha=(request.form.get('nova_senha') or '')
                confirma=(request.form.get('confirmar_senha') or '')
                marcada=request.form.get('aceite_termos')=='1' and request.form.get('aceite_privacidade')=='1'
                matricula_real=str(aluno['matricula'] or '').strip()
                if not matricula_real or not secrets.compare_digest(matricula,matricula_real):
                    tentativas=int(conta['primeiro_acesso_falhas'] or 0)+1
                    ate=(datetime.now(timezone.utc)+timedelta(minutes=15)).replace(tzinfo=None).isoformat() if tentativas>=5 else None
                    db.execute('''UPDATE acessos_alunos SET primeiro_acesso_falhas=?,
                        primeiro_acesso_bloqueado_ate=? WHERE aluno_id=?''',
                        (0 if ate else tentativas,ate,aluno['id']))
                    db.commit()
                    flash('Confira o número da matrícula com sua escola.', 'erro')
                elif len(senha)<10 or len(senha)>128 or not re.search('[A-Za-z]',senha) or not re.search(r'\d',senha):
                    flash('A nova senha deve conter pelo menos 10 caracteres, letras e números.', 'erro')
                elif senha in ('12345678',) or senha.lower() in (aluno['nome'].lower(),aluno['nome'].split()[0].lower()):
                    flash('Escolha uma senha diferente da senha provisória e do seu nome.','erro')
                elif senha!=confirma:
                    flash('As senhas informadas não coincidem.','erro')
                elif not marcada:
                    flash('Leia os avisos e confirme os documentos de uso e privacidade.','erro')
                else:
                    versao=secrets.token_hex(24)
                    db.execute('''UPDATE acessos_alunos SET senha_hash=?,senha_temporaria=0,
                        termos_estudante_versao=?,termos_estudante_aceitos_em=CURRENT_TIMESTAMP,
                        primeira_senha_alterada_em=CURRENT_TIMESTAMP,versao=?,
                        primeiro_acesso_falhas=0,primeiro_acesso_bloqueado_ate=NULL WHERE aluno_id=?''',
                        (generate_password_hash(senha),VERSAO_TERMOS_ESTUDANTES,versao,aluno['id']))
                    db.execute('''INSERT INTO auditoria_acesso_estudantes(aluno_id,evento,detalhes)
                        VALUES(?,?,?)''',(aluno['id'],'PRIMEIRO_ACESSO',VERSAO_TERMOS_ESTUDANTES))
                    db.commit()
                    session['aluno_versao']=versao
                    flash('Senha atualizada. Seu acesso está protegido.', 'success')
                    return redirect(url_for('portal_aluno'))
            return render_template('aluno/primeiro_acesso.html',aluno=aluno,csrf=csrf(),
                                   versao=VERSAO_TERMOS_ESTUDANTES)
        finally:
            db.close()

    def agora():
        return datetime.now(FUSO)

    def data_local(texto):
        if not texto:
            return None
        try:
            data = datetime.fromisoformat(str(texto))
            return data.astimezone(FUSO) if data.tzinfo else data.replace(tzinfo=FUSO)
        except (ValueError, TypeError):
            return None

    def politica_valida(dado):
        # Só o servidor decide se nota e gabarito podem ser revelados.
        tipo = dado.get('tipo_aplicacao') or 'impressa'
        if tipo != 'digital':
            return True  # Impressas seguem a correção e a nota já lançada.
        if not dado.get('enviada_em'):
            return False
        politica = dado.get('politica_resultados') or 'oculto'
        if politica == 'entrega':
            return True
        if politica == 'apos_periodo':
            fim = data_local(dado.get('fim_em'))
            return bool(fim and agora() >= fim)
        return False

    def resultado_disponivel(dado):
        if not politica_valida(dado):
            return False
        if int(dado.get('discursiva_pendente') or 0):
            return False
        if (dado.get('tipo_aplicacao') or 'impressa') == 'digital':
            if not dado.get('enviada_em') or not int(dado.get('objetiva_corrigida') or 0):
                return False
        else:
            status = str(dado.get('status_aluno') or '').strip().lower()
            # Não expor gabarito impresso antes de registrar a correção.
            if not (int(dado.get('objetiva_corrigida') or 0)
                    or dado.get('nota_final') is not None
                    or status in ('corrigido', 'corrigida', 'finalizado', 'finalizada')):
                return False
        if int(dado.get('tem_nota') or 0) and dado.get('nota_final') is None:
            return False
        return True

    def enriquecer_avaliacao(dado):
        inicio, fim = data_local(dado.get('inicio_em')), data_local(dado.get('fim_em'))
        tipo = dado.get('tipo_aplicacao') or 'impressa'
        status = str(dado.get('status_aluno') or '').strip().lower()
        if tipo == 'impressa':
            if status in ('ausente', 'faltou'):
                dado['situacao'] = 'Ausente'
            elif (dado.get('nota_final') is not None
                  or int(dado.get('objetiva_corrigida') or 0)
                  or status in ('corrigido','corrigida','finalizado','finalizada')):
                dado['situacao'] = 'Corrigida' if not dado.get('discursiva_pendente') else 'Em correção'
            elif status not in ('', 'aguardando aplicação','aguardando aplicacao'):
                dado['situacao'] = 'Em correção'
            else:
                dado['situacao'] = 'Programada'
        elif dado.get('enviada_em'):
            dado['situacao'] = 'Entregue'
        elif inicio and agora() < inicio:
            dado['situacao'] = 'Agendada'
        elif fim and agora() > fim:
            dado['situacao'] = 'Encerrada'
        elif dado.get('iniciada_em'):
            dado['situacao'] = 'Em andamento'
        else:
            dado['situacao'] = 'Disponível' if inicio and fim else 'Aguardando agendamento'
        dado['resultado_liberado'] = resultado_disponivel(dado)
        dado['nota_visivel'] = (dado['resultado_liberado']
             and int(dado.get('tem_nota') or 0) and dado.get('nota_final') is not None)
        dado['aguarda_correcao'] = bool(dado.get('discursiva_pendente'))
        for campo in ('inicio_em','fim_em','data_aplicacao'):
            dt=data_local(dado.get(campo))
            dado[campo+'_br']=dt.strftime('%d/%m/%Y às %H:%M') if dt and campo!='data_aplicacao' else (dt.strftime('%d/%m/%Y') if dt else '')
        return dado

    def listar_avaliacoes(db, aluno_id):
        # Inclui todas as aplicações vinculadas ao aluno, independentemente
        # do formato. Não criar novos vínculos a partir apenas da turma.
        rows = db.execute('''SELECT ap.id,ap.nome,ap.data_aplicacao,
            COALESCE(ap.tipo_aplicacao,'impressa') AS tipo_aplicacao,
            ap.inicio_em,ap.fim_em,ap.duracao_minutos,ap.politica_resultados,
            ap.status AS status_aplicacao,pr.nome AS prova_nome,
            pr.disciplina,pr.tem_nota,
            aa.modelo,aa.status AS status_aluno,aa.nota_final,
            aa.objetiva_corrigida,aa.discursiva_pendente,
            tt.iniciada_em,tt.enviada_em,
            (SELECT COUNT(*) FROM prova_questoes pq WHERE pq.prova_id=ap.prova_id) AS questoes
            FROM aplicacao_alunos aa JOIN aplicacoes ap ON ap.id=aa.aplicacao_id
            JOIN provas pr ON pr.id=ap.prova_id
            LEFT JOIN avaliacoes_digitais_tentativas tt
                ON tt.aplicacao_id=ap.id AND tt.aluno_id=aa.aluno_id
            WHERE aa.aluno_id=?
            ORDER BY COALESCE(ap.inicio_em, ap.data_aplicacao, ap.criado_em) DESC,ap.id DESC''',
            (aluno_id,)).fetchall()
        return [enriquecer_avaliacao(dict(row)) for row in rows]

    def render_pagina(template, db, aluno, **dados):
        return render_template(template, aluno=aluno, csrf=csrf(), **dados)

    def tarefas_pendentes(avaliacoes, resumo):
        atividades=[]
        for a in avaliacoes:
            situacao=a['situacao']
            digital=a['tipo_aplicacao']=='digital'
            if digital:
                if a.get('enviada_em') or situacao not in ('Disponível','Em andamento','Agendada','Aguardando agendamento'):
                    continue
            else:
                # Uma prova impressa já ocorrida ou em correção não é tarefa a realizar.
                dia=(a.get('data_aplicacao') or '')[:10]
                if situacao not in ('Programada', 'Agendada') or not dia or dia<agora().date().isoformat():
                    continue
            prazo=data_local(a.get('fim_em') if digital else a.get('data_aplicacao'))
            nome=(a.get('nome') or a.get('prova_nome') or 'Avaliação').strip()
            if nome.lower().startswith('aplicação - '): nome=nome[len('Aplicação - '):].strip()
            atividades.append(dict(tipo='Avaliação',titulo=nome,disciplina=a.get('disciplina') or '',
                prazo=prazo.strftime('%d/%m/%Y às %H:%M') if prazo else '',
                ordenar=prazo.isoformat() if prazo else '9999',
                estado=situacao,
                url=url_for('aluno_prova',aplicacao_id=a['id']) if digital and situacao in ('Disponível','Em andamento') else url_for('aluno_avaliacoes'),
                acao='Continuar' if digital and situacao=='Em andamento' else ('Iniciar' if digital and situacao=='Disponível' else 'Ver avaliações')))
        for m in resumo.get('pendentes',[]):
            status=m['status']
            atividades.append(dict(tipo='Missão',titulo=m['titulo'],disciplina=m['disciplina'],
               prazo=m['prazo'], ordenar='9999',estado='Programada' if status=='agendada' else 'Disponível',
               url=url_for('ark_play_estudante') if status=='agendada' else url_for('ark_play_missao',missao_id=m['id']),
               acao='Ver missões' if status=='agendada' else 'Jogar'))
        atividades.sort(key=lambda x:(x['ordenar'],0 if x['tipo']=='Missão' else 1))
        return atividades

    def abrir_lista(modo):
        garantir_aplicacoes()
        db, aluno = bd_estudante()
        if not aluno:
            return redirect(url_for('login'))
        try:
            avaliacoes = listar_avaliacoes(db, aluno['id'])
            if modo == 'inicio':
                from ark_play_pedagogico import consultar_resumo_ark_play
                resumo = consultar_resumo_ark_play(caminho_db,aluno) if caminho_db else {
                  'pontos':0,'nivel':1,'pendentes':[],'concluidas':0,'perdidas':0}
                tarefas=tarefas_pendentes(avaliacoes,resumo)
                return render_pagina('aluno/inicio.html',db,aluno,resumo=resumo,
                                    tarefas=tarefas[:8],total_tarefas=len(tarefas))
            if modo == 'resultados':
                avaliacoes = [a for a in avaliacoes if a['resultado_liberado']
                    or a['situacao'] in ('Entregue', 'Corrigida', 'Em correção')]
            return render_pagina('aluno/painel.html',db,aluno,
                               modo=modo,avaliacoes=avaliacoes)
        finally:
            db.close()

    @app.get('/aluno/portal')
    def portal_aluno():
        return abrir_lista('inicio')

    @app.get('/aluno/avaliacoes')
    def aluno_avaliacoes():
        return abrir_lista('avaliacoes')

    @app.get('/aluno/resultados')
    def aluno_resultados():
        return abrir_lista('resultados')

    @app.get('/aluno/materiais')
    def aluno_materiais():
        db, aluno = bd_estudante()
        if not aluno:
            return redirect(url_for('login'))
        try:
            materiais = db.execute('''SELECT m.titulo,m.descricao,m.link,m.publicado_em,t.nome AS turma
                FROM materiais_alunos m JOIN turmas t ON t.id=m.turma_id
                WHERE m.escola_id=? AND EXISTS(
                    SELECT 1 FROM aluno_matriculas am
                    WHERE am.aluno_id=? AND am.turma_id=m.turma_id
                ) ORDER BY m.publicado_em DESC''',
                (aluno['escola_id'],aluno['id'])).fetchall()
            return render_pagina('aluno/materiais.html',db,aluno,materiais=materiais)
        finally:
            db.close()

    @app.get('/aluno/turmas')
    def aluno_turmas():
        db, aluno = bd_estudante()
        if not aluno:
            return redirect(url_for('login'))
        try:
            turmas = db.execute('''SELECT DISTINCT t.id,t.escola_id,t.nome,t.turno,t.etapa,t.ano,
                am.situacao,ano.ano AS ano_letivo
                FROM aluno_matriculas am JOIN turmas t ON t.id=am.turma_id
                LEFT JOIN anos_letivos ano ON ano.id=am.ano_letivo_id
                WHERE am.aluno_id=? AND t.escola_id=? ORDER BY ano.ano DESC,t.nome''',
                (aluno['id'],aluno['escola_id'])).fetchall()
            resultado=[]
            for turma in turmas:
                professores=db.execute('''SELECT DISTINCT nome,disciplina FROM (
                    SELECT u.nome AS nome,cc.nome AS disciplina
                    FROM professor_vinculos pv
                    JOIN usuarios u ON u.id=pv.professor_id AND u.ativo=1
                    LEFT JOIN componentes_curriculares cc ON cc.id=pv.componente_id
                    WHERE pv.turma_id=? AND u.escola_id=?
                    UNION
                    SELECT u.nome AS nome,cc.nome AS disciplina
                    FROM professor_componentes pc
                    JOIN usuarios u ON u.id=pc.professor_id AND u.ativo=1
                    LEFT JOIN componentes_curriculares cc ON cc.id=pc.componente_id
                    WHERE pc.turma_id=? AND pc.escola_id=? AND u.escola_id=?
                    ) ORDER BY nome,disciplina''',
                    (turma['id'],turma['escola_id'],turma['id'],turma['escola_id'],turma['escola_id'])).fetchall()
                info=dict(turma)
                agrupados={}
                for professor in professores:
                    nome=(professor['nome'] or '').strip()
                    if not nome: continue
                    grupo=agrupados.setdefault(nome,{'nome':nome,'disciplinas':[]})
                    disciplina=(professor['disciplina'] or 'Componente não informado').strip()
                    if disciplina not in grupo['disciplinas']: grupo['disciplinas'].append(disciplina)
                info['professores']=list(agrupados.values())
                resultado.append(info)
            return render_pagina('aluno/turmas.html',db,aluno,turmas=resultado)
        finally:
            db.close()

    @app.post('/aluno/sair')
    def sair_aluno():
        validar_csrf()
        session.clear()
        return redirect(url_for('login'))

    def prova_autorizada(db, aluno_id, aplicacao_id):
        row = db.execute('''SELECT ap.*,pr.nome AS prova_nome,pr.disciplina,
            pr.tem_nota,aa.modelo,aa.status AS status_aluno,
            aa.nota_final,aa.objetiva_corrigida,aa.discursiva_pendente,
            tt.iniciada_em,tt.enviada_em
            FROM aplicacao_alunos aa JOIN aplicacoes ap ON ap.id=aa.aplicacao_id
            JOIN provas pr ON pr.id=ap.prova_id
            LEFT JOIN avaliacoes_digitais_tentativas tt ON tt.aplicacao_id=ap.id AND tt.aluno_id=aa.aluno_id
            WHERE ap.id=? AND aa.aluno_id=? AND ap.tipo_aplicacao='digital' ''',
            (aplicacao_id,aluno_id)).fetchone()
        if not row:
            abort(404)
        return dict(row)

    def prazo(prova):
        if not prova['iniciada_em']:
            return None
        iniciada = datetime.fromisoformat(prova['iniciada_em'])
        if iniciada.tzinfo is None:
            iniciada = iniciada.replace(tzinfo=timezone.utc)
        fim = data_local(prova['fim_em'])
        duracao = iniciada + timedelta(minutes=int(prova['duracao_minutos'] or 45))
        return min(duracao, fim) if fim else duracao

    def questoes_seguras(db, prova):
        questoes = questoes_aplicacao(db.cursor(),prova['id'],prova['modelo'])
        return [{
            'id':q['id'], 'numero':n, 'enunciado':q['enunciado'],
            'enunciado_html':preparar_enunciado_html_aluno(q.get('enunciado_html')),
            'imagem':q.get('imagem') or '', 'peso':float(q.get('peso') or 0),
            'discursiva':tipo_discursivo(q.get('tipo_questao')),
            'alternativas':q.get('alternativas',[]),
        } for n,q in enumerate(questoes,1)]

    def finalizar(db, prova, aluno_id):
        """Entrega idempotente; correção apenas no servidor, sem expor gabarito."""
        if prova['enviada_em']:
            return
        agora_utc = datetime.now(timezone.utc).isoformat()
        atualizacao = db.execute('''UPDATE avaliacoes_digitais_tentativas SET enviada_em=?
            WHERE aplicacao_id=? AND aluno_id=? AND enviada_em IS NULL''',
            (agora_utc,prova['id'],aluno_id))
        if atualizacao.rowcount == 0:
            return
        questoes = questoes_aplicacao(db.cursor(),prova['id'],prova['modelo'])
        respostas = {r['questao_id']:r['resposta'] for r in db.execute('''
            SELECT questao_id,resposta FROM avaliacoes_digitais_respostas
            WHERE aplicacao_id=? AND aluno_id=?''',(prova['id'],aluno_id))}
        corrigidas = 0
        objetivas = 0
        discursivas = 0
        nota = 0.0
        peso_objetiva = sum(float(q.get('peso') or 0) for q in questoes if not tipo_discursivo(q.get('tipo_questao')))
        total_obj = sum(1 for q in questoes if not tipo_discursivo(q.get('tipo_questao')))
        for numero,q in enumerate(questoes,1):
            resposta = respostas.get(q['id'],'').strip()
            if tipo_discursivo(q.get('tipo_questao')):
                discursivas += 1
                db.execute('''INSERT INTO respostas_discursivas_aplicacao
                    (aplicacao_id,aluno_id,questao_id,numero_exibicao,texto_resposta)
                    VALUES (?,?,?,?,?) ON CONFLICT(aplicacao_id,aluno_id,questao_id)
                    DO UPDATE SET texto_resposta=excluded.texto_resposta''',
                    (prova['id'],aluno_id,q['id'],numero,resposta))
                continue
            objetivas += 1
            letras = [a['letra'].upper() for a in q.get('alternativas',[])]
            marcada = resposta.upper() if resposta.upper() in letras else ''
            corretas = set(q.get('respostas_corretas_modelo') or [])
            anulada = bool(q.get('anulada'))
            acerto = int(anulada or (marcada != '' and marcada in corretas))
            corrigidas += acerto
            peso = float(q.get('peso') or 0)
            if not peso_objetiva and total_obj:
                peso = 10 / total_obj
            if acerto:
                nota += peso
            db.execute('''INSERT INTO aplicacao_respostas_objetivas
                (aplicacao_id,aluno_id,numero_questao,questao_id,modelo,
                 resposta,situacao,resposta_correta,acertou,origem,anulada)
                VALUES(?,?,?,?,?,?,?,?,?,'digital',?)
                ON CONFLICT(aplicacao_id,aluno_id,numero_questao)
                DO UPDATE SET resposta=excluded.resposta,situacao=excluded.situacao,
                 resposta_correta=excluded.resposta_correta,acertou=excluded.acertou,
                 origem='digital',anulada=excluded.anulada''',
                (prova['id'],aluno_id,numero,q['id'],prova['modelo'],marcada,
                 'anulada' if anulada else ('respondida' if marcada else 'em_branco'),
                 q.get('correta') or '',acerto,int(anulada)))
        tem_nota = bool(int(prova.get('tem_nota') or 0))
        nota_final = round(nota,2) if tem_nota and not discursivas else None
        db.execute('''UPDATE aplicacao_alunos SET objetiva_corrigida=1,
            acertos_objetivos=?,total_objetivas=?,nota_objetiva=?,nota_final=?,
            discursiva_pendente=?,status=? WHERE aplicacao_id=? AND aluno_id=?''',
            (corrigidas,objetivas,round(nota,2) if tem_nota else None,
             nota_final,int(bool(discursivas)),
             'Aguardando correção discursiva' if discursivas else 'Corrigido',
             prova['id'],aluno_id))
        sincronizar_status(db.cursor(),prova['id'])
        db.commit()

    @app.get('/aluno/avaliacoes/<int:aplicacao_id>/revisao')
    def aluno_revisar_prova(aplicacao_id):
        garantir_aplicacoes()
        db, aluno = bd_estudante()
        if not aluno:
            return redirect(url_for('login'))
        try:
            row = db.execute("""SELECT ap.*,pr.nome AS prova_nome,pr.disciplina,
                pr.tem_nota,aa.modelo,aa.status AS status_aluno,
                aa.nota_final,aa.objetiva_corrigida,aa.discursiva_pendente,
                tt.iniciada_em,tt.enviada_em
                FROM aplicacao_alunos aa JOIN aplicacoes ap ON ap.id=aa.aplicacao_id
                JOIN provas pr ON pr.id=ap.prova_id
                LEFT JOIN avaliacoes_digitais_tentativas tt
                    ON tt.aplicacao_id=ap.id AND tt.aluno_id=aa.aluno_id
                WHERE aa.aluno_id=? AND ap.id=?""",(aluno['id'],aplicacao_id)).fetchone()
            if not row:
                abort(404)
            prova=enriquecer_avaliacao(dict(row))
            digital=(prova.get('tipo_aplicacao') or 'impressa')=='digital'
            # Aluno não pode abrir o conteúdo de uma prova digital ainda em curso.
            if digital and not prova['enviada_em']:
                return redirect(url_for('aluno_prova',aplicacao_id=aplicacao_id))
            objetivas={int(r['questao_id']):dict(r) for r in db.execute("""
                SELECT questao_id,resposta,acertou,anulada,numero_questao
                FROM aplicacao_respostas_objetivas
                WHERE aplicacao_id=? AND aluno_id=?""",(aplicacao_id,aluno['id']))}
            digitais={int(r['questao_id']):r['resposta'] for r in db.execute("""
                SELECT questao_id,resposta FROM avaliacoes_digitais_respostas
                WHERE aplicacao_id=? AND aluno_id=?""",(aplicacao_id,aluno['id']))}
            discursivas={int(r['questao_id']):dict(r) for r in db.execute("""
                SELECT questao_id,texto_resposta,imagem_resposta,nota,comentario,corrigida
                FROM respostas_discursivas_aplicacao
                WHERE aplicacao_id=? AND aluno_id=?""",(aplicacao_id,aluno['id']))}
            # Impressas pendentes permanecem listadas, mas o enunciado não é
            # publicado antes de haver registros de correção/respostas.
            pode_ver_questoes = digital or bool(objetivas or discursivas)
            questoes=[]
            if pode_ver_questoes:
                brutas=questoes_aplicacao(db.cursor(),aplicacao_id,prova['modelo'])
                for numero,q in enumerate(brutas,1):
                    aberta=tipo_discursivo(q.get('tipo_questao'))
                    resposta_obj=objetivas.get(q['id'],{})
                    resposta_disc=discursivas.get(q['id'],{})
                    marcada=(digitais.get(q['id']) if digital else None)
                    if marcada is None:
                        marcada=resposta_disc.get('texto_resposta','') if aberta else resposta_obj.get('resposta','')
                    item={'numero':numero, 'enunciado':q.get('enunciado') or '',
                          'enunciado_html':preparar_enunciado_html_aluno(q.get('enunciado_html')),
                          'imagem':q.get('imagem') or '', 'alternativas':q.get('alternativas') or [],
                          'discursiva':aberta, 'marcada':marcada or '',
                          'manuscrita':bool(resposta_disc.get('imagem_resposta')),
                          'resposta_correta':None, 'corretas':[], 'acertou':None,
                          'anulada':False, 'nota_discursiva':None, 'comentario':None}
                    if prova['resultado_liberado']:
                        if aberta:
                            item['nota_discursiva']=resposta_disc.get('nota')
                            item['comentario']=resposta_disc.get('comentario')
                        else:
                            corretas=q.get('respostas_corretas_modelo') or []
                            item['resposta_correta']=', '.join(corretas) if corretas else None
                            item['corretas']=corretas
                            item['anulada']=bool(q.get('anulada'))
                            item['acertou']=bool(resposta_obj.get('acertou')) if resposta_obj else None
                    questoes.append(item)
            return render_pagina('aluno/revisao.html',db,aluno,
                                  prova=prova,questoes=questoes)
        finally:
            db.close()

    @app.route('/aluno/avaliacoes/<int:aplicacao_id>',methods=['GET'])
    def aluno_prova(aplicacao_id):
        garantir_aplicacoes()
        db, aluno = bd_estudante()
        if not aluno:
            return redirect(url_for('login'))
        try:
            prova = prova_autorizada(db,aluno['id'],aplicacao_id)
            inicio,fim = data_local(prova['inicio_em']),data_local(prova['fim_em'])
            if prova['enviada_em']:
                return redirect(url_for('aluno_revisar_prova',aplicacao_id=aplicacao_id))
            if prova['iniciada_em'] and datetime.now(timezone.utc) >= prazo(prova):
                finalizar(db,prova,aluno['id'])
                prova=prova_autorizada(db,aluno['id'],aplicacao_id)
                return redirect(url_for('aluno_revisar_prova',aplicacao_id=aplicacao_id))
            if not prova['iniciada_em']:
                liberada = bool(inicio and fim and inicio <= agora() <= fim)
                return render_pagina('aluno/iniciar.html',db,aluno,prova=prova,
                                    liberada=liberada,antes=bool(inicio and agora()<inicio))
            questoes = questoes_seguras(db,prova)
            respostas = {r['questao_id']:dict(r) for r in db.execute('''
                SELECT questao_id,resposta,revisar FROM avaliacoes_digitais_respostas
                WHERE aplicacao_id=? AND aluno_id=?''',(aplicacao_id,aluno['id']))}
            segundos=max(0,int((prazo(prova)-datetime.now(timezone.utc)).total_seconds()))
            return render_pagina('aluno/realizar.html',db,aluno,prova=prova,
                        questoes=questoes,respostas=respostas,segundos=segundos)
        finally:
            db.close()

    @app.post('/aluno/avaliacoes/<int:aplicacao_id>/iniciar')
    def aluno_iniciar_prova(aplicacao_id):
        validar_csrf()
        garantir_aplicacoes()
        db, aluno = bd_estudante()
        if not aluno:
            return redirect(url_for('login'))
        try:
            db.execute('BEGIN IMMEDIATE')
            prova=prova_autorizada(db,aluno['id'],aplicacao_id)
            inicio,fim = data_local(prova['inicio_em']),data_local(prova['fim_em'])
            if (not prova['iniciada_em'] and inicio and fim and inicio<=agora()<=fim
                    and str(prova['status_aluno']).strip().lower() not in ('ausente','faltou')):
                db.execute('''INSERT OR IGNORE INTO avaliacoes_digitais_tentativas
                    (aplicacao_id,aluno_id,iniciada_em) VALUES(?,?,?)''',
                    (aplicacao_id,aluno['id'],datetime.now(timezone.utc).isoformat()))
                db.commit()
            elif not prova['iniciada_em']:
                db.rollback()
                flash('Avaliação indisponível no momento.', 'erro')
        finally:
            db.close()
        return redirect(url_for('aluno_prova',aplicacao_id=aplicacao_id))

    @app.post('/aluno/avaliacoes/<int:aplicacao_id>/salvar')
    def aluno_salvar_resposta(aplicacao_id):
        validar_csrf()
        garantir_aplicacoes()
        db, aluno = bd_estudante()
        if not aluno:
            return jsonify(erro='Sessão expirada.'),401
        try:
            db.execute('BEGIN IMMEDIATE')
            prova=prova_autorizada(db,aluno['id'],aplicacao_id)
            if not prova['iniciada_em'] or prova['enviada_em']:
                return jsonify(erro='A avaliação não está em andamento.'),409
            if datetime.now(timezone.utc)>=prazo(prova):
                finalizar(db,prova,aluno['id'])
                return jsonify(erro='Tempo encerrado.',encerrada=True),409
            dados=request.get_json(silent=True) or {}
            numero=dados.get('numero')
            try:
                numero=int(numero)
            except (TypeError,ValueError):
                return jsonify(erro='Questão inválida.'),400
            questoes = questoes_seguras(db,prova)
            if numero<1 or numero>len(questoes):
                return jsonify(erro='Questão inválida.'),400
            q=questoes[numero-1]
            resposta=dados.get('resposta','')
            if not isinstance(resposta,str) or len(resposta)>10000:
                return jsonify(erro='Resposta inválida.'),400
            if not q['discursiva']:
                letras={a['letra'] for a in q['alternativas']}
                if resposta and resposta not in letras:
                    return jsonify(erro='Alternativa inválida.'),400
            revisar=1 if dados.get('revisar') else 0
            db.execute('''INSERT INTO avaliacoes_digitais_respostas
                (aplicacao_id,aluno_id,questao_id,numero_questao,resposta,revisar)
                VALUES(?,?,?,?,?,?) ON CONFLICT(aplicacao_id,aluno_id,questao_id)
                DO UPDATE SET resposta=excluded.resposta,revisar=excluded.revisar,
                              atualizado_em=CURRENT_TIMESTAMP''',
                (aplicacao_id,aluno['id'],q['id'],numero,resposta,revisar))
            db.commit()
            return jsonify(ok=True)
        finally:
            db.close()

    @app.post('/aluno/avaliacoes/<int:aplicacao_id>/finalizar')
    def aluno_finalizar_prova(aplicacao_id):
        validar_csrf()
        garantir_aplicacoes()
        db,aluno=bd_estudante()
        if not aluno:
            return redirect(url_for('login'))
        try:
            db.execute('BEGIN IMMEDIATE')
            prova=prova_autorizada(db,aluno['id'],aplicacao_id)
            if prova['iniciada_em'] and not prova['enviada_em']:
                finalizar(db,prova,aluno['id'])
            else:
                db.rollback()
        finally:
            db.close()
        return redirect(url_for('aluno_prova',aplicacao_id=aplicacao_id))

    @app.route('/turmas/<int:turma_id>/materiais',methods=['GET','POST'])
    def publicar_material_aluno(turma_id):
        if not cargo_permitido(['Administrador Geral','Administrador da Instituição',
                               'Coordenador','Secretaria','Professor','Professor Autônomo']):
            abort(403)
        with conectar() as db:
            db.row_factory=sqlite3.Row
            turma=db.execute('SELECT id,nome,escola_id FROM turmas WHERE id=?',(turma_id,)).fetchone()
            if not turma or (session.get('usuario_cargo')!='Administrador Geral'
                             and turma['escola_id']!=obter_escola()):
                abort(404)
            if request.method=='POST':
                validar_csrf()
                titulo=request.form.get('titulo','').strip()[:160]
                descricao=request.form.get('descricao','').strip()[:2000]
                link=request.form.get('link','').strip()[:1000]
                if link and urlsplit(link).scheme not in ('http','https'):
                    flash('Informe um link http ou https válido.', 'erro')
                elif not titulo:
                    flash('Informe o título do material.', 'erro')
                else:
                    db.execute('''INSERT INTO materiais_alunos
                        (escola_id,turma_id,titulo,descricao,link,criado_por)
                        VALUES(?,?,?,?,?,?)''',
                        (turma['escola_id'],turma_id,titulo,descricao,link,session.get('usuario_id')))
                    db.commit()
                    flash('Material publicado para a turma.', 'sucesso')
                    return redirect(url_for('publicar_material_aluno',turma_id=turma_id))
            materiais=db.execute('''SELECT id,titulo,descricao,link,publicado_em
                FROM materiais_alunos WHERE turma_id=? ORDER BY id DESC''',(turma_id,)).fetchall()
        return render_template('aluno/publicar_material.html',turma=turma,materiais=materiais,csrf=csrf())
