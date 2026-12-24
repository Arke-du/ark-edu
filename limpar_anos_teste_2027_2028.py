"""Desfaz anos de teste 2027/2028 de UMA escola, com backup e verificação.

Somente uso administrativo, via Render Shell.
Listar: python limpar_anos_teste_2027_2028.py --listar
Simular: python limpar_anos_teste_2027_2028.py --escola-id 1
Executar: python limpar_anos_teste_2027_2028.py --escola-id 1 --executar --confirmar EXCLUIR
"""
import argparse
import datetime
import os
import pathlib
import sqlite3
import sys
from ano_letivo_exclusao_segura import analisar_ano_para_exclusao, apagar_ano_seguro


def abrir_banco():
    caminho=os.environ.get('DATABASE_PATH','/var/data/plataforma.db')
    path=pathlib.Path(caminho).resolve()
    if not path.is_file(): raise RuntimeError(f'Banco inexistente: {path}. Configure DATABASE_PATH corretamente.')
    b=sqlite3.connect(str(path),timeout=15)
    b.execute('PRAGMA foreign_keys=ON')
    b.execute('PRAGMA busy_timeout=15000')
    b.row_factory=sqlite3.Row
    return b,path


def main():
    parser=argparse.ArgumentParser(description='Excluir com segurança somente os anos de teste 2027/2028')
    parser.add_argument('--listar',action='store_true',help='Listar IDs e nomes das escolas, sem alterar dados')
    parser.add_argument('--escola-id',type=int,help='ID exato da escola na tabela escolas')
    parser.add_argument('--executar',action='store_true',help='Confirmar que deseja realmente executar após a prévia')
    parser.add_argument('--confirmar',help='Obrigatório EXCLUIR para efetivar')
    args=parser.parse_args()
    banco,caminho=abrir_banco()
    try:
        c=banco.cursor()
        if args.listar:
            for r in c.execute('SELECT id,nome_instituicao,ano_letivo FROM escolas ORDER BY nome_instituicao'):
                print(f'Escola ID {r[0]}: {r[1]} — atual: {r[2]}')
            return 0
        if not args.escola_id: parser.error('Informe --escola-id. Use --listar para descobrir o ID.')
        escola=c.execute('SELECT id,nome_instituicao FROM escolas WHERE id=?',(args.escola_id,)).fetchone()
        if not escola: raise RuntimeError('Escola informada não existe.')
        print(f'Instituição selecionada: {escola["nome_instituicao"]} (ID {escola["id"]})')
        ano_2026=c.execute('SELECT id FROM anos_letivos WHERE escola_id=? AND ano=2026',(args.escola_id,)).fetchone()
        if not ano_2026: raise RuntimeError('Ano 2026 não encontrado. Cancelando para evitar restaurar o ano errado.')
        anos=c.execute('SELECT id,ano FROM anos_letivos WHERE escola_id=? AND ano IN (2027,2028) ORDER BY ano DESC',
                       (args.escola_id,)).fetchall()
        if {int(r['ano']) for r in anos}!={2027,2028}:
            raise RuntimeError('A escola não tem ambos os anos 2027 e 2028. Operação não iniciada.')
        ids=[int(r['id']) for r in anos]
        for r in anos:
            d=analisar_ano_para_exclusao(c,r['id'])
            print(f'Ano {r["ano"]} (ID {r["id"]}): turmas={d["detalhes"]["turmas_vazias"]}; '
                  f'vínculos de professores={d["detalhes"]["vinculos_professores"]}; '
                  f'bloqueios={d["bloqueios"] or "nenhum"}')
            if not d['pode_excluir']:
                raise RuntimeError('Existem registros escolares ou dependências. Exclusão cancelada.')
        print('O ano 2026 e seus alunos, provas e turmas serão preservados.')
        if not args.executar:
            print('SIMULAÇÃO — nada foi removido. Para executar, use --executar --confirmar EXCLUIR.')
            return 0
        if args.confirmar != 'EXCLUIR':
            raise RuntimeError('Operação bloqueada: digite exatamente --confirmar EXCLUIR.')
        # Backup consistente usando a API SQLite, antes de qualquer exclusão.
        pasta=pathlib.Path(os.environ.get('BACKUP_DIR', str(caminho.parent/'backups')))
        pasta.mkdir(parents=True,exist_ok=True)
        stamp=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        arquivo=pasta/f'antes_remover_2027_2028_escola_{args.escola_id}_{stamp}.db'
        if arquivo.exists(): raise RuntimeError('Backup com mesmo nome já existe.')
        copia=sqlite3.connect(str(arquivo))
        try: banco.backup(copia)
        finally: copia.close()
        print(f'BACKUP CRIADO: {arquivo}')
        c.execute('BEGIN IMMEDIATE')
        try:
            for id_ano in ids:
                resumo=apagar_ano_seguro(c,id_ano,usuario_id=None,ano_atual=datetime.date.today().year)
                print(f'Aplicando remoção: {resumo["ano"]} / turmas: {resumo["detalhes"]["turmas_vazias"]}')
            restantes=c.execute('SELECT ano,ativo,encerrado FROM anos_letivos WHERE escola_id=? ORDER BY ano',
                                (args.escola_id,)).fetchall()
            if any(r['ano'] in (2027,2028) for r in restantes):
                raise RuntimeError('Conferência final falhou: anos ainda existem.')
            c.execute('SELECT ativo,encerrado FROM anos_letivos WHERE id=?',(ano_2026['id'],))
            r=c.fetchone()
            if not r or tuple(r)!=(1,0):
                raise RuntimeError('Ano 2026 não ficou ativo. Revertendo transação.')
            banco.commit()
            print('CONCLUÍDO: 2027 e 2028 removidos. 2026 reativado. Demais instituições preservadas.')
        except Exception:
            banco.rollback()
            raise
        return 0
    finally:
        banco.close()


if __name__=='__main__':
    try:sys.exit(main())
    except (RuntimeError, sqlite3.Error, ValueError) as e:
        print(f'BLOQUEADO: {e}',file=sys.stderr)
        sys.exit(1)
