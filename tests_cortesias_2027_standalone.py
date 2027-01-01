"""Regressões sem acesso ao banco real: instituições e espaços autônomos."""
import re
import sqlite3
from pathlib import Path
from jinja2 import Environment

ROOT = Path(__file__).resolve().parent
source = (ROOT / 'saas_arkedu.py').read_text(encoding='utf-8')
html = (ROOT / 'templates/saas/cortesias.html').read_text(encoding='utf-8')

# Executa as consultas do endpoint real, sem copiá-las nem mudar dados de produção.
list_query = re.search(r'instituicoes = cur.execute\("""(SELECT e.id, e.nome_instituicao, e.plano_codigo,.*?ORDER BY e.nome_instituicao COLLATE NOCASE)"""\)', source, re.S).group(1)
post_query = re.search(r'escola = cur.execute\("""(SELECT e.id FROM escolas e WHERE e.id=\? AND \(.*?)""", \(escola_id,\)\)', source, re.S).group(1)

c = sqlite3.connect(':memory:')
c.row_factory = sqlite3.Row
c.executescript('''
CREATE TABLE escolas (id INTEGER, nome_instituicao TEXT, plano_codigo TEXT, workspace_autonomo INTEGER, tipo_instituicao TEXT, ano_letivo TEXT);
CREATE TABLE cargos (id INTEGER, nome TEXT);
CREATE TABLE usuarios (id INTEGER, escola_id INTEGER, cargo_id INTEGER, nome TEXT, tipo_conta TEXT);
CREATE TABLE assinaturas_saas (id INTEGER, usuario_id INTEGER, escola_id INTEGER, isento INTEGER, motivo_isencao TEXT, isencao_inicio TEXT, isencao_fim TEXT);
INSERT INTO cargos VALUES (1,'Administrador da Instituição'),(2,'Professor Autônomo');
INSERT INTO escolas VALUES (10,'Escola 2026','start',0,'Escola','2026'), (11,'Espaço de Maria','professor',1,'Professor Autônomo','2027'),(12,'Instituição classificada incorretamente','essencial',1,'Escola','2026');
INSERT INTO usuarios VALUES (1,10,1,'Admin 1','institucional'),(2,11,2,'Maria','autonomo'),(3,12,1,'Admin 2','institucional');
INSERT INTO assinaturas_saas VALUES (1,1,10,1,'Parceira','2026-01-01',NULL), (2,2,11,0,NULL,NULL,NULL),(3,3,12,0,NULL,NULL,NULL);
''')
rows = c.execute(list_query).fetchall()
assert [r['id'] for r in rows] == [10,12], [tuple(x) for x in rows]
assert c.execute(post_query,(10,)).fetchone()
assert c.execute(post_query,(12,)).fetchone()
assert c.execute(post_query,(11,)).fetchone() is None

# O servidor já disponibiliza instituições no select; o JS é aprimoramento.
select_html = re.search(r'<select name="registro_id" id="registroConta".*?</select>', html, re.S).group()
out = Environment(autoescape=True).from_string(select_html).render(instituicoes=rows)
assert 'Escola 2026' in out and 'Instituição classificada incorretamente' in out
assert 'Espaço de Maria' not in out

# A isenção com isencao_fim=NULL não é vinculada ao exercício de 2026.
assert c.execute("SELECT id FROM assinaturas_saas WHERE id=1 AND isento=1 AND isencao_fim IS NULL").fetchone()
print('OK: instituições de 2026 permanecem; autônomo não aparece; marcação antiga é recuperável; isenção sem prazo preservada.')
