"""CLI de acesso estudantil: gera SOMENTE logins ainda inexistentes.
Executar com o projeto parado/backup realizado e caminho para plataforma.db.
Exemplo: python scripts/v29_provisionar_existentes.py --db /var/data/plataforma.db
"""
import sys,argparse,json,sqlite3
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from acesso_estudantes_v29 import provisionar_existentes

def main():
 parser=argparse.ArgumentParser(description='Cria acessos de estudantes sem sobrescrever contas antigas')
 parser.add_argument('--db',required=True,help='Caminho do banco oficial SQLite')
 parser.add_argument('--lote',type=int,default=0,help='Quantidade máxima por execução; 0 = todos')
 args=parser.parse_args()
 caminho=Path(args.db)
 if not caminho.is_file(): parser.error('Banco não encontrado; nenhuma alteração efetuada')
 conn=sqlite3.connect(str(caminho),timeout=30)
 try:
  conn.execute('PRAGMA busy_timeout=30000')
  resultado=provisionar_existentes(conn,limite=args.lote or None)
  print(json.dumps(resultado,ensure_ascii=False))
 finally: conn.close()
if __name__=='__main__':main()
