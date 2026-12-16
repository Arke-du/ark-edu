"""Testes locais da conciliação de assinaturas (sem cobranças reais)."""
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from flask import Flask

from saas_arkedu import init_saas
from services.asaas_billing import add_month


class PagamentosTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / 'saas.sqlite'

        def connect():
            c = sqlite3.connect(self.db_path, timeout=20)
            c.row_factory = sqlite3.Row
            return c

        self.connect = connect
        c = connect()
        c.executescript('''
            CREATE TABLE cargos(id INTEGER PRIMARY KEY, nome TEXT UNIQUE);
            CREATE TABLE escolas(id INTEGER PRIMARY KEY, nome_instituicao TEXT, email TEXT,
                telefone TEXT,tipo_instituicao TEXT,ano_letivo TEXT,status INTEGER,
                criado_em TEXT,workspace_autonomo INTEGER DEFAULT 1,plano_codigo TEXT);
            CREATE TABLE usuarios(id INTEGER PRIMARY KEY,nome TEXT,email TEXT,telefone TEXT,
                cpf TEXT,senha TEXT,cargo_id INTEGER,ativo INTEGER,escola_id INTEGER,
                tipo_conta TEXT,plano_codigo TEXT,assinatura_status TEXT,cadastro_autonomo INTEGER);
            CREATE TABLE anos_letivos(id INTEGER PRIMARY KEY, escola_id INTEGER,ano INTEGER,
                ativo INTEGER,encerrado INTEGER);
        ''')
        c.execute("INSERT INTO cargos VALUES (1,'Professor Autônomo')")
        c.execute("INSERT INTO escolas(id,nome_instituicao,plano_codigo,status) VALUES(1,'Teste','professor',1)")
        c.execute('''INSERT INTO usuarios(id,nome,email,cpf,telefone,cargo_id,ativo,escola_id,
            tipo_conta,plano_codigo,assinatura_status,cadastro_autonomo)
            VALUES (1,'Professor','teste@example.com','52998224725','63999999999',1,1,1,'autonomo','professor','pendente',1)''')
        c.commit(); c.close()
        self.app = Flask(__name__, template_folder='templates')
        self.app.secret_key = 'testing-only-secret'
        self.app.testing = True
        self.app.add_url_rule('/login', 'login', lambda: 'Login')
        init_saas(self.app, connect)
        c = connect()
        c.execute('''INSERT INTO assinaturas_saas(usuario_id,escola_id,plano_codigo,status,
            gateway,gateway_customer_id,gateway_subscription_id,plano_pos_teste,proxima_cobranca)
            VALUES(1,1,'professor','pendente','asaas','cus_test','sub_test','professor',?)''',
            (date.today().isoformat(),))
        c.commit(); c.close()
        self.client = self.app.test_client()
        self.env = patch.dict(os.environ, {'ASAAS_WEBHOOK_TOKEN':'testing-token-234',
                                             'ASAAS_API_KEY':'testing-key'}, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def event(self, event_id, kind, payment='pay_test', subscription='sub_test', due=None):
        payload = {'id': event_id,'event':kind,
                   'payment':{'id':payment,'subscription':subscription,'customer':'cus_test',
                              'dueDate':(due or date.today()).isoformat(),'value':39.90,
                              'billingType':'PIX','invoiceUrl':'https://example.test/invoice'}}
        return self.client.post('/api/asaas/webhook',json=payload,headers={'asaas-access-token':'testing-token-234'})

    def state(self):
        c = self.connect()
        rows = (dict(c.execute('SELECT * FROM assinaturas_saas WHERE id=1').fetchone()),
                dict(c.execute('SELECT * FROM usuarios WHERE id=1').fetchone()),
                c.execute('SELECT COUNT(*) FROM pagamentos_saas').fetchone()[0],
                c.execute('SELECT COUNT(*) FROM asaas_webhook_eventos').fetchone()[0])
        c.close()
        return rows

    def auth_session(self):
        with self.client.session_transaction() as sess:
            sess['usuario_id'] = 1
            sess['saas_csrf'] = 'teste-csrf'

    def test_webhook_requires_auth(self):
        r = self.client.post('/api/asaas/webhook',json={'event':'PAYMENT_RECEIVED'})
        self.assertEqual(r.status_code,401)
        self.assertEqual(self.state()[2],0)

    def test_paid_and_duplicate_event(self):
        self.assertEqual(self.event('evt_received','PAYMENT_RECEIVED').status_code,200)
        self.assertEqual(self.state()[0]['status'],'ativa')
        self.assertEqual(self.state()[1]['assinatura_status'],'ativa')
        self.assertEqual(self.state()[0]['pago_ate'],add_month(date.today()).isoformat())
        self.event('evt_received','PAYMENT_RECEIVED')
        self.assertEqual(self.state()[2:],(1,1))

    def test_old_overdue_does_not_revoke_paid_cycle(self):
        self.event('evt_paid','PAYMENT_RECEIVED')
        self.event('evt_old','PAYMENT_OVERDUE')
        self.assertEqual(self.state()[0]['status'],'ativa')
        self.assertEqual(self.state()[2],1)

    def test_new_cycle_overdue_does_not_revoke_earlier_paid_days(self):
        self.event('evt_paid','PAYMENT_RECEIVED')
        later = add_month(date.today())
        self.event('evt_overdue2','PAYMENT_OVERDUE',payment='pay_next',due=later)
        self.assertEqual(self.state()[0]['status'],'ativa')
        self.assertEqual(self.state()[2],2)

    def test_refund_removes_access(self):
        self.event('evt_paid','PAYMENT_RECEIVED')
        self.event('evt_refund','PAYMENT_REFUNDED')
        self.assertEqual(self.state()[0]['status'],'pendente')
        self.assertEqual(self.state()[1]['assinatura_status'],'pendente')
        self.assertIsNone(self.state()[0]['pago_ate'])
        self.event('evt_stale','PAYMENT_CREATED')
        self.assertEqual(self.state()[0]['status'],'pendente')

    def test_foreign_subscription_not_credited(self):
        self.event('evt_foreign','PAYMENT_RECEIVED',payment='foreign',subscription='sub_other')
        self.assertEqual(self.state()[0]['status'],'pendente')
        self.assertEqual(self.state()[2],0)

    def test_checkout_created_subscription_webhook(self):
        c=self.connect()
        c.execute("UPDATE assinaturas_saas SET gateway_subscription_id=NULL,gateway_checkout_id='chk_test',checkout_status='aguardando' WHERE id=1")
        c.commit();c.close()
        response=self.client.post('/api/asaas/webhook',headers={'asaas-access-token':'testing-token-234'},json={
            'id':'evt_sub','event':'SUBSCRIPTION_CREATED',
            'subscription':{'id':'sub_new','customer':'cus_test','nextDueDate':date.today().isoformat(),'billingType':'CREDIT_CARD'}})
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.state()[0]['gateway_subscription_id'],'sub_new')
        self.event('evt_cardpaid','PAYMENT_RECEIVED',payment='pay_card',subscription='sub_new')
        self.assertEqual(self.state()[0]['status'],'ativa')

    def test_csrf_rejected(self):
        self.auth_session()
        r=self.client.post('/minha-assinatura/cancelar',data={})
        self.assertEqual(r.status_code,400)
        self.assertEqual(self.state()[0]['status'],'pendente')

    def test_boleto_rejected_on_change_payment_without_asaas_call(self):
        self.auth_session()
        with patch('saas_arkedu._asaas_request') as call:
            result=self.client.post('/minha-assinatura/forma-pagamento',data={
                'saas_csrf':'teste-csrf','metodo_pagamento':'boleto'})
        self.assertEqual(result.status_code,302)
        self.assertIn('minha-assinatura',result.location)
        call.assert_not_called()
        self.assertIsNone(self.state()[0]['metodo_pagamento'])

    def test_boleto_rejected_on_new_professor_checkout(self):
        with self.client.session_transaction() as sess:
            sess['cadastro_pagamento_usuario_id']=1
            sess['saas_csrf']='teste-csrf'
        with patch('saas_arkedu._asaas_request') as call:
            result=self.client.post('/checkout/professor/aguardando',data={
                'saas_csrf':'teste-csrf','metodo_pagamento':'boleto'})
        self.assertEqual(result.status_code,302)
        self.assertIn('checkout/professor',result.location)
        call.assert_not_called()
        self.assertIsNone(self.state()[0]['metodo_pagamento'])

    def test_only_pix_supported_in_subscription_creator(self):
        from saas_arkedu import _asaas_criar_assinatura
        with patch('saas_arkedu._asaas_request') as call:
            with self.assertRaises(KeyError):
                _asaas_criar_assinatura(1,'cus_test','boleto',date.today().isoformat())
            call.assert_not_called()

    def test_card_is_hosted_no_pan_or_cvv(self):
        self.auth_session()
        calls=[]
        def fake(method,path,**kwargs):
            calls.append((method,path,kwargs))
            if path=='/customers': return {'data':[]}
            if path.startswith('/customers') and method=='POST':return {'id':'cus_new'}
            if path == '/checkouts':return {'id':'chk_new','link':'https://asaas.com/checkoutSession/show?id=chk_new'}
            if path.startswith('/subscriptions/') and method=='DELETE': return {}
            return {}
        with patch('saas_arkedu._asaas_request', side_effect=fake):
            r=self.client.post('/minha-assinatura/forma-pagamento',data={
                'saas_csrf':'teste-csrf','metodo_pagamento':'credit_card',
                'billing_cpf':'52998224725','billing_phone':'63999999999'})
        self.assertEqual(r.status_code,302)
        self.assertTrue(r.location.startswith('https://asaas.com/checkoutSession'))
        args=[c[2]['json_data'] for c in calls if c[1]=='/checkouts'][0]
        self.assertNotIn('creditCard',args)
        self.assertEqual(args['chargeTypes'],['RECURRENT'])
        self.assertEqual(self.state()[0]['gateway_checkout_id'],'chk_new')


if __name__=='__main__':
    unittest.main(verbosity=2)
