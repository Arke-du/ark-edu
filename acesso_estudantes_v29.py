"""Provisão idempotente e não destrutiva de logins para estudantes Plataforma Educacional.

A senha inicial fornecida pela escola é provisória, nunca fica em texto puro.
O primeiro acesso exige apenas o aceite dos termos. A senha inicial não é alterada.
NÃO altera matrículas, notas ou usuários previamente cadastrados.
"""
import re
import sqlite3
import secrets
import unicodedata
from datetime import datetime
from werkzeug.security import generate_password_hash

SENHA_PROVISORIA = '12345678'
VERSAO_TERMOS_ESTUDANTES = 'ECA-Digital-2026.1'


def _sem_acentos(nome):
    decomposicao = unicodedata.normalize('NFKD', str(nome or ''))
    return ''.join(c for c in decomposicao if not unicodedata.combining(c))


def _partes(nome):
    partes=[p for p in re.findall(r'[a-z0-9]+', _sem_acentos(nome).lower()) if p]
    if len(partes)>2:
        # Evitar partículas como 'de', 'da' e 'dos' como sobrenome complementar.
        partes=[partes[0]]+[p for p in partes[1:-1] if p not in {'de','da','do','dos','das'}]+[partes[-1]]
    return partes


def garantir_esquema(cursor):
    cols = {r[1] for r in cursor.execute('PRAGMA table_info(acessos_alunos)')}
    for nome, tipo in (
        ('senha_temporaria', 'INTEGER NOT NULL DEFAULT 0'),
        ('termos_estudante_versao', 'TEXT'),
        ('termos_estudante_aceitos_em', 'TEXT'),
        ('primeira_senha_alterada_em', 'TEXT'),
        ('primeiro_acesso_falhas', 'INTEGER NOT NULL DEFAULT 0'),
        ('primeiro_acesso_bloqueado_ate', 'TEXT'),
    ):
        if nome not in cols:
            cursor.execute(f'ALTER TABLE acessos_alunos ADD COLUMN {nome} {tipo}')
    cursor.execute('''CREATE TABLE IF NOT EXISTS auditoria_acesso_estudantes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, aluno_id INTEGER NOT NULL,
        evento TEXT NOT NULL, ocorrido_em TEXT DEFAULT CURRENT_TIMESTAMP,
        detalhes TEXT DEFAULT ''
    )''')
    cursor.execute('CREATE INDEX IF NOT EXISTS ix_auditoria_acesso_estudantes_aluno ON auditoria_acesso_estudantes(aluno_id)')


def escolher_login(cursor, nome):
    partes = _partes(nome)
    if not partes:
        raise ValueError('Nome de estudante inválido para gerar login.')
    if len(partes) == 1:
        nomebase=partes[0]
        possibilidades=[nomebase+'.aluno']
    else:
        primeiro, ultimo = partes[0], partes[-1]
        possibilidades=[primeiro+'.'+ultimo]
        # Em caso de coincidência, acrescentar sucessivamente sobrenomes anteriores.
        for tamanho in range(2, len(partes)):
            possibilidades.append(primeiro+'.'+''.join(partes[-tamanho:]))
    for base in possibilidades:
        if livre(cursor, base): return base
    base=possibilidades[-1]
    for numero in range(2, 100000):
        candidato=f'{base}{numero}'
        if livre(cursor,candidato): return candidato
    raise ValueError('Não foi possível gerar identificador disponível.')


def livre(cursor, login):
    return not (cursor.execute('SELECT 1 FROM acessos_alunos WHERE login=? COLLATE NOCASE',(login,)).fetchone()
          or cursor.execute('SELECT 1 FROM usuarios WHERE LOWER(TRIM(email))=?',(login.lower(),)).fetchone())


def provisionar_aluno(cursor, aluno_id, nome, senha_inicial=SENHA_PROVISORIA):
    """Preserva conta anterior, ativa ou não; cria acesso somente se não existir."""
    if cursor.execute('SELECT 1 FROM acessos_alunos WHERE aluno_id=?',(aluno_id,)).fetchone():
        return None
    login=escolher_login(cursor,nome)
    # Hash individual com salt (PBKDF2) para as credenciais provisórias.
    # A senha nunca é escrita em logs ou planilhas.
    senha_hash=generate_password_hash(senha_inicial,method='pbkdf2:sha256:160000')
    cursor.execute('''INSERT INTO acessos_alunos
        (aluno_id,login,senha_hash,ativo,versao,senha_temporaria)
        VALUES(?,?,?,?,?,1)''',(aluno_id,login,senha_hash,1,secrets.token_hex(24)))
    cursor.execute('INSERT INTO auditoria_acesso_estudantes(aluno_id,evento) VALUES(?,?)',
                   (aluno_id,'CRIACAO_AUTOMATICA'))
    return login


def provisionar_existentes(conexao, limite=None, escola_id=None):
    """Provisão em uma transação; nunca sobrescreve credenciais preexistentes."""
    cur=conexao.cursor()
    garantir_esquema(cur)
    query='''SELECT a.id,a.nome FROM alunos a LEFT JOIN acessos_alunos x ON x.aluno_id=a.id
       WHERE x.aluno_id IS NULL AND EXISTS(SELECT 1 FROM aluno_matriculas am WHERE am.aluno_id=a.id)'''
    args=[]
    if escola_id is not None:
        query+=' AND a.escola_id=?'; args.append(int(escola_id))
    query+=' ORDER BY a.id'
    if limite is not None:
        query+=' LIMIT ?';args.append(int(limite))
    rows=cur.execute(query,args).fetchall()
    total=0;erros=[]
    for a in rows:
        try:
            if provisionar_aluno(cur,a[0],a[1]): total+=1
        except (ValueError,sqlite3.IntegrityError) as exc:
            erros.append({'aluno_id':a[0],'erro':str(exc)})
    conexao.commit()
    return {'criados':total,'erros':erros}
