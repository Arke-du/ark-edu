"""Testes isolados de integração HTTP com Asaas, sem dependências Flask.

Execução: python tests_diagnostico_checkout_sem_flask.py
"""
import ast
import os
from pathlib import Path
import requests
import unittest
from unittest.mock import patch

# Carrega apenas as funções puras de integração para conseguir executar sem Flask.
source = ast.parse((Path(__file__).parent / 'saas_arkedu.py').read_text())
selected = {'AsaasApiError', '_asaas_base_url', '_asaas_configurado', '_asaas_request',
            '_asaas_localizar_assinatura_pix', '_asaas_criar_assinatura'}
code = compile(ast.Module(body=[node for node in source.body
                                if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in selected],
                          type_ignores=[]), '<asaas-http>', 'exec')
ctx = {'os': os, 'requests': requests}
exec(code, ctx)

class Response:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self.ok = 200 <= status < 300
        self.data = data if data is not None else {}
    def json(self): return self.data

class DiagnosticoTest(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            'ASAAS_API_KEY': 'test-key', 'ASAAS_WEBHOOK_TOKEN': 'test-webhook',
            'ASAAS_ENV': 'sandbox'}, clear=False)
        self.env.start()
    def tearDown(self): self.env.stop()

    def test_requer_chave_e_webhook(self):
        self.assertTrue(ctx['_asaas_configurado']())
        with patch.dict(os.environ, {'ASAAS_WEBHOOK_TOKEN': ''}):
            self.assertFalse(ctx['_asaas_configurado']())

    def test_api_mostra_erro_credencial_sem_vazar_token(self):
        with patch.object(requests, 'request', return_value=Response(401, {'errors':[{'description':'token test-key'}]})):
            with self.assertRaises(ctx['AsaasApiError']) as er:
                ctx['_asaas_request']('GET','/customers')
        self.assertIn('chave', str(er.exception))
        self.assertNotIn('test-key', str(er.exception))

    def test_api_mostra_erro_permissao(self):
        with patch.object(requests, 'request', return_value=Response(403)):
            with self.assertRaises(ctx['AsaasApiError']) as er:
                ctx['_asaas_request']('POST','/subscriptions')
        self.assertIn('permissão', str(er.exception))

    def test_api_mostra_cpf_invalido(self):
        r = Response(400, {'errors':[{'description': 'CPF/CNPJ inválido'}]})
        with patch.object(requests, 'request', return_value=r):
            with self.assertRaises(ctx['AsaasApiError']) as er:
                ctx['_asaas_request']('POST','/customers')
        self.assertIn('CPF', str(er.exception))

    def test_api_mostra_problema_rede(self):
        with patch.object(requests, 'request', side_effect=requests.Timeout()):
            with self.assertRaises(ctx['AsaasApiError']) as er:
                ctx['_asaas_request']('POST','/subscriptions')
        self.assertIn('cobrança duplicada', str(er.exception))

    def test_reaproveita_assinatura_existente(self):
        r = Response(200, {'data':[{'id':'sub_123', 'externalReference':'arkedu-assinatura-42',
                                      'customer':'cus_1','status':'ACTIVE','billingType':'PIX'}]})
        with patch.object(requests,'request', return_value=r) as call:
            sub = ctx['_asaas_localizar_assinatura_pix'](42, 'cus_1')
        self.assertEqual(sub['id'],'sub_123')
        self.assertEqual(call.call_count, 1)
        self.assertEqual(call.call_args.kwargs['params']['externalReference'], 'arkedu-assinatura-42')

    def test_nao_reaproveita_outra_conta(self):
        r = Response(200, {'data':[{'id':'sub_foreign', 'externalReference':'arkedu-assinatura-42',
                                     'customer':'cus_2','status':'ACTIVE','billingType':'PIX'}]})
        with patch.object(requests,'request',return_value=r):
            self.assertIsNone(ctx['_asaas_localizar_assinatura_pix'](42, 'cus_1'))

    def test_bloqueia_duplicidade_remota(self):
        subs = [{'id':i, 'externalReference':'arkedu-assinatura-42','customer':'cus_1',
                 'status':'ACTIVE','billingType':'PIX'} for i in ('a','b')]
        with patch.object(requests,'request',return_value=Response(200, {'data':subs})):
            with self.assertRaises(ctx['AsaasApiError']) as er:
                ctx['_asaas_localizar_assinatura_pix'](42,'cus_1')
        self.assertIn('várias assinaturas', str(er.exception))

    def test_boleto_continua_bloqueado(self):
        with self.assertRaises(KeyError):
            ctx['_asaas_criar_assinatura'](42,'cus_1','boleto','2026-12-23')

if __name__=='__main__': unittest.main(verbosity=2)
