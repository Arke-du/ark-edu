import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import sqlite3
from datetime import date
from services.asaas_billing import process_event, add_month

def setup():
 db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
 db.executescript('''CREATE TABLE usuarios(id INTEGER PRIMARY KEY,plano_codigo TEXT,assinatura_status TEXT);CREATE TABLE escolas(id INTEGER PRIMARY KEY,plano_codigo TEXT);
 CREATE TABLE assinaturas_saas(id INTEGER PRIMARY KEY, usuario_id INTEGER, escola_id INTEGER, gateway TEXT, gateway_customer_id TEXT, gateway_subscription_id TEXT,gateway_checkout_id TEXT,checkout_status TEXT, plano_codigo TEXT,status TEXT,plano_pos_teste TEXT,isento INTEGER, cancelamento_agendado INTEGER,teste_fim TEXT,renovacao_automatica INTEGER,proxima_cobranca TEXT,metodo_pagamento TEXT,pago_ate TEXT,atualizado_em TEXT);
 CREATE TABLE pagamentos_saas(id INTEGER PRIMARY KEY,assinatura_id INTEGER,gateway TEXT,gateway_payment_id TEXT UNIQUE,forma_pagamento TEXT,valor REAL,status TEXT,vencimento TEXT,invoice_url TEXT,bank_slip_url TEXT,pago_em TEXT,criado_em TEXT);
 CREATE TABLE asaas_webhook_eventos(event_id TEXT PRIMARY KEY,evento TEXT,conciliado INTEGER,recebido_em TEXT);
 INSERT INTO usuarios VALUES(1,'professor','pendente');INSERT INTO escolas VALUES(1,'professor');
 INSERT INTO assinaturas_saas(id,usuario_id,escola_id,gateway,gateway_customer_id,gateway_subscription_id,plano_codigo,status,plano_pos_teste,isento,cancelamento_agendado) VALUES(1,1,1,'asaas','cus1','sub1','professor','pendente','professor',0,0);''')
 db.commit();return db

def event(i,kind,pay='pay1',sub='sub1',due=None):
 return dict(id=i,event=kind,payment={'id':pay,'customer':'cus1','subscription':sub,'billingType':'PIX','dueDate':str(due or date.today()),'value':39.9})

def assert_status(db,status):
 actual=db.execute('SELECT status FROM assinaturas_saas WHERE id=1').fetchone()[0]
 assert actual==status, (actual,status)

db=setup(); assert process_event(db,event('e1','PAYMENT_RECEIVED')) is True;assert_status(db,'ativa');assert db.execute('SELECT pago_ate FROM assinaturas_saas').fetchone()[0]==str(add_month(date.today()));print('PASS: recebido')
assert process_event(db,event('e1','PAYMENT_RECEIVED')) is False;assert db.execute('SELECT count(*) FROM pagamentos_saas').fetchone()[0]==1;print('PASS: duplicidade')
process_event(db,event('e2','PAYMENT_OVERDUE',pay='pay2',due=add_month(date.today())));assert_status(db,'ativa');print('PASS: vencimento seguinte não bloqueia acesso pago')
process_event(db,event('e3','PAYMENT_REFUNDED'));assert_status(db,'pendente');print('PASS: estorno bloqueia quando não há outro ciclo pago')
process_event(db,event('e4','PAYMENT_CREATED'));assert_status(db,'pendente');print('PASS: evento antigo não reativa')
process_event(db,event('e5','PAYMENT_RECEIVED',pay='foreign',sub='sub999'));assert db.execute('SELECT count(*) FROM pagamentos_saas').fetchone()[0]==2; print('PASS: cobrança de outra assinatura não libera')
db=setup();db.execute("UPDATE assinaturas_saas SET gateway_subscription_id=NULL,gateway_checkout_id='chk1',checkout_status='aguardando'"); db.commit();process_event(db,{'id':'ec','event':'SUBSCRIPTION_CREATED','subscription':{'id':'sub2','customer':'cus1','nextDueDate':str(date.today()),'billingType':'CREDIT_CARD'}}); assert db.execute('SELECT gateway_subscription_id FROM assinaturas_saas').fetchone()[0]=='sub2';print('PASS: associação de checkout')
process_event(db,event('ec2','PAYMENT_RECEIVED',sub='sub2'));assert_status(db,'ativa');print('PASS: ativação pelo pagamento do checkout')
print('7 validações locais concluídas')
